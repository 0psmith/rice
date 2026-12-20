"""낮의 들판 지키기: 자동 플레이 봇으로 '쉬움 기준'과 서버 점수 확인을 봅니다 (설계 '테스트'의 쉬움 기준).

simple 은 날짜 6개(규칙 6개) x 3판(4분에서 멈춤), good 은 한 판이 10분(36,000 step)이라 날짜 4개 x 2판으로 줄였습니다(시험 시간).
기준은 그대로이고, 30날짜 x 20판의 결과는 scripts/day_field_balance.py 로 잽니다."""
import statistics
import unittest
from unittest import mock

from ssalmeok.core.arcade.day_field import check
from ssalmeok.core.arcade.day_field.world import World
from ssalmeok.core.balance import day_field as B
from ssalmeok.devtools import day_field_bot
from ssalmeok.devtools.day_field_bot import Bot

CFG = {"swarm_kps": B.KPS_DEFAULT}
GOOD_DAYS = ("2026-12-20", "2026-12-24", "2026-12-28", "2027-01-05")   # 무더위·풍년·맑은 날·소나기, 맵 4개
SIMPLE_DAYS = ("2026-12-20", "2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24", "2026-12-28")    # 규칙 6개
_good = {}


def good_runs():
    """good 봇 판 (날짜 4개 x 2판, 시험끼리 같이 씀)"""
    if not _good:
        for i, day in enumerate(GOOD_DAYS):
            _good[day] = [Bot(i * 100 + g, "good").play(day) for g in range(2)]
    return _good


class BotTest(unittest.TestCase):
    def test_bot_finishes(self):
        for day, runs in good_runs().items():
            for w in runs:
                self.assertIn(w.state, ("over", "clear"), day)
                self.assertIsNone(check(w.score, w.counts(), w.time, CFG), (day, w.score, w.counts()))

    def test_simple_bot_survives_three_minutes(self):
        for i, day in enumerate(SIMPLE_DAYS):
            runs = [Bot(i * 100 + g, "simple").play(day, max_seconds=240) for g in range(3)]
            for w in runs:
                self.assertIsNone(check(w.score, w.counts(), w.time, CFG), (day, w.score, w.counts()))
            self.assertGreaterEqual(statistics.median(w.time for w in runs), 180, (day, [w.time for w in runs]))

    def test_good_bot_clears_often(self):
        runs = [w for got in good_runs().values() for w in got]
        clears = sum(w.state == "clear" for w in runs)
        self.assertGreaterEqual(clears / len(runs), 0.5, [(w.field.day, w.state, round(w.time)) for w in runs])

    def test_max_seconds_stops(self):
        w = Bot(1, "good").play("2026-12-20", max_seconds=20)
        self.assertEqual(w.state, "play")
        self.assertGreaterEqual(w.time, 20)
        self.assertLess(w.time, 21)

    def test_stuck_menu_does_not_loop(self):
        """카드·상자 상태인데 고를 것이 없으면(규칙이 잘못되었을 때) 끝없이 돌지 않고 멈춤"""
        class Stuck(World):
            def step(self, dt, inp):
                ev = super().step(dt, inp)
                if self.state == "play":
                    self.state, self.offers = "pick", []
                return ev
        with mock.patch.object(day_field_bot, "World", Stuck):
            w = Bot(1, "good").play("2026-12-20", max_seconds=5)
        self.assertEqual(w.state, "pick")
        self.assertLess(w.time, 1)

    def test_same_seed_same_game(self):
        a, b = (Bot(7, "simple").play("2026-12-22", max_seconds=30) for _ in range(2))
        self.assertEqual((a.score, a.kills, a.level, a.x, a.y), (b.score, b.kills, b.level, b.x, b.y))


if __name__ == "__main__":
    unittest.main()
