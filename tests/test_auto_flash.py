"""자동 수확 그림 테스트 (이슈 #17): 자동 수확을 켜면 다 자란 순간 바로 수확돼 '수확' 그림이 한 번도 안 그려지던 문제.
카드(기본 화면)와 미니 칸이 수확할 때 수확 그림을 잠깐 보였다가 다시 자라는 그림으로 돌아오는지 봅니다.
실행:  uv run python -m unittest discover tests"""
import unittest
from unittest import mock

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from test_window import APP, WindowCase
from test_farm import rich_farm

from PySide6.QtTest import QTest  # noqa: E402

from ssalmeok.ui.main import flash  # noqa: E402
from ssalmeok.ui.theme.consts import CARD_IMG, TABLE_IMG  # noqa: E402
from ssalmeok.ui.theme.images import crop_pixmap  # noqa: E402

FLASH_MS = 40


def key_of(pm):
    return pm.cacheKey() if pm is not None else None


class AutoFlashTest(unittest.TestCase):
    def test_feed(self):
        f = flash.AutoFlash()
        self.assertFalse(f.feed(5))                  # 처음 본 값은 알리지 않음 (새로 켠 화면)
        self.assertFalse(f.feed(5))
        self.assertFalse(f.active)
        self.assertTrue(f.feed(6))                   # 늘면 켜짐
        self.assertTrue(f.active)
        f._end()
        self.assertFalse(f.active)


class Case(WindowCase):
    def window(self, auto=True, mini=False):
        f = rich_farm()
        f["auto"] = auto
        f["crops"] = [{"id": "데이지", "level": 1, "stage": 2, "progress": 120.0}]
        self.write_save(1000, {"auto_update": False, "walk_normal": False, "walk_mini": False, "mini": mini}, f)
        patch = mock.patch.object(flash, "AUTO_FLASH_MS", FLASH_MS)
        patch.start()
        self.addCleanup(patch.stop)
        win = self.make_window()
        win.show()
        APP.processEvents()
        return win


class CardFlashTest(Case):
    def shown(self, card):
        return key_of(card.pic.pixmap())

    def test_auto_harvest_shows_harvest_picture(self):
        win = self.window()
        card = win.strip.cards[0]
        st = win.game.crop_state("데이지")
        grow, ripe = key_of(crop_pixmap("데이지", 2, CARD_IMG)), key_of(crop_pixmap("데이지", 3, CARD_IMG))
        seed = key_of(crop_pixmap("데이지", 0, CARD_IMG))
        self.assertNotEqual(ripe, seed)
        self.assertEqual(self.shown(card), grow)       # 켠 직후에는 자라는 그림 (수확 그림으로 번쩍이지 않음)

        win.game.count_presses(200)                    # 데이지는 120 + 200 이면 다 자라 바로 자동 수확됨
        self.assertEqual(st["stage"], 0)
        win.refresh_all()
        self.assertEqual(self.shown(card), ripe)       # 수확 그림이 보임
        self.assertEqual(card.stack.currentIndex(), 0)   # 진행 바는 실제 상태(다시 자라는 중)대로

        QTest.qWait(FLASH_MS * 4)                      # 시간이 지나면 다시 자라는 그림으로
        self.assertEqual(self.shown(card), seed)

    def test_no_auto_harvest_no_flash(self):
        """자동 수확이 없으면 다 자란 채 수확 그림이 그대로 있고(예전 동작), 직접 수확해도 번쩍이지 않음"""
        win = self.window(auto=False)
        card = win.strip.cards[0]
        win.game.count_presses(200)
        win.refresh_all()
        self.assertEqual(self.shown(card), key_of(crop_pixmap("데이지", 3, CARD_IMG)))
        self.assertEqual(card.stack.currentIndex(), 1)           # 수확 버튼
        win.ctl.harvest("데이지")
        win.refresh_all()
        self.assertEqual(self.shown(card), key_of(crop_pixmap("데이지", 0, CARD_IMG)))
        self.assertFalse(card.flash.active)


class MiniFlashTest(Case):
    def test_auto_harvest_shows_harvest_picture(self):
        win = self.window(mini=True)
        self.assertTrue(win.mini)
        cell = win.mini_page._cells[0]
        grow, ripe = key_of(crop_pixmap("데이지", 2, TABLE_IMG)), key_of(crop_pixmap("데이지", 3, TABLE_IMG))
        seed = key_of(crop_pixmap("데이지", 0, TABLE_IMG))
        self.assertEqual(key_of(cell.pm), grow)
        win.game.count_presses(200)
        win.refresh_all()
        self.assertEqual(key_of(cell.pm), ripe)
        QTest.qWait(FLASH_MS * 4)
        self.assertEqual(key_of(cell.pm), seed)


if __name__ == "__main__":
    unittest.main()
