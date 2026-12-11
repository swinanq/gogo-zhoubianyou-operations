"""Server-side Douyin creator-center phone+password login.

Usage: DOUYIN_PASSWORD read from file /tmp/douyin_pw.txt (deleted by caller).
Saves Playwright storage_state to /root/gogo/sau/cookies/douyin_gogo.json on success.
Logs outcome to /tmp/douyin_pw_login.log.
"""
import asyncio
import json
import os
import sys

sys.path.insert(0, "/root/gogo/sau")
from patchright.async_api import async_playwright

PHONE = "13928110776"
ACCOUNT_FILE = "/root/gogo/sau/cookies/douyin_gogo.json"
CHROME = "/root/gogo/chrome-linux64/chrome"
LOG = "/tmp/douyin_pw_login.log"


def log(msg):
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(msg + "\n")
    print(msg, flush=True)


async def main():
    pw_file = "/tmp/douyin_pw.txt"
    if not os.path.exists(pw_file):
        log("NO_PASSWORD_FILE")
        return
    with open(pw_file, "r", encoding="utf-8") as f:
        password = REDACTED
    if not password:
        log("EMPTY_PASSWORD")
        return

    proxy = os.environ.get("DOUYIN_PROXY")
    async with async_playwright() as pw:
        launch_kwargs = {"headless": True, "executable_path": CHROME,
                         "args": ["--no-sandbox", "--disable-blink-features=AutomationControlled"]}
        if proxy:
            launch_kwargs["proxy"] = {"server": proxy}
        browser = await pw.chromium.launch(**launch_kwargs)
        context = await browser.new_context()
        page = await context.new_page()
        try:
            await page.goto("https://creator.douyin.com/", wait_until="domcontentloaded", timeout=90000)
            await page.wait_for_timeout(3000)

            # Switch to password login tab.
            pw_tab = page.get_by_text("密码登录", exact=False).first
            if await pw_tab.count() > 0:
                await pw_tab.click()
                await page.wait_for_timeout(1500)
                log("CLICKED_PASSWORD_TAB")
            else:
                log("NO_PASSWORD_TAB")

            # Fill phone.
            phone_input = page.locator('input[placeholder*="手机号"], input[type="tel"]').first
            if await phone_input.count() == 0:
                log("NO_PHONE_INPUT")
                await page.screenshot(path="/tmp/douyin_pw_login.png")
                return
            await phone_input.click()
            await phone_input.fill(PHONE)
            log("PHONE_FILLED")

            # Fill password.
            pwd_input = page.locator('input[type="password"]').first
            if await pwd_input.count() == 0:
                log("NO_PASSWORD_INPUT")
                await page.screenshot(path="/tmp/douyin_pw_login.png")
                return
            await pwd_input.click()
            await pwd_input.fill(password)
            log("PASSWORD_FILLED")

            # Submit.
            login_btn = page.get_by_role("button", name="登录").first
            if await login_btn.count() == 0:
                login_btn = page.locator('button:has-text("登录")').first
            await login_btn.click()
            log("SUBMITTED")
            await page.wait_for_timeout(5000)

            body = (await page.content())[:2000]
            if "验证码登录" in body or "请使用验证码" in body:
                log("RISK_BLOCK_SMS_REQUIRED")
                await page.screenshot(path="/tmp/douyin_pw_login.png")
                return
            if "验证码" in body and ("短信" in body or "获取" in body):
                log("SMS_VERIFY_SHOWN")
                await page.screenshot(path="/tmp/douyin_pw_login.png")
                return

            # Check login status: go to upload page and look for login prompts.
            await page.goto("https://creator.douyin.com/creator-micro/content/upload",
                            wait_until="domcontentloaded", timeout=90000)
            await page.wait_for_timeout(3000)
            has_login = await page.get_by_text("手机号登录").count() or await page.get_by_text("扫码登录").count()
            if "content/upload" in page.url and not has_login:
                await context.storage_state(path=ACCOUNT_FILE)
                try:
                    d = json.load(open(ACCOUNT_FILE))
                    has_sess = any(c.get("name") == "sessionid" and c.get("value") for c in d.get("cookies", []))
                except Exception:
                    has_sess = False
                if has_sess:
                    log("LOGIN_OK_SESSION_SAVED")
                else:
                    log("LOGIN_OK_NO_SESSIONID")
            else:
                log(f"NOT_LOGGED_IN url={page.url} has_login={has_login}")
                await page.screenshot(path="/tmp/douyin_pw_login.png")
        except Exception as e:
            log(f"ERROR {e}")
            try:
                await page.screenshot(path="/tmp/douyin_pw_login.png")
            except Exception:
                pass
        finally:
            await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
