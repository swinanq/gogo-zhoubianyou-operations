#!/usr/bin/env python3
"""给 query_service.py 加抖音扫码页：GET /douyin_qr（自动刷新页面）与 GET /douyin_qr.png（最新码图）。"""
import sys

SRC = "/root/gogo/query_service.py"

ROUTE_ANCHOR = '''        if u.path == "/health":
            _send(self, 200, {"status": "ok", "time": _now()})
            return
'''

ROUTE_INSERT = ROUTE_ANCHOR + '''        if u.path == "/douyin_qr":
            _serve_douyin_qr_page(self)
            return
        if u.path == "/douyin_qr.png":
            _serve_douyin_qr_png(self)
            return
'''

HELPERS = '''
_QR_DIR = "/root/gogo/sau/cookies"


def _latest_douyin_qr():
    try:
        names = [n for n in os.listdir(_QR_DIR)
                 if n.startswith("douyin_gogo_login_qrcode_") and n.endswith(".png")]
    except OSError:
        return None
    if not names:
        return None
    names.sort()
    return os.path.join(_QR_DIR, names[-1])


def _serve_douyin_qr_png(handler):
    p = _latest_douyin_qr()
    if not p:
        handler.send_response(404)
        handler.send_header("Content-Type", "text/plain; charset=utf-8")
        handler.end_headers()
        handler.wfile.write("no QR yet".encode("utf-8"))
        return
    try:
        mtime = os.path.getmtime(p)
        with open(p, "rb") as f:
            data = f.read()
    except OSError:
        handler.send_response(404)
        handler.send_header("Content-Type", "text/plain; charset=utf-8")
        handler.end_headers()
        handler.wfile.write("no QR yet".encode("utf-8"))
        return
    age = int(time.time() - mtime)
    if age > 90:
        handler.send_response(404)
        handler.send_header("Content-Type", "text/plain; charset=utf-8")
        handler.end_headers()
        handler.wfile.write("QR expired".encode("utf-8"))
        return
    gen = datetime.fromtimestamp(mtime).strftime("%H:%M:%S")
    handler.send_response(200)
    handler.send_header("Content-Type", "image/png")
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("X-QR-Generated", gen)
    handler.send_header("X-QR-Age", str(age))
    handler.send_header("Content-Length", str(len(data)))
    handler.end_headers()
    handler.wfile.write(data)


_QR_PAGE = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>抖音扫码登录</title>
<style>body{font-family:sans-serif;text-align:center;padding:20px}
img{width:420px;height:420px;border:1px solid #ccc}
#st{font-size:22px;margin:16px}</style></head><body>
<h2>抖音扫码登录 · GoGo旅行团</h2>
<div id="st">暂无登录码，等 Muse 开始登录…</div>
<img id="qr" src="/douyin_qr.png" style="display:none">
<script>
function tick(){
  var img=document.getElementById('qr');
  var st=document.getElementById('st');
  fetch('/douyin_qr.png?t='+Date.now(),{cache:'no-store'}).then(function(r){
    if(r.status===200){return r.blob().then(function(b){
      img.src=URL.createObjectURL(b); img.style.display='inline';
      var gen=r.headers.get('X-QR-Generated')||'';
      var age=r.headers.get('X-QR-Age')||'';
      st.textContent='码已生成 '+gen+'（已过 '+age+' 秒，60 秒过期，马上扫）';
      st.style.color='red';
    });}
    img.style.display='none';
    st.textContent='暂无登录码，等 Muse 开始登录…';
    st.style.color='#666';
  }).catch(function(){ st.textContent='连接服务器失败，稍后再试'; });
}
tick(); setInterval(tick, 2000);
</script>
</body></html>
"""


def _serve_douyin_qr_page(handler):
    data = _QR_PAGE.encode("utf-8")
    handler.send_response(200)
    handler.send_header("Content-Type", "text/html; charset=utf-8")
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("Content-Length", str(len(data)))
    handler.end_headers()
    handler.wfile.write(data)


'''

with open(SRC, encoding="utf-8") as f:
    src = f.read()

if "/douyin_qr" in src:
    print("ALREADY_PATCHED")
    sys.exit(0)

if ROUTE_ANCHOR not in src:
    print("ANCHOR_NOT_FOUND")
    sys.exit(1)

src = src.replace(ROUTE_ANCHOR, ROUTE_INSERT, 1)

marker = "class Handler(BaseHTTPRequestHandler):"
if marker not in src:
    print("HANDLER_NOT_FOUND")
    sys.exit(1)
src = src.replace(marker, HELPERS + marker, 1)

with open(SRC, "w", encoding="utf-8") as f:
    f.write(src)
print("PATCHED")
