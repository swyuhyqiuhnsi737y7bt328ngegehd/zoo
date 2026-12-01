# SPDX-License-Identifier: Apache-2.0
# -*- coding: utf-8 -*-
"""Ollama / llama.cpp 后端：GGUF 模型，GPU 推理，约 8 秒一条长记录。"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass

from . import guard, narrator

HOST = "http://127.0.0.1:11434"
MODEL = "nightwatch"

SYSTEM = ("你是「守夜人」，动物园收容矩阵的夜间巡逻系统。"
          "文风：临床、克制、允许出现上一任巡逻员的手写人声。"
          "硬约束：只用简体中文；只使用用户给出的数字；"
          "不新增任何量值、动物、地点、状态名；不改写规则。")


def _dedupe(text: str) -> str:
    """去掉重复的行与重复的句子，保留首次出现。"""
    lines = [x.strip() for x in text.split(chr(10)) if x.strip()]
    seen_lines, seen_sent, out = set(), set(), []
    for line in lines:
        if line in seen_lines:
            continue
        seen_lines.add(line)
        kept = []
        for sent in line.split("。"):
            s = sent.strip()
            if not s:
                continue
            # 短句重复是节奏（“你没有停。”），只清理长句的复制式重复
            if len(s) >= 12 and s in seen_sent:
                continue
            if len(s) >= 12:
                seen_sent.add(s)
            kept.append(s)
        if kept:
            out.append("。".join(kept) + "。")
    return (chr(10) + chr(10)).join(out)


BRIDGES = ("下一站", "路线继续", "十二分钟后", "又过了十分钟", "十分钟后")
PARK_WORDS = {
    "狮虎山": ("虎", "狮", "猫科"),
    "灵长馆": ("黑猩猩", "猩猩"),
    "爬行馆": ("管道", "蟒", "鳞片", "热成像"),
    "海洋馆": ("水母", "海豚", "蓝光"),
    "百鸟园": ("鸟", "乌鸦"),
    "大象园区": ("大象", "镜子", "锁链", "贴纸"),
}


def _scope_filter(text: str, where: str) -> str:
    """硬性去掉提到其他园区/换站的段落——模型不听话时由这一层兜底。"""
    from . import rules
    others = [p for p in rules.PARKS if p != where]
    keep = []
    for para in text.split(chr(10) + chr(10)):
        p = para.strip()
        if not p:
            continue
        if any(o in p for o in others):
            continue
        foreign = []
        for name, words in PARK_WORDS.items():
            if name != where:
                foreign.extend(words)
        if any(w in p for w in foreign):
            continue
        if any(p.startswith(b) or p == b + "。" for b in BRIDGES):
            continue
        keep.append(p)
    return (chr(10) + chr(10)).join(keep)


def _validate_choices(items, st, n=4):
    from . import rules
    out, seen = [], set()
    kinds = {"move", "look", "read", "hide", "wait", "terminal"}
    for it in (items or []):
        if not isinstance(it, dict):
            continue
        kind = str(it.get("kind", "")).strip()
        target = str(it.get("target", "")).strip()
        label = str(it.get("label", "")).strip()
        for sep in ("。", "；", "，"):
            label = label.split(sep)[0]
        label = label[:14]
        if kind not in kinds or not label:
            continue
        if kind in ("move", "look") and target not in list(rules.PARKS) + ["值班室"]:
            continue
        if kind == "move" and target == st.location:
            continue
        if kind == "read" and target not in ("规则", "打卡点", "签名栏", "猩红协议", "附条"):
            target = "规则"
        sig = (kind, target) if kind in ("move", "look") else (kind, "")
        if sig in seen:
            continue
        seen.add(sig)
        if kind in ("move", "look"):
            desc = (f"{st.parks[target].lock} / {st.parks[target].anomaly}"
                    if target in st.parks else "值班室")
            act = {"kind": kind, "target": target}
        elif kind == "read":
            desc = "核对规则"; act = {"kind": "read", "page": target or "规则"}
        elif kind == "hide":
            desc = "等待状态结束"; act = {"kind": "hide"}
        elif kind == "terminal":
            desc = "相邻路段同步封锁"; act = {"kind": "terminal", "cmd": "block_all"}
        elif kind == "listen":
            desc = "停下来听"; act = {"kind": "listen"}
        else:
            desc = "停留三十秒"; act = {"kind": "wait", "seconds": 30}
        out.append({"label": label, "desc": desc, "act": act})
        if len(out) >= n:
            break
    return out or None


@dataclass
class Result:
    text: str
    source: str
    violations: list


class OllamaNarrator:
    def __init__(self, model: str = MODEL, host: str = HOST):
        self.model = model
        self.host = host.rstrip("/")

    def available(self) -> bool:
        try:
            with urllib.request.urlopen(self.host + "/api/tags", timeout=1.5) as r:
                data = json.load(r)
            names = [m.get("name", "") for m in data.get("models", [])]
            return any(n.split(":")[0] == self.model for n in names)
        except Exception:
            return False

    def act_pack(self, st, beat: str = "arrive", where: str | None = None, n: int = 4,
                 free_text: str = ""):
        """v7：一次 JSON 调用完成叙事 + 选项 + 批注 + effects，不做符号层改写。"""
        from . import rules
        NL = chr(10)
        here = where or st.location
        parks = "、".join(f"{p}({st.parks[p].lock}/{st.parks[p].anomaly})" for p in rules.PARKS)
        prompt = (f"状态：第{st.night}夜 / {st.clock()} / {st.scene} / CP {st.cp:.0f}% / 位置：{here}。" + NL
                  + f"园区：{parks}。" + NL
                  + (f"玩家输入：「{free_text[:60]}」。以巡逻系统的记录体回应，不要跳出设定。"
                     if free_text else f"动作：到达{here}，把到达和第一眼观察写在同一段记录里。") + NL
                  + f"只写 {here}，300–500 字；严禁提到其他园区。" + NL
                  + "输出 JSON：narration（正文）、choices（4 个行动，每项 label/kind/target）、"
                  + "manual（手册批注，可为空）、effects（cp/anomaly/lock/scene，可为空）。")
        body = {"model": self.model, "stream": False, "format": "json",
                "messages": [{"role": "system", "content": SYSTEM},
                             {"role": "user", "content": prompt}],
                "options": {"temperature": 0.8, "top_p": 0.9, "num_predict": 900,
                            "repeat_penalty": 1.2, "repeat_last_n": 512}}
        req = urllib.request.Request(self.host + "/api/chat",
                                     data=json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                raw = (json.load(r).get("message") or {}).get("content", "")
            data = json.loads(raw)
        except Exception:
            res = self.narrate(st, beat, where)
            return {"text": res.text, "source": res.source, "violations": res.violations,
                    "choices": None, "manual": "", "effects": {}}

        narration = str(data.get("narration", "")).strip()
        clean, vs = guard.sanitize(narration, st) if narration else (None, [])
        return {"text": clean or narrator.compose(st, beat, here),
                "source": "ollama" if clean else "template",
                "violations": [str(v) for v in vs],
                "choices": _validate_choices(data.get("choices"), st, n),
                "manual": str(data.get("manual", "")).strip()[:80],
                "effects": data.get("effects") if isinstance(data.get("effects"), dict) else {}}

    def free_narrate(self, st, text: str) -> str:
        """自由输入的短回应：只写一到两句，不提系统参数。"""
        NL = chr(10)
        prompt = (f"状态：第{st.night}夜 / {st.clock()} / {st.scene} / 位置：{st.location}。" + NL
                  + f"玩家输入：{text[:60]}。" + NL
                  + "以巡逻系统的记录体写 20–60 字、一到两句话的回应；不要提到 CP、夜次、系统状态、巡逻路径；"
                  + "不要跳出设定，不要重复。")
        body = {"model": self.model, "stream": False,
                "messages": [{"role": "system", "content": SYSTEM.replace("只输出 JSON。", "")},
                             {"role": "user", "content": prompt}],
                "options": {"temperature": 0.7, "top_p": 0.9, "num_predict": 160,
                            "repeat_penalty": 1.3, "repeat_last_n": 256}}
        req = urllib.request.Request(self.host + "/api/chat",
                                     data=json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                raw = (json.load(r).get("message") or {}).get("content", "")
        except Exception:
            raw = ""
        clean, _ = guard.sanitize(raw, st)
        out = _dedupe(clean or "")
        bad = ("CP", "记录在", "巡逻路径", "第1夜", "第2夜", "第3夜", "第4夜", "第5夜", "第6夜", "第7夜")
        if not out or len(out) > 260 or any(m in out for m in bad):
            return narrator.compose(st, "look", st.location)
        return out

    def label_choices(self, st, narration: str, cands):
        """只让模型改写标签，不改变动作本身。"""
        NL = chr(10)
        lines = [f"{i}. {c['label']}（{c['act']['kind']}）" for i, c in enumerate(cands)]
        prompt = (f"状态：第{st.night}夜 {st.clock()} {st.scene}，位置 {st.location}。" + NL
                  + f"刚生成的记录：{narration[:140]}" + NL
                  + "候选行动：" + NL + NL.join(lines) + NL
                  + f'把它们改写成更贴合当前氛围的短标签（≤10字，不改变动作），输出 JSON 数组，必须包含全部 {len(cands)} 个元素，每个形如 {{"i":序号,"label":"标签"}}，不要只给一个。')
        body = {"model": self.model, "stream": False, "format": "json",
                "messages": [{"role": "system", "content": "你只输出 JSON。"},
                             {"role": "user", "content": prompt}],
                "options": {"temperature": 0.6, "num_predict": 200}}
        req = urllib.request.Request(self.host + "/api/chat",
                                     data=json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.loads((json.load(r).get("message") or {}).get("content", ""))
            if isinstance(data, dict):
                data = data.get("items") or [data]
            labels = [""] * len(cands)
            for item in data:
                i = int(item.get("i", -1))
                if 0 <= i < len(cands):
                    labels[i] = str(item.get("label", "")).strip()[:10]
            return labels if any(labels) else None
        except Exception:
            return None

    def choices(self, st, n: int = 4):
        """让模型提议行动，符号层负责校验；不合格返回 None 由调用方回退。"""
        from . import rules
        parks = "、".join(f"{p}({st.parks[p].lock}/{st.parks[p].anomaly})" for p in rules.PARKS)
        prompt = (f"当前：第{st.night}夜 {st.clock()} {st.scene}，CP {st.cp:.0f}%，位置 {st.location}。" + chr(10)
                  + f"园区：{parks}。" + chr(10)
                  + f"给出 {n} 个互不相同的可行行动（不要重复 kind+target），只输出 JSON 数组，每项："
                  + '{"label":"短标签","kind":"move|look|read|hide|wait|terminal","target":"园区或页面"}' + "。"
                  + "kind 只能是给定枚举；move/look 的 target 必须是上面六个园区或值班室；不要解释。")
        body = {"model": self.model, "stream": False,
                "messages": [{"role": "system", "content": "你是选项生成器，只输出 JSON，不要任何解释。"},
                             {"role": "user", "content": prompt}],
                "options": {"temperature": 0.4, "top_p": 0.9, "num_predict": 240}}
        req = urllib.request.Request(self.host + "/api/chat",
                                     data=json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                text = (json.load(r).get("message") or {}).get("content", "")
            start, end = text.find("["), text.rfind("]")
            items = json.loads(text[start:end + 1])
        except Exception:
            return None

        out = []
        seen = set()
        kinds = {"move", "look", "read", "hide", "wait", "terminal", "listen"}
        for it in items:
            if not isinstance(it, dict):
                continue
            kind = str(it.get("kind", "")).strip()
            target = str(it.get("target", "")).strip()
            label = str(it.get("label", "")).strip()
            for sep in ("。", "；", "，"):
                label = label.split(sep)[0]
            label = label[:14]
            if kind not in kinds or not label:
                continue
            if kind in ("move", "look"):
                if target not in list(rules.PARKS) + ["值班室"]:
                    continue
                desc = (f"{st.parks[target].lock} / {st.parks[target].anomaly}"
                        if target in st.parks else "值班室")
                act = {"kind": kind, "target": target}
            elif kind == "read":
                act = {"kind": "read", "page": target or "规则"}
                desc = "核对规则"
            elif kind == "hide":
                act = {"kind": "hide"}
                desc = "等待状态结束"
            elif kind == "terminal":
                act = {"kind": "terminal", "cmd": "block_all"}
                desc = "相邻路段同步封锁"
            else:
                act = {"kind": "wait", "seconds": 30}
                desc = "停留三十秒"
            sig = (act.get("kind"), act.get("target") or act.get("page") or "")
            if sig in seen:
                continue
            seen.add(sig)
            out.append({"label": label, "desc": desc, "act": act})
            if len(out) >= n:
                break
        return out or None

    def narrate(self, st, beat: str = "arrive", where: str | None = None) -> Result:
        NL = chr(10)
        here = where or st.location
        prompt = (f"状态：第{st.night}夜 / {st.clock()} / {st.scene} / CP {st.cp:.0f}% / 位置：{here}。" + NL
                  + "动作：" + {
                      "arrive": f"到达{here}，把到达和第一眼观察写在同一段记录里",
                      "checkin": f"在{here}打卡，并记录现场观察",
                      "look": f"停在{here}观察，不要写「到达」",
                      "read": f"在{here}翻手册，顺带记录现场",
                      "hide": f"在{here}反锁停留，记录门内的情况",
                  }.get(beat, f"在{here}行动") + "。" + NL
                  + f"只写 {here}，300–500 字。严禁提到其他任何园区，严禁写「下一站」「路线继续」「十二分钟后」。" + NL
                  + "只使用简体中文，不得出现繁体字；只允许使用上面给出的数字；"
                  + "不得新增任何量值、动物、地点或状态名。")
        body = {
            "model": self.model,
            "stream": False,
            "messages": [{"role": "system", "content": SYSTEM},
                         {"role": "user", "content": prompt}],
            "options": {"temperature": 0.7, "top_p": 0.9, "num_predict": 900},
        }
        req = urllib.request.Request(
            self.host + "/api/chat", data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                data = json.load(r)
            raw = (data.get("message") or {}).get("content", "")
        except Exception:
            raw = ""

        clean, vs = guard.sanitize(raw, st)
        if clean:
            return Result(clean, "ollama", [str(v) for v in vs])
        text = narrator.compose(st, beat, here)
        clean2, vs2 = guard.sanitize(text, st)
        return Result(clean2 or f"记录时间 {st.clock()}。本系统记录完毕。",
                      "template", [str(v) for v in vs2])
