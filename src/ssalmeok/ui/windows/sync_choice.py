"""쌀먹 Qt - 기록 동기화에서 묻는 상자 두 가지 (앱 스킨 모양, 테두리 없는 창).
- 충돌: 이 컴퓨터 기록과 서버 기록을 나란히 보여 주고 남길 쪽을 고름. 고르지 않은 쪽은 저장 폴더에 백업 파일로 남음
- 같이 치는 중에 사기·뽑기 등을 누름: 막은 이유와 [여기를 주 기기로] / [닫기]
- 전체 초기화 안내: 묻지 않는 알림 상자 (모달이 아니라 게임은 그대로 진행, [확인]으로 닫음)
  (2.5부터 다른 기기가 켜 있으면 묻지 않고 같이 치기로 켜므로 "여기서 이어 할까요?" 상자는 없어졌습니다)
OnlineService(ui/online.py)가 DialogAsker 를 통해 부릅니다. 상자 틀은 공통 AppDialog(ui/widgets/dialog.py)입니다."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QWidget

from ssalmeok.net.sync import LOCAL, SERVER
from ssalmeok.ui.widgets.common import clear, label
from ssalmeok.ui.widgets.dialog import AppDialog
from ssalmeok.view.online import summary_rows
from ssalmeok.view.wrap import soft_wrap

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


class ConflictDialog(AppDialog):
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


class HelperBlockedDialog(AppDialog):
    def __init__(self, win, text):
        super().__init__(win, "같이 치는 중이에요",
                         f"{text}\n이 컴퓨터를 주 기기로 바꾸면 지금 주 기기는 같이 치는 기기가 되고, "
                         "그동안 친 횟수는 그대로 더해져요.")
        self.add_button("닫기", False)
        self.add_button("여기를 주 기기로", True, "buy")


class SeasonNoticeDialog(AppDialog):
    """관리자 전체 초기화 안내 (모달 아님: 떠 있어도 키 입력·다른 창은 그대로)"""

    def __init__(self, win, text):
        super().__init__(win, "기록 초기화", text)
        self.setModal(False)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.add_button("확인", True, "buy")


class DialogAsker:
    """OnlineService.asker: 충돌과 같이 치기 중 막힌 동작을 상자로 묻고, 전체 초기화를 알립니다."""

    def __init__(self, win):
        self.win = win
        self.season_box = None

    def season_started(self, text):
        """전체 초기화 안내를 묻지 않는 상자로 띄웁니다 (이미 떠 있으면 그것을 앞으로)"""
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
