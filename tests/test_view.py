"""화면 없이 계산하는 view/ 함수 테스트 (4단계에서 Qt 모듈 밖으로 옮긴 규칙들): 효과 고르기, 동물 움직임,
모니터 고르기, 스킨·글꼴 보유 상태, 진행 글자, 상점 줄 열쇠, 뽑기 창 글자, 기간 순위 글자(오늘·이번 주·이번 달).
실행:  uv run python -m unittest discover tests"""
import datetime
import unittest

from ssalmeok.core.animals import ANIMALS
from ssalmeok.core.balance.cosmetics import EFFECTS, FONTS, SKIN_BY_ID
from ssalmeok.core.balance.crops import STAGE_NAMES
from ssalmeok.core.balance.levels import LEVELS
from ssalmeok.core.farm import new_farm
from ssalmeok.core.game import Game
from ssalmeok.view import cosmetics, effects, gacha, monitors, online, progress, shop, sprites

NO_ART = lambda sid: False                     # noqa: E731


def game(**farm):
    f = new_farm()
    f.update(farm)
    return Game(f, clock=lambda: 1000.0)


class EffectsTest(unittest.TestCase):
    def test_one_per_group_and_store(self):
        owned = ["rain", "snow"]
        self.assertEqual(effects.pick_map(EFFECTS, owned, None), {"weather": "rain"})     # 예전 방식: 앞선 산 효과
        self.assertEqual(effects.pick_map(EFFECTS, owned, {"weather": "glow_large"}), {"weather": None})   # 안 산 것은 무시
        picks = effects.store_pick(EFFECTS, owned, None, None, "snow", True)
        self.assertEqual(picks, {"weather": "snow"})
        self.assertTrue(effects.effect_is_on(EFFECTS, owned, picks, None, "snow"))
        self.assertFalse(effects.effect_is_on(EFFECTS, owned, picks, None, "rain"))
        self.assertEqual(effects.store_pick(EFFECTS, owned, picks, None, "snow", False), {"weather": None})
        self.assertEqual(effects.store_pick(EFFECTS, owned, picks, None, "rain", False), {"weather": "snow"})

    def test_active_with_preview(self):
        self.assertEqual(effects.active_effects(EFFECTS, ["rain"], None, None, "snow"), ["snow"])
        self.assertEqual(effects.active_effects(EFFECTS, [], None), [])

    def test_frames_and_timer(self):
        self.assertEqual(effects.frame_index(1.0, 4, 3), 1)
        self.assertEqual(effects.frame_index(5.0, 4, 1), 0)
        self.assertEqual(effects.timer_ms([]), 500)
        self.assertEqual(effects.timer_ms([10, 4]), 100)
        self.assertEqual(effects.timer_ms([100]), 33)


class FixedRng:
    def choice(self, seq):
        return seq[-1]

    def uniform(self, a, b):
        return (a + b) / 2


class SpritesTest(unittest.TestCase):
    def test_cut_and_fit_plan(self):
        empty = lambda x0, y0, fs: x0 >= 64          # noqa: E731  (세 칸째부터 비었음)
        fs, plan = sprites.cut_plan(320, 96, {}, empty)
        self.assertEqual(fs, 32)
        self.assertEqual(plan["walk"], [(0, 0), (32, 0)])
        self.assertEqual(len(sprites.cut_plan(320, 96, {"idle": 5}, empty)[1]["idle"]), 5)
        self.assertIsNone(sprites.cut_plan(10, 96, {}, empty))
        self.assertEqual(sprites.fit_plan(32, 32), ("zoom", 2))
        self.assertEqual(sprites.fit_plan(16, 16), ("zoom", 4))
        self.assertEqual(sprites.fit_plan(256, 128), ("shrink", 128, 64))

    def test_walk_and_rest(self):
        rng = FixedRng()
        sp = {"cat": sprites.new_sprite(rng)}
        frames = lambda aid, state, flip: [f"{state}{i}" for i in range(4)]   # noqa: E731
        period = lambda aid, state: None                                       # noqa: E731
        self.assertFalse(sprites.step_sprites(sp, 50, 0.1, 0, 5, frames, period, rng))     # 아직 배치 전
        self.assertTrue(sprites.step_sprites(sp, 600, 0.1, 0, 5, frames, period, rng))
        x0 = sp["cat"]["x"]
        for _ in range(10):
            sprites.step_sprites(sp, 600, 0.1, 0, 10, frames, period, rng)
        self.assertEqual(sp["cat"]["state"], "walk")
        self.assertNotEqual(sp["cat"]["x"], x0)
        for _ in range(200):                                                   # 타자를 멈추면 서서히 멈추고 쉼
            sprites.step_sprites(sp, 600, 0.1, sprites.ANIMAL_REST_SEC + 1, 0, frames, period, rng)
        self.assertEqual(sp["cat"]["state"], "rest")
        self.assertTrue(0 <= sp["cat"]["x"] <= 600 - sprites.ANIMAL_BASE * sprites.ANIMAL_ZOOM)


