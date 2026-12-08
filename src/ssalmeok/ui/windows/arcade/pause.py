"""쌀먹 Qt - 오락실 판 도중 나가기와 멈춤 화면 버튼 (이슈 #197). 단어 소나기·두더지 잡기 화면이 같이 씁니다.

- 게임 화면 윗줄 왼쪽의 [‹ 나가기] (quit_button): 누르면 화면이 quit_asked 를 보내고, 창(window.py 의 ask_quit)이
  판을 멈춘 뒤 '이번 판을 그만둘까요?'를 묻습니다. [그만두기] 면 판을 버리고(점수·순위·일일 퀘스트에 안 셈) 맵으로, [계속하기] 면 이어 합니다.
- 멈춤 화면(Esc, 창이 포커스를 잃음)의 [계속하기] / [나가기] (PauseButtons): 마당 위에 얹고 멈춘 동안만 보입니다.
- 버튼은 키보드 포커스를 가져가지 않습니다 (단어 소나기의 Space·Enter 는 입력 칸의 단어 제출)."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QWidget

from ssalmeok.ui.widgets.common import button

QUIT_TEXT = "‹ 나가기"
QUIT_TITLE = "이번 판을 그만둘까요?"
QUIT_BODY = "나간 판은 점수·순위와 일일 퀘스트에 들어가지 않아요."
QUIT_YES, QUIT_NO = "그만두기", "계속하기"


def quit_button(callback):
    """게임 화면 윗줄 왼쪽의 [‹ 나가기]"""
    return button(QUIT_TEXT, "ghost", lambda _=False: callback())


class PauseButtons(QWidget):
    """멈춤 화면 가운데 안내 아래의 [계속하기] / [나가기]. field 의 자식이라 마당 위에 겹쳐 보입니다.
    area_h: 안내가 가운데 놓이는 높이 (단어 소나기는 논 위, 두더지 잡기는 마당 전체)"""

    def __init__(self, field, on_resume, on_quit, area_h):
        super().__init__(field)
        self.setObjectName("clear")
        self.setAttribute(Qt.WA_NoMousePropagation)     # 버튼 사이 빈 곳을 눌러도 마당의 '누르면 계속'이 되지 않게
        self.area_h = area_h
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        lay.addWidget(button(QUIT_NO, "buy", lambda _=False: on_resume()))
        lay.addWidget(button("나가기", "ghost", lambda _=False: on_quit()))
        self.hide()

    def show_at_center(self):
        """마당 가운데 안내('멈췄어요') 아래에 띄움"""
        self.adjustSize()
        field = self.parentWidget()
        self.move((field.width() - self.width()) // 2, self.area_h // 2 + 36)
        self.show()
        self.raise_()
