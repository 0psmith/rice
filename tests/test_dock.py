"""별도 창 독킹 (이슈 #143): 자리 계산(dock_pos)과 기본 창 따라가기·대체·미니 숨기기."""
import unittest
from unittest import mock

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from test_window import APP, WindowCase

from ssalmeok.storage.save import KEEP_ON_IMPORT, NOT_EXPORTED  # noqa: E402
from ssalmeok.ui.theme.consts import NORMAL_RADIUS  # noqa: E402
from ssalmeok.ui.widgets.popup import dock_pos, joined_radii  # noqa: E402

R = NORMAL_RADIUS


class DockPosTest(unittest.TestCase):
    AREA = (0, 0, 1920, 1040)

    def test_right_when_fits(self):
        self.assertEqual(dock_pos((100, 200, 1008, 400), 500, 600, self.AREA), (100 + 1008, 200))

    def test_left_when_right_does_not_fit(self):
        self.assertEqual(dock_pos((800, 200, 1008, 400), 500, 600, self.AREA), (800 - 500, 200))

    def test_pushed_in_when_neither_fits(self):
        x, y = dock_pos((100, 200, 1700, 400), 500, 600, self.AREA)
        self.assertEqual(x, 1920 - 500)

    def test_top_kept_on_screen(self):
        self.assertEqual(dock_pos((100, 800, 1008, 400), 500, 600, self.AREA)[1], 1040 - 600)

    def test_no_area(self):
        self.assertEqual(dock_pos((0, 0, 100, 100), 50, 50, None), (100, 0))

    def test_setting_stays_on_this_computer(self):
        self.assertIn("dock_popups", NOT_EXPORTED)
        self.assertIn("dock_popups", KEEP_ON_IMPORT)


class JoinedRadiiTest(unittest.TestCase):
    MAIN = (100, 100, 1000, 400)

    def test_taller_popup_on_right(self):
        ra, rb, side = joined_radii(self.MAIN, (1100, 100, 500, 600), R)
        self.assertEqual(side, "right")
        self.assertEqual(ra, (R, 0, 0, R))          # 기본 창 오른쪽 위·아래 모두 별도 창 변에 닿음
        self.assertEqual(rb, (0, R, R, R))          # 별도 창 왼쪽 아래는 기본 창 아래로 나와 둥근 채

    def test_shorter_popup_on_left(self):
        ra, rb, side = joined_radii(self.MAIN, (-300, 100, 400, 300), R)
        self.assertEqual(side, "left")
        self.assertEqual(ra, (0, R, R, R))
        self.assertEqual(rb, (R, 0, 0, R))

    def test_same_height(self):
        ra, rb, _ = joined_radii(self.MAIN, (1100, 100, 500, 400), R)
        self.assertEqual((ra, rb), ((R, 0, 0, R), (0, R, R, 0)))

    def test_not_touching(self):
        self.assertIsNone(joined_radii(self.MAIN, (1108, 100, 500, 400), R))      # 틈
        self.assertIsNone(joined_radii(self.MAIN, (1100, 600, 500, 400), R))      # 위아래로 안 겹침
        self.assertIsNone(joined_radii(self.MAIN, (600, 100, 500, 400), R))       # 겹쳐 놓임


class FrameNamesTest(unittest.TestCase):
    """별도 창들이 틀(PopupWindow)의 모양 메서드를 다른 뜻으로 덮어쓰지 않는지 (뽑기 창 shape() 와 겹친 적 있음)"""

    def test_no_override(self):
        import importlib
        import pkgutil

        import ssalmeok.ui.windows as windows
        from ssalmeok.ui.widgets.popup import PopupWindow
        for m in pkgutil.walk_packages(windows.__path__, windows.__name__ + "."):
            if "permission" in m.name:
                continue
            importlib.import_module(m.name)

        def subclasses(c):
            for s in c.__subclasses__():
                yield s
                yield from subclasses(s)

        names = ("frame_shape", "corner_radii", "place_corners", "docked", "sync_dock_button")
        for cls in subclasses(PopupWindow):
            for n in names:
                self.assertNotIn(n, vars(cls), f"{cls.__name__}.{n}")


