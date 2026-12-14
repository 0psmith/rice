"""일일 퀘스트·도전과제 규칙 (이슈 #160·#161, docs/plans/2026-12-08-일일-퀘스트와-도전과제.md):
농장 'quest' 칸 (core/farm.py), Game 의 카운터·quest_roll·seen (core/game.py), 설정·진행도·단계 계산 (core/quest.py),
동기화 해시 (net/sync.py). 서버 확인은 supabase/tests/27_quests.test.sql, 기본값이 서버와 같은지는 test_server_rules.py."""
import copy
import datetime
import unittest

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from test_farm import rich_farm
from test_game import Clock, FakeRng

from ssalmeok.core import quest as Q  # noqa: E402
from ssalmeok.core.balance.arcade import MAIL_KEY_BASE  # noqa: E402
from ssalmeok.core.balance.crops import CROPS, CROP_BY_NAME  # noqa: E402
from ssalmeok.core.balance.quests import DEFAULT_QUESTS, LINES_MAX, QUEST_KEY_BASE  # noqa: E402
from ssalmeok.core.farm import (clean_farm, clean_farm_report, fit_quest, new_farm, new_quest,  # noqa: E402
                                season_reset)
from ssalmeok.core.game import Game  # noqa: E402
from ssalmeok.net import sync as S  # noqa: E402
from ssalmeok.ui.controller import Controller  # noqa: E402

KST = datetime.timezone(datetime.timedelta(hours=9))
DAY0 = datetime.datetime(2026, 12, 8, 0, 0, tzinfo=KST).timestamp()     # 2026-12-08 0시 (한국 시간)
DAY = 86400


def grown(name, level=1):
    return {"id": name, "level": level, "stage": 3, "progress": 0.0}


def make(t=DAY0 + 3600, rng=None, total=0, day_clock=None, **farm):
    f = new_farm()
    f.update(farm)
    if "crops" in farm and "field" not in farm:
        f["field"] = [st["id"] for st in f["crops"]][:6]           # 가진 작물을 모두 밭에 (이슈 #217)
    clock = Clock(t)
    g = Game(f, clock=clock, rng=rng or FakeRng(0.5), total=total, day_clock=day_clock)
    return g, clock


def quest(g):
    return g.farm["quest"]


class FarmQuestTest(unittest.TestCase):
    def test_new_farm_has_empty_quest(self):
        self.assertEqual(new_farm()["quest"], {"day": "", "keys0": 0, "n": {}, "seen": []})
        self.assertIsNot(new_farm()["quest"], new_farm()["quest"])

    def test_old_file_reads_default(self):
        f = new_farm()
        del f["quest"]
        farm, problems = clean_farm_report(f)
        self.assertEqual(farm["quest"], new_quest())
        self.assertEqual(problems, [])

    def test_good_value_kept(self):
        q = {"day": "2026-12-08", "keys0": 12, "n": {"gacha": 3, "harvest": 41, "sell": 1, "future": 2},
             "seen": ["auto", "basket_full", "future_mark"]}
        farm, problems = clean_farm_report(dict(new_farm(), quest=q))
        self.assertEqual(farm["quest"], q)
        self.assertEqual(problems, [])

    def test_odd_values_only_that_field(self):
        farm, problems = clean_farm_report(dict(new_farm(), quest={"day": "12/08", "keys0": -1, "n": {"gacha": 2, "Bad": 1},
                                                                   "seen": ["auto", 3], "junk": 1}))
        self.assertEqual(farm["quest"], {"day": "", "keys0": 0, "n": {"gacha": 2}, "seen": ["auto"]})
        self.assertEqual(problems, ["quest.day", "quest.keys0", "quest.n", "quest.seen"])
        farm, problems = clean_farm_report(dict(new_farm(), quest="x"))
        self.assertEqual((farm["quest"], problems), (new_quest(), ["quest"]))
        with self.assertRaises(ValueError):
            clean_farm(dict(new_farm(), quest={"day": 5}), strict=True)

    def test_fit_quest_fills_seen_from_farm(self):
        f = new_farm()
        del f["quest"]
        f["auto"] = True
        f["basket"] = {"cap": 100, "crops": {"쌀": {"n": {"1": 100}, "coins": 1000}}}
        self.assertEqual(fit_quest(f)["seen"], ["auto", "basket_full"])
        f["quest"] = {"day": "2026-12-08", "keys0": 999, "n": {}, "seen": []}
        f["counts"] = {"keys": 50, "clicks": 0}
        f["auto"] = False
        f["basket"] = {"cap": 200, "crops": {}}
        self.assertEqual(fit_quest(f), {"day": "2026-12-08", "keys0": 50, "n": {}, "seen": []})   # keys0 는 keys 로 내림

    def test_full_reset_clears_quest(self):
        """관리자 전체 초기화(이슈 #219): 퀘스트 진행도도 처음으로 (서버 quest 받은 기록도 지움)"""
        f = new_farm()
        f["quest"] = {"day": "2026-12-08", "keys0": 5, "n": {"gacha": 1}, "seen": ["auto"]}
        f["auto"] = True
        out = season_reset(f, 2)
        self.assertEqual(out["quest"], new_farm()["quest"])
        self.assertFalse(out["auto"])


