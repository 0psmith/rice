"""Game 규칙 테스트 (화면 없이, 가짜 시계·난수로). 지금 동작을 그대로 고정해 두는 안전망입니다.
실행:  uv run python -m unittest discover tests"""
import random
import unittest

from ssalmeok.core.animals import ANIMALS
from ssalmeok.core.balance.levels import LEVELS, level_of
from ssalmeok.core.farm import new_farm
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
        g.press(69, 1.0)
        daisy, rice = g.crop_state("데이지"), g.crop_state("쌀")
        self.assertEqual((daisy["stage"], daisy["progress"]), (0, 69))
        g.press(1, 1.0)
        self.assertEqual((daisy["stage"], daisy["progress"]), (1, 0))
        g.press(230, 1.0)                              # 데이지 70+100+130 = 300 이면 다 자람
        self.assertEqual((daisy["stage"], daisy["progress"]), (3, 0.0))
        self.assertEqual((rice["stage"], rice["progress"]), (2, 50))    # 쌀 100+150 뒤 50
        self.assertEqual((g.total, g.exp), (300, 300))

    def test_ripe_crop_stops_growing(self):
        g = make()
        g.press(1000, 1.0)
        self.assertEqual(g.crop_state("데이지")["stage"], 3)
        self.assertEqual(g.crop_state("데이지")["progress"], 0.0)

    def test_harvest(self):
        g = make()
        self.assertIsNone(g.harvest("데이지"))          # 아직 안 자람
        self.assertIsNone(g.harvest("호두"))            # 없는 작물
        g.press(300, 1.0)
        self.assertEqual(g.harvest("데이지"), 10)
        self.assertEqual(g.farm["coins"], 10)
        self.assertEqual(g.crop_state("데이지")["stage"], 0)

    def test_auto_harvest(self):
        g = make(auto=True)
        self.assertEqual(g.press(300, 1.0), 1)          # 데이지만 다 자라 바로 수확
        self.assertEqual(g.farm["coins"], 10)
        self.assertEqual(g.crop_state("데이지")["stage"], 0)

    def test_income(self):
        g = make()
        self.assertAlmostEqual(g.income_per_1000(), 10 / 300 * 1000 + 20 / 450 * 1000)


class LevelTest(unittest.TestCase):
    def test_level_of(self):
        self.assertEqual(level_of(0), 1)
        self.assertEqual(level_of(9), 1)
        self.assertEqual(level_of(10), 2)
        self.assertEqual(level_of(LEVELS[9]), 10)
        self.assertEqual(level_of(LEVELS[-1] * 10), len(LEVELS))


class ShopTest(unittest.TestCase):
    def test_buy_crop_needs_level_and_coins(self):
        g = make(coins=300)
        self.assertFalse(g.buy("crop", "호두"))          # Lv. 10 부터
        g.exp = LEVELS[9]
        self.assertTrue(g.buy("crop", "호두"))
        self.assertEqual(g.farm["coins"], 0)
        self.assertEqual(g.crop_state("호두"), {"id": "호두", "level": 1, "stage": 0, "progress": 0.0})
        self.assertIsNone(g.price_for("crop", "호두"))   # 이미 있음
        g.farm["coins"] = 10**9
        self.assertFalse(g.buy("crop", "호두"))

    def test_buy_crop_level(self):
        g = make(coins=59)
        self.assertEqual(g.price_for("level", "데이지"), 60)
        self.assertFalse(g.buy("level", "데이지"))
        g.farm["coins"] = 60
        self.assertTrue(g.buy("level", "데이지"))
        self.assertEqual(g.crop_state("데이지")["level"], 2)
        self.assertEqual(g.farm["coins"], 0)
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
        self.assertEqual(g.boost_price("b2"), 230)
        self.assertEqual(g.boost_price("b5"), 93)

    def test_crop_boost_timing(self):
        clk = Clock(1000.0)
        g = make(clock=clk, coins=1000)
        self.assertTrue(g.buy("boost", "b5"))            # 3분 5배
        self.assertEqual(g.farm["coins"], 1000 - 93)
        self.assertEqual(g.boost_info("crop"), (5, 1180.0))
        self.assertIsNone(g.price_for("boost", "b2"))    # 사용 중에는 못 삼
        g.press(10, clk.t)
        self.assertEqual(g.crop_state("데이지")["progress"], 50)
        self.assertEqual(g.total, 10)                    # 타자 수는 그대로
        clk.t = 1179.9
        self.assertTrue(g.boost_active())
        self.assertEqual(g.pop_expired(), set())
        clk.t = 1180.0
        self.assertFalse(g.boost_active())
        self.assertEqual(g.pop_expired(), {"boost"})
        self.assertEqual(g.pop_expired(), set())
        self.assertEqual(g.boost_mult(), 1)

    def test_level_boost(self):
        clk = Clock(1000.0)
        g = make(clock=clk, gems=4)
        self.assertIsNone(g.buy_level_boost(3))          # 없는 배수
        self.assertEqual(g.buy_level_boost(2), "ok")
        self.assertEqual(g.gems, 3)
        self.assertEqual(g.boost_info("level"), (2, 1300.0))
        g.press(10, clk.t)
        self.assertEqual((g.total, g.exp), (10, 20))
        self.assertEqual(g.buy_level_boost(5), "blocked")   # 다른 배수가 켜져 있음
        self.assertEqual(g.gems, 3)
        self.assertEqual(g.buy_level_boost(2), "ok")        # 같은 배수는 시간 추가
        self.assertEqual(g.boost_info("level"), (2, 1600.0))
        g.gems = 0
        self.assertIsNone(g.buy_level_boost(2))
        clk.t = 1600.0
        self.assertEqual(g.lvl_mult(), 1)
        self.assertEqual(g.pop_expired(), {"lboost"})


class InputTest(unittest.TestCase):
    def test_cps(self):
        g = make()
        for i in range(10):
            g.press(1, i * 0.1)
        self.assertEqual(g.update_cps(1.0), 10)
        self.assertEqual(g.update_cps(2.5), 0)
        self.assertEqual(g.best, 10)
        self.assertEqual(g.last_press, 0.9)

    def test_click_gem_and_cap(self):
        g = make(rng=FakeRng(0.0))                       # 늘 당첨
        got = [g.click(10.0 + i * 0.01) for i in range(12)]
        self.assertEqual(got, [True] * 10 + [False] * 2)  # 1초에 10번까지만
        self.assertEqual(g.gems, 10)
        self.assertTrue(g.click(11.5))
        g2 = make(rng=FakeRng(0.5))
        self.assertFalse(g2.click(1.0))
        self.assertEqual(g2.gems, 0)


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
        self.assertEqual(g.do_pull(), {"kind": "coin", "amount": 230})
        self.assertEqual(g.farm["coins"], 230)

    def test_seeded_pulls_are_repeatable(self):
        def run(seed):
            g = make(rng=random.Random(seed), gems=100)
            res = [g.do_pull() for _ in range(20)]
            return res, g.farm
        a, fa = run(7)
        b, fb = run(7)
        self.assertEqual(a, b)
        self.assertEqual(fa, fb)
        self.assertEqual(fa["gems"], 0)
        animals = [r for r in a if r["kind"] == "animal"]
        self.assertEqual(sum(fa["animals"].values()), len(animals))
        self.assertEqual(fa["coins"], 230 * (20 - len(animals)))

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
