path = "/root/gogo/publish_wechat.py"
src = open(path, encoding="utf-8").read()
old = '''def _post_multipart(url, file_path, field="media"):
    import mimetypes
    import uuid'''
new = '''def _post_multipart(url, file_path, field="media"):
    import mimetypes
    import os
    import uuid'''
assert old in src, "anchor missing"
src = src.replace(old, new, 1)
open(path, "w", encoding="utf-8").write(src)
print("patched _post_multipart import os OK")
