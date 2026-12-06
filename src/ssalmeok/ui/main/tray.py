"""쌀먹 Qt - 닫기(X)를 누르면 트레이로 보내기 (이슈 #109, 규칙·글자는 view/tray.py).
MainWindow.closeEvent 가 on_close 로 할 일을 정합니다: 트레이로 보내기를 골랐으면 창(과 별도 창)만 숨기고 프로그램은 그대로 둡니다
(키 세기·게임 시간·자동 저장·온라인·작업표시줄 동물은 계속, 그리기만 쉼). 아직 고르지 않았으면 한 번 물어 고른 값을 저장합니다.
아이콘(Windows 시스템 트레이, macOS 메뉴바)은 트레이로 보내기를 골랐거나 창이 숨어 있을 때 보이고,
누르면(Windows: 클릭·두 번 클릭, macOS: 메뉴의 열기) 창을 다시 보이고, 우클릭 메뉴는 열기 / 종료입니다.
종료는 MainWindow.quit_app (저장·플레이 기록·온라인 마무리 뒤 끝냄). 트레이를 쓸 수 없는 컴퓨터면 닫기는 늘 끄기입니다.
화면 없는 실행(offscreen·minimal, 테스트·CI)은 트레이가 없는 것으로 치고, 창이 안 보이거나 최소화돼 있으면 묻는 상자를 띄우지 않고
끕니다 (코드가 부른 닫기가 상자에 막히지 않게)."""
import sys

from PySide6.QtCore import QObject
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

from ssalmeok.ui.widgets.popup import modal
from ssalmeok.ui.widgets.tips import hide_all
from ssalmeok.view import tray as rules

MAC = sys.platform == "darwin"
NOTE_MS = 4000                  # 처음 숨겼을 때 알림을 보이는 시간
HEADLESS = ("offscreen", "minimal")     # 화면 없는 Qt 플랫폼: 트레이 없음, 묻지 않음


def headless():
    """화면 없는 Qt 플랫폼에서 도는지 (테스트·CI)"""
    try:
        return QGuiApplication.platformName() in HEADLESS
    except Exception:
        return False


