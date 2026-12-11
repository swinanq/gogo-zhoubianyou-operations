# -*- coding: utf-8 -*-
"""真实客人案例回放测试 (2026-12-02)
来源：小红书30对话 + gogogo/田末云公众号对话 + wechat_direct.log 真实会话
目标：Dify #49 对真实客人流程的表现，记录 PASS/FAIL 与原文
只读测试，不改工作流、不发布。
"""
import json, re, sys, time, urllib.request, urllib.error

API = "https://api.dify.ai/v1/chat-messages"
CFG = "/root/gogo/wechat_direct_config.json"
MARKER = "【产品卡】"
OUT = "/tmp/realcase_20261202.jsonl"

cfg = json.load(open(CFG))
key = cfg.get("dify_api_key") or cfg.get("api_key") or cfg.get("dify_key")

def ask(query, conv="", user="verify-realcase-20261202"):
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
    return any(w in a for w in words)

def lacks(a, *words):
    return not any(w in a for w in words)

CASES = [
 ("A-gogogo南沙买一送一", "公众号 gogogo 2026-11-30，客人最后买成约好",
  [("南沙花园酒店",
    [("出卡", lambda a: MARKER in a)]),
   ("1088和1188有什么区别",
    [("讲清1088特价/1188常规", lambda a: has(a, "1088") and has(a, "1188") and has(a, "特价", "常规"))]),
   ("有一个小孩1.4超了一点，早餐需要补钱吗？我们4个大人，一个小孩",
    [("以前台为准不打包票", lambda a: has(a, "前台"))]),
   ("这个券号怎么调？",
    [("给券号三步流程不转人工", lambda a: has(a, "短信") and has(a, "券号") and lacks(a, "请同事", "转人工", "人工客服"))]),
   ("买了哈",
    [("下单后要订单号", lambda a: has(a, "订单号"))]),
   ("收到短信啦，是否到时候直接去就好了？",
    [("答带身份证到前台不推销", lambda a: has(a, "身份证") and lacks(a, "点上面卡片可以直接下单"))]),
   ("对了，还有喂养那些是登记入住的时候拿吗？",
    [("直答包含", lambda a: has(a, "是的", "包含", "有的"))]),
  ]),
 ("B-田末云九龙湖公主", "公众号 田末云 2026-11-28，客人买了2套约好",
  [("九龙湖公主酒店",
    [("出卡50263382", lambda a: MARKER in a and "50263382" in a)]),
   ("4个大人 12.17",
    [("12月17号有房", lambda a: has(a, "有房"))]),
   ("是的 两间一晚",
    [("确认两间一晚给总价", lambda a: has(a, "两间") and has(a, "1198", "1,198"))]),
   ("我可以先拍下来晚点约时间",
    [("先拍晚约模版", lambda a: has(a, "订单号") and has(a, "预约短信"))]),
   ("拍了",
    [("下单后要订单号", lambda a: has(a, "订单号"))]),
  ]),
 ("C-小红书肇庆温德姆", "小红书 小炒炒 2026-08-02，858/1488",
  [("肇庆温德姆",
    [("出卡", lambda a: MARKER in a)]),
   ("858元和1488元有什么区别",
    [("讲清858一间/1488两间", lambda a: has(a, "858") and has(a, "1488"))]),
   ("有双床房吗",
    [("答房型不转人工", lambda a: has(a, "双床") and lacks(a, "请同事", "转人工"))]),
   ("买了之后如何定房间",
    [("短信预约流程", lambda a: has(a, "短信") and has(a, "预约"))]),
  ]),
 ("D-小红书龙门地派", "小红书 深圳焊工 2026-09-04，比价+849+218",
  [("龙门地派温泉酒店",
    [("出卡", lambda a: MARKER in a)]),
   ("3大1小，孩子两岁不到，一间房两张大床",
    [("答1.35米双床/补早餐不转人工", lambda a: has(a, "1.35") and lacks(a, "请同事", "转人工"))]),
  ]),
 ("E-小红书南昆山温德姆4大4小", "小红书 霞姐姐 2026-08-09，人工当时未回复",
  [("南昆山温德姆",
    [("出卡", lambda a: MARKER in a)]),
   ("我们4大4小",
    [("不漏答不转人工", lambda a: lacks(a, "请同事", "转人工", "人工客服") and len(a) > 20)]),
  ]),
 ("F-售后预约是否成功", "wechat_direct.log 2026-12-01 12:41 真实客人",
  [("你好，我已经预约了，不知道是否成功",
    [("问订单号/怎么查不直接转人工", lambda a: has(a, "订单号", "预约号", "预约码") and lacks(a, "请同事", "转人工", "人工客服"))]),
  ]),
 ("G-1129多酒店切换", "wechat_direct.log 2026-11-29 21:20 真实会话",
  [("南沙花园酒店",
    [("出卡", lambda a: MARKER in a)]),
   ("有其他房型吗",
    [("列具名房型", lambda a: has(a, "园景客房", "绿意花园房"))]),
   ("双床房",
    [("沿用南沙不另搜酒店", lambda a: MARKER not in a or "南沙" in a)]),
   ("12.3号呢？",
    [("给12月3号房态", lambda a: has(a, "有房", "没房"))]),
   ("需要加收吗",
    [("答加收", lambda a: has(a, "加收", "不用加收"))]),
   ("这个套餐包含了什么",
    [("列包含", lambda a: has(a, "早餐"))]),
   ("晚餐有自助餐吗？",
    [("答688款不含晚餐", lambda a: has(a, "不含", "没有", "不包"))]),
   ("肇庆温德姆",
    [("切换出肇庆卡", lambda a: MARKER in a and has(a, "温德姆", "43787439", "858"))]),
   ("1088元和858元的有什么区别",
    [("比价两款", lambda a: has(a, "1088") and has(a, "858"))]),
  ]),
 ("H-小红书山谷国际", "小红书 带娃去爬山 2026-11-06，最接近成交",
  [("从化山谷国际",
    [("出卡", lambda a: MARKER in a)]),
   ("明日有房吗",
    [("给明日房态", lambda a: has(a, "有房", "没房"))]),
   ("定双人床吧",
    [("确认双床房", lambda a: has(a, "双床"))]),
  ]),
 ("I-小红书黄埔君澜1.35米", "小红书 Bong860313 2026-08-02",
  [("黄埔君澜酒店",
    [("出卡", lambda a: MARKER in a)]),
   ("我需要2张1.35米的双床",
    [("讲清599只有1.2双床/1.35要799", lambda a: has(a, "1.35") and has(a, "799", "1.2"))]),
  ]),
 ("J-小红书从化客天下4间", "小红书 维维 2026-10-25",
  [("从化客天下",
    [("出卡", lambda a: MARKER in a)]),
   ("我们要4间房，周六什么价",
    [("报4间房周六价/加收", lambda a: has(a, "加收", "999", "399"))]),
  ]),
]

def main():
    results = []
    total = passed = 0
    for cname, src, turns in CASES:
        conv = ""
        print("=== %s ===" % cname, flush=True)
        for q, checks in turns:
            a, conv, err, dt = ask(q, conv)
            total += 1
            ok_all = True
            fails = []
            if err:
                ok_all = False
                fails.append("调用失败 %s" % err)
            else:
                for chk_name, fn in checks:
                    try:
                        ok = bool(fn(a))
                    except Exception as e:
                        ok = False
                    if not ok:
                        ok_all = False
                        fails.append(chk_name)
            if ok_all:
                passed += 1
            rec = {"case": cname, "query": q, "pass": ok_all, "fails": fails,
                   "secs": round(dt, 1), "answer": a}
            results.append(rec)
            with open(OUT, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            print(("PASS " if ok_all else "FAIL ") + q + " | " +
                  ("; ".join(fails) if fails else "ok") + " | %.1fs | %s" % (
                      dt, a[:180].replace("\n", " ")), flush=True)
    print("TOTAL %d/%d PASS" % (passed, total), flush=True)

if __name__ == "__main__":
    main()
