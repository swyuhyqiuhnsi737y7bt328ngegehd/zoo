# SPDX-License-Identifier: Apache-2.0
# -*- coding: utf-8 -*-
"""样例审计：数字是否被改写、是否出现知识库外的数字、是否回吐提示词。

    python train/check_samples.py --md out/lora_samples.md

判定依据：
  * 提示词里的数字（夜次/时刻/CP）必须原样保留；
  * 输出中新出现的数字，若不在「提示词 ∪ 参考答案 ∪ narrator 常量」里，
    记为「知识库外数字」，需人工复核；
  * 输出的最后一行若与提示词状态行高度重复，记为「回吐提示词」。
"""
from __future__ import annotations

import argparse
import re
import sys


def kb_numbers():
    sys.path.insert(0, ".")
    from zoo_ai import narrator

    nums = set()
    for bank in (narrator.OPENERS, narrator.PARK_IMAGERY):
        for items in bank.values():
            for s in items:
                nums |= set(re.findall(r"[0-9]+(?:\.[0-9]+)?", s))
    return nums


def split_blocks(md: str):
    return md.split("## 样例 ")[1:]


MARKERS = ("**提示词（状态）**", "**模型输出**", "**参考答案（数据集）**")


def sections(block: str) -> dict:
    """按标记行切段：每段内容去掉首尾空白与代码围栏。"""
    out, cur = {}, None
    for line in block.splitlines():
        hit = next((m for m in MARKERS if line.strip() == m), None)
        if hit:
            cur = hit
            out[cur] = []
            continue
        if cur is not None:
            out[cur].append(line)
    cleaned = {}
    for key, lines in out.items():
        body = "\n".join(lines).strip()
        if body.startswith("```"):
            body = body[3:]
        if body.endswith("```"):
            body = body[:-3]
        cleaned[key] = body.strip()
    return cleaned


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--md", default="out/lora_samples.md")
    args = ap.parse_args()

    md = open(args.md, encoding="utf-8").read()
    kb = kb_numbers()
    num = re.compile(r"[0-9]+(?:\.[0-9]+)?")

    print(f"# 样例审计 {args.md}")
    print(f"KB 常量数字: {sorted(kb)}\n")
    bad = 0
    style = {"lead": 0, "clean_num": 0, "no_fp": 0, "note": 0, "total": 0}
    for block in split_blocks(md):
        title = block.splitlines()[0].strip()
        sec = sections(block)
        prompt = sec.get("**提示词（状态）**", "")
        gen = sec.get("**模型输出**", "")
        ref = sec.get("**参考答案（数据集）**", "")
        pn, rn, gn = set(num.findall(prompt)), set(num.findall(ref)), set(num.findall(gen))
        fresh = sorted(gn - pn - rn - kb)
        status_line = [ln for ln in prompt.splitlines() if ln.startswith("状态：")]
        norm = lambda s: re.sub(r"\s+", "", s)
        echo = bool(status_line) and norm(status_line[0].replace("状态：", "", 1)) in norm(gen)
        kept = pn & gn
        first = gen.splitlines()[0].strip() if gen.strip() else ""
        tm = re.search(r"(\d{1,2}:\d{2})", prompt)
        ptime = tm.group(1) if tm else ""
        lead_ok = bool(ptime) and first.startswith("记录时间") and ptime in first
        first_person = gen.count("我")
        chars = len(gen.strip())
        note = "手册空白处" in gen

        print(f"## {title}")
        print(f"  输出字数 {chars}")
        print(f"  提示词数字 {sorted(pn)} | 已保留 {sorted(kept)}")
        print(f"  知识库外新数字: {fresh if fresh else '无'}")
        print(f"  回吐提示词状态行: {'是' if echo else '否'}")
        print(f"  首行「记录时间 {ptime}」: {'对' if lead_ok else '错'}")
        print(f"  第一人称「我」: {first_person} 次 | 手册括注: {'有' if note else '无'}")
        style["lead"] += lead_ok
        style["clean_num"] += (not fresh)
        style["no_fp"] += (first_person == 0)
        style["note"] += note
        style["total"] += 1
        if fresh or echo:
            bad += 1
    t = max(1, style["total"])
    print(f"\n需要人工复核的样例: {bad}")
    print(f"首行时间格式正确 {style['lead']}/{t} | 无知识库外数字 {style['clean_num']}/{t} | "
          f"无第一人称 {style['no_fp']}/{t} | 含手册括注 {style['note']}/{t}")


if __name__ == "__main__":
    main()
