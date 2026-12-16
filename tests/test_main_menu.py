"""대메뉴 테스트 (이슈 #28 기본 화면 상단 대메뉴, #29 우클릭 메뉴). 목록 규칙(view/menu.py)은 Qt 없이,
상단 버튼·펼침 판·우클릭 메뉴·항상 위에 표시는 offscreen 창으로 확인합니다.
환경 변수 SSALMEOK_SHOTS 에 폴더를 주면 상단 바(판 닫힘/열림)·판·우클릭 메뉴 그림을 저장합니다 (예: .ai/menu).
실행:  uv run python -m unittest tests.test_main_menu"""
import os
import unittest
from unittest import mock

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtTest import QTest

from ssalmeok.ui.theme.consts import BTN_IMG, MENU_BTN, NORMAL_W
from ssalmeok.ui.widgets import tips
from ssalmeok.ui.widgets.pixel_button import PixelButton
from ssalmeok.view.menu import MENU_COLS, MENU_ITEMS, OFFLINE, SOON, menu_entries, menu_rows
from test_ui_fixes import Case
from test_window import APP

NAMES = ["상점", "뽑기", "바구니", "오락실", "도전과제", "마이페이지", "순위", "도움말", "공지"]
NOT_READY = {"help"}                    # 도전과제는 퀘스트 창 (이슈 #160·#161)
MENU_BY_ID = {i["id"]: i for i in MENU_ITEMS}


def setUpModule():
    if os.environ.get("SSALMEOK_SHOTS"):            # 그림에 한글이 보이게 내장 글꼴을 먼저 등록
        from ssalmeok.ui.theme.style import register_fonts
        register_fonts()


def shot(widget_or_pixmap, name):
    folder = os.environ.get("SSALMEOK_SHOTS")
    if folder:
        os.makedirs(folder, exist_ok=True)
        pm = widget_or_pixmap if isinstance(widget_or_pixmap, QPixmap) else widget_or_pixmap.grab()
        pm.save(os.path.join(folder, f"{name}.png"))


# ---------- 목록 규칙 (Qt 없음) ----------
class MenuDataTest(unittest.TestCase):
    def test_order_names_icons(self):
        self.assertEqual([i["name"] for i in MENU_ITEMS], NAMES)          # 이슈 #155 의 3x3, 순서는 시안대로 (#206)
        icons = {i["id"]: i["icon"] for i in MENU_ITEMS}
        self.assertEqual((icons["achievements"], icons["account"], icons["ranking"]), ("trophy", "friends", "stats"))
        self.assertEqual(len({i["id"] for i in MENU_ITEMS}), len(MENU_ITEMS))
        self.assertEqual([i["id"] for i in MENU_ITEMS], ["shop", "gacha", "basket", "arcade", "achievements",
                                                         "account", "ranking", "help", "notice"])       # id 는 그대로 (계정 -> 마이페이지는 이름만)

    def test_not_ready_items(self):
        e = {x["id"]: x for x in menu_entries()}
        self.assertEqual({k for k, x in e.items() if not x["enabled"]}, NOT_READY)
        self.assertEqual(e["help"]["why"], SOON)
        self.assertEqual(e["help"]["tip"], "도움말 (준비 중)")
        self.assertEqual(e["help"]["label"], "도움말 (준비 중)")
        self.assertEqual((e["achievements"]["tip"], e["achievements"]["label"]), ("도전과제", "도전과제"))
        self.assertTrue(e["basket"]["enabled"])                             # 바구니 창 (#31)
        self.assertEqual((e["shop"]["tip"], e["shop"]["label"]), ("상점", "상점"))

    def test_online_off_blocks_mypage_and_ranking(self):
        e = {x["id"]: x for x in menu_entries(online=False)}
        self.assertEqual({k for k, x in e.items() if x["why"] == OFFLINE}, {"ranking"})   # 마이페이지는 열림 (이슈 #156)
        self.assertTrue(e["account"]["enabled"])
        self.assertTrue(e["shop"]["enabled"])

    def test_actions_limit(self):
        """이어진 동작이 없으면 준비 중 (바구니 창이 생기면 동작만 이으면 켜짐: 이슈 #31)"""
        e = {x["id"]: x for x in menu_entries(actions={"shop"})}
        self.assertEqual({k for k, x in e.items() if x["enabled"]}, {"shop"})
        with mock.patch.dict(MENU_BY_ID["basket"], {"ready": True}):
            self.assertTrue(next(x for x in menu_entries(actions={"basket"}) if x["id"] == "basket")["enabled"])

    def test_rows(self):
        rows = menu_rows(menu_entries())
        self.assertEqual([len(r) for r in rows], [MENU_COLS] * 3)
        self.assertEqual([[x["name"] for x in r] for r in rows], [NAMES[0:3], NAMES[3:6], NAMES[6:9]])
        self.assertEqual(menu_rows([1, 2, 3, 4], 3), [[1, 2, 3], [4]])


