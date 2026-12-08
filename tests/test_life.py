"""평생 누적 기록 (농장 'life', 이슈 #152) 테스트: 농장 정리, 예전 기록 읽기, 시즌 초기화, fit_life(동물은 가진 수부터),
Game 의 세기(수확·자동 수확·같이 치는 기기·판매·뽑기·교환·우편·오락실·클릭·디버그), 쓴 것은 빼지 않음, 동기화 해시.
진짜 저장 폴더는 건드리지 않습니다.
실행:  uv run python -m unittest discover tests"""
import copy
import json
import unittest

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from test_farm import rich_farm
from test_game import Clock, FakeRng

from ssalmeok.core.animals import gacha_pool  # noqa: E402
from ssalmeok.core.balance.gacha import DUP_GEMS, GACHA_GEMS  # noqa: E402
from ssalmeok.core.farm import (COUNT_MAX, clean_farm, clean_farm_report, fit_life, new_farm,  # noqa: E402
                                new_life, season_reset)
from ssalmeok.core.game import Game  # noqa: E402
from ssalmeok.core.prestige import prestige_reward  # noqa: E402
from ssalmeok.net import sync as S  # noqa: E402
from ssalmeok.ui.controller import Controller  # noqa: E402


def grown(name, level=1):
    return {"id": name, "level": level, "stage": 3, "progress": 0.0}


def make(rng=None, **farm):
    f = new_farm()
    f.update(farm)
    return Game(f, clock=Clock(), rng=rng or FakeRng(0.99))


def life(g):
    return g.farm["life"]


class FarmLifeTest(unittest.TestCase):
    def test_new_farm_has_empty_life(self):
        self.assertEqual(new_farm()["life"], {"harvest": {}, "animals": {}, "coins": 0, "gems": 0})
        self.assertIsNot(new_farm()["life"], new_farm()["life"])
        self.assertIsNot(new_farm()["life"]["harvest"], new_farm()["life"]["harvest"])

    def test_old_file_without_life(self):
        f = rich_farm()
        del f["life"]
        farm, problems = clean_farm_report(f)
        self.assertEqual(farm["life"], new_life())
        self.assertEqual(problems, [])

    def test_good_values_kept_with_unknown_names(self):
        f = rich_farm()
        f["life"] = {"harvest": {"쌀": 12, "구아바": 3}, "animals": {"cat": 5, "ghost_pet": 2}, "coins": COUNT_MAX, "gems": 7}
        farm, problems = clean_farm_report(json.loads(json.dumps(f)))
        self.assertEqual(farm["life"], f["life"])            # 표에 없는 작물(구아바)·동물(ghost_pet)도 남김
        self.assertEqual(problems, [])

    def test_bad_values_cleaned_one_by_one(self):
        f = rich_farm()
        f["life"] = {"harvest": {"쌀": -1, "데이지": 4, "": 2, "호두": 0, "가" * 41: 1},
                     "animals": {"cat": 1.5, "dog": 3, "fox": True}, "coins": "10", "gems": COUNT_MAX + 1, "junk": 1}
        farm, problems = clean_farm_report(f)
        self.assertEqual(farm["life"], {"harvest": {"데이지": 4}, "animals": {"dog": 3}, "coins": 0, "gems": 0})
        self.assertEqual(problems, ["life.harvest.쌀", "life.harvest.", "life.harvest." + "가" * 41,
                                    "life.animals.cat", "life.animals.fox", "life.coins", "life.gems"])

    def test_broken_shapes(self):
        for raw, want in (("x", ["life"]), ([1], ["life"]), ({"harvest": [], "animals": None}, ["life.harvest", "life.animals"])):
            f = rich_farm()
            f["life"] = raw
            farm, problems = clean_farm_report(f)
            self.assertEqual(farm["life"], new_life())
            self.assertEqual(problems, want)
        f = rich_farm()
        f["life"] = None                                     # null 은 없는 것과 같음
        self.assertEqual(clean_farm_report(f), (clean_farm(f), []))

    def test_strict_names_the_field(self):
        f = rich_farm()
        f["life"] = {"coins": -5}
        with self.assertRaisesRegex(ValueError, "life.coins"):
            clean_farm(f, strict=True)

    def test_season_reset_keeps_life(self):
        f = rich_farm()
        f["life"] = {"harvest": {"쌀": 9}, "animals": {"cat": 4}, "coins": 100, "gems": 8}
        out = season_reset(f, 2)
        reward = prestige_reward(f["exp"])[1]                            # 프레스티지 보상은 얻은 코인으로 셈 (이슈 #191)
        self.assertEqual(out["life"], dict(f["life"], coins=100 + reward))
        self.assertIsNot(out["life"], f["life"])
        self.assertEqual(out["coins"], reward)
        self.assertEqual(season_reset(f, 2, reward=False)["life"], f["life"])

    def test_fit_life(self):
        f = {"animals": {"cat": 3, "dog": 1}}
        self.assertEqual(fit_life(f), {"harvest": {}, "animals": {"cat": 3, "dog": 1}, "coins": 0, "gems": 0})
        f = {"animals": {"cat": 3, "dog": 1}, "life": {"harvest": {"쌀": 2}, "animals": {"cat": 7, "dog": 0}, "coins": 5, "gems": -1}}
        self.assertEqual(fit_life(f), {"harvest": {"쌀": 2}, "animals": {"cat": 7, "dog": 1}, "coins": 5, "gems": 0})
        f = {"animals": {}, "life": {"harvest": "x"}}
        self.assertEqual(fit_life(f), new_life())


