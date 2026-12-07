"""별도 창 자석 모드 (이슈 #171): 자리 계산(magnet_pos)과 달라붙기·따라오기·떼기, 독킹 모드와 같이 못 켬, 미니 화면."""
import unittest
from unittest import mock

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from test_window import APP, WindowCase

from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from ssalmeok.storage.save import KEEP_ON_IMPORT, NOT_EXPORTED  # noqa: E402
from ssalmeok.ui.widgets.popup import MAGNET_SNAP, magnet_pos  # noqa: E402

MAIN = (100, 100, 1000, 400)


class MagnetPosTest(unittest.TestCase):
    def test_right_edge(self):
        self.assertEqual(magnet_pos(MAIN, (1108, 250, 300, 200)), (1100, 250, True))       # 틈 8px -> 붙음
        self.assertEqual(magnet_pos(MAIN, (1095, 250, 300, 200)), (1100, 250, True))       # 조금 겹쳐도
        self.assertEqual(magnet_pos(MAIN, (1108, 105, 300, 200)), (1100, 100, True))       # 윗변도 맞춤
        self.assertEqual(magnet_pos(MAIN, (1108, 295, 300, 200)), (1100, 300, True))       # 아랫변도 맞춤

    def test_left_top_bottom(self):
        self.assertEqual(magnet_pos(MAIN, (-210, 250, 300, 200)), (-200, 250, True))
        self.assertEqual(magnet_pos(MAIN, (400, 505, 300, 200)), (400, 500, True))         # 아래
        self.assertEqual(magnet_pos(MAIN, (95, -110, 300, 200)), (100, -100, True))        # 위, 왼쪽 변 맞춤
        self.assertEqual(magnet_pos(MAIN, (805, 505, 300, 200)), (800, 500, True))         # 아래, 오른쪽 변 맞춤

    def test_far(self):
        gap = MAGNET_SNAP + 1
        self.assertEqual(magnet_pos(MAIN, (1100 + gap, 250, 300, 200)), (1100 + gap, 250, False))
        self.assertEqual(magnet_pos(MAIN, (1100, 900, 300, 200)), (1100, 900, False))      # 변은 맞아도 위아래로 멂
        self.assertEqual(magnet_pos(MAIN, (500, 200, 300, 200)), (500, 200, False))        # 기본 창 위에 겹쳐 놓음

    def test_setting_stays_on_this_computer(self):
        self.assertIn("magnet_popups", NOT_EXPORTED)
        self.assertIn("magnet_popups", KEEP_ON_IMPORT)


