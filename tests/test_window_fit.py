"""별도 창이 잘리지 않는지, '항상 위' 설정을 따르는지 (offscreen).
스크롤 목록의 내용 최소 폭이 보이는 폭보다 넓으면 카드 오른쪽이 잘립니다 (줄바꿈이 꺼진 긴 글 등)."""
import os
import unittest

from PySide6.QtCore import Qt
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QAbstractButton, QLabel, QScrollArea

from test_admin import APP, AdminUICase
from ssalmeok.ui.widgets.popup import PopupWindow

WINDOWS = [("open_shop", "shop_win"), ("open_gacha", "gacha_win"), ("open_settings", "settings_win"),
           ("open_account", "account_win"), ("open_social", "social_win"), ("open_roles", "roles_win"),
           ("open_admin", "admin_win"), ("open_content_admin", "content_win"), ("open_arcade", "arcade_win"),
           ("open_basket", "basket_win"), ("open_mailbox", "mailbox_win"), ("open_mypage", "mypage_win")]


def setUpModule():
    """offscreen 은 시스템 글꼴을 못 찾아 더 넓은 대체 글꼴로 잴 수 있으므로, 실제 앱 기본 글꼴(맑은 고딕)을 직접 등록
    (이게 없으면 단독으로 돌릴 때만 실패하고 전체로 돌리면 통과하는 식으로 결과가 순서에 따라 달라짐)"""
    for name in ("malgun.ttf", "malgunbd.ttf"):
        path = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", name)
        if os.path.exists(path):
            QFontDatabase.addApplicationFont(path)


def too_wide(w):
    """보이는 스크롤 목록 중 내용이 보이는 폭보다 넓은 것: [(보이는 폭, 내용 폭, 가장 넓은 글)]"""
    out = []
    for sc in w.findChildren(QScrollArea):
        if not sc.isVisible() or sc.widget() is None:
            continue
        vw, mw = sc.viewport().width(), sc.widget().minimumSizeHint().width()
        if mw > vw:
            labels = [lb for lb in sc.widget().findChildren(QLabel) if lb.isVisible()]
            widest = max(labels, key=lambda lb: lb.minimumSizeHint().width(), default=None)
            out.append((vw, mw, widest.text()[:40] if widest else ""))
    return out


class WindowFitTest(AdminUICase):
    def open_all(self, check):
        self.cloud.add_user("u1", "열두자닉네임열두자닉네", role="owner")
        win = self.window()
        self.login_as("u1")
        win.game.coins, win.game.gems = 123456789, 12345
        self.cloud.add_ops_mail(["u1"], title="열두자닉네임열두자닉네" * 3, body="아주 긴 운영 우편 글" * 30, gems=1000,
                                coins=10_000_000, expires_at=self.cloud.server_time() + 86400,
                                items=[{"kind": "animal", "id": f"long_pet_name_{i}", "n": 100} for i in range(20)])
        win.game.farm["basket"] = {"cap": 2000, "crops": {          # 바구니 창: 큰 숫자, 표에 없는 긴 이름
            "데이지": {"n": {str(lv): 99 for lv in range(1, 21)}, "coins": 987654321},
            "아주아주긴이름의서버작물" * 3: {"n": {"999": 1}, "coins": 10 ** 12}}}
        for opener, attr in WINDOWS:
            getattr(win, opener)()
            self.idle()
            w = getattr(win, attr)
            tabs = len(getattr(w, "tab_btns", None) or []) or 1
            for i in range(tabs):
                if tabs > 1:
                    w.select_tab(i)
                    self.idle()
                check(win, f"{opener}[{i}]", w)
            w.close()
        return win

    def test_no_clipping(self):
        bad = []
        self.open_all(lambda win, name, w: bad.extend((name, *b) for b in too_wide(w)))
        self.assertEqual(bad, [])

    def test_tabs_inside_window(self):
        """탭 버튼이 창 오른쪽 밖으로 나가지 않음 (탭이 많으면 두 줄로, 이슈 #90)"""
        bad = []

        def check(win, name, w):
            for b in getattr(w, "tab_btns", None) or []:
                right = b.mapTo(w, b.rect().topRight()).x()
                if b.isVisible() and right > w.width():
                    bad.append((name, b.text(), right, w.width()))
        self.open_all(check)
        self.assertEqual(bad, [])

    def test_popups_follow_topmost(self):
        """'항상 위에 표시'를 끄면 별도 창도 다른 프로그램 위에 뜨지 않고, 켜면 열려 있는 창도 바로 따름"""
        seen = []
        win = self.open_all(lambda win, name, w: seen.append(bool(w.windowFlags() & Qt.WindowStaysOnTopHint)))
        self.assertFalse(win.ctl.switch("topmost"))
        self.assertTrue(seen and not any(seen))
        win.open_shop()
        self.idle()
        shop = win.shop_win
        shop.move(140, 90)
        APP.processEvents()
        pos = shop.pos()
        win.ctl.set_switch("topmost", True)
        APP.processEvents()
        for w in win.findChildren(PopupWindow):
            self.assertTrue(w.windowFlags() & Qt.WindowStaysOnTopHint)
        self.assertTrue(shop.isVisible())
        self.assertEqual(shop.pos(), pos)
        win.open_settings()
        self.idle()
        self.assertTrue(win.settings_win.windowFlags() & Qt.WindowStaysOnTopHint)    # 켠 뒤 새로 연 창
        win.ctl.set_switch("topmost", False)
        APP.processEvents()
        self.assertFalse(shop.windowFlags() & Qt.WindowStaysOnTopHint)
        self.assertTrue(shop.isVisible())


