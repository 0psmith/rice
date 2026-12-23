"""쌀먹 Qt - 오락실 '단어 소나기' 게임 화면 (WordRainView). 규칙은 core/arcade/word_rain.py 의 WordRain 이고,
여기서는 시간을 보내고(QTimer, 초당 ARCADE_FPS 번), 그리고, 입력 칸의 글을 넘기기만 합니다.

- 맨 위: [‹ 나가기](quit_asked, 창이 묻고 판을 버림, pause.py) · 점수 · 단계 · 체력 줄. 가운데: 단어가 떨어지는 마당(WordRainField, paintEvent 로 그림, 맨 아래가 논). 아래: 입력 칸.
- 마당은 비 오는 논 그림입니다(이슈 #302, 설계 docs/plans/2026-12-23-단어-소나기-그림.md, 그림 resources/arcade/word_rain/).
  스킨 색은 따르지 않고, 단어 글자만 설정 글꼴을 씁니다. 단계가 오르면 날씨가 이슬비 -> 비 -> 천둥으로 바뀌고(view/word_rain.py),
  논의 모 10포기가 체력이라 단어가 논에 닿으면 가장 가까운 모가 쓰러집니다. 그림 파일이 없으면 그 층만 빼고 그립니다.
- Enter 나 Space 를 누르면 한글 조합 중인 글자를 먼저 확정하고(QInputMethod.commit, 그래도 남으면 with_preedit) 비교합니다.
  입력 칸의 글자는 비교한 뒤 바로 지우고, 어디에도 적지 않습니다(로그·저장 없음).
- 창이 포커스를 잃거나 최소화되면(창이 pause 를 부름) 멈춤 화면을 보이고, 마당을 누르거나 입력 칸에서 키를 치면 이어 합니다.
  멈춤 화면은 단어를 가려서 멈춘 동안 단어를 미리 볼 수 없습니다.
- 한 프레임의 시간은 MAX_DT(0.1초)를 넘지 않게 잘라, 잠깐 멈췄던 프레임에 단어가 한꺼번에 건너뛰지 않게 합니다.
- 판이 끝나면 ended(점수, 센 수 dict, 게임 시간 초)를 보냅니다 (보석·서버는 창이 ctl.arcade 로)."""
import random
import time

from PySide6.QtCore import QEvent, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetrics, QGuiApplication, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from ssalmeok.core.arcade.word_rain import HP, ICE_FACTOR, ICE_SECONDS, WordRain
from ssalmeok.paths import resource_path
from ssalmeok.ui import sound
from ssalmeok.ui.theme.consts import ARCADE_FPS, ARCADE_W, MACRO_RED
from ssalmeok.ui.theme.style import font_css, font_spec, qfont
from ssalmeok.ui.widgets.common import clear, label
from ssalmeok.ui.windows.arcade.pause import PauseButtons, quit_button
from ssalmeok.view import word_rain as V

FIELD_H = 400           # 단어가 떨어지는 마당 높이 (너비는 ARCADE_W)
GROUND_H = 30           # 맨 아래 논 높이 (단어가 여기에 닿으면 체력이 줄어듦)
PILL_PAD_X, PILL_PAD_Y = 9, 3   # 단어 둘레 바탕 여백
WORD_PT = 13            # 떨어지는 단어 글자 크기 (글꼴 크기 규칙은 font_spec)
MAX_DT = 0.1            # 한 프레임에 보내는 가장 긴 시간(초)
POP_SECONDS = 0.8       # 맞힌 단어 자리에 '+점수'가 떠 있는 시간
HIT_SECONDS = 0.5       # 단어가 논에 닿았을 때 논이 빨갛게 번쩍이는 시간
BURST_SECONDS = 0.4     # 맞힌 단어 물방울 터짐
SPLASH_SECONDS = 0.45   # 논에 닿은 물보라
RIPPLE_SECONDS = 0.4    # 빗방울 물결
CLOUD_SPEED = 6.0       # 구름이 흐르는 빠르기 (px/초)
FROST_MAX = 0.75        # 서리가 가장 진할 때의 불투명도

