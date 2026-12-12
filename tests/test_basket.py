"""바구니 테스트 (이슈 #31, docs/plans/2026-12-06-바구니.md 3.8).
규칙(Game·농장 정리·동기화 해시·view)은 Qt 없이, controller·창·상점 줄·작물 카드는 offscreen 창으로 확인합니다.
환경 변수 SSALMEOK_SHOTS 에 폴더를 주면 바구니 창 그림을 basket_window.png 로 저장합니다 (예: .ai).
실행:  uv run python -m unittest discover tests -p test_basket.py"""
import copy
import os
import unittest
from unittest import mock

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from test_game import Clock, FakeRng
from test_window import APP, WindowCase

from PySide6.QtWidgets import QLabel  # noqa: E402

import ssalmeok.storage.save as store  # noqa: E402
from ssalmeok.core import content  # noqa: E402
from ssalmeok.core.balance.basket import BASKET_MAX, BASKET_PRICES, BASKET_START, BASKET_STEP  # noqa: E402
from ssalmeok.core.balance.crops import CROPS  # noqa: E402
from ssalmeok.core.farm import (clean_farm, clean_farm_report, new_basket, new_crop, new_farm,  # noqa: E402
                                season_reset)
from ssalmeok.core.game import Game  # noqa: E402
from ssalmeok.net import sync as S  # noqa: E402
from ssalmeok.ui.controller import Controller  # noqa: E402
from ssalmeok.ui.widgets import tips  # noqa: E402
from ssalmeok.ui.widgets.pixel_button import PixelButton  # noqa: E402
from ssalmeok.view import basket as V  # noqa: E402
from ssalmeok.view.shop import SHOP_TAB_SECTIONS, tab_items  # noqa: E402

FEATURE = SHOP_TAB_SECTIONS.index("feature")
_patches = []


def setUpModule():
    """이 파일 동안은 저장 위치를 통째로 임시 폴더로 (test_window 와 같음)"""
    d = os.path.join(test_window._TMP.name, "쌀먹")
    _patches[:] = [mock.patch.object(store, "SAVE_DIR", d), mock.patch.object(store, "SAVE_PATH", os.path.join(d, "data.json"))]
    for p in _patches:
        p.start()
    if os.environ.get("SSALMEOK_SHOTS"):            # 그림에 한글이 보이게 내장 글꼴을 먼저 등록
        from ssalmeok.ui.theme.style import register_fonts
        register_fonts()


def tearDownModule():
    for p in _patches:
        p.stop()


def make(rates=None, auto=False, crops=None, basket=None, **farm):
    f = new_farm()
    f.update(farm, auto=auto)
    f["crops"] = crops if crops is not None else [new_crop("데이지"), new_crop("쌀")]   # 데이지 + 산 쌀 (레벨디자인 v2)
    if "field" not in farm:
        f["field"] = [st["id"] for st in f["crops"]][:6]           # 가진 작물을 모두 밭에 (이슈 #217)
    if basket is not None:
        f["basket"] = basket
    g = Game(f, clock=Clock(), rng=FakeRng(0.99))
    if rates:
        g.set_rates(rates)
    return g


def ripe(g, name):
    st = g.crop_state(name)
    st["stage"], st["progress"] = 3, 0.0
    return st


def fill(g, k, name="데이지", level=1):
    """바구니에 name Lv level 을 k 개 넣음 (값은 표 그대로)"""
    e = g.farm["basket"]["crops"].setdefault(name, {"n": {}, "coins": 0})
    e["n"][str(level)] = e["n"].get(str(level), 0) + k
    e["coins"] += 10 * k


