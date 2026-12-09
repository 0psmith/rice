"""쌀먹 Qt - 불러오는 중 표시 (이슈 #198). 오래 걸리는 그림을 기다리는 동안 화면을 멈추지 않고 그 자리에 돌아가는 고리를 보입니다.
- Spinner: 작은 고리. 보이는 동안만 타이머가 돕니다.
- ThumbSlot: 썸네일 자리 (QLabel). fill(결과)에 그림 / None / thumbs.LOADING 을 주면 그림을 넣거나 스피너를 보이고,
  done(그림) 을 콜백으로 넘기면 다 됐을 때 그림으로 바꿉니다 (그새 지워진 자리면 아무것도 안 함).
스킨마다 바탕색이 달라서 고리는 반투명 회색 두 겹(바닥 고리 + 도는 호)으로 밝은·어두운 바탕 모두에서 보이게 그립니다."""
from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QLabel, QWidget

from ssalmeok.ui.theme.thumbs import LOADING

SPIN_MS = 60                # 한 칸 도는 간격
SPIN_STEP = 30              # 한 번에 도는 각도 (도)
SPIN_ARC = 100              # 도는 호의 길이 (도)
SPIN_TRACK = QColor(128, 128, 128, 70)
SPIN_ARC_COLOR = QColor(110, 110, 110, 230)


class Spinner(QWidget):
    """불러오는 중 고리 (마우스는 받지 않음)"""

    def __init__(self, size=16, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.angle = 0
        self.timer = QTimer(self)
        self.timer.setInterval(SPIN_MS)
        self.timer.timeout.connect(self.step)

    def step(self):
        self.angle = (self.angle + SPIN_STEP) % 360
        self.update()

    def showEvent(self, e):
        super().showEvent(e)
        self.timer.start()

    def hideEvent(self, e):
        self.timer.stop()
        super().hideEvent(e)

    def paintEvent(self, e):
        s = min(self.width(), self.height())
        pen_w = max(2.0, s / 8)
        r = QRectF(pen_w / 2, pen_w / 2, s - pen_w, s - pen_w)
        p = QPainter(self)
        try:
            p.setRenderHint(QPainter.Antialiasing)
            pen = QPen(SPIN_TRACK, pen_w)
            p.setPen(pen)
            p.drawEllipse(r)
            pen.setColor(SPIN_ARC_COLOR)
            pen.setCapStyle(Qt.RoundCap)
            p.setPen(pen)
            p.drawArc(r, -self.angle * 16, SPIN_ARC * 16)   # Qt 각도는 1/16 도, 시계 반대 방향이 + 라서 빼면 시계 방향으로 돎
        finally:
            p.end()


class ThumbSlot(QLabel):
    """썸네일 자리. 크기를 고정하고, 기다리는 동안 가운데에 Spinner 를 보입니다."""

    def __init__(self, w, h, spinner=16, parent=None):
        super().__init__(parent)
        self.setFixedSize(w, h)
        self.setAlignment(Qt.AlignCenter)
        self.spin_size = min(spinner, w, h)
        self.spinner = None

    def fill(self, got):
        """got: QPixmap / None(그림 없음: 빈 자리) / LOADING(스피너)"""
        if got is LOADING:
            if self.spinner is None:
                self.spinner = Spinner(self.spin_size, self)
                self.spinner.move((self.width() - self.spin_size) // 2, (self.height() - self.spin_size) // 2)
            self.spinner.show()
            return
        self._stop()
        if got is not None:
            self.setPixmap(got)

    def done(self, pm):
        """그림이 다 됐을 때 (콜백). 그새 지워진 자리면 아무것도 하지 않습니다."""
        try:
            self.fill(pm)
        except RuntimeError:            # C++ 쪽이 이미 지워짐 (목록을 다시 만듦)
            pass

    def loading(self):
        return self.spinner is not None and not self.spinner.isHidden()

    def _stop(self):
        if self.spinner is not None:
            self.spinner.hide()
            self.spinner.deleteLater()
            self.spinner = None
