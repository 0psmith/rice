"""오락실 목록과 보석 규칙(core/arcade, core/balance/arcade.py), 농장 'arcade' 항목 테스트. 화면 없이 가짜 시계로 돌립니다."""
import copy
import json
import unittest

from ssalmeok.core.arcade import GAME_BY_ID, GAMES, bonus_for, clean_config, gems_for, kst_day, week_end
from ssalmeok.core.balance.arcade import BONUS_KEYS, CLAIMED_KEEP, CONFIG_RANGES, DEFAULT_CONFIG, GAME_DEFAULTS
from ssalmeok.core.farm import clean_farm, clean_farm_report, new_farm, season_reset
from ssalmeok.core.game import Game
from ssalmeok.net import sync as S

DAY = 86400
T0 = 1733324400 + 3600        # 2024-12-05 10:00 (KST)


class Clock:
    def __init__(self, t=T0):
        self.t = t

    def __call__(self):
        return self.t


def make(clock=None):
    return Game(new_farm(), clock=clock or Clock())


CFG = clean_config({})


class PrizeAndWeekTest(unittest.TestCase):
    def test_bonus_for(self):
        self.assertEqual([bonus_for(r, CFG) for r in (1, 2, 3, 4, 0, -1)], [50, 30, 15, 0, 0, 0])
        cfg = clean_config({"weekly_bonus": 100, "weekly_bonus_2": 0, "weekly_bonus_3": 0})
        self.assertEqual([bonus_for(r, cfg) for r in (1, 2, 3)], [100, 0, 0])
        self.assertEqual(bonus_for(True, CFG), 0)            # 참/거짓은 등수가 아님
        self.assertEqual(bonus_for(2, {}), 30)               # 칸이 없으면 기본값

    def test_week_end(self):
        monday = 1765119600                                  # 2025-12-08 0:00 KST (월요일)
        self.assertEqual(week_end(monday - 60), monday)      # 일요일 23:59 -> 1분 뒤
        self.assertEqual(week_end(monday), monday + 7 * DAY)  # 월요일 0:00 은 새 주의 시작
        self.assertEqual(week_end(monday + 3 * DAY + 5), monday + 7 * DAY)


