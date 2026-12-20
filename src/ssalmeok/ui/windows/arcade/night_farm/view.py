"""쌀먹 Qt - 오락실 '밤의 농장 지키기' 게임 화면 (NightFarmView). 규칙은 core/arcade/night_farm/ 의 World 이고,
여기서는 입력을 모아 넘기고, 시간을 보내고(QTimer), 이펙트(Fx)와 장면(Scene)·글자(Hud)를 그리게 합니다.

- 다른 게임과 같은 계약(ended, quit_asked, start/stop/pause/resume ...)에 둘을 더합니다.
  began: 소개 화면을 넘겨 판이 시작됨 (창이 이때 서버 판을 엶. 소개를 켜 둔 시간이 서버의 2시간 제한에 들어가지 않게)
  resized: [크게] / [작게] 로 마당 크기가 바뀜 (창이 크기를 다시 맞춤)
- 화면 차례: 오늘의 밤 소개(그림을 조금씩 읽음) -> 판 -> 웨이브 사이 강화 고르기 -> 쓰러짐·새벽 -> ended.
  같은 날짜로 다시 시작하면 소개를 건너뜁니다. 날짜는 판이 시작될 때 정하고 도중에 자정이 지나도 그대로입니다.
- 키는 글자가 아니라 키 자리(nativeVirtualKey)로 읽어 한글 입력 상태에서도 움직입니다. 누르고 있는 방향만 들고 있고 어디에도 남기지 않습니다.
- 창이 포커스를 잃거나 Esc 를 누르면 멈추고, 누르고 있던 키와 마우스를 놓습니다.
- 한 프레임이 2초 평균 SLOW_MS 를 넘는 느린 컴퓨터에서는 그 판이 끝날 때까지 절반 해상도로 그립니다."""
import math
import sys
import time

from PySide6.QtCore import QRect, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ssalmeok.core.arcade import kst_day
from ssalmeok.core.arcade.night_farm.tonight import tonight
from ssalmeok.core.arcade.night_farm.world import Input, World
from ssalmeok.net.policy import server_now
from ssalmeok.ui import sound
from ssalmeok.ui.widgets.common import button, clear, set_tip
from ssalmeok.ui.windows.arcade.night_farm.fx import Fx
from ssalmeok.ui.windows.arcade.night_farm.hud import Hud, card_rect
from ssalmeok.ui.windows.arcade.night_farm.pointer import Pointer
from ssalmeok.ui.windows.arcade.night_farm.render import H, W, Scene
from ssalmeok.ui.windows.arcade.night_farm.sprites import Art
from ssalmeok.ui.windows.arcade.pause import PauseButtons, quit_button
from ssalmeok.view import night_farm as T

TICK_MS = 16
MAX_DT = 0.05
LOAD_BUDGET = 0.008             # 소개 화면이 한 프레임에 그림을 읽는 시간 (초)
MOUSE_TURN = 0.0026             # 마우스 1px 에 도는 각도
KEY_TURN = 2.4                  # ← → 를 누르고 있을 때 1초에 도는 각도
PICK_GUARD = 0.35               # 강화 화면이 뜬 직후의 누름은 무시 (쏘던 손)
LIMIT_MS = 110 * 60 * 1000      # 서버는 2시간 넘은 판을 받지 않으므로 그 전에 끝냄
OVER_SECONDS, DAWN_SECONDS = 2.2, 4.0
SLOW_MS, SLOW_FRAMES = 14.0, 120
BIG_KEY = "arcade_big"
BIG_MARGIN = 12

# 키 자리 -> 하는 일. 자리를 모르면(시험, 다른 환경) 글자로 찾음
if sys.platform == "darwin":
    PLACES = {13: "w", 1: "s", 2: "d"}      # A 는 0 이라 '모름'과 구별되지 않아 글자로 찾음
else:
    PLACES = {0x57: "w", 0x41: "a", 0x53: "s", 0x44: "d"}
LETTERS = {Qt.Key_W: "w", Qt.Key_A: "a", Qt.Key_S: "s", Qt.Key_D: "d", 0x3148: "w", 0x3141: "a", 0x3134: "s", 0x3147: "d",
           Qt.Key_Left: "left", Qt.Key_Right: "right", Qt.Key_Up: "w", Qt.Key_Down: "s"}


