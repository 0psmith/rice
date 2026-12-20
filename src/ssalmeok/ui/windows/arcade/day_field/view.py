"""쌀먹 Qt - 오락실 '낮의 들판 지키기' 게임 화면 (DayFieldView). 규칙은 core/arcade/day_field/ 의 World 이고,
여기서는 입력을 모아 넘기고, 시간을 보내고(QTimer), 이펙트(Fx)와 장면(Scene)·글자(Hud)를 그리게 합니다.

- 계약은 밤의 농장 NightFarmView 와 같습니다(ended, quit_asked, began, resized, start/stop/pause/resume ...).
  began: 소개 화면을 넘겨 판이 시작됨 (창이 이때 서버 판을 엶), resized: [크게] / [작게] (창이 크기를 다시 맞춤)
- 화면 차례: 오늘의 들판 소개(그림을 조금씩 읽음, 함께 갈 동물 고르기) -> 판 -> 레벨업 카드·보물상자 -> 쓰러짐·해 질 녘(30분) -> ended.
  같은 날짜로 다시 시작하면 소개를 건너뜁니다. 들판은 판이 시작될 때의 한국 날짜로 정하고 도중에 자정이 지나도 그대로입니다.
- 규칙은 늘 STEP(1/60초) 간격으로 돕니다: 화면이 지난 시간(한 프레임 MAX_FRAME 까지)에 이펙트의 time_scale(히트스톱·느린 동작)을
  곱해 모았다가 STEP 씩 World.step 을 부릅니다. 그래서 빠른 PC와 느린 PC의 규칙 결과가 같습니다.
- 키는 글자가 아니라 키 자리(nativeVirtualKey)로 읽어 한글 입력 상태에서도 움직입니다. 누르고 있는 방향만 들고 있고 어디에도 남기지 않습니다.
  마우스는 카드를 누를 때만 쓰고 커서를 잡지 않습니다.
- 창이 포커스를 잃거나 Esc 를 누르면 멈추고, 누르고 있던 키를 놓습니다(돌아와도 저절로 걷지 않게). 멈춘 동안·목록에서는 타이머를 끕니다.
- 2초 평균 프레임이 SLOW_MS 를 넘는 느린 컴퓨터에서는 그 판이 끝날 때까지 이펙트를 줄입니다(피해 숫자 끔, 파티클 1/3). 규칙은 그대로입니다.
- 디버그 모드(소스 실행)에서만 F5 시간 +1분, F6 레벨업, F7 큰 상자. 쓴 판은 ended 를 보내지 않고 이 화면에 결과만 보입니다(순위에 들지 않게)."""
import math
import sys
import time

from PySide6.QtCore import QRect, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ssalmeok.core import animals
from ssalmeok.core.arcade import kst_day
from ssalmeok.core.arcade.day_field import spawn
from ssalmeok.core.arcade.day_field.maps import CELL
from ssalmeok.core.arcade.day_field.today import today as field_of
from ssalmeok.core.arcade.day_field.world import Input, World
from ssalmeok.core.balance import day_field as B
from ssalmeok.net.policy import server_now
from ssalmeok.ui import sound
from ssalmeok.ui.widgets.common import button, clear, set_tip
from ssalmeok.ui.windows.arcade.day_field.fx import Fx
from ssalmeok.ui.windows.arcade.day_field.hud import START_RECT, CREAM, GOLD, GREY, Hud, card_rect, chest_done, pet_rect, pet_span
from ssalmeok.ui.windows.arcade.day_field.render import H, W, Scene
from ssalmeok.ui.windows.arcade.day_field.sprites import Art
from ssalmeok.ui.windows.arcade.pause import PauseButtons, quit_button
from ssalmeok.view import day_field as T
from ssalmeok.view import night_farm as NT          # [크게]·멈춤 글자는 밤의 농장과 같은 단추·화면이라 같이 씀

TICK_MS = 16
EPS = 1e-9                      # STEP 을 모으며 생기는 부동소수 오차
LOAD_BUDGET = 0.008             # 소개 화면이 한 프레임에 그림을 읽는 시간 (초)
LIMIT_MS = 110 * 60 * 1000      # 서버는 2시간 넘은 판을 받지 않으므로 그 전에 끝냄
OVER_SECONDS, DUSK_SECONDS = 2.8, 3.4       # 쓰러짐·해 질 녘 연출을 보여 주는 시간
SLOW_MS, SLOW_FRAMES = 14.0, 120
BIG_KEY = "arcade_big"
PET_KEY = "day_field_pet"       # 함께 갈 동물 (컴퓨터마다, storage/save.py 의 NOT_EXPORTED)
BIG_MARGIN = 12
DEBUG_SKIP = 60                 # F5 가 건너뛰는 초
DEBUG_KEYS = (Qt.Key_F5, Qt.Key_F6, Qt.Key_F7)
DEBUG_NOTE = "디버그 키를 쓴 판이라 기록하지 않아요"
PICK_KEYS = (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space)

