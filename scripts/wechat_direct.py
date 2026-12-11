#!/usr/bin/env python3
"""GoGo周边游 微信公众号消息直连服务（替代 Dify 微信插件 Wechat Subscription Account）。

背景：Dify 微信插件投递不可靠——Dify 工作流算出的答案经常送不到客人微信里
（28 轮里 7 条消息记录为空；12.3 房态、加收两轮答案已产出但没送到），且插件
只会发文字、发不了图文卡、也不把客人 OpenID 传给 Dify。改学自我游的做法：
服务器直接接微信，Dify 只管算答案，收发全由服务器说了算。

架构：
  微信公众号后台服务器地址 -> https://111.230.136.47/wechat
  443 网关（gogo-production-https-proxy）-> /wechat 例外转发 -> 本服务 127.0.0.1:8081
  本服务收到客人消息 -> 调 Dify Chat API 拿回复 -> 调微信客服消息接口发回客人

  注意：443 网关现在只放行 JSON + Bearer 鉴权的接口，而微信的协议是
  GET 验证（无鉴权头、回纯文本 echostr）和 POST 推 XML（text/xml、无鉴权头），
  两者不兼容。所以网关要为 /wechat 加一条例外分支（不鉴权、不校验 JSON、
  原样转发），见部署文档 GoGo微信直连方案.md。不要直接把本服务暴露到公网端口。

实现：只用 Python 标准库（http.server + urllib + hashlib + xml），不装新依赖，
系统 python3 或 /root/gogo/venv/bin/python 都能跑。
监听：127.0.0.1:8081（只回环，公网靠 443 网关转发）。

凭证来源（值绝不写进代码、日志、汇报）：
  - 微信验证 Token：公众号后台配的那个。先找服务器现有配置：/root/gogo/ 里
    没有存这个 Token 的地方（publish_token 是内部发布接口的令牌，不是它）。
    所以从配置文件 /root/gogo/wechat_direct_config.json 读
    （wechat_token 字段），或环境变量 WECHAT_DIRECT_TOKEN（优先）。
    用户须在公众号后台确认 Token 并填入，见部署文档。
  - Dify API Key：从同一配置文件 dify_api_key 字段读，或环境变量 DIFY_API_KEY。
    现在没有现成的 Key，不要自行去 Dify 后台创建（需用户授权）；用户提供后填入。
  - GoGo 号 AppID / AppSecret：从服务器现有 /root/gogo/wechat_accounts.json 读
    （600 权限），不复制、不打印。

时序（微信 5 秒铁律）：
  微信 POST 推消息后 5 秒内必须有 HTTP 响应，否则微信会重试（最多 3 次），
  客人还可能收到重复处理。Dify 工作流一轮要 8~60 秒，不可能在 5 秒内算完，
  所以本服务收到 POST 后立即回 "success"（200，纯文本），把“调 Dify + 发客服
  消息”放后台线程做；真正的回复靠微信客服消息接口补发（客人 48 小时内有过
  互动即可发）。不要在 POST 响应里直接回 XML 文本消息——等不起。

产品卡约定（Dify 回复里带卡就发图文卡，否则发文字）：
  Dify 的 answer 里如果包含一行以“【产品卡】”开头的标记，后面紧跟一个 JSON 对象，
  就按图文 news 消息发卡，再把 answer 里去掉标记行之后剩下的文字另发一条文本
  （卡先发、文字后发，卡在最前面）。JSON 字段：title（标题）、description（摘要）、
  picurl（封面图 URL）、url（点开链接）。
  例：【产品卡】{"title": "广州南沙花园酒店 园景客房 ¥688起", "description": "含2大1小自助早餐…", "picurl": "https://…", "url": "https://qylt.ziwoyou.net/…"}
  JSON 解析失败时降级为全文发文字，并记一条警告日志。
  注意：现在 Dify 工作流还不会输出这个标记（工作流改动由 Dify 侧另做），
  在标记加上之前，本服务只发文字；卡的数据源（封面图取自产品详情 data.signImg）
  见部署文档。

多轮会话：Dify chatflow 靠 conversation_id 续会话（cur_venue、cur_booking_link 等
会话变量跨轮保留，CASE6“怎么下单”依赖它）。本服务按 OpenID 记 conversation_id，
存在 /root/gogo/wechat_direct_conversations.json（重启不丢）；客人换号或该文件
删掉就从新会话开始。

日志：/root/gogo/wechat_direct.log。OpenID 只记前 6 位 + "***"，不记全。
记：收到消息（时间、OpenID 脱敏、MsgType、Content 前 80 字）、调 Dify 耗时与
结果、发微信客服消息的结果（errcode）、错误。

运行：见部署文档（systemd 服务 gogo-wechat-direct，默认不自动启动，切换时再起）。
测试：/root/gogo/test_wechat_direct.sh（不启动正式服务，用临时端口和临时配置）。
"""

