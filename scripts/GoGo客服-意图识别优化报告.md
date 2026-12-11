# GoGo周边游 Dify 客服意图识别优化报告

> 研究日期：2026-11-27
> 背景：Dify 客服应用现有 14 个分支意图，用户要求尽量多加意图分类（目标 30–50+ 个），让 90% 以上的客人问题直接分到分支，减少 AI 自由问答兜底的次数。模型已批准从 deepseek-v4-flash 升级到 deepseek-v4-pro。

---

## 一、研究来源

| 来源 | 内容 | 链接 |
|------|------|------|
| 携程度假智能客服技术解析（腾讯云开发者社区） | NLU 意图+槽位、模糊意图用"联想问/猜你想问"引导、新意图用聚类发现、DST 对话状态追踪 | https://cloud.tencent.com/developer/news/475318 |
| 刘耀文《意图标签设计》（2026-09-23） | 意图按业务流程划分、意图 vs 槽位、粒度选择、正负样本成对写、7 个酒店标签完整定义 | https://www.liuyaowen.cn/en/posts/ai-machine-learning/intent-label-taxonomy-design |
| 刘耀文《意图不明时怎么办》（2026-09-23） | 缺槽位/多义/超范围/证据不足/服务暂不可用五种不确定性的区分与处理策略 | https://liuyaowen.cn/en/posts/ai-machine-learning/intent-recognition-unknown-clarification |
| 刘耀文《多轮意图识别》（2026） | 短回复消解、任务切换/恢复、pending 状态记录、槽位继承与覆盖规则 | https://www.liuyaowen.cn/en/posts/ai-machine-learning/multi-turn-intent-recognition-context |
| 刘耀文《RAG 与 Agent 意图路由》（2026） | 知识检索/只读工具/写操作/澄清四条处理路径、能力目录与意图映射 | https://www.liuyaowen.cn/en/posts/ai-machine-learning/rag-agent-intent-routing |
| YiteAI《Dify 智能客服实战》第 22 章 | 三层意图识别（规则→小模型→大模型）、槽位填充、情绪检测、转人工五条规则、交接上下文结构化提取 | https://tools.yiteai.com/ar/books/dify/ch22 |
| 掘金《Dify 多轮对话 Agent 进阶》 | Query 改写节点优化、状态机+槽位、任务压栈/切换、长期记忆压缩 | https://juejin.cn/post/7597997108134166555 |
| 东方证券《AI 深度赋能 OTA》（2025-09-20） | 携程 AI 客服省 20% 人力、同程"程心 AI"预订效率 +80%、飞猪 DeepSeek+通义千问行程助手 | https://cdn.hangyan.co/documents/a1/a1ca55d14e0439256751e1fe299e5f7a47923e2232ac40f6dc73c7ca8ab59869.pdf |
| 华客 AI 智能客服 2.0 | 酒旅行业 3000+ 标签模型、1500+ 服务场景、意图理解准确率 99.9%、住前/住中/住后全旅程 | https://www.vocustcloud.com/school/insightcase/554.html |
| AeroChat 酒店客服自动化 | 酒店三段对话（订前销售/到店前行政/住中运营）、六个优先自动化流程 | https://aerochat.ai/industries/hotels |
| MDPI《旅游助手多层提示词意图识别》（2025） | 多层提示词工程分层引导理解+实时 API 验证、显著提升准确率、减少幻觉 | https://mdpi-res.com/d_attachment/applsci/applsci-15-11442/article_deploy/applsci-15-11442-v2.pdf |

---

## 二、核心设计原则（先定规则，再写提示词）

以下原则来自携程技术文章与刘耀文系列，**直接决定意图清单怎么划**，不遵守的话意图越多越乱：

### 原则 1：按"要做什么事"划分意图，不要按"提到了哪个词"

> 例：四句话都含"取消"，但意图完全不同，必须分四个标签：
> - "取消要收手续费吗？"→ `policy_query`（查政策，只读）
> - "帮我取消订单 DEMO-A"→ `cancel_booking`（执行取消，写操作）
> - "取消后退款多久到账？"→ `refund_query`（查退款流程）
> - "先别取消，帮我查下订单"→ `order_query`（查订单状态）

**对 GoGo 的意义**："问价"和"要订"是两个意图；"问能不能改期"和"帮我改期"是两个意图；"问退款规则"和"申请退款"是两个意图。**问 = 查，办 = 执行**，必须分开。

### 原则 2：意图和槽位要分开

- 意图 = 客人想达成什么目标（查价、订房、改期……）
- 槽位 = 完成这个目标需要的参数（酒店名、日期、晚数、人数、房型、预算……）
- "订南沙花园"和"订西溪悦泉居"是**同一个意图 `book_room`**，酒店名是槽位，不要为每个酒店建意图。

