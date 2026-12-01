# SPDX-License-Identifier: Apache-2.0
# -*- coding: utf-8 -*-
"""语言层：本地 LoRA 生成叙事，全部输出必须过 guard；不合格就回退模板。

用法：
    python -m zoo_ai.language --night 5 --cp 52 --scene 猩红状态 --where 狮虎山 --beat arrive
"""
from __future__ import annotations

import argparse
import os
import sys
from dataclasses import dataclass
from typing import List

import random

from . import guard, narrator, rules, world
from .state import GameState

BASE_MODEL = ("C:/Users/GZC/.cache/huggingface/hub/models--unsloth--Qwen2.5-1.5B-Instruct/"
              "snapshots/b2e27ed8774d78eb2ee474cfe99d2d3b5fae11e5")
def resolve_adapter():
    env = os.environ.get("ZOO_ADAPTER")
    if env and os.path.isdir(env):
        return env
    repo = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "out", "lora_v8_r32")
    if os.path.isdir(repo):
        return repo
    if getattr(sys, "frozen", False):
        base = os.path.dirname(sys.executable)
        for rel in ("models/lora_v6_21", "out/lora_v6_21", "lora_v8_r32"):
            p = os.path.join(base, rel)
            if os.path.isdir(p):
                return p
    return None


ADAPTER = resolve_adapter()

SYSTEM = ("你是「守夜人」，动物园收容矩阵的夜间巡逻系统。"
          "文风：临床、克制、允许出现上一任巡逻员的手写人声。"
          "硬约束：只使用用户给出的数字；不新增任何量值、动物、地点、状态名；"
          "不改写规则，不替巡逻员做决定。")


@dataclass
class Result:
    text: str
    source: str            # model / template
    violations: List[str]
    raw: str = ""


class Language:
    def __init__(self, base: str = BASE_MODEL, adapter: str | None = ADAPTER,
                 quantize: bool = False):
        self.adapter = adapter if adapter and os.path.isdir(adapter) else None
        self.base = base
        if self.adapter:
            # 适配器自带的基座路径优先，避免 1.5B/4B 混用导致形状不匹配
            try:
                import json as _json
                cfg = os.path.join(self.adapter, "adapter_config.json")
                b = _json.load(open(cfg, encoding="utf-8")).get("base_model_name_or_path")
                if b:
                    self.base = b
            except Exception:
                pass
        self.quantize = quantize
        self._model = None
        self._tok = None

    def load(self):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        self._tok = AutoTokenizer.from_pretrained(self.base, trust_remote_code=True)
        kwargs = dict(device_map="auto" if torch.cuda.is_available() else None,
                      trust_remote_code=True)
        if (self.quantize or "4B" in self.base or "7B" in self.base) and torch.cuda.is_available():
            from transformers import BitsAndBytesConfig
            kwargs["quantization_config"] = BitsAndBytesConfig(
                load_in_4bit=True, bnb_4bit_quant_type="nf4",
                bnb_4bit_compute_dtype=torch.bfloat16, bnb_4bit_use_double_quant=True)
            kwargs["torch_dtype"] = torch.bfloat16
        else:
            kwargs["torch_dtype"] = torch.float16
        self._model = AutoModelForCausalLM.from_pretrained(self.base, **kwargs)
        if self.adapter:
            from peft import PeftModel
            self._model = PeftModel.from_pretrained(self._model, self.adapter)
        self._model.eval()
        return self

    def generate(self, prompt: str, max_new_tokens: int = 1200, temperature: float = 0.7,
                 min_new_tokens: int = 0) -> str:
        if self._model is None:
            self.load()
        import torch

        msgs = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": prompt}]
        text = self._tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
        ids = self._tok(text, return_tensors="pt").to(self._model.device)
        with torch.no_grad():
            out = self._model.generate(**ids, max_new_tokens=max_new_tokens,
                                       min_new_tokens=min_new_tokens or None,
                                       do_sample=temperature > 0, temperature=temperature,
                                       top_p=0.9, repetition_penalty=1.15,
                                       no_repeat_ngram_size=4,
                                       pad_token_id=self._tok.eos_token_id)
        return self._tok.decode(out[0][ids["input_ids"].shape[1]:], skip_special_tokens=True).strip()

    def narrate(self, st: GameState, beat: str = "arrive", where: str | None = None,
                extra: str = "") -> Result:
        here = where or st.location
        NL = chr(10)
        rng = random.Random(f"{st.night}-{st.clock()}-{here}")
        nouns = list(world.PARK_ENTITIES.get(here, world.OBJECTS)) + rng.sample(world.OBJECTS, 5)
        prompt = (f"状态：第{st.night}夜 / {st.clock()} / {st.scene} / CP {st.cp:.0f}% / 位置：{here}。"
                  + NL + f"动作：{beat}。" + NL + "写一段 600–1000 字的巡逻记录，覆盖 5 个园区，分 5–7 段。" + NL
                  + "可用名词：" + "、".join(nouns) + "。" + NL
                  + "只允许使用上面给出的数字与可用名词；不得新增任何量值、动物、地点或状态名。")
        raw = self.generate(prompt, max_new_tokens=1200, min_new_tokens=550)
        clean, vs = guard.sanitize(raw, st)
        if clean:
            return Result(clean, "model", [str(v) for v in vs], raw)
        text = narrator.compose(st, beat, here, extra=extra)
        return Result(text, "template", [str(v) for v in vs], raw)


def build_state(args) -> GameState:
    st = GameState(difficulty=args.difficulty)
    st.night, st.cp = args.night, args.cp
    st.scene = args.scene
    st.location = args.where
    st.t = args.t
    return st


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--night", type=int, default=5)
    ap.add_argument("--cp", type=float, default=52)
    ap.add_argument("--scene", default="猩红状态", choices=rules.SCENES)
    ap.add_argument("--where", default="狮虎山")
    ap.add_argument("--beat", default="arrive")
    ap.add_argument("--t", type=int, default=440)
    ap.add_argument("--difficulty", default="普通")
    ap.add_argument("--base", default=BASE_MODEL)
    ap.add_argument("--adapter", default=ADAPTER)
    args = ap.parse_args()

    st = build_state(args)
    lang = Language(args.base, args.adapter)
    r = lang.narrate(st, args.beat, args.where)
    print("—" * 40)
    print(r.text)
    print("—" * 40)
    print(f"source={r.source}  violations={len(r.violations)}")
    if r.violations:
        for v in r.violations[:6]:
            print("  ", v)


if __name__ == "__main__":
    main()
