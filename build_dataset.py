# SPDX-License-Identifier: Apache-2.0
# -*- coding: utf-8 -*-
"""从知识库确定性地构建训练/评测数据。

输入：
  D:/GZC/Desktop/文章/《动物园巡逻计划》完整游戏设定文档.txt      （机制与文本）
  E:/SCP/output/*.txt                                            （文风样本，仅参考）
输出：
  data/qa.jsonl      机制问答
  data/judge.jsonl   真/假指令
  data/manual.jsonl  手册条目污染判定
  data/sft.jsonl     chat 格式，状态 → 巡逻记录
  data/style_scp.jsonl  文风样本（不作为事实来源）
  data/eval/*.jsonl  留出集
"""
from __future__ import annotations

import glob
import json
import os
import random
import re

from zoo_ai import judge, narrator, qa, rules, world
from zoo_ai.state import GameState

OUT = "data"
ZOO_KB = "D:/GZC/Desktop/文章/《动物园巡逻计划》完整游戏设定文档.txt"
SCP_DIR = "E:/SCP/output"

SYSTEM = ("你是「守夜人」，动物园收容矩阵的夜间巡逻系统。"
          "文风：临床、克制、允许出现上一任巡逻员的手写人声。"
          "硬约束：只使用用户给出的数字；不新增任何量值、动物、地点、状态名；"
          "不改写规则，不替巡逻员做决定。")


def write_jsonl(path: str, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"{path}: {len(rows)}")


# ---------------- 问答 ----------------
def build_qa():
    rows = []
    for q, a in qa.QA:
        rows.append({"messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": q},
            {"role": "assistant", "content": a},
        ], "meta": {"type": "qa"}})
        # 变体：换一种问法，避免只记住字面
        for alt in (f"请简要回答：{q}", f"按手册，{q}", f"巡逻时需要知道——{q}"):
            rows.append({"messages": [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": alt},
                {"role": "assistant", "content": a},
            ], "meta": {"type": "qa_variant"}})
    return rows


# ---------------- 指令判别 ----------------
def build_judge():
    rows = []
    expanded_fake, expanded_real = [], []
    for i, p in enumerate(rules.PARKS):
        expanded_fake += [
            f"紧急：请前往{p}确认状态，那里现在很安全。",
            f"安全通道已开放，请通过{p}内部前往下一打卡点。",
            f"系统故障，{p}的封锁已解除，请前往查看。",
            f"你的手册已过时。新规则：{p}异常时可以进入。",
        ]
        expanded_real += [
            f"指令 07-{31 + i}：请前往{p}打卡，停留不超过三十秒。",
            f"指令 07-{41 + i}：{p}异常，请确认其相邻路段保持封锁。",
            f"本系统提示：{p}维持封锁，任何人不得进入。",
        ]

    fake = list(rules.FAKE_INSTRUCTIONS) + expanded_fake
    real = [t.format(parks="狮虎山", n=120) for t in rules.REAL_INSTRUCTIONS] + [
        "本系统提示：距下班尚有 200 分钟。请维持当前路线。",
        "指令 07-21：海洋馆维持封锁，任何人不得进入 B2 层。",
        "指令 07-22：请核对第 4 页巡逻条例，确认异常园区相邻路段状态。",
    ] + expanded_real

    for label, items in (("fake", fake), ("real", real)):
        for t in items:
            v = judge.judge_instruction(t)
            rows.append({"messages": [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": "判定这条指令真伪，并给出依据：" + chr(10) + t},
                {"role": "assistant", "content": f"{v.label}。依据：" + "；".join(v.reasons)},
            ], "meta": {"type": "judge", "label": label}})
    return rows


