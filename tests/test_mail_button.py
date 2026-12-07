"""기본 화면 상단 우편함 버튼과 새 우편 말풍선 테스트 (이슈 #100, #101).
- view/arcade.py 의 mail_button (Qt 없음): 로그인했을 때만 보이고, 받을 우편이 있으면 빨간 점, 말풍선 '우편함 (N)'
- 그림 파일: btn_mail.png / btn_mail_pressed.png (16px, 누른 모양은 두 줄 아래로)
- 창 (offscreen, 가짜 서버): 로그인 전 숨김 → 로그인하면 보임 → 우편이 오면 빨간 점 → 누르면 우편함 → 받으면 점이 사라짐,
  상단 바가 1008px 안에 들어감 (가장 넓을 때)
환경 변수 SSALMEOK_SHOTS 에 폴더를 주면 기본 화면(점 없음·점 있음, 여러 스킨) 그림을 저장합니다.
실행:  uv run python -m unittest discover tests -p test_mail_button.py"""
import os
import unittest

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from test_arcade_ui import ArcadeUICase
from test_window import APP

from PySide6.QtCore import QEvent, QPoint, Qt, QVariantAnimation  # noqa: E402
from PySide6.QtGui import QColor, QImage  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from ssalmeok.ui.widgets.dialog import AppDialog  # noqa: E402

from ssalmeok.core.balance.cosmetics import FONTS  # noqa: E402
from ssalmeok.paths import resource_path  # noqa: E402
from ssalmeok.ui.theme.style import register_fonts  # noqa: E402
from ssalmeok.ui.main.mail_fx import HOP_MS  # noqa: E402
from ssalmeok.ui.theme.consts import BASKET_FULL_RED  # noqa: E402
from ssalmeok.ui.widgets.pixel_button import PixelButton  # noqa: E402
from ssalmeok.view.arcade import mail_button  # noqa: E402


def setUpModule():
    """상단 바 너비를 실제 앱 글꼴로 재도록 맑은 고딕을 직접 등록 (test_window_fit 과 같은 까닭)"""
    from PySide6.QtGui import QFontDatabase
    for name in ("malgun.ttf", "malgunbd.ttf"):
        path = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", name)
        if os.path.exists(path):
            QFontDatabase.addApplicationFont(path)


class MailButtonViewTest(unittest.TestCase):
    def test_states(self):
        self.assertEqual(mail_button(False, 3), (False, False, "우편함"))      # 로그인 전: 숨김 (받을 수도 없음)
        self.assertEqual(mail_button(True, 0), (True, False, "우편함"))
        self.assertEqual(mail_button(True, 2), (True, True, "우편함 (2)"))
        self.assertEqual(mail_button(True, 1234), (True, True, "우편함 (1,234)"))

    def test_images(self):
        """누른 모양은 평소 그림을 두 줄 아래로 민 것 (다른 상단 버튼과 같은 누름 높이)"""
        normal = QImage(resource_path(os.path.join("images", "btn_mail.png")))
        pressed = QImage(resource_path(os.path.join("images", "btn_mail_pressed.png")))
        self.assertEqual((normal.width(), normal.height()), (16, 16))
        self.assertEqual((pressed.width(), pressed.height()), (16, 16))

        def top(im):
            return min(y for y in range(16) for x in range(16) if im.pixelColor(x, y).alpha() > 0)
        self.assertEqual(top(pressed), top(normal) + 2)


def has_color(img, color, x0, y0, x1, y1):
    want = QColor(color)
    return any(img.pixelColor(x, y).rgb() == want.rgb() for y in range(y0, y1) for x in range(x0, x1))


