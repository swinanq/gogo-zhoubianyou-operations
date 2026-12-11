# GoGo周边游客服接微信公众号 · Dify 云端方案步骤说明

> 生成时间：2026-11-27。背景：用户确认之前公众号回复是 **Dify AI 云端版（dify.ai）** 在处理，不是自部署。
> 结论：**最优解是 Dify 云端官方插件接微信 + Dify 工作流 HTTP 节点调服务器查价**。不用从零写 webhook，不用 natapp 隧道。
> 本文件只写接法，不含任何账号密码、API Key、Token、AppSecret——那些由用户自己在 Dify 和公众号后台填。

---

## 一、结论先说

| 问题 | 答案 |
|---|---|
| Dify 云端能不能直接接微信公众号 | 能。Dify Marketplace 有官方插件 "Wechat Subscription Account"（作者 bikeread），装好后给一个 endpoint URL，填进公众号后台服务器配置就行 |
| Dify 能不能调我们服务器查价 | 能。工作流 HTTP 请求节点支持 GET + Bearer 认证，可调 `https://111.230.136.47/search` 和 `/query`；超时可配 |
| 还要不要 natapp 隧道 gogokefu.nat100.top | 不要。插件的 endpoint 是 Dify 云端域名（HTTPS 公网），微信直接调 Dify 云端；服务器只提供查价数据 |
| 还要不要从零写 webhook | 不要（除非下面第 5 节的备选条件触发）。之前从零写的路子已停住，`query_service.py` 只做了备份，未部署任何改动 |
| 微信 5 秒回复超时怎么办 | 插件自带超时机制：超 15 秒先发提示语顶住，配好 AppSecret 后完整回复走客服消息接口补发；或用户回"1"延长等待 |

---

## 二、Dify 接微信公众号（插件路线）

来源：Dify Marketplace 插件页 `marketplace.dify.ai/plugin/bikeread/dify_wechat_plugin`（v0.0.7）。

### 步骤

1. 登录 dify.ai，进工作室，打开 **插件（Plugins）/ Marketplace**，搜索安装 **Wechat Subscription Account**。
2. 在插件里**创建一个 endpoint**，配置：
   - **必填**：Endpoint Name（随便起，如 gogo-kefu）、APP（选处理客服消息的 Dify 应用）、AppID（公众号的 AppID）、WeChat Token（和公众号后台填同一个值，先在插件里定一个，或从公众号后台复制过来，两边一致就行）。
   - **可选加密**：EncodingAESKey、AppSecret（从公众号后台复制；配了 AppSecret 才能走客服消息接口补发长回复）。
   - **超时设置**：Timeout Message（超过 15 秒时先发的提示，默认"内容生成耗时较长，请稍等..."）、Retry Wait Timeout Ratio（默认 0.7）。
   - **客服消息模式**：Enable Custom Message（需要公众号有客服消息权限；建议打开，这样查价慢也不怕）。
   - **互动等待模式**（客服消息关闭时才生效）：Continue Waiting Message（默认"生成答复中，继续等待请回复1"）、Max Continue Count（默认 2）。
3. 到公众号后台（mp.weixin.qq.com）→ **设置与开发 → 基本配置 → 服务器配置**：
   - 服务器地址 URL：粘贴插件给出的 endpoint URL 之一。
   - 令牌 Token：填和插件里同一个值。
   - 消息加解密方式：明文模式，或安全模式（安全模式要填和插件里同一个 EncodingAESKey）。
   - 点提交保存。
4. 两个公众号（GoGo周边游、奇遇玩家）各建一个 endpoint，各自填对应的 AppID；可以共用一个 Dify 应用，也可以各用一个。

### 验证

关注公众号发一条消息（如"南沙花园酒店多少钱"），收到 AI 回复即成功。

---

## 三、Dify 调服务器查价（工作流 HTTP 请求节点）

来源：Dify 企业版文档 `enterprise-docs.dify.ai/en/3.11.x/use/nodes/http-request`。

### 服务器现有接口

- 搜酒店：`GET /search?hotel=酒店名`（约 6–10 秒，返回候选列表，含 product_id、标题、接口价、有效期）
- 查准价：`GET /query?product_id=产品号`（约 25–40 秒，走浏览器，返回标题、价格、有效期、房态、预订链接）
- 两个入口都可用：
  - **HTTPS（推荐）**：`https://111.230.136.47/search?hotel=...`、`/query?product_id=...`，需 Bearer 认证
  - **HTTP（备用）**：`http://111.230.136.47/search?hotel=...`、`/query?product_id=...`，80 端口的 /search、/query 本身无鉴权

