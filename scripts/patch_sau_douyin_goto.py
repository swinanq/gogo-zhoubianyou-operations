import sys

path = "/root/gogo/sau/uploader/douyin_uploader/main.py"
with open(path, "r", encoding="utf-8") as f:
    src = f.read()

old = '''            page = await context.new_page()
            await page.goto("https://creator.douyin.com/")'''

new = '''            page = await context.new_page()
            await page.goto("https://creator.douyin.com/", wait_until="domcontentloaded", timeout=90000)'''

if old not in src:
    print("OLD_NOT_FOUND")
    sys.exit(1)

src = src.replace(old, new, 1)
with open(path, "w", encoding="utf-8") as f:
    f.write(src)
print("PATCHED_GOTO_TIMEOUT")