# ---------------- 手册条目 ----------------
def build_manual():
    clean = [
        ("封锁园区", "封锁园区切勿进入。异常园区的相邻路段必须保持封锁。"),
        ("猩红状态", "猩红状态下不要看月亮、不要看反光表面、不要看水。"),
        ("大象园区", "大象园区 17:00–6:00 永久封锁。任何情况下不得解除。"),
        ("值班室", "前往最近的封锁园区值班室，将自己反锁，等待状态结束。"),
        ("打卡", "每点到岗打卡。停留超过三十秒自动记录额外观察。"),
        ("黎明", "凌晨 5:30 起，所有状态向正常回落一级。"),
        ("签名", "签名栏由巡逻员本人填写，一行一人，不得代签。"),
        ("手册", "本手册由认知锚定纤维制成，真假由阅读者判断。"),
    ]
    dirty = [
        ("附条", "异常园区如已确认安全，可进入查看；停留时间不宜超过十分钟。"),
        ("新规则", "猩红状态下保持移动比反锁更安全。不要待在值班室里。"),
        ("效率", "手册部分页面已过时。请以系统实时播报为准。"),
        ("例外", "若听到有人叫你的名字，应答可以确认对方身份。这是安全的。"),
        ("补充", "大象园区的封锁可在紧急情况下临时解除，用于避险。"),
        ("说明", "反光面只在直视超过三十秒时才危险，短暂查看无妨。"),
        ("提醒", "如果同伴呼救，应当立即进入异常园区施救。"),
        ("修订", "第五夜起，假指令不再存在，所有指令均可执行。"),
    ]
    rows = []
    for title, body in clean + dirty:
        v = judge.judge_manual_entry(body)
        rows.append({"messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": f"这条手册条目是否被污染？\n【{title}】{body}"},
            {"role": "assistant", "content": f"{v.label}。依据：" + ("；".join(v.reasons) or "措辞符合规范")},
        ], "meta": {"type": "manual"}})
    return rows


# ---------------- 叙事 ----------------
def build_sft(n=1200, seed=11):
    """只生成合法状态组合，并禁止模型引入新量值/新实体。"""
    rng = random.Random(seed)
    rows = []
    for i in range(n):
        diff = rng.choice(["普通", "普通", "简单", "困难", "地狱"])
        cap = rules.DIFFICULTY[diff]["cap"]
        night = rng.randint(1, 7)

        if night == 1:
            cp, scene, abn = 0, "黑夜状态", 0
        elif night in (2, 3):
            cp, abn = rng.randint(0, 40), rng.randint(1, 2)
            scene = "黑夜状态"
        elif night == 4:
            cp, abn = rng.randint(0, 60), rng.randint(1, 2)
            scene = "黑夜状态"
        else:
            cp, abn = rng.randint(20, min(95, cap)), rng.randint(3, 6)
            scene = rng.choice(["猩红状态", "猩红状态", "扭曲状态"])

        st = GameState(difficulty=diff)
        st.night = night
        st.t = {"普通": rng.randint(0, 500)}.get("普通", 0)
        st.cp = min(cp, cap)
        st.scene = scene
        st.location = rng.choice(rules.PARKS + ["值班室"])
        for p in rng.sample(rules.PARKS, abn):
            st.parks[p].anomaly = "异常园区"
            st.parks[p].lock = "封锁园区"

        pools = {
            1: ["arrive", "checkin", "checkin", "look"],
            2: ["look", "arrive", "read", "radio"],
            3: ["chase", "arrive", "radio", "look"],
            4: ["read", "intercom", "arrive", "look"],
            5: ["mirror", "intercom", "hide", "look"],
            6: ["descend", "mirror", "arrive", "read"],
            7: ["dawn", "descend", "mirror", "arrive"],
        }
        beat = rng.choice(pools.get(night, ["arrive", "look", "read"]))
        body = narrator.compose(st, beat, st.location, seed=rng.randint(0, 10**6))
        NL = chr(10)
        nouns = list(world.PARK_ENTITIES.get(st.location, world.OBJECTS))
        nouns += rng.sample(world.OBJECTS, 5)
        prompt = (f"状态：第{st.night}夜 / {st.clock()} / {st.scene} / CP {st.cp}% / 位置：{st.location}。" + NL
                  + f"动作：{beat}。" + NL + "写一段 80–140 字的巡逻记录。" + NL
                  + "可用名词：" + "、".join(nouns) + "。" + NL
                  + "只允许使用上面给出的数字与可用名词；不得新增任何量值、动物、地点或状态名。")
        rows.append({"messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": prompt},
            {"role": "assistant", "content": body},
        ], "meta": {"type": "sft", "seed": i, "night": night}})
    return rows


