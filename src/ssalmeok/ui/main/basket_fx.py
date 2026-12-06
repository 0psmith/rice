"""쌀먹 Qt - 바구니 알림 (이슈 #56). 글자·규칙은 view/basket.py 가 정하고, 여기서는 그리기만 합니다.
- BasketPop: 작물이 바구니에 담기면 그 작물 카드에서 '+1 🧺'(바구니 그림이 있으면 '+1' 과 그림)이 떠올랐다 사라짐.
  담긴 수는 Game.basket_count(저장 안 함)가 늘어난 만큼이고, 움직이는 중에 또 담기면 수를 더해 처음부터 다시(여러 개가 겹치지 않음).
- FullOverlay: 바구니가 꽉 차서 다 자란 채 멈춘 작물 카드 위에 '바구니 가득' 덧칠 (마우스는 아래 카드로: 수확 버튼은 그대로 눌려 안내가 뜸).
- BasketBadge: 상단 바 코인·보석 옆 바구니 표시 (그림 + '36/100'). 담기면 살짝 튀고, 꽉 차면 경고색(BASKET_FULL_RED, 스킨과 상관없음). 누르면 바구니 창.
- MiniBasket: 미니 화면 아래 줄 가운데의 작은 바구니 그림 (숫자 없음). 꽉 차면 경고색 동그라미 위에 꽉 찬 그림.
타이머는 움직이는 동안(떠오름 BASKET_POP_MS, 튐 BASKET_BUMP_MS)만 돕니다."""
import math

from PySide6.QtCore import QEasingCurve, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget

from ssalmeok.ui.main.macro import macro_font
from ssalmeok.ui.theme.consts import BASKET_FULL_ON, BASKET_FULL_RED
from ssalmeok.ui.theme.images import get_pixmap
from ssalmeok.ui.widgets.common import set_tip
from ssalmeok.ui.widgets.outline import OutlineLabel
from ssalmeok.view.basket import (CARD_FULL_TEXT, badge_text, badge_tip, basket_image, basket_stage, is_full,
                                  pop_text)

BASKET_POP_MS = 800         # '+1 🧺' 이 떠올랐다 사라지는 시간
BASKET_POP_RISE = 34        # 떠오르는 높이 (픽셀)
BASKET_BUMP_MS = 280        # 상단 바 표시가 튀는 시간
BASKET_BUMP_PX = 3          # 튀는 높이
BADGE_IMG = 24              # 상단 바 바구니 그림 크기
MINI_BASKET_IMG = 20        # 미니 바구니 그림 크기
POP_IMG = 20                # 떠오르는 글자 옆 바구니 그림 크기
DEFAULT_COLORS = {"BG": "#141a10", "PANEL": "#1d2618", "TEXT": "#e7efd9", "GOLD": "#e8c766"}


def basket_pixmap(stage, size):
    """바구니 그림 (stage: view.basket.basket_stage 의 단계). 없으면 None"""
    return get_pixmap(basket_image(stage), size)


def _color(colors, key):
    return QColor((colors or {}).get(key) or DEFAULT_COLORS[key])