# 키 자리 -> 방향. 자리를 모르면(시험, 다른 환경) 글자로 찾음
if sys.platform == "darwin":
    PLACES = {13: "up", 1: "down", 2: "right"}         # A 는 0 이라 '모름'과 구별되지 않아 글자로 찾음
else:
    PLACES = {0x57: "up", 0x41: "left", 0x53: "down", 0x44: "right"}
LETTERS = {Qt.Key_W: "up", Qt.Key_A: "left", Qt.Key_S: "down", Qt.Key_D: "right",
           0x3148: "up", 0x3141: "left", 0x3134: "down", 0x3147: "right",
           Qt.Key_Left: "left", Qt.Key_Right: "right", Qt.Key_Up: "up", Qt.Key_Down: "down"}


def place_of(e):
    return PLACES.get(e.nativeVirtualKey()) or LETTERS.get(e.key())


class DayCanvas(QWidget):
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
        if not self.view.key_down(place_of(e), e.key()):
            super().keyPressEvent(e)

    def keyReleaseEvent(self, e):
        if not e.isAutoRepeat():
            self.view.held.discard(place_of(e))

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.view.press(e.position().toPoint())

    def mouseMoveEvent(self, e):
        self.view.point(e.position().toPoint())

    def focusOutEvent(self, e):
        self.view.pause()
        super().focusOutEvent(e)


