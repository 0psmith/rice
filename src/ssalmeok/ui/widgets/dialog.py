"""쌀먹 Qt - 앱 모양 상자 (이슈 #139). 확인·고르기·안내 상자는 모두 여기 것을 씁니다 (QMessageBox 는 쓰지 않음).
테두리 없는 창에 스킨 바탕·테두리를 둥근 모서리로 직접 그리고, 제목·설명·(안쪽 내용)·아래 버튼 줄로 됩니다. 버튼은 common.button 이고
모양은 objectName: ghost(아니요·취소 쪽), buy(하는 쪽), danger(되돌릴 수 없는 동작: 빨강).
- confirm(부모, 제목, 글, 하는 쪽 글자, 취소 글자, danger) -> True / False (Esc·닫기는 False)
- choose(부모, 제목, 글, [(글자, 값, 모양)], escape=None) -> 누른 버튼의 값 (Esc 는 escape)
- notice(부모, 제목, 글, [(글자, 값, 모양)], on_pick) -> 기다리지 않는 상자 (게임은 그대로 돎)
기다리는 상자는 popup.modal() 로 감싸, 떠 있는 동안 다른 창 다시 그리기를 미룹니다."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QDialog, QHBoxLayout, QVBoxLayout, QWidget

from ssalmeok.ui.theme.consts import NORMAL_RADIUS
from ssalmeok.ui.theme.shape import paint_frame
from ssalmeok.ui.widgets.common import WindowDrag, button, clear, label
from ssalmeok.ui.widgets.popup import modal, topmost_of

DIALOG_W = 460
DIALOG_BG, DIALOG_LINE = "#141a10", "#2c3a24"      # 기본 창을 못 찾을 때(부모 없음) 바탕·테두리


def main_of(w):
    """w 에서 부모를 따라 올라가 기본 창(MainWindow: 바탕색 bg·테두리색 line 을 가짐)을 찾습니다. 없으면 None."""
    while w is not None:
        if hasattr(w, "bg") and hasattr(w, "line") and hasattr(w, "ctl"):
            return w
        w = w.parentWidget()
    return None


class AppDialog(QDialog):
    """제목, 설명, 안쪽 내용(body_lay), 아래 버튼 줄로 된 상자. 누른 버튼의 값이 choice 에 남습니다 (Esc·닫으면 None).
    parent 를 부모로 그 위 가운데에 뜨고, 색과 '항상 위'는 기본 창을 따릅니다."""

    def __init__(self, parent, title, text):
        win = main_of(parent)
        flags = Qt.Dialog | Qt.FramelessWindowHint
        if topmost_of(win):                     # '항상 위에 표시'를 켰을 때만 다른 프로그램 위에
            flags |= Qt.WindowStaysOnTopHint
        super().__init__(parent, flags)
        self.win = win
        self.choice = None
        self.drag = WindowDrag(self)
        self.setObjectName("syncdialog")
        self.setWindowTitle(title)
        self.setModal(True)
        self.setAttribute(Qt.WA_TranslucentBackground, True)    # 둥근 모서리 바깥을 투명하게
        self.setFixedWidth(DIALOG_W)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 16)
        lay.setSpacing(10)
        self.title_lbl = label(title, "stitle")
        lay.addWidget(self.title_lbl)
        self.text_lbl = label(text, "rdesc")
        self.text_lbl.setWordWrap(True)
        self.text_lbl.setMinimumHeight(self.text_lbl.heightForWidth(DIALOG_W - 36))   # 여러 줄이어도 잘리지 않게 (고정 너비)
        lay.addWidget(self.text_lbl)
        self.text_lbl.setVisible(bool(text))    # 붙인 뒤에 (부모 없을 때 보이면 잠깐 따로 창이 뜸, 이슈 #202)
        self.body = clear(QWidget())
        self.body_lay = QVBoxLayout(self.body)
        self.body_lay.setContentsMargins(0, 0, 0, 0)
        self.body_lay.setSpacing(8)
        lay.addWidget(self.body)
        btns = clear(QWidget())
        self.btn_lay = QHBoxLayout(btns)
        self.btn_lay.setContentsMargins(0, 4, 0, 0)
        self.btn_lay.setSpacing(8)
        self.btn_lay.addStretch(1)
        lay.addWidget(btns)
        self.by_value = {}
        self._order = []

    def add_button(self, text, value, obj="ghost"):
        """버튼을 오른쪽 끝에 더합니다. 누르면 choice = value 로 닫힘"""
        b = button(text, obj, lambda _=False: self.pick(value))
        self.btn_lay.addWidget(b)
        self.by_value[value] = b
        self._order.append(b)
        return b

    def buttons(self):
        """버튼 목록 (더한 차례)"""
        return list(self._order)

    def pick(self, value):
        self.choice = value
        self.accept()

    def colors(self):
        win = self.win
        return (getattr(win, "line", DIALOG_LINE), getattr(win, "bg", DIALOG_BG))

    def paintEvent(self, e):
        line, bg = self.colors()
        p = QPainter(self)
        try:
            paint_frame(p, self.width(), self.height(), line, bg, (NORMAL_RADIUS,) * 4)
        finally:
            p.end()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.drag.press(e)
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        self.drag.move(e)
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        self.drag.release()
        super().mouseReleaseEvent(e)

    def ask(self):
        """상자를 띄우고 고를 때까지 기다립니다. 고른 값 (Esc·닫으면 None)"""
        with modal():
            self.exec()
        return self.choice


def choose_box(parent, title, text, buttons):
    """고르기 상자를 만들기만 합니다 (띄우지 않음). buttons: [(글자, 값, 모양)] 또는 [(글자, 값, 모양, 누를 수 있는지)] 왼쪽부터"""
    box = AppDialog(parent, title, text)
    for b in buttons:
        btn = box.add_button(b[0], b[1], b[2])
        if len(b) > 3 and not b[3]:
            btn.setEnabled(False)               # 예: 코인이 모자란 쪽 (상점 기간제/영구 고르기)
    return box


def choose(parent, title, text, buttons, escape=None):
    """기다리는 고르기 상자. buttons: [(글자, 값, 모양)] 왼쪽부터 (네 번째 칸 False 면 그 버튼을 막음). 누른 버튼의 값, Esc 는 escape"""
    got = choose_box(parent, title, text, buttons).ask()
    return escape if got is None else got


def confirm(parent, title, text, yes, no="취소", danger=False):
    """기다리는 확인 상자: [no] [yes]. yes 를 누르면 True. danger 면 yes 버튼이 빨강(되돌릴 수 없는 동작)"""
    return choose(parent, title, text, [(no, False, "ghost"), (yes, True, "danger" if danger else "buy")],
                  escape=False) is True


def notice(parent, title, text, buttons=(("확인", True, "buy"),), on_pick=None):
    """기다리지 않는 안내 상자 (모달 아님: 떠 있어도 게임·다른 창은 그대로). 버튼을 누르면 닫히고 on_pick(값).
    닫히면 지워집니다. 만든 상자를 돌려줍니다."""
    box = AppDialog(parent, title, text)
    box.setModal(False)
    box.setAttribute(Qt.WA_DeleteOnClose, True)
    for b_text, value, obj in buttons:
        box.add_button(b_text, value, obj)
    if on_pick is not None:
        box.accepted.connect(lambda: on_pick(box.choice))
    box.show()
    box.raise_()
    return box