import hashlib
import json
import logging
import os
import threading
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

# ---------------------------------------------------------------- 配置
CONFIG_PATH = os.environ.get(
    "WECHAT_DIRECT_CONFIG", "/root/gogo/wechat_direct_config.json")
LOG_PATH = os.environ.get("WECHAT_DIRECT_LOG", "/root/gogo/wechat_direct.log")
CONV_PATH = os.environ.get(
    "WECHAT_DIRECT_CONV", "/root/gogo/wechat_direct_conversations.json")
ACCOUNTS_FILE = "/root/gogo/wechat_accounts.json"
LISTEN_HOST = "127.0.0.1"
LISTEN_PORT = int(os.environ.get("WECHAT_DIRECT_PORT", "8081"))
ACCOUNT_NAME = "gogo"  # GoGo周边游

DIFY_API_URL = "https://api.dify.ai/v1/chat-messages"
WECHAT_API = "https://api.weixin.qq.com/cgi-bin"
DIFY_TIMEOUT = 120          # Dify 一轮可达 60 秒，留 120 秒
WECHAT_TIMEOUT = 30
# 微信 access_token 有效期 7200 秒，缓存 7000 秒，到期或报 40001/42001 时重取
TOKEN_CACHE_SECONDS = 7000
# 客服消息里单条文本建议别太长；超长按 1500 字截断分条发
TEXT_CHUNK_CHARS = 1500
CARD_MARKER = "【产品卡】"

_config = {}
_token_cache = {"token": "", "expires_at": 0.0}
_token_lock = REDACTED
_conv_lock = threading.Lock()

LOG = None  # 在 main() 里初始化（测试脚本可能改 LOG_PATH）


def _load_config():
    """读配置：环境变量优先，其次配置文件。缺失的键留空字符串，调用方判空报错。"""
    cfg = {
        "wechat_token": os.environ.get("WECHAT_DIRECT_TOKEN", ""),
        "dify_api_key": os.environ.get("DIFY_API_KEY", ""),
        "dify_app_id": "41483dba-1bc1-4c95-b2ce-79ea906f904d",
        "account": ACCOUNT_NAME,
        "dify_api_url": DIFY_API_URL,
    }
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            file_cfg = json.load(f)
        for k in ("wechat_token", "dify_api_key", "dify_app_id", "account", "dify_api_url"):
            if not cfg.get(k) and file_cfg.get(k):
                cfg[k] = file_cfg[k]
    except (OSError, ValueError):
        pass
    return cfg


def _mask_openid(openid):
    if not openid:
        return "?"
    return openid[:6] + "***" if len(openid) > 6 else "***"


def _log_setup():
    logger = logging.getLogger("wechat_direct")
    logger.setLevel(logging.INFO)
    handler = logging.FileHandler(LOG_PATH, encoding="utf-8")
    handler.setFormatter(logging.Formatter(
        "%(asctime)s %(levelname)s %(message)s", "%Y-%m-%d %H:%M:%S"))
    logger.addHandler(handler)
    return logger


# ---------------------------------------------------------------- 微信 access_token
def _load_accounts():
    with open(ACCOUNTS_FILE, encoding="utf-8") as f:
        return json.load(f)