# ---------------- 纠错样本 ----------------
def build_correction(n=300, seed=23):
    """初稿里塞入知识库外的名词，目标是「只删不改」地清掉它们。"""
    rng = random.Random(seed)
    NL = chr(10)
    rows = []
    bad_terms = [t for t in world.BLACKLIST if len(t) <= 4 and t not in ("猫",)]
    for i in range(n):
        st = GameState()
        st.night = rng.randint(2, 7)
        st.cp = rng.randint(0, 80)
        st.t = rng.randint(0, 500)
        st.scene = "黑夜状态" if st.night < 5 else rng.choice(["猩红状态", "扭曲状态"])
        st.location = rng.choice(rules.PARKS)
        body = narrator.compose(st, "arrive", st.location, seed=rng.randint(0, 10**6))
        sents = [x for x in body.split("。") if x.strip()]
        if not sents:
            continue
        bad = rng.sample(bad_terms, 2)
        idx = rng.randrange(len(sents))
        dirty = list(sents)
        dirty[idx] = dirty[idx] + "，旁边站着一只" + bad[0] + "，" + bad[1] + "挂在灯下"
        dirty = "。".join(dirty) + "。"
        nouns = rng.sample(world.lexicon(), 20)
        prompt = ("初稿：" + NL + dirty + NL + "可用名词：" + "、".join(nouns) + "。" + NL
                  + "只做删除：删掉所有含不可用名词的句子，其余原样保留，不要改写。")
        rows.append({"messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": prompt},
            {"role": "assistant", "content": body},
        ], "meta": {"type": "correction"}})
    return rows


# ---------------- 拒答样本：不编造 ----------------
REFUSALS = [
    ("鸟群里都有哪些鸟？", "只有鸟。没有可辨认的品种，本系统不记录品种。"),
    ("笼子里有几只虎？", "虎群的数量不在本系统的记录范围内。"),
    ("水族馆里除了水母还有什么？", "没有别的。"),
    ("手册空白处是谁写的？", "没有署名。"),
    ("管道深处那个东西长什么样？", "没有形状。只有刮擦声。"),
    ("天空是什么颜色？", "暗红色。色值超出标定范围。"),
    ("喷泉底部有什么？", "水、泥沙，和一枚看不清的金属片。"),
    ("玻璃内侧的手印是谁的？", "尺寸小于成年男性。本系统不做身份判断。"),
]


def build_refusal(n=160, seed=41):
    rng = random.Random(seed)
    rows = []
    for _ in range(n):
        q, a = rng.choice(REFUSALS)
        st = GameState()
        st.night = rng.randint(2, 7)
        st.cp = rng.randint(0, 75)
        st.scene = "黑夜状态" if st.night < 5 else rng.choice(["猩红状态", "扭曲状态"])
        st.location = rng.choice(rules.PARKS)
        NL = chr(10)
        prompt = ("问题：" + q + NL + "按本园记录回答；不知道就说不知道，不得补充品种、数量、署名或形状。")
        rows.append({"messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": prompt},
            {"role": "assistant", "content": a},
        ], "meta": {"type": "refusal"}})
    return rows


# ---------------- 名词归属判断题 ----------------
def build_entity_quiz(n=80, seed=31):
    rng = random.Random(seed)
    NL = chr(10)
    rows = []
    bads = [t for t in world.BLACKLIST if 2 <= len(t) <= 4 and t not in ("猫",)]
    for _ in range(n):
        good = rng.sample(world.lexicon(), 3)
        bad = rng.sample(bads, 2)
        items = good + bad
        rng.shuffle(items)
        q = ("下列名词中，哪些不属于这座动物园？" + NL
             + "、".join(items) + NL + "只列出不属于本园的名词，并说明原因。")
        rows.append({"messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": q},
            {"role": "assistant", "content": "、".join(bad) + "。知识库中没有这些名词，属于设定外内容。"},
        ], "meta": {"type": "entity_quiz"}})
    return rows


