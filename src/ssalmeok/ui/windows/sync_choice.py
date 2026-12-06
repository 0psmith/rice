"""쌀먹 Qt - 기록 동기화에서 묻는 상자 두 가지 (앱 스킨 모양, 테두리 없는 창).
- 충돌: 이 컴퓨터 기록과 서버 기록을 나란히 보여 주고 남길 쪽을 고름. 고르지 않은 쪽은 저장 폴더에 백업 파일로 남음
- 같이 치는 중에 사기·뽑기 등을 누름: 막은 이유와 [여기를 주 기기로] / [닫기]
- 새 시즌 안내: 묻지 않는 알림 상자 (모달이 아니라 게임은 그대로 진행, [확인]으로 닫음)
  (2.5부터 다른 기기가 켜 있으면 묻지 않고 같이 치기로 켜므로 "여기서 이어 할까요?" 상자는 없어졌습니다)
OnlineService(ui/online.py)가 DialogAsker 를 통해 부릅니다. 상자는 modal() 로 감싸 떠 있는 동안 다른 창 다시 그리기를 미룹니다."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QDialog, QFrame, QGridLayout, QHBoxLayout, QVBoxLayout, QWidget

from ssalmeok.net.sync import LOCAL, SERVER
from ssalmeok.ui.widgets.common import WindowDrag, button, clear, label
from ssalmeok.ui.widgets.popup import modal, topmost_of
from ssalmeok.view.online import summary_rows
from ssalmeok.view.wrap import soft_wrap

DIALOG_W = 460


class ChoiceDialog(QDialog):
    """제목, 설명, 안쪽 내용, 아래 버튼 줄로 된 상자. 누른 버튼의 값이 choice 에 남습니다 (닫으면 None)."""

    def __init__(self, win, title, text):
        flags = Qt.Dialog | Qt.FramelessWindowHint
        if topmost_of(win):                     # '항상 위에 표시'를 켰을 때만 다른 프로그램 위에
            flags |= Qt.WindowStaysOnTopHint
        super().__init__(win, flags)
        self.win = win
        self.choice = None
        self.drag = WindowDrag(self)
        self.setObjectName("syncdialog")
        self.setWindowTitle(title)
        self.setModal(True)
        self.setFixedWidth(DIALOG_W)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 16)
        lay.setSpacing(10)
        lay.addWidget(label(title, "stitle"))
        body = label(text, "rdesc")
        body.setWordWrap(True)
        body.setMinimumHeight(body.heightForWidth(DIALOG_W - 36))   # 여러 줄이어도 잘리지 않게 (고정 너비 상자)
        lay.addWidget(body)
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
        self.buttons = {}

    def add_button(self, text, value, obj="ghost"):
        b = button(text, obj, lambda _=False: self.pick(value))
        self.btn_lay.addWidget(b)
        self.buttons[value] = b
        return b

    def pick(self, value):
        self.choice = value
        self.accept()

    def paintEvent(self, e):
        p = QPainter(self)
        try:
            p.fillRect(0, 0, self.width(), self.height(), QColor(self.win.line))
            p.fillRect(1, 1, self.width() - 2, self.height() - 2, QColor(self.win.bg))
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
        """상자를 띄우고 고를 때까지 기다립니다. 고른 값 (닫으면 None)"""
        with modal():
            self.exec()
        return self.choice


def summary_card(title, s):
    """기록 요약 카드 (제목 + 레벨·코인·보석·동물·총 입력·저장 시각)"""
    fr = QFrame()
    fr.setObjectName("shoprow")
    gl = QGridLayout(fr)
    gl.setContentsMargins(12, 10, 12, 10)
    gl.setHorizontalSpacing(10)
    gl.setVerticalSpacing(3)
    head = label(title, "rname")
    head.setWordWrap(True)                      # 닉네임이 들어간 긴 제목도 카드 폭 안에서 줄을 바꿈 (계정 합치기)
    gl.addWidget(head, 0, 0, 1, 2)
    if not s:
        gl.addWidget(label("기록 없음", "lack"), 1, 0, 1, 2)
        return fr
    for i, (name, value) in enumerate(summary_rows(s), start=1):
        gl.addWidget(label(name, "lsub"), i, 0)
        gl.addWidget(label(value, "ltext"), i, 1, Qt.AlignRight)
    return fr


class ConflictDialog(ChoiceDialog):
    def __init__(self, win, local, server, save_dir):
        super().__init__(win, "어느 기록을 쓸까요?",
                         "이 컴퓨터와 서버에 서로 다른 기록이 있어요. 계속할 기록을 골라 주세요.")
        row = clear(QWidget())
        rl = QHBoxLayout(row)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(10)
        rl.addWidget(summary_card("이 컴퓨터 기록", local), 1)
        rl.addWidget(summary_card("서버 기록", server), 1)
        self.body_lay.addWidget(row)
        note = label(soft_wrap(f"고르지 않은 기록도 지우지 않고 저장 폴더({save_dir})에 백업 파일로 남겨 둬요. "
                               "설정 > 기록 > 불러오기로 다시 쓸 수 있어요."), "rdesc")
        note.setWordWrap(True)
        self.body_lay.addWidget(note)
        self.add_button("나중에", None)
        self.add_button("이 컴퓨터 기록", LOCAL, "buy")
        self.add_button("서버 기록", SERVER, "buy")


class HelperBlockedDialog(ChoiceDialog):
    def __init__(self, win, text):
        super().__init__(win, "같이 치는 중이에요",
                         f"{text}\n이 컴퓨터를 주 기기로 바꾸면 지금 주 기기는 같이 치는 기기가 되고, "
                         "그동안 친 횟수는 그대로 더해져요.")
        self.add_button("닫기", False)
        self.add_button("여기를 주 기기로", True, "buy")


class SeasonNoticeDialog(ChoiceDialog):
    """새 시즌 안내 (모달 아님: 떠 있어도 키 입력·다른 창은 그대로)"""

    def __init__(self, win, text):
        super().__init__(win, "새 시즌", text)
        self.setModal(False)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.add_button("확인", True, "buy")


class DialogAsker:
    """OnlineService.asker: 충돌과 같이 치기 중 막힌 동작을 상자로 묻고, 새 시즌을 알립니다."""

    def __init__(self, win):
        self.win = win
        self.season_box = None

    def season_started(self, text):
        """새 시즌 안내를 묻지 않는 상자로 띄웁니다 (이미 떠 있으면 그것을 앞으로)"""
        box = self.season_box
        try:
            if box is not None and box.isVisible():
                box.raise_()
                return box
        except RuntimeError:                        # 닫혀서 지워진 상자
            pass
        box = SeasonNoticeDialog(self.win, text)
        self.season_box = box
        box.show()
        box.raise_()
        return box

    def conflict(self, local, server, save_dir):
        """LOCAL / SERVER / None(나중에)"""
        return ConflictDialog(self.win, local, server, save_dir).ask()

    def helper_blocked(self, text):
        """True(여기를 주 기기로) / False"""
        return bool(HelperBlockedDialog(self.win, text).ask())
