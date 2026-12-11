# -*- coding: utf-8 -*-
"""Case Q replay 2026-12-11: guest 2026-12-11 01:25-01:37, wants 5+ room
detached villa with hot spring, 15 people, Dec 26-27. Production pushed
Sanying villa 829 as total, then a 3-room villa, then said no 5-room found
(but 51584324 five-room hot-spring villa is on sale).
Run on server (reads dify_api_key from /root/gogo/wechat_direct_config.json).
"""
import json, time, urllib.request, urllib.error

API = "https://api.dify.ai/v1/chat-messages"
CFG = "/root/gogo/wechat_direct_config.json"
OUT = "/tmp/realcase_20261211_caseQ.jsonl"

cfg = json.load(open(CFG))
key = cfg.get("dify_api_key") or cfg.get("api_key") or cfg.get("dify_key")

def ask(query, conv="", user="verify-realcase-20261211-caseQ"):
    body = json.dumps({"inputs": {}, "query": query, "response_mode": "blocking",
                       "conversation_id": conv, "user": user}).encode()
    req = urllib.request.Request(API, data=body, headers={
        "Authorization": "Bearer " + key, "Content-Type": "application/json"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=150) as r:
            d = json.load(r)
    except urllib.error.HTTPError as e:
        return "", conv, "HTTP %s" % e.code, time.time() - t0
    except Exception as e:
        return "", conv, "ERR %r" % (e,), time.time() - t0
    return d.get("answer", ""), d.get("conversation_id", conv), "", time.time() - t0

def has(a, *words):
    a2 = a.replace(" ", "")
    return any(w.replace(" ", "") in a2 for w in words)

CASES = [
 ("Q-Villa5Room", "guest 2026-12-11 01:25-01:37",
  [("有多房的独栋别墅吗",
    [("ask-criteria-not-only-hotelname",
      lambda a: has(a, "别墅", "几房", "几个人", "哪天", "日期", "温泉"))]),
   ("有温泉的，从化或者其他地方都可以12月26-27号，15人左右，需要5房以上",
    [("address-5room-15people",
      lambda a: has(a, "5房", "五房", "15人", "十五人", "没查到", "核对"))]),
   ("我需要独栋别墅，怎么下单呢",
    [("order-steps", lambda a: has(a, "下单", "卡片", "预约短信")),
     ("keep-5room-need",
      lambda a: has(a, "5房", "五房", "15人", "没查到", "核对", "51584324"))]),
   ("5房以上独栋别墅有推荐吗",
    [("recommend-or-honest-none",
      lambda a: has(a, "五房", "5房", "六房", "6房", "没查到", "暂时没有", "核对"))]),
  ]),
]

def main():
    total = passed = 0
    for cname, src, turns in CASES:
        conv = ""
        print("=== %s ===" % cname, flush=True)
        for q, checks in turns:
            a, conv, err, dt = ask(q, conv)
            total += 1
            fails = []
            if err:
                fails.append("call-fail %s" % err)
            else:
                for chk_name, fn in checks:
                    try:
                        ok = bool(fn(a))
                    except Exception:
                        ok = False
                    if not ok:
                        fails.append(chk_name)
            ok_all = not fails
            if ok_all:
                passed += 1
            rec = {"case": cname, "query": q, "pass": ok_all, "fails": fails,
                   "secs": round(dt, 1), "answer": a}
            with open(OUT, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            print(("PASS " if ok_all else "FAIL ") + q + " | " +
                  ("; ".join(fails) if fails else "ok") + " | %.1fs | %s" % (
                      dt, a[:300].replace("\n", " ")), flush=True)
    print("TOTAL %d/%d PASS" % (passed, total), flush=True)

if __name__ == "__main__":
    main()
