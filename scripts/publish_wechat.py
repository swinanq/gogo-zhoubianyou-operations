#!/usr/bin/env python3
"""微信公众号发布逻辑（供常驻服务调用）。

两步走：先存草稿，用户确认后再发表。
  submit_draft(...) -> draft_media_id
  publish_draft(...) -> {"publish_id": ..., "status": ..., "article_id": ...}
正文里的 <img src="http..."> 会先下载、上传为微信永久素材，再把 src 换成微信返回的 url。
封面图传 base64（jpg/png，<2MB）。
"""
import base64
import json
import re
import time
import urllib.request

from wechat_publish import (
    create_draft,
    freepublish,
    get_access_token,
    load_accounts,
    publish_status,
    upload_thumb,
)

API = "https://api.weixin.qq.com/cgi-bin"


def _download(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _upload_content_image(token, url):
    """下载正文图片并上传为永久素材，返回微信图片 url。"""
    import os
    import tempfile
    data = _download(url)
    if len(data) > 2 * 1024 * 1024:
        raise ValueError("正文图片超过 2MB：%s" % url[:80])
    suffix = ".jpg"
    low = url.lower()
    if ".png" in low:
        suffix = ".png"
    elif ".gif" in low:
        suffix = ".gif"
    fd, path = tempfile.mkstemp(suffix=suffix)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        res = _post_multipart(
            "%s/material/add_material?access_token=%s&type=image" % (API, token), path
        )
        if "url" not in res:
            raise RuntimeError("上传正文图片失败：%s" % res)
        return res["url"]
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def _post_multipart(url, file_path, field="media"):
    import mimetypes
    import uuid
    boundary = uuid.uuid4().hex
    filename = os.path.basename(file_path)
    ctype = mimetypes.guess_type(filename)[0] or "image/jpeg"
    body = b""
    body += ("--%s\r\n" % boundary).encode()
    body += ('Content-Disposition: form-data; name="%s"; filename="%s"\r\n' % (field, filename)).encode()
    body += ("Content-Type: %s\r\n\r\n" % ctype).encode()
    with open(file_path, "rb") as f:
        body += f.read()
    body += ("\r\n--%s--\r\n" % boundary).encode()
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "multipart/form-data; boundary=%s" % boundary})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode("utf-8"))


def _process_content_images(token, html):
    """把正文里的外链图片换成微信素材 url；已是微信域名的不动。"""
    imgs = re.findall(r'<img[^>]+src=["\']([^"\']+)["\']', html, flags=re.I)
    mapping = {}
    for src in dict.fromkeys(imgs):
        if "mmbiz.qpic.cn" in src or src.startswith("data:"):
            continue
        if not src.startswith("http"):
            continue
        mapping[src] = _upload_content_image(token, src)
    for src, new in mapping.items():
        html = html.replace(src, new)
    return html


def submit_draft(account, title, content_html, cover_b64, author="", digest=""):
    accounts = load_accounts()
    if account not in accounts:
        raise ValueError("未知账号：%s，可用：%s" % (account, ", ".join(accounts.keys())))
    acct = accounts[account]
    if not acct.get("appid") or not acct.get("appsecret"):
        raise ValueError("账号 %s 的 appid/appsecret 未配置" % account)
    if not title or len(title) > 64:
        raise ValueError("标题必填且不超过 64 字")
    if not content_html:
        raise ValueError("正文内容不能为空")
    try:
        cover_bytes = base64.b64decode(cover_b64)
    except Exception:
        raise ValueError("封面图 base64 解析失败")
    if len(cover_bytes) > 2 * 1024 * 1024:
        raise ValueError("封面图超过 2MB")
    import os
    import tempfile
    token = REDACTED"appid"], acct["appsecret"])
    content_html = _process_content_images(token, content_html)
    fd, cover_path = tempfile.mkstemp(suffix=".jpg")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(cover_bytes)
        thumb_id = upload_thumb(token, cover_path)
    finally:
        try:
            os.unlink(cover_path)
        except OSError:
            pass
    draft_id = create_draft(token, title, content_html, thumb_id, author, digest)
    return {"draft_media_id": draft_id, "thumb_media_id": thumb_id}


def publish_draft(account, draft_media_id, wait_seconds=60):
    accounts = load_accounts()
    if account not in accounts:
        raise ValueError("未知账号：%s" % account)
    acct = accounts[account]
    if not acct.get("appid") or not acct.get("appsecret"):
        raise ValueError("账号 %s 的 appid/appsecret 未配置" % account)
    if not draft_media_id:
        raise ValueError("draft_media_id 不能为空")
    token = REDACTED"appid"], acct["appsecret"])
    publish_id = freepublish(token, draft_media_id)
    deadline = time.time() + wait_seconds
    last = {}
    while time.time() < deadline:
        time.sleep(5)
        last = publish_status(token, publish_id)
        status = last.get("publish_status")
        if status == 0:
            return {"publish_id": publish_id, "status": "success", "article_id": last.get("article_id")}
        if status == 2:
            return {"publish_id": publish_id, "status": "failed", "detail": last}
    return {"publish_id": publish_id, "status": "publishing", "detail": last}
