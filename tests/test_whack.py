"""두더지 잡기 규칙(core/arcade/whack.py) 테스트. 화면 없이 가짜 난수로 돌립니다."""
import random
import unittest

from ssalmeok.core.arcade import whack as W
from ssalmeok.core.arcade.whack import Tap, Target, Whack, check, combo_mult

CFG = {"max_cps": 8}


class FakeRng:
    """random()은 rolls를 차례로(끝나면 마지막 것 반복), choice()는 늘 첫 번째를 돌려줍니다."""

    def __init__(self, *rolls):
        self.rolls = list(rolls) or [0.9]
        self.i = 0

    def random(self):
        r = self.rolls[min(self.i, len(self.rolls) - 1)]
        self.i += 1
        return r

    def choice(self, seq):
        return seq[0]


def at_stage(stage, rng=None):
    """지난 시간을 단계 첫 순간으로 맞춘 판 (대상 없음, 나오기 시계는 멀리)."""
    w = Whack(rng or FakeRng())
    w.elapsed = (stage - 1) * W.STAGE_SECONDS
    w.stage = w.max_stage = stage
    w._spawn_in = 999.0
    return w


def put(w, hole, kind="mole", life=1.0, age=0.0):
    t = Target(hole, kind, life, age=age, hp=2 if kind == "helmet" else 1)
    w.targets.append(t)
    return t


def play(seed, dt=1 / 30):
    """'완벽한 플레이': 매 프레임 맞힐 수 있는 두더지를 모두 누르고(헬멧은 두 번), 병아리는 안 침."""
    w = Whack(random.Random(seed))
    guard = 0
    while not w.over:
        for t in list(w.targets):
            if t.kind != "chick" and t.hittable():
                while t.hit_at is None:
                    w.tap(t.hole)
        w.step(dt)
        guard += 1
        assert guard < 10000
    return w


class ComboTest(unittest.TestCase):
    def test_combo_mult(self):
        self.assertEqual([combo_mult(c) for c in (1, 4, 5, 9, 10, 50)], [1, 1, 2, 2, 3, 3])


class TargetTest(unittest.TestCase):
    def test_height_rise_hold_sink(self):
        t = Target(0, "mole", 1.0)
        self.assertEqual(t.height(), 0.0)
        t.age = W.RISE / 2
        self.assertAlmostEqual(t.height(), 0.5)
        t.age = 0.5
        self.assertEqual(t.height(), 1.0)
        t.age = 1.0 + W.RISE / 2
        self.assertAlmostEqual(t.height(), 0.5)
        self.assertFalse(t.done())
        t.age = 1.0 + W.RISE
        self.assertEqual(t.height(), 0.0)
        self.assertTrue(t.done())

    def test_height_after_hit(self):
        t = Target(0, "mole", 1.0, age=0.4, hit_at=0.4)
        self.assertFalse(t.hittable())
        t.age = 0.4 + W.HIT_SHOW
        self.assertEqual(t.height(), 1.0)
        t.age = 0.4 + W.HIT_SHOW + W.RISE / 2
        self.assertAlmostEqual(t.height(), 0.5)
        self.assertFalse(t.done())
        t.age = 0.4 + W.HIT_SHOW + W.RISE
        self.assertTrue(t.done())

    def test_hittable_until_life(self):
        t = Target(0, "mole", 1.0, age=0.99)
        self.assertTrue(t.hittable())
        t.age = 1.0
        self.assertFalse(t.hittable())


