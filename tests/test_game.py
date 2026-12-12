"""Game 규칙 테스트 (화면 없이, 가짜 시계·난수로). 지금 동작을 그대로 고정해 두는 안전망입니다.
실행:  uv run python -m unittest discover tests"""
import random
import unittest

from ssalmeok.core.animals import ANIMALS
from ssalmeok.core.balance.levels import LEVELS, level_of
from ssalmeok.core.farm import new_crop, new_farm
from ssalmeok.core.game import Game


class Clock:
    """가짜 시계: t 를 직접 옮깁니다."""
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t


class FakeRng:
    """random() 은 정해 둔 값, choices() 는 정해 둔 동물을 돌려줍니다."""
    def __init__(self, value=0.0, pick=0):
        self.value = value
        self.pick = pick

    def random(self):
        return self.value

    def choices(self, seq, weights=None):
        return [seq[self.pick]]


def make(clock=None, rng=None, **farm):
    f = new_farm()
    f.update(farm)
    return Game(f, clock=clock or Clock(), rng=rng or FakeRng(0.99))


class GrowTest(unittest.TestCase):
    def test_press_counts_and_grows(self):
        g = make()
        g.farm["crops"].append(new_crop("쌀"))         # 레벨디자인 v2·v3: 처음부터 가진 작물은 데이지뿐, 쌀은 산 것
        g.farm["field"].append("쌀")                   # 밭 작물만 자람 (이슈 #217)
        g.count_presses(69)
        daisy, rice = g.crop_state("데이지"), g.crop_state("쌀")
        self.assertEqual((daisy["stage"], daisy["progress"]), (0, 69))
        g.count_presses(1)
        self.assertEqual((daisy["stage"], daisy["progress"]), (1, 0))
        g.count_presses(230)                              # 데이지 70+100+130 = 300 이면 다 자람
        self.assertEqual((daisy["stage"], daisy["progress"]), (3, 0.0))
        self.assertEqual((rice["stage"], rice["progress"]), (2, 123))   # 쌀 71+106 뒤 123 (레벨디자인 v3)
        self.assertEqual((g.total, g.exp), (300, 300))

    def test_ripe_crop_stops_growing(self):
        g = make()
        g.count_presses(1000)
        self.assertEqual(g.crop_state("데이지")["stage"], 3)
        self.assertEqual(g.crop_state("데이지")["progress"], 0.0)

    def test_harvest(self):
        g = make()
        self.assertIsNone(g.harvest("데이지"))          # 아직 안 자람
        self.assertIsNone(g.harvest("호두"))            # 없는 작물
        g.count_presses(300)
        self.assertEqual(g.harvest("데이지"), 4)        # 담긴 값 (코인은 바구니에서 팔 때, 레벨디자인 v3 데이지 1레벨 4코인)
        self.assertEqual(g.farm["coins"], 0)
        self.assertEqual(g.farm["basket"]["crops"]["데이지"], {"n": {"1": 1}, "coins": 4})
        self.assertEqual(g.crop_state("데이지")["stage"], 0)

    def test_auto_harvest(self):
        g = make(auto=True)
        self.assertEqual(g.count_presses(300), 1)          # 데이지만 다 자라 바로 수확 (바구니로)
        self.assertEqual((g.farm["coins"], g.basket_value(), g.basket_used()), (0, 4, 1))
        self.assertEqual(g.crop_state("데이지")["stage"], 0)

    def test_auto_count(self):
        """자동 수확한 횟수를 작물별로 셉니다 (화면이 수확 그림을 잠깐 보이려고 늘어난 것을 봄). 직접 수확은 세지 않음."""
        g = make(auto=True)
        self.assertEqual(g.auto_count, {})
        g.count_presses(299)
        self.assertEqual(g.auto_count, {})
        g.count_presses(1)
        self.assertEqual(g.auto_count, {"데이지": 1})
        g2 = make()
        g2.count_presses(300)
        g2.harvest("데이지")
        self.assertEqual(g2.auto_count, {})

    def test_auto_count_remote_input(self):
        """같이 치는 기기에서 온 입력으로 자동 수확해도 셉니다 (한 번에 여러 바퀴 돌면 그만큼)"""
        g = make(auto=True)
        out = g.remote_input(1000, 0)
        self.assertEqual(sum(g.auto_count.values()), out["harvested"])
        self.assertGreater(g.auto_count["데이지"], 1)

    def test_basket_count(self):
        """바구니에 담은 개수를 작물별로 셉니다: 손 수확·자동 수확·같이 치는 기기 모두. 꽉 차 못 담으면 늘지 않고, 팔아도 줄지 않음 (이슈 #56)"""
        g = make()
        g.count_presses(300)
        self.assertEqual(g.basket_count, {})
        g.harvest("데이지")
        self.assertEqual(g.basket_count, {"데이지": 1})
        g.sell("데이지")
        self.assertEqual(g.basket_count, {"데이지": 1})
        g2 = make(auto=True)
        out = g2.remote_input(1000, 0)
        self.assertEqual(sum(g2.basket_count.values()), out["harvested"])
        self.assertEqual(g2.basket_count, g2.auto_count)
        g3 = make()
        g3.farm["basket"]["cap"] = 0
        g3.count_presses(300)
        self.assertEqual(g3.harvest("데이지"), "full")
        self.assertEqual(g3.basket_count, {})

    def test_income(self):
        g = make()
        self.assertAlmostEqual(g.income_per_1000(), 4 / 300 * 1000)           # 데이지 1레벨만
        g.farm["crops"].append(new_crop("쌀"))
        self.assertAlmostEqual(g.income_per_1000(), 4 / 300 * 1000)           # 밭 밖 작물은 셈하지 않음 (이슈 #217)
        g.farm["field"].append("쌀")
        self.assertAlmostEqual(g.income_per_1000(), 4 / 300 * 1000 + 19 / 318 * 1000)


