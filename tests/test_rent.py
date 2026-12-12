"""상점 스킨·효과 7일 기간제 (이슈 #159): 농장 'rent' 칸, 사기·연장·영구로 바꾸기, 끝나면 칸에서 빼고 고른 스킨을 기본으로,
정리 규칙·예전 파일·시즌 초기화·해시, 서버 콘텐츠 rent_price, 상점 고르기 상자, 콘텐츠 편집기 칸.
실행:  uv run python -m unittest discover tests"""
import copy
import math
import os
import time
import unittest
from unittest import mock

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from test_window import APP, WindowCase
from test_content_admin import ContentAdminCase  # noqa: E402  (테스트 없는 바탕 클래스: 편집기 칸 확인에만)

from ssalmeok.core import content as C  # noqa: E402
from ssalmeok.core.balance.cosmetics import DEFAULT_SKIN, RENT_DAYS, RENT_PRICE, RENT_SECS, SKIN_BY_ID  # noqa: E402
from ssalmeok.core.farm import (clean_farm, clean_farm_report, look_skin, new_farm, owned_looks,  # noqa: E402
                                season_reset)
from ssalmeok.core.game import Game  # noqa: E402
from ssalmeok.net.sync import record_hash  # noqa: E402
from PySide6.QtWidgets import QLabel  # noqa: E402

from ssalmeok.ui.controller import Controller  # noqa: E402
from ssalmeok.ui.widgets.dialog import choose_box  # noqa: E402
from ssalmeok.view import content_admin as A  # noqa: E402
from ssalmeok.view.cosmetics import (owned_effects, owned_skins, rent_choice, rent_desc, rent_end_note,  # noqa: E402
                                     rent_left_text, rent_tag, skin_state)
from ssalmeok.view.game_log import _buy as buy_text  # noqa: E402
from ssalmeok.view.shop import SHOP_TAB_SECTIONS, tab_items  # noqa: E402

SHOTS = os.environ.get("SSALMEOK_SHOTS")             # 있으면 상점 줄·고르기 상자 그림을 이 폴더에
T0 = 1_800_000_000.5
DAY = 86400


class Clock:
    def __init__(self, t=T0):
        self.t = t

    def __call__(self):
        return self.t


def farm_with(**kw):
    f = new_farm()
    f.update(copy.deepcopy(kw))
    return f


def make(farm=None, t=T0, **kw):
    clock = Clock(t)
    return Game(farm_with(coins=50000, **kw) if farm is None else farm, clock=clock, wall=clock), clock


