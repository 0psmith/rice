"""낮의 들판 지키기 - 적과 보스의 행동 (Qt 없음). World.step 이 프레임마다 move(world, dt) 를 부릅니다.

적은 캐릭터 쪽으로 걷습니다. 가는 길이 막혀 있으면(맵의 흐름 표 flow 가 곧은 거리보다 길면) 흐름 표를 따라 돌아가고,
허수아비가 끌어당기는 범위 안이면 허수아비 쪽으로 갑니다. 장애물에 부딪히는 크기는 COLLIDE_R 까지라 큰 적도 폭 2칸 길을 지납니다.
까마귀와 까마귀 대장은 날아서 장애물을 넘습니다.

상태 st (화면이 그림을 고름, t 는 그 상태가 된 뒤 흐른 초):
walk 걷기 / pause·hop 메뚜기 멈칫·뜀 / windup 공격 신호(멧돼지 땅 긁기, 까마귀 대장 깃털, 장수풍뎅이 뿔 내리기) / charge 돌진 /
stun 기절(장수풍뎅이) / crouch·jump 왕두꺼비 웅크림·뜀(tx, ty 가 내려앉을 자리 = 그림자, 뜨는 동안은 닿아도 피해 없음)"""
import math

from ssalmeok.core.arcade.day_field.weapons import Shot
from ssalmeok.core.balance import day_field as B

TAU = math.tau
FLY = ("crow", "crow_king")


class Enemy:
    """적이나 보스 하나. r 은 그림·맞는 크기, h 는 장애물에 부딪히는 크기, face 는 바라보는 쪽(-1 왼쪽, 1 오른쪽)"""
    __slots__ = ("kind", "x", "y", "hp", "max_hp", "r", "h", "speed", "dmg", "power", "points", "elite", "boss", "final", "minion",
                 "fly", "knock", "dead", "flash", "st", "t", "cd", "call", "summon", "spin", "face", "vx", "vy",
                 "tx", "ty", "sx", "sy", "path", "cut", "burn", "gi")

    def __init__(self, kind, x, y, minutes=0, speed=1.0, elite=False, final=False, rng=None, stage=0, boss_hp=1.0, boss_dmg=1.0):
        """minutes: 지난 분(체력이 오름), speed: 규칙의 속도 배수, stage: 한계 단계(보스가 아닌 적의 체력·피해·속도),
        boss_hp: 보스 체력 배수(중간 보스·한계 보스), boss_dmg: 보스가 주는 모든 피해(몸·내려앉기·깃털)의 배수(중간 보스).
        보스 점수는 잡은 차례로 정하므로(World._kill) points 는 0"""
        boss = kind in B.BOSSES
        spec = B.BOSSES[kind] if boss else B.ENEMIES[kind]
        self.kind, self.x, self.y = kind, float(x), float(y)
        self.boss, self.elite, self.final, self.minion = boss, elite and not boss, final and boss, False
        if boss:
            self.hp = spec["hp"] * (B.FINAL_BOSS_HP if final else 1) * boss_hp
            self.points = 0
            stage = 0
        else:
            self.hp = (spec["hp"] * (1 + B.ENEMY_HP_PER_MIN * minutes) * (B.ELITE_HP if self.elite else 1)
                       * B.LIMIT_HP ** stage)
            self.points = spec["points"] * (B.ELITE_SCORE if self.elite else 1)
        self.max_hp = self.hp
        self.r = spec["r"] * (B.ELITE_SIZE if self.elite else 1)
        self.h = min(self.r, B.COLLIDE_R)
        self.speed = spec["speed"] * speed * min(1 + B.LIMIT_SPEED * stage, B.LIMIT_SPEED_MAX)
        self.power = boss_dmg if boss else 1.0      # 보스 공격(깃털)에도 곱함
        self.dmg = spec["dmg"] * B.LIMIT_DMG ** stage * self.power
        self.fly = kind in FLY
        self.knock = 0.1 if boss else 0.5 if self.elite else 1.0      # 맞아서 밀리는 정도
        self.dead = False
        self.flash = 0.0                # 맞은 뒤 흰색으로 번쩍이는 남은 시간
        self.st, self.t = "walk", 0.0
        self.cd = rng.uniform(0.5, 1.5) if rng else 1.0                 # 다음 공격까지 (메뚜기는 뛰는 박자를 어긋나게)
        self.call = B.CROW_KING["call"] / 2                             # 까마귀 대장이 까마귀를 부르기까지
        self.summon = 1.0                                               # 오늘의 보스가 부하를 부르기까지
        self.spin = -1 if rng and rng.random() < 0.5 else 1             # 까마귀가 도는 쪽
        self.face = 1
        self.vx = self.vy = 0.0
        self.tx = self.ty = self.sx = self.sy = 0.0
        self.path = 0.0                 # 벽에 걸린 뒤 이 시간 동안은 흐름 표를 따라감
        self.cut = 0.0                  # 회전 낫에 다시 베일 수 있는 시각
        self.burn = 0.0                 # 고춧가루에 다시 피해를 받을 수 있는 시각
        self.gi = 0                     # 칸 격자 목록 안의 자리 (서로 밀어내기에 씀)


