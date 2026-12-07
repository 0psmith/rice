"""쌀먹 Qt - 별도 창의 공통 틀 (상점 / 뽑기 / 설정 / 공지 / 레벨 표 / 작물 정보 / 업데이트).
테두리 없는 창이고, 제목줄을 끌어 옮기고 ✕ 또는 Esc로 닫습니다. 부모를 MainWindow로 두어 같은 스타일시트(스킨·글꼴)를 그대로
물려받습니다. 안쪽은 self.outer(세로 배치)에 위젯을 더해 만듭니다.

다시 그리기: 창마다 KINDS(다시 그려야 하는 바뀜 종류)를 정하면 controller.changed 를 받아 on_changed(kinds)를 부릅니다.
- 창이 숨겨져 있으면 바뀐 종류만 적어 두었다가 다시 보일 때 그립니다.
- 확인 상자나 파일 고르기 창이 떠 있는 동안(modal)에는 미뤘다가 닫힌 뒤에 그립니다. 그동안 그리면 상자를 띄운 버튼이
  지워질 수 있기 때문입니다."""
from contextlib import contextmanager

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QColor, QGuiApplication, QPainter
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QLayout, QScrollArea, QVBoxLayout, QWidget

from ssalmeok.ui.theme.consts import MODAL_RETRY_MS, NORMAL_RADIUS, POPUP_W
from ssalmeok.ui.theme.shape import corner_masks, paint_frame
from ssalmeok.ui.widgets.common import WindowDrag, button, clear, label, set_tip
from ssalmeok.ui.widgets.tips import hide_if_within

_modal_depth = 0            # 지금 떠 있는 확인 상자 수 (modal() 로 감싼 것)
_waiting = []               # 확인 상자 때문에 다시 그리기를 미룬 창들


@contextmanager
def modal():
    """확인 상자(widgets/dialog.py)나 파일 고르기 창을 띄우는 동안 감쌉니다. 그동안 별도 창 다시 그리기를 미루고,
    끝나면 미룬 창을 (이벤트 루프로 돌아간 뒤) 그립니다."""
    global _modal_depth
    _modal_depth += 1
    try:
        yield
    finally:
        _modal_depth -= 1
        if _modal_depth == 0:
            waiting, _waiting[:] = list(_waiting), []
            for w in waiting:
                QTimer.singleShot(0, w.flush_pending)


def clamp_pos(x, y, w, h, area):
    """창(w x h)을 (x, y)에 두되 area(왼쪽, 위, 너비, 높이) 밖으로 나가지 않게 밉니다.
    창이 area보다 크면 왼쪽 위(제목줄)가 보이게 맞춥니다."""
    left, top, aw, ah = area
    return max(left, min(x, left + aw - w)), max(top, min(y, top + ah - h))


POPUP_GAP = 8               # 별도 창과 기본 창 사이 틈
CASCADE = 28                # 다른 별도 창과 같은 자리면 이만큼 비켜 놓음


def _overlap(a, b):
    """두 사각형(왼쪽, 위, 너비, 높이)이 겹치는 넓이"""
    w = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    h = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    return max(0, w) * max(0, h)


def beside_pos(anchor, w, h, area, gap=POPUP_GAP):
    """별도 창(w x h)을 기본 창(anchor: 왼쪽, 위, 너비, 높이) 옆에 가리지 않게 둘 자리.
    오른쪽 → 왼쪽 → 위 → 아래 순서로 보고, 화면 작업 영역(area) 안에 밀어 넣었을 때 기본 창과 겹치지 않는 첫 자리를 씁니다.
    오른쪽·왼쪽은 기본 창 윗변에, 위·아래는 기본 창 가운데에 맞춥니다. 어디에 두어도 겹치면 가장 덜 가리는 자리."""
    ax, ay, aw, ah = anchor
    cx = ax + (aw - w) // 2
    tries = ((ax + aw + gap, ay), (ax - w - gap, ay), (cx, ay - h - gap), (cx, ay + ah + gap))
    best = None
    for x, y in tries:
        x, y = clamp_pos(x, y, w, h, area) if area else (x, y)
        cover = _overlap((x, y, w, h), anchor)
        if cover == 0:
            return x, y
        if best is None or cover < best[0]:
            best = (cover, x, y)
    return best[1], best[2]


