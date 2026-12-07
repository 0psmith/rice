"""쌀먹 Qt - 창 모양: 모서리마다 둥글기가 다른 둥근 사각형과 1px 테두리 창 바탕 (이슈 #145).
기본 창·별도 창·앱 상자가 같이 씁니다. 별도 창이 기본 창에 붙으면(ui/main/dock.py) 맞닿은 모서리만 각지게 그려
두 창이 한 덩어리처럼 이어집니다. radii 는 (왼쪽 위, 오른쪽 위, 오른쪽 아래, 왼쪽 아래)."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath
from PySide6.QtWidgets import QWidget


def rounded_path(x, y, w, h, radii):
    """모서리마다 반지름이 다른 둥근 사각형 (0 이면 각진 모서리)"""
    tl, tr, br, bl = (max(0.0, min(float(r), w / 2, h / 2)) for r in radii)
    path = QPainterPath()
    path.moveTo(x + tl, y)
    path.lineTo(x + w - tr, y)
    if tr:
        path.arcTo(QRectF(x + w - 2 * tr, y, 2 * tr, 2 * tr), 90, -90)
    path.lineTo(x + w, y + h - br)
    if br:
        path.arcTo(QRectF(x + w - 2 * br, y + h - 2 * br, 2 * br, 2 * br), 0, -90)
    path.lineTo(x + bl, y + h)
    if bl:
        path.arcTo(QRectF(x, y + h - 2 * bl, 2 * bl, 2 * bl), 270, -90)
    path.lineTo(x, y + tl)
    if tl:
        path.arcTo(QRectF(x, y, 2 * tl, 2 * tl), 180, -90)
    path.closeSubpath()
    return path


def inset(radii, d=1):
    """테두리 d 안쪽 모양의 반지름 (각진 모서리는 그대로 0)"""
    return tuple(max(0, r - d) if r else 0 for r in radii)


def paint_frame(p, w, h, line, bg, radii):
    """창 바탕: 둥근 모양을 테두리색(line)으로 칠하고 1px 안쪽을 바탕색(bg)으로. 바깥은 그리지 않음(투명).
    안쪽 모양(배경 그림·효과를 자를 곳)을 돌려줍니다."""
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(line))
    p.drawPath(rounded_path(0, 0, w, h, radii))
    inner = rounded_path(1, 1, max(0, w - 2), max(0, h - 2), inset(radii))
    p.setBrush(QColor(bg))
    p.drawPath(inner)
    return inner


class CornerMask(QWidget):
    """창 네 모서리 위에 얹는 작은 투명 위젯 (모서리마다 하나). 안쪽 위젯(스크롤 목록 등)이 바탕을 칠해 둥근 모서리를
    덮어도, 모양 바깥을 다시 투명하게 지우고 테두리 호를 그 위에 다시 그립니다. owner.corner_radii() 와 owner.win.line 을 씀.
    다른 위젯보다 위에 있어야 하므로 owner 가 크기가 바뀌거나 보일 때 place() 를 부릅니다."""

    def __init__(self, owner, corner):
        super().__init__(owner)
        self.owner = owner
        self.corner = corner            # 0 왼쪽 위, 1 오른쪽 위, 2 오른쪽 아래, 3 왼쪽 아래
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setFocusPolicy(Qt.NoFocus)

    def place(self, size):
        w, h = self.owner.width(), self.owner.height()
        x = 0 if self.corner in (0, 3) else w - size
        y = 0 if self.corner in (0, 1) else h - size
        self.setGeometry(x, y, size, size)
        self.raise_()

    def paintEvent(self, e):
        radii = self.owner.corner_radii()
        if not radii[self.corner]:
            return                      # 각진 모서리: 고칠 것 없음
        w, h = self.owner.width(), self.owner.height()
        p = QPainter(self)
        try:
            p.setRenderHint(QPainter.Antialiasing)
            p.translate(-self.x(), -self.y())
            outer = rounded_path(0, 0, w, h, radii)
            inner = rounded_path(1, 1, max(0, w - 2), max(0, h - 2), inset(radii))
            box = QPainterPath()
            box.addRect(QRectF(self.x(), self.y(), self.width(), self.height()))
            p.setCompositionMode(QPainter.CompositionMode_Clear)
            p.fillPath(box.subtracted(outer), Qt.transparent)
            p.setCompositionMode(QPainter.CompositionMode_SourceOver)
            p.fillPath(outer.subtracted(inner), QColor(self.owner.win.line))
        finally:
            p.end()


def corner_masks(owner):
    return [CornerMask(owner, i) for i in range(4)]
