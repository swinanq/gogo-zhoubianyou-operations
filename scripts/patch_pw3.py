path = '/root/gogo/publish_wechat.py'
with open(path, encoding='utf-8') as f:
    lines = f.readlines()

start = None
end = None
for i, line in enumerate(lines):
    if line.startswith('def submit_newspic_draft('):
        start = i
    elif start is not None and line.startswith('def publish_draft('):
        end = i
        break

assert start is not None and end is not None, f"start={start} end={end}"
print(f"Replacing lines {start}..{end}")

new_func_lines = [
    'def submit_newspic_draft(account, title, image_b64=None, author="", digest="", images=None):\n',
    '    """提交贴图草稿：单图用 image_b64，多图用 images=[{filename, b64}]（1-20 张，按序）。\n',
    '    每张图上传为永久素材 -> 建 newspic 草稿。返回 {"draft_media_id": ...}。\n',
    '    发表仍走 publish_draft（freepublish 通用）。"""\n',
    '    accounts = load_accounts()\n',
    '    if account not in accounts:\n',
    '        raise ValueError("未知账号：%s，可用：%s" % (account, ", ".join(accounts.keys())))\n',
    '    acct = accounts[account]\n',
    '    if not acct.get("appid") or not acct.get("appsecret"):\n',
    '        raise ValueError("账号 %s 的 appid/appsecret 未配置" % account)\n',
    '    if not title or len(title) > 64:\n',
    '        raise ValueError("标题必填且不超过 64 字")\n',
    '    items = []\n',
    '    if images:\n',
    '        if len(images) > 20:\n',
    '            raise ValueError("贴图最多 20 张，当前 %d 张" % len(images))\n',
    '        for it in images:\n',
    '            fn = it.get("filename") or "newspic.jpg"\n',
    '            try:\n',
    '                data = base64.b64decode(it["b64"])\n',
    '            except Exception:\n',
    '                raise ValueError("贴图 %s base64 解析失败" % fn)\n',
    '            if len(data) > 2 * 1024 * 1024:\n',
    '                raise ValueError("贴图 %s 超过 2MB" % fn)\n',
    '            items.append((fn, data))\n',
    '    elif image_b64:\n',
    '        try:\n',
    '            data = base64.b64decode(image_b64)\n',
    '        except Exception:\n',
    '            raise ValueError("贴图 base64 解析失败")\n',
    '        if len(data) > 2 * 1024 * 1024:\n',
    '            raise ValueError("贴图超过 2MB")\n',
    '        items.append(("newspic.jpg", data))\n',
    '    else:\n',
    '        raise ValueError("须提供 image_b64 或 images")\n',
    '    token = get_token(acct["appid"], acct["appsecret"])\n',
    '    mids = []\n',
    '    first_url = ""\n',
    '    for idx, (fn, data) in enumerate(items):\n',
    '        uploaded = _upload_local_image_full(token, fn, data)\n',
    '        mids.append(uploaded["media_id"])\n',
    '        if idx == 0:\n',
    '            first_url = uploaded["url"]\n',
    '    draft_id = create_newspic_draft(token, title, first_url, author, digest, mids[0], mids[0], mids)\n',
    '    return {"draft_media_id": draft_id, "image_url": first_url, "image_count": len(mids)}\n',
    '\n',
    '\n',
]

lines[start:end] = new_func_lines
with open(path, 'w', encoding='utf-8') as f:
    f.writelines(lines)
print("publish_wechat.py patched for multi-image")
