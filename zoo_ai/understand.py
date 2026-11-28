# SPDX-License-Identifier: Apache-2.0
# -*- coding: utf-8 -*-
"""意图解析：把自由输入压成可结算的动作。"""
from __future__ import annotations

import re
from dataclasses import dataclass

ALIASES = {
    "狮虎山": ["狮虎山", "虎山", "狮山", "老虎", "狮子"],
    "灵长馆": ["灵长馆", "灵长", "猩猩", "黑猩猩"],
    "爬行馆": ["爬行馆", "爬行", "蟒蛇", "蛇馆"],
    "海洋馆": ["海洋馆", "水族馆", "水母", "海豚"],
    "大象园区": ["大象园区", "大象", "象园", "象馆"],
    "百鸟园": ["百鸟园", "鸟园", "百鸟", "鸟"],
    "值班室": ["值班室", "值班", "门卫室", "门卫"],
}

VERBS = {
    "move": r"去|前往|走向|走到|进入|进入|过去|回|到",
    "look": r"看|盯|注视|观察|望|瞧",
    "read": r"翻|读|看手册|查阅|查",
    "wait": r"等|停留|待|站",
    "run": r"跑|逃|撤|离开|退出",
    "hide": r"躲|藏|反锁|锁门",
    "answer": r"回答|答|说出|输入",
    "sign": r"签名|写下|写上",
    "listen": r"听",
    "think": r"想|思考|回想",
}


@dataclass
class Intent:
    kind: str
    target: str = ""
    arg: str = ""
    raw: str = ""

    def __str__(self) -> str:
        return f"{self.kind}({self.target or self.arg})"


def find_target(text: str) -> str:
    for canon, words in ALIASES.items():
        for w in words:
            if w in text:
                return canon
    return ""


def parse(text: str) -> Intent:
    raw = text.strip()
    t = raw
    target = find_target(t)

    if re.search(r"(我|你)?不知道|不清楚|不确定", t):
        return Intent("answer", arg="我不知道", raw=raw)
    if re.search(r"签名|写下名字|写上名字", t):
        m = re.search(r"(?:写|签)(?:下|上)?(?:名字)?[：: ]?([^\s，。]{1,12})", t)
        return Intent("sign", arg=m.group(1) if m else "", raw=raw)
    if re.search(VERBS["read"], t):
        return Intent("read", target=target, raw=raw)
    if re.search(r"躲|藏|反锁|锁门", t):
        return Intent("hide", target=target, raw=raw)
    if re.search(r"^跑|逃|撤|快走|离开", t):
        return Intent("run", target=target, raw=raw)
    if re.search(r"等|停留|待着|站着", t):
        m = re.search(r"(\d+)\s*(秒|分钟)", t)
        return Intent("wait", target=target, arg=m.group(0) if m else "30秒", raw=raw)
    if re.search(VERBS["listen"], t):
        return Intent("listen", target=target, raw=raw)
    if re.search(r"回答|答|输入|说[：:]", t):
        m = re.search(r"[：:]\s*(.+)$", t)
        return Intent("answer", arg=(m.group(1).strip() if m else ""), raw=raw)
    if re.search(VERBS["look"], t):
        return Intent("look", target=target, raw=raw)
    if re.search(VERBS["move"], t) or target:
        return Intent("move", target=target, raw=raw)
    if re.search(r"手册|条例|规则", t):
        return Intent("read", raw=raw)
    return Intent("unknown", target=target, raw=raw)
