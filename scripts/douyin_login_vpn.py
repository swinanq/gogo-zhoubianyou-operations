#!/usr/bin/env python3
"""抖音创作者中心扫码登录（VPN 版）：走 sing-box-tw SOCKS 1180（新香港节点 pg3fa，出口 50.7.250.106）。
持久保存登录态，等待用户扫码，最多等 20 分钟，每 60 秒刷新二维码。
状态写 /root/gogo/douyin/login_status.json，二维码截图写 qr_full.png。
遇验证码/账号限制即停，不反复尝试。"""
import json, os, sys, time
sys.path.insert(0, "/root/gogo")
from playwright.sync_api import sync_playwright

BASE = "/root/gogo/douyin"
os.makedirs(BASE, exist_ok=True)
CHROME = "/root/gogo/chrome-linux64/chrome"
STATUS = os.path.join(BASE, "login_status.json")
QR = os.path.join(BASE, "qr_full.png")
STATE = os.path.join(BASE, "storage_state.json")

def set_status(stage, **kw):
    d = {"stage": stage, "time": time.strftime("%Y-%m-%d %H:%M:%S")}
    d.update(kw)
    with open(STATUS, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)

def is_logged_in(page):
    # 严格判定：扫码面板还在 = 未登录；面板消失且出现后台专属入口 = 已登录。
    # 注意首页营销文案里也有“发布作品/创作者中心”字样，不能只靠关键词。
    try:
        txt = page.inner_text("body")[:3000]
    except Exception:
        return False
    if "扫码登录" in txt and "打开「抖音APP」" in txt:
        return False
    # 后台专属入口（未登录首页没有这些）
    for marker in ["内容管理", "数据中心", "我的作品", "发布视频", "退出登录"]:
        if marker in txt:
            return True
    return False

def has_block(page):
    try:
        txt = page.inner_text("body")[:2000]
    except Exception:
        return ""
    for kw in ["请完成验证", "拖动滑块", "安全验证", "账号异常", "已被限制", "操作频繁"]:
        if kw in txt:
            return kw
    return ""

def click_login_if_needed(page):
    """点一下登录按钮，调出扫码面板。"""
    try:
        btn = page.get_by_text("登录", exact=True).first
        if btn and btn.is_visible():
            btn.click(timeout=5000)
            page.wait_for_timeout(5000)
            return True
    except Exception:
        pass
    return False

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
    set_status("starting")
    try:
        page.goto("https://creator.douyin.com/", wait_until="domcontentloaded", timeout=60000)
    except Exception as e:
        set_status("error", reason="打开登录页失败：%s" % e)
        ctx.close()
        sys.exit(1)
    page.wait_for_timeout(8000)
    if is_logged_in(page):
        ctx.storage_state(path=STATE)
        set_status("logged_in", note="已有登录态，无需扫码")
        ctx.close()
        sys.exit(0)
    click_login_if_needed(page)
    page.wait_for_timeout(3000)
    page.screenshot(path=QR, full_page=False)
    set_status("waiting_scan", qr=QR)
    deadline = time.time() + 1200  # 20 分钟
    last_qr_refresh = time.time()
    while time.time() < deadline:
        if is_logged_in(page):
            try:
                ctx.storage_state(path=STATE)
            except Exception as e:
                set_status("error", reason="保存登录态失败：%s" % e)
                break
            name = ""
            try:
                txt = page.inner_text("body")
                for line in txt.splitlines():
                    if "GoGo" in line or "旅行团" in line:
                        name = line.strip()
                        break
            except Exception:
                pass
            set_status("logged_in", account_hint=name)
            ctx.close()
            sys.exit(0)
        block = has_block(page)
        if block:
            set_status("blocked", reason="出现验证/限制：%s，已停止" % block)
            ctx.close()
            sys.exit(2)
        # 二维码约 60 秒过期：每 55 秒刷新一次并重截图
        if time.time() - last_qr_refresh > 55:
            try:
                page.reload(wait_until="domcontentloaded", timeout=60000)
                page.wait_for_timeout(6000)
                click_login_if_needed(page)
                page.wait_for_timeout(3000)
                if not is_logged_in(page):
                    page.screenshot(path=QR, full_page=False)
                    set_status("waiting_scan", qr=QR, note="二维码已刷新")
            except Exception:
                pass
            last_qr_refresh = time.time()
        page.wait_for_timeout(5000)
    set_status("timeout", reason="20 分钟内未扫码登录")
    ctx.close()
    sys.exit(3)
