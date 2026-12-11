import json, urllib.request, urllib.error

API = "https://api.dify.ai/v1/chat-messages"
CFG = "/root/gogo/wechat_direct_config.json"
MARKER = "\u3010\u4ea7\u54c1\u5361\u3011"

cfg = json.load(open(CFG))
key = cfg.get("dify_api_key") or cfg.get("api_key") or cfg.get("dify_key")

def ask(query, conv="", user="selftest-36"):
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

def card_title(answer):
    i = answer.find(MARKER)
    if i < 0:
        return None
    rest = answer[i + len(MARKER):].strip()
    line = rest.split("\n", 1)[0].strip()
    if not line.startswith("{"):
        parts = rest.split("\n", 1)
        line = parts[1].strip().split("\n", 1)[0] if len(parts) > 1 else ""
    try:
        obj, end = json.JSONDecoder().raw_decode(line)
        return obj.get("title", "?")
    except Exception:
        return "BADJSON"

def show(turn, q, a, err=""):
    print("=" * 64)
    print("Q%d: %s" % (turn, q))
    if err:
        print("ERR: %s" % err)
        return
    t = card_title(a)
    # strip waiting prompt and card json for readable text
    txt = a.replace("在查询中，请稍等片刻", "")
    i = txt.find(MARKER)
    if i >= 0:
        # keep text before and after the card line
        before = txt[:i]
        rest = txt[i + len(MARKER):]
        # drop the first line (json) after marker
        parts = rest.split("\n", 1)
        after = parts[1] if len(parts) > 1 else ""
        txt = (before + after).strip()
    txt = " ".join(txt.split())
    print("CARD: %s" % (t if t else "none"))
    print("A%d: %s" % (turn, txt[:600]))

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

print("\n=== SELFTEST DONE ===")