def _http_get_json(url, timeout=WECHAT_TIMEOUT):
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _http_post_json(url, payload, timeout=WECHAT_TIMEOUT):
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def get_access_token(force_refresh=False):
    """取 GoGo 号 access_token（内存缓存 7000 秒）。失败抛 RuntimeError，只带 errcode。"""
    with _token_lock:
        now = time.time()
        if not force_refresh and _token_cache["token"] and now < _token_cache["expires_at"]:
            return _token_cache["token"]
    accounts = _load_accounts()
    acct = accounts[_config.get("account", ACCOUNT_NAME)]
    res = _http_get_json(
        "%s/token?grant_type=client_credential&appid=%s&secret=%s"
        % (WECHAT_API, acct["appid"], acct["appsecret"]))
    if "access_token" not in res:
        raise RuntimeError("取 access_token 失败 errcode=%s" % res.get("errcode"))
    with _token_lock:
        _token_cache["token"] = res["access_token"]
        _token_cache["expires_at"] = time.time() + TOKEN_CACHE_SECONDS
    return res["access_token"]


def _send_custom_message(openid, payload):
    """调微信客服消息接口。返回 (ok, errcode)。40001/42001 时重取 token 再试一次。"""
    for attempt in (0, 1):
        try:
            token = REDACTED == 1))
        except Exception as e:
            LOG.error("openid=%s 取 access_token 失败: %s", _mask_openid(openid), e)
            return False, -1
        try:
            res = _http_post_json(
                "%s/message/custom/send?access_token=%s" % (WECHAT_API, token),
                payload)
        except Exception as e:
            LOG.error("openid=%s 发客服消息请求失败: %s", _mask_openid(openid), e)
            return False, -1
        errcode = res.get("errcode", -1)
        if errcode == 0:
            return True, 0
        if errcode in (40001, 42001) and attempt == 0:
            LOG.warning("openid=%s access_token 失效(errcode=%s)，重取后重试",
                        _mask_openid(openid), errcode)
            continue
        LOG.error("openid=%s 发客服消息失败 errcode=%s errmsg=%s",
                  _mask_openid(openid), errcode, res.get("errmsg"))
        return False, errcode
    return False, -1


def _send_text(openid, text):
    """发文本客服消息。超长按 TEXT_CHUNK_CHARS 分条发。"""
    text = (text or "").strip()
    if not text:
        return True, 0
    chunks = [text[i:i + TEXT_CHUNK_CHARS]
              for i in range(0, len(text), TEXT_CHUNK_CHARS)] or [""]
    for chunk in chunks:
        ok, code = _send_custom_message(openid, {
            "touser": openid, "msgtype": "text", "text": {"content": chunk}})
        if not ok:
            return False, code
    return True, 0


def _send_news(openid, card):
    """发图文 news 客服消息。card: {title, description, picurl, url}。"""
    ok, code = _send_custom_message(openid, {
        "touser": openid,
        "msgtype": "news",
        "news": {"articles": [{
            "title": card.get("title", "")[:64],
            "description": card.get("description", "")[:120],
            "url": card.get("url", ""),
            "picurl": card.get("picurl", ""),
        }]},
    })
    return ok, code