class RentGameTest(unittest.TestCase):
    def test_rent_writes_until_and_owns(self):
        g, _ = make()
        self.assertEqual(g.rent_price("skin", "pink"), RENT_PRICE)
        self.assertTrue(g.rent("skin", "pink"))
        self.assertEqual(g.farm["coins"], 50000 - RENT_PRICE)
        until = g.farm["rent"]["skin"]["pink"]
        self.assertEqual(until, math.floor(T0) + RENT_SECS)
        self.assertIsInstance(until, int)
        self.assertNotIn("pink", g.farm["skins"])                     # 영구 목록에는 넣지 않음
        self.assertTrue(g.owns("skin", "pink"))
        self.assertTrue(g.rented("skin", "pink"))
        self.assertIn("pink", g.owned_ids("skin"))
        self.assertEqual(g.price_for("skin", "pink"), 1000)           # 영구로도 살 수 있음
        self.assertTrue(g.select_skin("pink"))
        self.assertEqual(g.skin_id(), "pink")

    def test_extend_adds_to_remaining(self):
        g, clock = make()
        g.rent("effect", "snow")
        first = g.farm["rent"]["effect"]["snow"]
        clock.t += 2 * DAY
        self.assertTrue(g.rent("effect", "snow"))
        self.assertEqual(g.farm["rent"]["effect"]["snow"], first + RENT_SECS)
        self.assertAlmostEqual(g.rent_left("effect", "snow"), 12 * DAY - 0.5 + 0.5, delta=1)
        self.assertEqual(g.farm["coins"], 50000 - 2 * RENT_PRICE)

    def test_rent_after_end_starts_now(self):
        g, clock = make(rent={"skin": {"pink": int(T0) - 10}, "effect": {}})
        self.assertFalse(g.owns("skin", "pink"))
        self.assertTrue(g.rent("skin", "pink"))
        self.assertEqual(g.farm["rent"]["skin"]["pink"], math.floor(T0) + RENT_SECS)

    def test_perm_during_rent_clears_mark(self):
        g, _ = make()
        g.rent("skin", "pink")
        coins = g.farm["coins"]
        self.assertTrue(g.buy("skin", "pink"))                        # 영구 값 그대로
        self.assertEqual(g.farm["coins"], coins - 1000)
        self.assertIn("pink", g.farm["skins"])
        self.assertNotIn("pink", g.farm["rent"]["skin"])
        self.assertIsNone(g.rent_price("skin", "pink"))                # 영구로 가진 것은 기간제 없음
        self.assertFalse(g.rent("skin", "pink"))
        self.assertEqual(g.pop_ended_rent(), [])

    def test_not_enough_coins(self):
        g, _ = make(farm_with(coins=RENT_PRICE - 1))
        before = copy.deepcopy(g.farm)
        self.assertFalse(g.rent("skin", "pink"))
        self.assertEqual(g.farm, before)

    def test_not_rentable(self):
        g, _ = make()
        self.assertIsNone(g.rent_price("skin", DEFAULT_SKIN))          # 값 0 인 기본 스킨
        self.assertFalse(g.rent("skin", DEFAULT_SKIN))
        self.assertIsNone(g.rent_price("font", "galmuri"))             # 글꼴은 영구만
        self.assertFalse(g.rent("font", "galmuri"))
        self.assertFalse(g.rent("skin", "no_such_skin"))
        self.assertEqual(g.farm["coins"], 50000)

    def test_end_while_running_resets_skin(self):
        g, clock = make()
        g.rent("skin", "pink")
        g.select_skin("pink")
        g.rent("effect", "snow")
        clock.t += RENT_SECS - 1
        self.assertEqual(g.pop_ended_rent(), [])
        clock.t += 1
        self.assertFalse(g.owns("skin", "pink"))
        self.assertEqual(g.skin_id(), DEFAULT_SKIN)                    # 화면은 바로 기본
        self.assertEqual(g.farm["skin"], "pink")                       # 칸은 pop 때 고침
        self.assertEqual(g.pop_ended_rent(), [("effect", "snow"), ("skin", "pink")])
        self.assertEqual(g.farm["skin"], DEFAULT_SKIN)
        self.assertEqual(g.farm["rent"], {"skin": {}, "effect": {}})
        self.assertEqual(g.pop_ended_rent(), [])
        self.assertIsNone(g.select_skin("pink"))                       # 끝난 스킨은 못 고름

    def test_loaded_ended_rent_is_left_alone(self):
        """켤 때(또는 서버 기록을 받을 때) 이미 끝난 칸은 지우지 않음: 껐다 켠 것만으로 기록이 바뀌지 않게. 화면만 기본"""
        f = farm_with(coins=0, skin="pink", rent={"skin": {"pink": int(T0) - 1}, "effect": {"rain": int(T0) - 1}})
        g, _ = make(clean_farm(f))
        self.assertEqual(g.skin_id(), DEFAULT_SKIN)
        self.assertEqual(g.owned_ids("effect"), [])
        self.assertEqual(g.pop_ended_rent(), [])
        self.assertEqual(g.farm["skin"], "pink")
        self.assertEqual(g.farm["rent"]["skin"], {"pink": int(T0) - 1})
        g2, _ = make(farm_with(coins=0))
        g2.replace(0, clean_farm(copy.deepcopy(f)))
        self.assertEqual(g2.pop_ended_rent(), [])

    def test_replace_watches_new_farm(self):
        g, clock = make()
        later = farm_with(rent={"skin": {}, "effect": {"rain": int(T0) + 60}})
        g.replace(0, clean_farm(later))
        clock.t += 61
        self.assertEqual(g.pop_ended_rent(), [("effect", "rain")])

    def test_full_reset_clears_rent(self):
        """관리자 전체 초기화(이슈 #219): 기간제도 비우고 기본 스킨으로"""
        g, _ = make()
        g.rent("skin", "pink")
        g.select_skin("pink")
        f = season_reset(g.farm, 2)
        self.assertEqual(f["rent"], {"skin": {}, "effect": {}})
        self.assertEqual(f["skin"], "green")