class BasketPop(QWidget):
    """작물 카드 위에서 '+N' 과 바구니 그림이 떠올랐다 사라집니다 (카드 전체를 덮지만 마우스는 아래 카드로)."""

    def __init__(self, card):
        super().__init__(card)
        self.card = card
        self.setObjectName("clear")
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setFocusPolicy(Qt.NoFocus)
        self.n = 0
        self.t = 0.0
        self.colors = None
        self.font_id = "default"
        self.anim = QVariantAnimation(self)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.setDuration(BASKET_POP_MS)
        self.anim.setEasingCurve(QEasingCurve.Linear)
        self.anim.valueChanged.connect(self._step)
        self.anim.finished.connect(self._finished)
        self.hide()

    def set_look(self, colors, font_id):
        self.colors, self.font_id = colors, font_id

    def running(self):
        return self.anim.state() == QVariantAnimation.Running

    def add(self, n):
        """n 개가 새로 담김. 움직이는 중이면 수를 더해 처음부터 다시 (빠르게 여러 번 담겨도 글자 하나)."""
        if n <= 0:
            return
        self.n = (self.n if self.running() else 0) + n
        self.anim.stop()
        self.t = 0.0
        self.setGeometry(0, 0, self.card.width(), self.card.height())
        self.show()
        self.raise_()
        self.anim.start()

    def _step(self, v):
        self.t = float(v)
        self.update()

    def _finished(self):
        self.n = 0
        self.hide()

    def paintEvent(self, e):
        if self.n <= 0:
            return
        t = self.t
        rise = 1 - (1 - t) ** 2                             # 처음에 빠르게, 끝에 천천히
        alpha = 1.0 if t < 0.45 else max(0.0, 1 - (t - 0.45) / 0.55)
        pic = self.card.pic.geometry()
        pm = basket_pixmap("full", POP_IMG)
        text = pop_text(self.n, icon=pm is None)
        font = macro_font(self.font_id, 16)
        fm = QFontMetrics(font)
        tw = fm.horizontalAdvance(text)
        gap = 3 if pm is not None else 0
        iw = POP_IMG if pm is not None else 0
        x = (self.width() - tw - gap - iw) / 2
        base = pic.top() + pic.height() * 0.62 - BASKET_POP_RISE * rise
        p = QPainter(self)
        try:
            p.setRenderHint(QPainter.Antialiasing)
            p.setOpacity(alpha)
            path = QPainterPath()
            path.addText(x, base + fm.ascent() / 2, font, text)
            pen = QPen(_color(self.colors, "PANEL"), 3)
            pen.setJoinStyle(Qt.RoundJoin)
            p.strokePath(path, pen)                           # 그림 위에서도 읽히게 받침색 테두리
            p.fillPath(path, _color(self.colors, "GOLD"))
            if pm is not None:
                p.drawPixmap(int(x + tw + gap), int(base - POP_IMG / 2), pm)
        finally:
            p.end()


class FullOverlay(QWidget):
    """바구니가 꽉 차서 멈춘 작물 카드 위의 '바구니 가득' (그림을 살짝 어둡게 + 경고색 띠에 흰 글자). 마우스는 아래 카드로."""

    def __init__(self, card):
        super().__init__(card)
        self.card = card
        self.setObjectName("clear")
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setFocusPolicy(Qt.NoFocus)
        self.colors = None
        self.font_id = "default"
        self.hide()

    def set_look(self, colors, font_id):
        self.colors, self.font_id = colors, font_id
        self.update()

    def set_on(self, on):
        if on:
            self.setGeometry(0, 0, self.card.width(), self.card.height())
            if self.isHidden():
                self.show()                  # 올리지 않음: 만든 순서대로 매크로 경고(CardOverlay)·떠오르는 글자 아래
        elif not self.isHidden():
            self.hide()

    def paintEvent(self, e):
        pic = self.card.pic.geometry()
        p = QPainter(self)
        try:
            p.setRenderHint(QPainter.Antialiasing)
            dim = _color(self.colors, "BG")
            dim.setAlphaF(0.45)
            p.fillRect(QRectF(pic), dim)
            font = macro_font(self.font_id, 12)
            fm = QFontMetrics(font)
            w = min(self.width() - 12, fm.horizontalAdvance(CARD_FULL_TEXT) + 16)
            h = fm.height() + 6
            r = QRectF((self.width() - w) / 2, pic.center().y() - h / 2, w, h)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(BASKET_FULL_RED))
            p.drawRoundedRect(r, h / 2, h / 2)
            p.setPen(QColor(BASKET_FULL_ON))
            p.setFont(font)
            p.drawText(r, Qt.AlignCenter, CARD_FULL_TEXT)
        finally:
            p.end()