# ---------------------------------------------------------------- Dify
def _load_conversations():
    try:
        with open(CONV_PATH, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save_conversations(mapping):
    tmp = CONV_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(mapping, f, ensure_ascii=False)
    os.replace(tmp, CONV_PATH)


def call_dify(openid, query):
    """调 Dify Chat API（blocking）。返回 (answer, conversation_id)。

    没配 Dify API Key 时抛 RuntimeError（明确报错，不伪造成功）。
    """
    api_key = REDACTED"dify_api_key", "")
    if not api_key:
        raise RuntimeError("Dify API Key 未配置：请把 Key 填到 %s 的 dify_api_key，"
                           "或设环境变量 DIFY_API_KEY（需用户在 Dify 后台创建）" % CONFIG_PATH)
    conv = _load_conversations()
    conv_id = conv.get(openid, "")
    payload = {
        "inputs": {},
        "query": query,
        "response_mode": "blocking",
        "conversation_id": conv_id,
        "user": openid,
        "auto_generate_name": False,
    }
    req = urllib.request.Request(
        _config.get("dify_api_url", DIFY_API_URL),
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": "Bearer " + api_key,
                 "Content-Type": "application/json"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=DIFY_TIMEOUT) as r:
            res = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:300]
        raise RuntimeError("Dify HTTP %s: %s" % (e.code, body))
    dt = time.time() - t0
    answer = (res.get("answer") or "").strip()
    new_conv_id = res.get("conversation_id") or conv_id
    if new_conv_id and new_conv_id != conv_id:
        with _conv_lock:
            m = _load_conversations()
            m[openid] = new_conv_id
            _save_conversations(m)
    LOG.info("openid=%s Dify 耗时 %.1fs 回答 %d 字", _mask_openid(openid), dt, len(answer))
    return answer, new_conv_id


def _split_card(answer):
    """从 Dify 回答里拆出产品卡标记。返回 (card_dict_or_None, 去掉标记行的正文)。"""
    lines = answer.splitlines()
    card = None
    kept = []
    for i, line in enumerate(lines):
        s = line.strip()
        if s.startswith(CARD_MARKER):
            raw = s[len(CARD_MARKER):].strip()
            if not raw and i + 1 < len(lines):
                raw = lines[i + 1].strip()
                lines[i + 1] = ""
            try:
                obj = json.loads(raw)
                if isinstance(obj, dict) and obj.get("title") and obj.get("url"):
                    card = obj
                else:
                    LOG.warning("产品卡标记 JSON 缺 title/url，已忽略：%s", raw[:120])
            except ValueError:
                LOG.warning("产品卡标记 JSON 解析失败，已按纯文本处理：%s", raw[:120])
            continue
        kept.append(line)
    return card, "\n".join(kept).strip()


def _handle_text_message(openid, content):
    """后台线程：调 Dify 拿回复，再用客服消息发回（卡先发、文字后发）。"""
    masked = _mask_openid(openid)
    try:
        answer, _cid = call_dify(openid, content)
    except Exception as e:
        LOG.error("openid=%s 调 Dify 失败: %s", masked, e)
        _send_text(openid, "抱歉，刚才没查到，麻烦再说一遍，我再帮你查～")
        return
    if not answer:
        LOG.warning("openid=%s Dify 回答为空", masked)
        _send_text(openid, "抱歉，刚才没查到，麻烦再说一遍，我再帮你查～")
        return
    card, text = _split_card(answer)
    if card:
        ok, code = _send_news(openid, card)
        LOG.info("openid=%s 发产品卡 %s errcode=%s", masked,
                 "成功" if ok else "失败", code)
        if text:
            ok2, code2 = _send_text(openid, text)
            LOG.info("openid=%s 发卡后文字 %s errcode=%s", masked,
                     "成功" if ok2 else "失败", code2)
    else:
        ok, code = _send_text(openid, text)
        LOG.info("openid=%s 发文字回复 %s errcode=%s", masked,
                 "成功" if ok else "失败", code)


# ---------------------------------------------------------------- 微信消息解析
def _parse_wechat_xml(body):
    """解析微信推来的 XML。返回 dict（ToUserName/FromUserName/MsgType/Content 等）。"""
    root = ET.fromstring(body)
    out = {}
    for child in root:
        out[child.tag] = (child.text or "")
    return out


def _verify_signature(token, signature, timestamp, nonce):
    """微信服务器验证：sha1(字典序拼接 token/timestamp/nonce)。"""
    raw = "".join(sorted([token, timestamp, nonce]))
    return hashlib.sha1(raw.encode("utf-8")).hexdigest() == signature


