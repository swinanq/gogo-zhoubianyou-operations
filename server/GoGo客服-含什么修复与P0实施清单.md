# GoGo客服：“含什么”修复 + P0 实施清单

> 准备日期：2026-11-29；状态：**只做方案，未动 Dify、未动服务器**。#27 正在发（浏览器任务在跑），这两份清单等 #27 发完再执行。执行前先做每份清单里的“第 0 步核实”。

---

## 一、任务一：“含什么”修复

### 已查实的事实（有据可查的，不用再查）

1. **/query 确实返回 `package`，是字符串数组，最多 15 条。** 证据：服务器 `/root/gogo/product_check.py` 第 89–108 行拼 `package` 列表、第 132 行返回 `"package": package`；`query_service.py` 原样透传 `query_product()` 的返回字典。`package` 的来源：①产品标题里“享”后面的部分；②产品页正文里 ≤60 字、含关键词（早餐/晚餐/双早/双晚/温泉/泳池/旅拍/自助/门票/房券/停车/接送/下午茶/宵夜）的行，排除含“产品编号/停售时间/使用日期”的行和 Related Products 区。
2. **“解析卡片链接”代码节点把 `package` 丢了。** #26 原文 9 行只从 body 取 `booking_link`，返回 `{"booking_link": link}`；#27 把它扩到 booking_link + cover_image + description 三项，仍然没有 package。所以走 CASE4 的话，/query 调了、package 回来了，但在解析这一步被丢掉，到不了任何回答节点。
3. **14 个 CASE 里没有“问套餐包含”意图。** 现有分支：CASE1 房态、CASE2 价格、CASE3 问哪家、CASE4 选套餐、CASE5 问日期、CASE6 下单、CASE7 转人工、CASE8 闲聊、CASE9 问是哪家、CASE10 砍价、CASE11 不能留房、CASE12 再比较、CASE13 多套餐、CASE14 已购买、ELSE 固定政策查表→知识库。“含什么/含早餐吗”没有对应的分支。
4. **走 ELSE 的话 package 根本没被取过。** ELSE 链路只做知识库检索，不调 /query。且 00:45 之前知识库里没有每套餐的包含内容（第 10 节“套餐与房型”是 00:45 才同步的），检索不到就只能回“跟同事核实”之类的兜底。

### 待核实（本地文件里没有，执行第 0 步时在 Dify 画布上确认）

- “南沙套餐含什么”“含早餐吗”实际走到 CASE4 还是 ELSE（看预览里哪个分支亮起来）。
- “跟同事核实”这句话出自哪个节点（模板还是 LLM 生成的兜底）。
- “解析卡片链接”节点当前代码的准确原文（#27 改完后的版本，执行时先读出来再改，不要凭记忆覆盖）。

### 改法清单（按顺序做，逻辑层修法，不逐个产品改）

**第 0 步：核实（先做，决定后面用 A 路还是 B 路）**
- 在 Dify 预览开全新会话，依次发“南沙套餐含什么”“含早餐吗”，看工作流跑到哪个分支，记下来。
- 打开“解析卡片链接”节点，抄下当前代码原文（确认它输出哪几项）。

**第 1 步：改“解析卡片链接”代码节点（唯一要改代码的地方）**
- 在现有输出之外再加一项 `pkg_inclusions`。追加的代码（Python3，拼进现有 return 的字典里）：
```python
pkg = body.get("package") or []
pkg_inclusions = "、".join(pkg)[:200] if isinstance(pkg, list) else str(pkg)[:200]
```
即：把 body 里 `package` 数组用“、”连起来，截到 200 字，输出为 `pkg_inclusions`。其余输出（booking_link、cover_image、description）不动。
- 改完点保存，重新读一遍节点确认代码没被浏览器自动缩进弄坏。

**第 2 步：改“匹配产品与路由”代码节点，加一条 inclusions 规则**
- 在路由计算里加一条规则（放在现有路由判断之前或之后均可，但必须在返回 route 之前）：
- 条件：用户原问句含“含/包含/包什么/含什么/有什么/包不包”任一词，且已匹配到产品（pkg_no 非空）。
- 动作：`route = "inclusions"`，并照旧落盘 pkg_no / pkg_name / price / cutoff / captured（复用默认选套餐分支的落盘逻辑，不要另写一套）。
- 注意：这条规则只认“问包含”，不认“选套餐”（“哪个套餐划算”不含上述关键词，走原有 CASE4）。如果第 0 步发现“含什么”本来就走 CASE4，也可以把这一步换成更轻的替代：在 CASE4 链路“解析卡片链接”之后加一个 IF 节点判断问句是否含上述关键词，是则走新回答节点、否则走“选套餐”——效果一样，选哪种看执行时哪个顺手，只做一种，不要两套并存。

