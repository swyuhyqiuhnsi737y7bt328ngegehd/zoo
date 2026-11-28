# SPDX-License-Identifier: Apache-2.0
# -*- coding: utf-8 -*-
"""唯一真值：夜次、时刻、CP、场景、园区、路段、旗标、结局。"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional

from . import rules

START = 22 * 60          # 22:00
DAWN = 5 * 60 + 30       # 5:30（相对 22:00 的 450 分钟）
END = 6 * 60 + 30        # 6:30 下班
DURATION = (END - START) % (24 * 60)   # 一个夜班 510 分钟


def clock_str(t: int) -> str:
    m = (START + t) % (24 * 60)
    return f"{m // 60:02d}:{m % 60:02d}"


@dataclass
class ParkState:
    lock: str = "开放园区"        # 开放园区 / 封锁园区
    anomaly: str = "正常园区"      # 正常园区 / 异常园区
    dwell: int = 0               # 连续停留分钟
    road: str = "开放路段"        # 该园区相邻路段

    @property
    def abnormal(self) -> bool:
        return self.anomaly == "异常园区"

    @property
    def locked(self) -> bool:
        return self.lock == "封锁园区"


@dataclass
class GameState:
    difficulty: str = "普通"
    night: int = 1
    t: int = 0
    cp: float = 0.0
    scene: str = "黑夜状态"
    location: str = "值班室"
    parks: Dict[str, ParkState] = field(default_factory=dict)
    flags: Dict[str, object] = field(default_factory=dict)
    log: List[str] = field(default_factory=list)
    ending: Optional[str] = None

    def __post_init__(self):
        if not self.parks:
            self.parks = {p: ParkState() for p in rules.PARKS}
            self.parks["大象园区"].lock = "封锁园区"
            self.parks["大象园区"].road = "封锁路段"

    # ---------- 基础 ----------
    @property
    def d(self) -> dict:
        return rules.DIFFICULTY[self.difficulty]

    def stage(self) -> str:
        if self.difficulty == "地狱":
            return "（不可测）"
        for lo, hi, name in rules.STAGES:
            if lo <= self.cp <= hi:
                return name
        return "转化"

    def abnormal_count(self) -> int:
        return sum(1 for p in self.parks.values() if p.abnormal)

    def clock(self) -> str:
        return clock_str(self.t)

    # ---------- CP ----------
    def add_cp(self, raw: float, reason: str = "") -> float:
        if self.flags.get("cp_locked"):
            self.log.append(f"[CP锁定] {reason or '第一夜'} → 0")
            return 0.0
        d = self.d
        delta = raw * d["mul"]
        if raw > 0:
            self.cp = min(d["cap"], self.cp + delta)
        else:
            if d["decay"] == "full":
                self.cp = max(0.0, self.cp + delta * d["mul"])
            elif d["decay"] == "half":
                self.cp = max(0.0, self.cp + delta * d["mul"] * 0.5)
            else:
                delta = 0.0
        self.log.append(f"[CP] {reason or ''} {raw:+.1f} → 实际 {delta:+.2f} → {self.cp:.1f}%")
        self.check_death()
        return delta

    def check_death(self) -> Optional[str]:
        if self.cp >= 100 and self.ending is None:
            self.ending = "D15"
        return self.ending

    # ---------- 时间 ----------
    def tick(self, minutes: int = 1) -> List[str]:
        events = []
        for _ in range(max(0, minutes)):
            if self.ending:
                break
            self.t = min(self.t + 1, DURATION)
            if self.scene == "扭曲状态":
                self.add_cp(rules.CP_GAIN["twisted_per_sec"] * 60,
                            "扭曲状态停留一分钟")
            for p in self.parks.values():
                p.dwell += 1
            if self.t == DAWN and not self.flags.get("_dawn_done"):
                self.flags["_dawn_done"] = True
                events.append(self.dawn())
        return events

    def dawn(self) -> str:
        order = ["扭曲状态", "猩红状态", "黑夜状态", "正常状态"]
        i = order.index(self.scene) if self.scene in order else 2
        self.scene = order[min(i + 1, 3)]
        self.flags["_force_crimson"] = False
        msg = f"5:30 黎明压制：场景回落至{self.scene}"
        self.log.append(msg)
        return msg

    # ---------- 园区 ----------
    def travel(self, target: str) -> int:
        """移动耗时：相邻 4 分钟，跨区 7 分钟，值班室 3 分钟。"""
        if target == self.location:
            return 0
        if self.location == "值班室" or target == "值班室":
            cost = 3
        elif target in rules.ADJ.get(self.location, []):
            cost = 4
        else:
            cost = 7
        self.location = target
        for p in self.parks.values():
            p.dwell = 0
        return cost

    def set_park(self, name: str, **kw) -> None:
        p = self.parks[name]
        for k, v in kw.items():
            setattr(p, k, v)
        self.check_linkage()

    def check_linkage(self) -> List[str]:
        events = []
        n = self.abnormal_count()
        if n >= 3 and self.scene in ("正常状态", "黑夜状态") and not self.flags.get("_force_crimson"):
            self.scene = "猩红状态"
            events.append("异常园区达到 3 个，认知防御过载：场景升为猩红状态")
        if n <= 2 and self.scene == "猩红状态" and not self.flags.get("_force_crimson"):
            self.scene = "黑夜状态"
            events.append("异常园区回落，猩红状态解除")
        self.log.extend(events)
        return events

    def block_roads(self) -> None:
        """异常园区的相邻路段必须封锁。"""
        for name, p in self.parks.items():
            p.road = "封锁路段" if p.abnormal else "开放路段"

    # ---------- 存档 ----------
    def snapshot(self) -> dict:
        return {
            "difficulty": self.difficulty,
            "night": self.night,
            "clock": self.clock(),
            "scene": self.scene,
            "cp": round(self.cp, 1),
            "stage": self.stage(),
            "location": self.location,
            "abnormal": [n for n, p in self.parks.items() if p.abnormal],
            "locked": [n for n, p in self.parks.items() if p.locked],
            "ending": self.ending,
        }

    def dump(self, path: str) -> None:
        data = asdict(self)
        data["parks"] = {k: asdict(v) for k, v in self.parks.items()}
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)

    @classmethod
    def load(cls, path: str) -> "GameState":
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        parks = {k: ParkState(**v) for k, v in data.pop("parks").items()}
        return cls(parks=parks, **data)
