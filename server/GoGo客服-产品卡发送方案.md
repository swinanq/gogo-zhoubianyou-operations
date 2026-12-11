# GoGo客服-产品卡发送方案（服务器端核查结论）

日期：2026-11-28。只做服务器端核查与结论，不改任何服务器服务、不发任何消息、不动 Dify。

## 背景

- 用户要求：关键词触发先发产品卡，卡放最前面（优先、驱动成交），卡后问房型（“想选哪个房型？告诉我，我帮你查一下房态和价格”，不可省略）；卡必须是微信公众号图文文章卡（大图封面+标题摘要+“GoGo周边游”来源，点卡进文章，聊天里不显示链接文字），不是纯文本里贴裸链接。
- 现状：Dify 工作流+已装微信插件（Wechat Subscription Account v0.0.7）只能发文本，发不了图文卡；工作流手里只有自我游产品链接，没有封面图、没有公众号文章链接。

## 一、查到的事实

### 1. publish_jobs.jsonl（24 条）

- 总数 24 条：kind 计 draft 15、newspic 8、confirm 1；账号计 qiyu 15、gogo 9；状态计 done 19、failed 5。
- GoGo 号的 newspic 草稿（done，2 条）：标题均为“金海湾私家沙滩♨️温泉酒店799起躺平啦”，结果里有 draft_media_id、封面 image_url（mmecoa.qpic.cn 域名）、image_count（9 / 1）。注意：这些只是**草稿**（draft_media_id），不是已发表的文章，没有文章链接。
- GoGo 号的 draft 草稿（done，5 条）：金海湾嘉华 999、白水寨 999、龙泰翁 699、金海湾 799、白水寨 999，各有 draft_media_id。
- 已发表（confirm）只有 1 条，而且是**奇遇号**的测试发表（标题为空），结果里有 publish_id 和 article_id。**GoGo 号没有任何发表记录。**
- 结论：服务器上没有任何 GoGo 已发表文章的链接；现有的只是草稿 media_id 和封面图 URL。没有现成的“产品号→公众号文章链接”映射（记录是按标题记的，不是按产品号）。

### 2. freepublish/get 能不能拿到文章 URL（已验证：能）

- 实测：用奇遇号那条 confirm 记录的 publish_id 调微信 freepublish/get 接口，成功返回 article_url（mp.weixin.qq.com/s?... 形式），同时返回 publish_id、publish_status、article_id、article_detail（count、item：idx、title、article_url、thumb_url、content_source_url）。
- 结论：**机制可行——只要有 publish_id，就能通过 freepublish/get 拿到文章 URL。**
- 但前提是文章必须先发表（拿到 publish_id）。目前 GoGo 没有任何已发表文章，所以这条路现在拿不到任何 GoGo 文章链接。要拿到，得先把各产品的海报文章逐一发表，并把 publish_id→article_url 的映射记下来。

### 3. 产品封面图能不能取（已验证：能）

- 自我游产品详情接口 prodDetail 返回的 JSON 里，`data.signImg` 就是产品主封面图 URL。
- 实测产品 50265389：`data.signImg` 为 qnimg.zowoyoo.com 域名的图片 URL（主封面）；页面 DOM 的 `<img>` 里同样能取到（共 37 个 img 标签，去重后 3 个 URL，主图就是上面那个）。
- 另外 `data.pictures`、`data.contentImgs` 里还有更多图片；view 接口的 `data.signImg` 与产品 signImg 相同（酒店封面）。各房型的 `products[N].signImg` 是房型图。
- 但现状：`product_check.py` 现在只拦截 `subscribe/getCal` 和 `subscribe/product/detail` 的返回，没有取 prodDetail 的 JSON，所以 /query 返回里没有封面图。要拿到，需要在 `product_check.py` 里加一段：拦截 prodDetail 返回，取 `data.signImg`（`pictures[0]` 作备选），放进 /query 返回。
- 结论：**封面图能取，技术上没障碍，只需加一段拦截逻辑**（本任务不改服务，只给结论）。

### 4. OpenID 问题（关键堵点）

- 发微信客服消息（包括图文 news 卡）必须指定收件人 OpenID（`touser` 字段）。
- Dify 工作流里没有微信 OpenID：Dify 日志里的用户标识是 Dify 自己的 UUID（标准 UUID 格式），不是微信 OpenID（28 位、以 o 开头）；工作流的会话变量（cur_venue、cur_pkg_no、cur_date、cur_nights、cur_cands、cur_rooms、cur_party、cur_booking_link）里也没有 OpenID。
- 服务器也没有 OpenID：服务器从没收到过微信的消息（公众号后台的服务器地址配的是 Dify 插件的 Endpoint，不是用户服务器），所以服务器不知道任何客人的 OpenID。
- 只有已装的微信插件手里有 OpenID（它从微信收消息、也负责把回复发回去），但它只会发文本，不会发图文卡，也没有把 OpenID 传给 Dify 的设置。
- 待核实：插件是否把 OpenID 作为输入变量传给 Dify（需在 Dify 编排页看“开始”节点的输入变量才能定论；从日志看 user 是 UUID，初步判断没传）。
- 结论：**服务器端现在发不了这张卡，缺的不是卡片数据，而是收件人 OpenID。**没有 OpenID，任何一方（服务器、Dify）都调不了微信客服消息接口。