**第 3 步：加一个新分支“问套餐包含”（route = "inclusions"）**
- 链路复用现有节点，不新建 HTTP 节点：查卡片链接（现有 HTTP 节点，GET /query，product_id 用匹配产品与路由/pkg_no，Authorization 用环境变量芯片 Bearer REDACTED）→ 解析卡片链接（第 1 步已扩展，输出 pkg_inclusions）→ 发套餐包含（新建直接回复节点）。
- 分支连线：从路由分流处引出 inclusions 分支，接到“查卡片链接”；不要从 CASE4 里分叉，避免两条链路抢同一个节点。

**第 4 步：新建“发套餐包含”直接回复节点（模板，变量全部用芯片）**
- 模板复用 #27 “选套餐”的产品卡结构（卡在前、第二行问房型），只把中间改成包含内容：
```

{"title": "{短标题/套餐名芯片}", "description": "{description 芯片}", "picurl": "{cover_image 芯片}", "url": "{booking_link 芯片}"}
{套餐名芯片}包含：{pkg_inclusions 芯片}
想选哪个房型？告诉我，我帮你查一下房态和价格～
```
- 要点：①卡必须放最前面（产品卡铁律：关键词触发先发卡）；②包含内容直接给，不要写“跟同事核实”；③第二行问房型不能省；④整体简短，不要加“需酒店二次确认”之类的尾巴（用户 2026-11-28 21:55 简短规则）；⑤不要在正文里贴 booking_link 裸链接（卡里已经有了）。
- 如果 pkg_inclusions 为空（/query 没返回 package）：模板里这行会是空的——要在“发套餐包含”之前加一个兜底：如果 pkg_inclusions 为空，改走 ELSE 知识库（第 10 节有包含内容）或回一句“这个套餐的包含内容我这边暂时没查到，稍等片刻，我帮您跟同事确认一下～”再转人工。不要让客人看到空行。

**第 5 步：预览验证（发版前必须过）**
- 开全新会话，依次跑三问：
1. “南沙套餐含什么”——应先出产品卡，再出包含内容（含双人自助早餐等，与 /query 的 package 一致），再问房型；不能出现“跟同事核实”。
2. “含早餐吗”（接在第 1 问之后，不带酒店名）——应继承上文酒店（南沙），同样先出卡再给包含内容，验证槽位继承不断。
3. “禅泉套餐含什么”——切酒店，应出禅泉的卡和禅泉的包含内容，不能串成南沙的，验证切换酒店智能。
- 每问核对：包含内容与服务器 /query 返回的 package 是否一致（抽查一问即可，用 /query 对一下）；卡是否在最前面；房型追问是否在。

**第 6 步：发布**
- 三问都通过后再发布为新版本（#28，不要并进正在发的 #27）。发布后在微信实测一遍“南沙套餐含什么”。

### 备选与注意事项

- **知识库第 10 节是后备，不是主路。** 第 10 节“套餐与房型”里有每套餐的包含内容且已同步到 Dify（00:45），所以 ELSE/知识库路径现在也可能答上“含什么”。但知识库是关键词检索且设置页 Top K=2（之前记录为 8，待核对），一次只捞 2 个片段，捞错酒店的概率不低，不能当主路。主路必须是上面清单的 /query 路径。
- **不要动识别意图提示词（1459 字符）。** 这次修复不加新意图，靠路由代码里的关键词规则分流，避免动提示词带来的回归风险。
- **不要逐个产品改。** 这是逻辑层修复：改解析节点、路由规则、一个通用分支，所有产品共用。


---

## 二、任务二：P0 实施准备

