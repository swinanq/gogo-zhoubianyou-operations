import json, urllib.request, urllib.error

API = "https://api.dify.ai/v1/chat-messages"
CFG = "/root/gogo/wechat_direct_config.json"
MARKER = "\u3010\u4ea7\u54c1\u5361\u3011"

cfg = json.load(open(CFG))
key = cfg.get("dify_api_key") or cfg.get("api_key") or cfg.get("dify_key")
if not key:
    print("NO KEY, cfg keys:", list(cfg.keys()))
    raise SystemExit(1)

def ask(query, conv="", user="verify-publish-35"):
    body = json.dumps({"inputs": {}, "query": query, "response_mode": "blocking",
                       "conversation_id": conv, "user": user}).encode()
    req = urllib.request.Request(API, data=body, headers={
        "Authorization": "Bearer " + key, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=150) as r:
            d = json.load(r)
    except urllib.error.HTTPError as e:
        return "", "", "HTTP %s %s" % (e.code, e.read()[:200])
    except Exception as e:
        return "", "", "ERR %r" % (e,)
    return d.get("answer", ""), d.get("conversation_id", conv), ""

def card(answer):
    i = answer.find(MARKER)
    if i < 0:
        return None, None
    rest = answer[i + len(MARKER):].strip()
    line = rest.split("\n", 1)[0].strip()
    if not line.startswith("{"):
        parts = rest.split("\n", 1)
        line = parts[1].strip().split("\n", 1)[0] if len(parts) > 1 else ""
    try:
        obj, end = json.JSONDecoder().raw_decode(line)
        return obj, line[end:].strip()
    except Exception:
        return "BADJSON:" + line[:120], None

def check(name, cond, evidence):
    print(("PASS" if cond else "FAIL"), name, "|", str(evidence)[:220].replace("\n", " "))
    return bool(cond)

results = []

# Conv A: 南沙主流程
a1, convA, err = ask("南沙花园酒店")
c1, tr1 = card(a1) if not err else (None, None)
title1 = str(c1.get("title", "")) if isinstance(c1, dict) else ""
ok_d = isinstance(c1, dict) and "50265389" in str(c1.get("url", "")) and len(title1) <= 35 and title1.count("南沙花园酒店") <= 1
results.append(check("(d)南沙卡标题短无重复", ok_d, title1 or (err or a1[:200])))
results.append(check("(g)发卡引导下单", "点上面卡片可以直接下单" in a1, err or a1[:200]))
results.append(check("(h)卡后预约短信提示", ("预约短信" in a1) and ("点链接" in a1), err or a1[:200]))
results.append(check("(f)选套餐跟进用您", ("您" in a1) and ("帮你" not in a1), err or a1[:200]))

a2, convA, err = ask("有其他房型吗", convA)
c2, tr2 = card(a2) if not err else (None, None)
same_card = isinstance(c2, dict) and "50265389" in str(c2.get("url", ""))
ok_e = ("799" in a2) and ("暂无其他房型" not in a2) and not same_card
results.append(check("(e)有其他房型吗列出其他房型", ok_e, err or a2[:200]))

a3, convA, err = ask("晚餐有自助餐吗？", convA)
ok_j1 = ("没有" in a3 or "不含" in a3) and ("哪家酒店" not in a3) and ("自助早餐" in a3)
results.append(check("(j)晚餐有自助餐吗直接答", ok_j1, err or a3[:200]))
a4, convA, err = ask("含早餐吗？", convA)
ok_j2 = ("含" in a4) and ("哪家酒店" not in a4) and ("自助早餐" in a4)
results.append(check("(j)含早餐吗直接答", ok_j2, err or a4[:200]))

a5, convA, err = ask("12月5号有房吗", convA)
c5, tr5 = card(a5) if not err else (None, None)
ok_i = ("有房" in a5) and (("不用加收" in a5) or (("加收" in a5) and ("¥" in a5)))
results.append(check("(i)房态三点", ok_i, err or a5[:200]))
ok_card5 = isinstance(c5, dict) and "50265389" in str(c5.get("url", ""))
results.append(check("(回归)房态带卡", ok_card5, c5 if c5 else (err or a5[:200])))

a6, convA, err = ask("怎么下单", convA)
ok_h2 = ("预约短信" in a6) and (("补差价" in a6) or ("加收" in a6)) and (("1-2" in a6) or ("1–2" in a6))
results.append(check("(h)怎么下单五步", ok_h2, err or a6[:200]))

# Conv B: 肇庆 + 比较
b1, convB, err = ask("肇庆温德姆")
cb1, trb1 = card(b1) if not err else (None, None)
ok_a1 = isinstance(cb1, dict) and "43787439" in str(cb1.get("url", "")) and "858" in str(cb1.get("title", ""))
results.append(check("(a)肇庆858 #1", ok_a1, cb1 if cb1 else (err or b1[:200])))
title_b = str(cb1.get("title", "")) if isinstance(cb1, dict) else ""
ok_db = isinstance(cb1, dict) and len(title_b) <= 35 and title_b.count("肇庆七星岩温德姆") <= 1
results.append(check("(d)肇庆卡标题短无重复", ok_db, title_b or (err or b1[:200])))

b2, convB, err = ask("1088元和858元的有什么区别", convB)
ok_b = ("1088" in b2) and ("858" in b2) and ("价格没对上" not in b2) and (("区别" in b2) or ("便宜" in b2) or ("不同" in b2))
results.append(check("(b)比较1088 vs 858真对比", ok_b, err or b2[:200]))

# Conv C/D: 肇庆一致性
c_ask, _, err = ask("肇庆温德姆")
cc, _ = card(c_ask) if not err else (None, None)
ok_a2 = isinstance(cc, dict) and "43787439" in str(cc.get("url", ""))
results.append(check("(a)肇庆858 #2", ok_a2, cc if cc else (err or c_ask[:200])))
d_ask, _, err = ask("肇庆温德姆")
dd, _ = card(d_ask) if not err else (None, None)
ok_a3 = isinstance(dd, dict) and "43787439" in str(dd.get("url", ""))
results.append(check("(a)肇庆858 #3", ok_a3, dd if dd else (err or d_ask[:200])))

# Conv E: 包含排版
e1, _, err = ask("南沙套餐含什么")
ce1, tre1 = card(e1) if not err else (None, None)
ok_c = isinstance(ce1, dict) and "50265389" in str(ce1.get("url", "")) and ("❀" not in e1) and ("、、" not in e1) and ("；、" not in e1) and ("从林" not in e1) and ("自助早餐" in e1)
results.append(check("(c)包含排版干净", ok_c, err or e1[:200]))

# Conv F: 入住时间 + 新话题
f1, convF, err = ask("南沙花园几点可以入住")
ok_reg = ("15:00" in f1) and ("12:00" in f1)
results.append(check("(回归)入住时间15:00/12:00", ok_reg, err or f1[:200]))
f2, convF, err = ask("有什么优惠？", convF)
results.append(check("(k)有什么优惠不提南沙", "南沙" not in f2, err or f2[:200]))
f3, convF, err = ask("换一家，肇庆温德姆", convF)
cf3, _ = card(f3) if not err else (None, None)
ok_k2 = isinstance(cf3, dict) and "43787439" in str(cf3.get("url", "")) and ("南沙" not in f3)
results.append(check("(k)换一家切肇庆858", ok_k2, cf3 if cf3 else (err or f3[:200])))

# Conv G: 问候
g1, _, err = ask("你好")
results.append(check("(f)问候用您", ("您" in g1), err or g1[:200]))

print("=== SUMMARY: %d/%d PASS ===" % (sum(results), len(results)))