# ---------- Game 규칙 ----------
class HarvestTest(unittest.TestCase):
    def test_harvest_goes_to_basket(self):
        g = make()
        ripe(g, "데이지")
        self.assertEqual(g.harvest("데이지"), 4)
        self.assertEqual(g.farm["coins"], 0)                          # 코인은 팔 때
        self.assertEqual(g.farm["basket"]["crops"], {"데이지": {"n": {"1": 1}, "coins": 4}})
        self.assertEqual((g.basket_used(), g.basket_cap(), g.basket_free(), g.basket_value()), (1, 100, 99, 4))
        self.assertEqual(g.crop_state("데이지")["stage"], 0)

    def test_value_fixed_at_harvest(self):
        """레벨을 올려도 이미 담긴 값은 그대로, 새로 담는 것만 새 레벨 값"""
        g = make(coins=10 ** 6)
        ripe(g, "쌀")
        g.harvest("쌀")                                                # Lv1 19
        self.assertTrue(g.buy("level", "쌀"))
        self.assertEqual(g.farm["basket"]["crops"]["쌀"], {"n": {"1": 1}, "coins": 19})
        ripe(g, "쌀")
        self.assertEqual(g.harvest("쌀"), 20)                         # Lv2 20
        self.assertEqual(g.farm["basket"]["crops"]["쌀"], {"n": {"1": 1, "2": 1}, "coins": 39})

    def test_rates_at_harvest(self):
        for rate, want in ((1, 4), (2, 8), (0.25, 1)):
            g = make({"coin": rate})
            ripe(g, "데이지")
            self.assertEqual(g.harvest("데이지"), want, rate)
            g.set_rates({"coin": 5})                                   # 팔 때의 배율은 상관없음 (D3)
            self.assertEqual(g.sell("데이지"), want)
            self.assertEqual(g.farm["coins"], want)

    def test_fraction_per_crop(self):
        """소수점 아래는 작물마다 따로 모아서 판매 합이 '표 값 x 배율 x 개수' 의 내림과 같음"""
        for rate in (0.15, 0.5, 1.5, 2):
            g = make({"coin": rate})
            for _ in range(7):
                ripe(g, "데이지")
                g.harvest("데이지")
                ripe(g, "쌀")
                g.harvest("쌀")
            got = g.farm["basket"]["crops"]
            self.assertEqual(got["데이지"]["coins"], int(4 * rate * 7 + 1e-9), rate)
            self.assertEqual(got["쌀"]["coins"], int(19 * rate * 7 + 1e-9), rate)

    def test_full_blocks_manual_harvest(self):
        g = make()
        fill(g, BASKET_START)
        ripe(g, "데이지")
        self.assertEqual(g.harvest("데이지"), "full")
        self.assertEqual(g.crop_state("데이지")["stage"], 3)        # 다 자란 채 그대로
        self.assertEqual(g.basket_used(), BASKET_START)
        g.sell("데이지")
        self.assertEqual(g.harvest("데이지"), 4)

    def test_overfull_basket_kept(self):
        """담긴 수가 칸보다 많은 기록도 지우지 않고, 수확만 막힘"""
        g = make(basket={"cap": 100, "crops": {"쌀": {"n": {"1": 150}, "coins": 3000}}})
        self.assertEqual((g.basket_used(), g.basket_free()), (150, 0))
        ripe(g, "데이지")
        self.assertEqual(g.harvest("데이지"), "full")

    def test_auto_harvest_stops_when_full(self):
        g = make(auto=True)
        fill(g, BASKET_START - 1)
        self.assertEqual(g.count_presses(300), 1)                     # 데이지 하나만 담김 -> 꽉 참
        self.assertEqual(g.basket_free(), 0)
        self.assertEqual(g.count_presses(600), 0)                     # 쌀(450)도 다 자랐지만 못 담음
        self.assertEqual([st["stage"] for st in g.crops()], [3, 3])
        self.assertEqual(g.crop_state("데이지")["progress"], 0.0)    # 다 자란 채 멈춤 (자라지 않음)
        g.sell("데이지")
        self.assertEqual(g.count_presses(1), 2)                       # 판 뒤 다음 키 입력에서 둘 다 담김
        self.assertEqual(g.auto_count, {"데이지": 2, "쌀": 1})

    def test_unknown_crop_not_harvested(self):
        g = make(crops=[new_crop("데이지"), {"id": "구스베리", "level": 3, "stage": 3, "progress": 0.0}])
        self.assertIsNone(g.harvest("구스베리"))


