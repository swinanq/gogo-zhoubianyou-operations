#!/usr/bin/env python3
"""微信公众号发布（服务器端，出口 IP 固定 111.230.136.47）。

流程：access_token -> 上传封面图为永久素材 -> 创建草稿 -> 发表。
凭证从 /root/gogo/wechat_accounts.json 读（root 只读 600，不进聊天、不进记忆）：
  {"qiyu": {"appid": "...", "appsecret": "..."}, "gogo": {"appid": "...", "appsecret": "..."}}
用法：wechat_publish.py <账号名> <标题> <正文HTML文件> <封面图路径> [作者] [摘要]
只做草稿+发表，不做群发；发表后返回 publish_id，可再查状态。
"""
import json
import os
import sys
import time
import urllib.request

API = "https://api.weixin.qq.com/cgi-bin"
ACCOUNTS_FILE = "/root/gogo/wechat_accounts.json"


def _get(url):
    with urllib.request.urlopen(url, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def _post_json(url, payload):
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def _post_multipart(url, file_path, field="media"):
    import mimetypes
    import uuid
    boundary = uuid.uuid4().hex
    filename = os.path.basename(file_path)
    ctype = mimetypes.guess_type(filename)[0] or "image/jpeg"
    body = b""
    body += ("--%s\r\n" % boundary).encode()
    body += ('Content-Disposition: form-data; name="%s"; filename="%s"\r\n' % (field, filename)).encode()
    body += ("Content-Type: %s\r\n\r\n" % ctype).encode()
    with open(file_path, "rb") as f:
        body += f.read()
    body += ("\r\n--%s--\r\n" % boundary).encode()
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "multipart/form-data; boundary=%s" % boundary})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode("utf-8"))


def get_access_token(appid, secret):
    res = _get("%s/token?grant_type=client_credential&appid=%s&secret=%s" % (API, appid, secret))
    if "access_token" not in res:
        raise RuntimeError("取 access_token 失败：%s" % res)
    return res["access_token"]


def upload_thumb(token, image_path):
    res = _post_multipart("%s/material/add_material?access_token=%s&type=image" % (API, token), image_path)
    if "media_id" not in res:
        raise RuntimeError("上传封面失败：%s" % res)
    return res["media_id"]


def create_draft(token, title, content_html, thumb_media_id, author="", digest=""):
    payload = {"articles": [{
        "title": title,
        "author": author,
        "digest": digest,
        "content": content_html,
        "content_source_url": "",
        "thumb_media_id": thumb_media_id,
        "need_open_comment": 0,
        "only_fans_can_comment": 0,
    }]}
    res = _post_json("%s/draft/add?access_token=%s" % (API, token), payload)
    if "media_id" not in res:
        raise RuntimeError("创建草稿失败：%s" % res)
    return res["media_id"]


def freepublish(token, draft_media_id):
    res = _post_json("%s/freepublish/submit?access_token=%s" % (API, token), {"media_id": draft_media_id})
    if "publish_id" not in res:
        raise RuntimeError("发表失败：%s" % res)
    return res["publish_id"]


def publish_status(token, publish_id):
    return _post_json("%s/freepublish/get?access_token=%s" % (API, token), {"publish_id": publish_id})


def load_accounts():
    with open(ACCOUNTS_FILE, encoding="utf-8") as f:
        return json.load(f)


def main():
    if len(sys.argv) < 5:
        print("用法：wechat_publish.py <账号名 qiyu|gogo> <标题> <正文HTML文件> <封面图路径> [作者] [摘要]")
        sys.exit(2)
    name, title, html_file, image_path = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
    author = sys.argv[5] if len(sys.argv) > 5 else ""
    digest = sys.argv[6] if len(sys.argv) > 6 else ""
    accounts = load_accounts()
    if name not in accounts:
        print("账号 %s 不在 %s 里，可用：%s" % (name, ACCOUNTS_FILE, ", ".join(accounts.keys())))
        sys.exit(2)
    acct = accounts[name]
    if not acct.get("appid") or not acct.get("appsecret"):
        print("账号 %s 的 appid/appsecret 未填" % name)
        sys.exit(2)
    with open(html_file, encoding="utf-8") as f:
        content_html = f.read()
    t0 = time.time()
    print("正在取 access_token ...", flush=True)
    token = REDACTED"appid"], acct["appsecret"])
    print("token OK，正在上传封面 ...", flush=True)
    thumb_id = upload_thumb(token, image_path)
    print("封面 OK media_id=%s，正在创建草稿 ..." % thumb_id, flush=True)
    draft_id = create_draft(token, title, content_html, thumb_id, author, digest)
    print("草稿 OK media_id=%s，正在发表 ..." % draft_id, flush=True)
    publish_id = freepublish(token, draft_id)
    print("发表已提交 publish_id=%s，用时 %.1f 秒" % (publish_id, time.time() - t0))
    for _ in range(10):
        time.sleep(5)
        st = publish_status(token, publish_id)
        status = st.get("publish_status")
        print("发表状态：%s" % st, flush=True)
        if status == 0:
            print("发表成功！article_id=%s" % st.get("article_id"))
            break
        if status == 2:
            print("发表失败：%s" % st)
            break
    print(json.dumps({"ok": True, "account": name, "publish_id": publish_id}, ensure_ascii=False))


if __name__ == "__main__":
    main()
