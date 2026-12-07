"""쌀먹 Qt - 매크로 의심 경고 (시안 C-2). 움직임의 시간·크기는 view/macro.py 가 계산하고, 여기서는 그리기만 합니다.
- MacroBand: 화면 맨 위에 겹쳐 그리는 빨간 띠. 기본 화면은 두꺼운 띠로 내려와 두 번 번쩍인 뒤 얇은 띠로 줄어들어 붙어 있고,
  미니 화면은 얇은 띠로 내려와 번쩍입니다. 의심이 풀리면 위로 올라가 사라집니다. 레이아웃 밖에 띄워 놓아 다른 것을 밀지 않고,
  마우스는 그대로 아래 위젯(상단 버튼 등)으로 갑니다.
- CardOverlay: 작물 카드 한 장 위의 빨간 덧칠·테두리, '?!', 땀방울, 진행 바 위 '멈춤' 글자.
- CardFx: 카드 줄 전체의 흔들림(카드 줄 여백을 잠깐 좌우로)과 땀방울을 움직이는 타이머 하나.
CPU 를 아끼려고 띠는 나타나고 사라지는 동안(약 1.4초 / 0.4초)만 애니메이션이 돌고, 카드 타이머는 의심 중이면서 기본 화면이
보일 때만 MACRO_FX_MS 간격으로 돌며 모양이 실제로 바뀐 카드만 다시 그립니다. 의심이 아니면 아무것도 돌지 않고 그리지도 않습니다."""
import time

from PySide6.QtCore import QEasingCurve, QObject, QPoint, QRect, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QFontMetrics, QLinearGradient, QPainter, QPainterPath
from PySide6.QtWidgets import QWidget

from ssalmeok.ui.theme.consts import MACRO_FX_MS, MACRO_ON_RED, MACRO_RED, MACRO_RED_HOT, MACRO_SWEAT, window_radius
from ssalmeok.ui.theme.shape import rounded_path
from ssalmeok.ui.theme.style import font_spec, qfont
from ssalmeok.view.macro import (BAND_TEXT, CARD_TEXT, GLOW, MINI_BAND_TEXT, SLIDE_OUT, SURPRISE, SWEAT_DROP, band_frame,
                                 band_in_secs, band_out_y, card_frame, card_still)

TINT_ALPHA = 0.16           # 작물 카드 빨간 덧칠의 진하기 (시안과 같음)
MINI_TINT_ALPHA = 0.30      # 미니 작물 칸 덧칠 (칸이 작아 조금 더 진하게)


def macro_font(font_id, px, bold=True):
    """경고 글자 글꼴: 지금 글꼴(font_id)로 px 픽셀 크기. 도트 글꼴은 원래 크기의 정수 배로 맞춥니다 (font_spec 규칙)."""
    spec = font_spec(font_id, px * 3 / 4, "bold" if bold else None)
    f = qfont(spec)
    if spec[1] != "px":
        f.setPixelSize(max(1, int(px)))
    return f


def mix(a, b, r):
    """색 a 와 b 를 r(0~1) 만큼 섞음"""
    a, b = QColor(a), QColor(b)
    return QColor(int(a.red() + (b.red() - a.red()) * r), int(a.green() + (b.green() - a.green()) * r),
                  int(a.blue() + (b.blue() - a.blue()) * r))


def red(alpha):
    c = QColor(MACRO_RED)
    c.setAlphaF(max(0.0, min(1.0, alpha)))
    return c


