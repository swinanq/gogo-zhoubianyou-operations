#!/usr/bin/env python3
"""给 query_service.py 加 POST /publish/upload（GrokBot 成品上传接口），
给 proxy.py 的 POST 白名单加 /publish/upload。
用法：python3 patch_upload_endpoint.py
输入：./query_service_server.py、./proxy_server.py（从服务器 scp 下来的原文件）
输出：./query_service_new.py、./proxy_new.py（校验通过后再部署）
"""
import re
import sys

QS_SRC = "./query_service_server.py"
QS_DST = "./query_service_new.py"
PX_SRC = "./proxy_server.py"
PX_DST = "./proxy_new.py"


UPLOAD_HANDLER_LINES = [
    '        if u.path == "/publish/upload" and self.command == "POST":',
    '            if not _check_publish_token(self):',
    '                _send(self, 403, {"ok": False, "error": "token 无效或未配置"})',
    '                return',
    '            try:',
    '                length = int(self.headers.get("Content-Length") or 0)',
    '                raw = self.rfile.read(length) if length > 0 else b"{}"',
    '                payload = _json.loads(raw.decode("utf-8"))',
    '            except Exception as e:',
    '                _send(self, 400, {"ok": False, "error": "JSON 解析失败：%s" % e})',
    '                return',
    '            job = (payload.get("job") or "").strip()',
    '            if not job or "/" in job or "\\\\" in job or ".." in job:',
    '                _send(self, 400, {"ok": False, "error": "job 不能为空，且不能含 / \\\\ ..（格式如 20261127_1800_南沙花园_双早双晚）"})',
    '                return',
    '            files = payload.get("files") or []',
    '            if not isinstance(files, list) or not files or len(files) > 20:',
    '                _send(self, 400, {"ok": False, "error": "files 必须是非空数组，最多 20 个"})',
    '                return',
    '            _ALLOWED_EXT = {".jpg", ".jpeg", ".png", ".txt", ".md"}',
    '            _MAX_ONE = 5 * 1024 * 1024',
    '            _MAX_TOTAL = 20 * 1024 * 1024',
    '            total = 0',
    '            decoded = []',
    '            for item in files:',
    '                if not isinstance(item, dict) or not item.get("filename") or not item.get("b64"):',
    '                    _send(self, 400, {"ok": False, "error": "files 每一项都要有 filename 和 b64"})',
    '                    return',
    '                fn = item["filename"].strip()',
    '                if "/" in fn or "\\\\" in fn or ".." in fn:',
    '                    _send(self, 400, {"ok": False, "error": "文件名不能含路径：%s" % fn})',
    '                    return',
    '                ext = os.path.splitext(fn)[1].lower()',
    '                if ext not in _ALLOWED_EXT:',
    '                    _send(self, 400, {"ok": False, "error": "不支持的文件类型：%s（只允许 jpg/jpeg/png/txt/md）" % fn})',
    '                    return',
    '                try:',
    '                    data = base64.b64decode(item["b64"], validate=True)',
    '                except Exception:',
    '                    _send(self, 400, {"ok": False, "error": "base64 解码失败：%s" % fn})',
    '                    return',
    '                if len(data) > _MAX_ONE:',
    '                    _send(self, 400, {"ok": False, "error": "单个文件超过 5MB：%s" % fn})',
    '                    return',
    '                total += len(data)',
    '                decoded.append((fn, data))',
    '            if total > _MAX_TOTAL:',
    '                _send(self, 400, {"ok": False, "error": "文件总大小超过 20MB"})',
    '                return',
    '            dest = os.path.join("/root/gogo/publish_queue/incoming", job)',
    '            if os.path.exists(dest):',
    '                _send(self, 409, {"ok": False, "error": "该任务已存在：%s（换个 job 名再传）" % job})',
    '                return',
    '            try:',
    '                os.makedirs(dest)',
    '                saved = []',
    '                for fn, data in decoded:',
    '                    with open(os.path.join(dest, fn), "wb") as f:',
    '                        f.write(data)',
    '                    saved.append({"filename": fn, "bytes": len(data)})',
    '            except Exception as e:',
    '                _send(self, 500, {"ok": False, "error": "写入失败：%s" % e})',
    '                return',
    '            print("[%s] 上传成品 %s，共 %d 个文件，%d 字节" % (_now(), job, len(saved), total), flush=True)',
    '            _send(self, 200, {"ok": True, "job": job, "dir": "publish_queue/incoming/" + job, "files": saved})',
    '            return',
]


def patch_query_service():
    with open(QS_SRC, encoding="utf-8") as f:
        src = f.read()
    if "/publish/upload" in src:
        print("query_service 已含 /publish/upload，跳过")
        return
    # 1. 补 import base64 / os（加在 import json 后面）
    anchor_import = "import json\n"
    assert src.count(anchor_import) == 1, "import json 锚点不唯一"
    src = src.replace(anchor_import, anchor_import + "import base64\nimport os\n", 1)
    # 2. "/" 使用说明里加一行
    anchor_usage = '                "publish_wechat_confirm": "POST /publish/wechat/confirm",\n'
    assert src.count(anchor_usage) == 1, "usage 锚点不唯一"
    src = src.replace(
        anchor_usage,
        anchor_usage + '                "publish_upload": "POST /publish/upload (GrokBot 成品上传)",\n',
        1,
    )
    # 3. 在 /publish/status 分支前插入上传接口
    anchor_status = '        if u.path == "/publish/status":\n'
    assert src.count(anchor_status) == 1, "status 锚点不唯一"
    block = "\n".join(UPLOAD_HANDLER_LINES) + "\n"
    src = src.replace(anchor_status, block + anchor_status, 1)
    with open(QS_DST, "w", encoding="utf-8") as f:
        f.write(src)
    print("query_service 补丁完成 -> %s" % QS_DST)


def patch_proxy():
    with open(PX_SRC, encoding="utf-8") as f:
        src = f.read()
    old = "if target.path not in ('/publish/wechat', '/publish/wechat/confirm', '/publish/wechat/newspic'):"
    assert src.count(old) == 1, "proxy 白名单锚点不唯一"
    new = "if target.path not in ('/publish/wechat', '/publish/wechat/confirm', '/publish/wechat/newspic', '/publish/upload'):"
    src = src.replace(old, new, 1)
    assert "/publish/upload" in src
    with open(PX_DST, "w", encoding="utf-8") as f:
        f.write(src)
    print("proxy 补丁完成 -> %s" % PX_DST)


if __name__ == "__main__":
    patch_query_service()
    patch_proxy()
    print("OK")