def slide(cells, e, dx, dy):
    """장애물 칸에 막히면 그 축만 멈춤. 몸은 한 변 2h 의 네모로 보고 나아가는 쪽 모서리 두 점만 봄. 막힌 축이 있으면 True"""
    h, hit = e.h, False
    if dx:
        nx = e.x + dx
        gx = int(nx + h if dx > 0 else nx - h) >> 5
        if cells[int(e.y - h) >> 5][gx] or cells[int(e.y + h) >> 5][gx]:
            hit = True
        else:
            e.x = nx
    if dy:
        ny = e.y + dy
        gy = int(ny + h if dy > 0 else ny - h) >> 5
        if cells[gy][int(e.x - h) >> 5] or cells[gy][int(e.x + h) >> 5]:
            hit = True
        else:
            e.y = ny
    return hit


def chase(w, e, dx, dy, d):
    """캐릭터 쪽으로 갈 방향. 곧게 가면 막히는 자리(흐름 표 거리 > 곧은 칸 거리)거나 막 벽에 걸렸으면 흐름 표를 따라 옆 칸 가운데로"""
    cx, cy = int(e.x) >> 5, int(e.y) >> 5
    if e.path <= 0:
        f = w.flow[cy][cx]
        if f < 0 or f <= abs(cx - w.goal[0]) + abs(cy - w.goal[1]):
            return dx / d, dy / d
    sx, sy = w.flow_dir(cx, cy)
    if not (sx or sy):
        return dx / d, dy / d
    tx, ty = ((cx + sx) << 5) + 16 - e.x, ((cy + sy) << 5) + 16 - e.y
    q = math.hypot(tx, ty) or 1.0
    return tx / q, ty / q


def _fly(w, e, mx, my, step):
    size = w.map.size * 32 - B.COLLIDE_R
    e.x = min(max(e.x + mx * step, B.COLLIDE_R), size)
    e.y = min(max(e.y + my * step, B.COLLIDE_R), size)


def _spread(grid, e, mx, my):
    """같은 칸(64px)의 다른 적 셋과 겹치면 서로 떨어지게 방향을 비틂 (모두와 견주지 않아 싸게)"""
    lst = grid.get((int(e.x) >> 6) + ((int(e.y) >> 6) << 5))
    if lst is None:
        return mx, my
    n = len(lst)
    for j in range(1, min(4, n)):
        o = lst[(e.gi + j) % n]
        if o is e:
            continue
        ax, ay = e.x - o.x, e.y - o.y
        rr = e.r + o.r
        q = ax * ax + ay * ay
        if q < rr * rr:
            if q > 1e-6:
                q = math.sqrt(q)
                f = (1 - q / rr) * 1.5 / q
                mx += ax * f
                my += ay * f
            else:
                mx += 0.5 * e.spin
    q = math.hypot(mx, my)
    if q > 1.3:
        mx, my = mx * 1.3 / q, my * 1.3 / q
    return mx, my


