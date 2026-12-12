"""밭 6칸 테스트 (이슈 #217).
규칙(Game·농장 정리·동기화 해시·view)은 Qt 없이, controller·기본/미니 화면·바구니 창 체크 칸은 offscreen 창으로 확인합니다.
환경 변수 SSALMEOK_SHOTS 에 폴더를 주면 바구니 창·기본·미니 화면 그림을 field_*.png 로 저장합니다 (예: .ai).
실행:  uv run python -m unittest discover tests -p test_field.py"""
import copy
import os
import unittest
from unittest import mock

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from test_game import Clock, FakeRng
from test_window import APP, WindowCase

from PySide6.QtCore import QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QWheelEvent  # noqa: E402

import ssalmeok.storage.save as store  # noqa: E402
from ssalmeok.core.balance.crops import CROPS  # noqa: E402
from ssalmeok.core.farm import FIELD_MAX, clean_farm, clean_farm_report, default_field, new_crop, new_farm  # noqa: E402
from ssalmeok.core.game import Game  # noqa: E402
from ssalmeok.net import sync as S  # noqa: E402
from ssalmeok.ui.controller import Controller  # noqa: E402
from ssalmeok.ui.widgets import tips  # noqa: E402
from ssalmeok.view import basket as V  # noqa: E402

NAMES = [c["name"] for c in CROPS[:9]]      # 데이지, 쌀, 보리, 감자, 고구마, 옥수수, 콩, 당근, 무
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


def farm_of(names, field=None, **kw):
    """names 작물을 가진 농장 (field 를 안 주면 밭 칸을 빼서 기본값으로)"""
    f = new_farm()
    f["crops"] = [new_crop(n) for n in names]
    f.pop("field")
    if field is not None:
        f["field"] = list(field)
    f.update(kw)
    return f


def game_of(names, field=None, **kw):
    return Game(farm_of(names, field, **kw), clock=Clock(), rng=FakeRng(0.99))


class FarmFieldTest(unittest.TestCase):
    def test_new_farm(self):
        self.assertEqual(new_farm()["field"], ["데이지"])
        self.assertEqual(clean_farm_report(new_farm()), (new_farm(), []))

    def test_old_record_takes_first_six_in_table_order(self):
        """밭 칸이 없는 예전 기록: 가진 작물 중 표 순서로 앞의 6개 (농장 순서가 아님)"""
        f = farm_of(list(reversed(NAMES)))
        self.assertEqual(clean_farm(f)["field"], NAMES[:6])
        self.assertEqual(default_field(f), NAMES[:6])

    def test_clean_rules(self):
        base = farm_of(NAMES)
        cases = [
            ("x", NAMES[:6], ["field"]),                                       # 목록이 아님: 기본값
            ([1, "쌀", None], ["쌀"], ["field"]),                               # 글자가 아닌 칸만 뺌
            (list(reversed(NAMES[:7])), list(reversed(NAMES[:7]))[:6], ["field"]),   # 7개: 앞의 6개
            (["쌀", "쌀", "콩"], ["쌀", "콩"], []),                                  # 겹침은 조용히 뺌
            (["쌀", "배추"], ["쌀"], []),                                           # 가지지 않은 작물은 조용히 뺌
            ([], NAMES[:6], []),                                                 # 빈 밭: 기본값
            (["배추"], NAMES[:6], []),                                           # 남는 것이 없으면 기본값
        ]
        for field, want, problems in cases:
            with self.subTest(field=field):
                farm, got = clean_farm_report(dict(base, field=field))
                self.assertEqual((farm["field"], got), (want, problems))
        with self.assertRaises(ValueError):
            clean_farm(dict(base, field="x"), strict=True)

    def test_unknown_crop_kept(self):
        """표에 없는 작물도 가졌으면 밭에 남음 (서버 콘텐츠를 아직 못 받음 등). 기본값에는 넣지 않음"""
        f = farm_of(["데이지"])
        f["crops"].append(new_crop("구아바"))
        self.assertEqual(clean_farm(dict(f, field=["구아바"]))["field"], ["구아바"])
        self.assertEqual(clean_farm(f)["field"], ["데이지"])

    def test_record_hash_ignores_default(self):
        """밭이 기본값이면 해시에 넣지 않음 (밭을 모르는 예전 앱이 만든 해시와 같게), 바꾸면 해시가 바뀜"""
        old = farm_of(NAMES)
        h = S.record_hash(100, old)
        self.assertEqual(S.record_hash(100, dict(old, field=NAMES[:6])), h)
        self.assertNotEqual(S.record_hash(100, dict(old, field=NAMES[1:7])), h)


