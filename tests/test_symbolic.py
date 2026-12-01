# SPDX-License-Identifier: Apache-2.0
# -*- coding: utf-8 -*-
"""符号层的硬性验收：数值、联动、判别、结局。"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from zoo_ai import endings, guard, judge, rules, world
from zoo_ai.host import Host
from zoo_ai.state import GameState
from zoo_ai.player import AutoPlayer


class TestCP(unittest.TestCase):
    def test_normal_gain(self):
        st = GameState(difficulty="普通")
        st.add_cp(2, "test")
        self.assertAlmostEqual(st.cp, 2.0)

    def test_hell_multiplier_and_no_decay(self):
        st = GameState(difficulty="地狱")
        st.add_cp(2, "test")
        self.assertAlmostEqual(st.cp, 3.2, places=1)
        st.add_cp(-10, "test")
        self.assertAlmostEqual(st.cp, 3.2, places=1)  # 地狱不下降

    def test_cap_entry_mode(self):
        st = GameState(difficulty="入门")
        st.add_cp(1000, "test")
        self.assertEqual(st.cp, 40)

    def test_death_at_100(self):
        st = GameState(difficulty="普通")
        st.cp = 99
        st.add_cp(2, "test")
        self.assertEqual(st.ending, "D15")

    def test_night1_locked(self):
        st = GameState(difficulty="普通")
        st.flags["cp_locked"] = True
        st.add_cp(20, "test")
        self.assertEqual(st.cp, 0)


class TestLinkage(unittest.TestCase):
    def test_three_abnormal_to_crimson(self):
        st = GameState()
        for p in rules.PARKS[:3]:
            st.set_park(p, anomaly="异常园区")
        self.assertEqual(st.scene, "猩红状态")

    def test_dawn_rollback(self):
        st = GameState()
        st.scene = "猩红状态"
        st.dawn()
        self.assertEqual(st.scene, "黑夜状态")

    def test_road_block(self):
        st = GameState()
        st.set_park("狮虎山", anomaly="异常园区")
        st.block_roads()
        self.assertEqual(st.parks["狮虎山"].road, "封锁路段")


class TestJudge(unittest.TestCase):
    def test_all_fake_instructions(self):
        for t in rules.FAKE_INSTRUCTIONS:
            self.assertEqual(judge.judge_instruction(t).label, "假指令", t)

    def test_real_instructions(self):
        for t in ["指令 07-11：请前往狮虎山打卡，停留不超过三十秒。",
                  "本系统提示：距下班尚有 120 分钟，请维持当前路线。"]:
            self.assertEqual(judge.judge_instruction(t).label, "真指令", t)

    def test_polluted_manual(self):
        v = judge.judge_manual_entry("异常园区如已确认安全，可进入查看。")
        self.assertEqual(v.label, "污染条目")


class TestHost(unittest.TestCase):
    def test_move_and_checkin(self):
        h = Host(GameState())
        h.start_night(1)
        t = h.act({"kind": "move", "target": "狮虎山"})
        self.assertIn("打卡", "".join(t.audit))

    def test_elephant_enter_cp(self):
        st = GameState(difficulty="普通")
        h = Host(st)
        h.start_night(2)
        h.act({"kind": "move", "target": "大象园区"})
        self.assertAlmostEqual(st.cp, 10.0)


class TestGuard(unittest.TestCase):
    def test_flags_invented_number_and_entity(self):
        st = GameState(difficulty="普通")
        st.night, st.cp, st.scene = 6, 52, "猩红状态"
        st.t = 440  # 05:20
        text = "记录时间 05:20。反差值为 1.28。" + chr(10) + chr(10) + "虎妈妈站在笼子里。"
        kinds = {v.kind for v in guard.check(text, st)}
        self.assertIn("新数字", kinds)
        self.assertIn("设定外实体", kinds)

    def test_allows_state_numbers(self):
        st = GameState(difficulty="普通")
        st.night, st.cp = 6, 52
        st.t = 440
        self.assertEqual(guard.check("记录时间 05:20。CP 52%。", st), [])

    def test_sanitize_falls_back(self):
        st = GameState(difficulty="普通")
        clean, _ = guard.sanitize("反差值 1.28。虎妈妈。", st)
        self.assertIsNone(clean)


class TestWorld(unittest.TestCase):
    def test_flags_unknown_entities(self):
        hits = world.unknown_terms("七色彩球在墨绿色的天空下，猫头鹰看着虎妈妈。")
        for t in ("彩球", "墨绿色", "猫头鹰", "虎妈妈"):
            self.assertIn(t, hits)

    def test_allows_kb_colors(self):
        self.assertEqual(world.unknown_terms("天空呈暗红色，终端是绿色的字符。"), [])


class TestBehavior(unittest.TestCase):
    def test_env_actions_are_legal(self):
        from zoo_ai.behavior import ACTIONS, Env
        env = Env(seed=1)
        env.reset()
        for _ in range(12):
            allowed = env.allowed()
            self.assertTrue(all(0 <= a < len(ACTIONS) for a in allowed))
            st, r, done, info = env.step(allowed[0])
            if done:
                break
        self.assertIn(st.ending, (None, "D15"))

    def test_cognitive_sources(self):
        from zoo_ai.cognitive import Cognitive
        cog = Cognitive(q_path="out/q_table.json", seed=2)
        rows = [cog.step() for _ in range(5)]
        self.assertTrue(all(r.source in ("q", "rule", "veto") for r in rows))
        self.assertTrue(all(r.language == "template" for r in rows))


class TestEndings(unittest.TestCase):
    def test_d15_at_100(self):
        st = GameState()
        st.cp = 100
        self.assertEqual(endings.resolve(st), "D15")

    def test_d9_b2_fall(self):
        st = GameState()
        st.flags["_b2_fall"] = True
        self.assertEqual(endings.resolve(st), "D9")

    def test_d13_twisted_b2(self):
        st = GameState()
        st.scene = "扭曲状态"
        st.flags["_b2_entered"] = True
        self.assertEqual(endings.resolve(st), "D13")

    def test_e3_destroy_without_signature(self):
        st = GameState()
        st.flags["_destroyed"] = True
        self.assertEqual(endings.resolve(st), "E3")

    def test_e1_destroy_with_echoes(self):
        st = GameState()
        st.flags.update({"_destroyed": True, "_signature_seen": True, "_saw_all_echoes": True})
        self.assertEqual(endings.resolve(st), "E1")

    def test_s3_night7(self):
        st = GameState()
        st.night = 7
        self.assertEqual(endings.resolve(st), "S3")


class TestAutoPlayer(unittest.TestCase):
    def test_seven_nights(self):
        p = AutoPlayer()
        res = p.run()
        self.assertEqual(res["state"]["night"], 7)
        self.assertTrue(res["ending"])


if __name__ == "__main__":
    unittest.main()