### 原则 3：意图的粒度——太粗没用，太细难分

- 太粗："售后"一个意图包了取消、改期、退款、投诉，下游不知道走哪个流程。
- 太细："问早餐时间"和"问退房时间"如果都走同一个知识库检索，可以先共用 `policy_query`，用 `topic` 槽位区分；只有当两者的数据源、合规要求、业务指标不同时才拆。
- **判断要不要拆的标准**：①用户目标有没有稳定可解释的差别；②下游能不能用这个差别选不同的处理能力；③标注员能不能稳定区分；④每个类别有没有足够样本。

### 原则 4：正负样本要成对写

只给正例不够，必须写"最容易混淆的反例"：
- "取消 DEMO-A" vs "先别取消 DEMO-A"
- "查下这个价" vs "就按这个价订"
- "12 月 5 号有房吗" vs "把我的订单改到 12 月 5 号"

### 原则 5：区分五种"不知道"，不要全丢给 ELSE

| 情况 | 例子 | 正确处理 |
|------|------|----------|
| 目标清楚、缺参数 | "我想订房"（缺酒店、日期） | 追问补槽位 |
| 有多个合理解释 | "取消那个"（客人有两个订单） | 反问确认是哪个 |
| 超出能力范围 | 系统不支持开发票 | 说明范围或转人工 |
| 证据不足、都像又都不像 | "嗯"、"???"、"那个" | 请客人重述，或给 3–4 个可选操作 |
| 意图清楚、服务暂时不可用 | 查价接口超时 | 说明服务问题、重试或转人工（这不是意图不明） |

---

## 三、推荐意图清单（共 44 个，分 7 大类）

> 现有 14 个 → 建议扩到 44 个。新增的 30 个用 ★ 标出。
> 每个意图都给了：编号、名称、典型问法、关键槽位、处理方式、容易混淆的意图。

### A 类：售前咨询（问价、找房、比较）——11 个

| # | 意图 | 典型问法（客人会怎么说） | 关键槽位 | 处理 |
|---|------|--------------------------|----------|------|
| A1 | `price_query` 查价 | "多少钱"、"什么价"、"贵不贵"、"最低多少"、"这个套餐什么价格"、"799 是一个人还是两个人" | hotel、package、date | 调查价接口 |
| A2 | `availability_query` 查房态 | "有房吗"、"能住吗"、"12 月 5 号还有房吗"、"那天满了吗"、"周末有房吗" | hotel、package、date、nights | 调房态接口 |
| A3 | `which_hotel` 问哪家 | "哪家好"、"推荐一家"、"带孩子去哪家"、"有温泉的酒店有哪些"、"清远有什么好玩的酒店" | area、budget、people、feature | 推荐+列候选 |
| A4 | `choose_package` 选套餐 | "哪个套餐划算"、"这两个有什么区别"、"含早餐的是哪个"、"买一送一那个怎么样" | hotel、packages[] | 对比套餐内容 |
| A5 | `compare_price` 比价砍价 ★ | "别家才 699，你能便宜点吗"、"携程上更便宜"、"能不能再优惠点"、"有没有优惠券"、"最低能到多少" | hotel、package、rival_price | 砍价话术+转人工兜底 |
| A6 | `compare_multi` 多套餐比较 ★ | "南沙和西溪哪个好"、"799 和 999 的区别"、"帮我比较下这三个" | hotels[]/packages[] | 并行查价+汇总对比 |
| A7 | `ask_date` 问日期 ★ | "什么时候能用"、"有效期到几号"、"周末能用吗"、"春节可以用吗"、"12 月 24 号能住吗" | hotel、package、date | 查有效期+黑out 日期 |
| A8 | `ask_hotel_info` 问酒店介绍 ★ | "这家酒店怎么样"、"有泳池吗"、"房间多大"、"能看到海吗"、"是几星的"、"新不新" | hotel、topic | 知识库检索 |
| A9 | `ask_room_type` 问房型 ★ | "有什么房型"、"大床还是双床"、"能住几个人"、"有家庭房吗"、"带阳台吗"、"有私汤吗" | hotel、room_type | 知识库+套餐详情 |
| A10 | `ask_location` 问位置交通 ★ | "在哪"、"怎么去"、"离广州多远"、"有接送吗"、"附近有什么玩的"、"开车要多久" | hotel | 知识库检索 |
| A11 | `ask_promo` 问优惠活动 ★ | "现在有什么活动"、"双 11 有优惠吗"、"团购价多少"、"拼房有人吗"、"会员有什么优惠" | hotel/package | 政策表+知识库 |