class RentFarmTest(unittest.TestCase):
    def test_new_farm_has_empty_rent(self):
        self.assertEqual(new_farm()["rent"], {"skin": {}, "effect": {}})

    def test_old_file_reads_empty(self):
        old = new_farm()
        del old["rent"]
        farm, problems = clean_farm_report(old)
        self.assertEqual(farm["rent"], {"skin": {}, "effect": {}})
        self.assertEqual(problems, [])

    def test_clean_rules(self):
        cases = [
            ("x", {"skin": {}, "effect": {}}, ["rent"]),
            ({"skin": "x", "effect": None}, {"skin": {}, "effect": {}}, ["rent.skin"]),
            ({"skin": {"pink": 10.9, "neon_x": 5}, "effect": {"snow": 3}, "junk": 1},
             {"skin": {"pink": 10, "neon_x": 5}, "effect": {"snow": 3}}, []),     # 모르는 id·끝난 것도 남김, 정수로
            ({"skin": {"Bad!": 1, "blue": -1, "lemon": "5", "paper": True}}, {"skin": {}, "effect": {}},
             ["rent.skin.Bad!", "rent.skin.blue", "rent.skin.lemon", "rent.skin.paper"]),
        ]
        for raw, want, problems in cases:
            f = new_farm()
            f["rent"] = raw
            farm, got = clean_farm_report(f)
            self.assertEqual(farm["rent"], want, raw)
            self.assertEqual(got, problems, raw)

    def test_permanent_ids_dropped_and_skin_kept(self):
        f = farm_with(skins=["green", "pink"], effects=["snow"], skin="blue",
                      rent={"skin": {"pink": 9, "blue": 5}, "effect": {"snow": 9, "rain": 9}})
        farm, problems = clean_farm_report(f)
        self.assertEqual(farm["rent"], {"skin": {"blue": 5}, "effect": {"rain": 9}})
        self.assertEqual(farm["skin"], "blue")                         # 기간제 칸에 있으면 고른 것 그대로 (끝났어도)
        self.assertEqual(problems, [])
        f = farm_with(skin="blue")                                     # 칸에 없으면 기본
        self.assertEqual(clean_farm(f)["skin"], DEFAULT_SKIN)

    def test_owned_looks_and_look_skin(self):
        f = farm_with(skins=["green"], skin="pink", effects=["rain"],
                      rent={"skin": {"pink": 100}, "effect": {"snow": 100}})
        self.assertEqual(owned_looks(f, "skin"), ["green"])            # now 없음: 영구만 (보유 통계)
        self.assertEqual(owned_looks(f, "skin", 99), ["green", "pink"])
        self.assertEqual(owned_looks(f, "skin", 100), ["green"])       # 끝나는 시각이 되면 끝
        self.assertEqual(owned_looks(f, "effect", 50), ["rain", "snow"])
        self.assertEqual(look_skin(f, 99), "pink")
        self.assertEqual(look_skin(f, 100), DEFAULT_SKIN)
        self.assertEqual(look_skin(f), DEFAULT_SKIN)

    def test_hash_ignores_empty_rent(self):
        f = new_farm()
        old = copy.deepcopy(f)
        del old["rent"]                                                # 항목을 모르는 예전 앱이 올린 기록
        self.assertEqual(record_hash(10, f), record_hash(10, old))
        f["rent"]["skin"]["pink"] = 123
        self.assertNotEqual(record_hash(10, f), record_hash(10, old))