class GrowManyTest(unittest.TestCase):
    """같이 치는 기기에서 온 입력(_grow_many)이 grow(1) 을 n 번 한 것과 같은지 (남은 칸 0 / 1 / 몇 개 / 충분)"""

    def farm(self):
        crops = [dict(new_crop("데이지"), stage=3), dict(new_crop("쌀"), stage=1, progress=40.0, level=3),
                 dict(new_crop("호두"), stage=2, progress=100.0, level=2)]
        return dict(new_farm(), auto=True, crops=crops, coins=0, field=["데이지", "쌀", "호두"])

    @staticmethod
    def state(g):
        crops = [(st["id"], st["level"], st["stage"], round(st["progress"], 6)) for st in g.farm["crops"]]
        return crops, g.farm["basket"], dict(g.auto_count)

    def check(self, free, n, rates=None, boost=None):
        a, b = Game(self.farm(), clock=Clock()), Game(self.farm(), clock=Clock())
        for g in (a, b):
            fill(g, BASKET_START - free, "별", 1)
            if rates:
                g.set_rates(rates)
            if boost:
                g.start_boost(boost)
        out = a.remote_input(n, 0)
        stored = 0
        for _ in range(n):
            stored += b.count_presses(1)
        self.assertEqual(self.state(a), self.state(b), (free, n, rates, boost))
        self.assertEqual(out["harvested"], stored)
        return out

    def test_same_as_grow_one_by_one(self):
        for free in (0, 1, 3, 7, 100):
            for n in (1, 299, 1000, 2500):
                self.check(free, n)
        self.check(5, 3000, {"grow": 1.5, "coin": 0.3})
        self.check(4, 2000, {"coin": 2}, "b2")
        self.check(100, 3000, {"grow": 0.7})

    def test_full_basket_takes_nothing(self):
        out = self.check(0, 5000)
        self.assertEqual(out["harvested"], 0)

    def test_big_input_is_fast(self):
        a = Game(self.farm(), clock=Clock())
        out = a.remote_input(1_000_000, 0)
        self.assertEqual(out["harvested"], BASKET_START)               # 칸만큼만
        self.assertEqual(a.basket_free(), 0)
        self.assertTrue(all(st["stage"] == 3 for st in a.crops()))


class SellAndExpandTest(unittest.TestCase):
    def test_sell_all_of_one_crop(self):
        g = make(basket={"cap": 100, "crops": {"딸기": {"n": {"5": 1, "4": 4, "3": 2}, "coins": 5989},
                                               "쌀": {"n": {"1": 2}, "coins": 40}}})
        self.assertEqual(g.sell("딸기"), 5989)
        self.assertEqual(g.farm["coins"], 5989)
        self.assertEqual(list(g.farm["basket"]["crops"]), ["쌀"])
        self.assertIsNone(g.sell("딸기"))
        self.assertIsNone(g.sell("없는작물"))

    def test_sell_unknown_crop(self):
        """표에 없는 작물(서버 콘텐츠를 못 받음)도 값이 적혀 있어 팔 수 있음"""
        g = make(basket={"cap": 100, "crops": {"구스베리": {"n": {"7": 3}, "coins": 999}}})
        self.assertEqual(g.sell("구스베리"), 999)

    def test_price_table(self):
        self.assertEqual(len(BASKET_PRICES), 19)
        self.assertEqual(sum(BASKET_PRICES), 758_300)                  # 레벨디자인 v3
        g = make(coins=sum(BASKET_PRICES))
        seen = []
        while g.price_for("basket") is not None:
            seen.append((g.basket_cap(), g.price_for("basket")))
            self.assertTrue(g.buy("basket"))
        self.assertEqual(seen[0], (100, 1100))
        self.assertEqual(seen[-1], (1900, 78_000))
        self.assertEqual((g.basket_cap(), g.farm["coins"]), (BASKET_MAX, 0))
        self.assertFalse(g.buy("basket"))                             # 최대

    def test_not_enough_coins(self):
        g = make(coins=999)
        self.assertFalse(g.buy("basket"))
        self.assertEqual((g.basket_cap(), g.farm["coins"]), (100, 999))