class GameCounterTest(unittest.TestCase):
    def test_first_press_of_the_day_sets_keys0_before_counting(self):
        g, _ = make(total=0, counts={"keys": 700, "clicks": 0})
        self.assertEqual(quest(g)["day"], "")
        g.count_presses(30)
        self.assertEqual(quest(g), {"day": "2026-12-08", "keys0": 700, "n": {}, "seen": []})
        g.count_presses(20)
        self.assertEqual(Q.daily_progress({"type": "keys"}, g.farm, "2026-12-08"), 50)

    def test_day_rolls_over_at_kst_midnight(self):
        g, clock = make(t=DAY0 + DAY - 10)
        g.count_presses(5)
        g.do_pulls(1) if g.gems >= 5 else None
        self.assertEqual(quest(g)["day"], "2026-12-08")
        clock.t = DAY0 + DAY + 1                    # 한국 시간 다음 날
        self.assertTrue(g.quest_roll())
        self.assertEqual(quest(g), {"day": "2026-12-09", "keys0": 5, "n": {}, "seen": []})
        self.assertFalse(g.quest_roll())            # 같은 날 두 번은 그대로

    def test_clock_rolled_back_keeps_future_day(self):
        g, clock = make(gems=100)
        g.do_pulls(2)
        clock.t -= 3 * DAY                          # 시계를 뒤로
        self.assertFalse(g.quest_roll())
        g.do_pulls(1)
        self.assertEqual(quest(g)["day"], "2026-12-08")
        self.assertEqual(quest(g)["n"], {"gacha": 3})

    def test_day_clock_separate_from_wall_clock(self):
        server = Clock(DAY0 + DAY + 5)              # 서버 시각은 다음 날
        g, _ = make(day_clock=server)
        g.count_presses(1)
        self.assertEqual(quest(g)["day"], "2026-12-09")

    def test_gacha_counts_pulls_ten_is_ten(self):
        g, _ = make(gems=60)
        g.do_pulls(10)
        g.do_pull()
        self.assertEqual(quest(g)["n"], {"gacha": 11})
        self.assertIsNone(g.do_pulls(10))           # 보석이 모자람: 세지 않음
        self.assertEqual(quest(g)["n"], {"gacha": 11})

    def test_harvest_manual_auto_and_remote(self):
        g, _ = make(coins=10 ** 6, crops=[grown("데이지"), grown("쌀")])
        g.harvest("데이지")
        self.assertEqual(quest(g)["n"], {"harvest": 1})
        g.buy("auto")
        g.count_presses(1)                          # 다 자란 채 남은 쌀을 자동 수확
        self.assertEqual(quest(g)["n"]["harvest"], 2)
        res = g.remote_input(5000)                  # 같이 치는 기기 입력: 자동 수확도 셈
        self.assertEqual(quest(g)["n"]["harvest"], 2 + res["harvested"])
        self.assertEqual(sum(g.farm["life"]["harvest"].values()), quest(g)["n"]["harvest"])

    def test_remote_presses_count_toward_keys(self):
        g, _ = make(counts={"keys": 100, "clicks": 0})
        g.remote_input(3000, 2)
        self.assertEqual(quest(g)["keys0"], 100)
        self.assertEqual(Q.daily_progress({"type": "keys"}, g.farm, "2026-12-08"), 3000)

    def test_sell_counts_once_per_action(self):
        g, _ = make(crops=[grown("데이지"), grown("쌀")])
        g.harvest("데이지")
        g.harvest("쌀")
        g.sell("데이지")
        g.sell("쌀", quest=False)                   # 일괄 판매의 둘째 작물
        self.assertIsNone(g.sell("없음"))
        self.assertEqual(quest(g)["n"], {"harvest": 2, "sell": 1})

    def test_controller_sell_all_counts_one(self):
        g, _ = make(crops=[grown("데이지"), grown("쌀")])
        g.harvest("데이지")
        g.harvest("쌀")
        ctl = Controller(g, {})
        self.assertGreater(ctl.sell_all(), 0)
        self.assertEqual(quest(g)["n"]["sell"], 1)

    def test_auto_seen_cleared_by_full_reset(self):
        g, _ = make(coins=10 ** 6)
        g.buy("auto")
        self.assertEqual(quest(g)["seen"], ["auto"])
        g.replace(0, season_reset(g.farm, 2))                 # 관리자 전체 초기화: 처음부터 다시
        self.assertFalse(g.farm["auto"])
        self.assertEqual(quest(g)["seen"], [])
        self.assertEqual(Q.ach_progress("auto", g.farm), 0)

    def test_mail_auto_marks_seen(self):
        g, _ = make()
        g.mail_bonus(MAIL_KEY_BASE + 1, 0, 0, [{"kind": "auto", "id": "", "n": 1}])
        self.assertIn("auto", quest(g)["seen"])

    def test_basket_full_marked_when_filled(self):
        g, _ = make(crops=[grown("데이지")], basket={"cap": 100, "crops": {"쌀": {"n": {"1": 99}, "coins": 990}}})
        self.assertEqual(quest(g)["seen"], [])
        g.harvest("데이지")
        self.assertEqual(quest(g)["seen"], ["basket_full"])
        self.assertEqual(g.harvest("데이지"), None)   # 다시 자라는 중
        g.sell("쌀")
        self.assertEqual(quest(g)["seen"], ["basket_full"])   # 팔아도 평생 표시는 남음

    def test_full_basket_harvest_not_counted(self):
        g, _ = make(crops=[grown("데이지")], basket={"cap": 100, "crops": {"쌀": {"n": {"1": 100}, "coins": 1000}}})
        self.assertEqual(g.harvest("데이지"), "full")
        self.assertNotIn("harvest", quest(g)["n"])

    def test_replace_lowers_keys0_after_reset_or_import(self):
        g, _ = make(counts={"keys": 5000, "clicks": 0})
        g.count_presses(10)
        self.assertEqual(quest(g)["keys0"], 5000)
        g.reset()                                   # 기록 초기화: quest 도 처음 (new_farm)
        self.assertEqual(quest(g), new_quest())
        old = dict(new_farm(), counts={"keys": 200, "clicks": 0},
                   quest={"day": "2026-12-08", "keys0": 5000, "n": {"gacha": 1}, "seen": []})
        g.replace(200, clean_farm(old))
        self.assertEqual(quest(g)["keys0"], 200)
        self.assertEqual(Q.daily_progress({"type": "keys"}, g.farm, "2026-12-08"), 0)

    def test_old_record_without_quest_gets_seen(self):
        old = rich_farm()
        old.pop("quest", None)
        old["auto"] = True
        g = Game(clean_farm(old), clock=Clock(DAY0))
        self.assertIn("auto", quest(g)["seen"])
        self.assertEqual(quest(g)["day"], "")


