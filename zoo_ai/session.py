# SPDX-License-Identifier: Apache-2.0
# -*- coding: utf-8 -*-
"""游戏会话：符号层管事实，语言层管表述，语言层优先、模板兜底。"""
from __future__ import annotations

from typing import Dict, List, Optional

from . import endings, guard, narrator, rules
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

    def apply_effects(self, effects: dict):
        """模型提出的世界变化，由符号层校验后执行；非法项记录并丢弃。"""
        st = self.st
        ok, bad = [], []
        cp = effects.get("cp", 0)
        try:
            cp = max(-8.0, min(8.0, float(cp)))
        except Exception:
            cp = 0.0
        if cp:
            st.add_cp(cp, "模型叙事")
            ok.append(f"CP {cp:+.1f}")

        park = str(effects.get("anomaly") or "")
        if park:
            if park in rules.PARKS and park != "大象园区":
                st.parks[park].anomaly = "异常园区"
                st.parks[park].lock = "封锁园区"
                ok.append(f"{park}→异常")
            else:
                bad.append(f"anomaly:{park}")

        lock = str(effects.get("lock") or "")
        if lock:
            if lock in rules.PARKS:
                st.parks[lock].lock = "封锁园区"
                ok.append(f"{lock}→封锁")
            else:
                bad.append(f"lock:{lock}")

        scene = str(effects.get("scene") or "")
        if scene:
            ab = st.abnormal_count()
            allowed = (scene == "黑夜状态" or
                       (scene in ("猩红状态", "扭曲状态") and ab >= 3))
            if scene in rules.SCENES and allowed:
                st.scene = scene
                ok.append(f"场景→{scene}")
            else:
                bad.append(f"scene:{scene}")

        events = st.check_linkage()
        ok.extend(events)
        return ok, bad

    def candidates(self):
        """符号层给出可行且多样的候选，语言层只负责挑与措辞。"""
        st = self.st
        out = []
        parks = [p for p in rules.PARKS if p != st.location]
        parks.sort(key=lambda p: (p != "值班室" and not st.parks[p].abnormal))
        for p in parks[:2]:
            out.append({"label": f"前往{p}", "desc": f"{st.parks[p].lock} / {st.parks[p].anomaly}",
                        "act": {"kind": "move", "target": p}})
        if st.location != "值班室":
            out.append({"label": f"观察{st.location}", "desc": "看它现在在做什么",
                        "act": {"kind": "look", "target": st.location}})
        page = "猩红协议" if st.scene == "猩红状态" else "规则"
        out.append({"label": f"翻到「{page}」", "desc": "核对条文", "act": {"kind": "read", "page": page}})
        if st.abnormal_count() > 0:
            out.append({"label": "封锁异常园区", "desc": "相邻路段同步封锁",
                        "act": {"kind": "terminal", "cmd": "block_all"}})
        elif st.location == "值班室":
            out.append({"label": "反锁值班室", "desc": "等待状态结束", "act": {"kind": "hide"}})
        out.append({"label": "停下来听", "desc": "分辨声音的方向", "act": {"kind": "listen"}})
        return out[:5]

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
        elif kind == "listen":
            beat = "radio"
        elif kind == "free":
            beat = "free"
        else:
            beat = "arrive"
        lang = self.load_model()
        if kind == "free" and lang is not None and hasattr(lang, "free_narrate"):
            try:
                text = lang.free_narrate(self.st, str(action.get("text", "")))
                self.log.append(f"[{self.st.clock()}] free · {action.get('text','')[:20]}")
                cands = self.candidates()
                eff_ok, eff_bad = self.apply_effects({})
                return {"text": text, "source": "ollama", "choices": cands,
                        "status": self.st.snapshot(), "audit": [], "ending": None,
                        "manual": "", "notes": self.notes,
                        "effects_ok": eff_ok, "effects_bad": eff_bad}
            except Exception:
                pass
        pack = None
        if lang is not None and hasattr(lang, "act_pack"):
            try:
                pack = lang.act_pack(self.st, beat, self.st.location,
                                           free_text=str(action.get("text", "")))
            except Exception:
                pack = None
        if pack:
            text, source = pack["text"], pack["source"]
            model_choices = None
            manual = pack.get("manual", "")
            if manual:
                self.notes.append(manual)
        else:
            text, source = self.narrate(beat, self.st.location)
            model_choices = None
            manual = ""
            if lang is not None and hasattr(lang, "choices"):
                try:
                    model_choices = self._lang.choices(self.st)
                except Exception:
                    model_choices = None
        eff_ok, eff_bad = self.apply_effects((pack or {}).get("effects") or {})
        self._advance_night()
        self.log.append(f"[{self.st.clock()}] {action.get('kind')} {action.get('target','')} · {source}"
                        + (f" · 生效:{','.join(eff_ok)}" if eff_ok else "")
                        + (f" · 拒绝:{','.join(eff_bad)}" if eff_bad else ""))
        return {
            "text": text,
            "source": source,
            "choices": (model_choices if model_choices and len(model_choices) >= 1 else self.choices()),
            "manual": manual,
            "notes": self.notes,
            "effects_ok": eff_ok,
            "effects_bad": eff_bad,
            "status": self.st.snapshot(),
            "audit": turn.audit,
            "ending": turn.ending,
        }

    def labeled_choices(self, narration: str):
        cands = self.candidates()
        if self._lang is not None and hasattr(self._lang, "label_choices"):
            try:
                labels = self._lang.label_choices(self.st, narration, cands)
                if labels and all(labels):
                    for c, lab in zip(cands, labels):
                        c["label"] = lab
            except Exception:
                pass
        return cands

    def _advance_night(self):
        st = self.st
        if st.ending or st.t < 450:
            return
        st.dawn()
        if st.night >= 7:
            st.ending = endings.resolve(st) or "S3"
        else:
            self.host.start_night(st.night + 1)

    def manual(self) -> Dict[str, str]:
        return MANUAL

    def status(self) -> Dict:
        return self.st.snapshot()