# ---------------------------------------------------------------- HTTP 服务
class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass  # 日志走 wechat_direct.log，不走 stderr

    def _reply(self, code, body, ctype="text/plain; charset=utf-8"):
        data = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/health":
            cfg = _config
            self._reply(200, json.dumps({
                "status": "ok",
                "wechat_token_configured": bool(cfg.get("wechat_token")),
                "dify_key_configured": bool(cfg.get("dify_api_key")),
                "account": cfg.get("account", ACCOUNT_NAME),
            }, ensure_ascii=False), "application/json; charset=utf-8")
            return
        if parsed.path != "/wechat":
            self._reply(404, "not_found")
            return
        # 微信服务器验证：signature/timestamp/nonce/echostr
        qs = parse_qs(parsed.query)
        signature = qs.get("signature", [""])[0]
        timestamp = qs.get("timestamp", [""])[0]
        nonce = qs.get("nonce", [""])[0]
        echostr = qs.get("echostr", [""])[0]
        token = REDACTED"wechat_token", "")
        if not token:
            LOG.error("GET /wechat 验证失败：wechat_token 未配置")
            self._reply(403, "token_not_configured")
            return
        if signature and timestamp and nonce and echostr and \
                _verify_signature(token, signature, timestamp, nonce):
            # 必须原样回 echostr（纯文本，不能包 JSON、不能多空格）
            self._reply(200, echostr)
            LOG.info("GET /wechat 验证通过")
        else:
            LOG.warning("GET /wechat 签名校验失败")
            self._reply(403, "forbidden")

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path != "/wechat":
            self._reply(404, "not_found")
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length <= 0 or length > 1024 * 1024:
            self._reply(400, "bad_length")
            return
        try:
            body = self.rfile.read(length)
        except Exception:
            self._reply(400, "bad_body")
            return
        try:
            msg = _parse_wechat_xml(body)
        except Exception as e:
            LOG.error("POST /wechat XML 解析失败: %s", e)
            self._reply(400, "bad_xml")
            return
        openid = msg.get("FromUserName", "")
        msgtype = msg.get("MsgType", "")
        masked = _mask_openid(openid)
        if msgtype == "text":
            content = msg.get("Content", "")
            LOG.info("openid=%s 收到文字消息 %d 字：%s", masked, len(content),
                     content[:80].replace("\n", " "))
            # 5 秒内先回 success，调 Dify + 发客服消息放后台线程
            t = threading.Thread(target=_handle_text_message,
                                 args=(openid, content), daemon=True)
            t.start()
            self._reply(200, "success")
        elif msgtype == "event" and msg.get("Event") == "subscribe":
            LOG.info("openid=%s 新关注", masked)
            t = threading.Thread(
                target=_send_text,
                args=(openid, "你好呀～我是 GoGo周边游客服，想找哪个酒店的套餐、直接发酒店名给我，我帮你查房态和价格～"),
                daemon=True)
            t.start()
            self._reply(200, "success")
        else:
            LOG.info("openid=%s 收到 %s 消息（暂不处理，只回 success）",
                     masked, msgtype or "?")
            self._reply(200, "success")


def main():
    global _config, LOG, CONFIG_PATH
    import argparse
    ap = argparse.ArgumentParser(description="GoGo 微信公众号消息直连服务")
    ap.add_argument("--config", default=CONFIG_PATH)
    ap.add_argument("--port", type=int, default=LISTEN_PORT)
    ap.add_argument("--host", default=LISTEN_HOST)
    args = ap.parse_args()
    CONFIG_PATH = args.config
    _config = _load_config()
    LOG = _log_setup()
    LOG.info("启动 wechat_direct：%s:%d account=%s token_configured=%s dify_key_configured=%s",
             args.host, args.port, _config.get("account"),
             bool(_config.get("wechat_token")), bool(_config.get("dify_api_key")))
    if not _config.get("wechat_token"):
        LOG.warning("wechat_token 未配置：GET /wechat 验证会 403，"
                    "请把公众号后台的 Token 填到 %s（wechat_token）", CONFIG_PATH)
    if not _config.get("dify_api_key"):
        LOG.warning("dify_api_key 未配置：收到消息后调 Dify 会明确报错，"
                    "请用户在 Dify 后台创建 API Key 后填到 %s", CONFIG_PATH)
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
