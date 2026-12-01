# SPDX-License-Identifier: Apache-2.0
"""逐分片合并 LoRA，避免把整个 4B 模型读进内存。"""
import json, os, shutil, sys
import torch
from safetensors.torch import load_file, save_file

base, adapter, out = sys.argv[1:4]
os.makedirs(out, exist_ok=True)
cfg = json.load(open(os.path.join(adapter, "adapter_config.json"), encoding="utf-8"))
r = cfg.get("r", 16); alpha = cfg.get("lora_alpha", 32); scale = alpha / r
print("r", r, "alpha", alpha, "scale", scale, flush=True)

ad = load_file(os.path.join(adapter, "adapter_model.safetensors"))
def delta_for(key):
    akey = key.replace(".weight", ".lora_A.weight")
    # adapter keys 形如 base_model.model.model.layers.0.self_attn.q_proj.lora_A.weight
    for pref in ("base_model.model.", ""):
        k = pref + akey
        if k in ad:
            B = ad.get(k.replace(".lora_A.", ".lora_B."))
            if B is not None:
                return (B.float() @ ad[k].float()) * scale
    return None

idx = json.load(open(os.path.join(base, "model.safetensors.index.json"), encoding="utf-8"))
weight_map = idx["weight_map"]
shards = sorted(set(weight_map.values()))
new_map = {}
for shard in shards:
    print("shard", shard, flush=True)
    sd = load_file(os.path.join(base, shard))
    for k in list(sd):
        d = delta_for(k)
        if d is not None:
            sd[k] = (sd[k].float() + d).to(sd[k].dtype)
            del d
    name = "model-" + shard.split("-", 1)[-1] if shard.startswith("model-") else shard
    save_file(sd, os.path.join(out, name), metadata={"format": "pt"})
    for k in sd:
        new_map[k] = name
    del sd

idx["weight_map"] = new_map
json.dump(idx, open(os.path.join(out, "model.safetensors.index.json"), "w"), indent=1)
for f in os.listdir(base):
    if f.endswith((".json", ".txt", ".model")) and f != "model.safetensors.index.json":
        shutil.copy2(os.path.join(base, f), os.path.join(out, f))
print("merged ->", out, flush=True)
