path = "/root/gogo/douyin_login.py"
src = open(path, encoding="utf-8").read()
old = '''def has_block(page):
    try:
        txt = page.inner_text("body")[:2000]
    except Exception:
        return ""
    for kw in ["验证码", "验证", "账号异常", "风险", "已被限制", "操作频繁"]:
        if kw in txt:
            return kw
    return ""'''
new = '''def has_block(page):
    # 注意：登录页本身就有“验证码登录”选项卡，不能把“验证码”当拦截信号。
    # 只认真正的验证/限制提示。
    try:
        txt = page.inner_text("body")[:2000]
    except Exception:
        return ""
    for kw in ["请完成验证", "拖动滑块", "安全验证", "验证失败", "账号异常", "已被限制", "操作频繁", "账号已被封禁", "禁止登录"]:
        if kw in txt:
            return kw
    return ""'''
assert old in src, "anchor missing"
src = src.replace(old, new, 1)
open(path, "w", encoding="utf-8").write(src)
print("fixed has_block OK")