class GameLifeTest(unittest.TestCase):
    def test_old_record_starts_animals_at_owned(self):
        g = make(animals={"cat": 3})
        del g.farm["life"]
        g.replace(10, clean_farm(g.farm))
        self.assertEqual(life(g), {"harvest": {}, "animals": {"cat": 3}, "coins": 0, "gems": 0})
        f = new_farm()
        del f["life"]
        f["animals"] = {"dog": 2}
        self.assertEqual(Game(f, clock=Clock()).farm["life"]["animals"], {"dog": 2})

    def test_hand_harvest_counts_only_stored(self):
        g = make(crops=[grown("데이지"), grown("쌀")])
        g.farm["basket"]["cap"] = 100
        g.farm["basket"]["crops"] = {"호두": {"n": {"1": 99}, "coins": 990}}
        self.assertIsInstance(g.harvest("데이지"), int)
        self.assertEqual(g.harvest("쌀"), "full")             # 꽉 참: 세지 않음
        self.assertEqual(g.harvest("없는작물"), None)
        self.assertEqual(life(g)["harvest"], {"데이지": 1})

    def test_auto_and_remote_harvest(self):
        g = make(auto=True, crops=[{"id": "데이지", "level": 1, "stage": 0, "progress": 0.0}])
        n = g.count_presses(5000)
        self.assertGreater(n, 0)
        self.assertEqual(life(g)["harvest"], {"데이지": n})
        res = g.remote_input(5000)
        self.assertGreater(res["harvested"], 0)
        self.assertEqual(life(g)["harvest"], {"데이지": n + res["harvested"]})
        self.assertEqual(life(g)["harvest"]["데이지"], g.basket_used())

    def test_sell_counts_coins_and_spending_does_not(self):
        g = make(coins=10 ** 6, crops=[grown("데이지")])
        value = g.harvest("데이지")
        self.assertEqual(g.sell("데이지"), value)
        self.assertEqual(life(g)["coins"], value)
        self.assertTrue(g.buy("auto"))                       # 쓴 코인은 빼지 않음
        self.assertEqual(life(g)["coins"], value)

    def test_gacha(self):
        pool = gacha_pool()
        g = make(gems=1000, rng=FakeRng(0.0))                 # 동물 (첫 동물)
        g.do_pulls(3)
        aid = pool[0]["id"]
        self.assertEqual(g.farm["animals"][aid], 3)
        self.assertEqual(life(g)["animals"], {aid: 3})
        self.assertEqual(life(g)["gems"], 0)                  # 뽑기에 쓴 보석은 빼지 않고, 얻은 것이 아님
        g.rng = FakeRng(0.99)                                 # 보석
        g.do_pull()
        self.assertEqual(life(g)["gems"], GACHA_GEMS)
        g.rng = FakeRng(0.5)                                  # 코인
        coins = g.do_pull()["amount"]
        self.assertEqual(life(g)["coins"], coins)
        self.assertEqual(g.exchange_dups(), 2)               # 중복 2마리 -> 보석, 얻은 수는 그대로
        self.assertEqual(life(g)["gems"], GACHA_GEMS + 2 * DUP_GEMS)
        self.assertEqual(life(g)["animals"], {aid: 3})
        self.assertEqual(g.farm["animals"][aid], 1)
        g.rng = FakeRng(0.0)
        g.do_pull()                                           # 교환한 뒤 다시 얻으면 4
        self.assertEqual(life(g)["animals"], {aid: 4})

    def test_mail_and_arcade(self):
        g = make()
        g.mail_bonus(1, 30, 500, [{"kind": "animal", "id": "ghost_pet", "n": 2}, {"kind": "skin", "id": "blue", "n": 1}])
        self.assertEqual(life(g), {"harvest": {}, "animals": {"ghost_pet": 2}, "coins": 500, "gems": 30})
        self.assertIsNone(g.mail_bonus(1, 30, 500))          # 같은 번호는 다시 더하지 않음
        self.assertEqual(life(g)["gems"], 30)
        g.arcade_bonus(2, 5)                                  # 오락실 주간 보상 (판 보석은 없음, 이슈 #162)
        self.assertEqual(life(g)["gems"], 35)

    def test_clicks_and_remote_gems(self):
        g = make(rng=FakeRng(0.0))                            # 클릭마다 보석
        self.assertTrue(g.click(now=1.0))
        res = g.remote_input(0, 3, gems=4)
        self.assertEqual(res["gems"], 7)
        self.assertEqual(life(g)["gems"], 8)
        g.pay_gems(5)                                         # 쓴 것은 빼지 않음
        self.assertEqual(life(g)["gems"], 8)

    def test_season_and_reset(self):
        g = make(crops=[grown("데이지")])
        g.harvest("데이지")
        before = copy.deepcopy(life(g))
        g.replace(0, season_reset(g.farm, 2))
        self.assertEqual(life(g), before)
        g.reset()
        self.assertEqual(life(g), new_life())


