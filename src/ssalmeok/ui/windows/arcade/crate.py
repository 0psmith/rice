"""쌀먹 Qt - 오락실 '딱 열 상자' 게임 화면 (CrateView). 규칙은 core/arcade/crate/ 의 World, 움직임 계산은 view/crate.py 이고,
여기서는 시간을 보내고(QTimer), 그리고, 드래그를 네모로 바꿔 넘기기만 합니다.

- 맨 위: [‹ 나가기](quit_asked) · 이번 주 최고 · [크게](big.py). 마당(CrateField) 위쪽에 오늘의 규칙 한 줄, 거둔 수, 남은 시간 막대.
- 드래그한 네모 안의 합이 10이면 네모가 초록으로 바뀌고, 놓으면 거둡니다. 지금 합은 보이지 않습니다(계산하는 게임). 칸은 마우스가 있는 칸으로,
  판 밖이면 가장 가까운 칸으로 맞춥니다.
- 규칙이 먼저 바뀌고 그림은 뒤따라갑니다: 거둔 상자가 1초 동안 날아가는 사이에도 다음 네모를 그릴 수 있습니다.
  화면은 규칙이 알린 일(World.step)로만 움직임을 시작하고, 작물마다의 움직임은 Crop 객체에 붙입니다(anim).
- 숫자는 작물 그림과 한 장으로 구워 두고(baked) 그대로 붙입니다. 배경·칸·규칙 글자도 바뀔 때만 한 장(back)으로 그립니다.
- 배경·상자는 스킨 색을 따르지 않습니다. 그림은 resources/arcade/crate/ (만든 방법 docs/crate-art/), 작물은 농장 그림입니다.
- 멈추면 판을 가립니다(멈춰 놓고 찾지 못하게). 시간이 다 되면 10을 만들 수 있었던 곳을 잠깐 보여 주고(missed, 이슈 #323),
  거둔 상자를 쌓아 보인 뒤 ended(점수, 횟수, 게임 시간 초)를 보냅니다.
  그 사이에 나가도 점수는 보냅니다(settled). 멈춘 시간까지 합쳐 110분이면 그때 점수로 끝냅니다(limit, 서버는 2시간 넘은 판을 받지 않음)."""
import math
import random
import time

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPen, QPixmap, QRegion
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ssalmeok.core.arcade import kst_day
from ssalmeok.core.arcade.crate.today import Rule, today
from ssalmeok.core.arcade.crate.world import World, missed
from ssalmeok.core.balance import crate as B
from ssalmeok.net.policy import server_now
from ssalmeok.paths import resource_path
from ssalmeok.ui import sound
from ssalmeok.ui.theme.consts import ARCADE_W
from ssalmeok.ui.theme.style import font_spec, qfont, skin_colors
from ssalmeok.ui.widgets.common import button, clear, label
from ssalmeok.ui.windows.arcade.big import BIG_KEY, BigMixin
from ssalmeok.ui.windows.arcade.pause import PauseButtons, quit_button
from ssalmeok.view import crate as T
from ssalmeok.view import night_farm as NT

FIELD_W, FIELD_H = ARCADE_W, 400
CELL = 32
BOARD = QRect(16, 40, B.COLS * CELL, B.ROWS * CELL)
TICK_MS = 16                    # 화면을 다시 그리는 간격
MAX_FRAME = 0.1                 # 한 프레임에 보내는 가장 긴 시간
LIMIT_MS = 110 * 60 * 1000      # 판을 연 뒤 이만큼 지나면 끝냄 (멈춘 시간도 셈)
SCORE_AT = (424, 21)            # 점수판의 작은 상자 (거둔 상자가 날아가는 곳)
TICK_X = 390                    # 마지막 10초를 세는 숫자
BAR = QRect(16, 30, 448, 6)     # 남은 시간 막대
TEXT_RIGHT = 370                # 규칙 줄의 오른쪽 끝
PARTS_MAX = 140                 # 한꺼번에 떠 있는 조각 수의 상한
PILE_Y, PILE_W, PILE_H = 322, 37, 24        # 끝에 쌓는 상자: 맨 아랫줄 높이, 가로·세로 간격
CROPS = ("blueberry", "cherry", "strawberry", "tangerine", "lemon", "kiwi", "peach", "eggplant", "watermelon", "golden_apple")
INK, PAPER, PAPER_INK = "#2b1a10", "#f7e8c3", "#3f2817"
DESC = "#ecd6a4"
LEAF, DIRT, STAR = ("#5fae46", "#7cc957", "#3f8a34"), ("#a5744a", "#7d5231", "#c79a66"), ("#fff3b0", "#ffd84a", "#ffffff")
CONFETTI = STAR + LEAF + ("#ff8a73", "#7fc7ff")
_ART = {}                       # 그림 이름 -> QPixmap
_BAKED = {}                     # (칸의 값, 숫자를 넣을지, 글꼴, 배율) -> 숫자까지 그린 작물
PAD = 4                         # baked 그림이 칸보다 큰 만큼 (숫자 테두리 자리)


def art(name):
    if name not in _ART:
        path = f"images/{name}.png" if name == "sprout" or name.endswith("_harvest") else f"arcade/crate/{name}.png"
        _ART[name] = QPixmap(resource_path(path))
    return _ART[name]


def forget_art():
    """창을 닫을 때 그림을 놓아 줌"""
    _ART.clear()
    _BAKED.clear()


def draw_text(p, text, font, x, y, color, outline=INK, wide=1):
    """가운데가 (x, y)인 글자. outline 이 있으면 테두리"""
    box = QRectF(x - 200, y - 30, 400, 60)
    p.setFont(font)
    if outline:
        p.setPen(QColor(outline))
        for dx in (-wide, 0, wide):
            for dy in (-wide, 0, wide):
                if dx or dy:
                    p.drawText(box.translated(dx, dy), Qt.AlignCenter, text)
    p.setPen(QColor(color))
    p.drawText(box, Qt.AlignCenter, text)


