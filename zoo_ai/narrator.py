# SPDX-License-Identifier: Apache-2.0
# -*- coding: utf-8 -*-
"""叙事合成：SCP 文风——临床、克制、数字先行，人声突然出现又消失。"""
from __future__ import annotations

import random
from typing import List

from . import rules
from .state import GameState

OPENERS = {
    "正常状态": [
        "记录时间 {clock}。园区照明正常，无异常波动。",
        "记录时间 {clock}。风速 1.2m/s，气温 11.8℃。一切按既定路线运行。",
    ],
    "黑夜状态": [
        "记录时间 {clock}。路灯间距 18 米，与图纸一致。",
        "记录时间 {clock}。除巡逻员外，园区内无活动热源。",
        "记录时间 {clock}。值班日志页码已模糊。此前无异常。",
    ],
    "猩红状态": [
        "记录时间 {clock}。天空呈暗红色，色值超出本系统标定范围。",
        "记录时间 {clock}。所有动物同时停止发声。持续时间已超出正常阈值。",
        "记录时间 {clock}。反光面数量较上一次记录增加。本系统无法解释。",
    ],
    "扭曲状态": [
        "记录时间 {clock}。本行文字在写入后被修改过。",
        "记录时间 {clock}。走廊长度与图纸不符。门牌号重复出现。",
        "记录时间 {clock}。本系统无法确认当前所在位置。以下内容由巡逻员口述补录。",
    ],
}

PARK_IMAGERY = {
    "狮虎山": [
        "玻璃幕墙内侧有新出现的手印，尺寸小于成年男性。计数无法完成。",
        "虎群全部趴在笼内最远离玻璃的一侧，耳朵后贴。没有一只抬头。",
        "镀膜玻璃把虎的凝视反射回园区本身。你站在反射的交点上。",
        "笼舍深处传来一声低吼，比正常音高低一个八度。声源定位失败。",
    ],
    "灵长馆": [
        "黑猩猩全部面壁站立。面部朝向墙壁，未见五官。",
        "馆内温度比其他园区低 4.2℃。制冷设备未启动。",
        "玻璃内侧有手印，很小，像婴儿的手。灵长馆没有婴儿动物。",
        "其中一只在你经过时转过头来。它的脸平滑，没有起伏。",
    ],
    "爬行馆": [
        "通风管道内传出鳞片刮擦金属的声音。多方向同时出现。",
        "系统显示：爬行馆为空置状态。蟒蛇已不被识别为生物。",
        "管道拐角处的灰尘有拖行痕迹，宽度约 18 厘米。",
        "热成像在管道层捕捉到一个 31℃ 的长条形热源。它没有移动。",
    ],
    "海洋馆": [
        "水母区方向有微弱蓝光，不在游览路线上。蓝光频率约为每分钟 11 次。",
        "水母群同步律动，组成一个近似圆形的几何图形。随后散开。",
        "水面自发出现涟漪。空调出风口无风。",
        "玻璃幕墙外侧出现冷凝水。环境温度 12℃，露点不成立。",
    ],
    "大象园区": [
        "空笼中央立着一面等人高的镜子。镜面覆盖着叠加的血字。",
        "围栏贴纸每天早上自动更新。今天多了一行昨天不存在的字。",
        "镜面里有很多字，全部是同一句：我不知道。笔迹不同。",
        "锁链是新的。锁孔里没有钥匙，也没有被撬动的痕迹。",
    ],
    "百鸟园": [
        "鸟群停止鸣叫，同时转头，朝向同一方向。",
        "鸟鸣从合唱变成齐唱：同一音节，同时开始，同时停止。",
        "中央喷泉的水面很平。平得不像是露天的水。",
        "一只乌鸦重复了一个音节。听起来像你的名字。",
    ],
    "值班室": [
        "值班室的门可以反锁。锁舌咬合的声音比想象中响。",
        "墙上的全园地图板亮着。六个园区的指示灯间距均匀。",
        "桌上有一只水杯，杯底朝上。杯底刻着一个名字。",
        "终端屏幕的刷新率是 60Hz。你数过。你不该数这个。",
    ],
}

HANDS = [
    "别在一个地方站太久。——林",
    "正确。别给它看清你的机会。——第一任",
    "我看得太久了。现在它在看我。——第四任，7 月 14 日",
    "它在试探。它在找规则的空隙。保护那个例外。——第二任",
    "不要数。不要数有几个名字。——第五任",
    "如果你在读这一行，说明你已经开始怀疑自己了。这是好事。",
    "手册不会骗你。写手册的人会。",
]

