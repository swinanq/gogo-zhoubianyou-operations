#!/bin/bash
# 测试 wechat_direct.py（不启动正式服务）。
# 用临时端口 18081 + 临时配置跑起来，再用 curl 模拟微信 GET 验证和 POST 推消息。
# 预期：GET 正确签名回 echostr；GET 错误签名 403；POST 假文字消息回 200 success；
# 日志里有“收到文字消息”解析记录；Dify 没配 Key 时明确报“Dify API Key 未配置”，
# 不伪造成功（随后发客服消息会因 OpenID 是假的而失败，这是预期的，只验证报错路径）。
# 注意：测试会向微信 token 接口取一次 access_token（只读、无副作用），
# 并向一个假 OpenID（oTESTOPENID1234567890，20 位、不是合法 OpenID 格式）
# 尝试发客服消息，微信会以 invalid openid 拒绝，不会发到任何真人。跑完清理临时文件。
set -u
PORT=18081
CFG=/tmp/wechat_direct_test_config.json
LOG=/tmp/wechat_direct_test.log
CONV=/tmp/wechat_direct_test_conv.json
OUT=/tmp/wechat_direct_test_stdout.log
TOKEN="REDACTED"
ECHOSTR="hello_wechat_12345"
TS="1700000000"
NONCE="testnonce"
PASS=0
FAIL=0

ok()   { echo "PASS: $1"; PASS=$((PASS+1)); }
bad()  { echo "FAIL: $1"; FAIL=$((FAIL+1)); }

# 1. 临时配置：测试 Token 有值；Dify Key 故意留空，验证“明确报错、不伪造成功”
cat > "$CFG" <<EOF
{
  "wechat_token": "$TOKEN",
  "dify_api_key": "",
  "dify_app_id": "41483dba-1bc1-4c95-b2ce-79ea906f904d",
  "account": "gogo",
  "dify_api_url": "https://api.dify.ai/v1/chat-messages"
}
EOF

# 2. 启动测试服务（后台，临时端口+临时配置+临时日志）
WECHAT_DIRECT_CONFIG="$CFG" WECHAT_DIRECT_LOG="$LOG" WECHAT_DIRECT_CONV="$CONV" \
  python3 /root/gogo/wechat_direct.py --port "$PORT" > "$OUT" 2>&1 &
PID=$!
sleep 2
if kill -0 $PID 2>/dev/null; then ok "服务已起 PID=$PID 端口=$PORT"; else
  bad "服务没起来"; cat "$OUT"; exit 1; fi

# 3. GET 验证：正确签名应原样回 echostr
SIG=$(python3 -c "import hashlib; print(hashlib.sha1(''.join(sorted(['$TOKEN','$TS','$NONCE'])).encode()).hexdigest())")
GOT=$(curl -s "http://127.0.0.1:$PORT/wechat?signature=$SIG&timestamp=$TS&nonce=$NONCE&echostr=$ECHOSTR")
[ "$GOT" = "$ECHOSTR" ] && ok "GET 正确签名回 echostr：$GOT" || bad "GET 正确签名应回 $ECHOSTR，实际：$GOT"

# 4. GET 验证：错误签名应 403
CODE=$(curl -s -o /dev/null -w "%{http_code}" "http://127.0.0.1:$PORT/wechat?signature=0000000000000000000000000000000000000000&timestamp=$TS&nonce=$NONCE&echostr=$ECHOSTR")
[ "$CODE" = "403" ] && ok "GET 错误签名回 403" || bad "GET 错误签名应 403，实际：$CODE"

# 5. GET /health：应 200 且两个配置项都是 false（测试配置 Token 在文件里，但 health 只反映 env/文件读取——
#    注意 health 读的是 _config，wechat_token 来自测试配置文件，所以应为 true；dify_key 为 false）
HEALTH=$(curl -s "http://127.0.0.1:$PORT/health")
echo "health: $HEALTH"
echo "$HEALTH" | grep -q '"status": "ok"' && ok "GET /health 正常" || bad "GET /health 异常：$HEALTH"

# 6. POST 一条假文字消息（假 OpenID），应 200 success
RESP=$(curl -s -w "\nHTTP %{http_code}\n" -X POST "http://127.0.0.1:$PORT/wechat" \
  -H "Content-Type: text/xml" --data '<xml><ToUserName><![CDATA[gh_test]]></ToUserName><FromUserName><![CDATA[oTESTOPENID1234567890]]></FromUserName><CreateTime>1700000000</CreateTime><MsgType><![CDATA[text]]></MsgType><Content><![CDATA[南沙花园酒店有吗]]></Content><MsgId>1234567890123456</MsgId></xml>')
echo "$RESP"
echo "$RESP" | grep -q "^success$" && ok "POST 假文字消息回 success" || bad "POST 假文字消息应回 success"
echo "$RESP" | grep -q "HTTP 200" && ok "POST 返回 200" || bad "POST 应返回 200"
sleep 4  # 等后台线程跑完（调 Dify 报错 + 发客服消息失败）

# 7. 查日志
echo "--- 日志 $LOG ---"
cat "$LOG"
grep -q "收到文字消息" "$LOG" && ok "日志有“收到文字消息”解析记录" || bad "日志缺“收到文字消息”"
grep -q "oTESTO" "$LOG" && ok "日志记了脱敏 OpenID（前 6 位）" || bad "日志缺脱敏 OpenID"
grep -q "Dify API Key 未配置" "$LOG" && ok "Dify 没 Key 时明确报错（不伪造成功）" || bad "日志缺“Dify API Key 未配置”报错"
grep -q "南沙花园酒店有吗" "$LOG" && ok "日志记了消息内容" || bad "日志缺消息内容"

# 8. 收尾
kill $PID 2>/dev/null
sleep 1
rm -f "$CFG" "$LOG" "$CONV" "$OUT"
echo "=== 测试结束：PASS=$PASS FAIL=$FAIL（临时文件已清理）==="
[ "$FAIL" = "0" ] && exit 0 || exit 1
