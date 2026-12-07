"""쌀먹 Qt - 별도 창 자석 모드 (이슈 #171). 별도 창 제목줄의 자석 토글(독킹 토글 왼쪽)을 켜면 모드(설정 magnet_popups,
컴퓨터마다)가 켜집니다. 독킹 모드(ui/main/dock.py)와 같이 켤 수 없어, 하나를 켜면 다른 쪽이 꺼집니다.
자석 모드에서 별도 창은 평소처럼 따로 뜨고, 제목줄을 끌어 기본 창 변 가까이 가져가면 그 변에 달라붙습니다 (magnet_pos).
붙은 창(attached)은 기본 창을 옮길 때 같이 움직이고, 끌어 떼어 내거나 닫거나 모드를 끄면 풀립니다. 여러 창이 붙을 수 있습니다.
미니 화면에서는 따라오지도 달라붙지도 않고, 기본 화면으로 돌아오면 붙어 있던 창이 다시 제자리로 옵니다."""
from ssalmeok.ui.widgets.popup import PopupWindow, magnet_pos

MAGNET_KEY = "magnet_popups"


class Magnet:
    def __init__(self, win):
        self.win = win
        self.attached = {}              # 붙은 별도 창 -> 기본 창 왼쪽 위에서 떨어진 (dx, dy)

    def on(self):
        return bool(self.win.ctl.switch(MAGNET_KEY))

    def active(self):
        """지금 달라붙고 따라오는지 (모드가 켜져 있고 기본 화면)"""
        return self.on() and not self.win.mini

    def anchor(self):
        win = self.win
        return win.x(), win.y(), win.width(), win.height()

    def toggle(self, w, on):
        """별도 창의 자석 토글. 켜면 독킹 모드를 끄고(보이는 창은 그 자리에), 이미 기본 창 가까이 있는 창들을 붙입니다."""
        on = bool(on)
        if on != self.on():
            self.win.ctl.set_switch(MAGNET_KEY, on)
        self.attached.clear()
        if on:
            dock = getattr(self.win, "dock", None)
            if dock is not None and dock.on():
                dock.toggle(w, False)
            if self.active():
                for p in self.win.findChildren(PopupWindow):
                    if p.isVisible():
                        self.settle(p, p.x(), p.y())
        self.sync_buttons()

    def off(self):
        """독킹 모드가 켜질 때: 자석 모드를 끕니다."""
        if self.on():
            self.toggle(None, False)

    def drag(self, w, x, y):
        """w 를 (x, y)로 끄는 중: 기본 창 변 가까이면 달라붙은 자리를 돌려주고 붙은 창으로 적습니다. 멀면 떼어 냄."""
        if not self.active():
            self.attached.pop(w, None)
            return x, y
        x, y, hit = magnet_pos(self.anchor(), (x, y, w.width(), w.height()))
        if hit:
            self.attached[w] = (x - self.win.x(), y - self.win.y())
        else:
            self.attached.pop(w, None)
        return x, y

    def settle(self, w, x, y):
        """w 를 (x, y)에 놓음: 달라붙을 자리면 그리로 옮기고 붙입니다."""
        x, y = self.drag(w, x, y)
        if (x, y) != (w.x(), w.y()):
            w.move(x, y)

    def detach(self, w):
        self.attached.pop(w, None)

    def is_attached(self, w):
        return w in self.attached

    def follow(self):
        """기본 창이 움직임: 붙은 창들이 따라옵니다."""
        if not self.active():
            return
        win = self.win
        for w, (dx, dy) in list(self.attached.items()):
            if not w.isVisible():
                del self.attached[w]
            elif (w.x(), w.y()) != (win.x() + dx, win.y() + dy):
                w.move(win.x() + dx, win.y() + dy)

    def set_mini(self, mini):
        """기본 화면으로 돌아오면 붙어 있던 창을 다시 제자리로."""
        if not mini:
            self.follow()

    def sync_buttons(self):
        for p in self.win.findChildren(PopupWindow):
            p.sync_magnet_button()
