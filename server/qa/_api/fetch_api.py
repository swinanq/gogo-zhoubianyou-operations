import json, os, time, urllib.request, urllib.parse

BASE = "http://111.230.136.47"
OUT = os.path.expanduser("~/workspace/goals/tencent-cloud-lighthouse-38-yuan-server-grab/files/qa/_api")
os.makedirs(OUT, exist_ok=True)

JOBS = [
    ("南沙花园", 50265389),
    ("南沙花园", 45214230),
    ("禅泉", 50948384),
    ("西溪", 50499663),
    ("西溪", 50056327),
    ("三正", 51036388),
    ("金海湾嘉华", 49225927),
    ("九龙湖公主", 50263382),
    ("九龙湖国王", 50263387),
    ("凯宾利花园", 49790708),
]
SEARCH_JOBS = [
    ("清泉湾", "清泉湾"),
    ("橄榄泉", "橄榄泉"),
    ("白水寨", "白水寨"),
]

def fetch(url, timeout=170):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")

def fetch_json(url, tries=3):
    last = None
    for i in range(tries):
        try:
            body = fetch(url)
            data = json.loads(body)
            if isinstance(data, dict) and data.get("error"):
                raise ValueError("server error: %s" % data.get("error"))
            return body, data
        except Exception as e:
            last = e
            print("  attempt %d failed: %s" % (i + 1, e), flush=True)
            time.sleep(15)
    print("  FAILED after %d tries: %s" % (tries, last), flush=True)
    return None, None

def extract_products(data):
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for k in ("products", "results", "data", "items", "list"):
            v = data.get(k)
            if isinstance(v, list):
                return v
    return []

for hotel, kw in SEARCH_JOBS:
    url = BASE + "/search?hotel=" + urllib.parse.quote(kw)
    print("[search] %s" % hotel, flush=True)
    body, data = fetch_json(url)
    if body:
        with open(os.path.join(OUT, "%s_search.json" % hotel), "w", encoding="utf-8") as f:
            f.write(body)
        prods = extract_products(data)
        print("  products: %d" % len(prods), flush=True)
        if prods:
            p0 = prods[0]
            pid = p0.get("product_id") or p0.get("infoId")
            print("  first: %s id=%s" % (p0.get("title"), pid), flush=True)
            if pid:
                JOBS.append((hotel, int(pid)))
    time.sleep(2)

for hotel, pid in JOBS:
    url = "%s/query?product_id=%s" % (BASE, pid)
    print("[query] %s %s" % (hotel, pid), flush=True)
    body, data = fetch_json(url)
    if body:
        with open(os.path.join(OUT, "%s_%s.json" % (hotel, pid)), "w", encoding="utf-8") as f:
            f.write(body)
        print("  saved %d chars" % len(body), flush=True)
    time.sleep(2)

print("DONE", flush=True)
