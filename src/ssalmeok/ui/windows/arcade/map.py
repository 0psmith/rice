"""쌀먹 Qt - 오락실 맵 (게임 탭, 이슈 #195, 설계 docs/plans/2026-12-08-오락실-맵.md).
도트 오락실 방(resources/arcade/room.png) 위 5칸에 게임기를 세우고(빈 칸은 '준비 중'), 게임기 아래에 이름표를 늘 보입니다.
게임기를 누르면 말풍선(Bubble: 이름·조작·설명·이번 주 최고·[이번 주 순위 ›]·[시작]), 순위 ›를 누르면 맵을 어둡게 덮은 순위 판(BoardPanel),
새 우편은 맵 맨 위 띠(MailStrip). 배치·판정·말풍선 위치 규칙은 view/arcade_map.py (Qt 없음).
맵·말풍선·순위 판은 스킨과 상관없이 우편 말풍선(ui/main/mail_fx.py)과 같은 크림색·짙은 갈색 도트 모양이고, 글꼴만 설정을 따릅니다.
이 파일은 그리기와 누름만 맡고, 말풍선·순위 판에 넣을 글과 판 시작은 오락실 창(window.py)이 정합니다."""
from PySide6.QtCore import QElapsedTimer, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetrics, QImage, QPainter, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from ssalmeok.core.balance.cosmetics import DEFAULT_FONT
from ssalmeok.paths import resource_path
from ssalmeok.ui.main.mail_fx import EDGE, PAPER, SUB
from ssalmeok.ui.theme.consts import PIXEL_SRC
from ssalmeok.ui.theme.images import get_pixmap
from ssalmeok.ui.theme.style import font_css, font_spec, qfont
from ssalmeok.ui.widgets.common import button, set_tip
from ssalmeok.ui.widgets.pixel_button import PixelButton
from ssalmeok.view import sound as sound_text
from ssalmeok.view.arcade_map import (INPUT_TEXT, LIFT, MAP_H, MAP_W, SOON, SOON_TEXT, bubble_place, hit, layout,
                                      lift_step, outline, plaque_rect, step_slot)

UNIT = 2                        # 도트 한 칸 (화면 px, 그림과 같은 2배)
TAIL = 4                        # 말풍선 꼬리 높이 (칸)
TAIL_H = TAIL * UNIT
GOLD = "#b5651d"                # 최고 점수·1~3등
GREEN, GREEN_DARK = "#7cc242", "#4e8a24"    # [시작]
GHOST = "#e8dcc0"               # [뒤로]·[닫기]
MINE = "#ffe9a8"                # 순위 판의 내 줄
PICK = QColor("#ffe066")        # 고른 게임기 테두리
PLAQUE_ON = QColor("#ffd966")   # 고른 게임기 이름표
PLAQUE_HOVER = QColor("#fff4cf")
SHADE = QColor(0, 0, 0, 120)    # 순위 판 뒤로 맵을 덮는 색
HOVER_EDGE = QColor(255, 255, 255, 230)     # 마우스를 올린 게임기의 실루엣 테두리
HOVER_SHADOW = QColor(0, 0, 0, 110)         # 떠오른 게임기 아래 바닥 그림자
BUBBLE_W = 250
BOARD_W, BOARD_H, BOARD_TOP = 400, 408, 20
NICK_W = 220                    # 순위 판 닉네임 칸 (넘으면 … 으로 줄임)
PRIVACY_HINT = "친 단어와 누른 자리는 그 판 안에서만 쓰고, 어디에도 남기지 않아요."
BOARD_LINK = "이번 주 순위 ›"
SOUND_BTN = 32                  # 맵 오른쪽 위 소리 버튼 (16px 그림의 2배)
START = "시작"


def _image(rel):
    img = QImage(resource_path(rel))
    return img if not img.isNull() else QImage()


def _opaque(img):
    """그림의 불투명 픽셀 (원본 좌표) 집합: 누른 곳 판정용 (투명 부분은 뒤의 게임기나 빈 바닥)"""
    return frozenset((x, y) for y in range(img.height()) for x in range(img.width()) if img.pixelColor(x, y).alpha() > 0)


