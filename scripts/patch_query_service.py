path = "/root/gogo/query_service.py"
src = open(path, encoding="utf-8").read()

# 1. 读取 expected_hotel 参数
old = '''        qs = parse_qs(u.query)
        pid = (qs.get("product_id") or [""])[0].strip()
        if not pid.isdigit():
            _send(self, 400, {"ok": False, "error": "product_id 必须是数字，如 /query?product_id=45214230"})
            return
'''
new = '''        qs = parse_qs(u.query)
        pid = (qs.get("product_id") or [""])[0].strip()
        if not pid.isdigit():
            _send(self, 400, {"ok": False, "error": "product_id 必须是数字，如 /query?product_id=45214230"})
            return
        expected_hotel = (qs.get("expected_hotel") or [""])[0].strip() or None
        cache_key = pid + "|" + (expected_hotel or "")
'''
assert old in src
src = src.replace(old, new, 1)

# 2. 缓存键改用 cache_key（两处：锁前复查与锁后复查）
old1 = '''        # 缓存命中直接返回
        with _cache_lock:
            hit = _cache.get(pid)'''
new1 = '''        # 缓存命中直接返回
        with _cache_lock:
            hit = _cache.get(cache_key)'''
assert old1 in src
src = src.replace(old1, new1, 1)

old2 = '''            with _cache_lock:
                hit = _cache.get(pid)
                if hit and time.time() - hit[0] < CACHE_TTL:'''
new2 = '''            with _cache_lock:
                hit = _cache.get(cache_key)
                if hit and time.time() - hit[0] < CACHE_TTL:'''
assert old2 in src
src = src.replace(old2, new2, 1)

# 3. 调用 query_product 时传入 expected_hotel，缓存写入改用 cache_key
old3 = '''            print("[%s] 开始查询产品 %s" % (_now(), pid), flush=True)
            result = query_product(pid)
            result["cached"] = False
            with _cache_lock:
                _cache[pid] = (time.time(), result)'''
new3 = '''            print("[%s] 开始查询产品 %s 期望酒店=%s" % (_now(), pid, expected_hotel), flush=True)
            result = query_product(pid, expected_hotel)
            result["cached"] = False
            with _cache_lock:
                _cache[cache_key] = (time.time(), result)'''
assert old3 in src
src = src.replace(old3, new3, 1)

open(path, "w", encoding="utf-8").write(src)
print("patched query_service OK")
