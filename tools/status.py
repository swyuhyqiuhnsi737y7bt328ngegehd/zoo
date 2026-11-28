# SPDX-License-Identifier: Apache-2.0
# -*- coding: utf-8 -*-
"""一条命令看清：4B 模型下载完了吗、v6 训练到哪了。

    python tools/status.py
    python tools/status.py --watch 30     # 每 30 秒刷新

退出码：0 = 下载完成且训练完成；1 = 仍在进行 / 未开始；2 = 训练进程已退出但没有产物。
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys
import time

MODEL = "Qwen/Qwen3-4B-Instruct-2507"
CACHE = os.path.expanduser("~/.cache/huggingface/hub/models--Qwen--Qwen3-4B-Instruct-2507")
OUT = "out/lora_v6_1"
LOG = "out/train_v6_1.log"


def latest():
    dirs = [d for d in glob.glob("out/lora_v*") if os.path.isdir(d)]
    if not dirs:
        return OUT, LOG
    d = max(dirs, key=os.path.getmtime)
    name = os.path.basename(d).replace("lora_", "")
    return d, f"out/train_{name}.log"


def human(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


def snapshot() -> str | None:
    dirs = sorted(glob.glob(os.path.join(CACHE, "snapshots", "*")))
    return dirs[-1] if dirs else None


def download_state():
    snap = snapshot()
    if not snap:
        return False, "尚未开始", 0, 0
    index = os.path.join(snap, "model.safetensors.index.json")
    expected = 0
    if os.path.exists(index):
        try:
            expected = int(json.load(open(index, encoding="utf-8"))["metadata"]["total_size"])
        except Exception:
            expected = 0

    shards = glob.glob(os.path.join(snap, "*.safetensors"))
    actual = 0
    complete_files = True
    for f in shards:
        try:
            actual += os.path.getsize(f)
        except OSError:
            complete_files = False
    if expected == 0 and shards:
        expected = max(actual, 1)
    done = bool(shards) and complete_files and expected > 0 and actual >= expected * 0.995
    pct = (actual / expected * 100) if expected else 0
    label = "完成" if done else ("下载中" if shards else "尚未开始")
    return done, label, actual, expected


def last_progress() -> tuple[int, int] | None:
    if not os.path.exists(LOG):
        return None
    try:
        raw = open(LOG, "rb").read()[-4000:].decode("utf-8", "replace")
    except OSError:
        return None
    hits = re.findall(r"(\d+)/(\d+)\s*\[", raw)
    if not hits:
        return None
    step, total = hits[-1]
    return int(step), int(total)


def training_state():
    if os.path.exists(os.path.join(OUT, "adapter_model.safetensors")):
        return "done", None, None
    prog = last_progress()
    if prog:
        step, total = prog
        running = time.time() - os.path.getmtime(LOG) < 120
        return ("running" if running else "stalled"), step, total
    if os.path.exists(LOG):
        return "started", None, None
    return "waiting", None, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--watch", type=int, default=0)
    args = ap.parse_args()
    global OUT, LOG
    OUT, LOG = latest()

    while True:
        d_done, d_label, actual, expected = download_state()
        t_state, step, total = training_state()

        print("=" * 56)
        print(f"{MODEL}")
        if expected:
            print(f"下载：{d_label}  {human(actual)} / {human(expected)}  ({actual/expected*100:.1f}%)")
        else:
            print(f"下载：{d_label}  {human(actual)}")

        if t_state == "done":
            print(f"训练：完成  → {OUT}/adapter_model.safetensors")
        elif t_state == "running":
            pct = f"{step/total*100:.0f}%" if total else "?"
            print(f"训练：进行中  {step}/{total} 步 ({pct})")
        elif t_state == "stalled":
            print(f"训练：日志已停止更新  {step}/{total} 步 — 进程可能已退出")
        elif t_state == "started":
            print("训练：已启动，等待第一步")
        else:
            print("训练：等待下载完成")
        print("=" * 56)

        code = 0 if (d_done and t_state == "done") else (2 if t_state == "stalled" else 1)
        if not args.watch:
            sys.exit(code)
        time.sleep(args.watch)
        print("\033[H\033[2J", end="")


if __name__ == "__main__":
    main()
