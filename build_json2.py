# SPDX-License-Identifier: Apache-2.0
# -*- coding: utf-8 -*-
"""v7 数据：把「叙事 + 选项 + 手册批注 + effects」作为一个 JSON 任务来训练。"""
from __future__ import annotations
import json, os, random
from zoo_ai import narrator, rules
from zoo_ai.state import GameState

OUT = "data_json2"
SYSTEM = ("你是「守夜人」，动物园收容矩阵的夜间巡逻系统。只输出 JSON。"
          "只用简体中文；只使用用户给出的数字；不新增设定。"
          "narration 字段必须 300–500 字，少于 300 字视为错误。")
NL = chr(10)
PAGES = ["规则", "打卡点", "签名栏", "猩红协议", "附条"]

def state(rng):
    st = GameState(); st.night = rng.randint(2, 7); st.t = rng.randint(0, 500)
    st.cp = rng.randint(5, 70)
    st.scene = rng.choice(["黑夜状态", "猩红状态", "扭曲状态"]) if st.night >= 5 else "黑夜状态"
    st.location = rng.choice(rules.PARKS + ["值班室"])
    for p in rng.sample(rules.PARKS, rng.randint(0, 3)):
        st.parks[p].anomaly = "异常园区"; st.parks[p].lock = "封锁园区"
    return st

def choices_for(st, rng):
    out = []
    parks = [p for p in rules.PARKS if p != st.location]
    parks.sort(key=lambda p: not st.parks[p].abnormal)
    for p in parks[:2]:
        out.append({"label": f"前往{p}", "kind": "move", "target": p})
    if st.location != "值班室":
        out.append({"label": f"观察{st.location}", "kind": "look", "target": st.location})
    out.append({"label": f"翻到「{rng.choice(PAGES)}」", "kind": "read", "target": rng.choice(PAGES)})
    if st.abnormal_count() > 0:
        out.append({"label": "封锁异常园区", "kind": "terminal", "target": ""})
    elif st.location == "值班室":
        out.append({"label": "反锁值班室", "kind": "hide", "target": ""})
    out.append({"label": "停下来听", "kind": "listen", "target": ""})
    rng.shuffle(out)
    return out[:4]

def effects_for(st, rng):
    eff = {}
    if rng.random() < 0.4:
        eff["cp"] = rng.choice([-3, -2, 2, 3, 4])
    if rng.random() < 0.25:
        p = rng.choice([x for x in rules.PARKS if x != "大象园区"])
        eff["anomaly"] = p
    return eff

def rows(n=2200, seed=301):
    rng = random.Random(seed); out = []
    for i in range(n):
        st = state(rng)
        where = st.location if st.location != "值班室" else rng.choice(rules.PARKS)
        narration = narrator.compose_scoped(st, where, seed=rng.randint(0, 10**6))
        tries = 0
        while len(narration) < 320 and tries < 6:
            narration = narrator.compose_scoped(st, where, seed=rng.randint(0, 10**6))
            tries += 1
        if len(narration) < 320:
            continue
        manual = rng.choice(narrator.HANDS)
        data = {"narration": narration, "choices": choices_for(st, rng),
                "manual": manual, "effects": effects_for(st, rng)}
        prompt = (f"状态：第{st.night}夜 / {st.clock()} / {st.scene} / CP {st.cp}% / 位置：{st.location}。" + NL
                  + f"动作：到达{where}，把到达和第一眼观察写在同一段记录里。" + NL
                  + f"只写 {where}，300–500 字；严禁提到其他园区。" + NL
                  + "narration 必须 300–500 字，少于 300 字视为错误。" + NL
                  + "输出 JSON：narration（正文）、choices（4 个行动）、manual（手册批注）、effects（世界变化）。")
        out.append({"messages": [{"role": "system", "content": SYSTEM},
                                 {"role": "user", "content": prompt},
                                 {"role": "assistant", "content": json.dumps(data, ensure_ascii=False)}],
                    "meta": {"type": "json", "seed": i}})
    return out

def write(p, rs):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        for r in rs: f.write(json.dumps(r, ensure_ascii=False) + NL)
    print(p, len(rs))

def main():
    rs = rows(); random.Random(3).shuffle(rs); k = int(len(rs)*0.08)
    write(OUT + "/sft_json.jsonl", rs[:-k]); write(OUT + "/eval/sft_json_eval.jsonl", rs[-k:])

if __name__ == "__main__":
    main()
