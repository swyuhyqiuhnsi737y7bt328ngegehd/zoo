# SPDX-License-Identifier: Apache-2.0
# -*- coding: utf-8 -*-
"""
《动物园巡逻计划》巡逻终端 —— 本地 UI 服务（仅 127.0.0.1，无外网）
机制真值读 zoo_state.json；叙事层读 ui_state.json。
"""
import json
import os
import http.server
import socketserver
from urllib.parse import urlparse

BASE = os.path.dirname(os.path.abspath(__file__))
MECH = os.path.join(BASE, "zoo_state.json")
UI = os.path.join(BASE, "ui_state.json")
MAILBOX = os.path.join(BASE, "mailbox.json")
INDEX = os.path.join(BASE, "ui", "index.html")
PORT = int(os.environ.get("ZOO_PORT", "8899"))


def jload(path, fallback):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return fallback


def jsave(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


DEFAULT_UI = {
    "rev": 1,
    "clock": "23:04",
    "title": "第一夜 · 门卫室",
    "narration": [],
    "choices": [],
    "choice_log": [],
    "manual": [
        {"t": "封面", "body": "夜间巡逻标准操作手册\n\n收容矩阵管理处 · 内部发行\n编号 ZOO-07\n\n（塑封。边角发白。第十七次印刷。）"},
        {"t": "基础巡逻规则", "body": "一、封锁园区切勿进入。\n二、异常园区请勿靠近、请勿直视、请勿思考。\n三、猩红状态下不要看月亮、反光面、水。\n四、大象园区 17:00–6:00 永久封锁。\n五、异常园区相邻路段必须封锁。", "hand": "别在一个地方站太久。——林"},
        {"t": "打卡点", "body": "本夜教学巡逻路线（6 点）\n\n1 狮虎山\n2 灵长馆\n3 爬行馆\n4 水族馆\n5 百鸟园\n6 大象园区外围\n\n每点到岗打卡。停留超过 30 秒自动记录「额外观察」。"},
        {"t": "签名栏", "body": "01  ███（已划去）\n02  字迹褪色\n03  林██\n04  ██（水浸）\n05  ████\n06  █（指甲刮过）\n07  —", "hand": "不要数。不要数有几个名字。——第五任"},
        {"t": "猩红状态紧急协议", "body": "（本页为封条。未到条件，纸面空白。）", "sealed": True},
    ],
    "toast": "",
}

if not os.path.exists(UI):
    jsave(UI, DEFAULT_UI)


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            try:
                with open(INDEX, "rb") as f:
                    self._send(200, f.read(), "text/html; charset=utf-8")
            except FileNotFoundError:
                self._send(500, "UI missing", "text/plain; charset=utf-8")
            return
        if path == "/api/health":
            self._send(200, json.dumps({"ok": True, "mailbox": jload(MAILBOX, {}).get("pending")}, ensure_ascii=False))
            return
        if path == "/api/state":
            payload = {
                "mech": jload(MECH, {}),
                "ui": jload(UI, DEFAULT_UI),
            }
            self._send(200, json.dumps(payload, ensure_ascii=False))
            return
        self._send(404, "{}")

    def do_POST(self):
        path = urlparse(self.path).path
        n = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(n) if n else b"{}"
        try:
            data = json.loads(raw.decode("utf-8") or "{}")
        except Exception:
            data = {}

        if path == "/api/choice":
            ui = jload(UI, DEFAULT_UI)
            key = str(data.get("key", ""))[:8]
            ui.setdefault("choice_log", []).append(
                {"key": key, "at": data.get("at", ""), "rev": ui.get("rev")})
            ui["last_choice"] = key
            ui["rev"] = ui.get("rev", 1) + 1
            jsave(UI, ui)

            # 写入主持人队列（由 zoo_cli.py / 定时任务消费）
            mb = jload(MAILBOX, {"seq": 0, "pending": None, "history": []})
            mb["seq"] = int(mb.get("seq", 0)) + 1
            mb["pending"] = {"seq": mb["seq"], "key": key, "at": data.get("at", "")}
            mb.setdefault("history", []).append(
                {"seq": mb["seq"], "key": key, "at": data.get("at", "")})
            jsave(MAILBOX, mb)
            self._send(200, json.dumps({"ok": True, "key": key}, ensure_ascii=False))
            return

        if path == "/api/text":
            ui = jload(UI, DEFAULT_UI)
            text = str(data.get("text", ""))[:200].strip()
            if text:
                ui.setdefault("choice_log", []).append(
                    {"key": "text:" + text[:12], "at": data.get("at", ""), "rev": ui.get("rev")})
                ui["last_choice"] = "text"
                ui["rev"] = ui.get("rev", 1) + 1
                jsave(UI, ui)
                mb = jload(MAILBOX, {"seq": 0, "pending": None, "history": []})
                mb["seq"] = int(mb.get("seq", 0)) + 1
                mb["pending"] = {"seq": mb["seq"], "text": text, "at": data.get("at", "")}
                mb.setdefault("history", []).append({"seq": mb["seq"], "text": text})
                jsave(MAILBOX, mb)
            self._send(200, json.dumps({"ok": bool(text)}, ensure_ascii=False))
            return

        if path == "/api/push":
            # 仅供本地 gm_push.py 使用
            ui = jload(UI, DEFAULT_UI)
            for k, v in data.items():
                ui[k] = v
            ui["rev"] = ui.get("rev", 1) + 1
            jsave(UI, ui)
            self._send(200, json.dumps({"ok": True, "rev": ui["rev"]}, ensure_ascii=False))
            return

        self._send(404, "{}")


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


if __name__ == "__main__":
    with Server(("127.0.0.1", PORT), Handler) as httpd:
        print(f"巡逻终端已启动：http://127.0.0.1:{PORT}/")
        httpd.serve_forever()
