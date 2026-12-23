"""낮의 들판 지키기 - 한 판의 규칙 (Qt 없음). 설계 docs/plans/2026-12-20-낮의-들판-지키기.md,
끝없는 판(판 길이·보스 차례·점수) docs/plans/2026-12-20-낮의-들판-끝없는-판.md

`World.step(dt, Input)` 이 한 프레임을 보내고 일어난 일을 튜플 목록으로 돌려줍니다. 화면(ui/windows/arcade/day_field/)은
그것을 보고 이펙트를 만들고, 여기서는 그림을 모릅니다. 화면은 늘 STEP(1/60초)으로 부르고, 더 큰 dt 는 MAX_FRAME 으로 자릅니다.
state: play 버티는 중 / pick 레벨업 카드 고르기 / chest 보물상자 연출 / over 쓰러짐 / dusk 30분(LIMIT_SECONDS)이 되어 해가 짐(끝).
클리어는 없습니다. 5:00 뒤 1분마다 한계 단계가 오르고(spawn.stage), 보스는 spawn.boss_due 의 차례로 끝없이 나옵니다.
3:00부터는 해충 떼(spawn.surge_times: 포위와 몰이가 번갈아)가 와서 잘 피하는 사람도 체력이 빠집니다.

날짜로 정해지는 것(보스, 규칙, 물웅덩이, 바람 방향)은 Field·seed 로, 판마다 다른 것(카드, 상자, 적이 나오는 자리,
떨어지는 주먹밥·자석, 팝콘 자리)은 넘겨받은 rng 로 정합니다. 카드와 상자는 rng 로 뽑은 이번 판의 열쇠 deck 으로 섞습니다(cards.py).

일어난 일 (e 는 Enemy):
("spawn", e) 적이 나옴 ("boss_in", e) 보스가 나옴 ("hit", e, 피해, 무기 id) ("kill", e, 처치 점수(오늘의 배율 전))
("boss_kill", e) ("surge", "ring"|"pack", 몰이면 적 id) 해충 떼 ("gem", x, y, 값) 보석이 떨어짐 ("pickup", 종류 "gem"·"food"·"magnet") ("magnet",) 맵의 보석을 모두 끌어옴
("merge", x, y) 오래된 보석을 합친 자리 ("level", 새 레벨) ("chest", 내용 목록, 큰 상자인가) ("hurt", 피해)
("swing", x, y, 각도) 낫이 벰 ("splash", x, y, 각도, 길이) 물뿌리개 ("pop", x, y, 반지름) 팝콘 ("sting", x, y) 꿀벌
("boom", x, y, 반지름) 허수아비 ("quack", x, y) 오리가 침 ("bounce", x, y) 호박이 튕김 ("sprinkle", x, y, 반지름) 고춧가루를 뿌림
("zap", [(x, y), …]) 마른번개(하늘의 첫 점과 맞은 적들) ("slam", x, y, 반지름) 왕두꺼비 충격파 ("stun", e) 장수풍뎅이가 장애물에 박혀 기절
("stage", 새 한계 단계) ("dusk",) ("over",)

점수: (ALIVE_POINTS x 버틴 초(정수) + 처치 점수 합) x 오늘의 배율.
처치 점수: 일반 적·정예는 적 점수 x 시간 배율(heat: 1 + HEAT_PER_MIN x 지난 분), 보스는 이번 판에서 n번째로 잡은 보스 BOSS_SCORE x n.
배율은 합에 한 번 곱하고 소수점 아래는 버립니다(부동소수 오차는 소수 여섯째 자리에서 반올림한 뒤 버림).
처치는 무기로 잡은 것만 셉니다. 30:00 에 남은 적과 보스는 처치로 세지 않고 en 에 그대로 둡니다."""
import math
from dataclasses import dataclass

from ssalmeok.core.arcade import seed
from ssalmeok.core.arcade.day_field import enemies, spawn, weapons
from ssalmeok.core.arcade.day_field.cards import apply, chest, offer
from ssalmeok.core.arcade.day_field.enemies import Enemy
from ssalmeok.core.arcade.day_field.maps import CELL, MAPS
from ssalmeok.core.balance import day_field as B

