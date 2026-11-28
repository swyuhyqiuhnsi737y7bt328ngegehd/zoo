# SPDX-License-Identifier: Apache-2.0
# -*- coding: utf-8 -*-
"""命令行：demo / play / judge / ask / rules"""
from __future__ import annotations

import argparse
import json
import os
import sys

from . import judge, qa, rules, understand
from .host import Host
from .state import GameState
from .player import AutoPlayer


def cmd_demo(args):
    p = AutoPlayer(difficulty=args.difficulty)
    res = p.run()
    out = p.transcript(res)
    os.makedirs(args.out, exist_ok=True)
    path = os.path.join(args.out, "demo_run.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write(out)
    print(out)
    print(f"\n存档：{path}")
    print(json.dumps(res["state"], ensure_ascii=False, indent=1))


def cmd_judge(args):
    if args.manual:
        v = judge.judge_manual_entry(args.text)
    else:
        v = judge.judge_instruction(args.text)
    print(v)
    print(json.dumps({"label": v.label, "score": v.score, "reasons": v.reasons},
                     ensure_ascii=False, indent=1))


def cmd_ask(args):
    print(qa.answer(args.text))


def cmd_play(args):
    st = GameState(difficulty=args.difficulty)
    host = Host(st)
    print(host.start_night(1).narration, "\n")
    while not st.ending:
        cmd = input("> ").strip()
        if cmd in ("/quit", "/exit"):
            break
        if cmd in ("/status", "/s"):
            print(json.dumps(st.snapshot(), ensure_ascii=False, indent=1))
            continue
        if cmd.startswith("/night "):
            print(host.start_night(int(cmd.split()[1])).narration)
            continue
        if cmd.isdigit() and 0 < int(cmd) <= len(host.options()):
            opt = host.options()[int(cmd) - 1]
            t = host.act({"kind": "move", "target": opt["key"]})
        else:
            it = understand.parse(cmd)
            if it.kind == "move" and it.target:
                t = host.act({"kind": "move", "target": it.target})
            elif it.kind == "look":
                t = host.act({"kind": "look", "target": it.target or st.location})
            elif it.kind == "read":
                t = host.act({"kind": "read", "page": it.target or "规则"})
            elif it.kind == "wait":
                secs = 30
                import re
                m = re.search(r"(\d+)", it.arg or "")
                if m:
                    secs = int(m.group(1)) * (60 if "分" in it.arg else 1)
                t = host.act({"kind": "wait", "seconds": secs})
            elif it.kind == "hide":
                t = host.act({"kind": "hide"})
            elif it.kind == "answer":
                t = host.act({"kind": "answer", "question": cmd, "text": it.arg})
            else:
                print("本系统未识别该动作。")
                continue
        print(t.narration)
        if t.audit:
            print("  ── " + "；".join(t.audit))
        print()
        if st.ending:
            print(f"【{st.ending}】{rules.DEATHS.get(st.ending, '')}")
            break


def cmd_options(args):
    h = Host(GameState(difficulty=args.difficulty))
    for o in h.options():
        print(f"{o['key']}\t{o['label']}\t{o['desc']}")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="zoo_ai", description="守夜人 · 动物园巡逻计划专用 AI")
    ap.add_argument("--difficulty", default="普通", choices=list(rules.DIFFICULTY))
    sub = ap.add_subparsers(dest="cmd")

    d = sub.add_parser("demo", help="自动巡逻员跑完整七夜")
    d.add_argument("--out", default="out")
    d.set_defaults(func=cmd_demo)

    p = sub.add_parser("play", help="交互主持")
    p.set_defaults(func=cmd_play)

    j = sub.add_parser("judge", help="判定一条指令/手册条目")
    j.add_argument("text")
    j.add_argument("--manual", action="store_true")
    j.set_defaults(func=cmd_judge)

    a = sub.add_parser("ask", help="规则问答")
    a.add_argument("text")
    a.set_defaults(func=cmd_ask)

    b = sub.add_parser("bridge", help="把终端点击直接结算成下一幕")
    b.add_argument("--ui", required=True)
    b.add_argument("--state", default=None)
    b.add_argument("--watch", action="store_true")
    b.add_argument("--reset", action="store_true")
    b.add_argument("--model", action="store_true")
    b.add_argument("--q", default="out/q_table.json")
    b.add_argument("--seed", type=int, default=0)
    b.set_defaults(func=lambda a: __import__("zoo_ai.bridge", fromlist=["cli"]).cli(a))

    o = sub.add_parser("options", help="查看初始选项")
    o.set_defaults(func=cmd_options)

    args = ap.parse_args(argv)
    if not getattr(args, "func", None):
        ap.print_help()
        return 2
    return args.func(args) or 0


if __name__ == "__main__":
    sys.exit(main())
