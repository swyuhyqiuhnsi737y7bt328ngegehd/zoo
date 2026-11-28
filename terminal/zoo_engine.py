# SPDX-License-Identifier: Apache-2.0
# -*- coding: utf-8 -*-
"""
《动物园巡逻计划》上帝视角主持引擎
严格依据知识库《动物园巡逻计划》完整游戏设定文档（第四、五、八章）
仅本地运行，无网络依赖。
"""
import json, os, sys, argparse

STATE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "zoo_state.json")

PARKS = ["狮虎山", "灵长馆", "爬行馆", "海洋馆", "大象园区", "百鸟园"]

DIFF = {
    "入门": {"mul": 0.3, "cap": 40,  "decay": True,  "hidden": False},
    "简单": {"mul": 0.6, "cap": 70,  "decay": True,  "hidden": False},
    "普通": {"mul": 1.0, "cap": 100, "decay": True,  "hidden": False},
    "困难": {"mul": 1.3, "cap": 100, "decay": 0.5,   "hidden": False},
    "地狱": {"mul": 1.6, "cap": 100, "decay": False, "hidden": True},
}

STAGES = [(0, 20, "清醒"), (21, 40, "耳语"), (41, 60, "凝视"),
          (61, 80, "侵蚀"), (81, 99, "同化"), (100, 100, "转化")]

SCENES = ["正常状态", "黑夜状态", "猩红状态", "扭曲状态"]


def default_state(difficulty="普通", name="（空）"):
    parks = {p: {"lock": "开放园区", "anomaly": "正常园区"} for p in PARKS}
    parks["大象园区"]["lock"] = "封锁园区"   # 设定 6.1：初始大象园区封锁/封锁路段
    return {
        "difficulty": difficulty,
        "name": name,
        "night": 1,
        "scene": "黑夜状态",
        "cp": 0.0,
        "parks": parks,
        "_road_block": "大象园区外围路段",
        "flags": {},
        "log": [],
        "notes": [],
        "signatures": [name],
    }


