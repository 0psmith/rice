"""평생 타이핑·클릭 기록 (농장 'counts') 테스트: 농장 정리, 시즌 초기화, Game 의 세기, keys >= total, 저장·봉인,
동기화 해시, 설정 창 '기록' 탭의 한 줄 (글자와 글꼴별 잘림). 진짜 저장 폴더는 건드리지 않습니다.
실행:  uv run python -m unittest discover tests"""
import copy
import json
import unittest
from unittest import mock

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from test_farm import rich_farm
from test_game import Clock, FakeRng
from test_seal import with_key
from test_store import TempSave
from test_window import APP, WindowCase

from PySide6.QtWidgets import QLabel  # noqa: E402

import ssalmeok.storage.save as store  # noqa: E402
from ssalmeok.core.balance.boosts import CLICK_CAP  # noqa: E402
from ssalmeok.core.balance.cosmetics import FONTS  # noqa: E402
from ssalmeok.core.balance.macro import PRESS_CAP  # noqa: E402
from ssalmeok.core.farm import (COUNT_MAX, clean_farm, clean_farm_report, fit_counts, new_farm,  # noqa: E402
                                season_reset)
from ssalmeok.core.game import REMOTE_MAX_CLICKS, Game  # noqa: E402
from ssalmeok.core.prestige import prestige_reward  # noqa: E402
from ssalmeok.net import sync as S  # noqa: E402
from ssalmeok.storage import seal  # noqa: E402
from ssalmeok.ui.controller import Controller  # noqa: E402
from ssalmeok.ui.theme.consts import SETTINGS_TABS  # noqa: E402
from ssalmeok.ui.theme.style import register_fonts  # noqa: E402
from ssalmeok.view.record import lifetime_line, lifetime_text  # noqa: E402

RECORD_TAB = SETTINGS_TABS.index("기록")


def farm_with(**counts):
    f = new_farm()
    f["counts"].update(counts)
    return f


def make(total=0, rng=None, **counts):
    clock = Clock()
    return Game(farm_with(**counts), clock=clock, rng=rng or FakeRng(0.99), total=total)


class FarmCountsTest(unittest.TestCase):
    def test_new_farm_has_zero_counts(self):
        self.assertEqual(new_farm()["counts"], {"keys": 0, "clicks": 0})
        self.assertIsNot(new_farm()["counts"], new_farm()["counts"])

    def test_old_file_without_counts(self):
        f = rich_farm()
        del f["counts"]
        farm, problems = clean_farm_report(f)
        self.assertEqual(farm["counts"], {"keys": 0, "clicks": 0})
        self.assertEqual(problems, [])

    def test_good_values_kept(self):
        f = rich_farm()
        f["counts"] = {"keys": 1_234_567, "clicks": COUNT_MAX}
        self.assertEqual(clean_farm(json.loads(json.dumps(f)))["counts"], {"keys": 1_234_567, "clicks": COUNT_MAX})
        f["counts"] = {"keys": 5.0, "clicks": 7, "extra": 3}            # 정수인 소수는 정수로, 모르는 칸은 조용히 뺌
        farm, problems = clean_farm_report(f)
        self.assertEqual(farm["counts"], {"keys": 5, "clicks": 7})
        self.assertIsInstance(farm["counts"]["keys"], int)
        self.assertEqual(problems, [])

    def test_bad_values_cleaned(self):
        for bad in ("x", [], 5, True):
            farm, problems = clean_farm_report({"counts": bad})
            self.assertEqual(farm["counts"], {"keys": 0, "clicks": 0}, bad)
            self.assertEqual(problems, ["counts"], bad)
        farm, problems = clean_farm_report({"counts": {"keys": -1, "clicks": 9}})
        self.assertEqual(farm["counts"], {"keys": 0, "clicks": 9})       # 이상한 칸만 0
        self.assertEqual(problems, ["counts.keys"])
        for bad in (-1, 1.5, "12", None, True, COUNT_MAX + 1, float("nan"), float("inf")):
            farm, problems = clean_farm_report({"counts": {"keys": 3, "clicks": bad}})
            self.assertEqual(farm["counts"], {"keys": 3, "clicks": 0}, bad)
            self.assertEqual(problems, ["counts.clicks"], bad)

    def test_strict_names_the_field(self):
        with self.assertRaises(ValueError) as cm:
            clean_farm({"counts": {"keys": "많이"}}, strict=True)
        self.assertIn("counts.keys", str(cm.exception))

    def test_season_reset_keeps_counts(self):
        f = rich_farm()
        f["counts"] = {"keys": 9_000, "clicks": 40}
        out = season_reset(f, 2)
        self.assertEqual(out["counts"], {"keys": 9_000, "clicks": 40})
        self.assertIsNot(out["counts"], f["counts"])                     # 따로 복사
        self.assertEqual(out["coins"], prestige_reward(f["exp"])[1])     # 코인은 프레스티지 보상만 (이슈 #191)

    def test_fit_counts(self):
        f = new_farm()
        del f["counts"]
        self.assertEqual(fit_counts(f, 50), {"keys": 50, "clicks": 0})
        f["counts"] = {"keys": 80, "clicks": "x"}
        self.assertEqual(fit_counts(f, 50), {"keys": 80, "clicks": 0})
        f["counts"] = None
        self.assertEqual(fit_counts(f, "이상함"), {"keys": 0, "clicks": 0})


