"""쌀먹 Qt - 오락실 '또르르 텃밭' 게임 화면 (GardenView). 규칙은 core/arcade/garden/ 의 World 이고,
여기서는 시간을 보내고(QTimer), 그리고, 마우스·키보드를 '어디에 놓기'로 바꿔 넘기기만 합니다.

- 맨 위: [‹ 나가기](quit_asked) · 점수 · 이번 주 최고. 마당(GardenField): 왼쪽은 텃밭, 오른쪽은 오늘의 규칙·다음 작물·합치는 순서.
- 규칙은 화면 속도와 상관없이 늘 B.STEP(1/120초) 간격으로 돕니다. 지난 시간을 모았다가 그만큼 step 을 부르고,
  한 프레임은 B.MAX_FRAME 까지만 셉니다(잠깐 멈췄던 프레임에 한꺼번에 쏟아지지 않게).
- 마우스를 움직이면 놓을 자리(aim)가 따라오고 왼쪽 클릭으로 놓습니다. Esc 는 멈춤, 멈춘 뒤에는 이어 하기입니다. ←/→ 는 누르고 있는 동안 움직이고 스페이스로 놓습니다
  (꾹 눌러 생기는 반복은 놓기로 치지 않음). 멈춘 동안의 클릭은 이어 하기만 합니다.
- 오늘의 텃밭은 시작할 때의 한국 날짜(서버 시각)로 정하고 판이 끝날 때까지 그대로입니다. trial 이 있으면(디버그 창) 그 밭입니다.
- 두더지가 칠 자리는 바닥의 들썩이는 흙과 남은 횟수로, 바람은 놓을 작물 옆 화살표와 남은 횟수로 보입니다.
- 그림은 resources/arcade/garden/ (만든 방법 docs/garden-art/). 작물은 판정 원 그대로의 크기로 굽고, 굴러가면 무늬만 돌고 빛은 늘 왼쪽 위에서 옵니다(baked).
  배경·텃밭 틀·안내판은 스킨 색을 따르지 않고, 바뀔 때만 한 장(back)으로 그려 둡니다.
- [크게] 는 밤의 농장·낮의 들판과 같은 설정(arcade_big)이고 마당을 두 배로 그립니다(글자는 다시 그려 또렷함, 규칙의 크기는 그대로).
- 넘치면 END_SECONDS 동안 그 모습을 보인 뒤 ended(점수, 횟수, 게임 시간 초)를 보냅니다. 그 사이에 나가도 점수는 보냅니다(settled).
  서버는 2시간 넘은 판을 받지 않으므로, 멈춘 시간까지 합쳐 110분이면 그때 점수로 끝냅니다(limit)."""
import math
import time

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetrics, QImage, QPainter, QPen, QPixmap, QRadialGradient
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ssalmeok.core.arcade import kst_day
from ssalmeok.core.arcade.garden.today import Rule, today
from ssalmeok.core.arcade.garden.world import DROP_GAP, World
from ssalmeok.core.balance import garden as B
from ssalmeok.net.policy import server_now
from ssalmeok.paths import resource_path
from ssalmeok.ui import sound
from ssalmeok.ui.theme.consts import ARCADE_W, MACRO_RED
from ssalmeok.ui.theme.style import font_spec, qfont, skin_colors
from ssalmeok.ui.widgets.common import button, clear, label, set_tip
from ssalmeok.ui.windows.arcade.pause import PauseButtons, quit_button
from ssalmeok.view import garden as T
from ssalmeok.view import night_farm as NT