def load():
    if not os.path.exists(STATE_PATH):
        save(default_state())
    with open(STATE_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def save(s):
    with open(STATE_PATH, "w", encoding="utf-8") as f:
        json.dump(s, f, ensure_ascii=False, indent=2)


def stage(cp):
    for lo, hi, nm in STAGES:
        if lo <= cp <= hi:
            return nm
    return "转化"


def check(s):
    """联动规则检查：3+异常园区 -> 猩红；猩红异常归零 -> 回落黑夜"""
    ab = [p for p in PARKS if s["parks"][p]["anomaly"] == "异常园区"]
    s["flags"]["_abnormal_count"] = len(ab)
    s["flags"]["_abnormal_list"] = ab
    if len(ab) >= 3 and s["scene"] in ("黑夜状态", "正常状态"):
        s["scene"] = "猩红状态"
        s["flags"].setdefault("_events", []).append(
            f"第{s['night']}夜：异常园区达{len(ab)}个，场景升为猩红状态")
    if len(ab) <= 2 and s["scene"] == "猩红状态" and s["flags"].get("_force_crimson") is not True:
        s["scene"] = "黑夜状态"
        s["flags"].setdefault("_events", []).append(
            f"第{s['night']}夜：异常园区降至{len(ab)}个，猩红状态回落黑夜")
    if s["cp"] >= 100:
        s["flags"]["_dead"] = "D15 最后一任"
    return s


def w(t):
    """按东亚字符宽度补齐，保证终端对齐"""
    import unicodedata
    n = 0
    for ch in t:
        n += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return n


def pad(t, width=52):
    return t + " " * max(0, width - w(t))


def panel(s):
    d = DIFF[s["difficulty"]]
    lines = []
    lines.append("╔" + "═" * 52 + "╗")
    lines.append("║" + pad(f" 第 {s['night']} 夜　　{s['scene']}　　{s['difficulty']}模式") + "║")
    if not d["hidden"]:
        cp = s["cp"]
        bar_n = int(min(cp, 100) / 5)
        bar = "█" * bar_n + "·" * (20 - bar_n)
        lines.append("║" + pad(f" CP {cp:5.1f}% {bar} {stage(cp)}") + "║")
    else:
        lines.append("║" + pad(" CP ██ 无读数（地狱：数值与阶段均不显示）") + "║")
    lines.append("╠" + "═" * 52 + "╣")
    for p in PARKS:
        st = s["parks"][p]
        mark = "■" if st["anomaly"] == "异常园区" else "□"
        lines.append("║" + pad(f" {mark} {p}　{st['lock']}　{st['anomaly']}") + "║")
    ab = s["flags"].get("_abnormal_list", [])
    lines.append("║" + pad(f" 异常园区 {len(ab)} 个　相邻路段：{s['flags'].get('_road_block','—')}") + "║")
    lines.append("╚" + "═" * 52 + "╝")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd")
    ap.add_argument("a", nargs="?", default=None)
    ap.add_argument("b", nargs="?", default=None)
    ap.add_argument("c", nargs="?", default=None)
    ap.add_argument("--d", default=None)
    ap.add_argument("--n", default=0.0, type=float)
    ap.add_argument("--note", default=None)
    args = ap.parse_args()

    s = load()

    if args.cmd == "init":
        s = default_state(args.a or "普通", args.b or "（空）")
        save(s)
        print(panel(s))
        return

    if args.cmd == "status":
        if not args.b or args.b == "show":
            print(json.dumps(s, ensure_ascii=False, indent=2) if args.b == "json" else panel(s))
        return

    if args.cmd == "cp":
        d = DIFF[s["difficulty"]]
        raw = args.n
        delta = raw * d["mul"]
        if raw > 0:
            if d["decay"] is False:
                pass  # 地狱：一旦上升永不下降，但仍受上限约束
            s["cp"] = min(d["cap"], s["cp"] + delta)
        else:
            if d["decay"] is True:
                s["cp"] = max(0.0, s["cp"] + delta * d["mul"])
            elif isinstance(d["decay"], float):
                s["cp"] = max(0.0, s["cp"] + delta * d["mul"] * d["decay"])
            else:
                pass  # 地狱不可下降
        s = check(s)
        s["log"].append(f"CP {raw:+.1f} (实际{delta:+.2f}) → {s['cp']:.1f}%  {args.a or ''}")
        save(s)
        print(f"实际变化 {delta:+.2f} → CP {s['cp']:.1f}% ({stage(s['cp'])})")
        if s["flags"].get("_dead"):
            print("!!! 判定：", s["flags"]["_dead"])
        return

    if args.cmd == "park":
        p, kv = args.a, args.b
        if p not in s["parks"]:
            print("无此园区"); return
        if kv and "=" in kv:
            k, v = kv.split("=", 1)
            s["parks"][p][k] = v
        s = check(s)
        save(s)
        print(panel(s))
        return

    if args.cmd == "scene":
        if args.a in SCENES:
            s["scene"] = args.a
            s["flags"]["_force_crimson"] = (args.a == "猩红状态")
        s = check(s); save(s); print(panel(s)); return

    if args.cmd == "night":
        s["night"] = int(args.a) if args.a else s["night"] + 1
        save(s); print(panel(s)); return

    if args.cmd == "dawn":
        # 凌晨5:30 黎明压制：所有状态向正常回落一级
        order = ["扭曲状态", "猩红状态", "黑夜状态", "正常状态"]
        i = order.index(s["scene"]) if s["scene"] in order else 2
        s["scene"] = order[min(i + 1, 3)]
        s["flags"]["_force_crimson"] = False
        s["flags"].setdefault("_events", []).append(f"第{s['night']}夜 5:30 黎明压制 → {s['scene']}")
        save(s); print(panel(s)); return

    if args.cmd == "flag":
        if args.a and "=" in args.a:
            k, v = args.a.split("=", 1)
            s["flags"][k] = v
        elif args.a:
            s["flags"][args.a] = True
        save(s)
        print("flags:", {k: v for k, v in s["flags"].items() if not k.startswith("_")})
        return

    if args.cmd == "note":
        s["notes"].append(args.a or "")
        save(s); print("手册笔记 +1：", args.a); return

    if args.cmd == "sign":
        s["signatures"].append(args.a or "")
        save(s)
        print("签名栏：")
        for i, x in enumerate(s["signatures"], 1):
            print(f"  {i}. {x}")
        return

    print("未知命令")


if __name__ == "__main__":
    main()
