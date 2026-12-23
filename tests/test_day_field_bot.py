"""낮의 들판 지키기: 자동 플레이 봇으로 '쉬움 기준'과 서버 점수 확인을 봅니다 (설계 '밸런스 기준'의 일부).

끝없는 판이라 모든 판은 쓰러져 끝나야 합니다(30분 해 질 녘은 안전 상한). simple 은 날짜 6개(규칙 6개) x 3판(4분에서 멈춤)으로
3분 기준을 (카드가 판마다 달라 3판으로는 날짜마다의 중간이 크게 흔들려서, 3분은 18판 전체로 보고 날짜마다는 2분만 봄), good 은 한 판이 길어 날짜 2개 x 2판으로 끝까지 해 봅니다(시험 시간).
나머지 기준(버틴 시간 분포, 5:00 레벨, 7:00 보스, 점수 퍼짐)은 30날짜 x 20판으로 scripts/day_field_balance.py 가 잽니다."""
import statistics
import unittest
from unittest import mock

from ssalmeok.core.arcade.day_field import check
from ssalmeok.core.arcade.day_field.world import World
from ssalmeok.core.balance import day_field as B
from ssalmeok.devtools import day_field_bot
from ssalmeok.devtools.day_field_bot import Bot

CFG = {"swarm_kps": B.KPS_DEFAULT}
GOOD_DAYS = ("2026-12-20", "2026-12-24")       # 무더위·풍년
SIMPLE_DAYS = ("2026-12-20", "2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24", "2026-12-28")    # 규칙 6개
_good = {}


def good_runs():
    """good 봇 판 (날짜 2개 x 2판, 끝까지, 시험끼리 같이 씀)"""
    if not _good:
        for i, day in enumerate(GOOD_DAYS):
            _good[day] = [Bot(i * 100 + g, "good").play(day) for g in range(2)]
    return _good


class BotTest(unittest.TestCase):
    def test_bot_falls_before_dusk(self):
        """끝없는 판: good 봇도 30분 전에 쓰러지고, 점수는 서버 확인을 통과"""
        for day, runs in good_runs().items():
            for w in runs:
                self.assertEqual(w.state, "over", (day, round(w.time)))
                self.assertLess(w.time, B.LIMIT_SECONDS)
                self.assertIsNone(check(w.score, w.counts(), w.time, CFG), (day, w.score, w.counts()))

    def test_simple_bot_falls(self):
        for i, day in enumerate(SIMPLE_DAYS[:2]):
            w = Bot(i * 100, "simple").play(day)
            self.assertEqual(w.state, "over", (day, round(w.time)))
            self.assertIsNone(check(w.score, w.counts(), w.time, CFG), (day, w.score, w.counts()))

    def test_simple_bot_survives_three_minutes(self):
        times = []
        for i, day in enumerate(SIMPLE_DAYS):
            runs = [Bot(i * 100 + g, "simple").play(day, max_seconds=240) for g in range(3)]
            for w in runs:
                self.assertIsNone(check(w.score, w.counts(), w.time, CFG), (day, w.score, w.counts()))
            self.assertGreaterEqual(statistics.median(w.time for w in runs), 120, (day, [w.time for w in runs]))
            times += [w.time for w in runs]
        self.assertGreaterEqual(statistics.median(times), 180, times)

    def test_slip_changes_the_game(self):
        """slip: 방향을 정할 때 지난 방향을 그대로 두는 확률. 같은 seed 라도 판이 달라지고, 0 이면 예전과 같음"""
        a = Bot(7, "good").play("2026-12-22", max_seconds=60)
        b = Bot(7, "good", slip=0.0).play("2026-12-22", max_seconds=60)
        c = Bot(7, "good", slip=1.0).play("2026-12-22", max_seconds=60)
        self.assertEqual((a.score, a.x, a.y), (b.score, b.x, b.y))
        self.assertNotEqual((a.score, a.x, a.y), (c.score, c.x, c.y))
        with self.assertRaises(ValueError):
            Bot(1, "good", slip=1.5)

    def test_orders_cover_all_items(self):
        """무기·보조를 더하면 봇의 고르는 순서에도 넣어야 함 (빠지면 판 도중 ValueError)"""
        self.assertEqual(sorted(day_field_bot.WEAPON_ORDER), sorted(B.WEAPON_IDS))
        self.assertEqual(sorted(day_field_bot.PASSIVE_ORDER), sorted(B.PASSIVE_IDS))

    def test_random_cards_and_start(self):
        def go():
            return Bot(3, "good", cards="random", start=("bees", 2)).play("2026-12-22", max_seconds=60)
        a, b = go(), go()
        self.assertEqual((a.score, a.x, a.owned), (b.score, b.x, b.owned))
        self.assertGreaterEqual(a.owned["bees"], 2)
        with self.assertRaises(ValueError):
            Bot(1, cards="아무거나")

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
