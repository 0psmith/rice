"""닫기(X)를 누르면 트레이로 보내기 (이슈 #109): 규칙(view/tray.py), 창 설정 내보내기, 기본 창의 닫기(ui/main/tray.py, offscreen),
설정 창 일반 탭 스위치, 두 번째로 켠 쌀먹의 '창 보이기' 메시지(Windows). 진짜 트레이는 offscreen 에 없어서 available 을 바꿔 끼웁니다.
테스트 프로세스를 끝내지 않게 QApplication.quit 은 가짜로 바꿉니다."""
import ctypes
import os
import sys
import unittest
from unittest import mock

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from test_window import APP, WindowCase

from PySide6.QtCore import QByteArray, QObject, QTimer, Signal  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel, QSystemTrayIcon  # noqa: E402

import ssalmeok.storage.save as store  # noqa: E402
from ssalmeok.platform import single_instance  # noqa: E402
from ssalmeok.ui.main import tray as tray_ui  # noqa: E402
from ssalmeok.ui.main.tray import TrayKeeper  # noqa: E402
from ssalmeok.ui.widgets.rows import Switch  # noqa: E402
from ssalmeok.view import tray  # noqa: E402


class HeadlessTest(unittest.TestCase):
    """화면 없는 실행(테스트·CI)은 트레이가 없고 묻지도 않음: 코드가 부른 닫기가 상자에 막히지 않음"""
    def test_headless(self):
        self.assertEqual(APP.platformName(), "offscreen")
        self.assertTrue(tray_ui.headless())
        self.assertFalse(TrayKeeper.available(None))


class RulesTest(unittest.TestCase):
    def test_choice(self):
        self.assertIsNone(tray.close_choice({}))
        self.assertIsNone(tray.close_choice(None))
        self.assertIsNone(tray.close_choice({"close_to_tray": 1}))       # bool 만
        self.assertIsNone(tray.close_choice({"close_to_tray": "yes"}))
        self.assertTrue(tray.close_choice({"close_to_tray": True}))
        self.assertIs(tray.close_choice({"close_to_tray": False}), False)

    def test_action(self):
        on, off, unset = {"close_to_tray": True}, {"close_to_tray": False}, {}
        self.assertEqual(tray.close_action(on, True), tray.TRAY)
        self.assertEqual(tray.close_action(off, True), tray.QUIT)
        self.assertEqual(tray.close_action(unset, True), tray.ASK)
        for st in (on, off, unset):
            self.assertEqual(tray.close_action(st, True, quitting=True), tray.QUIT)    # 진짜 끄는 길
            self.assertEqual(tray.close_action(st, False), tray.QUIT)                   # 트레이를 못 쓰면 묻지도 않고 끔

    def test_icon_shown(self):
        self.assertTrue(tray.tray_shown({"close_to_tray": True}, True, False))
        self.assertFalse(tray.tray_shown({"close_to_tray": False}, True, False))
        self.assertFalse(tray.tray_shown({}, True, False))
        self.assertTrue(tray.tray_shown({}, True, True))                 # 숨어 있으면 늘 보임
        self.assertFalse(tray.tray_shown({"close_to_tray": True}, False, True))

    def test_text(self):
        self.assertIn("트레이", tray.switch_title(False))
        self.assertIn("메뉴바", tray.switch_title(True))
        self.assertIn("설정 > 일반", tray.ask_text(False))
        self.assertIn("메뉴바", tray.ask_text(True))
        self.assertIn("쓸 수 없어서", tray.switch_desc(False, False))

    def test_per_computer(self):
        out = store.build_export(0, {"close_to_tray": True, "topmost": True}, {"crops": []})
        self.assertNotIn("close_to_tray", out["settings"])
        merged = store.merge_settings({"close_to_tray": False}, {"close_to_tray": True, "topmost": False})
        self.assertIs(merged["close_to_tray"], False)


class FakeIcon(QObject):
    """진짜 QSystemTrayIcon 대신 (화면 없는 실행·CI 에서 진짜 아이콘·알림 풍선을 만들지 않게)"""
    activated = Signal(object)

    def __init__(self, icon, parent=None):
        super().__init__(parent)
        self.visible = False
        self.messages = []

    def setToolTip(self, text):
        pass

    def setContextMenu(self, menu):
        self.menu = menu

    def show(self):
        self.visible = True

    def hide(self):
        self.visible = False

    def isVisible(self):
        return self.visible

    def showMessage(self, *args):
        self.messages.append(args)


