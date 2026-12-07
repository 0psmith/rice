"""쌀먹 Qt - 화면 효과(비, 눈 등). 창의 모든 위젯 위에 투명한 그림을 겹쳐 그립니다. 마우스는 그대로 아래 위젯으로 갑니다.
어떤 효과를 보일지, 지금 몇 번째 프레임인지, 갱신 간격은 view/effects.py 가 화면 없이 계산합니다."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QPainter, QPainterPath
from PySide6.QtWidgets import QWidget

from ssalmeok.ui.theme.consts import MINI_RADIUS, NORMAL_RADIUS


class EffectOverlay(QWidget):
    """창 전체를 덮는 투명한 위젯. 그릴 그림은 source.fx_pixmaps()가 돌려줍니다 (보이는 효과마다 한 장).
    source.mini 가 참이면 둥근 모서리 안쪽만 그립니다."""

    def __init__(self, parent, source):
        super().__init__(parent)
        self.source = source
        self.setObjectName("clear")
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setFocusPolicy(Qt.NoFocus)

    def paintEvent(self, e):
        p = QPainter(self)
        try:
            pixmaps = self.source.fx_pixmaps()
            if not pixmaps:
                return
            # 창 모양 안쪽만: 미니는 창 전체, 기본 화면은 테두리 1px 안쪽에 놓여 반지름도 1 작게
            r = MINI_RADIUS if self.source.mini else NORMAL_RADIUS - 1
            path = QPainterPath()
            path.addRoundedRect(QRectF(0, 0, self.width(), self.height()), r, r)
            p.setClipPath(path)
            for pm in pixmaps:
                p.drawPixmap(0, 0, pm)
        finally:
            p.end()
