"""작물 레벨 표 창의 [레벨업] 버튼 테스트 (#23, 화면 없이 offscreen).
규칙(view.info.crop_levelup)은 Qt 없이, 창은 확인 상자를 가짜로 바꿔 끼워 확인합니다.
환경 변수 SSALMEOK_SHOTS 에 폴더를 주면 창 그림을 그 폴더에 저장합니다 (검토용, 예: .ai/croptable).
실행:  uv run python -m unittest discover tests"""
import os
import unittest
from unittest import mock

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from test_window import APP, WindowCase

from PySide6.QtCore import QSize, Qt  # noqa: E402
from PySide6.QtGui import QPixmap  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QLabel  # noqa: E402

from ssalmeok.core.balance.crops import CROP_BY_NAME  # noqa: E402
from ssalmeok.core.farm import new_crop, new_farm  # noqa: E402
from ssalmeok.core.game import Game  # noqa: E402
from ssalmeok.ui.widgets.pixel_button import PixelButton  # noqa: E402
from ssalmeok.view.info import LEVELUP_MAX, LEVELUP_SHORT, crop_levelup  # noqa: E402
from ssalmeok.view.shop import row_price  # noqa: E402

CROP = "데이지"
LEVELS = CROP_BY_NAME[CROP]["levels"]


def farm_with(coins, level=1):
    f = new_farm()
    f["coins"] = coins
    f["crops"] = [new_crop(CROP)]
    f["crops"][0]["level"] = level
    return f


def shot(widget, name):
    folder = os.environ.get("SSALMEOK_SHOTS")
    if folder:
        os.makedirs(folder, exist_ok=True)
        widget.grab().save(os.path.join(folder, f"{name}.png"))


class CropLevelUpRuleTest(unittest.TestCase):
    def info(self, coins, level=1, name=CROP):
        return crop_levelup(Game(farm_with(coins, level), clock=lambda: 1000.0), name)

    def test_enough_coins(self):
        price = LEVELS[1][1]
        i = self.info(price)
        self.assertEqual((i["state"], i["can"], i["active"], i["show"]), ("ok", True, True, True))
        self.assertEqual(i["price"], price)
        self.assertEqual(i["ask"], f"{price:,}코인이 들어요. 레벨을 올릴까요?")
        self.assertEqual(i["message"], "")

    def test_price_is_the_shop_price(self):
        g = Game(farm_with(10**9, 3), clock=lambda: 1000.0)
        self.assertEqual(crop_levelup(g, CROP)["price"], row_price(g, "level", CROP))

    def test_short_coins(self):
        i = self.info(LEVELS[1][1] - 1)
        self.assertEqual((i["state"], i["can"], i["active"], i["ask"]), ("short", False, True, ""))
        self.assertEqual(i["message"], LEVELUP_SHORT)
        self.assertEqual(LEVELUP_SHORT, "코인이 부족합니다")

    def test_max_level(self):
        i = self.info(10**9, len(LEVELS))
        self.assertEqual((i["state"], i["active"], i["show"], i["price"]), ("max", False, True, None))
        self.assertEqual(i["tip"], LEVELUP_MAX)

    def test_not_owned(self):
        g = Game(new_farm(), clock=lambda: 1000.0)
        i = crop_levelup(g, "호두")
        self.assertEqual((i["state"], i["show"], i["active"]), ("none", False, False))