class GameCountsTest(unittest.TestCase):
    def test_start_from_total(self):
        """이 항목이 생기기 전 기록: keys 는 지금 total 부터, 클릭은 0부터"""
        f = new_farm()
        del f["counts"]
        g = Game(f, clock=Clock(), total=500)
        self.assertEqual((g.keys, g.clicks), (500, 0))
        self.assertEqual(make(total=500, keys=100).keys, 500)
        self.assertEqual(make(total=500, keys=900).keys, 900)

    def test_replace_and_reset(self):
        g = make(keys=10, clicks=2)
        f = farm_with(keys=3, clicks=4)
        g.replace(70, f)
        self.assertEqual((g.keys, g.clicks), (70, 4))
        f = new_farm()
        del f["counts"]
        g.replace(20, f)
        self.assertEqual(f["counts"], {"keys": 20, "clicks": 0})
        g.reset()
        self.assertEqual((g.total, g.keys, g.clicks), (0, 0, 0))

    def test_count_presses(self):
        g = make(total=100, keys=150)
        g.count_presses(25)
        self.assertEqual((g.total, g.keys), (125, 175))

    def test_press_counts_only_counted(self):
        """매크로 막기로 자른 '센' 키 입력만 평생 기록에 들어감"""
        g = make()
        t = 50.0
        got = g.press(PRESS_CAP + 40, now=t, times=[t] * (PRESS_CAP + 40))
        self.assertEqual(got, PRESS_CAP)
        self.assertEqual((g.total, g.keys), (PRESS_CAP, PRESS_CAP))
        g.pin_suspect(True)                                             # 의심 중에는 세지 않음
        self.assertEqual(g.press(5, now=t + 5), 0)
        self.assertEqual(g.keys, PRESS_CAP)

    def test_click_counts_within_cap_with_or_without_gem(self):
        g = make(rng=FakeRng(0.99))                                     # 보석 안 나옴
        for i in range(CLICK_CAP + 5):
            g.click(now=10.0)
        self.assertEqual((g.clicks, g.gems), (CLICK_CAP, 0))
        g.click(now=11.5)                                               # 1초가 지나면 다시 셈
        self.assertEqual(g.clicks, CLICK_CAP + 1)
        g = make(rng=FakeRng(0.0))                                      # 늘 보석
        self.assertTrue(g.click(now=1.0))
        self.assertEqual((g.clicks, g.gems, g.keys), (1, 1, 0))

    def test_remote_input(self):
        g = make(total=10, keys=10, rng=FakeRng(0.99))
        res = g.remote_input(100, 7)
        self.assertEqual((res["presses"], res["clicks"]), (100, 7))
        self.assertEqual((g.total, g.keys, g.clicks), (110, 110, 7))
        g.remote_input(0, REMOTE_MAX_CLICKS + 10)                       # 한 번에 받는 양은 상한까지
        self.assertEqual(g.clicks, 7 + REMOTE_MAX_CLICKS)
        g.remote_input(-5, -5)
        self.assertEqual((g.keys, g.clicks), (110, 7 + REMOTE_MAX_CLICKS))


class ControllerCountsTest(unittest.TestCase):
    def setUp(self):
        self.game = make(rng=FakeRng(0.99))
        self.ctl = Controller(self.game, {})
        self.got = []
        self.ctl.changed.connect(self.got.append)

    def test_click_without_gem_is_saved(self):
        self.ctl.unsaved = False
        self.ctl.click()
        self.ctl.flush()
        self.assertEqual(self.game.clicks, 1)
        self.assertTrue(self.ctl.unsaved)
        self.assertEqual(self.got, [frozenset({"money"})])

    def test_remote_clicks_without_gem_are_saved(self):
        self.ctl.unsaved = False
        self.ctl.remote_input(0, 3)
        self.assertEqual(self.game.clicks, 3)
        self.assertTrue(self.ctl.unsaved)


