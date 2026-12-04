"""쌀먹 Qt - 카드 줄 부품: 구역 제목, 카드 한 장(왼쪽 글, 오른쪽 버튼·스위치), 켜고 끄는 스위치.
설정 창과 온라인 창들(계정, 친구·순위, 권한)이 같은 모양을 쓰도록 여기에 둡니다 (RowsMixin 을 창에 섞어 씀)."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QFrame, QHBoxLayout, QVBoxLayout, QWidget

from ssalmeok.ui.theme.consts import SWITCH_H, SWITCH_W
from ssalmeok.ui.theme.style import font_css, font_spec, skin_colors
from ssalmeok.ui.widgets.common import button, clear, label


class Switch(QWidget):
    """켜고 끄는 스위치. 누르고 그 안에서 떼면 callback(새 값)을 부릅니다 (값을 실제로 바꾸고 다시 그리는 건 부른 쪽)."""

    def __init__(self, ctl, on, callback, enabled=True):
        super().__init__()
        self.ctl = ctl
        self.on = bool(on)
        self.cb = callback
        self.enabled = bool(enabled)             # 꺼져 있으면(회색) 눌러도 아무 일도 없음
        self.setObjectName("clear")
        self.setFixedSize(SWITCH_W, SWITCH_H)
        self.setCursor(Qt.PointingHandCursor if self.enabled else Qt.ArrowCursor)

    def paintEvent(self, e):
        c = skin_colors(self.ctl.look_ids()[0])
        p = QPainter(self)
        try:
            p.setRenderHint(QPainter.Antialiasing)
            if not self.enabled:
                p.setOpacity(0.4)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(c["HOT"] if self.on else c["LINE"]))
            p.drawRoundedRect(0, 0, self.width(), self.height(), self.height() / 2, self.height() / 2)
            d = self.height() - 6
            x = self.width() - d - 3 if self.on else 3
            p.setBrush(QColor(c["ON_HOT"] if self.on else c["SUB"]))
            p.drawEllipse(x, 3, d, d)
        finally:
            p.end()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            e.accept()

    def mouseReleaseEvent(self, e):
        if self.enabled and e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.cb(not self.on)


class RowsMixin:
    """카드 줄 만들기. self.ctl(Controller)이 있어야 합니다 (스위치 색)."""

    @staticmethod
    def section(lay, text):
        lay.addSpacing(6)
        lay.addWidget(label(text, "hdr"))

    def card(self, lay):
        """카드 한 장: (왼쪽 세로 배치, 오른쪽 세로 배치)"""
        fr = QFrame()
        fr.setObjectName("shoprow")
        hl = QHBoxLayout(fr)
        hl.setContentsMargins(12, 10, 12, 10)
        hl.setSpacing(10)
        mid = clear(QWidget())
        ml = QVBoxLayout(mid)
        ml.setContentsMargins(0, 0, 0, 0)
        ml.setSpacing(2)
        hl.addWidget(mid, 1)
        right = clear(QWidget())
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(4)
        hl.addWidget(right, 0, Qt.AlignVCenter)
        lay.addWidget(fr)
        return ml, rl

    def text_block(self, ml, name, desc, name_font=None):
        nm = label(name, "rname")
        if name_font:
            nm.setStyleSheet(font_css(font_spec(name_font, 12, "bold")))
        ml.addWidget(nm)
        if desc:
            d = label(desc, "rdesc")
            d.setWordWrap(True)
            ml.addWidget(d)

    def toggle(self, lay, name, desc, on, callback, enabled=True):
        ml, rl = self.card(lay)
        self.text_block(ml, name, desc)
        rl.addWidget(Switch(self.ctl, on, callback, enabled), 0, Qt.AlignRight)

    def action(self, lay, name, desc, btn_text, callback, obj="ghost", enabled=True):
        """글과 오른쪽 버튼 하나. 만든 버튼을 돌려줍니다."""
        ml, rl = self.card(lay)
        self.text_block(ml, name, desc)
        b = button(btn_text, obj, callback)
        b.setEnabled(enabled)
        rl.addWidget(b, 0, Qt.AlignRight)
        return b
