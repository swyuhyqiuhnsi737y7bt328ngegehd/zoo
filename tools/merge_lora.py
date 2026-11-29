# SPDX-License-Identifier: Apache-2.0
# -*- coding: utf-8 -*-
"""把 LoRA 合并进基座，供 GGUF/Ollama 使用。"""
import sys
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer
from peft import PeftModel

base = sys.argv[1]
adapter = sys.argv[2]
out = sys.argv[3]

model = AutoModelForCausalLM.from_pretrained(
    base, torch_dtype=torch.float16, device_map="cpu", low_cpu_mem_usage=True)
model = PeftModel.from_pretrained(model, adapter)
model = model.merge_and_unload()
model.save_pretrained(out, safe_serialization=True)
AutoTokenizer.from_pretrained(base).save_pretrained(out)
print("merged ->", out, flush=True)