class WhackTest(unittest.TestCase):
    def test_spawn_and_miss(self):
        w = Whack(FakeRng(0.9))
        self.assertEqual(w.step(0.5), [])
        self.assertEqual(w.targets, [])
        self.assertEqual(w.step(0.1), [])
        self.assertEqual(len(w.targets), 1)
        t = w.targets[0]
        self.assertEqual((t.kind, t.life, t.age), ("mole", W.UP_TIME[0], 0.0))
        w.combo = 4
        self.assertEqual(w.step(W.UP_TIME[0] - 0.1), [])
        self.assertEqual(w.combo, 4)
        missed = w.step(0.2)                     # life 를 지남
        self.assertEqual(missed, [t])
        self.assertEqual(w.combo, 0)
        self.assertEqual(w.hits, 0)
        # 놓친 것은 한 번만 알림, 내려간 뒤에는 목록에서 사라짐
        self.assertNotIn(t, w.step(0.01))
        w.step(W.RISE + 0.1)
        self.assertNotIn(t, w.targets)

    def test_chick_not_a_miss(self):
        w = at_stage(2)
        put(w, 0, "chick", life=0.5)
        w.combo = 3
        self.assertEqual(w.step(0.6), [])
        self.assertEqual(w.combo, 3)

    def test_hit_points_and_combo(self):
        w = at_stage(1)
        got = []
        for i in range(10):
            put(w, 0)
            got.append(w.tap(0).points)
            w.targets.clear()
        P = W.POINTS
        self.assertEqual(P, 30)                 # 이슈 #122: 10 -> 30 (서버 arcade_check_whack 도 30)
        self.assertEqual(got, [P] * 4 + [2 * P] * 5 + [3 * P])
        self.assertEqual((w.hits, w.taps, w.combo), (10, 10, 10))
        self.assertEqual(w.score, 4 * P + 10 * P + 3 * P)
        w = at_stage(3)
        w.combo = 4
        put(w, 1)
        r = w.tap(1)
        self.assertEqual((r.kind, r.points, r.hole), ("hit", P * 3 * 2, 1))

    def test_hit_target_not_hittable_and_shows_then_sinks(self):
        w = at_stage(1)
        t = put(w, 2, life=1.0, age=0.3)
        w.tap(2)
        self.assertEqual(t.hit_at, 0.3)
        self.assertEqual(w.tap(2).kind, "miss")
        w.step(W.HIT_SHOW / 2)
        self.assertIn(t, w.targets)
        w.step(W.HIT_SHOW + W.RISE)
        self.assertNotIn(t, w.targets)

    def test_gold_triple(self):
        w = at_stage(4)
        put(w, 3, "gold")
        w.combo = 5                             # 이번 것이 6번째 -> x2
        self.assertEqual(w.tap(3).points, W.POINTS * 4 * 2 * 3)

    def test_helmet_needs_two(self):
        w = at_stage(3)
        t = put(w, 5, "helmet")
        w.combo = 2
        r = w.tap(5)
        self.assertEqual((r.kind, r.points, r.hole), ("helmet", 0, 5))
        self.assertEqual((w.hits, w.combo, w.score, w.taps), (0, 2, 0, 1))
        self.assertTrue(t.bare)
        self.assertTrue(t.hittable())
        r = w.tap(5)
        self.assertEqual((r.kind, r.points), ("hit", W.POINTS * 3))
        self.assertEqual((w.hits, w.combo, w.taps), (1, 3, 2))

    def test_chick_penalty(self):
        w = at_stage(2)
        t = put(w, 0, "chick")
        w.combo = 7
        w.hits = 2
        r = w.tap(0)
        self.assertEqual(r, Tap("chick", points=0, penalty=3.0, hole=0))
        self.assertAlmostEqual(w.time_left, W.GAME_SECONDS - 3.0)
        self.assertEqual((w.combo, w.hits, w.taps, w.score), (0, 2, 1, 0))
        self.assertFalse(t.hittable())

    def test_empty_tap_penalty(self):
        w = at_stage(1)
        put(w, 0)
        for hole in (None, 4):
            w.combo = 6
            before = w.time_left
            r = w.tap(hole)
            self.assertEqual((r.kind, r.penalty, r.points), ("miss", 0.5, 0))
            self.assertAlmostEqual(before - w.time_left, 0.5)
            self.assertEqual(w.combo, 0)
        self.assertEqual((w.taps, w.hits), (2, 0))

    def test_out_of_range_hole_is_miss(self):
        w = at_stage(1)
        put(w, 0)
        for hole in (-1, 9, 99):
            self.assertEqual(w.tap(hole), Tap("miss", penalty=0.5))
        self.assertEqual(w.taps, 3)

    def test_unhittable_target_tap_is_miss(self):
        w = at_stage(1)
        put(w, 0, life=1.0, age=1.05)            # 내려가는 중
        self.assertEqual(w.tap(0).kind, "miss")

    def test_stage_by_elapsed(self):
        w = Whack(FakeRng())
        seen = []
        for _ in range(59):
            w.step(1.0)
            seen.append(w.stage)
            w.time_left = 30.0                   # 벌칙을 받은 것처럼 남은 시간을 만져도 단계는 elapsed 기준
        self.assertEqual(seen[8], 1)             # elapsed 9
        self.assertEqual(seen[9], 2)             # 10
        self.assertEqual(seen[19], 3)
        self.assertEqual(seen[49], 6)
        self.assertEqual(seen[58], 6)
        self.assertEqual(w.max_stage, 6)

    def test_penalty_does_not_change_stage(self):
        w = Whack(FakeRng())
        w.step(5.0)
        for _ in range(8):                       # 헛방 -4초
            w.tap(None)
        w.step(1.0)
        self.assertEqual(w.stage, 1)
        self.assertAlmostEqual(w.elapsed, 6.0)

    def test_penalty_ends_game(self):
        w = at_stage(2)
        w.elapsed = 20.0
        w.time_left = 1.0
        put(w, 0, "chick")
        w.tap(0)
        self.assertTrue(w.over)
        self.assertEqual(w.time_left, 0.0)
        self.assertLessEqual(w.elapsed, W.GAME_SECONDS)
        self.assertEqual(w.step(1.0), [])
        self.assertEqual(w.elapsed, 20.0)

    def test_miss_penalty_ends_game(self):
        w = Whack(FakeRng())
        w.time_left = 0.4
        w.tap(None)
        self.assertTrue(w.over)
        self.assertEqual(w.time_left, 0.0)

    def test_ends_at_60(self):
        for dt in (1 / 60, 0.1, 0.37, 1.0):
            w = Whack(random.Random(3))
            n = 0
            while not w.over:
                w.step(dt)
                n += 1
                self.assertLess(n, 10000)
                self.assertLessEqual(w.elapsed, W.GAME_SECONDS)
            self.assertEqual(w.elapsed, W.GAME_SECONDS)
            self.assertEqual(w.time_left, 0.0)
            snap = (w.elapsed, w.time_left, w.stage, w.score, w.hits, w.taps, w.combo, len(w.targets))
            self.assertEqual(w.step(1.0), [])
            self.assertEqual(w.tap(0), Tap("miss"))
            self.assertEqual(w.tap(None), Tap("miss"))
            self.assertEqual(snap, (w.elapsed, w.time_left, w.stage, w.score, w.hits, w.taps, w.combo, len(w.targets)))

    def test_huge_dt_is_clamped(self):
        w = Whack(FakeRng())
        w.step(500.0)
        self.assertTrue(w.over)
        self.assertEqual(w.elapsed, W.GAME_SECONDS)

    def test_zero_or_negative_dt(self):
        w = Whack(FakeRng())
        self.assertEqual(w.step(0), [])
        self.assertEqual(w.step(-1), [])
        self.assertEqual(w.elapsed, 0.0)

    def test_max_up_respected(self):
        for seed in range(8):
            w = Whack(random.Random(seed))
            peak = 0
            while not w.over:
                w.step(0.05)
                up = sum(1 for t in w.targets if t.hittable())
                peak = max(peak, up)
                self.assertLessEqual(up, W.MAX_UP[w.stage - 1])
                holes = [t.hole for t in w.targets]
                self.assertEqual(len(holes), len(set(holes)))     # 한 구멍에 하나
                self.assertTrue(all(0 <= h < W.HOLES for h in holes))
            self.assertGreaterEqual(peak, 1)

    def test_spawn_waits_for_gap(self):
        w = Whack(FakeRng(0.9))
        w.step(W.FIRST_SPAWN)
        self.assertEqual(len(w.targets), 1)
        w.step(0.5)
        self.assertEqual(len(w.targets), 1)      # 단계 1: 한 번에 하나, 이미 올라와 있음
        w.step(W.UP_TIME[0])                     # 놓침 -> 간격이 지났으니 새로 나옴
        self.assertEqual(sum(1 for t in w.targets if t.hittable()), 1)

    def test_no_free_hole_skips_spawn(self):
        w = at_stage(6)
        for h in range(W.HOLES):
            put(w, h, life=0.05, age=0.06)       # 모두 내려가는 중 (맞힐 수 없지만 구멍을 씀)
        w._spawn_in = 0.0
        w.step(0.001)
        self.assertEqual(len(w.targets), W.HOLES)
        self.assertGreater(w._spawn_in, 0.0)     # 시계는 계속 돔

    def test_spawn_kind_roll(self):
        def spawn(stage, r):
            w = at_stage(stage, FakeRng(r))
            w._spawn_in = 0.0
            w.step(0.001)
            return w.targets[0]

        self.assertEqual(spawn(1, 0.04).kind, "gold")
        self.assertAlmostEqual(spawn(1, 0.04).life, W.UP_TIME[0] * W.GOLD_LIFE)
        self.assertEqual(spawn(1, 0.06).kind, "mole")
        self.assertEqual(spawn(1, 0.5).kind, "mole")
        self.assertEqual(spawn(2, 0.06).kind, "chick")        # 헬멧 없음 -> 병아리 구간이 앞으로 옴
        self.assertEqual(spawn(2, 0.21).kind, "mole")
        self.assertEqual(spawn(3, 0.06).kind, "helmet")
        self.assertEqual(spawn(3, 0.21).kind, "chick")
        self.assertEqual(spawn(3, 0.36).kind, "mole")
        h = spawn(3, 0.06)
        self.assertEqual((h.hp, h.bare), (2, False))

    def test_chick_and_helmet_stage_gate(self):
        kinds = {1: set(), 2: set(), 3: set()}
        for seed in range(30):
            w = Whack(random.Random(seed))
            alive = []                           # id 가 다시 쓰이지 않게 대상을 붙잡아 둠
            seen = set()
            while not w.over:
                w.step(0.05)
                for t in w.targets:
                    if id(t) not in seen:
                        seen.add(id(t))
                        alive.append(t)
                        kinds[min(w.stage, 3)].add(t.kind)
        self.assertNotIn("chick", kinds[1])
        self.assertNotIn("helmet", kinds[1])
        self.assertNotIn("helmet", kinds[2])
        self.assertIn("chick", kinds[2])
        self.assertTrue({"chick", "helmet", "gold", "mole"} <= kinds[3])

    def test_counts_shape(self):
        w = at_stage(4)
        put(w, 0)
        w.tap(0)
        w.tap(None)
        w.step(0.001)
        self.assertEqual(w.counts(), {"hits": 1, "taps": 2, "stage": 4})
        self.assertEqual(w.counts()["stage"], w.max_stage)


