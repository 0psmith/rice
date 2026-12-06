"""쌀먹 Qt - 새 우편 알림 (이슈 #101, 시안 A). 안내 상자 대신 기본 화면 안에서 알립니다.
받을 우편이 새로 오면(켤 때 처음 우편함을 읽었을 때 포함) 상단 우편함 버튼이 통통 튀고(ButtonHop, 빨간 점은 TopBar.set_mail),
버튼 아래로 말풍선(MailBubble, 꼬리가 버튼을 가리킴)이 나옵니다. 말풍선을 누르면 우편함, MAIL_BUBBLE_MS(5초) 뒤 흐려지며 사라지고
마우스를 올려 두면 그대로 있습니다. 그 뒤로는 받을 때까지 빨간 점만 남습니다. 글자는 view/arcade.py(mail_bubble).
말풍선 색은 버튼 그림과 같은 크림색 바탕·짙은 갈색 테두리라 어느 스킨에서도 같게 보입니다. 타이머는 움직이는 동안만 돕니다."""
import math

from PySide6.QtCore import QEasingCurve, QPoint, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QGraphicsOpacityEffect, QLabel, QVBoxLayout, QWidget

from ssalmeok.ui.theme.style import font_css, font_spec
from ssalmeok.view.arcade import MAIL_BUBBLE_MS

HOP_MS = 700                    # 통통 두 번 튀는 시간
HOP_PX = 6                      # 튀는 높이 (봉투 그림 위쪽 빈 줄 높이까지: 그림이 잘리지 않음)
FADE_IN_MS = 160
FADE_OUT_MS = 450
UNIT = 2                        # 도트 한 칸 (화면 px, 버튼 그림과 같은 2배)
TAIL = 4                        # 꼬리 높이 (칸)
EDGE = "#3c2622"                # 테두리·제목 (버튼 그림 테두리 색)
PAPER = "#fcf6e2"               # 바탕 (봉투 종이 색)
SUB = "#8a6a4f"                 # 둘째 줄
BUBBLE_MAX_W = 300


class ButtonHop:
    """도트 버튼(PixelButton.set_lift)을 통통 두 번 튀게 합니다."""

    def __init__(self, button):
        self.button = button
        self.anim = QVariantAnimation(button)          # 버튼과 같이 사라짐
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.setDuration(HOP_MS)
        self.anim.valueChanged.connect(self._step)
        self.anim.finished.connect(lambda: self._lift(0))

    def _lift(self, px):
        if hasattr(self.button, "set_lift"):
            self.button.set_lift(px)

    def _step(self, t):
        self._lift(round(HOP_PX * abs(math.sin(2 * math.pi * t)) / UNIT) * UNIT)    # 도트 칸 단위로

    def start(self):
        self.anim.stop()
        self.anim.start()

    def stop(self):
        self.anim.stop()
        self._lift(0)