class NightField(QWidget):
    """그리는 마당이자 키보드·마우스를 받는 곳"""

    def __init__(self, view):
        super().__init__()
        self.view = view
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self.setFixedSize(W, H)

    def paintEvent(self, e):
        p = QPainter(self)
        self.view.paint(p, self.rect())
        p.end()

    def keyPressEvent(self, e):
        if e.isAutoRepeat():
            return
        if not self.view.key_down(PLACES.get(e.nativeVirtualKey()) or LETTERS.get(e.key()), e.key()):
            super().keyPressEvent(e)

    def keyReleaseEvent(self, e):
        if not e.isAutoRepeat():
            self.view.held.discard(PLACES.get(e.nativeVirtualKey()) or LETTERS.get(e.key()))

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.view.press(e.position().toPoint())

    mouseDoubleClickEvent = mousePressEvent

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.view.fire = False

    def mouseMoveEvent(self, e):
        self.view.point(e.position().toPoint())

    def wheelEvent(self, e):
        if e.angleDelta().y():
            self.view.roll(-1 if e.angleDelta().y() > 0 else 1)
        e.accept()

    def focusOutEvent(self, e):
        self.view.pause()
        super().focusOutEvent(e)


class NightFarmView(QWidget):
    ended = Signal(int, dict, float)
    quit_asked = Signal()
    began = Signal()
    resized = Signal()

    def __init__(self, ctl, rng, clock=time.monotonic):
        super().__init__()
        self.ctl, self.rng, self.clock = ctl, rng, clock
        self.today = lambda: kst_day(server_now())
        self.running = self.paused = self.intro = False
        self.art = self.world = self.fx = self.scene = None
        self.hud = None
        self.frame = None                   # [크게] 에서 키우기 전의 한 장
        self.seen_day = None                # 소개를 이미 본 날짜
        self.held = set()
        self.fire = self.dash = False
        self.want, self.turn = None, 0.0
        self.hover, self.pick_t, self.intro_t = -1, 0.0, 0.0
        self.big = False
        self.costs, self.cost = [], 0.0
        self._last = None
        self.setObjectName("clear")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        top = clear(QWidget())
        tl = QHBoxLayout(top)
        tl.setContentsMargins(14, 2, 14, 6)
        tl.addWidget(quit_button(self.quit_asked.emit))
        tl.addStretch(1)
        self.big_btn = button(T.BIG_TEXT, "ghost", lambda _=False: self.toggle_big())
        tl.addWidget(self.big_btn)
        lay.addWidget(top)
        self.field = NightField(self)
        self.pointer = Pointer(self.field)
        self.pause_btns = PauseButtons(self.field, self.resume, self.quit_asked.emit, H)
        lay.addWidget(self.field, 0, Qt.AlignHCenter)
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.setInterval(TICK_MS)
        self.timer.timeout.connect(self.tick)
        self.limit = QTimer(self)
        self.limit.setSingleShot(True)
        self.limit.setInterval(LIMIT_MS)
        self.limit.timeout.connect(self.finish)

    # ----- 판 -----
    def start(self):
        """소개 화면부터. 오늘 소개를 이미 봤고 그림이 있으면 바로 판으로"""
        self.stop()
        if self.hud is None:
            self.hud = Hud()
        self.set_big(self.ctl.switch(BIG_KEY) and self.can_big())
        day = self.today()
        if self.art is None or self.art.night.day != day:
            self.prepare(day)
        self.intro = True
        self.intro_t = 0.0
        if self.art.ready and self.seen_day == day:
            self.begin()
        self._last = self.clock()
        self.timer.start()
        self.focus_input()
        self.field.update()

    def prepare(self, day):
        """그날 쓰는 그림을 새로 읽기 시작함"""
        self.art = Art(tonight(day))
        self.world = self.fx = self.scene = None

    def begin(self):
        """소개를 넘김: 날짜를 정하고 판을 시작함. 소개를 켜 둔 사이 날짜가 바뀌었으면 새 밤을 다시 소개함"""
        if not self.intro or not self.art.ready:
            return
        day = self.today()
        if day != self.art.night.day:
            self.prepare(day)
            self.intro_t = 0.0
            return
        self.seen_day = day
        self.intro = False
        self.new_world()
        self.scene.set_low(False)
        self.costs = []
        self.release()
        self.running, self.paused = True, False
        self.limit.start()
        self.pointer.grab()
        self.began.emit()

    def new_world(self):
        self.world = World(self.art.night, self.rng)
        self.fx = Fx(self.art)
        if self.scene is None:
            self.scene = Scene(self.art)

    def stop(self):
        """판을 그만둠 (끝 알림 없이)"""
        self.running = self.paused = self.intro = False
        self.timer.stop()
        self.limit.stop()
        self.pause_btns.hide()
        self.release()
        self.pointer.release()
        sound.hold(self, False)

    def forget(self):
        """창을 닫음: 그림을 놓아 주고 다음에는 소개부터"""
        self.stop()
        self.art = self.world = self.fx = self.scene = self.frame = None
        self.seen_day = None

    def tick(self):
        now = self.clock()
        dt = 0.0 if self._last is None else now - self._last
        self._last = now
        self.advance(dt)

    def advance(self, dt):
        """dt초 보냄 (한 번에 MAX_DT 까지)"""
        if self.paused or not (self.running or self.intro):
            return
        began = time.perf_counter()
        dt = max(0.0, min(MAX_DT, dt))
        if self.intro:
            self.introduce(dt)
        elif self.world.state == "pick":
            self.pick_t += dt
        else:
            self.play(dt)
        self.cost = time.perf_counter() - began
        self.field.update()

    def introduce(self, dt):
        self.intro_t += dt
        if not self.art.ready:
            until = time.perf_counter() + LOAD_BUDGET
            while not self.art.ready and time.perf_counter() < until:
                self.art.load_step()
            return
        if self.world is None:              # 다 읽음: 뒤에 오늘의 밭을 천천히 둘러보는 장면
            self.new_world()
        self.world.ang += dt * 0.12
        self.fx.step(dt, self.world)

    def play(self, dt):
        w, fx = self.world, self.fx
        turn = self.pointer.take() * MOUSE_TURN + (("right" in self.held) - ("left" in self.held)) * KEY_TURN * dt
        self.turn += turn
        speed = fx.scale
        if speed and w.state == "play":     # 멈칫하는 동안의 시점·대시·무기 바꾸기는 다음 프레임에
            h = self.held
            inp = Input(fwd=("w" in h) - ("s" in h), side=("d" in h) - ("a" in h), turn=self.turn, fire=self.fire, dash=self.dash, gun=self.want)
            self.turn, self.dash, self.want = 0.0, False, None
            evs = w.step(dt * speed, inp)
            sound.events(self, "night_farm", evs)
            fx.feed(evs, w)
        fx.step(dt, w, turn)
        if w.state == "pick":
            self.pick_t, self.hover, self.fire = 0.0, -1, False
            self.pointer.release()
        elif w.state != "play":
            self.pointer.release()
            if fx.ended >= (DAWN_SECONDS if w.state == "dawn" else OVER_SECONDS):
                self.finish()

    def settled(self):
        """승패가 정해져 쓰러짐·새벽 연출만 남았는지 (이때 나가거나 닫아도 점수는 보냄)"""
        return self.running and self.world.state in ("over", "dawn")

    def finish(self):
        """판이 끝남 (쓰러짐, 새벽, 110분)"""
        if not self.running:
            return
        w = self.world
        self.stop()
        self.ended.emit(int(w.score), w.counts(), float(w.time))

    # ----- 멈춤 -----
    def pause(self):
        self.release()
        if not self.running or self.paused or self.settled():      # 끝난 판은 멈추지 않고 결과로
            return
        self.paused = True
        self.timer.stop()
        self.pointer.release()
        sound.sfx(self, "pause")
        sound.hold(self, True)
        self.pause_btns.area_h = self.field.height()
        self.pause_btns.show_at_center()
        self.field.update()

    def resume(self):
        if not self.running or not self.paused:
            return
        self.paused = False
        self.pause_btns.hide()
        self.release()
        sound.hold(self, False)
        self._last = self.clock()
        self.timer.start()
        self.focus_input()
        if self.world.state == "play":
            self.pointer.grab()
        self.field.update()

    def hideEvent(self, e):
        """소개 화면에서 창이 숨으면 타이머를 쉼 (판 중이면 창이 멈춤을 부름)"""
        if self.intro:
            self.timer.stop()
        super().hideEvent(e)

    def showEvent(self, e):
        super().showEvent(e)
        if self.intro:
            self._last = self.clock()
            self.timer.start()

    # ----- 입력 -----
    def focus_input(self):
        self.field.setFocus()

    def release(self):
        """누르고 있던 것을 모두 놓음"""
        self.held.clear()
        self.fire = self.dash = False
        self.want, self.turn = None, 0.0

    def key_down(self, place, key):
        """누른 키를 씀. 이 화면이 쓰지 않는 키면 False"""
        if key == Qt.Key_Escape:
            if self.intro:
                self.quit_asked.emit()
            elif self.paused:
                self.resume()
            elif self.running:
                self.pause()
            else:
                return False
            return True
        if self.intro and key in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter):
            self.begin()
            return True
        if not self.running or self.paused:
            return False
        if place:
            self.held.add(place)
        elif key == Qt.Key_Space:
            self.dash = self.world.state == "play"
        elif Qt.Key_1 <= key <= Qt.Key_3:
            i = int(key) - int(Qt.Key_1)
            if self.world.state == "pick":
                self.choose(i)
            else:
                self.want = i
        else:
            return False
        return True

    def card_at(self, pos):
        k = self.field.width() / W
        n = len(self.world.offers)
        return next((i for i in range(n) if card_rect(i, n).contains(int(pos.x() / k), int(pos.y() / k))), -1)

    def press(self, pos):
        if self.intro:
            self.begin()
        elif self.paused:
            self.resume()
        elif self.running and self.world.state == "pick":
            self.choose(self.card_at(pos))
        elif self.running:
            self.fire = True

    def point(self, pos):
        if self.running and not self.paused and self.world.state == "pick":
            self.hover = self.card_at(pos)

    def roll(self, step):
        """휠: 가진 무기 가운데 다음 / 앞"""
        if self.running and not self.paused:
            w = self.world
            have = [i for i, h in enumerate(w.have) if h]
            now = self.want if self.want is not None else w.gun if w.next_gun is None else w.next_gun
            self.want = have[(have.index(now) + step) % len(have)]

    def choose(self, i):
        w = self.world
        if self.pick_t < PICK_GUARD or not 0 <= i < len(w.offers):
            return
        w.pick(w.offers[i])
        sound.sfx(self, "nf_pick")
        self.fire = self.dash = False
        self.want, self.turn = None, 0.0
        self.pointer.grab()

    # ----- 크기 -----
    def can_big(self):
        """두 배로 키운 창이 지금 모니터의 작업 영역에 들어가는지"""
        win = self.window()
        area = win.screen().availableGeometry()
        extra = win.height() - self.field.height() if win is not self and win.isVisible() else 120
        return area.width() >= W * 2 + BIG_MARGIN and area.height() >= H * 2 + max(90, min(extra, 160))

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
        self.big_btn.setText(T.SMALL_TEXT if on else T.BIG_TEXT)
        set_tip(self.big_btn, T.SMALL_TIP if on else T.BIG_TIP if fits else T.NO_BIG_TIP)
        if bool(on) == self.big:
            return
        self.big = bool(on)
        k = 2 if on else 1
        self.field.setFixedSize(W * k, H * k)
        if self.paused:
            self.pause_btns.area_h = self.field.height()
            self.pause_btns.show_at_center()
        self.resized.emit()

    def fold(self):
        """목록·결과 화면으로 감: 설정은 그대로 두고 원래 크기로"""
        if self.big:
            self.set_big(False)

    def apply_look(self):
        self.field.update()

    # ----- 그리기 -----
    def paint(self, p, rect):
        """마당에 한 프레임. 크게 볼 때는 480x400 에 다 그린 뒤 한 번에 키움 (글자를 키워 그리는 것은 느림)"""
        began = time.perf_counter()
        if self.art is None or self.hud is None:
            p.fillRect(rect, QColor(13, 10, 22))
        elif rect.width() == W:
            self.compose(p)
        else:
            if self.frame is None:
                self.frame = QPixmap(W, H)
            q = QPainter(self.frame)
            self.compose(q)
            q.end()
            p.drawPixmap(rect, self.frame, self.frame.rect())
        if self.running and not self.paused:
            self.watch(self.cost + time.perf_counter() - began)

    def compose(self, p):
        """480x400 한 장: 장면, 그 위에 글자와 막대"""
        if self.world is not None and self.scene is not None:
            p.drawPixmap(QRect(0, 0, W, H), self.scene.draw(self.world, self.fx), QRect(0, 0, self.scene.rw, self.scene.rh))
        else:
            p.fillRect(0, 0, W, H, self.art.fog)
        if self.intro or not self.running and not self.world:
            self.hud.intro(p, self.art.night, len(self.art.jobs) / self.art.total, self.intro_t)
            return
        self.hud.draw(p, self.world, self.fx, self.scene)
        if self.world.state == "pick":
            self.hud.pick(p, self.world, self.hover, self.pick_t, self.art.icons)
        if self.paused:
            self.hud.paused(p, self.world.owned)

    def watch(self, seconds):
        """느린 컴퓨터면 절반 해상도로 (그 판이 끝날 때까지)"""
        if self.scene.low:
            return
        self.costs.append(seconds * 1000)
        if len(self.costs) >= SLOW_FRAMES:
            if math.fsum(self.costs) / len(self.costs) > SLOW_MS:
                QTimer.singleShot(0, self.go_low)
            self.costs = []

    def go_low(self):
        if self.scene is not None:
            self.scene.set_low(True)
