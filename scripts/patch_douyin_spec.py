path = "/root/gogo/douyin_publish.py"
src = open(path, encoding="utf-8").read()
old_doc = '''"""抖音服务器发布模块（Playwright 浏览器自动化，走创作者中心）。
登录态复用 /root/gogo/douyin/profile（扫码登录后持久保存）。
支持：多图图文、视频；素材/标题/正文/封面一次提交。
去重保护：同一标题+同一批素材（SHA256）已发过即拒绝，不重复发。
遇验证码/账号限制即停，不自动反复尝试。"""'''
new_doc = '''"""抖音服务器发布模块（Playwright 浏览器自动化，走创作者中心）。
登录态复用 /root/gogo/douyin/profile（扫码登录后持久保存）。
规格（用户 2026-11-21 19:05 定）：
  支持图文和视频上传、封面、标题正文、话题、平台可用配乐；
  发布前查重，发布后返回作品编号、链接和状态；遇到验证码或封禁就停。
注意：配乐（平台可用音乐）只是规格要求，尚未确认可用、没有跑通过，
不能当成音乐功能已经跑通；需实测验证后才能算确认。
去重保护：同一标题+同一批素材（SHA256）已发过即拒绝，不重复发。
遇验证码/账号限制即停，不自动反复尝试。"""'''
assert old_doc in src, "doc anchor missing"
src = src.replace(old_doc, new_doc, 1)
old_job = '''    """job: {"kind": "image"|"video", "title": str, "description": str,
             "images": [{"filename": str, "b64": str}], "video": {"filename": str, "b64": str},
             "cover_b64": str|None, "fingerprint": str}
    返回 {"work_id": str, "link": str}；失败抛错。
    注意：发布页的 DOM 选择器需在登录后实测补齐（见 fill_publish_page）。"""'''
new_job = '''    """job: {"kind": "image"|"video", "title": str, "description": str,
             "images": [{"filename": str, "b64": str}], "video": {"filename": str, "b64": str},
             "cover_b64": str|None, "topics": [str], "music": str|None,
             "fingerprint": str}
    返回 {"work_id": str, "link": str, "status": str}；失败抛错。
    topics: 话题标签（不带 #）；music: 平台配乐名称或 ID（未验证，不保证可用）。
    注意：发布页的 DOM 选择器需在登录后实测补齐（见 fill_publish_page）。"""'''
assert old_job in src, "job anchor missing"
src = src.replace(old_job, new_job, 1)
old_fill = '''def fill_publish_page(page, kind, title, description, files, cover_b64):
    """在创作者中心完成一次发布。TODO：登录后实测发布页 DOM 再补齐选择器。"""
    raise NotImplementedError("发布页 DOM 选择器待登录后实测补齐")'''
new_fill = '''def fill_publish_page(page, kind, title, description, files, cover_b64, topics=None, music=None):
    """在创作者中心完成一次发布。
    topics: 话题标签列表；music: 平台配乐（未验证，需实测）。
    TODO：登录后实测发布页 DOM 再补齐选择器。"""
    raise NotImplementedError("发布页 DOM 选择器待登录后实测补齐")'''
assert old_fill in src, "fill anchor missing"
src = src.replace(old_fill, new_fill, 1)
old_call = '''            result = fill_publish_page(page, kind, title, job.get("description", ""), files, job.get("cover_b64"))'''
new_call = '''            result = fill_publish_page(page, kind, title, job.get("description", ""), files, job.get("cover_b64"), job.get("topics"), job.get("music"))'''
assert old_call in src, "call anchor missing"
src = src.replace(old_call, new_call, 1)
open(path, "w", encoding="utf-8").write(src)
print("spec patch OK")