class LevelTest(unittest.TestCase):
    def test_level_of(self):
        self.assertEqual(level_of(0), 1)
        self.assertEqual(level_of(1299), 1)
        self.assertEqual(level_of(1300), 2)
        self.assertEqual(level_of(-5), 1)
        self.assertEqual(level_of(21_060_000), 500)                # 레벨디자인 v3: 1~500레벨
        self.assertEqual(level_of(21_059_999), 499)
        self.assertEqual(level_of(LEVELS[9]), 10)
        self.assertEqual(level_of(LEVELS[-1] * 10), len(LEVELS))


class ShopTest(unittest.TestCase):
    def test_buy_crop_needs_level_and_coins(self):
        g = make(coins=2800)
        self.assertFalse(g.buy("crop", "쌀"))            # Lv. 5 부터 (레벨디자인 v3)
        g.exp = LEVELS[4]
        self.assertTrue(g.buy("crop", "쌀"))
        self.assertEqual(g.farm["coins"], 0)
        self.assertEqual(g.crop_state("쌀"), {"id": "쌀", "level": 1, "stage": 0, "progress": 0.0})
        self.assertIsNone(g.price_for("crop", "쌀"))     # 이미 있음
        g.farm["coins"] = 10**9
        self.assertFalse(g.buy("crop", "쌀"))
        self.assertFalse(g.buy("crop", "보리"))          # Lv. 10 부터 (코인이 넉넉해도)

    def test_buy_crop_level(self):
        g = make(coins=19)
        self.assertEqual(g.price_for("level", "데이지"), 20)
        self.assertFalse(g.buy("level", "데이지"))
        g.farm["coins"] = 20
        self.assertTrue(g.buy("level", "데이지"))
        self.assertEqual(g.crop_state("데이지")["level"], 2)
        self.assertEqual(g.farm["coins"], 0)
        g.crop_state("데이지")["level"] = 19
        self.assertEqual(g.price_for("level", "데이지"), 533)    # 20레벨로 올리는 값 (레벨디자인 v3)
        g.crop_state("데이지")["level"] = 20
        self.assertIsNone(g.price_for("level", "데이지"))   # 최고 레벨

    def test_buy_auto_skin_font_effect(self):
        g = make(coins=10**6)
        self.assertTrue(g.buy("auto"))
        self.assertTrue(g.farm["auto"])
        self.assertIsNone(g.price_for("auto"))
        self.assertTrue(g.buy("skin", "blue"))
        self.assertIn("blue", g.farm["skins"])
        self.assertTrue(g.buy("effect", "rain"))
        self.assertEqual(g.farm["effects"], ["rain"])
        self.assertIsNone(g.price_for("effect", "rain"))
        self.assertIsNone(g.price_for("font", "default"))   # 기본 글꼴은 이미 가짐
        self.assertEqual(g.farm["coins"], 10**6 - 77777 - 1000 - 5000)

    def test_select_skin_and_font(self):
        g = make()
        self.assertIsNone(g.select_skin("blue"))         # 안 산 스킨
        self.assertFalse(g.select_skin("green"))         # 이미 그 스킨
        g.farm["skins"].append("blue")
        self.assertTrue(g.select_skin("blue"))
        self.assertEqual(g.farm["skin"], "blue")
        self.assertIsNone(g.select_font("gaegu"))
        self.assertFalse(g.select_font("default"))


