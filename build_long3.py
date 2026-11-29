# SPDX-License-Identifier: Apache-2.0
# -*- coding: utf-8 -*-
"""v6.21 数据：长记录 + 简体约束 + 繁转简纠错样本。"""
from __future__ import annotations

import json
import os
import random

from zoo_ai import narrator, rules
from zoo_ai.state import GameState

OUT = "data_long3"

T2S = {
    "館": "馆", "變": "变", "為": "为", "裡": "里", "後": "后", "發": "发", "現": "现",
    "門": "门", "開": "开", "關": "关", "態": "态", "記": "记", "錄": "录", "時": "时",
    "間": "间", "鏡": "镜", "牆": "墙", "見": "见", "聽": "听", "聲": "声", "溫": "温",
    "熱": "热", "紅": "红", "藍": "蓝", "燈": "灯", "鐵": "铁", "鑰": "钥", "鎖": "锁",
    "鏈": "链", "紙": "纸", "筆": "笔", "跡": "迹", "濕": "湿", "凍": "冻", "館": "馆",
    "識": "识", "機": "机", "體": "体", "實": "实", "線": "线", "點": "点", "數": "数",
    "過": "过", "還": "还", "這": "这", "麼": "么", "樣": "样", "種": "种", "裡": "里",
}


def to_traditional(text: str) -> str:
    return "".join(T2S_REV.get(ch, ch) for ch in text)


T2S_REV = {v: k for k, v in T2S.items()}


def state(rng):
    st = GameState()
    st.night = rng.randint(2, 7)
    st.t = rng.randint(0, 500)
    st.cp = rng.randint(10, 85)
    st.scene = rng.choice(["黑夜状态", "猩红状态", "扭曲状态"]) if st.night >= 5 else "黑夜状态"
    st.location = rng.choice(rules.PARKS)
    for p in rng.sample(rules.PARKS, rng.randint(0, 3)):
        st.parks[p].anomaly = "异常园区"
        st.parks[p].lock = "封锁园区"
    return st


def route_rows(n=700, seed=101):
    rng = random.Random(seed)
    out = []
    NL = chr(10)
    for i in range(n):
        st = state(rng)
        body = narrator.compose_route(st, seed=rng.randint(0, 10**6))
        prompt = (f"状态：第{st.night}夜 / {st.clock()} / {st.scene} / CP {st.cp}% / 位置：{st.location}。" + NL
                  + "写一段 600–1000 字的巡逻记录，覆盖 5 个园区，分 5–7 段。" + NL
                  + "只使用简体中文，不得出现繁体字；只允许使用上面给出的数字；"
                  + "不得新增任何量值、动物、地点或状态名。")
        out.append({"messages": [
            {"role": "system", "content": "你是「守夜人」，动物园收容矩阵的夜间巡逻系统。"
                                         "文风：临床、克制、允许出现上一任巡逻员的手写人声。"
                                         "硬约束：只用简体中文；只使用用户给出的数字；"
                                         "不新增任何量值、动物、地点、状态名；不改写规则。"},
            {"role": "user", "content": prompt},
            {"role": "assistant", "content": body},
        ], "meta": {"type": "sft_route", "seed": i}})
    return out


def correction_rows(n=150, seed=202):
    rng = random.Random(seed)
    out = []
    for i in range(n):
        st = state(rng)
        simple = narrator.compose_route(st, seed=rng.randint(0, 10**6))
        # 只把一部分字改成繁体，模拟模型漂移
        chars = list(simple)
        idx = [j for j, ch in enumerate(chars) if ch in T2S_REV]
        for j in rng.sample(idx, min(len(idx), rng.randint(4, 10))):
            chars[j] = T2S_REV[chars[j]]
        draft = "".join(chars)
        out.append({"messages": [
            {"role": "system", "content": "你是校对器，只做繁转简，不改内容。"},
            {"role": "user", "content": "把下面的记录改成简体中文，保持其余内容不变：" + chr(10) + draft},
            {"role": "assistant", "content": simple},
        ], "meta": {"type": "t2s", "seed": i}})
    return out


def write(path, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(path, len(rows))


def main():
    rows = route_rows() + correction_rows()
    short = [json.loads(l) for l in open("data/sft.jsonl", encoding="utf-8")][:100]
    allrows = rows + short
    random.Random(9).shuffle(allrows)
    k = int(len(allrows) * 0.08)
    write(OUT + "/sft_route3.jsonl", allrows[:-k])
    write(OUT + "/eval/sft_route3_eval.jsonl", allrows[-k:])
    lens = [len(r["messages"][2]["content"]) for r in rows if r["meta"]["type"] == "sft_route"]
    print("长记录字数 min/avg/max:", min(lens), sum(lens) // len(lens), max(lens))


if __name__ == "__main__":
    main()