class MacroBand(QWidget):
    """화면 맨 위의 빨간 경고 띠 (부모 위젯 안에 띄워 놓음). set_on(True/False, animate) 로 켜고 끕니다.
    상태: 'off'(숨김) / 'in'(나타나는 중) / 'on'(붙어 있음) / 'out'(사라지는 중)."""

    def __init__(self, parent, mini=False):
        super().__init__(parent)
        self.mini = bool(mini)
        self.text = MINI_BAND_TEXT if mini else BAND_TEXT
        self.setObjectName("clear")
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setFocusPolicy(Qt.NoFocus)
        self.font_id = "default"
        self._fonts = {}                        # 글자 픽셀 -> 띠 너비에 맞춘 QFont
        self.state = "off"
        self._out_h = 0                         # 사라지기 시작할 때의 띠 높이
        self.frame = band_frame(band_in_secs(mini), mini)
        self.anim = QVariantAnimation(self)     # 나타날 때·사라질 때만 돎 (값 = 지난 초)
        self.anim.setEasingCurve(QEasingCurve.Linear)
        self.anim.valueChanged.connect(self._step)
        self.anim.finished.connect(self._finished)
        self.hide()

    def set_font_id(self, font_id):
        if font_id != self.font_id:
            self.font_id = font_id
            self._fonts = {}
            self.update()

    def _font(self, px):
        """px 크기 글꼴. 글자가 띠 너비를 넘으면 넘지 않을 때까지 줄입니다."""
        key = (px, self.width())
        f = self._fonts.get(key)
        if f is None:
            avail = max(40, self.width() - 24)
            size = px
            f = macro_font(self.font_id, size)
            while size > 8 and QFontMetrics(f).horizontalAdvance(self.text) > avail:
                size -= 1
                f = macro_font(self.font_id, size)
            self._fonts[key] = f
        return f

    # ----- 켜기 / 끄기 -----
    def set_on(self, on, animate=True):
        """의심이 켜지면(on) 띠를 보이고, 풀리면 치웁니다. animate 가 거짓이면 움직임 없이 바로 끝 모양으로."""
        if on:
            if self.state in ("in", "on"):
                return
            self.anim.stop()
            if animate:
                self.state = "in"
                self._run(band_in_secs(self.mini))
                self._step(0.0)
            else:
                self.state = "on"
                self._step(band_in_secs(self.mini))
            self.show()
            self.raise_()
        else:
            if self.state in ("off", "out"):
                return
            self.anim.stop()
            if animate and self.isVisible():
                self.state = "out"
                self._out_h = self.frame["h"]
                self._run(SLIDE_OUT)
                self._step(0.0)
            else:
                self.state = "off"
                self.hide()

    def _run(self, secs):
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(float(secs))
        self.anim.setDuration(int(secs * 1000))
        self.anim.start()

    def seek(self, t):
        """나타나는 애니메이션을 t초 자리에 멈춰 보여 줍니다 (화면 확인·테스트용)."""
        self.anim.stop()
        self.state = "in" if t < band_in_secs(self.mini) else "on"
        self._step(float(t))
        self.show()
        self.raise_()

    def _step(self, t):
        t = float(t)
        if self.state == "out":
            f = dict(self.frame, flash=0.0)
            f["y"] = band_out_y(t, self._out_h)
        else:
            f = band_frame(t, self.mini)
        self.frame = f
        self.place()
        self.update()

    def _finished(self):
        if self.state == "in":
            self.state = "on"
            self._step(band_in_secs(self.mini))
        elif self.state == "out":
            self.state = "off"
            self.hide()

    def place(self):
        """부모 맨 위에 띠 높이 + 빛 번짐만큼의 크기로 놓습니다."""
        p = self.parentWidget()
        if p is None:
            return
        glow = GLOW // 2 if self.mini else GLOW
        self.setGeometry(0, self.frame["y"], p.width(), self.frame["h"] + glow)

    # ----- 그리기 -----
    def paintEvent(self, e):
        f = self.frame
        w, h = self.width(), f["h"]
        p = QPainter(self)
        try:
            p.setRenderHint(QPainter.Antialiasing)
            win = self.window()                  # 창이 둥근 모서리라 창 모양 안쪽만 (기본 화면도 살짝 둥긂, 이슈 #135)
            bd = getattr(win, "backdrop", None)  # 별도 창이 붙으면 맞닿은 모서리는 각짐 (ui/main/dock.py)
            radii = bd.radii() if bd is not None else (window_radius(self.mini),) * 4
            p.setClipPath(rounded_path(0, -self.y(), w, max(win.height(), h + self.y()), radii))
            flash = f["flash"]
            if flash > 0:                        # 번쩍일 때 띠 아래로 번지는 빛
                glow = self.height() - h
                g = QLinearGradient(0, h, 0, h + glow)
                g.setColorAt(0.0, red(0.55 * flash))
                g.setColorAt(1.0, red(0.0))
                p.fillRect(QRectF(0, h, w, glow), g)
            p.fillRect(QRectF(0, 0, w, h), mix(MACRO_RED, MACRO_RED_HOT, flash))
            p.setPen(QColor(MACRO_ON_RED))
            p.setFont(self._font(f["font"]))
            p.drawText(QRectF(0, 0, w, h), Qt.AlignCenter, self.text)
        finally:
            p.end()