DOCK_GAP = 0                # 독킹된 창은 기본 창에 틈 없이 붙음 (모서리가 이어지게, 이슈 #145)


def joined_radii(a, b, r):
    """붙은 두 창 a(기본 창), b(별도 창)의 모서리 반지름 (왼쪽 위, 오른쪽 위, 오른쪽 아래, 왼쪽 아래).
    a, b: (왼쪽, 위, 너비, 높이). b 가 a 의 오른쪽·왼쪽 변에 틈 없이 붙어 있으면, 맞닿은 쪽 모서리 중
    상대 창의 변에 닿는 것은 0(각지게)으로 해 바깥 모양이 이어지게 합니다. 안 붙어 있으면 None.
    -> (a 반지름, b 반지름, b 가 붙은 쪽 'right'/'left')"""
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    if by >= ay + ah or ay >= by + bh:
        return None
    if bx == ax + aw:
        side = "right"
    elif bx + bw == ax:
        side = "left"
    else:
        return None

    def covered(y, top, height):
        return top <= y <= top + height

    a_top, a_bot = covered(ay, by, bh), covered(ay + ah, by, bh)
    b_top, b_bot = covered(by, ay, ah), covered(by + bh, ay, ah)
    ra, rb = [r, r, r, r], [r, r, r, r]
    if side == "right":             # a 의 오른쪽(1, 2), b 의 왼쪽(0, 3)
        ra[1], ra[2] = (0 if a_top else r), (0 if a_bot else r)
        rb[0], rb[3] = (0 if b_top else r), (0 if b_bot else r)
    else:
        ra[0], ra[3] = (0 if a_top else r), (0 if a_bot else r)
        rb[1], rb[2] = (0 if b_top else r), (0 if b_bot else r)
    return tuple(ra), tuple(rb), side


def dock_pos(anchor, w, h, area, gap=DOCK_GAP):
    """독킹된 별도 창(w x h)의 자리 (ui/main/dock.py): 기본 창(anchor) 오른쪽, 화면 작업 영역(area)에 안 들어가면 왼쪽.
    윗변은 기본 창 윗변에 맞추되 위아래로는 화면 안으로 밉니다. 양쪽 다 안 들어가면 오른쪽을 화면 안으로 밀어 넣음."""
    ax, ay, aw, ah = anchor
    right, left = ax + aw + gap, ax - w - gap
    if area is None:
        return right, ay
    a_left, a_top, a_w, a_h = area
    if right + w <= a_left + a_w:
        x = right
    elif left >= a_left:
        x = left
    else:
        x = clamp_pos(right, ay, w, h, area)[0]
    return x, clamp_pos(x, ay, w, h, (x, a_top, w, a_h))[1]


MAGNET_SNAP = 14            # 자석 모드: 기본 창 변에서 이만큼 안이면 달라붙음


def magnet_pos(anchor, rect, snap=MAGNET_SNAP):
    """자석 모드(ui/main/magnet.py)에서 별도 창 rect(왼쪽, 위, 너비, 높이)를 놓을 자리 -> (x, y, 붙었는지).
    기본 창(anchor)의 옆변(오른쪽·왼쪽) 또는 윗변·아랫변에 snap 안으로 가까우면 그 변에 틈 없이 붙이고,
    붙은 변을 따라 가까운 끝(윗변·아랫변 또는 왼쪽·오른쪽 변)도 맞춥니다. 가깝지 않으면 그대로이고 붙지 않음."""
    ax, ay, aw, ah = anchor
    x, y, w, h = rect

    def near(a, b):
        return abs(a - b) <= snap

    if y <= ay + ah + snap and ay <= y + h + snap and (near(x, ax + aw) or near(x + w, ax)):
        nx = ax + aw if near(x, ax + aw) else ax - w
        ny = ay if near(y, ay) else (ay + ah - h if near(y + h, ay + ah) else y)
        return nx, ny, True
    if x <= ax + aw + snap and ax <= x + w + snap and (near(y, ay + ah) or near(y + h, ay)):
        ny = ay + ah if near(y, ay + ah) else ay - h
        nx = ax if near(x, ax) else (ax + aw - w if near(x + w, ax + aw) else x)
        return nx, ny, True
    return x, y, False


