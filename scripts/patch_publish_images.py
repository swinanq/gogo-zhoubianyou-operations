path = "/root/gogo/publish_wechat.py"
src = open(path, encoding="utf-8").read()

# 1. 增加本地图片上传工具（放在 _process_content_images 之前）
old = "def _process_content_images(token, html):"
new = '''def _upload_local_image(token, filename, data):
    """上传一张本地图片 bytes 为永久素材，返回微信图片 url。"""
    import os
    import tempfile
    if len(data) > 2 * 1024 * 1024:
        raise ValueError("图片超过 2MB：%s" % filename)
    suffix = ".jpg"
    low = filename.lower()
    if low.endswith(".png"):
        suffix = ".png"
    elif low.endswith(".gif"):
        suffix = ".gif"
    fd, path = tempfile.mkstemp(suffix=suffix)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        res = _post_multipart(
            "%s/material/add_material?access_token=%s&type=image" % (API, token), path
        )
        if "url" not in res:
            raise RuntimeError("上传图片失败 %s：%s" % (filename, res))
        return res["url"]
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def _process_content_images(token, html):'''
assert old in src, "anchor 1 missing"
src = src.replace(old, new, 1)

# 2. _process_content_images 支持本地占位 local:文件名
old = '''def _process_content_images(token, html):
    """把正文里的外链图片换成微信素材 url；已是微信域名的不动。"""
    imgs = re.findall(r'<img[^>]+src=["\\']([^"\\']+)["\\']', html, flags=re.I)
    mapping = {}
    for src in dict.fromkeys(imgs):
        if "mmbiz.qpic.cn" in src or src.startswith("data:"):
            continue
        if not src.startswith("http"):
            continue
        mapping[src] = _upload_content_image(token, src)
    for src, new in mapping.items():
        html = html.replace(src, new)
    return html'''
new = '''def _process_content_images(token, html, local_images=None):
    """把正文里的图片换成微信素材 url：
    - local:文件名 占位：从 images 参数里取对应本地图上传后替换；
    - http(s) 外链：下载后上传替换；已是微信域名的不动。"""
    mapping = {}
    if local_images:
        for name, url in local_images.items():
            mapping["local:%s" % name] = url
    imgs = re.findall(r'<img[^>]+src=["\\']([^"\\']+)["\\']', html, flags=re.I)
    for src in dict.fromkeys(imgs):
        if src in mapping:
            continue
        if "mmbiz.qpic.cn" in src or src.startswith("data:"):
            continue
        if not src.startswith("http"):
            continue
        mapping[src] = _upload_content_image(token, src)
    for src, new in mapping.items():
        html = html.replace(src, new)
    left = re.findall(r'local:[A-Za-z0-9_\\-.]+', html)
    if left:
        raise ValueError("正文里有未提供本地图的占位：%s" % sorted(set(left)))
    return html'''
assert old in src, "anchor 2 missing"
src = src.replace(old, new, 1)

# 3. submit_draft 增加 images 参数
old = 'def submit_draft(account, title, content_html, cover_b64, author="", digest=""):'
new = 'def submit_draft(account, title, content_html, cover_b64, author="", digest="", images=None):'
assert old in src, "anchor 3 missing"
src = src.replace(old, new, 1)

# 4. 先处理本地多图，再处理正文
old = '''    import os
    import tempfile
    token = REDACTED"appid"], acct["appsecret"])
    content_html = _process_content_images(token, content_html)'''
new = '''    import os
    import tempfile
    # 本地多图：校验、解码、上传，得到 文件名 -> 微信 url（同名取第一个）
    decoded = {}
    for item in (images or [])[:20]:
        filename = os.path.basename(str(item.get("filename") or ""))
        b64 = item.get("b64") or ""
        if not filename or not b64:
            raise ValueError("images 每一项都要有 filename 和 b64")
        if filename in decoded:
            continue
        try:
            decoded[filename] = base64.b64decode(b64)
        except Exception:
            raise ValueError("图片 base64 解析失败：%s" % filename)
    token = REDACTED"appid"], acct["appsecret"])
    uploaded = {}
    for filename, raw in decoded.items():
        uploaded[filename] = _upload_local_image(token, filename, raw)
    content_html = _process_content_images(token, content_html, uploaded)'''
assert old in src, "anchor 4 missing"
src = src.replace(old, new, 1)

open(path, "w", encoding="utf-8").write(src)
print("patched publish_wechat images OK")