# ---------- 기본 화면 상단 버튼 / 대메뉴 판 ----------
class TopBarMenuTest(Case):
    def setUp(self):
        super().setUp()
        p = mock.patch("ssalmeok.ui.main.menu_panel.screen_area", return_value=None)   # offscreen 화면(800x600)에 밀리지 않게
        p.start()
        self.addCleanup(p.stop)

    def test_top_buttons(self):
        win = self.window()
        tb = win.topbar
        self.assertEqual(list(tb.buttons), ["menu", "mail", "settings", "minimize", "close"])   # 우편함: 로그인했을 때만 보임 (이슈 #100)
        self.assertTrue(tb.buttons["mail"].isHidden())
        for key, btn in tb.buttons.items():
            self.assertIsInstance(btn, PixelButton, key)            # 새 도트 그림 (평소 / 누른 모양)
            self.assertEqual((btn.width(), btn.height()), (BTN_IMG, BTN_IMG))
            self.assertIsNot(btn.normal, btn.pressed)
        b = tb.buttons["settings"]
        self.assertIs(b.shown_pixmap(), b.normal)
        b.setDown(True)
        self.assertIs(b.shown_pixmap(), b.pressed)
        b.setDown(False)
        self.assertEqual(win.width(), NORMAL_W)
        right = tb.buttons["close"].mapTo(win, QPoint(tb.buttons["close"].width(), 0)).x()
        self.assertLessEqual(right, NORMAL_W - 16)
        # 버튼이 줄면서 재화·부스트·초당 횟수 칸이 오른쪽으로: 재화 칸 오른쪽 끝이 대메뉴 버튼 바로 앞
        money = tb.money["coin"]["lbl"].parentWidget().parentWidget()
        gap = tb.buttons["menu"].mapTo(win, QPoint(0, 0)).x() - money.mapTo(win, QPoint(money.width(), 0)).x()
        self.assertLess(gap, 40)
        self.assertGreater(tb.cps_lbl.mapTo(win, QPoint(0, 0)).x(), 500)     # 재화 왼쪽에 바구니 표시가 들어와 조금 왼쪽 (#56)
        shot(win, "main_menu_closed")

    def test_open_close_and_pick(self):
        win = self.window()
        panel = win.menu_panel
        menu_btn = win.topbar.buttons["menu"]
        self.assertFalse(panel.isVisible())
        menu_btn.click()
        APP.processEvents()
        self.assertTrue(panel.isVisible())
        self.assertTrue(menu_btn.held)                              # 판이 열린 동안은 누른 모양
        self.assertEqual(list(panel.buttons), [i["id"] for i in MENU_ITEMS])
        for item in menu_entries():
            b = panel.buttons[item["id"]]
            self.assertIsInstance(b, PixelButton)
            self.assertEqual(b.width(), MENU_BTN)
            self.assertEqual(b.toolTip(), item["tip"])              # 마우스를 올리면 이름 (준비 중이면 그 표시)
        # 판은 대메뉴 버튼 바로 아래, 오른쪽 끝을 맞춤
        g = menu_btn.mapToGlobal(QPoint(menu_btn.width(), menu_btn.height()))
        self.assertEqual(panel.x() + panel.width(), g.x())
        self.assertGreater(panel.y(), g.y() - 1)
        # 판 그림 (창 그림 위에 겹쳐서)
        base = win.grab()
        canvas = QPixmap(base.size())
        canvas.fill(QColor("black"))
        p = QPainter(canvas)
        p.drawPixmap(0, 0, base)
        p.drawPixmap(panel.pos() - win.mapToGlobal(QPoint(0, 0)), panel.grab())
        p.end()
        shot(canvas, "main_menu_open")
        shot(panel, "menu_panel")
        # 준비 중 항목은 흐리게 (view/menu.py 의 ready 로 정함), 나머지는 보통 모양
        self.assertEqual({k for k, b in panel.buttons.items() if b.dimmed}, NOT_READY)
        self.assertEqual(panel.buttons["help"].cursor().shape(), Qt.ArrowCursor)
        # 준비 중 항목: 눌러도 아무 일 없음, 판은 그대로
        before = [w for w in win.popups() if w.isVisible()]
        panel.buttons["help"].click()
        APP.processEvents()
        self.assertTrue(panel.isVisible())
        self.assertEqual([w for w in win.popups() if w.isVisible()], before)
        tips._show(panel.buttons["help"])
        self.assertEqual(tips._tip.text(), "도움말 (준비 중)")
        # 상점: 판을 닫고 상점 창
        panel.buttons["shop"].click()
        APP.processEvents()
        self.assertFalse(panel.isVisible())
        self.assertFalse(menu_btn.held)
        self.assertTrue(win.shop_win.isVisible())
        win.shop_win.close()
        # 대메뉴 버튼을 다시 누르면 닫힘
        win.toggle_menu()
        self.assertTrue(panel.isVisible())
        win.toggle_menu()
        self.assertFalse(panel.isVisible())

    def test_menu_button_stays_pressed_without_flicker(self):
        """대메뉴 버튼을 누르고 떼는 동안 눌린 모양이 중간에 평소로 돌아가지 않음 (이슈 #107).
        QAbstractButton 은 뗄 때 눌림을 풀고 곧바로 다시 그린 뒤 clicked 를 보내므로, 판이 열려 held 를 켜기 전에
        평소 모양이 한 번 그려졌음. 눌림 -> 뗌(released) -> clicked -> 판 열림 -> 판 닫힘 순서로 그 순간마다 보이는 모양을 모음"""
        win = self.window()
        btn = win.topbar.buttons["menu"]
        panel = win.menu_panel
        seen = []

        def note(label):
            seen.append((label, "P" if btn.shown_pixmap() is btn.pressed else "N"))
        btn.released.connect(lambda: note("released"))     # 이 직후 Qt 가 그 모양으로 바로 다시 그림
        btn.clicked.connect(lambda: note("clicked"))
        at = btn.rect().center()
        QTest.mousePress(btn, Qt.LeftButton, Qt.NoModifier, at)
        note("pressed")                                     # (PixelButton.pressed 는 그림 이름이라 신호가 아님)
        QTest.mouseRelease(btn, Qt.LeftButton, Qt.NoModifier, at)
        note("opened")
        APP.processEvents()
        note("settled")
        self.assertTrue(panel.isVisible())
        self.assertEqual([s for _, s in seen], ["P"] * 5, seen)
        panel.close()                                       # 닫히면 평소 모양으로
        self.assertIs(btn.shown_pixmap(), btn.normal)
        self.assertFalse(btn.held)
        # 다른 상단 버튼은 뗄 때 바로 평소 모양 (잡아 두지 않음)
        other = win.topbar.buttons["settings"]
        self.assertFalse(other.hold_on_release)
        # 판이 안 열리면 잡아 둔 모양을 풂
        with mock.patch.object(panel, "open_under", lambda anchor: None):
            QTest.mousePress(btn, Qt.LeftButton, Qt.NoModifier, at)
            QTest.mouseRelease(btn, Qt.LeftButton, Qt.NoModifier, at)
            APP.processEvents()
        self.assertFalse(panel.isVisible())
        self.assertFalse(btn.held)

    def test_dimmed_drawing(self):
        """흐린 버튼은 같은 그림보다 옅게 그려지고, 눌러도 누른 모양으로 바뀌지 않음"""
        win = self.window()
        win.toggle_menu()
        APP.processEvents()
        b = win.menu_panel.buttons["help"]
        dim = b.grab().toImage()
        b.set_dimmed(False)
        full = b.grab().toImage()
        b.set_dimmed(True)
        x, y = MENU_BTN // 2, MENU_BTN // 2
        self.assertNotEqual(dim.pixelColor(x, y), full.pixelColor(x, y))
        b.setDown(True)
        self.assertIs(b.shown_pixmap(), b.normal)
        b.setDown(False)

    def test_ready_undims(self):
        """ready 를 켜고 동작을 이으면 흐린 모양이 저절로 풀림 (바구니 #31 이 이렇게 켜짐)"""
        win = self.window()
        actions = {"shop": win.open_shop, "help": lambda: None}
        with mock.patch.dict(MENU_BY_ID["help"], {"ready": True}), mock.patch.object(win, "menu_actions", lambda: actions):
            win.toggle_menu()
            APP.processEvents()
            self.assertFalse(win.menu_panel.buttons["help"].dimmed)
            self.assertTrue(win.menu_panel.buttons["gacha"].dimmed)          # 동작이 이어지지 않은 항목은 흐림

    def test_each_item_opens_window(self):
        win = self.window()
        want = {"gacha": "gacha_win", "basket": "basket_win", "arcade": "arcade_win", "account": "mypage_win",
                "achievements": "quest_win", "ranking": "social_win", "notice": "notice_win"}
        for item_id, attr in want.items():
            win.toggle_menu()
            win.menu_panel.buttons[item_id].click()
            APP.processEvents()
            w = getattr(win, attr)
            self.assertTrue(w is not None and w.isVisible(), item_id)
            w.close()

    def test_click_on_menu_button_closes_without_reopen(self):
        """판이 열린 채 대메뉴 버튼을 누르면 닫히기만 함 (그 누름이 버튼으로 다시 가 판이 또 열리지 않게)"""
        win = self.window()
        win.toggle_menu()
        APP.processEvents()
        panel = win.menu_panel
        btn = win.topbar.buttons["menu"]
        at = panel.mapFromGlobal(btn.mapToGlobal(btn.rect().center()))
        QTest.mousePress(panel, Qt.LeftButton, Qt.NoModifier, at)
        APP.processEvents()
        self.assertFalse(panel.isVisible())
        self.assertTrue(panel.testAttribute(Qt.WA_NoMouseReplay))

    def test_escape_closes(self):
        win = self.window()
        win.toggle_menu()
        APP.processEvents()
        QTest.keyClick(win.menu_panel, Qt.Key_Escape)
        APP.processEvents()
        self.assertFalse(win.menu_panel.isVisible())

    def test_online_off(self):
        win = self.window()
        win.online.enabled = False
        win.toggle_menu()
        b = win.menu_panel.buttons["ranking"]
        self.assertEqual(b.toolTip(), "순위 (온라인 꺼짐)")
        self.assertTrue(b.dimmed)
        b.click()
        APP.processEvents()
        self.assertIsNone(win.social_win)
        self.assertFalse(win.menu_panel.buttons["account"].dimmed)     # 마이페이지는 온라인 기능이 없어도 열림 (통계, 이슈 #156)
        win.run_menu("ranking")                                     # 막힌 항목은 바로 불러도 열리지 않음
        self.assertIsNone(win.social_win)

    def test_mini_unaffected(self):
        win = self.window()
        win.toggle_menu()
        APP.processEvents()
        win.ctl.set_switch("mini", True)
        APP.processEvents()
        self.assertFalse(win.menu_panel.isVisible())               # 기본 화면 버튼에 붙은 판은 닫힘
        self.assertFalse(win.topbar.isVisibleTo(win))
        self.assertFalse(win.mini_page.findChildren(PixelButton))  # 미니 화면에는 그림 버튼이 없음
        shot(win, "mini")


