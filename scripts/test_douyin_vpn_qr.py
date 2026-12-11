#!/usr/bin/env python3
"""抖音登录经 VPN 测试：走 sing-box-tw SOCKS 1180（新香港节点 pg3fa，出口 50.7.250.106）。
打开创作者中心，判断是否出二维码、是否被拦截，截图存 /root/gogo/douyin/vpn_qr_test.png。
只做一次探测，不等扫码，跑完即退出。"""
import json, os, sys, time
sys.path.insert(0, "/root/gogo")
from playwright.sync_api import sync_playwright

BASE = "/root/gogo/douyin"
os.makedirs(BASE, exist_ok=True)
CHROME = "/root/gogo/chrome-linux64/chrome"
OUT = os.path.join(BASE, "vpn_qr_test.png")
RESULT = os.path.join(BASE, "vpn_qr_result.json")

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
        write_result({"stage": "error", "reason": "打开登录页失败：%s" % e})
        ctx.close()
        sys.exit(0)
    time.sleep(5)
    try:
        txt = page.inner_text("body")[:3000]
    except Exception as e:
        txt = ""
    # 拦截信号
    block = ""
    for kw in ["请完成验证", "拖动滑块", "安全验证", "账号异常", "已被限制", "操作频繁", "风险"]:
        if kw in txt:
            block = kw
            break
    # 二维码信号
    has_qr_text = ("扫码登录" in txt) or ("打开「抖音APP」" in txt)
    # canvas 数量
    try:
        n_canvas = page.evaluate("document.querySelectorAll('canvas').length")
    except Exception:
        n_canvas = -1
    page.screenshot(path=OUT, full_page=False)
    # 裁二维码区域 (590,280,860,540) 放大 2 倍
    try:
        from PIL import Image
        im = Image.open(OUT)
        crop = im.crop((590, 280, 860, 540)).resize((540, 520))
        crop.save(os.path.join(BASE, "vpn_qr_crop.png"))
        cropped = True
    except Exception as e:
        cropped = False
    write_result({
        "stage": "done",
        "block": block,
        "has_qr_text": has_qr_text,
        "n_canvas": n_canvas,
        "cropped": cropped,
        "page_text_snippet": txt[:500],
        "url": page.url,
    })
    ctx.close()
