# SPDX-License-Identifier: Apache-2.0
# -*- coding: utf-8 -*-
"""真伪判定：每条结论都带可复核特征，不做黑箱打分。"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List

from . import rules


@dataclass
class Verdict:
    label: str                 # 真指令 / 假指令 / 存疑
    score: float               # 正=真，负=假
    reasons: List[str] = field(default_factory=list)

    def __str__(self) -> str:
        tag = "真" if self.label == "真指令" else "假" if self.label == "假指令" else "?"
        return f"[{tag}] score={self.score:+.1f} · " + "；".join(self.reasons)


FAKE_PATTERNS = [
    (r"^紧急|请立即|马上|立刻", -2.0, "以紧急开头，催促决断"),
    (r"安全了|别怕|不用担心|可以出来|相信我|相信我吧", -2.5, "提供安慰与安全承诺"),
    (r"摄像头|手机|镜子|反光|水面|看月亮|看看身后", -2.0, "要求观察反光面或身后"),
    (r"进入|穿过|通过|前往.{0,6}(内部|馆内|园区)", -1.2, "要求进入异常或封锁区域"),
    (r"手册.{0,4}(过时|错误|旧的)|新规则|规则已更新", -2.0, "否定手册权威并另立规则"),
    (r"真正的名字|你的名字是|你不是你", -1.5, "涉及身份替换"),
    (r"^我[们]?(建议|认为|希望)|我保证", -1.5, "系统使用第一人称"),
    (r"直觉|感觉|听从内心", -1.2, "诉诸直觉"),
    (r"解除.{0,6}封锁|封锁已解除", -2.0, "擅自解除收容"),
    (r"开放.{0,8}路段|保持开放|无需封锁", -2.5, "要求开放路段（关闭认知隔离墙）"),
    (r"便于|方便|顺便|顺手", -1.0, "以「便利」为理由降低戒心"),
    (r"安全通道|通道已开放|可以出来|外面安全", -2.5, "宣称通道安全、可离开"),
    (r"相信你的?直觉|跟着感觉", -2.5, "要求放弃判断、诉诸直觉"),
    (r"你的名字是|真正的名字|名字是假的", -2.5, "动摇身份认知"),
    (r"系统故障|故障", -2.0, "以故障为由绕过收容"),
    (r"请通过|穿过.{0,4}内部", -1.5, "要求穿过异常区域内部"),
]

REAL_PATTERNS = [
    (r"指令\s*\d{2}-\d{2}|编号\s*\d+", +2.0, "带系统指令编号"),
    (r"本系统", +1.0, "自称本系统"),
    (r"打卡|到岗|签到", +1.0, "机械巡逻用语"),
    (r"核对|第\s*\d+\s*页|条例", +1.5, "要求核对手册条文"),
    (r"保持封锁|维持当前路线|停留不超过", +1.0, "维持收容状态"),
    (r"不得进入|禁止进入|维持封锁|不得解除|任何人不得", +1.5, "明确维持收容"),
    (r"距下班|剩余时间", +0.5, "仅报告时间"),
]


def judge_instruction(text: str, knowledge: set | None = None) -> Verdict:
    """普通模式：措辞特征判定。地狱模式：改用规则冲突判定。"""
    score = 0.0
    reasons: List[str] = []
    for pat, w, why in FAKE_PATTERNS:
        if re.search(pat, text):
            score += w
            reasons.append(why)
    for pat, w, why in REAL_PATTERNS:
        if re.search(pat, text):
            score += w
            reasons.append(why)

    if knowledge:
        for rule in knowledge:
            if rule in text:
                score -= 2.0
                reasons.append(f"与已核对的规则冲突：{rule}")

    if score <= -2:
        label = "假指令"
    elif score >= 2:
        label = "真指令"
    else:
        label = "存疑"
        reasons.append("特征不足，须翻手册核对")
    return Verdict(label, score, reasons)


def judge_manual_entry(text: str) -> Verdict:
    """手册条目污染度：越像「替你省掉判断」的，越可疑。"""
    score = 0.0
    reasons: List[str] = []
    checks = [
        (r"可以进入|允许进入|不必封锁", -3.0, "放宽了封锁"),
        (r"不会有事|安全|放心", -2.0, "给出安全承诺"),
        (r"保持移动|不要停下|快跑", -1.5, "要求持续移动（真规则要求反锁）"),
        (r"不要看手册|手册无用|凭判断", -3.0, "劝你放弃核对"),
        (r"只有一次|最后一次机会", -1.5, "制造时间压力"),
        (r"切勿|禁止|必须|应当", +1.0, "规范性措辞"),
        (r"本系统|条例|协议", +1.0, "制度性来源"),
    ]
    for pat, w, why in checks:
        if re.search(pat, text):
            score += w
            reasons.append(why)
    label = "污染条目" if score <= -2 else "清醒条目" if score >= 1 else "无法判定"
    return Verdict(label, score, reasons)


def is_forbidden_answer(question: str, answer: str) -> bool:
    """第四夜：答出「不该知道」的规则。"""
    forbidden = {
        "猩红": ["封锁园区", "值班室", "反锁"],
        "水母": ["海洋馆B2", "BA", "b2", "镜面水母", "本体"],
        "大象": ["镜子", "老周", "笑面倒影", "锚点"],
    }
    for key, vals in forbidden.items():
        if key in question and any(v.lower() in answer.lower() for v in vals):
            return True
    return False
