#!/usr/bin/env python3
"""抖音创作者中心短信验证码登录：等用户给手机号（phone.txt）-> 发验证码，
等用户给验证码（code.txt）-> 登录。登录态持久保存到 profile + storage_state。
遇验证码/账号限制即停，不反复尝试。"""
import json, os, sys, time
sys.path.insert(0, "/root/gogo")
from playwright.sync_api import sync_playwright

BASE = "/root/gogo/douyin"
os.makedirs(BASE, exist_ok=True)
CHROME = "/root/gogo/chrome-linux64/chrome"
STATUS = os.path.join(BASE, "sms_status.json")
STATE = os.path.join(BASE, "storage_state.json")
PHONE_FILE = os.path.join(BASE, "phone.txt")
CODE_FILE = os.path.join(BASE, "code.txt")

def set_status(stage, **kw):
    d = {"stage": stage, "time": time.strftime("%Y-%m-%d %H:%M:%S")}
    d.update(kw)
    with open(STATUS, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)

def wait_for_file(path, timeout_s, label):
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                v = f.read().strip()
            if v:
                return v
        time.sleep(2)
    return None

def has_block(page):
    try:
        txt = page.inner_text("body")[:2000]
    except Exception:
        return ""
    for kw in ["请完成验证", "拖动滑块", "安全验证", "验证失败", "账号异常", "已被限制", "操作频繁", "账号已被封禁", "禁止登录", "发送失败", "发送过于频繁"]:
        if kw in txt:
            return kw
    return ""

def is_logged_in(page):
    try:
        txt = page.inner_text("body")[:2000]
    except Exception:
        return False
    if "扫码登录" in txt and "打开「抖音APP」" in txt:
        return False
    for marker in ["发布作品", "我的作品", "创作者中心"]:
        if marker in txt:
            return True
    return False

# 清掉上次的输入
for f in (PHONE_FILE, CODE_FILE):
    try:
        os.remove(f)
    except Exception:
        pass

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(
        os.path.join(BASE, "profile"),
        headless=True,
        executable_path=CHROME,
        args=["--no-sandbox", "--disable-dev-shm-usage"],
        viewport={"width": 1280, "height": 900},
    )
    page = ctx.new_page()
    set_status("waiting_phone", note="等用户发手机号")
    try:
        page.goto("https://creator.douyin.com/", wait_until="domcontentloaded", timeout=60000)
    except Exception as e:
        set_status("error", reason="打开登录页失败：%s" % e)
        ctx.close()
        sys.exit(1)
    page.wait_for_timeout(6000)
    if is_logged_in(page):
        ctx.storage_state(path=STATE)
        set_status("logged_in", note="已有登录态，无需短信登录")
        ctx.close()
        sys.exit(0)
    phone = wait_for_file(PHONE_FILE, 1200, "phone")
    if not phone:
        set_status("timeout", reason="20 分钟内未收到手机号")
        ctx.close()
        sys.exit(3)
    set_status("sending_code", note="已收到手机号，正在发验证码")
    try:
        # 确保在“验证码登录”页签
        try:
            page.get_by_text("验证码登录", exact=True).first.click(timeout=5000)
            page.wait_for_timeout(1500)
        except Exception:
            pass
        phone_input = page.get_by_placeholder("请输入手机号")
        phone_input.click()
        phone_input.fill(phone)
        page.wait_for_timeout(1000)
        page.get_by_text("获取验证码", exact=True).click()
        page.wait_for_timeout(5000)
    except Exception as e:
        set_status("error", reason="填写手机号/点获取验证码失败：%s" % e)
        ctx.close()
        sys.exit(1)
    block = has_block(page)
    if block:
        set_status("blocked", reason="发验证码时出现验证/限制：%s，已停止" % block)
        ctx.close()
        sys.exit(2)
    set_status("waiting_code", note="验证码已发送，等用户发验证码")
    code = wait_for_file(CODE_FILE, 600, "code")
    if not code:
        set_status("timeout", reason="10 分钟内未收到验证码")
        ctx.close()
        sys.exit(3)
    set_status("submitting_code", note="已收到验证码，正在登录")
    try:
        code_input = page.get_by_placeholder("请输入验证码")
        code_input.click()
        code_input.fill(code)
        page.wait_for_timeout(1000)
        # 点登录按钮（登录面板里的）
        page.locator("button:has-text('登录')").last.click()
        page.wait_for_timeout(8000)
    except Exception as e:
        set_status("error", reason="填写验证码/登录失败：%s" % e)
        ctx.close()
        sys.exit(1)
    block = has_block(page)
    if block:
        set_status("blocked", reason="登录时出现验证/限制：%s，已停止" % block)
        ctx.close()
        sys.exit(2)
    if is_logged_in(page):
        try:
            ctx.storage_state(path=STATE)
        except Exception as e:
            set_status("error", reason="保存登录态失败：%s" % e)
            ctx.close()
            sys.exit(1)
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
    # 没登上：截个图留证
    try:
        page.screenshot(path=os.path.join(BASE, "sms_fail.png"))
    except Exception:
        pass
    set_status("failed", reason="填了验证码但未进入已登录状态（可能验证码不对或需额外验证），截图见 sms_fail.png")
    ctx.close()
    sys.exit(4)