class ConfigTest(unittest.TestCase):
    def test_defaults(self):
        self.assertEqual(Q.clean_config(None), DEFAULT_QUESTS)
        self.assertEqual(Q.clean_config("x"), DEFAULT_QUESTS)
        self.assertIsNot(Q.clean_config(None)["daily"], DEFAULT_QUESTS["daily"])
        self.assertEqual(Q.clean_config(copy.deepcopy(DEFAULT_QUESTS)), DEFAULT_QUESTS)
        self.assertEqual(Q.config_problems(DEFAULT_QUESTS), [])

    def test_missing_section_is_default(self):
        cfg = Q.clean_config({"daily": []})
        self.assertEqual(cfg["daily"], [])
        self.assertEqual(cfg["achievements"], DEFAULT_QUESTS["achievements"])
        self.assertEqual(cfg["weekly"], [])

    def test_bad_lines_dropped(self):
        good = {"id": "g2", "type": "gacha", "name": "뽑기", "target": 2, "gems": 3}
        bad = [
            dict(good, id="Bad"), dict(good, id="a" * 33), dict(good, type="nope"), dict(good, target=0),
            dict(good, target=101), dict(good, gems=1001), dict(good, gems=-1), dict(good, gems=1.5),
            dict(good, gems=True), dict(good, name=""), dict(good, name="가" * 21), dict(good, name=3),
            dict(good, hidden="yes"), {k: v for k, v in good.items() if k != "gems"},
            dict(good, type="login", target=2), dict(good, type="keys", target=999), "x", None,
        ]
        cfg = Q.clean_config({"daily": bad + [good, dict(good, gems=9)]})
        self.assertEqual(cfg["daily"], [good])                     # 같은 id 는 처음 것만
        # 줄마다 하나씩 + 같은 id + 줄 수 한도(20줄 > LINES_MAX)
        self.assertEqual(len(Q.config_problems({"daily": bad + [good, good]})), len(bad) + 2)
        self.assertEqual(Q.config_problems({"daily": [good, good]}), ["daily[1]: 같은 id(g2)가 있어요"])

    def test_extra_fields_and_hidden(self):
        line = {"id": "x", "type": "sell", "name": "판매", "target": 1, "gems": 0, "hidden": True, "junk": 1}
        self.assertEqual(Q.clean_line("daily", line), {"id": "x", "type": "sell", "name": "판매", "target": 1, "gems": 0,
                                                       "hidden": True})
        self.assertNotIn("hidden", Q.clean_line("daily", dict(line, hidden=False)))
        self.assertEqual(Q.clean_line("daily", dict(line, target=1.0))["target"], 1)

    def test_line_limit(self):
        lines = [{"id": f"k{i}", "type": "keys", "name": f"타자 {i}", "target": 1000 * (i + 1), "gems": 1}
                 for i in range(LINES_MAX + 3)]
        self.assertEqual(len(Q.clean_config({"daily": lines})["daily"]), LINES_MAX)
        self.assertTrue(Q.config_problems({"daily": lines}))

    def test_achievement_one_line_per_type(self):
        a = {"id": "animals", "type": "animals", "name": "동물", "step": 10, "gems": 5}
        b = dict(a, id="animals2")
        cfg = Q.clean_config({"achievements": [a, b, dict(a, id="k", type="keys", step=9999),
                                               dict(a, id="m", max=0), dict(a, id="m2", type="auto", max=1)]})
        self.assertEqual([x["id"] for x in cfg["achievements"]], ["animals", "m2"])
        self.assertEqual(cfg["achievements"][1]["max"], 1)
        self.assertEqual(Q.clean_line("achievements", dict(a, max=None)), a)   # max null 은 없는 것


