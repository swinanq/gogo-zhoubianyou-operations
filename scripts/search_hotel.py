#!/usr/bin/env python3
"""在服务器浏览器里按酒店名搜自我游产品，找出西溪森林悦泉居的真实产品号。"""
import json
import re
import sys

from playwright.sync_api import sync_playwright

CHROME = "/root/gogo/chrome-linux64/chrome"
HOME = "https://qylt.ziwoyou.net/newb2c/home?orderCustId=6870281&parentCustId=6867391&userId="

keyword = sys.argv[1] if len(sys.argv) > 1 else "西溪森林悦泉居"

found = []
api_calls = []

with sync_playwright() as p:
    browser = p.chromium.launch(
        headless=True,
        executable_path=CHROME,
        args=["--no-sandbox", "--disable-dev-shm-usage"],
    )
    page = browser.new_page(viewport={"width": 390, "height": 844})

    def on_response(resp):
        url = resp.url
        if "/api/" in url:
            api_calls.append("%s %s %s" % (resp.status, resp.request.method, url))

    page.on("response", on_response)
    print("打开首页...", flush=True)
    page.goto(HOME, wait_until="networkidle", timeout=60000)
    page.wait_for_timeout(3000)

    # 找搜索框
    searched = False
    for sel in ["input[placeholder*='搜索']", "input[placeholder*='酒店']", "input[type='search']", "input"]:
        try:
            inp = page.locator(sel).first
            if inp.is_visible(timeout=3000):
                print("找到搜索框: %s" % sel, flush=True)
                inp.fill(keyword)
                page.wait_for_timeout(1000)
                inp.press("Enter")
                searched = True
                break
        except Exception as e:
            print("搜索框 %s 不行: %s" % (sel, str(e)[:100]), flush=True)
    if not searched:
        print("没找到可用的搜索框，改用站内搜索链接", flush=True)
    page.wait_for_timeout(5000)
    try:
        page.wait_for_selector("text=¥", timeout=15000)
    except Exception:
        print("等 ¥ 超时", flush=True)

    print("当前URL: %s" % page.url, flush=True)
    body = page.inner_text("body")
    with open("/root/gogo/search_%s.txt" % keyword, "w", encoding="utf-8") as f:
        f.write("URL: %s\n\n" % page.url)
        f.write(body)
    # 提取所有产品详情链接
    links = page.eval_on_selector_all(
        "a[href*='productdetail']",
        "els => els.map(e => ({href: e.href, text: (e.innerText || '').slice(0, 120)}))",
    )
    seen = set()
    for lk in links:
        m = re.search(r"productdetail/(\d+)", lk["href"])
        if not m:
            continue
        pid = m.group(1)
        if pid in seen:
            continue
        seen.add(pid)
        found.append({"product_id": pid, "text": lk["text"].strip(), "href": lk["href"]})
    print("找到 %d 个产品链接" % len(found), flush=True)
    for it in found:
        print("  %s | %s" % (it["product_id"], it["text"][:80]), flush=True)
    with open("/root/gogo/search_%s.json" % keyword, "w", encoding="utf-8") as f:
        json.dump({"keyword": keyword, "url": page.url, "products": found}, f, ensure_ascii=False, indent=2)
    with open("/root/gogo/search_%s_api.log" % keyword, "w", encoding="utf-8") as f:
        f.write("\n".join(api_calls))
    browser.close()

print("DONE %d" % len(found))
