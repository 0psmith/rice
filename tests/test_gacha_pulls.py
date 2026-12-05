"""뽑기 확률(동물 · 코인 · 보석, 이슈 #19)과 10연속 뽑기(이슈 #18) 규칙·글자 테스트 (화면 없이)."""
import random
import unittest

from ssalmeok.core.animals import ANIMALS
from ssalmeok.core.balance.gacha import GACHA_COST, GACHA_GEMS, MULTI_PULL
from ssalmeok.core.balance.rates import DEFAULT_RATES
from ssalmeok.core.farm import new_farm
from ssalmeok.core.game import Game
from ssalmeok.view import gacha as vg


class SeqRng:
    """random() 은 정해 둔 값을 차례로 (끝나면 마지막 값), choices() 는 정해 둔 동물 차례로."""

    def __init__(self, values, picks=(0,)):
        self.values, self.picks = list(values), list(picks)
        self.i = self.j = 0

    def random(self):
        v = self.values[min(self.i, len(self.values) - 1)]
        self.i += 1
        return v

    def choices(self, seq, weights=None):
        k = self.picks[min(self.j, len(self.picks) - 1)]
        self.j += 1
        return [seq[k]]


def game(rng=None, gems=0, **rates):
    g = Game(new_farm(), clock=lambda: 1000.0, rng=rng or random.Random(1))
    g.set_rates(dict(DEFAULT_RATES, **rates))
    g.gems = gems
    return g


class OddsTest(unittest.TestCase):
    def test_default_is_20_70_10(self):
        a, c, g = game().gacha_odds()
        self.assertAlmostEqual(a, 0.2)
        self.assertAlmostEqual(c, 0.7)
        self.assertAlmostEqual(g, 0.1)

    def test_rest_is_split_seven_to_one(self):
        for p in (0.01, 0.35, 0.5, 0.99, 1.0):
            a, c, g = game(gacha_animal=p).gacha_odds()
            self.assertAlmostEqual(a + c + g, 1.0, msg=p)
            self.assertAlmostEqual(c, 7 * g, msg=p)
            self.assertAlmostEqual(a, p, msg=p)

    def test_boundaries_pick_the_right_kind(self):
        """난수 하나로: [0, 0.2) 동물, [0.2, 0.9) 코인, [0.9, 1) 보석"""
        cases = {0.0: "animal", 0.199: "animal", 0.2: "coin", 0.5: "coin", 0.899: "coin", 0.9: "gem", 0.999: "gem"}
        for r, want in cases.items():
            g = game(SeqRng([r]), gems=GACHA_COST)
            self.assertEqual(g.do_pull()["kind"], want, r)

    def test_gem_gives_one_gem_regardless_of_rates(self):
        g = game(SeqRng([0.95]), gems=GACHA_COST, gacha_coin=10, gem=10)
        coins = g.farm["coins"]
        self.assertEqual(g.do_pull(), {"kind": "gem", "amount": GACHA_GEMS})
        self.assertEqual(GACHA_GEMS, 1)
        self.assertEqual(g.gems, 1)                       # 5개 내고 1개 받음
        self.assertEqual(g.farm["coins"], coins)

    def test_distribution_with_seed(self):
        g = game(random.Random(42), gems=10 ** 7)
        kinds = [g.do_pull()["kind"] for _ in range(20000)]
        for kind, p in (("animal", 0.2), ("coin", 0.7), ("gem", 0.1)):
            self.assertAlmostEqual(kinds.count(kind) / len(kinds), p, delta=0.015, msg=kind)

    def test_odds_text(self):
        self.assertEqual(vg.odds_text(game()), "동물 20% · 코인 70% · 보석 10%")
        self.assertEqual(vg.odds_text(game(gacha_animal=0.5)), "동물 50% · 코인 43.75% · 보석 6.25%")