class ConfigTest(unittest.TestCase):
    def test_games_list(self):
        self.assertEqual([g["id"] for g in GAMES], ["word_rain", "whack"])
        g = GAME_BY_ID["word_rain"]
        self.assertEqual(g["name"], "단어 소나기")
        self.assertEqual(g["icon"], "arcade/word_rain/icon.png")
        self.assertTrue(g["desc"])

    def test_whack_desc_matches_rules(self):
        """두더지 설명의 숫자(병아리 벌칙 초, 안전모 두 번)가 규칙 상수와 같음"""
        from ssalmeok.core.arcade import whack as R
        desc = GAME_BY_ID["whack"]["desc"]
        self.assertIn(f"{R.CHICK_PENALTY:g}초가 줄어요", desc)
        self.assertIn("안전모 두더지는 두 번", desc)
        self.assertEqual(R.Target(0, "helmet", 1.0, hp=2).hp, 2)
        g = GAME_BY_ID["whack"]
        self.assertEqual(g["name"], "두더지 잡기")
        self.assertEqual(g["desc"], "구멍에서 튀어나오는 두더지를 클릭해서 잡아요. 안전모 두더지는 두 번 때려야 잡혀요. 병아리를 때리면 3초가 줄어요! 60초 동안 점점 빨라져요.")
        self.assertEqual(g["icon"], "arcade/whack/icon.png")

    def test_game_lists_agree(self):
        """게임 목록(GAMES)·보내는 횟수 칸(COUNT_KEYS)·관리 창 게임별 칸(GAME_ROWS)·게임별 설정 기본값(GAME_DEFAULTS)이 같은 게임들"""
        from ssalmeok.net.arcade import COUNT_KEYS
        from ssalmeok.view.admin import GAME_ROWS
        self.assertEqual({g["id"] for g in GAMES}, set(COUNT_KEYS))
        self.assertEqual(set(COUNT_KEYS), set(GAME_ROWS))
        self.assertEqual(set(GAME_ROWS), set(GAME_DEFAULTS))

    def test_defaults(self):
        self.assertEqual(DEFAULT_CONFIG, {"gem_score": 500, "daily_cap": 30, "weekly_bonus": 50, "weekly_bonus_2": 30,
                                          "weekly_bonus_3": 15, "min_seconds": 10})
        self.assertEqual(BONUS_KEYS, ("weekly_bonus", "weekly_bonus_2", "weekly_bonus_3"))
        self.assertEqual([CONFIG_RANGES[k] for k in BONUS_KEYS], [(0, 1000)] * 3)
        self.assertEqual(CLAIMED_KEEP, 50)          # 오락실·운영 우편·퀘스트가 같이 씀 (이슈 #160)
        cfg = clean_config({})
        for k, v in DEFAULT_CONFIG.items():
            self.assertEqual(cfg[k], v)
        self.assertEqual(cfg["games"], {"word_rain": {"max_lps": 10, "stage_words": 15}, "whack": {"max_cps": 8}})
        self.assertEqual(GAME_DEFAULTS["word_rain"], {"max_lps": 10, "stage_words": 15})

    def test_not_dict_is_default(self):
        for bad in (None, [], "x", 3):
            self.assertEqual(clean_config(bad), clean_config({}))

    def test_good_values_kept(self):
        raw = {"gem_score": 1000, "daily_cap": 0, "weekly_bonus": 1000, "weekly_bonus_2": 1000, "weekly_bonus_3": 0,
               "min_seconds": 600, "games": {"word_rain": {"max_lps": 30, "stage_words": 100}, "whack": {"max_cps": 30}}}
        self.assertEqual(clean_config(raw), raw)

    def test_out_of_range_is_default(self):
        raw = {"gem_score": 0, "daily_cap": 501, "weekly_bonus": -1, "min_seconds": 601,
               "games": {"word_rain": {"max_lps": 31, "stage_words": 4}}}
        self.assertEqual(clean_config(raw), clean_config({}))
        for k in DEFAULT_CONFIG:
            self.assertEqual(clean_config({k: 100001})[k], DEFAULT_CONFIG[k])

    def test_whack_config(self):
        self.assertEqual(clean_config(None)["games"]["whack"], {"max_cps": 8})
        for bad in (0, 31, -1, "9", 2.5, None, True):
            self.assertEqual(clean_config({"games": {"whack": {"max_cps": bad}}})["games"]["whack"], {"max_cps": 8})
        for good in (1, 30, 12):
            self.assertEqual(clean_config({"games": {"whack": {"max_cps": good}}})["games"]["whack"], {"max_cps": good})

    def test_edges(self):
        self.assertEqual(clean_config({"gem_score": 1})["gem_score"], 1)
        self.assertEqual(clean_config({"gem_score": 100000})["gem_score"], 100000)
        self.assertEqual(clean_config({"gem_score": 100001})["gem_score"], 500)
        self.assertEqual(clean_config({"games": {"word_rain": {"max_lps": 1, "stage_words": 5}}})["games"]["word_rain"],
                         {"max_lps": 1, "stage_words": 5})

    def test_wrong_types_are_default(self):
        raw = {"gem_score": "700", "daily_cap": True, "weekly_bonus": None, "min_seconds": 3.5,
               "games": {"word_rain": {"max_lps": "9", "stage_words": [20]}}}
        self.assertEqual(clean_config(raw), clean_config({}))

    def test_whole_float_is_ok(self):
        self.assertEqual(clean_config({"gem_score": 700.0})["gem_score"], 700)

    def test_missing_and_bad_game_entries(self):
        self.assertEqual(clean_config({"games": {}})["games"], clean_config({})["games"])
        self.assertEqual(clean_config({"games": []})["games"], clean_config({})["games"])
        self.assertEqual(clean_config({"games": {"word_rain": 5}})["games"], clean_config({})["games"])
        part = clean_config({"games": {"word_rain": {"max_lps": 20}}})["games"]["word_rain"]
        self.assertEqual(part, {"max_lps": 20, "stage_words": 15})

    def test_unknown_game_dropped(self):
        cfg = clean_config({"games": {"ghost": {"max_lps": 5}}})
        self.assertEqual(list(cfg["games"]), ["word_rain", "whack"])

    def test_json_round_trip(self):
        cfg = clean_config({"gem_score": 800})
        self.assertEqual(clean_config(json.loads(json.dumps(cfg))), cfg)

    def test_input_not_changed(self):
        raw = {"games": {"word_rain": {"max_lps": 20}}}
        before = copy.deepcopy(raw)
        clean_config(raw)
        self.assertEqual(raw, before)


