#!/usr/bin/env python3
"""先打开产品详情页建立会话，再用同一浏览器上下文试探搜索接口，找西溪森林悦泉居的产品号。"""
import json
import sys

from playwright.sync_api import sync_playwright

CHROME = "/root/gogo/chrome-linux64/chrome"
PRODUCT_URL = "https://qylt.ziwoyou.net/newb2c/productdetail/45214230?treeId=12&orderCustId=6870281&parentCustId=6867391&userId="
keyword = sys.argv[1] if len(sys.argv) > 1 else "西溪"

candidates = [
    "https://task-api.zowoyoo.com/api/product/common/search?keyword=%s" % keyword,
    "https://task-api.zowoyoo.com/api/product/common/search?key=%s" % keyword,
    "https://task-api.zowoyoo.com/api/home/products?keyword=%s" % keyword,
    "https://task-api.zowoyoo.com/api/home/products?key=%s" % keyword,
    "https://task-api.zowoyoo.com/api/product/search?keyword=%s" % keyword,
    "https://task-api.zowoyoo.com/api/product/common/products?keyword=%s" % keyword,
    "https://task-api.zowoyoo.com/api/product/common/prodList?keyword=%s&page=1&resultNum=20" % keyword,
    "https://task-api.zowoyoo.com/api/home/search?keyword=%s" % keyword,
]

results = {}
with sync_playwright() as p:
    browser = p.chromium.launch(
        headless=True,
        executable_path=CHROME,
        args=["--no-sandbox", "--disable-dev-shm-usage"],
    )
    page = browser.new_page(viewport={"width": 390, "height": 844})
    print("打开产品详情页建立会话...", flush=True)
    page.goto(PRODUCT_URL, wait_until="networkidle", timeout=60000)
    page.wait_for_timeout(3000)
    print("当前URL: %s" % page.url, flush=True)
    for url in candidates:
        try:
            resp = page.evaluate(
                """async (u) => {
                    try {
                        const r = await fetch(u, {credentials: 'include'});
                        const t = await r.text();
                        return {status: r.status, len: t.length, head: t.slice(0, 300)};
                    } catch (e) { return {status: 'ERR', len: 0, head: String(e).slice(0, 200)}; }
                }""",
                url,
            )
            print("%s -> %s len=%s" % (url.split("/api/")[1][:60], resp["status"], resp["len"]), flush=True)
            print("   head: %s" % resp["head"][:200].replace("\n", " "), flush=True)
            results[url] = resp
        except Exception as e:
            print("%s -> EXC %s" % (url, str(e)[:120]), flush=True)
    browser.close()

with open("/root/gogo/search_api_probe.json", "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=2)
print("DONE")
