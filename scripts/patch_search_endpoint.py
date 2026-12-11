path = "/root/gogo/query_service.py"
src = open(path, encoding="utf-8").read()

# 1. 引入 search_hotels
old = "from product_check import query_product"
new = "from product_check import query_product\nfrom search_product import search_hotels"
assert old in src
src = src.replace(old, new, 1)

# 2. 入口说明加上 /search
old = '''        if u.path == "/":
            _send(self, 200, {
                "service": "gogo-query",
                "usage": "/query?product_id=45214230",
                "health": "/health",
                "note": "每次查询走无头浏览器，约 25-40 秒；15 分钟内重复查同一产品直接返回缓存",
            })
            return'''
new = '''        if u.path == "/":
            _send(self, 200, {
                "service": "gogo-query",
                "usage": "/query?product_id=45214230",
                "search": "/search?hotel=西溪",
                "health": "/health",
                "note": "每次查询走无头浏览器，约 25-40 秒；15 分钟内重复查同一产品直接返回缓存",
            })
            return'''
assert old in src
src = src.replace(old, new, 1)

# 3. 在 /query 分支前插入 /search 分支
old = '''        if u.path != "/query":
            _send(self, 404, {"ok": False, "error": "unknown path, use /query?product_id=..."})
            return
'''
new = '''        if u.path == "/search":
            qs = parse_qs(u.query)
            hotel = (qs.get("hotel") or [""])[0].strip()
            if not hotel:
                _send(self, 400, {"ok": False, "error": "hotel 不能为空，如 /search?hotel=西溪"})
                return
            cache_key = "search|" + hotel
            with _cache_lock:
                hit = _cache.get(cache_key)
                if hit and time.time() - hit[0] < CACHE_TTL:
                    result = dict(hit[1])
                    result["cached"] = True
                    result["cache_age_seconds"] = round(time.time() - hit[0])
                    _send(self, 200, result)
                    return
            acquired = _query_lock.acquire(timeout=180)
            if not acquired:
                _send(self, 503, {"ok": False, "error": "busy", "hint": "另一查询正在进行，请 30 秒后重试"})
                return
            try:
                with _cache_lock:
                    hit = _cache.get(cache_key)
                    if hit and time.time() - hit[0] < CACHE_TTL:
                        result = dict(hit[1])
                        result["cached"] = True
                        result["cache_age_seconds"] = round(time.time() - hit[0])
                        _send(self, 200, result)
                        return
                print("[%s] 开始按酒店名搜索 %s" % (_now(), hotel), flush=True)
                result = search_hotels(hotel)
                result["cached"] = False
                with _cache_lock:
                    _cache[cache_key] = (time.time(), result)
                _send(self, 200, result)
            except Exception as e:
                print("[%s] 搜索酒店 %s 出错: %s" % (_now(), hotel, e), flush=True)
                _send(self, 500, {"ok": False, "error": str(e)[:300]})
            finally:
                _query_lock.release()
            return
        if u.path != "/query":
            _send(self, 404, {"ok": False, "error": "unknown path, use /query?product_id=... or /search?hotel=..."})
            return
'''
assert old in src
src = src.replace(old, new, 1)

open(path, "w", encoding="utf-8").write(src)
print("patched query_service search OK")