class MultiPullTest(unittest.TestCase):
    def test_cost_and_ten_results(self):
        rng = SeqRng([0.1, 0.1, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.95], picks=(0, 0))
        g = game(rng, gems=GACHA_COST * MULTI_PULL)
        res = g.do_pulls(MULTI_PULL)
        self.assertEqual(len(res), 10)
        self.assertEqual([r["kind"] for r in res], ["animal"] * 2 + ["coin"] * 7 + ["gem"])
        self.assertEqual([r["count"] for r in res[:2]], [1, 2])          # 같은 판에서 두 번째는 중복
        self.assertEqual(g.gems, 1)                                       # 50개 내고 보석 결과 1개
        self.assertEqual(g.farm["animals"][ANIMALS[0]["id"]], 2)
        self.assertEqual(g.farm["coins"], sum(r["amount"] for r in res if r["kind"] == "coin"))

    def test_cost_follows_rate(self):
        g = game(SeqRng([0.5]), gems=1000, gacha_cost=2)
        self.assertEqual(g.gacha_cost(), 10)
        g.do_pulls(10)
        self.assertEqual(g.gems, 900)

    def test_short_gems_changes_nothing(self):
        g = game(SeqRng([0.1]), gems=GACHA_COST * MULTI_PULL - 1)
        before = (g.gems, dict(g.farm["animals"]), g.farm["coins"])
        self.assertIsNone(g.do_pulls(MULTI_PULL))
        self.assertEqual((g.gems, dict(g.farm["animals"]), g.farm["coins"]), before)
        self.assertIsNone(g.do_pulls(0))
        self.assertIsNotNone(g.do_pull())                                 # 1회는 됨

    def test_gems_won_mid_way_do_not_change_the_price(self):
        """가격은 처음에 한 번만 뺌: 중간에 보석이 나와도 10번 그대로 뽑음"""
        g = game(SeqRng([0.95]), gems=GACHA_COST * MULTI_PULL)
        res = g.do_pulls(MULTI_PULL)
        self.assertEqual([r["kind"] for r in res], ["gem"] * 10)
        self.assertEqual(g.gems, 10)

    def test_same_rules_as_single_pull(self):
        a, b = game(random.Random(9), gems=500), game(random.Random(9), gems=500)
        many = a.do_pulls(10)
        one = [b.do_pull() for _ in range(10)]
        self.assertEqual(many, one)
        self.assertEqual(a.farm, b.farm)


class MultiTextTest(unittest.TestCase):
    RES = ([{"kind": "animal", "id": ANIMALS[0]["id"], "count": 1}, {"kind": "animal", "id": ANIMALS[0]["id"], "count": 2}]
           + [{"kind": "coin", "amount": 1200}] * 7 + [{"kind": "gem", "amount": 1}])

    def test_summary(self):
        s = vg.multi_summary(self.RES)
        self.assertEqual(s["title"], "10번 뽑았어요!")
        self.assertEqual(s["line"], "새 동물 1 · 중복 1 · 코인 7 · 보석 1")
        self.assertEqual(s["total"], "코인 +8,400 · 보석 +1")
        only = vg.multi_summary([{"kind": "coin", "amount": 5}] * 10)
        self.assertEqual((only["line"], only["total"]), ("코인 10", "코인 +50"))

    def test_cells(self):
        cells = vg.multi_cells(self.RES)
        self.assertEqual(len(cells), 10)
        self.assertEqual((cells[0]["name"], cells[0]["sub"], cells[0]["new"]), (ANIMALS[0]["name"], "새 동물!", True))
        self.assertEqual((cells[1]["sub"], cells[1]["new"]), ("중복", False))
        self.assertEqual((cells[2]["kind"], cells[2]["name"], cells[2]["sub"]), ("coin", "코인", "+1,200"))
        self.assertEqual((cells[9]["kind"], cells[9]["name"], cells[9]["sub"]), ("gem", "보석", "+1"))

    def test_pull_info_and_tip(self):
        g = game(gems=49)
        info = vg.pull_info(g)
        self.assertEqual((info["can"], info["multi_can"], info["multi_cost"]), (True, False, 50))
        self.assertEqual(vg.multi_tip(info), "보석이 모자라요 (10회에 보석 50개가 있어야 해요)")
        g.gems = 50
        info = vg.pull_info(g)
        self.assertTrue(info["multi_can"])
        self.assertEqual(vg.multi_tip(info), "보석 50개로 10번 뽑아요")
        self.assertNotEqual(vg.pull_shape(game(gems=49)), vg.pull_shape(game(gems=50)))   # 10회 버튼이 켜지면 다시 그림
        self.assertEqual(vg.pull_shape(game(gems=50)), vg.pull_shape(game(gems=60)))


if __name__ == "__main__":
    unittest.main()