MAGNET_ON_TIP, MAGNET_OFF_TIP = "자석 끄기", "자석 켜기 (기본 창 가까이 놓으면 붙어서 같이 움직임, 독킹과 같이 못 씀)"
DOCK_ON_TIP, DOCK_OFF_TIP = "기본 창에서 떼기", "기본 창에 붙이기 (다른 메뉴도 이 자리에 열림)"


def screen_area(widget):
    """widget(기본 창)이 있는 모니터의 작업 영역 (작업표시줄 뺀 곳): (왼쪽, 위, 너비, 높이). 못 구하면 None."""
    scr = None
    try:
        scr = QGuiApplication.screenAt(widget.frameGeometry().center()) or widget.screen()
    except Exception:
        scr = None
    scr = scr or QGuiApplication.primaryScreen()
    if scr is None:
        return None
    a = scr.availableGeometry()
    return a.x(), a.y(), a.width(), a.height()


def modal_active():
    """확인 상자가 떠 있는지 (modal() 로 감싼 것, 또는 Qt가 아는 모달 창)"""
    return _modal_depth > 0 or QApplication.activeModalWidget() is not None


def topmost_of(win):
    """기본 창의 '항상 위에 표시' 설정(topmost). 별도 창·상자도 이것을 따릅니다 (켜 두지 않았으면 다른 프로그램 위에 뜨지 않음)."""
    ctl = getattr(win, "ctl", None)
    try:
        return bool(ctl is not None and ctl.switch("topmost"))
    except Exception:
        return False


def set_topmost(widget, on):
    """창의 '항상 위' 플래그를 on 으로. 플래그를 바꾸면 Qt 가 창을 숨기므로 보이던 창은 같은 자리에 다시 보여 줍니다."""
    on = bool(on)
    if bool(widget.windowFlags() & Qt.WindowStaysOnTopHint) == on:
        return
    shown, pos = widget.isVisible(), widget.pos()
    widget.setWindowFlag(Qt.WindowStaysOnTopHint, on)
    if shown:
        widget.move(pos)
        widget.show()


def tab_rows(widths, room, gap):
    """탭 버튼 폭 목록을 room 안에 들어가게 줄로 나눔 -> [[버튼 번호, ...], ...] (한 줄에 적어도 하나)"""
    out, line, used = [], [], 0
    for i, w in enumerate(widths):
        need = w if not line else used + gap + w
        if line and need > room:
            out.append(line)
            line, need = [], w
        line.append(i)
        used = need
    if line:
        out.append(line)
    return out