class SaveCountsTest(TempSave):
    def test_round_trip_with_seal(self):
        with with_key():
            farm = rich_farm()
            farm["counts"] = {"keys": 2_000_100, "clicks": 345}
            self.assertTrue(store.save(2_000_000, {}, farm))
            self.assertEqual(store.load(), (2_000_000, {}, farm))
            self.assertEqual(store.last_load_mark, "")
            d = self.read()                                             # 앱 밖에서 평생 기록만 고쳐도 알아봄
            d["farm"]["counts"]["clicks"] = 999_999
            self.write(d)
            _, _, loaded = store.load()
            self.assertEqual(loaded.get("dev"), "edited")
            self.assertEqual(seal.check(d), seal.EDITED)

    def test_from_disk_starts_keys_at_total(self):
        f = rich_farm()
        del f["counts"]
        self.write({"total": 4321, "settings": {}, "farm": f})
        with mock.patch("ssalmeok.ui.content_sync.apply_cached"):
            ctl, _ = Controller.from_disk()
        self.assertEqual((ctl.game.total, ctl.game.keys, ctl.game.clicks), (4321, 4321, 0))


class SyncHashTest(unittest.TestCase):
    def test_default_counts_hash_like_old_record(self):
        """counts 를 모르는 예전 앱의 기록·해시와 같게 봄 (업데이트만 해서는 바뀐 것으로 보지 않음)"""
        old = rich_farm()
        del old["counts"]
        new = copy.deepcopy(old)
        new["counts"] = {"keys": 500, "clicks": 0}
        self.assertEqual(S.record_hash(500, new), S.record_hash(500, old))
        new["counts"]["clicks"] = 1
        self.assertNotEqual(S.record_hash(500, new), S.record_hash(500, old))
        new["counts"] = {"keys": 501, "clicks": 0}
        self.assertNotEqual(S.record_hash(500, new), S.record_hash(500, old))

    def test_normalize_fits_counts(self):
        f = rich_farm()
        f["counts"] = {"keys": 3, "clicks": 4}
        _, farm = S.normalize(80, f)
        self.assertEqual(farm["counts"], {"keys": 80, "clicks": 4})


class LifetimeTextTest(unittest.TestCase):
    def test_line(self):
        self.assertEqual(lifetime_line(1_234_567, 89_012), "평생 타이핑 1,234,567 · 클릭 89,012")
        self.assertEqual(lifetime_line(0, 0), "평생 타이핑 0 · 클릭 0")
        self.assertEqual(lifetime_text(make(total=7, clicks=3)), "평생 타이핑 7 · 클릭 3")


class SettingsLifetimeTest(WindowCase):
    def window(self, total, **counts):
        f = rich_farm()
        f["counts"].update(counts)
        self.write_save(total, {"auto_update": False, "walk_normal": False, "walk_mini": False}, f)
        win = self.make_window()
        win.show()
        APP.processEvents()
        win.open_settings()
        sw = win.settings_win
        sw.select_tab(RECORD_TAB)
        APP.processEvents()
        return win, sw

    def test_line_shown_and_follows_input(self):
        win, sw = self.window(1_000, keys=1_234_567, clicks=89_012)
        before = sw.scroll.widget()
        self.assertEqual(sw.lifetime_lbl.text(), "평생 타이핑 1,234,567 · 클릭 89,012")
        win.ctl.press(3)
        win.ctl.flush()
        APP.processEvents()
        self.assertEqual(sw.lifetime_lbl.text(), "평생 타이핑 1,234,570 · 클릭 89,012")
        self.assertIs(sw.scroll.widget(), before)                       # 키 입력에는 글자만 고치고 다시 만들지 않음
        sw.select_tab(0)
        self.assertIsNone(sw.lifetime_lbl)
        win.ctl.press(1)                                                # 다른 탭에서는 아무것도 안 함 (지운 글자를 건드리지 않음)
        win.ctl.flush()
        APP.processEvents()

    def test_fits_every_font(self):
        register_fonts()
        fonts = [f["id"] for f in FONTS if f["ok"]]
        self.assertGreater(len(fonts), 1)
        win, sw = self.window(5, keys=123_456_789_012, clicks=98_765_432_109)
        win.ctl.game.farm["fonts"] = list(fonts)
        for fid in fonts:
            win.ctl.set_font(fid)
            APP.processEvents()
            sw.select_tab(RECORD_TAB)
            APP.processEvents()
            lbl = sw.lifetime_lbl
            view = sw.scroll.viewport()
            right = lbl.mapTo(view, lbl.rect().topRight()).x()
            self.assertLessEqual(right, view.width(), fid)                       # 창 너비를 넘지 않음
            self.assertGreaterEqual(lbl.height(), lbl.heightForWidth(lbl.width()), fid)   # 줄이 바뀌어도 아래가 잘리지 않음
            self.assertIn("123,456,789,012", lbl.text())
            self.assertTrue(any(isinstance(w, QLabel) and w.text().startswith("시즌이 바뀌어도")
                                for w in sw.scroll.widget().findChildren(QLabel)), fid)


if __name__ == "__main__":
    unittest.main()
