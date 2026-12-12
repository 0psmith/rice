"""기본 화면 숨기기와 효과 그리는 순서 테스트 (이슈 #223).
- view/hide.py (Qt 없음): 작물 칸은 자동 수확을 산 뒤에만 숨김, 상단 바 숨김
- 컨트롤러: 자동 수확이 없으면 켜지지 않음, 초기화하면 작물 숨기기는 풀림, 상단 바 숨기기는 컴퓨터마다(내보내지 않음)
- 창 (offscreen): 작물 칸을 숨겨도 창 크기 그대로, 상단 바를 숨겨도 창 높이 그대로이고 우클릭 메뉴에 레벨 표·닫기가 생김,
  효과는 배경 위·위젯 아래(기본·미니 모두)
환경 변수 SSALMEOK_SHOTS 에 폴더를 주면 세 가지 모양 그림을 저장합니다.
실행:  uv run python -m unittest discover tests -p test_hide.py"""
import os
import unittest
from unittest import mock

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from test_ui_fixes import Case
from test_window import APP

from PySide6.QtGui import QColor, QPixmap  # noqa: E402
from PySide6.QtWidgets import QWidget  # noqa: E402

import ssalmeok.storage.save as store  # noqa: E402
from ssalmeok.core.farm import new_farm  # noqa: E402
from ssalmeok.view import hide  # noqa: E402

SHOTS = os.environ.get("SSALMEOK_SHOTS")


class HideRulesTest(unittest.TestCase):
    def test_crops_need_auto(self):
        poor, rich = new_farm(), dict(new_farm(), auto=True)
        self.assertFalse(hide.crops_can_hide(poor))
        self.assertTrue(hide.crops_can_hide(rich))
        on = {hide.CROPS_KEY: True}
        self.assertFalse(hide.crops_hidden(on, poor))      # 자동 수확이 없으면 켜 둔 값이 있어도 숨기지 않음
        self.assertTrue(hide.crops_hidden(on, rich))
        self.assertFalse(hide.crops_hidden({}, rich))      # 기본은 보임
        self.assertFalse(hide.crops_hidden({hide.CROPS_KEY: "yes"}, rich))

    def test_topbar(self):
        self.assertFalse(hide.topbar_hidden({}))
        self.assertTrue(hide.topbar_hidden({hide.TOPBAR_KEY: True}))
        self.assertFalse(hide.topbar_hidden({hide.TOPBAR_KEY: 1}))

    def test_desc(self):
        self.assertEqual(hide.crops_desc(new_farm()), hide.CROPS_LOCKED)
        self.assertEqual(hide.crops_desc(dict(new_farm(), auto=True)), hide.CROPS_DESC)

    def test_topbar_is_per_computer(self):
        self.assertIn(hide.TOPBAR_KEY, store.NOT_EXPORTED)
        self.assertIn(hide.TOPBAR_KEY, store.KEEP_ON_IMPORT)


