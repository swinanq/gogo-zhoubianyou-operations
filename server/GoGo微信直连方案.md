# GoGo微信直连方案（服务器直接接微信，替代 Dify 微信插件）

日期：2026-11-28。状态：服务文件已写好、测试通过；**正式服务未启动**；切换需用户提供两样凭证 + 改公众号后台 + 网关加例外分支后才能做。

## 一、为什么换

Dify 微信插件（Wechat Subscription Account v0.0.7）投递不可靠：Dify 工作流算出的答案经常送不到客人微信里（28 轮里 7 条消息记录为空；12.3 房态、加收两轮答案已产出但没送到）。插件只会发文字、发不了图文卡、也不把客人 OpenID 传给 Dify。用户 2026-11-28 18:29 决定取消插件，改走服务器直连（学自我游的做法）：服务器直接接微信，Dify 只管算答案，收发全由服务器说了算。

## 二、服务器现状（2026-11-28 18:31 核查）

- 服务器：腾讯云 111.230.136.47，root，工作目录 /root/gogo/。
- 现有服务：`gogo-query`（systemd，active，未动）监听 0.0.0.0:80，用标准库 ThreadingHTTPServer；443 是 `gogo-production-https-proxy`（/root/gogo-tls-production/proxy.py），转发到本机 80。Python 3.12.3；Flask 未装，requests 2.31.0 已装；新服务只用标准库，不装新依赖。
- HTTPS 证书：实测 live 证书有效期至 2026-12-04 21:18 UTC（即 2026-12-05 05:18 HKT），证书文件 2026-11-28 14:16 更新过（应是自动续期）。任务简报里写的 2026-12-01 17:10 是旧日期，以实测为准；切换前再核一次，续期定时器仍在。
- 端口：80（gogo-query）、443（网关）已被占；8080/1080（sing-box）、1180/8180（测试用 sing-box-tw）已被占；**8081 空闲**，新服务用它（只监听 127.0.0.1，不暴露公网）。
- GoGo 号 AppID / AppSecret：存在服务器 /root/gogo/wechat_accounts.json（600 权限），新服务直接读它，不复制、不打印。
- 微信验证 Token：/root/gogo/ 里没有存这个 Token 的地方（publish_token 是内部发布接口的令牌，不是它）。需用户提供，见第四节。
- Dify API Key：现在没有现成的。不要自行去 Dify 后台创建（需用户授权）。需用户提供，见第四节。

## 三、关键结论：443 网关现在转发不了微信消息（必须改网关）

现有 443 网关只放行 JSON + Bearer 鉴权的接口：GET 白名单只有 /health、/query、/status、/search、/publish/status，且会把上游返回当 JSON 校验；POST 只接受 application/json 且必须带 Bearer。

微信的协议与之完全不兼容：

- GET 验证：无鉴权头、带 signature/timestamp/nonce/echostr 查询参数，要求原样回纯文本 echostr（包成 JSON 就失败）。
- POST 推消息：Content-Type 是 text/xml、无鉴权头、Body 是 XML。

所以**复用 443 网关要加一条 /wechat 例外分支**（不鉴权、不校验 JSON、原样转发），不能只加白名单。网关要为 /wechat 转发到 127.0.0.1:8081（新服务），而现有上游端口是 80——需给网关加一个 wechat_upstream_port（默认 8081）。改动草图（部署时由实施人按 proxy.py 现状落）：

- do_GET：若 path == '/wechat'，跳过 Bearer 校验与 JSON 校验，把查询串原样发往 127.0.0.1:8081，上游返回的 body 原样回给微信（Content-Type 保持 text/plain）。
- do_POST：若 path == '/wechat'，接受 Content-Type text/xml（或 application/xml），不要求 Authorization、不要求 JSON，把原始 body 原样发往 127.0.0.1:8081，上游返回的 "success" 原样回给微信。
- 其余路径、鉴权逻辑一律不动。改完重启 gogo-production-https-proxy，重启前备份 proxy.py。

不要另开公网端口（防火墙只开了 22/80/443），也不要把新服务直接挂到公网 80（已被 gogo-query 占）。

## 四、新服务

### 文件

| 文件 | 说明 |
|---|---|
| /root/gogo/wechat_direct.py（493 行） | 直连服务本体，只用标准库 |
| /root/gogo/wechat_direct_config.json（600） | 配置模板，wechat_token、dify_api_key 目前为空，需用户填 |
| /root/gogo/test_wechat_direct.sh | 测试脚本（临时端口 18081 + 临时配置，不启动正式服务） |
| /root/gogo/wechat_direct.log | 运行时日志（启动后才有） |
| /root/gogo/wechat_direct_conversations.json | 按 OpenID 存 Dify conversation_id（重启不丢；删掉即新会话） |

