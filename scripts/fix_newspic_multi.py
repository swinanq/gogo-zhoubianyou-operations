# Patch 1: wechat_publish.py - create_newspic_draft supports multiple images
path = '/root/gogo/wechat_publish.py'
with open(path, encoding='utf-8') as f:
    content = f.read()

old_func = '''def create_newspic_draft(token, title, image_url, author="", digest="", thumb_media_id="", image_media_id=None):
    """创建贴图（newspic）草稿：article_type=newspic。
    关键修正（2026-11-24 实测研究）：newspic 必须用 image_info.image_list[].image_media_id
    传永久素材 media_id，之前用的 image_url + thumb_media_id 结构会被微信报 40007。
    image_media_id 不传时默认用 thumb_media_id（两者应为同一张图的永久素材）。"""
    mid = image_media_id or thumb_media_id
    payload = {"articles": [{
        "title": title,
        "author": author,
        "digest": digest,
        "content": digest or title,
        "content_source_url": "",
        "thumb_media_id": thumb_media_id,
        "need_open_comment": 0,
        "only_fans_can_comment": 0,
        "article_type": "newspic",
        "image_info": {"image_list": [{"image_media_id": mid}]},
    }]}'''

new_func = '''def create_newspic_draft(token, title, image_url, author="", digest="", thumb_media_id="", image_media_id=None, image_media_ids=None):
    """创建贴图（newspic）草稿：article_type=newspic。
    关键修正（2026-11-24 实测研究）：newspic 必须用 image_info.image_list[].image_media_id
    传永久素材 media_id，之前用的 image_url + thumb_media_id 结构会被微信报 40007。
    多图：image_media_ids 为永久素材 media_id 列表（1-20 张，按序），首图兼作封面；
    单图时 image_media_id 或 thumb_media_id 二选一即可。"""
    if image_media_ids:
        mids = list(image_media_ids)
    else:
        mids = [image_media_id or thumb_media_id]
    payload = {"articles": [{
        "title": title,
        "author": author,
        "digest": digest,
        "content": digest or title,
        "content_source_url": "",
        "thumb_media_id": mids[0],
        "need_open_comment": 0,
        "only_fans_can_comment": 0,
        "article_type": "newspic",
        "image_info": {"image_list": [{"image_media_id": m} for m in mids]},
    }]}'''

assert old_func in content, "wechat_publish.py: old func not found"
content = content.replace(old_func, new_func)
with open(path, 'w', encoding='utf-8') as f:
    f.write(content)
print("wechat_publish.py patched for multi-image")

# Patch 2: publish_wechat.py - submit_newspic_draft supports images array
path2 = '/root/gogo/publish_wechat.py'
with open(path2, encoding='utf-8') as f:
    content2 = f.read()

old_func2 = '''def submit_newspic_draft(account, title, image_b64, author="", digest=""):
    """提交一张贴图草稿：一张本地图 -> 上传为永久素材 -> 建 newspic 草稿。
    返回 {"draft_media_id": ...}。发表仍走 publish_draft（freepublish 通用）。"""
    accounts = load_accounts()
    if account not in accounts:
        raise ValueError("未知账号：%s，可用：%s" % (account, ", ".join(accounts.keys())))
    acct = accounts[account]
    if not acct.get("appid") or not acct.get("appsecret"):
        raise ValueError("账号 %s 的 appid/appsecret 未配置" % account)
    if not title or len(title) > 64:
        raise ValueError("标题必填且不超过 64 字")
    try:
        image_bytes = base64.b64decode(image_b64)
    except Exception:
        raise ValueError("贴图 base64 解析失败")
    if len(image_bytes) > 2 * 1024 * 1024:
        raise ValueError("贴图超过 2MB")
token=REDACTED
    uploaded = _upload_local_image_full(token, "newspic.jpg", image_bytes)
    image_url = uploaded["url"]
    draft_id = create_newspic_draft(token, title, image_url, author, digest, uploaded["media_id"], uploaded["media_id"])
    return {"draft_media_id": draft_id, "image_url": image_url}'''

new_func2 = '''def submit_newspic_draft(account, title, image_b64=None, author="", digest="", images=None):
    """提交贴图草稿：单图用 image_b64，多图用 images=[{filename, b64}]（1-20 张，按序）。
    每张图上传为永久素材 -> 建 newspic 草稿。返回 {"draft_media_id": ...}。
    发表仍走 publish_draft（freepublish 通用）。"""
    accounts = load_accounts()
    if account not in accounts:
        raise ValueError("未知账号：%s，可用：%s" % (account, ", ".join(accounts.keys())))
    acct = accounts[account]
    if not acct.get("appid") or not acct.get("appsecret"):
        raise ValueError("账号 %s 的 appid/appsecret 未配置" % account)
    if not title or len(title) > 64:
        raise ValueError("标题必填且不超过 64 字")
    # 归一化为图片列表
    items = []
    if images:
        if len(images) > 20:
            raise ValueError("贴图最多 20 张，当前 %d 张" % len(images))
        for it in images:
            fn = it.get("filename") or "newspic.jpg"
            try:
                data = base64.b64decode(it["b64"])
            except Exception:
                raise ValueError("贴图 %s base64 解析失败" % fn)
            if len(data) > 2 * 1024 * 1024:
                raise ValueError("贴图 %s 超过 2MB" % fn)
            items.append((fn, data))
    elif image_b64:
        try:
            data = base64.b64decode(image_b64)
        except Exception:
            raise ValueError("贴图 base64 解析失败")
        if len(data) > 2 * 1024 * 1024:
            raise ValueError("贴图超过 2MB")
        items.append(("newspic.jpg", data))
    else:
        raise ValueError("须提供 image_b64 或 images")
token=REDACTED
    mids = []
    first_url = ""
    for idx, (fn, data) in enumerate(items):
        uploaded = _upload_local_image_full(token, fn, data)
        mids.append(uploaded["media_id"])
        if idx == 0:
            first_url = uploaded["url"]
    draft_id = create_newspic_draft(token, title, first_url, author, digest, mids[0], mids[0], mids)
    return {"draft_media_id": draft_id, "image_url": first_url, "image_count": len(mids)}'''

assert old_func2 in content2, "publish_wechat.py: old func not found"
content2 = content2.replace(old_func2, new_func2)
with open(path2, 'w', encoding='utf-8') as f:
    f.write(content2)
print("publish_wechat.py patched for multi-image")
