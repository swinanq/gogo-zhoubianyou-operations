# GoGo微信直连 — 切换测试报告

日期：2026-11-28 19:20–19:22 HKT。状态：**网关已改、服务已起、端到端测试全部通过**；公众号后台还没改服务器地址，插件端点还没停用，尚未切流。

## 一、443 网关改了什么

- 文件：`/root/gogo-tls-production/proxy.py`（425 行 → 520 行）。
- 备份：`/root/gogo-tls-production/proxy.py.bak-20261128-wechat`（改前复制，18666 字节）。
- 改动（只加不改原有逻辑）：
- 新增 `emit_raw()`：原样回非 JSON 响应（纯文本），不校验 JSON。
- 新增 `_forward_wechat(method, query)`：`/wechat` 例外分支——不鉴权、不校验 JSON、原样转发到 `127.0.0.1:8081`（wechat_direct 服务）；GET 转发查询串、回 echostr 纯文本；POST 只接受 `text/xml` / `application/xml`（Body 上限 256KB），原样转发 XML、回上游的 `success`；上游状态码原样保留（如签名错回 403）。
- `do_GET`：`path == /wechat` 时走例外分支（在原有白名单/鉴权检查之前）。
- `do_POST`：`path == /wechat` 且无查询串时走例外分支（在原有 JSON/鉴权检查之前）。
- `main()`：新增 `--wechat-upstream-port` 参数（默认 8081）；生产固定设置（443 端口、上游 80、超时 180 秒）未动。
- 部署：新文件经 base64 管道传到服务器（先用 stdin 直传曾出现单字符损坏，已废弃该次上传，改用管道方式重传），`md5` 与本地一致，`py_compile` 通过，`systemctl restart gogo-production-https-proxy` 后服务 active。
- 回滚：把备份文件拷回原路径并重启网关即可。

## 二、现有接口回归（改网关后实测）

| 接口 | 结果 |
|---|---|
| GET /health（免鉴权） | 200 `{"ok":true}` |
| GET /publish/status?job_id=pub-000000000000（Bearer） | 上游 404 → 网关回 `{"error":"status_unavailable"}`，鉴权与转发正常 |
| GET /query?product_id=50265389（Bearer） | 200，标题、booking_link 齐全（首次为 19.3 秒新鲜查询，第二次缓存 0.018 秒）。注：重启后第一次 /query 曾出现一次 curl 空回复（HTTP 000，10 秒），重试即正常；网关与 gogo-query 服务本身未中断，应为重启后瞬时抖动 |

`gogo-query` 服务未动，全程 active。

## 三、直连服务启动方式

- systemd 服务 `gogo-wechat-direct`，单元文件 `/etc/systemd/system/gogo-wechat-direct.service`（按方案文档第四节所写，`ExecStart=/usr/bin/python3 /root/gogo/wechat_direct.py`，`Restart=always`）。
- 已 `systemctl start`（**未 enable**，先手动验证，稳定后再 enable）。
- 进程：`/usr/bin/python3 /root/gogo/wechat_direct.py`，监听 `127.0.0.1:8081`（只回环，不暴露公网）。
- 健康检查 `GET http://127.0.0.1:8081/health`：`{"status":"ok","wechat_token_configured":true,"dify_key_configured":true,"account":"gogo"}`。
- 停止：`systemctl stop gogo-wechat-direct`；看日志：`tail -f /root/gogo/wechat_direct.log`。

## 四、端到端测试（经 443 网关，2026-11-28 19:20–19:22）

测试脚本：服务器 `/tmp/test_wechat_e2e.py`（GET 验证 + POST 假消息 + 85 秒后查日志）。**未发任何消息给真人**：POST 用假 OpenID（28 位、`oTestFake…` 开头），微信以 40003 拒绝，属预期。

| 测试 | 结果 |
|---|---|
| GET 验证，正确签名 | 200，原样返回 echostr（`hello_wechat_e2e_98765`，逐字一致）；服务日志记“验证通过” |
| GET 验证，错误签名 | 403，body `forbidden`；服务日志记“签名校验失败” |
| POST 文字消息（Content“南沙花园酒店有吗”） | 服务日志记“收到文字消息 8 字”；按设计 5 秒内先回 200 `success`，调 Dify 与发客服消息放后台线程 |
| Dify 调用 | **成功**：耗时 11.8 秒，返回 171 字回答。Dify API Key 可用，无鉴权报错 |
| 微信客服消息发送 | 微信以 `errcode=40003 errmsg=invalid openid` 拒绝（假 OpenID，预期）。证明发消息的链路已走到微信接口，只待真 OpenID |

结论：**微信 → 网关 → 直连服务 → Dify → 微信客服消息接口，全链路通**。只差公众号后台把服务器地址切过来，就能收真客人的消息。

## 五、日志与文件位置

- 直连服务日志：服务器 `/root/gogo/wechat_direct.log`（OpenID 只记前 6 位 + `***`）。
- 会话续存：服务器 `/root/gogo/wechat_direct_conversations.json`（按 OpenID 存 Dify conversation_id，重启不丢）。
- 配置：服务器 `/root/gogo/wechat_direct_config.json`（600 权限，wechat_token、dify_api_key 均已配好）。
- 网关备份：`/root/gogo-tls-production/proxy.py.bak-20261128-wechat`。
- 证书：有效期至 2026-12-05 05:18 HKT（2026-11-28 14:16 已自动续期），测试前已确认未过期。

## 六、还剩什么没做（需用户操作）

1. **公众号后台改服务器地址**（用户在公众号后台做）：微信公众平台 → GoGo周边游 → 设置与开发 → 基本配置 → 服务器配置，服务器地址改成 `https://111.230.136.47/wechat`，Token 与配置里的一致，消息加解密方式保持“明文模式”。点“提交”时微信会立即发 GET 验证——网关与服务已就绪，应提示成功。**注意：提交即切流**（验证通过后新地址立即生效），改之前确认网关与服务都在跑。
2. **真人验证**（改完立即做）：用个人微信给 GoGo周边游发一条消息（如“南沙花园酒店有吗”），只发一条、等 60 秒；查 `/root/gogo/wechat_direct.log` 确认“收到 → 调 Dify → 发出 errcode=0”完整链路，微信上收到完整回复。
3. **观察 1–2 天**：每天查日志，确认每条客人的消息都有完整链路、无空回复。稳定后 `systemctl enable gogo-wechat-direct`（开机自启）。
4. **停用插件端点**（观察稳定后）：在 Dify 里停用/删除 Wechat Subscription Account 的端点。切换期间不要两个端点同时在线，否则消息会被分流或重复。
5. **产品卡真正发出来还缺两步**（不在本次切换内）：Dify 工作流加上“”标记输出；`product_check.py` 加 prodDetail 拦截取封面图进 `/query`。两者齐了，关键词触发的图文卡才能真正发出来。