### 接口（本服务监听 127.0.0.1:8081；对外经 443 网关 /wechat）

- GET /wechat?signature=…&timestamp=…&nonce=…&echostr=… —— 微信服务器验证：sha1(字典序拼接 token/timestamp/nonce) 比对，通过则原样回 echostr（纯文本），失败 403。Token 未配时 403。
- POST /wechat —— 收微信推来的 XML，解析 FromUserName（客人 OpenID）、MsgType、Content。文字消息：5 秒内先回 200 "success"，调 Dify + 发客服消息放后台线程做；新关注事件：回一条欢迎语；其他类型：只记日志、回 success。
- GET /health —— 本服务健康检查，返回配置是否齐全（只返回 true/false，不返回凭证值）。

### 处理流程（文字消息）

1. 收 POST，解析出 OpenID、Content，记日志（OpenID 只记前 6 位 + `***`，Content 记前 80 字）。
2. 调 Dify Chat API：POST https://api.dify.ai/v1/chat-messages，Header Authorization Bearer <Dify API Key>，Body {inputs:{}, query:客人文字, response_mode:"blocking", conversation_id:按 OpenID 续存的那个（没有则空）, user:OpenID, auto_generate_name:false}，超时 120 秒（工作流一轮可达 60 秒）。
3. 拿 answer：若含“【产品卡】”标记行 + JSON（title、description、picurl、url），先发图文 news 客服消息（卡），再把去掉标记行的剩余文字另发一条文本（卡在最前面）；否则全文发文本。JSON 解析失败降级为全文发文字并记警告。
4. 发微信客服消息：先取 access_token（GoGo 号 AppID + AppSecret，内存缓存 7000 秒，到期或报 40001/42001 时重取再试一次），再 POST https://api.weixin.qq.com/cgi-bin/message/custom/send?access_token=… 发 text 或 news。超长文本按 1500 字分条发。
5. 每步记日志：收到消息、调 Dify 耗时、发微信结果（errcode）。

### 5 秒铁律

微信 POST 推消息后 5 秒内必须有 HTTP 响应，否则微信重试（最多 3 次），客人还可能收到重复处理。Dify 一轮要 8~60 秒，不可能在 5 秒内算完，所以本服务收到 POST 立即回 "success"，真正的回复靠客服消息接口补发（客人 48 小时内有过互动即可发）。不要在 POST 响应里直接回 XML 文本消息。

### 产品卡约定

Dify 的 answer 里包含一行以“【产品卡】”开头的标记，后面紧跟一个 JSON 对象，即按图文卡发。例：

`【产品卡】{"title": "广州南沙花园酒店 园景客房 ¥688起", "description": "含2大1小自助早餐…", "picurl": "https://…", "url": "https://qylt.ziwoyou.net/…"}`

注意：现在 Dify 工作流还不会输出这个标记（工作流改动由 Dify 侧另做），在标记加上之前本服务只发文字。卡的封面图 picurl 数据源：自我游产品详情 data.signImg（已验证可取），但 product_check.py 现在没拦截 prodDetail，需另加一段取图逻辑才进 /query（不在本次任务内）。

### 启动 / 停止（切换时再做，现在不要启动）

systemd 服务名建议 gogo-wechat-direct，单元文件 /etc/systemd/system/gogo-wechat-direct.service（切换时创建）：

```
[Unit]
Description=GoGo WeChat direct message service (replace Dify WeChat plugin)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=root
WorkingDirectory=/root/gogo
ExecStart=/usr/bin/python3 /root/gogo/wechat_direct.py
Restart=always
RestartSec=5
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
```

启动：`systemctl start gogo-wechat-direct`；停止：`systemctl stop gogo-wechat-direct`；看日志：`tail -f /root/gogo/wechat_direct.log`（或 journalctl -u gogo-wechat-direct -f）。先手动 start 验证，稳定后再 enable。不要在切换前 enable 或 start（8081 现为空闲，正式服务未运行）。

## 五、测试结果（2026-11-28 18:34，测试脚本已跑）

`bash /root/gogo/test_wechat_direct.sh`，10/10 通过：

- 服务在临时端口 18081 正常启动。
- GET 正确签名原样回 echostr；GET 错误签名回 403。
- GET /health 正常，wechat_token_configured=true（测试配置）、dify_key_configured=false。
- POST 假文字消息（假 OpenID oTESTOPENID1234567890）回 200 "success"。
- 日志有“收到文字消息”解析记录、脱敏 OpenID（前 6 位）、消息内容。
- Dify 没配 Key 时明确报“Dify API Key 未配置”，不伪造成功；随后发客服消息因 OpenID 是假的被微信以 errcode=40003（invalid openid）拒绝，属预期（测试向微信 token 接口取了一次 access_token，只读、无副作用；假 OpenID 只有 20 位、不是合法格式，不会发到任何真人）。

