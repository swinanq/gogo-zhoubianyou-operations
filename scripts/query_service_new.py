#!/usr/bin/env python3
"""GoGo 自我游查价/查房态常驻查询服务。

监听 0.0.0.0:80（轻量防火墙已放行 80，8080 被 OKX 代理 sing-box 占用，不能用）。
入口：
  GET /query?product_id=45214230   查单个产品，返回 JSON（价格/套餐/有效期/地址/房态）
  GET /health                      健康检查
  GET /                            使用说明

实现：标准库 ThreadingHTTPServer；每次查询复用 product_check.query_product()
走无头 Chromium 读自我游页面（真实后端 task-api.zowoyoo.com 直接调会 401，
必须走浏览器）。浏览器一次查询约 25-40 秒，用全局锁串行，15 分钟缓存。

运行：systemd 服务 gogo-query（/etc/systemd/system/gogo-query.service）
日志：journalctl -u gogo-query -f
"""
import json
import base64
import os
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

from product_check import query_product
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
    if want and handler.headers.get("X-Publish-Token", "") == want:
        return True
    # 经 HTTPS 网关进来的请求：网关已验过 Bearer，转发时带标记，且只从回环来
    try:
        peer = handler.client_address[0]
    except Exception:
        peer = ""
    if peer == "127.0.0.1" and handler.headers.get("X-Gateway-Auth", "") == "ok":
        return True
    return False


def _log_job(job):
    try:
        with open(_PUBLISH_LOG, "a", encoding="utf-8") as f:
            f.write(_json.dumps(job, ensure_ascii=False) + "\n")
    except OSError:
        pass