# ---------- 우클릭 메뉴 ----------
class ContextMenuTest(Case):
    @staticmethod
    def texts(menu):
        return ["-" if a.isSeparator() else a.text() for a in menu.actions()]

    def test_structure(self):
        win = self.window()
        menu = win.build_menu()
        self.assertEqual(self.texts(menu), ["메뉴", "항상 위에 표시", "설정", "-", "미니 화면으로", "최소화", "-", "종료"])
        sub = menu.actions()[0].menu()
        self.assertIs(sub.parentWidget(), menu)
        self.assertEqual(self.texts(sub), ["상점", "뽑기", "바구니", "오락실", "도전과제", "마이페이지", "순위",
                                           "도움말 (준비 중)", "공지"])
        self.assertEqual([a.isEnabled() for a in sub.actions()], [x["enabled"] for x in menu_entries()])
        menu.popup(win.mapToGlobal(QPoint(100, 60)))
        APP.processEvents()
        shot(menu, "context_menu")
        sub.popup(win.mapToGlobal(QPoint(260, 60)))
        APP.processEvents()
        shot(sub, "context_menu_sub")
        sub.close()
        menu.close()

    def test_every_item_has_icon(self):
        """항목마다 왼쪽에 그림 (이슈 #272). 권한·상단 바 숨김·미니·디버그에서만 나오는 항목까지"""
        win = self.window({"hide_topbar": True})
        win.debug = True
        svc = win.online
        for mini in (False, True):
            win.set_mode(mini)
            with mock.patch.object(type(svc), "role", new_callable=mock.PropertyMock, return_value="owner"), \
                    mock.patch.object(type(svc), "logged_in", new_callable=mock.PropertyMock, return_value=True):
                menu = win.build_menu()
            acts = [a for a in menu.actions() + menu.actions()[0].menu().actions() if not a.isSeparator()]
            names = [a.text() for a in acts]
            for need in ("권한", "관리", "콘텐츠 관리", "디버그", "종료"):
                self.assertIn(need, names)
            self.assertTrue(any(n.startswith("우편함") for n in names))
            self.assertEqual([a.text() for a in acts if a.icon().isNull() or not a.isIconVisibleInMenu()], [])
            menu.popup(win.mapToGlobal(QPoint(100, 60)))
            APP.processEvents()
            shot(menu, f"context_menu_full_{'mini' if mini else 'normal'}")
            menu.close()

    def test_topmost_icon_shows_state(self):
        """그림이 있으면 체크 표시가 안 보이므로 켜짐·꺼짐 그림이 달라야 함"""
        win = self.window()

        def look():
            act = next(a for a in win.build_menu().actions() if a.text() == "항상 위에 표시")
            return act.icon().pixmap(16, 16).toImage()

        off = look()
        win.ctl.set_switch("topmost", True)
        self.assertNotEqual(look(), off)

    def test_roles_keep_their_place(self):
        win = self.window()
        svc = win.online
        with mock.patch.object(type(svc), "role", new_callable=mock.PropertyMock, return_value="owner"):
            t = self.texts(win.build_menu())
        self.assertEqual(t, ["메뉴", "항상 위에 표시", "설정", "-", "권한", "관리", "콘텐츠 관리", "-",
                             "미니 화면으로", "최소화", "-", "종료"])

    def test_mini_menu_same(self):
        win = self.window({"mini": True})
        t = self.texts(win.build_menu())
        self.assertEqual(t, ["메뉴", "항상 위에 표시", "설정", "-", "기본 화면으로", "최소화", "-", "종료"])

    def test_stay_on_top(self):
        """항상 위에 표시: 창 플래그를 바꾸고 설정(컴퓨터마다 다른 창 설정)에 저장. 창 자리는 그대로, 기본값은 꺼짐"""
        win = self.window()
        self.assertFalse(win.ctl.switch("topmost"))
        act = next(a for a in win.build_menu().actions() if a.text() == "항상 위에 표시")
        self.assertTrue(act.isCheckable())
        self.assertFalse(act.isChecked())
        win.move(123, 45)
        APP.processEvents()
        pos = win.pos()
        act.trigger()
        APP.processEvents()
        self.assertTrue(win.settings["topmost"])
        self.assertTrue(win.windowFlags() & Qt.WindowStaysOnTopHint)
        self.assertTrue(win.isVisible())
        self.assertEqual(win.pos(), pos)
        self.assertTrue(self.read_save()["settings"]["topmost"])    # 바로 저장
        act = next(a for a in win.build_menu().actions() if a.text() == "항상 위에 표시")
        self.assertTrue(act.isChecked())
        win.ctl.set_switch("mini", True)                            # 미니 화면도 같은 창이라 그대로 위에
        APP.processEvents()
        self.assertTrue(win.windowFlags() & Qt.WindowStaysOnTopHint)
        act = next(a for a in win.build_menu().actions() if a.text() == "항상 위에 표시")
        self.assertTrue(act.isChecked())
        act.trigger()                                               # 끄기
        APP.processEvents()
        self.assertFalse(win.settings["topmost"])
        self.assertFalse(win.windowFlags() & Qt.WindowStaysOnTopHint)
        self.assertTrue(win.isVisible())

    def test_stay_on_top_restored_on_start(self):
        win = self.window({"topmost": True})
        self.assertTrue(win.windowFlags() & Qt.WindowStaysOnTopHint)
        win.ctl.set_switch("topmost", False)
        APP.processEvents()
        self.assertFalse(win.windowFlags() & Qt.WindowStaysOnTopHint)


if __name__ == "__main__":
    unittest.main()