class DayFieldView(QWidget):
    ended = Signal(int, dict, float)
    quit_asked = Signal()
    began = Signal()
    resized = Signal()

    def __init__(self, ctl, rng, clock=time.monotonic):
        super().__init__()
        self.ctl, self.rng, self.clock = ctl, rng, clock
        self.today = lambda: kst_day(server_now())
        self.running = self.paused = self.intro = False
        self.art = self.hud = self.world = self.fx = self.scene = None
        self.frame = None                   # [크게] 에서 키우기 전의 한 장
        self.field_day = None               # 지금 소개·판의 날짜
        self.pets, self.pick_i = [T.DEFAULT_PET], 0
        self.held = set()
        self.acc = 0.0                      # 규칙에 아직 넘기지 않은 시간
        self.cam = (0.0, 0.0)
        self.shown = None                   # 마지막으로 본 world.state
        self.hover, self.pick_t, self.chest_t, self.end_t, self.intro_t = 0, 0.0, 0.0, 0.0, 0.0
        self.cheated = False                # 이번 판에 디버그 키를 씀
        self.local_end = False              # 디버그 판이 끝나 이 화면에 결과만 보이는 중
        self.best_score = None              # 이번 주 내 최고 점수 (창이 [시작] 때 넣음, 없으면 None)
        self.new_best = False               # 이번 판이 그 최고를 넘음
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
        self.big_btn = button(NT.BIG_TEXT, "ghost", lambda _=False: self.toggle_big())
        tl.addWidget(self.big_btn)
        lay.addWidget(top)
        self.field = DayCanvas(self)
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

    @property
    def pet(self):
        """고른 동물 id"""
        return self.pets[self.pick_i]

    # ----- 판 -----
    def start(self):
        """소개 화면부터. [다시]로 다시 시작해도 늘 소개부터라 함께 갈 동물을 다시 고를 수 있음 (이슈 #295)"""
        self.stop()
        self.local_end = False
        self.set_big(self.ctl.switch(BIG_KEY) and self.can_big())
        self.choose_pets()
        day = self.today()
        if self.art is None or self.field_day != day:
            self.prepare(day)
        self.intro, self.intro_t = True, 0.0
        self._last = self.clock()
        self.timer.start()
        self.focus_input()
        self.field.update()

    def choose_pets(self):
        """고를 수 있는 동물(가진 것 중 이 컴퓨터에 그림이 있는 것)과 처음 고른 것: 기억해 둔 동물, 없으면 기본 햄스터(또는 첫째)"""
        farm = self.ctl.game.farm
        owned = [a for a, n in farm.get("animals", {}).items() if n > 0]
        self.pets = T.pet_choices(owned, animals.ANIMAL_BY_ID)
        saved = self.ctl.settings.get(PET_KEY)
        fallback = T.DEFAULT_PET if T.DEFAULT_PET in self.pets else self.pets[0]
        self.pick_i = self.pets.index(saved if saved in self.pets else fallback)

    def prepare(self, day):
        """그날 쓰는 그림을 새로 읽기 시작함 (전 날의 그림은 놓음)"""
        if self.art is not None:
            self.art.forget()
        self.field_day = day
        self.art = Art(field_of(day), self.pet)
        self.hud = Hud(self.art)
        self.world = self.fx = self.scene = None

    def begin(self):
        """소개를 넘김: 날짜를 정하고 판을 시작함. 소개를 켜 둔 사이 날짜가 바뀌었으면 새 들판을 다시 소개함"""
        if not self.intro or not self.art.ready:
            return
        day = self.today()
        if day != self.field_day:
            self.prepare(day)
            self.intro_t = 0.0
            return
        if self.art.pet_id != self.pet:     # 소개에서 동물을 바꿈: 동물 그림만 다시 구움
            self.art.pet_id = self.pet
            self.art._pet()
        self.intro = False
        self.world = World(self.art.field, self.rng)
        self.fx = Fx()                      # 이펙트는 따로 난수를 씀 (판의 난수를 건드리지 않게)
        if self.scene is None:
            self.scene = Scene(self.art)
        self.costs, self.acc = [], 0.0
        self.cheated = False
        self.new_best = False
        self.shown, self.hover = "play", 0
        self.pick_t = self.chest_t = self.end_t = 0.0
        self.cam = self.camera()
        self.release()
        self.running, self.paused = True, False
        self.limit.start()
        self._last = self.clock()
        self.began.emit()

    def stop(self):
        """판을 그만둠 (끝 알림 없이)"""
        self.running = self.paused = self.intro = False
        self.timer.stop()
        self.limit.stop()
        self.pause_btns.hide()
        self.release()
        sound.hold(self, False)

    def forget(self):
        """창을 닫음: 그림을 놓아 주고 다음에는 소개부터"""
        self.stop()
        if self.art is not None:
            self.art.forget()
        self.art = self.hud = self.world = self.fx = self.scene = self.frame = None
        self.field_day = None
        self.local_end = False

    def camera(self):
        w = self.world
        return spawn.camera(w.x, w.y, w.map.size * CELL)

    def tick(self):
        now = self.clock()
        dt = 0.0 if self._last is None else now - self._last
        self._last = now
        self.advance(dt)

    def advance(self, dt):
        """화면 시간 dt초 (한 번에 MAX_FRAME 까지)"""
        if self.paused or not (self.running or self.intro):
            return
        began = time.perf_counter()
        dt = max(0.0, min(B.MAX_FRAME, dt))
        if self.intro:
            self.introduce(dt)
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

    def play(self, dt):
        w, fx = self.world, self.fx
        if w.state == "play":
            self.acc += dt * fx.time_scale
            h = self.held
            inp = Input(("right" in h) - ("left" in h), ("down" in h) - ("up" in h))
            while self.acc >= B.STEP - EPS and w.state == "play":
                self.acc -= B.STEP
                events = w.step(B.STEP, inp)
                sound.events(self, "day_field", events)
                self.cam = self.camera()
                was = fx.time_scale
                fx.feed(events, w, self.cam)
                if fx.time_scale < was:     # 방금 히트스톱·느린 동작이 걸림: 그 전 빠르기로 모은 남은 몫만 버림
                    self.acc = 0.0          # (느린 동작이 이어지는 동안에는 버리지 않아 화면 빠르기와 상관없이 같게 흐름)
                    break
            if w.state != "play":
                self.acc = 0.0
            self.check_best()
        elif w.state == "pick":
            self.pick_t += dt
        elif w.state == "chest":
            self.chest_t += dt
        else:
            self.end_t += dt
        fx.step(dt)
        self.sync()
        if w.state in ("over", "dusk") and self.end_t >= (DUSK_SECONDS if w.state == "dusk" else OVER_SECONDS):
            self.finish()

    def check_best(self):
        """판 도중 처음으로 이번 주 최고를 넘은 순간 금색 띠 한 번 (최고가 없으면 띄우지 않음)"""
        best = self.best_score
        if self.new_best or not best or best <= 0 or self.world.score <= best:
            return
        self.new_best = True
        self.fx.banner_gold(T.BEST_BANNER)

    def sync(self):
        """판의 상태가 바뀌었으면 그 화면의 시계를 처음부터"""
        s = self.world.state
        if s == self.shown:
            return
        self.shown = s
        if s == "pick":
            self.pick_t, self.hover = 0.0, 0
        elif s == "chest":
            self.chest_t = 0.0
        elif s in ("over", "dusk"):
            self.end_t = 0.0

    def settled(self):
        """승패가 정해져 쓰러짐·해 질 녘 연출만 남았는지 (이때 나가거나 닫아도 점수는 보냄)"""
        return self.running and self.world is not None and self.world.state in ("over", "dusk")

    def finish(self):
        """판이 끝남 (쓰러짐, 해 질 녘, 110분). 디버그 키를 쓴 판은 끝을 보내지 않고(서버 판은 열린 채 순위에 안 들어감) 이 화면에 결과만"""
        if not self.running:
            return
        w = self.world
        self.stop()
        if self.cheated:
            self.local_end = True
            self.field.update()
            return
        self.ended.emit(int(w.score), w.counts(), float(w.time))

    # ----- 멈춤 -----
    def pause(self):
        self.release()
        if not self.running or self.paused or self.settled():      # 끝난 판은 멈추지 않고 결과로
            return
        self.paused = True
        self.timer.stop()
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
        self.acc = 0.0
        self._last = self.clock()
        self.timer.start()
        self.focus_input()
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
        """누르고 있던 키를 모두 놓음"""
        self.held.clear()

    def key_down(self, place, key):
        """누른 키를 씀. 이 화면이 쓰지 않는 키면 False"""
        if key == Qt.Key_Escape:
            if self.intro or self.local_end:
                self.quit_asked.emit()
            elif self.paused:
                self.resume()
            elif self.running:
                self.pause()
            else:
                return False
            return True
        if self.intro:
            if key in PICK_KEYS:
                self.begin()
            elif place in ("left", "right"):
                self.step_pet(-1 if place == "left" else 1)
            else:
                return False
            return True
        if not self.running or self.paused:
            return False
        if key in DEBUG_KEYS:
            return self.debug_key(key)
        if place:
            self.held.add(place)
        w = self.world
        if w.state == "pick":
            if place in ("left", "right"):
                if self.pick_t >= B.CARD_LOCK and w.offers:
                    self.hover = (self.hover + (-1 if place == "left" else 1)) % len(w.offers)
            elif Qt.Key_1 <= key <= Qt.Key_3:
                self.choose(int(key) - int(Qt.Key_1))
            elif key in PICK_KEYS:
                self.choose(self.hover)
            elif not place:
                return False
            return True
        if w.state == "chest" and key in PICK_KEYS:
            self.skip_chest()
            return True
        return bool(place)

    def step_pet(self, d):
        """소개에서 함께 갈 동물을 옆으로 바꿈"""
        if len(self.pets) >= 2:
            self.set_pet((self.pick_i + d) % len(self.pets))

    def set_pet(self, i):
        """소개에서 함께 갈 동물을 고르고 기억함. 다른 화면에 상관없는 설정이라 바뀜은 알리지 않고 저장할 것으로만 표시
        (누를 때마다 기본 창 전체를 다시 맞추지 않게, 자동 저장이 곧 씀)"""
        if i == self.pick_i or not 0 <= i < len(self.pets):
            return
        self.pick_i = i
        self.ctl.settings[PET_KEY] = self.pet
        self.ctl.unsaved = True
        self.field.update()

    def card_at(self, pos):
        x, y = self.field_pos(pos)
        n = len(self.world.offers)
        return next((i for i in range(n) if card_rect(i, n).contains(x, y)), -1)

    def field_pos(self, pos):
        """위젯 좌표 -> 480x400 좌표"""
        k = self.field.width() / W
        return int(pos.x() / k), int(pos.y() / k)

    def press(self, pos):
        if self.intro:
            # 동물 칸은 고르기만 하고, 출발은 출발 글자를 눌렀을 때만 (실수로 누른 클릭이 바로 출발이 되지 않게, 이슈 #295)
            x, y = self.field_pos(pos)
            j = next((j for j in pet_span(len(self.pets), self.pick_i) if pet_rect(j, self.pick_i).contains(x, y)), -1)
            if j >= 0:
                self.set_pet(j)
            elif START_RECT.contains(x, y):
                self.begin()
        elif self.paused:
            self.resume()
        elif self.running and self.world.state == "pick":
            self.choose(self.card_at(pos))
        elif self.running and self.world.state == "chest":
            self.skip_chest()

    def point(self, pos):
        if self.running and not self.paused and self.world.state == "pick" and self.pick_t >= B.CARD_LOCK:
            i = self.card_at(pos)
            if i >= 0:
                self.hover = i

    def choose(self, i):
        """카드 i 번째를 고름. 카드가 뜬 뒤 CARD_LOCK 초 동안은 받지 않음 (걷다가 실수로 고르지 않게)"""
        w = self.world
        if w.state != "pick" or self.pick_t < B.CARD_LOCK or not w.pick(i):
            return
        sound.sfx(self, "df_card")
        if w.state == "pick":               # 레벨이 더 남음: 새 카드도 잠깐 잠금
            self.pick_t, self.hover = 0.0, 0
        self.sync()
        self.field.update()

    def skip_chest(self):
        """상자 연출 중이면 끝까지 넘기고, 끝났으면 받고 이어 함"""
        w = self.world
        done = chest_done(len(w.chest_items) or 1)
        if self.chest_t < done:
            self.chest_t = done
        else:
            w.take_chest()
            self.sync()
        self.field.update()

    def debug_on(self):
        """이 화면을 띄운 기본 창이 디버그 모드인지 (exe 에서는 늘 아님)"""
        win = self.window()
        main = win.parent() if win is not self else None
        return bool(getattr(main, "debug", False))

    def debug_key(self, key):
        """F5 시간 +1분, F6 레벨업, F7 큰 상자 (디버그 모드, 버티는 중에만). 쓴 판은 기록하지 않음"""
        w = self.world
        if not self.debug_on() or w.state != "play":
            return False
        self.cheated = True
        if key == Qt.Key_F5:
            w.time = min(w.time + DEBUG_SKIP, B.LIMIT_SECONDS - B.STEP)
        elif key == Qt.Key_F6:
            w.level += 1
            w.pending.append(w.level)
        else:
            w.add_item(w.x, w.y, "chest", big=True)
        return True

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
        self.big_btn.setText(NT.SMALL_TEXT if on else NT.BIG_TEXT)
        set_tip(self.big_btn, NT.SMALL_TIP if on else NT.BIG_TIP if fits else NT.NO_BIG_TIP)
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
        """마당에 한 프레임. 크게 볼 때는 480x400 에 다 그린 뒤 한 번에 키움 (가까운 픽셀)"""
        began = time.perf_counter()
        if self.art is None or self.hud is None:
            p.fillRect(rect, QColor(40, 60, 30))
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
        """480x400 한 장: 소개, 또는 장면과 그 위의 글자·카드·상자·끝 화면"""
        if self.intro or self.world is None:
            left = len(self.art.jobs) / self.art.total if self.art.total else 0.0
            self.hud.draw_intro(p, self.art.field, self.pets, self.pick_i, left, self.intro_t)
            return
        w, fx, hud = self.world, self.fx, self.hud
        self.scene.draw(p, w, fx, self.cam)
        hud.draw(p, w, fx, self.best_score)
        if w.state == "pick":
            hud.draw_cards(p, w, self.pick_t, self.hover)
        elif w.state == "chest":
            hud.draw_chest(p, w, self.chest_t)
        elif w.state == "dusk":
            hud.draw_dusk(p, max(fx.dusk_t, self.end_t))
        elif w.state == "over":
            hud.draw_over(p, self.end_t, w, self.new_best)
        if self.paused:
            p.fillRect(0, 0, W, H, QColor(13, 10, 30, 190))
            hud.text(p, W // 2, H // 2 - 44, NT.PAUSED, 33, CREAM, 0)
        elif self.local_end:
            band = QRect(0, H - 92, W, 64)
            p.fillRect(band, QColor(13, 10, 30, 200))
            hud.text(p, W // 2, band.y() + 10, f"{w.score:,}점", 22, GOLD, 0)
            hud.text(p, W // 2, band.y() + 40, DEBUG_NOTE, 11, GREY, 0)

    def watch(self, seconds):
        """느린 컴퓨터면 이펙트를 줄임 (그 판이 끝날 때까지)"""
        if self.fx is None or self.fx.low:
            return
        self.costs.append(seconds * 1000)
        if len(self.costs) >= SLOW_FRAMES:
            if math.fsum(self.costs) / len(self.costs) > SLOW_MS:
                QTimer.singleShot(0, self.go_low)
            self.costs = []

    def go_low(self):
        if self.fx is not None:
            self.fx.low = True
