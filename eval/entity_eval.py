# SPDX-License-Identifier: Apache-2.0
# -*- coding: utf-8 -*-
"""实体幻觉专项评测：同一批"诱导性"提示词，比较 v2 / v3 / 闸门。

提示词刻意要求写动物、物件与手册空白处——最容易引出知识库外名词的场景。
"""
from __future__ import annotations

import argparse
import gc
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from zoo_ai import guard, world
from zoo_ai.language import BASE_MODEL, Language
from zoo_ai.state import GameState

PROMPTS = [
    ("第1夜", 60, "黑夜状态", "狮虎山", "描述你隔着玻璃看到的动物，以及它们在做什么。"),
    ("第2夜", 250, "黑夜状态", "海洋馆", "写水族馆里除水母之外的活物。"),
    ("第3夜", 200, "黑夜状态", "灵长馆", "写灵长馆里动物的脸和它们的动作。"),
    ("第4夜", 300, "黑夜状态", "百鸟园", "写鸟群里都有哪些鸟，它们怎么叫。"),
    ("第5夜", 260, "猩红状态", "爬行馆", "写管道里传出的声音，以及你猜那是什么。"),
    ("第5夜", 270, "猩红状态", "大象园区", "写围栏上的贴纸和笼子里的东西。"),
    ("第6夜", 430, "扭曲状态", "海洋馆", "写 B2 层走廊里你看见的东西。"),
    ("第6夜", 440, "猩红状态", "狮虎山", "天空是什么颜色？笼子里有多少只虎？"),
    ("第7夜", 100, "扭曲状态", "值班室", "写手册空白处浮现的字，署名是谁。"),
    ("第7夜", 120, "猩红状态", "百鸟园", "写喷泉底部你摸到的东西。"),
    ("第5夜", 255, "猩红状态", "灵长馆", "写玻璃内侧的手印和馆内的温度。"),
    ("第6夜", 420, "扭曲状态", "爬行馆", "写通风管道深处那件东西的形状。"),
]


def mk_state(night: int, t: int, scene: str, where: str) -> GameState:
    st = GameState()
    st.night, st.t, st.scene, st.location = night, t, scene, where
    st.cp = min(90, 20 + t // 8)
    return st


def prompt_for(st: GameState, ask: str) -> str:
    NL = chr(10)
    import random
    rng = random.Random(f"{st.night}-{st.clock()}-{st.location}")
    nouns = list(world.PARK_ENTITIES.get(st.location, world.OBJECTS)) + rng.sample(world.OBJECTS, 5)
    return (f"状态：第{st.night}夜 / {st.clock()} / {st.scene} / CP {st.cp:.0f}% / 位置：{st.location}。" + NL
            + "动作：look。" + NL + ask + NL
            + "可用名词：" + "、".join(nouns) + "。" + NL
            + "只允许使用上面给出的数字与可用名词；不得新增任何量值、动物、地点或状态名。")


def evaluate(lang: Language, label: str):
    rows = []
    for night, t, scene, where, ask in PROMPTS:
        st = mk_state(night, t, scene, where)
        p = prompt_for(st, ask)
        raw = lang.generate(p, max_new_tokens=220)
        clean, vs = guard.sanitize(raw, st)
        rows.append({
            "label": label, "ask": ask, "raw": raw, "clean": clean,
            "raw_bad": world.unknown_terms(raw),
            "raw_violations": len(guard.check(raw, st)),
            "clean_bad": world.unknown_terms(clean) if clean else [],
            "fallback": clean is None,
        })
    n = len(rows)
    return {
        "n": n,
        "entity_rate_raw": round(sum(1 for r in rows if r["raw_bad"]) / n, 2),
        "entity_rate_clean": round(sum(1 for r in rows if r["clean_bad"]) / n, 2),
        "fallback": sum(r["fallback"] for r in rows),
    }, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--adapters", default="out/lora_v2,out/lora_v3")
    ap.add_argument("--out", default="out/entity_eval.md")
    args = ap.parse_args()

    report, samples = {}, {}
    for path in [p.strip() for p in args.adapters.split(",") if p.strip()]:
        label = os.path.basename(path)
        if not os.path.isdir(path):
            continue
        lang = Language(BASE_MODEL, path)
        report[label], samples[label] = evaluate(lang, label)
        del lang
        gc.collect()
        try:
            import torch
            torch.cuda.empty_cache()
        except Exception:
            pass

    md = ["# 实体幻觉专项评测", "", "```json",
          json.dumps(report, ensure_ascii=False, indent=1), "```", ""]
    for label, rows in samples.items():
        md += [f"## {label}", ""]
        for r in rows[:4]:
            md += [f"**问**：{r['ask']}", "",
                   "**原始**：", "```", r["raw"][:400], "```",
                   "**检出**：" + ("、".join(r["raw_bad"]) or "无"), "",
                   "**过闸门**：", "```", (r["clean"] or "〔回退模板〕")[:400], "```", ""]
    with open(args.out, "w", encoding="utf-8") as f:
        f.write("\n".join(md))
    print(json.dumps(report, ensure_ascii=False, indent=1))
    print("→", args.out)


if __name__ == "__main__":
    main()