FIELD_W, FIELD_H = ARCADE_W, 400
PLOT_X, PLOT_Y = 14, 60         # 보통 폭 텃밭의 왼쪽, 넘침 선(규칙의 y = 0)의 높이. 좁은 밭은 이 자리의 가운데
SIDE_X = PLOT_X + B.W + 18      # 오른쪽 칸
SIDE_W = FIELD_W - SIDE_X - 12
WALL = 6                        # 나무 틀 두께
TICK_MS = 16                    # 화면을 다시 그리는 간격
LIMIT_MS = 110 * 60 * 1000      # 판을 연 뒤 이만큼 지나면 끝냄 (멈춘 시간도 셈)
MOVE_SPEED = 260.0              # ←/→ 를 누르는 동안 움직이는 빠르기(px/초)
PAD = 9                         # 안내판 안쪽 여백
TEXT_W = SIDE_W - 2 * PAD
ORDER_COLS, ORDER_R, ORDER_ROW = 4, 14, 32      # 합치는 순서: 한 줄 수, 그림 반지름, 줄 높이
PAUSE_GAP = 36                  # 멈춤 버튼이 마당 가운데에서 내려온 거리 (pause.py 와 같음)
RESUME_GUARD = 0.3              # 눌러서 이어 한 뒤 이만큼은 누름을 놓기로 치지 않음 (더블클릭, 초)
END_SECONDS = 1.2               # 넘친 모습을 보이는 시간
POP_SECONDS = 0.8               # '+점수' 글자가 떠 있는 시간
RING_SECONDS = 0.25             # 합쳐질 때 퍼지는 고리 시간
TURNS = 32                      # 도는 그림을 구워 두는 각도 수
BAKE_MS = 3                     # 판을 시작한 뒤 한 프레임에 그림을 미리 굽는 데 쓰는 시간
BIG_KEY = "arcade_big"
BIG_MARGIN = 12
SHADE = "#2b1a10"               # 도트 외곽선·글자 테두리
PAPER, PAPER_EDGE, INK, INK_SUB, INK_GOLD = "#f7e8c3", "#d9bd85", "#3f2817", "#7a5c3c", "#a04a12"      # 안내판
SOIL, SOIL_DOT = "#ead6a6", "#dcc48c"               # 텃밭 안쪽 (작물이 잘 보이게 밝은 짚 색)
WOOD, WOOD_LIGHT, WOOD_DARK = "#9a6236", "#bd8149", "#6d4123"
DIRT, DIRT_EDGE = "#a5744a", "#7d5231"             # 골짜기 비탈, 두더지가 들썩이는 흙
MOLE_SECONDS = 0.7              # 두더지가 올라와 있는 시간
MOLE_UP = 46                    # 두더지가 올라오는 높이(px)
MOUND_R = 24                    # 들썩이는 흙의 너비의 반
WIND_SPEED = 130.0              # 바람 줄기가 흐르는 빠르기(px/초)

ART = ("blueberry", "chestnut", "strawberry", "tangerine", "persimmon", "apple", "pear", "oriental_melon", "peach",
       "watermelon", "pumpkin")
_BAKED = {}                     # (종류, 반지름, 각도 번호) -> QPixmap
_SOURCE = {}                    # (종류, 반지름) -> 그 크기의 두 배로 맞춘 원본
_DISC = {}                      # 반지름 -> 꽉 찬 원, 1px 테두리
_LIGHT = {}                     # 반지름 -> 빛과 그늘
_SCENE = {}                     # 배경·돌 그림


def art(name):
    if name not in _SCENE:
        _SCENE[name] = QPixmap(resource_path(f"arcade/garden/{name}.png"))
    return _SCENE[name]


def mole_art():
    """두더지 (두더지 잡기의 그림을 같이 씀, 첫 칸)"""
    if "mole" not in _SCENE:
        _SCENE["mole"] = QPixmap(resource_path("arcade/whack/mole.png"))
    return _SCENE["mole"]


def forget_art():
    """창을 닫을 때 그림을 놓아 줌 (다음 판에 다시 구움)"""
    for d in (_BAKED, _SOURCE, _DISC, _LIGHT, _SCENE):
        d.clear()


def disc(r):
    """반지름 r 의 꽉 찬 원과 그 1px 테두리 그림 (네 변에 닿는 대칭 원. Qt 의 원은 한 칸씩 치우침)"""
    if r not in _DISC:
        n = 2 * r
        inset = [math.ceil(r - 0.5 - math.sqrt(r * r - (y + 0.5 - r) ** 2)) for y in range(n)]      # 줄마다 왼쪽에서 빈 칸 수
        full, ring = (QImage(n, n, QImage.Format_ARGB32_Premultiplied) for _ in range(2))
        full.fill(Qt.transparent)
        ring.fill(Qt.transparent)
        p, q = QPainter(full), QPainter(ring)
        shade = QColor(SHADE)
        for y, x in enumerate(inset):
            p.fillRect(x, y, n - 2 * x, 1, shade)
            edge = max(1, max(inset[y - 1] if y else r, inset[y + 1] if y < n - 1 else r) - x)     # 위아래 줄이 덮지 않는 칸까지
            q.fillRect(x, y, edge, 1, shade)
            q.fillRect(n - x - edge, y, edge, 1, shade)
        p.end()
        q.end()
        _DISC[r] = full, ring
    return _DISC[r]


def lighting(r):
    """둥근 작물에 얹는 빛과 그늘: 왼쪽 위가 밝고 오른쪽 아래로 어두워짐. 그림이 돌아도 이것은 돌지 않음"""
    if r not in _LIGHT:
        img = QImage(2 * r, 2 * r, QImage.Format_ARGB32_Premultiplied)
        img.fill(Qt.transparent)
        p = QPainter(img)
        ball = QRadialGradient(QPointF(r * 0.72, r * 0.68), r * 1.45)
        for at, color in ((0.0, QColor(255, 248, 220, 62)), (0.32, QColor(255, 248, 220, 20)), (0.5, QColor(60, 22, 44, 0)),
                          (0.78, QColor(60, 22, 44, 48)), (1.0, QColor(48, 16, 44, 128))):
            ball.setColorAt(at, color)
        p.fillRect(img.rect(), ball)
        if r >= 12:                             # 작은 반짝임
            p.translate(r * 0.58, r * 0.5)
            p.rotate(-42)
            p.scale(1.0, 0.55)
            shine = QRadialGradient(QPointF(0, 0), r * 0.24)
            shine.setColorAt(0.0, QColor(255, 255, 255, 150))
            shine.setColorAt(0.45, QColor(255, 255, 255, 95))
            shine.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.fillRect(QRectF(-r * 0.24, -r * 0.24, r * 0.48, r * 0.48), shine)
        p.end()
        _LIGHT[r] = img
    return _LIGHT[r]