class BoostTest(unittest.TestCase):
    def test_prices(self):
        g = make()
        self.assertEqual(g.boost_price("b2"), 40)
        self.assertIsNone(g.price_for("boost", "b5"))    # 없앤 3분 5배는 못 삼
        self.assertFalse(g.buy("boost", "b5"))

    def test_crop_boost_timing(self):
        clk = Clock(1000.0)
        g = make(clock=clk, coins=1000)
        self.assertTrue(g.buy("boost", "b2"))            # 30분 2배
        self.assertEqual(g.farm["coins"], 1000 - 40)
        self.assertEqual(g.boost_info("crop"), (2, 2800.0))
        self.assertIsNone(g.price_for("boost", "b2"))    # 사용 중에는 못 삼
        g.press(10, clk.t)
        self.assertEqual(g.crop_state("데이지")["progress"], 20)
        self.assertEqual(g.total, 10)                    # 타자 수는 그대로
        clk.t = 2799.9
        self.assertTrue(g.boost_active())
        self.assertEqual(g.pop_expired(), set())
        clk.t = 2800.0
        self.assertFalse(g.boost_active())
        self.assertEqual(g.pop_expired(), {"boost"})
        self.assertEqual(g.pop_expired(), set())
        self.assertEqual(g.boost_mult(), 1)

    def test_level_boost(self):
        clk = Clock(1000.0)
        g = make(clock=clk, gems=4)
        self.assertIsNone(g.buy_level_boost(3))          # 없는 배수
        self.assertIsNone(g.buy_level_boost(5))          # 없앤 레벨 5배 (3분)
        self.assertEqual(g.buy_level_boost(2), "ok")
        self.assertEqual(g.gems, 3)
        self.assertEqual(g.boost_info("level"), (2, 1300.0))
        g.press(10, clk.t)
        self.assertEqual((g.total, g.exp), (10, 20))
        self.assertEqual(g.buy_level_boost(2), "ok")        # 같은 배수는 시간 추가
        self.assertEqual(g.boost_info("level"), (2, 1600.0))
        g.gems = 0
        self.assertIsNone(g.buy_level_boost(2))
        clk.t = 1600.0
        self.assertEqual(g.lvl_mult(), 1)
        self.assertEqual(g.pop_expired(), {"lboost"})

    def test_five_x_removed_from_tables(self):
        """#24: 작물 '3분 5배'와 레벨 '5배 (3분)'은 팔지 않음 (업데이트로 넘어온 것만 이어 켬: CarryStateTest)"""
        from ssalmeok.core.balance.boosts import BOOSTS, LEVEL_BOOSTS, RETIRED_BOOSTS, RETIRED_LEVEL_BOOSTS
        self.assertEqual([b["id"] for b in BOOSTS], ["b2"])
        self.assertEqual([b["mult"] for b in LEVEL_BOOSTS], [2])
        self.assertEqual([b["id"] for b in RETIRED_BOOSTS], ["b5"])
        self.assertEqual([b["mult"] for b in RETIRED_LEVEL_BOOSTS], [5])


class InputTest(unittest.TestCase):
    def test_cps(self):
        g = make()
        for i in range(10):
            g.press(1, i * 0.1)
        self.assertEqual(g.update_cps(1.0), 10)
        self.assertEqual(g.update_cps(2.5), 0)
        self.assertEqual(g.best, 10)
        self.assertEqual(g.last_press, 1000.0)           # 벽시계 (화면이 clock() 과 비교함)

    def test_click_gem_and_cap(self):
        g = make(rng=FakeRng(0.0))                       # 늘 당첨
        got = [g.click(10.0 + i * 0.01) for i in range(12)]
        self.assertEqual(got, [True] * 10 + [False] * 2)  # 1초에 10번까지만
        self.assertEqual(g.gems, 10)
        self.assertTrue(g.click(11.5))
        g2 = make(rng=FakeRng(0.5))
        self.assertFalse(g2.click(1.0))
        self.assertEqual(g2.gems, 0)


