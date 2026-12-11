#!/usr/bin/env python3
"""打开 searchList 页，把正文和全部链接都存下来，找西溪产品。"""
import json
import re
import sys

from playwright.sync_api import sync_playwright

CHROME = "/root/gogo/chrome-linux64/chrome"
SHOP = "orderCustId=6870281&parentCustId=6867391&userId="
kw = sys.argv[1] if len(sys.argv) > 1 else "西溪森林悦泉居"
url = "https://qylt.ziwoyou.net/newb2c/searchList?keyword=%s&%s" % (kw, SHOP)

with sync_playwright() as p:
    browser = p.chromium.launch(
        headless=True,
        executable_path=CHROME,
        args=["--no-sandbox", "--disable-dev-shm-usage"],
    )
    page = browser.new_page(viewport={"width": 390, "height": 844})
    page.goto(url, wait_until="networkidle", timeout=60000)
    page.wait_for_timeout(5000)
    print("当前URL: %s" % page.url, flush=True)
    body = page.inner_text("body")
    print("正文长度: %d" % len(body), flush=True)
    print("---- 正文前 3000 字 ----", flush=True)
    print(body[:3000], flush=True)
    with open("/root/gogo/searchlist_body.txt", "w", encoding="utf-8") as f:
        f.write("URL: %s\n\n" % page.url)
        f.write(body)
    # 所有含数字 ID 的链接/点击元素
    hrefs = page.eval_on_selector_all(
        "a[href]",
        "els => els.map(e => e.href).filter(h => /\\d{6,}/.test(h))",
    )
    print("---- 含数字的 href (%d) ----" % len(hrefs), flush=True)
    for h in hrefs[:30]:
        print("  %s" % h[:160], flush=True)
    # 正文里找产品号模式
    ids = re.findall(r"productdetail/(\d+)", page.content())
    print("HTML 里 productdetail ID: %s" % sorted(set(ids))[:20], flush=True)
    browser.close()
print("DONE")