class MagnetWindowTest(WindowCase):
    def drag_to(self, w, x, y):
        """제목줄을 잡고 창의 왼쪽 위가 (x, y)로 가게 끎"""
        p = QPoint(30, 8)
        QTest.mousePress(w, Qt.LeftButton, Qt.NoModifier, p)
        QTest.mouseMove(w, p + QPoint(x - w.x(), y - w.y()))
        APP.processEvents()
        QTest.mouseRelease(w, Qt.LeftButton, Qt.NoModifier, p)
        APP.processEvents()

    def open(self, mini=False):
        win = self.make_window()
        win.show()
        win.move(100, 100)
        win.open_shop()
        APP.processEvents()
        shop = win.shop_win
        shop.move(100, 700)                                     # 기본 창에서 먼 곳
        APP.processEvents()
        return win, shop

    def test_snap_follow_detach(self):
        win, shop = self.open()
        self.assertFalse(shop.magnet_btn.isChecked())
        shop.magnet_btn.click()
        APP.processEvents()
        self.assertTrue(win.ctl.switch("magnet_popups"))
        self.assertTrue(self.read_save()["settings"]["magnet_popups"])
        self.assertFalse(win.magnet.is_attached(shop))          # 멀리 있으면 켜도 붙지 않음

        right = win.x() + win.width()
        self.drag_to(shop, right + 9, win.y() + 60)             # 오른쪽 변 가까이 -> 달라붙음
        self.assertEqual((shop.x(), shop.y()), (right, win.y() + 60))
        self.assertTrue(win.magnet.is_attached(shop))
        win.move(win.x() + 30, win.y() + 20)                    # 기본 창을 옮기면 따라옴
        APP.processEvents()
        self.assertEqual((shop.x(), shop.y()), (win.x() + win.width(), win.y() + 60))

        win.open_gacha()                                        # 다른 창은 따로 뜨고, 여러 창이 붙을 수 있음
        APP.processEvents()
        gacha = win.gacha_win
        self.assertTrue(shop.isVisible() and gacha.isVisible())
        self.assertTrue(gacha.magnet_btn.isChecked())           # 토글은 모든 별도 창에서 켜진 모양
        self.drag_to(gacha, win.x() + 200, win.y() + win.height() + 5)      # 아랫변
        self.assertEqual((gacha.x(), gacha.y()), (win.x() + 200, win.y() + win.height()))
        win.move(win.x() - 50, win.y())
        APP.processEvents()
        self.assertEqual((shop.x(), shop.y()), (win.x() + win.width(), win.y() + 60))
        self.assertEqual((gacha.x(), gacha.y()), (win.x() + 200, win.y() + win.height()))

        far = (win.x() + win.width() + 80, win.y() + 60)        # 끌어 떼면 따로
        self.drag_to(shop, *far)
        self.assertEqual((shop.x(), shop.y()), far)
        self.assertFalse(win.magnet.is_attached(shop))
        win.move(win.x() + 40, win.y())
        APP.processEvents()
        self.assertEqual((shop.x(), shop.y()), far)
        self.assertEqual(gacha.x(), win.x() + 200)

        gacha.close()                                           # 닫으면 풀림
        self.assertFalse(win.magnet.is_attached(gacha))
        shop.magnet_btn.click()                                 # 모드를 끔
        APP.processEvents()
        self.assertFalse(win.ctl.switch("magnet_popups"))
        self.assertFalse(shop.magnet_btn.isChecked())

    def test_toggle_attaches_nearby_and_off_releases(self):
        win, shop = self.open()
        right = win.x() + win.width()
        shop.move(right + 6, win.y() + 4)                       # 이미 가까이 있는 창
        APP.processEvents()
        shop.magnet_btn.click()
        APP.processEvents()
        self.assertEqual((shop.x(), shop.y()), (right, win.y()))
        self.assertTrue(win.magnet.is_attached(shop))
        shop.magnet_btn.click()                                 # 끄면 그 자리에 남고 따라오지 않음
        APP.processEvents()
        pos = (shop.x(), shop.y())
        win.move(win.x() + 30, win.y())
        APP.processEvents()
        self.assertEqual((shop.x(), shop.y()), pos)

    def test_not_with_dock(self):
        # 오프스크린 화면(800px)은 기본 창보다 좁아 독킹 자리가 화면 안으로 밀림: 화면 끝 맞춤 없이 오른쪽에 붙여 봄
        p = mock.patch("ssalmeok.ui.main.dock.screen_area", lambda w: None)
        p.start()
        self.addCleanup(p.stop)
        win, shop = self.open()
        shop.dock_btn.click()                                   # 독킹 켬
        APP.processEvents()
        self.assertTrue(win.ctl.switch("dock_popups"))
        pos = (shop.x(), shop.y())
        shop.magnet_btn.click()                                 # 자석을 켜면 독킹이 꺼지고 창은 그 자리에
        APP.processEvents()
        self.assertTrue(win.ctl.switch("magnet_popups"))
        self.assertFalse(win.ctl.switch("dock_popups"))
        self.assertEqual(win.dock.tabs, [])
        self.assertFalse(shop.dock_btn.isChecked())
        self.assertTrue(shop.isVisible())
        self.assertEqual((shop.x(), shop.y()), pos)
        self.assertTrue(win.magnet.is_attached(shop))           # 붙어 있던 자리라 자석으로 붙음
        shop.dock_btn.click()                                   # 독킹을 켜면 자석이 꺼짐
        APP.processEvents()
        self.assertTrue(win.ctl.switch("dock_popups"))
        self.assertFalse(win.ctl.switch("magnet_popups"))
        self.assertFalse(shop.magnet_btn.isChecked())
        self.assertFalse(win.magnet.is_attached(shop))
        self.assertTrue(shop.docked())

    def test_mini(self):
        win, shop = self.open()
        shop.magnet_btn.click()
        self.drag_to(shop, win.x() + win.width() + 5, win.y() + 3)
        self.assertTrue(win.magnet.is_attached(shop))
        win.open_gacha()
        APP.processEvents()
        gacha = win.gacha_win
        self.drag_to(gacha, win.x() + 10, win.y() + win.height() + 5)
        self.assertTrue(win.magnet.is_attached(gacha))
        win.set_mode(True)
        APP.processEvents()
        pos = (shop.x(), shop.y())
        self.assertTrue(shop.isVisible())
        win.move(win.x() + 60, win.y() + 40)                    # 미니 창을 옮겨도 따라오지 않음
        APP.processEvents()
        self.assertEqual((shop.x(), shop.y()), pos)
        self.drag_to(gacha, win.x() + win.width() + 5, win.y())    # 미니에서는 달라붙지 않고, 끌면 풀림
        self.assertFalse(win.magnet.is_attached(gacha))
        gpos = (gacha.x(), gacha.y())
        win.set_mode(False)
        APP.processEvents()
        self.assertEqual((shop.x(), shop.y()), (win.x() + win.width(), win.y()))    # 붙어 있던 창은 다시 제자리
        self.assertEqual((gacha.x(), gacha.y()), gpos)


if __name__ == "__main__":
    unittest.main()