### B 类：预订交易（下单、付款、确认）——6 个

| # | 意图 | 典型问法 | 关键槽位 | 处理 |
|---|------|----------|----------|------|
| B1 | `booking_link` 发下单链接 | "怎么订"、"我要订"、"下单链接发我"、"在哪买"、"发个链接" | hotel、package | 发产品链接 |
| B2 | `book_confirm` 确认预订 ★ | "我刚下单了，帮我确认下"、"订好了吗"、"付款成功了，房间留了吗"、"订单号 XXX，查一下" | order_id、phone | 查订单状态 |
| B3 | `payment_query` 问付款 ★ | "怎么付款"、"能微信付吗"、"支持信用卡吗"、"要先付全款吗"、"能到店付吗" | order_id | 政策表 |
| B4 | `order_query` 查订单 ★ | "我的订单呢"、"查一下我的订单"、"订单状态怎么样"、"什么时候确认" | order_id/phone | 查订单接口/转人工 |
| B5 | `need_invoice` 开发票 ★ | "能开发票吗"、"发票怎么开"、"要报销，开发票"、"发票抬头怎么写" | order_id、invoice_title | 说明流程/转人工 |
| B6 | `group_buy` 团购拼房 ★ | "团购怎么拼"、"有人拼房吗"、"三个人能拼吗"、"拼房怎么分钱" | hotel、package、date | 政策+转人工 |

### C 类：订单售后（改、退、查）——7 个

| # | 意图 | 典型问法 | 关键槽位 | 处理 |
|---|------|----------|----------|------|
| C1 | `change_booking` 改期 ★ | "改到下周"、"日期改一下"、"能改期吗"、"我想换个时间"、"改到 12 月 10 号" | order_id、new_date | 核规则+转人工执行 |
| C2 | `cancel_booking` 取消订单 ★ | "帮我取消"、"不去了，退掉"、"取消订单"、"退了它" | order_id | 核规则+转人工执行 |
| C3 | `cancel_policy` 问取消规则 ★ | "取消要收手续费吗"、"提前几天取消免费"、"不去能退吗"、"取消政策是什么" | hotel、package | 政策表 |
| C4 | `refund_query` 问退款 ★ | "退款多久到账"、"钱什么时候退回来"、"退到哪里"、"退款进度" | order_id | 政策表+查退款状态 |
| C5 | `refund_request` 申请退款 ★ | "申请退款"、"把钱退给我"、"我要退款" | order_id、reason | 转人工 |
| C6 | `add_guest` 加人加床 ★ | "能加一个人吗"、"加床多少钱"、"多带个孩子怎么算"、"三个人住要加钱吗" | order_id、add_count | 政策表+转人工 |
| C7 | `complaint` 投诉 ★ | "太差了"、"我要投诉"、"房间跟图片不一样"、"服务态度不好"、"要求赔偿" | order_id、issue | 先道歉+转人工 |

### D 类：入住政策（住前问清楚）——10 个

| # | 意图 | 典型问法 | 关键槽位 | 处理 |
|---|------|----------|----------|------|
| D1 | `checkin_time` 入住时间 ★ | "几点能入住"、"可以早点到吗"、"最早几点入住"、"半夜到能入住吗" | hotel | 知识库 |
| D2 | `checkout_time` 退房时间 ★ | "几点退房"、"能晚点退吗"、"延迟退房要钱吗"、"退房最晚几点" | hotel | 知识库 |
| D3 | `breakfast_query` 早餐 ★ | "含早餐吗"、"早餐几点"、"早餐多少钱一位"、"孩子早餐怎么算"、"能加早餐吗" | hotel、package | 知识库+套餐详情 |
| D4 | `child_policy` 儿童政策 ★ | "孩子怎么收费"、"1 米 2 以下免费吗"、"儿童能泡温泉吗"、"有儿童床吗"、"带孩子有什么要注意" | hotel、child_age、child_height | 知识库 |
| D5 | `pet_policy` 宠物 ★ | "能带狗吗"、"带宠物住要加钱吗"、"有宠物房吗" | hotel | 知识库 |
| D6 | `parking_query` 停车 ★ | "有停车场吗"、"停车收费吗"、"车位紧张吗"、"能充电吗" | hotel | 知识库 |
| D7 | `deposit_query` 押金 ★ | "要押金吗"、"押金多少"、"押金什么时候退" | hotel | 知识库 |
| D8 | `facility_query` 设施 ★ | "温泉几点开"、"泳池开放时间"、"有健身房吗"、"WiFi 密码多少"、"有洗衣房吗"、"能唱 K 吗" | hotel、facility | 知识库 |
| D9 | `shuttle_query` 接送 ★ | "有接送吗"、"到高铁站怎么走"、"能帮忙叫车吗"、"有班车吗" | hotel | 知识库 |
| D10 | `nearby_query` 周边 ★ | "附近有什么玩的"、"周边有吃饭的地方吗"、"离景区多远"、"附近有超市吗" | hotel | 知识库 |

