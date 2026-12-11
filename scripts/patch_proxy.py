path = "/root/gogo-tls-production/proxy.py"
src = open(path, encoding="utf-8").read()

# ---- 1. 允许的 GET 路径加上 /search 与 /publish/status ----
old = """        target = urlsplit(self.path)
        if target.scheme or target.netloc or target.fragment or target.path not in ('/health', '/query', '/status'):
            return self.reply(404, {'error': 'not_found'})"""
new = """        target = urlsplit(self.path)
        if target.scheme or target.netloc or target.fragment or target.path not in ('/health', '/query', '/status', '/search', '/publish/status'):
            return self.reply(404, {'error': 'not_found'})"""
assert old in src
src = src.replace(old, new, 1)

# ---- 2. /query 允许可选的 expected_hotel；新增 /search 与 /publish/status 分支 ----
old = """        if target.path == '/query':
            # Canonical single numeric ID only; reject duplicates, percent encodings, arbitrary query keys.
            if not re.fullmatch(r'product_id=[0-9]{1,12}', target.query):
                return self.reply(400, {'error': 'invalid_query'})
            upstream_path = '/query?' + target.query
        else:
            if target.query:
                return self.reply(400, {'error': 'invalid_query'})
            upstream_path = '/status'"""
new = """        if target.path == '/query':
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
            upstream_path = '/status'"""
assert old in src
src = src.replace(old, new, 1)

# ---- 3. /publish/status 也保留上游 HTTP 错误（与 /status 同规则） ----
old = """                # Preserve /status upstream HTTP errors (for example 404).
                # Never forge 200, and do not map those HTTP errors to 502.
                if target.path == '/status' and 400 <= response.status <= 599:"""
new = """                # Preserve /status and /publish/status upstream HTTP errors (for example 404).
                # Never forge 200, and do not map those HTTP errors to 502.
                if target.path in ('/status', '/publish/status') and 400 <= response.status <= 599:"""
assert old in src
src = src.replace(old, new, 1)

# ---- 4. 新增 do_POST：只接两个发布入口，Bearer 认证后转发给上游并注入网关标记 ----
old = """    def unsupported(self):
        self.reply(405, {'error': 'method_not_allowed'})"""
new = """    def do_POST(self):
        hosts = self.headers.get_all('Host', [])
        if len(hosts) != 1 or hosts[0] not in self.server.allowed_hosts:
            return self.reply(400, {'error': 'invalid_host'})
        if self.headers.get_all('Transfer-Encoding') or self.headers.get_all('Expect'):
            return self.reply(400, {'error': 'request_body_not_allowed'})
        if len(self.path) > 1024 or any(ord(c) < 33 or ord(c) > 126 for c in self.path):
            return self.reply(400, {'error': 'invalid_target'})
        target = urlsplit(self.path)
        if target.scheme or target.netloc or target.fragment or target.query:
            return self.reply(404, {'error': 'not_found'})
        if target.path not in ('/publish/wechat', '/publish/wechat/confirm'):
            return self.reply(404, {'error': 'not_found'})
        ctype = self.headers.get_all('Content-Type', [])
        if len(ctype) != 1 or not ctype[0].split(';')[0].strip() == 'application/json':
            return self.reply(400, {'error': 'invalid_content_type'})
        lengths = self.headers.get_all('Content-Length', [])
        if len(lengths) != 1 or not lengths[0].isdigit():
            return self.reply(411, {'error': 'length_required'})
        body_len = int(lengths[0])
        if body_len < 2 or body_len > 8 * 1024 * 1024:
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
        self.reply(405, {'error': 'method_not_allowed'})"""
assert old in src
src = src.replace(old, new, 1)

# ---- 5. 405 的 Allow 加上 POST ----
old = """        if code == 405:
            self.send_header('Allow', 'GET')"""
new = """        if code == 405:
            self.send_header('Allow', 'GET, POST')"""
assert old in src
src = src.replace(old, new, 1)

open(path, "w", encoding="utf-8").write(src)
print("patched proxy OK")