class TrayKeeper(QObject):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.icon = None            # QSystemTrayIcon (처음 보일 때 만듦)
        self.menu = None
        self.hidden = False         # 창을 트레이로 숨겼음 (다시 열 때까지)
        self.told = False           # 이번 실행에서 '트레이에서 계속 세고 있어요' 알림을 띄웠음
        self.asker = None           # 처음 닫을 때 묻기를 바꿔 끼움 (테스트): () -> True(트레이) / False(끄기) / None(취소)
        self.icon_class = QSystemTrayIcon   # 아이콘 클래스 (테스트는 가짜로: 화면 없는 실행에서 진짜 아이콘을 만들지 않게)

    def available(self):
        """이 컴퓨터에서 트레이(메뉴바) 아이콘을 쓸 수 있는지 (화면 없는 실행은 늘 못 씀)"""
        if headless():
            return False
        try:
            return bool(QSystemTrayIcon.isSystemTrayAvailable())
        except Exception:
            return False

    # ----- 아이콘 -----
    def sync(self):
        """설정과 숨김 상태에 맞춰 아이콘을 보이거나 숨깁니다."""
        if rules.tray_shown(self.win.ctl.settings, self.available(), self.hidden):
            self._ensure().show()
        elif self.icon is not None:
            self.icon.hide()

    def _ensure(self):
        if self.icon is None:
            icon = self.icon_class(self.win.windowIcon(), self)
            icon.setToolTip(rules.TIP)
            menu = QMenu(self.win)                  # 창의 스타일시트(스킨 색·글꼴)를 물려받음
            menu.addAction(rules.MENU_OPEN, self.show_window)
            menu.addSeparator()
            menu.addAction(rules.MENU_QUIT, self.win.quit_app)
            icon.setContextMenu(menu)
            icon.activated.connect(self.on_activated)
            self.icon, self.menu = icon, menu
        return self.icon

    def on_activated(self, reason):
        # macOS 는 누르면 메뉴가 뜨므로 메뉴의 '열기'로만 (같이 열면 메뉴와 창이 겹침)
        why = QSystemTrayIcon.ActivationReason
        if reason == why.DoubleClick or (reason == why.Trigger and not MAC):
            self.show_window()

    # ----- 닫기 -----
    def on_close(self, quitting=False):
        """닫기를 눌렀을 때: 진짜 끄면 True, 트레이로 숨겼거나 묻는 상자에서 취소했으면 False (닫기를 무시)."""
        act = rules.close_action(self.win.ctl.settings, self.available(), quitting)
        if act == rules.ASK and not self.can_ask():
            act = rules.QUIT                        # 물을 수 없음 (창이 안 보임): 예전처럼 끄고 고른 값은 남기지 않음
        if act == rules.ASK:
            choice = (self.asker or self.ask)()
            if choice is None:
                return False
            self.win.ctl.set_switch(rules.CLOSE_KEY, choice)     # 저장 (설정 > 일반 스위치도 이 값)
            act = rules.TRAY if choice else rules.QUIT
        if act == rules.TRAY:
            self.hide_window()
            return False
        return True

    def can_ask(self):
        """묻는 상자를 띄울 수 있는지: 화면이 있고 창이 보이며 최소화돼 있지 않음"""
        win = self.win
        return not headless() and win.isVisible() and not win.isMinimized()

    def ask(self):
        """처음 닫을 때 묻는 상자: True(트레이로 보내기) / False(완전히 끄기) / None(취소·Esc·✕)"""
        box = QMessageBox(self.win)
        box.setWindowTitle(rules.ASK_TITLE)
        box.setText(rules.ask_text(MAC))
        box.setIcon(QMessageBox.Question)
        to_tray = box.addButton(rules.ask_tray_button(MAC), QMessageBox.AcceptRole)
        to_quit = box.addButton(rules.ASK_QUIT, QMessageBox.DestructiveRole)
        cancel = box.addButton(rules.ASK_CANCEL, QMessageBox.RejectRole)
        box.setDefaultButton(to_tray)
        box.setEscapeButton(cancel)
        with modal():
            box.exec()
        clicked = box.clickedButton()
        if clicked is to_tray:
            return True
        if clicked is to_quit:
            return False
        return None

    def hide_window(self):
        """창과 별도 창을 숨기고 아이콘을 보입니다. 프로그램은 계속 돕니다."""
        win = self.win
        app = QApplication.instance()
        if app is not None:
            app.setQuitOnLastWindowClosed(False)    # 남은 창(상자 등)이 닫혀도 끝나지 않게. 진짜 끌 때는 quit 을 직접 부름
        hide_all()
        win.menu_panel.close()
        win.mail_fx.dismiss()
        for w in win.popups():
            if w.isVisible():
                w.close()
        try:
            win.ctl.autosave()
        except Exception:
            pass
        self.hidden = True
        self.sync()
        win.hide()
        if not self.told and self.icon is not None and self.icon.isVisible():
            self.told = True
            self.icon.showMessage(rules.TIP, rules.hidden_note(MAC), QSystemTrayIcon.MessageIcon.Information, NOTE_MS)

    def show_window(self):
        """숨긴(또는 최소화한) 창을 다시 보이고 앞으로 가져옵니다."""
        win = self.win
        if win.isMinimized():
            win.showNormal()
        else:
            win.show()
        win.raise_()
        win.activateWindow()
        self.shown()

    def shown(self):
        """창이 다시 보임 (어느 길로든): 숨김 표시를 지우고 아이콘을 설정대로"""
        if self.hidden:
            self.hidden = False
            self.sync()

    def shutdown(self):
        """끌 때: 아이콘을 치움 (안 치우면 Windows 트레이에 마우스를 올릴 때까지 남음)"""
        if self.icon is not None:
            self.icon.hide()
