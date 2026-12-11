#!/usr/bin/env python3
"""测试服务器发布入口：建一个测试草稿，验证后删掉。"""
import base64
import io
import json
import subprocess
import time
import urllib.request
import urllib.error
from PIL import Image, ImageDraw

SERVER = "111.230.136.47"

img = Image.new("RGB", (900, 500), (0, 128, 128))
d = ImageDraw.Draw(img)
d.text((350, 240), "TEST DRAFT - DELETE ME", fill=(255, 255, 255))
buf = io.BytesIO()
img.save(buf, format="JPEG")
cover_b64 = base64.b64encode(buf.getvalue()).decode()

token = REDACTED
    "ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=6",
    "-o", "UserKnownHostsFile=/home/hatch/.ssh/known_hosts",
    "-o", "StrictHostKeyChecking=no", "-i", "/home/hatch/.ssh/id_ed25519",
    "root@111.230.136.47", "cat /root/gogo/publish_token",
]).decode().strip()
print("token 长度：%d" % len(token))

def post(path, payload, use_token):
    headers = {"Content-Type": "application/json"}
    if use_token:
        headers["X-Publish-Token"] = token
    req = urllib.request.Request(
        "http://%s%s" % (SERVER, path),
        data=json.dumps(payload, ensure_ascii=False).encode(),
        headers=headers, method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())

code, body = post("/publish/wechat",
    {"account": "qiyu", "title": "x", "content_html": "<p>x</p>", "cover_b64": cover_b64},
    use_token=False)
print("无 token：%s %s" % (code, body))

code, body = post("/publish/wechat", {
    "account": "qiyu",
    "title": "【测试】服务器发布入口测试草稿",
    "content_html": "<p>这是一条服务器发布入口测试草稿，验证后删除，不对外发布。</p>",
    "cover_b64": cover_b64,
    "author": "测试",
    "digest": "测试草稿",
}, use_token=True)
print("建草稿：%s %s" % (code, body))
job_id = body.get("job_id")
assert job_id, "没有拿到 job_id"

draft_id = None
for _ in range(12):
    time.sleep(5)
    with urllib.request.urlopen("http://%s/publish/status?job_id=%s" % (SERVER, job_id), timeout=30) as r:
        st = json.loads(r.read().decode())
    job = st.get("job", {})
    print("状态：%s" % job.get("status"))
    if job.get("status") == "done":
        draft_id = (job.get("result") or {}).get("draft_media_id")
        print("草稿 media_id：%s" % draft_id)
        break
    if job.get("status") == "failed":
        print("失败：%s" % job.get("error"))
        break
print("DRAFT_ID=%s" % draft_id)