CLOSERS = {
    "清醒": ["未检测到异常。建议继续巡逻。", "本系统记录完毕。"],
    "耳语": ["……以上记录经复核无误。", "你听见的第二个脚步声不在记录内。"],
    "凝视": ["本系统建议你不要回头确认。", "记录已保存。保存时间被修改过。"],
    "侵蚀": ["以下内容可能不是本系统写的。", "记录人一栏是空的。"],
    "同化": ["你已阅读本段。本段因此成立。", "以上为你的原话。你不记得说过。"],
    "转化": ["……", "记录终止。"],
}

ACTIONS = {
    "arrive": [
        "你到达{where}。{img}",
        "{where}。{img}",
    ],
    "look": [
        "你看着{where}。{img} 持续时间超过五秒。",
        "你停在{where}的观察点。{img}",
    ],
    "checkin": [
        "打卡完成。终端响了一声，很短。{img}",
        "第 {n} 个打卡点。{where}的灯亮着，没有别的。{img}",
    ],
    "warn": ["{line}"],
    "hide": ["你反锁了{where}的门。{img} 门外的脚步声停在三步之外。"],
    "read": [
        "你翻开手册。纸页比刚才厚了一点。{img}",
        "手册停在页码模糊的一页。{img}",
        "你用手指按住一行字，防止它自己移动。{img}",
    ],
    "radio": [
        "对讲机响了一下。红灯灭掉之前，里面传出的是你的呼吸。{img}",
        "你按下对讲机侧面的旋钮。{img} 频道里没有人。",
    ],
    "chase": [
        "你保持移动。身后的声音停在三步之外，又近了一步。{img}",
        "你不敢回头。脚步声在你停下之后，多走了一步才停。{img}",
    ],
    "mirror": [
        "走廊的镜子把你分成两个。左边的那个先动了。{img}",
        "镜面回响：墙壁从混凝土渐变为镜面。{img}",
        "你在镜子里看见一句用血写的话，笔迹和你的一样。{img}",
    ],
    "descend": [
        "下行通道的墙壁从混凝土渐变为镜面。{img}",
        "你数着台阶往下走。数到一半，台阶开始重复。{img}",
    ],
    "dawn": [
        "5:30。天光从铁棚缝隙里压下来。{img}",
        "天快亮了。所有灯同时熄灭，又同时亮起。{img}",
    ],
    "intercom": [
        "系统播报：请维持当前路线。{img}",
        "系统播报停顿了两秒，然后用你的声音念出下一句。{img}",
    ],
}


def _pick(rng: random.Random, seq):
    return rng.choice(seq)


def compose(st: GameState, beat: str = "arrive", where: str | None = None,
            seed: int | None = None, extra: str = "") -> str:
    rng = random.Random(seed if seed is not None else hash((st.night, st.t, st.location, beat)))
    here = where or st.location
    img = _pick(rng, PARK_IMAGERY.get(here, PARK_IMAGERY["值班室"]))
    img = img.format(n=rng.randint(3, 17))

    tpl = ACTIONS.get(beat)
    if tpl:
        body = _pick(rng, tpl).format(
            where=here, img=img, n=st.flags.get("_checkin_count", 1))
    else:
        body = img

    head = _pick(rng, OPENERS[st.scene]).format(clock=st.clock(), n=rng.randint(2, 9))
    tail = _pick(rng, CLOSERS.get(st.stage(), CLOSERS["清醒"]))

    parts = [head, body]
    if extra:
        parts.append(extra)
    if rng.random() < 0.45:
        parts.append("（手册空白处有新出现的字：*%s*）" % _pick(rng, HANDS))
    parts.append(tail)
    return "\n\n".join(p for p in parts if p)


