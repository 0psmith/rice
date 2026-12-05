"""쌀먹 Qt - 도트 그림 버튼. images/btn_<이름>.png(평소)와 btn_<이름>_pressed.png(누른 모양, 16px 원본)를
버튼 크기로 키워 도트가 흐려지지 않게(가장 가까운 점으로) 그립니다. 원본을 그릴 때 키우므로 화면 배율(150% 등)에서도
실제 화면 점 수에 맞춰 한 번만 키웁니다. 막힌 항목(set_dimmed)은 흐리게(DIM_OPACITY) 그리고 누른 모양도 바꾸지 않습니다. 누르고 있는 동안이나 held 로 잡아 둔 동안(예: 대메뉴 판이 열려 있음)은 누른 모양.
그림 파일이 없으면 make_pixel_button 이 글자 버튼을 대신 만듭니다."""
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QAbstractButton, QPushButton

from ssalmeok.ui.theme.consts import DIM_OPACITY, PIXEL_SRC
from ssalmeok.ui.theme.images import get_pixmap
from ssalmeok.ui.widgets.common import set_tip


class PixelButton(QAbstractButton):
    def __init__(self, normal, pressed=None, size=None, parent=None):
        """normal / pressed: 원본 QPixmap (pressed 가 없으면 평소 그림을 씀).
        size: 버튼 크기. 정수면 한 변(정사각형), (가로, 세로) 또는 QSize 면 그 크기 (없으면 그림 크기). 원본의 정수배로 주면 도트가 고름"""
        super().__init__(parent)
        self.normal = normal
        self.pressed = pressed or normal
        self.held = False
        self.dimmed = False                 # 막힌 항목(준비 중 등): 흐리게 그림
        if size is None:
            w, h = normal.width(), normal.height()
        elif isinstance(size, QSize):
            w, h = size.width(), size.height()
        elif isinstance(size, (tuple, list)):
            w, h = int(size[0]), int(size[1])
        else:
            w = h = int(size) or normal.width()
        self.side = w                       # 정사각형 버튼의 한 변 (정사각형이 아니면 가로)
        self.setFixedSize(w, h)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)

    def set_held(self, on):
        """누른 모양으로 잡아 두기 (판이 열려 있는 동안)"""
        on = bool(on)
        if on != self.held:
            self.held = on
            self.update()

    def set_dimmed(self, on):
        on = bool(on)
        if on != self.dimmed:
            self.dimmed = on
            self.setCursor(Qt.ArrowCursor if on else Qt.PointingHandCursor)
            self.update()

    def shown_pixmap(self):
        if self.dimmed:
            return self.normal
        return self.pressed if (self.isDown() or self.held) else self.normal

    def sizeHint(self):
        return self.size()

    def paintEvent(self, e):
        p = QPainter(self)
        try:
            p.setRenderHint(QPainter.SmoothPixmapTransform, False)   # 화면 배율이 있어도 도트 그대로
            if self.dimmed:
                p.setOpacity(DIM_OPACITY)
            p.drawPixmap(self.rect(), self.shown_pixmap())
        finally:
            p.end()


def make_pixel_button(icon, size, text, command, tip=None, obj="plain"):
    """그림 버튼(btn_<icon>.png, size 픽셀)을 만듭니다. 그림이 없으면 글자 버튼(obj 모양). 말풍선은 set_tip (앱 말풍선)."""
    pm = get_pixmap(f"btn_{icon}", PIXEL_SRC)
    if pm is not None:
        btn = PixelButton(pm, get_pixmap(f"btn_{icon}_pressed", PIXEL_SRC), size)
    else:
        btn = QPushButton(text)
        btn.setObjectName(obj)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setFocusPolicy(Qt.NoFocus)
    if command is not None:
        btn.clicked.connect(lambda _=False: command())
    set_tip(btn, tip or text)
    return btn