class RentTextTest(unittest.TestCase):
    def test_left_text(self):
        self.assertEqual(rent_left_text(0), "기간 끝남")
        self.assertEqual(rent_left_text(-5), "기간 끝남")
        self.assertEqual(rent_left_text(30), "1분 남음")
        self.assertEqual(rent_left_text(3599), "60분 남음")
        self.assertEqual(rent_left_text(3600), "1시간 남음")
        self.assertEqual(rent_left_text(DAY - 1), "24시간 남음")
        self.assertEqual(rent_left_text(DAY), "1일 남음")
        self.assertEqual(rent_left_text(2 * DAY + 1), "3일 남음")
        self.assertEqual(rent_desc(3 * DAY), "기간제 · 3일 남음")
        self.assertEqual(rent_desc(3 * DAY, "지금 쓰고 있어요"), "기간제 · 3일 남음 · 지금 쓰고 있어요")
        self.assertEqual(rent_tag(10000), f"기간제 {RENT_DAYS}일 10,000코인")
        self.assertEqual(rent_end_note(["벚꽃 분홍"]), "벚꽃 분홍 기간이 끝났어요")
        self.assertEqual(rent_end_note(["벚꽃 분홍", "눈"]), "벚꽃 분홍, 눈 기간이 끝났어요")

    def test_choice_buttons(self):
        title, text, buttons = rent_choice("벚꽃 분홍", 1000, 10000, 0, 5000)
        self.assertEqual(title, "벚꽃 분홍 사기")
        self.assertIn("7일", text)
        self.assertEqual([b[1] for b in buttons], [None, "rent", "perm"])
        self.assertEqual([b[3] for b in buttons], [True, False, True])  # 기간제 값이 모자람
        self.assertEqual(buttons[1][0], f"기간제 {RENT_DAYS}일 · 10,000코인")
        self.assertEqual(buttons[2][0], "영구 · 1,000코인")
        _, text, buttons = rent_choice("눈", 5000, 3000, 2 * DAY, 4000)
        self.assertIn("2일 남음", text)
        self.assertEqual(buttons[1][0], f"{RENT_DAYS}일 연장 · 3,000코인")
        self.assertEqual([b[3] for b in buttons], [True, True, False])

    def test_view_lists_follow_now(self):
        f = farm_with(skins=["green"], rent={"skin": {"pink": 100}, "effect": {"snow": 100}})
        self.assertEqual(skin_state(f, "pink"), "locked")
        self.assertEqual(skin_state(f, "pink", 50), "owned")
        self.assertIn("pink", [s["id"] for s in owned_skins(f, now=50)])
        self.assertNotIn("pink", [s["id"] for s in owned_skins(f, now=100)])
        self.assertEqual([e["id"] for e in owned_effects(f, 50)], ["snow"])
        self.assertEqual(owned_effects(f), [])

    def test_game_log_text(self):
        base = {"item": "skin", "id": "pink", "price": 10000, "cur": "coin", "gems": [0, 0], "coins": [20000, 10000]}
        rent = buy_text(dict(base, term="rent", days=7, until=123))[0]
        perm = buy_text(dict(base, term="perm"))[0]
        self.assertIn("기간제 7일", rent)
        self.assertIn("영구", perm)
        self.assertNotIn("기간제", buy_text(base)[0])                    # 예전 줄은 그대로


class ShopRowsTest(unittest.TestCase):
    def rows(self, g, section):
        return {r["arg"]: r for kind, r in tab_items(g, SHOP_TAB_SECTIONS.index(section), lambda _s: False)
                if kind == "row"}

    def test_rows_show_rent(self):
        g, clock = make(farm_with(coins=3000))
        pink = self.rows(g, "color")["pink"]
        self.assertEqual((pink["act"], pink["rent"], pink["price"]), ("skin", RENT_PRICE, 1000))
        self.assertEqual(pink["tag"], rent_tag(RENT_PRICE))
        self.assertTrue(pink["can_buy"])                               # 영구 값만 있어도 누름
        green = self.rows(g, "color")["green"]
        self.assertIsNone(green["rent"])
        g.farm["coins"] = 20000
        g.rent("skin", "pink")
        g.select_skin("pink")
        clock.t += 3600
        pink = self.rows(g, "color")["pink"]
        self.assertEqual(pink["desc"], rent_desc(RENT_SECS - 3600, "지금 쓰고 있어요"))
        self.assertTrue(pink["desc"].startswith("기간제 · 7일 남음"))
        self.assertEqual(pink["act"], "skin")                          # 또 사면 연장 / 영구
        snow = next(r for r in self.rows(g, "effect").values() if r["arg"] == "snow")
        self.assertEqual(snow["rent"], RENT_PRICE)


