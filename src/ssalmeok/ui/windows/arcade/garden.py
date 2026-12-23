"""쌀먹 Qt - 오락실 '또르르 텃밭' 게임 화면 (GardenView). 규칙은 core/arcade/garden/ 의 World 이고,
여기서는 시간을 보내고(QTimer), 그리고, 마우스·키보드를 '어디에 놓기'로 바꿔 넘기기만 합니다.

- 맨 위: [‹ 나가기](quit_asked) · 점수 · 이번 주 최고. 마당(GardenField): 왼쪽은 텃밭, 오른쪽은 오늘의 규칙·다음 작물·합치는 순서.
- 규칙은 화면 속도와 상관없이 늘 B.STEP(1/120초) 간격으로 돕니다. 지난 시간을 모았다가 그만큼 step 을 부르고,
  한 프레임은 B.MAX_FRAME 까지만 셉니다(잠깐 멈췄던 프레임에 한꺼번에 쏟아지지 않게).
- 마우스를 움직이면 놓을 자리(aim)가 따라오고 왼쪽 클릭으로 놓습니다. ←/→ 는 누르고 있는 동안 움직이고 스페이스로 놓습니다
  (꾹 눌러 생기는 반복은 놓기로 치지 않음). 멈춘 동안의 클릭은 이어 하기만 합니다.
- 오늘의 텃밭은 시작할 때의 한국 날짜(서버 시각)로 정하고 판이 끝날 때까지 그대로입니다.
- 넘치면 END_SECONDS 동안 그 모습을 보인 뒤 ended(점수, 횟수, 게임 시간 초)를 보냅니다. 그 사이에 나가도 점수는 보냅니다(settled).
  서버는 2시간 넘은 판을 받지 않으므로, 멈춘 시간까지 합쳐 110분이면 그때 점수로 끝냅니다(limit)."""
import datetime
import math
import sys
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetrics, QImage, QPainter, QPen, QPixmap, QTransform
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ssalmeok.core.arcade import kst_day
from ssalmeok.core.arcade.garden.today import today
from ssalmeok.core.arcade.garden.world import DROP_GAP, World
from ssalmeok.core.balance import garden as B
from ssalmeok.net.policy import server_now
from ssalmeok.paths import resource_path
from ssalmeok.ui import sound
from ssalmeok.ui.theme.consts import ARCADE_W, MACRO_RED
from ssalmeok.ui.theme.style import font_spec, qfont, skin_colors
from ssalmeok.ui.widgets.common import clear, label
from ssalmeok.ui.windows.arcade.pause import PauseButtons, quit_button
from ssalmeok.view import garden as T

FIELD_W, FIELD_H = ARCADE_W, 400
PLOT_X, PLOT_Y = 14, 60         # 보통 폭 텃밭의 왼쪽, 넘침 선(규칙의 y = 0)의 높이. 좁은 밭은 이 자리의 가운데
SIDE_X = PLOT_X + B.W + 18      # 오른쪽 칸
SIDE_W = FIELD_W - SIDE_X - 12
WALL = 6                        # 나무 틀 두께
TICK_MS = 16                    # 화면을 다시 그리는 간격
LIMIT_MS = 110 * 60 * 1000      # 판을 연 뒤 이만큼 지나면 끝냄 (멈춘 시간도 셈)
MOVE_SPEED = 260.0              # ←/→ 를 누르는 동안 움직이는 빠르기(px/초)
END_SECONDS = 1.2               # 넘친 모습을 보이는 시간
POP_SECONDS = 0.8               # '+점수' 글자가 떠 있는 시간
RING_SECONDS = 0.25             # 합쳐질 때 퍼지는 고리 시간
DOT = 2                         # 도트 한 칸(px)
TURNS = 32                      # 도는 그림을 미리 구워 두는 각도 수
SHADE = "#2b1a10"               # 도트 외곽선·글자 테두리