# 그림 시트: 이름 -> (프레임 너비, 높이, 가로 칸 수, 세로 줄 수). 프레임 번호는 줄 순서 (줄 * 칸 수 + 칸)
SHEETS = {
    "sky": (480, 220, 3, 1), "clouds": (960, 120, 1, 3), "scene": (480, 370, 1, 1), "paddy": (480, 30, 1, 2),
    "ripple": (16, 8, 5, 1), "bolt": (64, 200, 3, 1), "bubble": (24, 24, 3, 1), "bubble_tip": (12, 8, 3, 1),
    "burst": (48, 48, 6, 3), "splash": (48, 48, 6, 1), "frost": (480, 370, 1, 1),
    "seedling": (32, 32, 4, 1), "frog": (48, 48, 5, 1),
}
KIND_ROW = {"normal": 0, "gold": 1, "ice": 2}       # 단어 종류 -> 상자·꼭지·터짐 줄
BASE_COLOR = "#3a4760"                               # 그림이 없을 때 바탕
WORD_INK = {"normal": "#191c2c", "gold": "#6e2c2a", "ice": "#262b3d"}
TYPED_INK = "#c4573d"                                # 친 만큼 강조
RAIN_INK = ("#d4e0ec", "#b6c6da", "#97aac4")         # 날씨마다 비 줄기 색
SHADE_INK = "#191c2c"                                # 날씨 어둠·멈춤 화면·글자 그림자
LIGHT_INK = "#eef1f7"
POP_INK = "#fbef9f"
ICE_INK = "#d4eefc"
_SHEETS = {}            # 이름 -> 프레임 QPixmap 목록 (처음 한 번 읽음)


def frames(name):
    """시트 name 의 프레임 목록. 파일이 없으면 빈 QPixmap 들 (그 층을 빼고 그림)"""
    if name not in _SHEETS:
        w, h, cols, rows = SHEETS[name]
        sheet = QPixmap(resource_path(f"arcade/word_rain/{name}.png"))
        _SHEETS[name] = [QPixmap() if sheet.isNull() else sheet.copy(c * w, r * h, w, h)
                         for r in range(rows) for c in range(cols)]
    return _SHEETS[name]


def frame(name, i=0):
    fs = frames(name)
    return fs[max(0, min(len(fs) - 1, i))]


def anim(age, seconds, n):
    """나이 age(초)인 n 장짜리 이펙트의 프레임 번호"""
    return max(0, min(n - 1, int(age / seconds * n)))


def with_preedit(text, cursor, preedit):
    """입력 칸 글(text)의 cursor 자리에 아직 조합 중인 글자(preedit)를 넣은 글. 조합 중인 글자가 없으면 text 그대로.
    Enter·Space 를 누를 때 입력기가 조합을 확정하지 못했어도 화면에 보이던 그대로 비교하려고 씁니다."""
    if not preedit:
        return text
    cursor = max(0, min(len(text), int(cursor)))
    return text[:cursor] + preedit + text[cursor:]


def draw_bubble(p, r, row):
    """단어 상자: 24px 물방울 그림을 9칸으로 잘라 r 에 맞춰 그림 (모서리 8px 은 그대로). 그림이 없으면 둥근 사각형"""
    pm = frame("bubble", row)
    x, y, w, h = int(r.x()), int(r.y()), int(round(r.width())), int(round(r.height()))
    if pm.isNull():
        p.setPen(QPen(QColor(SHADE_INK), 1))
        p.setBrush(QColor("#d6f0e8"))
        p.drawRoundedRect(QRectF(x, y, w, h), 8, 8)
        return
    k, s = 8, 24
    m = s - 2 * k
    cols = ((x, k, 0), (x + k, w - 2 * k, k), (x + w - k, k, s - k))
    rows = ((y, k, 0), (y + k, h - 2 * k, k), (y + h - k, k, s - k))
    for dy, dh, sy in rows:
        for dx, dw, sx in cols:
            if dw > 0 and dh > 0:
                p.drawPixmap(QRect(dx, dy, dw, dh), pm, QRect(sx, sy, k if sx != k else m, k if sy != k else m))


def shadow_text(p, x, y, text, ink):
    """글자 아래·오른쪽에 1px 그림자를 두고 씀 (풍경 위에서도 읽히게)"""
    p.setPen(QColor(SHADE_INK))
    p.drawText(QPointF(x + 1, y + 1), text)
    p.setPen(QColor(ink))
    p.drawText(QPointF(x, y), text)


