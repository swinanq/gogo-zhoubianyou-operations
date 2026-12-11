import json, urllib.request, urllib.error

API = "https://api.dify.ai/v1/chat-messages"
CFG = "/root/gogo/wechat_direct_config.json"
MARKER = "\u3010\u4ea7\u54c1\u5361\u3011"

cfg = json.load(open(CFG))
key = cfg.get("dify_api_key") or cfg.get("api_key") or cfg.get("dify_key")

def ask(query, conv="", user="selftest-38"):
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

def show(turn, q, a, err=""):
    print("=" * 70)
    print("Q%d: %s" % (turn, q))
    if err:
        print("ERR: %s" % err)
        return
    leak = ("<!--" in a) or ("</think>" in a) or ("[ENDTHINKFLAG]" in a)
    print("raw_len=%d has_card=%s leak=%s" % (len(a), MARKER in a, leak))
    print("RAW: %r" % a[:600])

print("\n########## JOURNEY 1: 南沙订房全流程 ##########")
conv = ""
turn = 0
for q in ["你好", "南沙花园酒店", "有其他房型吗", "园景双床房", "12月5号有房吗", "这个套餐包含了什么", "晚餐有自助餐吗？", "怎么下单"]:
    turn += 1
    a, conv, err = ask(q, conv)
    show(turn, q, a, err)

print("\n########## JOURNEY 2: 肇庆比较 + 换酒店 + 改日期 ##########")
conv = ""
turn = 0
for q in ["肇庆温德姆", "1088元和858元的有什么区别", "12月10号有房吗", "换一家，南沙花园酒店", "12月3号有房吗"]:
    turn += 1
    a, conv, err = ask(q, conv)
    show(turn, q, a, err)

print("\n=== SELFTEST38 DONE ===")
