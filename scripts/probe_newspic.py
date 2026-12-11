#!/usr/bin/env python3
"""直接探测：贴图草稿到底要什么样的 thumb_media_id / image_url。"""
import base64, io, json, subprocess, sys
from PIL import Image, ImageDraw
sys.path.insert(0, "/root/gogo")
SSH = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=6",
       "-o", "UserKnownHostsFile=/home/hatch/.ssh/known_hosts",
       "-o", "StrictHostKeyChecking=no", "-i", "/home/hatch/.ssh/id_ed25519",
       "root@111.230.136.47"]
# 在服务器上跑探测，拿到 appid/appsecret 与 token
code = '''
import json, io, base64, sys
sys.path.insert(0, "/root/gogo")
from wechat_publish import load_accounts, get_access_token, _post_multipart, _post_json, API
from PIL import Image, ImageDraw
img = Image.new("RGB", (1080, 1440), (0, 100, 100))
d = ImageDraw.Draw(img); d.text((400, 700), "PROBE", fill=(255,255,255))
img.save("/tmp/probe.jpg", format="JPEG", quality=85)
acct = load_accounts()["qiyu"]
token = REDACTED"appid"], acct["appsecret"])
# A: type=image
r_img = _post_multipart("%s/material/add_material?access_token=%s&type=image" % (API, token), "/tmp/probe.jpg")
print("IMAGE_UPLOAD:", json.dumps(r_img, ensure_ascii=False))
# B: type=thumb
r_thumb = _post_multipart("%s/material/add_material?access_token=%s&type=thumb" % (API, token), "/tmp/probe.jpg")
print("THUMB_UPLOAD:", json.dumps(r_thumb, ensure_ascii=False))
img_url = r_img.get("url", "")
img_mid = r_img.get("media_id", "")
thumb_mid = r_thumb.get("media_id", "")
# 尝试 1：thumb_media_id 用 type=thumb 的 media_id
p1 = {"articles": [{"title": "probe1", "author": "", "digest": "", "content": "",
  "content_source_url": "", "thumb_media_id": thumb_mid, "need_open_comment": 0,
  "only_fans_can_comment": 0, "article_type": "newspic", "image_url": img_url}]}
print("TRY1 thumb=thumb-type:", json.dumps(_post_json("%s/draft/add?access_token=%s" % (API, token), p1), ensure_ascii=False))
# 尝试 2：thumb_media_id 用 type=image 的 media_id（已失败过，再确认）
p2 = {"articles": [{"title": "probe2", "author": "", "digest": "", "content": "",
  "content_source_url": "", "thumb_media_id": img_mid, "need_open_comment": 0,
  "only_fans_can_comment": 0, "article_type": "newspic", "image_url": img_url}]}
print("TRY2 thumb=image-type:", json.dumps(_post_json("%s/draft/add?access_token=%s" % (API, token), p2), ensure_ascii=False))
'''
open("/tmp/probe_code.py", "w").write(code)
out = subprocess.run(SSH + ["python3 /tmp/probe_code.py"], capture_output=True, text=True, timeout=120)
print(out.stdout)
print(out.stderr[-500:] if out.stderr else "")