if __name__ == "__main__":
    unittest.main()


class AccountFitTest(AdminUICase):
    def test_merge_choose_fits(self):
        """계정 합치기에서 남길 기록 고르기: 긴 닉네임·큰 숫자여도 카드와 버튼이 창 폭 안에 (이슈 #50)"""
        from ssalmeok.core.farm import new_farm
        from ssalmeok.net import sync as S
        self.cloud.add_user("u1", "열두자닉네임열두자닉네", role="owner", providers=("google", "kakao"))
        win = self.window()
        self.login_as("u1")
        win.open_account()
        self.idle()
        aw, svc = win.account_win, win.ctl.online
        farm = new_farm()
        farm["coins"], farm["gems"] = 987654321098, 12345678
        summ = S.summary(123456789012, farm, "2026-12-06T12:00:00+00:00")
        svc.merge = {"step": "choose", "nickname": "열두자닉네임열두자닉네", "primary": summ, "secondary": summ}
        aw.refresh()
        self.idle()
        self.assertEqual(too_wide(aw), [])
        texts = [b.text() for b in aw.findChildren(QAbstractButton) if b.isVisible()]
        for t in ("이 계정 기록 남기기", "합칠 계정 기록 남기기", "그만두기"):
            self.assertIn(t, texts)

    def test_main_device_notice_fits(self):
        """주 기기 + 같이 치는 기기 + 백업 파일 이름이 든 안내: 띄어쓰기 없는 긴 낱말도 창 폭 안에서 줄을 바꿈 (이슈 #50)"""
        self.cloud.add_user("u1", "스승사미", role="owner", providers=("google", "kakao"))
        win = self.window()
        self.login_as("u1")
        win.open_account()
        self.idle()
        aw, svc = win.account_win, win.ctl.online
        svc.notice = ("다른 기기(AL03255267)에서 하고 있어서 같이 치기로 켰어요. 여기서 친 횟수도 같은 농장에 더해져요. "
                      "고르지 않은 기록은 저장 폴더에 data.json.sync-20261206-131327-local.bak 로 남겨 두었어요. "
                      "설정 > 기록 > 불러오기로 다시 쓸 수 있어요.")
        svc.helpers = ["AL03255267", "DESKTOP-VERYLONGNAME"]
        svc.status = "synced"
        aw.refresh()
        self.idle()
        texts = [lb.text().replace("​", "") for lb in aw.findChildren(QLabel) if lb.isVisible()]
        self.assertTrue(any("같이 치는 기기: AL03255267" in t for t in texts))
        self.assertTrue(any("data.json.sync-20261206-131327-local.bak" in t for t in texts))   # 보이는 글자는 그대로
        if os.environ.get("SSALMEOK_SHOTS"):
            aw.grab().save(os.path.join(os.environ["SSALMEOK_SHOTS"], "account_main_device.png"))
        self.assertEqual(too_wide(aw), [])