class DockWindowTest(WindowCase):
    def setUp(self):
        super().setUp()
        # 오프스크린 화면(800px)은 기본 창(1008px)보다 좁아 양옆 어디에도 안 들어감: 화면 끝 맞춤 없이 오른쪽에 붙여 봄
        p = mock.patch("ssalmeok.ui.main.dock.screen_area", lambda w: None)
        p.start()
        self.addCleanup(p.stop)

    def spot(self, win, w):
        anchor = (win.x(), win.y(), win.width(), win.height())
        return dock_pos(anchor, w.width(), w.height(), None)

    def test_toggle_docks_follows_and_replaces(self):
        win = self.make_window()
        win.show()                                              # 숨긴 창은 moveEvent 가 늦게 옴
        win.open_shop()
        APP.processEvents()
        shop = win.shop_win
        self.assertIsNotNone(shop.dock_btn)
        self.assertFalse(shop.dock_btn.isChecked())
        shop.dock_btn.click()                                   # 붙이기
        APP.processEvents()
        self.assertTrue(win.ctl.switch("dock_popups"))
        self.assertTrue(self.read_save()["settings"]["dock_popups"])
        self.assertIs(win.dock.current, shop)
        self.assertTrue(shop.dock_btn.isChecked())
        self.assertEqual((shop.x(), shop.y()), self.spot(win, shop))

        self.assertIsNotNone(win.dock.joint())                  # 틈 없이 붙어 맞닿은 모서리는 각짐
        self.assertEqual(win.dock.main_radii()[1], 0)
        self.assertEqual(win.backdrop.radii(), win.dock.main_radii())
        win.move(win.x() + 30, win.y() + 20)                    # 기본 창을 옮기면 따라옴
        APP.processEvents()
        self.assertEqual((shop.x(), shop.y()), self.spot(win, shop))

        win.open_gacha()                                        # 다른 메뉴는 붙은 창을 대체
        APP.processEvents()
        self.assertFalse(shop.isVisible())
        self.assertIs(win.dock.current, win.gacha_win)
        self.assertTrue(win.gacha_win.dock_btn.isChecked())
        self.assertFalse(shop.dock_btn.isChecked())
        self.assertEqual((win.gacha_win.x(), win.gacha_win.y()), self.spot(win, win.gacha_win))

        win.gacha_win.close()                                   # 닫아도 모드는 그대로: 다음 창이 붙음
        self.assertIsNone(win.dock.current)
        win.open_shop()
        APP.processEvents()
        self.assertIs(win.dock.current, shop)

        shop.dock_btn.click()                                   # 떼면 그 자리에 남고 모드도 꺼짐
        APP.processEvents()
        self.assertFalse(win.ctl.switch("dock_popups"))
        self.assertIsNone(win.dock.current)
        self.assertEqual(win.backdrop.radii(), (R,) * 4)       # 떼면 다시 네 모서리 모두 둥긂
        pos = (shop.x(), shop.y())
        win.move(win.x() + 40, win.y())
        APP.processEvents()
        self.assertEqual((shop.x(), shop.y()), pos)
        win.open_gacha()                                        # 모드가 꺼지면 따로 뜸
        APP.processEvents()
        self.assertTrue(shop.isVisible())

    def test_mini_hides_and_restores(self):
        win = self.make_window()
        win.show()                                              # 숨긴 창은 moveEvent 가 늦게 옴
        win.ctl.set_switch("dock_popups", True)
        win.open_shop()
        APP.processEvents()
        shop = win.shop_win
        self.assertIs(win.dock.current, shop)
        win.set_mode(True)
        APP.processEvents()
        self.assertFalse(shop.isVisible())
        self.assertIs(win.dock.current, shop)
        win.set_mode(False)
        APP.processEvents()
        self.assertTrue(shop.isVisible())
        self.assertEqual((shop.x(), shop.y()), self.spot(win, shop))


if __name__ == "__main__":
    unittest.main()
