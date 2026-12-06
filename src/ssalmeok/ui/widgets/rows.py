"""쌀먹 Qt - 카드 줄 부품: 구역 제목, 카드 한 장(왼쪽 글, 오른쪽 버튼·스위치·슬라이더), 켜고 끄는 스위치, 슬라이더.
설정 창과 온라인 창들(계정, 친구·순위, 권한)이 같은 모양을 쓰도록 여기에 둡니다 (RowsMixin 을 창에 섞어 씀)."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QFrame, QHBoxLayout, QSlider, QVBoxLayout, QWidget

from ssalmeok.ui.theme.consts import SLIDER_W, SWITCH_H, SWITCH_W
from ssalmeok.ui.theme.style import font_css, font_spec, skin_colors
from ssalmeok.ui.widgets.common import button, clear, label
from ssalmeok.view.wrap import soft_wrap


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


class Slider(QSlider):
    """가로 슬라이더. 휠은 받지 않습니다 (목록을 굴리다가 값이 바뀌지 않게, 휠은 바깥 스크롤로).
    끄는 동안은 값을 방향키 한 칸(step) 단위로 맞춥니다: 슬라이더 폭이 값 칸 수보다 좁으면 마우스 1px 에 값이
    1을 넘게 뛰어 50 같은 값을 못 고르기 때문 (이슈 #85).
    끄는 도중에 숨겨지면(창이 닫히거나 목록을 다시 만듦) on_cancel 을 부릅니다 (미리 보던 것을 되돌리게)."""

    def __init__(self, value, maximum, step, on_cancel=None):
        super().__init__(Qt.Horizontal)
        self.setRange(0, maximum)
        self.setSingleStep(step)
        self.setPageStep(step * 2)
        self.setValue(value)
        self.setFixedWidth(SLIDER_W)
        self.setCursor(Qt.PointingHandCursor)
        self.on_cancel = on_cancel
        self.step = max(1, int(step))
        self.sliderMoved.connect(self._snap)

    def _snap(self, v):
        """끄는 위치를 step 단위로 (끝값은 그대로 갈 수 있게 범위 안으로)"""
        snapped = max(self.minimum(), min(self.maximum(), round(v / self.step) * self.step))
        if snapped != v:
            self.setSliderPosition(snapped)

    def wheelEvent(self, e):
        e.ignore()

    def hideEvent(self, e):
        if self.isSliderDown() and self.on_cancel is not None:
            self.on_cancel()
        super().hideEvent(e)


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
        nm = label(soft_wrap(name), "rname")
        nm.setWordWrap(True)                    # 기기 이름 등이 붙은 긴 제목도 카드 폭 안에서 줄을 바꿈
        if name_font:
            nm.setStyleSheet(font_css(font_spec(name_font, 12, "bold")))
        ml.addWidget(nm)
        if desc:
            d = label(soft_wrap(desc), "rdesc")      # 파일 이름처럼 띄어쓰기 없는 긴 낱말도 줄을 바꿀 수 있게
            d.setWordWrap(True)
            ml.addWidget(d)

    def toggle(self, lay, name, desc, on, callback, enabled=True):
        ml, rl = self.card(lay)
        self.text_block(ml, name, desc)
        rl.addWidget(Switch(self.ctl, on, callback, enabled), 0, Qt.AlignRight)

    def slider(self, lay, name, desc, value, maximum, step, text_of, on_move, on_set):
        """글과 오른쪽 슬라이더 + 값 글자. 끄는 동안은 on_move(값)(미리 보기, 끄다 말면 on_move(None)),
        놓거나 누르거나 방향키로 바꾸면 on_set(값)(저장). 만든 슬라이더를 돌려줍니다."""
        ml, rl = self.card(lay)
        self.text_block(ml, name, desc)
        box = clear(QWidget())
        hl = QHBoxLayout(box)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(8)
        sl = Slider(value, maximum, step, lambda: on_move(None))
        val = label(text_of(value), "hot9")
        val.ensurePolished()
        val.setMinimumWidth(val.fontMetrics().horizontalAdvance(text_of(maximum)) + 2)
        val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        hl.addWidget(sl)
        hl.addWidget(val)

        def changed(v):
            val.setText(text_of(v))
            if sl.isSliderDown():
                on_move(v)
            else:
                on_set(v)

        sl.valueChanged.connect(changed)
        sl.sliderReleased.connect(lambda: on_set(sl.value()))
        rl.addWidget(box, 0, Qt.AlignRight)
        return sl

    def action(self, lay, name, desc, btn_text, callback, obj="ghost", enabled=True):
        """글과 오른쪽 버튼 하나. 만든 버튼을 돌려줍니다."""
        ml, rl = self.card(lay)
        self.text_block(ml, name, desc)
        b = button(btn_text, obj, callback)
        b.setEnabled(enabled)
        rl.addWidget(b, 0, Qt.AlignRight)
        return b