def _play_icon():
    """[시작] 왼쪽의 흰 도트 삼각형"""
    pm = QPixmap(8, 10)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    for i in range(4):
        p.fillRect(i * 2, i, 2, 10 - 2 * i, QColor("#ffffff"))
    p.end()
    return pm


class PixelBox(QWidget):
    """모서리 한 칸을 깎은 도트 상자 + 선택 꼬리(아래 또는 위). 안의 글자·버튼 모양은 이 상자의 스타일시트가 정함 (스킨을 덮음)."""

    def __init__(self, parent=None, margins=(12, 10, 12, 10)):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, False)
        self.setAttribute(Qt.WA_NoMousePropagation)     # 상자 안(글자·여백)을 누른 것이 뒤의 맵으로 새지 않게
        self.tail = None               # (꼬리 x, up) 또는 None
        self.base = margins
        self.lay = QVBoxLayout(self)
        self.lay.setSpacing(6)
        self.set_tail(None)
        self.set_font_id(DEFAULT_FONT)
        self.hide()

    def set_tail(self, x, up=False):
        self.tail = None if x is None else (int(x), bool(up))
        l, t, r, b = self.base
        if self.tail is not None:
            t, b = (t + TAIL_H, b) if up else (t, b + TAIL_H)
        self.lay.setContentsMargins(l, t, r, b)
        self.update()

    def set_font_id(self, font_id):
        self.font_id = font_id

        def f(size, weight=None):
            return font_css(font_spec(font_id, size, weight))
        self.setStyleSheet(f"""
            QLabel {{ background: transparent; color: {EDGE}; {f(9)} }}
            QLabel#arcmap_title {{ {f(12)} }}
            QLabel#arcmap_sub {{ color: {SUB}; }}
            QLabel#arcmap_gold {{ color: {GOLD}; {f(9, 'bold')} }}
            QLabel#arcmap_mine {{ background: {MINE}; {f(9, 'bold')} }}
            QPushButton {{ border: 2px solid {EDGE}; border-radius: 0px; padding: 3px 12px; color: {EDGE}; {f(9, 'bold')} }}
            QPushButton#arcmap_start {{ background: {GREEN}; color: #ffffff; border-bottom: 4px solid {GREEN_DARK}; {f(12)} }}
            QPushButton#arcmap_start:pressed {{ background: {GREEN_DARK}; }}
            QPushButton#arcmap_ghost {{ background: {GHOST}; }}
            QPushButton#arcmap_ghost:pressed {{ background: {PAPER}; }}
            QPushButton#arcmap_link {{ background: transparent; border: none; padding: 3px 0px; color: {SUB}; {f(9)} }}
            QPushButton#arcmap_link:hover {{ color: {EDGE}; }}
        """)

    def body(self):
        """상자 몸통 (꼬리 자리를 뺀 사각형)"""
        r = self.rect()
        if self.tail is None:
            return r
        return r.adjusted(0, TAIL_H, 0, 0) if self.tail[1] else r.adjusted(0, 0, 0, -TAIL_H)

    def paintEvent(self, e):
        r = self.body()
        u = UNIT
        edge, paper = QColor(EDGE), QColor(PAPER)
        p = QPainter(self)
        try:
            p.fillRect(r.adjusted(u, 0, -u, 0), edge)                 # 테두리 (모서리 한 칸 깎음)
            p.fillRect(r.adjusted(0, u, 0, -u), edge)
            p.fillRect(r.adjusted(u, u, -u, -u), paper)
            if self.tail is not None:
                x, up = self.tail
                for j in range(TAIL):                                 # 계단 꼬리: 상자에서 멀어질수록 좁게
                    half = (TAIL - j) * u
                    y = r.top() - (j + 1) * u if up else r.bottom() + 1 + j * u
                    p.fillRect(x - half, y, 2 * half, u, edge)
                    if half > u:
                        p.fillRect(x - half + u, y, 2 * half - 2 * u, u, paper)
                    if j == 0:                                        # 상자 테두리를 꼬리 자리만큼 터서 이어 보이게
                        p.fillRect(x - half + u, r.top() if up else r.bottom() - u + 1, 2 * half - 2 * u, u, paper)
        finally:
            p.end()


