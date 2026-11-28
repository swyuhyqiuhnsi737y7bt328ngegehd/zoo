# SPDX-License-Identifier: Apache-2.0
# -*- coding: utf-8 -*-
"""仲裁器：多个模块各自提议一句话，按「合规 > 信息 > 风险提示 > 文采」择优。

参照 pybot 的结构：模块不认识彼此，仲裁器不认识世界，只认分数。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List

from .state import GameState


@dataclass
class Candidate:
    text: str
    source: str
    compliance: float = 1.0   # 是否违反规则（1 合规 / 0 违规）
    info: float = 0.0         # 是否提供了新信息
    risk: float = 0.0         # 是否提示了风险
    style: float = 1.0        # 文风契合

    def score(self) -> float:
        return self.compliance * 3 + self.info * 2 + self.risk * 1.5 + self.style


def rule_module(st: GameState) -> List[Candidate]:
    out = []
    ab = [n for n, p in st.parks.items() if p.abnormal]
    if ab:
        out.append(Candidate(
            f"系统提示：{('、'.join(ab))}处于异常状态。相邻路段必须保持封锁。",
            "rule", info=1.0, risk=0.6))
    if st.scene == "猩红状态":
        out.append(Candidate(
            "系统提示：猩红状态生效。不要看月亮、反光面、水；前往最近的封锁园区值班室并反锁。",
            "rule", info=1.0, risk=1.0))
    return out


def warning_module(st: GameState) -> List[Candidate]:
    out = []
    if st.cp >= 61:
        out.append(Candidate("（本系统记录：巡逻员认知污染度过高，建议减少与反光面的接触。）",
                             "warn", info=0.5, risk=1.0, style=0.9))
    if st.cp >= 81:
        out.append(Candidate("（本段文字的作者一栏是空的。）", "warn", info=0.3, risk=1.0, style=1.0))
    return out


def arbiter(cands: List[Candidate], st: GameState) -> Candidate:
    if not cands:
        return Candidate("本系统未识别该动作。", "fallback")
    # 违规候选直接出局；其余按分数排序，同分取信息量大的
    valid = [c for c in cands if c.compliance >= 1.0] or cands
    return max(valid, key=lambda c: (c.score(), len(c.text)))
