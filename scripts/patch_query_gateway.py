path = "/root/gogo/query_service.py"
src = open(path, encoding="utf-8").read()

# 1. 发布认证：X-Publish-Token，或回环 + 网关标记（网关已在 HTTPS 上验过 Bearer）
old = """def _check_publish_token(handler):
    want = _publish_token()
    if not want:
        return False
    got = handler.headers.get("X-Publish-Token", "")
    return got == want"""
new = """def _check_publish_token(handler):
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
    return False"""
assert old in src
src = src.replace(old, new, 1)

# 2. 任务执行时把 images 传给 submit_draft
old = """        if kind == "draft":
            result = submit_draft(
                payload["account"],
                payload["title"],
                payload["content_html"],
                payload["cover_b64"],
                payload.get("author", ""),
                payload.get("digest", ""),
            )"""
new = """        if kind == "draft":
            result = submit_draft(
                payload["account"],
                payload["title"],
                payload["content_html"],
                payload["cover_b64"],
                payload.get("author", ""),
                payload.get("digest", ""),
                payload.get("images") or [],
            )"""
assert old in src
src = src.replace(old, new, 1)

# 3. 发布提交时校验 images 字段格式（数组，每项 filename + b64）
old = """            for field in ("title", "content_html", "cover_b64"):
                if not payload.get(field):
                    _send(self, 400, {"ok": False, "error": "缺少必填字段：%s" % field})
                    return"""
new = """            for field in ("title", "content_html", "cover_b64"):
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
                    return"""
assert old in src
src = src.replace(old, new, 1)

open(path, "w", encoding="utf-8").write(src)
print("patched query_service gateway+images OK")
