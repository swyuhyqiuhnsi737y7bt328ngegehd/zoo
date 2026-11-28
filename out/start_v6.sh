#!/usr/bin/env bash
SNAP=$(ls -d "$HOME/.cache/huggingface/hub/models--Qwen--Qwen3-4B-Instruct-2507/snapshots/"*/ 2>/dev/null | head -1)
while true; do
  SNAP=$(ls -d "$HOME/.cache/huggingface/hub/models--Qwen--Qwen3-4B-Instruct-2507/snapshots/"*/ 2>/dev/null | head -1)
  [ -n "$SNAP" ] || { sleep 15; continue; }
  KB=$(du -sk "$SNAP" 2>/dev/null | awk '{print $1}')
  [ -n "$KB" ] && [ "$KB" -gt 7000000 ] && break
  sleep 15
done
cd /d/zoo_ai
python -X utf8 train/lora.py --model "$SNAP" --out out/lora_v6 --epochs 1 --lr 8e-5 --max-len 640 --bs 1 --accum 16 > out/train_v6.log 2>&1
