"""밤의 농장 지키기 - 이펙트 (Fx). 규칙(World.step)이 돌려준 일어난 일을 보고 파편·폭발·자국·흔들림을 만듭니다.

여기에는 점수나 체력을 바꾸는 것이 없습니다. 판의 시간에 손대는 것은 scale 하나뿐이고(히트스톱·슬로모션),
화면이 World.step 에 넘기는 시간에 곱합니다. step(dt) 의 dt 는 실제 시간입니다."""
import math
import random

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPixmap, QRadialGradient

from ssalmeok.core.arcade.night_farm.maps import SIZE
from ssalmeok.core.balance import night_farm as B
from ssalmeok.ui.windows.arcade.night_farm.sprites import CELL

MAX_PARTS, MAX_CORPSES, MAX_CHUNKS, MAX_TEXTS, MAX_BOOMS = 160, 18, 40, 12, 9
AMBIENT = 54                    # 공중에 떠다니는 것(반딧불·눈·잎)의 수
BOX = 12.0                      # 그것들이 있는 플레이어 둘레 네모 한 변
ITEM_TEXT = {"hp": "체력 +20", "corn": "옥수수", "melon": "수박", "crate": "보급 상자!"}

# 맞거나 쓰러질 때 튀는 조각 색
GORE = {"hopper": ("#8fe03c", "#4d9430", "#d8f07a"), "crow": ("#f0cf62", "#c08a2c", "#8f2f3a"), "wasp": ("#f6b51e", "#4a2a2a", "#d8f3ff"),
        "bomber": ("#ff8a2a", "#ffd23e", "#33406a"), "boar": ("#8a5233", "#c98a5a", "#e8d7b8"), "mole": ("#5a5064", "#9a8c9c", "#f0b4b4"),
        "barrel": ("#6d7690", "#c8352b", "#ffd23e"), "pumpkin": ("#f58a1f", "#ffc83a", "#6f3f9a"), "queen": ("#f6b51e", "#b05ae0", "#d8f3ff"),
        "combine": ("#c8452b", "#8d93a8", "#ffc23a")}
KICK = ((15, 5.0), (5, 1.6), (24, 7.0))         # 무기마다 (총이 들리는 px, 화면 흔들림)
AMBIENT_OF = {"paddy": "firefly", "green": "firefly", "orchard": "leaf", "barn": "straw", "snow": "snow"}


