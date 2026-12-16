"""밤의 농장 지키기 - 마우스 잡기 (Pointer). 커서를 숨기고 가로로 움직인 양만 읽어 시점을 돌립니다.

Windows 는 프레임마다 커서를 화면 가운데로 되돌려 놓고 그 사이 움직인 거리를 읽습니다. macOS 는 platform/mac/pointer.py.
움직인 양은 시점을 돌리는 데만 쓰고 어디에도 남기지 않습니다."""
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QCursor


class Pointer:
    def __init__(self, widget):
        self.widget = widget
        self.held = False
        self.base = None
        self.mac = None
        if sys.platform == "darwin":
            from ssalmeok.platform.mac import pointer
            self.mac = pointer

    def grab(self):
        if self.held:
            return
        self.held = True
        self.widget.setCursor(Qt.BlankCursor)
        self.widget.grabMouse()             # 커서가 화면 밖으로 나가도 누름·뗌을 받게
        if self.mac is None:
            self._center()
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

    def take(self):
        """지난번에 읽은 뒤 가로로 움직인 px"""
        if not self.held:
            return 0.0
        if self.mac is not None:
            return self.mac.delta()
        dx = QCursor.pos().x() - self.base.x()
        if QCursor.pos() != self.base:
            self._center()
        return float(dx)

    def _center(self):
        QCursor.setPos(self.widget.mapToGlobal(self.widget.rect().center()))
        self.base = QCursor.pos()           # 화면 배율이 125% 등이면 놓은 자리와 1px 다를 수 있어 다시 읽음
