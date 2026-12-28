"""오락실 목록과 보석 규칙(core/arcade, core/balance/arcade.py), 농장 'arcade' 항목 테스트. 화면 없이 가짜 시계로 돌립니다."""
import copy
import json
import os
import struct
import unittest

from ssalmeok.core.arcade import GAME_BY_ID, GAMES, RETIRED_GAMES, bonus_for, clean_config, game_name, kst_day, week_end
from ssalmeok.core.balance.arcade import BONUS_KEYS, CLAIMED_KEEP, CONFIG_RANGES, DEFAULT_CONFIG, GAME_DEFAULTS, GAME_RANGES, RETIRED_DEFAULTS
from ssalmeok.core.farm import clean_farm, clean_farm_report, new_farm, season_reset
from ssalmeok.core.game import Game
from ssalmeok.net import sync as S
from ssalmeok.paths import resource_path

DAY = 86400
T0 = 1733324400 + 3600        # 2024-12-05 10:00 (KST)


class Clock:
    def __init__(self, t=T0):
        self.t = t

    def __call__(self):
        return self.t


def png_size(path):
    """PNG 그림의 (가로, 세로): 8바이트 서명 뒤 IHDR 칸을 읽음 (Qt 없이)"""
    with open(path, "rb") as f:
        head = f.read(24)
    assert head[:8] == b"\x89PNG\r\n\x1a\n", path
    return struct.unpack(">II", head[16:24])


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
        self.assertEqual([g["id"] for g in GAMES], ["crate", "whack", "night_farm", "day_field", "garden"])

    def test_crate(self):
        """딱 열 상자: 목록·횟수 칸·설정이 규칙 쪽과 같고, 설명의 숫자가 숫자표와 같음"""
        from ssalmeok.core.arcade import crate
        from ssalmeok.core.balance import crate as B
        from ssalmeok.net.arcade import COUNT_KEYS
        g = GAME_BY_ID["crate"]
        self.assertEqual((g["name"], g["slot"], g["input"], g["icon"]), ("딱 열 상자", 2, "mouse", "arcade/crate/icon.png"))
        self.assertIn(f"딱 {B.GOAL}이", g["desc"])
        self.assertIn(f"{B.SECONDS / 60:g}분", g["desc"])
        self.assertEqual(COUNT_KEYS["crate"], crate.COUNT_KEYS)
        self.assertEqual(GAME_DEFAULTS["crate"], {"max_bps": 2})
        self.assertEqual(GAME_RANGES["max_bps"], (1, 5))

    def test_retired_word_rain(self):
        """뺀 단어 소나기: 목록·설정에는 없지만 지난 우편이 이름을 찾고, 파일도 남아 있음 (이슈 #319)"""
        self.assertNotIn("word_rain", GAME_BY_ID)
        self.assertNotIn("word_rain", GAME_DEFAULTS)
        self.assertEqual([g["id"] for g in RETIRED_GAMES], ["word_rain"])
        self.assertEqual(set(RETIRED_DEFAULTS), {"word_rain"})
        self.assertEqual(game_name("word_rain"), "단어 소나기")
        self.assertEqual(game_name("crate"), "딱 열 상자")
        self.assertIsNone(game_name("nope"))
        for f in ("icon.png", "cabinet.png", "words_ko.txt"):
            self.assertTrue(os.path.exists(resource_path(f"arcade/word_rain/{f}")), f)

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

    def test_slots_and_input(self):
        """게임마다 오락실 맵의 자리(slot, 0~4, 겹치지 않음)와 조작(input)"""
        from ssalmeok.view.arcade_map import INPUT_TEXT, SLOTS
        slots = [g["slot"] for g in GAMES]
        self.assertEqual(len(slots), len(set(slots)))
        self.assertTrue(all(isinstance(s, int) and 0 <= s < len(SLOTS) for s in slots))
        self.assertEqual(GAME_BY_ID["whack"]["slot"], 3)
        self.assertEqual(GAME_BY_ID["whack"]["input"], "mouse")
        self.assertEqual(GAME_BY_ID["night_farm"]["slot"], 1)                 # 뒷줄에 낮의 들판과 나란히 (이슈 #322)
        self.assertEqual(GAME_BY_ID["night_farm"]["input"], "both")
        self.assertEqual(GAME_BY_ID["day_field"]["slot"], 0)
        self.assertEqual(GAME_BY_ID["day_field"]["input"], "keyboard")
        self.assertEqual(INPUT_TEXT["both"], "키보드 + 마우스")
        self.assertTrue({g["input"] for g in GAMES} <= set(INPUT_TEXT))

    def test_night_farm_desc_matches_rules(self):
        """설명의 웨이브 수가 숫자표와 같음"""
        from ssalmeok.core.balance.night_farm import LAST_WAVE
        self.assertIn(f"{LAST_WAVE}웨이브", GAME_BY_ID["night_farm"]["desc"])

    def test_day_field_desc_matches_rules(self):
        """설명에 끝없이 버티는 판이고 키보드만 쓴다는 것이 드러남"""
        g = GAME_BY_ID["day_field"]
        self.assertEqual(g["name"], "낮의 들판 지키기")
        self.assertEqual(g["icon"], "arcade/day_field/icon.png")
        self.assertIn("끝없이", g["desc"])
        self.assertNotIn("10분", g["desc"])
        self.assertEqual(g["desc"].count("."), 1)                   # 한 문장
        self.assertIn("키보드", g["desc"])

    def test_day_field_count_keys_match_rules(self):
        """서버로 보내는 횟수 칸이 규칙 쪽(점수 확인)과 같은 이름·순서"""
        from ssalmeok.core.arcade import day_field
        from ssalmeok.net.arcade import COUNT_KEYS
        self.assertEqual(COUNT_KEYS["day_field"], day_field.COUNT_KEYS)

    def test_day_field_setting(self):
        """초당 최대 처치(swarm_kps): 기본 40, 서버와 같은 1~100"""
        self.assertEqual(GAME_DEFAULTS["day_field"], {"swarm_kps": 40})
        from ssalmeok.core.balance import day_field as B
        self.assertEqual(GAME_DEFAULTS["day_field"]["swarm_kps"], B.KPS_DEFAULT)
        self.assertEqual(GAME_RANGES["swarm_kps"], (1, 100))
        self.assertEqual(clean_config({"games": {"day_field": {"swarm_kps": 101}}})["games"]["day_field"], {"swarm_kps": 40})
        self.assertEqual(clean_config({"games": {"day_field": {"swarm_kps": 100}}})["games"]["day_field"], {"swarm_kps": 100})

    def test_garden(self):
        """또르르 텃밭: 자리·조작·설명, 횟수 칸이 규칙 쪽과 같음, 초당 최대 놓기의 범위"""
        from ssalmeok.core.arcade import garden
        from ssalmeok.core.balance import garden as B
        from ssalmeok.net.arcade import COUNT_KEYS
        g = GAME_BY_ID["garden"]
        self.assertEqual((g["name"], g["slot"], g["input"], g["icon"]), ("또르르 텃밭", 4, "both", "arcade/garden/icon.png"))
        self.assertIn("날마다", g["desc"])
        self.assertEqual(COUNT_KEYS["garden"], garden.COUNT_KEYS)
        self.assertEqual(GAME_DEFAULTS["garden"], {"max_dps": B.DPS_DEFAULT})
        self.assertGreater(GAME_RANGES["max_dps"][0], 1 / B.COOLDOWN)       # 가장 작게 정해도 멀쩡한 판이 걸리지 않음
        self.assertEqual(clean_config({"games": {"garden": {"max_dps": 1}}})["games"]["garden"], {"max_dps": 2})

    def test_cabinet_images(self):
        """맵 배경은 240x224, '준비 중'과 게임마다의 게임기 그림은 72x80 이하"""
        self.assertEqual(png_size(resource_path("arcade/room.png")), (240, 224))
        for path in ["arcade/soon.png"] + [f"arcade/{g['id']}/cabinet.png" for g in GAMES]:
            w, h = png_size(resource_path(path))
            self.assertLessEqual(w, 72, path)
            self.assertLessEqual(h, 80, path)

    def test_game_lists_agree(self):
        """게임 목록(GAMES)·보내는 횟수 칸(COUNT_KEYS)·관리 창 게임별 칸(GAME_ROWS)·게임별 설정 기본값(GAME_DEFAULTS)이 같은 게임들"""
        from ssalmeok.net.arcade import COUNT_KEYS
        from ssalmeok.view.admin import GAME_ROWS
        self.assertEqual({g["id"] for g in GAMES}, set(COUNT_KEYS))
        self.assertEqual(set(COUNT_KEYS), set(GAME_ROWS))
        self.assertEqual(set(GAME_ROWS), set(GAME_DEFAULTS))

    def test_defaults(self):
        self.assertEqual(DEFAULT_CONFIG, {"weekly_bonus": 50, "weekly_bonus_2": 30, "weekly_bonus_3": 15, "min_seconds": 10})
        self.assertEqual(BONUS_KEYS, ("weekly_bonus", "weekly_bonus_2", "weekly_bonus_3"))
        self.assertEqual([CONFIG_RANGES[k] for k in BONUS_KEYS], [(0, 1000)] * 3)
        self.assertEqual(CLAIMED_KEEP, 50)          # 오락실·운영 우편·퀘스트가 같이 씀 (이슈 #160)
        cfg = clean_config({})
        for k, v in DEFAULT_CONFIG.items():
            self.assertEqual(cfg[k], v)
        self.assertEqual(cfg["games"], {"whack": {"max_cps": 8}, "night_farm": {"max_kps": 8},
                                       "day_field": {"swarm_kps": 40}, "garden": {"max_dps": 2}, "crate": {"max_bps": 2}})

    def test_not_dict_is_default(self):
        for bad in (None, [], "x", 3):
            self.assertEqual(clean_config(bad), clean_config({}))

    def test_good_values_kept(self):
        raw = {"weekly_bonus": 1000, "weekly_bonus_2": 1000, "weekly_bonus_3": 0,
               "min_seconds": 600, "games": {"whack": {"max_cps": 30},
                                         "night_farm": {"max_kps": 30}, "day_field": {"swarm_kps": 100}, "garden": {"max_dps": 10}, "crate": {"max_bps": 5}}}
        self.assertEqual(clean_config(raw), raw)

    def test_old_gem_keys_dropped(self):
        """판 보석을 없앤 뒤(이슈 #162) 서버 설정에 남은 gem_score·daily_cap 은 읽지 않고 뺌 (값이 이상해도 깨지지 않음)"""
        for old in ({"gem_score": 500, "daily_cap": 0}, {"gem_score": "x", "daily_cap": -1}, {"gem_score": None}):
            cfg = clean_config(dict(old, weekly_bonus=70))
            self.assertNotIn("gem_score", cfg)
            self.assertNotIn("daily_cap", cfg)
            self.assertEqual(cfg["weekly_bonus"], 70)
        self.assertEqual(clean_config({"gem_score": 500, "daily_cap": 30}), clean_config({}))

    def test_out_of_range_is_default(self):
        raw = {"weekly_bonus": -1, "weekly_bonus_2": 1001, "min_seconds": 601,
               "games": {"crate": {"max_bps": 6}, "night_farm": {"max_kps": 0}}}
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
        self.assertEqual(clean_config({"weekly_bonus": 0})["weekly_bonus"], 0)
        self.assertEqual(clean_config({"weekly_bonus": 1000})["weekly_bonus"], 1000)
        self.assertEqual(clean_config({"weekly_bonus": 1001})["weekly_bonus"], 50)
        self.assertEqual(clean_config({"min_seconds": 0})["min_seconds"], 0)
        self.assertEqual(clean_config({"games": {"crate": {"max_bps": 1}}})["games"]["crate"], {"max_bps": 1})

    def test_wrong_types_are_default(self):
        raw = {"weekly_bonus_2": "20", "weekly_bonus_3": True, "weekly_bonus": None, "min_seconds": 3.5,
               "games": {"crate": {"max_bps": "3"}, "night_farm": {"max_kps": [20]}}}
        self.assertEqual(clean_config(raw), clean_config({}))

    def test_whole_float_is_ok(self):
        self.assertEqual(clean_config({"weekly_bonus": 70.0})["weekly_bonus"], 70)

    def test_missing_and_bad_game_entries(self):
        self.assertEqual(clean_config({"games": {}})["games"], clean_config({})["games"])
        self.assertEqual(clean_config({"games": []})["games"], clean_config({})["games"])
        self.assertEqual(clean_config({"games": {"crate": 5}})["games"], clean_config({})["games"])
        part = clean_config({"games": {"night_farm": {"max_kps": 20}}})["games"]
        self.assertEqual((part["night_farm"], part["crate"]), ({"max_kps": 20}, {"max_bps": 2}))

    def test_unknown_game_dropped(self):
        cfg = clean_config({"games": {"ghost": {"max_lps": 5}, "word_rain": {"max_lps": 10, "stage_words": 15}}})     # 서버에는 뺀 게임 칸이 남아 있음
        self.assertEqual(list(cfg["games"]), ["whack", "night_farm", "day_field", "garden", "crate"])

    def test_json_round_trip(self):
        cfg = clean_config({"weekly_bonus": 80})
        self.assertEqual(clean_config(json.loads(json.dumps(cfg))), cfg)

    def test_input_not_changed(self):
        raw = {"games": {"crate": {"max_bps": 3}}}
        before = copy.deepcopy(raw)
        clean_config(raw)
        self.assertEqual(raw, before)