FLOW_EVERY = 0.25           # 적이 따라갈 흐름 표를 다시 굽는 간격
BIG_R = 48                  # 칸 격자에서 찾을 때 더하는 여유 (가장 큰 적의 반지름 이상)
GRID = 64                   # 칸 격자 한 칸(px)
FLASH = 0.1                 # 맞은 적이 번쩍이는 시간
KNOCK = 8                   # 밀리는 속도 = 거리 x KNOCK (초당 8 로 줄어 거리만큼 밀림)
GEM_GOT = B.PLAYER_R + 6    # 보석이 이만큼 가까우면 먹음
GEM_PULL = (150, 900, 900)  # 끌려오는 보석의 처음 속도, 가속, 최고 속도


@dataclass
class Input:
    """한 프레임의 입력. dx, dy 는 -1·0·1 (대각선은 같은 속도로 맞춤)"""
    dx: int = 0
    dy: int = 0


class Gem:
    """바닥의 경험치 보석. pull 은 끌려오기 시작한 뒤 흐른 초 (0 이면 가만히 있음)"""
    __slots__ = ("x", "y", "value", "pull")

    def __init__(self, x, y, value):
        self.x, self.y, self.value, self.pull = x, y, value, 0.0


class Item:
    """바닥의 물건. kind 는 "food"(주먹밥) "magnet"(자석) "chest"(보물상자, big 이면 큰 상자)"""
    __slots__ = ("x", "y", "kind", "big")

    def __init__(self, x, y, kind, big=False):
        self.x, self.y, self.kind, self.big = x, y, kind, big


