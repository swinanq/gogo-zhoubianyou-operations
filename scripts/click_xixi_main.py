#!/usr/bin/env python3
"""搜西溪温泉大酒店主楼，点开拿产品号。"""
import json
import re
import sys

from playwright.sync_api import sync_playwright

CHROME = "/root/gogo/chrome-linux64/chrome"
SHOP = "orderCustId=6870281&parentCustId=6867391&userId="
kw = sys.argv[1] if len(sys.argv) > 1 else "西溪温泉大酒店"

url = "https://qylt.ziwoyou.net/newb2c/searchList?keyword=%s&%s" % (kw, SHOP)

with sync_playwright() as p:
    browser = p.chromium.launch(
        headless=True,
        executable_path=CHROME,
        args=["--no-sandbox", "--disable-dev-shm-usage"],
    )
    page = browser.new_page(viewport={"width": 390, "height": 844})
    page.goto(url, wait_until="networkidle", timeout=60000)
    page.wait_for_timeout(4000)
    body = page.inner_text("body")
    print("正文长度: %d" % len(body), flush=True)
    print(body[:2000], flush=True)
    # 点含 1119 的产品
    results = []
    for t in ["1119", "主楼"]:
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
            if pid and pid not in [r["product_id"] for r in results]:
                results.append({"hint": t, "product_id": pid, "url": cur})
            page.go_back(wait_until="networkidle", timeout=60000)
            page.wait_for_timeout(3000)
        except Exception as e:
            print("  点失败: %s" % str(e)[:150], flush=True)
    with open("/root/gogo/xixi_main_results.json", "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    browser.close()
print("DONE %s" % json.dumps(results, ensure_ascii=False))
