"""바구니 알림 테스트 (이슈 #56): 담길 때 카드의 '+N 🧺', 상단 바 바구니 표시, 꽉 참 강조와 '바구니 가득' 덧칠, 미니 바구니 그림.
글자·규칙(view/basket.py)은 Qt 없이, 화면은 offscreen 창으로 확인합니다.
환경 변수 SSALMEOK_SHOTS 에 폴더를 주면 기본 화면(보통·꽉 참)과 미니 화면(꽉 참) 그림을 저장합니다.
실행:  uv run python -m unittest discover tests -p test_basket_notice.py"""
import os
import unittest

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from test_window import APP, WindowCase

from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from ssalmeok.core.farm import new_crop, new_farm  # noqa: E402
from ssalmeok.ui.theme.consts import BASKET_FULL_RED  # noqa: E402
from ssalmeok.ui.widgets import tips  # noqa: E402
from ssalmeok.view import basket as V  # noqa: E402

SETTINGS = {"auto_update": False, "walk_normal": False, "walk_mini": False}


def setUpModule():
    """상단 바 너비를 실제 앱 글꼴로 재도록 맑은 고딕을 직접 등록 (test_window_fit 과 같은 까닭: offscreen 은 더 넓은 대체 글꼴로 잴 수 있음)"""
    from PySide6.QtGui import QFontDatabase
    for name in ("malgun.ttf", "malgunbd.ttf"):
        path = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", name)
        if os.path.exists(path):
            QFontDatabase.addApplicationFont(path)


class ViewTest(unittest.TestCase):
    def test_full(self):
        self.assertFalse(V.is_full(99, 100))
        self.assertTrue(V.is_full(100, 100))
        self.assertTrue(V.is_full(120, 100))           # 넘친 기록도 꽉 참
        self.assertTrue(V.is_full(0, 0))
        for used, cap in ((0, 100), (99, 100), (100, 100), (2000, 2000)):
            self.assertEqual(V.is_full(used, cap), V.basket_stage(used, cap) == "full")

    def test_badge(self):
        self.assertEqual(V.badge_text(36, 100), "36/100")
        self.assertEqual(V.badge_text(2000, 2000), "2,000/2,000")
        self.assertEqual(V.badge_text(36, 100, icon=True), "🧺 36/100")
        self.assertEqual(V.badge_tip(36, 100), "바구니 36/100칸\n누르면 바구니 창")
        self.assertIn("꽉 찼어요", V.badge_tip(100, 100))
        self.assertIn("바구니 창", V.badge_tip(100, 100))

    def test_pop_text(self):
        self.assertEqual(V.pop_text(1), "+1 🧺")
        self.assertEqual(V.pop_text(1200), "+1,200 🧺")
        self.assertEqual(V.pop_text(3, icon=False), "+3")

    def test_stored_delta(self):
        self.assertEqual(V.stored_delta(None, {"쌀": 3}), {})              # 처음 본 값은 알리지 않음
        self.assertEqual(V.stored_delta({"쌀": 3}, {"쌀": 5, "데이지": 1}), {"쌀": 2, "데이지": 1})
        self.assertEqual(V.stored_delta({"쌀": 5}, {"쌀": 5}), {})
        self.assertEqual(V.stored_delta({"쌀": 5}, {"쌀": 1}), {})         # 줄어든 것(새 게임 등)은 알리지 않음

    def test_card_blocked(self):
        ripe, growing = {"stage": 3}, {"stage": 2}
        self.assertTrue(V.card_blocked(ripe, True))
        self.assertFalse(V.card_blocked(ripe, False))
        self.assertFalse(V.card_blocked(growing, True))


def ripe(g, name):
    st = g.crop_state(name)
    st["stage"], st["progress"] = 3, 0.0
    return st


