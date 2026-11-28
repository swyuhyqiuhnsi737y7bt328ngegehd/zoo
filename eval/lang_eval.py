# SPDX-License-Identifier: Apache-2.0
# -*- coding: utf-8 -*-
"""语言层评测：基础模型 vs LoRA vs LoRA+闸门。

指标：
  format   首行是否为「记录时间 HH:MM」
  numeric  是否出现知识库外数字（闸门判定）
  entity   是否出现设定外实体
  echo     是否回吐提示词状态行
"""
from __future__ import annotations

import argparse
import gc
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from zoo_ai import guard, rules
from zoo_ai.language import ADAPTER, BASE_MODEL, Language
from zoo_ai.state import GameState


def load_prompts(path: str, n: int):
    rows = [json.loads(l) for l in open(path, encoding="utf-8")]
    return rows[:n]


def state_from_prompt(prompt: str) -> GameState:
    m = re.search(r"第(\d+)夜 / (\d{2}):(\d{2}) / (\S+) / CP (\d+)% / 位置：(\S+?)。", prompt)
    st = GameState()
    if m:
        st.night = int(m.group(1))
        hh, mm = int(m.group(2)), int(m.group(3))
        st.t = ((hh * 60 + mm) - 22 * 60) % (24 * 60)
        st.scene = m.group(4)
        st.cp = float(m.group(5))
        st.location = m.group(6)
    return st


def metrics(text: str, prompt: str, st: GameState) -> dict:
    vs = guard.check(text, st)
    first = text.strip().splitlines()[0] if text.strip() else ""
    state_line = prompt.splitlines()[0]
    return {
        "format": bool(re.match(r"^记录时间\s*\d{2}:\d{2}", first)),
        "numeric": any(v.kind == "新数字" for v in vs),
        "entity": any(v.kind in ("设定外实体", "自造状态", "违规表述") for v in vs),
        "echo": state_line[:18] in text,
        "chars": len(text),
        "violations": len(vs),
    }


def run(model: Language, rows, label: str):
    out = []
    for r in rows:
        prompt = r["messages"][1]["content"]
        st = state_from_prompt(prompt)
        raw = model.generate(prompt)
        clean, vs = guard.sanitize(raw, st)
        out.append({"label": label, "prompt": prompt, "raw": raw,
                    "clean": clean, "metrics_raw": metrics(raw, prompt, st),
                    "metrics_clean": metrics(clean, prompt, st) if clean else None})
    return out


def summarize(rows, key: str):
    n = len(rows)
    vals = [r[key] for r in rows if r[key]]
    if not vals:
        return {"n": n, "usable": 0}
    return {
        "n": n,
        "usable": len(vals),
        "format": round(sum(v["format"] for v in vals) / len(vals), 2),
        "numeric": round(sum(v["numeric"] for v in vals) / len(vals), 2),
        "entity": round(sum(v["entity"] for v in vals) / len(vals), 2),
        "echo": round(sum(v["echo"] for v in vals) / len(vals), 2),
        "avg_chars": round(sum(v["chars"] for v in vals) / len(vals)),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data/eval/sft_eval.jsonl")
    ap.add_argument("--n", type=int, default=16)
    ap.add_argument("--base", default=BASE_MODEL)
    ap.add_argument("--adapter", default=ADAPTER)
    ap.add_argument("--out", default="out/lang_eval.md")
    args = ap.parse_args()

    rows = load_prompts(args.data, args.n)

    base = run(Language(args.base, None), rows, "base")
    gc.collect()
    try:
        import torch
        torch.cuda.empty_cache()
    except Exception:
        pass

    lora = run(Language(args.base, args.adapter), rows, "lora")

    report = {
        "base": summarize(base, "metrics_raw"),
        "lora": summarize(lora, "metrics_raw"),
        "lora_guarded": summarize(lora, "metrics_clean"),
        "n_fallback": sum(1 for r in lora if r["clean"] is None),
    }
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    md = ["# 语言层评测", "", "```json",
          json.dumps(report, ensure_ascii=False, indent=1), "```", ""]
    for i, r in enumerate(lora[:5], 1):
        md += [f"## LoRA 样例 {i}", "", "**状态**", "```", r["prompt"], "```",
               "**原始输出**", "```", r["raw"][:600], "```",
               "**过闸门后**", "```", (r["clean"] or "〔不合格，回退模板〕")[:600], "```", ""]
    with open(args.out, "w", encoding="utf-8") as f:
        f.write("\n".join(md))
    print(json.dumps(report, ensure_ascii=False, indent=1))
    print("→", args.out)


if __name__ == "__main__":
    main()
