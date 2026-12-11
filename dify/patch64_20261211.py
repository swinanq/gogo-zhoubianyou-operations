# -*- coding: utf-8 -*-
"""Patch #64: booking follow-up keeps current package.
Guest asks 怎么下单 without naming a new hotel: keep cv_pkg instead of
re-searching a generic phrase and switching product; booking answer link
built from match.pkg_no instead of stale cur_booking_link.
"""
import json

SRC = "/home/hatch/workspace/goals/dify-wechat-customer-service-integration/hidden_files/graph_fix63_20261211.json"
OUT = "/home/hatch/workspace/goals/dify-wechat-customer-service-integration/hidden_files/graph_fix64_20261211.json"

graph = json.load(open(SRC))
nodes = {n["id"]: n["data"] for n in graph["nodes"]}
code = nodes["match"]["code"]

anchor = """    has_pkg = sel is not None
    has_venue = bool(venue)"""
block = """    # 下单跟进：客人问怎么下单且没在原话里报新酒店时，沿用当前套餐，
    # 不要拿泛称重新搜索换掉产品（下单链接随之指错款）。
    if any(k in q for k in ["怎么下单", "怎么订", "怎么买"]) and str(cv_pkg or "").strip() and not (hotel and hotel in q):
        _keep_price = sel["api_price"] if sel and str(sel.get("pid")) == str(cv_pkg).strip() else 0
        sel = {"pid": str(cv_pkg).strip(), "api_price": _keep_price, "title": "", "view_name": str(cv_venue or "").strip(), "short": "", "valid_until": ""}
        venue = str(cv_venue or "").strip() or venue
        auto_pref = "booking_keep_pkg"
"""
assert anchor in code and "booking_keep_pkg" not in code
code = code.replace(anchor, block + anchor, 1)
compile(code, "match", "exec")
nodes["match"]["code"] = code

ans = nodes["ans_booking"]["answer"]
old_link = "{{#conversation.cur_booking_link#}}"
new_link = "https://qylt.ziwoyou.net/newb2c/productdetail/{{#match.pkg_no#}}?treeId=12&orderCustId=6870281&parentCustId=6867391&userId="
assert old_link in ans
nodes["ans_booking"]["answer"] = ans.replace(old_link, new_link)

with open(OUT, "w", encoding="utf-8") as f:
    json.dump(graph, f, ensure_ascii=False)
print("wrote", OUT)
