"""쌀먹 Qt - 작은 공용 부품: 글자·버튼 만들기, 누르는 카드(ClickCard), 색 견본, 숫자 글자, 클릭 가능 표시, 가는 가로 막대"""
import math

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QTextEdit, QWidget

from ssalmeok.core.fmt import fmt
from ssalmeok.ui.theme.consts import BOOST_NAMES, DRAG_START, MONEY_IMG, MONEY_NAME
from ssalmeok.ui.theme.images import get_pixmap
from ssalmeok.ui.widgets.tips import text_changed, watch


def clear(widget):
    """바탕을 비운 위젯 (스타일시트의 #clear: 창 바탕이 그대로 비침)"""
    widget.setObjectName("clear")
    return widget


MD_INDENT = 16          # 마크다운 목록 한 단계 들여쓰기(px). Qt 기본 40px 이면 글이 탭을 넣은 것처럼 밀려 보임
MD_MARGIN = 2           # 글 상자 안쪽 여백(px). Qt 기본 4px


def text_box(width=None, height=None):
    """마크다운을 보이는 읽기 전용 글 상자 (공지·패치노트·업데이트 노트·공지 미리보기가 같이 씀).
    목록 들여쓰기와 안쪽 여백을 줄여 글 머리가 창의 다른 글과 같은 줄에서 시작하게 합니다."""
    t = QTextEdit()
    t.setReadOnly(True)                              # 읽기 전용 (글자 선택·복사는 됨)
    t.setFrameShape(QFrame.NoFrame)
    doc = t.document()
    doc.setIndentWidth(MD_INDENT)
    doc.setDocumentMargin(MD_MARGIN)
    if width is not None and height is not None:
        t.setFixedSize(width, height)
    elif height is not None:
        t.setFixedHeight(height)
    return t


def label(text, obj, align=None, width=None):
    """글자. obj: 위젯 이름(모양을 스타일시트가 정함)"""
    lb = QLabel(text)
    lb.setObjectName(obj)
    if width is not None:
        lb.setFixedWidth(width)
    if align is not None:
        lb.setAlignment(align)
    return lb


def button(text, obj, callback):
    """글자 버튼 (손가락 커서, 키보드 포커스 없음)"""
    b = QPushButton(text)
    b.setObjectName(obj)
    b.setCursor(Qt.PointingHandCursor)
    b.setFocusPolicy(Qt.NoFocus)
    b.clicked.connect(callback)
    return b


class ClickCard(QFrame):
    """누를 수 있는 카드(줄·칸) 공통 틀 (이슈 #137). 왼쪽 버튼으로 누르고 그 안에서 떼면 clicked 를 보내고 callback() 도 부릅니다.
    누르는 동안(안에 있을 때만)은 속성 pressed="true" 라 스타일시트가 눌린 모양을 그립니다(style.py 의 #shoprow·#dexbox).
    안의 버튼은 따로 눌립니다(버튼이 누름을 가져감). clickable 이 거짓이면 손가락 커서도, 클릭도 없는 그냥 카드입니다.
    obj: 모양(objectName). 기본은 상점 줄과 같은 shoprow"""
    clicked = Signal()

    def __init__(self, obj="shoprow", callback=None, clickable=True):
        super().__init__()
        self.setObjectName(obj)
        self.cb = callback
        self.clickable = bool(clickable)
        self._down = False
        self.setProperty("pressed", "false")
        if self.clickable:
            self.setCursor(Qt.PointingHandCursor)

    def _show_pressed(self, on):
        v = "true" if on else "false"
        if self.property("pressed") != v:
            self.setProperty("pressed", v)
            self.style().unpolish(self)                 # 속성 선택자([pressed="true"])를 다시 읽게
            self.style().polish(self)
            self.update()

    def _inside(self, e):
        return self.rect().contains(e.position().toPoint())

    def mousePressEvent(self, e):
        if self.clickable and e.button() == Qt.LeftButton:
            self._down = True
            self._show_pressed(True)
            e.accept()
            return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._down:
            self._show_pressed(self._inside(e))         # 누른 채 밖으로 나가면 눌린 모양을 풂 (거기서 떼면 클릭 아님)
            e.accept()
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self._down and e.button() == Qt.LeftButton:
            self._down = False
            self._show_pressed(False)
            e.accept()
            if self._inside(e):
                self.clicked.emit()
                if self.cb is not None:
                    self.cb()
            return
        super().mouseReleaseEvent(e)


def swatch_row(colors, line):
    """스킨 색 견본 한 줄 (색마다 작은 네모, 테두리 line 색)"""
    sw = clear(QWidget())
    sl = QHBoxLayout(sw)
    sl.setContentsMargins(0, 0, 0, 2)
    sl.setSpacing(2)
    for color in colors:
        box = QFrame()
        box.setFixedSize(20, 12)
        box.setStyleSheet(f"background: {color}; border: 1px solid {line};")
        sl.addWidget(box)
    sl.addStretch(1)
    return sw


def full_text(n, suffix=""):
    """단위로 줄여서 보이는 숫자만 전체 숫자 글자를 돌려줍니다 (이미 전체가 보이면 빈 글자)."""
    n = int(n)
    return "" if fmt(n) == f"{n:,}" else f"{n:,}{suffix}"


def boost_text(game, kind, name=True):
    """'작물 x2 · 28:41' / '레벨 x2 · 04:10' (부스트 중이 아니면 빈 글자).
    name=False 면 'x2 · 28:41' (상단 바: 옆의 움직이는 그림이 종류를 보여 주고, 이름은 말풍선에. 좁은 자리에 맞춤)"""
    info = game.boost_info(kind)
    if info is None:
        return ""
    left = max(0, int(math.ceil(game.boost_left(kind))))
    head = f"{BOOST_NAMES[kind]} " if name else ""
    return f"{head}x{info[0]} · {left // 60:02d}:{left % 60:02d}"