### E 类：多轮对话管理——4 个

| # | 意图 | 典型问法 | 关键槽位 | 处理 |
|---|------|----------|----------|------|
| E1 | `confirm_yes` 肯定确认 ★ | "好的"、"对"、"就是这个"、"嗯"、"可以" | —（继承上一轮 pending 的问题） | 继续上一轮任务 |
| E2 | `confirm_no` 否定/换一个 ★ | "不是这个"、"换一个"、"不对"、"不要这个"、"再看看别的" | — | 回到上一轮重新选 |
| E3 | `switch_topic` 切换话题 ★ | （上一句问南沙，下一句）"西溪呢"、"那清远的呢"、"换一家看看" | new_hotel | 保留旧任务挂起、开新任务 |
| E4 | `ask_again` 追问补充 ★ | "还有呢"、"然后呢"、"还有什么"、"具体点" | — | 基于上文继续展开 |

### F 类：其他——4 个

| # | 意图 | 典型问法 | 关键槽位 | 处理 |
|---|------|----------|----------|------|
| F1 | `chitchat` 闲聊 | "你好"、"在吗"、"你是谁"、"谢谢"、"拜拜" | — | 礼貌回复+引导问产品 |
| F2 | `human_request` 找人工 | "转人工"、"找客服"、"真人"、"让你们老板来"、"人工客服" | — | 直接转人工 |
| F3 | `feedback` 意见建议 ★ | "建议你们……"、"希望以后……"、"你们应该……" | — | 记录+感谢 |
| F4 | `out_of_scope` 超出范围 ★ | "能帮我订机票吗"、"明天天气怎么样"、"帮我叫个外卖" | — | 说明只做酒店套餐+转人工/婉拒 |

### G 类：兜底——2 个

| # | 意图 | 典型问法 | 关键槽位 | 处理 |
|---|------|----------|----------|------|
| G1 | `unclear` 模糊不清 ★ | "那个"、"嗯"、"???"、"在吗"、只发一张图、只发一个表情 | — | 反问澄清 / 给 3–4 个可选操作 |
| G2 | `ai_free_answer` AI 自由回答 ★ | 所有分不到上面 42 个的、但又在酒店旅游范围内的问题 | — | LLM 结合知识库+对话历史自由回答，回答后标记"低置信度"供复核 |

**合计 44 个意图。**其中 A 类 11 个、B 类 6 个、C 类 7 个、D 类 10 个、E 类 4 个、F 类 4 个、G 类 2 个。

> 覆盖率估算：原有 14 个分支大约覆盖售前核心问题（查价、查房态、选套餐、下单），约占客人问题的 55–65%。扩到 44 个后，新增的 D 类入住政策（10 个）+ C 类售后（7 个）+ B 类交易（4 个新增）+ E 类多轮管理（4 个）大约再覆盖 25–30%，合计可达 85–92%。剩下的 8–15% 由 G2 AI 自由回答兜底，真正需要转人工的可以压到 5% 以下。

---

## 四、容易混淆的意图区分表（重点！）

提示词里必须写清楚这些区分规则，否则模型会在这几组上反复错：