> P0 三件套（按《GoGo客服-意图识别优化报告》第八节）：①贴 44 意图版提示词；②模型 flash→pro（报告说改 2 个节点）；③加 D 类入住政策 10 个分支。**P0 只做这三件**，E 类多轮管理 4 分支、C 类售后 7 分支是 P1，B 类新增 4 分支和置信度分流是 P2，这次不做。报告第九节也提醒：不要一次性上 44 个分支，第一批只上 D 类（10 个）+ E 类（4 个）——但 P0 的定义里 E 类是 P1，所以本次 P0 = 提示词 + 模型 + D 类 10 分支，不含 E 类。

### P0-1：定制版意图识别提示词（44 意图版）全文——执行时原样贴进“识别意图”LLM 节点的 System Prompt

> 来源：报告第五节。约 3800 字，Dify LLM 节点放得下。注意两点：①提示词里的 `{{today}}` 是占位符，执行时要确认当前 1459 字符版提示词里日期是怎么传进去的（工作流里有“今天日期”节点），按同样方式把真实日期传给新提示词，不要留一个字面 `{{today}}`；②新提示词按 deepseek-v4-pro 设计，必须和 P0-2 的模型升级一起做，只贴提示词不换模型效果会打折。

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

> 上面提示词全文已按报告原文逐字核对（含 10 个 Few-shot 例子，JSON 格式无重复键）。贴之前再快速过一遍括号和引号即可。

### P0-2：路由代码改法（“匹配产品与路由”Python 节点，读新 JSON）

**现状（需执行时先在画布上核实）：** 当前路由代码读的是旧 1459 字符提示词的输出（本地文件里没有旧提示词的输出格式原文，也没有路由代码原文，执行第一步必须先把这两段抄下来）。新提示词输出的是上面第四节那种 JSON：`{"intent": "<44 个意图编号之一>", "confidence": 0.0-1.0, "slots": {...}, "needs_clarify": bool, "clarify_question": "..."}`。

**要改的三处：**

1. **解析新 JSON。** 路由代码开头先解析意图节点的输出 JSON，取 `intent` 字段（44 个 snake_case 编号之一）作为路由依据；同时取 `confidence`、`slots`、`needs_clarify` 备用。旧代码如果按旧格式（比如直接取意图字符串或别的键）解析，必須改成按新 JSON 的键取。
2. **新旧意图映射表（提案，执行时对照画布上的旧 CASE 定义核对后再定）。** 现有 14 个 CASE 按下面映射到新意图编号；映射不上的单独处理：

   | 旧 CASE | 新意图编号 | 备注 |
   |---|---|---|
   | CASE1 房态 | `availability_query` | 不变 |
   | CASE2 价格 | `price_query` | 不变 |
   | CASE3 问哪家 | `which_hotel` | 不变 |
   | CASE4 选套餐 | `choose_package` | 不变；另见任务一的 inclusions 规则（问包含走新 route="inclusions"，不走 CASE4） |
   | CASE5 问日期 | `ask_date` | 不变 |
   | CASE6 下单 | `booking_link` | 不变 |
   | CASE7 转人工 | `human_request` | 不变 |
   | CASE8 闲聊 | `chitchat` | 不变 |
   | CASE9 问是哪家 | `which_hotel` | 与 CASE3 同一意图；执行时核对画布：CASE9 若是“卡片发出后客人问这是哪家”，与 CASE3 的处理是否相同，相同则合并，不同则保留区分 |
   | CASE10 砍价 | `compare_price` | 不变 |
   | CASE11 不能留房 | （无直接对应） | 执行时核对画布上 CASE11 的实际处理；若只是“房态已满时回不能留房”，可并入 `availability_query` 的满房分支；若另有特殊话术，保留为独立 route，不要硬并 |
   | CASE12 再比较 | `compare_multi` | 跨酒店比较 |
   | CASE13 多套餐 | `choose_package` | 同一酒店内多套餐比较；执行时核对画布：若 CASE13 与 CASE12 的处理不同，按实际处理分，不要只看名字 |
   | CASE14 已购买 | `book_confirm` | 若 CASE14 实际是“查订单状态”，则对应 `order_query`；执行时核对画布再定 |
   | ELSE | 见下 | 见 P0-3 |