class GemsForTest(unittest.TestCase):
    def test_gems_for(self):
        self.assertEqual(gems_for(999, 60, CFG), 1)             # 999 // 500
        self.assertEqual(gems_for(1000, 60, CFG), 2)
        self.assertEqual(gems_for(5000, 9.9, CFG), 0)

    def test_min_seconds_edge_and_zero(self):
        self.assertEqual(gems_for(5000, 10, CFG), 10)
        self.assertEqual(gems_for(499, 60, CFG), 0)
        self.assertEqual(gems_for(-50, 60, CFG), 0)

    def test_uses_cfg(self):
        cfg = clean_config({"gem_score": 100, "min_seconds": 0})
        self.assertEqual(gems_for(350, 0, cfg), 3)


class KstDayTest(unittest.TestCase):
    def test_kst_day(self):
        self.assertEqual(kst_day(1733324399), "2024-12-04")     # UTC 2024-12-04 14:59:59
        self.assertEqual(kst_day(1733324400), "2024-12-05")     # KST 자정


class RewardTest(unittest.TestCase):
    def test_reward_cap(self):
        g = make()
        self.assertEqual(g.arcade_left("word_rain", CFG), 30)
        self.assertEqual(g.arcade_reward(25, "word_rain", CFG), 25)
        self.assertEqual(g.arcade_left("word_rain", CFG), 5)
        self.assertEqual(g.arcade_reward(10, "word_rain", CFG), 5)
        self.assertEqual(g.farm["arcade"]["gems"], 30)
        self.assertEqual(g.farm["arcade"]["day"], kst_day(T0))
        self.assertEqual(g.gems, 30)
        self.assertEqual(g.arcade_left("word_rain", CFG), 0)
        self.assertEqual(g.arcade_reward(3, "word_rain", CFG), 0)
        self.assertEqual(g.gems, 30)

    def test_next_day_resets(self):
        clock = Clock()
        g = make(clock)
        g.arcade_reward(30, "word_rain", CFG)
        clock.t += DAY
        self.assertEqual(g.arcade_left("word_rain", CFG), 30)
        self.assertEqual(g.arcade_reward(4, "word_rain", CFG), 4)
        self.assertEqual(g.farm["arcade"], {"day": kst_day(clock.t), "gems": 4, "claimed": [], "by_game": {"word_rain": 4}})
        self.assertEqual(g.gems, 34)

    def test_day_changes_at_kst_midnight(self):
        clock = Clock(1733324399)
        g = make(clock)
        g.arcade_reward(30, "word_rain", CFG)
        self.assertEqual(g.arcade_left("word_rain", CFG), 0)
        clock.t = 1733324400
        self.assertEqual(g.arcade_left("word_rain", CFG), 30)

    def test_zero_and_negative(self):
        g = make()
        self.assertEqual(g.arcade_reward(0, "word_rain", CFG), 0)
        self.assertEqual(g.arcade_reward(-5, "word_rain", CFG), 0)
        self.assertEqual(g.gems, 0)

    def test_cap_zero_gives_nothing(self):
        g = make()
        cfg = clean_config({"daily_cap": 0})
        self.assertEqual(g.arcade_left("word_rain", cfg), 0)
        self.assertEqual(g.arcade_reward(5, "word_rain", cfg), 0)

    def test_cap_lowered_after_earning(self):
        g = make()
        g.arcade_reward(20, "word_rain", CFG)
        self.assertEqual(g.arcade_left("word_rain", clean_config({"daily_cap": 10})), 0)

    def test_left_does_not_write(self):
        g = make()
        before = copy.deepcopy(g.farm)
        g.arcade_left("word_rain", CFG)
        self.assertEqual(g.farm, before)

    def test_does_not_touch_claimed(self):
        g = make()
        g.arcade_bonus(7, 50)
        g.arcade_reward(5, "word_rain", CFG)
        self.assertEqual(g.farm["arcade"]["claimed"], [7])

    def test_does_not_save_or_emit(self):
        """Game 은 상태만 바꿉니다 (저장·알림은 Controller 몫)."""
        g = make()
        self.assertIsInstance(g.arcade_reward(1, "word_rain", CFG), int)
        self.assertEqual(g.farm["arcade"]["gems"], 1)


