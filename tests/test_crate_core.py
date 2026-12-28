"""오락실 '딱 열 상자' 규칙 테스트: 오늘의 규칙, 묶기, 떨어짐·시계·새싹·섞기, 끝, 점수 확인, 봇"""
import datetime
import itertools
import json
import pathlib
import random
import unittest

from ssalmeok.core.arcade.crate import check
from ssalmeok.core.arcade.crate.today import Rule, today
from ssalmeok.core.arcade.crate.world import SIZE, Crop, World, missed, moves
from ssalmeok.core.balance import crate as B
from ssalmeok.devtools import crate_bot


def world(rid="plain", rows=None, seed=1):
    """규칙 rid 의 시작한 판. rows 를 주면 왼쪽 위에 그 숫자만 (0 은 빈칸)"""
    w = World(Rule("2027-01-04", rid), random.Random(seed))
    w.step(B.INTRO)
    if rows is not None:
        w.cells = [None] * SIZE
        for y, row in enumerate(rows):
            for x, v in enumerate(row):
                w.cells[y * B.COLS + x] = Crop(v) if v else None
        w.cells[-1], w.cells[-2] = Crop(5), Crop(5)         # 묶을 곳이 늘 하나는 남게
    return w


def names(events):
    return [e[0] for e in events]


class TodayTest(unittest.TestCase):
    def test_week_has_every_rule_and_no_repeat(self):
        monday = datetime.date(2027, 1, 4)
        ids = [today((monday + datetime.timedelta(d)).isoformat()).id for d in range(7 * 520)]
        for i in range(0, len(ids), 7):
            self.assertEqual(sorted(ids[i:i + 7]), sorted(B.RULE_IDS))
        self.assertTrue(all(a != b for a, b in zip(ids, ids[1:])))

    def test_bad_day(self):
        for bad in (None, "", "어제", "2027-13-01"):
            self.assertEqual(today(bad), today("1970-01-01"))


class TakeTest(unittest.TestCase):
    def test_sum_ten(self):
        w = world(rows=[[4, 6, 3], [0, 0, 0]])
        self.assertFalse(w.take((0, 0, 2, 0)))          # 13
        self.assertFalse(w.take((0, 0, 0, 0)))          # 하나
        self.assertFalse(w.take((3, 3, 4, 4)))          # 빈칸만
        self.assertEqual((w.score, w.crates), (0, 0))
        self.assertTrue(w.take((0, 0, 1, 1)))           # 빈칸이 끼어도 됨
        self.assertEqual((w.score, w.crates), (2, 1))
        ev = w.step(0)
        self.assertEqual(names(ev), ["crate"])
        self.assertEqual([i for i, _ in ev[0][2]], [0, 1])
        self.assertFalse(w.take((0, 0, 1, 1)))          # 이미 비었음

    def test_gold_is_any_digit(self):
        w = world(rows=[[B.GOLD, 9], [B.GOLD, 0], [B.GOLD, 5], [5, 0]])
        self.assertTrue(w.ok((0, 0, 1, 0)))             # 9 + 1
        self.assertTrue(w.ok((0, 0, 0, 1)))             # 황금 둘 (예: 5 + 5)
        self.assertFalse(w.ok((0, 0, 1, 1)))            # 9 + 최소 2
        self.assertFalse(w.ok((0, 0, 0, 0)))            # 하나로는 안 됨

    def test_stone_blocks(self):
        w = world(rows=[[4, B.STONE, 6]])
        self.assertFalse(w.take((0, 0, 2, 0)))

    def test_moves_match_brute_force(self):
        """moves 가 찾은 것 = 모든 네모를 하나씩 본 것 (같은 작물 묶음으로 비교)"""
        for seed, rid in enumerate(("plain", "gold", "stone", "small")):
            w = world(rid, seed=seed)
            r = random.Random(seed)
            for i in r.sample(range(SIZE), 60):
                w.cells[i] = None
            every = itertools.product(range(B.COLS), range(B.ROWS), range(B.COLS), range(B.ROWS))
            want = {frozenset(i for i, _ in w.inside(q)) for q in every if q[0] <= q[2] and q[1] <= q[3] and w.ok(q)}
            found = list(moves(w.cells))
            self.assertEqual({frozenset(i for i, _ in w.inside(q)) for _, q in found}, want)
            self.assertTrue(all(len(w.inside(q)) == n for n, q in found))
            self.assertEqual(len(found), len(want))     # 같은 묶음을 두 번 세지 않음