3. **新增 D 类 10 个路由值。** 在映射表里加：`checkin_time`、`checkout_time`、`breakfast_query`、`child_policy`、`pet_policy`、`parking_query`、`deposit_query`、`facility_query`、`shuttle_query`、`nearby_query`，各对应一个新分支（见 P0-3）。其余新意图（B/C/E/F/G 类）本次 P0 不建分支：`change_booking`、`cancel_booking`、`cancel_policy`、`refund_query`、`refund_request`、`add_guest`、`complaint`、`book_confirm`（若 CASE14 未映射）、`payment_query`、`need_invoice`、`group_buy`、`confirm_yes`、`confirm_no`、`switch_topic`、`ask_again`、`feedback`、`out_of_scope` 暂时都落到 ELSE（走现有固定政策查表→知识库或 AI 自由回答兜底），等 P1 再建分支。`unclear` → 反问澄清；`ai_free_answer` → AI 自由回答。**不要在 P0 里把 44 个意图全建成 44 个分支**（报告第九节明确提醒不要一次性上 44 个）。
4. **槽位落盘。** 新 JSON 的 slots 有 10 个字段（hotel、package、date、nights、adults、children、room_type、budget、order_id、rival_price）。路由代码在落盘会话变量时：非空的新槽位覆盖旧值，空值保留旧值（沿用现有“空值不覆盖旧值”规则）。至少要把 hotel→cur_venue、package→cur_pkg_no（需经 /search 匹配成产品号，不是直接存套餐名）、date→cur_date 接好；其余槽位（nights/adults/children/room_type/budget/order_id/rival_price）先存进对应的会话变量（没有就新建），供后续分支用。`needs_clarify=true` 时，路由仍走对应分支，但回答节点开头要先把 `clarify_question` 的内容问出来（或按第五节置信度规则：confidence 0.6–0.85 时在回复开头加一句确认）。

### P0-3：D 类 10 分支连政策查表的具体连法

**现有结构：** ELSE → “固定政策查表”节点 → 知识库检索（知识库“GoGo周边游客服Q&A”）→ 回答节点。D 类 10 个意图全部走知识库检索，不调 /search、不调 /query（报告第八节 P0 行原文：“加 D 类入住政策 10 个分支（知识库检索即可，工作量小）”）。

**连法（每个 D 分支都一样，只换意图名）：**

1. 在路由分流处为每个 D 意图拉一条分支（D1 checkin_time、D2 checkout_time、D3 breakfast_query、D4 child_policy、D5 pet_policy、D6 parking_query、D7 deposit_query、D8 facility_query、D9 shuttle_query、D10 nearby_query），共 10 条。
2. 每条分支都接到**同一个**“固定政策查表”节点（复用 ELSE 现在接的那个，不要新建 10 个查表节点）。如果 Dify 画布上一个节点只能接一条入边、不能 10 条分支都连到同一个节点，那就新建一个“知识库检索”节点（检索知识库“GoGo周边游客服Q&A”，检索方式与现有 ELSE 的一致），10 条分支都连到它；再把它的输出连到现有的回答节点。
3. 检索的查询词：用客人原问句；如果会话变量里有当前酒店（cur_venue），把酒店名拼在问句前面（例：“南沙花园 几点入住”），检索更准。执行时核对现有 ELSE 的检索节点是怎么传查询词的，照抄。
4. 回答节点：用知识库检索到的片段组织回答；答不上来（检索为空）时回一句兜底并转人工，不要编。D3 早餐、D4 儿童政策若涉及某个具体套餐（例“这个套餐含早餐吗”），优先走任务一的 inclusions 分支（/query 的 package 才是套餐级准确答案）；D3/D4 的知识库分支只答酒店级政策（例“早餐几点”“孩子身高线”）。两者分工不要混。

**知识库内容是否够用（已核实）：** D 类要的 10 类政策在知识库 50 篇问答里都有对应章节（设施设备、餐饮/自助餐、儿童政策、宠物政策、入住、交通、周边、温泉/泳池开放时间、预约取消规则），且 00:45 已同步最新版。唯一提醒：知识库设置页 Top K=2（之前记录为 8，待核对）——一次只捞 2 个片段，政策类问题可能捞不全；执行 P0-3 时顺手核对 Top K，若真是 2 且 D 类预览里出现“检索到了但答不全”，把 Top K 调回 8 再测（这是设置项改动，不动工作流逻辑）。

### P0 实施步骤（按顺序，一步一核对）