class GameFieldTest(unittest.TestCase):
    def test_only_field_crops_grow(self):
        g = game_of(NAMES)
        g.farm["crops"][7]["progress"] = 5.0                  # 밭 밖 작물(당근): 자라던 정도 그대로
        g.farm["crops"][7]["level"] = 3
        g.count_presses(10)
        by = {st["id"]: st for st in g.farm["crops"]}
        for n in NAMES[:6]:
            self.assertEqual(by[n]["progress"], 10.0, n)
        self.assertEqual((by["콩"]["progress"], by["당근"]["progress"], by["당근"]["level"]), (0.0, 5.0, 3))
        self.assertEqual([st["id"] for st in g.field_crops()], NAMES[:6])

    def test_auto_harvest_and_remote_only_field(self):
        g = game_of(NAMES, field=["쌀"], auto=True)
        for st in g.farm["crops"]:
            st["stage"] = 3                                    # 모두 다 자람
        self.assertEqual(g.count_presses(1), 1)                 # 밭의 쌀만 자동 수확
        self.assertEqual(list(g.farm["basket"]["crops"]), ["쌀"])
        self.assertEqual(g.remote_input(500)["harvested"] > 0, True)
        self.assertEqual(list(g.farm["basket"]["crops"]), ["쌀"])
        self.assertTrue(all(st["stage"] == 3 for st in g.farm["crops"] if st["id"] != "쌀"))   # 밭 밖은 다 자란 채

    def test_removed_crop_keeps_basket_and_state(self):
        g = game_of(NAMES[:6])
        g.farm["basket"]["crops"]["옥수수"] = {"n": {"1": 7}, "coins": 70}
        st = g.crop_state("옥수수")
        st.update(level=4, stage=2, progress=12.0)
        self.assertEqual(g.toggle_field("옥수수"), "off")
        g.count_presses(50)
        self.assertEqual((st["level"], st["stage"], st["progress"]), (4, 2, 12.0))
        self.assertEqual(g.farm["basket"]["crops"]["옥수수"], {"n": {"1": 7}, "coins": 70})
        self.assertEqual(g.toggle_field("옥수수"), "on")       # 다시 넣으면 이어서 자람
        g.count_presses(1)
        self.assertEqual(st["progress"], 13.0)

    def test_toggle_rules(self):
        g = game_of(NAMES)
        self.assertEqual(g.toggle_field("콩"), "full")
        self.assertEqual(g.toggle_field("배추"), None)            # 가지지 않음
        self.assertEqual(g.toggle_field("데이지"), "off")
        self.assertEqual(g.toggle_field("콩"), "on")
        self.assertEqual(g.farm["field"], NAMES[1:7])
        one = game_of(["데이지", "쌀"], field=["쌀"])
        self.assertEqual(one.toggle_field("쌀"), "last")           # 마지막 한 칸은 뺄 수 없음

    def test_new_crop_auto_added_until_six(self):
        g = game_of(NAMES[:5], coins=10 ** 9, exp=10 ** 9)
        self.assertTrue(g.buy("crop", "옥수수"))
        self.assertEqual(g.farm["field"], NAMES[:6])
        self.assertTrue(g.buy("crop", "콩"))
        self.assertEqual(g.farm["field"], NAMES[:6])               # 가득 차면 자동으로 넣지 않음
        self.assertIsNotNone(g.crop_state("콩"))
        g.toggle_field("데이지")
        self.assertTrue(g.buy("crop", "당근"))                      # 자리가 나면 다시 자동으로
        self.assertEqual(g.farm["field"], NAMES[1:6] + ["당근"])

    def test_income_from_field(self):
        g = game_of(NAMES)
        six = g.income_per_1000()
        g.toggle_field("옥수수")
        self.assertLess(g.income_per_1000(), six)
        g.toggle_field("무")
        self.assertGreater(g.income_per_1000(), six)
        only = game_of(NAMES, field=["데이지"])
        self.assertAlmostEqual(only.income_per_1000(), 4 / 300 * 1000)
        self.assertLess(only.gacha_coins(1), game_of(NAMES).gacha_coins(1))     # 뽑기 코인도 밭으로 정해짐

    def test_replace_fits_field(self):
        g = game_of(NAMES)
        g.replace(0, farm_of(["데이지", "쌀"], field=["쌀", "콩"]))
        self.assertEqual(g.farm["field"], ["쌀"])


