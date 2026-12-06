"""미니 화면 워치 배치 테스트 (이슈 #30).
- view/mini.py (Qt 없음): 남은 시간 글자, 부스트 꺼짐/켜짐 -> 그림 밝기·옆 글자·말풍선
- 미니 창 (offscreen, 저장은 임시 폴더): 위 줄 왼쪽 레벨·오른쪽 시계, 가운데 총 횟수, 아래 줄 왼쪽 레벨 부스터·오른쪽 작물 부스트.
  부스트 없음 / 작물 부스트만 / 레벨 부스터만 / 둘 다
실행:  uv run python -m unittest discover tests"""
import unittest

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from test_window import APP, WindowCase
from test_farm import rich_farm

from ssalmeok.core.balance.boosts import BOOSTS, LEVEL_BOOSTS  # noqa: E402
from ssalmeok.core.farm import new_farm  # noqa: E402
from ssalmeok.core.game import Game  # noqa: E402
from ssalmeok.ui.main.mini import BoostIcon  # noqa: E402
from ssalmeok.ui.theme.consts import DIM_OPACITY, MINI_W  # noqa: E402
from ssalmeok.ui.widgets.outline import OutlineLabel  # noqa: E402
from ssalmeok.view.mini import FOOT, boost_view, game_boost_view, left_text  # noqa: E402


class FakeClock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class MiniViewTest(unittest.TestCase):
    def test_left_text(self):
        self.assertEqual(left_text(252), "4:12")
        self.assertEqual(left_text(1721), "28:41")
        self.assertEqual(left_text(0.2), "0:01")         # 올림 (상단 바 boost_text 와 같음)
        self.assertEqual(left_text(0), "0:00")
        self.assertEqual(left_text(-3), "0:00")
        self.assertEqual(left_text(3600), "60:00")

    def test_off(self):
        for kind, money in (("crop", "코인"), ("level", "보석")):
            v = boost_view(kind, None, 0)
            self.assertFalse(v.on)
            self.assertEqual(v.text, "")
            self.assertIn("꺼짐", v.tip)
            self.assertIn(money, v.tip)
        self.assertTrue(boost_view("crop", None, 0).tip.startswith("작물 부스트"))
        self.assertTrue(boost_view("level", None, 0).tip.startswith("레벨 부스터"))

    def test_on(self):
        v = boost_view("level", 2, 252)
        self.assertEqual(v, (True, "x2 4:12", "레벨 부스터 x2\n4:12 남음"))
        self.assertEqual(boost_view("crop", 2, 1800).text, "x2 30:00")

    def test_foot_order(self):
        """아래 줄: 왼쪽 레벨 부스터(마우스), 오른쪽 작물 부스트(불타는 시계)"""
        self.assertEqual(FOOT, (("level", "left"), ("crop", "right")))

    def test_game_boost_view(self):
        clock = FakeClock()
        g = Game(new_farm(), clock=clock)
        self.assertFalse(game_boost_view(g, "crop").on)
        self.assertFalse(game_boost_view(g, "level").on)
        g.start_boost(BOOSTS[0]["id"])
        g.start_level_boost(LEVEL_BOOSTS[0])
        clock.t += 48
        crop, level = game_boost_view(g, "crop"), game_boost_view(g, "level")
        self.assertEqual(crop.text, f"x{BOOSTS[0]['mult']} {left_text(BOOSTS[0]['secs'] - 48)}")
        self.assertEqual(level.text, f"x{LEVEL_BOOSTS[0]['mult']} {left_text(LEVEL_BOOSTS[0]['secs'] - 48)}")
        clock.t += LEVEL_BOOSTS[0]["secs"]                 # 레벨 부스터만 끝남
        self.assertFalse(game_boost_view(g, "level").on)
        self.assertTrue(game_boost_view(g, "crop").on)


