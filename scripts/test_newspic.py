#!/usr/bin/env python3
"""HTTPS 贴图（newspic）端到端测试：建贴图草稿 -> 查状态 -> 删草稿。"""
import base64, io, json, subprocess, time, urllib.request, urllib.error
from PIL import Image, ImageDraw
HOST = "111.230.136.47"
SSH = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=6",
       "-o", "UserKnownHostsFile=/home/hatch/.ssh/known_hosts",
       "-o", "StrictHostKeyChecking=no", "-i", "/home/hatch/.ssh/id_ed25519",
       "root@111.230.136.47"]
bearer = subprocess.check_output(SSH + ["cat /root/gogo-tls-production/secrets/client-primary.token"]).decode().strip()

def https_post(path, payload, auth=True):
    req = urllib.request.Request("https://%s%s" % (HOST, path),
        data=json.dumps(payload, ensure_ascii=False).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    if auth:
        req.add_header("Authorization", "Bearer " + bearer)
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())

def https_get(path):
    req = urllib.request.Request("https://%s%s" % (HOST, path))
    req.add_header("Authorization", "Bearer " + bearer)
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())

# 做一张竖版海报式测试图（1080x1440 贴图常用比例）
img = Image.new("RGB", (1080, 1440), (0, 100, 100))
d = ImageDraw.Draw(img)
d.text((400, 700), "TEST NEWSPIC", fill=(255, 255, 255))
buf = io.BytesIO()
img.save(buf, format="JPEG", quality=85)
print("测试图大小：%.1f KB" % (len(buf.getvalue()) / 1024))
image_b64 = base64.b64encode(buf.getvalue()).decode()

print("--- HTTPS POST /publish/wechat/newspic ---")
code, body = https_post("/publish/wechat/newspic", {
    "account": "qiyu",
    "title": "【测试】贴图草稿",
    "image_b64": image_b64,
    "author": "测试",
    "digest": "贴图测试草稿",
})
print(code, body)
job_id = body.get("job_id")
draft_id = None
if job_id:
    for _ in range(15):
        time.sleep(5)
        _, st = https_get("/publish/status?job_id=" + job_id)
        job = st.get("job", {})
        print("  状态：%s" % job.get("status"))
        if job.get("status") == "done":
            draft_id = job.get("result", {}).get("draft_media_id")
            print("  image_url：%s" % job.get("result", {}).get("image_url"))
            break
        if job.get("status") == "failed":
            print("  失败：%s" % job.get("error"))
            break
print("贴图草稿 media_id：%s" % draft_id)
print("DRAFT_ID=%s" % draft_id)