# ── 한 프레임 ─────────────────────────────────────────────
def move(w, dt):
    cells = w.map.grid
    px, py = w.x, w.y
    grid = w.grid
    lures = [s for s in w.shots if s.kind == "scarecrow"]
    wet, slow = w.puddle_cells, w.rule.get("puddle_slow", 1.0)
    keep = math.exp(-8 * dt)
    for e in w.en:
        if e.dead:
            continue
        e.t += dt
        if e.flash > 0:
            e.flash -= dt
        if e.vx or e.vy:                                # 맞아서 밀림
            if e.fly:
                _fly(w, e, e.vx, e.vy, dt)
            else:
                slide(cells, e, e.vx * dt, e.vy * dt)
            e.vx *= keep
            e.vy *= keep
            if abs(e.vx) + abs(e.vy) < 2:
                e.vx = e.vy = 0.0
        if e.boss:
            BOSS[e.kind](w, e, dt)
            continue
        tx, ty, lure = px, py, False
        for s in lures:
            if (e.x - s.x) ** 2 + (e.y - s.y) ** 2 < s.r * s.r:
                tx, ty, lure = s.x, s.y, True
                break
        dx, dy = tx - e.x, ty - e.y
        d = math.hypot(dx, dy) or 1e-6
        if dx:
            e.face = 1 if dx > 0 else -1
        speed = e.speed
        kind = e.kind
        if kind == "hopper":
            hop = int((e.t + e.cd) / B.HOP_SECONDS) % 2
            e.st = "hop" if hop else "pause"
            if not hop:
                continue
            speed *= 2
        elif kind == "boar" and _boar(w, e, dt, dx, dy, d, cells):
            continue
        if e.fly:
            mx, my = dx / d, dy / d
            k = B.CROW_SPIN * e.spin
            mx, my = mx - my * k, my + mx * k
            q = math.hypot(mx, my)
            _fly(w, e, mx / q, my / q, speed * dt)
            continue
        if lure:
            mx, my = dx / d, dy / d
        else:
            mx, my = chase(w, e, dx, dy, d)
        if wet and ((int(e.x) >> 5), (int(e.y) >> 5)) in wet:
            speed *= slow
        mx, my = _spread(grid, e, mx, my)
        e.path -= dt
        if slide(cells, e, mx * speed * dt, my * speed * dt):
            e.path = 0.6


def _boar(w, e, dt, dx, dy, d, cells):
    """멧돼지: 가까우면 땅을 긁고(windup) 곧게 돌진. 이번 프레임을 여기서 다 움직였으면 True"""
    P = B.BOAR_CHARGE
    if e.st == "windup":
        if e.t >= P["windup"]:
            e.st, e.t = "charge", 0.0
        return True
    if e.st == "charge":
        step = e.speed * P["speed"] * dt
        if e.t >= P["time"] or slide(cells, e, e.tx * step, e.ty * step):
            e.st, e.t, e.cd = "walk", 0.0, P["rest"]
        return True
    e.cd -= dt
    if e.cd <= 0 and d < P["near"]:
        e.st, e.t = "windup", 0.0
        e.tx, e.ty = dx / d, dy / d
        return True
    return False


def _walk(w, e, dt, dx, dy, d):
    mx, my = chase(w, e, dx, dy, d)
    e.path -= dt
    if slide(w.map.grid, e, mx * e.speed * dt, my * e.speed * dt):
        e.path = 0.6


def _minions(w, e, dt):
    """오늘의 보스는 부하를 부름 (살아 있는 부하 MINION_MAX 까지)"""
    if e.final:
        e.summon -= dt
        if e.summon <= 0:
            e.summon = B.MINION_EVERY
            w.call(e, B.MINION_KINDS, B.MINION_CALLS)