class RuleTest(unittest.TestCase):
    def test_deal(self):
        for rid, rule in B.RULES.items():
            w = world(rid)
            v = [c.v for c in w.cells]
            self.assertEqual(len(v), SIZE)
            self.assertEqual((v.count(B.GOLD), v.count(B.STONE), sum(c.clock for c in w.cells)),
                             (rule["gold"], rule["stone"], rule["clock"]))

    def test_fall(self):
        w = world("fall", rows=[[7, 8], [0, 9], [4, 6], [2, 1]])
        a, b, c = w.cells[0], w.cells[1], w.cells[B.COLS + 1]
        self.assertTrue(w.take((0, 2, 1, 2)))
        ev = w.step(0)
        self.assertEqual(names(ev), ["crate", "fall"])
        bottom = (B.ROWS - 1) * B.COLS
        self.assertIs(w.cells[bottom - B.COLS], a)       # 2 가 바닥, 그 위에 7
        self.assertIs(w.cells[bottom - B.COLS + 1], c)   # 1, 9, 8 순서로 쌓임
        self.assertIs(w.cells[bottom - 2 * B.COLS + 1], b)
        for crop, old, new in ev[1][1]:
            self.assertIs(w.cells[new], crop)
            self.assertEqual((new - old) % B.COLS, 0)

    def test_clock(self):
        w = world("clock", rows=[[4, 6]])
        w.cells[0].clock = w.cells[1].clock = True
        w.step(1.0)
        w.take((0, 0, 1, 0))
        self.assertAlmostEqual(w.left, B.SECONDS - 1 + 2 * B.CLOCK_PLUS)
        self.assertIn(("clock", 2 * B.CLOCK_PLUS), w.step(0))

    def test_clock_only_on_first_board(self):
        w = world("clock")
        w.crates = 5
        w.deal()
        self.assertFalse(any(c.clock for c in w.cells))

    def test_grow(self):
        w = world("grow", rows=[[5]])
        ev = w.step(B.GROW_EVERY)
        self.assertEqual(names(ev), ["grow"])
        i, crop = ev[0][1:]
        self.assertFalse(crop.ripe)
        x, y = i % B.COLS, i // B.COLS
        self.assertEqual(w.inside((x, y, x, y)), [])     # 새싹은 빈칸
        w.step(B.SPROUT)
        self.assertEqual(w.inside((x, y, x, y)), [(i, crop)])

    def test_grown_crop_can_block_the_last_move(self):
        """새싹이 다 자라 마지막 묶을 곳을 막으면 섞음 (그대로 멈추지 않음)"""
        w = world("grow", rows=[[4, 0, 6]])
        w.cells[-1] = w.cells[-2] = None
        w.cells[1] = Crop(9, ripe=False)
        w._sprouts = [[w.cells[1], B.SPROUT]]
        w.step(B.SPROUT / 2)
        self.assertTrue(w.ok((0, 0, 2, 0)))
        w.step(B.SPROUT)
        self.assertEqual(w.state, "mix")