class RemoteInputTest(unittest.TestCase):
    """같이 치는 기기에서 온 횟수(Game.remote_input)는 그만큼 한 번씩 누른 것과 같아야 함 (주 기기의 부스트·자동 수확 그대로)"""

    def test_same_as_pressing_one_by_one(self):
        import copy
        from ssalmeok.core.balance.boosts import BOOSTS, LEVEL_BOOSTS
        from ssalmeok.core.balance.crops import CROPS
        from ssalmeok.core.farm import new_crop
        clk = Clock(1000.0)
        for trial in range(120):
            r = random.Random(trial)
            f = new_farm()
            f["crops"] = [new_crop(c["name"]) for c in r.sample(CROPS, r.randint(1, len(CROPS)))]
            for st in f["crops"]:
                st["stage"] = r.randint(0, 3)
                st["progress"] = 0.0 if st["stage"] == 3 else float(r.randint(0, 2))
            f["auto"] = r.random() < 0.7
            a = Game(copy.deepcopy(f), clock=clk)
            b = Game(copy.deepcopy(f), clock=clk)
            if r.random() < 0.5:
                bid = r.choice(BOOSTS)["id"]
                a.start_boost(bid)
                b.start_boost(bid)
            if r.random() < 0.5:
                lb = r.choice(LEVEL_BOOSTS)
                a.start_level_boost(lb)
                b.start_level_boost(lb)
            n = r.randint(1, 2000)
            for _ in range(n):
                a.count_presses(1)
            res = b.remote_input(n)
            with self.subTest(trial=trial, n=n, auto=f["auto"]):
                self.assertEqual((a.total, a.exp, a.farm), (b.total, b.exp, b.farm))
                self.assertEqual(res["presses"], n)

    def test_clicks_roll_gems_without_click_cap(self):
        g = make(rng=FakeRng(0.0))                       # 늘 당첨
        res = g.remote_input(0, 25)                      # 1초에 10번 제한은 보낸 기기에서 이미 셈
        self.assertEqual((res["clicks"], res["gems"], g.gems), (25, 25, 25))
        g2 = make(rng=FakeRng(0.99))
        self.assertEqual(g2.remote_input(5, 3)["gems"], 0)

    def test_gems_added_as_is(self):
        g = make(rng=FakeRng(0.0))                       # 확률을 굴리지 않음 (늘 당첨이어도 보석은 보낸 수 그대로)
        before = (g.total, g.farm["counts"]["clicks"], g.farm["counts"]["keys"])
        res = g.remote_input(0, 0, gems=3)
        self.assertEqual(g.gems, 3)
        self.assertEqual(res["gems"], 3)
        self.assertEqual((g.total, g.farm["counts"]["clicks"], g.farm["counts"]["keys"]), before)
        from ssalmeok.core.game import REMOTE_MAX_GEMS
        g2 = make()
        self.assertEqual(g2.remote_input(0, 0, gems=REMOTE_MAX_GEMS * 5)["gems"], REMOTE_MAX_GEMS)
        self.assertEqual(make().remote_input(0, 0, gems=-2)["gems"], 0)

    def test_caps_and_bad_values(self):
        from ssalmeok.core.game import REMOTE_MAX_CLICKS, REMOTE_MAX_PRESSES
        g = make()
        res = g.remote_input(REMOTE_MAX_PRESSES * 3, REMOTE_MAX_CLICKS * 3)
        self.assertEqual((res["presses"], res["clicks"]), (REMOTE_MAX_PRESSES, REMOTE_MAX_CLICKS))
        self.assertEqual(g.total, REMOTE_MAX_PRESSES)
        self.assertEqual(make().remote_input(-5, -1)["presses"], 0)


class GachaTest(unittest.TestCase):
    def test_pull_animal_and_coin(self):
        rng = FakeRng(0.1, pick=0)                       # 0.1 < 0.2 이면 동물
        g = make(rng=rng, gems=14)
        aid = ANIMALS[0]["id"]
        self.assertEqual(g.do_pull(), {"kind": "animal", "id": aid, "count": 1})
        self.assertEqual(g.do_pull(), {"kind": "animal", "id": aid, "count": 2})
        self.assertEqual(g.gems, 4)
        self.assertIsNone(g.do_pull())                   # 보석 부족
        g.gems = 5
        rng.value = 0.5
        self.assertEqual(g.do_pull(), {"kind": "coin", "amount": 10})   # 1,000타당 수입 x 1/3 = 4.4 -> 읽기 쉬운 값의 최소 10
        self.assertEqual(g.farm["coins"], 10)

    def test_seeded_pulls_are_repeatable(self):
        def run(seed):
            g = make(rng=random.Random(seed), gems=100)
            res = [g.do_pull() for _ in range(20)]
            return res, g.farm
        a, fa = run(7)
        b, fb = run(7)
        self.assertEqual(a, b)
        self.assertEqual(fa, fb)
        animals = [r for r in a if r["kind"] == "animal"]
        gems = [r for r in a if r["kind"] == "gem"]
        self.assertEqual(sum(fa["animals"].values()), len(animals))
        self.assertEqual(fa["gems"], len(gems))                          # 보석 결과는 1개씩
        self.assertEqual(fa["coins"], 10 * (20 - len(animals) - len(gems)))

    def test_exchange_dups(self):
        g = make(animals={"cat": 3, "dog": 1, "fox": 2}, gems=1)
        self.assertEqual(g.dup_count(), 3)
        self.assertEqual(g.exchange_dups(), 3)
        self.assertEqual(g.farm["animals"], {"cat": 1, "dog": 1, "fox": 1})
        self.assertEqual(g.gems, 7)
        self.assertEqual(g.exchange_dups(), 0)

    def test_slots(self):
        g = make(gems=100)
        self.assertEqual((g.slot_price(), g.walk_slot_price()), (2, 3))
        self.assertTrue(g.buy_slot())
        self.assertTrue(g.buy_walk_slot())
        self.assertEqual((g.farm["animal_slots"], g.farm["walk_slots"]), (4, 2))
        self.assertEqual(g.gems, 95)
        self.assertEqual((g.slot_price(), g.walk_slot_price()), (3, 4))
        g.farm["animal_slots"] = g.farm["walk_slots"] = 10
        self.assertIsNone(g.slot_price())
        self.assertFalse(g.buy_slot())
        self.assertFalse(g.buy_walk_slot())
        g.farm["animal_slots"] = 9
        g.gems = 7
        self.assertFalse(g.buy_slot())                  # 마지막 칸은 보석 8개
        self.assertEqual(g.slot_price(), 8)