# ---------- 저장 형식 ----------
class CleanFarmTest(unittest.TestCase):
    def read(self, basket):
        f = new_farm()
        f["basket"] = basket
        return clean_farm_report(f)

    def test_old_file_without_basket(self):
        f = new_farm()
        del f["basket"]
        farm, problems = clean_farm_report(f)
        self.assertEqual((farm["basket"], problems), (new_basket(), []))
        g = Game({"coins": 5, "crops": [new_crop("데이지")]})          # 손으로 만든 농장도 깨지지 않음
        self.assertEqual(g.farm["basket"], new_basket())

    def test_good_basket_kept(self):
        b = {"cap": 300, "crops": {"딸기": {"n": {"5": 1, "4": 4}, "coins": 4363}, "구스베리": {"n": {"2": 1}, "coins": 9}}}
        farm, problems = self.read(copy.deepcopy(b))
        self.assertEqual((farm["basket"], problems), (b, []))         # 표에 없는 작물도 남김

    def test_not_a_dict(self):
        for bad in ([], "x", 5):
            farm, problems = self.read(bad)
            self.assertEqual((farm["basket"], problems), (new_basket(), ["basket"]))

    def test_cap(self):
        for cap, want in ((100, 100), (2000, 2000), (250, 200), (5000, 2000), (50, 100), ("300", 100), (True, 100),
                          (300.0, 300), (float("nan"), 100), (float("inf"), 100), (-100, 100)):
            farm, problems = self.read({"cap": cap, "crops": {}})
            self.assertEqual(farm["basket"]["cap"], want, cap)
            self.assertEqual(problems, [] if cap in (100, 2000, 300.0) else ["basket.cap"], cap)

    def test_crops_entries(self):
        b = {"cap": 100, "crops": {
            "쌀": {"n": {"1": 2, "x": 1, "0": 3, "1000": 1, "3": -1, "4": 1.5}, "coins": 40},     # 이상한 칸만 뺌
            "데이지": {"n": {"1": 1}, "coins": -1},                     # 값이 이상하면 그 작물을 뺌
            "호두": {"n": [1], "coins": 5},
            "밤": {"n": {"1": 0}, "coins": 0},                          # 담긴 것 없음: 조용히 뺌
            "  ": {"n": {"1": 1}, "coins": 1},
            "긴" * 41: {"n": {"1": 1}, "coins": 1},
            "딸기": {"n": {"2": 1}, "coins": 862, "extra": 1}}}         # 모르는 칸은 조용히 뺌
        farm, problems = self.read(b)
        self.assertEqual(farm["basket"]["crops"], {"쌀": {"n": {"1": 2}, "coins": 40},
                                                   "딸기": {"n": {"2": 1}, "coins": 862}})
        self.assertEqual(sorted(problems), sorted(["basket.쌀", "basket.데이지", "basket.호두", "basket.crops",
                                                   "basket.crops"]))
        farm, problems = self.read({"cap": 100, "crops": []})
        self.assertEqual((farm["basket"]["crops"], problems), ({}, ["basket.crops"]))

    def test_insane_total(self):
        farm, problems = self.read({"cap": 300, "crops": {"쌀": {"n": {"1": BASKET_MAX * 10 + 1}, "coins": 1}}})
        self.assertEqual((farm["basket"], problems), ({"cap": 300, "crops": {}}, ["basket"]))

    def test_overfull_not_dropped(self):
        b = {"cap": 100, "crops": {"쌀": {"n": {"1": 150}, "coins": 3000}}}
        self.assertEqual(self.read(copy.deepcopy(b)), (dict(new_farm(), basket=b), []))

    def test_strict(self):
        f = new_farm()
        f["basket"] = {"cap": 150, "crops": {}}
        with self.assertRaises(ValueError):
            clean_farm(f, strict=True)
        f["basket"] = {"cap": 200, "crops": {"쌀": {"n": {"1": 1}, "coins": 20}}}
        self.assertEqual(clean_farm(f, strict=True)["basket"], f["basket"])

    def test_season_reset_clears_basket_and_cap(self):
        f = new_farm()
        f["basket"] = {"cap": 700, "crops": {"쌀": {"n": {"1": 1}, "coins": 20}}}
        self.assertEqual(season_reset(f, 2)["basket"], new_basket())  # D4: 내용·칸 모두 처음으로

    def test_record_hash(self):
        """빈 바구니는 해시에서 빠져 예전 앱이 만든 해시와 같고, 내용이 있거나 칸을 늘렸으면 달라짐"""
        f = new_farm()
        old = copy.deepcopy(f)
        del old["basket"]
        self.assertEqual(S.record_hash(10, f), S.record_hash(10, old))
        filled = copy.deepcopy(f)
        filled["basket"]["crops"]["쌀"] = {"n": {"1": 1}, "coins": 20}
        self.assertNotEqual(S.record_hash(10, filled), S.record_hash(10, f))
        wider = copy.deepcopy(f)
        wider["basket"]["cap"] = 200
        self.assertNotEqual(S.record_hash(10, wider), S.record_hash(10, f))
        moved = {"cap": 100, "crops": {"쌀": {"n": {"2": 1, "1": 1}, "coins": 41}}}
        same = {"crops": {"쌀": {"coins": 41, "n": {"1": 1, "2": 1}}}, "cap": 100.0}
        self.assertEqual(S.record_hash(1, dict(f, basket=moved)), S.record_hash(1, dict(f, basket=same)))


