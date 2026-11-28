# SPDX-License-Identifier: Apache-2.0
# -*- coding: utf-8 -*-
"""
主持人推送工具：把叙事、选项、手册页推到巡逻终端。
用法示例：
  python gm_push.py --title "第一夜 · 门卫室" --text-file s.txt \
     --clock 23:04 --choices "A|按系统路线出发，先去狮虎山打卡|终端要求 23:20 前到岗;;B|留在门卫室翻手册|约 15 分钟"
"""
import argparse
import json
import os
import time

BASE = os.path.dirname(os.path.abspath(__file__))
UI = os.path.join(BASE, "ui_state.json")


def load():
    with open(UI, "r", encoding="utf-8") as f:
        return json.load(f)


def save(d):
    tmp = UI + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, UI)


def parse_choices(s):
    out = []
    if not s:
        return out
    for chunk in s.split(";;"):
        chunk = chunk.strip()
        if not chunk:
            continue
        parts = chunk.split("|")
        key = parts[0].strip()
        label = parts[1].strip() if len(parts) > 1 else ""
        desc = parts[2].strip() if len(parts) > 2 else ""
        out.append({"key": key, "label": label, "desc": desc})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--title", default="")
    ap.add_argument("--text", default="")
    ap.add_argument("--text-file", default="")
    ap.add_argument("--choices", default="")
    ap.add_argument("--clock", default="")
    ap.add_argument("--clear-choices", action="store_true")
    ap.add_argument("--ack", action="store_true", help="清除待回应状态")
    ap.add_argument("--manual-add", default="", help="标题|正文|手写批注")
    ap.add_argument("--manual-title", default="")
    ap.add_argument("--manual-body", default="")
    ap.add_argument("--manual-hand", default="")
    ap.add_argument("--replace-last", action="store_true")
    ap.add_argument("--stream-clear", action="store_true")
    args = ap.parse_args()

    d = load()
    d["rev"] = int(d.get("rev", 1)) + 1

    text = args.text
    if args.text_file:
        with open(args.text_file, "r", encoding="utf-8") as f:
            text = f.read()
    text = text.replace("\r\n", "\n").strip()

    if args.stream_clear:
        d["narration"] = []

    if args.replace_last and d["narration"]:
        d["narration"][-1]["text"] = text
        d["narration"][-1]["title"] = args.title or d["narration"][-1].get("title", "")
    elif text:
        d.setdefault("narration", []).append({
            "id": f"n{int(time.time()*1000)}",
            "title": args.title,
            "text": text,
        })

    if args.choices:
        d["choices"] = parse_choices(args.choices)
        d["ack"] = False
    elif args.clear_choices:
        d["choices"] = []
        d["ack"] = False

    if args.clock:
        d["clock"] = args.clock

    if args.ack:
        d["ack"] = True

    if args.manual_add or args.manual_body:
        body = args.manual_body
        hand = args.manual_hand
        title = args.manual_title
        if args.manual_add:
            p = args.manual_add.split("|")
            title = p[0]
            body = p[1] if len(p) > 1 else ""
            hand = p[2] if len(p) > 2 else ""
        d.setdefault("manual", []).append({"t": title, "body": body, "hand": hand})

    save(d)
    print(f"pushed rev={d['rev']} narration={len(d.get('narration',[]))} choices={len(d.get('choices',[]))}")


if __name__ == "__main__":
    main()