class ResetTest(unittest.TestCase):
    def test_reset(self):
        clk = Clock(0.0)
        g = make(clock=clk, coins=10**6, gems=50, animals={"cat": 2})
        g.press(500, 0.0)
        g.update_cps(0.0)
        g.buy("boost", "b2")
        g.buy_level_boost(2)
        g.reset()
        self.assertEqual((g.total, g.best), (0, 0))
        self.assertEqual(g.farm, new_farm())
        self.assertIsNone(g.boost)
        self.assertIsNone(g.lboost)
        self.assertEqual(len(g.recent), 0)

    def test_replace_clears_runtime_state(self):
        """C13: 초기화와 불러오기가 같이 쓰는 한 곳. 저장하지 않는 진행 상태도 처음으로"""
        g = make(gems=50)
        g.press(30, 0.0)
        g.update_cps(0.0)
        g.click(0.0)
        g.buy_level_boost(2)
        g.expired.add("boost")
        farm = new_farm()
        farm["coins"] = 77
        g.replace(1234, farm)
        self.assertEqual((g.total, g.best, g.cur_cps), (1234, 0, 0))
        self.assertIs(g.farm, farm)
        self.assertEqual((len(g.recent), len(g.click_recent), g.expired), (0, 0, set()))
        self.assertIsNone(g.lboost)


class AnimalToggleTest(unittest.TestCase):
    def test_toggle_needs_ownership(self):
        """U1/C5: 가지지 않은 동물은 켤 수 없음 (화면이 예전 칸을 보여 줘도 규칙이 막음)"""
        g = make(animals={"cat": 1})
        self.assertIsNone(g.toggle_animal(False, "dog"))
        self.assertIsNone(g.toggle_animal(True, "dog"))
        self.assertEqual((g.farm["animal_on"], g.farm["walk_on"]), ([], []))
        self.assertEqual(g.toggle_animal(False, "cat"), "on")
        self.assertEqual(g.farm["animal_on"], ["cat"])
        g.farm["animals"] = {}                         # 초기화 등으로 없어진 뒤에도 켜져 있던 것은 끌 수 있음
        self.assertEqual(g.toggle_animal(False, "cat"), "off")
        self.assertEqual(g.farm["animal_on"], [])

    def test_toggle_slots_full(self):
        g = make(animals={"cat": 1, "dog": 1}, walk_slots=1)
        self.assertEqual(g.toggle_animal(True, "cat"), "on")
        self.assertEqual(g.toggle_animal(True, "dog"), "full")
        self.assertEqual(g.farm["walk_on"], ["cat"])
        self.assertEqual(g.toggle_animal(False, "dog"), "on")      # 화면 안 칸은 따로 셈

    def test_dup_reward(self):
        g = make(animals={"cat": 3, "fox": 2})
        self.assertEqual(g.dup_reward(), 3 * 2)
        gems = g.gems
        g.exchange_dups()
        self.assertEqual(g.gems - gems, 6)
        self.assertEqual(g.dup_reward(), 0)


if __name__ == "__main__":
    unittest.main()


