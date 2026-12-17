"""밤의 농장 지키기 - 마우스 잡기 (Pointer). 커서를 숨기고 가로로 움직인 양만 읽어 시점을 돌립니다.

Windows 는 프레임마다 커서를 마당 가운데로 되돌려 놓고 그 사이 움직인 거리를 읽습니다(platform/pointer.py). 커서를 마당 안에
가두어, 빠르게 휘두르며 쏴도 누름이 뒤에 있는 다른 창으로 가지 않습니다. macOS 는 platform/mac/pointer.py.
화면이 없는 실행(offscreen)에서는 진짜 커서를 건드리지 않고 QCursor 만 씁니다.
움직인 양은 시점을 돌리는 데만 쓰고 어디에도 남기지 않습니다."""
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QCursor, QGuiApplication


class Pointer:
    def __init__(self, widget):
        self.widget = widget
        self.held = False
        self.base = None
        self.mac = self.win = None
        screen = QGuiApplication.platformName()
        if sys.platform == "darwin" and screen == "cocoa":
            from ssalmeok.platform.mac import pointer
            self.mac = pointer
        elif screen == "windows":
            from ssalmeok.platform import pointer
            self.win = pointer

    def grab(self):
        if self.held:
            return
        self.held = True
        self.widget.setCursor(Qt.BlankCursor)
        self.widget.grabMouse()             # 나가기 버튼 등 다른 위젯 위에서 누르고 떼어도 마당이 받게
        if self.mac is None:
            self._center()
            if self.win is not None and self.base is not None:
                k = self.widget.devicePixelRatioF()
                hw, hh = int(self.widget.width() * k / 2) - 2, int(self.widget.height() * k / 2) - 2
                x, y = self.base
                self.win.fence((x - hw, y - hh, x + hw, y + hh))
        elif not self.mac.hold():
            self.release()

    def release(self):
        if not self.held:
            return
        self.held = False
        self.widget.releaseMouse()
        self.widget.unsetCursor()
        if self.mac is not None:
            self.mac.free()
        if self.win is not None:
            self.win.fence(None)

    def take(self):
        """지난번에 읽은 뒤 가로로 움직인 양 (Windows 는 화면 배율과 상관없는 실제 점)"""
        if not self.held:
            return 0.0
        if self.mac is not None:
            return self.mac.delta()
        now = self._place()
        if now is None or self.base is None:
            self.base = now
            return 0.0
        dx = now[0] - self.base[0]
        if now != self.base:
            if self.win is not None:
                self.win.put(*self.base)
            else:
                self._center()
        return float(dx)

    def _place(self):
        if self.win is not None:
            return self.win.place()
        pos = QCursor.pos()
        return pos.x(), pos.y()

    def _center(self):
        QCursor.setPos(self.widget.mapToGlobal(self.widget.rect().center()))
        self.base = self._place()
