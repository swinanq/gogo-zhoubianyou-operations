#!/usr/bin/env python3
"""抖音登录经 VPN 深入测试：走 SOCKS 1180。
等 15 秒，找登录入口/二维码 canvas，必要时点登录按钮，截图并汇报。"""
import json, os, sys, time
sys.path.insert(0, "/root/gogo")
from playwright.sync_api import sync_playwright

BASE = "/root/gogo/douyin"
os.makedirs(BASE, exist_ok=True)
CHROME = "/root/gogo/chrome-linux64/chrome"
OUT = os.path.join(BASE, "vpn_qr_test2.png")
RESULT = os.path.join(BASE, "vpn_qr_result2.json")

def write_result(d):
    d["time"] = time.strftime("%Y-%m-%d %H:%M:%S")
    with open(RESULT, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
    print(json.dumps(d, ensure_ascii=False, indent=2))

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(
        os.path.join(BASE, "profile"),
        headless=True,
        executable_path=CHROME,
        args=["--no-sandbox", "--disable-dev-shm-usage"],
        viewport={"width": 1280, "height": 900},
        proxy={"server": "socks5://127.0.0.1:1180"},
    )
    page = ctx.new_page()
    try:
        page.goto("https://creator.douyin.com/", wait_until="domcontentloaded", timeout=60000)
    except Exception as e:
        write_result({"stage": "error", "reason": "打开失败：%s" % e})
        ctx.close()
        sys.exit(0)
    page.wait_for_timeout(15000)
    txt = ""
    try:
        txt = page.inner_text("body")[:4000]
    except Exception:
        pass
    # 找登录相关按钮
    login_btns = []
    try:
        for sel in ["text=登录", "text=立即登录", "text=扫码登录", "[class*=login]"]:
            try:
                els = page.query_selector_all(sel)
                for el in els[:5]:
                    try:
                        t = el.inner_text()[:30]
                        if t:
                            login_btns.append(t)
                    except Exception:
                        pass
            except Exception:
                pass
    except Exception:
        pass
    # 点“登录”按钮（如果有）
    clicked = ""
    try:
        for label in ["登录", "立即登录"]:
            try:
                btn = page.get_by_text(label, exact=True).first
                if btn and btn.is_visible():
                    btn.click(timeout=5000)
                    clicked = label
                    page.wait_for_timeout(8000)
                    break
            except Exception:
                continue
    except Exception as e:
        pass
    txt2 = ""
    try:
        txt2 = page.inner_text("body")[:4000]
    except Exception:
        pass
    try:
        n_canvas = page.evaluate("document.querySelectorAll('canvas').length")
    except Exception:
        n_canvas = -1
    # 找 canvas 的位置和尺寸
    canvas_info = []
    try:
        canvas_info = page.evaluate("""() => {
            const out = [];
            document.querySelectorAll('canvas').forEach((c, i) => {
                const r = c.getBoundingClientRect();
                out.push({i, x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height)});
            });
            return out;
        }""")
    except Exception as e:
        canvas_info = [{"error": str(e)}]
    block = ""
    for kw in ["请完成验证", "拖动滑块", "安全验证", "账号异常", "已被限制", "操作频繁", "风险"]:
        if kw in txt2:
            block = kw
            break
    has_qr_text = ("扫码登录" in txt2) or ("打开「抖音APP」" in txt2) or ("抖音APP" in txt2)
    page.screenshot(path=OUT, full_page=False)
    write_result({
        "stage": "done",
        "block": block,
        "has_qr_text": has_qr_text,
        "n_canvas": n_canvas,
        "canvas_info": canvas_info,
        "login_btns": login_btns[:10],
        "clicked": clicked,
        "text_snippet": txt2[:800],
        "url": page.url,
    })
    ctx.close()
