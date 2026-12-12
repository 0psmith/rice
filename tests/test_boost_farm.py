"""진행 중인 부스트를 농장 기록 'boosts' 칸으로 이어 가기 (이슈 #179).
부스트를 사면 끝나는 시각(정수 초)이 농장에 적히고, 다시 켜거나 다른 기기가 서버 기록을 받으면 남은 시간만큼 이어 켜집니다.
실행:  uv run python -m unittest discover tests"""
import copy
import unittest

from ssalmeok.core.balance.boosts import BOOSTS, RETIRED_LEVEL_BOOSTS
from ssalmeok.core.farm import clean_farm_report, new_farm, season_reset
from ssalmeok.core.game import Game
from ssalmeok.net.sync import record_hash

T0 = 1_800_000_000.0


class Clock:
    def __init__(self, t=0.0):
        self.t = t

    def __call__(self):
        return self.t


def rich():
    farm = new_farm()
    farm["coins"] = 10 ** 7
    farm["gems"] = 1000
    return farm


class BoostFarmTest(unittest.TestCase):
    def make(self, farm=None, wall=T0, mono=0.0):
        """wall 과 mono 를 따로 둡니다(기기마다 단조 시계는 다르고, 끝나는 시각은 서버 시각 기준)."""
        self.w, self.m = Clock(wall), Clock(mono)
        return Game(rich() if farm is None else farm, clock=self.w, mono=self.m, wall=self.w)

    def wait(self, secs):
        self.w.t += secs
        self.m.t += secs

    def test_buy_writes_end_time(self):
        g = self.make()
        b = BOOSTS[0]
        self.assertTrue(g.buy("boost", b["id"]))
        self.assertEqual(g.farm["boosts"], {"crop": {"id": b["id"], "until": int(T0 + b["secs"])}})
        lb = RETIRED_LEVEL_BOOSTS[0]
        g.start_level_boost(lb)                          # 레벨 부스터는 팔지 않음 (이슈 #215): 켜 두면 같은 칸에 적힘
        self.assertEqual(g.farm["boosts"]["level"], {"mult": lb["mult"], "until": int(T0 + lb["secs"])})

    def test_field_stable_while_running(self):
        """시간이 지나도 칸 글자는 그대로 (남은 시간을 적으면 기록이 늘 바뀐 것으로 보여 동기화가 계속 올림)"""
        g = self.make()
        g.buy("boost", BOOSTS[0]["id"])
        before = copy.deepcopy(g.farm["boosts"])
        h = record_hash(g.total, g.farm)
        self.wait(30)
        self.assertTrue(g.boost_active())
        self.assertEqual(g.farm["boosts"], before)
        self.assertEqual(record_hash(g.total, g.farm), h)

    def test_other_device_continues(self):
        """다른 기기(다른 단조 시계)가 같은 농장을 받으면 남은 시간만큼 이어 켜짐"""
        g = self.make()
        b = BOOSTS[0]
        g.buy("boost", b["id"])
        self.wait(100)
        farm = copy.deepcopy(g.farm)
        other = self.make(farm, wall=self.w.t, mono=5_000.0)
        self.assertTrue(other.boost_active())
        self.assertAlmostEqual(other.boost_left("crop"), b["secs"] - 100, delta=1)
        self.assertEqual(other.farm["boosts"], g.farm["boosts"])

    def test_replace_restores_and_clears(self):
        g = self.make()
        b = BOOSTS[0]
        src = self.make(rich(), wall=T0)
        src.buy("boost", b["id"])
        g.replace(0, copy.deepcopy(src.farm))
        self.assertTrue(g.boost_active())
        g.replace(0, rich())   # 부스트 없는 기록을 받으면 꺼짐
        self.assertFalse(g.boost_active())
        self.assertEqual(g.farm["boosts"], {})

    def test_expiry_removes_field(self):
        g = self.make()
        b = BOOSTS[0]
        g.buy("boost", b["id"])
        self.wait(b["secs"] + 1)
        self.assertFalse(g.boost_active())
        self.assertEqual(g.farm["boosts"], {})

    def test_expired_or_unknown_not_started(self):
        farm = rich()
        farm["boosts"] = {"crop": {"id": BOOSTS[0]["id"], "until": int(T0) - 1},
                          "level": {"mult": 77, "until": int(T0) + 100}}
        g = self.make(farm)
        self.assertFalse(g.boost_active())
        self.assertFalse(g.lboost_active())

    def test_clean_problems(self):
        farm = new_farm()
        farm["boosts"] = {"crop": {"id": "B2!", "until": 5}, "level": {"mult": 2, "until": "x"}, "junk": 1}
        clean, problems = clean_farm_report(farm)
        self.assertEqual(clean["boosts"], {})
        self.assertIn("boosts.crop", problems)
        self.assertIn("boosts.level", problems)
        farm["boosts"] = "x"
        clean, problems = clean_farm_report(farm)
        self.assertEqual((clean["boosts"], "boosts" in problems), ({}, True))
        del farm["boosts"]
        clean, problems = clean_farm_report(farm)   # 예전 기록: 칸이 없으면 조용히 빈 칸
        self.assertEqual(clean["boosts"], {})
        self.assertFalse([p for p in problems if p.startswith("boosts")])

    def test_full_reset_clears(self):
        """관리자 전체 초기화(이슈 #219): 진행 중인 부스트도 비움"""
        g = self.make()
        g.buy("boost", BOOSTS[0]["id"])
        self.assertTrue(g.farm["boosts"])
        self.assertEqual(season_reset(copy.deepcopy(g.farm), 2)["boosts"], {})

    def test_empty_field_not_in_hash(self):
        farm = rich()
        h = record_hash(0, farm)
        no_field = copy.deepcopy(farm)
        del no_field["boosts"]
        self.assertEqual(record_hash(0, no_field), h)
        farm["boosts"] = {"crop": {"id": BOOSTS[0]["id"], "until": int(T0) + 10}}
        self.assertNotEqual(record_hash(0, farm), h)


if __name__ == "__main__":
    unittest.main()