class MonitorsTest(unittest.TestCase):
    MONS = [{"dev": "B", "mon": (1920, 0, 3840, 1080), "work": (1920, 0, 3840, 1040), "primary": False, "size": (1920, 1080)},
            {"dev": "A", "mon": (0, 0, 1920, 1080), "work": (0, 0, 1920, 1040), "primary": True, "size": (2560, 1440)}]

    def test_pick_and_label(self):
        mons = monitors.sort_monitors(self.MONS)
        self.assertEqual([m["dev"] for m in mons], ["A", "B"])
        self.assertEqual(monitors.pick_monitor(mons, "B")["dev"], "B")
        self.assertEqual(monitors.pick_monitor(mons, "gone")["dev"], "A")
        self.assertIsNone(monitors.pick_monitor([], "A"))
        self.assertEqual(monitors.monitor_label(0, mons[0], 2), "모니터 1 (주)  2560×1440")
        self.assertTrue(monitors.monitor_label(0, mons[0], 1).endswith("(하나뿐이에요)"))
        self.assertEqual(monitors.monitor_setting("A", mons), "")
        self.assertEqual(monitors.monitor_setting("B", mons), "B")

    def test_geo_and_fullscreen(self):
        h = sprites.ANIMAL_BASE * sprites.ANIMAL_ZOOM + monitors.WALK_PAD
        self.assertEqual(monitors.walker_geo((0, 0, 1920, 1040)), (0, 1040 - h, 1920, h))
        self.assertTrue(monitors.is_fullscreen("Game", (0, 0, 1920, 1080), (0, 0, 1920, 1080)))
        self.assertFalse(monitors.is_fullscreen("WorkerW", (0, 0, 1920, 1080), (0, 0, 1920, 1080)))
        self.assertFalse(monitors.is_fullscreen("Game", (0, 0, 1000, 1080), (0, 0, 1920, 1080)))


class CosmeticsTest(unittest.TestCase):
    def test_states(self):
        f = game(skins=["green", "blue"], skin="blue").farm
        self.assertEqual([cosmetics.skin_state(f, s) for s in ("green", "blue", "pink")], ["owned", "using", "locked"])
        self.assertEqual(cosmetics.font_state(f, FONTS[0]), "using")
        self.assertEqual(cosmetics.font_state(f, dict(FONTS[0], ok=False)), "missing")
        self.assertEqual(cosmetics.font_state(f, dict(FONTS[1], ok=True)), "locked")
        self.assertEqual(cosmetics.skin_swatch(SKIN_BY_ID["green"])[0], SKIN_BY_ID["green"]["colors"]["BG"])

    def test_preview(self):
        f = game(effects=["rain"]).farm
        self.assertTrue(cosmetics.can_preview(f, "skin", "pink"))
        self.assertFalse(cosmetics.can_preview(f, "skin", "green"))           # 이미 산 것
        self.assertFalse(cosmetics.can_preview(f, "effect", "rain"))
        self.assertTrue(cosmetics.can_preview(f, "effect", "snow"))
        self.assertFalse(cosmetics.can_preview(f, "level", "쌀"))
        names = cosmetics.preview_names({"skin": "pink", "font": None, "effect": "snow"})
        self.assertEqual(names, [SKIN_BY_ID["pink"]["name"], next(e["name"] for e in EFFECTS if e["id"] == "snow")])


