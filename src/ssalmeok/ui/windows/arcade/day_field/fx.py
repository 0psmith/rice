"""낮의 들판 지키기 - 이펙트 (Fx). 규칙(World.step)이 돌려준 일어난 일을 보고 파편·빛·숫자·흔들림을 만듭니다.

소리가 없으므로 이펙트가 손맛을 맡습니다. 여기에는 점수나 체력을 바꾸는 것이 없고, 판의 시간에 손대는 것은 time_scale 하나뿐입니다
(정예 처치 히트스톱 0.05초, 보스 처치 느린 동작 0.6초). 화면이 World.step 에 넘기는 시간에 곱합니다.
feed(events, world) 는 규칙이 한 번 돌 때마다, step(dt) 는 화면 한 프레임마다 실제 시간으로 부릅니다.
자리는 모두 맵 픽셀 좌표이고 z 는 땅에서 뜬 높이(px)입니다. 그림은 render.py 가 그립니다."""
import math
import random

from PySide6.QtGui import QColor

from ssalmeok.core.arcade.day_field import spawn
from ssalmeok.ui.windows.arcade.day_field.sprites import ENEMY_COLORS, GEM_COLORS
from ssalmeok.view.day_field import boss_banner, stage_banner, surge_banner

MAX_PARTS, MAX_NUMS, MAX_RINGS = 600, 40, 32
LOW_PARTS = MAX_PARTS // 3          # 느린 PC: 파티클 상한 1/3, 피해 숫자 없음
HITSTOP, SLOWMO = 0.05, 0.6          # 정예 처치 멈칫, 보스 처치 느린 동작 (초)
SLOW_SCALE = 0.3                     # 느린 동작 동안 판이 흐르는 빠르기
GRAVITY = 520.0                      # 파편이 떨어지는 가속 (px/s²)
NUM_LIFE = 0.7
BANNER_SECONDS = 2.8
STAGE_SECONDS = 1.0                   # 한계 단계 띠
SURGE_SECONDS = 1.2                   # 해충 떼 띠
GOLD_SECONDS = 2.0                    # 최고 기록 띠
MARGIN = 80                          # 화면 밖 이만큼까지는 이펙트를 만듦

# 파티클 모양 (render.py 가 그림)
SQUARE, GLOW, STAR, KERNEL, DROP, STREAK = range(6)
GOLD = ("#ffd23e", "#fff0a0", "#ffae2a")
STRAW = ("#e8c060", "#c89a3a", "#fff0b0")
DUST = ("#c8b08a", "#a89070", "#e8dcc0")
PUMPKIN = ("#ff9a3a", "#ffc23a", "#6ab04a")
PEPPER = ("#e03a20", "#ff6a3a", "#b02014")
WATERS = ("#6ad0ff", "#bff0ff", "#3a9ae0")
RAINBOW = ("#ff6a6a", "#ffb03a", "#ffe04a", "#6ae07a", "#5ab0ff", "#b07aff")

_COLORS = {}


def color(c):
    """같은 색 QColor 를 한 번만 만듦"""
    q = _COLORS.get(c)
    if q is None:
        q = _COLORS[c] = QColor(c)
    return q