class PerGameCapTest(unittest.TestCase):
    """하루 상한은 게임마다 따로 셉니다 (농장 arcade.by_game)."""

    def test_caps_are_per_game(self):
        g = make()
        cfg = clean_config({"daily_cap": 30})
        self.assertEqual(g.arcade_reward(30, "whack", cfg), 30)
        self.assertEqual(g.arcade_left("whack", cfg), 0)
        self.assertEqual(g.arcade_left("word_rain", cfg), 30)
        self.assertEqual(g.arcade_reward(10, "word_rain", cfg), 10)
        a = g.farm["arcade"]
        self.assertEqual((a["gems"], a["by_game"]), (40, {"whack": 30, "word_rain": 10}))
        self.assertEqual(g.gems, 40)

    def test_next_day_clears_by_game(self):
        clock = Clock()
        g = make(clock)
        cfg = clean_config({"daily_cap": 30})
        g.arcade_reward(30, "whack", cfg)
        clock.t += DAY
        self.assertEqual(g.arcade_left("whack", cfg), 30)
        self.assertEqual(g.arcade_reward(5, "whack", cfg), 5)
        a = g.farm["arcade"]
        self.assertEqual((a["day"], a["gems"], a["by_game"]), (kst_day(clock.t), 5, {"whack": 5}))

    def test_legacy_arcade_counts_as_word_rain(self):
        """by_game 이 없는 2.9.0 전 기록은 그때 유일한 게임이던 word_rain 이 gems 전부를 번 것으로 읽음 (이슈 #68)."""
        farm, problems = clean_farm_report({"arcade": {"day": "2024-12-05", "gems": 12, "claimed": []}})
        self.assertEqual(farm["arcade"]["by_game"], {"word_rain": 12})
        self.assertEqual(farm["arcade"]["gems"], 12)
        self.assertNotIn("arcade", problems)
        g = Game(farm, clock=Clock())                      # 같은 날: 소나기만 18 남고 두더지는 상한 그대로
        cfg = clean_config({"daily_cap": 30})
        self.assertEqual(g.arcade_left("word_rain", cfg), 18)
        self.assertEqual(g.arcade_left("whack", cfg), 30)

    def test_by_game_bad_parts(self):
        f = new_farm()
        f["arcade"] = {"day": "", "gems": 4, "claimed": [],
                       "by_game": {"whack": -1, "Bad Id": 3, "word_rain": 2.5, "x": 5}}
        farm, problems = clean_farm_report(f)
        self.assertEqual(farm["arcade"]["by_game"], {"x": 4})      # x 는 gems 로 줄이고 나머지는 뺌
        self.assertEqual(problems.count("arcade"), 1)
        f["arcade"] = {"day": "", "gems": 0, "claimed": [], "by_game": [1]}
        farm, problems = clean_farm_report(f)
        self.assertEqual(farm["arcade"]["by_game"], {"word_rain": 0})
        self.assertEqual(problems.count("arcade"), 1)

    def test_by_game_not_dict_counts_as_word_rain(self):
        """by_game 이 dict 가 아니게 망가져도 없는 것처럼 word_rain 이 gems 만큼 번 것으로 채움. 문제로는 적음."""
        f = new_farm()
        f["arcade"] = {"day": "2024-12-05", "gems": 12, "claimed": [], "by_game": "oops"}
        farm, problems = clean_farm_report(f)
        self.assertEqual(farm["arcade"]["by_game"], {"word_rain": 12})
        self.assertEqual(problems.count("arcade"), 1)
        g = Game(farm, clock=Clock())
        cfg = clean_config({"daily_cap": 30})
        self.assertEqual(g.arcade_left("word_rain", cfg), 18)
        self.assertEqual(g.arcade_left("whack", cfg), 30)

    def test_by_game_clamped_quietly(self):
        f = new_farm()
        f["arcade"] = {"day": "", "gems": 4, "claimed": [], "by_game": {"whack": 9}}
        farm, problems = clean_farm_report(f)
        self.assertEqual(farm["arcade"]["by_game"], {"whack": 4})
        self.assertNotIn("arcade", problems)

    def test_by_game_round_trip(self):
        f = new_farm()
        f["arcade"] = {"day": "2024-12-05", "gems": 12, "claimed": [3], "by_game": {"whack": 7, "word_rain": 5}}
        self.assertEqual(clean_farm(json.loads(json.dumps(f)), strict=True), f)

    def test_by_game_not_in_hash(self):
        farm = new_farm()
        h = S.record_hash(10, farm)
        farm["arcade"]["by_game"] = {"whack": 0}
        self.assertEqual(S.record_hash(10, farm), h)
        old = new_farm()
        old["arcade"] = {"day": "2024-12-05", "gems": 3, "claimed": []}
        now = new_farm()
        now["arcade"] = {"day": "2024-12-05", "gems": 3, "claimed": [], "by_game": {"word_rain": 3}}
        self.assertEqual(S.record_hash(10, old), S.record_hash(10, now))


