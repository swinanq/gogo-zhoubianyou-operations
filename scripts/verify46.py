import json, urllib.request, urllib.error

API = "https://api.dify.ai/v1/chat-messages"
CFG = "/root/gogo/wechat_direct_config.json"
MARKER = "\u3010\u4ea7\u54c1\u5361\u3011"

cfg = json.load(open(CFG))
key = cfg.get("dify_api_key") or cfg.get("api_key") or cfg.get("dify_key")
if not key:
    print("NO KEY, cfg keys:", list(cfg.keys()))
    raise SystemExit(1)

def ask(query, conv="", user="verify-publish-46"):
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

def has_card(answer):
    return MARKER in answer

def check(name, cond, evidence):
    print(("PASS" if cond else "FAIL"), name, "|", str(evidence)[:220].replace("\n", " "), flush=True)
    return bool(cond)

results = []

# Conv A: 南沙主流程回归
a1, convA, err = ask("南沙花园酒店")
ok = ("50265389" in a1) and ("点上面卡片可以直接下单" in a1)
results.append(check("A1 南沙出卡+下单引导", ok, err or a1[:200]))
a2, convA, err = ask("晚餐有自助餐吗？", convA)
ok = (("没有" in a2) or ("不含" in a2)) and ("哪家酒店" not in a2)
results.append(check("A2 跟进问晚餐直接答", ok, err or a2[:200]))
a3, convA, err = ask("12月5号有房吗", convA)
ok = ("有房" in a3) and (("不用加收" in a3) or (("加收" in a3) and ("¥" in a3)))
results.append(check("A3 房态三点", ok, err or a3[:200]))

# Conv B: E 两房反问 (#45)
b1, convB, err = ask("广州南沙花园酒店")
b2, convB, err = ask("这个两房的只有2大+1小早餐吗？", convB)
ok = ("是图里这款吗" in b2) and ("套餐内没有" not in b2)
results.append(check("B E两房反问是哪一款", ok, err or b2[:200]))

# Conv C: 已购买后转售后 (#45 + 模版2)
c1, convC, err = ask("买了哈")
ok = ("收到，谢谢支持" in c1) and ("订单号" in c1) and ("1 小时内" in c1) and (not has_card(c1))
results.append(check("C1 买了哈=模版2原话无卡", ok, err or c1[:200]))
c2, convC, err = ask("收到短信啦，是否到时候直接去就好了？", convC)
ok = ("身份证" in c2) and (not has_card(c2)) and ("点上面卡片" not in c2)
results.append(check("C2 已购买后问到店=售后无卡", ok, err or c2[:200]))

# Conv D: 券号 (#45 + 模版5)
d1, convD, err = ask("这个券号怎么调？")
ok = ("您先抢购" in d1) and ("短信中有券号" in d1) and ("转人工" not in d1) and ("转接人工" not in d1)
results.append(check("D 券号=模版5原话不转人工", ok, err or d1[:200]))

# Conv E: 链接区分 (#44/#45)
e1, convE, err = ask("你发我的网址就要填写这个呢")
ok = ("入住人姓名" in e1) and ("手机号" in e1) and ("入住日期" in e1) and ("房型选择" in e1)
results.append(check("E 下单页填四项", ok, err or e1[:200]))

# Conv F: 先拍晚约 (模版1)
f1, convF, err = ask("我可以先拍下来晚点约时间")
ok = ("下完把订单号发我" in f1) and ("盯预约短信" in f1) and ("13680237548" in f1)
results.append(check("F 先拍晚约=模版1原话", ok, err or f1[:200]))

# Conv G: 退改 (模版3)
g1, convG, err = ask("拍下不约可以退吗")
ok = ("拍下不约可退，预约成功不退改" in g1)
results.append(check("G 退改=模版3原话", ok, err or g1[:200]))

# Conv H: 预约流程 (模版4)
h1, convH, err = ask("拍下后怎么预约")
ok = ("拍下后会收到短信，在短信中预约日期即可" in h1)
results.append(check("H 预约流程=模版4原话", ok, err or h1[:200]))

# Conv I: 有其他房型吗 (回归 #41)
i1, convI, err = ask("南沙花园酒店")
i2, convI, err = ask("有其他房型吗", convI)
ok = ("799" in i2) and ("暂无其他房型" not in i2)
results.append(check("I 有其他房型吗列出其他房型", ok, err or i2[:200]))

print("TOTAL %d/%d PASS" % (sum(results), len(results)), flush=True)
