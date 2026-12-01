# SPDX-License-Identifier: Apache-2.0
import sys, torch
from transformers import AutoModelForCausalLM, AutoTokenizer
from peft import PeftModel
base, adapter, out = sys.argv[1:4]
model = AutoModelForCausalLM.from_pretrained(base, torch_dtype=torch.float16,
                                             device_map="cpu", low_cpu_mem_usage=True)
pm = PeftModel.from_pretrained(model, adapter, low_cpu_mem_usage=True)
pm.merge_adapter()
hf = pm.base_model.model
hf.save_pretrained(out, safe_serialization=True)
AutoTokenizer.from_pretrained(base).save_pretrained(out)
print("merged ->", out, flush=True)