class PopupWindow(QWidget):
    KINDS = frozenset()         # 이 창이 다시 그려야 하는 바뀜 종류 (ui/controller.py 의 KINDS 중). 'all'은 늘 받음

    def __init__(self, win, title, obj):
        flags = Qt.Window | Qt.FramelessWindowHint
        if topmost_of(win):                     # '항상 위에 표시'를 켰을 때만 다른 프로그램 위에 뜸 (기본 창 위에는 늘 뜸)
            flags |= Qt.WindowStaysOnTopHint
        super().__init__(win, flags)
        self.win = win
        self.game = win.game
        self.ctl = getattr(win, "ctl", None)
        self.drag = WindowDrag(self)
        self._pending = set()           # 아직 그리지 못한 바뀜 종류 (숨겨져 있었거나 확인 상자가 떠 있었음)
        self._retry = QTimer(self)
        self._retry.setSingleShot(True)
        self._retry.setInterval(MODAL_RETRY_MS)
        self._retry.timeout.connect(self.flush_pending)
        self.setObjectName(obj)
        self.setWindowTitle(title)
        self.setAttribute(Qt.WA_TranslucentBackground, True)    # 둥근 모서리 바깥을 투명하게 (보이기 전에 정함)
        self.outer = QVBoxLayout(self)
        self.outer.setContentsMargins(1, 1, 1, 1)         # 둘레 테두리 1px (paintEvent가 칠함)
        self.outer.setSpacing(0)
        self.outer.setSizeConstraint(QLayout.SetFixedSize)
        self.tab_row = clear(QWidget())                     # 독킹 탭 줄 (탭이 둘 이상일 때만 보임, ui/main/dock.py)
        self.tab_lay = QVBoxLayout(self.tab_row)
        self.tab_lay.setContentsMargins(10, 8, 10, 0)
        self.tab_lay.setSpacing(2)
        self.tab_row.hide()
        self._tab_btns, self._tab_sig = [], ()
        self.outer.addWidget(self.tab_row)
        head = clear(QWidget())
        self.head_lay = QHBoxLayout(head)
        self.head_lay.setContentsMargins(14, 12, 10, 4)
        self.title_lbl = label(title, "stitle")
        self.head_lay.addWidget(self.title_lbl)
        self.head_lay.addStretch(1)
        self.magnet_btn = None
        if getattr(win, "magnet", None) is not None:        # 자석 토글 (독킹 토글 왼쪽, ui/main/magnet.py)
            self.magnet_btn = button("∩", "dockbtn", lambda _=False: self.win.magnet.toggle(self, self.magnet_btn.isChecked()))
            self.magnet_btn.setCheckable(True)
            self.head_lay.addWidget(self.magnet_btn)
            self.sync_magnet_button()
        self.dock_btn = None
        if getattr(win, "dock", None) is not None:          # 독킹 토글 (✕ 왼쪽, ui/main/dock.py)
            self.dock_btn = button("◨", "dockbtn", lambda _=False: self.win.dock.toggle(self, self.dock_btn.isChecked()))
            self.dock_btn.setCheckable(True)
            self.head_lay.addWidget(self.dock_btn)
            self.sync_dock_button()
        self.close_btn = button("✕", "xbtn", self.close)
        self.head_lay.addWidget(self.close_btn)
        self.outer.addWidget(head)
        self._drag_win = None           # 독킹 중 제목줄을 끌 때: (누른 곳, 기본 창 자리)
        self._drag_self = None          # 자석 모드에서 제목줄을 끌 때: (누른 곳, 이 창 자리)
        self.corners = corner_masks(self)   # 안쪽 위젯이 덮은 둥근 모서리를 다시 지움 (이슈 #145)
        self.head = head
        if self.KINDS and self.ctl is not None:
            self.ctl.changed.connect(self._on_changed)

    def docked(self):
        dock = getattr(self.win, "dock", None)
        return dock is not None and dock.is_docked(self)

    def sync_magnet_button(self):
        """자석 토글은 모드가 켜져 있으면 모든 별도 창에서 켜진 모양"""
        if self.magnet_btn is None:
            return
        on = self.win.magnet.on()
        self.magnet_btn.setChecked(on)
        set_tip(self.magnet_btn, MAGNET_ON_TIP if on else MAGNET_OFF_TIP)

    def sync_dock_button(self):
        if self.dock_btn is None:
            return
        dock = getattr(self.win, "dock", None)
        on = dock is not None and dock.marked(self)     # 미니에서는 풀려 있어도 '돌아가면 붙음'으로 켜진 모양
        self.dock_btn.setChecked(on)
        set_tip(self.dock_btn, DOCK_ON_TIP if on else DOCK_OFF_TIP)
        self.sync_dock_tabs()

    def sync_dock_tabs(self):
        """독킹 탭 줄을 탭 목록에 맞춥니다: 이 창이 붙어 보이고 탭이 둘 이상일 때만, 이 창의 탭이 고른 모양."""
        tabs = self.win.dock.shown_tabs(self)
        sig = tuple((id(t), t.windowTitle()) for t in tabs)
        if sig != self._tab_sig:
            self._tab_sig = sig
            for _, b in self._tab_btns:                 # 누른 버튼이 이 안에 있을 수 있어 나중에 지움
                b.hide()
                b.deleteLater()
            while self.tab_lay.count():
                self.tab_lay.takeAt(0).layout().deleteLater()
            self._tab_btns = []
            for t in tabs:
                b = button(t.windowTitle(), "docktab", lambda _=False, t=t: self.pick_dock_tab(t))
                b.setCheckable(True)
                b.setParent(self.tab_row)               # 스타일시트를 물려받아 크기를 재려고
                b.ensurePolished()
                self._tab_btns.append((t, b))
            m = self.tab_lay.contentsMargins()
            room = POPUP_W - m.left() - m.right()
            for line in tab_rows([b.sizeHint().width() for _, b in self._tab_btns], room, self.tab_lay.spacing()):
                tl = QHBoxLayout()
                tl.setContentsMargins(0, 0, 0, 0)
                tl.setSpacing(self.tab_lay.spacing())
                for i in line:
                    tl.addWidget(self._tab_btns[i][1])
                tl.addStretch(1)
                self.tab_lay.addLayout(tl)
        for t, b in self._tab_btns:
            b.setChecked(t is self)
        self.tab_row.setVisible(bool(tabs))
        self.place_corners()

    def pick_dock_tab(self, t):
        for w, b in self._tab_btns:                     # 누르면 버튼이 스스로 뒤집히므로 되돌림
            b.setChecked(w is self)
        if t is not self:
            self.win.dock.pick(t)

    def set_title(self, text):
        self.setWindowTitle(text)
        self.title_lbl.setText(text)
        dock = getattr(self.win, "dock", None)
        if dock is not None and dock.marked(self):
            dock.sync_buttons()                         # 탭 글자도 같이

    def add_head_widget(self, widget):
        """제목줄 오른쪽(자석·독킹 토글·✕ 앞)에 위젯을 넣습니다 (상점 코인, 뽑기 보석)."""
        i = self.head_lay.indexOf(self.magnet_btn or self.dock_btn or self.close_btn)
        self.head_lay.insertWidget(i, widget)
        self.head_lay.insertSpacing(i + 1, 10)

    def make_scroll(self, height):
        """세로 스크롤 목록 영역 (고정 크기, 휠 한 칸 = 30px)"""
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.NoFrame)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        sc.setFixedSize(POPUP_W, height)
        sc.verticalScrollBar().setSingleStep(10)
        return sc

    def make_tabs(self, names, on_select, width=POPUP_W):
        """탭 버튼 줄. 버튼 목록을 돌려줍니다 (고른 탭 표시는 style_tabs).
        버튼이 창 폭(width)을 넘으면 다음 줄로 넘겨 여러 줄로 놓습니다 (탭이 늘어 오른쪽이 잘리지 않게, 이슈 #90)."""
        margin, gap = 10, 2
        tabs = clear(QWidget())
        rows = QVBoxLayout(tabs)
        rows.setContentsMargins(margin, 0, margin, 4)
        rows.setSpacing(gap)
        btns = []
        for i, name in enumerate(names):
            b = button(name, "tab", lambda _=False, i=i: on_select(i))
            b.setCheckable(True)
            b.setParent(tabs)                       # 스타일시트를 물려받아 크기를 재려고
            b.ensurePolished()
            btns.append(b)
        for line in tab_rows([b.sizeHint().width() for b in btns], width - 2 * margin, gap):
            tl = QHBoxLayout()
            tl.setContentsMargins(0, 0, 0, 0)
            tl.setSpacing(gap)
            for i in line:
                tl.addWidget(btns[i])
            tl.addStretch(1)
            rows.addLayout(tl)
        self.outer.addWidget(tabs)
        return btns

    @staticmethod
    def swap(scroll, content, keep=None):
        """목록 내용을 새로 갈아 끼웁니다 (보던 스크롤 위치 유지). 이전 내용은 누른 버튼이 그 안에 있을 수 있어 나중에 지움."""
        bar = scroll.verticalScrollBar()
        keep = bar.value() if keep is None else keep
        old = scroll.takeWidget()
        if old is not None:
            hide_if_within(old)             # 지울 목록 안에 떠 있던 말풍선만 닫음 (머리의 코인 숫자 말풍선은 그대로)
        scroll.setWidget(content)
        if old is not None:
            old.hide()
            old.deleteLater()
        bar.setValue(keep)
        QTimer.singleShot(0, lambda: bar.setValue(keep))

    # ----- 자리 -----
    def show_near(self, anchor, dx=0):
        """기본 창(anchor) 옆에 가리지 않게 창을 보입니다 (beside_pos). anchor가 있는 모니터의 작업 영역 안으로 밀어서
        화면 밖으로 나가지 않게 합니다. 사용자가 끌어 옮긴 적이 있으면 (이번에 켠 동안) 그 자리에 다시 엽니다.
        다른 별도 창이 이미 같은 자리에 있으면 조금 비켜 놓습니다. dx는 예전 호출과 맞추려고 남겨 둔 것(쓰지 않음)."""
        self.ensurePolished()
        self.adjustSize()                       # 보이기 전에 크기를 정해 자리를 잡음
        self.move(*self.start_pos(anchor))
        self.show()
        x, y = self.fit_pos(self.x(), self.y(), anchor)     # 보인 뒤 크기가 달라졌으면 다시 맞춤
        if (x, y) != (self.x(), self.y()):
            self.move(x, y)
        self._placed = (self.x(), self.y())

    def start_pos(self, anchor):
        area = screen_area(anchor)
        moved = getattr(self, "_user_pos", None)
        if moved is not None and area is not None:
            left, top, aw, ah = area
            if left <= moved[0] < left + aw and top <= moved[1] < top + ah:     # 기본 창과 같은 모니터일 때만
                return clamp_pos(moved[0], moved[1], self.width(), self.height(), area)
        rect = (anchor.x(), anchor.y(), anchor.width(), anchor.height())
        x, y = beside_pos(rect, self.width(), self.height(), area)
        taken = {(w.x(), w.y()) for w in self.parent().findChildren(PopupWindow)
                 if w is not self and w.isVisible()} if self.parent() is not None else set()
        for _ in range(8):
            if (x, y) not in taken:
                break
            nx, ny = x + CASCADE, y + CASCADE
            x, y = clamp_pos(nx, ny, self.width(), self.height(), area) if area else (nx, ny)
        return x, y

    def remember_pos(self):
        """닫힐 때: 연 자리에서 옮겨져 있으면 사용자가 끌어 놓은 자리로 기억합니다 (앱을 켠 동안만)."""
        placed = getattr(self, "_placed", None)
        if placed is not None and (self.x(), self.y()) != placed:
            self._user_pos = (self.x(), self.y())

    def fit_pos(self, x, y, anchor):
        area = screen_area(anchor)
        if area is None:
            return x, y
        return clamp_pos(x, y, self.width(), self.height(), area)

    # ----- 다시 그리기 (controller.changed) -----
    def _on_changed(self, kinds):
        got = {"all"} if "all" in kinds else (set(kinds) & self.KINDS)
        if not got:
            return
        self._pending |= got
        self.flush_pending()

    def flush_pending(self):
        """적어 둔 바뀜을 그립니다. 숨겨져 있으면 다음에 보일 때, 확인 상자가 떠 있으면 닫힌 뒤에."""
        if not self._pending or not self.isVisible():
            return
        if modal_active():
            self.defer()
            return
        kinds = frozenset(self._pending)
        self._pending.clear()
        self.on_changed(kinds)

    def defer(self, kinds=()):
        """확인 상자가 닫힐 때까지 다시 그리기를 미룹니다."""
        self._pending |= set(kinds)
        if self not in _waiting:
            _waiting.append(self)
        self._retry.start()

    def take_pending(self):
        """창 전체를 지금 상태로 다시 그릴 때 부릅니다 (적어 둔 바뀜은 이번에 같이 그려짐)."""
        self._pending.clear()

    def on_changed(self, kinds):
        """바뀐 종류(kinds, 'all' 포함 가능)에 맞춰 다시 그립니다. 창마다 바꿔 씀."""

    def showEvent(self, e):
        super().showEvent(e)
        self.place_corners()                # 나중에 만든 위젯보다 위로
        if self._pending:
            QTimer.singleShot(0, self.flush_pending)

    # ----- 바탕 / 끌기 / 닫기 -----
    def frame_shape(self):
        """창 테두리 모양: (모서리 반지름, 지울 테두리) — 기본 창에 붙어 있으면 dock.popup_shape"""
        dock = getattr(self.win, "dock", None)
        if dock is not None and dock.is_docked(self):
            return dock.popup_shape()
        return (NORMAL_RADIUS,) * 4, None

    def corner_radii(self):
        return self.frame_shape()[0]

    def place_corners(self):
        for c in getattr(self, "corners", ()):      # 만드는 중에는 아직 없음
            c.place(NORMAL_RADIUS)
            c.update()

    def update(self, *a):
        super().update(*a)
        if not a:
            for c in getattr(self, "corners", ()):
                c.update()

    def paintEvent(self, e):
        """둥근 모서리 + 1px 테두리. 기본 창에 붙어 있으면 맞닿은 모서리는 각지게, 맞닿은 테두리는 기본 창 것 한 줄만."""
        radii, seam = self.frame_shape()
        p = QPainter(self)
        try:
            paint_frame(p, self.width(), self.height(), self.win.line, self.win.bg, radii)
            if seam is not None:
                x, y0, y1 = seam
                p.fillRect(x, y0, 1, y1 - y0, QColor(self.win.bg))
        finally:
            p.end()

    def drag_bottom(self):
        """이 높이 위쪽을 눌러 끌면 창을 옮깁니다 (기본: 제목줄)."""
        return self.head.geometry().bottom()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and e.position().y() < self.drag_bottom():
            if self.docked():               # 붙어 있으면 기본 창을 옮김 (이 창은 따라감)
                self._drag_win = (e.globalPosition().toPoint(), self.win.pos())
            elif self.magnet_active():      # 자석 모드: 직접 옮기며 기본 창 가까이면 달라붙음
                self._drag_self = (e.globalPosition().toPoint(), self.pos())
            else:
                self.magnet_detach()        # 미니 화면 등에서 끌면 붙음이 풀림
                self.drag.press(e)
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._drag_win is not None:
            if e.buttons() & Qt.LeftButton:
                start, pos = self._drag_win
                self.win.move(pos + (e.globalPosition().toPoint() - start))
        elif self._drag_self is not None:
            if e.buttons() & Qt.LeftButton:
                start, pos = self._drag_self
                to = pos + (e.globalPosition().toPoint() - start)
                self.move(*self.win.magnet.drag(self, to.x(), to.y()))
        else:
            self.drag.move(e)
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        self._drag_win = self._drag_self = None
        self.drag.release()
        super().mouseReleaseEvent(e)

    def magnet_active(self):
        magnet = getattr(self.win, "magnet", None)
        return magnet is not None and magnet.active()

    def magnet_detach(self):
        magnet = getattr(self.win, "magnet", None)
        if magnet is not None:
            magnet.detach(self)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.place_corners()
        if self.docked():
            self.win.dock.place()           # 크기가 바뀌면 (왼쪽에 붙었을 때) 자리도 바뀜

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.close()
            return
        super().keyPressEvent(e)

    def hideEvent(self, e):
        if not self.docked():
            self.remember_pos()
        super().hideEvent(e)

    def closeEvent(self, e):
        hide_if_within(self)
        self.magnet_detach()
        dock = getattr(self.win, "dock", None)
        if dock is not None:
            dock.closed(self)
        super().closeEvent(e)