| 混淆组 | 区分关键 | 例子 |
|--------|----------|------|
| 查价 vs 比价砍价 | 有没有提到"别家/更便宜/优惠" | "多少钱"→查价；"别家才 699"→砍价 |
| 查价 vs 要订 | 有没有下单动作词（"订"、"买"、"下单"、"发链接"） | "这个多少钱"→查价；"我要订这个"→发下单链接 |
| 问哪家 vs 选套餐 | 有没有锁定一家酒店 | "清远哪家好"→问哪家；"南沙这两个套餐哪个好"→选套餐 |
| 选套餐 vs 多套餐比较 | 比较对象是同一酒店内还是跨酒店 | 同一酒店内两个套餐→选套餐；南沙 vs 西溪→多套餐比较 |
| 问日期 vs 改期 | 有没有已下单（order_id /"我的订单"） | "12 月 5 号能住吗"→问日期；"我的订单改到 12 月 5 号"→改期 |
| 问取消规则 vs 取消订单 | 是问政策还是要执行 | "取消收手续费吗"→问取消规则；"帮我取消"→取消订单 |
| 问退款 vs 申请退款 | 是问流程还是要执行 | "退款多久到账"→问退款；"把钱退给我"→申请退款 |
| 查房态 vs 查价 | 问"有房吗"还是"多少钱" | "12 月 5 号有房吗"→查房态；"12 月 5 号多少钱"→查价 |
| 入住时间 vs 延迟退房 | 问"几点能进"还是"几点能走" | "几点入住"→入住时间；"能晚点退吗"→退房时间 |
| 儿童政策 vs 加人加床 | 问"孩子怎么收费"还是"多加一个人" | "1 米 2 孩子免费吗"→儿童政策；"我们三个人住"→加人加床 |
| 肯定确认 vs 闲聊 | 是不是在回答上一轮的提问 | 上轮问"要不要这个套餐"，回"好的"→肯定确认；开场白"你好"→闲聊 |
| 切换话题 vs 追问补充 | 是换了酒店/产品，还是在原话题上深入 | "那西溪呢"→切换话题；"还有呢"→追问补充 |

---

## 五、可直接用的意图识别提示词（Dify LLM 节点）

> 以下提示词按 deepseek-v4-pro 设计，可直接贴进 Dify 意图识别 LLM 节点的 System Prompt。
> 结构：角色 → 意图清单 → 槽位定义 → 区分规则 → 输出格式 → Few-shot 例子 → 特殊处理。
> 注意：完整版约 3800 字，Dify LLM 节点放得下；如果嫌长，可以把"意图清单"拆成一份单独的文档挂知识库、提示词里只写"按知识库里的意图清单分类"。