def crow_king(w, e, dt):
    """하늘을 돌다가 신호 뒤 깃털을 부채꼴로 뿌림. 가끔 까마귀를 부름"""
    P = B.CROW_KING
    _minions(w, e, dt)
    e.call -= dt
    if e.call <= 0:
        e.call = P["call"]
        w.call(e, ("crow",), P["calls"])
    dx, dy = w.x - e.x, w.y - e.y
    d = math.hypot(dx, dy) or 1e-6
    e.face = 1 if dx >= 0 else -1
    if e.st == "windup":
        if e.t >= P["windup"]:
            base = math.atan2(dy, dx)
            for i in range(P["n"]):
                a = base + (i - (P["n"] - 1) / 2) * P["gap"]
                w.bad.append(Shot("feather", e.x, e.y, math.cos(a) * P["speed"], math.sin(a) * P["speed"],
                                  life=P["life"], dmg=P["dmg"] * e.power, angle=a))
            e.st, e.t, e.cd = "walk", 0.0, P["every"]
        return
    e.cd -= dt
    if e.cd <= 0 and d < 400:
        e.st, e.t = "windup", 0.0
        return
    out = max(-1.0, min(1.0, (d - P["ring"]) / 100))
    mx, my = dx / d * out - dy / d * e.spin, dy / d * out + dx / d * e.spin
    q = math.hypot(mx, my) or 1.0
    _fly(w, e, mx / q, my / q, e.speed * dt)


def toad(w, e, dt):
    """웅크렸다가 그때 캐릭터 자리(그림자)로 뛰어 내려앉으며 충격파"""
    P = B.TOAD
    _minions(w, e, dt)
    dx, dy = w.x - e.x, w.y - e.y
    d = math.hypot(dx, dy) or 1e-6
    if e.st == "crouch":
        if e.t >= P["crouch"]:
            e.st, e.t, e.sx, e.sy = "jump", 0.0, e.x, e.y
        return
    if e.st == "jump":
        k = min(1.0, e.t / P["jump"])
        e.x, e.y = e.sx + (e.tx - e.sx) * k, e.sy + (e.ty - e.sy) * k
        if k >= 1:
            w.ev.append(("slam", e.x, e.y, P["r"]))
            if math.hypot(w.x - e.x, w.y - e.y) < P["r"] + B.PLAYER_R:
                w.hurt(e.dmg)
            e.st, e.t, e.cd = "walk", 0.0, P["every"]
        return
    e.face = 1 if dx >= 0 else -1
    e.cd -= dt
    if e.cd <= 0:
        e.st, e.t, e.tx, e.ty = "crouch", 0.0, w.x, w.y
        return
    _walk(w, e, dt, dx, dy, d)


def beetle(w, e, dt):
    """뿔을 내리고 곧게 돌진. 장애물에 박으면 기절"""
    P = B.BEETLE
    _minions(w, e, dt)
    dx, dy = w.x - e.x, w.y - e.y
    d = math.hypot(dx, dy) or 1e-6
    if e.st == "windup":
        if e.t >= P["windup"]:
            e.st, e.t = "charge", 0.0
        return
    if e.st == "charge":
        step = P["speed"] * dt
        if slide(w.map.grid, e, e.tx * step, e.ty * step):
            e.st, e.t = "stun", 0.0
            w.ev.append(("stun", e))
        elif e.t >= P["time"]:
            e.st, e.t, e.cd = "walk", 0.0, P["every"]
        return
    if e.st == "stun":
        if e.t >= P["stun"]:
            e.st, e.t, e.cd = "walk", 0.0, P["every"]
        return
    e.face = 1 if dx >= 0 else -1
    e.cd -= dt
    if e.cd <= 0 and d < P["near"]:
        e.st, e.t, e.tx, e.ty = "windup", 0.0, dx / d, dy / d
        return
    _walk(w, e, dt, dx, dy, d)


BOSS = {"crow_king": crow_king, "toad": toad, "beetle": beetle}


def feathers(w, dt):
    """보스가 뿌린 깃털 (장애물을 넘어 날아감). 캐릭터에 닿으면 피해"""
    keep, near = [], B.PLAYER_R + 5
    for b in w.bad:
        b.x += b.vx * dt
        b.y += b.vy * dt
        b.life -= dt
        if abs(b.x - w.x) < near and abs(b.y - w.y) < near and math.hypot(b.x - w.x, b.y - w.y) < near:
            w.hurt(b.dmg)
        elif b.life > 0:
            keep.append(b)
    w.bad = keep
