"""쌀먹 Qt - 오락실 게임 화면의 [크게] / [작게] (또르르 텃밭·딱 열 상자가 같이 씀).
밤의 농장·낮의 들판과 같은 설정(arcade_big)이고, 마당(self.field)을 두 배로 그립니다. 글자는 다시 그려 또렷하고 규칙의 크기는 그대로입니다.

쓰는 화면은 FIELD(마당 원래 크기), big = False, field(.k 는 big 이면 2), big_btn, pause_btns, paused, resized, ctl, focus_input 이 있어야 합니다."""
from ssalmeok.ui.widgets.common import set_tip
from ssalmeok.view import night_farm as NT

BIG_KEY = "arcade_big"
BIG_MARGIN = 12
PAUSE_GAP = 36                  # 멈춤 버튼이 마당 가운데에서 내려온 거리 (pause.py 와 같음)


class BigMixin:
    def can_big(self):
        """두 배로 키운 창이 지금 모니터의 작업 영역에 들어가는지"""
        win, (w, h) = self.window(), self.FIELD
        area = win.screen().availableGeometry()
        extra = win.height() - self.field.height() if win is not self and win.isVisible() else 120
        return area.width() >= w * 2 + BIG_MARGIN and area.height() >= h * 2 + max(90, min(extra, 160))

    def toggle_big(self):
        on = not self.big
        if on and not self.can_big():
            return
        self.ctl.set_switch(BIG_KEY, on)
        self.set_big(on)
        self.focus_input()

    def set_big(self, on):
        fits = self.can_big()
        self.big_btn.setEnabled(bool(on) or fits)
        self.big_btn.setText(NT.SMALL_TEXT if on else NT.BIG_TEXT)
        set_tip(self.big_btn, NT.SMALL_TIP if on else NT.BIG_TIP if fits else NT.NO_BIG_TIP)
        if bool(on) == self.big:
            return
        self.big = bool(on)
        self.field.setFixedSize(self.FIELD[0] * self.field.k, self.FIELD[1] * self.field.k)
        if self.paused:
            self.place_pause()
        self.resized.emit()

    def fold(self):
        """목록·결과 화면으로 감: 설정은 그대로 두고 원래 크기로"""
        if self.big:
            self.set_big(False)

    def place_pause(self):
        self.pause_btns.area_h = self.field.height() + 2 * PAUSE_GAP * (self.field.k - 1)      # 글이 커진 만큼 더 아래로
        self.pause_btns.show_at_center()
