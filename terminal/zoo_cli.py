# SPDX-License-Identifier: Apache-2.0
# -*- coding: utf-8 -*-
"""
巡逻终端 CLI 桥：选项队列 / 主持人轮询。
  python zoo_cli.py poll        查看是否有待处理选择（JSON）
  python zoo_cli.py ack         标记已处理
  python zoo_cli.py pick B      模拟点击（无 UI 时用）
  python zoo_cli.py status      终端与服务状态
  python zoo_cli.py wait 120    阻塞等待（调试用）
"""
import argparse
import json
import os
import sys
import time
import urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
MAILBOX = os.path.join(BASE, "mailbox.json")
UI = os.path.join(BASE, "ui_state.json")


def load(p, fb):
    try:
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return fb


def save(p, d):
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


def get_mailbox():
    return load(MAILBOX, {"seq": 0, "pending": None, "history": []})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd")
    ap.add_argument("arg", nargs="?", default=None)
    ap.add_argument("--timeout", type=float, default=120)
    args = ap.parse_args()

    if args.cmd == "poll":
        m = get_mailbox()
        if m.get("pending"):
            p = m["pending"]
            print(json.dumps({"pending": True, "key": p["key"], "seq": p["seq"],
                              "at": p.get("at", ""), "count": len(m.get("history", []))},
                             ensure_ascii=False))
        else:
            print(json.dumps({"pending": False}, ensure_ascii=False))
        return 0

    if args.cmd == "ack":
        m = get_mailbox()
        if m.get("pending"):
            m["pending"] = None
            save(MAILBOX, m)
            print("acked")
        else:
            print("nothing to ack")
        return 0

    if args.cmd == "pick":
        key = (args.arg or "A").upper()
        m = get_mailbox()
        m["seq"] = int(m.get("seq", 0)) + 1
        m["pending"] = {"seq": m["seq"], "key": key, "at": time.strftime("%Y-%m-%dT%H:%M:%S")}
        m.setdefault("history", []).append({"seq": m["seq"], "key": key})
        save(MAILBOX, m)
        print(f"queued {key} (seq {m['seq']})")
        return 0

    if args.cmd == "status":
        m = get_mailbox()
        ui = load(UI, {})
        try:
            r = urllib.request.urlopen("http://127.0.0.1:8899/api/state", timeout=3)
            alive = r.status == 200
        except Exception:
            alive = False
        print(json.dumps({
            "server": "up" if alive else "down",
            "pending": m.get("pending"),
            "clock": ui.get("clock"),
            "title": ui.get("title"),
            "choices": [c["key"] for c in ui.get("choices", [])],
        }, ensure_ascii=False, indent=1))
        return 0

    if args.cmd == "wait":
        end = time.time() + args.timeout
        while time.time() < end:
            m = get_mailbox()
            if m.get("pending"):
                print(json.dumps(m["pending"], ensure_ascii=False))
                return 0
            time.sleep(1)
        print("timeout")
        return 1

    print("unknown")
    return 2


if __name__ == "__main__":
    sys.exit(main())