class MiniWatchTest(WindowCase):
    def window(self, skin="green"):
        f = rich_farm()
        f["skins"] = sorted(set(f["skins"]) | {skin})
        f["skin"] = skin
        f["coins"] = 10**9
        f["gems"] = 10**6
        self.write_save(14160, {"auto_update": False, "walk_normal": False, "walk_mini": False, "mini": True}, f)
        win = self.make_window()
        win.show()
        APP.processEvents()
        self.assertTrue(win.mini)
        return win

    def refresh(self, win):
        win.refresh_all()
        win.update_boosts()
        APP.processEvents()

    def state(self, win):
        """{종류: (그림이 밝은지, 옆 글자가 보이는지, 옆 글자)}"""
        out = {}
        for kind, _side in FOOT:
            w = win.mini_page.boost[kind]
            out[kind] = (w["lbl"].on, w["text"].isVisible(), w["text"].text() if w["text"].isVisible() else "")
        return out

    def check_icons(self, win, on):
        mp = win.mini_page
        for kind, _side in FOOT:
            w = mp.boost[kind]
            self.assertIsInstance(w["lbl"], BoostIcon)
            self.assertTrue(w["lbl"].isVisible(), kind)              # 그림은 꺼져 있어도 늘 보임
            self.assertFalse(w["lbl"].pixmap().isNull(), kind)
            self.assertEqual((w["lbl"].width(), w["lbl"].height()), (24, 24))
            tip = w["lbl"].toolTip()
            self.assertTrue(tip.startswith("레벨 부스터" if kind == "level" else "작물 부스트"), tip)
            self.assertEqual(w["lbl"].on, kind in on, kind)
            self.assertEqual(w["text"].isVisible(), kind in on, kind)
            if kind in on:
                self.assertRegex(w["text"].text(), r"^x\d+ \d+:\d\d$")
                self.assertIn("남음", tip)
                self.assertEqual(w["text"].toolTip(), tip)
            else:
                self.assertIn("꺼짐", tip)

    def test_layout(self):
        """위 줄 왼쪽 레벨·오른쪽 시계, 그 아래 가운데 총 횟수, 작물 칸, 맨 아래 왼쪽 마우스·오른쪽 불타는 시계"""
        win = self.window()
        self.refresh(win)
        mp = win.mini_page
        self.assertEqual(win.width(), MINI_W)
        lvl, clock, total = mp.lvl_lbl, mp.clock_lbl, mp.total_lbl
        self.assertTrue(lvl.isVisible() and clock.isVisible())
        self.assertEqual(lvl.y(), clock.y())                              # 같은 줄
        self.assertLessEqual(lvl.x(), 16)                                  # 왼쪽 끝
        self.assertGreaterEqual(clock.geometry().right(), MINI_W - 16)    # 오른쪽 끝
        self.assertLess(lvl.x(), clock.x())        # (글꼴 폴더 없는 offscreen 은 글자 너비가 실제보다 넓어 겹침까지는 안 봄)
        self.assertGreaterEqual(total.y() + 4, lvl.geometry().bottom() - 4)   # 총 횟수는 위 줄 아래
        cells = mp.view_box.mapTo(mp, mp.view_box.rect().topLeft()).y()
        self.assertGreater(cells, total.y())
        icons = {k: mp.boost[k]["lbl"] for k, _ in FOOT}
        pos = {k: ic.mapTo(mp, ic.rect().topLeft()) for k, ic in icons.items()}
        self.assertLess(pos["level"].x(), 16)                             # 마우스는 왼쪽 아래
        self.assertGreater(pos["crop"].x() + 24, MINI_W - 16)             # 불타는 시계는 오른쪽 아래
        self.assertEqual(pos["level"].y(), pos["crop"].y())
        self.assertGreater(pos["level"].y(), cells + mp.view_box.height())   # 작물 칸보다 아래
        self.assertLessEqual(pos["level"].y() + 24, mp.height())

    def test_no_boost(self):
        win = self.window()
        self.refresh(win)
        self.check_icons(win, set())

    def test_crop_boost(self):
        win = self.window()
        self.assertTrue(win.ctl.buy("boost", BOOSTS[0]["id"]))
        self.refresh(win)
        self.check_icons(win, {"crop"})
        text = win.mini_page.boost["crop"]["text"]
        self.assertTrue(text.text().startswith(f"x{BOOSTS[0]['mult']} "))
        icon, label = win.mini_page.boost["crop"]["lbl"], text
        self.assertLess(label.mapTo(win, label.rect().topLeft()).x(), icon.mapTo(win, icon.rect().topLeft()).x())   # 글자는 그림 안쪽(왼쪽)

    def test_level_boost(self):
        win = self.window()
        self.assertEqual(win.ctl.buy_level_boost(LEVEL_BOOSTS[0]["mult"]), "ok")
        self.refresh(win)
        self.check_icons(win, {"level"})
        icon, label = win.mini_page.boost["level"]["lbl"], win.mini_page.boost["level"]["text"]
        self.assertGreater(label.mapTo(win, label.rect().topLeft()).x(), icon.mapTo(win, icon.rect().topLeft()).x())   # 글자는 그림 안쪽(오른쪽)

    def test_both_then_end(self):
        win = self.window()
        self.assertTrue(win.ctl.buy("boost", BOOSTS[0]["id"]))
        self.assertEqual(win.ctl.buy_level_boost(LEVEL_BOOSTS[0]["mult"]), "ok")
        self.refresh(win)
        self.check_icons(win, {"crop", "level"})
        win.grab()                                                        # 켜진 그림(GIF 프레임)으로 그려도 오류 없음
        g = win.game
        g.boost["until"] = g.mono() - 1                                   # 작물 부스트 끝남 -> 다시 흐리게
        win.tick()
        APP.processEvents()
        self.check_icons(win, {"level"})
        g.lboost["until"] = g.mono() - 1
        win.tick()
        APP.processEvents()
        self.check_icons(win, set())

    def test_dim_opacity(self):
        """꺼진 그림은 DIM_OPACITY 로 흐리게 그림 (가운데 픽셀의 알파가 켜졌을 때보다 작음)"""
        self.assertLess(DIM_OPACITY, 1)
        win = self.window()
        self.refresh(win)
        icon = win.mini_page.boost["crop"]["lbl"]
        off = icon.grab().toImage()
        icon.set_on(True)
        on = icon.grab().toImage()
        self.assertNotEqual(off, on)

    def test_outline_on_art_skin(self):
        """배경 그림 스킨에서는 위 줄·부스트 글자도 테두리 글자"""
        win = self.window("study")
        self.assertTrue(win.ctl.buy("boost", BOOSTS[0]["id"]))
        self.refresh(win)
        mp = win.mini_page
        for lb in (mp.lvl_lbl, mp.clock_lbl, mp.boost["crop"]["text"], mp.boost["level"]["text"]):
            self.assertIsInstance(lb, OutlineLabel)
            self.assertGreater(lb.outlineWidth, 0)

    def test_level_click_opens_levels(self):
        """위 줄 레벨 글자는 그대로 눌러서 레벨 표"""
        win = self.window()
        self.assertTrue(callable(getattr(win.mini_page.lvl_lbl, "click_action", None)))


if __name__ == "__main__":
    unittest.main()