class FlowTest(unittest.TestCase):
    def test_mix_when_stuck(self):
        """묶을 곳이 없어지면 기다렸다 섞고, 그동안 시간은 멈추고 묶을 수도 없음. 돌은 그대로"""
        w = world(rows=[[4, 6, 1, B.STONE, 9, 2]])
        w.cells[-1] = w.cells[-2] = None
        before = {id(c) for c in w.cells if c}
        w.step(1.0)
        left = w.left
        w.take((0, 0, 1, 0))
        self.assertEqual(w.state, "mix")
        ev, spent = [], 0.0
        while w.state == "mix":
            ev += w.step(0.05)
            spent += 0.05
        self.assertEqual(names(ev), ["crate", "mix"])
        self.assertAlmostEqual(spent, B.STUCK_WAIT + B.MIX_SECONDS, delta=0.11)
        self.assertEqual((w.state, w.left), ("play", left))
        self.assertEqual(w.cells[3].v, B.STONE)
        self.assertTrue({id(c) for c in w.cells if c} < before)
        self.assertIsNotNone(next(moves(w.cells), None))

    def test_new_board_when_empty(self):
        w = world(rows=[[4, 6]])
        w.cells[-1] = w.cells[-2] = None
        w.take((0, 0, 1, 0))
        self.assertIn("deal", names(w.step(B.STUCK_WAIT)))
        self.assertEqual(w.state, "in")
        self.assertTrue(all(w.cells))
        self.assertEqual(w.score, 2)

    def test_intro_ticks_and_over(self):
        w = World(Rule("2027-01-04", "plain"), random.Random(1))
        self.assertEqual(names(w.step(0.1)), ["deal"])
        self.assertFalse(w.take(next(moves(w.cells))[1]))        # 까는 중에는 못 묶음
        self.assertEqual(w.left, B.SECONDS)
        w.step(B.INTRO)
        ev = []
        while w.state != "over":
            ev += w.step(1 / 60)
        self.assertEqual([e[1] for e in ev if e[0] == "tick"], list(range(B.LAST_SECONDS, 0, -1)))
        self.assertEqual(names(ev)[-1], "over")
        self.assertAlmostEqual(w.time, B.SECONDS)
        self.assertEqual(w.left, 0)
        self.assertFalse(w.take(next(moves(w.cells))[1]))
        self.assertEqual(w.step(1.0), [])


class CheckTest(unittest.TestCase):
    def test_samples(self):
        rows = json.loads((pathlib.Path(__file__).parent / "crate_checks.json").read_text(encoding="utf-8"))
        for r in rows:
            with self.subTest(r["name"]):
                self.assertEqual(check(r["score"], r["counts"], r["seconds"], r["cfg"]), r["want"])

    def test_server_test_has_same_samples(self):
        """서버 시험(pgTAP)이 같은 표본을 씀"""
        root = pathlib.Path(__file__).parents[1]
        sql = (root / "supabase" / "tests" / "42_arcade_crate.test.sql").read_text(encoding="utf-8")
        for r in json.loads((root / "tests" / "crate_checks.json").read_text(encoding="utf-8")):
            score = "null" if r["score"] is None else r["score"]
            counts = "null" if r["counts"] is None else f"'{json.dumps(r['counts'])}'"
            want = "null" if r["want"] is None else f"'{r['want']}'"
            self.assertIn(f"private.arcade_check_crate({score}, {counts}, {r['seconds']}, '{json.dumps(r['cfg'])}'), {want}, '{r['name']}')", sql)

    def test_missed_places(self):
        """끝나고 보여 줄 곳: 모두 거둘 수 있는 네모, 겹치지 않음, 수를 넘지 않음, 작은 것부터"""
        for rid in B.RULE_IDS:
            for seed in range(6):
                w = World(Rule("2027-01-04", rid), random.Random(seed))
                w.step(B.INTRO)
                got = missed(w.cells, 5, random.Random(seed))
                self.assertEqual(len(got), 5, rid)
                self.assertTrue(all(w.ok(r) for r in got), rid)
                cells = [i for r in got for i in range(SIZE) if r[0] <= i % B.COLS <= r[2] and r[1] <= i // B.COLS <= r[3]]
                self.assertEqual(len(cells), len(set(cells)), rid)
                area = [(r[2] - r[0] + 1) * (r[3] - r[1] + 1) for r in got]
                self.assertEqual(area, sorted(area))
        self.assertEqual(missed([None] * SIZE, 5, random.Random(1)), [])

    def test_longest_game(self):
        """서버 식에 적은 132초 = 시계를 다 거둔 가장 긴 판"""
        self.assertEqual(B.MAX_SECONDS, 132)

    def test_bot_games_pass(self):
        for rid in B.RULES:
            for slow in (14, 2):
                w, _ = crate_bot.play(Rule("2027-01-04", rid), random.Random(7), slow)
                self.assertGreater(w.score, 20)
                self.assertLessEqual(w.time, B.MAX_SECONDS + 1e-6)
                self.assertIsNone(check(w.score, w.counts(), w.time, {"max_bps": 2}), (rid, slow))


if __name__ == "__main__":
    unittest.main()
