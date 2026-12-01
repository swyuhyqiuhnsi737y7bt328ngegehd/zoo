# SPDX-License-Identifier: Apache-2.0
# -*- coding: utf-8 -*-
"""语言层 LoRA 微调（Qwen2.5-1.5B-Instruct）。

本机 torch 为 CPU 版本，训练建议在 DSH/GPU 环境执行：
    python train/lora.py --model <本地或远端模型路径> --out out/lora

CPU 上仅支持 --smoke（跑 20 步验证数据管线，不产出可用权重）。
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys


def find_local_model() -> str | None:
    hub = os.path.expanduser("~/.cache/huggingface/hub")
    pats = glob.glob(os.path.join(hub, "models--*Qwen2.5-1.5B-Instruct*", "snapshots", "*"))
    pats = [p for p in pats if os.path.exists(os.path.join(p, "config.json"))]
    return sorted(pats)[-1] if pats else None


def load_rows(data_dir: str):
    from datasets import load_dataset

    files = [f for f in glob.glob(os.path.join(data_dir, "*.jsonl"))
             if "style" not in os.path.basename(f)]
    rows = []
    for f in files:
        with open(f, "r", encoding="utf-8") as fh:
            for line in fh:
                d = json.loads(line)
                if "messages" in d:
                    rows.append({"messages": d["messages"]})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=find_local_model())
    ap.add_argument("--data", default="data")
    ap.add_argument("--out", default="out/lora")
    ap.add_argument("--epochs", type=float, default=2.0)
    ap.add_argument("--bs", type=int, default=2)
    ap.add_argument("--accum", type=int, default=8)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--max-len", type=int, default=768)
    ap.add_argument("--lora-r", type=int, default=16)
    ap.add_argument("--lora-alpha", type=int, default=32)
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--no-eval", action="store_true", help="跳过验证集，避免长序列 OOM")
    ap.add_argument("--resume-adapter", default=None,
                    help="从已有 LoRA 适配器继续训练（如 out/lora_v6）")
    args = ap.parse_args()

    import torch
    from datasets import Dataset
    from peft import LoraConfig
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
    from trl import SFTConfig, SFTTrainer

    if not args.model or not os.path.isdir(args.model):
        sys.exit("找不到本地模型。请用 --model 指定 Qwen2.5-1.5B-Instruct 的目录。")

    cuda = torch.cuda.is_available()
    if not cuda and not args.smoke:
        sys.exit("当前 torch 为 CPU 版本，无法进行有效训练。"
                 "请在 GPU 环境安装 CUDA 版 torch，或加 --smoke 验证管线。")

    rows = load_rows(args.data)
    ds = Dataset.from_list(rows)
    split = ds.train_test_split(test_size=0.08, seed=42)

    tokenizer = AutoTokenizer.from_pretrained(args.model, trust_remote_code=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    bnb = None
    if cuda:
        bnb = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                                 bnb_4bit_compute_dtype=torch.bfloat16,
                                 bnb_4bit_use_double_quant=True)

    model = AutoModelForCausalLM.from_pretrained(
        args.model,
        quantization_config=bnb,
        torch_dtype=torch.float32 if not cuda else torch.bfloat16,
        device_map="auto" if cuda else None,
        trust_remote_code=True,
    )

    resume = None
    if args.resume_adapter and os.path.isdir(args.resume_adapter):
        from peft import PeftModel
        model = PeftModel.from_pretrained(model, args.resume_adapter, is_trainable=True)
        resume = args.resume_adapter
        print("resumed adapter:", resume)

    peft_cfg = None if resume else LoraConfig(
        r=args.lora_r, lora_alpha=args.lora_alpha, lora_dropout=0.05, bias="none",
        task_type="CAUSAL_LM",
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj",
                        "gate_proj", "up_proj", "down_proj"],
    )

    cfg = SFTConfig(
        output_dir=args.out,
        num_train_epochs=args.epochs,
        per_device_train_batch_size=args.bs,
        gradient_accumulation_steps=args.accum,
        learning_rate=args.lr,
        logging_steps=5,
        save_strategy="epoch",
        eval_strategy="no" if args.no_eval else "epoch",
        max_length=args.max_len,
        gradient_checkpointing=cuda,
        bf16=cuda,
        report_to=[],
        max_steps=20 if args.smoke else -1,
    )

    trainer = SFTTrainer(
        model=model,
        args=cfg,
        train_dataset=split["train"],
        eval_dataset=split["test"],
        peft_config=peft_cfg,
        processing_class=tokenizer,
    )
    train_out = trainer.train()

    peak_alloc = torch.cuda.max_memory_allocated() / 2**20 if cuda else 0.0
    peak_reserved = torch.cuda.max_memory_reserved() / 2**20 if cuda else 0.0
    metrics = {
        "model": args.model,
        "rows_train": len(split["train"]),
        "rows_eval": len(split["test"]),
        "epochs": args.epochs,
        "per_device_batch": args.bs,
        "grad_accum": args.accum,
        "effective_batch": args.bs * args.accum,
        "lr": args.lr,
        "max_len": args.max_len,
        "global_steps": trainer.state.global_step,
        "train_runtime_s": round(train_out.metrics.get("train_runtime", 0.0), 1),
        "train_samples_per_s": round(train_out.metrics.get("train_samples_per_second", 0.0), 3),
        "peak_vram_alloc_mb": round(peak_alloc, 1),
        "peak_vram_reserved_mb": round(peak_reserved, 1),
        "log_history": trainer.state.log_history,
    }
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "train_metrics.json"), "w", encoding="utf-8") as fh:
        json.dump(metrics, fh, ensure_ascii=False, indent=2)
    print("[metrics]", json.dumps({k: v for k, v in metrics.items() if k != "log_history"},
                                  ensure_ascii=False))

    trainer.save_model(args.out)
    tokenizer.save_pretrained(args.out)
    print("saved:", args.out)


if __name__ == "__main__":
    main()
