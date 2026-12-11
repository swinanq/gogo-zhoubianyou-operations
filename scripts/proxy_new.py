#!/usr/bin/env python3
"""Fixed-upstream HTTPS GET gateway. No request/header/body logging."""
import argparse
import hmac
import http.client
import json
import os
import re
import socket
import secrets
import ssl
import stat
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlsplit

IP = '111.230.136.47'


def secret_file(path, strict=True):
    flags = os.O_RDONLY | os.O_NOFOLLOW
    fd = os.open(path, flags)
    with os.fdopen(fd, 'rb') as f:
        s = os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_mode & 0o077 or (strict and s.st_uid != 0):
            raise ValueError('unsafe credential file permissions or owner')
        value = f.read(256).strip()
        if not re.fullmatch(rb'[A-Za-z0-9_-]{43,128}', value):
            raise ValueError('invalid credential file format')
        return value


KNOWN_TOKEN_NAMES = ('client-primary.token', 'client-operations.token', 'client-planning.token')
TOKEN_COMPARE_SLOTS = 3


def load_tokens(primary_path, strict=True):
    """Load primary plus well-known sibling token files. Values are not logged."""
    loaded = []
    inodes = set()
    first = secret_file(primary_path, strict=strict)
    st = os.lstat(primary_path)
    loaded.append(first)
    inodes.add((st.st_dev, st.st_ino))
    base = os.path.dirname(os.path.abspath(primary_path))
    for name in KNOWN_TOKEN_NAMES:
        path = os.path.join(base, name)
        try:
            st = os.lstat(path)
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(st.st_mode):
            raise ValueError('unsafe credential file permissions or owner')
        ident = (st.st_dev, st.st_ino)
        if ident in inodes:
            continue
        loaded.append(secret_file(path, strict=strict))
        inodes.add(ident)
    return loaded


def make_token_pads(tokens, slots=TOKEN_COMPARE_SLOTS):
    pads = []
    for _ in range(max(0, slots - len(tokens))):
        pads.append(secrets.token_urlsafe(48).encode('ascii'))
    return pads


def token_ok(supplied, tokens, pads=()):
    """Constant-time style compare against every loaded token, then unused pads.

    compare_digest is always invoked for each token (no loop break). Pads keep
    the compare count at TOKEN_COMPARE_SLOTS when fewer files are present and
    are never treated as valid credentials. Length differences among real
    tokens may still be visible to a timing observer; generators must keep
    the same token_urlsafe(48) length.
    """
    if len(supplied) > 140:
        return False
    ok = False
    for tok in tokens:
        ok = hmac.compare_digest(supplied, b'Bearer ' + tok) or ok
    for pad in pads:
        hmac.compare_digest(supplied, b'Bearer ' + pad)
    return ok