class World:
    def __init__(self, field, rng):
        self.field, self.rng = field, rng
        self.deck = rng.getrandbits(64)                              # 이번 판의 카드·상자 순서를 정하는 열쇠
        self.map = MAPS[field.map_id]
        self.rule = field.rule
        self.state = "play"
        self.ev = []
        self.time = 0.0
        # 캐릭터
        self.x, self.y = map(float, self.map.start_px)
        self.face, self.aim, self.moving = 1, 0.0, False         # aim: 바라보는 쪽(라디안, 물뿌리개·허수아비)
        self.owned = {field.start: B.START_WEAPONS[field.start]}      # 오늘의 시작 무기
        self.hp = float(B.PLAYER_HP)
        self.iframe = 0.0
        self.level, self.xp = 1, 0.0
        self.pending, self.offers = [], []                          # 아직 고르지 않은 레벨들
        self.chest_items, self.chest_big, self.chests = [], False, 0
        # 점수
        self.kills = self.elites = self.bosses = 0
        self.kill_points = 0
        # 세상
        self.en, self.shots, self.bad, self.gems, self.items = [], [], [], [], []
        self.grid = {}
        self.cd, self.blade = {}, 0.0
        self.spawning = True                                        # 시험이 끄는 스위치 (적·보스가 저절로 나옴)
        self.acc, self.elite_acc = {}, 0.0
        self.boss_next, self.ease = 0, 0.0
        self.surge_next = 0                                         # 다음 해충 떼 자리 번호
        self._stage = 0                                             # 마지막으로 알린 한계 단계
        self.flow, self.goal, self.flow_in, self._dirs = None, None, 0.0, {}
        strength = self.rule.get("wind", 0.0)
        a = seed.chance("day_field|wind", field.day) * math.tau
        self.wind = (math.cos(a) * strength, math.sin(a) * strength) if strength else (0.0, 0.0)
        self.puddles, self.puddle_cells = self._puddles()

    def _puddles(self):
        """소나기 날의 물웅덩이 [(x, y, 반지름)] 와 그 안에 든 칸. 자리는 날짜와 맵으로 정해짐"""
        if "puddle_slow" not in self.rule:
            return [], frozenset()
        free, out, cells = self.map.free, [], set()
        for i in range(B.PUDDLES * 3):
            cx, cy = free[seed.roll("day_field|puddle", self.field.day, self.map.id, i) % len(free)]
            x, y = cx * CELL + CELL / 2, cy * CELL + CELL / 2
            if any((x - p[0]) ** 2 + (y - p[1]) ** 2 < (3 * B.PUDDLE_R) ** 2 for p in out):
                continue
            out.append((x, y, B.PUDDLE_R))
            for gy in range(cy - 2, cy + 3):
                for gx in range(cx - 2, cx + 3):
                    if (gx - cx) ** 2 + (gy - cy) ** 2 <= (B.PUDDLE_R / CELL) ** 2:
                        cells.add((gx, gy))
            if len(out) == B.PUDDLES:
                break
        return out, frozenset(cells)

    # ── 밖에서 보는 것 ────────────────────────────────────
    def _passive(self, pid, key, base):
        n = self.owned.get(pid, 0)
        return B.PASSIVES[pid][min(n, B.ITEM_MAX) - 1][key] if n > 0 else base

    @property
    def max_hp(self):
        return B.PLAYER_HP + self._passive("rice", "hp", 0)

    @property
    def speed(self):
        return B.PLAYER_SPEED * self._passive("feet", "speed", 1.0)

    @property
    def pickup_r(self):
        return B.PICKUP_R * self._passive("magnet", "pickup", 1.0) * self.rule.get("pickup", 1.0)

    @property
    def dmg_mult(self):
        return self._passive("compost", "damage", 1.0)

    @property
    def cd_mult(self):
        return self._passive("busy", "cooldown", 1.0)

    @property
    def area_mult(self):
        return self._passive("wide", "area", 1.0)

    @property
    def hurt_mult(self):
        """받는 피해 배수 (밀짚모자)"""
        return self._passive("hat", "hurt", 1.0)

    @property
    def xp_next(self):
        return B.XP_BASE + self.level * B.XP_STEP

    @property
    def alive(self):
        """버틴 초 (정수, LIMIT_SECONDS 까지)"""
        return min(int(self.time), B.LIMIT_SECONDS)

    @property
    def stage(self):
        """한계 단계 (5:00 전 0)"""
        return spawn.stage(self.time)

    @property
    def heat(self):
        """시간 배율: 일반 적·정예 처치 점수에 곱함 (지난 분마다 HEAT_PER_MIN)"""
        return 1 + B.HEAT_PER_MIN * (self.alive // 60)

    @property
    def hp_pct(self):
        return min(max(int(100 * self.hp / self.max_hp), 0), 100)

    @property
    def score(self):
        return int(round((B.ALIVE_POINTS * self.alive + self.kill_points) * self.field.mult, 6))

    def counts(self):
        """서버에 보낼 횟수 (COUNT_KEYS 차례)"""
        return {"alive": self.alive, "kills": self.kills, "elites": self.elites, "bosses": self.bosses}

    def near(self, x, y, r):
        """(x, y) 에서 r + 적 반지름 안에 있는 살아 있는 적 (칸 격자로 찾음)"""
        reach = r + BIG_R
        x0, x1 = max(int(x - reach) >> 6, 0), min(int(x + reach) >> 6, 31)
        y0, y1 = max(int(y - reach) >> 6, 0), min(int(y + reach) >> 6, 31)
        grid, out = self.grid, []
        for gy in range(y0, y1 + 1):
            row = gy << 5
            for gx in range(x0, x1 + 1):
                lst = grid.get(row + gx)
                if lst:
                    for e in lst:
                        if not e.dead:
                            dx, dy, rr = e.x - x, e.y - y, r + e.r
                            if dx * dx + dy * dy < rr * rr:
                                out.append(e)
        return out

    def flow_dir(self, cx, cy):
        """지금 흐름 표에서 (cx, cy) 칸의 한 걸음 (칸마다 한 번만 계산)"""
        key = (cx, cy)
        got = self._dirs.get(key)
        if got is None:
            got = self._dirs[key] = self.map.step_dir(cx, cy, self.flow)
        return got

    # ── 한 프레임 ─────────────────────────────────────────
    def step(self, dt, inp):
        self.ev = []
        if self.state != "play" or dt <= 0:
            return self.ev
        dt = min(dt, B.MAX_FRAME)
        self.time = min(self.time + dt, B.LIMIT_SECONDS)
        if self.stage > self._stage:
            self._stage = self.stage
            self.ev.append(("stage", self._stage))
        self.iframe = max(0.0, self.iframe - dt)
        self.hp = min(self.max_hp, self.hp + B.REGEN * dt)
        self._move(dt, inp)
        if self.spawning:
            self._spawn(dt)
        self._flow(dt)
        self._build_grid()
        enemies.move(self, dt)
        enemies.feathers(self, dt)
        self._touch()
        if self.state != "play":
            return self.ev
        weapons.fire(self, dt)
        weapons.update(self, dt)
        self.en = [e for e in self.en if not e.dead]
        self._collect(dt)
        if len(self.gems) > B.GEM_MAX:
            self._merge()
        if self.time >= B.LIMIT_SECONDS:
            self.state, self.bad = "dusk", []
            self.ev.append(("dusk",))
        elif self.state == "play" and self.pending:
            self._menu()
        return self.ev

    def _move(self, dt, inp):
        dx, dy = max(-1, min(1, inp.dx)), max(-1, min(1, inp.dy))
        self.moving = bool(dx or dy)
        if not self.moving:
            return
        if dx:
            self.face = dx
        self.aim = math.atan2(dy, dx)
        step = self.speed * dt / math.hypot(dx, dy)
        n = 1 + int(step / 4)
        solid, r = self.map.solid, B.PLAYER_R
        for _ in range(n):
            nx, ny = self.x + dx * step / n, self.y + dy * step / n
            if not solid(nx, self.y, r):
                self.x = nx
            if not solid(self.x, ny, r):
                self.y = ny

    def _flow(self, dt):
        self.flow_in -= dt
        cell = (int(self.x) >> 5, int(self.y) >> 5)
        if self.flow is None or (self.flow_in <= 0 and cell != self.goal):
            self.flow, self.goal, self._dirs = self.map.flow_to(*cell), cell, {}
            self.flow_in = FLOW_EVERY

    def _build_grid(self):
        grid = {}
        for e in self.en:
            if not e.dead:
                k = (int(e.x) >> 6) + ((int(e.y) >> 6) << 5)
                lst = grid.get(k)
                if lst is None:
                    grid[k] = [e]
                    e.gi = 0
                else:
                    e.gi = len(lst)
                    lst.append(e)
        self.grid = grid

    def _touch(self):
        """적에 닿으면 피해 (맞은 뒤 IFRAME 동안은 무적)"""
        if self.iframe > 0:
            return
        for e in self.near(self.x, self.y, B.PLAYER_R):
            if e.st != "jump":
                self.hurt(e.dmg)
                return

    def hurt(self, d):
        if self.iframe > 0 or self.state != "play":
            return
        d *= self.hurt_mult
        self.hp -= d
        self.iframe = B.IFRAME
        self.ev.append(("hurt", d))
        if self.hp <= 0:
            self.hp = 0.0
            self.state = "over"
            self.ev.append(("over",))

    # ── 적이 나옴 ─────────────────────────────────────────
    def add(self, kind, x, y, elite=False, final=False, boss_hp=1.0, boss_dmg=1.0):
        """적·보스 하나를 (x, y) 에 둠. 체력은 지금 분·한계 단계만큼 오른 값, boss_hp·boss_dmg 는 보스 체력·피해 배수 (시험도 씀)"""
        e = Enemy(kind, x, y, self.alive // 60, self.rule.get("speed", 1.0), elite, final, self.rng,
                  stage=self.stage, boss_hp=boss_hp, boss_dmg=boss_dmg)
        self.en.append(e)
        self.ev.append(("spawn", e))
        return e

    def _count(self):
        return sum(1 for e in self.en if not e.dead)

    def _spawn(self, dt):
        t, alive = self.time, self._count()
        if t >= spawn.boss_due(self.boss_next):
            spot = spawn.ring_spot(self.map, self.x, self.y, B.COLLIDE_R, self.rng)
            if spot:
                far = max((e for e in self.en if not (e.dead or e.boss)), default=None,
                          key=lambda e: (e.x - self.x) ** 2 + (e.y - self.y) ** 2)
                if alive >= B.MAX_ALIVE and far:            # 꽉 찼으면 가장 먼 일반 적 하나를 치움 (처치 아님)
                    far.dead = True
                    alive -= 1
                kind, final, hp, dmg = self._boss_of(self.boss_next)
                e = self.add(kind, *spot, final=final, boss_hp=hp, boss_dmg=dmg)
                self.ev.append(("boss_in", e))
                self.boss_next += 1
                self.ease = B.BOSS_EASE_SECONDS
                alive += 1
        due = None
        while t >= spawn.surge_at(self.surge_next):                 # 밀린 자리는 마지막 하나만 (디버그로 시간을 건너뛸 때)
            due = self.surge_next
            self.surge_next += 1
        if due is not None and spawn.surge_on(spawn.surge_at(due)):
            alive = self._surge(due, alive)
        kinds = spawn.rate(t, self.field)
        self.elite_acc += spawn.elite_rate(t, self.field) * dt
        while self.elite_acc >= 1:
            self.elite_acc -= 1
            kind = self.rng.choices([k for k, _ in kinds], [r for _, r in kinds])[0]
            if alive < B.MAX_ALIVE and self._put(kind, True):
                alive += 1
        mult = B.BOSS_EASE if self.ease > 0 else 1.0
        self.ease -= dt
        for kind, r in kinds:
            acc = self.acc.get(kind, 0.0) + r * mult * dt
            while acc >= 1:
                acc -= 1
                if alive < B.MAX_ALIVE and self._put(kind, False):
                    alive += 1
            self.acc[kind] = acc

    def _surge(self, i, alive):
        """i번째 해충 떼를 내보내고 살아 있는 적 수를 돌려줌. 포위는 캐릭터 둘레에 틈 하나를 두고 고르게,
        몰이는 지금 나오는 적 중 가장 빠른 것이 화면 밖 한쪽에서 무리로. 꽉 찼으면 가장 먼 일반 적을 치움(처치 아님)"""
        t, minutes, rng = self.time, self.alive // 60, self.rng
        kinds = spawn.rate(t, self.field)
        size = self.map.size * CELL
        spots = []
        if spawn.surge_kind(i) == "ring":
            what = None
            n = B.SURGE_RING_N + B.SURGE_RING_PER_MIN * minutes
            start, span = rng.uniform(0, math.tau), math.tau - B.SURGE_GAP
            ring = [(k, B.HOT_WEIGHT if k in self.field.hot else 1.0) for k in B.SURGE_RING_KINDS]
            names_ = rng.choices([k for k, _ in ring], [r for _, r in ring], k=n)
            for j in range(n):
                a = start + B.SURGE_GAP + span * (j + 0.5) / n
                spots.append((names_[j], self.x + math.cos(a) * B.SURGE_RING_R, self.y + math.sin(a) * B.SURGE_RING_R))
        else:
            what = max((k for k, _ in kinds), key=lambda k: B.ENEMIES[k]["speed"])
            center = spawn.ring_spot(self.map, self.x, self.y, B.COLLIDE_R, rng)
            if center is None:
                return alive
            out = math.atan2(center[1] - self.y, center[0] - self.x)       # 캐릭터에서 먼 쪽 반원에만 흩음 (화면 밖에서 옴)
            for _ in range(B.SURGE_PACK_N + B.SURGE_PACK_PER_MIN * minutes):
                a, d = out + rng.uniform(-math.pi / 2, math.pi / 2), rng.uniform(0, B.SURGE_PACK_SPREAD)
                spots.append((what, center[0] + math.cos(a) * d, center[1] + math.sin(a) * d))
        ok = []
        for kind, x, y in spots:
            h = min(B.ENEMIES[kind]["r"], B.COLLIDE_R)
            if h < x < size - h and h < y < size - h and not self.map.solid(x, y, h):
                ok.append((kind, x, y))
        extra = alive + len(ok) - B.MAX_ALIVE
        if extra > 0:
            far = sorted((e for e in self.en if not (e.dead or e.boss)),
                         key=lambda e: (e.x - self.x) ** 2 + (e.y - self.y) ** 2, reverse=True)
            for e in far[:extra]:
                e.dead = True
                alive -= 1
        ok = ok[:max(B.MAX_ALIVE - alive, 0)]
        for kind, x, y in ok:
            e = self.add(kind, x, y)
            if what is not None:
                e.speed *= B.SURGE_PACK_SPEED
        self.ev.append(("surge", spawn.surge_kind(i), what))
        return alive + len(ok)

    def _boss_of(self, n):
        """n번째(0부터) 보스: (종류, 오늘의 보스처럼 부하를 부르는가, 체력 배수, 피해 배수). 중간 보스는 몸풀기라 MID_BOSS_HP·DMG 배,
        오늘의 보스, 그 뒤 한계 보스는 보스 3종을 오늘의 보스 다음 차례부터 돌려 쓰고 k번째(1부터)가 LIMIT_BOSS_HP^k 배"""
        if n == 0:
            return self.field.mid_boss, False, B.MID_BOSS_HP, B.MID_BOSS_DMG
        if n == 1:
            return self.field.boss, True, 1.0, 1.0
        ids = B.BOSS_IDS
        return ids[(ids.index(self.field.boss) + n - 1) % len(ids)], True, B.LIMIT_BOSS_HP ** (n - 1), 1.0

    def _put(self, kind, elite):
        h = min(B.ENEMIES[kind]["r"] * (B.ELITE_SIZE if elite else 1), B.COLLIDE_R)
        spot = spawn.ring_spot(self.map, self.x, self.y, h, self.rng)
        if spot is None:
            return False
        self.add(kind, *spot, elite=elite)
        return True

    def call(self, boss, kinds, n):
        """보스가 둘레에 부하를 부름 (살아 있는 부하 MINION_MAX, 모든 적 MAX_ALIVE 까지)"""
        alive = [e for e in self.en if not e.dead]
        n = min(n, B.MAX_ALIVE - len(alive), B.MINION_MAX - sum(1 for e in alive if e.minion))
        size = self.map.size * CELL
        for i in range(max(n, 0)):
            kind = kinds[i % len(kinds)]
            a, d = self.rng.uniform(0, math.tau), boss.r + self.rng.uniform(20, 60)
            x = min(max(boss.x + math.cos(a) * d, CELL), size - CELL)
            y = min(max(boss.y + math.sin(a) * d, CELL), size - CELL)
            if kind != "crow" and self.map.solid(x, y, B.COLLIDE_R):
                continue
            self.add(kind, x, y).minion = True

    # ── 피해와 처치 ───────────────────────────────────────
    def damage(self, e, d, weapon, px=0.0, py=0.0):
        """무기 weapon 이 적 e 에게 피해 d. (px, py) 는 밀어내는 거리. 체력이 다하면 처치.
        버티는 중(play)이 아니면(쓰러짐·해 질 녘 뒤, 카드·상자 고르는 중) 아무 일도 없음: 처치·점수가 그때 늘지 않게"""
        if e.dead or self.state != "play":
            return
        e.hp -= d
        e.flash = FLASH
        self.ev.append(("hit", e, d, weapon))
        if px or py:
            e.vx += px * KNOCK * e.knock
            e.vy += py * KNOCK * e.knock
        if e.hp <= 0:
            self._kill(e)

    def _kill(self, e):
        e.dead = True
        self.kills += 1
        self.elites += e.elite
        self.bosses += e.boss
        points = B.BOSS_SCORE * self.bosses if e.boss else e.points * self.heat
        self.kill_points += points
        self.ev.append(("kill", e, points))
        if e.boss:
            self.ev.append(("boss_kill", e))
            for _ in range(B.BOSS_GEMS):
                self.add_gem(e.x + self.rng.uniform(-30, 30), e.y + self.rng.uniform(-30, 30), B.GEM_VALUES[-1])
            self.add_item(e.x, e.y, "chest", big=True)
            return
        self.add_gem(e.x, e.y, B.ELITE_GEM if e.elite else B.ENEMIES[e.kind]["xp"])
        if e.elite:
            self.add_item(e.x, e.y, "chest")
        roll, food = self.rng.random(), B.FOOD_CHANCE * self.rule.get("food", 1.0) * self._passive("clover", "food", 1.0)
        if roll < food:
            self.add_item(e.x, e.y, "food")
        elif roll < food + B.MAGNET_CHANCE * self._passive("clover", "luck", 1.0):
            self.add_item(e.x, e.y, "magnet")

    # ── 보석과 물건 ───────────────────────────────────────
    def add_gem(self, x, y, value):
        self.gems.append(Gem(x, y, value))
        self.ev.append(("gem", x, y, value))

    def add_item(self, x, y, kind, big=False):
        """물건을 둠. 날던 까마귀가 장애물 위에서 죽었으면 가장 가까운 빈칸으로 옮겨 주울 수 있게"""
        if self.map.solid(x, y, B.PLAYER_R):
            cx, cy = min(self.map.free, key=lambda c: (c[0] * CELL + 16 - x) ** 2 + (c[1] * CELL + 16 - y) ** 2)
            x, y = cx * CELL + CELL / 2, cy * CELL + CELL / 2
        self.items.append(Item(x, y, kind, big))

    def _collect(self, dt):
        px, py = self.x, self.y
        r = self.pickup_r
        r2 = r * r
        speed0, accel, top = GEM_PULL
        keep, gain = [], 0
        for g in self.gems:
            dx, dy = px - g.x, py - g.y
            q = dx * dx + dy * dy
            if g.pull <= 0:
                if q >= r2:
                    keep.append(g)
                    continue
                g.pull = 1e-9
            g.pull += dt
            d = math.sqrt(q)
            v = min(top, speed0 + accel * g.pull) * dt
            if d <= GEM_GOT + v:
                gain += g.value
                self.ev.append(("pickup", "gem"))
                continue
            g.x += dx / d * v
            g.y += dy / d * v
            keep.append(g)
        self.gems = keep
        if gain:
            self.xp += gain * self.rule.get("gem", 1.0)
            while self.xp >= self.xp_next:
                self.xp -= self.xp_next
                self.level += 1
                self.pending.append(self.level)
                self.ev.append(("level", self.level))
        left = []
        for it in self.items:
            if (it.x - px) ** 2 + (it.y - py) ** 2 >= r2:
                left.append(it)
            elif it.kind == "chest":
                if self.state != "play":                   # 한 프레임에 상자 하나
                    left.append(it)
                    continue
                self.chest_items = chest(self.deck, self.chests, self.owned, it.big)
                self.chest_big = it.big
                self.chests += 1
                self.state = "chest"
                self.ev.append(("chest", self.chest_items, it.big))
            elif it.kind == "food":
                self.hp = min(self.max_hp, self.hp + B.FOOD_HEAL)
                self.ev.append(("pickup", "food"))
            else:
                for g in self.gems:
                    g.pull = max(g.pull, 1e-9)
                self.ev.append(("pickup", "magnet"))
                self.ev.append(("magnet",))
        self.items = left

    def _merge(self):
        """바닥 보석이 GEM_MAX 를 넘으면 끌려오지 않는 오래된 것부터 GEM_MERGE 개 남짓을 맨 앞 것 자리의 보석 하나로"""
        n = len(self.gems) - B.GEM_MAX + B.GEM_MERGE
        old = [g for g in self.gems if g.pull <= 0][:n]
        if len(old) < 2:
            return
        gone = set(map(id, old))
        big = Gem(old[0].x, old[0].y, sum(g.value for g in old))
        self.gems = [big] + [g for g in self.gems if id(g) not in gone]
        self.ev.append(("merge", big.x, big.y))

    # ── 카드와 상자 ───────────────────────────────────────
    def _gain(self, item):
        if item == B.FOOD_ID:
            self.hp = min(self.max_hp, self.hp + B.FOOD_HEAL)
            return
        before = self.max_hp
        self.owned = apply(self.owned, item)
        self.hp += self.max_hp - before                     # 밥심은 늘어난 만큼 채움

    def _menu(self):
        """고를 레벨이 남았으면 카드, 없으면 다시 버티기"""
        if self.pending:
            self.state, self.offers = "pick", offer(self.deck, self.pending[0], self.owned)
        else:
            self.state, self.offers = "play", []

    def pick(self, i):
        """보여 준 카드 i 번째를 받음. pick 상태가 아니거나 없는 번호면 아무 일 없이 False"""
        if self.state != "pick" or not 0 <= i < len(self.offers):
            return False
        self._gain(self.offers[i])
        self.pending.pop(0)
        self._menu()
        return True

    def take_chest(self):
        """상자 내용을 모두 받고 이어 함 (남은 레벨업이 있으면 카드)"""
        if self.state != "chest":
            return False
        for item in self.chest_items:
            self._gain(item)
        self._menu()
        return True