class CropLevelUpWindowTest(WindowCase):
    def window(self, coins, level=1):
        self.write_save(0, {"auto_update": False}, farm_with(coins, level))
        win = self.make_window()
        win.show()
        APP.processEvents()
        win.open_crop_info(CROP)
        APP.processEvents()
        return win, win.crop_win

    @staticmethod
    def click(btn):
        """그림 버튼을 실제로 눌렀다 떼기 (마우스 누름 + 뗌)"""
        QTest.mouseClick(btn, Qt.LeftButton)
        APP.processEvents()

    @staticmethod
    def cur_marked(w):
        return [lb.text() for lb in w.scroll.widget().findChildren(QLabel) if "◀" in lb.text()]

    def test_confirm_yes_levels_up(self):
        price = LEVELS[1][1]
        win, w = self.window(price + 5)
        self.assertTrue(w.up_btn.isVisible())
        self.assertEqual(self.cur_marked(w), ["Lv. 1 ◀"])
        shot(w, "levelup_ok")
        with mock.patch.object(w, "ask", return_value=True) as ask, mock.patch.object(w, "notify") as notify:
            self.click(w.up_btn)
        ask.assert_called_once_with(f"{price:,}코인이 들어요. 레벨을 올릴까요?")
        notify.assert_not_called()
        self.assertEqual(win.game.crop_state(CROP)["level"], 2)
        self.assertEqual(win.game.farm["coins"], 5)
        self.assertEqual(self.cur_marked(w), ["Lv. 2 ◀"])               # 현재 레벨 표시가 옮겨 감
        self.assertIn("지금 작물 Lv. 2", w.head_lbl.text())
        shot(w, "levelup_after")

    def test_confirm_no_changes_nothing(self):
        price = LEVELS[1][1]
        win, w = self.window(price)
        with mock.patch.object(w, "ask", return_value=False):
            self.click(w.up_btn)
        self.assertEqual(win.game.crop_state(CROP)["level"], 1)
        self.assertEqual(win.game.farm["coins"], price)

    def test_short_coins_message_only(self):
        win, w = self.window(LEVELS[1][1] - 1)
        shot(w, "levelup_short")
        with mock.patch.object(w, "ask") as ask, mock.patch.object(w, "notify") as notify:
            self.click(w.up_btn)
        ask.assert_not_called()                                         # 코인이 모자라면 예/아니요를 띄우지 않음
        notify.assert_called_once_with("코인이 부족합니다")
        self.assertEqual(win.game.crop_state(CROP)["level"], 1)
        self.assertEqual(win.game.farm["coins"], LEVELS[1][1] - 1)

    def test_max_level_disabled(self):
        win, w = self.window(10**9, len(LEVELS))
        shot(w, "levelup_max")
        self.assertTrue(w.up_btn.isVisible())
        self.assertTrue(w.up_btn.dimmed)
        self.assertEqual(w.up_btn.toolTip(), LEVELUP_MAX)
        with mock.patch.object(w, "ask") as ask, mock.patch.object(w, "notify") as notify:
            self.click(w.up_btn)
        ask.assert_not_called()
        notify.assert_not_called()
        self.assertEqual(win.game.crop_state(CROP)["level"], len(LEVELS))

    def test_button_follows_level_up_to_max(self):
        """상점 등 다른 길로 최고 레벨까지 올리면 열려 있는 이 창의 버튼도 꺼짐"""
        win, w = self.window(10**9, len(LEVELS) - 1)
        self.assertFalse(w.up_btn.dimmed)
        win.ctl.buy("level", CROP)
        APP.processEvents()
        self.assertTrue(w.up_btn.dimmed)


class PixelButtonSizeTest(unittest.TestCase):
    """PixelButton 은 정사각형(정수) 말고 (가로, 세로)·QSize 크기도 받음"""

    def test_sizes(self):
        pm = QPixmap(62, 24)
        self.assertEqual(PixelButton(pm, size=(124, 48)).size(), QSize(124, 48))
        self.assertEqual(PixelButton(pm, size=QSize(62, 24)).size(), QSize(62, 24))
        self.assertEqual(PixelButton(pm).size(), QSize(62, 24))                 # 크기를 안 주면 그림 크기
        sq = PixelButton(QPixmap(16, 16), size=32)
        self.assertEqual((sq.size(), sq.side), (QSize(32, 32), 32))             # 정사각형 호출은 그대로
        self.assertEqual(sq.sizeHint(), QSize(32, 32))


if __name__ == "__main__":
    unittest.main()