class ProgressTest(unittest.TestCase):
    def test_crop_text(self):
        st = {"id": "데이지", "level": 1, "stage": 1, "progress": 50.0}       # 데이지 2단계는 100번
        self.assertEqual(progress.crop_pct(st), 50)
        self.assertEqual(progress.crop_stage_text(st), f"{STAGE_NAMES[1]} · 50%")
        self.assertEqual(progress.crop_stage_text(dict(st, stage=3)), STAGE_NAMES[3])

    def test_exp_and_level(self):
        g = game(exp=1500)
        g.total = 1000
        self.assertEqual(progress.exp_lines(g), ["레벨 반영 1,500", "(+부스터 500)"])
        self.assertEqual(progress.exp_tip_text(g), "")                     # 다 보이면 말풍선 없음
        g.farm["exp"], g.total = 2_500_000, 2_000_000
        self.assertEqual(progress.exp_tip_text(g), "레벨 반영 2,500,000\n(+부스터 500,000)")
        lv, sub, ratio = progress.level_progress(LEVELS[1] + 1350)          # Lv.2 (1,300) ~ Lv.3 (4,000)
        self.assertEqual((lv, sub, ratio), (2, "다음 레벨까지 1,350", 0.5))
        self.assertEqual(progress.level_progress(LEVELS[-1] + 5)[1:], ("최고 레벨", 1.0))


class ShopViewTest(unittest.TestCase):
    def test_item_key_survives_purchase(self):
        """U12: 사기 전(skin)과 산 뒤(equip) 줄이 같은 열쇠를 가짐"""
        self.assertEqual(shop.item_key("skin", "pink"), shop.item_key("equip", "pink"))
        self.assertEqual(shop.item_key("font", "x"), shop.item_key("equip_font", "x"))
        self.assertEqual(shop.item_key("effect", "rain"), shop.item_key("effect_have", "rain"))
        g = game(coins=10**6)
        before = {r["key"] for kind, r in shop.tab_items(g, 3, NO_ART) if kind == "row"}
        g.buy("skin", "pink")
        g.select_skin("pink")
        after = {r["key"] for kind, r in shop.tab_items(g, 3, NO_ART) if kind == "row"}
        self.assertEqual(before, after)

    def test_row_flags_and_art_desc(self):
        g = game(coins=1000)
        rows = {r["arg"]: r for kind, r in shop.tab_items(g, 3, NO_ART, {"skin": "pink"}) if kind == "row"}
        self.assertTrue(rows["pink"]["previewing"])
        self.assertFalse(rows["blue"]["previewing"])
        self.assertTrue(rows["pink"]["can_buy"])
        self.assertIsNone(rows["green"]["can_buy"])                         # 가격 없음 (산 것)
        art = lambda sid: sid == "study"                                      # noqa: E731
        bg = {r["arg"]: r for kind, r in shop.tab_items(g, 4, art) if kind == "row"}
        self.assertEqual(bg["study"]["desc"], "화면 전체 색과 배경 그림이 바뀌어요")

    def test_sig_sees_preview(self):
        g = game()
        self.assertNotEqual(shop.tab_sig(g, 3, NO_ART, {"skin": None}), shop.tab_sig(g, 3, NO_ART, {"skin": "pink"}))

    def test_feature_sig_sees_slots_and_gems(self):
        """U2: 칸 수나 가격이 바뀌면 상점 기능 탭의 모양도 바뀜. 보석 숫자만 바뀌면 같고, 보석이 모자라게 되면 바뀜"""
        tab = shop.SHOP_TAB_SECTIONS.index("feature")
        g = game(gems=100)
        before = shop.tab_sig(g, tab, NO_ART)
        g.farm["animal_slots"] = 6
        self.assertNotEqual(shop.tab_sig(g, tab, NO_ART), before)
        g2 = game(gems=100)
        self.assertEqual(shop.tab_sig(g2, tab, NO_ART), before)
        g2.farm["gems"] = 101                                                 # 보석 숫자만 바뀌면 같음
        self.assertEqual(shop.tab_sig(g2, tab, NO_ART), before)
        g2.farm["gems"] = 0                                                   # 보석 부족: 구매 버튼 -> 부족 표시
        self.assertNotEqual(shop.tab_sig(g2, tab, NO_ART), before)