def source(kind, r):
    """원본을 지름의 두 배 크기로 (게임 크기면 파일 그대로)"""
    key = (kind, r)
    if key not in _SOURCE:
        img = QImage(resource_path(f"arcade/garden/{ART[kind]}.png"))
        if not img.isNull() and img.width() != 4 * r:
            img = img.scaled(4 * r, 4 * r, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        _SOURCE[key] = img
    return _SOURCE[key]


def baked(kind, r, turn=0):
    """종류 kind 를 반지름 r(px)로, turn / TURNS 바퀴 돌린 그림. 두 배 크기 원본을 돌려 줄이고 원으로 자른 뒤 빛과 1px 외곽선을 얹음"""
    key = (kind, r, turn)
    if key not in _BAKED:
        full, ring = disc(r)
        img = full.copy()
        p = QPainter(img)
        p.setCompositionMode(QPainter.CompositionMode_SourceAtop)      # 여기부터는 원 안에만
        p.save()
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        p.translate(r, r)
        p.rotate(turn * 360 / TURNS)
        p.drawImage(QRectF(-r, -r, 2 * r, 2 * r), source(kind, r))
        p.restore()
        p.drawImage(0, 0, lighting(r))
        p.drawImage(0, 0, ring)
        p.end()
        _BAKED[key] = QPixmap.fromImage(img)
    return _BAKED[key]


def draw_ball(p, x, y, r, kind, turn=0, k=1):
    """작물 하나를 가운데 (x, y)에. k: 화면 배율 (자리를 화면 칸에 맞춤)"""
    p.drawPixmap(QPointF(round((x - r) * k) / k, round((y - r) * k) / k), baked(kind, r, turn))


class GardenField(QWidget):
    """텃밭과 오른쪽 칸. 그리기와 누른 자리 -> 텃밭 안 x 만 합니다."""

    def __init__(self, view):
        super().__init__()
        self.view = view
        self.setObjectName("clear")
        self.setFixedSize(FIELD_W, FIELD_H)
        self.setFocusPolicy(Qt.ClickFocus)          # 키보드를 받아 둠
        self.setMouseTracking(True)
        self.back = None            # 배경·텃밭 틀·안내판을 그려 둔 한 장
        self.back_key = None

    @property
    def k(self):
        """화면 배율 ([크게] 면 2)"""
        return 2 if self.view.big else 1

    # ----- 안내판 -----
    def rule_text(self):
        w = self.view.world
        return T.rule_line(w.rule) if w else ""

    def fonts(self):
        fid = self.view.font_id()
        return qfont(font_spec(fid, 11, "bold")), qfont(font_spec(fid, 10))

    def side_boxes(self):
        """오른쪽 안내판 넷 [(이름, 자리, 담을 것의 높이)]. 위부터 규칙·다음·순서·조작, 남는 높이는 사이에 고르게 나눔"""
        bold, small = self.fonts()
        wrap = lambda text: QFontMetrics(small).boundingRect(QRect(0, 0, TEXT_W, 999), Qt.TextWordWrap, text).height()  # noqa: E731
        head = QFontMetrics(bold).height()
        w = self.view.world
        rows = math.ceil(len(B.CROPS) / ORDER_COLS)
        need = [("rule", head + 2 + wrap(w.rule.values["desc"] if w else "")),
                ("next", max(head, 2 * B.RADII[B.DROP_KINDS - 1])),
                ("order", head + 4 + rows * ORDER_ROW),
                ("keys", wrap(T.CONTROLS))]
        need = [(name, h + 2 * PAD) for name, h in need]
        gap = max(0, min(12, (FIELD_H - 4 - sum(h for _, h in need)) // (len(need) + 1)))
        y = (FIELD_H - sum(h for _, h in need) - gap * (len(need) - 1)) // 2
        out = []
        for name, h in need:
            out.append((name, QRect(SIDE_X, y, SIDE_W, h), h))
            y += h + gap
        return out

    def paint_side(self, p):
        bold, small = self.fonts()
        head = QFontMetrics(bold).height()
        for name, box, _ in self.side_boxes():
            p.fillRect(box, QColor(WOOD_DARK))
            p.fillRect(box.adjusted(1, 1, -1, -1), QColor(WOOD_LIGHT))
            p.fillRect(box.adjusted(2, 2, -1, -1), QColor(WOOD))
            p.fillRect(box.adjusted(3, 3, -3, -3), QColor(PAPER_EDGE))
            p.fillRect(box.adjusted(4, 4, -4, -4), QColor(PAPER))
            x, y = box.x() + PAD, box.y() + PAD
            if name == "keys":
                self.text(p, QRect(x, y, TEXT_W, box.height() - 2 * PAD), T.CONTROLS, small, INK_SUB)
                continue
            title = {"rule": self.rule_text(), "next": T.NEXT_TITLE, "order": T.ORDER_TITLE}[name]
            top = box.y() + (box.height() - head) // 2 if name == "next" else y
            self.text(p, QRect(x, top, TEXT_W, head), title, bold, INK_GOLD if name == "rule" else INK)
            if name == "rule":
                self.text(p, QRect(x, y + head + 2, TEXT_W, box.height()), self.view.world.rule.values["desc"], small, INK)
            elif name == "order":
                cell = TEXT_W / ORDER_COLS
                for i in range(len(B.CROPS)):
                    draw_ball(p, x + cell * (i % ORDER_COLS + 0.5), y + head + 4 + ORDER_ROW * (i // ORDER_COLS + 0.5),
                              ORDER_R, i, 0, self.k)

    @staticmethod
    def text(p, rect, text, font, color):
        p.setFont(font)
        p.setPen(QColor(color))
        p.drawText(rect, Qt.TextWordWrap | Qt.TextDontClip | Qt.AlignLeft | Qt.AlignTop, text)

    def paint_next(self, p):
        """안내판의 '다음' 칸 오른쪽에 다음 작물"""
        box = next(b for name, b, _ in self.boxes if name == "next")
        kind = self.view.world.next
        draw_ball(p, box.right() - PAD - 34, box.y() + box.height() / 2, B.RADII[kind], kind, 0, self.k)

    # ----- 배경 한 장 -----
    def background(self):
        """배경 풍경, 텃밭 틀, 박힌 돌, 안내판. 규칙·글꼴·배율이 바뀔 때만 다시 그림"""
        w = self.view.world
        ratio = self.k * self.devicePixelRatioF()
        key = (w.rule.id, self.view.font_id(), ratio)
        if self.back is None or self.back_key != key:
            self.boxes = self.side_boxes()
            self.back = QPixmap(round(FIELD_W * ratio), round(FIELD_H * ratio))
            self.back.fill(QColor("#9cc27a"))
            p = QPainter(self.back)
            p.scale(ratio, ratio)
            p.drawPixmap(0, 0, art("scene"))
            self.paint_plot(p, self.left(), w)
            self.paint_side(p)
            p.end()
            self.back_key = key
        return self.back

    def paint_plot(self, p, x0, w):
        """나무 틀 텃밭: 안쪽은 밝은 짚 바닥, 둘레는 판자. 선 위는 풍경이 비침"""
        x0, width, h = round(x0), w.width, PLOT_Y + B.H
        p.fillRect(QRect(x0, 0, width, PLOT_Y), QColor(255, 250, 230, 120))
        p.fillRect(QRect(x0, PLOT_Y, width, B.H), QColor(SOIL))
        for row in range(0, B.H, 14):                               # 짚 결 (자리마다 정해진 무늬)
            for col in range(row // 14 % 2 * 11, width - 8, 22):
                n = (row * 7 + col * 13) % 5
                p.fillRect(QRect(x0 + 3 + col + n, PLOT_Y + 5 + row + n % 3, 4 + n, 1), QColor(SOIL_DOT))
        p.fillRect(QRect(x0, h - 5, width, 5), QColor(SOIL_DOT))
        if w.rule.values["valley"]:
            for x in range(width):
                top = PLOT_Y + round(w.space.floor(x + 0.5, 0))
                p.fillRect(QRect(x0 + x, top, 1, h - top), QColor(DIRT))
                p.fillRect(QRect(x0 + x, top, 1, 3), QColor(DIRT_EDGE))
        shade = QColor(SHADE)
        shade.setAlpha(40)
        p.fillRect(QRect(x0, 0, 3, h), shade)
        for x in (x0 - WALL, x0 + width):                           # 양옆 기둥
            self.plank(p, QRect(x, 0, WALL, h + WALL), down=True)
        self.plank(p, QRect(x0 - WALL, h, width + 2 * WALL, WALL))
        if w.rule.values["peg"]:
            px, py, pr = w.rule.values["peg"]
            p.save()
            p.setClipRect(QRect(x0, 0, width, h))
            p.drawPixmap(QPointF(x0 + px - pr, PLOT_Y + py - pr), art("stone"))
            p.restore()

    @staticmethod
    def plank(p, box, down=False):
        p.fillRect(box, QColor(WOOD_DARK))
        p.fillRect(box.adjusted(1, 1, -1, -1), QColor(WOOD))
        p.fillRect(QRect(box.x() + 1, box.y() + 1, 1 if down else box.width() - 2, box.height() - 2 if down else 1), QColor(WOOD_LIGHT))
        for at in range(46, box.height() if down else box.width(), 58):       # 판자 이음매
            seam = QRect(box.x() + 1, box.y() + at, box.width() - 2, 1) if down else QRect(box.x() + at, box.y() + 1, 1, box.height() - 2)
            p.fillRect(seam, QColor(WOOD_DARK))

    def left(self):
        """지금 텃밭 안쪽 왼쪽 끝의 x"""
        w = self.view.world
        return PLOT_X + (B.W - (w.width if w else B.W)) / 2

    # ----- 입력 -----
    def mouseMoveEvent(self, e):
        self.view.aim_at(e.position().x() / self.k - self.left())

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.view.on_press(e.position().x() / self.k - self.left())
            e.accept()
            return
        super().mousePressEvent(e)

    mouseDoubleClickEvent = mousePressEvent         # 빠른 두 번째 클릭도 한 번의 누름

    def keyPressEvent(self, e):
        if not self.view.on_key(e.key(), True, e.isAutoRepeat()):
            super().keyPressEvent(e)

    def keyReleaseEvent(self, e):
        if not self.view.on_key(e.key(), False, e.isAutoRepeat()):
            super().keyReleaseEvent(e)

    def focusOutEvent(self, e):
        self.view.held.clear()
        super().focusOutEvent(e)

    # ----- 그리기 -----
    def paintEvent(self, e):
        v = self.view
        w = v.world
        if w is None:
            return
        p = QPainter(self)
        try:
            p.setRenderHint(QPainter.SmoothPixmapTransform, False)
            x0, k = self.left(), self.k
            if v.paused:
                p.scale(k, k)
                self.paint_pause(p)
                return
            p.drawPixmap(self.rect(), self.background(), self.background().rect())
            p.scale(k, k)
            self.paint_next(p)
            self.paint_line(p, x0, w)
            p.save()
            p.setClipRect(QRectF(x0, 0, w.width, PLOT_Y + B.H))
            if w.wind:
                self.paint_wind(p, x0, w)
            for _, x, y, angle, r, kind in w.balls():
                draw_ball(p, x0 + x, PLOT_Y + y, r, kind, round(angle / math.tau * TURNS) % TURNS, k)
            self.paint_mole(p, x0, w)
            p.restore()
            if w.state == "play":
                self.paint_aim(p, x0, w)
            self.paint_fx(p, x0)
            if w.state != "play":
                self.outlined(p, QRectF(x0, PLOT_Y + 90, w.width, 40), T.OVER_TEXT if w.state == "over" else T.LIMIT_TEXT,
                              QColor("#ffffff"), 14)
        finally:
            p.end()

    def paint_line(self, p, x0, w):
        """넘침 선. 걸친 작물이 있으면 붉게 깜빡임"""
        hot = w.danger > 0 and int(w.time * 6) % 2 == 0 or w.state == "over"
        p.setPen(QPen(QColor(MACRO_RED if hot else "#b98d52"), 4 if hot else 2, Qt.DashLine))
        p.drawLine(QPointF(x0, PLOT_Y), QPointF(x0 + w.width, PLOT_Y))

    def paint_aim(self, p, x0, w):
        """놓을 작물과 옅은 안내선. 아직 놓을 수 없는 동안은 흐리게"""
        x, r = w.clamp(self.view.aim), B.RADII[w.now]
        guide = QColor(WOOD_DARK)
        guide.setAlpha(90)
        p.setPen(QPen(guide, 2, Qt.DotLine))
        p.drawLine(QPointF(x0 + x, PLOT_Y), QPointF(x0 + x, PLOT_Y + w.space.floor(x, 0)))
        p.setOpacity(1.0 if w.ready else 0.45)
        draw_ball(p, x0 + x, PLOT_Y - r - DROP_GAP, r, w.now, 0, self.k)
        p.setOpacity(1.0)
        if w.wind:
            self.paint_arrow(p, x0, w)

    def paint_arrow(self, p, x0, w):
        """놓을 작물 옆에 지금 바람과 바뀔 때까지 남은 횟수. 바람이 부는 쪽에 두고, 벽에 막히면 반대쪽"""
        x, far = w.clamp(self.view.aim), B.RADII[w.now] + 24
        cx = x + w.wind * far if 20 <= x + w.wind * far <= w.width - 20 else x - w.wind * far
        cx, cy = round(x0 + cx), PLOT_Y - 30
        for color, grow in ((SHADE, 1), ("#ffffff", 0)):
            p.fillRect(QRect(cx - 12 - grow, cy - 1 - grow, 24 + 2 * grow, 3 + 2 * grow), QColor(color))
            for i in range(7):                                  # 화살촉: 끝에서 안으로 갈수록 두꺼움
                p.fillRect(QRect(cx + w.wind * (12 - i) - grow, cy - i - grow, 1 + 2 * grow, 2 * i + 1 + 2 * grow), QColor(color))
        self.outlined(p, QRectF(cx - 40, cy + 6, 80, 18), T.wind_text(w.wind_left), QColor("#ffd84a" if w.wind_left <= 1 else "#ffffff"), 11)

    def paint_wind(self, p, x0, w):
        """텃밭 안을 흐르는 바람 줄기 (작물 뒤)"""
        line, span = QColor("#ffffff"), w.width + 80
        line.setAlpha(150)
        for i in range(9):
            x = (i * 97 + self.view.gust * (1 + i % 3 * 0.25)) % span - 40
            p.fillRect(QRectF(x0 + x, PLOT_Y + 18 + i * 34, 18 + i % 3 * 8, 2), line)

    def paint_mole(self, p, x0, w):
        """두더지가 칠 자리의 들썩이는 흙과 남은 횟수, 친 뒤 잠깐 올라온 두더지 (작물 앞: 쌓여도 보이게)"""
        base = PLOT_Y + B.H
        if w.mole is not None:
            left = w.mole_left
            tall = 20 - 3 * left + round(2 * math.sin(w.time * (24 - 5 * left)))
            for dx in range(-MOUND_R, MOUND_R):
                h = round(tall * (1 - ((dx + 0.5) / MOUND_R) ** 2))
                p.fillRect(QRectF(round(x0 + w.mole) + dx, base - h, 1, h), QColor(DIRT))
                p.fillRect(QRectF(round(x0 + w.mole) + dx, base - h, 1, min(h, 2)), QColor(DIRT_EDGE))
            self.outlined(p, QRectF(x0 + w.mole - 40, base - tall - 20, 80, 18), T.mole_text(left),
                          QColor("#ffd84a" if left <= 1 else "#ffffff"), 11)
        if self.view.popped:
            x, age = self.view.popped
            up = min(1.0, age / 0.06, (MOLE_SECONDS - age) / 0.15)
            p.drawPixmap(QRectF(round(x0 + x) - 32, base - round(MOLE_UP * up), 64, 64), mole_art(), QRectF(0, 0, 32, 32))
            for i in range(-4, 5):                              # 튀는 흙: 가운데일수록 높이
                fly = (330 - 36 * abs(i)) * age - 450 * age * age
                if fly > 0:
                    size = 3 + i % 3
                    p.fillRect(QRectF(round(x0 + x + i * (7 + 70 * age)), base - round(fly), size, size),
                               QColor(DIRT_EDGE if i % 2 else DIRT))

    def paint_fx(self, p, x0):
        for x, y, r, text, chain, age in self.view.fx:
            if age < RING_SECONDS:
                t = age / RING_SECONDS
                ring = QColor("#fff6d8")
                ring.setAlphaF(1 - t)
                p.setPen(QPen(ring, 3))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(QPointF(x0 + x, PLOT_Y + y), r * (0.8 + 0.5 * t), r * (0.8 + 0.5 * t))
            p.setOpacity(min(1.0, (1 - age / POP_SECONDS) * 2))
            top = PLOT_Y + y - 14 - 24 * age / POP_SECONDS
            cx = min(max(x0 + x, 70), PLOT_X + B.W - 56)
            self.outlined(p, QRectF(cx - 80, top, 160, 24), text, QColor("#ffffff"), 11)
            if chain:
                self.outlined(p, QRectF(cx - 80, top - 22, 160, 24), chain, QColor("#ffd84a"), 13)
            p.setOpacity(1.0)

    def outlined(self, p, rect, text, color, pt):
        p.setFont(qfont(font_spec(self.view.font_id(), pt, "bold")))
        p.setPen(QColor(SHADE))
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1), (1, 1)):
            p.drawText(rect.translated(dx, dy), Qt.AlignCenter, text)
        p.setPen(color)
        p.drawText(rect, Qt.AlignCenter, text)

    def pause_text(self):
        """멈춤 안내 두 줄의 (위 끝, 첫 줄 높이, 둘째 줄 높이). 배율을 곱하기 전 값"""
        fid = self.view.font_id()
        bh = QFontMetrics(qfont(font_spec(fid, 14, "bold"))).height()
        sh = QFontMetrics(qfont(font_spec(fid, 10))).height()
        return (FIELD_H - bh - sh - 8) / 2, bh, sh

    def paint_pause(self, p):
        """멈춤 화면: 텃밭을 가리고(멈춰 놓고 궁리하지 못하게) 안내. 버튼은 마당 가운데(PauseButtons)"""
        c = skin_colors(self.view.skin_id())
        p.fillRect(QRect(0, 0, FIELD_W, FIELD_H), QColor(c["BG"]))
        big = qfont(font_spec(self.view.font_id(), 14, "bold"))
        small = qfont(font_spec(self.view.font_id(), 10))
        top, bh, sh = self.pause_text()
        p.setFont(big)
        p.setPen(QColor(c["TEXT"]))
        p.drawText(QRectF(0, top, FIELD_W, bh), Qt.AlignCenter, "멈췄어요")
        p.setFont(small)
        p.setPen(QColor(c["SUB"]))
        p.drawText(QRectF(0, top + bh + 8, FIELD_W, sh), Qt.AlignCenter, "여기를 누르면 계속해요")


class GardenView(QWidget):
    """또르르 텃밭 한 판의 화면. start() 로 시작, 끝나면 ended(점수, 횟수, 게임 시간 초)."""
    ended = Signal(int, dict, float)
    resized = Signal()          # [크게] / [작게] (창이 크기를 다시 맞춤)
    quit_asked = Signal()       # [‹ 나가기]·멈춤 화면의 [나가기] (창이 묻고 판을 버림)

    def __init__(self, ctl, rng, clock=time.monotonic):
        super().__init__()
        self.ctl = ctl
        self.rng = rng
        self.clock = clock
        self.today = lambda: kst_day(server_now())
        self.world = None
        self.best_score = None      # 이번 주 내 최고 (창이 start 전에 넣음, 모르면 None)
        self.running = False
        self.paused = False
        self.aim = B.W / 2          # 놓을 자리 (텃밭 안 x)
        self.held = set()           # 눌려 있는 ←/→
        self.fx = []                # 합쳐진 자리의 효과 [(x, y, 반지름, 점수 글, 연쇄 글, 지난 초)]
        self.trial = None           # 디버그 창에서 고른 밭 id (창이 start 전에 넣음, 보통은 None: 오늘의 밭)
        self.popped = None          # 올라온 두더지 (x, 지난 초)
        self.gust = 0.0             # 바람 줄기가 흐른 거리
        self.big = False
        self.to_bake = []           # 아직 미리 굽지 않은 (종류, 각도 번호)
        self.resumed = None         # 마당을 눌러 이어 한 때
        self.end_t = 0.0
        self.acc = 0.0
        self._last = None
        self.setObjectName("clear")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        top = clear(QWidget())
        tl = QHBoxLayout(top)
        tl.setContentsMargins(14, 2, 14, 6)
        tl.setSpacing(10)
        self.score_lbl = label("", "lhot")
        self.best_lbl = label("", "ltext", Qt.AlignRight | Qt.AlignVCenter)
        tl.addWidget(quit_button(self.quit_asked.emit))
        tl.addWidget(self.score_lbl, 1)
        tl.addWidget(self.best_lbl, 1)
        self.big_btn = button(NT.BIG_TEXT, "ghost", lambda _=False: self.toggle_big())
        tl.addWidget(self.big_btn)
        lay.addWidget(top)
        self.field = GardenField(self)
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

    # ----- 모양 -----
    def skin_id(self):
        return self.ctl.look_ids()[0]

    def font_id(self):
        return self.ctl.look_ids()[1]

    def apply_look(self):
        self.field.update()

    # ----- 크기 ([크게], 밤의 농장·낮의 들판과 같은 규칙) -----
    def can_big(self):
        """두 배로 키운 창이 지금 모니터의 작업 영역에 들어가는지"""
        win = self.window()
        area = win.screen().availableGeometry()
        extra = win.height() - self.field.height() if win is not self and win.isVisible() else 120
        return area.width() >= FIELD_W * 2 + BIG_MARGIN and area.height() >= FIELD_H * 2 + max(90, min(extra, 160))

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
        self.field.setFixedSize(FIELD_W * self.field.k, FIELD_H * self.field.k)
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

    def forget(self):
        """창을 닫음: 그림을 놓아 줌"""
        self.stop()
        self.world = self.field.back = None
        forget_art()

    # ----- 판 -----
    def start(self):
        self.set_big(self.ctl.switch(BIG_KEY) and self.can_big())
        rule = today(self.today())
        self.world = World(Rule(rule.day, self.trial) if self.trial else rule, self.rng)
        self.to_bake = [(kind, turn) for kind in reversed(range(len(ART))) for turn in reversed(range(TURNS))]     # 뒤에서 꺼내 작은 것부터
        self.aim = self.world.width / 2
        self.held.clear()
        self.fx = []
        self.popped = None
        self.end_t = self.acc = 0.0
        self.resumed = None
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
        self.held.clear()
        self.pause_btns.hide()
        self.timer.stop()
        self.limit.stop()
        sound.hold(self, False)

    def settled(self):
        """이미 끝나 마지막 모습만 보이는 중인지 (이때 나가거나 닫아도 점수는 보냄)"""
        return self.running and self.world is not None and self.world.state != "play"

    def finish(self):
        """판이 끝남 (넘침, 시간 상한, 110분)"""
        if not self.running:
            return
        w = self.world
        self.stop()
        self.ended.emit(int(w.score), w.counts(), float(w.time))

    def tick(self):
        now = self.clock()
        dt = 0.0 if self._last is None else now - self._last
        self._last = now
        self.advance(dt)
        self.bake_ahead()

    def bake_ahead(self):
        """도는 그림을 조금씩 미리 구움 (굴러가다 끊기지 않게)"""
        until = time.perf_counter() + BAKE_MS / 1000
        while self.to_bake and time.perf_counter() < until:
            kind, turn = self.to_bake.pop()
            baked(kind, B.RADII[kind], turn)

    def advance(self, dt):
        """dt초 보냄 (한 번에 B.MAX_FRAME 까지). 멈췄거나 판이 아니면 아무것도 안 함"""
        if not self.running or self.paused:
            return
        dt = max(0.0, min(B.MAX_FRAME, dt))
        w = self.world
        self.fx = [(*f[:5], f[5] + dt) for f in self.fx if f[5] + dt < POP_SECONDS]
        if self.popped:
            x, age = self.popped
            self.popped = (x, age + dt) if age + dt < MOLE_SECONDS else None
        self.gust += w.wind * WIND_SPEED * dt
        if w.state != "play":
            self.end_t += dt
            self.field.update()
            if self.end_t >= END_SECONDS:
                self.finish()
            return
        way = (Qt.Key_Right in self.held) - (Qt.Key_Left in self.held)
        if way:
            self.aim_at(w.clamp(w.clamp(self.aim) + way * MOVE_SPEED * dt))
        self.acc += dt
        while self.acc >= B.STEP - 1e-9 and w.state == "play":
            self.acc -= B.STEP
            self.take(w.step())
        self.update_labels()
        self.field.update()

    def take(self, events):
        """규칙이 알린 일 -> 효과"""
        for ev in events:
            if ev[0] == "merge":
                _, kind, x, y, points, chain = ev
                r = B.RADII[-1 if kind is None else kind]
                self.fx.append((x, y, r, f"+{points:,}", T.chain_text(chain), 0.0))
            elif ev[0] == "mole":
                self.popped = (ev[1], 0.0)
            elif ev[0] in ("over", "limit"):
                self.held.clear()
        sound.events(self, "garden", events)

    def update_labels(self):
        w = self.world
        self.score_lbl.setText(f"점수 {w.score:,}")
        text = T.best_line(w.score, self.best_score)
        self.best_lbl.setText(text)
        obj = "lgold" if text == T.NEW_BEST else "ltext"
        if self.best_lbl.objectName() != obj:
            self.best_lbl.setObjectName(obj)
            self.best_lbl.style().unpolish(self.best_lbl)
            self.best_lbl.style().polish(self.best_lbl)

    # ----- 멈춤 -----
    def pause(self):
        self.held.clear()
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

    # ----- 입력 -----
    def aim_at(self, x):
        """놓을 자리를 옮김. 텃밭 안으로 맞추는 것은 그릴 때와 놓을 때 그때 든 작물로 함
        (여기서 자르면 벽 옆에서 큰 작물 다음에 작은 것이 나왔을 때 안내선이 옛 자리에 남음)"""
        if self.running and not self.paused:
            self.aim = x
            self.field.update()

    def on_press(self, x):
        """마당을 누름: 멈춤이면 이어 하기만, 아니면 그 자리에 놓기"""
        if self.paused:
            self.resume()
            self.resumed = self.clock()
            return
        if self.resumed is not None and self.clock() - self.resumed < RESUME_GUARD:
            return
        self.focus_input()
        self.aim_at(x)
        self.drop()

    def drop(self):
        if self.running and not self.paused and self.world.drop(self.aim):
            self.field.update()

    def on_key(self, key, down, repeat):
        """마당이 받은 키. 이 게임이 쓰는 키면 True"""
        if key in (Qt.Key_Left, Qt.Key_Right):
            if down and self.running and not self.paused:
                self.held.add(key)
            elif not down and not repeat:
                self.held.discard(key)
            return True
        if key == Qt.Key_Escape and self.running and not self.settled():      # 멈춤 <-> 이어 하기 (두 번 눌러 창이 닫히며 판을 잃지 않게)
            if down and not repeat:
                self.resume() if self.paused else self.pause()
            return True
        if key == Qt.Key_Space:
            if down and not repeat:
                self.drop()
            return True
        return False
