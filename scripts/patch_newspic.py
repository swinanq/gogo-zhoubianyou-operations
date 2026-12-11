# --- 1. wechat_publish.py：新增 create_newspic_draft ---
path = "/root/gogo/wechat_publish.py"
src = open(path, encoding="utf-8").read()
old = '''def freepublish(token, draft_media_id):'''
new = '''def create_newspic_draft(token, title, image_url, author="", digest=""):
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
    }]}
    res = _post_json("%s/draft/add?access_token=%s" % (API, token), payload)
    if "media_id" not in res:
        raise RuntimeError("创建贴图草稿失败：%s" % res)
    return res["media_id"]


def freepublish(token, draft_media_id):'''
assert old in src, "wechat_publish anchor missing"
src = src.replace(old, new, 1)
open(path, "w", encoding="utf-8").write(src)
print("patched wechat_publish create_newspic_draft OK")

# --- 2. publish_wechat.py：新增 submit_newspic_draft ---
path = "/root/gogo/publish_wechat.py"
src = open(path, encoding="utf-8").read()
old = '''def publish_draft(account, draft_media_id, wait_seconds=60):'''
new = '''def submit_newspic_draft(account, title, image_b64, author="", digest=""):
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
    token = REDACTED"appid"], acct["appsecret"])
    image_url = _upload_local_image(token, "newspic.jpg", image_bytes)
    draft_id = create_newspic_draft(token, title, image_url, author, digest)
    return {"draft_media_id": draft_id, "image_url": image_url}


def publish_draft(account, draft_media_id, wait_seconds=60):'''
assert old in src, "publish_wechat anchor missing"
src = src.replace(old, new, 1)
# 导入 create_newspic_draft
old = '''from wechat_publish import (
    create_draft,
    freepublish,
    get_access_token,
    load_accounts,
    publish_status,
    upload_thumb,
)'''
new = '''from wechat_publish import (
    create_draft,
    create_newspic_draft,
    freepublish,
    get_access_token,
    load_accounts,
    publish_status,
    upload_thumb,
)'''
assert old in src, "publish_wechat import anchor missing"
src = src.replace(old, new, 1)
open(path, "w", encoding="utf-8").write(src)
print("patched publish_wechat submit_newspic_draft OK")

# --- 3. query_service.py：新增 /publish/wechat/newspic 入口 ---
path = "/root/gogo/query_service.py"
src = open(path, encoding="utf-8").read()
old = '''def _run_publish_job(job_id, kind, payload):
    from publish_wechat import publish_draft, submit_draft'''
new = '''def _run_publish_job(job_id, kind, payload):
    from publish_wechat import publish_draft, submit_draft, submit_newspic_draft'''
assert old in src, "query_service import anchor missing"
src = src.replace(old, new, 1)
old = '''        elif kind == "confirm":
            result = publish_draft(payload["account"], payload["draft_media_id"])'''
new = '''        elif kind == "newspic":
            result = submit_newspic_draft(
                payload["account"],
                payload["title"],
                payload["image_b64"],
                payload.get("author", ""),
                payload.get("digest", ""),
            )
        elif kind == "confirm":
            result = publish_draft(payload["account"], payload["draft_media_id"])'''
assert old in src, "query_service kind anchor missing"
src = src.replace(old, new, 1)
old = '''        if u.path == "/publish/wechat/confirm" and self.command == "POST":'''
new = '''        if u.path == "/publish/wechat/newspic" and self.command == "POST":
            if not _check_publish_token(self):
                _send(self, 403, {"ok": False, "error": "token 无效或未配置"})
                return
            try:
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) if length > 0 else b"{}"
                payload = _json.loads(raw.decode("utf-8"))
            except Exception as e:
                _send(self, 400, {"ok": False, "error": "JSON 解析失败：%s" % e})
                return
            account = (payload.get("account") or "").strip()
            if account not in ("qiyu", "gogo"):
                _send(self, 400, {"ok": False, "error": "account 只能是 qiyu 或 gogo"})
                return
            for field in ("title", "image_b64"):
                if not payload.get(field):
                    _send(self, 400, {"ok": False, "error": "缺少必填字段：%s" % field})
                    return
            job = _new_publish_job("newspic", payload)
            _send(self, 202, {"ok": True, "job_id": job["job_id"], "status": "queued",
                              "check": "/publish/status?job_id=" + job["job_id"],
                              "note": "贴图草稿；用户确认后调 /publish/wechat/confirm 发表"})
            return
        if u.path == "/publish/wechat/confirm" and self.command == "POST":'''
assert old in src, "query_service route anchor missing"
src = src.replace(old, new, 1)
# 首页入口列表加上 newspic
old = '''                "publish_wechat_draft": "POST /publish/wechat",'''
new = '''                "publish_wechat_draft": "POST /publish/wechat",
                "publish_wechat_newspic": "POST /publish/wechat/newspic",'''
assert old in src, "query_service index anchor missing"
src = src.replace(old, new, 1)
open(path, "w", encoding="utf-8").write(src)
print("patched query_service newspic route OK")

# --- 4. proxy.py：HTTPS 网关放行 /publish/wechat/newspic ---
path = "/root/gogo-tls-production/proxy.py"
src = open(path, encoding="utf-8").read()
old = '''        if target.path not in ('/publish/wechat', '/publish/wechat/confirm'):
            return self.reply(404, {'error': 'not_found'})'''
new = '''        if target.path not in ('/publish/wechat', '/publish/wechat/confirm', '/publish/wechat/newspic'):
            return self.reply(404, {'error': 'not_found'})'''
assert old in src, "proxy anchor missing"
src = src.replace(old, new, 1)
open(path, "w", encoding="utf-8").write(src)
print("patched proxy newspic path OK")
