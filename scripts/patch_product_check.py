import re

path = "/root/gogo/product_check.py"
src = open(path, encoding="utf-8").read()

old_sig = "def parse_product_body(body, product_id):"
new_sig = """def parse_product_body(body, product_id, expected_hotel=None):
    # 校验1：页面不能是首页（首页含 TOP 榜单且无产品详情字段）
    has_detail_marker = any(k in body for k in ("停售时间", "使用日期", "预约日期", "产品编号", "已抢"))
    if "TOP 1" in body and not has_detail_marker:
        raise ValueError("页面疑似首页而非产品详情页（无停售/使用日期等详情字段），拒绝返回假数据")
"""
assert old_sig in src
src = src.replace(old_sig, new_sig, 1)

old_ret = '    room_link = ""\n    m = re.search(r"https://s\\.zowoyoo\\.com/[A-Za-z0-9]+", body)\n    if m:\n        room_link = m.group(0)\n    return {'
new_ret = '    room_link = ""\n    m = re.search(r"https://s\\.zowoyoo\\.com/[A-Za-z0-9]+", body)\n    if m:\n        room_link = m.group(0)\n    # 校验3：价格必须读到\n    if price is None:\n        raise ValueError("未读到价格，产品可能不存在或已下架，拒绝返回假数据")\n    # 校验4：如指定了期望酒店名，酒店名或标题必须包含它，否则是错店数据\n    if expected_hotel:\n        hay = (hotel or "") + "|" + (title or "")\n        if expected_hotel not in hay:\n            raise ValueError("酒店名不符：期望[%s]，实际酒店[%s]标题[%s]，拒绝错店数据" % (expected_hotel, hotel, title[:40]))\n    return {'
assert old_ret in src
src = src.replace(old_ret, new_ret, 1)

old_q = "def query_product(product_id):"
new_q = "def query_product(product_id, expected_hotel=None):"
assert old_q in src
src = src.replace(old_q, new_q, 1)

old_call = '        info = parse_product_body(body, product_id)'
new_call = '        # 校验0：当前 URL 必须仍是该产品详情页，否则是被重定向到首页/别处\n        cur_url = page.url\n        if "productdetail/%s" % product_id not in cur_url:\n            raise ValueError("页面已不在产品详情页，当前URL=%s，拒绝返回假数据" % cur_url)\n        info = parse_product_body(body, product_id, expected_hotel)'
assert old_call in src
src = src.replace(old_call, new_call, 1)

old_main = 'if __name__ == "__main__":\n    pid = sys.argv[1] if len(sys.argv) > 1 else "45214230"\n    print(json.dumps(query_product(pid), ensure_ascii=False, indent=2))'
new_main = 'if __name__ == "__main__":\n    pid = sys.argv[1] if len(sys.argv) > 1 else "45214230"\n    eh = sys.argv[2] if len(sys.argv) > 2 else None\n    print(json.dumps(query_product(pid, eh), ensure_ascii=False, indent=2))'
assert old_main in src
src = src.replace(old_main, new_main, 1)

open(path, "w", encoding="utf-8").write(src)
print("patched OK")
