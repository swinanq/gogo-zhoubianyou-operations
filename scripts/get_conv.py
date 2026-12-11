import json, urllib.request, urllib.error

API = "https://api.dify.ai/v1/messages"
CFG = "/root/gogo/wechat_direct_config.json"
cfg = json.load(open(CFG))
key = cfg.get("dify_api_key") or cfg.get("api_key") or cfg.get("dify_key")

convs = json.load(open("/root/gogo/wechat_direct_conversations.json"))
targets = [(oid, cid) for oid, cid in convs.items() if not oid.startswith("oTest")]
for oid, cid in targets:
    url = "%s?conversation_id=%s&user=%s&limit=20" % (API, cid, oid)
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + key})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            d = json.load(r)
    except urllib.error.HTTPError as e:
        print("=== %s ... %s : HTTP %s ===" % (oid[:10], cid[:8], e.code))
        continue
    except Exception as e:
        print("=== %s : ERR %r ===" % (oid[:10], e))
        continue
    msgs = d.get("data", [])
    print("=" * 80)
    print("OpenID %s... conv %s... (%d msgs)" % (oid[:12], cid[:8], len(msgs)))
    for m in reversed(msgs[-8:]):
        q = m.get("query", "")
        a = m.get("answer", "")
        print("--- %s" % m.get("created_at", ""))
        print("  Q: %s" % q)
        print("  A: %r" % a[:400])
