# SPDX-License-Identifier: Apache-2.0
# -*- coding: utf-8 -*-
"""事实闸门：语言层写出任何东西，都要先过这一关。

三类违规：
  1. 新数字 —— 不在「状态值」或「知识库数字短语」里的量值；
  2. 设定外实体 —— 知识库里不存在的动物、地点、术语；
  3. 自造状态 —— 不在四态（正常/黑夜/猩红/扭曲）内的状态名。

闸门是单向的：它可以删句子，不能改句子。
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import List, Set

from . import rules, world
from .state import GameState

KB_DIR = os.path.dirname(os.path.abspath(__file__))

FORBIDDEN_TERMS = {
    "猫头鹰", "虎妈妈", "狮子妈妈", "猴子", "猴群", "长颈鹿", "斑马", "企鹅",
    "反差值", "隐秘状态", "手册更新", "抓挠", "currentPage", "记录员",
    "陈思明", "2023", "2024", "2025", "墨绿色", "蔚蓝色",
}

FORBIDDEN_PATTERNS = [
    (r"[\u4e00-\u9fa5]{1,3}妈妈", "知识库外的亲子称谓"),
    (r"第五?[一二三四五六七八九十]?种状态", "自造状态名"),
]

STATE_NAMES = {"正常状态", "黑夜状态", "猩红状态", "扭曲状态", "空置状态", "异常状态", "封锁状态"}
UNIT = r"(m/s|厘米|米|℃|Hz|秒|分钟|小时|次|个|只|枚|层|台|%|分|月|日|点|号)"

# 允许出现的数字短语（数字 + 单位），从知识库文本里自动抽取
_PHRASES: Set[tuple] | None = None


def _string_literals(src: str):
    for m in re.finditer('"([^"\\n]*)"|\'([^\'\\n]*)\'', src):
        yield m.group(1) or m.group(2) or ""


def kb_phrases() -> Set[tuple]:
    global _PHRASES
    if _PHRASES is not None:
        return _PHRASES
    out: Set[tuple] = set()
    for name in ("rules.py", "narrator.py"):
        try:
            with open(os.path.join(KB_DIR, name), "r", encoding="utf-8") as f:
                src = f.read()
        except OSError:
            continue
        for lit in _string_literals(src):
            for m in re.finditer(r"(\d+(?:\.\d+)?)\s*" + UNIT, lit):
                out.add((m.group(1), m.group(2)))
    out |= {("0", "%"), ("1", "%"), ("5", "%"), ("2", "%"), ("3", "%"),
            ("10", "%"), ("20", "%"), ("30", "%"), ("8", "%"), ("15", "%"),
            ("30", "秒"), ("5", "秒"), ("3", "秒"), ("15", "秒"), ("60", "秒")}
    _PHRASES = out
    return out


@dataclass
class Violation:
    kind: str
    detail: str
    sentence: str

    def __str__(self) -> str:
        return f"[{self.kind}] {self.detail} ← {self.sentence[:40]}"


def state_numbers(st: GameState) -> Set[str]:
    hh, mm = st.clock().split(":")
    n = {hh, mm, str(int(hh)), str(int(mm)), str(st.night)}
    n |= {f"{st.cp:.0f}", f"{st.cp:.1f}"}
    n |= {str(st.abnormal_count())}
    if st.flags.get("_checkin_count"):
        n.add(str(st.flags["_checkin_count"]))
    return n


def _numbers_ok(sent: str, allowed: Set[str]) -> List[str]:
    """返回句中不被允许的数字。"""
    bad = []
    phrases = kb_phrases()
    for m in re.finditer(r"(\d+(?:\.\d+)?)\s*" + UNIT + "?", sent):
        num, unit = m.group(1), m.group(2)
        if num in allowed:
            continue
        if unit and (num, unit) in phrases:
            continue
        bad.append(num)
    # 没有匹配到的裸数字（如 1.28、75/97）
    for num in re.findall(r"\d+(?:\.\d+)?", sent):
        if num not in allowed and num not in bad:
            if not re.search(num + r"\s*" + UNIT, sent):
                bad.append(num)
    return sorted(set(bad))


def check(text: str, st: GameState) -> List[Violation]:
    allowed = state_numbers(st)
    out: List[Violation] = []
    for sent in re.split(r"(?<=[。！？\n])", text):
        if not sent.strip():
            continue
        for num in _numbers_ok(sent, allowed):
            out.append(Violation("新数字", num, sent))
        for term in world.unknown_terms(sent):
            out.append(Violation("设定外实体", term, sent))
        for pat, why in FORBIDDEN_PATTERNS:
            if re.search(pat, sent):
                out.append(Violation("违规表述", why, sent))
        for name in re.findall(r"[\u4e00-\u9fa5]{2,4}状态", sent):
            if name in STATE_NAMES or any(name.endswith(x) for x in STATE_NAMES):
                continue
            out.append(Violation("自造状态", name, sent))
    return out


def sanitize(text: str, st: GameState, min_ratio: float = 0.5) -> tuple[str | None, List[Violation]]:
    """删掉违规句子；剩下不足一半则判为不可用（调用方回退模板）。"""
    vs = check(text, st)
    if not vs:
        return text, []
    bad = {v.sentence for v in vs}
    kept = [s for s in re.split(r"(?<=[。！？\n])", text) if s not in bad]
    result = "".join(kept).strip()
    total = max(1, len(re.findall(r"[。！？\n]", text)))
    if len(result) < 40 or len(re.findall(r"[。！？\n]", result)) / total < min_ratio:
        return None, vs
    return result, vs
