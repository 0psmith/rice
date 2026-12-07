"""별도 창 독킹 (이슈 #143): 자리 계산(dock_pos)과 기본 창 따라가기·대체·미니 숨기기."""
import unittest

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from test_window import APP, WindowCase

from ssalmeok.storage.save import KEEP_ON_IMPORT, NOT_EXPORTED  # noqa: E402
from ssalmeok.ui.widgets.popup import POPUP_GAP, dock_pos  # noqa: E402


class DockPosTest(unittest.TestCase):
    AREA = (0, 0, 1920, 1040)

    def test_right_when_fits(self):
        self.assertEqual(dock_pos((100, 200, 1008, 400), 500, 600, self.AREA), (100 + 1008 + POPUP_GAP, 200))

    def test_left_when_right_does_not_fit(self):
        self.assertEqual(dock_pos((800, 200, 1008, 400), 500, 600, self.AREA), (800 - 500 - POPUP_GAP, 200))

    def test_pushed_in_when_neither_fits(self):
        x, y = dock_pos((100, 200, 1700, 400), 500, 600, self.AREA)
        self.assertEqual(x, 1920 - 500)

    def test_top_kept_on_screen(self):
        self.assertEqual(dock_pos((100, 800, 1008, 400), 500, 600, self.AREA)[1], 1040 - 600)

    def test_no_area(self):
        self.assertEqual(dock_pos((0, 0, 100, 100), 50, 50, None), (100 + POPUP_GAP, 0))

    def test_setting_stays_on_this_computer(self):
        self.assertIn("dock_popups", NOT_EXPORTED)
        self.assertIn("dock_popups", KEEP_ON_IMPORT)


class DockWindowTest(WindowCase):
    def spot(self, win, w):
        anchor = (win.x(), win.y(), win.width(), win.height())
        from ssalmeok.ui.widgets.popup import screen_area
        return dock_pos(anchor, w.width(), w.height(), screen_area(win))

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
