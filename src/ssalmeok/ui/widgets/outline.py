"""쌀먹 Qt - 테두리 글자(OutlineLabel). 배경 그림 위에 바로 놓이는 글자(상단 바, 미니 화면)가 그림에 묻히지 않게
글자 둘레에 받침색(스킨의 PANEL) 테두리를 그립니다.

QLabel 과 똑같이 쓰고(글자, 정렬, 여러 줄, 스타일시트의 글꼴·색), 테두리 두께와 색만 스타일시트의 qproperty 로 받습니다.
  OutlineLabel { qproperty-outlineWidth: 3; qproperty-outlineColor: #rrggbb; }
두께는 ui/theme/style.py 의 build_stylesheet 가 정합니다: 배경 그림이 있는 스킨이면 켜고, 단색 스킨이면 0(보통 QLabel 그대로)."""
import math

from PySide6.QtCore import Property, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QLabel

H_ALIGN = Qt.AlignLeft | Qt.AlignRight | Qt.AlignHCenter
V_ALIGN = Qt.AlignTop | Qt.AlignBottom | Qt.AlignVCenter


class OutlineLabel(QLabel):
    """테두리를 그릴 수 있는 QLabel. 글자는 그대로 두고(일반 글자만, 서식 있는 글자는 쓰지 않음) 두께가 0보다 크면
    글자 모양(QPainterPath)을 테두리 색으로 둥글게 한 번 그은 뒤 글자 색으로 채웁니다.
    크기 힌트에는 테두리가 글자 칸 밖으로 나가는 만큼을 더해 잘리지 않게 합니다."""

    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self.setTextFormat(Qt.PlainText)
        self._width = 0
        self._color = QColor(0, 0, 0)
        self._shape_key = None          # 글자 모양 캐시: (글자, 글꼴, 가로 정렬, 두께) -> 아래 _shape_val
        self._shape_val = None

    # ----- 스타일시트가 정하는 값 (qproperty-outlineWidth / qproperty-outlineColor) -----
    def _get_width(self):
        return self._width

    def _set_width(self, value):
        value = max(0, int(value))
        if value != self._width:
            self._width = value
            self.updateGeometry()          # 테두리 여백만큼 크기 힌트가 달라짐
            self.update()

    def _get_color(self):
        return QColor(self._color)

    def _set_color(self, value):
        value = QColor(value)
        if value != self._color:
            self._color = value
            if self._width:
                self.update()

    outlineWidth = Property(int, _get_width, _set_width)
    outlineColor = Property(QColor, _get_color, _set_color)

    def outlined(self):
        """지금 테두리를 그리는지 (두께가 있고 글자가 있음. 그림·움직이는 그림만 있으면 보통 QLabel 그대로)"""
        return self._width > 0 and bool(self.text())

    # ----- 글자 모양 -----
    def text_shape(self):
        """(글자 모양 path, 글자 덩어리 너비, 높이, 좌우 여백, 위아래 여백). path 는 덩어리 왼쪽 위를 (0, 0)으로 한 좌표.
        여백: 테두리가 글자 덩어리(글자 너비 x 줄 높이) 밖으로 삐져나가는 만큼 (보통 1~2px, 안 나가면 0)."""
        font = self.font()
        key = (self.text(), font.key(), int(self.alignment() & H_ALIGN), self._width)
        if key != self._shape_key:
            self._shape_key = key
            self._shape_val = self._build_shape(font)
        return self._shape_val

    def _build_shape(self, font):
        fm = QFontMetricsF(font)
        lines = self.text().split("\n")
        step = fm.lineSpacing()
        widths = [fm.horizontalAdvance(t) for t in lines]
        bw = max(widths) if widths else 0.0
        bh = fm.height() + step * (len(lines) - 1)
        align = self.alignment()
        path = QPainterPath()
        for i, (t, w) in enumerate(zip(lines, widths)):
            if align & Qt.AlignRight:
                x = bw - w
            elif align & Qt.AlignHCenter:
                x = (bw - w) / 2
            else:
                x = 0.0
            path.addText(QPointF(x, i * step + fm.ascent()), font, t)
        half = self._width / 2
        br = path.boundingRect().adjusted(-half, -half, half, half)
        pad_x = math.ceil(max(0.0, -br.left(), br.right() - bw))
        pad_y = math.ceil(max(0.0, -br.top(), br.bottom() - bh))
        return path, bw, bh, pad_x, pad_y

    def outline_pad(self):
        """테두리 때문에 더한 (좌우, 위아래) 여백. 테두리를 안 그리면 (0, 0)"""
        if not self.outlined():
            return 0, 0
        return self.text_shape()[3:5]

    # ----- 크기 힌트 (테두리 여백 포함) -----
    def _with_pad(self, s):
        """QLabel 크기에 테두리 여백을 더함. 글꼴에 따라(Mac 등) QLabel 높이가 글자 덩어리보다 작을 수 있어
        덩어리 크기보다 작아지지 않게 맞춘 뒤 더합니다 (안 그러면 테두리 위아래가 잘림)."""
        if not self.outlined():
            return s
        _, bw, bh, px, py = self.text_shape()
        m = self.contentsMargins()
        w = max(s.width(), math.ceil(bw) + m.left() + m.right())
        h = max(s.height(), math.ceil(bh) + m.top() + m.bottom())
        return QSize(w + 2 * px, h + 2 * py)

    def sizeHint(self):
        return self._with_pad(super().sizeHint())

    def minimumSizeHint(self):
        return self._with_pad(super().minimumSizeHint())

    # ----- 그리기 -----
    def text_origin(self):
        """글자 덩어리 왼쪽 위가 놓일 자리 (QLabel 과 같은 정렬 규칙, 테두리 여백 안쪽). 정수 픽셀로 맞춤."""
        _, bw, bh, px, py = self.text_shape()
        r = QRectF(self.contentsRect()).adjusted(px, py, -px, -py)
        align = self.alignment()
        if align & Qt.AlignRight:
            x = r.right() - bw
        elif align & Qt.AlignHCenter:
            x = r.left() + (r.width() - bw) / 2
        else:
            x = r.left()
        if align & Qt.AlignBottom:
            y = r.bottom() - bh
        elif align & Qt.AlignVCenter:
            y = r.top() + (r.height() - bh) / 2
        else:
            y = r.top()                                   # 세로 정렬이 없으면 위 (QLabel 과 같음)
        return QPointF(math.floor(x), math.floor(y))

    def paintEvent(self, e):
        if not self.outlined():
            super().paintEvent(e)
            return
        path = self.text_shape()[0]
        p = QPainter(self)
        try:
            p.setRenderHint(QPainter.Antialiasing)
            p.translate(self.text_origin())
            p.setPen(QPen(self._color, self._width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)                              # 테두리를 먼저 굵게 긋고
            p.setPen(Qt.NoPen)
            p.setBrush(self.palette().color(self.foregroundRole()))
            p.drawPath(path)                              # 그 위를 글자 색으로 채움 (테두리 안쪽 절반은 가려짐)
        finally:
            p.end()
