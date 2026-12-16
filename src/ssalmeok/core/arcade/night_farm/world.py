"""밤의 농장 지키기 - 한 판의 규칙 (Qt 없음).

`World.step(dt, Input)` 이 한 프레임을 보내고 일어난 일을 튜플 목록으로 돌려줍니다. 화면(ui/windows/arcade/night_farm/)은
그것을 보고 이펙트를 만들고, 여기서는 그림을 모릅니다. state: play 싸우는 중 / pick 강화 고르기 / over 쓰러짐 / dawn 새벽(끝).

일어난 일: ("shot", 무기 번호) ("trace", x, y, z, 맞은 종류 또는 None) ("dmg", e, 피해, 까닭) ("kill", e, 점수, 까닭)
("explode", x, y, z, 반경, 출처) ("hurt", 피해, x, y) ("pickup", 종류) ("wave", n, 종류, 새 무기 번호 또는 None) ("clear", n)
("portal", x, y, 종류) ("spawn", e) ("zap", x0, y0, x1, y1) ("stun", e) ("slam", e) ("dig", x, y) ("dash",) ("over",) ("dawn",)"""
import math
from dataclasses import dataclass

from ssalmeok.core.arcade.night_farm.enemies import Enemy, think
from ssalmeok.core.arcade.night_farm.maps import MAPS
from ssalmeok.core.arcade.night_farm.upgrades import offer
from ssalmeok.core.arcade.night_farm.waves import wave_queue
from ssalmeok.core.balance import night_farm as B

MAX_STEP = 0.05             # 화면이 멎었다 돌아와도 한 번에 이만큼만 흐름
FIRST_WAIT = 1.2
SWAP_SECONDS = 0.34
AMMO_MAX = (0, 600, 40)
PAIN_DMG, PAIN_SECONDS = 20, 0.16


@dataclass
class Input:
    """한 프레임의 입력. turn 은 이번 프레임에 돌릴 각도(라디안), gun 은 바꿀 무기 번호"""
    fwd: int = 0
    side: int = 0
    turn: float = 0.0
    fire: bool = False
    dash: bool = False
    gun: int | None = None


