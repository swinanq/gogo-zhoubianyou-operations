# -*- coding: utf-8 -*-
"""
GoGo周边游 酒店比价工具 v1
用法: python price_compare.py
输入酒店名和入住日期, 自动打开携程/去哪儿/飞猪/美团搜索页,
截获价格接口 JSON + 页面文字, 输出各平台价格到 results.csv
原理: DrissionPage 驱动本机真实 Chrome (家庭宽带 IP), 监听接口响应.
首次运行请先在打开的浏览器里把各平台登录好, 登录状态保存在 ./chrome_profile
"""
import csv, json, re, sys, time
from datetime import date, timedelta
from urllib.parse import quote

try:
    from DrissionPage import ChromiumPage, ChromiumOptions
except ImportError:
    print("请先安装: pip install DrissionPage")
    sys.exit(1)

CHANNELS = [
    ("携程", "https://hotels.ctrip.com/hotels/list?checkin={ci}&checkout={co}&searchWord={kw}", "fetchHotelList"),
    ("去哪儿", "https://hotel.qunar.com/city/guangzhou/?fromDate={ci}&toDate={co}&keywords={kw}", None),
    ("飞猪", "https://hotel.fliggy.com/hotel_list3.htm?checkIn={ci}&checkOut={co}&keywords={kw}", None),
    ("美团", "https://hotel.meituan.com/guangzhou/?checkin={ci}&checkout={co}&q={kw}", None),
]

PRICE_RE = re.compile(r"[¥￥]\s?(\d{3,5})")

def extract_prices_from_json(obj, hotel_kw, out, depth=0):
    if depth > 8:
        return
    if isinstance(obj, dict):
        name = ""
        for k in ("name", "hotelName", "title"):
            if isinstance(obj.get(k), str):
                name = obj[k]
                break
        if hotel_kw[:4] in name:
            for k, v in obj.items():
                if isinstance(v, (int, float)) and 100 <= v <= 20000 and "price" in k.lower():
                    out.append((name, k, v))
        for v in obj.values():
            extract_prices_from_json(v, hotel_kw, out, depth + 1)
    elif isinstance(obj, list):
        for v in obj:
            extract_prices_from_json(v, hotel_kw, out, depth + 1)

def check_channel(page, name, url_tpl, listen_kw, hotel, ci, co):
    url = url_tpl.format(ci=ci, co=co, kw=quote(hotel))
    print(f"\n=== {name} ===\n{url}")
    results = []
    try:
        if listen_kw:
            page.listen.start(listen_kw)
        page.get(url)
        time.sleep(6)
        if listen_kw:
            for packet in page.listen.steps(timeout=8):
                try:
                    body = packet.response.body
                    if isinstance(body, str):
                        body = json.loads(body)
                    found = []
                    extract_prices_from_json(body, hotel, found)
                    results.extend(found)
                except Exception:
                    pass
                break
            page.listen.stop()
        text = page.html or ""
        if hotel[:4] in text:
            prices = sorted(set(int(p) for p in PRICE_RE.findall(text) if 150 <= int(p) <= 20000))
            if prices:
                results.append((hotel, "页面最低价候选", prices[0]))
        if "登录" in (page.title or ""):
            print(f"{name}: 跳到登录页, 请在浏览器里登录后重跑")
    except Exception as e:
        print(f"{name}: 出错 {e}")
    if results:
        for n, k, v in results[:10]:
            print(f"  {n} | {k} | ¥{v}")
    else:
        print(f"  {name}: 没抓到价格 (可能要登录/验证码/页面改版)")
    return [(name, n, k, v) for n, k, v in results]

def main():
    hotel = input("酒店名字: ").strip()
    default_ci = (date.today() + timedelta(days=(5 - date.today().weekday()) % 7 or 7)).isoformat()
    ci = input(f"入住日期 YYYY-MM-DD (回车默认 {default_ci}): ").strip() or default_ci
    co = (date.fromisoformat(ci) + timedelta(days=1)).isoformat()
    our = input("我们价格 (可空): ").strip()

    co_opts = ChromiumOptions()
    co_opts.set_user_data_path("./chrome_profile")
    page = ChromiumPage(co_opts)

    all_rows = []
    for name, tpl, listen_kw in CHANNELS:
        all_rows.extend(check_channel(page, name, tpl, listen_kw, hotel, ci, co))

    print("\n========== 比价结果 ==========")
    print(f"酒店: {hotel}  入住: {ci}  我们价: {our or '-'}")
    for ch, n, k, v in all_rows:
        diff = ""
        if our.isdigit():
            diff = f"  差 {int(v) - int(our):+d}"
        print(f"{ch} | {n} | {k} | ¥{v}{diff}")

    with open("results.csv", "a", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        for ch, n, k, v in all_rows:
            w.writerow([date.today().isoformat(), hotel, ci, ch, n, k, v, our])
    print("\n已保存到 results.csv")
    input("按回车关闭浏览器...")

if __name__ == "__main__":
    main()