class KstDayTest(unittest.TestCase):
    def test_kst_day(self):
        self.assertEqual(kst_day(1733324399), "2024-12-04")     # UTC 2024-12-04 14:59:59
        self.assertEqual(kst_day(1733324400), "2024-12-05")     # KST 자정


class NoGemsTest(unittest.TestCase):
    """판 보석과 하루 상한은 없앰 (이슈 #162). 농장 arcade 칸은 예전 앱 호환으로 그대로 남음"""

    def test_no_gem_functions(self):
        g = make()
        self.assertFalse(hasattr(g, "arcade_left"))
        self.assertFalse(hasattr(g, "arcade_reward"))
        import ssalmeok.core.arcade as A
        self.assertFalse(hasattr(A, "gems_for"))

    def test_old_arcade_kept_as_is(self):
        f = new_farm()
        f["arcade"] = {"day": "2024-12-05", "gems": 12, "claimed": [3], "by_game": {"whack": 7, "word_rain": 5}}
        g = Game(copy.deepcopy(f), clock=Clock(T0 + 3 * DAY))
        self.assertEqual(g.farm["arcade"], f["arcade"])        # 날짜가 지나도 고치지 않음


class ByGameFarmTest(unittest.TestCase):
    """농장 arcade.by_game 정리 (판 보석은 없앴지만 칸은 예전 앱 호환으로 남김)."""

    def test_legacy_arcade_counts_as_word_rain(self):
        """by_game 이 없는 2.9.0 전 기록은 그때 유일한 게임이던 word_rain 이 gems 전부를 번 것으로 읽음 (이슈 #68)."""
        farm, problems = clean_farm_report({"arcade": {"day": "2024-12-05", "gems": 12, "claimed": []}})
        self.assertEqual(farm["arcade"]["by_game"], {"word_rain": 12})
        self.assertEqual(farm["arcade"]["gems"], 12)
        self.assertNotIn("arcade", problems)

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


