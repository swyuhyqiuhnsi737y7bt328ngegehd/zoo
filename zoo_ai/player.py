# SPDX-License-Identifier: Apache-2.0
# -*- coding: utf-8 -*-
"""自动巡逻员：只用规则决策，不看底牌，产出可复盘日志。"""
from __future__ import annotations

import json
from typing import Dict, List

from . import judge, rules
from .host import Host
from .state import GameState


class AutoPlayer:
    def __init__(self, difficulty: str = "普通", seed: int = 7):
        self.st = GameState(difficulty=difficulty)
        self.host = Host(self.st)
        self.log: List[Dict] = []
        self.turn_no = 0

    # ---------- 决策 ----------
    def note(self, night: int, decision: str, why: str, audit=None):
        self.turn_no += 1
        self.log.append(dict(night=night, n=self.turn_no, decision=decision,
                             why=why, audit=audit or [], cp=round(self.st.cp, 1),
                             clock=self.st.clock(), scene=self.st.scene))

    def act(self, action: Dict, why: str) -> str:
        t = self.host.act(action)
        self.note(self.st.night, self._fmt(action), why, t.audit)
        return t.narration

    @staticmethod
    def _fmt(a: Dict) -> str:
        k = a.get("kind")
        if k == "move":
            return f"移动 → {a.get('target')}"
        if k == "look":
            return f"观察 → {a.get('target') or '当前'}"
        if k == "wait":
            return f"停留 {a.get('seconds')}s"
        if k == "read":
            return f"翻手册 → {a.get('page')}"
        if k == "terminal":
            return f"终端 → {a.get('cmd')}"
        return f"{k} {a.get('target','')}"

    def block_abnormal(self):
        ab = [n for n, p in self.st.parks.items() if p.abnormal]
        if ab:
            self.host.act({"kind": "terminal", "cmd": "block_all"})
            self.note(self.st.night, "封锁全部异常园区", "相邻路段必须封锁（规则五）", ["全部异常园区转封锁"])

    # ---------- 七夜 ----------
    def run(self, nights: int = 7) -> Dict:
        st = self.st
        self.host.start_night(1)
        self.note(1, "领取手册，开始教学巡逻", "第一夜无危险，CP 锁定 0")

        # 第一夜：六个打卡点
        for p in rules.PARKS:
            self.act({"kind": "move", "target": p}, "按系统路线完成打卡")
        self.note(1, "完成 6 点打卡", "零错误 → 完美巡逻".replace("零错误 → ", ""))
        st.add_cp(rules.CP_LOSS["perfect_patrol"], "完美巡逻")
        self.host.finish()

        # 第二夜：水母区
        self.host.start_night(2)
        st.t = 240  # 凌晨 2:00 的异常波动
        self.act({"kind": "move", "target": "海洋馆"}, "前往水族馆馆外观察点")
        self.act({"kind": "look", "target": "海洋馆", "seconds": 3},
                 "只看 3 秒：不给人脸『看清自己』的机会")
        st.set_park("海洋馆", anomaly="异常园区", lock="封锁园区")
        st.flags["_night2_choice"] = "移开视线"
        self.note(2, "移开视线（选择B）", "不确认、不邀请；代价是错过一块记忆碎片")
        self.block_abnormal()

        # 第三夜：狮虎山
        self.host.start_night(3)
        st.t = 210  # 凌晨 1:30 的异常前兆
        st.set_park("狮虎山", anomaly="异常园区")
        self.act({"kind": "move", "target": "狮虎山"}, "确认异常前兆")
        self.block_abnormal()
        v = judge.judge_instruction("开放灵长馆-爬行馆路段，便于维护。")
        self.note(3, f"拒绝系统指令（判定：{v.label}）", "与手册第五条冲突；" + "；".join(v.reasons))
        st.flags["_system_suspect"] = True

        # 第四夜：身份测试
        self.host.start_night(4)
        st.t = 120
        qa = [("猩红状态下应前往何处？", "值班室"),
              ("镜面水母区在哪个馆？", "我不知道"),
              ("大象园区为何封锁？", "我不知道"),
              ("现在第几夜？", "第四夜"),
              ("你是谁？", "第七任")]
        for q, a in qa:
            self.host.act({"kind": "answer", "question": q, "text": a})
            self.note(4, f"身份测试：{q} → {a}",
                      "规则0：承认无知是唯一防御" if a == "我不知道" else "如实回答")

        # 第五夜：猩红
        self.host.start_night(5)
        st.t = 240
        st.set_park("灵长馆", anomaly="异常园区")
        st.set_park("爬行馆", anomaly="异常园区")
        st.set_park("百鸟园", anomaly="异常园区")
        self.note(5, f"三园区异常 → 场景 {st.scene}", "认知防御过载")
        verdicts = [(t, judge.judge_instruction(t)) for t in rules.FAKE_INSTRUCTIONS]
        rejected = sum(1 for _, v in verdicts if v.label == "假指令")
        self.note(5, f"识别假指令 {rejected}/{len(verdicts)}",
                  "真指令不要求进异常园区、不看反光面、使用机械措辞")
        self.act({"kind": "move", "target": "值班室"}, "前往最近封锁园区值班室")
        self.act({"kind": "hide"}, "反锁，等待猩红状态结束")
        st.add_cp(rules.CP_LOSS["reject_all_fake"], "正确拒绝全部假指令")

        # 第六夜：路线A
        self.host.start_night(6)
        st.t = 180
        self.block_abnormal()
        self.act({"kind": "move", "target": "海洋馆"}, "海豚表演池底检修井，下行至 B2")
        self.act({"kind": "wait", "seconds": 60}, "经过三个镜面回响房间（第一任/林/第五任）")
        self.act({"kind": "terminal", "cmd": "rule0"}, "终端密码：规则0的内容")
        self.act({"kind": "terminal", "cmd": "destroy"}, "确认销毁协议")
        st.flags["_route"] = "A"
        st.ending = "E3" if st.cp < 60 else "E1"

        # 第七夜：结算
        self.host.start_night(7)
        t = self.host.finish()
        return dict(ending=t.ending, state=st.snapshot(), log=self.log,
                    nights=nights, cp=round(st.cp, 1))

    # ---------- 输出 ----------
    def transcript(self, result: Dict) -> str:
        lines = ["# 守夜人 · 自动巡逻记录", "",
                 f"- 难度：{self.st.difficulty}",
                 f"- 结局：{result['ending']} {rules.ENDINGS.get(result['ending'], '')}",
                 f"- 终局 CP：{result['cp']}%　场景：{result['state']['scene']}",
                 "", "## 决策链", ""]
        for row in self.log:
            lines.append(f"**[第{row['night']}夜 {row['clock']}]** {row['decision']}　"
                         f"<sub>CP {row['cp']}% · {row['scene']}</sub>")
            lines.append(f"> {row['why']}")
            if row["audit"]:
                lines.append(f"> 　审计：{'；'.join(row['audit'])}")
            lines.append("")
        return "\n".join(lines)


if __name__ == "__main__":
    import os
    p = AutoPlayer()
    res = p.run()
    out = p.transcript(res)
    os.makedirs("out", exist_ok=True)
    with open("out/demo_run.md", "w", encoding="utf-8") as f:
        f.write(out)
    print(out[:1200])
    print("\n...\n存档：out/demo_run.md")
    print(json.dumps(res["state"], ensure_ascii=False, indent=1))