## 二、发卡片需要的数据（齐了吗）

| 卡片字段 | 来源 | 状态 |
|---|---|---|
| 标题 | /search 的产品标题 + 价格 | 已有 |
| 摘要 | 套餐包含（/query 的 package）+ 价格 | 已有 |
| 封面图 picurl | prodDetail 的 `data.signImg` | 能取，需给 product_check.py 加拦截（未改） |
| 点开链接 url | booking_link（/query 返回的自我游产品页） | 已有 |
| 收件人 OpenID | 只有微信插件有 | **缺，Dify/服务器都没有** |

结论：卡片内容数据都能凑齐（封面图只需小改动），真正的堵点是 OpenID 和发送通道。

## 三、发送通道分析

- 现状通道（Dify 插件）：只能发文本。Dify 工作流只能输出文本；插件把文本经客服消息发给用户。发不了图文卡。
- 服务器直调微信客服消息 news 接口：技术上可行（接口支持 title/description/url/picurl），但需要收件人 OpenID，服务器没有。
- Dify 工作流里加 HTTP 节点调微信接口：同样需要 OpenID 和 access_token，OpenID 没有；access_token 可用服务器上的 AppID/AppSecret 取，但 OpenID 仍缺。
- 另一插件（xwang152-jack）：能建文章、发表文章，但没有“向当前客人发图文客服消息”的工具，装了也推不了卡。
- 结论：**现有条件下，没有任何一方能把图文卡发到客人微信里。**

## 四、推荐方案

### 首选（插件传 OpenID + 服务器发卡接口）

1. 先解决 OpenID：让插件把微信 OpenID 传给 Dify（作为输入变量或 user 字段）。如果现有插件不支持，换一个支持传 OpenID、或支持发图文卡的插件/版本。
2. 服务器加一个发卡接口（例如 POST /wechat/send_card）：入参 OpenID + 标题 + 摘要 + 封面图 + 链接；服务器用存好的 AppID/AppSecret 取 access_token，调微信客服消息 news 接口发卡。
3. Dify 工作流：关键词匹配到产品后，调 /query 取 booking_link 和封面图（product_check.py 加 prodDetail 拦截），再调服务器发卡接口发卡，然后回具体问题答案、问房型。
4. 发 #27 验证。

### 备选 A（文章链接方案，不确定）

1. 把各产品的海报文章逐一在 GoGo 号上发表，调 freepublish/get 拿到文章 URL，建成“产品号→文章 URL”映射（可放服务器 /search 返回里）。
2. Dify 回复里只发那条文章 URL（不加别的文字），测试微信客户端会不会把它渲染成文章卡。
3. 风险：客服消息里的纯文本 URL 不一定渲染成卡（很可能只显示为可点链接文字，达不到截图效果）；且要先发表全部文章、建映射，工作量大。需先拿一条已发表文章实测渲染效果再决定。

### 备选 B（维持现状，不推荐）

继续用插件发文本+裸链接。用户已明确不要这种形式。

## 五、还缺什么 / 需要用户定什么

1. **（前置，URGENT）Dify 草稿被改乱**：18:08–18:12 草稿自动保存变了，丢了“等待提示”和“查卡片链接/解析卡片链接/记下单链接”节点，CASE6 下单链接也没了。发任何新版前必须先恢复草稿。注意：2026-11-28 18:22 查实，Dify 当前 SANDBOX 免费套餐不支持“恢复工作流版本”（付费功能）；替代路是按 #26 的配置手工重建草稿（节点和模板原文已抄下）。需用户定：升级套餐恢复，还是手工重建。
2. **定发送通道**：首选（插件传 OpenID + 服务器发卡接口）还是备选 A（文章链接）？首选需要改/换插件，备选 A 需要先发表文章并实测渲染。
3. **需核实**：插件是否把 OpenID 传给 Dify（看 Dify“开始”节点输入变量）。如果已传，首选方案立刻可行；如果没传，需换插件或等插件支持。
4. **封面图**：确认用自我游产品详情的 signImg 作卡片封面（已验证可取），还是用 GoGo 海报图的 image_url（publish_jobs 里有，但只覆盖已做过海报的几个产品、且按标题记）。
5. 本任务未改任何服务器服务、未发任何消息、未动 Dify；上面提到的 product_check.py 加 prodDetail 拦截、服务器加 /wechat/send_card 接口，均需用户批准后才动手。

## 附：实测记录（2026-11-28）

- freepublish/get：用奇遇测试发表的 publish_id 调接口 → 返回 article_url（mp.weixin.qq.com/s?...）、publish_status、article_id；机制验证通过。
- 产品封面图：50265389 的 prodDetail `data.signImg` 为 qnimg.zowoyoo.com 域名图片 URL（主封面）；DOM 里同样能取到；`data.pictures`、`data.contentImgs` 还有更多图。
- publish_jobs.jsonl：24 条；GoGo newspic 草稿 done 2 条（金海湾，draft_media_id + image_url）；GoGo draft 草稿 done 5 条；confirm 仅 1 条且为奇遇测试；无任何 GoGo 已发表文章链接。