class MissingArcadeTest(unittest.TestCase):
    def test_hand_built_farm_without_arcade(self):
        farm = new_farm()
        del farm["arcade"]
        g = Game(farm, clock=Clock())
        self.assertEqual(g.farm["arcade"], {"day": "", "gems": 0, "claimed": [], "by_game": {}})
        self.assertTrue(g.arcade_bonus(1, 5))

    def test_replace_fills_missing(self):
        g = make()
        farm = new_farm()
        del farm["arcade"]
        g.replace(0, farm)
        self.assertEqual(g.farm["arcade"], new_farm()["arcade"])

    def test_not_dict_arcade(self):
        farm = new_farm()
        farm["arcade"] = "x"
        self.assertEqual(Game(farm, clock=Clock()).farm["arcade"], new_farm()["arcade"])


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

    def test_bonus_does_not_touch_day_counts(self):
        """주간 보상은 예전 하루 셈 칸(day·gems·by_game)을 건드리지 않음"""
        g = make()
        self.assertTrue(g.arcade_bonus(1, 50))
        self.assertEqual(g.gems, 50)
        a = g.farm["arcade"]
        self.assertEqual((a["day"], a["gems"], a["by_game"]), ("", 0, {}))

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

    def test_full_reset_clears_arcade(self):
        """관리자 전체 초기화(이슈 #219): 받은 번호도 비움 (서버도 우편·오락실 기록을 모두 지우고 새로 셈)"""
        f = new_farm()
        f["arcade"] = {"day": "2024-12-05", "gems": 12, "claimed": [3, 9]}
        out = season_reset(f, 2)
        self.assertEqual(out["arcade"], new_farm()["arcade"])
        self.assertEqual(out["season"], 2)

    def test_replace_keeps_working(self):
        g = make()
        g.farm["arcade"]["gems"] = 3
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