def _label(text, obj, wrap=False):
    lb = QLabel(text)
    lb.setObjectName(obj)
    lb.setWordWrap(wrap)
    return lb


def _row(*widgets, stretch_at=None):
    w = QWidget()
    w.setObjectName("clear")
    hl = QHBoxLayout(w)
    hl.setContentsMargins(0, 0, 0, 0)
    hl.setSpacing(8)
    for i, x in enumerate(widgets):
        if i == stretch_at:
            hl.addStretch(1)
        hl.addWidget(x)
    if stretch_at == len(widgets):
        hl.addStretch(1)
    return w


class Bubble(PixelBox):
    """게임기 말풍선: 게임이면 이름·조작·설명·이번 주 최고·[이번 주 순위 ›]·[시작]·개인정보 안내, '준비 중'이면 한 줄만."""
    start = Signal()
    board = Signal()

    def __init__(self, parent=None):
        self.title = _label("", "arcmap_title")
        self.input = _label("", "arcmap_sub")
        self.desc = _label("", "arcmap_text", wrap=True)
        self.best = _label("", "arcmap_gold")
        self.soon = _label(SOON_TEXT, "arcmap_text", wrap=True)
        self.link = button(BOARD_LINK, "arcmap_link", lambda _=False: self.board.emit())
        self.go = button(START, "arcmap_start", lambda _=False: self.start.emit())
        self.go.setIcon(_play_icon())
        self.privacy = _label(PRIVACY_HINT, "arcmap_sub", wrap=True)
        super().__init__(parent)
        self.setFixedWidth(BUBBLE_W)
        self.lay.addWidget(_row(self.title, self.input, stretch_at=1))
        for w in (self.desc, self.best, self.soon):
            self.lay.addWidget(w)
        self.buttons = _row(self.link, self.go, stretch_at=1)
        self.lay.addWidget(self.buttons)
        self.lay.addWidget(self.privacy)
        self.has_game = False

    def show_game(self, game, best_text):
        self.has_game = True
        self.title.setText(game["name"])
        self.input.setText(INPUT_TEXT.get(game.get("input"), ""))
        self.desc.setText(game["desc"])
        self.best.setText(best_text)
        self.best.setVisible(bool(best_text))
        for w in (self.title, self.input, self.desc, self.buttons, self.privacy):
            w.show()
        self.soon.hide()
        self.fit()

    def show_soon(self):
        self.has_game = False
        for w in (self.title, self.input, self.desc, self.best, self.buttons, self.privacy):
            w.hide()
        self.soon.show()
        self.fit()

    def set_best(self, best_text):
        if self.has_game and self.best.text() != best_text:
            self.best.setText(best_text)
            self.best.setVisible(bool(best_text))
            self.fit()

    def fit(self):
        """너비는 그대로, 높이를 내용에 맞춤"""
        self.lay.activate()
        h = self.lay.totalHeightForWidth(BUBBLE_W) if self.lay.hasHeightForWidth() else self.lay.totalSizeHint().height()
        self.setFixedHeight(max(h, self.lay.totalMinimumSize().height()))


