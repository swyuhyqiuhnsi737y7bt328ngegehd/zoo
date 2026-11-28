# SPDX-License-Identifier: Apache-2.0
# -*- coding: utf-8 -*-
"""为 v6.1 续训生成"长记录"数据（300–500 字），并混入少量短样本防遗忘。"""
from __future__ import annotations

import json
import os
import random

from build_dataset import build_sft_long

OUT = "data_long"
SHORT_MIX = 300


def write_jsonl(path, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(path, len(rows))


def main():
    long_rows = build_sft_long(1400)
    short = [json.loads(l) for l in open("data/sft.jsonl", encoding="utf-8")][:SHORT_MIX]
    rows = long_rows + short
    random.Random(7).shuffle(rows)
    k = int(len(rows) * 0.08)
    write_jsonl(OUT + "/sft_long.jsonl", rows[:-k])
    write_jsonl(OUT + "/eval/sft_long_eval.jsonl", rows[-k:])

    lens = [len(r["messages"][2]["content"]) for r in long_rows]
    print("长记录字数 min/avg/max:", min(lens), sum(lens) // len(lens), max(lens))


if __name__ == "__main__":
    main()