class BasketBadge(QWidget):
    """상단 바 바구니 표시: 그림(담긴 정도에 따라 4단계) + '36/100'. 담기면 살짝 튀고, 꽉 차면 글자가 경고색."""

    def __init__(self, height, parent=None):
        super().__init__(parent)
        self.setObjectName("clear")
        self.setFixedHeight(height)
        self.used = None
        self.cap = None
        self.full = False
        self._stage = None
        lay = QHBoxLayout(self)
        self.lay = lay
        lay.setSpacing(3)
        self.pic = QLabel()
        self.pic.setObjectName("clear")
        self.icon = basket_pixmap("empty", BADGE_IMG) is not None
        if self.icon:
            self.pic.setFixedSize(BADGE_IMG, BADGE_IMG)
            lay.addWidget(self.pic, 0, Qt.AlignVCenter)
        else:
            self.pic.hide()
        self.lbl = OutlineLabel("")
        self.lbl.setObjectName("basket")
        lay.addWidget(self.lbl, 0, Qt.AlignVCenter)
        self._set_dy(0)
        self.anim = QVariantAnimation(self)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.setDuration(BASKET_BUMP_MS)
        self.anim.valueChanged.connect(lambda v: self._set_dy(round(BASKET_BUMP_PX * math.sin(math.pi * float(v)))))
        self.anim.finished.connect(lambda: self._set_dy(0))

    def _set_dy(self, dy):
        """튀는 높이 dy 만큼 위로 (여백만 바꿔서 상단 바 크기는 그대로)"""
        self.lay.setContentsMargins(0, BASKET_BUMP_PX - dy, 0, BASKET_BUMP_PX + dy)

    def bumping(self):
        return self.anim.state() == QVariantAnimation.Running

    def set_state(self, used, cap):
        """담긴 수와 칸. 바뀐 것만 고칩니다. 담긴 수가 늘면 튐 (처음 볼 때는 튀지 않음)."""
        if (used, cap) == (self.used, self.cap):
            return
        grew = self.used is not None and used > self.used
        self.used, self.cap = used, cap
        self.lbl.setText(badge_text(used, cap, icon=not self.icon))
        full = is_full(used, cap)
        if full != self.full:
            self.full = full
            self.lbl.setObjectName("basketfull" if full else "basket")     # 경고색 (ui.theme.style)
            self.lbl.style().unpolish(self.lbl)
            self.lbl.style().polish(self.lbl)
        stage = basket_stage(used, cap)
        if self.icon and stage != self._stage:
            self._stage = stage
            self.pic.setPixmap(basket_pixmap(stage, BADGE_IMG))
        tip = badge_tip(used, cap)
        for w in (self, self.pic, self.lbl):
            set_tip(w, tip)
        if grew:
            self.anim.stop()
            self.anim.start()


class MiniBasket(QWidget):
    """미니 화면의 작은 바구니 그림 (숫자 없음). 담긴 정도에 따라 그림이 바뀌고, 꽉 차면 경고색 동그라미를 깝니다."""

    def __init__(self, size, parent=None):
        super().__init__(parent)
        self.setObjectName("clear")
        self.setFixedSize(size, size)
        self.full = False
        self.stage = "empty"
        self.state = None
        self.colors = None

    def set_colors(self, colors):
        self.colors = colors
        self.update()

    def set_state(self, used, cap):
        if (used, cap) == self.state:
            return
        self.state = (used, cap)
        stage, full = basket_stage(used, cap), is_full(used, cap)
        if (stage, full) != (self.stage, self.full):
            self.stage, self.full = stage, full
            self.update()
        set_tip(self, badge_tip(used, cap))

    def paintEvent(self, e):
        p = QPainter(self)
        try:
            p.setRenderHint(QPainter.Antialiasing)
            if self.full:
                c = QColor(BASKET_FULL_RED)
                c.setAlphaF(0.85)
                p.setPen(Qt.NoPen)
                p.setBrush(c)
                p.drawEllipse(QRectF(0, 0, self.width(), self.height()))
            img = min(self.width(), MINI_BASKET_IMG)
            pm = basket_pixmap(self.stage, img)
            if pm is not None:
                p.drawPixmap((self.width() - pm.width()) // 2, (self.height() - pm.height()) // 2, pm)
            else:
                p.setPen(QColor(BASKET_FULL_RED) if self.full else _color(self.colors, "TEXT"))
                p.drawText(self.rect(), Qt.AlignCenter, "🧺")
        finally:
            p.end()