class BoardPanel(PixelBox):
    """맵 위에 겹친 이번 주 순위 판: 머리(아이콘·제목·안내 줄), 줄들, 아래 안내·버튼, 늘 [‹ 뒤로]·[시작]."""
    back = Signal()
    start = Signal()

    def __init__(self, parent=None):
        self.icon = QLabel()
        self.icon.setObjectName("clear")
        self.title = _label("", "arcmap_title")
        self.head = QVBoxLayout()
        self.rows = QVBoxLayout()
        self.foot = QVBoxLayout()
        super().__init__(parent, margins=(16, 12, 16, 12))
        self.setFixedSize(BOARD_W, BOARD_H)
        self.lay.addWidget(_row(self.icon, self.title, stretch_at=2))
        for box in (self.head, self.rows, self.foot):
            box.setSpacing(2)
            self.lay.addLayout(box)
        self.lay.addStretch(1)
        self.go = button(START, "arcmap_start", lambda _=False: self.start.emit())
        self.go.setIcon(_play_icon())
        self.lay.addWidget(_row(button("‹ 뒤로", "arcmap_ghost", lambda _=False: self.back.emit()), self.go, stretch_at=1))

    @staticmethod
    def _clear(box):
        while box.count():
            w = box.takeAt(0).widget()
            if w is not None:
                w.hide()
                w.deleteLater()

    def set_content(self, title, icon_path, head_lines, rows, footer, buttons):
        """rows: (등수, 닉네임, 점수 글자, 나인지). footer: 글자 또는 (글자, "gold"). buttons: (글자, 콜백, 위젯 이름)"""
        pm = QPixmap(resource_path(icon_path)) if icon_path else QPixmap()
        self.icon.setPixmap(pm.scaled(24, 24, Qt.KeepAspectRatio, Qt.FastTransformation) if not pm.isNull() else QPixmap())
        self.icon.setVisible(not pm.isNull())
        self.title.setText(title)
        for box in (self.head, self.rows, self.foot):
            self._clear(box)
        for text in head_lines:
            self.head.addWidget(_label(text, "arcmap_sub", wrap=True))
        fm = QFontMetrics(qfont(font_spec(self.font_id, 9, "bold")))
        for rank, nick, score, mine in rows:
            obj = "arcmap_mine" if mine else "arcmap_text"
            shown = fm.elidedText(nick, Qt.ElideRight, NICK_W)
            r = _label(str(rank), "arcmap_gold" if rank <= 3 and not mine else obj)
            r.setFixedWidth(28)
            r.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            n = _label(shown, obj)
            n.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            if shown != nick:
                set_tip(n, nick)
            s = _label(score, obj)
            s.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            line = _row(r, n, s)
            line.layout().setStretch(1, 1)
            if mine:
                line.setObjectName("arcmap_mine_row")
                line.setStyleSheet(f"QWidget#arcmap_mine_row {{ background: {MINE}; }}")
                line.setAttribute(Qt.WA_StyledBackground, True)
            self.rows.addWidget(line)
        for item in footer:
            text, kind = item if isinstance(item, tuple) else (item, None)
            self.foot.addWidget(_label(text, "arcmap_gold" if kind == "gold" else "arcmap_text", wrap=True))
        for text, cb, obj in buttons:
            self.foot.addWidget(_row(button(text, obj, lambda _=False, cb=cb: cb()), stretch_at=1))


class MailStrip(PixelBox):
    """맵 맨 위의 새 우편 띠: 글 + [우편함 열기] + [닫기]"""
    open_mail = Signal()
    dismiss = Signal()

    def __init__(self, parent=None):
        self.text = _label("", "arcmap_text", wrap=True)
        super().__init__(parent, margins=(12, 8, 12, 8))
        self.setFixedWidth(MAP_W - 12 - SOUND_BTN - 4)     # 오른쪽 위 소리 버튼 자리는 비움
        self.lay.addWidget(self.text)
        self.lay.addWidget(_row(button("우편함 열기", "arcmap_start", lambda _=False: self.open_mail.emit()),
                                button("닫기", "arcmap_ghost", lambda _=False: self.dismiss.emit()), stretch_at=0))

    def set_text(self, text):
        self.text.setText(text)
        self.lay.activate()
        self.setFixedHeight(self.lay.totalHeightForWidth(self.width()) if self.lay.hasHeightForWidth()
                            else self.lay.totalSizeHint().height())
        self.move(6, 6)


