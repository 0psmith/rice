"""쌀먹 Qt - 글자 버튼(탭) 안 오른쪽의 숫자 뱃지. 받을 것이 몇 개인지처럼 셀 수 있는 것을 알립니다 (이슈 #324).
버튼은 그대로 쓰고 이 위젯을 얹습니다: 숫자가 있으면 버튼을 그만큼 넓히고 글자를 왼쪽으로 붙이며(속성 badge, style.py 의 #tab),
없으면 원래 모양입니다. 색은 스킨과 상관없는 빨강(대메뉴 빨간 점과 같음)."""
from PySide6.QtCore import QEvent, QRectF, Qt
from PySide6.QtGui import QColor, QFontMetrics, QPainter
from PySide6.QtWidgets import QWidget

from ssalmeok.ui.theme.consts import BASKET_FULL_RED

MOST = 99                   # 이보다 많으면 '99+'
HEIGHT, PAD, RIGHT = 14, 4, 7       # 뱃지 높이, 숫자 좌우 여백, 버튼 오른쪽 끝에서 떨어진 거리


def badge_text(n):
    """뱃지 글. 없으면 빈 글"""
    return "" if n <= 0 else str(n) if n <= MOST else f"{MOST}+"


class CountBadge(QWidget):
    def __init__(self, btn):
        super().__init__(btn)
        self.text = ""
        self.setAttribute(Qt.WA_TransparentForMouseEvents)      # 뱃지를 눌러도 탭이 눌림
        self.hide()
        btn.installEventFilter(self)

    def font_(self):
        f = self.parent().font()
        f.setPixelSize(11)
        f.setBold(True)
        return f

    def set_count(self, n):
        btn = self.parent()
        self.text = badge_text(n)
        on = bool(self.text)
        if btn.property("badge") != on:
            btn.setProperty("badge", on)
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        if on:
            self.setFixedSize(max(HEIGHT, QFontMetrics(self.font_()).horizontalAdvance(self.text) + 2 * PAD), HEIGHT)
        btn.setMinimumWidth(btn.sizeHint().width() + self.width() if on else 0)
        self.setVisible(on)
        self.place()
        self.update()

    def place(self):
        btn = self.parent()
        self.move(btn.width() - self.width() - RIGHT, (btn.height() - self.height()) // 2)

    def eventFilter(self, obj, e):
        if e.type() == QEvent.Resize:
            self.place()
        return False

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(BASKET_FULL_RED))
        p.drawRoundedRect(QRectF(self.rect()), HEIGHT / 2, HEIGHT / 2)
        p.setFont(self.font_())
        p.setPen(QColor("#ffffff"))
        p.drawText(self.rect(), Qt.AlignCenter, self.text)
        p.end()