# 임시 그림: 색칠한 원에 지금 16px 작물 그림을 얹음 (진짜 그림은 작업 7). (그림 이름, 바탕색)
ART = (("blueberry", "#6f7fd6"), ("chestnut", "#a8703f"), ("strawberry", "#ef6a72"), ("tangerine", "#ffb13d"),
       ("persimmon", "#f07a35"), ("apple", "#d94848"), ("pear", "#d9c06a"), ("oriental_melon", "#f5dc4a"),
       ("napa_cabbage", "#a9d47a"), ("watermelon", "#4f9e4a"), ("pumpkin", "#e58a2b"))
_BAKED = {}                     # (종류, 반지름, 각도 번호) -> QPixmap
_CROPS = {}                     # 종류 -> 원본 작물 그림


def baked(kind, r, turn=0):
    """종류 kind 를 반지름 r(px)로 그린 그림. 도트 크기(DOT)를 지킨 채 돌리려고 작은 그림에서 돌린 뒤 키움"""
    key = (kind, r, turn)
    if key not in _BAKED:
        n = max(4, round(2 * r / DOT))
        name, color = ART[kind]
        img = QImage(n, n, QImage.Format_ARGB32_Premultiplied)
        img.fill(Qt.transparent)
        p = QPainter(img)
        p.setPen(QPen(QColor(SHADE), 1))
        p.setBrush(QColor(color))
        p.drawEllipse(QRectF(0.5, 0.5, n - 1, n - 1))
        if kind not in _CROPS:
            _CROPS[kind] = QPixmap(resource_path(f"images/{name}_4_harvest.png"))
        crop = _CROPS[kind]
        if not crop.isNull():
            side = max(3, round(n * 0.72))
            p.setTransform(QTransform().translate(n / 2, n / 2).rotate(turn * 360 / TURNS))
            p.drawPixmap(QRectF(-side / 2, -side / 2, side, side), crop, QRectF(crop.rect()))
        p.end()
        _BAKED[key] = QPixmap.fromImage(img.scaled(n * DOT, n * DOT, Qt.IgnoreAspectRatio, Qt.FastTransformation))
    return _BAKED[key]


def draw_ball(p, x, y, r, kind, turn=0):
    """작물 하나를 가운데 (x, y)에"""
    pm = baked(kind, r, turn)
    p.drawPixmap(round(x - pm.width() / 2), round(y - pm.height() / 2), pm)


class NextBox(QWidget):
    """다음에 나올 작물"""

    def __init__(self, view):
        super().__init__()
        self.view = view
        self.setObjectName("clear")
        self.setFixedSize(SIDE_W, 2 * B.RADII[B.DROP_KINDS - 1] + 6)

    def paintEvent(self, e):
        w = self.view.world
        if w is None or self.view.paused:
            return
        p = QPainter(self)
        r = B.RADII[w.next]
        draw_ball(p, self.width() / 2, self.height() / 2, r, w.next)
        p.end()