_real_init = TrayKeeper.__init__


def fake_icon_init(self, win):
    _real_init(self, win)
    self.icon_class = FakeIcon


class CloseTest(WindowCase):
    def setUp(self):
        super().setUp()
        self.quit = mock.Mock()
        for p in (mock.patch.object(QApplication, "quit", self.quit),
                  mock.patch.object(TrayKeeper, "available", return_value=True),
                  mock.patch.object(TrayKeeper, "can_ask", return_value=True)):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(APP.setQuitOnLastWindowClosed, True)

    def window(self, settings=None):
        if settings is not None:
            self.write_save(0, settings, {})
        with mock.patch.object(TrayKeeper, "__init__", fake_icon_init):
            win = self.make_window()
        self.addCleanup(setattr, win, "_quitting", True)     # 정리할 때는 진짜 끄는 길로 (먼저 불림)
        win.online.shutdown = mock.Mock()
        win.show()
        APP.processEvents()
        return win

    def test_tray_hides_and_keeps_counting(self):
        win = self.window({"close_to_tray": True})
        self.assertTrue(win.tray.icon.isVisible())               # 골라 두었으면 처음부터 아이콘
        win.open_shop()
        APP.processEvents()
        win.close()
        APP.processEvents()
        self.assertFalse(win.isVisible())
        self.assertFalse(win.shop_win.isVisible())
        self.assertTrue(win.tray.hidden)
        self.quit.assert_not_called()
        win.online.shutdown.assert_not_called()
        before = win.game.total
        win.on_press(3)                                          # 숨어 있어도 계속 셈
        self.assertEqual(win.game.total, before + 3)
        win.tray.on_activated(QSystemTrayIcon.ActivationReason.DoubleClick)         # 아이콘을 두 번 누르면 다시 보임
        APP.processEvents()
        self.assertTrue(win.isVisible())
        self.assertFalse(win.tray.hidden)
        win.quit_app()                                           # 트레이 메뉴·우클릭 메뉴의 종료: 진짜 끔
        self.quit.assert_called_once()
        win.online.shutdown.assert_called_once()
        self.assertFalse(win.tray.icon.isVisible())
        self.assertEqual(len(win.tray.icon.messages), 1)        # 처음 숨길 때 한 번 알림

    def test_quit_when_chosen(self):
        win = self.window({"close_to_tray": False})
        self.assertIsNone(win.tray.icon)
        win.close()
        self.quit.assert_called_once()
        win.online.shutdown.assert_called_once()

    def test_ask_cancel(self):
        win = self.window()
        win.tray.asker = mock.Mock(return_value=None)
        win.close()
        APP.processEvents()
        win.tray.asker.assert_called_once()
        self.assertTrue(win.isVisible())                          # 취소: 창은 그대로
        self.assertNotIn("close_to_tray", win.ctl.settings)
        self.quit.assert_not_called()

    def test_ask_tray_saves(self):
        win = self.window()
        win.tray.asker = mock.Mock(return_value=True)
        win.close()
        APP.processEvents()
        self.assertFalse(win.isVisible())
        self.assertIs(self.read_save()["settings"]["close_to_tray"], True)
        win.tray.show_window()
        win.tray.asker.reset_mock()
        win.close()                                               # 두 번째부터는 묻지 않음
        win.tray.asker.assert_not_called()
        self.assertFalse(win.isVisible())
        self.quit.assert_not_called()

    def test_ask_quit_saves(self):
        win = self.window()
        win.tray.asker = mock.Mock(return_value=False)
        win.close()
        self.quit.assert_called_once()
        self.assertIs(self.read_save()["settings"]["close_to_tray"], False)

    def test_no_tray_quits_without_asking(self):
        win = self.window()
        win.tray.asker = mock.Mock(return_value=True)
        with mock.patch.object(TrayKeeper, "available", return_value=False):
            win.close()
        win.tray.asker.assert_not_called()
        self.quit.assert_called_once()

    def test_real_quit_paths(self):
        win = self.window({"close_to_tray": True})
        with mock.patch.object(win, "quit_requested", return_value=True):     # 로그오프 중
            win.close()
        self.quit.assert_called_once()

    def test_app_quit_event_quits(self):
        """macOS Dock·Cmd+Q 의 종료 (QEvent.Quit -> App.quit_asked): 트레이로 가지 않음"""
        win = self.window({"close_to_tray": True})
        with mock.patch.object(APP, "quit_asked", True, create=True):
            win.close()
        self.quit.assert_called_once()

    def test_restart_quits(self):
        win = self.window({"close_to_tray": True})
        with mock.patch("ssalmeok.update.updater.relaunch"):
            win.restart_app()
        self.quit.assert_called_once()
        with mock.patch("ssalmeok.update.updater.restart"):
            win.restart_for_update("x.exe")
        self.assertTrue(win._quitting)

    def test_admin_restart_quits(self):
        """관리자 권한으로 다시 켜기: 트레이로 숨지 않고 끔 (숨으면 새 프로그램이 이 프로세스를 기다리다 못 켜짐)"""
        win = self.window({"close_to_tray": True})
        with mock.patch("ssalmeok.platform.elevation.relaunch_as_admin", return_value="ok"):
            win.restart_app(admin=True)
        self.quit.assert_called_once()
        self.assertTrue(win._quitting)

    def test_settings_switch(self):
        win = self.window()
        win.open_settings(0)
        w = win.settings_win
        APP.processEvents()
        title = tray.switch_title(sys.platform == "darwin")
        lb = next(lb for lb in w.findChildren(QLabel) if lb.text() == title)
        p = lb.parentWidget()
        while not p.findChildren(Switch):                         # 이름이 있는 카드의 스위치
            p = p.parentWidget()
        switches = p.findChildren(Switch)
        self.assertEqual(len(switches), 1)
        sw = switches[0]
        self.assertFalse(sw.on)                                   # 아직 고르지 않음 = 꺼진 모양
        sw.cb(True)
        APP.processEvents()
        self.assertIs(win.ctl.settings["close_to_tray"], True)
        self.assertTrue(win.tray.icon.isVisible())
        win.ctl.set_switch("close_to_tray", False)
        APP.processEvents()
        self.assertFalse(win.tray.icon.isVisible())

    def test_ask_box(self):
        """진짜 묻는 상자: [트레이로 보내기] -> True, [완전히 끄기] -> False, Esc -> None"""
        win = self.window()
        to_tray, to_quit = tray.ask_tray_button(sys.platform == "darwin"), tray.ASK_QUIT

        def press(text):
            def go():
                box = APP.activeModalWidget()
                if text is None:
                    box.reject()                                  # Esc·✕ 와 같음
                    return
                next(b for b in box.buttons() if b.text() == text).click()
            QTimer.singleShot(0, go)

        press(to_tray)
        self.assertIs(win.tray.ask(), True)
        press(to_quit)
        self.assertIs(win.tray.ask(), False)
        press(None)
        self.assertIsNone(win.tray.ask())


@unittest.skipUnless(os.name == "nt", "Windows 전용 (등록 창 메시지)")
class ActivateMessageTest(WindowCase):
    def test_native_event_shows_hidden_window(self):
        from ctypes import wintypes
        win = self.make_window()
        win.hide()
        msg = wintypes.MSG()
        msg.message = single_instance.activate_message()
        self.assertTrue(msg.message)
        kind = QByteArray(b"windows_generic_MSG")
        self.assertTrue(single_instance.is_activate(kind, ctypes.addressof(msg)))
        self.assertFalse(single_instance.is_activate(QByteArray(b"other"), ctypes.addressof(msg)))
        handled, _ = win.nativeEvent(kind, ctypes.addressof(msg))
        self.assertTrue(handled)
        APP.processEvents()
        self.assertTrue(win.isVisible())
        msg.message = 0x0200                                      # 다른 메시지는 그대로 넘김
        self.assertFalse(single_instance.is_activate(kind, ctypes.addressof(msg)))


if __name__ == "__main__":
    unittest.main()
