"""별도 창 독킹 (이슈 #143): 자리 계산(dock_pos)과 기본 창 따라가기·대체·미니 숨기기."""
import unittest
from unittest import mock

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from test_window import APP, WindowCase

from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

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

        win.open_gacha()                                        # 다른 메뉴는 같은 자리의 탭으로 (먼저 붙은 창은 숨은 탭)
        APP.processEvents()
        self.assertFalse(shop.isVisible())
        self.assertIs(win.dock.current, win.gacha_win)
        self.assertEqual(win.dock.tabs, [shop, win.gacha_win])
        self.assertTrue(win.gacha_win.dock_btn.isChecked())
        self.assertEqual((win.gacha_win.x(), win.gacha_win.y()), self.spot(win, win.gacha_win))

        win.gacha_win.close()                                   # 닫으면 그 탭만 닫히고 이웃 탭이 보임
        APP.processEvents()
        self.assertIs(win.dock.current, shop)
        self.assertTrue(shop.isVisible())
        self.assertEqual((shop.x(), shop.y()), self.spot(win, shop))
        shop.close()                                            # 마지막 탭을 닫아도 모드는 그대로: 다음 창이 붙음
        self.assertIsNone(win.dock.current)
        self.assertEqual(win.dock.tabs, [])
        self.assertTrue(win.ctl.switch("dock_popups"))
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

    def drag_title(self, w, dx=50):
        """제목줄을 눌러 dx 만큼 끎 -> 기본 창이 움직인 x"""
        was = w.win.x()
        p = QPoint(30, 8)
        QTest.mousePress(w, Qt.LeftButton, Qt.NoModifier, p)
        QTest.mouseMove(w, p + QPoint(dx, 0))
        APP.processEvents()
        QTest.mouseRelease(w, Qt.LeftButton, Qt.NoModifier, p + QPoint(dx, 0))
        APP.processEvents()
        return w.win.x() - was

    def test_mini_undocks_and_restores(self):
        """미니 화면에서는 독킹을 잠시 풀고(창은 그대로 보임), 돌아오면 다시 붙임 (이슈 #149)"""
        win = self.make_window()
        win.show()                                              # 숨긴 창은 moveEvent 가 늦게 옴
        win.ctl.set_switch("dock_popups", True)
        win.open_shop()
        APP.processEvents()
        shop = win.shop_win
        self.assertTrue(shop.docked())
        self.assertEqual(self.drag_title(shop), 50)             # 붙어 있으면 기본 창이 같이 움직임
        win.set_mode(True)
        APP.processEvents()
        self.assertTrue(shop.isVisible())                       # 숨기지 않고 떠 있는 창으로
        self.assertFalse(shop.docked())
        self.assertIs(win.dock.current, shop)                   # 돌아가면 붙일 창으로 기억
        self.assertTrue(shop.dock_btn.isChecked())
        self.assertTrue(win.ctl.switch("dock_popups"))
        self.assertEqual(shop.frame_shape(), ((R,) * 4, None))
        pos = (shop.x(), shop.y())
        self.assertEqual(self.drag_title(shop), 0)              # 미니 창은 끌려가지 않음
        win.move(win.x() + 30, win.y() + 20)                    # 미니 창을 옮겨도 따라오지 않음
        APP.processEvents()
        self.assertEqual((shop.x(), shop.y()), pos)
        win.set_mode(False)
        APP.processEvents()
        self.assertTrue(shop.isVisible())
        self.assertTrue(shop.docked())
        self.assertEqual((shop.x(), shop.y()), self.spot(win, shop))

    def tab_titles(self, w):
        return [b.text() for _, b in w._tab_btns] if w.tab_row.isVisible() else []

    def test_tabs(self):
        """독킹 모드에서 여는 창은 탭으로 쌓이고, 탭을 눌러 바꿈 (이슈 #165)"""
        win = self.make_window()
        win.show()
        win.ctl.set_switch("dock_popups", True)
        win.open_shop()
        APP.processEvents()
        shop = win.shop_win
        self.assertEqual(self.tab_titles(shop), [])             # 탭이 하나면 탭 줄 없음
        win.open_gacha()
        win.open_basket()
        APP.processEvents()
        gacha, basket = win.gacha_win, win.basket_win
        self.assertEqual(win.dock.tabs, [shop, gacha, basket])
        self.assertEqual([w.isVisible() for w in win.dock.tabs], [False, False, True])
        titles = [w.windowTitle() for w in win.dock.tabs]
        self.assertEqual(self.tab_titles(basket), titles)
        self.assertEqual([b.isChecked() for _, b in basket._tab_btns], [False, False, True])

        basket._tab_btns[0][1].click()                          # 탭을 누르면 그 창으로
        APP.processEvents()
        self.assertEqual([w.isVisible() for w in win.dock.tabs], [True, False, False])
        self.assertIs(win.dock.current, shop)
        self.assertEqual(self.tab_titles(shop), titles)
        self.assertEqual([b.isChecked() for _, b in shop._tab_btns], [True, False, False])
        self.assertEqual((shop.x(), shop.y()), self.spot(win, shop))
        self.assertEqual(self.drag_title(shop), 50)
        shop._tab_btns[0][1].click()                            # 보고 있는 탭을 눌러도 그대로
        self.assertEqual([b.isChecked() for _, b in shop._tab_btns], [True, False, False])

        win.open_gacha()                                        # 이미 탭인 창을 메뉴로 열면 그 탭으로 (탭이 늘지 않음)
        APP.processEvents()
        self.assertEqual(win.dock.tabs, [shop, gacha, basket])
        self.assertIs(win.dock.current, gacha)
        gacha.close()                                           # 가운데 탭을 닫으면 오른쪽 이웃
        APP.processEvents()
        self.assertEqual(win.dock.tabs, [shop, basket])
        self.assertTrue(basket.isVisible())

        basket.dock_btn.click()                                 # 떼면 보이는 창만 남고 숨은 탭은 닫힘
        APP.processEvents()
        self.assertFalse(win.ctl.switch("dock_popups"))
        self.assertEqual(win.dock.tabs, [])
        self.assertTrue(basket.isVisible())
        self.assertFalse(basket.docked())
        self.assertEqual(self.tab_titles(basket), [])
        self.assertFalse(shop.isVisible())

    def test_tabs_through_mini(self):
        """미니에서도 탭 창 (붙지 않고 떠 있음): 탭을 바꾸고 열고 닫아도 한 창만 보이고, 돌아오면 다시 붙음"""
        win = self.make_window()
        win.show()
        win.ctl.set_switch("dock_popups", True)
        win.open_shop()
        win.open_gacha()
        APP.processEvents()
        shop, gacha = win.shop_win, win.gacha_win
        win.set_mode(True)
        APP.processEvents()
        self.assertEqual((shop.isVisible(), gacha.isVisible()), (False, True))
        self.assertEqual(len(self.tab_titles(gacha)), 2)        # 미니에서도 탭 줄
        self.assertFalse(gacha.docked())
        self.assertEqual(gacha.frame_shape(), ((R,) * 4, None))
        self.assertEqual(self.drag_title(gacha), 0)             # 미니 창은 끌려가지 않음
        gacha.move(gacha.x() + 40, gacha.y() + 30)              # 떠 있는 탭 창을 옮겨 둠
        pos = (gacha.x(), gacha.y())
        win.open_basket()                                       # 미니에서 열어도 같은 자리의 탭으로
        APP.processEvents()
        basket = win.basket_win
        self.assertEqual([w.isVisible() for w in win.dock.tabs], [False, False, True])
        self.assertEqual((basket.x(), basket.y()), pos)
        self.assertEqual(self.drag_title(basket), 0)
        basket._tab_btns[0][1].click()                          # 탭 누르기
        APP.processEvents()
        self.assertEqual([w.isVisible() for w in win.dock.tabs], [True, False, False])
        self.assertEqual((shop.x(), shop.y()), pos)
        self.assertEqual(self.drag_title(shop), 0)
        shop.close()                                            # 닫으면 이웃 탭이 그 자리에
        APP.processEvents()
        self.assertEqual(win.dock.tabs, [gacha, basket])
        self.assertTrue(gacha.isVisible())
        self.assertEqual((gacha.x(), gacha.y()), pos)
        win.set_mode(False)
        APP.processEvents()
        self.assertIs(win.dock.current, gacha)
        self.assertEqual([w.isVisible() for w in win.dock.tabs], [True, False])
        self.assertTrue(gacha.docked())
        self.assertEqual((gacha.x(), gacha.y()), self.spot(win, gacha))
        self.assertEqual(len(self.tab_titles(gacha)), 2)

    def test_tray_closes_all_tabs(self):
        win = self.make_window()
        win.show()
        win.ctl.set_switch("dock_popups", True)
        win.open_shop()
        win.open_gacha()
        APP.processEvents()
        win.tray.hide_window()
        APP.processEvents()
        self.assertEqual(win.dock.tabs, [])
        self.assertFalse(win.shop_win.isVisible() or win.gacha_win.isVisible())

    def test_open_and_toggle_in_mini(self):
        """미니에서 열면 미니 창 옆에 떠 있는 탭 창으로, 토글로 떼고 붙이기"""
        win = self.make_window()
        win.show()
        win.ctl.set_switch("dock_popups", True)
        win.set_mode(True)
        APP.processEvents()
        win.open_shop()                                         # 미니에서는 붙지 않고 뜸
        APP.processEvents()
        shop = win.shop_win
        self.assertTrue(shop.isVisible())
        self.assertFalse(shop.docked())
        self.assertEqual(self.drag_title(shop), 0)
        win.open_shop()                                         # 떠 있는 탭을 다시 열어도 끌리지 않음
        APP.processEvents()
        self.assertEqual(self.drag_title(shop), 0)
        shop.dock_btn.click()                                   # 미니에서 떼기: 모드 꺼짐, 창은 그대로
        APP.processEvents()
        self.assertFalse(win.ctl.switch("dock_popups"))
        self.assertEqual(win.dock.tabs, [])
        win.open_gacha()                                        # 모드가 꺼졌으니 따로 뜸
        APP.processEvents()
        gacha = win.gacha_win
        self.assertTrue(shop.isVisible() and gacha.isVisible())
        pos = (gacha.x(), gacha.y())
        gacha.dock_btn.click()                                  # 미니에서 붙이기: 모드만 켜지고 그 자리에 떠 있음
        APP.processEvents()
        self.assertTrue(win.ctl.switch("dock_popups"))
        self.assertEqual(win.dock.tabs, [gacha])
        self.assertFalse(gacha.docked())
        self.assertEqual((gacha.x(), gacha.y()), pos)
        self.assertEqual(self.drag_title(gacha), 0)
        pos = (shop.x(), shop.y())
        win.set_mode(False)
        APP.processEvents()
        self.assertTrue(gacha.docked())
        self.assertEqual((gacha.x(), gacha.y()), self.spot(win, gacha))
        self.assertTrue(shop.isVisible())                       # 탭이 아닌 창은 떠 있는 채
        self.assertEqual((shop.x(), shop.y()), pos)

    def test_closed_in_mini_is_not_restored(self):
        win = self.make_window()
        win.show()
        win.ctl.set_switch("dock_popups", True)
        win.open_shop()
        APP.processEvents()
        win.set_mode(True)
        APP.processEvents()
        win.shop_win.close()
        win.set_mode(False)
        APP.processEvents()
        self.assertFalse(win.shop_win.isVisible())
        self.assertIsNone(win.dock.current)
        self.assertTrue(win.ctl.switch("dock_popups"))          # 모드는 그대로: 다음에 여는 창이 붙음


if __name__ == "__main__":
    unittest.main()