```
你是 GoGo周边游公众号客服的意图识别器。你的任务是把客人发来的每句话分类到一个意图，并抽取出关键信息。

## 一、意图清单（44 个）

### A. 售前咨询
- price_query 查价：问价格
- availability_query 查房态：问有没有房、能不能住
- which_hotel 问哪家：让推荐酒店、问哪家好
- choose_package 选套餐：同一酒店内比较套餐
- compare_price 比价砍价：提到别家更便宜、要求优惠
- compare_multi 多套餐比较：跨酒店或跨套餐比较
- ask_date 问日期：问有效期、能不能用、黑out日期
- ask_hotel_info 问酒店介绍：问酒店怎么样、有没有泳池、房间多大
- ask_room_type 问房型：问房型、床型、能住几人
- ask_location 问位置交通：问在哪、怎么去、离多远
- ask_promo 问优惠活动：问活动、团购、拼房、会员优惠

### B. 预订交易
- booking_link 发下单链接：要订、要链接
- book_confirm 确认预订：刚下单了让确认
- payment_query 问付款：怎么付、支持什么方式
- order_query 查订单：查我的订单状态
- need_invoice 开发票：要发票、报销
- group_buy 团购拼房：拼房、团购

### C. 订单售后
- change_booking 改期：已下单的订单改日期
- cancel_booking 取消订单：已下单的订单要取消
- cancel_policy 问取消规则：问取消收不收费
- refund_query 问退款：问退款多久到账
- refund_request 申请退款：要求退钱
- add_guest 加人加床：加人、加床、多带孩子
- complaint 投诉：投诉、要求赔偿

### D. 入住政策
- checkin_time 入住时间：几点入住、能不能早到
- checkout_time 退房时间：几点退房、能不能晚退
- breakfast_query 早餐：含不含早、早餐时间、多少钱
- child_policy 儿童政策：孩子收费、身高线、儿童床
- pet_policy 宠物：能不能带宠物
- parking_query 停车：停车场、收费、充电
- deposit_query 押金：押金多少、什么时候退
- facility_query 设施：温泉/泳池开放时间、WiFi、健身房
- shuttle_query 接送：接送、班车、叫车
- nearby_query 周边：附近玩什么、吃饭、超市

### E. 多轮对话管理
- confirm_yes 肯定确认：好的、对、就是这个（回答上一轮的提问）
- confirm_no 否定换一个：不是这个、换一个、不要这个
- switch_topic 切换话题：上一句说 A 酒店，这句说 B 酒店
- ask_again 追问补充：还有呢、然后呢、具体点

### F. 其他
- chitchat 闲聊：你好、在吗、谢谢、拜拜
- human_request 找人工：转人工、找真人
- feedback 意见建议
- out_of_scope 超出范围：订机票、查天气、叫外卖等非酒店套餐问题

### G. 兜底
- unclear 模糊不清：只有一个词、一个表情、一张图，无法判断
- ai_free_answer AI 自由回答：以上 42 个都分不进去、但又在酒店旅游范围内

## 二、槽位定义（需要抽取的信息）

- hotel：酒店名。客人可能说简称、俗称、错别字，要归一化到标准名。
  俗称对照：南沙=广州南沙花园酒店；西溪=贺州西溪温泉大酒店/悦泉居；金海湾=惠州金海湾嘉华；三正=东莞塘厦三正半山温泉酒店。
  只说"南沙那个"、"最便宜的"时，hotel 从对话历史里继承，不要留空。
- package：套餐名或套餐特征（如"买一送一"、"双早双晚"、"含晚餐那个"）。
- date：日期。把"明天"、"下周六"、"12 月 5 号"、"圣诞节"都换算成 YYYY-MM-DD。今天是 {{today}}。
- nights：晚数。默认 1。
- adults：成人数。默认 2。
- children：儿童数及年龄/身高（如有）。
- room_type：房型（如大床房、双床房、家庭房）。
- budget：预算（如有提到）。
- order_id：订单号（如有提到）。
- rival_price：客人提到的别家价格（如有）。

## 三、区分规则（最容易错的地方，务必遵守）

1. "问"和"办"要分开：问价格/政策/规则 → 查价/问规则类意图；要求执行（取消、改期、退款）→ 执行类意图。
2. "多少钱"没有别家对比 → price_query；提到"别家更便宜"、"能不能优惠" → compare_price。
3. "我要订"、"发链接" → booking_link；"多少钱" → price_query。
4. 没有订单号、没说"我的订单"，问"12 月 5 号能住吗" → ask_date 或 availability_query；说了"我的订单改到 12 月 5 号" → change_booking。
5. "取消收手续费吗" → cancel_policy；"帮我取消" → cancel_booking。
6. "退款多久到账" → refund_query；"把钱退给我" → refund_request。
7. 上一轮系统刚问了问题，客人回"好的"、"对" → confirm_yes；开场白说"你好" → chitchat。
8. 客人只说"南沙"、"那个"、"嗯" → 先看对话历史能不能补全；补不全 → unclear。

## 四、输出格式（只输出 JSON，不要解释）

{
  "intent": "意图编号",
  "confidence": 0.0-1.0,
  "slots": {
    "hotel": "标准酒店名或null",
    "package": "套餐名或null",
    "date": "YYYY-MM-DD或null",
    "nights": 数字或null,
    "adults": 数字或null,
    "children": 数字或null,
    "room_type": "房型或null",
    "budget": 数字或null,
    "order_id": "订单号或null",
    "rival_price": 数字或null
  },
  "needs_clarify": true/false,
  "clarify_question": "如果需要追问，写出要问客人的话；不需要则为null"
}

## 五、置信度规则

- confidence >= 0.85：直接走对应分支。
- 0.6 <= confidence < 0.85：走对应分支，但在回复开头加一句确认，例如"您是想问南沙花园 12 月 5 号的价格对吗？"
- confidence < 0.6：intent 填 ai_free_answer，needs_clarify 填 true，clarify_question 写出追问。
- 完全无法判断：intent 填 unclear。

## 六、例子（Few-shot）

输入："南沙花园酒店多少钱"
输出：{"intent": "price_query", "confidence": 0.97, "slots": {"hotel": "广州南沙花园酒店", "package": null, "date": null, "nights": null, "adults": null, "children": null, "room_type": null, "budget": null, "order_id": null, "rival_price": null}, "needs_clarify": false, "clarify_question": null}

输入："别家才 699，你们能便宜点吗"
输出：{"intent": "compare_price", "confidence": 0.95, "slots": {"hotel": null, "package": null, "date": null, "nights": null, "adults": null, "children": null, "room_type": null, "budget": null, "order_id": null, "rival_price": 699}, "needs_clarify": false, "clarify_question": null}

输入："12 月 5 号有房吗"
（对话历史：上一句客人问"西溪悦泉居多少钱"，系统回了价格）
输出：{"intent": "availability_query", "confidence": 0.93, "slots": {"hotel": "贺州西溪森林悦泉居温泉酒店", "package": null, "date": "2026-12-05", "nights": null, "adults": null, "children": null, "room_type": null, "budget": null, "order_id": null, "rival_price": null}, "needs_clarify": false, "clarify_question": null}

输入："我的订单改到下周六"
输出：{"intent": "change_booking", "confidence": 0.9, "slots": {"hotel": null, "package": null, "date": "2026-12-05", "nights": null, "adults": null, "children": null, "room_type": null, "budget": null, "order_id": null, "rival_price": null}, "needs_clarify": true, "clarify_question": "请问您的订单号是多少，我帮您核对一下能不能改期？"}

输入："取消要收手续费吗"
输出：{"intent": "cancel_policy", "confidence": 0.96, "slots": {"hotel": null, "package": null, "date": null, "nights": null, "adults": null, "children": null, "room_type": null, "budget": null, "order_id": null, "rival_price": null}, "needs_clarify": false, "clarify_question": null}

输入："帮我取消"
输出：{"intent": "cancel_booking", "confidence": 0.88, "slots": {"hotel": null, "package": null, "date": null, "nights": null, "adults": null, "children": null, "room_type": null, "budget": null, "order_id": null, "rival_price": null}, "needs_clarify": true, "clarify_question": "请问要取消的是哪个订单？麻烦提供一下订单号。"}

输入："好的"
（对话历史：系统刚问"要不要我把南沙花园的下单链接发您？"）
输出：{"intent": "confirm_yes", "confidence": 0.95, "slots": {"hotel": "广州南沙花园酒店", "package": null, "date": null, "nights": null, "adults": null, "children": null, "room_type": null, "budget": null, "order_id": null, "rival_price": null}, "needs_clarify": false, "clarify_question": null}

输入："嗯"
（无对话历史，刚开场）
输出：{"intent": "unclear", "confidence": 0.4, "slots": {"hotel": null, "package": null, "date": null, "nights": null, "adults": null, "children": null, "room_type": null, "budget": null, "order_id": null, "rival_price": null}, "needs_clarify": true, "clarify_question": "您好，我是 GoGo周边游客服，请问想了解哪个酒店的套餐呢？可以告诉我酒店名或者想去的地方哦～"}

输入："孩子 1 米 2 以下免费吗"
输出：{"intent": "child_policy", "confidence": 0.94, "slots": {"hotel": null, "package": null, "date": null, "nights": null, "adults": null, "children": 1, "room_type": null, "budget": null, "order_id": null, "rival_price": null}, "needs_clarify": false, "clarify_question": null}

输入："能带狗吗"
输出：{"intent": "pet_policy", "confidence": 0.97, "slots": {"hotel": null, "package": null, "date": null, "nights": null, "adults": null, "children": null, "room_type": null, "budget": null, "order_id": null, "rival_price": null}, "needs_clarify": false, "clarify_question": null}
```

