# --- 1. wechat_publish.py：create_newspic_draft 增加 thumb_media_id ---
path = "/root/gogo/wechat_publish.py"
src = open(path, encoding="utf-8").read()
old = '''def create_newspic_draft(token, title, image_url, author="", digest=""):
    """创建贴图（newspic）草稿：article_type=newspic，image_url 为素材图片链接。
    贴图没有正文 HTML 和封面 thumb，只有一张图 + 标题。"""
    payload = {"articles": [{
        "title": title,
        "author": author,
        "digest": digest,
        "content": "",
        "content_source_url": "",
        "need_open_comment": 0,
        "only_fans_can_comment": 0,
        "article_type": "newspic",
        "image_url": image_url,
    }]}'''
new = '''def create_newspic_draft(token, title, image_url, author="", digest="", thumb_media_id=""):
    """创建贴图（newspic）草稿：article_type=newspic，image_url 为素材图片链接。
    贴图没有正文 HTML；thumb_media_id 仍必填（用同一张图的素材 media_id）。"""
    payload = {"articles": [{
        "title": title,
        "author": author,
        "digest": digest,
        "content": "",
        "content_source_url": "",
        "thumb_media_id": thumb_media_id,
        "need_open_comment": 0,
        "only_fans_can_comment": 0,
        "article_type": "newspic",
        "image_url": image_url,
    }]}'''
assert old in src, "wechat_publish anchor missing"
src = src.replace(old, new, 1)
open(path, "w", encoding="utf-8").write(src)
print("patched create_newspic_draft thumb OK")

# --- 2. publish_wechat.py：_upload_local_image_full + submit_newspic_draft 用 media_id 做 thumb ---
path = "/root/gogo/publish_wechat.py"
src = open(path, encoding="utf-8").read()
old = '''def _upload_local_image(token, filename, data):
    """上传一张本地图片 bytes 为永久素材，返回微信图片 url。"""'''
new = '''def _upload_local_image_full(token, filename, data):
    """上传一张本地图片 bytes 为永久素材，返回完整结果 {media_id, url}。"""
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
        if "url" not in res or "media_id" not in res:
            raise RuntimeError("上传图片失败 %s：%s" % (filename, res))
        return res
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def _upload_local_image(token, filename, data):
    """上传一张本地图片 bytes 为永久素材，返回微信图片 url。"""'''
assert old in src, "publish_wechat anchor missing"
src = src.replace(old, new, 1)
old = '''    token = get_access_token(acct["appid"], acct["appsecret"])
    image_url = _upload_local_image(token, "newspic.jpg", image_bytes)
    draft_id = create_newspic_draft(token, title, image_url, author, digest)
    return {"draft_media_id": draft_id, "image_url": image_url}'''
new = '''    token = get_access_token(acct["appid"], acct["appsecret"])
    uploaded = _upload_local_image_full(token, "newspic.jpg", image_bytes)
    image_url = uploaded["url"]
    draft_id = create_newspic_draft(token, title, image_url, author, digest, uploaded["media_id"])
    return {"draft_media_id": draft_id, "image_url": image_url}'''
assert old in src, "submit_newspic anchor missing"
src = src.replace(old, new, 1)
open(path, "w", encoding="utf-8").write(src)
print("patched submit_newspic thumb OK")