class WordRainField(QWidget):
    """단어가 떨어지는 마당. 그리기만 하고 규칙은 view.model (WordRain), 날씨·모·개구리 상태는 view 에 있습니다."""
    clicked = Signal()

    def __init__(self, view):
        super().__init__()
        self.view = view
        self.setObjectName("clear")
        self.setFixedSize(ARCADE_W, FIELD_H)
        self.setCursor(Qt.IBeamCursor)

    def floor_y(self):
        return FIELD_H - GROUND_H

    def word_font(self):
        return qfont(font_spec(self.view.font_id(), WORD_PT, "bold"))

    def pill_h(self):
        return QFontMetrics(self.word_font()).height() + 2 * PILL_PAD_Y

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit()
            e.accept()
            return
        super().mousePressEvent(e)

    def paintEvent(self, e):
        v = self.view
        p = QPainter(self)
        try:
            w, h, floor = self.width(), self.height(), self.floor_y()
            p.fillRect(0, 0, w, h, QColor(BASE_COLOR))
            m = v.model
            self.paint_sky(p, w, floor)
            if m is not None and m.ice_left > 0:            # 얼음 동안 마당이 푸르스름하게
                ice = QColor(ICE_INK)
                ice.setAlpha(34)
                p.fillRect(0, 0, w, floor, ice)
            self.paint_ground(p, w, floor)
            self.paint_rain(p)
            if v.paused:
                self.paint_pause(p, w, h)
                return
            if m is None:
                return
            self.paint_frost(p, m)                          # 서리는 단어 아래 (막 나온 단어를 가리지 않게)
            self.paint_words(p, m)
            self.paint_fx(p)
            self.paint_pops(p)
            self.paint_ice_left(p, w, m)
            if v.flash_left > 0:                            # 번개 번쩍임
                white = QColor("#ffffff")
                white.setAlpha(int(150 * v.flash_left / V.FLASH_SECONDS))
                p.fillRect(0, 0, w, h, white)
        finally:
            p.end()

    def paint_sky(self, p, w, floor):
        """하늘·구름(날씨가 바뀔 때 섞음) -> 번개 -> 풍경 -> 날씨 어둠"""
        v = self.view
        lo, hi, a = V.weather_mix(v.prev_weather, v.weather, v.weather_since)
        scroll = int(v.anim * CLOUD_SPEED) % 960
        for wt, op in ((lo, 1.0), (hi, a)) if lo != hi else ((hi, 1.0),):
            p.setOpacity(op)
            p.drawPixmap(0, 0, frame("sky", wt))
            cl = frame("clouds", wt)
            p.drawPixmap(-scroll, 4, cl)
            p.drawPixmap(960 - scroll, 4, cl)
        p.setOpacity(1.0)
        if v.bolt is not None:
            bx, age = v.bolt
            p.drawPixmap(int(bx) - 32, 0, frame("bolt", anim(age, 0.3, 3)))
        p.drawPixmap(0, 0, frame("scene"))
        shade = V.SCENE_SHADE[lo] + (V.SCENE_SHADE[hi] - V.SCENE_SHADE[lo]) * a
        if shade > 0:
            c = QColor(SHADE_INK)
            c.setAlpha(int(shade))
            p.fillRect(0, 0, w, floor, c)

    def paint_ground(self, p, w, floor):
        """맨 아래 논물·흙둑 -> 빗방울 물결 -> 모 10포기 -> 개구리. 단어가 닿으면 논이 잠깐 빨갛게"""
        v = self.view
        pad = frame("paddy", int(v.anim * 2) % 2)
        if pad.isNull():
            p.fillRect(0, floor, w, GROUND_H, QColor("#2a4f55"))
        else:
            p.drawPixmap(0, floor, pad)
        for x, y, age in v.ripples:
            p.drawPixmap(int(x) - 8, int(y) - 4, frame("ripple", anim(age, RIPPLE_SECONDS, 5)))
        for i in range(V.SEEDLINGS):
            f = V.seedling_frame(i, v.anim, v.bend[i], v.fallen[i] and v.bend[i] <= 0)
            p.drawPixmap(V.seedling_x(i) - 16, V.SEED_BASE - 30, frame("seedling", f))
        ice = v.model is not None and v.model.ice_left > 0
        p.drawPixmap(V.FROG_X - 24, V.FROG_BASE - 46, frame("frog", V.frog_frame(v.anim, v.mood, v.mood_left, ice)))
        if v.hit_left > 0:
            red = QColor(MACRO_RED)
            red.setAlpha(int(110 * v.hit_left / HIT_SECONDS))
            p.fillRect(0, floor, w, GROUND_H, red)

    def paint_rain(self, p):
        v = self.view
        p.setPen(QPen(QColor(RAIN_INK[v.weather]), 1))
        lines = [(QPointF(x, y), QPointF(x - ln * 0.25, y + ln)) for x, y, _sp, ln in v.rain]
        for a, b in lines:
            p.drawLine(a, b)

    def paint_words(self, p, m):
        f = self.word_font()
        fm = QFontMetrics(f)
        p.setFont(f)
        typed = self.view.typed()
        for d in m.drops:
            r = self.view.word_rect(d, fm)
            row = KIND_ROW.get(d.kind, 0)
            draw_bubble(p, r, row)
            tip = frame("bubble_tip", row)
            p.drawPixmap(int(r.center().x()) - 6, int(r.y()) - 7, tip)
            x = r.x() + PILL_PAD_X
            y = r.y() + PILL_PAD_Y + fm.ascent()
            ink = QColor(WORD_INK.get(d.kind, WORD_INK["normal"]))
            if typed and d.word.startswith(typed):          # 친 만큼 강조 (입력 칸의 글은 그리기에만 쓰고 남기지 않음)
                p.setPen(QColor(TYPED_INK))
                p.drawText(QPointF(x, y), typed)
                x += fm.horizontalAdvance(typed)
                rest = d.word[len(typed):]
            else:
                rest = d.word
            p.setPen(ink)
            p.drawText(QPointF(x, y), rest)

    def paint_fx(self, p):
        v = self.view
        for x, age in v.splashes:
            p.drawPixmap(int(x) - 24, self.floor_y() + 6 - 48, frame("splash", anim(age, SPLASH_SECONDS, 6)))
        for x, y, row, age in v.bursts:
            p.drawPixmap(int(x) - 24, int(y) - 24, frame("burst", row * 6 + anim(age, BURST_SECONDS, 6)))

    def paint_pops(self, p):
        p.setFont(qfont(font_spec(self.view.font_id(), 11, "bold")))
        for text, x, y, left in self.view.pops:
            p.setOpacity(max(0.0, min(1.0, left / POP_SECONDS)))
            rise = (POP_SECONDS - left) * 30
            shadow_text(p, x, y - rise, text, POP_INK)
        p.setOpacity(1.0)

    def paint_frost(self, p, m):
        """얼음 동안 가장자리 서리 (들어올 때 0.3초, 끝나기 전 1초 동안 흐려짐, 가장 진할 때 FROST_MAX)"""
        if m.ice_left <= 0:
            return
        op = min(1.0, m.ice_left) * min(1.0, (ICE_SECONDS - m.ice_left) / 0.3 + 0.2)
        p.setOpacity(FROST_MAX * max(0.0, min(1.0, op)))
        p.drawPixmap(0, 0, frame("frost"))
        p.setOpacity(1.0)

    def paint_ice_left(self, p, w, m):
        """얼음 남은 초 (오른쪽 위)"""
        if m.ice_left <= 0:
            return
        f = qfont(font_spec(self.view.font_id(), 10, "bold"))
        p.setFont(f)
        text = f"얼음 {int(m.ice_left) + 1}초"
        fm = QFontMetrics(f)
        shadow_text(p, w - 16 - fm.horizontalAdvance(text), 14 + fm.ascent(), text, ICE_INK)

    def paint_pause(self, p, w, h):
        """멈춤 화면: 단어를 그리지 않고 풍경을 어둡게 덮은 뒤 가운데 안내"""
        dark = QColor(SHADE_INK)
        dark.setAlpha(180)
        p.fillRect(0, 0, w, self.floor_y(), dark)
        big = qfont(font_spec(self.view.font_id(), 14, "bold"))
        small = qfont(font_spec(self.view.font_id(), 10))
        bh, sh = QFontMetrics(big).height(), QFontMetrics(small).height()
        top = (self.floor_y() - bh - sh - 8) / 2
        p.setFont(big)
        p.setPen(QColor(LIGHT_INK))
        p.drawText(QRectF(0, top, w, bh), Qt.AlignCenter, "멈췄어요")
        p.setFont(small)
        p.setPen(QColor("#b4bccf"))
        p.drawText(QRectF(0, top + bh + 8, w, sh), Qt.AlignCenter, "여기를 누르거나 키를 치면 계속해요")


