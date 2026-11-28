# SPDX-License-Identifier: Apache-2.0
# -*- coding: utf-8 -*-
"""行为主义层：不看规则书，只从奖惩里学。

与符号层的关系：
  * 符号层给「什么绝对不能做」（硬掩码：不进入封锁园区、异常>=3 必封锁）；
  * 行为层在允许的动作里，用 Q-learning 学「怎么做更可能活到 5:30」；
  * 连接层只负责把选定的动作说成人话。

训练信号：活过一夜 +1；死亡 -10；CP 上升按比例扣分；正确封锁 +0.3。
"""
from __future__ import annotations

import argparse
import json
import os
import random
from dataclasses import dataclass, field
from typing import Dict, List, Tuple

from . import rules
from .host import Host
from .state import GameState

ACTIONS = ["patrol", "block", "retreat", "hide", "observe", "read", "wait"]


@dataclass
class QAgent:
    alpha: float = 0.15
    gamma: float = 0.92
    eps: float = 0.2
    q: Dict[Tuple, List[float]] = field(default_factory=dict)

    def vec(self, st: GameState, step: int) -> Tuple:
        cp_bucket = min(5, int(st.cp // 20))
        ab = min(3, st.abnormal_count() // 2)
        here = st.location
        loc = "值班室" if here == "值班室" else ("异常" if st.parks[here].abnormal else "正常")
        return (st.night, st.scene, cp_bucket, ab, loc, min(3, step // 4))

    def values(self, key: Tuple) -> List[float]:
        if key not in self.q:
            self.q[key] = [0.0] * len(ACTIONS)
        return self.q[key]

    def act(self, key: Tuple, allowed: List[int], rng: random.Random) -> int:
        if rng.random() < self.eps:
            return rng.choice(allowed)
        vals = self.values(key)
        return max(allowed, key=lambda i: vals[i])

    def learn(self, s: Tuple, a: int, r: float, s2: Tuple, done: bool, allowed2: List[int]):
        vals = self.values(s)
        best = 0.0 if done else max(self.values(s2)[i] for i in allowed2)
        vals[a] += self.alpha * (r + self.gamma * best - vals[a])

    def save(self, path: str):
        data = {",".join(map(str, k)): v for k, v in self.q.items()}
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)

    def load(self, path: str):
        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f)
        self.q = {tuple(k.split(",")): v for k, v in raw.items()}
        self.q = {tuple(int(x) if x.lstrip("-").isdigit() else x for x in k): v
                  for k, v in self.q.items()}


class Env:
    """七夜模拟器：只暴露行为层需要的状态与奖惩。"""

    def __init__(self, seed: int = 0, steps_per_night: int = 5):
        self.rng = random.Random(seed)
        self.steps_per_night = steps_per_night
        self.reset()

    def reset(self):
        self.st = GameState(difficulty="普通")
        self.host = Host(self.st)
        self.host.start_night(1)
        self.step_in_night = 0
        self.done = False
        return self.st

    def allowed(self) -> List[int]:
        st = self.st
        out = [0, 5, 6]
        if st.abnormal_count() > 0:
            out.append(1)
        if st.location != "值班室":
            out.append(2)
        if st.location == "值班室" and st.scene in ("猩红状态", "扭曲状态"):
            out.append(3)
        if st.location != "值班室":
            out.append(4)
        return out

    def step(self, a: int):
        return self.apply_name(ACTIONS[a])

    def apply_dict(self, action: Dict):
        """玩家选择的动作：直接走主持引擎，再走同一套后果结算。"""
        before = self.st.cp
        self.host.act(action)
        return self._post(before, 0.0, action.get("kind", "move"))

    def apply_name(self, act: str, payload: Dict | None = None):
        st = self.st
        payload = payload or {}
        before = st.cp
        reward = 0.0

        if act == "patrol":
            normal = [p for p in rules.PARKS if not st.parks[p].abnormal]
            target = payload.get("target") or (self.rng.choice(normal) if normal else "值班室")
            self.host.act({"kind": "move", "target": target})
        elif act == "block":
            self.host.act({"kind": "terminal", "cmd": "block_all"})
            reward += 0.3
            for name, park in st.parks.items():
                if park.abnormal and self.rng.random() < 0.5:
                    park.anomaly = "正常园区"
                    park.lock = "开放园区"
                    reward += 0.2
        elif act == "retreat":
            self.host.act({"kind": "move", "target": "值班室"})
        elif act == "hide":
            self.host.act({"kind": "hide"})
            reward += 0.2 if st.scene in ("猩红状态", "扭曲状态") else -0.1
        elif act == "observe":
            here = st.location if st.location != "值班室" else "狮虎山"
            self.host.act({"kind": "look", "target": here, "seconds": 3})
        elif act == "read":
            self.host.act({"kind": "read", "page": "规则"})
        elif act == "move":
            self.host.act({"kind": "move", "target": payload.get("target", st.location)})
        else:
            self.host.act({"kind": "wait", "seconds": 30})

        return self._post(before, reward, act)

    def _post(self, before: float, reward: float, act: str):
        st = self.st
        here = st.location if st.location != "值班室" else None
        if here and st.parks[here].abnormal and act in ("observe", "wait"):
            st.add_cp(8, "在异常园区停留")
            if self.rng.random() < 0.12 and not st.ending:
                st.ending = "D1"
        if st.scene in ("猩红状态", "扭曲状态") and st.location != "值班室":
            st.add_cp(5, "猩红状态暴露")

        if st.night >= 2 and self.rng.random() < 0.18 + 0.04 * st.night:
            p = self.rng.choice(rules.PARKS)
            st.set_park(p, anomaly="异常园区")

        reward -= max(0.0, st.cp - before) / 10.0
        self.step_in_night += 1

        if st.ending:
            reward -= 10
            self.done = True
            return st, reward, self.done, {"ending": st.ending}

        if self.step_in_night >= self.steps_per_night:
            self.step_in_night = 0
            reward += 1.0
            if st.night >= 7:
                self.done = True
                if st.abnormal_count() == 0 and st.cp < 60:
                    st.ending = "E3"
                    reward += 5.0
                else:
                    st.ending = "S3"
                return st, reward, self.done, {"ending": st.ending}
            self.host.start_night(st.night + 1)
            st.flags["cp_locked"] = False
        return st, reward, self.done, {}

def train(episodes: int = 600, seed: int = 3, out: str = "out/q_table.json") -> QAgent:
    rng = random.Random(seed)
    agent = QAgent()
    for ep in range(episodes):
        env = Env(seed=seed + ep)
        st = env.reset()
        key = agent.vec(st, 0)
        done = False
        while not done:
            allowed = env.allowed()
            a = agent.act(key, allowed, rng)
            st, r, done, _ = env.step(a)
            key2 = agent.vec(st, env.step_in_night)
            allowed2 = env.allowed()
            agent.learn(key, a, r, key2, done, allowed2)
            key = key2
        agent.eps = max(0.02, agent.eps * 0.995)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    agent.save(out)
    return agent


def evaluate(agent: QAgent | None, episodes: int = 200, seed: int = 99) -> dict:
    """规则策略 vs 学习策略：都受同一套符号硬约束。"""
    rng = random.Random(seed)
    stats = {"random": {"survive": 0, "cp": [], "endings": {}},
             "rule": {"survive": 0, "cp": [], "endings": {}},
             "learned": {"survive": 0, "cp": [], "endings": {}}}
    for mode in ("random", "rule", "learned"):
        for ep in range(episodes):
            env = Env(seed=seed + ep)
            st = env.reset()
            key = agent.vec(st, 0) if agent else None
            done = False
            while not done:
                allowed = env.allowed()
                if mode == "random":
                    a = rng.choice(allowed)
                elif mode == "rule":
                    a = rule_action(env, allowed)
                else:
                    a = agent.act(key, allowed, rng) if agent else 0
                st, r, done, info = env.step(a)
                if agent:
                    key = agent.vec(st, env.step_in_night)
            ended = st.ending or "S3"
            stats[mode]["endings"][ended] = stats[mode]["endings"].get(ended, 0) + 1
            if ended.startswith("S") or ended.startswith("E"):
                stats[mode]["survive"] += 1
            stats[mode]["cp"].append(st.cp)
    for mode in stats:
        cps = stats[mode]["cp"]
        stats[mode]["cp"] = round(sum(cps) / len(cps), 1)
        stats[mode]["survive_rate"] = round(stats[mode]["survive"] / episodes, 2)
    return stats


def rule_action(env: Env, allowed: List[int]) -> int:
    st = env.st
    if st.scene in ("猩红状态", "扭曲状态") and 3 in allowed:
        return 3
    if st.abnormal_count() >= 3 and 1 in allowed:
        return 1
    if st.location != "值班室" and st.parks[st.location].abnormal and 2 in allowed:
        return 2
    if st.abnormal_count() > 0 and 1 in allowed:
        return 1
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--train", type=int, default=600)
    ap.add_argument("--eval", type=int, default=200)
    ap.add_argument("--out", default="out/q_table.json")
    args = ap.parse_args()

    agent = train(args.train, out=args.out)
    stats = evaluate(agent, args.eval)
    print(json.dumps({"q_states": len(agent.q), "eval": stats}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
