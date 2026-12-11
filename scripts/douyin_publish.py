#!/usr/bin/env python3
"""抖音服务器发布模块（Playwright 浏览器自动化，走创作者中心）。
登录态复用 /root/gogo/douyin/profile（扫码登录后持久保存）。
支持：多图图文、视频；素材/标题/正文/封面一次提交。
去重保护：同一标题+同一批素材（SHA256）已发过即拒绝，不重复发。
遇验证码/账号限制即停，不自动反复尝试。"""
import hashlib, json, os, sys, time
sys.path.insert(0, "/root/gogo")
from playwright.sync_api import sync_playwright

BASE = "/root/gogo/douyin"
CHROME = "/root/gogo/chrome-linux64/chrome"
PUBLISHED = os.path.join(BASE, "published.json")
STATE = os.path.join(BASE, "storage_state.json")

def _load_published():
    if os.path.exists(PUBLISHED):
        try:
            with open(PUBLISHED, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return []
    return []

def _save_published(records):
    with open(PUBLISHED, "w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=2)

def content_fingerprint(kind, title, files_b64):
    """标题 + 素材内容的指纹，用于去重。"""
    h = hashlib.sha256()
    h.update(kind.encode("utf-8"))
    h.update(b"\x00")
    h.update((title or "").encode("utf-8"))
    for b in files_b64:
        h.update(b"\x00")
        h.update(hashlib.sha256(b.encode("utf-8") if isinstance(b, str) else b).digest())
    return h.hexdigest()

def is_duplicate(fingerprint):
    return any(r.get("fingerprint") == fingerprint for r in _load_published())

def record_published(fingerprint, title, kind, work_id, link):
    recs = _load_published()
    recs.append({
        "fingerprint": fingerprint,
        "title": title,
        "kind": kind,
        "work_id": work_id,
        "link": link,
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
    })
    _save_published(recs)

def check_login(page):
    """返回 True 表示已登录；False 表示登录态失效。"""
    try:
        txt = page.inner_text("body")[:2000]
    except Exception:
        return False
    if "扫码登录" in txt and "打开「抖音APP」" in txt:
        return False
    return True

def has_block(page):
    try:
        txt = page.inner_text("body")[:2000]
    except Exception:
        return ""
    for kw in ["请完成验证", "拖动滑块", "安全验证", "验证失败", "账号异常", "已被限制", "操作频繁", "账号已被封禁", "禁止发布"]:
        if kw in txt:
            return kw
    return ""

def publish_douyin(job):
    """job: {"kind": "image"|"video", "title": str, "description": str,
             "images": [{"filename": str, "b64": str}], "video": {"filename": str, "b64": str},
             "cover_b64": str|None, "fingerprint": str}
    返回 {"work_id": str, "link": str}；失败抛错。
    注意：发布页的 DOM 选择器需在登录后实测补齐（见 fill_publish_page）。"""
    kind = job.get("kind", "image")
    title = job.get("title", "")
    fingerprint = job.get("fingerprint", "")
    if fingerprint and is_duplicate(fingerprint):
        raise RuntimeError("重复提交保护：同一标题+同一批素材已发布过，拒绝重复发")
    # 把素材写到临时目录，供 file input 上传
    tmpdir = os.path.join(BASE, "tmp_%s" % job.get("job_id", "x"))
    os.makedirs(tmpdir, exist_ok=True)
    import base64
    files = []
    if kind == "image":
        for img in job.get("images", []):
            p = os.path.join(tmpdir, img["filename"])
            with open(p, "wb") as f:
                f.write(base64.b64decode(img["b64"]))
            files.append(p)
    else:
        v = job.get("video", {})
        p = os.path.join(tmpdir, v["filename"])
        with open(p, "wb") as f:
            f.write(base64.b64decode(v["b64"]))
        files.append(p)
    if kind == "image" and not files:
        raise ValueError("图文发布至少需要 1 张图片")
    if kind == "video" and not files:
        raise ValueError("视频发布需要视频文件")
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            os.path.join(BASE, "profile"),
            headless=True,
            executable_path=CHROME,
            args=["--no-sandbox", "--disable-dev-shm-usage"],
            viewport={"width": 1280, "height": 900},
        )
        page = ctx.new_page()
        try:
            page.goto("https://creator.douyin.com/", wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(5000)
            if not check_login(page):
                raise RuntimeError("登录态已失效，需重新扫码登录")
            block = has_block(page)
            if block:
                raise RuntimeError("遇到验证/限制：%s，已停止" % block)
            result = fill_publish_page(page, kind, title, job.get("description", ""), files, job.get("cover_b64"))
        finally:
            ctx.close()
    # 清理临时素材
    try:
        for f in files:
            os.remove(f)
        os.rmdir(tmpdir)
    except Exception:
        pass
    if fingerprint:
        record_published(fingerprint, title, kind, result.get("work_id", ""), result.get("link", ""))
    return result

def fill_publish_page(page, kind, title, description, files, cover_b64):
    """在创作者中心完成一次发布。TODO：登录后实测发布页 DOM 再补齐选择器。"""
    raise NotImplementedError("发布页 DOM 选择器待登录后实测补齐")
