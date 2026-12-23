"""쌀먹 Qt - 오락실 '두더지 잡기' 게임 화면 (WhackView). 규칙은 core/arcade/whack.py 의 Whack 이고,
여기서는 시간을 보내고(QTimer, 초당 ARCADE_FPS 번), 그리고, 마당을 누른 자리를 구멍 번호로 바꿔 넘기기만 합니다.

- 맨 위: [‹ 나가기](quit_asked, 창이 묻고 판을 버림, pause.py) · 점수 · 단계 · 콤보 줄. 가운데: 구멍 3x3 마당(WhackField, paintEvent 로 그림). 아래: 남은 시간 막대.
- 그림은 resources/arcade/whack/ 의 픽셀아트 시트를 정수배로 키워 최근접으로 그립니다(부드럽게 하지 않음).
  대상(두더지·병아리 32px)과 효과 픽셀은 SPRITE_SCALE(3)배, 구멍·풀밭(48px 기준으로 다시 그림, 이슈 #303)은 SCALE(2)배.
  구멍·풀밭·망치를 만든 방법은 docs/whack-art/, 스크립트는 scripts/art/whack/.
  그리는 순서: 풀밭 → 구멍 뒤 → 대상(구멍 앞 테두리 선에서 잘림) → 구멍 앞 테두리 → 효과 → 멈춤 덮개.
- 마당 안의 왼쪽 누름만 셉니다. 빠른 두 번째 클릭은 Qt 가 mouseDoubleClickEvent 로 보내므로 그것도 한 번의 누름입니다.
  누른 자리는 구멍 번호로만 바꿔 규칙에 넘기고, 어디에도 남기지 않습니다.
- 창이 포커스를 잃거나 최소화되면(창이 pause 를 부름) 또는 Esc 를 누르면 멈추고 마당을 가립니다. 마당을 누르면 이어 합니다
  (멈춘 동안의 누름은 이어 하기만 하고 세지 않음).
- 한 프레임의 시간은 MAX_DT(0.1초)를 넘지 않게 잘라, 잠깐 멈췄던 프레임에 대상이 한꺼번에 나오지 않게 합니다.
- 판이 끝나면 ended(점수, 센 수 dict, 게임 시간 초)를 보냅니다 (보석·서버는 창이 ctl.arcade 로)."""
import math
import time

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QFontMetrics, QPainter, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ssalmeok.core.arcade.whack import GAME_SECONDS, HOLES, Whack, combo_mult
from ssalmeok.paths import resource_path
from ssalmeok.ui import sound
from ssalmeok.ui.theme.consts import ARCADE_FPS, ARCADE_W, MACRO_RED
from ssalmeok.ui.theme.style import font_spec, qfont, skin_colors
from ssalmeok.ui.widgets.common import clear, label
from ssalmeok.ui.windows.arcade.pause import PauseButtons, quit_button

# 그림 시트: 이름 -> (프레임 너비, 높이, 프레임 수). 프레임은 가로로 이어 붙어 있음
SHEETS = {"mole": (32, 32, 3), "mole_gold": (32, 32, 3), "mole_helmet": (32, 32, 3), "chick": (32, 32, 3),
          "hole": (72, 36, 2), "hammer": (32, 32, 2), "grass": (48, 48, 4), "icon": (32, 32, 1)}
KIND_SHEET = {"mole": "mole", "gold": "mole_gold", "helmet": "mole_helmet", "chick": "chick"}