class Gateway(HTTPServer):
    allow_reuse_address = True
    request_queue_size = 32

    def __init__(self, addr, handler, context, slots=16):
        super().__init__(addr, handler)
        self.context = context
        self.slots = threading.BoundedSemaphore(slots)
        self.daemon_threads = True

    def process_request(self, request, address):
        # Never do the TLS handshake in the accept loop. Admission is bounded.
        if not self.slots.acquire(blocking=False):
            request.close()
            return
        threading.Thread(target=self.worker, args=(request, address), daemon=True).start()

    def worker(self, raw, address):
        conn = raw
        try:
            raw.settimeout(60)
            conn = self.context.wrap_socket(raw, server_side=True)
            conn.settimeout(60)
            self.finish_request(conn, address)
        except Exception:
            # Exception strings can include hostile header values: deliberately omit.
            pass
        finally:
            self.shutdown_request(conn)
            self.slots.release()

    def handle_error(self, request, client_address):
        pass


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.0'
    server_version = 'gateway'
    sys_version = ''

    def setup(self):
        super().setup()
        self.header_guard = threading.Timer(10, self.close_slow_headers)
        self.header_guard.daemon = True
        self.header_guard.start()

    def handle_expect_100(self):
        # Send 100 Continue so clients uploading large bodies (e.g. 9-image newspic)
        # proceed instead of getting BrokenPipeError. The default implementation in
        # BaseHTTPRequestHandler already does this, but we define it explicitly to
        # make sure the gateway never rejects Expect: 100-continue.
        self.send_response_only(100, None)
        self.end_headers()
        return True

    def close_slow_headers(self):
        try:
            self.connection.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

    def finish(self):
        self.header_guard.cancel()
        super().finish()

    def log_message(self, *args):
        pass

    def send_error(self, code, message=None, explain=None):
        self.reply(code, {'error': 'request_rejected'})

    def reply(self, code, data):
        body = json.dumps(data, separators=(',', ':')).encode()
        self.emit(code, body)

    def emit(self, code, body):
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Connection', 'close')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Strict-Transport-Security', 'max-age=86400')
        if code == 401:
            self.send_header('WWW-Authenticate', 'Bearer')
        if code == 405:
            self.send_header('Allow', 'GET, POST')
        self.end_headers()
        self.close_connection = True
        if self.command != 'HEAD':
            self.wfile.write(body)

    def parse_request(self):
        if not super().parse_request():
            return False
        self.header_guard.cancel()
        # Stdlib already caps request line to 64KiB and header count to 100.
        if len(self.raw_requestline) > 2048 or sum(len(k)+len(v)+4 for k,v in self.headers.items()) > 8192:
            self.reply(431, {'error': 'request_too_large'})
            return False
        return True

    def do_GET(self):
        hosts = self.headers.get_all('Host', [])
        if len(hosts) != 1 or hosts[0] not in self.server.allowed_hosts:
            return self.reply(400, {'error': 'invalid_host'})
        if self.headers.get_all('Transfer-Encoding'):
            return self.reply(400, {'error': 'request_body_not_allowed'})
        lengths = self.headers.get_all('Content-Length', [])
        if lengths and (len(lengths) != 1 or lengths[0] != '0'):
            return self.reply(400, {'error': 'request_body_not_allowed'})
        if len(self.path) > 1024 or any(ord(c) < 33 or ord(c) > 126 for c in self.path):
            return self.reply(400, {'error': 'invalid_target'})
        target = urlsplit(self.path)
        if target.scheme or target.netloc or target.fragment or target.path not in ('/health', '/query', '/status', '/search', '/publish/status'):
            return self.reply(404, {'error': 'not_found'})
        if target.path == '/health':
            if target.query:
                return self.reply(400, {'error': 'invalid_query'})
            return self.reply(200, {'ok': True})
        auth = self.headers.get_all('Authorization', [])
        supplied = auth[0].encode('latin-1') if len(auth) == 1 else b''
        if not token_ok(supplied, self.server.tokens, getattr(self.server, 'token_pads', ())):
            return self.reply(401, {'error': 'unauthorized'})
        if target.path == '/query':
            # Canonical single numeric ID only; reject duplicates, arbitrary query keys.
            # Optional expected_hotel must come second, percent-encoded, max 30 chars (~270 encoded).
            if not re.fullmatch(r'product_id=[0-9]{1,12}(&expected_hotel=[A-Za-z0-9%._~-]{1,270})?', target.query):
                return self.reply(400, {'error': 'invalid_query'})
            upstream_path = '/query?' + target.query
        elif target.path == '/search':
            if not re.fullmatch(r'hotel=[A-Za-z0-9%._~-]{1,270}', target.query):
                return self.reply(400, {'error': 'invalid_query'})
            upstream_path = '/search?' + target.query
        elif target.path == '/publish/status':
            if not re.fullmatch(r'job_id=pub-[0-9a-f]{12}', target.query):
                return self.reply(400, {'error': 'invalid_query'})
            upstream_path = '/publish/status?' + target.query
        else:
            if target.query:
                return self.reply(400, {'error': 'invalid_query'})
            upstream_path = '/status'
        upstream = http.client.HTTPConnection('127.0.0.1', self.server.upstream_port, timeout=5)
        deadline = time.monotonic() + self.server.upstream_timeout
        guard = None
        try:
            upstream.connect()
            def expire():
                try:
                    upstream_socket.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
            upstream_socket = upstream.sock
            guard = threading.Timer(max(.01, deadline-time.monotonic()), expire)
            guard.daemon = True
            guard.start()
            # Only literal headers created here are forwarded. Never forward Authorization,
            # X-Forwarded-*, hop-by-hop or arbitrary client Host/header values.
            upstream.request('GET', upstream_path, headers={'Host': IP, 'Accept': 'application/json', 'Connection': 'close'})
            upstream.sock.settimeout(max(.01, deadline-time.monotonic()))
            response = upstream.getresponse()
            if response.status != 200:
                # Preserve /status and /publish/status upstream HTTP errors (for example 404).
                # Never forge 200, and do not map those HTTP errors to 502.
                if target.path in ('/status', '/publish/status') and 400 <= response.status <= 599:
                    try:
                        response.read(self.server.max_response + 1)
                    except Exception:
                        pass
                    return self.reply(response.status, {'error': 'status_unavailable'})
                return self.reply(502, {'error': 'upstream_error'})
            parts, size = [], 0
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError()
                # After a complete Content-Length body, HTTPResponse may clear fp.
                # Do not treat a missing fp as a 502 once data has already been read.
                if response.fp is None:
                    break
                sock = getattr(getattr(response.fp, "raw", None), "_sock", None)
                if sock is None:
                    sock = upstream.sock
                if sock is not None:
                    sock.settimeout(max(.01, remaining))
                chunk = response.read1(min(65536, self.server.max_response + 1 - size))
                if not chunk:
                    break
                parts.append(chunk)
                size += len(chunk)
                if size > self.server.max_response:
                    return self.reply(502, {'error': 'upstream_too_large'})
            body = b''.join(parts)
            json.loads(body)  # Do not expose upstream HTML/errors or forward upstream headers.
            self.emit(200, body)
        except (TimeoutError, socket.timeout):
            self.reply(504, {'error': 'upstream_timeout'})
        except Exception:
            self.reply(504 if time.monotonic() >= deadline else 502, {'error': 'upstream_unavailable'})
        finally:
            if guard is not None:
                guard.cancel()
            upstream.close()

    def do_POST(self):
        hosts = self.headers.get_all('Host', [])
        if len(hosts) != 1 or hosts[0] not in self.server.allowed_hosts:
            return self.reply(400, {'error': 'invalid_host'})
        if self.headers.get_all('Transfer-Encoding'):
            return self.reply(400, {'error': 'request_body_not_allowed'})
        if len(self.path) > 1024 or any(ord(c) < 33 or ord(c) > 126 for c in self.path):
            return self.reply(400, {'error': 'invalid_target'})
        target = urlsplit(self.path)
        if target.scheme or target.netloc or target.fragment or target.query:
            return self.reply(404, {'error': 'not_found'})
        if target.path not in ('/publish/wechat', '/publish/wechat/confirm', '/publish/wechat/newspic', '/publish/upload'):
            return self.reply(404, {'error': 'not_found'})
        ctype = self.headers.get_all('Content-Type', [])
        if len(ctype) != 1 or not ctype[0].split(';')[0].strip() == 'application/json':
            return self.reply(400, {'error': 'invalid_content_type'})
        lengths = self.headers.get_all('Content-Length', [])
        if len(lengths) != 1 or not lengths[0].isdigit():
            return self.reply(411, {'error': 'length_required'})
        body_len = int(lengths[0])
        if body_len < 2 or body_len > 20 * 1024 * 1024:
            return self.reply(413, {'error': 'request_too_large'})
        auth = self.headers.get_all('Authorization', [])
        supplied = auth[0].encode('latin-1') if len(auth) == 1 else b''
        if not token_ok(supplied, self.server.tokens, getattr(self.server, 'token_pads', ())):
            return self.reply(401, {'error': 'unauthorized'})
        try:
            body = self.rfile.read(body_len)
        except Exception:
            return self.reply(400, {'error': 'request_body_unreadable'})
        if len(body) != body_len:
            return self.reply(400, {'error': 'request_body_incomplete'})
        try:
            json.loads(body)
        except Exception:
            return self.reply(400, {'error': 'invalid_json'})
        upstream = http.client.HTTPConnection('127.0.0.1', self.server.upstream_port, timeout=5)
        deadline = time.monotonic() + self.server.upstream_timeout
        guard = None
        try:
            upstream.connect()
            def expire():
                try:
                    upstream_socket.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
            upstream_socket = upstream.sock
            guard = threading.Timer(max(.01, deadline-time.monotonic()), expire)
            guard.daemon = True
            guard.start()
            # Only literal headers created here are forwarded. The gateway marker
            # tells the upstream (loopback only) that the caller was already
            # authenticated here with a Bearer token over TLS. Never forward the
            # client's Authorization or other arbitrary headers.
            upstream.request('POST', target.path, body=body, headers={
                'Host': IP, 'Accept': 'application/json', 'Connection': 'close',
                'Content-Type': 'application/json', 'Content-Length': str(body_len),
                'X-Gateway-Auth': 'ok'})
            upstream.sock.settimeout(max(.01, deadline-time.monotonic()))
            response = upstream.getresponse()
            if response.status != 200 and response.status != 202:
                return self.reply(502, {'error': 'upstream_error'})
            parts, size = [], 0
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError()
                if response.fp is None:
                    break
                sock = getattr(getattr(response.fp, "raw", None), "_sock", None)
                if sock is None:
                    sock = upstream.sock
                if sock is not None:
                    sock.settimeout(max(.01, remaining))
                chunk = response.read1(min(65536, self.server.max_response + 1 - size))
                if not chunk:
                    break
                parts.append(chunk)
                size += len(chunk)
                if size > self.server.max_response:
                    return self.reply(502, {'error': 'upstream_too_large'})
            body_out = b''.join(parts)
            json.loads(body_out)  # Do not expose upstream HTML/errors.
            self.emit(response.status, body_out)
        except (TimeoutError, socket.timeout):
            self.reply(504, {'error': 'upstream_timeout'})
        except Exception:
            self.reply(504 if time.monotonic() >= deadline else 502, {'error': 'upstream_unavailable'})
        finally:
            if guard is not None:
                guard.cancel()
            upstream.close()

    def unsupported(self):
        self.reply(405, {'error': 'method_not_allowed'})

    def __getattr__(self, name):
        if name.startswith('do_'):
            return self.unsupported
        raise AttributeError(name)


