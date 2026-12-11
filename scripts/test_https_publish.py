#!/usr/bin/env python3
"""HTTPS 全链路测试：query/search/发布多图草稿（Bearer 认证），验证后删草稿。"""
import base64
import io
import json
import subprocess
import time
import urllib.request
import urllib.error
from PIL import Image, ImageDraw

HOST = "111.230.136.47"
SSH = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=6",
       "-o", "UserKnownHostsFile=/home/hatch/.ssh/known_hosts",
       "-o", "StrictHostKeyChecking=no", "-i", "/home/hatch/.ssh/id_ed25519",
       "root@111.230.136.47"]

bearer = subprocess.check_output(SSH + ["cat /root/gogo-tls-production/secrets/client-primary.token"]).decode().strip()
pubtoken = REDACTED + ["cat /root/gogo/publish_token"]).decode().strip()
print("bearer 长度：%d，publish token 长度：%d" % (len(bearer), len(pubtoken)))

def https_get(path, auth=True):
    req = urllib.request.Request("https://%s%s" % (HOST, path))
    if auth:
        req.add_header("Authorization", "Bearer " + bearer)
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())

def https_post(path, payload, auth=True):
    req = urllib.request.Request(
        "https://%s%s" % (HOST, path),
        data=json.dumps(payload, ensure_ascii=False).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    if auth:
        req.add_header("Authorization", "Bearer " + bearer)
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())

def poll_status(job_id, base="https"):
    for _ in range(15):
        time.sleep(5)
        code, st = https_get("/publish/status?job_id=" + job_id) if base == "https" else (None, None)
        job = st.get("job", {})
        print("  状态：%s" % job.get("status"))
        if job.get("status") == "done":
            return job.get("result")
        if job.get("status") == "failed":
            print("  失败：%s" % job.get("error"))
            return None
    return None

def make_img(text, color):
    img = Image.new("RGB", (900, 500), color)
    d = ImageDraw.Draw(img)
    d.text((350, 240), text, fill=(255, 255, 255))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return base64.b64encode(buf.getvalue()).decode()

cover = make_img("COVER", (0, 128, 128))
img1 = make_img("IMG1", (128, 0, 0))
img2 = make_img("IMG2", (0, 0, 128))

print("--- HTTPS /query 有 Bearer ---")
code, body = https_get("/query?product_id=45214230")
print(code, "price:", body.get("price"), "hotel:", body.get("hotel"))

print("--- HTTPS /query expected_hotel ---")
code, body = https_get("/query?product_id=45214230&expected_hotel=%E5%8D%97%E6%B2%99%E8%8A%B1%E5%9B%AD%E9%85%92%E5%BA%97")
print(code, "ok:", body.get("ok"), "price:", body.get("price"))

print("--- HTTPS /search 有 Bearer ---")
code, body = https_get("/search?hotel=%E8%A5%BF%E6%BA%AA")
print(code, "count:", body.get("count"))

print("--- HTTPS POST 无 Bearer（应 401）---")
code, body = https_post("/publish/wechat", {"account": "qiyu", "title": "x", "content_html": "<p>x</p>", "cover_b64": cover}, auth=False)
print(code, body)

print("--- HTTPS POST 多图草稿 ---")
code, body = https_post("/publish/wechat", {
    "account": "qiyu",
    "title": "【测试】HTTPS 多图草稿",
    "content_html": "<p>第一张图：</p><p><img src=\"local:xixi1.jpg\"></p><p>第二张图：</p><p><img src=\"local:xixi2.jpg\"></p>",
    "cover_b64": cover,
    "images": [
        {"filename": "xixi1.jpg", "b64": img1},
        {"filename": "xixi2.jpg", "b64": img2},
    ],
    "author": "测试",
    "digest": "HTTPS 多图测试草稿",
}, auth=True)
print(code, body)
job_id = body.get("job_id")
result = poll_status(job_id) if job_id else None
draft_id = (result or {}).get("draft_media_id")
print("HTTPS 草稿 media_id：%s" % draft_id)
print("DRAFT_ID=%s" % draft_id)
