import json, urllib.request, urllib.error

API = "https://api.dify.ai/v1/chat-messages"
CFG = "/root/gogo/wechat_direct_config.json"
MARKER = "\u3010\u4ea7\u54c1\u5361\u3011"

cfg = json.load(open(CFG))
key = cfg.get("dify_api_key") or cfg.get("api_key") or cfg.get("dify_key")
if not key:
    print("NO KEY, cfg keys:", list(cfg.keys()))
    raise SystemExit(1)

def ask(query, conv="", user="verify-publish-47"):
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

# A: 南沙主流程 + 有加收的报价总价 (50265389: 12/31 +100)
a1, convA, err = ask("南沙花园酒店")
ok = ("50265389" in a1) and ("点上面卡片可以直接下单" in a1)
results.append(check("A1 南沙出卡+下单引导", ok, err or a1[:200]))
a2, convA, err = ask("12月31号有房吗", convA)
ok = ("有房" in a2) and ("合计" in a2) and ("788" in a2)
results.append(check("A2 加收日报价总价合计788", ok, err or a2[:220]))

# B: 没房给替代日期 (公主 12/5 已约满)
b1, convB, err = ask("公主酒店12月5号有房吗")
ok = ("没房" in b1) and ("前后几天" in b1) and (("12月6号" in b1) or ("12月4号" in b1))
results.append(check("B 没房给替代日期", ok, err or b1[:220]))

# C: 兜底话术 4 条 (各新会话)
c1, _, err = ask("有自费项目吗")
results.append(check("C1 自费现场为准", "现场为准" in c1, err or c1[:200]))
c2, _, err = ask("能升房吗")
results.append(check("C2 升房前台为准", "前台酒店安排为准" in c2, err or c2[:200]))
c3, _, err = ask("特价票能不能退")
results.append(check("C3 特价票不可退改", "特价票不可退改" in c3, err or c3[:200]))
c4, _, err = ask("房态会变吗")
results.append(check("C4 房态会变动专答", "房态会变动" in c4, err or c4[:200]))

# D: 只报价格先确认酒店
d1, _, err = ask("599")
ok = (not has_card(d1)) and (("哪家酒店" in d1) or ("想问哪家" in d1))
results.append(check("D 只报599先问哪家无卡", ok, err or d1[:200]))

# E: 小孩身高主动问
e1, _, err = ask("2大1小去南沙")
ok = ("小孩身高" in e1) and (("1.35" in e1) or ("双床" in e1))
results.append(check("E 主动问小孩身高和床型", ok, err or e1[:220]))

# F: 查不到也要回一句
f1, _, err = ask("公主酒店房间里有几个插座")
ok = ("13680237548" in f1) or ("转人工" in f1)
results.append(check("F 查不到给电话或转人工", ok, err or f1[:220]))

# G: #46 模版回归
g1, _, err = ask("我可以先拍下来晚点约时间")
ok = ("下完把订单号发我" in g1) and ("13680237548" in g1)
results.append(check("G1 先拍晚约模版回归", ok, err or g1[:200]))
g2, _, err = ask("买了哈")
ok = ("收到，谢谢支持" in g2) and (not has_card(g2))
results.append(check("G2 买了哈模版回归无卡", ok, err or g2[:200]))

# H: E 两房反问回归
h1, convH, err = ask("广州南沙花园酒店")
h2, convH, err = ask("这个两房的只有2大+1小早餐吗？", convH)
ok = ("是图里这款吗" in h2) and ("套餐内没有" not in h2)
results.append(check("H E两房反问回归", ok, err or h2[:200]))

print("TOTAL %d/%d PASS" % (sum(results), len(results)), flush=True)