class MailBubble(QWidget):
    """버튼 아래 말풍선 (위로 꼬리). 누르면 clicked, 떠 있는 시간이 지나면 흐려지며 사라짐 (마우스를 올리면 멈춤)."""
    clicked = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("clear")
        self.setCursor(Qt.PointingHandCursor)
        self.tail_x = 0
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, (TAIL + 1) * UNIT + 6, 14, 9)
        lay.setSpacing(3)
        self.title = QLabel("")
        self.sub = QLabel("")
        for lb in (self.title, self.sub):
            lb.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            lay.addWidget(lb)
        self.effect = QGraphicsOpacityEffect(self)
        self.effect.setOpacity(1.0)
        self.setGraphicsEffect(self.effect)
        self.fade = QVariantAnimation(self)
        self.fade.valueChanged.connect(self.effect.setOpacity)
        self.fade.finished.connect(self._faded)
        self.stay = QTimer(self)
        self.stay.setSingleShot(True)
        self.stay.timeout.connect(self.fade_out)
        self.hide()

    def set_font_id(self, font_id):
        self.title.setStyleSheet(f"color: {EDGE}; background: transparent; {font_css(font_spec(font_id, 10, 'bold'))}")
        self.sub.setStyleSheet(f"color: {SUB}; background: transparent; {font_css(font_spec(font_id, 8))}")

    def pop(self, button, title, sub):
        """button 아래에 띄움 (이미 떠 있으면 글을 바꾸고 시간을 처음부터)"""
        self.title.setText(title)
        self.sub.setText(sub)
        self.title.setMaximumWidth(BUBBLE_MAX_W)
        self.adjustSize()
        self.place(button)
        self.fade.stop()
        was = self.isVisible()
        self.show()
        self.raise_()
        if was:
            self.effect.setOpacity(1.0)
        else:
            self._fade(0.0, 1.0, FADE_IN_MS)
        self.stay.start(MAIL_BUBBLE_MS)

    def place(self, button):
        """꼬리 끝이 버튼 가운데 아래를 가리키게. 창 밖으로 나가지 않게 왼쪽으로 당김"""
        parent = self.parentWidget()
        c = button.mapTo(parent, QPoint(button.width() // 2, button.height()))
        w = self.width()
        x = max(4, min(c.x() - w + 3 * button.width() // 2, parent.width() - w - 4))
        self.move(x, c.y() + 2)
        self.tail_x = max(TAIL * UNIT + 6, min(c.x() - x, w - TAIL * UNIT - 6))
        self.update()

    def _fade(self, a, b, ms):
        self.fade.stop()
        self.fade.setStartValue(a)
        self.fade.setEndValue(b)
        self.fade.setDuration(ms)
        self.fade.setEasingCurve(QEasingCurve.OutCubic if b > a else QEasingCurve.InCubic)
        self.effect.setOpacity(a)
        self.fade.start()

    def fade_out(self):
        if self.isVisible():
            self._fade(self.effect.opacity(), 0.0, FADE_OUT_MS)

    def _faded(self):
        if self.effect.opacity() <= 0.01:
            self.hide()

    def dismiss(self):
        self.stay.stop()
        self.fade.stop()
        self.effect.setOpacity(1.0)
        self.hide()

    def enterEvent(self, e):
        """마우스를 올려 두면 사라지지 않음"""
        self.stay.stop()
        if self.fade.state() == QVariantAnimation.Running and self.fade.endValue() == 0.0:
            self.fade.stop()
            self.effect.setOpacity(1.0)
        super().enterEvent(e)

    def leaveEvent(self, e):
        if self.isVisible():
            self.stay.start(MAIL_BUBBLE_MS)
        super().leaveEvent(e)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.dismiss()
            self.clicked.emit()
        e.accept()

    def paintEvent(self, e):
        """도트 말풍선: 모서리를 한 칸 깎은 상자 + 위로 계단 꼬리 (테두리 한 칸)"""
        u, k = UNIT, TAIL
        w, h = self.width(), self.height()
        top = k * u                                   # 상자 윗변
        tx = self.tail_x
        edge, paper = QColor(EDGE), QColor(PAPER)
        p = QPainter(self)
        try:
            # 테두리 (바깥 모양 전체를 테두리 색으로)
            p.fillRect(u, top, w - 2 * u, h - top, edge)
            p.fillRect(0, top + u, w, h - top - 2 * u, edge)
            for j in range(k):                        # 꼬리: 위에서부터 점점 넓게
                p.fillRect(tx - (j + 1) * u, j * u, 2 * (j + 1) * u, u, edge)
            # 안 (한 칸 안쪽을 바탕색으로, 꼬리 안쪽은 상자와 이어짐)
            p.fillRect(u, top + u, w - 2 * u, h - top - 2 * u, paper)
            for j in range(1, k + 1):
                p.fillRect(tx - j * u, j * u, 2 * j * u, u, paper)
        finally:
            p.end()


class MailFx:
    """상단 우편함 버튼의 새 우편 알림: 통통 튀기 + 말풍선. MainWindow.arcade_mail 이 announce 를 부름"""

    def __init__(self, parent, button, open_mailbox):
        self.button = button
        self.hop = ButtonHop(button)
        self.bubble = MailBubble(parent)
        self.bubble.clicked.connect(open_mailbox)

    def set_font_id(self, font_id):
        self.bubble.set_font_id(font_id)

    def announce(self, title, sub):
        self.hop.start()
        self.bubble.pop(self.button, title, sub)

    def dismiss(self):
        self.hop.stop()
        self.bubble.dismiss()
