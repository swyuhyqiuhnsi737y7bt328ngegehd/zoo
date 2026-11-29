# SPDX-License-Identifier: Apache-2.0
# -*- coding: utf-8 -*-
"""v6.2 数据：600–1000 字的多园区路线记录，混入少量短样本防遗忘。"""
from __future__ import annotations

import json
import os
import random

from zoo_ai import narrator, rules
from zoo_ai.state import GameState

OUT = "data_long2"


def rows(n=1000, seed=91):
    rng = random.Random(seed)
    out = []
    for i in range(n):
        st = GameState()
        st.night = rng.randint(2, 7)
        st.t = rng.randint(0, 500)
        st.cp = rng.randint(10, 85)
        st.scene = rng.choice(["黑夜状态", "猩红状态", "扭曲状态"]) if st.night >= 5 else "黑夜状态"
        st.location = rng.choice(rules.PARKS)
        for p in rng.sample(rules.PARKS, rng.randint(0, 3)):
            st.parks[p].anomaly = "异常园区"
            st.parks[p].lock = "封锁园区"
        body = narrator.compose_route(st, seed=rng.randint(0, 10**6))
        NL = chr(10)
        prompt = (f"状态：第{st.night}夜 / {st.clock()} / {st.scene} / CP {st.cp}% / 位置：{st.location}。" + NL
                  + "写一段 600–1000 字的巡逻记录，覆盖 5 个园区，分 5–7 段。" + NL
                  + "只允许使用上面给出的数字；不得新增任何量值、动物、地点或状态名。")
        out.append({"messages": [
            {"role": "system", "content": "你是「守夜人」，动物园收容矩阵的夜间巡逻系统。"
                                         "文风：临床、克制、允许出现上一任巡逻员的手写人声。"
                                         "硬约束：只使用用户给出的数字；不新增任何量值、动物、地点、状态名；"
                                         "不改写规则，不替巡逻员做决定。"},
            {"role": "user", "content": prompt},
            {"role": "assistant", "content": body},
        ], "meta": {"type": "sft_route", "seed": i}})
    return out


def write(path, rs):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for r in rs:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(path, len(rs))


def main():
    long_rows = rows()
    short = [json.loads(l) for l in open("data/sft.jsonl", encoding="utf-8")][:200]
    prev = [json.loads(l) for l in open("data_long/sft_long.jsonl", encoding="utf-8")][:100]
    allrows = long_rows + short + prev
    random.Random(5).shuffle(allrows)
    k = int(len(allrows) * 0.08)
    write(OUT + "/sft_route.jsonl", allrows[:-k])
    write(OUT + "/eval/sft_route_eval.jsonl", allrows[-k:])
    lens = [len(r["messages"][2]["content"]) for r in long_rows]
    print("路线记录字数 min/avg/max:", min(lens), sum(lens) // len(lens), max(lens))


if __name__ == "__main__":
    main()
