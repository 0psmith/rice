"""쌀먹 Qt - 도트 그림 버튼. images/btn_<이름>.png(평소)와 btn_<이름>_pressed.png(누른 모양, 16px 원본)를
버튼 크기로 키워 도트가 흐려지지 않게(가장 가까운 점으로) 그립니다. 원본을 그릴 때 키우므로 화면 배율(150% 등)에서도
실제 화면 점 수에 맞춰 한 번만 키웁니다. set_badge 로 오른쪽 위에 작은 도트 점(받을 우편 등)을 붙입니다. 막힌 항목(set_dimmed)은 흐리게(DIM_OPACITY) 그리고 누른 모양도 바꾸지 않습니다. 누르고 있는 동안이나 held 로 잡아 둔 동안(예: 대메뉴 판이 열려 있음)은 누른 모양.
그림 파일이 없으면 make_pixel_button 이 글자 버튼을 대신 만듭니다."""
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QAbstractButton, QPushButton

from ssalmeok.ui.theme.consts import DIM_OPACITY, PIXEL_SRC
from ssalmeok.ui.theme.images import get_pixmap
from ssalmeok.ui.widgets.common import set_tip

BADGE_EDGE = "#3c2622"          # 도트 점 테두리 (버튼 그림 테두리와 같은 짙은 갈색)
BADGE_DOTS = (".ooo.",          # 오른쪽 위 도트 점 모양 (원본 한 칸 = 화면 2px): o 테두리, x 안
              "oxxxo",
              "oxxxo",
              "oxxxo",
              ".ooo.")


class PixelButton(QAbstractButton):
    def __init__(self, normal, pressed=None, size=None, parent=None):
        """normal / pressed: 원본 QPixmap (pressed 가 없으면 평소 그림을 씀).
        size: 버튼 크기. 정수면 한 변(정사각형), (가로, 세로) 또는 QSize 면 그 크기 (없으면 그림 크기). 원본의 정수배로 주면 도트가 고름"""
        super().__init__(parent)
        self.normal = normal
        self.pressed = pressed or normal
        self.held = False
        self.hold_on_release = False        # 누르고 뗄 때 누른 모양을 이어 잡음 (set_hold_on_release)
        self.dimmed = False                 # 막힌 항목(준비 중 등): 흐리게 그림
        self.badge = None                   # 오른쪽 위 도트 점 색 (set_badge, 없으면 None)
        self.lift = 0                       # 그림을 위로 띄운 높이 (set_lift)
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

    def set_hold_on_release(self, on):
        """뗄 때 바로 누른 모양으로 잡아 두기. 누르면 판이 열리는 버튼(대메뉴)용: QAbstractButton 은 뗄 때 눌림을 풀고
        그 자리에서 곧바로 다시 그린 뒤에 clicked 를 보내므로, 판이 held 를 켜기 전에 평소 모양이 한 번 그려져 깜빡입니다.
        이 모드는 그 다시 그리기 전에 held 를 켭니다. 판이 안 열렸으면 부른 쪽이 set_held(False)로 풀어야 합니다."""
        self.hold_on_release = bool(on)

    def mouseReleaseEvent(self, e):
        if (self.hold_on_release and not self.dimmed and e.button() == Qt.LeftButton and self.isDown()
                and self.hitButton(e.position().toPoint())):
            self.held = True                # 눌림이 풀리며 다시 그릴 때 이미 누른 모양
        super().mouseReleaseEvent(e)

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
            p.drawPixmap(self.rect().translated(0, -self.lift), self.shown_pixmap())
            if self.badge is not None:
                self._paint_badge(p)
        finally:
            p.end()

    def set_lift(self, px):
        """그림만 px 만큼 위로 띄워 그림 (통통 튀는 움직임, ui/main/mail_fx.py). 위쪽이 비어 있는 그림이어야 잘리지 않음"""
        px = int(px)
        if px != self.lift:
            self.lift = px
            self.update()

    def set_badge(self, color):
        """오른쪽 위 작은 도트 점 (예: 받을 우편이 있음). color: 색 글자, None 이면 없앰"""
        if color != self.badge:
            self.badge = color
            self.update()

    def _paint_badge(self, p):
        """원본 16칸 기준 5x5 도트 동그라미(테두리 BADGE_EDGE, 안 color)를 오른쪽 위에. 어느 스킨 위에서도 보이게 짙은 테두리"""
        u = max(1, self.side // PIXEL_SRC)
        x0 = self.width() - 5 * u
        p.setOpacity(1.0)
        for y, row in enumerate(BADGE_DOTS):
            for x, ch in enumerate(row):
                if ch != ".":
                    p.fillRect(x0 + x * u, y * u, u, u, QColor(BADGE_EDGE if ch == "o" else self.badge))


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