class WordRainView(QWidget):
    """단어 소나기 한 판의 화면. start() 로 시작, 끝나면 ended(점수, 센 수, 게임 시간 초)."""
    ended = Signal(int, dict, float)
    quit_asked = Signal()       # [‹ 나가기]·멈춤 화면의 [나가기] (창이 묻고 판을 버림)

    def __init__(self, ctl, words, rng, clock=time.monotonic):
        super().__init__()
        self.ctl = ctl
        self.words = list(words)
        self.rng = rng
        self.clock = clock
        self.model = None
        self.paused = False
        self.running = False
        self.pops = []              # 맞힌 단어 자리의 '+점수' [(글, x, y, 남은 초)]
        self.hit_left = 0.0         # 논이 빨갛게 번쩍일 남은 초
        self._preedit = ""          # 입력 칸에서 아직 조합 중인 글자 (화면 강조·확정에만 씀, 남기지 않음)
        self._last = None
        self.fx_rng = random.Random(302)    # 비·물결·번개 자리 (단어를 뽑는 rng 와 따로 써서 판에 영향 없음)
        self.reset_scene()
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
        self.hp_lbl = label("", "ltext", Qt.AlignRight | Qt.AlignVCenter)
        tl.addWidget(quit_button(self.quit_asked.emit))
        tl.addWidget(self.score_lbl, 1)
        tl.addWidget(self.stage_lbl, 1)
        tl.addWidget(self.hp_lbl, 1)
        lay.addWidget(top)
        self.field = WordRainField(self)
        self.pause_btns = PauseButtons(self.field, self.resume, self.quit_asked.emit, self.field.floor_y())
        self.field.clicked.connect(self.on_field_click)
        lay.addWidget(self.field)
        bottom = clear(QWidget())
        bl = QHBoxLayout(bottom)
        bl.setContentsMargins(12, 8, 12, 12)
        self.edit = QLineEdit()
        self.edit.setObjectName("wordedit")
        self.edit.setPlaceholderText("단어를 치고 Enter 또는 Space")
        self.edit.setContextMenuPolicy(Qt.NoContextMenu)
        self.edit.setMaxLength(20)
        self.edit.installEventFilter(self)
        self.edit.textChanged.connect(lambda _t: self.field.update())
        bl.addWidget(self.edit)
        lay.addWidget(bottom)
        self.timer = QTimer(self)
        self.timer.setInterval(max(1, 1000 // ARCADE_FPS))
        self.timer.timeout.connect(self.tick)
        self.apply_look()

    # ----- 모양 -----
    def font_id(self):
        return self.ctl.look_ids()[1]

    def apply_look(self):
        """글꼴이 바뀌면 입력 칸 글자 크기를 맞춥니다 (나머지는 창 스타일시트)"""
        self.edit.setStyleSheet("QLineEdit#wordedit { " + font_css(font_spec(self.font_id(), 12)) + " padding: 6px 10px; }")
        self.field.update()

    def reset_scene(self):
        """새 판의 장면: 이슬비, 모 10포기 모두 서 있음, 이펙트 없음"""
        self.anim = 0.0             # 그림이 움직이는 시계(초, 판이 멈추면 같이 멈춤)
        self.weather = self.prev_weather = 0
        self.weather_since = V.WEATHER_FADE
        self.rain = []              # 비 줄기 [x, y, 빠르기, 길이]
        self.fill_rain()
        self.ripples = []           # 빗방울 물결 [x, y, 나이]
        self.splashes = []          # 논에 닿은 물보라 [x, 나이]
        self.bursts = []            # 맞힌 단어 터짐 [x, y, 줄, 나이]
        self.fallen = [False] * V.SEEDLINGS
        self.bend = [0.0] * V.SEEDLINGS
        self.mood, self.mood_left = None, 0.0
        self.bolt = None            # 번개 (x, 나이) 또는 None
        self.bolt_in = self.fx_rng.uniform(*V.BOLT_GAP)
        self.flash_left = 0.0

    def rain_drop(self, top=False):
        r = self.fx_rng
        return [r.uniform(0, ARCADE_W + 40), -r.uniform(0, 40) if top else r.uniform(0, FIELD_H),
                r.uniform(260, 380), r.uniform(6, 13)]

    def fill_rain(self):
        """날씨에 맞게 비 줄기 수를 맞춤 (늘 때는 화면 곳곳에, 줄 때는 뒤에서 뺌)"""
        n = V.RAIN_LINES[self.weather]
        while len(self.rain) < n:
            self.rain.append(self.rain_drop())
        del self.rain[n:]

    def step_scene(self, dt, landed):
        """그림만 움직임: 날씨, 비·물결, 모·개구리, 이펙트, 번개. landed = 이번에 논에 닿은 단어들"""
        m = self.model
        self.anim += dt
        self.weather_since += dt
        w = V.weather_of(m.stage)
        if w != self.weather:
            self.prev_weather, self.weather, self.weather_since = self.weather, w, 0.0
            self.fill_rain()
        slow = ICE_FACTOR if m.ice_left > 0 else 1.0
        floor = self.field.floor_y()
        for d in self.rain:
            d[1] += d[2] * dt * slow
            if d[1] > floor + 6:                            # 논에 닿은 줄기: 물결 하나, 위에서 다시
                if d[0] < ARCADE_W and self.fx_rng.random() < 0.35:
                    self.ripples.append([d[0], floor + self.fx_rng.uniform(4, 16), 0.0])
                d[:] = self.rain_drop(top=True)
        self.ripples = [[x, y, a + dt] for x, y, a in self.ripples if a + dt < RIPPLE_SECONDS]
        self.splashes = [[x, a + dt] for x, a in self.splashes if a + dt < SPLASH_SECONDS]
        self.bursts = [[x, y, r, a + dt] for x, y, r, a in self.bursts if a + dt < BURST_SECONDS]
        self.bend = [max(0.0, b - dt) for b in self.bend]
        self.mood_left = max(0.0, self.mood_left - dt)
        self.flash_left = max(0.0, self.flash_left - dt)
        if self.bolt is not None:
            self.bolt = None if self.bolt[1] + dt >= 0.3 else (self.bolt[0], self.bolt[1] + dt)
        if self.weather == 2:                               # 천둥: 몇 초마다 번개
            self.bolt_in -= dt
            if self.bolt_in <= 0:
                self.bolt = (self.fx_rng.uniform(60, ARCADE_W - 60), 0.0)
                self.flash_left = V.FLASH_SECONDS
                self.bolt_in = self.fx_rng.uniform(*V.BOLT_GAP)
        if landed:
            fm = QFontMetrics(self.field.word_font())
            for d in landed:
                cx = self.word_rect(d, fm).center().x()
                self.splashes.append([cx, 0.0])
                i = V.knock([not f for f in self.fallen], cx)
                if i is not None:
                    self.fallen[i] = True
                    self.bend[i] = V.BEND_SECONDS
            self.mood, self.mood_left = V.FROG_OOPS, V.FROG_MOOD_SECONDS

    def word_rect(self, d, fm):
        """단어 d 의 바탕 사각형 (진짜 글꼴 너비로, 마당 밖으로 나가지 않게)"""
        tw = fm.horizontalAdvance(d.word) + 2 * PILL_PAD_X
        ph = fm.height() + 2 * PILL_PAD_Y
        x = max(4.0, min(float(d.x), ARCADE_W - 4.0 - tw))
        y = min(float(d.y), float(self.field.floor_y() - ph))
        return QRectF(x, y, tw, ph)

    def typed(self):
        """지금 입력 칸에 보이는 글 (조합 중인 글자 포함)"""
        return with_preedit(self.edit.text(), self.edit.cursorPosition(), self._preedit).strip()

    # ----- 판 -----
    def start(self):
        """새 판. 단어가 논(바닥)에 닿는 높이 = 논 윗줄 - 단어 바탕 높이"""
        self.model = WordRain(self.words, self.rng, width=ARCADE_W, height=self.field.floor_y() - self.field.pill_h())
        self.pops = []
        self.hit_left = 0.0
        self.reset_scene()
        self.paused = False
        self.running = True
        self._preedit = ""
        self.edit.clear()
        self.apply_look()
        self.update_labels()
        self._last = self.clock()
        self.timer.start()
        self.edit.setFocus()
        self.field.update()

    def focus_input(self):
        """판을 시작할 때 키보드를 받을 곳 (입력 칸)"""
        self.edit.setFocus()

    def stop(self):
        """판을 그만둠 (끝 알림 없이)"""
        self.running = False
        self.paused = False
        self.pause_btns.hide()
        self.timer.stop()
        self.edit.clear()
        self._preedit = ""
        sound.hold(self, False)

    def tick(self):
        now = self.clock()
        dt = 0.0 if self._last is None else now - self._last
        self._last = now
        self.advance(dt)

    def advance(self, dt):
        """dt초 보냄 (한 번에 MAX_DT 까지). 멈췄거나 판이 아니면 아무것도 안 함"""
        if not self.running or self.paused or self.model is None:
            return
        dt = max(0.0, min(MAX_DT, dt))
        stage = self.model.stage
        before = list(self.model.drops)
        hit = self.model.step(dt)
        left = {id(d) for d in self.model.drops}
        landed = [d for d in before if id(d) not in left][:len(hit)]
        self.step_scene(dt, landed)
        if self.model.stage > stage:
            sound.sfx(self, "wr_stage")
        if landed:
            sound.sfx(self, "wr_land")
            self.hit_left = HIT_SECONDS
        else:
            self.hit_left = max(0.0, self.hit_left - dt)
        self.pops = [(t, x, y, left - dt) for t, x, y, left in self.pops if left - dt > 0]
        self.update_labels()
        self.field.update()
        if self.model.over:
            self.finish()

    def finish(self):
        m = self.model
        self.stop()
        sound.sfx(self, "over")
        self.ended.emit(int(m.score), dict(m.counts()), float(m.elapsed))

    def update_labels(self):
        m = self.model
        if m is None:
            return
        self.score_lbl.setText(f"점수 {m.score:,}")
        self.stage_lbl.setText(f"단계 {m.stage}")
        self.hp_lbl.setText(f"체력 {m.hp} / {HP}")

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
        self.edit.setFocus()
        self.field.update()

    def on_field_click(self):
        if self.paused:
            self.resume()
        self.edit.setFocus()

    # ----- 입력 -----
    def commit_preedit(self):
        """조합 중인 글자를 확정합니다. 입력기가 확정하지 못하면 보이던 그대로 넣고 조합을 버립니다. 확정한 글을 돌려줌"""
        if self._preedit:
            im = QGuiApplication.inputMethod()
            im.commit()
            if self._preedit:                       # 입력기가 확정하지 못함: 보이던 그대로 쓰고 남은 조합은 버림
                text = with_preedit(self.edit.text(), self.edit.cursorPosition(), self._preedit)
                self._preedit = ""
                im.reset()
                return text
        return self.edit.text()

    def submit(self):
        """입력 칸의 글로 단어를 칩니다. 비교한 뒤 입력 칸은 늘 비웁니다 (맞든 틀리든). 얻은 점수를 돌려줌"""
        text = self.commit_preedit()
        self.edit.clear()
        self._preedit = ""
        if not self.running or self.model is None:
            return 0
        if self.paused:
            self.resume()
            return 0
        before = {id(d): d for d in self.model.drops}
        points = self.model.submit(text)
        if text.strip():
            sound.sfx(self, "wr_ok" if points else "wr_miss")
        if points:
            gone = [d for k, d in before.items() if k not in {id(x) for x in self.model.drops}]
            if gone:
                fm = QFontMetrics(self.field.word_font())
                r = self.word_rect(gone[0], fm)
                self.pops.append((f"+{points:,}", r.x(), r.y() + fm.ascent(), POP_SECONDS))
                self.bursts.append([r.center().x(), r.center().y(), KIND_ROW.get(gone[0].kind, 0), 0.0])
            self.mood, self.mood_left = V.FROG_CHEER, V.FROG_MOOD_SECONDS
            self.update_labels()
        self.field.update()
        return points

    def eventFilter(self, obj, e):
        if obj is self.edit:
            t = e.type()
            if t == QEvent.InputMethod:
                self._preedit = e.preeditString()       # 조합 중인 글자 (확정된 글자는 입력 칸에 들어감)
                if self.paused:
                    self.resume()
                QTimer.singleShot(0, self.field.update)
            elif t == QEvent.KeyPress:
                key = e.key()
                if self.paused and key != Qt.Key_Escape:
                    self.resume()
                    if key in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
                        return True                     # 이어 하기만 (멈춘 동안 친 글은 비교하지 않음)
                if key in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
                    self.submit()
                    return True
                if key == Qt.Key_Escape and self.running and not self.paused:
                    self.pause()                        # Esc: 창을 닫지 않고 멈춤 (멈춘 뒤 Esc 는 창을 닫음)
                    return True
        return super().eventFilter(obj, e)