class CardOverlay(QWidget):
    """작물 카드 한 장 위에 겹쳐 그리는 경고 모양 (마우스는 아래 카드로). card 의 진행 바 자리(stack)에 '멈춤' 글자를 얹습니다."""

    def __init__(self, card):
        super().__init__(card)
        self.card = card
        self.setObjectName("clear")
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setFocusPolicy(Qt.NoFocus)
        self.font_id = "default"
        self.panel = "#1d2618"                  # '멈춤' 글자 받침색 (스킨의 PANEL, set_look)
        self.frame = card_still()
        self.hide()

    def set_on(self, on, frame=None):
        if on:
            self.set_frame(frame or card_still())
            self.setGeometry(0, 0, self.card.width(), self.card.height())
            if self.isHidden():
                self.show()
            self.raise_()
        elif not self.isHidden():
            self.hide()

    def set_look(self, panel, font_id):
        """스킨 받침색과 글꼴"""
        if (panel, font_id) != (self.panel, self.font_id):
            self.panel, self.font_id = panel, font_id
            self.update()

    def set_frame(self, frame):
        """그릴 모양을 바꿉니다. 흔들림(shake)은 카드 줄이 맡으므로 보지 않고, 나머지가 달라졌을 때만 다시 그립니다."""
        old, self.frame = self.frame, frame
        if any(round(frame[k], 2) != round(old[k], 2) for k in ("tint", "pop", "pop_dy")):
            self.update()
        elif frame["sweat"] != old["sweat"] or frame["sweat_dy"] != old["sweat_dy"]:
            self.update(self.sweat_rect())          # 땀방울만 바뀜: 그 둘레만 다시 그림

    def sweat_rect(self):
        """땀방울이 맺혀 떨어지는 자리 전체 (카드 안 좌표)"""
        pic = self.card.pic.geometry()
        return QRect(pic.left() + 2, pic.top() + 30, 12, 11 + SWEAT_DROP + 4)

    def paintEvent(self, e):
        f = self.frame
        w, h = self.width(), self.height()
        p = QPainter(self)
        try:
            p.setRenderHint(QPainter.Antialiasing)
            tint = f["tint"]
            if tint > 0:
                p.fillRect(0, 0, w, h, red(TINT_ALPHA * tint))
                edge = red(tint)
                p.fillRect(0, 0, w, 2, edge)
                p.fillRect(0, h - 2, w, 2, edge)
                p.fillRect(0, 0, 2, h, edge)
                p.fillRect(w - 2, 0, 2, h, edge)
            pic = self.card.pic.geometry()          # 작물 그림 자리 (카드 안 좌표)
            if f["sweat"] > 0:                       # 그림 왼쪽 위에 맺혀 떨어지는 땀방울
                c = QColor(MACRO_SWEAT)
                c.setAlphaF(f["sweat"])
                x, y = pic.left() + 4, pic.top() + 32 + f["sweat_dy"]
                drop = QPainterPath()
                drop.moveTo(x + 4, y)
                drop.cubicTo(x + 5, y + 4, x + 8, y + 6, x + 8, y + 8)
                drop.cubicTo(x + 8, y + 10.5, x + 6, y + 11, x + 4, y + 11)
                drop.cubicTo(x + 2, y + 11, x, y + 10.5, x, y + 8)
                drop.cubicTo(x, y + 6, x + 3, y + 4, x + 4, y)
                p.setPen(Qt.NoPen)
                p.setBrush(c)
                p.drawPath(drop)
            if f["pop"] > 0:                         # 그림 오른쪽 위의 '?!'
                p.setOpacity(f["pop"])
                font = macro_font(self.font_id, 22)
                p.setFont(font)
                fm = QFontMetrics(font)
                x, y = pic.right() - 18, pic.top() + 18 + f["pop_dy"]
                outline = QPainterPath()
                outline.addText(x, y + fm.ascent(), font, SURPRISE)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(0, 0, 0, 110))      # 그림 위에서도 읽히게 살짝 그림자
                p.drawPath(outline.translated(1, 1))
                p.setBrush(QColor(MACRO_RED))
                p.drawPath(outline)
                p.setOpacity(1.0)
            if tint > 0 and self.card.stack.currentIndex() == 0:  # 자라는 중(진행 바)일 때만 '멈춤' 글자 (다 자란 작물은 수확 버튼 그대로)
                p.setOpacity(tint)
                st = self.card.stack
                top_left = st.mapTo(self.card, QPoint(0, 0))
                r = QRectF(top_left.x(), top_left.y() + (st.height() - 18) / 2, st.width(), 18)
                p.fillRect(r, QColor(self.panel))
                font = macro_font(self.font_id, 12)
                text_w = QFontMetrics(font).horizontalAdvance(CARD_TEXT)
                icon_w, gap = 6, 5                    # ⏸ (막대 두 개) + 사이
                x = r.left() + (r.width() - icon_w - gap - text_w) / 2
                bar_h = 8
                bar_y = r.top() + (r.height() - bar_h) / 2
                p.fillRect(QRectF(x, bar_y, 2, bar_h), QColor(MACRO_RED))
                p.fillRect(QRectF(x + 4, bar_y, 2, bar_h), QColor(MACRO_RED))
                p.setPen(QColor(MACRO_RED))
                p.setFont(font)
                p.drawText(QRectF(x + icon_w + gap, r.top(), text_w + 2, r.height()), Qt.AlignVCenter | Qt.AlignLeft, CARD_TEXT)
        finally:
            p.end()


