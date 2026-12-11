import re

p = '/root/gogo/sau/uploader/douyin_uploader/main.py'
s = open(p, encoding='utf-8').read()

# 1) 登录函数 (line 279)：用模块级 LOCAL_CHROME_PATH
old1 = '            browser = await playwright.chromium.launch(headless=headless, channel="chromium")'
new1 = '''            launch_kwargs = {"headless": headless}
            if LOCAL_CHROME_PATH:
                launch_kwargs["executable_path"] = LOCAL_CHROME_PATH
            else:
                launch_kwargs["channel"] = "chromium"
            browser = await playwright.chromium.launch(**launch_kwargs)'''
assert s.count(old1) == 1, 'login launch count=%d' % s.count(old1)
s = s.replace(old1, new1, 1)

# 2) 图文/视频上传 (lines 976, 1235)：同一行出现两次，用 self.local_executable_path
old2 = '        browser = await playwright.chromium.launch(headless=self.headless, channel="chromium", args=["--no-sandbox", "--disable-blink-features=AutomationControlled"])'
new2 = '''        launch_kwargs = {"headless": self.headless, "args": ["--no-sandbox", "--disable-blink-features=AutomationControlled"]}
        if self.local_executable_path:
            launch_kwargs["executable_path"] = self.local_executable_path
        else:
            launch_kwargs["channel"] = "chromium"
        browser = await playwright.chromium.launch(**launch_kwargs)'''
assert s.count(old2) == 2, 'upload launch count=%d' % s.count(old2)
s = s.replace(old2, new2)

open(p, 'w', encoding='utf-8').write(s)
print('patched OK')
