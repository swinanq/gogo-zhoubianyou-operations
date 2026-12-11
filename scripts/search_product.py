#!/usr/bin/env python3
"""按酒店名搜自我游产品（供常驻查询服务 /search 调用）。

实现：无头浏览器打开站内搜索页 searchList，抓取页面本身调的
  GET task-api.zowoyoo.com/api/product/common/products?key=酒店名...
返回体，直接取结构化产品列表，不从整页文字抓、不点详情页。
返回的 price 是接口价（实测比标题价低约 ¥10，如 988 vs 标题 999），
标题价以 infoTitle 为准；要核准价再拿 product_id 调 /query。
"""
import json
import time
from datetime import datetime
from urllib.parse import quote

from playwright.sync_api import sync_playwright

CHROME = "/root/gogo/chrome-linux64/chrome"
SHOP = "orderCustId=6870281&parentCustId=6867391&userId="


def _find_list(o, depth=0):
    if isinstance(o, list) and o and isinstance(o[0], dict):
        return o
    if isinstance(o, dict) and depth < 5:
        for v in o.values():
            r = _find_list(v, depth + 1)
            if r:
                return r
    return None


def search_hotels(keyword, result_num=10):
    keyword = (keyword or "").strip()
    if not keyword:
        raise ValueError("hotel 不能为空，如 /search?hotel=西溪")
    if len(keyword) > 30:
        raise ValueError("hotel 太长")
    t0 = time.time()
    url = "https://qylt.ziwoyou.net/newb2c/searchList?keyword=%s&%s" % (quote(keyword), SHOP)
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
            if "/api/product/common/products" in u and resp.status == 200 and u not in captured:
                try:
                    captured[u] = resp.json()
                except Exception:
                    pass

        page.on("response", on_response)
        page.goto(url, wait_until="networkidle", timeout=60000)
        page.wait_for_timeout(4000)
        browser.close()
    if not captured:
        raise ValueError("搜索接口未返回数据（页面可能被拦截或关键词无结果）")
    data = next(iter(captured.values()))
    items = _find_list(data) or []
    candidates = []
    for it in items[:result_num]:
        pid = str(it.get("infoId") or "")
        if not pid.isdigit():
            continue
        candidates.append({
            "product_id": pid,
            "title": it.get("infoTitle") or "",
            "api_price": it.get("price"),
            "sale_price": it.get("salePrice"),
            "market_price": it.get("marketPrice"),
            "area": it.get("areaName") or "",
            "view_name": it.get("viewName") or "",
            "sold_pct": it.get("progressBar"),
            "valid_until": it.get("validityCon") or "",
            "is_sell_out": bool(it.get("isSellOut")),
        })
    return {
        "ok": True,
        "keyword": keyword,
        "count": len(candidates),
        "candidates": candidates,
        "note": "price 为接口价，实测比标题价低约 ¥10；标题价以 title 为准，核准价请拿 product_id 调 /query",
        "elapsed_seconds": round(time.time() - t0, 1),
        "searched_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }


if __name__ == "__main__":
    import sys
    kw = sys.argv[1] if len(sys.argv) > 1 else "西溪"
    print(json.dumps(search_hotels(kw), ensure_ascii=False, indent=2))
