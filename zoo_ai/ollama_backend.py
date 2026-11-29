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

    def narrate(self, st, beat: str = "arrive", where: str | None = None) -> Result:
        NL = chr(10)
        here = where or st.location
        prompt = (f"状态：第{st.night}夜 / {st.clock()} / {st.scene} / CP {st.cp:.0f}% / 位置：{here}。" + NL
                  + f"动作：{beat}。" + NL + "写一段 600–1000 字的巡逻记录，覆盖 5 个园区，分 5–7 段。" + NL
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