class GachaViewTest(unittest.TestCase):

    def test_pull_info_and_results(self):
        aid = ANIMALS[0]["id"]
        g = game(gems=5, animals={aid: 2})
        info = gacha.pull_info(g)
        self.assertEqual((info["can"], info["got"], info["total"], info["cost"]), (True, 1, len(ANIMALS), 5))
        self.assertEqual(info["odds"], "동물 20% · 코인 70% · 보석 10%")
        self.assertEqual((info["multi"], info["multi_cost"], info["multi_can"]), (10, 50, False))
        r = gacha.result_lines({"kind": "animal", "id": aid, "count": 1})
        self.assertEqual((r["title"], r["sub"], r["new"]), (f"{ANIMALS[0]['name']}를 뽑았어요!", "새로운 동물이에요!", True))
        self.assertIn("지금 3마리", gacha.result_lines({"kind": "animal", "id": aid, "count": 3})["sub"])
        self.assertEqual(gacha.result_lines({"kind": "coin", "amount": 1230})["title"], "코인 1,230을 받았어요!")
        self.assertEqual(gacha.result_lines({"kind": "gem", "amount": 1})["title"], "보석 1개를 받았어요!")

    def test_dex_texts(self):
        g = game(animals={"cat": 3, "dog": 1})
        self.assertEqual(gacha.dex_modes(g.farm), [("화면 안", 0, 3), ("작업표시줄", 0, 1)])
        self.assertEqual(gacha.exchange_question(g), "중복 2마리를 보석 4개로 바꿀까요?\n(동물은 종류마다 한 마리씩 남아요)")
        self.assertIsNone(gacha.exchange_question(game()))
        self.assertEqual(gacha.exchange_button(g), {"text": "중복 일괄 교환 (+4)", "enabled": True, "tip": ""})

    def test_exchange_button_always_shown(self):
        """중복이 없어도 버튼 글자는 있고(자리 그대로), 꺼진 채 까닭 말풍선만 있음. 확인 글자가 없는 때와 같은 때에 꺼짐"""
        for g in (game(), game(animals={"cat": 1, "dog": 1})):
            b = gacha.exchange_button(g)
            self.assertEqual((b["text"], b["enabled"]), ("중복 일괄 교환", False))
            self.assertIn("중복 동물이 없어요", b["tip"])
            self.assertIsNone(gacha.exchange_question(g))
        on = gacha.exchange_button(game(animals={"cat": 2}))
        self.assertTrue(on["enabled"])
        self.assertEqual(on["tip"], "")
        self.assertEqual(gacha.toggle_message("full", False), "칸이 가득 찼어요 (상점 > 기능에서 칸을 늘릴 수 있어요)")
        self.assertEqual(gacha.toggle_message("on", False), "")


D = datetime.date