def main():
    a = argparse.ArgumentParser()
    a.add_argument('--test', action='store_true', help='loopback high ports only; never production')
    a.add_argument('--port', type=int, default=443)
    a.add_argument('--upstream-port', type=int, default=80)
    a.add_argument('--upstream-timeout', type=float, default=180)
    a.add_argument('--cert', default='/root/gogo-tls-production/active/cert.pem')
    a.add_argument('--key', default='/root/gogo-tls-production/active/key.pem')
    a.add_argument('--token-file', default='/root/gogo-tls-production/secrets/client-primary.token')
    args = a.parse_args()
    if args.test:
        if args.port < 1024 or args.upstream_port < 1024:
            a.error('test ports must be unprivileged')
    elif args.port != 443 or args.upstream_port != 80 or args.upstream_timeout != 180:
        a.error('production network settings are fixed')
    tokens = REDACTED strict=not args.test)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(args.cert, args.key)
    server = Gateway(('127.0.0.1' if args.test else '0.0.0.0', args.port), Handler, ctx)
    server.tokens = tokens
    server.token_pads = REDACTED
    server.allowed_hosts = {IP, IP+':443'} if not args.test else {f'127.0.0.1:{args.port}'}
    server.upstream_port = args.upstream_port
    server.upstream_timeout = args.upstream_timeout
    server.max_response = 4*1024*1024
    server.serve_forever()


if __name__ == '__main__':
    main()
