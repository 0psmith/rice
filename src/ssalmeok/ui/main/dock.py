"""쌀먹 Qt - 별도 창 독킹 (이슈 #143, 탭 #165). 별도 창 제목줄의 독킹 토글(✕ 왼쪽)을 켜면 그 창이 기본 창 오른쪽(안 들어가면 왼쪽)
윗변에 붙고, 기본 창을 옮기면 따라옵니다. 독킹 모드(설정 dock_popups, 컴퓨터마다)가 켜져 있는 동안 다른 메뉴를 열면
새 창을 따로 띄우지 않고 그 자리의 탭으로 엽니다: 붙었던 창들(tabs) 중 하나(current)만 보이고 나머지는 숨겨 두며,
탭이 둘 이상이면 별도 창 틀(PopupWindow)이 제목줄 위에 탭 줄을 그립니다. 창을 닫으면 그 탭만 닫히고 이웃 탭이 보입니다.
토글을 끄면 보이는 창은 그 자리에 남은 일반 창이 되고 숨어 있던 탭은 닫으며 모드도 꺼집니다.
붙은 창의 제목줄을 끌면 기본 창이 같이 움직입니다.
미니 화면에서는 붙이기만 잠시 풉니다 (이슈 #149): 보이던 탭은 그 자리에 떠 있는 창이 되어 자기만 끌리고, 탭은 그대로라
새로 여는 창도 그 떠 있는 창의 탭으로 열립니다. 기본 화면으로 돌아오면 보이던 탭을 다시 기본 창 옆에 붙입니다."""
from ssalmeok.ui.theme.consts import NORMAL_RADIUS
from ssalmeok.ui.widgets.popup import PopupWindow, dock_pos, joined_radii, screen_area

DOCK_KEY = "dock_popups"


class Dock:
    def __init__(self, win):
        self.win = win
        self.tabs = []                  # 탭으로 묶인 별도 창들 (연 순서)
        self.current = None             # 그중 보이는 탭 (없으면 None, 모드는 그대로)
        self._shape = None              # 마지막으로 그린 이어진 모양 (바뀔 때만 다시 그림)

    def on(self):
        return bool(self.win.ctl.switch(DOCK_KEY))

    def is_docked(self, w):
        """w 가 지금 기본 창에 붙어 보이는지 (미니 화면에서는 늘 아님: 잠시 풀어 둠)"""
        return w is not None and w is self.current and not self.win.mini

    def marked(self, w):
        """w 가 탭인지 (토글 모양. 미니에서는 떠 있는 탭 창)"""
        return w is not None and w in self.tabs

    def shown_tabs(self, w):
        """w 의 제목줄 위에 그릴 탭들: w 가 보이는 탭이고 탭이 둘 이상일 때만 (미니에서도)"""
        return list(self.tabs) if w is not None and w is self.current and len(self.tabs) > 1 else []

    def show(self, w):
        """독킹 모드에서 별도 창 열기: w 를 탭으로 더하고 그 탭을 보입니다 (보이던 탭은 숨김)."""
        old = self.current
        if w not in self.tabs:
            self.tabs.append(w)
        self.current = w
        if self.win.mini:                   # 미니에서는 붙이지 않고 떠 있는 탭 창으로
            self.float(w, old)
        else:
            self.attach(w)
        if old is not None and old is not w and old.isVisible():
            old.hide()
        self.sync_shape()

    def attach(self, w):
        """보일 탭 w 를 기본 창 옆 자리에 보입니다."""
        w._placed = None                    # 붙은 자리는 '사용자가 끌어 놓은 자리'로 기억하지 않음
        w.ensurePolished()
        self.sync_buttons()                 # 탭 줄을 먼저 맞춰야 크기가 정해짐
        w.adjustSize()
        self.place()
        w.show()
        self.place()                        # 보인 뒤 크기가 달라졌으면 다시 맞춤

    def float(self, w, old):
        """미니 화면: 탭 w 를 떠 있는 창으로 보입니다. 보이던 탭(old)이 있으면 그 자리에, 없으면 미니 창 옆에."""
        w.ensurePolished()
        self.sync_buttons()
        if w.isVisible():                   # 이미 떠 있던 창이 탭이 됨: 그 자리 그대로
            return
        if old is not None and old is not w and old.isVisible():
            w._placed = None
            w.adjustSize()
            w.move(old.x(), old.y())
            w.show()
        else:
            w.show_near(self.win)

    def pick(self, w):
        """탭을 누름: 그 창으로 바꿉니다."""
        if self.marked(w):
            self.show(w)
            w.raise_()
            w.activateWindow()

    def toggle(self, w, on):
        """별도 창의 토글: 켜면 모드를 켜고 그 창을 붙임, 끄면 그 자리에 두고 모드를 끔 (숨어 있던 탭은 닫음)."""
        if bool(on) != self.on():
            self.win.ctl.set_switch(DOCK_KEY, bool(on))
        if on:
            magnet = getattr(self.win, "magnet", None)
            if magnet is not None:
                magnet.off()                # 자석 모드와 같이 켤 수 없음 (ui/main/magnet.py)
            self.show(w)
            w.raise_()
        else:
            self.close_all(keep_visible=True)

    def close_all(self, keep_visible=False):
        """탭을 모두 내려놓습니다 (모드는 그대로). keep_visible: 보이는 창은 떠 있는 일반 창으로 남기고 숨은 탭만 닫음."""
        tabs, self.tabs, self.current = self.tabs, [], None
        for t in tabs:
            if not (keep_visible and t.isVisible()):
                t.close()
        self.sync_buttons()

    def closed(self, w):
        """별도 창이 닫힘: 그 탭만 닫고 이웃 탭을 보입니다 (모드는 그대로: 다음에 여는 창이 붙음)."""
        if w not in self.tabs:
            return
        i = self.tabs.index(w)
        self.tabs.remove(w)
        if self.current is w:
            self.current = None
            if self.tabs and self.win.isVisible():
                self.current = self.tabs[min(i, len(self.tabs) - 1)]
                if self.win.mini:
                    self.float(self.current, w)         # 닫히는 창 자리에
                else:
                    self.attach(self.current)
        self.sync_buttons()

    def place(self):
        """붙은 창을 기본 창 옆 자리로."""
        w, win = self.current, self.win
        if w is not None and not win.mini:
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
        """미니 화면으로 가면 보이던 탭을 풀어 그 자리에 떠 있게 두고, 돌아오면 다시 붙입니다 (미니인지는 win.mini)."""
        if not mini and self.tabs:
            if self.current is None:
                self.current = self.tabs[-1]
            self.attach(self.current)
        self.sync_buttons()
        self.place()

    def sync_buttons(self):
        for p in self.win.findChildren(PopupWindow):
            p.sync_dock_button()
        self.sync_shape()