class ClockBackTest(unittest.TestCase):
    def test_clock_back_does_not_reset_cap(self):
        clock = Clock()
        g = make(clock)
        g.arcade_reward(30, "word_rain", CFG)
        today = g.farm["arcade"]["day"]
        clock.t -= DAY                                   # 시계를 하루 되돌림
        self.assertEqual(g.arcade_left("word_rain", CFG), 0)
        self.assertEqual(g.arcade_reward(5, "word_rain", CFG), 0)
        self.assertEqual(g.farm["arcade"], {"day": today, "gems": 30, "claimed": [], "by_game": {"word_rain": 30}})
        clock.t += DAY                                   # 다시 오늘
        self.assertEqual(g.arcade_left("word_rain", CFG), 0)
        clock.t += DAY                                   # 진짜 다음 날
        self.assertEqual(g.arcade_left("word_rain", CFG), 30)

    def test_clock_back_adds_to_future_record(self):
        clock = Clock()
        g = make(clock)
        g.arcade_reward(10, "word_rain", CFG)
        today = g.farm["arcade"]["day"]
        clock.t -= 3 * DAY
        self.assertEqual(g.arcade_left("word_rain", CFG), 20)
        self.assertEqual(g.arcade_reward(5, "word_rain", CFG), 5)
        self.assertEqual(g.farm["arcade"]["day"], today)     # 날짜를 뒤로 옮기지 않음
        self.assertEqual(g.farm["arcade"]["gems"], 15)


class MissingArcadeTest(unittest.TestCase):
    def test_hand_built_farm_without_arcade(self):
        farm = new_farm()
        del farm["arcade"]
        g = Game(farm, clock=Clock())
        self.assertEqual(g.farm["arcade"], {"day": "", "gems": 0, "claimed": [], "by_game": {}})
        self.assertEqual(g.arcade_left("word_rain", CFG), 30)
        self.assertEqual(g.arcade_reward(2, "word_rain", CFG), 2)
        self.assertTrue(g.arcade_bonus(1, 5))

    def test_replace_fills_missing(self):
        g = make()
        farm = new_farm()
        del farm["arcade"]
        g.replace(0, farm)
        self.assertEqual(g.arcade_left("word_rain", CFG), 30)

    def test_not_dict_arcade(self):
        farm = new_farm()
        farm["arcade"] = "x"
        self.assertEqual(Game(farm, clock=Clock()).arcade_left("word_rain", CFG), 30)


class BonusTest(unittest.TestCase):
    def test_bonus_once(self):
        g = make()
        self.assertTrue(g.arcade_bonus(11, 50))
        self.assertFalse(g.arcade_bonus(11, 50))
        self.assertEqual(g.gems, 50)
        self.assertEqual(g.farm["arcade"]["claimed"], [11])

    def test_claimed_keeps_last_claimed_keep(self):
        g = make()
        for i in range(CLAIMED_KEEP + 5):
            self.assertTrue(g.arcade_bonus(i, 1))
        self.assertEqual(len(g.farm["arcade"]["claimed"]), CLAIMED_KEEP)
        self.assertEqual(g.farm["arcade"]["claimed"], list(range(5, CLAIMED_KEEP + 5)))
        self.assertEqual(g.gems, CLAIMED_KEEP + 5)
        self.assertFalse(g.arcade_bonus(CLAIMED_KEEP + 4, 1))       # 최근 것은 여전히 막힘

    def test_bonus_ignores_daily_cap(self):
        g = make()
        g.arcade_reward(30, "word_rain", CFG)
        self.assertTrue(g.arcade_bonus(1, 50))
        self.assertEqual(g.gems, 80)
        self.assertEqual(g.farm["arcade"]["gems"], 30)      # 하루 상한 셈에는 넣지 않음
        self.assertEqual(g.arcade_left("word_rain", CFG), 0)

    def test_bad_args(self):
        g = make()
        self.assertFalse(g.arcade_bonus(True, 50))
        self.assertFalse(g.arcade_bonus("3", 50))
        self.assertFalse(g.arcade_bonus(3, -5))
        self.assertEqual(g.gems, 0)
        self.assertEqual(g.farm["arcade"]["claimed"], [])