class ContentRentPriceTest(unittest.TestCase):
    def test_validate(self):
        data = A.new_data("skin")
        self.assertEqual(data["rent_price"], RENT_PRICE)
        base = C.bundled_item("skin", "blue")["data"]
        clean, errors = C.validate("skin", {k: v for k, v in base.items() if k != "rent_price"})
        self.assertEqual((clean["rent_price"], errors), (RENT_PRICE, []))   # 없으면 기본값
        clean, errors = C.validate("effect", dict(C.bundled_item("effect", "snow")["data"], rent_price=0))
        self.assertEqual((clean["rent_price"], errors), (0, []))
        _, errors = C.validate("skin", dict(base, rent_price=-1))
        self.assertTrue(any("기간제 가격" in e for e in errors))
        _, errors = C.validate("skin", dict(base, rent_price="abc"))
        self.assertTrue(any("기간제 가격" in e for e in errors))
        clean, _ = C.validate("font", C.bundled_item("font", "galmuri")["data"])
        self.assertNotIn("rent_price", clean)                          # 글꼴은 기간제 없음

    def test_rent_price_of(self):
        self.assertEqual(C.rent_price_of("skin", "pink"), RENT_PRICE)
        self.assertIsNone(C.rent_price_of("skin", DEFAULT_SKIN))
        self.assertIsNone(C.rent_price_of("font", "galmuri"))
        self.assertIsNone(C.rent_price_of("skin", "no_such"))

    def test_admin_texts(self):
        self.assertEqual(A.rent_price_text({"price": 1000, "rent_price": 5000}), f"기간제 {RENT_DAYS}일 5,000코인")
        self.assertEqual(A.rent_price_text({"price": 1000, "rent_price": 0}), "기간제 없음")
        form = A.form_from_data("skin", dict(C.bundled_item("skin", "pink")["data"], rent_price=7000))
        self.assertEqual(A.data_from_form("skin", form)["rent_price"], 7000)


