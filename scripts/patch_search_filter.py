path = "/root/gogo/search_product.py"
src = open(path, encoding="utf-8").read()

old = """    candidates = []
    for it in items[:result_num]:
        pid = str(it.get("infoId") or "")
        if not pid.isdigit():
            continue
        candidates.append({"""
new = """    from datetime import date as _date
    today = _date.today()
    candidates = []
    expired_count = 0
    for it in items[:result_num]:
        pid = str(it.get("infoId") or "")
        if not pid.isdigit():
            continue
        # 过滤过期产品：有效期已过，或已售罄，或售卖截止时间已过，都不要
        valid_until = (it.get("validityCon") or "").strip()
        expired = False
        if valid_until:
            try:
                y, m, d = [int(x) for x in valid_until.split("-")[:3]]
                if _date(y, m, d) < today:
                    expired = True
            except Exception:
                pass
        if it.get("isSellOut"):
            expired = True
        end_ts = it.get("orderEndDate")
        if isinstance(end_ts, (int, float)) and end_ts > 0 and end_ts / 1000 < time.time():
            expired = True
        if expired:
            expired_count += 1
            continue
        candidates.append({"""
assert old in src
src = src.replace(old, new, 1)

old2 = """    return {
        "ok": True,
        "keyword": keyword,
        "count": len(candidates),
        "candidates": candidates,"""
new2 = """    return {
        "ok": True,
        "keyword": keyword,
        "count": len(candidates),
        "expired_filtered": expired_count,
        "candidates": candidates,"""
assert old2 in src
src = src.replace(old2, new2, 1)

open(path, "w", encoding="utf-8").write(src)
print("patched search filter OK")
