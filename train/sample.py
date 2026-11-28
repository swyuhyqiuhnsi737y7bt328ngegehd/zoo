# SPDX-License-Identifier: Apache-2.0
# -*- coding: utf-8 -*-
"""用 LoRA 适配器生成样例巡逻记录（第 1/5/6 夜）。

    python train/sample.py --model "<base>" --adapter out/lora --out out/lora_samples.md

提示词优先取自 data/eval/sft_eval.jsonl（留出集，训练梯度里没有这些行），
取不到时回退 data/sft.jsonl。提示词一律原样使用符号层生成的「状态：…」文本，
不在脚本里手写任何新事实。
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re


def find_local_model() -> str | None:
    hub = os.path.expanduser("~/.cache/huggingface/hub")
    pats = glob.glob(os.path.join(hub, "models--*Qwen2.5-1.5B-Instruct*", "snapshots", "*"))
    pats = [p for p in pats if os.path.exists(os.path.join(p, "config.json"))]
    return sorted(pats)[-1] if pats else None


def load_rows(path: str):
    with open(path, "r", encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def night_of(row) -> int | None:
    m = re.search(r"第(\d+)夜", row["messages"][1]["content"])
    return int(m.group(1)) if m else None


def pick_prompts(want=(1, 1, 5, 5, 6)):
    """按需要的夜次顺序挑提示词；先留出集，再回退训练集。"""
    pools = []
    for path in ("data/eval/sft_eval.jsonl", "data/sft.jsonl"):
        if os.path.exists(path):
            pools.append(load_rows(path))
    picked, used = [], set()
    for idx, night in enumerate(want):
        for pool in pools:
            hit = None
            for row in pool:
                key = (id(pool), row["messages"][1]["content"])
                if night_of(row) == night and key not in used:
                    hit, key_used = row, key
                    break
            if hit is not None:
                used.add(key_used)
                picked.append({"night": night, "order": idx + 1, "row": hit})
                break
    return picked


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=find_local_model())
    ap.add_argument("--adapter", default="out/lora")
    ap.add_argument("--out", default="out/lora_samples.md")
    ap.add_argument("--max-new", type=int, default=320)
    ap.add_argument("--temp", type=float, default=0.8)
    ap.add_argument("--top-p", type=float, default=0.9)
    ap.add_argument("--seed", type=int, default=1234)
    ap.add_argument("--base-only", action="store_true",
                    help="不挂适配器，只跑基础模型（用于对照）")
    args = ap.parse_args()

    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer

    if not args.model or not os.path.isdir(args.model):
        raise SystemExit("找不到基础模型目录，请用 --model 指定。")
    if not os.path.isdir(args.adapter):
        raise SystemExit(f"找不到适配器 {args.adapter}，请先训练。")

    tok = AutoTokenizer.from_pretrained(args.model, trust_remote_code=True)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token

    base = AutoModelForCausalLM.from_pretrained(
        args.model, torch_dtype=torch.bfloat16,
        device_map="auto", trust_remote_code=True,
    )
    if args.base_only:
        model = base
    else:
        model = PeftModel.from_pretrained(base, args.adapter)
    model.eval()
    torch.manual_seed(args.seed)

    picked = pick_prompts()
    if not picked:
        raise SystemExit("数据里没找到第 1/5/6 夜的提示词。")

    blocks = ["# LoRA 样例（第 1/5/6 夜）", "",
              f"- 适配器：{'（未挂载，基础模型对照）' if args.base_only else f'`{args.adapter}`'}",
              f"- 基础模型：`{os.path.basename(os.path.dirname(os.path.dirname(args.model)))}`",
              f"- 采样：temperature={args.temp}, top_p={args.top_p}, max_new_tokens={args.max_new}",
              ""]
    for item in picked:
        msgs = item["row"]["messages"]
        prompt_msgs = [m for m in msgs if m["role"] != "assistant"]
        ref = next((m["content"] for m in msgs if m["role"] == "assistant"), "")
        text = tok.apply_chat_template(prompt_msgs, tokenize=False, add_generation_prompt=True)
        ids = tok(text, return_tensors="pt").to(model.device)
        with torch.no_grad():
            out = model.generate(
                **ids,
                max_new_tokens=args.max_new,
                do_sample=True,
                temperature=args.temp,
                top_p=args.top_p,
                repetition_penalty=1.05,
                pad_token_id=tok.pad_token_id,
            )
        gen = tok.decode(out[0][ids["input_ids"].shape[1]:], skip_special_tokens=True).strip()
        header = f"## 样例 {item['order']} — 第 {item['night']} 夜"
        blocks += [header, "", "**提示词（状态）**", "", "```", prompt_msgs[-1]["content"], "```", "",
                   "**模型输出**", "", gen, "", "**参考答案（数据集）**", "", "```", ref, "```", ""]
        print(f"[{item['order']}] 第{item['night']}夜 生成 {len(gen)} 字")

    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write("\n".join(blocks) + "\n")
    print("saved:", args.out)


if __name__ == "__main__":
    main()