class CheckTest(unittest.TestCase):
    def test_check_passes_simulated_runs(self):
        for seed in range(20):
            w = play(seed)
            self.assertGreater(w.hits, 0)
            self.assertEqual(w.max_stage, 6)
            self.assertIsNone(check(w.score, w.counts(), w.elapsed, CFG), seed)

    def test_check_passes_late_start(self):
        for seed in range(20):
            w = play(seed)
            self.assertIsNone(check(w.score, w.counts(), w.elapsed - 5, CFG), seed)

    def test_check_rejects(self):
        ok = {"hits": 10, "taps": 20, "stage": 3}
        self.assertIsNone(check(100, ok, 30, CFG))
        self.assertEqual(check(100, {"hits": 10, "taps": 321, "stage": 3}, 30, CFG), "taps")     # (30+10)*8 = 320
        self.assertIsNone(check(100, {"hits": 10, "taps": 320, "stage": 3}, 30, CFG))
        self.assertEqual(check(0, {"hits": 21, "taps": 20, "stage": 3}, 30, CFG), "taps")
        self.assertEqual(check(100, {"hits": 10, "taps": 20, "stage": 7}, 60, CFG), "stage")
        self.assertEqual(check(100, {"hits": 10, "taps": 20, "stage": 0}, 60, CFG), "stage")
        self.assertEqual(check(100, {"hits": 10, "taps": 20, "stage": 6}, 30, CFG), "stage")     # 1 + 40//10 = 5
        self.assertIsNone(check(100, {"hits": 10, "taps": 20, "stage": 5}, 30, CFG))
        self.assertEqual(check(10 * W.POINTS * 3 * 9 + 1, ok, 30, CFG), "score")
        self.assertIsNone(check(10 * W.POINTS * 3 * 9, ok, 30, CFG))
        self.assertEqual(check(-1, ok, 30, CFG), "score")
        self.assertEqual(check(100, {"hits": 10, "taps": 20}, 30, CFG), "counts")
        self.assertEqual(check(100, {"hits": 10, "taps": -1, "stage": 3}, 30, CFG), "counts")
        self.assertEqual(check(100, {"hits": 10.0, "taps": 20, "stage": 3}, 30, CFG), "counts")
        self.assertEqual(check(100, {"hits": True, "taps": 20, "stage": 3}, 30, CFG), "counts")
        self.assertEqual(check(100, None, 30, CFG), "counts")

    def test_check_uses_max_cps(self):
        c = {"hits": 0, "taps": 100, "stage": 1}
        self.assertEqual(check(0, c, 0, {"max_cps": 8}), "taps")       # (0+10)*8 = 80
        self.assertIsNone(check(0, c, 0, {"max_cps": 10}))
        self.assertIsNone(check(0, c, -5, {"max_cps": 10}))            # 음수 시간은 0으로


if __name__ == "__main__":
    unittest.main()