class DailyTest(unittest.TestCase):
    def setUp(self):
        self.cfg = Q.clean_config(None)
        self.farm = new_farm()
        self.farm["counts"] = {"keys": 25000, "clicks": 0}
        self.farm["quest"] = {"day": "2026-12-08", "keys0": 3000, "n": {"gacha": 1, "harvest": 2}, "seen": []}

    def rows(self, **kw):
        return {r["id"]: r for r in Q.daily_rows(self.cfg, self.farm, "2026-12-08", **kw)}

    def test_progress_and_ready(self):
        rows = self.rows(logged_in=True, arcade_today=2)
        self.assertEqual({k: (r["progress"], r["ready"]) for k, r in rows.items()},
                         {"login": (1, True), "gacha": (1, True), "keys1": (10000, True), "keys2": (20000, True),
                          "keys3": (22000, False), "arcade": (2, False), "harvest": (1, True), "sell": (0, False)})

    def test_claimed_not_ready(self):
        rows = self.rows(claimed={"login", "keys1"}, logged_in=True)
        self.assertTrue(rows["login"]["claimed"])
        self.assertFalse(rows["login"]["ready"])
        self.assertFalse(rows["keys1"]["ready"])

    def test_stale_day_is_zero(self):
        rows = {r["id"]: r for r in Q.daily_rows(self.cfg, self.farm, "2026-12-09", logged_in=False)}
        self.assertEqual({k: r["progress"] for k, r in rows.items()},
                         {"login": 0, "gacha": 0, "keys1": 0, "keys2": 0, "keys3": 0, "arcade": 0, "harvest": 0, "sell": 0})

    def test_hidden_rows_skipped(self):
        self.cfg["daily"][0]["hidden"] = True
        self.assertNotIn("login", self.rows())