class ControllerFieldTest(unittest.TestCase):
    def setUp(self):
        self.game = game_of(NAMES)
        self.ctl = Controller(self.game, {})
        self.got, self.blocks = [], []
        self.ctl.changed.connect(self.got.append)
        self.ctl.blocked.connect(self.blocks.append)
        p = mock.patch("ssalmeok.ui.controller.save", return_value=True)
        self.save = p.start()
        self.addCleanup(p.stop)

    def test_toggle_saves_and_notifies(self):
        self.assertEqual(self.ctl.toggle_field("데이지"), "off")
        self.assertEqual(self.got, [frozenset({"money", "crops"})])
        self.assertEqual(self.save.call_count, 1)
        self.assertEqual(self.ctl.toggle_field("당근"), "on")
        self.got.clear()
        self.assertEqual(self.ctl.toggle_field("무"), "full")       # 바뀐 것이 없으면 알리지 않음
        self.assertEqual(self.got, [])

    def test_helper_blocked(self):
        self.ctl.guard = lambda: "같이 치는 중"
        self.assertIsNone(self.ctl.toggle_field("데이지"))
        self.assertEqual(self.blocks, ["같이 치는 중"])
        self.assertEqual(self.game.farm["field"], NAMES[:6])


class ViewFieldTest(unittest.TestCase):
    def test_rows_and_checks(self):
        g = game_of(NAMES[:7], field=["콩", "데이지", "감자", "쌀", "옥수수", "보리"])
        rows = V.basket_rows(g)
        self.assertEqual(V.field_head(g), f"수확할 작물을 골라주세요 (6/{FIELD_MAX})")
        self.assertEqual([r["name"] for r in V.field_rows(g, rows)], ["콩", "데이지", "감자", "쌀", "옥수수", "보리"])
        by = {r["name"]: r for r in rows}
        self.assertEqual((by["콩"]["field"], by["고구마"]["field"], by["당근"]["field"]), (True, False, None))
        self.assertEqual(V.check_state(g, "고구마"), (False, False, V.FIELD_FULL_TIP))
        self.assertEqual(V.check_state(g, "콩"), (True, True, V.FIELD_ON_TIP))
        self.assertIsNone(V.check_state(g, "당근"))
        g.toggle_field("콩")
        self.assertEqual(V.check_state(g, "고구마"), (False, True, V.FIELD_OFF_TIP))
        one = game_of(["데이지", "쌀"], field=["쌀"])
        self.assertEqual(V.check_state(one, "쌀"), (True, False, V.FIELD_LAST_TIP))
        self.assertEqual(V.field_head(one), "수확할 작물을 골라주세요 (1/6)")