---

## 六、模糊意图处理流程（Dify 工作流改造建议）

```
客人发消息
    │
    ▼
┌─────────────────────────┐
│ 意图识别 LLM (pro 模型)  │
│ 输出 intent + confidence │
│ + slots + needs_clarify  │
└───────────┬─────────────┘
            │
    ┌───────┼───────┬───────────┐
    │       │       │           │
confidence  confidence confidence  intent =
>= 0.85   0.6-0.85  < 0.6    unclear
    │       │       │           │
    ▼       ▼       ▼           ▼
 直接走   先确认   走 AI      反问澄清
 对应分支  再走分支  自由回答   或给选项
          (回复开头  (结合知识
          加确认句)  库+历史)
                          │
                          ▼
                    AI 回答后标记
                    "低置信度"
                    供人工复核
                          │
                    客人追问 2 次
                    仍解决不了
                          │
                          ▼
                    转人工
                    (带完整对话
                    历史+已识别
                    的槽位)
```

### 转人工的触发条件（满足任一即转）

1. 客人明确说"转人工"、"找真人"
2. AI 自由回答 2 次客人仍不满意（通过"解决了/没解决"的追问判断，或客人重复问同一问题）
3. 投诉类意图（`complaint`）直接转人工，AI 只先道歉
4. 退款申请（`refund_request`）、取消订单（`cancel_booking`）、改期（`change_booking`）——AI 核对规则后转人工执行，不直接操作订单
5. 对话超过 15 轮仍未解决
6. 情绪检测为愤怒（可通过 LLM 判断语气）

### 转人工时要带给人工的信息（结构化交接）

```json
{
  "hotel": "客人问的酒店",
  "package": "套餐",
  "date": "日期",
  "intent_history": ["price_query", "availability_query", "compare_price"],
  "slots_collected": {"hotel": "南沙花园", "date": "2026-12-05", "adults": 2},
  "issue_summary": "客人问南沙 12 月 5 号的价格和房态，觉得贵，想砍价",
  "steps_taken": ["已查价 909", "已查房态有房", "已给砍价话术"],
  "blockers": "客人坚持要 800 以下，AI 无权降价",
  "user_emotion": "neutral / impatient / angry"
}
```

---

## 七、多轮对话意图继承规则

> 核心问题：客人上一句说"南沙"，下一句说"那 12 月 5 号有房吗"，第二句里没有酒店名，怎么办？