def baked(v, digit, font_id, ratio):
    """칸의 값 v 의 그림(두 배 도트)에 숫자를 얹은 한 장. 가운데가 칸의 가운데"""
    key = (v, digit, font_id, ratio)
    if key not in _BAKED:
        n = CELL + 2 * PAD
        pix = QPixmap(round(n * ratio), round(n * ratio))
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        p.scale(ratio, ratio)
        p.drawPixmap(QRect(PAD, PAD, CELL, CELL), art("stone" if v == B.STONE else f"{CROPS[v - 1]}_4_harvest"))
        if digit and v != B.STONE:
            draw_text(p, "★" if v == B.GOLD else str(v), qfont(font_spec(font_id, 11, "bold")), n / 2 + 10, n / 2 + 8, "#ffffff")
        p.end()
        pix.setDevicePixelRatio(ratio)
        _BAKED[key] = pix
    return _BAKED[key]


def middle(i):
    """칸 번호 -> 칸 가운데의 마당 좌표"""
    return BOARD.x() + (i % B.COLS + 0.5) * CELL, BOARD.y() + (i // B.COLS + 0.5) * CELL


def cells_box(rect):
    """칸 번호 네모 -> 마당 좌표 (x, y, w, h)"""
    x0, y0, x1, y1 = rect
    return BOARD.x() + x0 * CELL, BOARD.y() + y0 * CELL, (x1 - x0 + 1) * CELL, (y1 - y0 + 1) * CELL


class CrateField(QWidget):
    """판과 위쪽 줄. 그리기와 마우스 자리 -> 칸 번호 만 합니다."""

    def __init__(self, view):
        super().__init__()
        self.view = view
        self.setObjectName("clear")
        self.setFixedSize(FIELD_W, FIELD_H)
        self.setFocusPolicy(Qt.ClickFocus)          # Esc 를 받음
        self.setCursor(Qt.CrossCursor)
        self.back = None            # 배경·칸·규칙 글자를 그려 둔 한 장
        self.back_key = None

    @property
    def k(self):
        """화면 배율 ([크게] 면 2)"""
        return 2 if self.view.big else 1

    # ----- 입력 -----
    def cell(self, pos):
        """마우스 자리 -> (칸 x, 칸 y). 판 밖이면 가장 가까운 칸"""
        x = math.floor((pos.x() / self.k - BOARD.x()) / CELL)
        y = math.floor((pos.y() / self.k - BOARD.y()) / CELL)
        return max(0, min(B.COLS - 1, x)), max(0, min(B.ROWS - 1, y))

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.view.on_press(self.cell(e.position()))
            e.accept()
            return
        super().mousePressEvent(e)

    mouseDoubleClickEvent = mousePressEvent         # 빠른 두 번째 누름도 드래그의 시작

    def mouseMoveEvent(self, e):
        self.view.on_drag(self.cell(e.position()))

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.view.on_drag(self.cell(e.position()))
            self.view.on_release()

    def keyPressEvent(self, e):
        if not self.view.on_key(e.key(), e.isAutoRepeat()):
            super().keyPressEvent(e)

    # ----- 배경 한 장 -----
    def font(self, size, weight="bold"):
        return qfont(font_spec(self.view.font_id(), size, weight))

    def rule_fonts(self):
        """규칙 줄의 (이름 글꼴, 설명 글꼴, 이름 너비, 설명 글). 넓은 글꼴이면 줄이고, 그래도 넘치면 설명 끝을 자름"""
        name, desc = T.rule_line(self.view.world.rule), self.view.world.rule.values["desc"]
        for big, small in ((12, 10), (11, 9), (10, 8), (9, 8)):
            nf, df = self.font(big), self.font(small, None)
            w = QFontMetrics(nf).horizontalAdvance(name)
            room = TEXT_RIGHT - BOARD.x() - w - 10
            if QFontMetrics(df).horizontalAdvance(desc) <= room:
                return nf, df, w, desc
        return nf, df, w, QFontMetrics(df).elidedText(desc, Qt.ElideRight, room)

    @staticmethod
    def planks(p, height):
        """나무 탁자 (위에서 height 까지)"""
        p.fillRect(0, 0, FIELD_W, height, QColor("#5b351c"))
        for y in range(0, height, 22):
            p.fillRect(0, y + 2, FIELD_W, 20, QColor("#6d4123"))
            p.fillRect(0, y + 2, FIELD_W, 16, QColor("#7d4d2b"))
            p.fillRect((y * 37) % 400 + 20, y + 2, 1, 20, QColor("#5b351c"))

    def background(self):
        ratio = self.k * self.devicePixelRatioF()
        key = (self.view.world.rule.id, self.view.font_id(), ratio)
        if self.back is None or self.back_key != key:
            self.back = QPixmap(round(FIELD_W * ratio), round(FIELD_H * ratio))
            p = QPainter(self.back)
            p.scale(ratio, ratio)
            self.planks(p, FIELD_H)
            p.fillRect(BOARD.adjusted(-4, -4, 4, 4), QColor(INK))
            for i in range(B.COLS * B.ROWS):
                x, y = i % B.COLS, i // B.COLS
                p.fillRect(BOARD.x() + x * CELL, BOARD.y() + y * CELL, CELL, CELL, QColor("#ead6a6" if (x + y) % 2 else "#e3cd98"))
            nf, df, w, desc = self.rule_fonts()
            for font, x, text, color in ((nf, BOARD.x(), T.rule_line(self.view.world.rule), PAPER), (df, BOARD.x() + w + 10, desc, DESC)):
                p.setFont(font)
                for dx, dy, c in ((1, 1, INK), (0, 0, color)):
                    p.setPen(QColor(c))
                    p.drawText(QRectF(x + dx, 1 + dy, 400, 27), Qt.AlignLeft | Qt.AlignVCenter, text)
            p.end()
            self.back_key = key
        return self.back

    # ----- 그리기 -----
    def paintEvent(self, e):
        v = self.view
        if v.world is None:
            return
        p = QPainter(self)
        try:
            p.setRenderHint(QPainter.SmoothPixmapTransform, False)
            if v.paused:
                p.scale(self.k, self.k)
                self.paint_pause(p)
                return
            p.drawPixmap(self.rect(), self.background(), self.background().rect())
            p.scale(self.k, self.k)
            self.paint_dirt(p)
            self.paint_marks(p)
            p.save()
            p.setClipRect(BOARD)
            self.paint_crops(p)
            p.restore()
            self.paint_shade(p)
            for f in v.fly:
                self.paint_fly(p, f)
            self.paint_parts(p)
            self.paint_top(p)
            self.paint_missed_sign(p)
            self.paint_mix(p)
            self.paint_last(p)
            if v.world.state == "over":
                self.paint_end(p)
                self.paint_parts(p, over=True)
            self.paint_texts(p)
        finally:
            p.end()

    def snap(self, v):
        """화면의 한 점에 맞춘 자리 (도트가 흐려지지 않게)"""
        r = self.k * self.devicePixelRatioF()
        return round(v * r) / r

    def crop(self, p, c, x, y, sx=1.0, sy=1.0, a=0.0, digit=True):
        pix = baked(c.v, digit, self.view.font_id(), self.k * self.devicePixelRatioF())
        half = CELL / 2 + PAD
        if sx == sy == 1.0 and not a:
            p.drawPixmap(QPointF(self.snap(x - half), self.snap(y - half)), pix)
        else:
            p.save()
            p.translate(self.snap(x), self.snap(y))
            p.rotate(math.degrees(a))
            p.scale(sx, sy)
            p.drawPixmap(QPointF(-half, -half), pix)
            p.restore()
        if c.v == B.GOLD:
            s = round(T.twinkle(self.view.T, id(c) % 97) * 5)
            if s:
                p.fillRect(QRectF(x - 8 - s, y - 9, 2 * s + 2, 2), QColor("#ffffff"))
                p.fillRect(QRectF(x - 8, y - 9 - s, 2, 2 * s + 2), QColor("#ffffff"))
        if c.clock and digit:
            p.drawPixmap(QRectF(self.snap(x - 18), self.snap(y - 18), 18, 18), art("clock"), QRectF(0, 0, 9, 9))

    def paint_crops(self, p):
        v, w = self.view, self.view.world
        picked = {i for i, _ in w.inside(v.rect())} if v.sel else ()
        shown = {i: v.miss_t - t for r, t in v.revealed() if v.miss_t - t < 0.6 for i, _ in w.inside(r)}
        above = []
        for i, c in enumerate(w.cells):
            if c is None:
                continue
            x, y = middle(i)
            if not c.ripe:                                              # 새싹
                t0, _, _ = v.anim.get(c, (v.T, 0, None))
                s = T.back((v.T - t0 + B.SPROUT) / T.SPROUT_POP)
                p.drawPixmap(QRectF(x - 16 * s, y + 16 - 32 * s, 32 * s, 32 * s), art("sprout"), QRectF(art("sprout").rect()))
                continue
            sx = sy = 1.0
            a = 0.0
            move = v.anim.get(c)
            if move is not None and v.T < move[1]:
                at = move[2](v.T - move[0])
                if at is None:                                          # 아직 떨어질 차례가 아님
                    continue
                x, y, sx, sy, a = x + at[0], y + at[1], *at[2:]
                if w.state == "mix":
                    above.append((c, x, y, sx, sy, a))
                    continue
            if i in shown:                                              # 놓친 곳: 나타날 때 잠깐 통통거림
                up, a = T.wiggle(shown[i], i % B.COLS + i // B.COLS)
                y -= up
            if i in picked and c.v != B.STONE:
                y -= 2
                if v.ok_at is not None:
                    up, a = T.wiggle(v.T - v.ok_at, i % B.COLS + i // B.COLS)
                    y -= up
            self.crop(p, c, x, y, sx, sy, a)
        for c, x, y, sx, sy, a in above:                                # 섞이며 나는 작물은 다른 것 위로
            shade = QColor(INK)
            shade.setAlpha(45)
            p.setPen(Qt.NoPen)
            p.setBrush(shade)
            p.drawEllipse(QPointF(x, y + 20), 9, 3)
            self.crop(p, c, x, y, sx, sy, a)

    def paint_dirt(self, p):
        """거둔 자리에 잠깐 남는 흙"""
        for i, t0 in self.view.dirt:
            x, y = middle(i)
            p.setOpacity(0.6 * (1 - (self.view.T - t0) / 1.2))
            p.fillRect(QRectF(x - 9, y + 4, 18, 6), QColor(DIRT[0]))
            p.fillRect(QRectF(x - 6, y + 2, 12, 10), QColor(DIRT[0]))
        p.setOpacity(1.0)

    def frame(self, p, box, kind, opacity=1.0, grow=0.0):
        """네모. kind: 'pick' 고르는 중 / 'ok' 합이 10 / 'no' 틀림"""
        fill, line = {"pick": ("#ffffff", "#fff6dc"), "ok": ("#58b947", "#8df06f"), "no": ("#d8412f", "#ff8a73")}[kind]
        r = QRectF(*(self.snap(q) for q in box)).adjusted(-grow, -grow, grow, grow)
        p.setOpacity(0.3 * opacity)
        p.fillRect(r, QColor(fill))
        p.setOpacity(opacity)
        p.setBrush(Qt.NoBrush)
        for color, wide in ((INK, 5), (line, 2)):
            pen = QPen(QColor(color), wide)
            pen.setJoinStyle(Qt.MiterJoin)
            p.setPen(pen)
            p.drawRect(r)
        p.setOpacity(1.0)

    def paint_marks(self, p):
        """사라지는 네모와 지금 고르는 네모 (작물 밑에)"""
        v = self.view
        for rect, t0, ok in v.marks:
            q = (v.T - t0) / (T.MARK_OK if ok else T.MARK_NO)
            x, y, w, h = cells_box(rect)
            self.frame(p, (x + (0 if ok else math.sin(q * 18) * (1 - q) * 5), y, w, h), "ok" if ok else "no", 1 - q, 7 * q if ok else 0)
        if v.sel:
            on = v.ok_at is not None
            self.frame(p, v.sel_box, "ok" if on else "pick", 1.0, 2 * T.back((v.T - v.ok_at) / 0.18) if on else 0)

        for rect, t0 in v.revealed():
            q = v.miss_t - t0
            self.frame(p, cells_box(rect), "ok", v.miss_left() * T.clamp(q / 0.12), 2 * T.back(q / 0.25) + math.sin(q * 5) * 0.8 - 1)

    def paint_shade(self, p):
        """끝난 뒤 놓친 곳만 밝게 남기고 나머지 판을 어둡게"""
        v = self.view
        if not v.missed or v.world.state != "over":
            return
        dark = QColor(INK)
        dark.setAlphaF(0.55 * T.clamp(v.miss_t / 0.3) * v.miss_left())
        region = QRegion(BOARD)
        for rect, _ in v.revealed():
            region -= QRegion(QRectF(*cells_box(rect)).toRect().adjusted(-4, -4, 4, 4))
        p.save()
        p.setClipRegion(region)
        p.fillRect(BOARD, dark)
        p.restore()

    def paint_missed_sign(self, p):
        """규칙 줄 자리의 '아! 여기도 10이었네' 푯말"""
        v = self.view
        if not v.revealed() or v.miss_left() <= 0:
            return
        font = self.font(12)
        w = min(TEXT_RIGHT - BOARD.x(), QFontMetrics(font).horizontalAdvance(T.MISSED_TEXT) + 24)
        s = T.back((v.miss_t - T.missed_at(0)) / 0.25) * v.miss_left()
        p.save()
        p.setClipRect(QRect(BOARD.x(), 0, TEXT_RIGHT - BOARD.x(), BAR.y()))      # 규칙 줄을 탁자로 덮고 그 위에
        p.setOpacity(v.miss_left())
        self.planks(p, BAR.y())
        p.setOpacity(1.0)
        p.translate(BOARD.x() + w / 2, 15)
        p.scale(max(0.01, s), max(0.01, s))                         # 0 이면 크기를 잃고 네모가 그대로 그려짐
        p.fillRect(QRectF(-w / 2 - 1, -14, w + 2, 27), QColor(INK))
        p.fillRect(QRectF(-w / 2 + 1, -12, w - 2, 23), QColor("#8df06f"))
        draw_text(p, T.MISSED_TEXT, font, 0, 0, INK, None)
        p.restore()

    def box(self, p, x, y, s=1.0, squash=0.0, lid=1.0, gold=False):
        """상자 하나. (x, y)는 몸통 가운데쯤"""
        tail = "_gold" if gold else ""
        p.save()
        p.translate(self.snap(x), self.snap(y))
        p.scale(s * (1 + squash), s * (1 - squash))
        p.drawPixmap(QRectF(-18, -8, 36, 24), art("box" + tail), QRectF(0, 0, 18, 12))
        if lid > 0:
            p.translate(0, -(1 - lid) * 14)
            p.rotate(-28 * (1 - lid))
            p.drawPixmap(QRectF(-20, -18, 40, 12), art("lid" + tail), QRectF(0, 0, 20, 6))
        p.restore()

    def paint_fly(self, p, f):
        """거두기 한 번: 뛰어드는 작물, 상자, 큰 상자의 고리와 '한가득!'"""
        t = self.view.T - f["t0"]
        x, y, s, squash, lid = T.crate_box(t, *f["at"], SCORE_AT, f["big"])
        if s <= 0:
            return
        for i, (c, cx, cy) in enumerate(f["crops"]):
            q = T.jump(t, i, cx, cy, x, y)
            if q is not None:
                self.crop(p, c, q[0], q[1], q[2], q[2], q[3], digit=False)
        self.box(p, x, y + 4, s, squash, lid, f["gold"])
        if not f["big"] or t <= T.SHUT:
            return
        q = (t - T.SHUT) / 0.4
        cx, cy = f["at"]
        if q < 1:
            ring = QColor("#ffe27a")
            ring.setAlphaF(1 - q)
            p.setPen(QPen(ring, 3 * (1 - q) + 1))
            p.setBrush(Qt.NoBrush)
            r = 20 + T.ease_out(q) * 46
            p.drawEllipse(QPointF(cx, cy), r, r)
        p.setOpacity(T.clamp((T.CRATE - t) * 5))
        self.pop_text(p, T.BIG_TEXT, 15, max(60, min(FIELD_W - 60, cx)), cy - 40, T.back(q * 2), "#ffe27a", wide=2)
        p.setOpacity(1.0)

    def pop_text(self, p, text, size, x, y, s, color, wide=1, outline=INK):
        """크기가 바뀌는 글자"""
        if s <= 0:
            return
        p.save()
        p.translate(x, y)
        p.scale(s, s)
        draw_text(p, text, self.font(size), 0, 0, color, outline, wide)
        p.restore()

    def paint_parts(self, p, over=False):
        """튀는 별·잎·흙. over: 끝 화면의 어두운 막 위에 그리는 것"""
        for q in self.view.parts:
            if q["over"] != over:
                continue
            p.setOpacity(T.clamp((q["life"] - q["t"]) / q["life"] * 2))
            z = q["z"]
            if q["leaf"]:
                p.save()
                p.translate(q["x"], q["y"])
                p.rotate(q["t"] * 340)
                p.fillRect(QRectF(-z, -z / 2, 2 * z, z), QColor(q["color"]))
                p.restore()
            else:
                p.fillRect(QRectF(round(q["x"]) - z / 2, round(q["y"]) - z / 2, z, z), QColor(q["color"]))
        p.setOpacity(1.0)

    def paint_top(self, p):
        """거둔 수와 남은 시간. 규칙 글자는 배경에 있음"""
        v, left = self.view, self.view.world.left
        hop = (v.T - v.bump) / 0.3
        s = 1 + T.hump(hop) * 0.28
        self.box(p, *SCORE_AT, 0.52 * s)
        text, f = str(v.shown), self.font(12)
        w = QFontMetrics(f).horizontalAdvance(text)
        self.pop_text(p, text, 12, min(SCORE_AT[0] + 14 + w / 2, FIELD_W - 4 - w / 2), SCORE_AT[1] - 7, s, "#ffe27a" if hop < 1 else "#ffffff")
        last = left < B.LAST_SECONDS and v.world.state == "play"
        part = T.clamp(left / B.SECONDS)
        p.fillRect(BAR, QColor(INK))
        inner = QRectF(BAR.x() + 1, BAR.y() + 1, (BAR.width() - 2) * part, BAR.height() - 2)
        color = "#9be36b" if v.T - v.plus < 0.4 else ("#ff6b4a" if left % 1 > 0.5 else "#d8412f") if last else "#e8903a" if part < 0.35 else "#e8b84a"
        p.fillRect(inner, QColor(color))
        p.fillRect(QRectF(inner.x(), inner.y(), inner.width(), 1), QColor(255, 255, 255, 115))
        if last:
            self.pop_text(p, str(math.ceil(left)), 13, TICK_X, 14, 1 + 0.35 * (1 - T.ease_out((1 - left % 1) * 2)), "#ff8a73")

    def paint_last(self, p):
        """마지막 10초: 1초마다 테두리가 붉게 (작물은 흔들지 않음)"""
        left = self.view.world.left
        if self.view.world.state != "play" or left >= B.LAST_SECONDS:
            return
        red = QColor("#d8412f")
        red.setAlphaF(0.6 * (left % 1) ** 2)
        for r in (QRect(BOARD.x(), BOARD.y(), BOARD.width(), 8), QRect(BOARD.x(), BOARD.bottom() - 7, BOARD.width(), 8),
                  QRect(BOARD.x(), BOARD.y() + 8, 8, BOARD.height() - 16), QRect(BOARD.right() - 7, BOARD.y() + 8, 8, BOARD.height() - 16)):
            p.fillRect(r, red)

    def paint_mix(self, p):
        """섞는 동안 가운데 푯말"""
        t = self.view.T - self.view.mixed
        if t >= B.MIX_SECONDS:
            return
        s = T.back(t / 0.25) if t < 0.8 else 1 - T.clamp((t - 0.8) / 0.2) ** 2
        w = max(140, QFontMetrics(self.font(13)).horizontalAdvance(T.MIX_TEXT) + 40)
        c = BOARD.center()
        p.save()
        p.translate(c.x() + 1, c.y() + 1)
        p.scale(1, max(0.0, s))
        p.fillRect(QRectF(-w / 2 - 2, -20, w + 4, 40), QColor(INK))
        p.fillRect(QRectF(-w / 2, -18, w, 36), QColor(PAPER))
        draw_text(p, T.MIX_TEXT, self.font(13), 0, 0, PAPER_INK, None)
        p.restore()

    def paint_texts(self, p):
        """떠오르는 '+4', '+3초'"""
        for text, x, y, t0, color in self.view.texts:
            q = (self.view.T - t0) / 0.9
            p.setOpacity(T.clamp((1 - q) * 3))
            draw_text(p, text, self.font(12), max(30, min(FIELD_W - 30, x)), y - T.ease_out(q) * 12, color)
        p.setOpacity(1.0)

    def paint_end(self, p):
        """끝: 판이 어두워지고 거둔 상자가 쌓임"""
        v, t = self.view, self.view.end_t
        dark = QColor(INK)
        dark.setAlphaF(0.72 * T.clamp(t / 0.4))
        p.fillRect(BOARD, dark)
        for i, (col, row) in enumerate(T.pile(v.world.crates)):
            u = (t - T.PILE_WAIT - i * T.PILE_GAP) / T.PILE_FALL
            if u >= 0:
                self.box(p, FIELD_W / 2 + col * PILE_W, PILE_Y - row * PILE_H - (1 - T.bounce(u)) * 220, 1.0, T.hump((u - 0.6) / 0.4) * 0.12)
        done = T.end_seconds(v.world.crates)
        n = round(v.world.score * T.clamp((t - T.PILE_WAIT) / max(0.1, done - T.PILE_WAIT)))
        self.pop_text(p, f"{n}{T.OVER_TITLE}", 18, FIELD_W / 2, 92, T.back((t - 0.3) / 0.3) if t > 0.3 else 0, "#ffffff", wide=2)
        if t > done and v.is_best():
            font = self.font(11)
            w = QFontMetrics(font).horizontalAdvance(T.NEW_BEST_RIBBON) + 24
            s = T.back((t - done) / 0.3)
            p.save()
            p.translate(FIELD_W / 2, 126)
            p.rotate(-2)
            p.scale(s, s)
            p.fillRect(QRectF(-w / 2 - 2, -14, w + 4, 28), QColor(INK))
            p.fillRect(QRectF(-w / 2, -12, w, 24), QColor("#ffd84a"))
            draw_text(p, T.NEW_BEST_RIBBON, font, 0, 0, PAPER_INK, None)
            p.restore()

    def paint_pause(self, p):
        """멈춤 화면: 판을 가리고(멈춰 놓고 찾지 못하게) 안내. 버튼은 마당 가운데(PauseButtons)"""
        c = skin_colors(self.view.skin_id())
        p.fillRect(QRect(0, 0, FIELD_W, FIELD_H), QColor(c["BG"]))
        big, small = self.font(14), self.font(10, None)
        bh, sh = QFontMetrics(big).height(), QFontMetrics(small).height()
        top = (FIELD_H - bh - sh - 8) / 2
        for font, y, h, color, text in ((big, top, bh, "TEXT", "멈췄어요"), (small, top + bh + 8, sh, "SUB", "여기를 누르면 계속해요")):
            p.setFont(font)
            p.setPen(QColor(c[color]))
            p.drawText(QRectF(0, y, FIELD_W, h), Qt.AlignCenter, text)


class CrateView(BigMixin, QWidget):
    """딱 열 상자 한 판의 화면. start() 로 시작, 끝나면 ended(점수, 횟수, 게임 시간 초)."""
    ended = Signal(int, dict, float)
    resized = Signal()          # [크게] / [작게] (창이 크기를 다시 맞춤)
    quit_asked = Signal()       # [‹ 나가기]·멈춤 화면의 [나가기] (창이 묻고 판을 버림)
    FIELD = FIELD_W, FIELD_H

    def __init__(self, ctl, rng, clock=time.monotonic):
        super().__init__()
        self.ctl = ctl
        self.rng = rng
        self.clock = clock
        self.luck = random.Random()     # 연출에만 쓰는 난수 (판의 난수와 따로)
        self.today = lambda: kst_day(server_now())
        self.world = None
        self.best_score = None          # 이번 주 내 최고 (창이 start 전에 넣음, 모르면 None)
        self.trial = None               # 디버그 창에서 고른 규칙 id (창이 start 전에 넣음, 보통은 None: 오늘의 규칙)
        self.running = False
        self.paused = False
        self.big = False
        self._last = None
        self.clear_fx()
        self.setObjectName("clear")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        top = clear(QWidget())
        tl = QHBoxLayout(top)
        tl.setContentsMargins(14, 2, 14, 6)
        tl.setSpacing(10)
        self.best_lbl = label("", "ltext", Qt.AlignRight | Qt.AlignVCenter)
        tl.addWidget(quit_button(self.quit_asked.emit))
        tl.addWidget(self.best_lbl, 1)
        self.big_btn = button(NT.BIG_TEXT, "ghost", lambda _=False: self.toggle_big())
        tl.addWidget(self.big_btn)
        lay.addWidget(top)
        self.field = CrateField(self)
        self.pause_btns = PauseButtons(self.field, self.resume, self.quit_asked.emit, FIELD_H)
        lay.addWidget(self.field, 0, Qt.AlignHCenter)
        lay.addStretch(1)
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.setInterval(TICK_MS)
        self.timer.timeout.connect(self.tick)
        self.limit = QTimer(self)
        self.limit.setSingleShot(True)
        self.limit.setInterval(LIMIT_MS)
        self.limit.timeout.connect(self.finish)

    def clear_fx(self):
        self.T = 0.0                # 화면 시계 (멈춘 동안은 가지 않음)
        self.sel = None             # 고르는 중인 (누른 칸, 지금 칸)
        self.sel_box = [0.0] * 4    # 그려지는 네모 (고른 칸으로 부드럽게 따라감)
        self.ok_at = None           # 고른 네모의 합이 10이 된 때
        self.anim = {}              # Crop -> (시작, 끝, 움직임 함수)
        self.fly = []               # 거둔 상자
        self.marks = []             # 사라지는 네모 (네모, 시작, 거뒀는지)
        self.dirt = []              # (칸, 시작)
        self.parts = []             # 조각
        self.texts = []             # 떠오르는 글자 (글, x, y, 시작, 색)
        self.shown = 0              # 점수판의 수 (상자가 닿을 때 오름)
        self.bump = self.plus = self.mixed = -9.0       # 점수판이 튄 때, 시간이 는 때, 섞기 시작한 때
        self.missed = []            # 끝난 판에서 묶을 수 있었던 네모 (보여 주는 차례)
        self.miss_t = 0.0           # 놓친 곳을 보여 주기 시작한 뒤 흐른 시간 (다 보여 준 뒤에 end_t 가 감)
        self.miss_seen = 0          # 이미 나타난 놓친 곳 수
        self.end_t = 0.0
        self.landed = 0             # 끝에 쌓여 바닥에 닿은 상자 수
        self.cheered = False

    # ----- 모양 -----
    def skin_id(self):
        return self.ctl.look_ids()[0]

    def font_id(self):
        return self.ctl.look_ids()[1]

    def apply_look(self):
        self.field.update()

    def forget(self):
        """창을 닫음: 그림을 놓아 줌"""
        self.stop()
        self.world = self.field.back = None
        self.clear_fx()
        forget_art()

    # ----- 판 -----
    def start(self):
        self.set_big(self.ctl.switch(BIG_KEY) and self.can_big())
        rule = today(self.today())
        self.world = World(Rule(rule.day, self.trial) if self.trial else rule, self.rng)
        self.clear_fx()
        self.take(self.world.step(0))
        self.paused = False
        self.running = True
        self.pause_btns.hide()
        self.update_labels()
        self._last = self.clock()
        self.timer.start()
        self.limit.start()
        self.focus_input()
        self.field.update()

    def focus_input(self):
        self.field.setFocus()

    def stop(self):
        """판을 그만둠 (끝 알림 없이)"""
        self.running = False
        self.paused = False
        self.drop_sel()
        self.pause_btns.hide()
        self.timer.stop()
        self.limit.stop()
        sound.hold(self, False)

    def settled(self):
        """이미 끝나 마지막 연출만 남았는지 (이때 나가거나 닫아도 점수는 보냄)"""
        return self.running and self.world is not None and self.world.state == "over"

    def finish(self):
        """판이 끝남 (시간이 다 됨, 110분)"""
        if not self.running:
            return
        w = self.world
        self.stop()
        self.ended.emit(int(w.score), w.counts(), float(w.time))

    def is_best(self):
        return bool(self.best_score) and self.world.score > self.best_score

    def tick(self):
        now = self.clock()
        dt = 0.0 if self._last is None else now - self._last
        self._last = now
        self.advance(dt)

    def advance(self, dt):
        """dt초 보냄 (한 번에 MAX_FRAME 까지). 멈췄거나 판이 아니면 아무것도 안 함"""
        if not self.running or self.paused:
            return
        dt = max(0.0, min(MAX_FRAME, dt))
        self.T += dt
        self.take(self.world.step(dt))
        if self.world.state != "play":
            self.drop_sel()
        self.move_sel(dt)
        self.move_fx(dt)
        if self.world.state == "over" and self.miss_t < T.missed_seconds(len(self.missed)):
            self.miss_t += dt
            if len(self.revealed()) > self.miss_seen:
                self.miss_seen = len(self.revealed())
                sound.sfx(self, "ct_ok")
        elif self.world.state == "over":
            self.end_t += dt
            self.end_fx()
            if self.end_t >= T.end_seconds(self.world.crates) + T.END_HOLD:
                self.finish()
                return
        self.update_labels()
        self.field.update()

    def update_labels(self):
        text = T.best_line(self.world.score, self.best_score)
        self.best_lbl.setText(text)
        obj = "lgold" if text == T.NEW_BEST else "ltext"
        if self.best_lbl.objectName() != obj:
            self.best_lbl.setObjectName(obj)
            self.best_lbl.style().unpolish(self.best_lbl)
            self.best_lbl.style().polish(self.best_lbl)

    # ----- 규칙이 알린 일 -> 움직임 -----
    def take(self, events):
        for ev in events:
            getattr(self, "on_" + ev[0], lambda *_: None)(*ev[1:])
        sound.events(self, "crate", events)

    def on_deal(self):
        self.anim = {}
        for i, c in enumerate(self.world.cells):
            t0 = self.T + T.deal_delay(i % B.COLS, i // B.COLS, B.ROWS) + self.luck.random() * 0.02
            high = 60 + middle(i)[1]
            self.anim[c] = (t0, t0 + T.DROP, lambda t, high=high: T.drop(t, high))

    def on_crate(self, rect, got, gold):
        x, y, w, h = cells_box(rect)
        cx, cy = x + w / 2, max(BOARD.y() + 20, min(BOARD.bottom() - 20, y + h / 2))
        crops = sorted(((c, *middle(i)) for i, c in got), key=lambda q: math.hypot(q[1] - cx, q[2] - cy))
        for i, c in got:
            self.anim.pop(c, None)
            self.dirt.append((i, self.T))
            mx, my = middle(i)
            self.puff(mx, my + 8, 3, DIRT, 30, 30, 0.35, 200)
        big = len(got) >= B.BIG
        self.fly.append({"t0": self.T, "at": (cx, cy), "crops": crops, "n": len(got), "big": big, "gold": gold or big,
                         "plus": B.CLOCK_PLUS * sum(c.clock for _, c in got), "shut": False})
        self.marks.append((rect, self.T, True))

    def on_fall(self, moved):
        for c, old, new in moved:
            rows = (new - old) // B.COLS
            self.anim[c] = (self.T, self.T + T.FALL_WAIT + T.fall_seconds(rows), lambda t, rows=rows: T.fall(t, rows, CELL))

    def on_mix(self, moved):
        self.mixed = self.T
        for c, old, new in moved:
            (x0, y0), (x1, y1) = middle(old), middle(new)
            t0 = self.T + T.MIX_WAIT + self.luck.random() * 0.16
            spin = self.luck.uniform(-0.7, 0.7)
            self.anim[c] = (t0, t0 + T.MIX_FLY, lambda t, dx=x0 - x1, dy=y0 - y1, spin=spin: T.mix(t, dx, dy, spin))

    def on_grow(self, i, c):
        t0 = self.T + B.SPROUT
        self.anim[c] = (t0, t0 + T.RIPE_POP, T.ripen)

    def on_over(self):
        self.drop_sel()
        self.missed = missed(self.world.cells, T.MISSED_MAX, self.luck)

    def revealed(self):
        """지금 보이는 놓친 곳 [(네모, 나타난 때(miss_t 기준))]"""
        return [(r, T.missed_at(i)) for i, r in enumerate(self.missed) if self.miss_t >= T.missed_at(i)]

    def miss_left(self):
        """놓친 곳의 진하기 1 -> 0 (상자를 쌓기 시작하면 사라짐)"""
        return 1 - T.clamp(self.end_t / 0.4)

    def puff(self, x, y, n, colors, speed, up, life, gravity, z=3.0, over=False):
        """조각 n 개를 튀김"""
        r = self.luck
        for _ in range(min(n, PARTS_MAX - len(self.parts))):
            a, s = r.uniform(0, math.tau), r.uniform(0.3, 1) * speed
            self.parts.append({"x": x, "y": y, "vx": math.cos(a) * s, "vy": math.sin(a) * s * 0.7 - up * r.uniform(0.4, 1), "t": 0.0,
                               "life": life * r.uniform(0.7, 1.2), "color": r.choice(colors), "z": z * r.uniform(0.6, 1.3),
                               "gravity": gravity, "leaf": colors is LEAF, "over": over})

    def move_fx(self, dt):
        for q in self.parts:
            q["t"] += dt
            q["vy"] += q["gravity"] * dt
            q["x"] += q["vx"] * dt
            q["y"] += q["vy"] * dt
        self.parts = [q for q in self.parts if q["t"] < q["life"]]
        self.anim = {c: m for c, m in self.anim.items() if self.T < m[1]}
        self.texts = [q for q in self.texts if self.T - q[3] < 0.9]
        self.dirt = [q for q in self.dirt if self.T - q[1] < 1.2]
        self.marks = [q for q in self.marks if self.T - q[1] < (T.MARK_OK if q[2] else T.MARK_NO)]
        for f in self.fly:
            t = self.T - f["t0"]
            x, y = f["at"]
            if not f["shut"] and t > T.SHUT:
                f["shut"] = True
                self.puff(x, y - 6, 18 if f["big"] else 8, STAR, 110 if f["big"] else 70, 30, 0.45, 60, 2.5)
                self.puff(x, y, 10 if f["big"] else 4, LEAF, 70, 60, 0.8, 120)
            if t > T.FLY and self.luck.random() < 40 * dt:
                self.puff(*T.crate_box(t, x, y, SCORE_AT, f["big"])[:2], 1, STAR, 4, 0, 0.3, 0, 2)
            if t >= T.CRATE:
                self.land(f)
        self.fly = [f for f in self.fly if self.T - f["t0"] < T.CRATE]

    def land(self, f):
        """상자가 점수판에 닿음: 이때 보이는 수가 오름"""
        self.shown += f["n"]
        self.bump = self.T
        self.puff(*SCORE_AT, 6, STAR, 60, 10, 0.35, 40, 2)
        self.texts.append((f"+{f['n']}", SCORE_AT[0], 52, self.T, "#ffe27a" if f["gold"] else "#ffffff"))
        if f["plus"]:
            self.plus = self.T
            self.texts.append((f"+{f['plus']}초", BAR.x() + BAR.width() * T.clamp(self.world.left / B.SECONDS), 52, self.T, "#9be36b"))

    def end_fx(self):
        """끝 연출: 상자가 닿을 때 먼지, 새 최고면 색종이"""
        n = self.world.crates
        spots = T.pile(n)
        while self.landed < len(spots) and self.end_t > T.PILE_WAIT + self.landed * T.PILE_GAP + 0.6 * T.PILE_FALL:
            col, row = spots[self.landed]
            self.puff(FIELD_W / 2 + col * PILE_W, PILE_Y - row * PILE_H + 12, 3, DIRT, 40, 14, 0.3, 60, over=True)
            self.landed += 1
        if not self.cheered and self.end_t > T.end_seconds(n) and self.is_best():
            self.cheered = True
            for _ in range(5):
                self.puff(self.luck.uniform(80, 400), self.luck.uniform(90, 150), 16, CONFETTI, 150, 90, 1.5, 170, 4, over=True)

    # ----- 고르기 -----
    def rect(self):
        (ax, ay), (bx, by) = self.sel
        return min(ax, bx), min(ay, by), max(ax, bx), max(ay, by)

    def drop_sel(self):
        self.sel = self.ok_at = None

    def look_sel(self):
        """고른 네모의 합이 10인지 다시 봄 (칸이 바뀌거나 작물이 자랄 수 있음)"""
        ok = self.world.ok(self.rect())
        if ok and self.ok_at is None:
            self.ok_at = self.T
            sound.sfx(self, "ct_ok")
        elif not ok:
            self.ok_at = None

    def move_sel(self, dt):
        if self.sel is None:
            return
        self.look_sel()
        q = 1 - math.exp(-36 * dt)
        self.sel_box = [a + (b - a) * q for a, b in zip(self.sel_box, cells_box(self.rect()))]

    def on_press(self, cell):
        """마당을 누름: 멈춤이면 이어 하기만, 끝났으면 놓친 곳을 다 본 뒤 상자 쌓기로 / 다 쌓인 뒤 결과로, 아니면 고르기 시작"""
        if self.paused:
            self.resume()
            return
        self.focus_input()
        if self.settled():
            total = T.missed_seconds(len(self.missed))
            if self.miss_t < total:
                if self.miss_t > total - T.MISSED_HOLD + T.MISSED_SKIP:
                    self.miss_t = total
            elif self.end_t > T.end_seconds(self.world.crates):
                self.finish()
            return
        if self.running and self.world.state == "play":
            self.sel = (cell, cell)
            self.sel_box = list(cells_box(self.rect()))
            self.look_sel()
            self.field.update()

    def on_drag(self, cell):
        if self.sel is not None and cell != self.sel[1]:
            self.sel = (self.sel[0], cell)
            self.look_sel()
            self.field.update()

    def on_release(self):
        if self.sel is None:
            return
        rect = self.rect()
        self.drop_sel()
        if self.world.take(rect):
            self.take(self.world.step(0))
        elif rect[:2] != rect[2:]:                      # 한 칸만 눌렀다 뗀 것은 틀린 것으로 보지 않음
            self.marks.append((rect, self.T, False))
            sound.sfx(self, "ct_no")
        self.field.update()

    def on_key(self, key, repeat):
        """마당이 받은 키. 이 게임이 쓰는 키면 True"""
        if key == Qt.Key_Escape and self.running and not self.settled():      # 멈춤 <-> 이어 하기 (두 번 눌러 창이 닫히며 판을 잃지 않게)
            if not repeat:
                self.resume() if self.paused else self.pause()
            return True
        return False

    # ----- 멈춤 -----
    def pause(self):
        self.drop_sel()
        if not self.running or self.paused or self.settled():       # 끝난 판은 멈추지 않고 결과로
            return
        self.paused = True
        self.timer.stop()
        sound.sfx(self, "pause")
        sound.hold(self, True)
        self.place_pause()
        self.field.update()

    def resume(self):
        if not self.running or not self.paused:
            return
        self.paused = False
        self.pause_btns.hide()
        sound.hold(self, False)
        self._last = self.clock()
        self.timer.start()
        self.focus_input()
        self.field.update()
