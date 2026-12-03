"""쌀먹 Qt - 별도 창의 공통 틀 (상점 / 뽑기 / 설정 / 공지 / 레벨 표 / 작물 정보 / 업데이트).
테두리 없는 창이고, 제목줄을 끌어 옮기고 ✕ 또는 Esc로 닫습니다. 부모를 MainWindow로 두어 같은 스타일시트(스킨·글꼴)를 그대로
물려받습니다. 안쪽은 self.outer(세로 배치)에 위젯을 더해 만듭니다.

다시 그리기: 창마다 KINDS(다시 그려야 하는 바뀜 종류)를 정하면 controller.changed 를 받아 on_changed(kinds)를 부릅니다.
- 창이 숨겨져 있으면 바뀐 종류만 적어 두었다가 다시 보일 때 그립니다.
- 확인 상자나 파일 고르기 창이 떠 있는 동안(modal)에는 미뤘다가 닫힌 뒤에 그립니다. 그동안 그리면 상자를 띄운 버튼이
  지워질 수 있기 때문입니다."""
from contextlib import contextmanager

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QColor, QGuiApplication, QPainter
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QLayout, QScrollArea, QVBoxLayout, QWidget

from ssalmeok.ui.theme.consts import MODAL_RETRY_MS, POPUP_W
from ssalmeok.ui.widgets.common import WindowDrag, button, clear, label
from ssalmeok.ui.widgets.tips import hide_if_within

_modal_depth = 0            # 지금 떠 있는 확인 상자 수 (modal() 로 감싼 것)
_waiting = []               # 확인 상자 때문에 다시 그리기를 미룬 창들


@contextmanager
def modal():
    """확인 상자(QMessageBox.exec)나 파일 고르기 창을 띄우는 동안 감쌉니다. 그동안 별도 창 다시 그리기를 미루고,
    끝나면 미룬 창을 (이벤트 루프로 돌아간 뒤) 그립니다."""
    global _modal_depth
    _modal_depth += 1
    try:
        yield
    finally:
        _modal_depth -= 1
        if _modal_depth == 0:
            waiting, _waiting[:] = list(_waiting), []
            for w in waiting:
                QTimer.singleShot(0, w.flush_pending)


def clamp_pos(x, y, w, h, area):
    """창(w x h)을 (x, y)에 두되 area(왼쪽, 위, 너비, 높이) 밖으로 나가지 않게 밉니다.
    창이 area보다 크면 왼쪽 위(제목줄)가 보이게 맞춥니다."""
    left, top, aw, ah = area
    return max(left, min(x, left + aw - w)), max(top, min(y, top + ah - h))


def screen_area(widget):
    """widget(기본 창)이 있는 모니터의 작업 영역 (작업표시줄 뺀 곳): (왼쪽, 위, 너비, 높이). 못 구하면 None."""
    scr = None
    try:
        scr = QGuiApplication.screenAt(widget.frameGeometry().center()) or widget.screen()
    except Exception:
        scr = None
    scr = scr or QGuiApplication.primaryScreen()
    if scr is None:
        return None
    a = scr.availableGeometry()
    return a.x(), a.y(), a.width(), a.height()


def modal_active():
    """확인 상자가 떠 있는지 (modal() 로 감싼 것, 또는 Qt가 아는 모달 창)"""
    return _modal_depth > 0 or QApplication.activeModalWidget() is not None