class Fx:
    def __init__(self, rng=None):
        self.rng = rng or random.Random()
        self.low = False
        self.reset()

    def reset(self):
        self.t = 0.0
        self.parts, self.nums, self.rings, self.beams = [], [], [], []
        self.pops = {}                  # 상자가 튀어나온 자리 (x, y) -> 흐른 초
        self.banner = None              # [글, 남은 초, 전체 초]
        self.gold = None                # 금색 띠 (최고 기록) [글, 남은 초, 전체 초]
        self.freeze = self.slow = 0.0
        self.power = 0.0                # 흔들림 세기 (px)
        self.hurt = self.bright = self.flash = 0.0
        self.dusk_t = -1.0              # 해가 진 뒤 흐른 초 (아직이면 음수)
        self.w = self.cam = None
        self._ring = 0
        self._calls = 0
        self._gem_glow = 0.0

    # ── 밖에서 보는 것 ────────────────────────────────────
    @property
    def time_scale(self):
        """판의 시간에 곱하는 값: 0 멈칫(히트스톱), SLOW_SCALE 느린 동작, 1 보통"""
        return 0.0 if self.freeze > 0 else SLOW_SCALE if self.slow > 0 else 1.0

    @property
    def shake(self):
        """화면을 옮길 (dx, dy) px"""
        p = self.power
        if p < 0.05:
            return 0.0, 0.0
        return math.sin(self.t * 91.0) * p, math.cos(self.t * 67.0) * p

    @property
    def cap(self):
        return LOW_PARTS if self.low else MAX_PARTS

    # ── 만들기 ────────────────────────────────────────────
    def part(self, x, y, z, vx, vy, vz, life, size, c, kind=SQUARE, grav=1.0):
        q = [x, y, z, vx, vy, vz, life, life, size, color(c), kind, grav]
        if len(self.parts) < self.cap:
            self.parts.append(q)
        else:                                       # 꽉 찼으면 오래된 자리부터 덮음 (새 이펙트가 늘 보이게)
            self._ring = (self._ring + 1) % len(self.parts)
            self.parts[self._ring] = q

    def burst(self, x, y, n, colors, speed=120.0, up=150.0, life=0.6, size=3, kind=SQUARE, grav=1.0, z=6.0):
        """사방으로 튀는 n 개"""
        r = self.rng
        for _ in range(n):
            a, v = r.uniform(0, math.tau), r.uniform(0.3, 1.0) * speed
            self.part(x, y, z, math.cos(a) * v, math.sin(a) * v, r.uniform(0.4, 1.0) * up, r.uniform(0.6, 1.0) * life,
                      size * r.uniform(0.7, 1.3), r.choice(colors), kind, grav)

    def fan(self, x, y, angle, half, n, colors, speed, life, size, kind):
        """angle 쪽 부채꼴(반각 half)로 튀는 n 개"""
        r = self.rng
        for _ in range(n):
            a, v = angle + r.uniform(-half, half), r.uniform(0.35, 1.0) * speed
            self.part(x, y, 8, math.cos(a) * v, math.sin(a) * v, r.uniform(40, 120), r.uniform(0.6, 1.0) * life,
                      size, r.choice(colors), kind)

    def ring(self, x, y, r1, dur, c, width=3.0, r0=0.0, delay=0.0):
        if len(self.rings) >= MAX_RINGS:
            self.rings.pop(0)
        self.rings.append([x, y, r0, r1, -delay, dur, color(c), width])

    def num(self, x, y, value, style="white", big=False):
        if self.low:
            return
        if len(self.nums) >= MAX_NUMS:
            self.nums.pop(0)
        self.nums.append([x, y, 0.0, value, style, big, self.rng.uniform(-18, 18)])

    def quake(self, power):
        self.power = min(14.0, max(self.power, power))

    def say(self, text, seconds=BANNER_SECONDS):
        self.banner = [text, seconds, seconds]

    def banner_gold(self, text, seconds=GOLD_SECONDS):
        """금색 띠 (보스 띠와 다른 자리라 같이 떠도 겹치지 않음)"""
        self.gold = [text, seconds, seconds]
        self.bright = max(self.bright, 0.6)

    def seen(self, x, y):
        """카메라 안팎 MARGIN 안인지. 카메라는 feed 에 받은 cam, 없으면 마지막 world 로 셈. 둘 다 모르면 늘 참"""
        w = self.w
        if self.cam is not None:
            left, top = self.cam
        elif w is None:
            return True
        else:
            left, top = spawn.camera(w.x, w.y, w.map.size * 32)
        return left - MARGIN < x < left + 480 + MARGIN and top - MARGIN < y < top + 400 + MARGIN

    # ── 일어난 일 -> 이펙트 ───────────────────────────────
    def feed(self, events, world, cam=None):
        """World.step 이 돌려준 일들. cam: 화면 왼쪽 위 (x, y) (Scene.draw 에 넘기는 것과 같음, 없으면 world 로 셈)"""
        self.w, self.cam = world, cam
        for ev in events:
            fn = getattr(self, "on_" + ev[0], None)
            if fn is not None:
                fn(*ev[1:])
        self._ambient(world)

    def on_spawn(self, e):
        if not e.boss and self.seen(e.x, e.y):
            self.burst(e.x, e.y, 4, DUST, 50, 60, 0.4, 3)

    def on_boss_in(self, e):
        self.say(boss_banner(e.kind))
        self.quake(7)
        self.ring(e.x, e.y, 140, 0.7, "#ff5a4a", 5)
        self.ring(e.x, e.y, 90, 0.6, "#ffd23e", 3, delay=0.15)
        self.burst(e.x, e.y, 30, DUST, 200, 200, 0.9, 4)

    def on_hit(self, e, d, weapon):
        if not self.seen(e.x, e.y):                 # 화면 밖 피해 숫자가 보이는 숫자를 40개 상한에서 밀어내지 않게
            return
        v = max(1, round(d))
        self.num(e.x + self.rng.uniform(-6, 6), e.y - e.r - 4, v, "gold" if d >= 10 else "white", d >= 10)
        self.burst(e.x, e.y, 2, ("#ffffff", "#fff4c0"), 90, 60, 0.18, 2, STAR, 0.0, e.r * 0.6)

    def on_kill(self, e, points):
        if not self.seen(e.x, e.y):
            return
        body = ENEMY_COLORS.get(e.kind, DUST)
        if e.boss:
            return                                  # boss_kill 이 크게 터뜨림
        self.burst(e.x, e.y, 9, body, 150, 190, 0.7, 3.5 if e.r < 12 else 4.5)
        self.burst(e.x, e.y, 3, ("#ffffff",), 70, 40, 0.3, 10, GLOW, 0.0)
        self.ring(e.x, e.y, e.r * 1.8, 0.25, "#ffffff", 2)
        if e.elite:
            self.freeze = max(self.freeze, HITSTOP)
            self.burst(e.x, e.y, 18, GOLD, 220, 240, 0.9, 4)
            self.burst(e.x, e.y, 6, GOLD, 120, 120, 0.6, 18, GLOW, 0.2)
            self.ring(e.x, e.y, e.r * 3, 0.4, "#ffd23e", 4)
            self.quake(3)
            self.pops[(round(e.x), round(e.y))] = 0.0

    def on_boss_kill(self, e):
        self.freeze = max(self.freeze, 0.08)
        self.slow = max(self.slow, SLOWMO)
        self.flash = 1.0
        self.quake(13)
        body = ENEMY_COLORS.get(e.kind, DUST)
        self.burst(e.x, e.y, 70, body + GOLD, 320, 360, 1.4, 5)
        self.burst(e.x, e.y, 24, GOLD + ("#ffffff", "#ff9a3a"), 220, 260, 1.2, 26, GLOW, 0.15)
        for k, (r, c) in enumerate(((180, "#ffffff"), (130, "#ffd23e"), (240, "#ff9a3a"))):
            self.ring(e.x, e.y, r, 0.7, c, 6 - k, delay=k * 0.12)
        self.pops[(round(e.x), round(e.y))] = 0.0

    def on_gem(self, x, y, value):
        if self.seen(x, y):
            c = GEM_COLORS[0 if value < 5 else 1 if value < 25 else 2]
            self.burst(x, y, 2, (c, "#ffffff"), 40, 90, 0.4, 3, STAR, 1.0, 10)

    def on_pickup(self, kind):
        w = self.w
        if w is None:
            return
        if kind == "gem":
            if self._gem_glow <= 0:             # 한 프레임에 여럿을 먹어도 빛은 하나
                self._gem_glow = 0.05
                self.part(w.x, w.y, 14, 0, 0, 0, 0.25, 22, "#bfe8ff", GLOW, 0.0)
                self.burst(w.x, w.y, 2, ("#ffffff", "#bfe8ff"), 60, 40, 0.25, 2, STAR, 0.0, 14)
        elif kind == "food":
            self.num(w.x, w.y - 22, "+30", "green", True)
            self.burst(w.x, w.y, 14, ("#7dff8a", "#d8ffd8", "#ffffff"), 50, 90, 0.9, 3, STAR, -0.25, 10)
            self.ring(w.x, w.y, 40, 0.4, "#7dff8a", 3)
        elif kind == "magnet":
            self.ring(w.x, w.y, 320, 0.8, "#6ab8ff", 5)
            self.ring(w.x, w.y, 200, 0.6, "#ffffff", 2, delay=0.1)

    def on_merge(self, x, y):
        if self.seen(x, y):
            self.burst(x, y, 8, ("#c084ff", "#ffffff"), 70, 100, 0.5, 3, STAR, 0.5, 10)

    def on_level(self, n):
        w = self.w
        if w is None:
            return
        self.beams.append([w.x, w.y, 0.0, 0.8])
        self.ring(w.x, w.y, 110, 0.5, "#fff0a0", 5)
        self.ring(w.x, w.y, 70, 0.45, "#ffffff", 3, delay=0.08)
        self.burst(w.x, w.y, 26, GOLD + ("#ffffff",), 90, 220, 1.0, 3, STAR, -0.3, 8)
        self.bright = 1.0

    def on_chest(self, items, big):
        w = self.w
        if w is not None:
            self.burst(w.x, w.y, 20, GOLD, 120, 200, 0.8, 3, STAR, 0.3, 10)
            self.flash = max(self.flash, 0.5)

    def on_hurt(self, d):
        self.hurt = 1.0
        self.quake(3 + d / 4)
        w = self.w
        if w is not None:
            self.burst(w.x, w.y, 6, ("#ff6a5a", "#ffffff"), 110, 80, 0.3, 3, STAR, 0.0, 12)

    def on_swing(self, x, y, angle):
        if self.seen(x, y):
            t = angle + math.pi / 2
            self.fan(x, y, t, 0.5, 3, ("#ffffff", "#d8e8ff", "#a8c8ff"), 160, 0.22, 2, STAR)

    def on_splash(self, x, y, angle, r):
        self.fan(x, y, angle, 0.45, 16, WATERS, r / 0.45, 0.45, 3, DROP)

    def on_pop(self, x, y, r):
        if not self.seen(x, y):
            return
        self.ring(x, y, r, 0.3, "#fff4c0", 3)
        self.burst(x, y, 10, ("#fffaf0", "#fff0c0", "#ffe080"), r * 2.2, 260, 0.9, 4, KERNEL)
        self.burst(x, y, 2, ("#ffb03a",), 40, 30, 0.25, r * 0.9, GLOW, 0.0)
        self.quake(1.2)

    def on_sting(self, x, y):
        if self.seen(x, y):
            self.burst(x, y, 3, ("#ffe04a", "#ffffff"), 70, 40, 0.2, 2, STAR, 0.0, 6)

    def on_boom(self, x, y, r):
        self.ring(x, y, r * 1.1, 0.45, "#ff9a3a", 6)
        self.ring(x, y, r * 0.7, 0.35, "#ffffff", 3, delay=0.05)
        self.burst(x, y, 26, STRAW + ("#ff9a3a",), r * 3, 260, 0.9, 4)
        self.burst(x, y, 8, ("#ffb03a", "#ffd23e"), r, 80, 0.5, r * 0.8, GLOW, 0.1)
        self.quake(5)

    def on_quack(self, x, y):
        if self.seen(x, y):
            self.burst(x, y, 3, ("#ffffff", "#fff4d8"), 70, 60, 0.35, 3, STAR, 0.0, 8)

    def on_bounce(self, x, y):
        if self.seen(x, y):
            self.burst(x, y, 6, PUMPKIN + DUST[:1], 90, 160, 0.35, 3)

    def on_sprinkle(self, x, y, r):
        if self.seen(x, y):
            self.burst(x, y, 5, PEPPER, r * 1.6, 60, 0.4, 2, SQUARE, 0.2, 4)

    def on_zap(self, pts):
        for x, y in pts[1:]:
            if self.seen(x, y):
                self.burst(x, y, 4, ("#ffe04a", "#ffffff"), 110, 60, 0.25, 3, STAR, 0.0, 6)
        x, y = pts[1]
        if self.seen(x, y):
            self.burst(x, y, 1, ("#ffe04a",), 0, 0, 0.18, 40, GLOW, 0.0)
            self.quake(1.0)

    def on_slam(self, x, y, r):
        self.ring(x, y, r, 0.45, "#c8a878", 7)
        self.ring(x, y, r * 0.6, 0.35, "#ffffff", 3, delay=0.05)
        self.burst(x, y, 26, DUST, r * 2.6, 120, 0.8, 5)
        self.quake(9)

    def on_stun(self, e):
        self.burst(e.x, e.y - e.r, 8, ("#ffe04a", "#ffffff"), 90, 140, 0.8, 4, STAR, 0.4, e.r)
        self.burst(e.x, e.y, 14, DUST, 160, 100, 0.7, 5)
        self.quake(6)

    def on_stage(self, n):
        """한계 단계가 오름: 가장자리가 잠깐 붉어지고 띠 1초 (보스 띠가 떠 있으면 그것을 덮지 않음)"""
        self.hurt = max(self.hurt, 0.7)
        if self.banner is None or self.banner[1] < 0.4:
            self.say(stage_banner(n), STAGE_SECONDS)

    def on_surge(self, kind, enemy):
        """해충 떼: 가장자리를 살짝 붉게, 띠는 보스 띠가 떠 있지 않을 때만"""
        self.hurt = max(self.hurt, 0.5)
        if self.banner is None or self.banner[1] < 0.4:
            self.say(surge_banner(kind, enemy), SURGE_SECONDS)

    def on_dusk(self):
        self.dusk_t = 0.0
        self.banner = None
        self.flash = max(self.flash, 0.6)
        w = self.w
        if w is None:
            return
        for e in w.en:
            if not e.dead and self.seen(e.x, e.y):
                self.burst(e.x, e.y, 3 if not e.boss else 30, ("#ffd23e", "#ffb0d0", "#ffffff"), 40, 70, 1.6, 10, GLOW, -0.08)

    def on_over(self):
        self.quake(10)
        self.hurt = 1.0

    # 판이 도는 동안 계속 나오는 것 ────────────────────────
    def _ambient(self, w):
        self._calls += 1
        c, r = self._calls, self.rng
        if c % 2 == 0:
            for s in w.shots:
                if s.kind == "bee" and self.seen(s.x, s.y):
                    self.part(s.x, s.y, 8, 0, 0, 0, 0.3, 2, "#ffe04a", SQUARE, 0.0)
        if c % 4 == 0:
            for e in w.en:
                if e.st == "charge" and not e.dead and self.seen(e.x, e.y):
                    self.burst(e.x, e.y + e.r * 0.6, 2, DUST, 40, 50, 0.4, 4 if e.boss else 3)
        rule = w.rule
        if "puddle_slow" in rule and c % 8 == 0 and w.puddles:
            x, y, pr = r.choice(w.puddles)
            if self.seen(x, y):
                self.ring(x + r.uniform(-20, 20), y + r.uniform(-20, 20), 10, 0.6, "#dff4ff", 1.5)
        if rule.get("wind") and c % 5 == 0:
            wx, wy = w.wind
            left, top = spawn.camera(w.x, w.y, w.map.size * 32)
            k = 1 / max(math.hypot(wx, wy), 1e-6)
            self.part(left + r.uniform(0, 480), top + r.uniform(0, 400), r.uniform(10, 40), wx * k * 260, wy * k * 260, 0,
                      r.uniform(0.6, 1.0), r.uniform(10, 18), r.choice(("#ffffff", "#e8f8d8")), STREAK, 0.0)
        if rule.get("gem", 1.0) > 1 and "puddle_slow" not in rule and c % 12 == 0:      # 풍년의 금빛 (소나기 날은 빗방울만)
            left, top = spawn.camera(w.x, w.y, w.map.size * 32)
            self.part(left + r.uniform(0, 480), top + r.uniform(0, 400), 0, r.uniform(-8, 8), 0, 30, 1.6, 2, r.choice(GOLD), STAR, 0.0)

    # ── 흐름 ──────────────────────────────────────────────
    def step(self, dt):
        """실제 시간 dt 만큼"""
        self.t += dt
        held = min(self.freeze, dt)                # 멈칫하는 동안은 느린 동작이 줄지 않음 (멈칫이 끝난 뒤 0.6초를 다 씀)
        self.freeze -= held
        self.slow = max(0.0, self.slow - (dt - held))
        self._gem_glow -= dt
        self.power *= math.exp(-dt * 9)
        if self.power < 0.05:
            self.power = 0.0
        self.hurt = max(0.0, self.hurt - dt * 2.2)
        self.bright = max(0.0, self.bright - dt * 2.5)
        self.flash = max(0.0, self.flash - dt * 3.0)
        if self.dusk_t >= 0:
            self.dusk_t += dt
        if self.banner:
            self.banner[1] -= dt
            if self.banner[1] <= 0:
                self.banner = None
        if self.gold:
            self.gold[1] -= dt
            if self.gold[1] <= 0:
                self.gold = None
        g = dt * (0.2 if self.freeze > 0 else 0.35 if self.slow > 0 else 1.0)
        fall, keep = GRAVITY * g, []
        for q in self.parts:
            q[6] -= g
            if q[6] <= 0:
                continue
            q[0] += q[3] * g
            q[1] += q[4] * g
            if q[11]:
                q[2] += q[5] * g
                q[5] -= fall * q[11]
                if q[2] < 0:
                    q[2], q[5] = 0.0, -q[5] * 0.35
                    q[3] *= 0.55
                    q[4] *= 0.55
            else:
                q[3] *= 1 - min(1.0, g * 3)
                q[4] *= 1 - min(1.0, g * 3)
            keep.append(q)
        self.parts = keep
        self._ring = 0
        for n in self.nums:
            n[2] += dt
        self.nums = [n for n in self.nums if n[2] < NUM_LIFE]
        for r in self.rings:
            r[4] += g
        self.rings = [r for r in self.rings if r[4] < r[5]]
        for b in self.beams:
            b[2] += dt
        self.beams = [b for b in self.beams if b[2] < b[3]]
        if self.pops:
            for k in list(self.pops):
                self.pops[k] += g
                if self.pops[k] > 1.0:
                    del self.pops[k]
