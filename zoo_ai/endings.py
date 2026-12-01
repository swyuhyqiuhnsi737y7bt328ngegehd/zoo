# SPDX-License-Identifier: Apache-2.0
# -*- coding: utf-8 -*-
"""结局判定：把知识库里的 D1–D16 / S1–S4 / E1–E5 条件落成代码。"""
from __future__ import annotations
from . import rules
from .state import GameState


def resolve(st: GameState) -> str | None:
    f = st.flags
    cp = st.cp

    if cp >= 100:
        if st.difficulty == "地狱" and f.get("_writing_rule0"):
            return "D16"
        return "D15"
    if f.get("_exit_gate"):
        return "D14"
    if f.get("_b2_fall"):
        return "D9"
    if st.scene == "扭曲状态" and f.get("_b2_entered"):
        return "D13"
    if f.get("_mirror_touched"):
        return "D4"
    if f.get("_elephant_dwell", 0) >= 60:
        return "D5"
    if f.get("_chimp_face"):
        return "D6"
    if f.get("_vent_caught"):
        return "D1"
    if f.get("_reflective_crimson"):
        return "D7"
    if len(f.get("_signs", [])) > 3:
        return "D8"
    if f.get("_asked_laozhou") and cp >= 50:
        return "D10"
    if f.get("_answered_daughter"):
        return "D11"
    if f.get("_protocol7"):
        return "D12"
    if f.get("_name_gone"):
        return "D3"

    # 状态结局
    anchors = f.get("_anchors", [])
    if len(anchors) >= 7 and f.get("_rewrote_name"):
        return "S1"
    if f.get("_monitor_mode"):
        return "S2"
    if st.scene == "扭曲状态" and f.get("_survived_dawn"):
        return "S4"
    if st.night >= 7 and not f.get("_route"):
        return "S3"

    # 最终结局
    if f.get("_destroyed"):
        if not f.get("_signature_seen"):
            return "E3"
        if f.get("_saw_all_echoes"):
            return "E1"
        return "E3"
    if f.get("_route") == "B" and len(anchors) >= 7:
        return "E2"
    if f.get("_route") == "A" and f.get("_cancelled_destroy"):
        return "E2"
    if cp >= 90 and f.get("_gazed_jellyfish_10s"):
        return "E4"
    if f.get("_e5_ready"):
        return "E5"
    return None


def describe(code: str) -> str:
    return rules.ENDINGS.get(code, "")