class NoticeWindowTest(WindowCase):
    def window(self, mini=False, **farm_over):
        farm = new_farm()
        farm.update(farm_over)
        self.write_save(0, dict(SETTINGS, mini=mini), farm)
        win = self.make_window()
        win.show()
        APP.processEvents()
        return win

    def tearDown(self):
        tips.hide_all()
        super().tearDown()

    def card(self, win, name):
        return next(c for c in win.strip.cards if c.crop_id == name)

    def test_harvest_pops_and_updates_badge(self):
        win = self.window()
        badge, card = win.topbar.basket, self.card(win, "데이지")
        self.assertEqual(badge.lbl.text(), "0/100")
        self.assertFalse(badge.bumping())
        ripe(win.game, "데이지")
        win.refresh_all()
        self.assertTrue(card.pop.isHidden())
        card.btn.click()
        APP.processEvents()
        self.assertEqual(badge.lbl.text(), "1/100")
        self.assertTrue(badge.bumping())
        self.assertTrue(card.pop.isVisible() and card.pop.running())
        self.assertEqual(card.pop.n, 1)
        card.grab()                                       # 그리는 중에 오류 없음
        # 움직이는 중에 또 담기면 글자 하나로 합침
        ripe(win.game, "데이지")
        card.btn.click()
        APP.processEvents()
        self.assertEqual(card.pop.n, 2)
        self.assertEqual(len([c for c in win.strip.cards if c.pop.isVisible()]), 1)
        card.pop.anim.setCurrentTime(card.pop.anim.duration())     # 끝나면 숨고 수는 처음부터
        APP.processEvents()
        self.assertTrue(card.pop.isHidden())
        self.assertEqual(card.pop.n, 0)

    def test_auto_and_remote_bulk_coalesce(self):
        win = self.window(auto=True)
        win.ctl.remote_input(1000, 0)                      # 같이 치는 기기에서 한꺼번에: 여러 바퀴 담김
        win.ctl.flush()
        APP.processEvents()
        card = self.card(win, "데이지")
        n = win.game.basket_count["데이지"]
        self.assertGreater(n, 1)
        self.assertEqual(card.pop.n, n)
        self.assertEqual(win.topbar.basket.lbl.text(), f"{win.game.basket_used()}/100")

    def test_full_overlay_and_emphasis(self):
        crops = [new_crop("데이지"), new_crop("쌀")]
        win = self.window(crops=crops, basket={"cap": 100, "crops": {"쌀": {"n": {"1": 100}, "coins": 2000}}})
        ripe(win.game, "데이지")
        win.refresh_all()
        badge = win.topbar.basket
        self.assertTrue(badge.full)
        self.assertEqual(badge.lbl.objectName(), "basketfull")
        self.assertIn("꽉 찼어요", badge.toolTip())
        self.assertEqual(badge.lbl.palette().color(badge.lbl.foregroundRole()).name(), BASKET_FULL_RED)   # 스킨과 상관없는 경고색
        daisy, rice = self.card(win, "데이지"), self.card(win, "쌀")
        self.assertTrue(daisy.full_overlay.isVisible())    # 다 자란 채 멈춤
        self.assertTrue(rice.full_overlay.isHidden())      # 자라는 중이면 덧칠 없음
        daisy.grab()
        self.shot(win, "normal_full.png")
        # 팔면 바로 풀림
        self.assertIsNotNone(win.ctl.sell("쌀"))
        APP.processEvents()
        self.assertFalse(badge.full)
        self.assertEqual(badge.lbl.objectName(), "basket")
        self.assertTrue(daisy.full_overlay.isHidden())
        # 칸을 늘려도 풀림
        win.game.farm["basket"]["crops"]["쌀"] = {"n": {"1": 100}, "coins": 2000}
        win.refresh_all()
        self.assertTrue(daisy.full_overlay.isVisible())
        win.game.farm["coins"] = 10 ** 6
        self.assertTrue(win.ctl.buy("basket"))
        APP.processEvents()
        self.assertTrue(daisy.full_overlay.isHidden())
        self.assertEqual(badge.lbl.text(), "100/200")

    def test_click_badge_opens_basket(self):
        win = self.window()
        badge = win.topbar.basket
        self.assertIsNone(win.basket_win)
        pos = badge.lbl.mapTo(win, QPoint(2, badge.lbl.height() // 2))
        QTest.mouseClick(win, Qt.LeftButton, Qt.NoModifier, pos)
        APP.processEvents()
        self.assertTrue(win.basket_win is not None and win.basket_win.isVisible())

    @unittest.skipUnless(os.name == "nt", "실제 앱 글꼴(맑은 고딕)으로 잴 때만")
    def test_big_numbers_fit(self):
        """큰 숫자(코인·보석·총 횟수)와 최대 칸 2,000/2,000 에서도 상단 바가 창 너비를 넘지 않고 버튼이 다 보임"""
        win = self.window(coins=987654321987, gems=99999999,
                          basket={"cap": 2000, "crops": {"쌀": {"n": {"1": 2000}, "coins": 2000}}})
        win.game.total = 987654321987
        win.ctl.debug_boost("crop", "b2")                 # 부스트 두 줄도 켠 채로 (상단 바가 가장 넓을 때)
        win.ctl.debug_boost("level", 2)
        win.update_boosts()
        win.refresh_all()
        for _ in range(5):                                 # 글자가 바뀐 뒤 레이아웃이 다시 맞춰질 때까지 (몇 번 돌아야 함)
            APP.processEvents()
        tb = win.topbar
        self.assertEqual(tb.basket.lbl.text(), "2,000/2,000")
        self.assertLessEqual(tb.sizeHint().width(), win.width())
        right = tb.mapTo(win, QPoint(tb.width(), 0)).x()
        for btn in tb.buttons.values():
            self.assertLessEqual(btn.mapTo(win, QPoint(btn.width(), 0)).x(), right)
        for lb in (tb.basket.lbl, tb.total_lbl, tb.money["coin"]["lbl"], tb.money["gem"]["lbl"],
                   tb.bw["crop"]["text"], tb.bw["level"]["text"]):
            self.assertGreaterEqual(lb.width(), lb.sizeHint().width(), lb.text())     # 글자가 잘리지 않음
        self.shot(win, "normal_big.png")

    def test_mini_icon_and_no_pop_after_mini(self):
        win = self.window(mini=True, basket={"cap": 100, "crops": {"쌀": {"n": {"1": 100}, "coins": 2000}}})
        self.assertTrue(win.mini)
        icon = win.mini_page.basket
        self.assertTrue(icon.isVisible())
        self.assertTrue(icon.full)
        self.assertEqual(icon.stage, "full")
        self.assertIn("꽉 찼어요", icon.toolTip())
        icon.grab()
        self.shot(win, "mini_full.png")
        win.ctl.sell("쌀")
        APP.processEvents()
        self.assertFalse(icon.full)
        self.assertEqual(icon.stage, "empty")
        # 미니에서 담긴 것은 기본 화면으로 돌아와도 띄우지 않음
        ripe(win.game, "데이지")
        win.ctl.harvest("데이지")
        APP.processEvents()
        win.ctl.set_switch("mini", False)
        APP.processEvents()
        self.assertFalse(win.mini)
        self.assertTrue(all(c.pop.isHidden() for c in win.strip.cards))
        self.assertEqual(win.topbar.basket.lbl.text(), "1/100")

    def test_shot_normal(self):
        """보통 상태 그림 (담기는 중 '+1' 이 떠오르는 모습)"""
        win = self.window(basket={"cap": 100, "crops": {"쌀": {"n": {"1": 36}, "coins": 720}}})
        ripe(win.game, "데이지")
        win.ctl.harvest("데이지")
        APP.processEvents()
        card = self.card(win, "데이지")
        card.pop.anim.setCurrentTime(int(card.pop.anim.duration() * 0.3))
        self.shot(win, "normal.png")

    def test_full_on_skins(self):
        """꽉 찬 모습을 여러 스킨(기본 녹색, 배경 그림 봄 들판, 바다 파랑)에서: 경고색이 같고, 그림으로 확인"""
        for skin in ("green", "spring", "blue"):
            full = {"cap": 100, "crops": {"쌀": {"n": {"1": 100}, "coins": 2000}}}
            crops = [new_crop("데이지"), new_crop("쌀")]
            win = self.window(crops=crops, basket=full, skin=skin, skins=["green", skin])
            self.assertEqual(win.ctl.look_ids()[0], skin)
            ripe(win.game, "데이지")
            win.refresh_all()
            APP.processEvents()
            lbl = win.topbar.basket.lbl
            self.assertEqual(lbl.palette().color(lbl.foregroundRole()).name(), BASKET_FULL_RED, skin)
            self.assertTrue(self.card(win, "데이지").full_overlay.isVisible())
            self.shot(win, f"full_{skin}.png")
            win.ctl.set_switch("mini", True)
            APP.processEvents()
            self.assertTrue(win.mini_page.basket.full)
            self.shot(win, f"mini_full_{skin}.png")
            win.hide()                                     # 닫기는 테스트 끝에 (WindowCase 정리)

    def shot(self, win, name):
        folder = os.environ.get("SSALMEOK_SHOTS")
        if folder:
            os.makedirs(folder, exist_ok=True)
            win.grab().save(os.path.join(folder, "basket_" + name))


if __name__ == "__main__":
    unittest.main()
