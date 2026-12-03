"""쌀먹 Qt - 별도 창의 공통 틀 (공지 / 레벨 표 / 작물 정보). 테두리 없는 창, 제목줄을 끌어 옮기고 ✕ 또는 Esc로 닫습니다.
부모를 MainWindow로 두어 같은 스타일시트(스킨·글꼴)를 그대로 물려받습니다. 안쪽은 self.outer(세로 배치)에 위젯을 더해 만듭니다."""
from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QLayout, QPushButton, QScrollArea, QVBoxLayout, QWidget

from ssalmeok.ui.theme.consts import POPUP_W
from ssalmeok.ui.widgets.tips import hide_all

DRAG_START = 4


class PopupWindow(QWidget):
    def __init__(self, win, title, obj):
        super().__init__(win, Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.win = win
        self.game = win.game
        self._press = None
        self._dragging = False
        self.setObjectName(obj)
        self.setWindowTitle(title)
        self.outer = QVBoxLayout(self)
        self.outer.setContentsMargins(1, 1, 1, 1)         # 둘레 테두리 1px (paintEvent가 칠함)
        self.outer.setSpacing(0)
        self.outer.setSizeConstraint(QLayout.SetFixedSize)
        head = QWidget()
        head.setObjectName("clear")
        hl = QHBoxLayout(head)
        hl.setContentsMargins(14, 12, 10, 4)
        self.title_lbl = QLabel(title)
        self.title_lbl.setObjectName("stitle")
        hl.addWidget(self.title_lbl)
        hl.addStretch(1)
        close = QPushButton("✕")
        close.setObjectName("xbtn")
        close.setCursor(Qt.PointingHandCursor)
        close.setFocusPolicy(Qt.NoFocus)
        close.clicked.connect(self.close)
        hl.addWidget(close)
        self.outer.addWidget(head)
        self.head = head

    def set_title(self, text):
        self.setWindowTitle(text)
        self.title_lbl.setText(text)

    def make_scroll(self, height):
        """세로 스크롤 목록 영역 (고정 크기, 휠 한 칸 = 30px)"""
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.NoFrame)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        sc.setFixedSize(POPUP_W, height)
        sc.verticalScrollBar().setSingleStep(10)
        return sc

    @staticmethod
    def swap(scroll, content, keep=None):
        """목록 내용을 새로 갈아 끼웁니다 (보던 스크롤 위치 유지). 이전 내용은 누른 버튼이 그 안에 있을 수 있어 나중에 지움."""
        bar = scroll.verticalScrollBar()
        keep = bar.value() if keep is None else keep
        old = scroll.takeWidget()
        scroll.setWidget(content)
        if old is not None:
            old.hide()
            old.deleteLater()
        bar.setValue(keep)
        QTimer.singleShot(0, lambda: bar.setValue(keep))

    # ----- 바탕 / 끌기 / 닫기 -----
    def paintEvent(self, e):
        p = QPainter(self)
        try:
            p.fillRect(0, 0, self.width(), self.height(), QColor(self.win.line))
            p.fillRect(1, 1, self.width() - 2, self.height() - 2, QColor(self.win.bg))
        finally:
            p.end()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and e.position().y() < self.head.geometry().bottom():     # 제목줄에서만 끌어 옮김
            self._press = e.globalPosition().toPoint()
            self._dragging = False
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._press is not None and not self._dragging and e.buttons() & Qt.LeftButton:
            if (e.globalPosition().toPoint() - self._press).manhattanLength() > DRAG_START:
                self._dragging = True
                h = self.windowHandle()
                if h is not None:
                    h.startSystemMove()
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        self._press = None
        self._dragging = False
        super().mouseReleaseEvent(e)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.close()
            return
        super().keyPressEvent(e)

    def closeEvent(self, e):
        hide_all()
        super().closeEvent(e)
