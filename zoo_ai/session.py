# SPDX-License-Identifier: Apache-2.0
# -*- coding: utf-8 -*-
"""游戏会话：符号层管事实，语言层管表述，语言层优先、模板兜底。"""
from __future__ import annotations

from typing import Dict, List, Optional

from . import guard, narrator, rules
from .host import Host, MANUAL
from .state import GameState


class GameSession:
    def __init__(self, use_model: bool = True, adapter: str | None = None):
        self.use_model = use_model
        self.adapter = adapter
        self._lang = None
        self._lang_failed = False
        self.reset()

    # ---------- 生命周期 ----------
    def reset(self):
        self.st = GameState()
        self.host = Host(self.st)
        self.host.start_night(1)
        self.log: List[str] = []
        self.notes: List[str] = []

    # ---------- 语言层 ----------
    def load_model(self):
        if not self.use_model or self._lang_failed:
            return None
        # 1) 优先 Ollama / llama.cpp（GGUF，GPU，8 秒级）
        if self._lang is None:
            try:
                from .ollama_backend import OllamaNarrator
                o = OllamaNarrator()
                if o.available():
                    self._lang = o
                    return o
            except Exception:
                pass
        from .language import ADAPTER
        if self.adapter is None and ADAPTER is None:
            self._lang_failed = True
            return None
        if self._lang is None:
            try:
                from .language import ADAPTER, Language
                self._lang = Language(self.adapter or ADAPTER, quantize=True)
                self._lang.load()
            except Exception:
                self._lang_failed = True
                self._lang = None
        return self._lang

    def narrate(self, beat: str, where: str | None = None) -> tuple[str, str]:
        if self.use_model:
            lang = self.load_model()
            if lang:
                try:
                    r = lang.narrate(self.st, beat, where)
                    if r.text:
                        return r.text, r.source
                except Exception:
                    pass
        text = narrator.compose(self.st, beat, where)
        clean, _ = guard.sanitize(text, self.st)
        return (clean or f"记录时间 {self.st.clock()}。本系统记录完毕。"), "template"

    # ---------- 选项 ----------
    def choices(self) -> List[Dict]:
        st = self.st
        out: List[Dict] = []
        parks = [p for p in rules.PARKS if p != st.location]
        parks.sort(key=lambda p: not st.parks[p].abnormal)
        for p in parks[:3]:
            park = st.parks[p]
            out.append({"label": f"前往{p}", "desc": f"{park.lock} / {park.anomaly}",
                        "act": {"kind": "move", "target": p}})
        if st.abnormal_count() > 0:
            out.append({"label": "封锁异常园区", "desc": "相邻路段同步封锁",
                        "act": {"kind": "terminal", "cmd": "block_all"}})
        elif st.location == "值班室":
            out.append({"label": "反锁值班室", "desc": "等待状态结束",
                        "act": {"kind": "hide"}})
        else:
            out.append({"label": "翻手册", "desc": "核对规则",
                        "act": {"kind": "read", "page": "规则"}})
        return out[:4]

    # ---------- 动作 ----------
    def act(self, action: Dict) -> Dict:
        before = self.st.location
        turn = self.host.act(action)
        kind = action.get("kind")
        if kind == "move":
            beat = "checkin" if self.st.night == 1 else "arrive"
        elif kind == "look":
            beat = "look"
        elif kind == "read":
            beat = "read"
        elif kind == "hide":
            beat = "hide"
        else:
            beat = "arrive"
        pack = None
        if self.use_model and self._lang is not None and hasattr(self._lang, "act_pack"):
            try:
                pack = self._lang.act_pack(self.st, beat, self.st.location)
            except Exception:
                pack = None
        if pack:
            text, source = pack["text"], pack["source"]
            model_choices = pack.get("choices")
            manual = pack.get("manual", "")
            if manual:
                self.notes.append(manual)
        else:
            text, source = self.narrate(beat, self.st.location)
            model_choices = None
            manual = ""
            if self.use_model and self._lang is not None and hasattr(self._lang, "choices"):
                try:
                    model_choices = self._lang.choices(self.st)
                except Exception:
                    model_choices = None
        self.log.append(f"[{self.st.clock()}] {action.get('kind')} {action.get('target','')} · {source}")
        return {
            "text": text,
            "source": source,
            "choices": model_choices or self.choices(),
            "manual": manual,
            "notes": self.notes,
            "status": self.st.snapshot(),
            "audit": turn.audit,
            "ending": turn.ending,
        }

    def manual(self) -> Dict[str, str]:
        return MANUAL

    def status(self) -> Dict:
        return self.st.snapshot()