# ---------- 화면 글자 (view/basket.py) ----------
class ViewTest(unittest.TestCase):
    def test_header_and_stage(self):
        g = make()
        fill(g, 30)
        self.assertEqual(V.basket_header(g), "30/100")
        cases = ((0, "empty"), (29, "empty"), (30, "empty"), (49, "empty"), (50, "half"), (59, "half"), (60, "half"),
                 (99, "half"), (100, "full"), (130, "full"))
        for used, want in cases:
            self.assertEqual(V.basket_stage(used, 100), want, used)
        self.assertEqual(V.basket_stage(999, 2000), "empty")
        self.assertEqual(V.basket_image("half"), "sack_half_64px")

    def test_rows_texts(self):
        g = make(crops=[new_crop("데이지"), new_crop("쌀"), dict(new_crop("딸기"), level=5)],
                 basket={"cap": 100, "crops": {"딸기": {"n": {"5": 1, "4": 4, "3": 2}, "coins": 5989}}})
        rows = {r["name"]: r for r in V.basket_rows(g)}
        self.assertEqual([r["name"] for r in V.basket_rows(g)], [c["name"] for c in CROPS])   # 표 순서로 모두
        s = rows["딸기"]
        self.assertEqual(s["top"], "딸기  Lv5  513코인")
        self.assertEqual(s["sell"], "판매 시 5,989")
        self.assertEqual(s["detail"], "Lv5 1개, Lv4 4개, Lv3 2개 소지중")
        self.assertTrue(s["can_sell"] and s["owned"] and not s["locked"])
        self.assertEqual((rows["쌀"]["sell"], rows["쌀"]["detail"], rows["쌀"]["can_sell"]), ("판매 시 0", "담긴 작물이 없어요",
                                                                                          False))
        self.assertEqual(rows["호두"]["top"], "호두  -  잠김")
        self.assertTrue(rows["호두"]["locked"] and not rows["호두"]["can_sell"])
        g.set_rates({"coin": 2})
        self.assertEqual(V.basket_rows(g)[0]["top"], "데이지  Lv1  8코인")      # 카드와 같은 값 (배율 포함, D7)

    def test_hidden_and_unknown(self):
        hidden = "호두"
        g = make(basket={"cap": 100, "crops": {"구스베리": {"n": {"2": 3}, "coins": 77}}})
        with mock.patch.dict(next(c for c in CROPS if c["name"] == hidden), {"hidden": True}):
            names = [r["name"] for r in V.basket_rows(g)]
            self.assertNotIn(hidden, names)                             # 숨긴 작물: 없으면 안 보임
            g.farm["basket"]["crops"][hidden] = {"n": {"1": 1}, "coins": 150}
            self.assertIn(hidden, [r["name"] for r in V.basket_rows(g)])     # 바구니에 있으면 보임
        last = V.basket_rows(g)[-1]
        self.assertEqual((last["name"], last["crop"], last["top"], last["unknown"], last["can_sell"]),
                         ("구스베리", None, "구스베리", True, True))           # 표에 없는 작물은 맨 아래, 팔 수 있음
        self.assertNotEqual(V.rows_sig(V.basket_rows(g)), V.rows_sig(V.basket_rows(make())))

    def test_small_texts(self):
        self.assertEqual(V.level_text({"1": 3, "12": 1, "2": 0}), "Lv12 1개, Lv1 3개 소지중")
        self.assertEqual(V.harvest_tip(915, False), "수확하면 바구니에 1개 (915코인)")
        self.assertEqual(V.harvest_tip(915, True), V.FULL_NOTE)
        self.assertEqual(V.sold_text("딸기", 5989), "딸기를 팔아 5,989코인을 받았어요")
        self.assertEqual(V.sold_text("쌀", 20), "쌀을 팔아 20코인을 받았어요")
        self.assertEqual(V.sold_all_text(6289), "모두 팔아 6,289코인을 받았어요")
        self.assertEqual(V.head_note(100, 100, "x"), V.FULL_HEAD)
        self.assertEqual((V.head_note(3, 100, "x"), V.head_note(3, 100), V.head_note(0, 100)), ("x", V.SELL_HINT, V.EMPTY_HEAD))
        self.assertEqual(V.sell_all_tip(36, 6289), "담긴 작물 36개를 모두 팔아요 (6,289코인)")
        self.assertEqual(V.sell_all_tip(0, 0), "바구니에 담긴 것이 없어요")

    def test_shop_feature_row(self):
        g = make(coins=1100)
        rows = {r["key"]: r for kind, r in tab_items(g, FEATURE, lambda _sid: False) if kind == "row"}
        r = rows[("basket", None)]
        self.assertEqual((r["name"], r["desc"], r["price"], r["can_buy"], r["cur"]),
                         ("바구니 확장", "바구니를 확장합니다.(100칸→200칸)", 1100, True, "coin"))
        g.farm["basket"]["cap"] = BASKET_MAX
        r = {r["key"]: r for kind, r in tab_items(g, FEATURE, lambda _sid: False) if kind == "row"}[("basket", None)]
        self.assertEqual((r["note"], r["price"]), ("최대", None))


