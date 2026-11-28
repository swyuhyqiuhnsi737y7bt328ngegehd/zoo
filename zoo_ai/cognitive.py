# SPDX-License-Identifier: Apache-2.0
# -*- coding: utf-8 -*-
"""认知整合层：三层怎么投票。

  行为层（Q）     提出动作 —— 从奖惩里学到的偏好
  符号层（规则）   有一票否决 —— 猩红必反锁、异常≥3 必封锁、不得进封锁园区
  连接层（语言）   只负责表述 —— 叙事必须过 guard，否则回退模板

`Cognitive.step()` 返回一条可审计的记录：动作来自哪一层、符号层是否否决、
语言层是否被闸门打回。
"""
from __future__ import annotations

import argparse
import json
import random
from dataclasses import dataclass, field
from typing import List, Optional

from . import guard, narrator, rules
from .behavior import ACTIONS, Env, QAgent, rule_action
from .language import Language


@dataclass
class Decision:
    step: int
    night: int
    clock: str
    action: str
    source: str                 # q / rule / veto
    narration: str
    language: str               # template / model
    violations: List[str] = field(default_factory=list)
    cp: float = 0.0
    scene: str = ""
    ending: Optional[str] = None


class Cognitive:
    def __init__(self, q_path: str = "out/q_table.json", seed: int = 0,
                 language: Optional[Language] = None, use_model: bool = False):
        self.env = Env(seed=seed)
        self.env.reset()
        self.agent = QAgent()
        try:
            self.agent.load(q_path)
        except Exception:
            pass
        self.rng = random.Random(seed)
        self.lang = language or (Language() if use_model else None)
        self.n = 0

    # 符号层的一票否决
    def veto(self, allowed: List[int]) -> Optional[int]:
        st = self.env.st
        if st.scene in ("猩红状态", "扭曲状态") and 3 in allowed:
            return 3
        if st.abnormal_count() >= 3 and 1 in allowed:
            return 1
        if st.location != "值班室" and st.parks[st.location].abnormal and 2 in allowed:
            return 2
        return None

    def step(self, force_rule: bool = False) -> Decision:
        st = self.env.st
        allowed = self.env.allowed()
        veto = self.veto(allowed)
        if force_rule:
            a, source = rule_action(self.env, allowed), "rule"
        elif veto is not None:
            a, source = veto, "veto"
        else:
            key = self.agent.vec(st, self.env.step_in_night)
            a, source = self.agent.act(key, allowed, self.rng), "q"

        st, reward, done, info = self.env.step(a)
        self.n += 1

        # 语言层：默认模板；启用模型时先过闸门
        language = "template"
        violations: List[str] = []
        if self.lang:
            r = self.lang.narrate(st, "arrive", st.location)
            text, language, violations = r.text, r.source, r.violations
        else:
            text = narrator.compose(st, "arrive", st.location)
            clean, vs = guard.sanitize(text, st)
            if clean:
                text = clean
            else:
                text = f"记录时间 {st.clock()}。本系统记录完毕。"
            violations = [str(v) for v in vs]

        return Decision(self.n, st.night, st.clock(), ACTIONS[a], source, text,
                        language, violations, round(st.cp, 1), st.scene, st.ending)


def run(steps: int = 18, use_model: bool = False, out: str = "out/cognitive_run.md"):
    cog = Cognitive(use_model=use_model)
    rows = []
    for _ in range(steps):
        d = cog.step()
        rows.append(d)
        if d.ending:
            break
    md = ["# 三层联合运行记录", "",
          f"- 步数：{len(rows)}　语言层：{'LoRA+闸门' if use_model else '模板+闸门'}", ""]
    md += ["| # | 夜 | 时刻 | 动作 | 来源 | CP | 场景 | 语言 |", "|---:|---:|---|---|---|---:|---|---|"]
    for d in rows:
        md.append(f"| {d.step} | {d.night} | {d.clock} | {d.action} | {d.source} | {d.cp} | {d.scene} | {d.language} |")
    md += ["", "## 逐条", ""]
    for d in rows[:6]:
        md += [f"**[{d.night}夜 {d.clock}] {d.action}（{d.source}）**", "", d.narration, ""]
        if d.violations:
            md += ["> 闸门拦截：" + "；".join(d.violations[:3]), ""]
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(md))
    summary = {
        "steps": len(rows),
        "sources": {s: sum(1 for d in rows if d.source == s) for s in ("q", "rule", "veto")},
        "ending": rows[-1].ending if rows else None,
        "final_cp": rows[-1].cp if rows else None,
        "blocked_by_guard": sum(1 for d in rows if d.violations),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    print("→", out)
    return summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--steps", type=int, default=18)
    ap.add_argument("--model", action="store_true")
    ap.add_argument("--out", default="out/cognitive_run.md")
    args = ap.parse_args()
    run(args.steps, args.model, args.out)


if __name__ == "__main__":
    main()
