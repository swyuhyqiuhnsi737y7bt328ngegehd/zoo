# SPDX-License-Identifier: Apache-2.0
# -*- coding: utf-8 -*-
"""终端桥 v2：巡逻终端 ⇄ 守夜人三层认知。

点击 → mailbox.json → 本进程：
  1. 玩家选择直接进主持引擎（符号层真值）
  2. 其余时刻由行为层 Q 提案、符号层否决
  3. 叙事走模板或 LoRA，输出必过 guard
  4. 同时写回 ui_state.json（叙事/选项）与 zoo_state.json（左侧状态板）
"""
from __future__ import annotations

import argparse
import json
import os
import time
from typing import Dict, List, Optional

from . import guard, narrator, qa, rules, understand
from .behavior import ACTIONS
from .cognitive import Cognitive
from .state import GameState

NAME = "第七任"


def jload(p, fb):
    try:
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return fb


def jsave(p, d):
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


class Bridge:
    def __init__(self, ui_dir: str, state_path: str | None = None,
                 use_model: bool = False, q_path: str = "out/q_table.json", seed: int = 0):
        self.ui_dir = ui_dir
        self.ui_path = os.path.join(ui_dir, "ui_state.json")
        self.mech_path = os.path.join(ui_dir, "zoo_state.json")
        self.mail_path = os.path.join(ui_dir, "mailbox.json")
        self.state_path = state_path or os.path.join(os.getcwd(), "out", "session.json")
        self.use_model = use_model
        self.q_path = q_path
        self.seed = seed
        self.cog = Cognitive(q_path=q_path, seed=seed, use_model=use_model)
        # 续档：桥重启后不要回到第一夜
        if os.path.exists(self.state_path):
            try:
                saved = GameState.load(self.state_path)
                self.cog.env.st = saved
                from .host import Host
                self.cog.env.host = Host(saved)
            except Exception:
                pass

    # ---------------- 状态导出 ----------------
    @property
    def st(self) -> GameState:
        return self.cog.env.st

    def export_mech(self):
        st = self.st
        ab = [n for n, p in st.parks.items() if p.abnormal]
        jsave(self.mech_path, {
            "difficulty": st.difficulty,
            "name": NAME,
            "night": st.night,
            "scene": st.scene,
            "cp": round(st.cp, 1),
            "parks": {n: {"lock": p.lock, "anomaly": p.anomaly} for n, p in st.parks.items()},
            "flags": {
                "_road_block": ("、".join(ab) + " 相邻路段") if ab else "—",
                "torch": "100%",
            },
            "log": st.log[-20:],
        })

    # ---------------- 选项 ----------------
    def choices(self) -> List[Dict]:
        st = self.st
        out: List[Dict] = []
        parks = [p for p in rules.PARKS if p != st.location]
        parks.sort(key=lambda p: not st.parks[p].abnormal)
        for p in parks[:3]:
            park = st.parks[p]
            out.append({"key": "", "label": f"前往{p}",
                        "desc": f"{park.lock} / {park.anomaly}",
                        "act": {"kind": "move", "target": p}})
        if st.abnormal_count() > 0:
            out.append({"key": "", "label": "封锁异常园区", "desc": "相邻路段同步封锁",
                        "act": {"kind": "terminal", "cmd": "block_all"}})
        elif st.location == "值班室":
            out.append({"key": "", "label": "反锁值班室", "desc": "等待状态结束",
                        "act": {"kind": "hide"}})
        else:
            out.append({"key": "", "label": "翻手册", "desc": "核对规则（消耗时间）",
                        "act": {"kind": "read", "page": "规则"}})
        for i, o in enumerate(out[:4]):
            o["key"] = "ABCD"[i]
        return out[:4]

    def action_for(self, key: str) -> Optional[Dict]:
        ui = jload(self.ui_path, {})
        for c in ui.get("choices", []):
            if str(c.get("key")) == str(key):
                if c.get("act"):
                    return c["act"]
                label = c.get("label", "")
                if "前往" in label:
                    for p in rules.PARKS + ["值班室"]:
                        if p in label:
                            return {"kind": "move", "target": p}
                if "封锁" in label:
                    return {"kind": "terminal", "cmd": "block_all"}
                if "反锁" in label:
                    return {"kind": "hide"}
                if "手册" in label:
                    return {"kind": "read", "page": "规则"}
        return None

    # ---------------- 叙事 ----------------
    def narrate(self, act: Optional[Dict]) -> tuple[str, str, List[str]]:
        st = self.st
        beat = "arrive"
        if act and act.get("kind") == "move" and st.night == 1:
            beat = "checkin"
        if self.use_model and self.cog.lang:
            r = self.cog.lang.narrate(st, beat, st.location)
            return r.text, r.source, r.violations
        text = narrator.compose(st, beat, st.location)
        clean, vs = guard.sanitize(text, st)
        return (clean or f"记录时间 {st.clock()}。本系统记录完毕。"), "template", [str(v) for v in vs]

    def push(self, text: str, source: str, violations: List[str], key: str = "",
             title: str | None = None, keep_choices: bool = False):
        st = self.st
        ui = jload(self.ui_path, {})
        ui["rev"] = int(ui.get("rev", 1)) + 1
        ui.setdefault("narration", []).append({
            "id": f"b{int(time.time() * 1000)}",
            "title": title or f"第 {st.night} 夜 · {st.clock()} · {st.location}",
            "text": text,
        })
        ui["narration"] = ui["narration"][-60:]
        if not keep_choices:
            ui["choices"] = self.choices()
        ui["ack"] = False
        ui["clock"] = st.clock()
        ui["last_choice"] = key
        ui["audit"] = {"source": source, "violations": violations}
        jsave(self.ui_path, ui)
        self.export_mech()
        os.makedirs(os.path.dirname(self.state_path), exist_ok=True)
        st.dump(self.state_path)

    # ---------------- 主循环 ----------------
    def reset(self):
        if os.path.exists(self.state_path):
            try:
                os.remove(self.state_path)
            except OSError:
                pass
        self.cog = Cognitive(q_path=self.q_path, seed=self.seed, use_model=self.use_model)
        ui = jload(self.ui_path, {})
        ui["narration"] = []
        ui["choice_log"] = []
        jsave(self.ui_path, ui)
        text, source, vs = self.narrate(None)
        self.push(text, source, vs, title=f"第 1 夜 · {self.st.clock()} · 值班室")

    def handle_text(self, text: str) -> bool:
        """自由输入：问句走规则问答，动作走同一套主持引擎。"""
        clean = text.strip()
        if clean.startswith(("问：", "问:", "?", "？")):
            q = clean.split("：", 1)[-1].split(":", 1)[-1].lstrip("?？ ")
            ans = qa.answer(q)
            self.push("问：" + q + chr(10) + chr(10) + ans, "qa/template", [], key="text",
                      title=f"规则问答 · {self.st.clock()}", keep_choices=True)
            return True

        it = understand.parse(clean)
        mapping = {
            "move": {"kind": "move", "target": it.target},
            "look": {"kind": "look", "target": it.target or self.st.location, "seconds": 5},
            "read": {"kind": "read", "page": it.target or "规则"},
            "wait": {"kind": "wait", "seconds": 30},
            "hide": {"kind": "hide"},
            "run": {"kind": "run"},
            "answer": {"kind": "answer", "question": clean, "text": it.arg},
            "sign": {"kind": "sign", "text": it.arg},
        }
        if it.kind not in mapping or (it.kind == "move" and not it.target):
            hint = ("本系统未识别该动作。可用写法：去狮虎山 / 看水母 / 翻手册 / 等 30 秒 / "
                    "反锁值班室 / 我什么都不知道 / 问：CP 60% 是什么阶段")
            self.push(hint, "hint", [], key="text", title=f"{self.st.clock()} · 输入未识别", keep_choices=True)
            return True

        self.cog.env.apply_dict(mapping[it.kind])
        text_out, lang, vs = self.narrate(mapping[it.kind])
        self.push(text_out, f"player/{lang}", vs, key="text")
        return True

    def step(self) -> bool:
        mb = jload(self.mail_path, {})
        pending = mb.get("pending")
        if not pending:
            return False
        if pending.get("text"):
            ok = self.handle_text(str(pending["text"]))
            mb["pending"] = None
            jsave(self.mail_path, mb)
            return ok
        key = str(pending.get("key", ""))
        act = self.action_for(key)
        if act:
            self.cog.env.apply_dict(act)
            source = "player"
        else:
            d = self.cog.step()
            act, source = {"kind": d.action}, d.source
        text, lang, vs = self.narrate(act)
        self.push(text, f"{source}/{lang}", vs, key=key)
        mb["pending"] = None
        jsave(self.mail_path, mb)
        return True

    def watch(self, interval: float = 1.0):
        print(f"[bridge] watching {self.mail_path}")
        while True:
            try:
                if self.step():
                    print(f"[bridge] advanced → {self.st.snapshot()} lang={self.use_model}")
            except Exception as e:
                print("[bridge] error:", e)
            time.sleep(interval)


def cli(a):
    b = Bridge(a.ui, a.state, a.model, a.q, a.seed)
    if getattr(a, "reset", False):
        b.reset()
        print("reset → 第 1 夜")
        return
    if a.watch:
        b.watch()
        return
    print("advanced" if b.step() else "no pending choice")
    print(json.dumps(b.st.snapshot(), ensure_ascii=False, indent=1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ui", required=True)
    ap.add_argument("--state", default=None)
    ap.add_argument("--watch", action="store_true")
    ap.add_argument("--reset", action="store_true")
    ap.add_argument("--model", action="store_true")
    ap.add_argument("--q", default="out/q_table.json")
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()
    cli(args)


if __name__ == "__main__":
    main()
