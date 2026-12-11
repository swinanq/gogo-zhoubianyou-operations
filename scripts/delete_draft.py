#!/usr/bin/env python3
"""删除指定草稿（测试清理用）。"""
import json
import sys
import urllib.request

sys.path.insert(0, "/root/gogo")
from wechat_publish import get_access_token, load_accounts

API = "https://api.weixin.qq.com/cgi-bin"
name = sys.argv[1]
draft_id = sys.argv[2]
acct = load_accounts()[name]
token = REDACTED"appid"], acct["appsecret"])
data = json.dumps({"media_id": draft_id}).encode()
req = urllib.request.Request(
    "%s/draft/delete?access_token=%s" % (API, token),
    data=data, headers={"Content-Type": "application/json"},
)
with urllib.request.urlopen(req, timeout=30) as r:
    print(json.loads(r.read().decode()))
