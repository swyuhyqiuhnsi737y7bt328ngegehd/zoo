# SPDX-License-Identifier: Apache-2.0
# -*- coding: utf-8 -*-
"""v6.22 数据：动作作用域记录（只写当前园区）+ 少量全园总览。"""
from __future__ import annotations

import json
import os
import random

from zoo_ai import narrator, rules
from zoo_ai.state import GameState

OUT = "data_long4"
SYSTEM = ("你是「守夜人」，动物园收容矩阵的夜间巡逻系统。"
          "文风：临床、克制、允许出现上一任巡逻员的手写人声。"
          "硬约束：只用简体中文；只使用用户给出的数字；"
          "不新增任何量值、动物、地点、状态名；不改写规则。")
NL = chr(10)

ACTIONS = [
    ("move", "到达{where}", "写一段只描述 {where} 的记录，300–500 字，不要写其他园区。"),
    ("look", "在{where}观察", "只写 {where} 此刻的观察，300–500 字，不要写其他园区。"),
    ("read", "在{where}翻手册", "以 {where} 为背景写记录，主角在翻手册，300–500 字。"),
    ("hide", "在{where}反锁", "写一段 {where} 内的停留记录，300–500 字，不要外出巡逻。"),
]


def state(rng):
    st = GameState()
    st.night = rng.randint(2, 7)
    st.t = rng.randint(0, 500)
    st.cp = rng.randint(5, 70)
    st.scene = rng.choice(["黑夜状态", "猩红状态", "扭曲状态"]) if st.night >= 5 else "黑夜状态"
    st.location = rng.choice(rules.PARKS)
    for p in rng.sample(rules.PARKS, rng.randint(0, 3)):
        st.parks[p].anomaly = "异常园区"
        st.parks[p].lock = "封锁园区"
    return st


def scoped_rows(n=800, seed=131):
    rng = random.Random(seed)
    out = []
    for i in range(n):
        st = state(rng)
        kind, tpl, ask = rng.choice(ACTIONS)
        where = st.location
        prompt = (f"状态：第{st.night}夜 / {st.clock()} / {st.scene} / CP {st.cp}% / 位置：{where}。" + NL
                  + f"动作：{tpl.format(where=where)}。" + NL + ask + NL
                  + "只使用简体中文；只允许使用上面给出的数字；不得新增任何量值、动物、地点或状态名。")
        body = narrator.compose_scoped(st, where, seed=rng.randint(0, 10**6))
        out.append({"messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": prompt},
            {"role": "assistant", "content": body},
        ], "meta": {"type": "sft_scoped", "kind": kind, "seed": i}})
    return out


def route_rows(n=120, seed=141):
    rng = random.Random(seed)
    out = []
    for i in range(n):
        st = state(rng)
        prompt = (f"状态：第{st.night}夜 / {st.clock()} / {st.scene} / CP {st.cp}% / 位置：{st.location}。" + NL
                  + "动作：巡逻总览。" + NL
                  + "写一段 600–1000 字的全园路线记录，覆盖 5 个园区，分 5–7 段。" + NL
                  + "只使用简体中文；只允许使用上面给出的数字；不得新增任何量值、动物、地点或状态名。")
        body = narrator.compose_route(st, seed=rng.randint(0, 10**6))
        out.append({"messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": prompt},
            {"role": "assistant", "content": body},
        ], "meta": {"type": "sft_route", "seed": i}})
    return out


def write(path, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(path, len(rows))


def main():
    rows = scoped_rows() + route_rows()
    short = [json.loads(l) for l in open("data/sft.jsonl", encoding="utf-8")][:100]
    allrows = rows + short
    random.Random(11).shuffle(allrows)
    k = int(len(allrows) * 0.08)
    write(OUT + "/sft_scoped.jsonl", allrows[:-k])
    write(OUT + "/eval/sft_scoped_eval.jsonl", allrows[-k:])
    lens = [len(r["messages"][2]["content"]) for r in rows if r["meta"]["type"] == "sft_scoped"]
    print("单园区字数 min/avg/max:", min(lens), sum(lens) // len(lens), max(lens))


if __name__ == "__main__":
    main()