class AchievementTest(unittest.TestCase):
    def test_progress_kinds(self):
        f = new_farm()
        f.update(animals={"cat": 2, "dog": 1}, skins=["green", "night", "sakura"], effects=["snow", "rain"],
                 crops=[{"id": "데이지", "level": 5, "stage": 0, "progress": 0.0},
                        {"id": "모르는작물", "level": 3, "stage": 0, "progress": 0.0}],
                 counts={"keys": 123456, "clicks": 0}, exp=0, basket={"cap": 400, "crops": {}})
        f["quest"]["seen"] = ["basket_full"]
        got = {k: Q.ach_progress(k, f) for k in ("animals", "backgrounds", "effects", "crops", "keys", "level", "auto",
                                                 "basket", "basket_full", "crop_levels", "unknown")}
        self.assertEqual(got, {"animals": 2, "backgrounds": 2, "effects": 2, "crops": 1, "keys": 123456, "level": 1,  # crops: 처음 작물은 빼고 셈 (이슈 #256)
                               "auto": 0, "basket": 3, "basket_full": 1, "crop_levels": 6, "unknown": 0})
        self.assertEqual(Q.ach_progress("backgrounds", f, has_art=lambda s: s == "night"), 1)
        f["auto"] = True
        self.assertEqual(Q.ach_progress("auto", f), 1)

    def test_steps_and_label(self):
        line = {"id": "animals", "type": "animals", "name": "동물 모음", "step": 10, "gems": 5}
        st = Q.ach_steps(line, 24, upto=20)
        self.assertEqual((st["stage"], st["next"], st["ready"], st["gems"], st["upto"]), (3, 30, 0, 0, 20))
        st = Q.ach_steps(line, 47, upto=0)              # 4단계 쌓임: [수령]은 한 단계, [모두 받기]는 넷 다 (이슈 #207)
        self.assertEqual((st["ready"], st["gems"], st["upto"], st["stage"], st["next"]), (4, 5, 10, 1, 10))
        self.assertEqual((st["gems_all"], st["upto_all"]), (20, 40))
        st = Q.ach_steps(line, 47, upto=st["upto"])     # 한 번 받은 뒤: 셋 남음
        self.assertEqual((st["ready"], st["gems"], st["upto"], st["stage"], st["next"]), (3, 5, 20, 2, 20))

    def test_one_stage_per_claim_until_done(self):
        """3단계가 쌓였으면 [수령]을 세 번 눌러야 다 받음 (이슈 #207 완료 기준)"""
        line = {"id": "c", "type": "crops", "name": "작물 모음", "step": 10, "gems": 10, "max": 5}
        upto, got = 0, []
        while True:
            st = Q.ach_steps(line, 34, upto)
            if not st["ready"]:
                break
            got.append(st["gems"])
            upto = st["upto"]
        self.assertEqual((got, upto), ([10, 10, 10], 30))
        st = Q.ach_steps(line, 99, upto)                # 최대 5단계: 남은 둘을 한꺼번에
        self.assertEqual((st["ready"], st["gems_all"], st["upto_all"]), (2, 20, 50))
        self.assertTrue(Q.ach_steps(line, 99, st["upto_all"])["done"])

    def test_nothing_ready_keeps_upto(self):
        line = {"id": "a", "type": "animals", "name": "x", "step": 10, "gems": 5}
        st = Q.ach_steps(line, 5, upto=0)
        self.assertEqual((st["gems"], st["upto"], st["gems_all"], st["upto_all"]), (0, 0, 0, 0))

    def test_step_change_keeps_upto(self):
        line = {"id": "a", "type": "animals", "name": "x", "step": 5, "gems": 1}
        st = Q.ach_steps(line, 33, upto=30)             # step 10 -> 5 로 바뀐 뒤: 다음 문턱 35
        self.assertEqual((st["ready"], st["next"]), (0, 35))
        st = Q.ach_steps(line, 36, upto=30)
        self.assertEqual((st["ready"], st["upto"]), (1, 35))

    def test_max_and_done(self):
        line = {"id": "auto", "type": "auto", "name": "x", "step": 1, "gems": 20, "max": 1}
        self.assertEqual(Q.ach_steps(line, 1, 0)["ready"], 1)
        st = Q.ach_steps(line, 1, 1)
        self.assertTrue(st["done"])
        self.assertIsNone(st["next"])
        self.assertEqual(st["ready"], 0)

    def test_progress_below_upto_after_season(self):
        line = {"id": "level", "type": "level", "name": "x", "step": 10, "gems": 10}
        st = Q.ach_steps(line, 3, upto=50)              # 시즌 초기화로 레벨이 내려감: 지난 기록을 넘어야
        self.assertEqual((st["ready"], st["stage"], st["next"], st["upto"]), (0, 6, 60, 50))

    def test_rows_badge_and_ready_ids(self):
        cfg = Q.clean_config(None)
        f = new_farm()
        f["animals"] = {f"a{i}": 1 for i in range(12)}
        f["quest"]["day"] = "2026-12-08"
        upto = {a["id"]: 10 ** 9 for a in cfg["achievements"]}
        upto.pop("animals")
        daily, ach = Q.ready_ids(cfg, f, "2026-12-08", claimed={"login"}, upto=upto, logged_in=True)
        self.assertEqual((daily, ach), ([], ["animals"]))
        self.assertTrue(Q.has_badge(cfg, f, "2026-12-08", claimed={"login"}, upto=upto, logged_in=True))
        self.assertFalse(Q.has_badge(cfg, f, "2026-12-08", claimed={"login"}, upto=upto, logged_in=False))
        upto["animals"] = 10
        self.assertFalse(Q.has_badge(cfg, f, "2026-12-08", claimed={"login"}, upto=upto, logged_in=True))

    def test_crop_max_progress_reads_table(self):
        """만렙 = 그 작물 레벨표 길이 (숫자를 적지 않고 표에서 읽음: 레벨디자인이 바뀌어도 그대로, 이슈 #207)"""
        a, b, c = CROPS[0], CROPS[1], CROPS[2]
        top = lambda crop: len(crop["levels"])      # noqa: E731
        f = new_farm()
        f["crops"] = [grown(a["name"], top(a)), grown(b["name"], top(b) - 1), grown(c["name"], top(c)),
                      grown("모르는작물", 10 ** 6), grown(a["name"], top(a)), "x"]
        self.assertEqual(Q.ach_progress("crop_max", f), 2)
        self.assertEqual(Q.maxed_crops(f), {a["name"], c["name"]})
        self.assertEqual(Q.crop_top(a["name"]), top(a))
        self.assertIsNone(Q.crop_top("모르는작물"))

    def test_crop_max_row_capped_at_table_size(self):
        cfg = Q.clean_config(None)
        line = next(x for x in cfg["achievements"] if x["type"] == "crop_max")
        self.assertNotIn("max", line)               # 설정에는 max 를 적지 않음
        f = new_farm()
        f["crops"] = [grown(c["name"], len(c["levels"])) for c in CROPS]
        listed = sum(1 for c in CROPS if not c.get("hidden"))
        self.assertEqual(Q.crop_count(new_farm()), listed)
        self.assertEqual(Q.crop_count(f), len(CROPS))   # 숨긴 작물도 가졌으면 셈
        row = next(r for r in Q.ach_rows(cfg, f) if r["type"] == "crop_max")
        self.assertEqual((row["max"], row["progress"], row["ready"], row["gems"], row["gems_all"]),
                         (len(CROPS), len(CROPS), len(CROPS), 10, 10 * len(CROPS)))
        row = next(r for r in Q.ach_rows(cfg, f, upto={"crop_max": len(CROPS)}) if r["type"] == "crop_max")
        self.assertTrue(row["done"])
        line["step"] = 2                            # 단계 간격 2 면 작물 수의 절반 단계
        row = next(r for r in Q.ach_rows(cfg, f) if r["type"] == "crop_max")
        self.assertEqual(row["max"], len(CROPS) // 2)
        line["max"] = 3                             # 관리자가 적은 max 가 이김
        row = next(r for r in Q.ach_rows(cfg, f) if r["type"] == "crop_max")
        self.assertEqual(row["max"], 3)

    def test_crop_max_hidden_crop_counts_when_owned(self):
        hidden = dict(CROPS[-1], hidden=True)
        name = hidden["name"]
        old = CROP_BY_NAME[name]
        i = CROPS.index(old)
        CROPS[i], CROP_BY_NAME[name] = hidden, hidden
        try:
            self.assertEqual(Q.crop_count(new_farm()), len(CROPS) - 1)
            f = new_farm()
            f["crops"] = [grown(name, 1)]
            self.assertEqual(Q.crop_count(f), len(CROPS))
        finally:
            CROPS[i], CROP_BY_NAME[name] = old, old

    def test_key_base_does_not_collide(self):
        self.assertGreater(QUEST_KEY_BASE, MAIL_KEY_BASE)
        self.assertEqual(QUEST_KEY_BASE, 2 * 10 ** 12)


class SyncHashTest(unittest.TestCase):
    def test_default_quest_hash_like_old_record(self):
        old = rich_farm()
        old.pop("quest", None)
        old["auto"] = True
        new = copy.deepcopy(old)
        new["quest"] = {"day": "", "keys0": 0, "n": {}, "seen": ["auto"]}       # 읽고 fit 한 값
        self.assertEqual(S.record_hash(500, new), S.record_hash(500, old))
        for change in ({"day": "2026-12-08"}, {"n": {"gacha": 1}}, {"seen": ["auto", "basket_full"]}, {"keys0": 1}):
            moved = copy.deepcopy(new)
            moved["quest"].update(change)
            self.assertNotEqual(S.record_hash(500, moved), S.record_hash(500, old), change)

    def test_normalize_fits_quest(self):
        f = rich_farm()
        f.pop("quest", None)
        f["auto"] = True
        _, farm = S.normalize(10, f)
        self.assertEqual(farm["quest"]["seen"], ["auto"])


if __name__ == "__main__":
    unittest.main()
