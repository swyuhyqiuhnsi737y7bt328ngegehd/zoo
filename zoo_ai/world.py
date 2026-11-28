# SPDX-License-Identifier: Apache-2.0
# -*- coding: utf-8 -*-
"""封闭世界词表：这座动物园里允许出现的东西。

来源：知识库正文中实际出现过的名词。数据生成、语言层提示词、事实闸门
共用这一份词表——模型没有"自由发挥"的名额。
"""
from __future__ import annotations

import re
from typing import List

ANIMALS = [
    "老虎", "虎群", "狮子", "狮群", "猫科动物", "黑猩猩", "网纹蟒", "蟒蛇",
    "水母", "鸟", "鸟群", "乌鸦", "大象", "海豚", "动物",
]

PLACES = [
    "狮虎山", "灵长馆", "爬行馆", "海洋馆", "水族馆", "大象园区", "百鸟园",
    "值班室", "门卫室", "走廊", "连廊", "铁棚", "斜坡", "闸机", "笼舍", "兽笼",
    "围栏", "玻璃幕墙", "观察点", "控制终端", "海豚表演池", "检修井",
    "下行通道", "镜面水母养殖池", "喷泉", "通风管道", "园区", "大门", "正门",
]

OBJECTS = [
    "手册", "工牌", "终端", "打卡柱", "手电", "电池", "水杯", "镜子", "等身镜",
    "纸条", "贴纸", "锁链", "钥匙", "灯", "路灯", "矮柱灯", "玻璃", "水面",
    "地图板", "时钟", "手表", "闸门", "指示牌", "屏幕", "字符",
]

ABSTRACT = [
    "镜面模因", "认知污染", "CP", "猩红状态", "黑夜状态", "扭曲状态", "正常状态",
    "封锁园区", "异常园区", "开放路段", "封锁路段", "认知隔离墙", "记忆锚点",
    "规则0", "签名栏", "手册条目", "镜面回响", "面壁者", "管道潜行者",
    "镜像残影", "笑面倒影", "百鸟园凝视者", "认知污染区", "收容矩阵",
    "自动运行系统", "清醒笔记", "记忆碎片", "销毁协议", "协议7",
]

PEOPLE = [
    "老周", "第一任", "第二任", "第三任", "林██", "第四任", "第五任", "第六任",
    "第七任", "巡逻员", "门卫", "调查组", "前任", "接替者",
]

COLORS = ["猩红", "暗红色", "红色", "蓝色", "绿色", "白色", "黑色", "灰色"]
ALLOWED_COLOR_WORDS = {(c if c.endswith("色") else c + "色") for c in COLORS} | {"猩红", "暗红", "蓝色光"}

BLACKLIST = {
    # 动物
    "猫头鹰", "狗", "兔子", "鹿", "狼", "狐狸", "熊猫", "孔雀", "鹦鹉",
    "海豹", "鲸", "鲨鱼", "乌龟", "青蛙", "蝴蝶", "蜜蜂", "蜘蛛", "蝙蝠",
    "松鼠", "刺猬", "鳄鱼", "河马", "犀牛", "长颈鹿", "斑马", "袋鼠", "企鹅",
    "海鸥", "鸽子", "麻雀", "火烈鸟", "猴子", "猴群", "虎妈妈", "狮子妈妈",
    # 物件
    "彩球", "气球", "玩具", "铃铛", "蜡烛", "十字架", "玩偶", "风铃", "面具",
    "收音机", "摄像机", "摄像头", "手机", "相机", "玻璃球",
    # 颜色
    "墨绿色", "蔚蓝色", "金色", "银色", "紫色", "橙色", "七彩色", "彩虹色",
    # 术语/单位
    "反差值", "环境空距", "隐秘状态", "手册更新", "抓挠", "currentPage",
    "记录员", "匿名提供者", "系统异常", "单位：秒",
}

SPECIES_SUFFIX = ("鸡", "鹰", "鹦鹉", "孔雀", "鹤", "鸭", "鹅", "燕", "雀", "鱼",
                  "豹", "狼", "鹿", "熊", "猴", "蛇", "蛙", "龟", "虾", "蟹",
                  "鲸", "鲨", "猫", "犬", "马", "牛", "羊")

PARK_ENTITIES = {
    "狮虎山": ["老虎", "虎群", "狮子", "狮群", "猫科动物", "玻璃幕墙", "笼舍", "兽笼", "围栏", "路灯"],
    "灵长馆": ["黑猩猩", "灵长馆", "玻璃", "手印", "温度", "面壁者", "值班室"],
    "爬行馆": ["网纹蟒", "蟒蛇", "通风管道", "管道", "鳞片", "热源", "爬行馆", "刮擦声"],
    "海洋馆": ["水母", "海豚", "水面", "玻璃幕墙", "蓝光", "镜面水母", "B2层", "养殖池", "检修井"],
    "大象园区": ["大象", "等身镜", "镜子", "围栏", "贴纸", "锁链", "纸条", "笼舍"],
    "百鸟园": ["鸟", "鸟群", "乌鸦", "喷泉", "叫声", "水面", "鸟鸣"],
    "值班室": ["终端", "手册", "地图板", "水杯", "时钟", "门", "屏幕"],
}


def lexicon() -> List[str]:
    return ANIMALS + PLACES + OBJECTS + ABSTRACT + PEOPLE


def is_known(term: str) -> bool:
    if term in BLACKLIST:
        return False
    return any(term in w or w in term for w in lexicon())


def unknown_terms(text: str) -> List[str]:
    """粗筛：黑名单 + 白名单外的物种词 + 非白名单颜色词。"""
    hits = [t for t in BLACKLIST if t in text]
    hits = [t for t in hits if not any(t != o and t in o for o in hits)]

    # 合法名词占用的区间先标记，避免把「猫科动物」判成「猫」
    spans = []
    for word in ANIMALS + ["蟒蛇", "乌鸦", "猫科动物"]:
        for m in re.finditer(re.escape(word), text):
            spans.append((m.start(), m.end()))
    for t in hits:
        for m in re.finditer(re.escape(t), text):
            spans.append((m.start(), m.end()))

    species = re.compile(r"[\u4e00-\u9fa5]{1,3}(?:" + "|".join(SPECIES_SUFFIX) + ")")
    for m in species.finditer(text):
        if any(m.start() < e and m.end() > s for s, e in spans):
            continue
        hits.append(m.group(0))

    color_chars = set("红绿蓝黄黑白灰紫橙金银墨彩青褐棕")
    for m in re.finditer("色", text):
        i = m.start()
        if i == 0 or text[i - 1] not in color_chars:
            continue
        window = text[max(0, i - 2):i + 1]
        if any(window[-k:] in ALLOWED_COLOR_WORDS for k in range(1, len(window) + 1)):
            continue
        hits.append(window[-2:] if len(window) >= 2 else window)
    return sorted(set(hits))


if __name__ == "__main__":
    print(len(lexicon()), "个词，", len(BLACKLIST), "个黑名单")
    for t in ["鸟群有蓝面锦鸡、绿翅短脚鹦鹉、大孔雀、黑脸幼鹰。",
              "它看起来像一只正常猫科动物。",
              "一只猫头鹰站在蟒蛇旁边。",
              "七色彩球在墨绿色的天空下。"]:
        print(unknown_terms(t), "<-", t)