SCALE = 2               # 구멍·풀밭 그림을 키우는 배수 (정수배, 최근접)
SPRITE_SCALE = 3        # 대상(두더지·병아리) 그림과 효과 픽셀을 키우는 배수
FIELD_H = 400           # 마당 높이 (너비는 ARCADE_W)
COLS = 3                # 구멍 3x3
CELL_W = ARCADE_W / COLS
CELL_H = FIELD_H / (HOLES // COLS)
HOLE_W, HOLE_H = 72 * SCALE, 36 * SCALE     # 구멍 그림 크기 (144x72)
SPRITE = 32 * SPRITE_SCALE    # 대상 그림 크기 (96x96)
HOLE_BOTTOM = 8         # 칸 아래 끝과 구멍 그림 아래 끝 사이
LIP_ROW = 27            # 구멍 그림(원본 px)에서 대상이 잘리는 줄: 이 아래는 구멍 앞 테두리가 가리는 자리
HIT_PAD = 8             # 맞힐 수 있는 기둥(hit_rect)의 둘레 여유(px)
HAMMER_SCALE = 2        # 망치 커서는 2배
HAMMER_HOT = (10, 28)   # 망치 그림(원본 px)에서 커서가 가리키는 자리: 내려친 망치 머리 바로 아래
SWING_MS = 100          # 누른 뒤 내려친 망치를 보이는 시간

BLINK = 0.4             # 가만히 있는 대상의 프레임 0·1 을 바꾸는 간격(초)
HELMET_FLY = 0.2        # 헬멧이 벗겨질 때 튕겨 나가는 그림을 보이는 시간(초)
MAX_DT = 0.1            # 한 프레임에 보내는 가장 긴 시간(초)
POP_SECONDS = 0.8       # '+점수'·'-3초' 글자가 떠 있는 시간
SPARK_SECONDS = 0.3     # 별(잡음)·쇠 불꽃(헬멧) 시간
DUST_SECONDS = 0.35     # 헛방 흙먼지 시간
RED_SECONDS = 0.5       # 병아리를 때렸을 때 마당이 빨갛게 번쩍이는 시간
BAR_FLASH = 0.3         # 시간이 깎일 때 막대가 빨간 시간
BAR_H = 12              # 남은 시간 막대 높이
DUST_COLOR = "#c9a46a"  # 흙먼지
SHADE = "#1b1208"       # 마당 위 글자 테두리
SILVER = "#e8eef2"      # 헬멧 불꽃

_FRAMES = {}            # (이름, 배수) -> 키운 프레임 목록


TAP_SOUND = {"hit": "wh_hit", "helmet": "wh_helmet", "chick": "wh_chick"}     # 누른 결과 -> 효과음 (빈 곳은 소리 없음)


def frames(name, scale=SCALE):
    """시트 name 의 프레임들을 scale 배로 키운 QPixmap 목록 (처음 한 번만 읽음, 최근접). 파일이 없으면 빈 그림"""
    key = (name, scale)
    if key not in _FRAMES:
        w, h, n = SHEETS[name]
        sheet = QPixmap(resource_path(f"arcade/whack/{name}.png"))
        out = []
        for i in range(n):
            if sheet.isNull():
                out.append(QPixmap())
            else:
                out.append(sheet.copy(i * w, 0, w, h).scaled(w * scale, h * scale, Qt.IgnoreAspectRatio,
                                                             Qt.FastTransformation))
        _FRAMES[key] = out
    return _FRAMES[key]


def grass_index(cx, cy, n=4):
    """풀밭 타일 칸 (cx, cy)에 깔 타일 번호 (0 ~ n-1). 난수 없이 칸 좌표로만 정해 늘 같은 마당이고, 반복 무늬가 덜 보이게 섞음"""
    h = (cx * 374761393 + cy * 668265263) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    return (h ^ (h >> 16)) % n


def sprite_of(t, bare_at=None):
    """대상 t 를 그릴 (시트 이름, 프레임). 가만히는 BLINK 초마다 0·1, 맞으면 2.
    헬멧 두더지는 헬멧이 벗겨진 때(bare_at, 그때의 age)부터 HELMET_FLY 동안 튕겨 나가는 그림, 그 뒤로는 보통 두더지."""
    sheet = KIND_SHEET.get(t.kind, "mole")
    if t.kind == "helmet" and t.bare:
        if t.hit_at is None and bare_at is not None and t.age - bare_at < HELMET_FLY:
            return "mole_helmet", 2
        sheet = "mole"
    if t.hit_at is not None:
        return sheet, 2
    return sheet, int(t.age / BLINK) % 2


def combo_text(combo):
    """콤보 글자: 연속으로 잡은 수, 점수 배수가 붙으면 그 배수도 ('콤보 -' / '콤보 3' / '콤보 7 (×2)')"""
    if combo < 2:
        return "콤보 -"
    mult = combo_mult(combo)
    return f"콤보 {combo}" if mult == 1 else f"콤보 {combo} (×{mult})"


def time_text(left):
    """남은 시간 글자: 올림한 초 ('38초')"""
    return f"{max(0, math.ceil(left - 1e-9))}초"


class WhackField(QWidget):
    """구멍 3x3 마당. 그리기와 누른 자리 -> 구멍 번호만 하고, 규칙은 view.model (Whack)에 있습니다."""
    pressed = Signal(QPoint)

    def __init__(self, view):
        super().__init__()
        self.view = view
        self.setObjectName("clear")
        self.setFixedSize(ARCADE_W, FIELD_H)
        self.setFocusPolicy(Qt.ClickFocus)          # Esc 가 창(멈춤)으로 가도록 키보드를 받아 둠
        self._bg = None
        ham = frames("hammer", HAMMER_SCALE)
        hx, hy = HAMMER_HOT[0] * HAMMER_SCALE, HAMMER_HOT[1] * HAMMER_SCALE
        self.cursors = [QCursor(pm, hx, hy) if not pm.isNull() else QCursor(Qt.PointingHandCursor) for pm in ham]
        self.setCursor(self.cursors[0])
        self.swing_timer = QTimer(self)
        self.swing_timer.setSingleShot(True)
        self.swing_timer.setInterval(SWING_MS)
        self.swing_timer.timeout.connect(lambda: self.setCursor(self.cursors[0]))

    # ----- 자리 -----
    @staticmethod
    def hole_rect(i):
        """구멍 i(0~8, 왼쪽 위부터 가로로)의 구멍 그림 사각형. 칸 가운데 아래쪽"""
        col, row = i % COLS, i // COLS
        x = round(col * CELL_W + (CELL_W - HOLE_W) / 2)
        y = round((row + 1) * CELL_H) - HOLE_BOTTOM - HOLE_H
        return QRect(x, y, HOLE_W, HOLE_H)

    def hole_center(self, i):
        return self.hole_rect(i).center()

    @classmethod
    def lip_y(cls, i):
        """구멍 i 에서 대상 그림이 잘리는 y (구멍 앞 테두리 뒤)"""
        return cls.hole_rect(i).top() + LIP_ROW * SCALE

    @classmethod
    def hit_rect(cls, i):
        """구멍 i 에서 맞힐 수 있는 자리: 다 올라온 그림의 머리 위(잘리는 줄 - SPRITE)부터 구멍 그림 바닥까지의 세로 기둥,
        가로는 그림 너비(+HIT_PAD). 대상이 아직 덜 올라왔어도(올라오는 중) 이 기둥 어디를 눌러도 맞습니다.
        이웃 구멍과 겹치지 않게 그 구멍의 칸(CELL_W x CELL_H) 안으로 자릅니다."""
        r = cls.hole_rect(i)
        left = r.left() + (HOLE_W - SPRITE) / 2
        top = cls.lip_y(i) - SPRITE
        box = QRectF(left, top, SPRITE, r.bottom() + 1 - top).adjusted(-HIT_PAD, -HIT_PAD, HIT_PAD, HIT_PAD)
        col, row = i % COLS, i // COLS
        return box.intersected(QRectF(col * CELL_W, row * CELL_H, CELL_W, CELL_H))

    def hole_at(self, pos):
        """pos 가 맞힐 수 있는 대상이 있는 구멍의 판정 기둥(hit_rect) 안이면 그 구멍 번호, 아니면 None (멈춘 동안은 늘 None)"""
        v = self.view
        if v.model is None or not v.running or v.paused:
            return None
        p = QPointF(pos)
        for t in v.model.targets:
            if 0 <= t.hole < HOLES and t.hittable() and self.hit_rect(t.hole).contains(p):
                return t.hole
        return None

    # ----- 누름 -----
    def swing(self):
        """망치를 내려친 그림으로 잠깐 바꿈"""
        self.setCursor(self.cursors[-1])
        self.swing_timer.start()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.swing()
            self.pressed.emit(e.position().toPoint())
            e.accept()
            return
        super().mousePressEvent(e)

    def mouseDoubleClickEvent(self, e):
        """빠른 두 번째 클릭: 이것도 한 번의 누름 (super 는 mousePressEvent 를 또 불러 두 번 세므로 부르지 않음)"""
        if e.button() == Qt.LeftButton:
            self.swing()
            self.pressed.emit(e.position().toPoint())
            e.accept()
            return
        super().mouseDoubleClickEvent(e)

    # ----- 그리기 -----
    def background(self):
        """풀밭 타일과 구멍 뒤 (바뀌지 않으므로 한 번만 그려 둠)"""
        if self._bg is None:
            bg = QPixmap(ARCADE_W, FIELD_H)
            bg.fill(QColor("#6f9a4a"))
            p = QPainter(bg)
            try:
                p.setRenderHint(QPainter.SmoothPixmapTransform, False)
                tiles = frames("grass")
                if not tiles[0].isNull():
                    tw, th = tiles[0].width(), tiles[0].height()
                    for cy, y in enumerate(range(0, FIELD_H, th)):
                        for cx, x in enumerate(range(0, ARCADE_W, tw)):
                            p.drawPixmap(x, y, tiles[grass_index(cx, cy, len(tiles))])
                back = frames("hole")[0]
                for i in range(HOLES):
                    p.drawPixmap(self.hole_rect(i).topLeft(), back)
            finally:
                p.end()
            self._bg = bg
        return self._bg

    def paintEvent(self, e):
        v = self.view
        p = QPainter(self)
        try:
            p.setRenderHint(QPainter.SmoothPixmapTransform, False)
            p.drawPixmap(0, 0, self.background())
            m = v.model
            if m is not None and not v.paused:
                self.paint_targets(p, m)
            front = frames("hole")[1]
            for i in range(HOLES):
                p.drawPixmap(self.hole_rect(i).topLeft(), front)
            if v.paused:
                self.paint_pause(p)
                return
            if v.red_left > 0:
                red = QColor(MACRO_RED)
                red.setAlpha(int(130 * v.red_left / RED_SECONDS))
                p.fillRect(0, 0, ARCADE_W, FIELD_H, red)
            self.paint_fx(p)
        finally:
            p.end()

    def paint_targets(self, p, m):
        for t in m.targets:
            if not 0 <= t.hole < HOLES:
                continue
            h = round(t.height() * SPRITE)
            if h <= 0:
                continue
            name, f = sprite_of(t, self.view.bare_at.get(id(t)))
            pm = frames(name, SPRITE_SCALE)[f]
            x = self.hole_rect(t.hole).left() + (HOLE_W - SPRITE) // 2
            bottom = self.lip_y(t.hole)
            p.save()
            p.setClipRect(QRect(x, 0, SPRITE, bottom))      # 구멍 속(잘리는 줄 아래)은 안 보임
            p.drawPixmap(x, bottom - h, pm)
            p.restore()

    def text_font(self, pt=14):
        return qfont(font_spec(self.view.font_id(), pt, "bold"))

    @staticmethod
    def outlined(p, rect, text, color):
        """테두리 있는 글자 (풀밭 위에서도 읽히게)"""
        p.setPen(QColor(SHADE))
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1), (1, 1)):
            p.drawText(rect.translated(dx, dy), Qt.AlignCenter, text)
        p.setPen(color)
        p.drawText(rect, Qt.AlignCenter, text)

    def paint_fx(self, p):
        c = skin_colors(self.view.skin_id())
        f = self.text_font()
        p.setFont(f)
        th = QFontMetrics(f).height()
        for kind, x, y, text, left, total in self.view.fx:
            t = 1.0 - left / total                  # 0 -> 1 로 진행
            alpha = max(0.0, min(1.0, left / total * 1.6))
            if kind == "dust":                      # 흙먼지: 테두리 있는 픽셀 덩어리가 둘레로 퍼지며 사라짐
                dark, col = QColor(SHADE), QColor(DUST_COLOR)
                dark.setAlphaF(alpha * 0.7)
                col.setAlphaF(alpha)
                for k in range(8):
                    a = k * math.pi / 4 + 0.3
                    r = 8 + 22 * t
                    s = (3 if k % 2 else 2) * SPRITE_SCALE
                    px, py = round(x + math.cos(a) * r - s / 2), round(y + math.sin(a) * r * 0.6 - 8 * t - s / 2)
                    p.fillRect(px - 1, py - 1, s + 2, s + 2, dark)
                    p.fillRect(px, py, s, s, col)
                continue
            if kind in ("pop", "spark"):
                col = QColor(c["GOLD"] if kind == "pop" else SILVER)
                col.setAlphaF(alpha)
                for k in range(5):                  # 픽셀 별(+ 모양)이 둘레로 튐
                    a = -math.pi / 2 + k * 2 * math.pi / 5
                    r = 14 + 30 * t
                    px, py = round(x + math.cos(a) * r), round(y + 20 + math.sin(a) * r * 0.8)
                    u = SPRITE_SCALE
                    p.fillRect(px - u // 2, py - u * 3 // 2, u, u * 3, col)
                    p.fillRect(px - u * 3 // 2, py - u // 2, u * 3, u, col)
            if text:
                col = QColor(c["GOLD"] if kind == "pop" else MACRO_RED)
                p.setOpacity(alpha)
                rise = t * 26
                self.outlined(p, QRectF(x - 80, y - rise - th / 2, 160, th), text, col)
                p.setOpacity(1.0)

    def paint_pause(self, p):
        """멈춤 화면: 마당 전체를 바탕색으로 덮어 대상을 가리고 가운데 안내"""
        c = skin_colors(self.view.skin_id())
        w, h = self.width(), self.height()
        p.fillRect(0, 0, w, h, QColor(c["BG"]))
        big = qfont(font_spec(self.view.font_id(), 14, "bold"))
        small = qfont(font_spec(self.view.font_id(), 10))
        bh, sh = QFontMetrics(big).height(), QFontMetrics(small).height()
        top = (h - bh - sh - 8) / 2
        p.setFont(big)
        p.setPen(QColor(c["TEXT"]))
        p.drawText(QRectF(0, top, w, bh), Qt.AlignCenter, "멈췄어요")
        p.setFont(small)
        p.setPen(QColor(c["SUB"]))
        p.drawText(QRectF(0, top + bh + 8, w, sh), Qt.AlignCenter, "여기를 누르면 계속해요")


class TimeBar(QWidget):
    """남은 시간 막대 (value 0~1). 시간이 깎이면 BAR_FLASH 동안 빨갛게"""

    def __init__(self, view):
        super().__init__()
        self.view = view
        self.setObjectName("clear")
        self.setFixedHeight(BAR_H)
        self.value = 1.0
        self.flash_left = 0.0

    def set_value(self, value):
        value = max(0.0, min(1.0, value))
        if value != self.value:
            self.value = value
            self.update()

    def flash(self):
        self.flash_left = BAR_FLASH
        self.update()

    def paintEvent(self, e):
        c = skin_colors(self.view.skin_id())
        p = QPainter(self)
        try:
            p.setRenderHint(QPainter.Antialiasing)
            r = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
            p.setPen(QColor(c["LINE"]))
            p.setBrush(QColor(c["PANEL"]))
            p.drawRoundedRect(r, BAR_H / 2, BAR_H / 2)
            if self.value > 0:
                fill = QRectF(r.x() + 2, r.y() + 2, max(r.height() - 4, (r.width() - 4) * self.value), r.height() - 4)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(MACRO_RED if self.flash_left > 0 else c["HOT"]))
                p.drawRoundedRect(fill, fill.height() / 2, fill.height() / 2)
        finally:
            p.end()


class WhackView(QWidget):
    """두더지 잡기 한 판의 화면. start() 로 시작, 끝나면 ended(점수, 센 수, 게임 시간 초)."""
    ended = Signal(int, dict, float)
    quit_asked = Signal()       # [‹ 나가기]·멈춤 화면의 [나가기] (창이 묻고 판을 버림)

    def __init__(self, ctl, rng, clock=time.monotonic):
        super().__init__()
        self.ctl = ctl
        self.rng = rng
        self.clock = clock
        self.model = None
        self.paused = False
        self.running = False
        self.fx = []                # 효과 [(종류 pop/spark/text/dust, x, y, 글, 남은 초, 전체 초)]
        self.red_left = 0.0         # 마당이 빨갛게 번쩍일 남은 초 (병아리를 때림)
        self.bare_at = {}           # id(헬멧 두더지) -> 헬멧이 벗겨진 때의 age (튕겨 나가는 그림)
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
        self.stage_lbl = label("", "ltext", Qt.AlignCenter)
        self.combo_lbl = label("", "ltext", Qt.AlignRight | Qt.AlignVCenter)
        tl.addWidget(quit_button(self.quit_asked.emit))
        tl.addWidget(self.score_lbl, 1)
        tl.addWidget(self.stage_lbl, 1)
        tl.addWidget(self.combo_lbl, 1)
        lay.addWidget(top)
        self.field = WhackField(self)
        self.pause_btns = PauseButtons(self.field, self.resume, self.quit_asked.emit, FIELD_H)
        self.field.pressed.connect(self.on_press)
        lay.addWidget(self.field)
        bottom = clear(QWidget())
        bl = QHBoxLayout(bottom)
        bl.setContentsMargins(14, 10, 14, 12)
        bl.setSpacing(10)
        self.bar = TimeBar(self)
        bl.addWidget(self.bar, 1, Qt.AlignVCenter)
        self.time_lbl = label(time_text(GAME_SECONDS), "ltext", Qt.AlignRight | Qt.AlignVCenter)
        bl.addWidget(self.time_lbl)
        lay.addWidget(bottom)
        self.timer = QTimer(self)
        self.timer.setInterval(max(1, 1000 // ARCADE_FPS))
        self.timer.timeout.connect(self.tick)
        self.apply_look()

    # ----- 모양 -----
    def skin_id(self):
        return self.ctl.look_ids()[0]

    def font_id(self):
        return self.ctl.look_ids()[1]

    def apply_look(self):
        """남은 시간 글자가 바뀌어도('9초' <-> '60초') 막대 길이가 흔들리지 않게 가장 넓은 글자 너비로 맞춤"""
        text = self.time_lbl.text()
        self.time_lbl.setMinimumWidth(0)
        self.time_lbl.ensurePolished()
        self.time_lbl.setText(time_text(GAME_SECONDS))
        self.time_lbl.setMinimumWidth(self.time_lbl.sizeHint().width())
        self.time_lbl.setText(text)
        self.field.update()
        self.bar.update()

    # ----- 판 -----
    def start(self):
        self.model = Whack(self.rng)
        self.fx = []
        self.red_left = 0.0
        self.bare_at = {}
        self.bar.flash_left = 0.0
        self.paused = False
        self.running = True
        self.apply_look()
        self.update_labels()
        self._last = self.clock()
        self.timer.start()
        self.focus_input()
        self.field.update()

    def focus_input(self):
        """판을 시작할 때 키보드를 받을 곳 (마당: Esc 로 멈춤)"""
        self.field.setFocus()

    def stop(self):
        """판을 그만둠 (끝 알림 없이)"""
        self.running = False
        self.paused = False
        self.pause_btns.hide()
        self.timer.stop()
        sound.hold(self, False)

    def tick(self):
        now = self.clock()
        dt = 0.0 if self._last is None else now - self._last
        self._last = now
        self.advance(dt)

    def advance(self, dt):
        """dt초 보냄 (한 번에 MAX_DT 까지: 규칙은 그 사이에 나올 대상을 한 번에 모두 내므로). 멈췄거나 판이 아니면 아무것도 안 함"""
        if not self.running or self.paused or self.model is None:
            return
        dt = max(0.0, min(MAX_DT, dt))
        m = self.model
        m.step(dt)
        self.fx = [(k, x, y, t, left - dt, total) for k, x, y, t, left, total in self.fx if left - dt > 0]
        self.red_left = max(0.0, self.red_left - dt)
        self.bar.flash_left = max(0.0, self.bar.flash_left - dt)
        live = {id(t) for t in m.targets}
        self.bare_at = {k: a for k, a in self.bare_at.items() if k in live}
        self.update_labels()
        self.field.update()
        if m.over:
            self.finish()

    def finish(self):
        m = self.model
        self.stop()
        sound.sfx(self, "over")
        self.field.update()
        self.ended.emit(int(m.score), dict(m.counts()), float(m.elapsed))

    def update_labels(self):
        m = self.model
        if m is None:
            return
        self.score_lbl.setText(f"점수 {m.score:,}")
        self.stage_lbl.setText(f"단계 {m.stage}")
        self.combo_lbl.setText(combo_text(m.combo))
        obj = "lgold" if combo_mult(m.combo) > 1 else "ltext"     # 점수 배수가 붙으면 금색
        if self.combo_lbl.objectName() != obj:
            self.combo_lbl.setObjectName(obj)
            self.combo_lbl.style().unpolish(self.combo_lbl)
            self.combo_lbl.style().polish(self.combo_lbl)
        self.time_lbl.setText(time_text(m.time_left))
        self.bar.set_value(m.time_left / GAME_SECONDS)
        self.bar.update()

    # ----- 멈춤 -----
    def pause(self):
        if not self.running or self.paused:
            return
        self.paused = True
        self.timer.stop()
        sound.sfx(self, "pause")
        sound.hold(self, True)
        self.pause_btns.show_at_center()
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

    # ----- 누름 -----
    def on_press(self, pos):
        """마당을 누름: 멈춤이면 이어 하기만, 아니면 누른 구멍을 규칙에 넘기고 결과에 따라 효과"""
        if not self.running or self.model is None:
            return
        if self.paused:
            self.resume()
            return
        self.focus_input()
        m = self.model
        hole = self.field.hole_at(pos)
        target = next((t for t in m.targets if t.hole == hole and t.hittable()), None) if hole is not None else None
        mult = combo_mult(m.combo)
        tap = m.tap(hole)
        if tap.kind in TAP_SOUND:
            sound.sfx(self, TAP_SOUND[tap.kind])
        if combo_mult(m.combo) > mult:
            sound.sfx(self, "wh_combo")             # 점수 배수가 오름
        if target is not None:
            r = self.field.hole_rect(target.hole)
            x, y = r.center().x(), self.field.lip_y(target.hole) - SPRITE + 6
        else:
            x, y = pos.x(), pos.y()
        if tap.kind == "hit":
            self.fx.append(("pop", x, y, f"+{tap.points:,}", POP_SECONDS, POP_SECONDS))
        elif tap.kind == "helmet":
            self.bare_at[id(target)] = target.age
            self.fx.append(("spark", x, y, "", SPARK_SECONDS, SPARK_SECONDS))
        elif tap.kind == "chick":
            self.red_left = RED_SECONDS
            self.fx.append(("text", x, y, f"-{tap.penalty:g}초", POP_SECONDS, POP_SECONDS))
            self.bar.flash()
        else:
            self.fx.append(("dust", x, y, "", DUST_SECONDS, DUST_SECONDS))
            if tap.penalty:
                self.bar.flash()
        self.update_labels()
        self.field.update()
        if m.over:
            self.finish()