# ---------- 창 (offscreen) ----------
def wheel(widget, dy=-120):
    pos = QPoint(widget.width() // 2, widget.height() // 2)
    ev = QWheelEvent(QPointF(pos), QPointF(widget.mapToGlobal(pos)), QPoint(0, 0), QPoint(0, dy),
                     Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
    APP.sendEvent(widget, ev)
    APP.processEvents()


class FieldWindowTest(WindowCase):
    def window(self, farm, settings=None):
        s = {"auto_update": False, "walk_normal": False, "walk_mini": False}
        s.update(settings or {})
        self.write_save(0, s, farm)
        win = self.make_window()
        win.show()
        APP.processEvents()
        return win

    def tearDown(self):
        tips.hide_all()
        super().tearDown()

    def shot(self, w, name):
        folder = os.environ.get("SSALMEOK_SHOTS")
        if folder:
            os.makedirs(folder, exist_ok=True)
            w.grab().save(os.path.join(folder, f"field_{name}.png"))

    def test_six_cards_no_wheel(self):
        all_crops = [c["name"] for c in CROPS[:12]]
        win = self.window(farm_of(all_crops))
        strip = win.strip
        self.assertEqual(strip.card_ids(), all_crops[:6])
        self.assertEqual(strip.horizontalScrollBar().maximum(), 0)
        wheel(strip)
        wheel(win)
        self.assertEqual(strip.horizontalScrollBar().value(), 0)
        self.assertFalse(hasattr(win, "hbar"))
        self.shot(win, "normal")
        # 밭을 바꾸면 카드도 밭 순서로 바뀜
        win.ctl.toggle_field("데이지")
        win.ctl.toggle_field(all_crops[9])
        APP.processEvents()
        self.assertEqual(strip.card_ids(), all_crops[1:6] + [all_crops[9]])

    def test_mini_six_cells_no_scroll(self):
        all_crops = [c["name"] for c in CROPS[:14]]
        win = self.window(farm_of(all_crops, field=all_crops[8:14]), {"mini": True})
        self.assertTrue(win.mini)
        mp = win.mini_page
        self.assertEqual(mp.cell_ids(), all_crops[8:14])
        self.assertFalse(hasattr(mp, "area") or hasattr(mp, "vbar") or hasattr(mp, "up"))
        ys = {c.y() for c in mp._cells}
        self.assertEqual(len(ys), 1)                                   # 한 줄
        wheel(win)
        self.assertEqual(mp.cell_ids(), all_crops[8:14])
        self.shot(win, "mini")

    def test_basket_window_chooser(self):
        win = self.window(farm_of(NAMES[:8], basket={"cap": 100, "crops": {"콩": {"n": {"1": 3}, "coins": 30}}}))
        win.run_menu("basket")
        APP.processEvents()
        w = win.basket_win
        self.assertTrue(w.isVisible())
        self.assertEqual(w.field_lbl.text(), "수확할 작물을 골라주세요 (6/6)")
        self.assertEqual(list(w._field_rows), NAMES[:6])
        self.assertEqual(list(w._rows)[:8], NAMES[:8])                 # 전체 목록은 표 순서 그대로
        kong = w._rows["콩"]
        self.assertFalse(kong.check.isChecked() or kong.check.isEnabled())    # 밭이 가득 참
        self.assertTrue(w._rows["데이지"].check.isChecked())
        self.assertIsNone(w._rows[CROPS[20]["name"]].check)             # 가지지 않은 작물: 체크 칸 없음
        self.shot(w, "basket")
        w._rows["데이지"].check.click()                                 # 빼기
        APP.processEvents()
        self.assertEqual(win.game.farm["field"], NAMES[1:6])
        self.assertEqual(w.field_lbl.text(), "수확할 작물을 골라주세요 (5/6)")
        self.assertTrue(w._rows["콩"].check.isEnabled())
        w._rows["콩"].check.click()                                     # 넣기 (밭 맨 뒤)
        APP.processEvents()
        self.assertEqual(win.game.farm["field"], NAMES[1:7])
        self.assertEqual(list(w._field_rows), NAMES[1:7])
        self.assertEqual(win.game.farm["basket"]["crops"]["콩"], {"n": {"1": 3}, "coins": 30})
        self.assertEqual(win.strip.card_ids(), NAMES[1:7])
        self.shot(w, "basket_after")

    def test_basket_window_helper_blocked(self):
        win = self.window(farm_of(NAMES[:3]))
        win.run_menu("basket")
        APP.processEvents()
        w = win.basket_win
        seen = []
        win.ctl.guard = lambda: "같이 치는 중"
        win.ctl.blocked.connect(seen.append)
        before = copy.deepcopy(win.game.farm["field"])
        w._rows["데이지"].check.click()
        APP.processEvents()
        self.assertEqual(seen, ["같이 치는 중"])
        self.assertEqual(win.game.farm["field"], before)
        self.assertTrue(w._rows["데이지"].check.isChecked())             # 눌러서 바뀐 모양을 되돌림


if __name__ == "__main__":
    unittest.main()