测试临时文件已清理，无残留进程。gogo-query 服务未动（仍 active），8081 端口空闲，正式服务未启动。

## 六、还需要用户提供（切换前必须拿到）

1. **Dify API Key**：在 Dify 后台创建。路径：进「gogo周边游客服」应用 → 左侧“访问 API”/“API 访问” → API 密钥 → 创建。把 Key 填到服务器 /root/gogo/wechat_direct_config.json 的 dify_api_key（或设环境变量 DIFY_API_KEY）。不要把 Key 发在聊天里，填到服务器配置文件即可（600 权限）。
2. **公众号后台的 Token**：确认现在公众号后台“服务器配置”里填的 Token 是什么，把同一个值填到 /root/gogo/wechat_direct_config.json 的 wechat_token（或环境变量 WECHAT_DIRECT_TOKEN）。Token 必须两边一致，否则微信验证通不过。
3. **公众号后台操作**（用户在公众号后台做，或按下面第七节确认后由实施人指导）：服务器地址改成 https://111.230.136.47/wechat，Token 与第 2 项一致，消息加解密方式保持“明文模式”（本服务不做 AES 加解密；现在后台已是明文模式，不用改）。

## 七、公众号后台要改哪几项

位置：微信公众平台 → GoGo周边游 → 设置与开发 → 基本配置 → 服务器配置。

| 项 | 现在 | 改成 |
|---|---|---|
| 服务器地址（URL） | Dify 插件端点（https://c02l992ltlvf8vkr.ai-plugin.io/wechat/input） | https://111.230.136.47/wechat |
| 令牌（Token） | 已填（值即第 2 项要确认的那个） | 不变（与 wechat_direct_config.json 的 wechat_token 一致即可） |
| 消息加解密密钥（EncodingAESKey） | 留空 | 不变（留空） |
| 消息加解密方式 | 明文模式 | 不变（明文模式） |

改完点“提交”，微信会立刻发 GET 验证——此时 443 网关的 /wechat 例外分支与本服务必须已就绪，否则验证失败、提交通不过。

## 八、切换步骤（按顺序做）

1. 拿到第六节的两样凭证，填入 /root/gogo/wechat_direct_config.json（chmod 600 已做好），确认 `python3 -m py_compile /root/gogo/wechat_direct.py` 通过。
2. 网关加 /wechat 例外分支（第三节草图），备份 proxy.py，重启 gogo-production-https-proxy，确认现有 /query、/search、/publish 接口仍正常。
3. 创建 systemd 单元 gogo-wechat-direct，手动 `systemctl start`（先不 enable），看 /root/gogo/wechat_direct.log 确认启动且两项配置都为 true。
4. 验证（切流量前）：在公众号后台点服务器配置“提交”，应提示成功；用个人微信给 GoGo周边游发一条消息（如“南沙花园酒店有吗”），查日志确认收到、调 Dify 成功、客服消息发出 errcode=0，微信上收到完整回复。只发一条、等 60 秒。
5. 确认无误后，再在公众号后台把服务器地址正式改成 https://111.230.136.47/wechat（第 4 步的“提交”本身就会把新地址生效——注意：改地址与验证是同一步，验证通过即切流；所以第 4 步做之前，网关与本服务必须已就绪）。
6. 插件停用：切流验证通过、观察 1~2 天投递稳定后，在 Dify 里停用/删除 Wechat Subscription Account 的端点（或至少确认公众号后台不再指向它）。**切换期间不要两个端点同时在线**，否则消息会被分流或重复。
7. 观察几天：每天查 /root/gogo/wechat_direct.log，确认每条客人的消息都有“收到→调 Dify→发出”完整链路、无空回复。投递仍有问题时，先看日志里的 Dify 耗时与 errcode，再定位。
8. 后续（不在本次切换内）：Dify 工作流加上“【产品卡】”标记输出（卡先发、卡后问房型），product_check.py 加 prodDetail 拦截取封面图进 /query；两者齐了，产品卡才能真正发出来。

## 九、本次任务的边界

- 只做了服务器端：写了 /root/gogo/wechat_direct.py、测试脚本、配置模板、本文档；跑了测试（10/10 通过）。
- 没启动正式服务（8081 空闲），没改 gogo-query 服务，没改 443 网关，没改微信公众号后台，没动 Dify 工作流，没动 /home/ubuntu/（OKX 专用）。
- 没在任何文件或汇报里写 AppSecret、Token、API Key、密码等凭证的值。凭证只存在服务器配置文件（600 权限）与用户手里。