class World:
    def __init__(self, night, rng):
        self.night, self.rng = night, rng
        self.map = MAPS[night.map_id]
        rule = night.rule
        self.mult = rule["mult"]
        self.enemy_speed = rule.get("speed", 1.0)
        self.shot_speed = rule.get("shot", 1.0)
        self.slip = rule.get("slip", 1.0)
        self.state = "play"
        self.ev = []
        self.time = 0.0
        # 플레이어
        self.x, self.y, self.ang = self.map.start
        self.vx = self.vy = 0.0
        self.max_hp = self.hp = float(B.PLAYER_HP)
        self.dash = self.dash_cd = 0.0
        self.bashed = set()
        # 무기
        self.gun, self.next_gun, self.swap = 0, None, SWAP_SECONDS
        self.have = [True, False, False]
        self.ammo = [B.GUNS[0]["ammo"], 0, 0]
        self.cd = 0.0
        # 점수
        self.score = self.kills = self.elites = self.bosses = 0
        self.combo = self.max_combo = 0
        self.combo_left = 0.0
        # 세상
        self.wave, self.wait = 0, FIRST_WAIT
        self.queue, self.portals, self.spawn_in = [], [], 0.0
        self.en, self.shots, self.bad, self.items, self.barrels = [], [], [], [], []
        self.owned, self.offers = {}, []
        self.flow, self.flow_in = self.map.flow(self.x, self.y), 0.0
        self.add_barrels(B.BARRELS * rule.get("barrels", 1))

    # ── 밖에서 보는 것 ────────────────────────────────────
    def counts(self):
        """서버에 보낼 횟수"""
        return {"wave": max(1, self.wave), "kills": self.kills, "elites": self.elites, "bosses": self.bosses}

    @property
    def boss(self):
        return next((e for e in self.en if e.boss), None)

    @property
    def combo_mult(self):
        return min(B.COMBO_MAX, 1 + self.combo // B.COMBO_STEP)

    @property
    def combo_seconds(self):
        return B.COMBO_SECONDS + 0.8 * self.owned.get("groove", 0) + self.night.rule.get("combo", 0.0)

    @property
    def melon_r(self):
        return B.MELON_R * (1 + 0.2 * self.owned.get("bigmelon", 0))

    # ── 한 프레임 ─────────────────────────────────────────
    def step(self, dt, inp):
        self.ev = []
        if self.state != "play" or dt <= 0:
            return self.ev
        dt = min(dt, MAX_STEP)
        self.time += dt
        self.ang = (self.ang + inp.turn) % math.tau
        self._move(dt, inp)
        self._guns(dt, inp)
        if self.combo and (self.en or self.portals):        # 적이 없는 동안은 콤보가 줄지 않음
            self.combo_left -= dt
            if self.combo_left <= 0:
                self.combo = 0
        self._waves(dt)
        self.flow_in -= dt
        if self.flow_in <= 0:
            self.flow, self.flow_in = self.map.flow(self.x, self.y), 0.25
        for e in list(self.en):
            if not e.dead and self.state == "play":
                think(self, e, dt)
        self._projectiles(dt)
        self._pickup(dt)
        self.en = [e for e in self.en if not e.dead]
        self.barrels = [b for b in self.barrels if not b.dead]
        if self.state == "play" and self.wave and self.wait <= 0 and not (self.queue or self.portals or self.en):
            self._clear()
        return self.ev

    def _move(self, dt, inp):
        c, s = math.cos(self.ang), math.sin(self.ang)
        m = math.hypot(inp.fwd, inp.side) or 1
        mx, my = (c * inp.fwd - s * inp.side) / m, (s * inp.fwd + c * inp.side) / m
        self.dash_cd = max(0.0, self.dash_cd - dt)
        self.dash = max(0.0, self.dash - dt)
        if inp.dash and self.dash_cd <= 0:
            if not (inp.fwd or inp.side):
                mx, my = c, s
            self.dash, self.dash_cd = B.DASH_SECONDS, B.DASH_COOLDOWN
            self.vx, self.vy = mx * B.DASH_SPEED, my * B.DASH_SPEED
            self.bashed = set()
            self.ev.append(("dash",))
        if self.dash <= 0:
            speed = B.PLAYER_SPEED * (1 + 0.1 * self.owned.get("swift", 0))
            k = min(1.0, dt * 12 * self.slip)
            self.vx += (mx * speed - self.vx) * k
            self.vy += (my * speed - self.vy) * k
        # 빠르게 움직여도 벽을 건너뛰지 않게 잘게 나눠 감
        n = max(1, math.ceil(math.hypot(self.vx, self.vy) * dt / 0.2))
        for _ in range(n):
            nx, ny = self.x + self.vx * dt / n, self.y + self.vy * dt / n
            if not self.map.solid(nx, self.y, B.PLAYER_R):
                self.x = nx
            if not self.map.solid(self.x, ny, B.PLAYER_R):
                self.y = ny
        if self.dash > 0 and self.owned.get("bash"):
            for e in self.en:
                if id(e) not in self.bashed and not e.under and math.hypot(e.x - self.x, e.y - self.y) < e.r + 0.6:
                    self.bashed.add(id(e))
                    self.damage(e, B.BASH_DMG * self.owned["bash"], self.vx * 0.4, self.vy * 0.4, "bash")

    # ── 무기 ──────────────────────────────────────────────
    def select(self, i):
        if i is not None and 0 <= i < len(B.GUNS) and self.have[i] and i != self.gun and self.next_gun is None:
            self.next_gun, self.swap = i, 0.0

    def _guns(self, dt, inp):
        self.cd = max(0.0, self.cd - dt)
        self.select(inp.gun)
        if self.swap < SWAP_SECONDS:
            self.swap += dt
            if self.next_gun is not None and self.swap >= SWAP_SECONDS / 2:
                self.gun, self.next_gun, self.cd = self.next_gun, None, 0.0
        if inp.fire and self.cd <= 0 and self.swap >= SWAP_SECONDS:
            self._shoot()

    def _shoot(self):
        i, g, rng = self.gun, B.GUNS[self.gun], self.rng
        if self.ammo[i] == 0:
            self.select(next((j for j in (1, 2, 0) if j != i and self.have[j] and self.ammo[j]), 0))
            return
        if self.ammo[i] > 0:
            self.ammo[i] -= 1
        self.cd = g["cd"] * (0.85 ** self.owned.get("pump", 0) if i == 0 else 1)
        self.ev.append(("shot", i))
        if i == 2:
            c, s = math.cos(self.ang), math.sin(self.ang)
            self.shots.append([self.x + c * 0.35, self.y + s * 0.35, 0.42, c * B.MELON_SPEED, s * B.MELON_SPEED, 0.0])
            return
        n = g["n"] + (3 * self.owned.get("pellets", 0) if i == 0 else 0)
        through = 1 + (self.owned.get("pierce", 0) if i == 1 else 0)
        hits = {}
        for j in range(n):
            if n == 1:
                off = rng.uniform(-1, 1) * g["spread"]
            else:
                off = (2 * j / (n - 1) - 1) * g["spread"] + rng.uniform(-0.02, 0.02)
            self._ray(self.ang + off, g["dmg"], through, hits)
        for e, d, ax, ay in hits.values():
            push = min(5.0, d / 14) * (0.15 if e.boss else 1)
            if i == 0 and self.owned.get("burn") and e.k != "barrel":
                e.burn = B.BURN_SECONDS
            self.damage(e, d, ax * push, ay * push, "gun")

    def _ray(self, a, dmg, through, hits):
        """총알 하나: 벽까지 가며 앞에서부터 through 마리를 맞힘. hits 에 {id: (e, 피해 합, 방향)} 로 모음"""
        ax, ay = math.cos(a), math.sin(a)
        wall = self.map.cast(self.x, self.y, ax, ay)[0]
        found = []
        for e in self.en + self.barrels:
            if e.dead or e.under:
                continue
            ex, ey = e.x - self.x, e.y - self.y
            z = ex * ax + ey * ay
            if 0 < z < wall and abs(ex * ay - ey * ax) < e.r:
                found.append((z, id(e), e))
        found.sort(key=lambda f: f[:2])
        for z, key, e in found[:through]:
            d = dmg * (1 if z < B.FAR else B.FAR_MULT)
            hits[key] = (e, hits[key][1] + d if key in hits else d, ax, ay)
            self.ev.append(("trace", self.x + ax * z, self.y + ay * z, e.z + e.size * self.rng.uniform(0.35, 0.7), e.k))
        if len(found) < through:
            z = wall - 0.06
            self.ev.append(("trace", self.x + ax * z, self.y + ay * z, self.rng.uniform(0.3, 0.7), None))

    # ── 피해 ──────────────────────────────────────────────
    def damage(self, e, d, hx=0.0, hy=0.0, src="gun"):
        if e.dead or e.under:
            return
        if e.k == "combine" and e.st == "stun":
            d *= 2
        e.hp -= d
        if src != "burn":
            e.hit = 0.0
            e.vx += hx
            e.vy += hy
            self.ev.append(("dmg", e, d, src))
            if d > PAIN_DMG and not (e.boss or e.elite or e.k == "barrel" or e.st in ("charge", "windup")):
                e.pain = PAIN_SECONDS
        if e.hp <= 0:
            self._kill(e, src)

    def _kill(self, e, src):
        e.dead = True
        if e.k == "barrel":
            self.explode(e.x, e.y, 0.4, B.BARREL["boom"], B.BARREL["dmg"], "barrel", 14)
            return
        self.kills += 1
        self.elites += e.elite
        self.bosses += e.boss
        self.combo += 1
        self.max_combo = max(self.max_combo, self.combo)
        self.combo_left = self.combo_seconds
        points = int(e.score * self.combo_mult * self.mult)
        self.score += points
        self.ev.append(("kill", e, points, src))
        if e.k == "bomber":
            self.explode(e.x, e.y, 0.3, B.BOMB_R, B.BOMB_DMG, "bomber", 8)
        if e.boss:
            self._boss_down(e)
        elif e.elite or self.rng.random() < B.DROP_CHANCE * self.night.rule.get("drop", 1.0):
            self.drop(e.x, e.y)
        if self.rng.random() < B.WISP_CHANCE * self.owned.get("wisp", 0):
            near = [(math.hypot(o.x - e.x, o.y - e.y), o) for o in self.en if not o.dead and not o.under]
            dist, o = min(near, key=lambda n: n[0], default=(99, None))
            if dist < B.WISP_R:
                self.ev.append(("zap", e.x, e.y, o.x, o.y))
                self.damage(o, B.WISP_DMG, src="wisp")

    def _boss_down(self, boss):
        """보스가 쓰러지면 부하도 모두 쓰러지고 아이템이 쏟아짐"""
        self.queue, self.portals, self.bad = [], [], []
        for o in self.en:
            if o is not boss and not o.dead:
                if o.under:
                    o.set("walk")
                self.damage(o, o.hp + 1, src="boss")
        for kind in ("hp", "hp", "corn", "corn", "melon", "melon"):
            x, y = boss.x + self.rng.uniform(-1, 1), boss.y + self.rng.uniform(-1, 1)
            if self.map.solid(x, y, 0.1):
                x, y = boss.x, boss.y
            self.items.append([x, y, kind, 0.0])

    def self_destruct(self, e):
        """폭탄먼지벌레가 스스로 터짐 (잡은 것으로 치지 않음)"""
        e.dead = True
        self.explode(e.x, e.y, 0.3, B.BOMB_R, B.BOMB_DMG, "bomber", e.dmg * 2)

    def explode(self, x, y, z, radius, dmg, src, to_player):
        """둘레에 피해. to_player 는 플레이어가 가운데 있을 때 받는 피해 (가장자리로 갈수록 줄고, 반경의 3/4 밖은 0)"""
        self.ev.append(("explode", x, y, z, radius, src))
        for e in self.en + self.barrels:
            q = math.hypot(e.x - x, e.y - y)
            if not e.dead and q < radius + e.r:
                f = 1 - 0.65 * q / (radius + e.r)
                push = 7 * f * (0.1 if e.boss else 1) / (q + 0.2)
                self.damage(e, dmg * f, (e.x - x) * push, (e.y - y) * push, "explode")
        d = math.hypot(x - self.x, y - self.y)
        if d < radius * 0.75:
            self.hurt(to_player * (1 - d / radius), x, y)

    def hurt(self, d, x, y):
        if self.dash > 0 or self.state != "play":
            return
        self.hp -= d
        self.ev.append(("hurt", d, x, y))
        if self.hp <= 0:
            self.hp = 0.0
            self.state = "over"
            self.ev.append(("over",))

    # ── 웨이브 ────────────────────────────────────────────
    def _waves(self, dt):
        if self.wait > 0:
            self.wait -= dt
            if self.wait > 0:
                return
            self._start(self.wave + 1)
        if not self.wave:
            return
        kind = self.night.waves[self.wave - 1]
        self.spawn_in -= dt
        room = B.MAX_ALIVE - len(self.en) - len(self.portals)
        if self.queue and self.spawn_in <= 0 and room > 0:
            if kind == "siege":                             # 사방에서 한꺼번에
                n = min(B.SIEGE_GROUP, room, len(self.queue))
                turn = self.rng.uniform(0, math.tau)
                for i in range(n):
                    self._portal(*self.queue.pop(0), turn + i * math.tau / n)
                self.spawn_in = 2.4
            else:
                first, less, least = B.SPAWN_GAP
                self._portal(*self.queue.pop(0))
                self.spawn_in = max(least, first - less * self.wave) * B.WAVES[kind]["gap"]
        for p in self.portals:
            p[2] += dt
            if p[2] >= B.PORTAL_SECONDS:
                e = Enemy(p[3], p[0], p[1], self.wave, p[4], self.rng)
                self.en.append(e)
                self.ev.append(("spawn", e))
        self.portals = [p for p in self.portals if p[2] < B.PORTAL_SECONDS]

    def _start(self, n):
        self.wave = n
        self.queue = wave_queue(self.night, n)
        self.spawn_in = 0.3
        kind, new = self.night.waves[n - 1], None
        for i, g in enumerate(B.GUNS):
            if g["wave"] <= n and not self.have[i]:
                self.have[i], self.ammo[i], new = True, g["ammo"], i
                self.next_gun, self.swap = i, 0.0
        self.add_barrels((4 if kind == "supply" else B.BARRELS_PER_WAVE) * self.night.rule.get("barrels", 1))
        if kind == "supply":
            for _ in range(B.SUPPLY_CRATES):
                x, y = self._place(2.5, 9.0, 0.4)
                self.items.append([x, y, "crate", 0.0])
        self.ev.append(("wave", n, kind, new))

    def _place(self, near, far, r, angle=None):
        """플레이어에게서 near~far 떨어진 빈자리. angle 을 주면 그쪽에 가까운 자리"""
        def spots(lo, hi, rr):
            return [p for p in self.map.free
                    if lo < math.hypot(p[0] - self.x, p[1] - self.y) < hi and not self.map.solid(p[0], p[1], rr)]

        found = spots(near, far, r) or spots(2.0, 99, r) or spots(0, 99, 0.2)
        if angle is not None:
            def off(p):
                return abs((math.atan2(p[1] - self.y, p[0] - self.x) - angle + math.pi) % math.tau - math.pi)
            found = sorted(found, key=off)[:4]
        return self.rng.choice(found)

    def _portal(self, kind, elite, angle=None):
        x, y = self._place(B.SPAWN_NEAR, B.SPAWN_FAR, 0.9 if kind in B.BOSSES else 0.4, angle)
        self.portals.append([x, y, 0.0, kind, elite])
        self.ev.append(("portal", x, y, kind))

    def _clear(self):
        n = self.wave
        self.score += int(B.WAVE_BONUS * n * self.mult)
        self.hp = min(self.max_hp, self.hp + 12 * self.owned.get("tough", 0))
        self.bad = []
        self.ev.append(("clear", n))
        if n >= B.LAST_WAVE:
            self.score += int(B.DAWN_BONUS * self.mult)
            self.state = "dawn"
            self.ev.append(("dawn",))
        else:
            self.offers = offer(self.night, n, self.owned)
            self.state = "pick"

    def pick(self, uid):
        """강화를 고르고 다음 웨이브로. 보여 준 것이 아니면 아무 일 없이 False"""
        if self.state != "pick" or uid not in self.offers:
            return False
        self.owned[uid] = self.owned.get(uid, 0) + 1
        if uid == "hearty":
            self.max_hp += 25
            self.hp = min(self.max_hp, self.hp + 25)
        self.offers, self.state, self.wait = [], "play", B.BREAK_SECONDS
        return True

    # ── 물건 ──────────────────────────────────────────────
    def add_barrels(self, n):
        most = B.BARRELS_MAX * self.night.rule.get("barrels", 1)
        for _ in range(n):
            if len(self.barrels) >= most:
                return
            x, y = self._place(3.0, 99.0, 0.4)
            if all(math.hypot(b.x - x, b.y - y) > 1.0 for b in self.barrels):
                self.barrels.append(Enemy("barrel", x, y))

    def drop(self, x, y):
        pool = ["hp"] if self.hp < self.max_hp * 0.95 else []
        pool += [k for i, k in ((1, "corn"), (2, "melon")) if self.have[i]]
        self.items.append([x, y, self.rng.choice(pool or ["hp"]), 0.0])

    def _gain(self, kind):
        if kind in ("hp", "crate"):
            self.hp = min(self.max_hp, self.hp + B.HEAL)
        more = 1 + 0.5 * self.owned.get("pouch", 0)
        for i, name in ((1, "corn"), (2, "melon")):
            if kind in (name, "crate") and self.have[i]:
                self.ammo[i] = min(AMMO_MAX[i], self.ammo[i] + int(B.GUNS[i]["pickup"] * more))
        self.ev.append(("pickup", kind))

    def _pickup(self, dt):
        if self.state != "play":
            return
        keep = []
        for it in self.items:
            it[3] += dt
            d = math.hypot(it[0] - self.x, it[1] - self.y)
            if 0.5 <= d < 1.8 and it[3] > 0.3 and self.map.sees(it[0], it[1], self.x, self.y):
                k = min(1.0, dt * 7)
                it[0] += (self.x - it[0]) * k
                it[1] += (self.y - it[1]) * k
            if d < 0.5:
                self._gain(it[2])
            elif it[3] < B.ITEM_SECONDS or it[2] == "crate":
                keep.append(it)
        self.items = keep

    def _projectiles(self, dt):
        shots, self.shots = self.shots, []
        for s in shots:
            s[5] -= dt * 1.6
            for _ in range(3):
                for i in range(3):
                    s[i] += s[i + 3] * dt / 3
                if s[2] < 0.05 or self.map.solid(s[0], s[1], 0.05) or any(
                        not e.dead and not e.under and math.hypot(e.x - s[0], e.y - s[1]) < e.r + 0.18
                        for e in self.en + self.barrels):
                    self.explode(s[0] - s[3] * 0.015, s[1] - s[4] * 0.015, max(0.2, s[2]), self.melon_r, B.GUNS[2]["dmg"], "melon", 14)
                    break
            else:
                self.shots.append(s)
        bad, self.bad = self.bad, []
        for b in bad:
            b[0] += b[2] * dt
            b[1] += b[3] * dt
            b[4] -= dt
            if math.hypot(b[0] - self.x, b[1] - self.y) < 0.38:
                self.hurt(b[5], b[0] - b[2], b[1] - b[3])
            elif self.map.solid(b[0], b[1], 0.04):
                self.ev.append(("trace", b[0] - b[2] * dt, b[1] - b[3] * dt, 0.5, None))
            elif b[4] > 0:
                self.bad.append(b)