class ArcadeMap(QWidget):
    """오락실 방 맵. picked(slot 또는 None): 고른 칸이 바뀜. 말풍선은 창이 내용을 넣은 뒤 place_bubble() 로 띄웁니다.
    sound_clicked: 오른쪽 위 소리 버튼을 누름 (창이 설정 arcade_sound 를 바꾸고 set_sound 로 모양을 맞춤)"""
    picked = Signal(object)
    sound_clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("clear")
        self.setFixedSize(MAP_W, MAP_H)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.ClickFocus)
        self.font_id = DEFAULT_FONT
        self.room = _image("arcade/room.png")
        self.images = {}                # gid -> QImage (원본)
        self.opaque = {}                # gid -> 불투명 픽셀 집합
        self.names = {}                 # gid -> 이름표 글자
        self.spots = []
        self.plaques = {}               # slot -> (x, y, w, h)
        self.picked_slot = None
        self.hover = None
        self.pressed = None             # 누른 칸 (빈 곳이면 -1, 누르지 않았으면 None)
        self.outlines = {}              # gid -> 실루엣 바깥 한 도트 (호버 테두리)
        self.bases = {}                 # gid -> 그림 맨 아래 줄의 (왼쪽 x, 오른쪽 x): 떠오를 때 바닥 그림자
        self.lifts = {}                 # slot -> 떠오른 높이 (원본 도트, 실수)
        self.anim = QTimer(self)        # 떠오름 애니메이션 (움직이는 동안만 돎)
        self.anim.setInterval(16)
        self.anim.timeout.connect(self._tick)
        self.clock = QElapsedTimer()
        self.bubble = Bubble(self)
        self.board = BoardPanel(self)
        self.board.move((MAP_W - BOARD_W) // 2, BOARD_TOP)
        self.strip = MailStrip(self)
        self.sound_btn = PixelButton(get_pixmap("btn_sound_off", PIXEL_SRC), get_pixmap("btn_sound_off_pressed", PIXEL_SRC),
                                     SOUND_BTN, self)
        self.sound_btn.move(MAP_W - SOUND_BTN - 6, 6)
        self.sound_btn.clicked.connect(self.sound_clicked.emit)
        self.sound_on = False
        self.set_sound(False, False)

    def set_sound(self, on, ok):
        """소리 버튼 모양: 켜짐(초록 물결) / 꺼짐(빨간 X). 소리를 낼 수 없는 컴퓨터면 흐리게 막음"""
        on = bool(on and ok)
        name = "on" if on else "off"
        btn = self.sound_btn
        btn.normal = get_pixmap(f"btn_sound_{name}", PIXEL_SRC)
        btn.pressed = get_pixmap(f"btn_sound_{name}_pressed", PIXEL_SRC)
        btn.set_dimmed(not ok)
        set_tip(btn, sound_text.TIP_ON if on else sound_text.TIP_OFF if ok else sound_text.SWITCH_NO)
        self.sound_on = on
        btn.update()

    # ----- 게임과 글꼴 -----
    def set_games(self, games):
        """게임 목록(GAMES 모양)으로 칸을 다시 세움 (그림은 처음 한 번만 읽음)"""
        want = {SOON: ("arcade/soon.png", "준비 중")}
        for g in games:
            want[g["id"]] = (f"arcade/{g['id']}/cabinet.png", g["name"])
        for gid, (rel, name) in want.items():
            if gid not in self.images:
                img = _image(rel)
                self.images[gid] = img
                self.opaque[gid] = _opaque(img)
                self.outlines[gid] = outline(self.opaque[gid])
                bottom = max((y for _, y in self.opaque[gid]), default=0)
                xs = [x for x, y in self.opaque[gid] if y == bottom] or [0]
                self.bases[gid] = (min(xs), max(xs))
            self.names[gid] = name
        sizes = {gid: (self.images[gid].width(), self.images[gid].height()) for gid in want}
        self.spots = layout(games, sizes)
        self._measure()
        self.update()

    def set_font_id(self, font_id):
        if font_id == self.font_id:
            return
        self.font_id = font_id
        for box in (self.bubble, self.board, self.strip):
            box.set_font_id(font_id)
        self._measure()
        self.update()

    def plaque_font(self):
        return qfont(font_spec(self.font_id, 9, "bold"))

    def _measure(self):
        fm = QFontMetrics(self.plaque_font())
        self.plaques = {s.slot: plaque_rect(s, fm.horizontalAdvance(self.names[s.gid]), fm.height()) for s in self.spots}

    def spot(self, slot):
        return next(s for s in self.spots if s.slot == slot)

    # ----- 고르기 -----
    def pick(self, slot):
        """칸을 고름 (None 이면 풀기: 말풍선·순위 판도 닫음)"""
        if slot is None:
            self.bubble.hide()
            self.board.hide()
        if slot == self.picked_slot:
            return
        self.picked_slot = slot
        self.update()
        self.picked.emit(slot)

    def place_bubble(self):
        """고른 칸 위(안 되면 아래)에 말풍선을 띄움. 순위 판이 열려 있으면 말풍선은 숨긴 채 자리만 맞춤"""
        if self.picked_slot is None:
            return
        self.bubble.fit()
        x, y, tail_x, up = bubble_place(self.spot(self.picked_slot), BUBBLE_W, self.bubble.height() + TAIL_H,
                                        top=self.free_top(6))
        self.bubble.set_tail(tail_x - x, up)
        self.bubble.fit()
        self.bubble.move(x, y)
        if not self.board.isVisible():
            self.bubble.show()
            self.bubble.raise_()
            self.strip.raise_()

    def free_top(self, gap):
        """말풍선·순위 판이 올라갈 수 있는 맨 위: 우편 띠가 보이면 그 아래 (gap 만큼 띄움), 아니면 gap"""
        s = self.strip
        return s.y() + s.height() + gap if s.isVisibleTo(self) else gap

    def set_notice(self, text):
        """맵 맨 위 우편 띠 글 (빈 글이면 숨김). 띠가 순위 판·말풍선을 덮지 않게 둘을 띠 아래로 옮김"""
        if text:
            self.strip.set_text(text)
            self.strip.show()
            self.strip.raise_()
        else:
            self.strip.hide()
        self._fit_board()
        if self.bubble.isVisible():
            self.place_bubble()

    def _fit_board(self):
        top = max(BOARD_TOP, self.free_top(6))
        self.board.setFixedHeight(BOARD_TOP + BOARD_H - top)
        self.board.move((MAP_W - BOARD_W) // 2, top)

    def show_board(self, on):
        """순위 판을 열거나 닫음 (열면 말풍선을 숨기고 맵을 어둡게, 닫으면 말풍선으로 돌아감)"""
        self._fit_board()
        self.board.setVisible(on)
        if on:
            self.bubble.hide()
            self.board.raise_()
        elif self.picked_slot is not None:
            self.place_bubble()
        self.strip.raise_()
        self.set_hover(None if on else self.hover)
        self.update()

    def slot_at(self, pos):
        return hit(self.spots, self.plaques, self.opaque, pos.x(), pos.y())

    # ----- 호버: 떠오름 -----
    def set_hover(self, slot):
        """마우스가 올라간 칸 (None 이면 없음). 바뀌면 그 칸은 떠오르고 나머지는 내려앉기 시작"""
        if slot != self.hover:
            self.hover = slot
            self.setCursor(Qt.PointingHandCursor if slot is not None else Qt.ArrowCursor)
            self.update()
        if any(self.lifts.get(s.slot, 0) != self._lift_target(s.slot) for s in self.spots) and not self.anim.isActive():
            self.clock.start()
            self.anim.start()

    def _lift_target(self, slot):
        return LIFT if slot == self.hover and not self.board.isVisible() else 0

    def _tick(self):
        self.advance(self.clock.restart())

    def advance(self, ms):
        """떠오름을 ms 만큼 진행 (타이머가 부름, 테스트는 직접). 모두 제자리면 타이머를 멈춤"""
        done = True
        for s in self.spots:
            target = self._lift_target(s.slot)
            cur = lift_step(self.lifts.get(s.slot, 0), target, ms)
            self.lifts[s.slot] = cur
            done = done and cur == target
        if done:
            self.anim.stop()
        self.update()

    def lift_of(self, slot):
        """지금 그릴 떠오름 높이 (원본 도트, 정수: 도트 단위로만 움직여 흐려지지 않게)"""
        return int(round(self.lifts.get(slot, 0)))

    # ----- 마우스·키 -----
    def mouseMoveEvent(self, e):
        self.set_hover(None if self.board.isVisible() else self.slot_at(e.position().toPoint()))

    def leaveEvent(self, e):
        self.set_hover(None)
        super().leaveEvent(e)

    def hideEvent(self, e):
        """숨으면 호버·떠오름을 처음으로 (다시 열면 모두 바닥에)"""
        self.hover = None
        self.lifts.clear()
        self.anim.stop()
        super().hideEvent(e)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and not self.board.isVisible():
            slot = self.slot_at(e.position().toPoint())
            self.pressed = -1 if slot is None else slot
        e.accept()

    def mouseReleaseEvent(self, e):
        pressed, self.pressed = self.pressed, None
        if e.button() != Qt.LeftButton or pressed is None:
            return
        slot = self.slot_at(e.position().toPoint())
        if (-1 if slot is None else slot) != pressed:          # 누른 곳과 뗀 곳이 다르면 아무것도 안 함
            return
        self.pick(None if slot is None or slot == self.picked_slot else slot)

    def mouseDoubleClickEvent(self, e):
        """두 번째 누름은 새 클릭으로 치지 않음 (더블클릭이 열자마자 다시 닫지 않게)"""
        self.pressed = None
        e.accept()

    def keyPressEvent(self, e):
        key = e.key()
        if self.board.isVisible():
            if key == Qt.Key_Escape:
                self.board.back.emit()
                return
            if key in (Qt.Key_Return, Qt.Key_Enter):
                self.board.start.emit()
                return
        elif key in (Qt.Key_Left, Qt.Key_Right):
            self.pick(step_slot(self.picked_slot, 1 if key == Qt.Key_Right else -1))
            return
        elif key == Qt.Key_Escape and self.picked_slot is not None:
            self.pick(None)
            return
        elif key in (Qt.Key_Return, Qt.Key_Enter) and self.bubble.isVisible() and self.bubble.has_game:
            self.bubble.start.emit()
            return
        super().keyPressEvent(e)

    # ----- 그리기 -----
    def _paint_hover(self, p, s, dy):
        """떠오른 게임기: 드러난 바닥에 그림자, 실루엣 바깥 한 도트 흰 테두리 (게임기 그림보다 먼저 그림)"""
        left, right = self.bases.get(s.gid, (0, 0))
        if dy:
            p.fillRect(QRect(s.x + (left + 1) * UNIT, s.y + s.h - dy, max(right - left - 1, 1) * UNIT, dy), HOVER_SHADOW)
        for ox, oy in self.outlines.get(s.gid, ()):
            p.fillRect(QRect(s.x + ox * UNIT, s.y + oy * UNIT - dy, UNIT, UNIT), HOVER_EDGE)

    def paintEvent(self, e):
        p = QPainter(self)
        try:
            p.setRenderHint(QPainter.SmoothPixmapTransform, False)
            if not self.room.isNull():
                p.drawImage(QRect(0, 0, MAP_W, MAP_H), self.room)
            for s in self.spots:
                img = self.images.get(s.gid)
                dy = self.lift_of(s.slot) * UNIT
                if self.lifts.get(s.slot, 0) > 0:
                    self._paint_hover(p, s, dy)
                if s.slot == self.picked_slot:
                    p.setPen(Qt.NoPen)
                    r = QRect(s.x - 4, s.y - 4 - dy, s.w + 8, s.h + 8)
                    for edge in (QRect(r.left(), r.top(), r.width(), UNIT), QRect(r.left(), r.bottom() - UNIT + 1, r.width(), UNIT),
                                 QRect(r.left(), r.top(), UNIT, r.height()), QRect(r.right() - UNIT + 1, r.top(), UNIT, r.height())):
                        p.fillRect(edge, PICK)
                if img is not None and not img.isNull():
                    p.drawImage(QRect(s.x, s.y - dy, s.w, s.h), img)
            p.setFont(self.plaque_font())
            for s in self.spots:
                x, y, w, h = self.plaques[s.slot]
                fill = PLAQUE_ON if s.slot == self.picked_slot else PLAQUE_HOVER if s.slot == self.hover else QColor(PAPER)
                p.fillRect(QRect(x + UNIT, y, w - 2 * UNIT, h), QColor(EDGE))
                p.fillRect(QRect(x, y + UNIT, w, h - 2 * UNIT), QColor(EDGE))
                p.fillRect(QRect(x + UNIT, y + UNIT, w - 2 * UNIT, h - 2 * UNIT), fill)
                p.setPen(QColor(EDGE))
                p.drawText(QRect(x, y, w, h), Qt.AlignCenter, self.names[s.gid])
            if self.board.isVisible():
                p.fillRect(self.rect(), SHADE)
        finally:
            p.end()

