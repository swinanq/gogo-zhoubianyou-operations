path = '/root/gogo/query_service.py'
with open(path, encoding='utf-8') as f:
    content = f.read()

# Patch 1: job runner - pass images through
old_runner = '''        elif kind == "newspic":
            result = submit_newspic_draft(
                payload["account"],
                payload["title"],
                payload["image_b64"],
                payload.get("author", ""),
                payload.get("digest", ""),
            )'''
new_runner = '''        elif kind == "newspic":
            result = submit_newspic_draft(
                payload["account"],
                payload["title"],
                payload.get("image_b64"),
                payload.get("author", ""),
                payload.get("digest", ""),
                payload.get("images"),
            )'''
assert old_runner in content, "job runner not found"
content = content.replace(old_runner, new_runner)

# Patch 2: endpoint validation - accept image_b64 OR images
old_valid = '''            for field in ("title", "image_b64"):
                if not payload.get(field):
                    _send(self, 400, {"ok": False, "error": "缺少必填字段：%s" % field})
                    return'''
new_valid = '''            if not payload.get("title"):
                _send(self, 400, {"ok": False, "error": "缺少必填字段：title"})
                return
            if not payload.get("image_b64") and not payload.get("images"):
                _send(self, 400, {"ok": False, "error": "缺少必填字段：image_b64 或 images"})
                return'''
assert old_valid in content, "endpoint validation not found"
content = content.replace(old_valid, new_valid)

with open(path, 'w', encoding='utf-8') as f:
    f.write(content)
print("query_service.py patched for multi-image newspic")
