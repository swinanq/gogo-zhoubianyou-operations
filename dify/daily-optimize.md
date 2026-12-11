---
id: dify-daily-optimize
title: Dify 客服每日优化
enabled: true
owner: goal:dify-wechat-customer-service-integration
mode: task
schedule:
  kind: daily
  timezone: Asia/Hong_Kong
  time: 09:00:00
timeout_secs: 3600
delivery:
  - chat_id: a3b2265a-d3e3-4ddc-ab16-fb29fe499d58
metadata:
  tags: [cron:exact-time]
  originating_chat_context_json: '{"chat_id":"a3b2265a-d3e3-4ddc-ab16-fb29fe499d58","origin_provider":"main","chat_kind":"direct","event_kind":"message","require_mention":false,"device_id":"8a4f17aa-1be8-4343-92d1-2e09860f8ff8"}'
  presentation_locale: zh-CN
---
每天早上优化一次 Dify 客服（gogo周边游客服，应用 ID 41483dba-1bc1-4c95-b2ce-79ea906f904d，现行 #53，通过率 32/37），让它更懂人话。

每天做的事：
1. 上服务器翻 /root/gogo/wechat_direct.log，取过去 24 小时真实客人（非用户测试号）的对话，挑出机器人答得不对的轮次（答非所问、漏关键信息、乱转人工、追问太多、价格/房态说错、丢上下文等）。用户测试号的 openid 不用管，接管标记不要动。
2. 把这些新 case 加到回放集里（基准是 ~/workspace/goals/dify-wechat-customer-service-integration/files/真实客人案例测试报告_20261202.md 的 10 用例 37 轮），用服务器上的办法调 Dify API（读 /root/gogo/wechat_direct_config.json 的 dify_api_key，在服务器端调 https://api.dify.ai/v1/chat-messages，blocking，超时 150 秒；可参考服务器 /tmp/realcase_test_20261202.py 的写法）重跑，看通过率。
3. 有新发现的问题，按严重程度修：先备份（dify-mcp app backup 到 ~/workspace/goals/dify-wechat-customer-service-integration/files/dify-backups/，不要放 /tmp），改图用 workflow get_draft/sync_draft/validate/publish（sync/publish 需 DIFYWF_CODE_NODES=allow 与 --yes），改完 validate 过了再 publish，发布后用回放集重跑验证。只修通用逻辑，不修单一产品；改完要映射到其他产品规则。
4. 每天把结果写进 ~/workspace/goals/dify-wechat-customer-service-integration/files/客服每日优化日志.md（追加，不覆盖）：日期、当天测了几轮、通过率、修了什么、新发现什么问题、还剩什么没修。
5. 如果当天没有新客人对话，或者没有新问题，就写“今日无新 case，通过率维持 X/37”，不用硬凑。

注意：不要动用户测试号的接管标记；不要在任何文件里写密码、Token、密钥的值；证书 2026-12-08 到期，留意续期情况（12 月 4 日已约查续期）。

汇报：每天跑完后把当天进度（通过率变化、修了什么）发到本对话，简短说重点就行。