class HideWindowTest(Case):
    def shot(self, win, name):
        if SHOTS:
            os.makedirs(SHOTS, exist_ok=True)
            win.grab().save(os.path.join(SHOTS, name + ".png"))

    def test_crops_hide_keeps_size(self):
        win = self.window({"hide_crops": False})
        h, w = win.height(), win.width()
        self.assertTrue(win.strip.isVisible())
        self.shot(win, "crops_shown")
        win.ctl.set_switch("hide_crops", True)
        APP.processEvents()
        self.assertTrue(win.ctl.crops_hidden())
        self.assertFalse(win.strip.isVisible())
        self.assertFalse(win.strip_gap.isVisible())
        self.assertEqual((win.width(), win.height()), (w, h))        # 창 크기는 그대로
        self.assertTrue(win.topbar.isVisible())
        self.shot(win, "crops_hidden")
        win.ctl.set_switch("hide_crops", False)
        APP.processEvents()
        self.assertTrue(win.strip.isVisible())
        self.assertEqual(win.height(), h)

    def test_crops_hide_blocked_without_auto(self):
        win = self.window({}, auto=False)
        win.ctl.set_switch("hide_crops", True)
        APP.processEvents()
        self.assertNotIn("hide_crops", win.settings)
        self.assertTrue(win.strip.isVisible())

    def test_reset_clears_crops_hide(self):
        win = self.window({"hide_crops": True})
        self.assertFalse(win.strip.isVisible())
        win.ctl.reset()                                   # 자동 수확이 없어지므로 작물 칸은 다시 보임
        APP.processEvents()
        self.assertNotIn("hide_crops", win.settings)
        self.assertTrue(win.strip.isVisible())

    def test_topbar_hide_keeps_height_and_menu(self):
        win = self.window()
        h, normal_h = win.height(), win.normal_h
        strip_y = win.strip.mapTo(win, win.strip.rect().topLeft()).y()
        names = [a.text() for a in win.build_menu().actions()]
        self.assertNotIn("레벨 표", names)
        self.assertNotIn("닫기", names)
        self.shot(win, "topbar_shown")
        win.ctl.set_switch("hide_topbar", True)
        APP.processEvents()
        self.assertFalse(win.topbar.isVisible())
        self.assertEqual(win.height(), h)                  # 창 높이는 그대로
        self.assertEqual(win.normal_h, normal_h)
        self.assertEqual(win.strip.mapTo(win, win.strip.rect().topLeft()).y(), strip_y)   # 아래 것이 안 올라옴
        self.shot(win, "topbar_hidden")
        acts = {a.text(): a for a in win.build_menu().actions()}
        for need in ("대메뉴", "설정", "레벨 표", "최소화", "닫기", "종료"):
            self.assertIn(need, acts)
        acts["레벨 표"].trigger()
        APP.processEvents()
        self.assertTrue(win.levels_win.isVisible())
        win.ctl.set_switch("hide_topbar", False)
        APP.processEvents()
        self.assertTrue(win.topbar.isVisible())
        self.assertEqual(win.height(), h)

    @staticmethod
    def spot(win):
        """창 높이와 작물 칸의 세로 자리 (상단 바 자리가 그대로면 둘 다 안 변함)"""
        return win.height(), win.strip.mapTo(win, win.strip.rect().topLeft()).y()

    def test_topbar_hidden_at_start(self):
        win = self.window({"hide_topbar": True})
        self.assertFalse(win.topbar.isVisible())
        hidden = self.spot(win)
        win.ctl.set_switch("hide_topbar", False)           # 시작할 때 숨겼어도 켜면 같은 자리
        APP.processEvents()
        self.assertTrue(win.topbar.isVisible())
        self.assertEqual(self.spot(win), hidden)

    def test_topbar_hide_keeps_height_mini(self):
        win = self.window({"mini": True})
        h, mini_h = win.height(), win.mini_h
        win.ctl.set_switch("hide_topbar", True)           # 미니에는 상단 바가 없어 아무 변화 없음
        APP.processEvents()
        self.assertEqual((win.height(), win.mini_h), (h, mini_h))
        win.set_mode(False)                                # 기본 화면으로 돌아와도 상단 바 자리는 그대로
        APP.processEvents()
        self.assertFalse(win.topbar.isVisible())
        hidden = self.spot(win)
        win.ctl.set_switch("hide_topbar", False)
        APP.processEvents()
        self.assertEqual(self.spot(win), hidden)

    def test_topbar_hidden_menu_in_mini_has_no_extra(self):
        win = self.window({"hide_topbar": True, "mini": True})
        names = [a.text() for a in win.build_menu().actions()]
        self.assertNotIn("레벨 표", names)
        self.assertNotIn("닫기", names)

    def test_every_topbar_action_in_menu(self):
        """상단 바를 숨겨도 우클릭 메뉴로 열 수 있는 것: 대메뉴·우편함(로그인)·설정·최소화·닫기·레벨 표"""
        win = self.window({"hide_topbar": True})
        names = [a.text() for a in win.build_menu().actions() if a.text()]
        for need in ("대메뉴", "설정", "최소화", "닫기", "레벨 표"):
            self.assertIn(need, names)

    # ----- 효과는 배경 위, 위젯 아래 -----
    def solid_fx(self, win):
        pm = QPixmap(win.backdrop.fx.size())
        pm.fill(QColor(255, 0, 0))
        win.backdrop.fx_pixmaps = lambda: [pm]
        win.backdrop.fx.update()
        APP.processEvents()

    @staticmethod
    def pixel(win, x, y):
        c = win.grab().toImage().pixelColor(x, y)
        return c.red(), c.green(), c.blue()

    def test_fx_is_lowest_child(self):
        for mini in (False, True):
            win = self.window({"mini": mini})
            kids = [c for c in win.children() if isinstance(c, QWidget)]
            self.assertIs(kids[0], win.backdrop.fx)

    def test_fx_under_cards_over_background(self):
        win = self.window()
        self.solid_fx(win)
        card = win.strip.cards[0]["w"] if isinstance(win.strip.cards[0], dict) else win.strip.cards[0]
        c = card.mapTo(win, card.rect().center())
        r, g, b = self.pixel(win, c.x(), c.y())
        self.assertFalse(r > 200 and g < 50 and b < 50, "카드가 효과를 덮어야 해요")
        gap = self.pixel(win, 4, c.y())                   # 카드 옆 빈 자리: 효과가 보임
        self.assertTrue(gap[0] > 200 and gap[1] < 50, gap)
        self.shot(win, "fx_normal")

    def test_fx_mini_under_widgets(self):
        win = self.window({"mini": True})
        self.solid_fx(win)
        self.assertTrue(win.backdrop.fx.isVisible())
        gap = self.pixel(win, 3, win.height() // 2)
        self.assertTrue(gap[0] > 200 and gap[1] < 50, gap)
        self.shot(win, "fx_mini")


if __name__ == "__main__":
    unittest.main()