class MonotonicTest(unittest.TestCase):
    """C6: 시간을 재는 규칙(부스트, 초당 입력, 클릭 제한)은 단조 시계만 봄. 벽시계가 뒤로 가도 영향 없음"""

    def setUp(self):
        self.wall = Clock(10_000.0)
        self.mono = Clock(500.0)
        f = new_farm()
        f.update({"coins": 10**6, "gems": 50})
        self.g = Game(f, clock=self.wall, mono=self.mono, rng=FakeRng(0.0))     # 클릭은 늘 당첨

    def test_click_gems_not_blocked_by_wall_clock_back(self):
        g = self.g
        for _ in range(10):
            self.assertTrue(g.click())                   # 한 번에 10번까지
            self.mono.t += 0.05
        self.wall.t -= 3600                              # 벽시계를 1시간 뒤로
        self.mono.t += 1.0                               # 실제로는 1초 지남
        got = []
        for _ in range(20):
            got.append(g.click())
            self.mono.t += 0.2
        self.assertEqual(got.count(True), 20)            # 막히지 않음 (예전에는 5개만)

    def test_cps_not_inflated_by_wall_clock_back(self):
        g = self.g
        for _ in range(10):
            g.press(1)
            self.mono.t += 0.05
        self.assertEqual(g.update_cps(), 10)
        self.wall.t -= 3600
        self.mono.t += 3.0                               # 실제 3초 지남 -> 1초 창이 비어야 함
        self.assertEqual(g.update_cps(), 0)
        self.assertEqual(g.best, 10)

    def test_wall_clock_back_does_not_extend_boost(self):
        g = self.g
        self.assertTrue(g.buy("boost", "b2"))            # 1800초
        self.wall.t -= 3600
        self.mono.t += 100
        self.assertTrue(g.boost_active())
        self.assertAlmostEqual(g.boost_left("crop"), 1700.0)
        self.mono.t += 1700                              # 벽시계로는 아직 한 시간 남았어도 끝남
        self.assertFalse(g.boost_active())
        self.assertEqual(g.pop_expired(), {"boost"})

    def test_wall_clock_forward_does_not_end_boost(self):
        g = self.g
        g.buy_level_boost(2)                             # 300초
        self.wall.t += 3600
        self.mono.t += 10
        self.assertTrue(g.lboost_active())
        self.assertAlmostEqual(g.boost_left("level"), 290.0)

    def test_boost_info_end_time_follows_wall_scale_for_display(self):
        """화면은 info[1] - clock() 으로 남은 시간을 구함: 벽시계가 움직여도 남은 시간이 맞음"""
        g = self.g
        g.buy("boost", "b2")
        self.wall.t -= 3600
        mult, end = g.boost_info("crop")
        self.assertEqual(mult, 2)
        self.assertAlmostEqual(end - g.clock(), 1800.0)
        self.assertIsNone(g.boost_info("level"))

    def test_idle_secs_uses_mono(self):
        g = self.g
        g.press(1)
        self.wall.t -= 3600
        self.mono.t += 5
        self.assertAlmostEqual(g.idle_secs(), 5.0)

    def test_single_clock_serves_both(self):
        clk = Clock(1000.0)
        g = make(clock=clk)
        self.assertIs(g.mono, clk)

    def test_default_clocks_are_real(self):
        import time
        g = Game(new_farm())
        self.assertIs(g.clock, time.time)
        self.assertIs(g.mono, time.monotonic)


class CarryStateTest(unittest.TestCase):
    """C4: 부스트 남은 시간을 넘기고 이어 받기 (Game 쪽. 파일은 test_carry.py)"""

    def pair(self):
        a_clk, b_clk = Clock(100.0), Clock(9000.0)        # 두 프로세스의 단조 시계는 서로 상관없음
        fa, fb = new_farm(), new_farm()
        fa.update({"coins": 10**6, "gems": 50})
        return (Game(fa, clock=a_clk, mono=a_clk, rng=FakeRng(0.99)), a_clk,
                Game(fb, clock=b_clk, mono=b_clk, rng=FakeRng(0.99)), b_clk)

    def test_nothing_active(self):
        a, _, b, _ = self.pair()
        self.assertEqual(a.carry_state(), {})
        self.assertEqual(b.restore_carry({}), [])

    def test_round_trip_both_boosts(self):
        a, ac, b, bc = self.pair()
        a.buy("boost", "b2")
        a.buy_level_boost(2)
        ac.t += 30
        state = a.carry_state()
        self.assertEqual(state["crop"]["id"], "b2")
        self.assertAlmostEqual(state["crop"]["left"], 1770.0)
        self.assertEqual(state["level"]["mult"], 2)
        self.assertEqual(sorted(b.restore_carry(state, elapsed=5)), ["crop", "level"])
        self.assertAlmostEqual(b.boost_left("crop"), 1765.0)
        self.assertEqual((b.boost_mult(), b.lvl_mult()), (2, 2))
        bc.t += 1765
        self.assertFalse(b.boost_active())
        self.assertEqual(b.pop_expired(), {"boost"})

    def test_expired_when_elapsed_exceeds_left(self):
        a, ac, b, _ = self.pair()
        a.buy("boost", "b2")
        ac.t += 1790
        self.assertEqual(b.restore_carry(a.carry_state(), elapsed=20), [])
        self.assertIsNone(b.boost)

    def test_bad_values_skipped(self):
        _, _, b, _ = self.pair()
        for state in ({"crop": {"id": "nope", "left": 10}}, {"crop": {"id": "b2", "left": "10"}},
                      {"crop": {"id": "b2", "left": float("nan")}}, {"crop": {"id": "b2", "left": True}},
                      {"crop": {"id": "b2", "left": -5}}, {"level": {"mult": 7, "left": 10}},
                      {"level": {"mult": 2}}, {"crop": 3, "level": None}, "x", None):
            self.assertEqual(b.restore_carry(state), [], state)
        self.assertIsNone(b.boost)
        self.assertIsNone(b.lboost)

    def test_left_is_capped(self):
        _, _, b, _ = self.pair()
        b.restore_carry({"crop": {"id": "b5", "left": 10**9}})       # 없앤 5배도 그 부스트의 최대 시간까지
        self.assertAlmostEqual(b.boost_left("crop"), 180.0)
        b.restore_carry({"level": {"mult": 2, "left": 10**12}})
        self.assertAlmostEqual(b.boost_left("level"), 24 * 3600.0)

    def test_does_not_override_running_boost(self):
        a, _, b, _ = self.pair()
        b.restore_carry({"crop": {"id": "b5", "left": 100}})
        a.buy("boost", "b2")
        self.assertEqual(b.restore_carry(a.carry_state()), [])
        self.assertEqual(b.boost["id"], "b5")

    def test_retired_five_x_keeps_running_until_expiry(self):
        """#24: 5배를 없애기 전 앱이 켜 둔 5배(carry.json)는 남은 시간까지 그대로 돌고, 끝나면 다시 살 수 없음"""
        a, _, b, bc = self.pair()
        state = {"crop": {"id": "b5", "left": 120}, "level": {"mult": 5, "left": 90}}
        self.assertEqual(sorted(b.restore_carry(state, elapsed=10)), ["crop", "level"])
        self.assertEqual((b.boost_mult(), b.lvl_mult()), (5, 5))
        self.assertAlmostEqual(b.boost_left("crop"), 110.0)
        self.assertAlmostEqual(b.boost_left("level"), 80.0)
        b.press(10, bc.t)
        self.assertEqual((b.exp, b.crop_state("데이지")["progress"]), (50, 50))
        self.assertEqual(b.carry_state()["crop"]["id"], "b5")              # 또 업데이트해도 남은 시간 그대로 넘김
        b.farm["gems"] = 10
        self.assertEqual(b.buy_level_boost(2), "blocked")                  # 레벨 부스터는 겹치지 않음
        self.assertIsNone(b.price_for("boost", "b2"))                      # 작물 부스트도 사용 중
        bc.t += 110
        self.assertEqual((b.boost_mult(), b.lvl_mult()), (1, 1))
        self.assertEqual(b.pop_expired(), {"boost", "lboost"})
        self.assertIsNone(b.price_for("boost", "b5"))
        self.assertIsNone(b.buy_level_boost(5))
        self.assertEqual(b.buy_level_boost(2), "ok")