def set_tip(widget, text):
    """말풍선 글자를 바뀐 경우에만 고칩니다 (빈 글자면 말풍선 없음). 처음 부를 때 말풍선 필터를 붙입니다."""
    watch(widget)
    if widget.toolTip() != text:
        widget.setToolTip(text)
        text_changed(widget)


def set_bar_value(bar, value):
    """진행 바 값을 바꿉니다. 같은 값이면 아무것도 안 합니다. 바뀌었으면 True.
    QProgressBar.setValue 는 그 자리에서 바로 다시 그려서(repaint) 카드마다 화면을 한 번씩 따로 내보내므로,
    다시 그리기를 잠깐 막고 값을 바꾼 뒤 풀어서(풀면 update 로 미뤄 둠) 이번에 바뀐 바들이 다음 그리기에서 한 번에 그려지게 합니다."""
    if bar.value() == value:
        return False
    bar.setUpdatesEnabled(False)
    try:
        bar.setValue(value)
    finally:
        bar.setUpdatesEnabled(True)
    return True


def make_clickable(widget, action):
    """왼쪽 클릭(거의 안 움직였을 때)하면 action을 부르게 표시합니다. 실제 처리는 MainWindow.mouseReleaseEvent가 합니다."""
    widget.click_action = action
    widget.setCursor(Qt.PointingHandCursor)


class WindowDrag:
    """테두리 없는 창 끌기: 누른 채 DRAG_START 넘게 움직이면 창을 옮기고, 거의 안 움직이고 떼면 클릭으로 봅니다.
    창의 mousePress/Move/ReleaseEvent 에서 press / move / release 를 부릅니다."""

    def __init__(self, window):
        self.window = window
        self.start = None
        self.dragging = False

    def press(self, e):
        self.start = e.globalPosition().toPoint()
        self.dragging = False

    def move(self, e):
        if self.start is not None and not self.dragging and e.buttons() & Qt.LeftButton:
            if (e.globalPosition().toPoint() - self.start).manhattanLength() > DRAG_START:
                self.dragging = True
                h = self.window.windowHandle()
                if h is not None:
                    h.startSystemMove()

    def release(self):
        """뗄 때. 끌지 않고 누른 것이었으면(클릭) True"""
        clicked = self.start is not None and not self.dragging
        self.start = None
        self.dragging = False
        return clicked


class MoneyBox(QWidget):
    """[재화 그림] 숫자 한 묶음 (그림이 없으면 '숫자 코인'처럼 이름을 붙임). 단위로 줄여 보이는 숫자는 말풍선에 전체 숫자."""

    def __init__(self, kind, obj, parent=None):
        """kind: 'coin' / 'gem' / obj: 숫자 글자의 위젯 이름(모양을 스타일시트가 정함)"""
        super().__init__(parent)
        self.kind = kind
        self.setObjectName("clear")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        pm = get_pixmap(f"{kind}_16px", MONEY_IMG)
        self.icon = pm is not None
        if self.icon:
            pic = QLabel()
            pic.setObjectName("clear")
            pic.setPixmap(pm)
            lay.addWidget(pic)
        self.label = QLabel("0")
        self.label.setObjectName(obj)
        lay.addWidget(self.label)
        self._shown = None

    def set_amount(self, n, tail=""):
        n = int(n)
        if self._shown == (n, tail):
            return
        self._shown = (n, tail)
        text = fmt(n) if self.icon else f"{fmt(n)} {MONEY_NAME[self.kind]}"
        self.label.setText(text + tail)
        set_tip(self.label, full_text(n, " " + MONEY_NAME[self.kind]))


class HBar(QWidget):
    """작물 카드 영역 아래의 가는 가로 막대. 카드가 다 보이면 아무것도 안 그립니다. 끌어서 카드 영역을 움직임."""

    def __init__(self, scrollbar, parent=None):
        super().__init__(parent)
        self.sb = scrollbar
        self.line = QColor("#2f3d27")
        self.hot = QColor("#9ccc5a")
        self._grab = 0.0
        self.setFixedHeight(8)
        self.setCursor(Qt.PointingHandCursor)
        scrollbar.valueChanged.connect(self.update)
        scrollbar.rangeChanged.connect(self.update)

    def set_colors(self, line, hot):
        self.line = QColor(line)
        self.hot = QColor(hot)
        self.update()

    def lohi(self):
        total = max(1, self.sb.maximum() + self.sb.pageStep())
        return self.sb.value() / total, (self.sb.value() + self.sb.pageStep()) / total

    def paintEvent(self, e):
        lo, hi = self.lohi()
        if hi - lo >= 0.999:
            return
        w = max(1, self.width())
        p = QPainter(self)
        p.fillRect(0, 2, w, 4, self.line)
        p.fillRect(int(lo * w), 1, max(1, int((hi - lo) * w)), 6, self.hot)
        p.end()

    def mousePressEvent(self, e):
        lo, hi = self.lohi()
        f = e.position().x() / max(1, self.width())
        self._grab = (f - lo) if lo <= f <= hi else (hi - lo) / 2      # 막대를 잡았으면 잡은 자리 유지
        self.mouseMoveEvent(e)

    def mouseMoveEvent(self, e):
        total = self.sb.maximum() + self.sb.pageStep()
        f = e.position().x() / max(1, self.width()) - self._grab
        self.sb.setValue(int(f * total))