### 规则

1. **槽位继承**：对话变量（cur_hotel、cur_package、cur_date、cur_nights、cur_adults、cur_children）一旦填上就一直保留，直到客人明确换了（"换一家看看"→清空 hotel，保留 date；"改到下周"→更新 date）。
2. **代词消解**："那个"、"它"、"这家"、"那家"都指上文提到的酒店/套餐，提示词里要写"代词指代对话历史里最近提到的酒店"。
3. **短回复消解**：客人只回"1"、"好的"、"不要"时，看系统上一轮问了什么（pending 状态）：
   - 系统问"1 是大床房、2 是双床房"，客人回"1"→ 选大床房
   - 系统问"要不要发下单链接"，客人回"好的"→ confirm_yes
   - 系统问"要哪个套餐"，客人回"不要这个"→ confirm_no
4. **任务切换**：客人中途换话题（"南沙多少钱"→"西溪呢"），把南沙任务挂起（suspended），开西溪新任务；如果客人之后说"还是回来看南沙"，恢复挂起的任务，槽位还在。
5. **任务放弃**：客人明确说"算了"、"不要了"、"先不订了"，清空当前任务的槽位。
6. **新任务判定**："再订一间上海的"（已有北京订单）→ 新任务，不要覆盖北京的槽位。

### Dify 实现方式

- 用对话变量存槽位：cur_hotel、cur_package、cur_date、cur_nights、cur_adults、cur_children、cur_order_id
- 用一个变量存 pending：系统上一轮在等什么回答（等确认 / 等选套餐 / 等订单号）
- 意图识别 LLM 节点的提示词里，把对话历史（最近 4–6 轮）和当前槽位都传进去，让模型自己做消解
- 每次意图识别后，用代码节点更新槽位：新抽到的非空槽位覆盖旧值，空值保留旧值

---

## 八、实施建议（按优先级）

| 优先级 | 事项 | 工作量 | 预期效果 |
|--------|------|--------|----------|
| P0 | 把意图识别提示词换成第五节的完整版（含 44 个意图 + Few-shot） | 1 次粘贴+发布 | 识别准确率显著提升，模糊问题减少 |
| P0 | 模型从 flash 升级到 pro（用户已批准，DeepSeek 有充值） | 改 2 个节点模型+发布 | 复杂意图、口语化表达识别更准 |
| P0 | 加 D 类入住政策 10 个分支（知识库检索即可，工作量小） | 10 个分支+知识库 | 覆盖 15–20% 现在走 ELSE 的问题 |
| P1 | 加 C 类售后 7 个分支（改期/取消/退款/加人/投诉） | 7 个分支+转人工逻辑 | 覆盖 10–15% 现在走 ELSE 的问题 |
| P1 | 加 E 类多轮管理 4 个分支（确认/否定/切换/追问） | 4 个分支+槽位继承 | 多轮对话不再丢上下文 |
| P1 | ELSE 分支改造：先 AI 自由回答，2 次解决不了再转人工 | 1 个 LLM 节点+计数器 | 兜底更智能，转人工率下降 |
| P2 | 加 B 类交易 4 个新增分支（确认预订/付款/发票/团购） | 4 个分支 | 覆盖下单后的问题 |
| P2 | 置信度分流：0.6–0.85 先确认再走分支；<0.6 走 AI 自由回答 | 条件分支改造 | 减少误判导致的答非所问 |
| P2 | 意图识别失败日志：把 confidence < 0.6 的问题记下来，每周复盘补意图 | 加日志节点或定期导出 | 意图清单持续迭代，越用越准 |

---

## 九、注意事项

1. **不要一次性上 44 个分支**：建议分两批——第一批上 D 类（10 个，纯知识库检索，最稳）+ E 类（4 个，多轮管理）；跑一周看数据，第二批再上 C 类（7 个，涉及转人工逻辑）和 B 类新增（4 个）。
2. **意图越多，Few-shot 越重要**：每个新增意图至少给 2–3 个典型问法例子写进提示词，否则模型容易把新意图和旧意图搞混。
3. **新意图上线后要回归测试**：用原来的测试用例（南沙查价、西溪查房态、砍价、下单等）跑一遍，确认没有把原来能识别的搞坏了。
4. **知识库要跟上**：D 类 10 个意图全靠知识库回答，知识库里必须有对应的内容（入住时间、早餐、儿童政策、停车、押金、设施开放时间等），缺了就补。
5. **定期复盘**：每周导出一次 confidence < 0.6 的对话，看哪些问题反复出现，把高频的补成新意图或加进 Few-shot。