class CardFx(QObject):
    """카드 줄(CardStrip)의 경고 움직임: 처음 흔들림·'?!'·덧칠이 나타나는 것과 땀방울. 타이머 하나로 모든 카드를 움직입니다.
    타이머는 의심 중이고 화면이 보일 때(active)만 돕니다."""

    def __init__(self, strip):
        super().__init__(strip)
        self.strip = strip
        self.clock = time.monotonic                 # 시계 (테스트에서 바꿔 넣음)
        self.on = False
        self.active = False
        self.t0 = self.clock()
        self.frame = card_still()
        self.timer = QTimer(self)
        self.timer.setInterval(MACRO_FX_MS)
        self.timer.timeout.connect(self.tick)

    def set_on(self, on, animate=True):
        on = bool(on)
        if on == self.on:
            return
        self.on = on
        if on:
            # 움직이지 않을 때는 처음 흔들림·튀어나옴을 건너뛴 자리부터 (땀방울만 이어서)
            self.t0 = self.clock() - (0.0 if animate else 1.0)
            self.frame = card_frame(0.0) if animate else card_still()
        self._shake(0)
        for c in self.strip.cards:
            c.overlay.set_on(on, self.frame)
        self.sync_timer()

    def set_active(self, active):
        """화면이 보이는지 (기본 화면이고 창이 보이며 최소화되지 않음). 안 보이면 타이머를 멈춤."""
        self.active = bool(active)
        self.sync_timer()

    def sync_timer(self):
        run = self.on and self.active
        if run and not self.timer.isActive():
            self.timer.start()
        elif not run and self.timer.isActive():
            self.timer.stop()
            self._shake(0)

    def seek(self, t):
        """t초 자리의 모양으로 그립니다 (화면 확인·테스트용)."""
        self.t0 = self.clock() - t
        self.tick()

    def tick(self):
        if not self.on:
            return
        f = card_frame(self.clock() - self.t0)
        self.frame = f
        self._shake(0 if f["settled"] else f["shake"])
        for c in self.strip.cards:
            c.overlay.set_frame(f)

    def _shake(self, dx):
        """카드 줄 전체를 좌우로 dx 픽셀 밉니다 (레이아웃 여백만 바꿈. 카드 위치를 직접 옮기면 레이아웃이 되돌림)."""
        self.strip.shake_to(dx)