# ---------- controller ----------
class ControllerTest(unittest.TestCase):
    def setUp(self):
        f = new_farm()
        f["coins"] = 5000
        self.game = Game(f, clock=Clock(), rng=FakeRng(0.99))
        self.ctl = Controller(self.game, {})
        self.got, self.notes, self.blocks = [], [], []
        self.ctl.changed.connect(self.got.append)
        self.ctl.note.connect(self.notes.append)
        self.ctl.blocked.connect(self.blocks.append)
        p = mock.patch("ssalmeok.ui.controller.save", return_value=True)
        self.save = p.start()
        self.addCleanup(p.stop)

    def test_harvest_full_sends_note(self):
        fill(self.game, BASKET_START)
        ripe(self.game, "데이지")
        self.assertEqual(self.ctl.harvest("데이지"), "full")
        self.assertEqual((self.got, self.notes), ([], [V.FULL_NOTE]))

    def test_sell(self):
        ripe(self.game, "데이지")
        self.assertTrue(self.ctl.harvest("데이지"))
        self.got.clear()
        self.assertEqual(self.ctl.sell("데이지"), 4)
        self.assertEqual(self.got, [frozenset({"money"})])
        self.assertEqual(self.save.call_count, 1)
        self.assertEqual(self.game.farm["coins"], 5004)
        self.assertIsNone(self.ctl.sell("데이지"))

    def test_sell_all(self):
        farm = self.ctl.game.farm
        farm["basket"]["crops"] = {"데이지": {"n": {"1": 2}, "coins": 20}, "구스베리": {"n": {"7": 3}, "coins": 999}}
        coins0 = farm["coins"]
        seen = []
        self.ctl.changed.connect(seen.append)
        self.assertEqual(self.ctl.sell_all(), 1019)
        self.assertEqual((farm["coins"], farm["basket"]["crops"]), (coins0 + 1019, {}))
        self.assertEqual(len(seen), 1)                                     # 알림은 한 번
        self.assertIsNone(self.ctl.sell_all())                             # 팔 것이 없음
        farm["basket"]["crops"] = {"데이지": {"n": {"1": 2}, "coins": 20}}
        self.ctl.guard = lambda: "같이 치는 중"
        self.assertIsNone(self.ctl.sell_all())
        self.assertEqual(self.ctl.game.basket_used(), 2)

    def test_helper_cannot_sell(self):
        fill(self.game, 3)
        self.ctl.guard = lambda: "같이 치는 중"
        self.assertIsNone(self.ctl.sell("데이지"))
        self.assertEqual(self.blocks, ["같이 치는 중"])
        self.assertEqual(self.game.basket_used(), 3)

    def test_buy_basket(self):
        self.assertTrue(self.ctl.buy("basket"))
        self.assertEqual(self.got, [frozenset({"money"})])
        self.assertEqual((self.game.basket_cap(), self.game.farm["coins"]), (200, 3900))

    def test_mirror_and_remote_input(self):
        """같이 치는 기기는 서버 기록의 바구니를 그대로 보고, 주 기기는 받은 입력을 바구니에 담음"""
        server = new_farm()
        server["basket"] = {"cap": 300, "crops": {"쌀": {"n": {"2": 5}, "coins": 105}}}
        self.ctl.apply_mirror(1000, copy.deepcopy(server))
        self.assertEqual(self.game.farm["basket"], server["basket"])
        self.game.farm["auto"] = True
        res = self.ctl.remote_input(300, 0)
        self.assertEqual(res["harvested"], 1)
        self.assertEqual(self.game.farm["basket"]["crops"]["데이지"], {"n": {"1": 1}, "coins": 4})

    def test_debug_fill_and_empty(self):
        self.assertEqual(self.ctl.debug_fill_basket(), BASKET_START)
        self.assertEqual((self.game.basket_free(), self.game.farm.get("dev")), (0, "debug"))
        self.ctl.debug_empty_basket()
        self.assertEqual(self.game.basket_used(), 0)


