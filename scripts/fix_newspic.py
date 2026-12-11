import re

# Fix wechat_publish.py: create_newspic_draft to use image_info structure
path = '/root/gogo/wechat_publish.py'
with open(path, encoding='utf-8') as f:
    content = f.read()

old_func = '''def create_newspic_draft(token, title, image_url, author="", digest="", thumb_media_id=""):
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

new_func = '''def create_newspic_draft(token, title, image_url, author="", digest="", thumb_media_id="", image_media_id=None):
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

assert old_func in content, "wechat_publish.py: old create_newspic_draft not found"
content = content.replace(old_func, new_func)
with open(path, 'w', encoding='utf-8') as f:
    f.write(content)
print("wechat_publish.py patched")

# Fix publish_wechat.py: submit_newspic_draft to pass image_media_id
path2 = '/root/gogo/publish_wechat.py'
with open(path2, encoding='utf-8') as f:
    content2 = f.read()

old_call = '''    draft_id = create_newspic_draft(token, title, image_url, author, digest, uploaded["media_id"])'''
new_call = '''    draft_id = create_newspic_draft(token, title, image_url, author, digest, uploaded["media_id"], uploaded["media_id"])'''
assert old_call in content2, "publish_wechat.py: old create_newspic_draft call not found"
content2 = content2.replace(old_call, new_call)
with open(path2, 'w', encoding='utf-8') as f:
    f.write(content2)
print("publish_wechat.py patched")