class OrderBox(QWidget):
    """합치는 순서 열한 가지 (왼쪽 위부터, 한 줄에 COLS 개)"""
    COLS, R, ROW = 4, 14, 36

    def __init__(self):
        super().__init__()
        self.setObjectName("clear")
        self.setFixedSize(SIDE_W, math.ceil(len(B.CROPS) / self.COLS) * self.ROW)

    def paintEvent(self, e):
        p = QPainter(self)
        cell = self.width() / self.COLS
        for k in range(len(B.CROPS)):
            draw_ball(p, cell * (k % self.COLS + 0.5), self.ROW * (k // self.COLS + 0.5), self.R, k)
        p.end()


class GardenField(QWidget):
    """텃밭과 오른쪽 칸. 그리기와 누른 자리 -> 텃밭 안 x 만 합니다."""

    def __init__(self, view):
        super().__init__()
        self.view = view
        self.setObjectName("clear")
        self.setFixedSize(FIELD_W, FIELD_H)
        self.setFocusPolicy(Qt.ClickFocus)          # 키보드를 받아 둠 (Esc 는 창이 멈춤으로)
        self.setMouseTracking(True)
        self.side = clear(QWidget(self))
        self.side.setAttribute(Qt.WA_TransparentForMouseEvents)     # 오른쪽 칸에서 움직이고 눌러도 마당이 받음
        self.side.setGeometry(SIDE_X, 0, SIDE_W, FIELD_H)
        lay = QVBoxLayout(self.side)
        lay.setContentsMargins(0, 6, 0, 6)
        lay.setSpacing(4)
        self.rule_lbl = label("", "lgold")
        self.desc_lbl = label("", "ltext", width=SIDE_W)
        self.desc_lbl.setWordWrap(True)
        self.next_box = NextBox(view)
        self.keys_lbl = label(T.CONTROLS, "lsub", width=SIDE_W)
        self.keys_lbl.setWordWrap(True)
        lay.addWidget(self.rule_lbl)
        lay.addWidget(self.desc_lbl)
        lay.addSpacing(8)
        lay.addWidget(label(T.NEXT_TITLE, "ltext"))
        lay.addWidget(self.next_box)
        lay.addWidget(label(T.ORDER_TITLE, "ltext"))
        lay.addWidget(OrderBox())
        lay.addStretch(1)
        lay.addWidget(self.keys_lbl)

    def left(self):
        """지금 텃밭 안쪽 왼쪽 끝의 x"""
        w = self.view.world
        return PLOT_X + (B.W - (w.width if w else B.W)) / 2

    # ----- 입력 -----
    def mouseMoveEvent(self, e):
        self.view.aim_at(e.position().x() - self.left())

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.view.on_press(e.position().x() - self.left())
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
            x0 = self.left()
            wood, soil, sky = QColor("#8a5a34"), QColor("#5b3d28"), QColor("#f3e7c9")
            p.fillRect(QRectF(x0 - WALL, 0, w.width + 2 * WALL, PLOT_Y + B.H + WALL), wood)
            p.fillRect(QRectF(x0, 0, w.width, PLOT_Y), sky)
            p.fillRect(QRectF(x0, PLOT_Y, w.width, B.H), soil)
            if v.paused:
                self.paint_pause(p, x0, w.width)
                return
            self.paint_line(p, x0, w)
            p.save()
            p.setClipRect(QRectF(x0, 0, w.width, PLOT_Y + B.H))
            if w.rule.values["peg"]:
                px, py, pr = w.rule.values["peg"]
                p.setPen(QPen(QColor(SHADE), DOT))
                p.setBrush(QColor("#9a958c"))
                p.drawEllipse(QPointF(x0 + px, PLOT_Y + py), pr - 1, pr - 1)
            for _, x, y, angle, r, kind in w.balls():
                turn = round(angle / (2 * math.pi) * TURNS) % TURNS if v.turning else 0
                draw_ball(p, x0 + x, PLOT_Y + y, r, kind, turn)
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
        p.setPen(QPen(QColor(MACRO_RED if hot else "#d8c39a"), 4 if hot else 2, Qt.DashLine))
        p.drawLine(QPointF(x0, PLOT_Y), QPointF(x0 + w.width, PLOT_Y))

    def paint_aim(self, p, x0, w):
        """놓을 작물과 옅은 안내선. 아직 놓을 수 없는 동안은 흐리게"""
        x, r = x0 + w.clamp(self.view.aim), B.RADII[w.now]
        guide = QColor("#ffffff")
        guide.setAlpha(70)
        p.setPen(QPen(guide, 2, Qt.DotLine))
        p.drawLine(QPointF(x, PLOT_Y), QPointF(x, PLOT_Y + B.H))
        p.setOpacity(1.0 if w.ready else 0.45)
        draw_ball(p, x, PLOT_Y - r - DROP_GAP, r, w.now)
        p.setOpacity(1.0)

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

    def paint_pause(self, p, x0, width):
        """멈춤 화면: 텃밭을 가리고(멈춰 놓고 궁리하지 못하게) 안내. 버튼은 마당 가운데(PauseButtons)"""
        c = skin_colors(self.view.skin_id())
        p.fillRect(self.rect(), QColor(c["BG"]))
        big = qfont(font_spec(self.view.font_id(), 14, "bold"))
        small = qfont(font_spec(self.view.font_id(), 10))
        bh, sh = QFontMetrics(big).height(), QFontMetrics(small).height()
        top = (FIELD_H - bh - sh - 8) / 2
        p.setFont(big)
        p.setPen(QColor(c["TEXT"]))
        p.drawText(QRectF(0, top, FIELD_W, bh), Qt.AlignCenter, "멈췄어요")
        p.setFont(small)
        p.setPen(QColor(c["SUB"]))
        p.drawText(QRectF(0, top + bh + 8, FIELD_W, sh), Qt.AlignCenter, "여기를 누르면 계속해요")


class GardenView(QWidget):
    """또르르 텃밭 한 판의 화면. start() 로 시작, 끝나면 ended(점수, 횟수, 게임 시간 초)."""
    ended = Signal(int, dict, float)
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
        self.turning = True         # 굴러갈 때 그림도 도는지 (작업 6에서 견주어 정함)
        self.skip = 0               # 임시: 며칠 뒤의 텃밭을 볼지 (F6, 소스 실행에서만. 작업 7에서 뺌)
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
        lay.addWidget(top)
        self.field = GardenField(self)
        self.pause_btns = PauseButtons(self.field, self.resume, self.quit_asked.emit, FIELD_H)
        lay.addWidget(self.field)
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

    # ----- 판 -----
    def start(self):
        day = datetime.date.fromisoformat(self.today()) + datetime.timedelta(self.skip)
        rule = today(day.isoformat())
        self.world = World(rule, self.rng)
        self.aim = self.world.width / 2
        self.held.clear()
        self.fx = []
        self.end_t = self.acc = 0.0
        self.paused = False
        self.running = True
        self.pause_btns.hide()
        self.field.side.show()
        self.field.rule_lbl.setText(T.rule_line(rule))
        self.field.desc_lbl.setText(rule.values["desc"])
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

    def advance(self, dt):
        """dt초 보냄 (한 번에 B.MAX_FRAME 까지). 멈췄거나 판이 아니면 아무것도 안 함"""
        if not self.running or self.paused:
            return
        dt = max(0.0, min(B.MAX_FRAME, dt))
        w = self.world
        self.fx = [(*f[:5], f[5] + dt) for f in self.fx if f[5] + dt < POP_SECONDS]
        if w.state != "play":
            self.end_t += dt
            self.field.update()
            if self.end_t >= END_SECONDS:
                self.finish()
            return
        way = (Qt.Key_Right in self.held) - (Qt.Key_Left in self.held)
        if way:
            self.aim_at(w.clamp(self.aim) + way * MOVE_SPEED * dt)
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
            elif ev[0] in ("over", "limit"):
                self.held.clear()
                sound.sfx(self, "over")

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
        self.field.side.hide()
        self.pause_btns.show_at_center()
        self.field.update()

    def resume(self):
        if not self.running or not self.paused:
            return
        self.paused = False
        self.pause_btns.hide()
        self.field.side.show()
        sound.hold(self, False)
        self._last = self.clock()
        self.timer.start()
        self.focus_input()
        self.field.update()

    # ----- 입력 -----
    def aim_at(self, x):
        """놓을 자리를 옮김 (텃밭 안으로 맞춤)"""
        if self.running and not self.paused:
            self.aim = self.world.clamp(x)
            self.field.update()

    def on_press(self, x):
        """마당을 누름: 멈춤이면 이어 하기만, 아니면 그 자리에 놓기"""
        if self.paused:
            self.resume()
            return
        self.focus_input()
        self.aim_at(x)
        self.drop()

    def drop(self):
        if self.running and not self.paused and self.world.drop(self.aim):
            self.field.next_box.update()
            self.field.update()

    def on_key(self, key, down, repeat):
        """마당이 받은 키. 이 게임이 쓰는 키면 True"""
        if key in (Qt.Key_Left, Qt.Key_Right):
            if down and self.running and not self.paused:
                self.held.add(key)
            elif not down and not repeat:
                self.held.discard(key)
            return True
        if key == Qt.Key_Space:
            if down and not repeat:
                self.drop()
            return True
        if key == Qt.Key_F5 and down and not getattr(sys, "frozen", False):     # 임시: 도는 그림 / 안 도는 그림 견주기 (작업 7에서 뺌)
            self.turning = not self.turning
            self.field.update()
            return True
        if key == Qt.Key_F6 and down and self.running and not self.paused and not getattr(sys, "frozen", False):   # 임시: 다음 날의 규칙으로 새 판
            self.skip += 1
            self.start()
            return True
        return False