def _run_publish_job(job_id, kind, payload):
    from publish_wechat import publish_draft, submit_draft, submit_newspic_draft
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
                payload.get("images") or [],
            )
        elif kind == "newspic":
            result = submit_newspic_draft(
                payload["account"],
                payload["title"],
                payload.get("image_b64"),
                payload.get("author", ""),
                payload.get("digest", ""),
                payload.get("images"),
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


HOST = "0.0.0.0"
PORT = 80
CACHE_TTL = 900  # 15 分钟

_cache = {}          # product_id -> (timestamp, result)
_cache_lock = threading.Lock()
_query_lock = threading.Lock()


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _send(handler, code, obj):
    data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
    handler.send_response(code)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(data)))
    handler.end_headers()
    handler.wfile.write(data)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print("[%s] %s" % (_now(), fmt % args), flush=True)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/health":
            _send(self, 200, {"status": "ok", "time": _now()})
            return
        if u.path == "/":
            _send(self, 200, {
                "service": "gogo-query",
                "usage": "/query?product_id=45214230",
                "search": "/search?hotel=西溪",
                "publish_wechat_draft": "POST /publish/wechat",
                "publish_wechat_newspic": "POST /publish/wechat/newspic",
                "publish_wechat_confirm": "POST /publish/wechat/confirm",
                "publish_upload": "POST /publish/upload (GrokBot 成品上传)",
                "publish_status": "/publish/status?job_id=...",
                "health": "/health",
                "note": "每次查询走无头浏览器，约 25-40 秒；15 分钟内重复查同一产品直接返回缓存",
            })
            return
        if u.path == "/search":
            qs = parse_qs(u.query)
            hotel = (qs.get("hotel") or [""])[0].strip()
            if not hotel:
                _send(self, 400, {"ok": False, "error": "hotel 不能为空，如 /search?hotel=西溪"})
                return
            cache_key = "search|" + hotel
            with _cache_lock:
                hit = _cache.get(cache_key)
                if hit and time.time() - hit[0] < CACHE_TTL:
                    result = dict(hit[1])
                    result["cached"] = True
                    result["cache_age_seconds"] = round(time.time() - hit[0])
                    _send(self, 200, result)
                    return
            acquired = _query_lock.acquire(timeout=180)
            if not acquired:
                _send(self, 503, {"ok": False, "error": "busy", "hint": "另一查询正在进行，请 30 秒后重试"})
                return
            try:
                with _cache_lock:
                    hit = _cache.get(cache_key)
                    if hit and time.time() - hit[0] < CACHE_TTL:
                        result = dict(hit[1])
                        result["cached"] = True
                        result["cache_age_seconds"] = round(time.time() - hit[0])
                        _send(self, 200, result)
                        return
                print("[%s] 开始按酒店名搜索 %s" % (_now(), hotel), flush=True)
                result = search_hotels(hotel)
                result["cached"] = False
                with _cache_lock:
                    _cache[cache_key] = (time.time(), result)
                _send(self, 200, result)
            except Exception as e:
                print("[%s] 搜索酒店 %s 出错: %s" % (_now(), hotel, e), flush=True)
                _send(self, 500, {"ok": False, "error": str(e)[:300]})
            finally:
                _query_lock.release()
            return
        if u.path == "/publish/wechat" and self.command == "POST":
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
            images = payload.get("images") or []
            if not isinstance(images, list) or len(images) > 20:
                _send(self, 400, {"ok": False, "error": "images 必须是数组，最多 20 张"})
                return
            for item in images:
                if not isinstance(item, dict) or not item.get("filename") or not item.get("b64"):
                    _send(self, 400, {"ok": False, "error": "images 每一项都要有 filename 和 b64"})
                    return
            job = _new_publish_job("draft", payload)
            _send(self, 202, {"ok": True, "job_id": job["job_id"], "status": "queued",
                              "check": "/publish/status?job_id=" + job["job_id"],
                              "note": "只存草稿不发表；用户确认后调 /publish/wechat/confirm 发表"})
            return
        if u.path == "/publish/wechat/newspic" and self.command == "POST":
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
            if not payload.get("title"):
                _send(self, 400, {"ok": False, "error": "缺少必填字段：title"})
                return
            if not payload.get("image_b64") and not payload.get("images"):
                _send(self, 400, {"ok": False, "error": "缺少必填字段：image_b64 或 images"})
                return
            job = _new_publish_job("newspic", payload)
            _send(self, 202, {"ok": True, "job_id": job["job_id"], "status": "queued",
                              "check": "/publish/status?job_id=" + job["job_id"],
                              "note": "贴图草稿；用户确认后调 /publish/wechat/confirm 发表"})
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
        if u.path == "/publish/upload" and self.command == "POST":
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
            job = (payload.get("job") or "").strip()
            if not job or "/" in job or "\\" in job or ".." in job:
                _send(self, 400, {"ok": False, "error": "job 不能为空，且不能含 / \\ ..（格式如 20261127_1800_南沙花园_双早双晚）"})
                return
            files = payload.get("files") or []
            if not isinstance(files, list) or not files or len(files) > 20:
                _send(self, 400, {"ok": False, "error": "files 必须是非空数组，最多 20 个"})
                return
            _ALLOWED_EXT = {".jpg", ".jpeg", ".png", ".txt", ".md"}
            _MAX_ONE = 5 * 1024 * 1024
            _MAX_TOTAL = 20 * 1024 * 1024
            total = 0
            decoded = []
            for item in files:
                if not isinstance(item, dict) or not item.get("filename") or not item.get("b64"):
                    _send(self, 400, {"ok": False, "error": "files 每一项都要有 filename 和 b64"})
                    return
                fn = item["filename"].strip()
                if "/" in fn or "\\" in fn or ".." in fn:
                    _send(self, 400, {"ok": False, "error": "文件名不能含路径：%s" % fn})
                    return
                ext = os.path.splitext(fn)[1].lower()
                if ext not in _ALLOWED_EXT:
                    _send(self, 400, {"ok": False, "error": "不支持的文件类型：%s（只允许 jpg/jpeg/png/txt/md）" % fn})
                    return
                try:
                    data = base64.b64decode(item["b64"], validate=True)
                except Exception:
                    _send(self, 400, {"ok": False, "error": "base64 解码失败：%s" % fn})
                    return
                if len(data) > _MAX_ONE:
                    _send(self, 400, {"ok": False, "error": "单个文件超过 5MB：%s" % fn})
                    return
                total += len(data)
                decoded.append((fn, data))
            if total > _MAX_TOTAL:
                _send(self, 400, {"ok": False, "error": "文件总大小超过 20MB"})
                return
            dest = os.path.join("/root/gogo/publish_queue/incoming", job)
            existed = os.path.exists(dest)
            try:
                os.makedirs(dest, exist_ok=True)
                saved = []
                for fn, data in decoded:
                    with open(os.path.join(dest, fn), "wb") as f:
                        f.write(data)
                    saved.append({"filename": fn, "bytes": len(data)})
            except Exception as e:
                _send(self, 500, {"ok": False, "error": "写入失败：%s" % e})
                return
            print("[%s] 上传成品 %s，共 %d 个文件，%d 字节" % (_now(), job, len(saved), total), flush=True)
            _send(self, 200, {"ok": True, "job": job, "merged": existed, "dir": "publish_queue/incoming/" + job, "files": saved})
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
        if u.path != "/query":
            _send(self, 404, {"ok": False, "error": "unknown path, use /query?product_id=... or /search?hotel=..."})
            return

        qs = parse_qs(u.query)
        pid = (qs.get("product_id") or [""])[0].strip()
        if not pid.isdigit():
            _send(self, 400, {"ok": False, "error": "product_id 必须是数字，如 /query?product_id=45214230"})
            return
        expected_hotel = (qs.get("expected_hotel") or [""])[0].strip() or None
        cache_key = pid + "|" + (expected_hotel or "")

        # 缓存命中直接返回
        with _cache_lock:
            hit = _cache.get(cache_key)
            if hit and time.time() - hit[0] < CACHE_TTL:
                result = dict(hit[1])
                result["cached"] = True
                result["cache_age_seconds"] = round(time.time() - hit[0])
                _send(self, 200, result)
                return

        # 串行查询：浏览器一次只能跑一个；180 秒内抢不到锁返回 503
        acquired = _query_lock.acquire(timeout=180)
        if not acquired:
            _send(self, 503, {"ok": False, "error": "busy", "hint": "另一查询正在进行，请 30 秒后重试"})
            return
        try:
            # 拿锁后复查一次缓存（等待期间可能已被别的请求查好）
            with _cache_lock:
                hit = _cache.get(cache_key)
                if hit and time.time() - hit[0] < CACHE_TTL:
                    result = dict(hit[1])
                    result["cached"] = True
                    result["cache_age_seconds"] = round(time.time() - hit[0])
                    _send(self, 200, result)
                    return
            print("[%s] 开始查询产品 %s 期望酒店=%s" % (_now(), pid, expected_hotel), flush=True)
            result = query_product(pid, expected_hotel)
            result["cached"] = False
            with _cache_lock:
                _cache[cache_key] = (time.time(), result)
            _send(self, 200, result)
        except Exception as e:
            print("[%s] 查询产品 %s 出错: %s" % (_now(), pid, e), flush=True)
            _send(self, 500, {"ok": False, "error": str(e)[:300]})
        finally:
            _query_lock.release()


    do_POST = do_GET


if __name__ == "__main__":
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print("[%s] gogo-query 启动，监听 %s:%d" % (_now(), HOST, PORT), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