class Fx:
    def __init__(self, art, rng=None):
        self.art = art
        self.rng = rng or random.Random()
        self.chunk_cache = {}
        self.reset()

    def reset(self):
        self.t = 0.0
        self.parts, self.booms, self.corpses, self.chunks = [], [], [], []
        self.texts, self.rings, self.tracers, self.zaps, self.shells = [], [], [], [], []
        self.banner = None                      # [제목, 아랫줄, 남은 초, 전체 초]
        self.freeze = self.slow = 0.0
        self.shake = self.kick = self.fov = self.light = 0.0
        self.hurt = self.hurt_ang = self.heal = self.hit_mark = self.kill_mark = 0.0
        self.bob = self.sway = self.heat = self.red = self.flash = 0.0
        self.spin = 0                           # 옥수수 총열이 돈 횟수
        self.since_shot = 9.0
        self.muzzle, self.muzzle_rot = 0, 0.0
        self.shown_score, self.shown_hp = 0.0, 100.0
        self.storm = self.rng.uniform(3, 8)     # 다음 번개까지
        self.ended = 0.0                        # 쓰러지거나 새벽이 온 뒤 흐른 초
        self.dirt = 0.0
        self.ambient = [[self.rng.uniform(0, BOX), self.rng.uniform(0, BOX), self.rng.uniform(0.05, 1.5), self.rng.uniform(0, math.tau)]
                        for _ in range(AMBIENT)]
        self.ambient_kind = AMBIENT_OF[self.art.night.map_id]
        self.floor = QPixmap.fromImage(self.art.floor) if self.art.floor is not None else QPixmap(SIZE * CELL, SIZE * CELL)

    @property
    def scale(self):
        """판의 시간에 곱하는 값: 0 멈칫, 0.35 느리게, 1 보통"""
        return 0.0 if self.freeze > 0 else 0.35 if self.slow > 0 else 1.0

    # ── 만들기 ────────────────────────────────────────────
    def part(self, x, y, z, vx, vy, vz, life, size, color, glow=False):
        if len(self.parts) < MAX_PARTS:
            self.parts.append([x, y, z, vx, vy, vz, life, life, size, QColor(color), glow])

    def spray(self, x, y, z, n, colors, power=1.0, glow=False, size=0.05, life=0.7):
        r = self.rng
        for _ in range(n):
            a, v = r.uniform(0, math.tau), r.uniform(0.4, 2.6) * power
            self.part(x, y, z, math.cos(a) * v, math.sin(a) * v, r.uniform(0.4, 3.2) * power, r.uniform(0.5, 1) * life,
                      r.uniform(0.6, 1.3) * size, r.choice(colors), glow)

    def boom(self, name, x, y, z, size, seconds):
        if len(self.booms) >= MAX_BOOMS:
            self.booms.pop(0)
        self.booms.append([x, y, z, 0.0, seconds, self.art.fx[name], size])

    def text(self, x, y, z, s, color, big=False, life=0.8):
        if len(self.texts) >= MAX_TEXTS:
            self.texts.pop(0)
        self.texts.append([x, y, z, 0.0, life, s, color, big])

    def say(self, title, sub="", seconds=2.0):
        self.banner = [title, sub, seconds, seconds]

    def stain(self, x, y, r, color, alpha, spots=1):
        """바닥에 남는 자국. 판이 끝날 때까지 남음"""
        if not (0 < x < SIZE and 0 < y < SIZE) or self.floor.isNull():
            return
        p = QPainter(self.floor)
        p.setPen(Qt.NoPen)
        for _ in range(spots):
            c = QPointF((x + self.rng.uniform(-1, 1) * r * (spots > 1)) * CELL, (y + self.rng.uniform(-1, 1) * r * (spots > 1)) * CELL)
            rr = r * CELL * (self.rng.uniform(0.2, 0.6) if spots > 1 else 1)
            q = QColor(color)
            g = QRadialGradient(c, rr)
            q.setAlpha(alpha)
            g.setColorAt(0, q)
            g.setColorAt(0.6, q)
            q.setAlpha(0)
            g.setColorAt(1, q)
            p.setBrush(g)
            p.drawEllipse(c, rr, rr)
        p.end()

    def chunks_of(self, kind):
        """쓰러지는 그림을 여섯 조각으로 (처음 한 번만 자름)"""
        if kind not in self.chunk_cache:
            img = self.art.sheets[kind].src[-2]
            w, h = img.width() // 2, img.height() // 3
            self.chunk_cache[kind] = [QPixmap.fromImage(img.copy(i % 2 * w, i // 2 * h, w, h)) for i in range(6)]
        return self.chunk_cache[kind]

    def quake(self, power, x=None, y=None, world=None):
        if world is not None:
            power *= max(0.15, 1 - math.hypot(x - world.x, y - world.y) / 12)
        self.shake = min(16.0, max(self.shake, power))

    # ── 일어난 일 -> 이펙트 ───────────────────────────────
    def feed(self, events, w):
        for ev in events:
            getattr(self, "on_" + ev[0], self.nothing)(w, *ev[1:])

    def nothing(self, w, *_):
        pass

    def on_shot(self, w, gun):
        r = self.rng
        kick, shake = KICK[gun]
        self.kick = min(34.0, self.kick + kick)
        self.quake(shake)
        self.since_shot = 0.0
        self.muzzle, self.muzzle_rot = r.randrange(4), r.uniform(0, 360)
        self.light = max(self.light, (1.0, 0.55, 1.0)[gun])
        if gun == 1:
            self.heat = min(1.0, self.heat + 0.05)
            self.spin += 1
        if gun < 2 and len(self.shells) < 24:
            size = 5 if gun == 0 else 3
            self.shells.append([262 + r.uniform(-6, 6), 300 + r.uniform(-6, 6), r.uniform(90, 190), r.uniform(-260, -150),
                                r.uniform(0, 360), r.uniform(-700, 700), "#d9463a" if gun == 0 else "#e8b83a", size])

    def on_trace(self, w, x, y, z, kind):
        if len(self.tracers) < 12:
            self.tracers.append([x, y, z, 0.06])
        if kind is None:
            self.spray(x, y, z, 2, ("#ffd98a", "#b8a896", "#ffffff"), 0.6, True, 0.03, 0.3)
        else:
            self.spray(x, y, z, 2, GORE[kind], 0.8, False, 0.05)

    def on_dmg(self, w, e, d, src):
        self.hit_mark = 0.12
        if e.k == "barrel":
            return
        self.text(e.x + self.rng.uniform(-0.2, 0.2), e.y + self.rng.uniform(-0.2, 0.2), e.z + e.size * 0.95, str(max(1, round(d))),
                  "#ffcf4a" if d >= 60 else "#ffffff", d >= 60, 0.6)

    def on_kill(self, w, e, points, src):
        r = self.rng
        self.kill_mark = 0.22
        self.freeze = max(self.freeze, 0.12 if e.boss else 0.045 if e.elite or src == "explode" else 0.022)
        x, y = e.x, e.y
        self.text(x, y, e.z + e.size, f"+{points:,}", "#ffe06a", e.elite or e.boss, 1.0)
        self.spray(x, y, e.z + e.size * 0.5, 34 if e.boss else 13, GORE[e.k], 1.6 if src == "explode" else 1.1, size=0.07)
        self.stain(x, y, 0.45 * e.size, GORE[e.k][1], 110, 5)
        if e.boss:
            self.slow = 1.1
            self.quake(14)
            self.flash = 0.7
            for i in range(5):
                self.boom("boom", x + r.uniform(-0.8, 0.8), y + r.uniform(-0.8, 0.8), r.uniform(0.3, 1.8), r.uniform(1.6, 2.8), r.uniform(0.5, 0.9))
            self.rings.append([x, y, 0.0, 5.0])
            self.say(f"{B.BOSSES[e.k]['name']} 처치!", f"+{points:,}", 2.4)
        if src in ("explode", "boss") and not e.boss:
            self.boom("poof", x, y, e.z + e.size * 0.45, e.size * 1.5, 0.4)
            push = math.atan2(y - w.y, x - w.x)
            for pm in self.chunks_of(e.k):
                if len(self.chunks) < MAX_CHUNKS:
                    a, v = push + r.uniform(-1.2, 1.2), r.uniform(1, 4.5)
                    self.chunks.append([x, y, e.z + e.size * r.uniform(0.2, 0.8), math.cos(a) * v, math.sin(a) * v, r.uniform(1.5, 4.5),
                                        r.uniform(0, 360), r.uniform(-600, 600), r.uniform(0.9, 1.6), pm, e.size * 0.42])
        else:
            if len(self.corpses) >= MAX_CORPSES:
                self.corpses.pop(0)
            self.corpses.append([e.k, x, y, e.z, e.vx * 0.6, e.vy * 0.6, 0.0, e.size])
            self.boom("poof", x, y, e.z + e.size * 0.4, e.size * 0.9, 0.3)

    def on_explode(self, w, x, y, z, radius, src):
        self.boom("melon" if src == "melon" else "boom", x, y, z + 0.35, radius * 1.15, 0.62)
        self.boom("dust", x, y, 0.25, radius * 1.2, 0.8)
        self.spray(x, y, z + 0.2, 18, ("#ffd98a", "#ff8a2a", "#ffc23a") if src != "melon" else ("#ff5a4a", "#ffd0c0", "#3f9a3a"), 2.0, True, 0.05, 0.8)
        self.rings.append([x, y, 0.0, radius])
        self.stain(x, y, radius * 0.45, "#0b0812", 150)
        self.quake(11, x, y, w)
        self.light = max(self.light, 1.0 - math.hypot(x - w.x, y - w.y) / 14)
        self.freeze = max(self.freeze, 0.03)

    def on_hurt(self, w, d, x, y):
        self.hurt = min(1.0, max(self.hurt, 0.45 + d / 40))
        self.hurt_ang = math.atan2(y - w.y, x - w.x) - w.ang
        self.quake(3 + d / 5)

    def on_pickup(self, w, kind):
        self.heal = 0.8 if kind in ("hp", "crate") else 0.35
        a = w.ang
        self.text(w.x + math.cos(a) * 1.2, w.y + math.sin(a) * 1.2, 0.6, ITEM_TEXT[kind], "#8dff9a", False, 0.9)

    def on_wave(self, w, n, kind, gun):
        sub = f"새 무기: {B.GUNS[gun]['name']}" if gun is not None else B.WAVES[kind]["name"]
        self.say(f"웨이브 {n}", sub, 2.4)

    def on_clear(self, w, n):
        self.slow = max(self.slow, 0.25)

    def on_portal(self, w, x, y, kind):
        if kind in B.BOSSES:
            self.say(B.BOSSES[kind]["name"], "보스가 나타나요!", 2.6)
            self.quake(8)

    def on_spawn(self, w, e):
        self.spray(e.x, e.y, 0.2, 6, ("#c58aff", "#8a4ae0"), 1.2, True, 0.05, 0.5)
        self.boom("dust", e.x, e.y, 0.3, e.size * 1.1, 0.5)

    def on_zap(self, w, x0, y0, x1, y1):
        self.zaps.append([x0, y0, x1, y1, 0.0, self.rng.randrange(999)])

    def on_stun(self, w, e):
        self.quake(9 if e.boss else 5, e.x, e.y, w)
        self.boom("dust", e.x, e.y, 0.5, e.size * 1.3, 0.6)
        self.spray(e.x, e.y, 0.6, 10, ("#b8a896", "#ffe06a", "#ffffff"), 1.5)
        self.text(e.x, e.y, e.size + 0.1, "지금이에요! 피해 2배" if e.k == "combine" else "어질어질", "#8de0ff", e.k == "combine", 1.4)

    def on_slam(self, w, e):
        self.quake(6, e.x, e.y, w)

    def on_dig(self, w, x, y):
        self.spray(x, y, 0.1, 3, ("#6b4a34", "#8f6a48", "#3c2a22"), 0.8, False, 0.06, 0.5)

    def on_dash(self, w):
        self.fov = 1.0

    def on_over(self, w):
        self.say("", "", 0)
        self.slow, self.hurt = 2.0, 1.0
        self.quake(12)

    def on_dawn(self, w):
        self.say("새벽이 밝았어요", "농장을 지켜냈어요!", 4.0)
        self.flash = 0.8

    # ── 흐름 ──────────────────────────────────────────────
    def step(self, dt, w, turn=0.0):
        """실제 시간 dt 만큼. turn 은 이번 프레임에 돌린 각도(총이 따라 흔들림)"""
        self.freeze = max(0.0, self.freeze - dt)
        self.slow = max(0.0, self.slow - dt)
        self.t += dt
        g = dt * self.scale if self.scale else dt * 0.15        # 멈칫하는 동안에도 조금은 흐름
        near = min(1.0, dt * 9)
        self.shake *= math.exp(-dt * 9)
        self.kick *= math.exp(-dt * 11)
        self.fov *= math.exp(-dt * 7)
        self.light *= math.exp(-dt * 13)
        self.flash *= math.exp(-dt * 4)
        for name, speed in (("hurt", 1.9), ("heal", 1.8), ("hit_mark", 1), ("kill_mark", 1), ("heat", 0.6)):
            setattr(self, name, max(0.0, getattr(self, name) - dt * speed))
        self.since_shot += dt
        self.sway += (max(-26.0, min(26.0, -turn * 260)) - self.sway) * near
        self.bob += math.hypot(w.vx, w.vy) * dt * 2.3 * (w.dash <= 0)
        self.red += ((1.0 if w.boss else 0.0) - self.red) * min(1.0, dt * 1.6)
        self.shown_score += (w.score - self.shown_score) * near
        self.shown_hp += (w.hp - self.shown_hp) * min(1.0, dt * 4)
        if w.state in ("over", "dawn"):
            self.ended += dt
        if self.banner:
            self.banner[2] -= dt
            if self.banner[2] <= 0:
                self.banner = None
        self._flow(g, dt, w)
        self._weather(dt, w)

    def _flow(self, g, dt, w):
        fall, parts = 9.0 * g, []
        for q in self.parts:
            q[6] -= g
            if q[6] <= 0:
                continue
            q[0] += q[3] * g
            q[1] += q[4] * g
            q[2] += q[5] * g
            q[5] -= fall
            if q[2] < 0.02:
                q[2], q[5] = 0.02, -q[5] * 0.35
                q[3] *= 0.6
                q[4] *= 0.6
            parts.append(q)
        self.parts = parts
        for b in self.booms:
            b[3] += g
        self.booms = [b for b in self.booms if b[3] < b[4]]
        solid = w.map.solid
        for c in self.corpses:
            c[6] += g
            c[3] = max(0.0, c[3] - g * 2.2)
            if abs(c[4]) + abs(c[5]) > 0.05:
                x, y = c[1] + c[4] * g, c[2] + c[5] * g
                if solid(x, y, 0.2):
                    c[4] = c[5] = 0
                else:
                    c[1], c[2] = x, y
                c[4] *= math.exp(-g * 5)
                c[5] *= math.exp(-g * 5)
        self.corpses = [c for c in self.corpses if c[6] < 3.0]
        for c in self.chunks:
            c[8] -= g
            c[5] -= fall
            c[2] += c[5] * g
            if c[2] < 0.05:
                c[2], c[5] = 0.05, -c[5] * 0.4
                c[3] *= 0.6
                c[4] *= 0.6
                c[7] *= 0.5
            x, y = c[0] + c[3] * g, c[1] + c[4] * g
            if solid(x, y, 0.05):
                c[3], c[4] = -c[3] * 0.4, -c[4] * 0.4
            else:
                c[0], c[1] = x, y
            c[6] += c[7] * g
        self.chunks = [c for c in self.chunks if c[8] > 0]
        for t in self.texts:
            t[3] += dt
            t[2] += dt * 0.55
        self.texts = [t for t in self.texts if t[3] < t[4]]
        for r in self.rings:
            r[2] += dt / 0.45
        self.rings = [r for r in self.rings if r[2] < 1]
        for t in self.tracers:
            t[3] -= dt
        self.tracers = [t for t in self.tracers if t[3] > 0]
        for z in self.zaps:
            z[4] += dt
        self.zaps = [z for z in self.zaps if z[4] < 0.22]
        for s in self.shells:
            s[0] += s[2] * dt
            s[1] += s[3] * dt
            s[3] += 900 * dt
            s[4] += s[5] * dt
        self.shells = [s for s in self.shells if s[1] < 420]
        self.dirt -= g
        if self.dirt <= 0:
            self.dirt = 0.05
            for e in w.en:
                if e.st == "charge":
                    self.spray(e.x, e.y, 0.1, 2, ("#8f7a66", "#b8a896", "#5a4a40"), 0.7, False, 0.08, 0.5)
                if e.burn > 0:
                    self.part(e.x, e.y, e.z + e.size * 0.5, self.rng.uniform(-0.4, 0.4), self.rng.uniform(-0.4, 0.4), 2.4, 0.4, 0.06, "#ff9a3a", True)

    def _weather(self, dt, w):
        kind, t = self.ambient_kind, self.t
        for a in self.ambient:
            if kind == "snow":
                a[2] -= dt * 0.42
                a[0] += math.sin(t + a[3]) * dt * 0.3
            elif kind == "leaf":
                a[2] -= dt * 0.22
                a[0] += math.sin(t * 1.4 + a[3]) * dt * 0.7
            elif kind == "straw":
                a[0] += dt * 0.5
                a[2] += math.sin(t + a[3]) * dt * 0.06
            else:
                a[0] += math.sin(t * 0.7 + a[3]) * dt * 0.5
                a[1] += math.cos(t * 0.5 + a[3] * 2) * dt * 0.5
            if a[2] < 0:
                a[2] = 1.5
        if "slip" in self.art.night.rule:               # 폭우: 가끔 번개
            self.storm -= dt
            if self.storm <= 0:
                self.storm = self.rng.uniform(5, 13)
                self.flash = 0.9
