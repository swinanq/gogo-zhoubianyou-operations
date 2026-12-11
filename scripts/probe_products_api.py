#!/usr/bin/env python3
"""抓 searchList 页调的 products 接口返回体，看 JSON 结构。"""
import json
import sys

from playwright.sync_api import sync_playwright

CHROME = "/root/gogo/chrome-linux64/chrome"
SHOP = "orderCustId=6870281&parentCustId=6867391&userId="
kw = sys.argv[1] if len(sys.argv) > 1 else "西溪"
url = "https://qylt.ziwoyou.net/newb2c/searchList?keyword=%s&%s" % (kw, SHOP)

captured = {}
with sync_playwright() as p:
    browser = p.chromium.launch(
        headless=True,
        executable_path=CHROME,
        args=["--no-sandbox", "--disable-dev-shm-usage"],
    )
    page = browser.new_page(viewport={"width": 390, "height": 844})

    def on_response(resp):
        u = resp.url
        if "/api/product/common/products" in u and resp.status == 200:
            try:
                captured[u] = resp.json()
                print("抓到 products 接口: %s" % u[:150], flush=True)
            except Exception as e:
                print("读 products 接口失败: %s" % e, flush=True)

    page.on("response", on_response)
    page.goto(url, wait_until="networkidle", timeout=60000)
    page.wait_for_timeout(4000)
    browser.close()

for u, data in captured.items():
    print("=== 顶层 keys: %s" % list(data.keys()) if isinstance(data, dict) else type(data), flush=True)
    s = json.dumps(data, ensure_ascii=False)
    print("长度: %d" % len(s), flush=True)
    # 找第一个产品对象
    def find_list(o, depth=0):
        if isinstance(o, list) and o and isinstance(o[0], dict):
            return o
        if isinstance(o, dict) and depth < 4:
            for v in o.values():
                r = find_list(v, depth + 1)
                if r:
                    return r
        return None
    lst = find_list(data)
    if lst:
        print("产品数: %d" % len(lst), flush=True)
        print("第一个产品 keys: %s" % list(lst[0].keys()), flush=True)
        print(json.dumps(lst[0], ensure_ascii=False, indent=2)[:1500], flush=True)
    with open("/root/gogo/search_api_sample.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
print("DONE")