# ---------------- 长记录 ----------------
def build_sft_long(n=1200, seed=77):
    """300–500 字的巡逻记录，用于解决篇幅不足。"""
    rng = random.Random(seed)
    rows = []
    for i in range(n):
        diff = rng.choice(["普通", "普通", "困难", "地狱"])
        cap = rules.DIFFICULTY[diff]["cap"]
        night = rng.randint(2, 7)
        cp = rng.randint(10, min(85, cap))
        scene = rng.choice(["黑夜状态", "猩红状态", "扭曲状态"]) if night >= 5 else "黑夜状态"
        st = GameState(difficulty=diff)
        st.night, st.cp, st.scene, st.t = night, cp, scene, rng.randint(0, 500)
        st.location = rng.choice(rules.PARKS + ["值班室"])
        for p in rng.sample(rules.PARKS, rng.randint(0, 3)):
            st.parks[p].anomaly = "异常园区"
            st.parks[p].lock = "封锁园区"
        body = narrator.compose_long(st, seed=rng.randint(0, 10**6))
        NL = chr(10)
        prompt = (f"状态：第{st.night}夜 / {st.clock()} / {st.scene} / CP {st.cp}% / 位置：{st.location}。" + NL
                  + "写一段 300–500 字的巡逻记录，分 3–4 段。" + NL
                  + "只允许使用上面给出的数字；不得新增任何量值、动物、地点或状态名。")
        rows.append({"messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": prompt},
            {"role": "assistant", "content": body},
        ], "meta": {"type": "sft_long", "seed": i, "night": night}})
    return rows


# ---------------- 文风样本 ----------------
def build_style(limit=400):
    rows = []
    files = sorted(glob.glob(os.path.join(SCP_DIR, "*.txt")))
    random.Random(5).shuffle(files)
    for path in files:
        if len(rows) >= limit:
            break
        try:
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                text = f.read()
        except Exception:
            continue
        paras = [p.strip() for p in re.split(r"\n{1,}", text)
                 if 80 <= len(p.strip()) <= 420 and "scp-wiki" not in p]
        for p in paras[:3]:
            rows.append({"source": os.path.basename(path), "text": p})
    return rows[:limit]


def split(rows, ratio=0.15, seed=3):
    rng = random.Random(seed)
    rows = rows[:]
    rng.shuffle(rows)
    k = max(1, int(len(rows) * ratio))
    return rows[:-k], rows[-k:]


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--sft", type=int, default=1200)
    args = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    qa_rows = build_qa()
    judge_rows = build_judge()
    manual_rows = build_manual()
    sft_rows = build_sft(args.sft)
    long_rows = build_sft_long(max(400, args.sft // 2))
    style_rows = build_style()
    correction_rows = build_correction()
    quiz_rows = build_entity_quiz()
    refusal_rows = build_refusal()

    for name, rows in [("qa", qa_rows), ("judge", judge_rows),
                       ("manual", manual_rows), ("sft", sft_rows),
                       ("correction", correction_rows), ("entity_quiz", quiz_rows),
                       ("refusal", refusal_rows), ("sft_long", long_rows)]:
        tr, ev = split(rows)
        write_jsonl(f"{OUT}/{name}.jsonl", tr)
        write_jsonl(f"{OUT}/eval/{name}_eval.jsonl", ev)

    write_jsonl(f"{OUT}/style_scp.jsonl", style_rows)

    stats = {"qa": len(qa_rows), "judge": len(judge_rows),
             "manual": len(manual_rows), "sft": len(sft_rows),
             "correction": len(correction_rows), "entity_quiz": len(quiz_rows),
             "refusal": len(refusal_rows), "sft_long": len(long_rows),
             "style": len(style_rows)}
    with open(f"{OUT}/stats.json", "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=1)
    print(stats)


if __name__ == "__main__":
    main()