# ---------- 창 (offscreen) ----------
class BasketWindowTest(WindowCase):
    def window(self, **farm_over):
        farm = new_farm()
        farm.update(farm_over)
        self.write_save(0, {"auto_update": False, "walk_normal": False, "walk_mini": False}, farm)
        win = self.make_window()
        win.show()
        APP.processEvents()
        return win

    def tearDown(self):
        tips.hide_all()
        super().tearDown()

    def open(self, win):
        win.run_menu("basket")                                         # 대메뉴 > 바구니
        APP.processEvents()
        w = win.basket_win
        self.assertTrue(w is not None and w.isVisible())
        return w

    def test_window(self):
        crops = [dict(new_crop("데이지"), level=3), new_crop("쌀"), dict(new_crop("딸기"), level=5)]
        basket = {"cap": 100, "crops": {"딸기": {"n": {"5": 1, "4": 4, "3": 2}, "coins": 5989},
                                        "데이지": {"n": {"3": 20, "2": 9}, "coins": 300}}}
        win = self.window(crops=crops, basket=basket, coins=1234)
        w = self.open(win)
        self.assertEqual(w.count_lbl.text(), "36/100")
        self.assertEqual(w._stage, "empty")
        self.assertEqual(list(w._rows), [c["name"] for c in content.items("crop")])
        row = w._rows["딸기"]
        self.assertEqual((row.top_lbl.text(), row.sell_lbl.text()), ("딸기  Lv5  513코인", "판매 시 5,989"))
        self.assertGreater(w.scroll.verticalScrollBar().maximum(), 0)   # 휠로 스크롤
        # 줄에는 판매 버튼이 없고 (일괄 판매만, 이슈 #166), 레벨별 개수는 늘 보임
        self.assertFalse(hasattr(row, "sell_btn"))
        self.assertTrue(row.detail.isVisible() and row.sell_box.isVisible())
        self.assertEqual(row.detail.text(), "Lv5 1개, Lv4 4개, Lv3 2개 소지중")
        self.assertEqual(row.property("has"), "true")
        empty = w._rows["쌀"]                                            # 담긴 것 없음: 위 줄만
        self.assertFalse(empty.detail.isVisible() or empty.sell_box.isVisible())
        self.assertEqual(empty.property("has"), "false")
        self.assertIsInstance(w.sell_btn, PixelButton)
        self.assertFalse(w.sell_btn.dimmed)
        self.assertEqual(w.note_lbl.text(), V.SELL_HINT)
        self.write_shot(w)
        # [판매]: 담긴 작물을 모두 팖
        w.sell_btn.click()
        APP.processEvents()
        self.assertEqual(win.game.farm["coins"], 1234 + 5989 + 300)
        self.assertEqual(win.game.farm["basket"]["crops"], {})
        self.assertEqual(w.count_lbl.text(), "0/100")
        self.assertEqual(w.coin_box.label.text().replace(",", ""), str(1234 + 5989 + 300))
        self.assertEqual(w.note_lbl.text(), "모두 팔아 6,289코인을 받았어요")
        self.assertTrue(w.sell_btn.dimmed)
        self.assertFalse(w._rows["딸기"].detail.isVisible())
        # 비어 있을 때 [판매]: 아무 일 없음
        w.sell_btn.click()
        APP.processEvents()
        self.assertEqual(win.game.farm["coins"], 1234 + 5989 + 300)

    def test_empty_basket(self):
        win = self.window()
        w = self.open(win)
        self.assertTrue(w.sell_btn.dimmed)
        self.assertEqual(w.note_lbl.text(), V.EMPTY_HEAD)
        self.assertIsNone(w.sell_all())

    def write_shot(self, w):
        folder = os.environ.get("SSALMEOK_SHOTS")
        if folder:
            os.makedirs(folder, exist_ok=True)
            w.grab().save(os.path.join(folder, "basket_window.png"))

    def test_helper_blocked(self):
        win = self.window(basket={"cap": 100, "crops": {"데이지": {"n": {"1": 2}, "coins": 20}}})
        w = self.open(win)
        seen = []
        win.ctl.guard = lambda: "같이 치는 중"
        win.ctl.blocked.connect(seen.append)
        w.sell_btn.click()
        APP.processEvents()
        self.assertEqual(seen, ["같이 치는 중"])
        self.assertEqual(win.game.basket_used(), 2)

    def test_harvest_updates_header_and_cards(self):
        win = self.window(coins=0)
        w = self.open(win)
        card = win.strip.cards[0]
        ripe(win.game, "데이지")
        win.refresh_all()
        self.assertEqual(card.btn.text(), "수확")                       # '수확 +10' 이 아님
        self.assertEqual(card.btn.toolTip(), "수확하면 바구니에 1개 (4코인)")
        card.btn.click()
        APP.processEvents()
        self.assertEqual(w.count_lbl.text(), "1/100")
        self.assertEqual(win.game.farm["coins"], 0)

    def test_full_card_note(self):
        win = self.window(basket={"cap": 100, "crops": {"쌀": {"n": {"1": 100}, "coins": 2000}}})
        ripe(win.game, "데이지")
        win.refresh_all()
        card = win.strip.cards[0]
        self.assertEqual(card.btn.toolTip(), V.FULL_NOTE)
        self.assertEqual(card.btn.text(), "수확")                       # 버튼은 그대로 (눌렀을 때 안내가 떠야 함)
        card.btn.click()
        APP.processEvents()
        self.assertTrue(tips._tip is not None and tips._tip.isVisible())
        self.assertEqual(tips._tip.text(), V.FULL_NOTE)
        self.assertEqual(win.game.crop_state("데이지")["stage"], 3)
        w = self.open(win)
        self.assertEqual(w._stage, "full")
        self.assertIn("꽉 찼어요", w.note_lbl.text())

    def test_shop_expand_updates_basket(self):
        win = self.window(coins=5000)
        w = self.open(win)
        self.assertTrue(win.ctl.buy("basket"))
        APP.processEvents()
        self.assertEqual(w.count_lbl.text(), "0/200")


if __name__ == "__main__":
    unittest.main()