class PopupWindow(QWidget):
    KINDS = frozenset()         # 이 창이 다시 그려야 하는 바뀜 종류 (ui/controller.py 의 KINDS 중). 'all'은 늘 받음

    def __init__(self, win, title, obj):
        super().__init__(win, Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.win = win
        self.game = win.game
        self.ctl = getattr(win, "ctl", None)
        self.drag = WindowDrag(self)
        self._pending = set()           # 아직 그리지 못한 바뀜 종류 (숨겨져 있었거나 확인 상자가 떠 있었음)
        self._retry = QTimer(self)
        self._retry.setSingleShot(True)
        self._retry.setInterval(MODAL_RETRY_MS)
        self._retry.timeout.connect(self.flush_pending)
        self.setObjectName(obj)
        self.setWindowTitle(title)
        self.outer = QVBoxLayout(self)
        self.outer.setContentsMargins(1, 1, 1, 1)         # 둘레 테두리 1px (paintEvent가 칠함)
        self.outer.setSpacing(0)
        self.outer.setSizeConstraint(QLayout.SetFixedSize)
        head = clear(QWidget())
        self.head_lay = QHBoxLayout(head)
        self.head_lay.setContentsMargins(14, 12, 10, 4)
        self.title_lbl = label(title, "stitle")
        self.head_lay.addWidget(self.title_lbl)
        self.head_lay.addStretch(1)
        self.close_btn = button("✕", "xbtn", self.close)
        self.head_lay.addWidget(self.close_btn)
        self.outer.addWidget(head)
        self.head = head
        if self.KINDS and self.ctl is not None:
            self.ctl.changed.connect(self._on_changed)

    def set_title(self, text):
        self.setWindowTitle(text)
        self.title_lbl.setText(text)

    def add_head_widget(self, widget):
        """제목줄 오른쪽(✕ 앞)에 위젯을 넣습니다 (상점 코인, 뽑기 보석)."""
        i = self.head_lay.indexOf(self.close_btn)
        self.head_lay.insertWidget(i, widget)
        self.head_lay.insertSpacing(i + 1, 10)

    def make_scroll(self, height):
        """세로 스크롤 목록 영역 (고정 크기, 휠 한 칸 = 30px)"""
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.NoFrame)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        sc.setFixedSize(POPUP_W, height)
        sc.verticalScrollBar().setSingleStep(10)
        return sc

    def make_tabs(self, names, on_select):
        """탭 버튼 줄. 버튼 목록을 돌려줍니다 (고른 탭 표시는 style_tabs)."""
        tabs = clear(QWidget())
        tl = QHBoxLayout(tabs)
        tl.setContentsMargins(10, 0, 10, 4)
        tl.setSpacing(2)
        btns = []
        for i, name in enumerate(names):
            b = button(name, "tab", lambda _=False, i=i: on_select(i))
            b.setCheckable(True)
            tl.addWidget(b)
            btns.append(b)
        tl.addStretch(1)
        self.outer.addWidget(tabs)
        return btns

    @staticmethod
    def swap(scroll, content, keep=None):
        """목록 내용을 새로 갈아 끼웁니다 (보던 스크롤 위치 유지). 이전 내용은 누른 버튼이 그 안에 있을 수 있어 나중에 지움."""
        bar = scroll.verticalScrollBar()
        keep = bar.value() if keep is None else keep
        old = scroll.takeWidget()
        if old is not None:
            hide_if_within(old)             # 지울 목록 안에 떠 있던 말풍선만 닫음 (머리의 코인 숫자 말풍선은 그대로)
        scroll.setWidget(content)
        if old is not None:
            old.hide()
            old.deleteLater()
        bar.setValue(keep)
        QTimer.singleShot(0, lambda: bar.setValue(keep))

    # ----- 자리 -----
    def show_near(self, anchor, dx):
        """기본 창(anchor) 옆(dx만큼 오른쪽 아래)에서 창을 보입니다. anchor가 있는 모니터의 작업 영역 안으로 밀어서,
        미니 창이 화면 구석에 있어도 별도 창이 화면 밖으로 나가지 않게 합니다."""
        self.ensurePolished()
        self.adjustSize()                       # 보이기 전에 크기를 정해 자리를 잡음
        self.move(*self.fit_pos(anchor.x() + dx, anchor.y() + dx, anchor))
        self.show()
        x, y = self.fit_pos(self.x(), self.y(), anchor)     # 보인 뒤 크기가 달라졌으면 다시 맞춤
        if (x, y) != (self.x(), self.y()):
            self.move(x, y)

    def fit_pos(self, x, y, anchor):
        area = screen_area(anchor)
        if area is None:
            return x, y
        return clamp_pos(x, y, self.width(), self.height(), area)

    # ----- 다시 그리기 (controller.changed) -----
    def _on_changed(self, kinds):
        got = {"all"} if "all" in kinds else (set(kinds) & self.KINDS)
        if not got:
            return
        self._pending |= got
        self.flush_pending()

    def flush_pending(self):
        """적어 둔 바뀜을 그립니다. 숨겨져 있으면 다음에 보일 때, 확인 상자가 떠 있으면 닫힌 뒤에."""
        if not self._pending or not self.isVisible():
            return
        if modal_active():
            self.defer()
            return
        kinds = frozenset(self._pending)
        self._pending.clear()
        self.on_changed(kinds)

    def defer(self, kinds=()):
        """확인 상자가 닫힐 때까지 다시 그리기를 미룹니다."""
        self._pending |= set(kinds)
        if self not in _waiting:
            _waiting.append(self)
        self._retry.start()

    def take_pending(self):
        """창 전체를 지금 상태로 다시 그릴 때 부릅니다 (적어 둔 바뀜은 이번에 같이 그려짐)."""
        self._pending.clear()

    def on_changed(self, kinds):
        """바뀐 종류(kinds, 'all' 포함 가능)에 맞춰 다시 그립니다. 창마다 바꿔 씀."""

    def showEvent(self, e):
        super().showEvent(e)
        if self._pending:
            QTimer.singleShot(0, self.flush_pending)

    # ----- 바탕 / 끌기 / 닫기 -----
    def paintEvent(self, e):
        p = QPainter(self)
        try:
            p.fillRect(0, 0, self.width(), self.height(), QColor(self.win.line))
            p.fillRect(1, 1, self.width() - 2, self.height() - 2, QColor(self.win.bg))
        finally:
            p.end()

    def drag_bottom(self):
        """이 높이 위쪽을 눌러 끌면 창을 옮깁니다 (기본: 제목줄)."""
        return self.head.geometry().bottom()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and e.position().y() < self.drag_bottom():
            self.drag.press(e)
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        self.drag.move(e)
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        self.drag.release()
        super().mouseReleaseEvent(e)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.close()
            return
        super().keyPressEvent(e)

    def closeEvent(self, e):
        hide_if_within(self)
        super().closeEvent(e)
