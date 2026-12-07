"""쌀먹 Qt - 별도 창 독킹 (이슈 #143). 별도 창 제목줄의 독킹 토글(✕ 왼쪽)을 켜면 그 창이 기본 창 오른쪽(안 들어가면 왼쪽)
윗변에 붙고, 기본 창을 옮기면 따라옵니다. 독킹 모드(설정 dock_popups, 컴퓨터마다)가 켜져 있는 동안 다른 메뉴를 열면
새 창을 따로 띄우지 않고 붙어 있던 창을 닫고 그 자리에 엽니다. 토글을 끄면 그 자리에 남은 일반 창이 되고 모드도 꺼집니다.
붙은 창의 제목줄을 끌면 기본 창이 같이 움직입니다.
미니 화면에서는 독킹을 잠시 풉니다 (이슈 #149): 붙어 있던 창은 그 자리에 떠 있는 일반 창이 되고 새로 여는 창도 일반 창처럼 뜹니다.
모드와 붙일 창(current)은 기억해 두었다가 기본 화면으로 돌아오면 다시 붙입니다."""
from ssalmeok.ui.theme.consts import NORMAL_RADIUS
from ssalmeok.ui.widgets.popup import PopupWindow, dock_pos, joined_radii, screen_area

DOCK_KEY = "dock_popups"


class Dock:
    def __init__(self, win):
        self.win = win
        self.current = None             # 붙어 있는 별도 창 (닫으면 None, 모드는 그대로). 미니에서는 돌아가면 붙일 창
        self._shape = None              # 마지막으로 그린 이어진 모양 (바뀔 때만 다시 그림)

    def on(self):
        return bool(self.win.ctl.switch(DOCK_KEY))

    def is_docked(self, w):
        """w 가 지금 기본 창에 붙어 있는지 (미니 화면에서는 늘 아님: 잠시 풀어 둠)"""
        return self.marked(w) and not self.win.mini

    def marked(self, w):
        """w 가 붙일 창으로 정해져 있는지 (토글 모양. 미니에서는 기본 화면으로 돌아가면 붙음)"""
        return w is not None and w is self.current

    def show(self, w):
        """독킹 모드에서 별도 창 열기: 붙어 있던 다른 창은 닫고 w 를 붙입니다."""
        if self.win.mini:                   # 미니에서는 일반 창처럼 띄우고, 기본 화면으로 돌아가면 이 창을 붙임
            self.current = w
            self.sync_buttons()
            if not w.isVisible():
                w.show_near(self.win)
            return
        old = self.current
        if old is not None and old is not w and old.isVisible():
            self.current = None
            old.close()
        self.current = w
        self.sync_buttons()
        w.ensurePolished()
        w.adjustSize()
        self.place()
        w.show()
        self.place()                        # 보인 뒤 크기가 달라졌으면 다시 맞춤

    def toggle(self, w, on):
        """별도 창의 토글: 켜면 모드를 켜고 그 창을 붙임, 끄면 그 자리에 두고 모드를 끔."""
        if bool(on) != self.on():
            self.win.ctl.set_switch(DOCK_KEY, bool(on))
        if on:
            self.show(w)
            w.raise_()
        else:
            if self.current is w:
                self.current = None
            self.sync_buttons()

    def closed(self, w):
        """별도 창이 닫힘 (모드는 그대로: 다음에 여는 창이 붙음)."""
        if self.current is w:
            self.current = None
            self.sync_buttons()

    def place(self):
        """붙은 창을 기본 창 옆 자리로."""
        w, win = self.current, self.win
        if w is not None and not win.mini and w.isVisible():
            anchor = (win.x(), win.y(), win.width(), win.height())
            x, y = dock_pos(anchor, w.width(), w.height(), screen_area(win))
            if (x, y) != (w.x(), w.y()):
                w.move(x, y)
        self.sync_shape()

    # ----- 이어진 모양 (이슈 #145) -----
    def joint(self):
        """붙은 창이 기본 창에 틈 없이 붙어 보이면 joined_radii 결과, 아니면 None"""
        w, win = self.current, self.win
        if w is None or win.mini or not w.isVisible() or not win.isVisible():
            return None
        return joined_radii((win.x(), win.y(), win.width(), win.height()),
                            (w.x(), w.y(), w.width(), w.height()), NORMAL_RADIUS)

    def main_radii(self):
        """기본 창(기본 화면) 모서리 반지름"""
        j = self.joint()
        return j[0] if j else (NORMAL_RADIUS,) * 4

    def popup_shape(self):
        """붙은 창의 (모서리 반지름, 지울 테두리 (x, 위, 아래) 또는 None). 맞닿은 테두리는 기본 창 것만 보이게
        겹치는 높이만큼 붙은 창 쪽 테두리를 바탕색으로 덮습니다 (양 끝 1px 은 남겨 가로 테두리와 이어지게)."""
        j = self.joint()
        if not j:
            return (NORMAL_RADIUS,) * 4, None
        w, win = self.current, self.win
        y0 = max(0, win.y() - w.y()) + 1
        y1 = min(w.height(), win.y() + win.height() - w.y()) - 1
        x = 0 if j[2] == "right" else w.width() - 1
        return j[1], ((x, y0, y1) if y1 > y0 else None)

    def sync_shape(self):
        """이어진 모양이 바뀌었으면 기본 창과 별도 창들을 다시 그립니다."""
        w, win = self.current, self.win
        key = (id(w), self.joint(), w and (w.y() - win.y(), w.height()))
        if key == self._shape:
            return
        self._shape = key
        win.update()
        for p in win.findChildren(PopupWindow):
            if p.isVisible():
                p.update()

    def set_mini(self, mini):
        """미니 화면으로 가면 붙은 창을 풀어 그 자리에 떠 있게 두고, 돌아오면 다시 붙입니다 (미니인지는 win.mini)."""
        w = self.current
        if w is not None and not mini and not w.isVisible():
            self.current = None             # 미니에 있는 동안 숨겨진 창은 다시 붙이지 않음
        self.sync_buttons()
        self.place()

    def sync_buttons(self):
        for p in self.win.findChildren(PopupWindow):
            p.sync_dock_button()
        self.sync_shape()
