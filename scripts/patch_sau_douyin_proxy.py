import sys

path = "/root/gogo/sau/uploader/douyin_uploader/main.py"
with open(path, "r", encoding="utf-8") as f:
    src = f.read()

old = '''            launch_kwargs = {"headless": headless}
            if LOCAL_CHROME_PATH:
                launch_kwargs["executable_path"] = LOCAL_CHROME_PATH
            else:
                launch_kwargs["channel"] = "chromium"
            browser = await playwright.chromium.launch(**launch_kwargs)'''

new = '''            launch_kwargs = {"headless": headless}
            if LOCAL_CHROME_PATH:
                launch_kwargs["executable_path"] = LOCAL_CHROME_PATH
            else:
                launch_kwargs["channel"] = "chromium"
            _proxy = os.environ.get("DOUYIN_PROXY")
            if _proxy:
                launch_kwargs["proxy"] = {"server": _proxy}
            browser = await playwright.chromium.launch(**launch_kwargs)'''

if old not in src:
    print("OLD_NOT_FOUND")
    sys.exit(1)

src = src.replace(old, new, 1)
with open(path, "w", encoding="utf-8") as f:
    f.write(src)
print("PATCHED_PROXY")
