path = "/root/gogo/query_service.py"
src = open(path, encoding="utf-8").read()

# 1. 引入发布逻辑与线程
old = "from product_check import query_product\nfrom search_product import search_hotels"
new = """from product_check import query_product
from search_product import search_hotels
import threading as _threading
import uuid as _uuid
import json as _json

# 发布任务：内存 + 日志文件（重启后状态可从日志查）
_PUBLISH_LOG = "/root/gogo/publish_jobs.jsonl"
_publish_jobs = {}
_publish_jobs_lock = _threading.Lock()


def _publish_token():
    try:
        with open("/root/gogo/publish_token", encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def _check_publish_token(handler):
    want = _publish_token()
    if not want:
        return False
    got = handler.headers.get("X-Publish-Token", "")
    return got == want


def _log_job(job):
    try:
        with open(_PUBLISH_LOG, "a", encoding="utf-8") as f:
            f.write(_json.dumps(job, ensure_ascii=False) + "\\n")
    except OSError:
        pass


def _run_publish_job(job_id, kind, payload):
    from publish_wechat import publish_draft, submit_draft
    with _publish_jobs_lock:
        job = _publish_jobs.get(job_id)
        if not job:
            return
        job["status"] = "running"
    try:
        if kind == "draft":
            result = submit_draft(
                payload["account"],
                payload["title"],
                payload["content_html"],
                payload["cover_b64"],
                payload.get("author", ""),
                payload.get("digest", ""),
            )
        elif kind == "confirm":
            result = publish_draft(payload["account"], payload["draft_media_id"])
        else:
            raise ValueError("未知任务类型：%s" % kind)
        with _publish_jobs_lock:
            job = _publish_jobs.get(job_id)
            if job:
                job["status"] = "done"
                job["result"] = result
                _log_job(job)
    except Exception as e:
        with _publish_jobs_lock:
            job = _publish_jobs.get(job_id)
            if job:
                job["status"] = "failed"
                job["error"] = str(e)[:500]
                _log_job(job)


def _new_publish_job(kind, payload):
    job_id = "pub-" + _uuid.uuid4().hex[:12]
    job = {"job_id": job_id, "kind": kind, "account": payload.get("account", ""),
           "title": payload.get("title", ""), "status": "queued", "result": None, "error": None}
    with _publish_jobs_lock:
        _publish_jobs[job_id] = job
    t = _threading.Thread(target=_run_publish_job, args=(job_id, kind, payload), daemon=True)
    t.start()
    return job
"""
assert old in src
src = src.replace(old, new, 1)

# 2. 在 /search 分支后、/query 分支前插入发布入口
old = '''        if u.path != "/query":'''
new = '''        if u.path == "/publish/wechat" and self.command == "POST":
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
            for field in ("title", "content_html", "cover_b64"):
                if not payload.get(field):
                    _send(self, 400, {"ok": False, "error": "缺少必填字段：%s" % field})
                    return
            job = _new_publish_job("draft", payload)
            _send(self, 202, {"ok": True, "job_id": job["job_id"], "status": "queued",
                              "check": "/publish/status?job_id=" + job["job_id"],
                              "note": "只存草稿不发表；用户确认后调 /publish/wechat/confirm 发表"})
            return
        if u.path == "/publish/wechat/confirm" and self.command == "POST":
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
            draft_id = (payload.get("draft_media_id") or "").strip()
            if account not in ("qiyu", "gogo") or not draft_id:
                _send(self, 400, {"ok": False, "error": "account 与 draft_media_id 必填"})
                return
            job = _new_publish_job("confirm", payload)
            _send(self, 202, {"ok": True, "job_id": job["job_id"], "status": "queued",
                              "check": "/publish/status?job_id=" + job["job_id"]})
            return
        if u.path == "/publish/status":
            qs = parse_qs(u.query)
            job_id = (qs.get("job_id") or [""])[0].strip()
            if not job_id:
                _send(self, 400, {"ok": False, "error": "job_id 不能为空"})
                return
            with _publish_jobs_lock:
                job = _publish_jobs.get(job_id)
            if not job:
                _send(self, 404, {"ok": False, "error": "找不到任务：%s" % job_id})
                return
            _send(self, 200, {"ok": True, "job": job})
            return
        if u.path != "/query":'''
assert old in src
src = src.replace(old, new, 1)

# 3. 让 POST 也走同一路由（do_GET 内已按 self.command 分流）
old = '''

if __name__ == "__main__":'''
new = '''

    do_POST = do_GET


if __name__ == "__main__":'''
assert old in src
src = src.replace(old, new, 1)

# 4. 根路径说明加上发布入口
old = '''                "search": "/search?hotel=西溪",'''
new = '''                "search": "/search?hotel=西溪",
                "publish_wechat_draft": "POST /publish/wechat",
                "publish_wechat_confirm": "POST /publish/wechat/confirm",
                "publish_status": "/publish/status?job_id=...",'''
assert old in src
src = src.replace(old, new, 1)

open(path, "w", encoding="utf-8").write(src)
print("patched query_service publish OK")