class ControllerLifeTest(unittest.TestCase):
    def test_debug_counts_only_additions(self):
        g = make(coins=100, gems=10)
        ctl = Controller(g, {})
        ctl.debug_add(coins=50, gems=5)
        self.assertEqual((life(g)["coins"], life(g)["gems"]), (50, 5))
        ctl.debug_add(coins=-30, gems=-3)                     # 빼기는 얻은 것이 아님
        self.assertEqual((g.farm["coins"], g.gems, life(g)["coins"], life(g)["gems"]), (120, 12, 50, 5))
        given = ctl.debug_grant_animals()
        self.assertGreater(given, 0)
        self.assertEqual(sum(life(g)["animals"].values()), given)


class SyncHashTest(unittest.TestCase):
    def test_default_life_hash_like_old_record(self):
        old = rich_farm()
        del old["life"]
        new = copy.deepcopy(old)
        new["life"] = {"harvest": {}, "animals": dict(old["animals"]), "coins": 0, "gems": 0}
        self.assertEqual(S.record_hash(500, new), S.record_hash(500, old))
        self.assertEqual(S.record_hash(500, rich_farm()), S.record_hash(500, old))     # 빈 life 도 fit 뒤에는 기본 상태
        for change in ({"harvest": {"쌀": 1}}, {"coins": 1}, {"gems": 1}, {"animals": {"cat": 9, "dog": 1, "fox": 2}}):
            moved = copy.deepcopy(new)
            moved["life"].update(change)
            self.assertNotEqual(S.record_hash(500, moved), S.record_hash(500, old), change)

    def test_normalize_fits_life(self):
        f = rich_farm()
        del f["life"]
        _, farm = S.normalize(10, f)
        self.assertEqual(farm["life"]["animals"], f["animals"])


if __name__ == "__main__":
    unittest.main()
