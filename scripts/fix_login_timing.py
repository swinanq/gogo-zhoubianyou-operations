path = "/root/gogo/douyin_login.py"
src = open(path, encoding="utf-8").read()
# 超时 10 分钟 -> 20 分钟；二维码刷新 100 秒 -> 60 秒
src = src.replace("deadline = time.time() + 600", "deadline = time.time() + 1200", 1)
src = src.replace("if time.time() - last_qr_refresh > 100:", "if time.time() - last_qr_refresh > 60:", 1)
src = src.replace('set_status("timeout", reason="10 分钟内未扫码登录")', 'set_status("timeout", reason="20 分钟内未扫码登录")', 1)
open(path, "w", encoding="utf-8").write(src)
print("timing fixed OK")
