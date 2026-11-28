# SPDX-License-Identifier: Apache-2.0
# -*- coding: utf-8 -*-
"""评测：符号层准确率 + 语言层抽样生成。"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from zoo_ai import guard, judge, qa
from zoo_ai.state import GameState


def load(path):
    with open(path, "r", encoding="utf-8") as f:
        return [json.loads(l) for l in f]


def eval_judge(path):
    rows = load(path)
    ok = 0
    details = []
    for r in rows:
        text = r["messages"][1]["content"].split("\n", 1)[-1]
        want = r["meta"]["label"]
        got = judge.judge_instruction(text).label
        hit = (want == "fake" and got == "假指令") or (want == "real" and got == "真指令")
        ok += hit
        if not hit:
            details.append({"text": text, "want": want, "got": got})
    return ok / max(1, len(rows)), details


def eval_qa(path):
    rows = load(path)
    ok = 0
    for r in rows:
        q = r["messages"][1]["content"].split("：", 1)[-1]
        want = r["messages"][2]["content"]
        got = qa.answer(q)
        if got == want or (len(got) > 10 and got[:10] == want[:10]):
            ok += 1
    return ok / max(1, len(rows))


def eval_guard():
    st = GameState(difficulty="普通")
    st.night, st.cp, st.scene, st.t = 6, 52, "猩红状态", 440  # 05:20
    cases = [
        ("记录时间 05:20。园区安静。", True),
        ("记录时间 05:20。反差值为 1.28。", False),
        ("记录时间 05:20。一只猫头鹰站在笼外。", False),
        ("记录时间 05:20。本系统进入隐秘状态。", False),
        ("记录时间 05:20。CP 52%。", True),
    ]
    ok = 0
    for text, should_pass in cases:
        passed = not guard.check(text, st)
        ok += (passed == should_pass)
    return ok / len(cases)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data/eval")
    ap.add_argument("--out", default="out/eval_report.json")
    args = ap.parse_args()

    report = {}
    jp = os.path.join(args.data, "judge_eval.jsonl")
    qp = os.path.join(args.data, "qa_eval.jsonl")
    if os.path.exists(jp):
        acc, bad = eval_judge(jp)
        report["judge_accuracy"] = round(acc, 3)
        report["judge_errors"] = bad[:10]
    if os.path.exists(qp):
        report["qa_hit_rate"] = round(eval_qa(qp), 3)
    report["guard_pass_rate"] = round(eval_guard(), 3)

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    print(json.dumps(report, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