class MacroTest(unittest.TestCase):
    """매크로 막기 (core/balance/macro.py): 최근 1초에 PRESS_CAP 번까지만 세고, 빠른 초가 오래 이어질 때만 의심.
    가짜 단조 시계로 시각을 직접 넣습니다."""

    def setUp(self):
        from ssalmeok.core.balance import macro
        self.m = macro
        self.mono = Clock(1000.0)
        self.g = Game(new_farm(), clock=Clock(10_000.0), mono=self.mono, rng=FakeRng(0.99))

    def type_at(self, rate, secs, start=None, g=None):
        """start 부터 secs 초 동안 초당 rate 번 고르게 누름. 센 횟수의 합"""
        g = g or self.g
        start = self.mono.t if start is None else start
        n = int(rate * secs)
        counted = 0
        for i in range(n):
            t = start + i / rate
            self.mono.t = t
            counted += g.press(1, t)
        self.mono.t = start + secs
        return counted

    def test_cap_within_one_second(self):
        g = self.g
        got = [g.press(1, 5.0 + i * 0.01) for i in range(90)]      # 0.9초 안에 90번
        self.assertEqual(sum(got), self.m.PRESS_CAP)
        self.assertEqual(got[:self.m.PRESS_CAP], [1] * self.m.PRESS_CAP)
        self.assertEqual(g.total, self.m.PRESS_CAP)
        self.assertEqual(g.exp, self.m.PRESS_CAP)
        self.assertEqual(g.update_cps(5.9), 90)                    # 초당 횟수·최고 기록은 실제 누른 횟수 그대로
        self.assertEqual(g.best, 90)
        self.assertFalse(g.suspect)

    def test_sliding_window(self):
        g = self.g
        cap = self.m.PRESS_CAP
        self.assertEqual(g.press(cap, 10.0, times=[10.0] * cap), cap)      # 10.0 에 한꺼번에 (시각이 그렇다고 함)
        self.assertEqual(g.press(5, 10.9), 0)                      # 아직 1초 안
        self.assertEqual(g.press(5, 11.05), 5)                     # 10.0 의 것이 1초 창에서 빠짐

    def test_palm_rub_burst_capped_not_suspected(self):
        """손바닥으로 문지르기: 30초 동안 초당 250번 -> 초당 60번만 세고 의심하지 않음"""
        counted = self.type_at(250, 30)
        self.assertEqual(counted, self.m.PRESS_CAP * 30)
        self.assertFalse(self.g.suspect)

    def test_long_macro_suspected_then_zero(self):
        g = self.g
        counted = self.type_at(30, 155)                            # 초당 30번(빠른 초)을 쉬지 않고 155초
        self.assertTrue(g.suspect)
        self.assertLess(counted, 30 * 155)
        before = g.total
        self.assertEqual(self.type_at(30, 10), 0)                  # 의심 중에는 하나도 안 셈
        self.assertEqual(g.total, before)
        self.assertGreater(g.update_cps(self.mono.t), 20)          # 초당 횟수는 실제 그대로

    def test_suspected_only_after_enough_fast_seconds(self):
        g = self.g
        self.type_at(30, self.m.SUSPECT_SECONDS - 1)
        self.assertFalse(g.suspect)
        self.type_at(30, 1)
        self.assertTrue(g.suspect)

    def test_clears_after_calm_seconds_and_resume_suspects_again(self):
        g = self.g
        self.type_at(30, 160)
        self.assertTrue(g.suspect)
        end = self.mono.t
        self.assertTrue(g.check_suspect(end + self.m.CLEAR_SECONDS - 0.5))     # 아직 덜 쉼
        self.assertFalse(g.check_suspect(end + self.m.CLEAR_SECONDS + 0.01))   # 조용한 초가 이어짐 -> 풀림
        self.mono.t = end + self.m.CLEAR_SECONDS + 1
        self.assertEqual(self.type_at(10, 3), 30)                  # 보통 빠르기는 다시 다 셈
        self.assertFalse(g.suspect)
        self.type_at(30, 2)                                        # 곧바로 다시 매크로: 최근 3분 기록이 남아 있어 바로 의심
        self.assertTrue(g.suspect)

    def test_calm_typing_while_suspected_clears(self):
        g = self.g
        self.type_at(30, 160)
        self.type_at(10, self.m.CLEAR_SECONDS + 1)                 # 사람 빠르기로 치면 그것도 '조용한 초'
        self.assertFalse(g.check_suspect(self.mono.t))

    def test_human_typing_never_suspected(self):
        counted = self.type_at(12, 600)                            # 초당 12번을 10분
        self.assertEqual(counted, 12 * 600)
        self.assertEqual(self.g.total, 12 * 600)
        self.assertFalse(self.g.suspect)

    def test_remote_input_not_capped(self):
        g = self.g
        g.remote_input(5000)
        self.assertEqual(g.total, 5000)
        self.assertFalse(g.suspect)
        self.assertEqual(g.update_cps(self.mono.t), 0)             # 다른 기기 것은 이 컴퓨터의 초당 횟수가 아님

    def test_replace_keeps_suspect(self):
        """같이 치는 기기가 서버 기록으로 맞춰도(replace) 의심은 그대로"""
        g = self.g
        self.type_at(30, 160)
        g.replace(5, new_farm())
        self.assertTrue(g.suspect)
        self.assertEqual(g.press(1, self.mono.t), 0)

    def test_pin_for_debug(self):
        g = self.g
        g.pin_suspect(True)
        self.assertTrue(g.check_suspect(self.mono.t + 100))        # 조용해도 붙잡아 둠
        self.assertEqual(g.press(1, self.mono.t + 100), 0)
        g.pin_suspect(False)
        self.assertFalse(g.suspect)
        self.assertEqual(g.press(1, self.mono.t + 101), 1)

    # ----- 시각을 모아서 넘기는 곳 (Mac 의 이벤트 탭) -----
    def test_batched_times_spread_fully_counted(self):
        """화면 스레드가 3초 멈췄다가 초당 12번 친 36번을 한 번에 넘겨도 시각대로 봐서 다 셈"""
        g = self.g
        times = [50.0 + i / 12 for i in range(36)]
        self.assertEqual(g.press(36, 53.0, times=times), 36)
        self.assertFalse(g.suspect)
        self.assertEqual(g.update_cps(53.0), 12)                   # 초당 횟수도 실제 빠르기 (36 이 아님)

    def test_batched_times_real_burst_capped(self):
        g = self.g
        times = [70.0 + i / 200 for i in range(100)]               # 0.5초 안에 100번
        self.assertEqual(g.press(100, 70.6, times=times), self.m.PRESS_CAP)

    def test_long_stall_batches_not_suspected(self):
        """Mac 에서 화면 스레드가 자주 멈춰도 시각이 있으면 사람 빠르기는 의심하지 않음"""
        g = self.g
        counted = 0
        for k in range(200):                                       # 3초마다 몰아서 200번 = 600초
            start = 100.0 + 3 * k
            times = [start + i / 12 for i in range(36)]
            counted += g.press(36, start + 3, times=times)
        self.assertEqual(counted, 36 * 200)
        self.assertFalse(g.suspect)

    def test_timeless_batch_after_gap_spread(self):
        """시각 없이 한 번에 많이 와도 지난 입력 뒤로 오래 지났으면 몰아 친 것으로 보지 않음"""
        g = self.g
        g.press(1, 200.0)
        self.assertEqual(g.press(50, 205.0), 50)                   # 5초 동안 50번 = 초당 10번
        self.assertFalse(g.suspect)
        self.assertEqual(g.press(100, 205.01), self.m.PRESS_CAP - 10)   # 바로 뒤 0.01초에 100번: 몰아 친 것 (지난 1초의 10번 + 50)