### 工作流里怎么配

1. 在客服应用（Chatflow / Workflow）里，用户发酒店名后，加一个 **HTTP 请求节点**：
   - 方法 GET，URL 填 `https://111.230.136.47/search?hotel={{酒店名变量}}`
   - 认证选 **API Key → Bearer**，token 存到 Dify **环境变量（secret 类型）**里引用，不要硬编码在节点里；token 值问 Muse 拿（存在服务器 `/root/gogo-tls-production/secrets/client-primary.token`，不进聊天）。
   - 超时：**Read timeout 设到 120 秒以上**（/query 要 25–40 秒，默认超时可能不够）。
   - 返回 JSON 里取 `candidates[0].product_id`，再加一个 HTTP 节点调 `/query?product_id={{product_id}}` 核价。
2. 拿到的价格、有效期、预订链接交给 LLM 节点组织成回复；退款/改期/投诉类意图直接回"转人工客服"，不走查价。
3. 响应处理：HTTP 节点返回 body、status_code、headers 都可取；失败时可配重试（最多 10 次）或走错误分支。

### 三个实操注意点

1. **中文 URL 编码**：HTTPS 网关对 query 参数有严格正则，中文酒店名必须 percent-encoded 才能过。如果 Dify 插变量后不自动编码，网关会报 400。先用 HTTP 80 入口跑通（`parse_qs` 解析，对编码不挑），跑通后再切 HTTPS+Bearer。
2. **超时**：/query 一次 25–40 秒，Dify HTTP 节点的 read timeout 必须设大（120 秒以上）；同时插件侧 15 秒超时机制会先发提示语顶住，完整回复走客服消息补发，两边配合才不丢消息。
3. **Bearer token 保管**：只放 Dify 环境变量（secret 类型，日志打码），不要写进节点配置、不要贴进聊天。

---

## 四、用户自查清单（登录 dify.ai，自己看）

Muse 不碰用户账号，只给查法：

1. 登录 dify.ai → **工作室（Studio）**：之前做客服的应用还在不在？是哪个（对话助手 / Chatflow / Agent）？叫什么名字？
2. **知识库（Knowledge）**：有没有酒店产品、价格、套餐的知识库？还在不在？
3. 应用 → **发布 → 访问 API**：API Key 还在不在（只确认在不在，不要把 Key 发出来）？
4. 如果应用和知识库都在，直接按第二、三节接回去就行，不用重建。
5. 如果应用/知识库没了，告诉 Muse 一声，再定是重建 Dify 应用还是走备选方案。

---

## 五、如果 Dify 云端调不通服务器（备选）

出现以下任一情况，再回头走从零写 webhook 的路：

- Dify HTTP 节点调 `/query` 始终超时（read timeout 上限不够 40 秒）；
- 中文编码问题在 HTTPS 和 HTTP 两边都绕不过去；
- Dify 账号里的应用/知识库已清空，重建成本高于写 webhook。

备选做法：webhook 只做消息收发（签名验证 + 5 秒内回 success），业务逻辑调 **Dify Service API**（`POST https://api.dify.ai/v1/chat-messages`，带应用 API Key）做智能回复，而不是自己写关键词规则。查价仍走服务器 `/search` + `/query`。

---

## 六、本次工作状态（给 Muse / GrokBot）

- 从零写 webhook 的路子已按用户要求停住。**服务器上未部署任何改动**，只做了一件事：备份 `/root/gogo/query_service.py` → `/root/gogo/query_service.py.bak-20261127-kefu`。随时可恢复继续。
- 之前客服走 natapp 隧道 `gogokefu.nat100.top`（用户电脑本地服务，2026-11-20 截图时离线，到期 2027-02-13）。隧道指向用户电脑，服务器上看不到它暴露的是什么服务；结合"Dify 云端版"这个事实，它很可能暴露的是用户本地跑的一个桥接程序（把微信回调转给 Dify 云端 API）。新方案不需要它。
- GrokBot 分工不变：只负责执行（按步骤在 Dify 和公众号后台填配置、做客服应用的工作流），不动服务器、不动凭证文件。
- 微信关键字管理当前为空（2026-11-20 只读查看），这是客服自动回复弱的直接原因——接上 Dify 后由 Dify 应用接管，不用在公众号后台配关键字。
