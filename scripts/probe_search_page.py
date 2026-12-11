#!/usr/bin/env python3
"""试几个站内搜索页 URL，看哪个能搜出西溪产品链接。"""
import re
import sys

from playwright.sync_api import sync_playwright

CHROME = "/root/gogo/chrome-linux64/chrome"
SHOP = "treeId=12&orderCustId=6870281&parentCustId=6867391&userId="
kw = sys.argv[1] if len(sys.argv) > 1 else "西溪森林悦泉居"

urls = [
    "https://qylt.ziwoyou.net/newb2c/search?key=%s&%s" % (kw, SHOP),
    "https://qylt.ziwoyou.net/newb2c/search?keyword=%s&%s" % (kw, SHOP),
    "https://qylt.ziwoyou.net/newb2c/search?search=%s&%s" % (kw, SHOP),
    "https://qylt.ziwoyou.net/m2/#/search?keyword=%s" % kw,
]

with sync_playwright() as p:
    browser = p.chromium.launch(
        headless=True,
        executable_path=CHROME,
        args=["--no-sandbox", "--disable-dev-shm-usage"],
    )
    page = browser.new_page(viewport={"width": 390, "height": 844})
    for url in urls:
        print("=== 试 %s" % url[:90], flush=True)
        try:
            page.goto(url, wait_until="networkidle", timeout=60000)
        except Exception as e:
            print("  goto 异常: %s" % str(e)[:120], flush=True)
        page.wait_for_timeout(4000)
        print("  当前URL: %s" % page.url[:150], flush=True)
        body = page.inner_text("body")
        links = page.eval_on_selector_all(
            "a[href*='productdetail']",
            "els => els.map(e => ({href: e.href, text: (e.innerText || '').slice(0, 80)}))",
        )
        seen = set()
        n = 0
        for lk in links:
            m = re.search(r"productdetail/(\d+)", lk["href"])
            if not m or m.group(1) in seen:
                continue
            seen.add(m.group(1))
            n += 1
            print("  产品 %s | %s" % (m.group(1), lk["text"].strip()[:70]), flush=True)
        print("  共 %d 个产品链接；正文含西溪：%s；含登录：%s" % (n, "西溪" in body, "登录" in body[:200]), flush=True)
        if n > 0:
            with open("/root/gogo/search_page_hit.txt", "w", encoding="utf-8") as f:
                f.write("URL: %s\n\n" % page.url)
                f.write(body)
            print("  >>> 命中，保存到 search_page_hit.txt", flush=True)
            break
    browser.close()
print("DONE")
