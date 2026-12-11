#!/usr/bin/env python3
"""验证抖音登录态是否真实有效：用保存的 storage_state 打开创作者中心，
检查是否出现已登录后台（发布作品/头像/账号名），还是仍显示扫码登录。"""
import json, os, sys, time
sys.path.insert(0, "/root/gogo")
from playwright.sync_api import sync_playwright

BASE = "/root/gogo/douyin"
CHROME = "/root/gogo/chrome-linux64/chrome"
STATE = os.path.join(BASE, "storage_state.json")

with sync_playwright() as p:
    browser = p.chromium.launch(
        headless=True,
        executable_path=CHROME,
        args=["--no-sandbox", "--disable-dev-shm-usage"],
        proxy={"server": "socks5://127.0.0.1:1180"},
    )
    ctx = browser.new_context(
        viewport={"width": 1280, "height": 900},
        storage_state=STATE,
    )
    page = ctx.new_page()
    try:
        page.goto("https://creator.douyin.com/", wait_until="domcontentloaded", timeout=60000)
    except Exception as e:
        print(json.dumps({"stage": "error", "reason": str(e)}, ensure_ascii=False))
        ctx.close()
        sys.exit(0)
    page.wait_for_timeout(8000)
    txt = ""
    try:
        txt = page.inner_text("body")[:3000]
    except Exception:
        pass
    has_qr = ("扫码登录" in txt) and ("打开「抖音APP」" in txt)
    has_publish = "发布作品" in txt
    has_my_works = "我的作品" in txt
    # 找账号名/头像
    account = ""
    try:
        # 已登录后台通常有头像和账号名
        for sel in ["[class*=avatar]", "[class*=user-name]", "[class*=nickname]"]:
            try:
                els = page.query_selector_all(sel)
                for el in els[:3]:
                    t = el.inner_text()[:40]
                    if t and "创作者" not in t:
                        account = t
                        break
            except Exception:
                pass
            if account:
                break
    except Exception:
        pass
    print(json.dumps({
        "stage": "checked",
        "has_qr_login_panel": has_qr,
        "has_publish_button": has_publish,
        "has_my_works": has_my_works,
        "account_hint": account,
        "logged_in": (has_publish or has_my_works) and not has_qr,
        "text_snippet": txt[:600],
        "url": page.url,
    }, ensure_ascii=False, indent=2))
    ctx.close()
