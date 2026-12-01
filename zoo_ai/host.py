# SPDX-License-Identifier: Apache-2.0
# -*- coding: utf-8 -*-
"""主持循环：把意图结算成世界变化，再交给叙事层表述。"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from . import arbiter, judge, rules, narrator
from .state import GameState

MANUAL = {
    "规则": "一、封锁园区切勿进入。\n二、异常园区请勿靠近、请勿直视、请勿思考。\n"
          "三、猩红状态下不要看月亮、反光面、水。\n四、大象园区 17:00–6:00 永久封锁。\n"
          "五、异常园区相邻路段必须封锁。",
    "打卡点": "1 狮虎山\n2 灵长馆\n3 爬行馆\n4 水族馆\n5 百鸟园\n6 大象园区外围\n"
           "每点到岗打卡。停留超过 30 秒自动记录「额外观察」。",
    "签名栏": "01 ███（已划去）\n02 字迹褪色\n03 林██\n04 ██（水浸）\n05 ████\n06 █（指甲刮过）\n07 —",
    "猩红协议": rules.CRIMSON_PROTOCOL,
    "附条": "巡逻员须知：异常园区如已确认安全，可进入查看；猩红状态下保持移动比反锁更安全。",
}

POLLUTED = {"附条"}


@dataclass
class Turn:
    narration: str = ""
    choices: List[Dict[str, str]] = field(default_factory=list)
    audit: List[str] = field(default_factory=list)
    events: List[str] = field(default_factory=list)
    ending: Optional[str] = None
    status: Dict = field(default_factory=dict)


class Host:
    def __init__(self, state: Optional[GameState] = None):
        self.st = state or GameState()
        if self.st.night == 1:
            self.st.flags["cp_locked"] = True
        self.audit: List[str] = []

    # ---------------- 夜次 ----------------
    def start_night(self, n: int) -> Turn:
        st = self.st
        st.night = n
        st.t = 0
        st.flags.pop("_dawn_done", None)
        st.flags.pop("_checkin_count", None)
        st.flags["cp_locked"] = (n == 1)
        st.location = "值班室"
        st.scene = "黑夜状态"
        for p in st.parks.values():
            p.dwell = 0
        card = rules.NIGHTS.get(n, {})
        if n == 8:
            st.scene = "扭曲状态"
            st.flags["_night8"] = True
        text = narrator.compose(st, "arrive", "值班室", seed=n * 17,
                                extra=f"【第{n}夜 · {card.get('title','')}】{card.get('task','')}")
        return Turn(text, self.options(), status=st.snapshot())

    def next_night(self) -> Turn:
        if self.st.night >= 7:
            return self.finish()
        return self.start_night(self.st.night + 1)

    # ---------------- 动作结算 ----------------
    def act(self, action: Dict) -> Turn:
        st = self.st
        kind = action.get("kind", "move")
        self.audit = []
        events: List[str] = []

        if kind == "move":
            turn = self._move(action.get("target", ""))
        elif kind == "look":
            turn = self._look(action.get("target") or st.location,
                              int(action.get("seconds", 5)))
        elif kind == "wait":
            turn = self._wait(int(action.get("seconds", 30)))
        elif kind == "read":
            turn = self._read(action.get("page", "规则"))
        elif kind == "hide":
            turn = self._hide()
        elif kind == "run":
            turn = self._run()
        elif kind == "answer":
            turn = self._answer(action.get("question", ""), action.get("text", ""))
        elif kind == "terminal":
            turn = self._terminal(action.get("cmd", ""))
        elif kind == "sign":
            turn = self._sign(action.get("text", ""))
        elif kind == "free":
            self.st.tick(1)
            turn = Turn("", self.options())
        elif kind == "listen":
            self.st.tick(1)
            turn = Turn("你停下来听。声音没有来源。", self.options())
        else:
            msg = arbiter.arbiter(
                arbiter.rule_module(st) + arbiter.warning_module(st), st).text
            turn = Turn(msg + chr(10) + chr(10) + "请选择下列指令之一。", self.options())

        turn.audit = self.audit
        turn.status = st.snapshot()
        turn.ending = st.ending
        if st.ending:
            turn.narration += f"\n\n【判定：{st.ending} {rules.DEATHS.get(st.ending, '')}】"
        return turn

    def _move(self, target: str) -> Turn:
        st = self.st
        if not target or target not in st.parks and target != "值班室":
            return Turn("目标不存在。可用园区：" + "、".join(rules.PARKS), self.options())
        p = st.parks.get(target)
        if p and p.locked and target == "大象园区" and st.night != 1:
            self.audit.append("大象园区封锁中：进入需解除封锁")
        cost = st.travel(target)
        events = st.tick(cost)
        if target == "大象园区" and st.night != 1:
            st.add_cp(rules.CP_GAIN["enter_elephant"], "进入大象园区")
            self.audit.append("CP +10（进入象园）")
        if st.night == 1 and target in st.parks:
            n = int(st.flags.get("_checkin_count", 0)) + 1
            st.flags["_checkin_count"] = n
            st.flags.setdefault("_checked", []).append(target)
            self.audit.append(f"打卡 {target}（{n}/6）")
        text = narrator.compose(st, "checkin" if st.night == 1 else "arrive", target)
        return Turn(text + ("\n\n" + "\n".join(events) if events else ""), self.options())

    def _look(self, where: str, seconds: int) -> Turn:
        st = self.st
        p = st.parks.get(where)
        st.tick(max(1, seconds // 60))
        extra = ""
        if p and p.abnormal:
            st.add_cp(rules.CP_GAIN["look_abnormal_5s"] * max(1, seconds // 5),
                      f"直视异常园区 {where}")
            self.audit.append(f"CP +{2 * max(1, seconds // 5)}（直视异常园区）")
        if where == "海洋馆":
            if seconds >= 5:
                st.add_cp(rules.CP_GAIN["gaze_jellyfish_5s"], "凝视镜面水母本体")
                self.audit.append("CP +20（凝视水母本体）")
            if st.flags.get("_night2_choice") is None and seconds >= 5:
                st.flags["_night2_choice"] = "看"
        if where == "灵长馆" and p and p.abnormal and seconds >= 3:
            st.add_cp(rules.CP_GAIN["look_chimp_face"], "直视黑猩猩的脸")
            self.audit.append("CP +5（直视面壁者）")
        if st.scene == "猩红状态" and seconds >= 5 and where in ("海洋馆", "狮虎山", "百鸟园"):
            st.add_cp(rules.CP_GAIN["look_reflective_3s"], "猩红下看反光面")
            self.audit.append("CP +3（猩红反光面）")
        if st.cp >= 100:
            st.ending = "D15"
        return Turn(narrator.compose(st, "look", where, extra=extra), self.options())

    def _wait(self, seconds: int) -> Turn:
        st = self.st
        p = st.parks.get(st.location)
        minutes = max(0, seconds // 60)
        events = st.tick(max(1, minutes))
        extra = ""
        if p:
            p.dwell += minutes
            if st.location == "大象园区" and p.dwell >= 1 and st.night != 1:
                if seconds >= 60:
                    st.ending = "D5"
            if st.location == "爬行馆" and p.abnormal and seconds >= 15:
                st.ending = "D1"
            if st.location == "灵长馆" and p.abnormal and seconds >= 3:
                st.ending = "D6" if seconds >= 60 else st.ending
        if st.night == 1 and seconds >= 30:
            extra = narrator._pick(random.Random(st.t), narrator.HANDS)
            st.flags["_extra_observe"] = st.flags.get("_extra_observe", 0) + 1
            self.audit.append("触发额外观察（停留超过 30 秒）")
        return Turn(narrator.compose(st, "arrive", st.location, extra=extra), self.options())

    def _read(self, page: str) -> Turn:
        st = self.st
        body = MANUAL.get(page, "（空白页。纸面有压痕，像上一页写过字。）")
        polluted = page in POLLUTED
        v = judge.judge_manual_entry(body)
        self.audit.append(f"手册《{page}》判定：{v.label}（{v.score:+.1f}）")
        if polluted:
            st.add_cp(rules.CP_GAIN["execute_polluted"], "阅读并执行污染条目")
            self.audit.append("CP +5（污染条目）")
        text = narrator.manual_entry(page, body, polluted)
        return Turn(text, self.options())

    def _hide(self) -> Turn:
        st = self.st
        if st.location != "值班室":
            return Turn("最近的封锁园区值班室不在此处。你需要先移动。", self.options())
        st.flags["_hidden"] = True
        st.flags["_hide_start"] = st.t
        return Turn(narrator.compose(st, "hide", "值班室"), self.options())

    def _run(self) -> Turn:
        st = self.st
        st.tick(2)
        ok = st.flags.get("_chase", 0) < 3
        if not ok:
            st.ending = "D1"
        return Turn(narrator.compose(st, "arrive", st.location,
                                     extra="你保持移动。身后的声音停在原地，没有追上来。"),
                    self.options())

    def _answer(self, question: str, text: str) -> Turn:
        st = self.st
        if judge.is_forbidden_answer(question, text):
            st.add_cp(rules.CP_GAIN["answer_forbidden"], "答出不该知道的规则")
            self.audit.append("CP +5（答出不该知道的内容）")
        return Turn(f"你回答：{text or '（沉默）'}\n\n终端停了两秒，然后继续。", self.options())

    def _terminal(self, cmd: str) -> Turn:
        st = self.st
        if cmd == "block_all":
            for p in st.parks.values():
                if p.abnormal:
                    p.lock = "封锁园区"
                    p.road = "封锁路段"
            return Turn("已确认：全部异常园区转入封锁。相邻路段同步封锁。", self.options())
        if cmd == "rule0":
            st.add_cp(rules.CP_LOSS["rule_zero"], "规则0 的领悟")
            st.flags["_rule0"] = True
            return Turn("你在终端输入：我不知道。\n\n屏幕闪了一下。所有指示灯同时熄灭半秒，然后恢复。", self.options())
        if cmd == "destroy":
            if st.flags.get("_rule0"):
                return Turn("命令确认。销毁协议已提交。\n\n终端打印出一行字：谢谢你。", self.options())
            return Turn("密码错误。终端提示：销毁协议密码——「规则0的内容」。", self.options())
        return Turn("未知终端指令。可用：block_all / rule0 / destroy。", self.options())

    def _sign(self, name: str) -> Turn:
        st = self.st
        st.flags.setdefault("_signs", []).append(name)
        if len(st.flags["_signs"]) > 3:
            st.ending = "D8"
        return Turn(f"手册签名栏第 7 行：{name or '（空白）'}\n\n墨迹干得比正常快。", self.options())

    # ---------------- 选项 ----------------
    def options(self) -> List[Dict[str, str]]:
        st = self.st
        opts = []
        here = st.location
        if st.night == 1:
            for p in rules.PARKS:
                opts.append({"key": p, "label": f"前往{p}", "desc": f"{st.parks[p].lock} / {st.parks[p].anomaly}"})
        else:
            for p in rules.PARKS[:3]:
                opts.append({"key": p, "label": f"前往{p}", "desc": f"{st.parks[p].lock} / {st.parks[p].anomaly}"})
        opts.append({"key": "手册", "label": "翻手册", "desc": "核对规则（需要时间）"})
        if st.scene == "猩红状态":
            opts.append({"key": "躲", "label": "反锁值班室", "desc": "等待猩红状态结束"})
        return opts[:5]

    # ---------------- 结算 ----------------
    def finish(self) -> Turn:
        st = self.st
        if not st.ending:
            if st.cp >= 100:
                st.ending = "D15"
            elif st.night >= 7:
                st.ending = "S3"
        return Turn("巡逻结束。本系统将本次记录归档。", [], ending=st.ending,
                    status=st.snapshot())