class PeriodViewTest(unittest.TestCase):
    """친구·순위 창의 기간 순위 글자 (view/online.py)"""

    def test_period_range_like_server(self):
        fri = D(2026, 12, 4)
        self.assertEqual(online.period_range("day", fri), (D(2026, 12, 4), D(2026, 12, 5)))
        self.assertEqual(online.period_range("day", fri, 1), (D(2026, 12, 3), D(2026, 12, 4)))
        self.assertEqual(online.period_range("week", fri), (D(2026, 11, 30), D(2026, 12, 7)))     # 월요일 시작
        self.assertEqual(online.period_range("week", D(2026, 11, 30)), (D(2026, 11, 30), D(2026, 12, 7)))   # 월요일 당일
        self.assertEqual(online.period_range("week", D(2026, 12, 6)), (D(2026, 11, 30), D(2026, 12, 7)))    # 일요일
        self.assertEqual(online.period_range("week", fri, 1), (D(2026, 11, 23), D(2026, 11, 30)))
        self.assertEqual(online.period_range("month", fri), (D(2026, 12, 1), D(2027, 1, 1)))      # 해 넘김
        self.assertEqual(online.period_range("month", D(2027, 1, 15), 1), (D(2026, 12, 1), D(2027, 1, 1)))
        self.assertEqual(online.period_range("month", D(2027, 3, 31), 1), (D(2027, 2, 1), D(2027, 3, 1)))
        self.assertEqual(online.period_range("day", D(2027, 1, 1), 1), (D(2026, 12, 31), D(2027, 1, 1)))
        self.assertEqual(online.period_range("day", "2026-12-04"), (D(2026, 12, 4), D(2026, 12, 5)))
        self.assertIsNone(online.period_range("year", fri))
        self.assertIsNone(online.period_range("day", None))

    def test_kst_today(self):
        # 2026-12-03 15:30 UTC = 2026-12-04 00:30 한국 시각
        t = datetime.datetime(2026, 12, 3, 15, 30, tzinfo=datetime.timezone.utc).timestamp()
        self.assertEqual(online.kst_today(t), D(2026, 12, 4))
        self.assertEqual(online.kst_today(t - 3600), D(2026, 12, 3))

    def test_range_text(self):
        self.assertEqual(online.range_text("day", D(2026, 12, 4), D(2026, 12, 5)), "12월 4일")
        self.assertEqual(online.range_text("week", D(2026, 11, 30), D(2026, 12, 7)), "11월 30일(월) ~ 12월 6일(일)")
        self.assertEqual(online.range_text("week", D(2026, 12, 28), D(2027, 1, 4)), "12월 28일(월) ~ 1월 3일(일)")
        self.assertEqual(online.range_text("month", D(2026, 12, 1), D(2027, 1, 1)), "12월")
        self.assertEqual(online.range_text("month", D(2027, 2, 1), D(2027, 3, 1)), "2월")
        self.assertEqual(online.range_text("week", "2026-11-30", "2026-12-07"), "11월 30일(월) ~ 12월 6일(일)")
        for a, b in ((None, D(2026, 12, 5)), (D(2026, 12, 5), D(2026, 12, 5)), ("bad", "2026-12-05")):
            self.assertEqual(online.range_text("day", a, b), "")
        # 모든 주가 월요일에 시작해 일요일에 끝남
        for i in range(60):
            f, t = online.period_range("week", D(2026, 10, 1) + datetime.timedelta(days=i))
            text = online.range_text("week", f, t)
            self.assertTrue(text.split(" ~ ")[0].endswith("(월)") and text.endswith("(일)"), text)

    def test_head_and_buttons(self):
        self.assertEqual(online.period_head("week", 0, D(2026, 11, 30), D(2026, 12, 7)),
                         "이번 주 · 11월 30일(월) ~ 12월 6일(일)")
        self.assertEqual(online.period_head("week", 1, D(2026, 11, 23), D(2026, 11, 30)),
                         "지난주 · 11월 23일(월) ~ 11월 29일(일)")
        self.assertEqual(online.period_head("day", 1, D(2026, 12, 3), D(2026, 12, 4)), "어제 · 12월 3일")
        self.assertEqual(online.period_head("month", 0, None, None), "이번 달")
        self.assertEqual(online.back_button_text("week", 0), "◀ 지난주")
        self.assertEqual(online.back_button_text("week", 1), "이번 주 ▶")
        self.assertEqual(online.back_button_text("day", 0), "◀ 어제")
        self.assertEqual(online.back_button_text("month", 1), "이번 달 ▶")
        self.assertEqual([n for _, n in online.PERIOD_TABS], ["누적", "오늘", "이번 주", "이번 달"])

    def test_numbers(self):
        self.assertEqual(online.presses_text(1234), "1,234번")
        self.assertEqual(online.presses_text(0), "0번")
        self.assertEqual(online.presses_text(1234567), "1,234,567번")
        self.assertEqual(online.presses_text(None), "0번")
        self.assertEqual(online.presses_text(-3), "0번")
        self.assertEqual(online.presses_text("x"), "0번")
        mine = {"day": {"presses": 12}, "week": {"presses": 3400}, "month": {"presses": 56789}}
        self.assertEqual(online.my_periods_text(mine), "오늘 12번 · 이번 주 3,400번 · 이번 달 56,789번")
        self.assertEqual(online.my_periods_text({"day": {"presses": 5}}), "오늘 5번 · 이번 주 0번 · 이번 달 0번")
        self.assertEqual(online.my_periods_text(None), "")
        self.assertEqual(online.my_periods_text({}), "")
        self.assertEqual(online.period_cells({"rank": 2, "nickname": "가", "level": 7, "presses": 1234}),
                         ("2", "가", "Lv. 7", "1,234번"))
        self.assertEqual(online.period_cells({}), ("0", "?", "Lv. 1", "0번"))

    def test_can_view_farm(self):
        """순위 줄을 눌러 농장 보기: 나·친구, 전체 순위(이번 기간) 1~5위 (이슈 #286)"""
        view = online.can_view_farm
        self.assertTrue(view({"rank": 1}, False, False, "all"))
        self.assertTrue(view({"rank": 5}, False, False, "all", "week", 0))
        self.assertFalse(view({"rank": 6}, False, False, "all"))
        self.assertFalse(view({"rank": 1}, False, False, "friends"))          # 친구 순위의 등수는 친구끼리
        self.assertFalse(view({"rank": 1}, False, False, "all", "day", 1))    # 지난 기간은 서버가 보지 않음
        self.assertTrue(view({"rank": 1}, False, False, "all", online.TOTAL, 1))
        self.assertTrue(view({"rank": 40}, True, False, "friends", "day", 1))  # 내 줄·친구 줄은 늘
        self.assertTrue(view({"rank": 40}, False, True, "all"))
        for bad in ({}, {"rank": None}, {"rank": 0}, {"rank": True}, {"rank": "1"}, None):
            self.assertFalse(view(bad, False, False, "all"), bad)


if __name__ == "__main__":
    unittest.main()
