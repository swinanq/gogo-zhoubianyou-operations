#!/usr/bin/env python3
"""在 searchList 页点每个西溪产品，拿到真实产品号，再用已修复的查价程序逐个核详情+房态。"""
import json
import re
import sys

from playwright.sync_api import sync_playwright

CHROME = "/root/gogo/chrome-linux64/chrome"
SHOP = "orderCustId=6870281&parentCustId=6867391&userId="
kw = sys.argv[1] if len(sys.argv) > 1 else "西溪森林悦泉居"
url = "https://qylt.ziwoyou.net/newb2c/searchList?keyword=%s&%s" % (kw, SHOP)

api_calls = []
with sync_playwright() as p:
    browser = p.chromium.launch(
        headless=True,
        executable_path=CHROME,
        args=["--no-sandbox", "--disable-dev-shm-usage"],
    )
    page = browser.new_page(viewport={"width": 390, "height": 844})

    def on_response(resp):
        u = resp.url
        if "/api/" in u:
            api_calls.append("%s %s %s" % (resp.status, resp.request.method, u))

    page.on("response", on_response)
    page.goto(url, wait_until="networkidle", timeout=60000)
    page.wait_for_timeout(4000)
    body = page.inner_text("body")
    print("正文长度: %d" % len(body), flush=True)
    # 找所有含“西溪”的可点元素，按文本分组
    items = page.locator("div:has-text('西溪')").all()
    print("含西溪的 div 数量: %d" % len(items), flush=True)
    # 更直接：用文本定位两个产品标题并点击
    targets = ["¥999起抢贺州西溪森林悦泉居", "¥799起住贺州西溪森林悦泉居"]
    results = []
    for t in targets:
        try:
            loc = page.get_by_text(t, exact=False).first
            print("点: %s ..." % t, flush=True)
            loc.click(timeout=8000)
            page.wait_for_timeout(4000)
            cur = page.url
            print("  跳转后URL: %s" % cur, flush=True)
            m = re.search(r"productdetail/(\d+)", cur)
            pid = m.group(1) if m else None
            print("  产品号: %s" % pid, flush=True)
            if pid:
                results.append({"title_hint": t, "product_id": pid, "url": cur})
            page.go_back(wait_until="networkidle", timeout=60000)
            page.wait_for_timeout(3000)
        except Exception as e:
            print("  点失败: %s" % str(e)[:150], flush=True)
    print("API 调用:", flush=True)
    for c in api_calls:
        print("  %s" % c, flush=True)
    with open("/root/gogo/xixi_click_results.json", "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    browser.close()
print("DONE %s" % json.dumps(results, ensure_ascii=False))