class FarmArcadeTest(unittest.TestCase):
    def test_new_farm(self):
        self.assertEqual(new_farm()["arcade"], {"day": "", "gems": 0, "claimed": [], "by_game": {}})
        self.assertIsNot(new_farm()["arcade"]["by_game"], new_farm()["arcade"]["by_game"])
        self.assertIsNot(new_farm()["arcade"], new_farm()["arcade"])
        self.assertIsNot(new_farm()["arcade"]["claimed"], new_farm()["arcade"]["claimed"])

    def test_farm_arcade_clean(self):
        old = new_farm()
        del old["arcade"]
        farm, problems = clean_farm_report(old)
        self.assertEqual(farm["arcade"], {"day": "", "gems": 0, "claimed": [], "by_game": {}})
        self.assertEqual(problems, [])
        bad = new_farm()
        bad["arcade"] = {"gems": -3, "day": 5, "claimed": ["x", 2]}
        farm, problems = clean_farm_report(bad)
        self.assertEqual(farm["arcade"], {"day": "", "gems": 0, "claimed": [2], "by_game": {"word_rain": 0}})
        self.assertIn("arcade", problems)
        with self.assertRaises(ValueError) as cm:
            clean_farm(bad, strict=True)
        self.assertIn("arcade", str(cm.exception))

    def test_good_value_round_trip(self):
        f = new_farm()
        f["arcade"] = {"day": "2024-12-05", "gems": 12, "claimed": [3, 9], "by_game": {"word_rain": 12}}
        self.assertEqual(clean_farm(json.loads(json.dumps(f)), strict=True), f)

    def test_not_dict(self):
        f = new_farm()
        f["arcade"] = "x"
        farm, problems = clean_farm_report(f)
        self.assertEqual(farm["arcade"], new_farm()["arcade"])
        self.assertIn("arcade", problems)

    def test_bad_parts(self):
        for arcade in ({"day": "2024-13-45x", "gems": 0, "claimed": []},
                       {"day": "", "gems": 1.5, "claimed": []},
                       {"day": "", "gems": True, "claimed": []},
                       {"day": "", "gems": 0, "claimed": "x"},
                       {"day": "", "gems": 0, "claimed": [True, 2.5, None]}):
            f = new_farm()
            f["arcade"] = arcade
            farm, problems = clean_farm_report(f)
            self.assertIn("arcade", problems, arcade)
            self.assertEqual(farm["arcade"]["claimed"], [])
            self.assertEqual(farm["arcade"]["gems"], 0)
            self.assertEqual(farm["arcade"]["day"], "")

    def test_claimed_trimmed_and_unique(self):
        f = new_farm()
        f["arcade"] = {"day": "", "gems": 0, "claimed": list(range(CLAIMED_KEEP + 10)) + [CLAIMED_KEEP + 9]}
        farm, problems = clean_farm_report(f)
        self.assertEqual(farm["arcade"]["claimed"], list(range(10, CLAIMED_KEEP + 10)))
        self.assertEqual(problems, [])

    def test_unknown_key_dropped_quietly(self):
        f = new_farm()
        f["arcade"]["extra"] = 1
        farm, problems = clean_farm_report(f)
        self.assertNotIn("extra", farm["arcade"])
        self.assertEqual(problems, [])

    def test_season_keeps_arcade(self):
        f = new_farm()
        f["arcade"] = {"day": "2024-12-05", "gems": 12, "claimed": [3, 9]}
        out = season_reset(f, 2)
        self.assertEqual(out["arcade"], f["arcade"])
        self.assertIsNot(out["arcade"], f["arcade"])
        self.assertEqual(out["season"], 2)

    def test_replace_keeps_working(self):
        g = make()
        g.arcade_reward(3, "word_rain", CFG)
        g.reset()
        self.assertEqual(g.farm["arcade"], new_farm()["arcade"])


class HashTest(unittest.TestCase):
    def test_default_arcade_not_in_hash(self):
        """arcade 를 모르는 예전 앱의 기록과 해시가 같아야 업데이트만 했는데 바뀐 것으로 보지 않습니다."""
        old = new_farm()
        del old["arcade"]
        self.assertEqual(S.record_hash(5, new_farm()), S.record_hash(5, old))
        used = new_farm()
        used["arcade"]["gems"] = 1
        self.assertNotEqual(S.record_hash(5, used), S.record_hash(5, old))


if __name__ == "__main__":
    unittest.main()
