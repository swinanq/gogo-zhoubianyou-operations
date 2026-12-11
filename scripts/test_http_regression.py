#!/usr/bin/env python3
"""回归：HTTP 直连 + X-Publish-Token 仍可建草稿；随后删除两个测试草稿。"""
import base64, io, json, subprocess, time, urllib.request, urllib.error
from PIL import Image, ImageDraw
HOST = "111.230.136.47"
SSH = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=6",
       "-o", "UserKnownHostsFile=/home/hatch/.ssh/known_hosts",
       "-o", "StrictHostKeyChecking=no", "-i", "/home/hatch/.ssh/id_ed25519",
       "root@111.230.136.47"]
pubtoken = REDACTED + ["cat /root/gogo/publish_token"]).decode().strip()
def http_post(path, payload, token=None):
    req = urllib.request.Request("http://%s%s" % (HOST, path),
        data=json.dumps(payload, ensure_ascii=False).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    if token:
        req.add_header("X-Publish-Token", token)
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())
def http_get(path, token=None):
    req = urllib.request.Request("http://%s%s" % (HOST, path))
    if token:
        req.add_header("X-Publish-Token", token)
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())
img = Image.new("RGB", (900, 500), (0, 128, 128))
buf = io.BytesIO(); img.save(buf, format="JPEG")
cover = base64.b64encode(buf.getvalue()).decode()
print("--- HTTP POST 无 token（应 403）---")
print(http_post("/publish/wechat", {"account": "qiyu", "title": "x", "content_html": "<p>x</p>", "cover_b64": cover}))
print("--- HTTP POST 带 X-Publish-Token ---")
code, body = http_post("/publish/wechat", {
    "account": "qiyu", "title": "【测试】HTTP 回归草稿",
    "content_html": "<p>回归测试</p>", "cover_b64": cover}, token=pubtoken)
print(code, body)
job_id = body.get("job_id")
draft2 = None
if job_id:
    for _ in range(15):
        time.sleep(5)
        _, st = http_get("/publish/status?job_id=" + job_id, token=pubtoken)
        job = st.get("job", {})
        print("  状态：%s" % job.get("status"))
        if job.get("status") == "done":
            draft2 = job.get("result", {}).get("draft_media_id")
            break
        if job.get("status") == "failed":
            print("  失败：%s" % job.get("error"))
            break
print("HTTP 草稿 media_id：%s" % draft2)
print("DRAFT2=%s" % draft2)
