import json, urllib.request, urllib.error

API = "https://api.dify.ai/v1/chat-messages"
CFG = "/root/gogo/wechat_direct_config.json"
MARKER = "\u3010\u4ea7\u54c1\u5361\u3011"

cfg = json.load(open(CFG))
key = cfg.get("dify_api_key") or cfg.get("api_key") or cfg.get("dify_key")

def ask(query, conv="", user="diag-real"):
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
    print("RAW: %r" % a[:500])

print("########## 复现用户真机流程：公主酒店 ##########")
conv = ""
turn = 0
for q in ["你好", "公主酒店", "这个周六有房吗？", "公主酒店", "停车收费吗"]:
    turn += 1
    a, conv, err = ask(q, conv)
    show(turn, q, a, err)

print("\n=== DIAG DONE ===")