1. **备份（先做）：** 抄下当前“识别意图”节点的提示词全文（1459 字符版）、当前“匹配产品与路由”代码全文、当前已发布版本号。存在本地备用，出问题立刻回滚。
2. **贴新提示词：** 把 P0-1 全文（含修正后的最后一个例子）贴进“识别意图”LLM 节点的 System Prompt；确认 `{{today}}` 已按现有方式接好真实日期。**不要发布。**
3. **换模型：** 把“识别意图”LLM 节点的模型由 deepseek-v4-flash 改成 deepseek-v4-pro。报告说“改 2 个节点模型”——执行时在画布上核实第二个节点是哪个（可能是“提取关键词”或另一处 LLM 节点），只改报告指的那两个，不要把全工作流的模型都换了。**不要发布。**
4. **改路由代码：** 按 P0-2 改“匹配产品与路由”：解析新 JSON、贴映射表、加 D 类 10 个路由值、接好槽位落盘。改完用 py_compile 思路自查一遍逻辑（括号、缩进、返回值必须是 dict，不能返 None——#27 的 NoneType 报错就是前车之鉴）。**不要发布。**
5. **加 D 类 10 分支：** 按 P0-3 在画布上拉 10 条分支，连到共用的“固定政策查表”/知识库检索节点和回答节点。**不要发布。**
6. **模拟验证（发版前必须过，见下“验证清单”）。** 全部在预览里跑，不要用真客人测。
7. **发版：** 模拟全过后再发布为新版本。发布后在微信实测两问（一个 D 类、一个原来能答的），确认直连链路也通。
8. **回滚预案：** 模拟中若出现以下任一情况，立刻回滚，不要发布：①意图识别结果落在 reasoning 里或 body 为空；②原来能答的回归用例大面积分错；③D 类分支检索不到或答非所问且调 Top K 也修不好。回滚 = 把提示词贴回 1459 字符版 + 模型改回 flash + 路由代码贴回备份版，重新模拟确认恢复。

### P0 验证清单（预览问题，按顺序跑）

**回归组（原来能答的，不能搞坏）：**
1. “南沙花园酒店有吗”→ 应出产品卡（CASE4/choose_package）。
2. “12月10号有房吗”（接上一问）→ 应走房态，答有房/加收（availability_query）。
3. “怎么下单”→ 应给同一产品的下单链接（booking_link/CASE6）。
4. “别家才 699，能便宜点吗”→ 砍价话术（compare_price/CASE10）。
5. “西溪呢”（切酒店）→ 应切到西溪（switch_topic 或 which_hotel 重新匹配）。

**D 类组（新增的 10 个意图，每类至少一问）：**
1. “几点能入住”→ D1，应答入住时间（知识库）。
2. “几点退房”→ D2，应答退房时间。
3. “含早餐吗”→ D3，酒店级答早餐政策；若带具体套餐（“南沙 688 那个含早餐吗”）应优先走任务一的 inclusions 分支。
4. “孩子 1 米 2 以下免费吗”→ D4，应答儿童政策。
5. “能带狗吗”→ D5，应答宠物政策。
6. “停车收费吗”→ D6，应答停车政策。
7. “要押金吗”→ D7，应答押金。
8. “温泉几点开”→ D8，应答设施开放时间。
9. “有接送吗”→ D9，应答接送/班车。
10. “附近有什么玩的”→ D10，应答周边。

**核对点：** 每问看意图识别输出的 intent 是否等于预期编号、confidence 是否 ≥0.6、slots 里 hotel/date 是否正确继承；D 类回答是否来自知识库对应章节、有无串酒店；全程有无空回复（0 Token）、有无把 A 酒店内容报给 B 酒店。

### 待核实（执行时在画布上确认，本地文件里没有）

- 旧 1459 字符提示词的输出格式原文、旧路由代码原文（做 P0-2 映射表的前提）。
- 报告说的“改 2 个节点模型”里第二个节点是哪个。
- CASE9 与 CASE3、CASE13 与 CASE12、CASE14 的实际处理差别（决定映射表里那三行的最终落点）。
- CASE11“不能留房”的实际处理（决定并入 availability_query 还是保留独立 route）。
- “固定政策查表”节点能否接 10 条入边，还是必须新建一个共用检索节点。
- Top K 到底是 2 还是 8（设置页核对；D 类预览答不全时先查这个）。
