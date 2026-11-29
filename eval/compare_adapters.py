# SPDX-License-Identifier: Apache-2.0
# -*- coding: utf-8 -*-
"""同一批留出提示词，比较多个适配器。"""
from __future__ import annotations

import argparse
import gc
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from zoo_ai import guard, world
from zoo_ai.language import BASE_MODEL, Language
from zoo_ai.state import GameState


def state_of(prompt: str) -> GameState:
    m = re.search(r"第(\d+)夜 / (\d{2}):(\d{2}) / (\S+) / CP (\d+)% / 位置：(\S+?)。", prompt)
    st = GameState()
    if m:
        st.night = int(m.group(1))
        st.t = ((int(m.group(2)) * 60 + int(m.group(3))) - 22 * 60) % (24 * 60)
        st.scene = m.group(4)
        st.cp = float(m.group(5))
        st.location = m.group(6)
    return st


def base_of(adapter: str) -> str:
    cfg = os.path.join(adapter, "adapter_config.json")
    if os.path.exists(cfg):
        try:
            b = json.load(open(cfg, encoding="utf-8")).get("base_model_name_or_path")
            if b:
                return b
        except Exception:
            pass
    return BASE_MODEL


def score(text: str, st: GameState) -> dict:
    first = text.strip().splitlines()[0] if text.strip() else ""
    return {
        "format": bool(re.match(r"^记录时间\s*\d{1,2}\s*[:：时]\s*\d{1,2}", first)),
        "violations": len(guard.check(text, st)),
        "entities": len(world.unknown_terms(text)),
        "chars": len(text),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--adapters", default="out/lora_v2,out/lora_v4")
    ap.add_argument("--n", type=int, default=8)
    ap.add_argument("--data", default="data/eval/sft_eval.jsonl")
    ap.add_argument("--max-new", type=int, default=1200)
    args = ap.parse_args()

    prompts = [json.loads(l)["messages"][1]["content"]
               for l in open(args.data, encoding="utf-8")][: args.n]
    report = {}
    for path in [p.strip() for p in args.adapters.split(",") if p.strip()]:
        if not os.path.isdir(path):
            continue
        b = base_of(path)
        lang = Language(b, path, quantize=("4B" in b or "7B" in b))
        rows = []
        for p in prompts:
            st = state_of(p)
            raw = lang.generate(p, max_new_tokens=args.max_new)
            rows.append({"raw": raw, **score(raw, st)})
        n = len(rows)
        report[os.path.basename(path)] = {
            "n": n,
            "format": round(sum(r["format"] for r in rows) / n, 2),
            "violations": round(sum(r["violations"] for r in rows) / n, 2),
            "entities": round(sum(r["entities"] for r in rows) / n, 2),
            "avg_chars": round(sum(r["chars"] for r in rows) / n),
            "sample": rows[0]["raw"][:160],
        }
        del lang
        gc.collect()
        try:
            import torch
            torch.cuda.empty_cache()
        except Exception:
            pass

    print(json.dumps(report, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
