"""쌀먹 Qt - 적용 시각 고르기 (관리 창의 배율 탭, 콘텐츠 관리 창의 편집기가 같이 씀. 관리 창 우편 탭의 기한도 글자·처음 값·옮기기
버튼만 바꿔 씀).
[스위치] 시각 직접 정하기
    [2026-12-04 14:30] [-10분] [+10분] [+1시간]      (켰을 때만, 좁은 창에서도 넘치지 않게 둘째 줄)
- 스위치를 끄면(기본) value() 는 None 이고, 서버가 2분 뒤(분 단위로 올림)로 정합니다.
- 켜면 지금부터 10분 뒤를 5분 단위로 올린 때가 들어가고, 칸에 적거나 버튼으로 옮깁니다. value() 는 epoch 초.
- 칸은 이 컴퓨터의 시간대로 보여 주지만 보내는 값은 절대 시각이라, 받는 앱은 모두 같은 서버 시각에 바뀝니다.
글자와 규칙(처음 값, 문제 글)은 view/admin.py 에 있습니다."""
import time

from PySide6.QtCore import QDateTime, QEvent, Qt, Signal
from PySide6.QtWidgets import QAbstractSpinBox, QDateTimeEdit, QHBoxLayout, QVBoxLayout, QWidget

from ssalmeok.ui.widgets.common import button, clear, label
from ssalmeok.ui.widgets.rows import Switch
from ssalmeok.view import admin as A

EDIT_W = 136                    # 시각 칸의 가장 작은 너비 (글꼴이 넓으면 글자에 맞춰 넓힘)
EDIT_PAD = 28                   # 시각 칸 글자 양옆 여백 (테두리·안쪽 여백)
EDIT_SAMPLE = "2026-12-05 00:00"


class TimeBox(QDateTimeEdit):
    """시각 칸 (분 단위, 위아래 화살표 없이). 휠은 목록 스크롤로 넘김 (지나가다 값이 바뀌지 않게)"""

    def __init__(self):
        super().__init__()
        self.setDisplayFormat(A.AT_FORMAT)
        self.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.setCalendarPopup(False)
        self.setAlignment(Qt.AlignCenter)
        self.fit()

    def fit(self):
        """글꼴(스킨·고른 글꼴)이 바뀌어도 시각 글자가 잘리지 않는 너비로"""
        self.setFixedWidth(max(EDIT_W, self.fontMetrics().horizontalAdvance(EDIT_SAMPLE) + EDIT_PAD))

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() in (QEvent.FontChange, QEvent.StyleChange):
            self.fit()

    def showEvent(self, e):
        self.fit()
        super().showEvent(e)

    def wheelEvent(self, e):
        e.ignore()


class WhenPicker(QWidget):
    """적용 시각 고르기. changed() 는 켜고 끄거나 시각이 바뀔 때"""
    changed = Signal()

    def __init__(self, ctl, clock=time.time, text=A.AT_SWITCH, start=A.start_at, steps=A.AT_STEPS):
        """ctl: Controller (스위치 색). clock: 이 컴퓨터 시계 (처음 값, 테스트에서 바꿈).
        text: 스위치 글자, start(지금) -> 켤 때 넣을 처음 값(epoch 초), steps: 옮기기 버튼 ((초, 글자), ...)"""
        super().__init__()
        clear(self)
        self.clock = clock
        self.start = start
        self.on = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(6)
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(6)
        self.switch = Switch(ctl, False, self.set_on)
        top.addWidget(self.switch)
        top.addWidget(label(text, "ltext"))
        top.addStretch(1)
        outer.addLayout(top)
        self.row = clear(QWidget())         # 켰을 때만 보이는 둘째 줄: 시각 칸과 옮기기 버튼
        lay = QHBoxLayout(self.row)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.edit = TimeBox()
        self.edit.dateTimeChanged.connect(lambda _dt: self.changed.emit())
        lay.addWidget(self.edit)
        self.step_btns = []
        for secs, name in steps:
            b = button(name, "ghost", lambda _=False, s=secs: self.step(s))
            self.step_btns.append(b)
            lay.addWidget(b)
        lay.addStretch(1)
        outer.addWidget(self.row)
        self._sync()

    def set_on(self, on):
        """스위치: 켜면 처음 값(10분 뒤를 5분 단위로 올림)을 넣음"""
        self.on = bool(on)
        self.switch.on = self.on
        self.switch.update()
        if self.on:
            self.set_value(self.start(self.clock()))
        self._sync()
        self.changed.emit()

    def _sync(self):
        self.edit.setEnabled(self.on)
        self.row.setVisible(self.on)

    def set_value(self, at):
        """at: epoch 초 (None 이면 끔)"""
        if at is None:
            if self.on:
                self.set_on(False)
            return
        self.edit.setDateTime(QDateTime.fromSecsSinceEpoch(int(at)))

    def step(self, secs):
        self.edit.setDateTime(self.edit.dateTime().addSecs(int(secs)))

    def state(self):
        """다시 그릴 때 이어 쓸 값: (켜짐, epoch 초 또는 None)"""
        return self.on, (float(self.edit.dateTime().toSecsSinceEpoch()) if self.on else None)

    def restore(self, state):
        """state() 로 받아 둔 값을 다시 넣음 (화면을 새로 그린 뒤)"""
        on, at = state or (False, None)
        if on and at is not None:
            self.on = True
            self.switch.on = True
            self.edit.setDateTime(QDateTime.fromSecsSinceEpoch(int(at)))
            self._sync()

    def value(self):
        """고른 적용 시각 (epoch 초) 또는 None (끔 = 서버가 2분 뒤로)"""
        if not self.on:
            return None
        self.edit.interpretText()
        return float(self.edit.dateTime().toSecsSinceEpoch())
