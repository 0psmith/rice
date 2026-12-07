"""쌀먹 Qt - 대메뉴 펼침 판. 기본 화면 상단의 대메뉴 버튼을 누르면 버튼 아래에 뜨는 작은 판입니다 (3 x 3 그림 버튼, 오른쪽 위 ✕).
목록·순서·막힘(준비 중, 온라인 꺼짐)은 view/menu.py 가 정하고, 여기서는 그리기와 자리만 맡습니다. 막힌 항목은 흐리게 그립니다.
Qt 팝업 창이라 판 밖을 누르거나 Esc 를 누르면 닫힙니다. 대메뉴 버튼을 다시 눌러 닫을 때는 그 누름이 버튼으로 다시 가서
판이 또 열리지 않게 합니다 (WA_NoMouseReplay). 항목을 누르면 판을 닫고 on_pick(id)를 부릅니다. 막힌 항목은 말풍선만 보입니다.
받을 것이 있는 항목(도전과제)은 오른쪽 위 빨간 점 (set_badges, PixelButton.set_badge)."""
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLayout, QVBoxLayout, QWidget

from ssalmeok.ui.theme.consts import MENU_BTN, MENU_GAP, MENU_PAD
from ssalmeok.ui.widgets.common import button, clear
from ssalmeok.ui.widgets.pixel_button import make_pixel_button
from ssalmeok.ui.widgets.popup import clamp_pos, screen_area
from ssalmeok.ui.widgets.tips import hide_if_within
from ssalmeok.view.menu import MENU_COLS, menu_rows


class MenuPanel(QFrame):
    def __init__(self, parent, on_pick):
        super().__init__(parent, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setObjectName("menupanel")
        self.on_pick = on_pick
        self.anchor = None                  # 판을 연 버튼 (닫힐 때 누른 모양을 풀고, 다시 누름은 버튼으로 보내지 않음)
        self.bg, self.line = "#141a10", "#2f3d27"
        self.buttons = {}                   # id -> 버튼
        self.entries = []
        self.badges = {}                    # id -> 빨간 점 색 (set_badges, 칸을 다시 만들어도 다시 붙임)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(MENU_PAD, 0, MENU_PAD, MENU_PAD)
        lay.setSpacing(0)
        lay.setSizeConstraint(QLayout.SetFixedSize)      # 버튼에 딱 맞는 크기
        head = clear(QWidget())
        hl = QHBoxLayout(head)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.addStretch(1)
        self.close_btn = button("✕", "xbtn", self.close)
        hl.addWidget(self.close_btn)
        lay.addWidget(head)
        grid_box = clear(QWidget())
        self.grid = QGridLayout(grid_box)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(MENU_GAP)
        lay.addWidget(grid_box)

    def set_colors(self, bg, line):
        self.bg, self.line = bg, line
        self.update()

    def set_entries(self, entries):
        """view.menu.menu_entries 가 만든 항목으로 칸을 맞춥니다 (같으면 그대로)."""
        if entries == self.entries:
            return
        hide_if_within(self)
        self.entries = list(entries)
        for b in self.buttons.values():
            self.grid.removeWidget(b)
            b.deleteLater()
        self.buttons = {}
        for r, row in enumerate(menu_rows(self.entries, MENU_COLS)):
            for c, item in enumerate(row):
                cmd = (lambda i=item["id"]: self.pick(i)) if item["enabled"] else None
                b = make_pixel_button(item["icon"], MENU_BTN, item["name"], cmd, item["tip"])
                b.setProperty("menu_id", item["id"])
                if hasattr(b, "set_dimmed"):
                    b.set_dimmed(not item["enabled"])          # 준비 중·온라인 꺼짐은 흐리게 (ready 를 켜면 저절로 보통 모양)
                self.grid.addWidget(b, r, c)
                self.buttons[item["id"]] = b
        self._apply_badges()
        self.adjustSize()

    def set_badges(self, badges):
        """항목 오른쪽 위 빨간 점: {id: 색} (없는 id 는 점을 뗌). 예: 받을 도전과제가 있으면 'achievements'"""
        badges = dict(badges)
        if badges == self.badges:
            return
        self.badges = badges
        self._apply_badges()

    def _apply_badges(self):
        for item_id, b in self.buttons.items():
            if hasattr(b, "set_badge"):
                b.set_badge(self.badges.get(item_id))

    def pick(self, item_id):
        self.close()
        self.on_pick(item_id)

    # ----- 열기 / 닫기 -----
    def open_under(self, anchor):
        """anchor(대메뉴 버튼) 바로 아래, 오른쪽 끝을 버튼 오른쪽 끝에 맞춰 엽니다 (화면 작업 영역 안으로 밀어 넣음)."""
        self.anchor = anchor
        self.ensurePolished()
        self.adjustSize()
        g = anchor.mapToGlobal(QPoint(anchor.width(), anchor.height()))
        x, y = g.x() - self.width(), g.y() + 4
        area = screen_area(anchor.window())
        if area is not None:
            x, y = clamp_pos(x, y, self.width(), self.height(), area)
        self.move(x, y)
        if hasattr(anchor, "set_held"):
            anchor.set_held(True)
        self.show()

    def mousePressEvent(self, e):
        # 판 밖을 누르면 Qt 가 판을 닫고 그 누름을 아래 위젯에 다시 보냄. 대메뉴 버튼 위였다면 다시 보내지 않음 (닫기만)
        if not self.rect().contains(e.position().toPoint()) and self.anchor is not None:
            a = self.anchor
            if a.rect().contains(a.mapFromGlobal(e.globalPosition().toPoint())):
                self.setAttribute(Qt.WA_NoMouseReplay, True)
        super().mousePressEvent(e)

    def hideEvent(self, e):
        hide_if_within(self)
        if self.anchor is not None and hasattr(self.anchor, "set_held"):
            self.anchor.set_held(False)
        super().hideEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        try:
            p.fillRect(0, 0, self.width(), self.height(), QColor(self.line))
            p.fillRect(1, 1, self.width() - 2, self.height() - 2, QColor(self.bg))
        finally:
            p.end()