class ControllerRentTest(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.game = Game(farm_with(coins=50000), clock=self.clock, wall=self.clock)
        self.settings = {}
        self.ctl = Controller(self.game, self.settings)
        self.got, self.notes = [], []
        self.ctl.changed.connect(self.got.append)
        self.ctl.note.connect(self.notes.append)
        p = mock.patch("ssalmeok.ui.controller.save", return_value=True)
        self.save = p.start()
        self.addCleanup(p.stop)
        self.logged = []
        p = mock.patch.object(self.ctl, "_log", side_effect=lambda kind, data: self.logged.append((kind, data)))
        p.start()
        self.addCleanup(p.stop)

    def test_rent_skin_applies_and_logs(self):
        self.ctl.preview("skin", "pink")
        self.assertTrue(self.ctl.rent("skin", "pink"))
        self.assertEqual(self.game.farm["skin"], "pink")
        self.assertIsNone(self.ctl.pv["skin"])
        self.assertEqual(self.ctl.look_ids()[0], "pink")
        kind, data = self.logged[-1]
        self.assertEqual((kind, data["item"], data["term"], data["days"], data["price"]),
                         ("buy", "skin", "rent", RENT_DAYS, RENT_PRICE))
        self.assertEqual(data["until"], self.game.farm["rent"]["skin"]["pink"])
        self.assertTrue(self.ctl.buy("skin", "pink"))
        self.assertEqual(self.logged[-1][1]["term"], "perm")

    def test_rent_effect_turns_on_and_end_note(self):
        self.assertTrue(self.ctl.rent("effect", "snow"))
        self.assertTrue(self.ctl.effect_on("snow"))
        self.assertTrue(self.ctl.rent("skin", "pink"))
        self.save.reset_mock()
        self.got.clear()
        self.clock.t += RENT_SECS + 1
        self.assertEqual(self.ctl.look_ids()[0], DEFAULT_SKIN)          # 끝나면 화면은 바로 기본
        self.ctl.check_expired()
        self.assertFalse(self.ctl.effect_on("snow"))
        self.assertEqual(self.game.farm["skin"], DEFAULT_SKIN)
        self.assertEqual(self.notes, [rent_end_note([C.get("effect", "snow")["name"], SKIN_BY_ID["pink"]["name"]])])
        self.assertTrue(any("cosmetics" in k for k in self.got))
        self.assertGreaterEqual(self.save.call_count, 1)
        self.ctl.check_expired()                                       # 한 번만
        self.assertEqual(len(self.notes), 1)

    def test_blocked_helper(self):
        with mock.patch.object(self.ctl, "_blocked", return_value=True):
            self.assertFalse(self.ctl.rent("skin", "pink"))
        self.assertEqual(self.game.farm["coins"], 50000)


class ShopWindowRentTest(WindowCase):
    def window(self, **farm):
        f = new_farm()
        f.update(farm)
        self.write_save(0, {"auto_update": False, "walk_normal": False}, f)
        win = self.make_window()
        win.show()
        APP.processEvents()
        return win

    def test_buy_asks_term(self):
        win = self.window(coins=30000)
        win.open_shop()
        shop = win.shop_win
        shop.select_tab(SHOP_TAB_SECTIONS.index("color"))
        asked = []

        def fake_choose(parent, title, text, buttons, escape=None):
            asked.append((title, text, buttons))
            return answer

        with mock.patch("ssalmeok.ui.windows.shop.choose", side_effect=fake_choose):
            answer = None                                              # 취소: 아무것도 안 바뀜
            shop.press_buy("skin", "pink")
            self.assertEqual(win.ctl.game.farm["coins"], 30000)
            answer = "rent"
            shop.press_buy("skin", "pink")
            self.assertEqual(win.ctl.game.farm["coins"], 30000 - RENT_PRICE)
            self.assertTrue(win.ctl.game.rented("skin", "pink"))
            self.assertEqual(win.ctl.game.farm["skin"], "pink")
            APP.processEvents()
            answer = "perm"
            shop.press_buy("skin", "pink")
            self.assertIn("pink", win.ctl.game.farm["skins"])
            self.assertNotIn("pink", win.ctl.game.farm["rent"]["skin"])
            n = len(asked)
            shop.select_tab(SHOP_TAB_SECTIONS.index("font"))
            shop.press_buy("font", "galmuri")                          # 글꼴은 상자 없이 바로
            self.assertEqual(len(asked), n)
        self.assertEqual(asked[0][0], f"{SKIN_BY_ID['pink']['name']} 사기")
        self.assertEqual(asked[1][2][1][3], True)                      # 코인이 되는 쪽 버튼은 누를 수 있음
        self.assertEqual([b[1] for b in asked[1][2]], [None, "rent", "perm"])
        self.assertIn("남음", asked[2][1])                              # 기간 중: 연장 안내


    def test_rows_and_choose_box(self):
        """기간 중인 줄('기간제 · N일 남음')과 고르기 상자를 그림. SSALMEOK_SHOTS=<폴더> 면 159-shop.png·159-choose.png 로 저장"""
        now = int(time.time())
        win = self.window(coins=9000, skin="pink",
                          rent={"skin": {"pink": now + 3 * DAY + 600, "spring": now + 5 * 3600}, "effect": {}})
        win.open_shop()
        shop = win.shop_win
        shop.select_tab(SHOP_TAB_SECTIONS.index("color"))
        APP.processEvents()
        texts = [lb.text() for lb in shop.findChildren(QLabel)]
        self.assertTrue(any(t.startswith("기간제 · 4일 남음") for t in texts), texts)
        self.assertTrue(any(t == rent_tag(RENT_PRICE) for t in texts), texts)
        g = win.ctl.game
        title, text, buttons = rent_choice(SKIN_BY_ID["blue"]["name"], g.price_for("skin", "blue"),
                                           g.rent_price("skin", "blue"), 0, g.farm["coins"])
        box = choose_box(shop, title, text, buttons)
        self.assertEqual([b.isEnabled() for b in box.buttons()], [True, False, True])   # 9,000코인: 기간제 10,000 은 막힘
        box.show()
        APP.processEvents()
        if SHOTS:
            os.makedirs(SHOTS, exist_ok=True)
            shop.grab().save(os.path.join(SHOTS, "159-shop.png"))
            box.grab().save(os.path.join(SHOTS, "159-choose.png"))
        box.close()


class EditorRentFieldTest(ContentAdminCase):
    """콘텐츠 관리 편집기의 '기간제 가격' 칸 (스킨·효과만)"""

    def test_field(self):
        win, cw = self.open_content()
        self.tab(cw, "skin")
        cw.new_item()
        ed = cw.editor
        self.assertIn("rent_price", ed.fields)
        self.assertEqual(ed.fields["rent_price"].text(), f"{RENT_PRICE}")
        ed.fields["rent_price"].setText("abc")
        APP.processEvents()
        self.assertTrue(any("기간제 가격" in p for p in ed.problems), ed.problems)
        ed.fields["rent_price"].setText("5,000")
        APP.processEvents()
        self.assertFalse(any("기간제 가격" in p for p in ed.problems), ed.problems)
        self.assertEqual(A.data_from_form("skin", ed.form)["rent_price"], 5000)
        self.shot(cw, "content_editor_rent")
        self.assertNotIn("rent_price", A.form_from_data("font", A.new_data("font")))   # 글꼴은 영구만


if __name__ == "__main__":
    unittest.main()