class MailButtonTest(ArcadeUICase):
    def mail(self, rid=1, gems=50, rank=1, uid="u1"):
        self.cloud.arcade_mail.append({"id": rid, "user_id": uid, "game": "word_rain", "week": self.cloud.arcade_week(1),
                                       "gems": gems, "rank": rank, "claimed_at": None})

    def badge_shown(self, btn):
        img = btn.grab().toImage()
        side = img.width()
        return has_color(img, BASKET_FULL_RED, side - side // 3, 0, side, side // 3)

    def test_flow(self):
        win = self.window()
        btn = win.topbar.buttons["mail"]
        self.assertIsInstance(btn, PixelButton)
        self.assertFalse(btn.isVisible())                                  # 로그인 전에는 없음 (우클릭 메뉴와 같음)
        self.login_as("u1")
        self.assertTrue(btn.isVisible())
        self.assertIsNone(btn.badge)
        self.assertFalse(self.badge_shown(btn))
        self.assertEqual(btn.toolTip(), "우편함")
        order = list(win.topbar.buttons)                                  # 대메뉴와 설정 사이
        self.assertEqual(order[:3], ["menu", "mail", "settings"])
        x = {k: win.topbar.buttons[k].mapTo(win, QPoint(0, 0)).x() for k in order[:3]}
        self.assertLess(x["menu"], x["mail"])
        self.assertLess(x["mail"], x["settings"])
        self.shot(win, "main_mail")

        self.mail(rid=1)
        self.mail(rid=2, rank=2, gems=30)
        win.ctl.arcade.refresh()
        self.idle()
        self.assertEqual(btn.badge, BASKET_FULL_RED)
        self.assertTrue(self.badge_shown(btn))
        self.assertEqual(btn.toolTip(), "우편함 (2)")
        self.shot(win, "main_mail_unclaimed")

        btn.click()                                                       # 누르면 우편함
        self.idle()
        self.idle()
        self.assertIsNotNone(win.mailbox_win)
        self.assertTrue(win.mailbox_win.isVisible())
        win.mailbox_win.close()

        win.ctl.arcade.claim()
        self.idle()
        self.idle()
        self.assertIsNone(btn.badge)                                      # 다 받으면 점이 사라짐
        self.assertEqual(btn.toolTip(), "우편함")

    def arrive(self, win, n=2):
        for i in range(n):
            self.mail(rid=i + 1, rank=i + 1, gems=50 - 10 * i)
        win.ctl.arcade.refresh()
        self.idle()

    def test_bubble(self):
        """새 우편 (이슈 #101): 버튼이 튀고 아래로 말풍선 (꼬리가 버튼 쪽, 창 안), 안내 상자 없음"""
        win = self.window()
        self.login_as("u1")
        btn, fx = win.topbar.buttons["mail"], win.mail_fx
        self.assertFalse(fx.bubble.isVisible())
        self.arrive(win)
        bub = fx.bubble
        self.assertTrue(bub.isVisible())
        self.assertEqual((bub.title.text(), bub.sub.text()), ("주간 보상 우편이 2개 왔어요", "눌러서 우편함 열기"))
        self.assertEqual([w for w in APP.topLevelWidgets() if isinstance(w, AppDialog) and w.isVisible()], [])
        bc = btn.mapTo(win, QPoint(btn.width() // 2, btn.height()))
        top_left = bub.mapTo(win, QPoint(0, 0))
        self.assertGreaterEqual(top_left.y(), bc.y())                     # 버튼 아래
        self.assertEqual(top_left.x() + bub.tail_x, bc.x())                # 꼬리 끝이 버튼 가운데
        self.assertGreaterEqual(top_left.x(), 0)
        self.assertLessEqual(top_left.x() + bub.width(), win.width())      # 창 안
        self.assertEqual(fx.hop.anim.state(), QVariantAnimation.Running)  # 통통
        fx.hop.anim.setCurrentTime(HOP_MS // 4)
        self.assertGreater(btn.lift, 0)
        self.shot(win, "main_mail_hop")
        fx.hop.anim.setCurrentTime(HOP_MS)
        APP.processEvents()
        self.assertEqual(btn.lift, 0)
        bub.fade.setCurrentTime(bub.fade.duration())
        self.shot(win, "main_mail_bubble")
        self.assertTrue(bub.stay.isActive())

        QApplication.sendEvent(bub, QEvent(QEvent.Enter))                  # 마우스를 올려 두면 그대로
        self.assertFalse(bub.stay.isActive())
        QApplication.sendEvent(bub, QEvent(QEvent.Leave))
        self.assertTrue(bub.stay.isActive())
        bub.stay.stop()
        bub.fade_out()                                                    # 시간이 지나면 흐려지며 사라짐
        bub.fade.setCurrentTime(bub.fade.duration())
        APP.processEvents()
        self.assertFalse(bub.isVisible())
        self.assertTrue(self.badge_shown(btn))                            # 빨간 점은 남음
        self.shot(win, "main_mail_dot_only")

        win.ctl.arcade.mail_arrived.emit("우편이 1개 왔어요")             # 다시 오면 다시 뜨고, 누르면 우편함
        APP.processEvents()
        self.assertTrue(bub.isVisible())
        QTest.mouseClick(bub, Qt.LeftButton)
        self.idle()
        self.idle()
        self.assertFalse(bub.isVisible())
        self.assertTrue(win.mailbox_win.isVisible())

    def test_bubble_gone_after_claim(self):
        win = self.window()
        self.login_as("u1")
        self.arrive(win, 1)
        self.assertTrue(win.mail_fx.bubble.isVisible())
        win.ctl.arcade.claim()
        self.idle()
        self.idle()
        self.assertFalse(win.mail_fx.bubble.isVisible())

    def test_mini_no_bubble(self):
        """미니에서는 말풍선 없이 (기본 화면으로 돌아오면 빨간 점)"""
        win = self.window()
        self.login_as("u1")
        win.ctl.set_switch("mini", True)
        APP.processEvents()
        self.arrive(win, 1)
        self.assertFalse(win.mail_fx.bubble.isVisible())
        win.ctl.set_switch("mini", False)
        APP.processEvents()
        self.assertFalse(win.mail_fx.bubble.isVisible())
        self.assertTrue(self.badge_shown(win.topbar.buttons["mail"]))

    def test_badge_on_skins(self):
        """빨간 점은 스킨과 상관없이 같은 색 (어두운 테두리로 어느 바탕에서도 보임)"""
        self.mail()
        win = self.window()
        self.login_as("u1")
        win.ctl.arcade.refresh()
        self.idle()
        for skin in ("green", "spring", "blue", "study"):
            win.game.farm["skins"] = sorted(set(win.game.farm["skins"]) | {skin})
            win.ctl.set_skin(skin)
            APP.processEvents()
            btn = win.topbar.buttons["mail"]
            self.assertTrue(self.badge_shown(btn), skin)
            self.shot(win, f"main_mail_unclaimed_{skin}")

    def test_fits_widest(self):
        """로그인해서 우편함 버튼·동기화 표시까지 있어도 상단 바가 기본 화면 너비(1008px) 안에 들어감 (어느 글꼴로도,
        큰 숫자, 부스트 두 줄, 바구니 가득, 배율 표시. 로그인 전 더 큰 총 횟수는 test_basket_notice·test_ui_fixes)"""
        register_fonts()
        fonts = [f["id"] for f in FONTS if f["ok"]]
        self.mail()
        win = self.window()
        self.login_as("u1")
        win.ctl.arcade.refresh()
        self.idle()
        win.mail_fx.dismiss()
        g = win.game
        g.farm["coins"], g.farm["gems"] = 987654321987, 98765432
        g.farm["fonts"] = sorted(set(g.farm["fonts"]) | set(fonts))
        g.farm["basket"] = {"cap": 2000, "crops": {"쌀": {"n": {"1": 2000}, "coins": 2000}}}
        g.total = 99_999_999                               # 몇 년 친 수
        g.exp = 18_300_001                                 # 아래 글자가 가장 긴 레벨: '다음 레벨까지 599,999'
        win.ctl.debug_boost("crop", "b2")
        win.ctl.debug_boost("level", 2)
        g.set_rates({"exp": 2, "grow": 1.5, "coin": 3, "gem": 2})
        for fid in fonts:
            win.ctl.set_font(fid)
            win.update_boosts()
            win.refresh_all()
            for _ in range(5):
                APP.processEvents()
            tb = win.topbar
            self.assertTrue(tb.buttons["mail"].isVisible())
            self.assertTrue(tb.sync_dot.isVisible())
            self.assertLessEqual(tb.layout().minimumSize().width(), tb.width(), fid)     # 넘치면 버튼이 눌려 밀림
            for key, b in tb.buttons.items():
                self.assertLessEqual(b.mapTo(win, QPoint(b.width(), 0)).x(), win.width(), (fid, key))
            for lb in (tb.basket.lbl, tb.total_lbl, tb.money["coin"]["lbl"], tb.money["gem"]["lbl"],
                       tb.bw["crop"]["text"], tb.bw["level"]["text"]):
                self.assertGreaterEqual(lb.width(), lb.sizeHint().width(), (fid, lb.text()))     # 글자가 잘리지 않음
            self.shot(win, f"main_mail_widest_{fid}")

if __name__ == "__main__":
    unittest.main()