def compose_long(st: GameState, seed: int | None = None) -> str:
    """长记录：300–500 字，多个场景节拍拼接，事实仍只来自状态。"""
    rng = random.Random(seed if seed is not None else hash((st.night, st.t, "long")))
    here = st.location
    beats = rng.sample(["arrive", "look", "radio", "read", "intercom", "mirror", "descend"], 6)
    paras = [_pick(rng, OPENERS[st.scene]).format(clock=st.clock(), n=rng.randint(2, 9))]
    for b in beats:
        text = compose(st, b, here, seed=rng.randint(0, 10**6))
        blocks = [x for x in text.split(chr(10) + chr(10)) if x.strip()]
        if len(blocks) >= 2:
            paras.append(blocks[1])
    while len("".join(paras)) < 300:
        text = compose(st, rng.choice(["look", "read", "intercom", "mirror"]), here,
                       seed=rng.randint(0, 10**6))
        blocks = [x for x in text.split(chr(10) + chr(10)) if x.strip()]
        if len(blocks) >= 2:
            paras.append(blocks[1])
        else:
            break
    if rng.random() < 0.7:
        paras.append("（手册空白处有新出现的字：*%s*）" % _pick(rng, HANDS))
    paras.append(_pick(rng, CLOSERS.get(st.stage(), CLOSERS["清醒"])))
    return (chr(10) + chr(10)).join(paras)


def compose_route(st: GameState, seed: int | None = None) -> str:
    """路线长记录：600–1000 字，覆盖 3–4 个园区，事实仍只来自状态。"""
    rng = random.Random(seed if seed is not None else hash((st.night, st.t, "route")))
    parks = [st.location] + rng.sample([p for p in rules.PARKS if p != st.location], 4)
    paras = [_pick(rng, OPENERS[st.scene]).format(clock=st.clock(), n=rng.randint(2, 9))]
    bridges = ["十二分钟后。", "又过了十分钟。", "下一站。", "路线继续。", "你没有停。"]
    for i, p in enumerate(parks):
        if i:
            paras.append(_pick(rng, bridges))
        imgs = rng.sample(PARK_IMAGERY[p], 4)
        park = st.parks[p]
        paras.append(f"{p}，{park.lock}，{park.anomaly}。")
        paras.append(imgs[0].format(n=rng.randint(3, 17)))
        paras.append(imgs[1].format(n=rng.randint(3, 17)))
        paras.append(imgs[2].format(n=rng.randint(3, 17)))
        paras.append(imgs[3].format(n=rng.randint(3, 17)))
        if rng.random() < 0.6:
            paras.append(_pick(rng, ACTIONS[rng.choice(["read", "intercom", "radio"])]).format(
                where=p, img="", n=0).strip())
    if rng.random() < 0.8:
        paras.append("（手册空白处有新出现的字：*%s*）" % _pick(rng, HANDS))
    paras.append(_pick(rng, CLOSERS.get(st.stage(), CLOSERS["清醒"])))
    text = (chr(10) + chr(10)).join(p for p in paras if p)
    return text


def compose_scoped(st: GameState, where: str, seed: int | None = None) -> str:
    """单园区记录：300–500 字，只写当前所在园区，不遍历全园。"""
    rng = random.Random(seed if seed is not None else hash((st.night, st.t, where, "scoped")))
    imag = PARK_IMAGERY.get(where, PARK_IMAGERY["值班室"])
    park = st.parks.get(where)
    paras = [_pick(rng, OPENERS[st.scene]).format(clock=st.clock(), n=rng.randint(2, 9))]
    if park:
        paras.append(f"{where}，{park.lock}，{park.anomaly}。")
    pool = list(imag)
    rng.shuffle(pool)
    i = 0
    while len((chr(10) + chr(10)).join(paras)) < 300 and i < len(pool):
        paras.append(pool[i].format(n=rng.randint(3, 17)))
        i += 1
    j = 0
    while len((chr(10) + chr(10)).join(paras)) < 300 and j < 3:
        t2 = compose(st, ["read", "radio", "intercom", "look"][j % 4], where,
                     seed=rng.randint(0, 10**6))
        blocks = [x for x in t2.split(chr(10) + chr(10)) if x.strip()]
        if len(blocks) >= 2:
            paras.append(blocks[1])
        j += 1
    if rng.random() < 0.5:
        paras.append(_pick(rng, ACTIONS[rng.choice(["radio", "intercom"])]).format(
            where=where, img="", n=0).strip())
    if rng.random() < 0.6:
        paras.append("（手册空白处有新出现的字：*%s*）" % _pick(rng, HANDS))
    paras.append(_pick(rng, CLOSERS.get(st.stage(), CLOSERS["清醒"])))
    return (chr(10) + chr(10)).join(p for p in paras if p)


def manual_entry(title: str, body: str, polluted: bool = False) -> str:
    """生成一条手册条目（可含污染），格式与真条目完全一致。"""
    header = f"【{title}】"
    if polluted:
        return f"{header}\n{body}\n\n（本条目的字体与其余条目一致。页码处的油墨略新。）"
    return f"{header}\n{body}"
