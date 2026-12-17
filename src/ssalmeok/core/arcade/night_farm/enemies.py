"""밤의 농장 지키기 - 적과 보스의 행동 (Qt 없음). World.step 이 프레임마다 think(world, e, dt) 를 부릅니다.

상태 st: walk 걷기 / windup 공격 예고 / strike 공격한 직후 / charge 돌진 / stun 멈춤 / under 땅속(두더지, 안 맞음).
화면은 st 와 t(그 상태가 된 뒤 흐른 초), pain(움찔하는 남은 시간)을 보고 그림을 고릅니다."""
import math

from ssalmeok.core.balance import night_farm as B

TAU = math.tau
STRIKE_SECONDS = 0.22


class Enemy:
    """적, 보스, 폭발통 하나"""
    __slots__ = ("k", "x", "y", "z", "hp", "max_hp", "r", "size", "sp", "dmg", "score", "boss", "elite", "st", "t", "age", "cd",
                 "wait", "vx", "vy", "dead", "seed", "burn", "hit", "ax", "ay", "did", "adds", "move", "pain", "path")

    def __init__(self, kind, x, y, wave=1, elite=False, rng=None):
        spec = B.ENEMIES.get(kind) or B.BOSSES.get(kind) or B.BARREL
        self.k, self.x, self.y = kind, x, y
        self.boss = kind in B.BOSSES
        self.elite = elite
        grown = max(0, wave - B.GROW_FROM)
        self.dmg = spec["dmg"] * (1 + B.DMG_GROW * grown)
        if self.boss:
            self.hp = spec["hp"] * B.BOSS_HP[max(0, min(len(B.BOSS_HP), wave // 5) - 1)]
        elif kind == "barrel":
            self.hp = spec["hp"]
        else:
            self.hp = spec["hp"] * (1 + B.HP_GROW * grown) * (B.ELITE_HP if elite else 1)
        self.max_hp = self.hp
        self.size = spec["size"] * (B.ELITE_SIZE if elite else 1)
        self.r = spec["r"] * (1.2 if elite else 1)
        self.score = spec.get("score", 0) * (B.ELITE_SCORE if elite else 1)
        self.sp = spec.get("sp", 0) * (1 + min(B.SPEED_GROW_MAX, B.SPEED_GROW * wave))
        self.z = spec.get("fly", 0.0)
        self.st, self.t, self.age = "walk", 0.0, 0.0
        self.cd = rng.uniform(0.6, 1.6) if rng else 1.0
        self.seed = rng.uniform(0, TAU) if rng else 0.0
        self.wait = self.vx = self.vy = self.ax = self.ay = 0.0
        self.burn = self.pain = 0.0
        self.path = 0.0                 # 벽에 걸린 뒤 이 시간 동안은 보여도 길을 따라감
        self.hit = 9.0                  # 마지막으로 맞은 뒤 흐른 초 (화면이 번쩍임에 씀)
        self.dead = self.did = False
        self.adds = self.move = 0

    @property
    def under(self):
        return self.st == "under"

    def set(self, st, wait=0.0):
        self.st, self.t, self.wait, self.did = st, 0.0, wait, False


# ── 움직임 ────────────────────────────────────────────────
def toward(w, e, dx, dy, d, see):
    """플레이어 쪽 방향. 벽에 가리거나 몸이 모서리에 걸렸으면 길을 따라감"""
    if not see or e.path > 0:
        cx, cy = int(e.x), int(e.y)
        flow, best = w.flow, None
        for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
            v = flow[ny][nx]
            if v >= 0 and (best is None or v < best[0]):
                best = (v, nx + 0.5 - e.x, ny + 0.5 - e.y)
        if best:
            q = math.hypot(best[1], best[2]) or 1
            return best[1] / q, best[2] / q
    return dx / d, dy / d


def slide(w, e, dx, dy):
    """벽에 막히면 그 축만 멈춤. 막힌 축이 있으면 True"""
    r = min(0.4, e.r)
    hit = False
    if w.map.solid(e.x + dx, e.y, r):
        hit = True
    else:
        e.x += dx
    if w.map.solid(e.x, e.y + dy, r):
        hit = True
    else:
        e.y += dy
    return hit


def walk(w, e, mx, my, dt, speed=None):
    """(mx, my) 쪽으로 걷되 다른 적과 겹치지 않게 밀어냄"""
    for o in w.en:
        if o is not e and not o.under:
            ax, ay = e.x - o.x, e.y - o.y
            q = ax * ax + ay * ay
            if 1e-6 < q < (e.r + o.r) ** 2:
                mx += ax / q * 0.12
                my += ay / q * 0.12
    q = math.hypot(mx, my)
    if q > 1.5:                         # 여럿이 겹쳐 밀어도 튕겨 나가지 않게
        mx, my = mx * 1.5 / q, my * 1.5 / q
    step = (e.sp * w.enemy_speed if speed is None else speed) * dt
    if slide(w, e, mx * step, my * step):
        e.path = 0.5


def throw(w, e, angle, speed, kind):
    """탄 하나: [x, y, 속도 x, 속도 y, 남은 초, 피해, 종류]"""
    c, s, speed = math.cos(angle), math.sin(angle), speed * w.shot_speed
    w.bad.append([e.x + c * e.r * 0.9, e.y + s * e.r * 0.9, c * speed, s * speed, 5.0, e.dmg, kind])


def fan(w, e, base, n, gap, speed, kind):
    for i in range(n):
        throw(w, e, base + (i - (n - 1) / 2) * gap, speed, kind)


# ── 한 프레임 ─────────────────────────────────────────────
def think(w, e, dt):
    e.t += dt
    e.age += dt
    e.hit += dt
    e.cd -= dt
    e.path -= dt
    if e.burn > 0:
        e.burn -= dt
        w.damage(e, B.BURN_DPS * w.owned.get("burn", 1) * dt, src="burn")
        if e.dead:
            return
    if abs(e.vx) + abs(e.vy) > 0.05:    # 맞아서 밀림
        slide(w, e, e.vx * dt, e.vy * dt)
        keep = math.exp(-dt * 6)
        e.vx *= keep
        e.vy *= keep
    if e.pain > 0:
        e.pain -= dt
        return
    if e.st == "strike":
        if e.t >= STRIKE_SECONDS:
            e.set("walk")
        return
    if e.st == "stun":
        if e.t >= e.wait:
            e.set("walk")
            e.cd = 0.8
        return
    dx, dy = w.x - e.x, w.y - e.y
    THINK[e.k](w, e, dt, dx, dy, math.hypot(dx, dy) or 1e-6)


def sees(w, e, d, far=13):
    return d < far and w.map.sees(e.x, e.y, w.x, w.y)


def hopper(w, e, dt, dx, dy, d):
    if e.st == "windup":
        if e.t >= e.wait:
            e.set("strike")
            e.cd = 0.7
            if d < 1.15 * max(1, e.size):
                w.hurt(e.dmg, e.x, e.y)
        return
    e.z = abs(math.sin(e.age * 7)) * 0.28
    if d < 0.95 and e.cd <= 0:
        e.z = 0.0
        e.set("windup", 0.24)
    elif d > 0.7:
        walk(w, e, *toward(w, e, dx, dy, d, sees(w, e, d)), dt)


def shooter(w, e, dt, dx, dy, d):
    """허수아비와 말벌: 멀리서 던짐"""
    if e.k == "wasp":
        e.z = 0.38 + math.sin(e.age * 4 + e.seed) * 0.12
    if e.st == "windup":
        if e.t >= e.wait:
            throw(w, e, math.atan2(dy, dx), B.FAR_SHOTS[e.k], "ember" if e.k == "crow" else "sting")
            e.set("strike")
            e.cd = w.rng.uniform(1.6, 3.0)
        return
    see = sees(w, e, d)
    if see and d < 10 and e.cd <= 0:
        e.set("windup", 0.5)
        return
    mx, my = toward(w, e, dx, dy, d, see)
    if see and e.k == "wasp":
        o, k = math.sin(e.age * 1.3 + e.seed), -0.6 if d < 3 else 0.5
        mx, my = mx * k - my * o, my * k + mx * o
    elif see and d < 3.5:
        mx, my = -my * 0.7, mx * 0.7
    walk(w, e, mx, my, dt)


def bomber(w, e, dt, dx, dy, d):
    if e.st == "windup":
        if e.t >= e.wait:
            w.self_destruct(e)
    elif d < 1.05:
        e.set("windup", 0.45)
    else:
        walk(w, e, *toward(w, e, dx, dy, d, sees(w, e, d)), dt)


def lock(e, dx, dy, d):
    e.ax, e.ay = dx / d, dy / d


def charge(w, e, dt, d, speed, seconds, stun):
    """잠근 방향으로 돌진. 벽에 박으면 stun 초 멈춤"""
    blocked = slide(w, e, e.ax * speed * dt, e.ay * speed * dt)
    if not e.did and d < e.r + 0.45:
        e.did = True
        w.hurt(e.dmg, e.x, e.y)
    if blocked:
        e.set("stun", stun)
        w.ev.append(("stun", e))
    elif e.t >= seconds:
        e.set("walk")
        e.cd = 1.4


def boar(w, e, dt, dx, dy, d):
    if e.st == "charge":
        charge(w, e, dt, d, B.CHARGE_SPEED, B.CHARGE_SECONDS, B.CHARGE_STUN)
        return
    if e.st == "windup":
        lock(e, dx, dy, d)
        if e.t >= e.wait:
            e.set("charge")
        return
    see = sees(w, e, d)
    if see and d < 8 and e.cd <= 0:
        e.set("windup", B.CHARGE_WAIT)
    elif d > 1.2:
        walk(w, e, *toward(w, e, dx, dy, d, see), dt)


def mole(w, e, dt, dx, dy, d):
    if e.st == "under":
        out = d < B.DIG_OUT
        if out or int(e.t * 7) != int((e.t - dt) * 7):
            w.ev.append(("dig", e.x, e.y))
        if out:
            e.set("windup", 0.4)
            e.move = 0
        else:
            walk(w, e, *toward(w, e, dx, dy, d, sees(w, e, d)), dt)
        return
    if e.st == "windup":
        if e.t >= e.wait:
            e.set("strike")
            e.cd = 0.9
            if d < 1.7:
                w.hurt(e.dmg, e.x, e.y)
        return
    e.move += dt                        # 땅 위에 있는 동안: 잠깐 걷다가 다시 파고듦
    if e.move > 1.5:
        e.move = 0
        e.set("under")
        w.ev.append(("dig", e.x, e.y))
    elif d < 1.2 and e.cd <= 0:
        e.set("windup", 0.3)
    elif d > 1.0:
        walk(w, e, *toward(w, e, dx, dy, d, sees(w, e, d)), dt, e.sp * 0.4)


# ── 보스 ──────────────────────────────────────────────────
def call(w, e, kinds):
    """부하 부르기 (보스마다 BOSS_ADDS 마리까지)"""
    for k in kinds:
        if e.adds < B.BOSS_ADDS and len(w.en) + len(w.portals) + len(w.queue) < 14:
            e.adds += 1
            w.queue.append((k, False))


def angry(e):
    return e.hp < e.max_hp * 0.5


def pumpkin(w, e, dt, dx, dy, d):
    """호박 대왕: 멀면 부채꼴 불꽃, 가까우면 낫 (move 1)"""
    if e.st == "windup":
        if e.t < e.wait:
            return
        if e.move == 1:
            if d < 2.7:
                w.hurt(e.dmg * 1.6, e.x, e.y)
        else:
            fan(w, e, math.atan2(dy, dx), 14 if angry(e) else 9, 0.17, 4.6, "ember")
            if w.rng.random() < 0.45:
                call(w, e, ("hopper", "wasp"))
        e.set("strike")
        e.cd = w.rng.uniform(1.1, 1.8)
        w.ev.append(("slam", e))
        return
    see = sees(w, e, d, 14)
    if e.cd <= 0 and (see or d < 2.3):
        e.move = 1 if d < 2.3 else 0
        e.set("windup", 0.6 if e.move else 0.75)
    elif d > 1.6:
        walk(w, e, *toward(w, e, dx, dy, d, see), dt)


def queen(w, e, dt, dx, dy, d):
    """여왕 말벌: 고리 모양 침과 말벌 부르기, 가까우면 급강하 (move 1)"""
    e.z = 0.35 + math.sin(e.age * 2.4) * 0.14
    if e.st == "charge":
        e.z = 0.1
        charge(w, e, dt, d, 9.0, 0.9, 1.4)
        return
    if e.st == "windup":
        if e.move == 1:
            lock(e, dx, dy, d)
        if e.t < e.wait:
            return
        if e.move == 1:
            e.set("charge")
            return
        n = 22 if angry(e) else 15
        fan(w, e, w.rng.uniform(0, TAU), n, TAU / n, 4.2, "sting")
        fan(w, e, math.atan2(dy, dx), 3, 0.14, 6.5, "sting")
        if w.rng.random() < 0.5:
            call(w, e, ("wasp", "wasp"))
        e.set("strike")
        e.cd = w.rng.uniform(1.0, 1.7)
        w.ev.append(("slam", e))
        return
    see = sees(w, e, d, 14)
    if e.cd <= 0 and see:
        e.move = 1 if d < 7 and w.rng.random() < 0.4 else 0
        e.set("windup", 0.65)
        return
    mx, my = toward(w, e, dx, dy, d, see)
    if see:
        o, k = math.sin(e.age * 0.9 + e.seed), -0.5 if d < 4 else 0.5
        mx, my = mx * k - my * o, my * k + mx * o
    walk(w, e, mx, my, dt)


def combine(w, e, dt, dx, dy, d):
    """녹슨 콤바인: 긴 돌진. 벽에 박으면 COMBINE_STUN 초 멈추고 그동안 피해를 두 배로 받음 (World.damage)"""
    if e.st == "charge":
        charge(w, e, dt, d, 8.0 if angry(e) else 6.8, 3.0, B.COMBINE_STUN)
        return
    if e.st == "windup":
        lock(e, dx, dy, d)
        if e.t >= e.wait:
            e.set("charge")
            w.ev.append(("slam", e))
            if angry(e):
                fan(w, e, math.atan2(dy, dx), 7, 0.22, 5.0, "scrap")
            if w.rng.random() < 0.5:
                call(w, e, ("hopper", "bomber"))
        return
    see = sees(w, e, d, 16)
    if e.cd <= 0 and see:
        e.set("windup", 0.7 if angry(e) else 0.95)
    elif d > 1.4:
        walk(w, e, *toward(w, e, dx, dy, d, see), dt)


THINK = {"hopper": hopper, "crow": shooter, "wasp": shooter, "bomber": bomber, "boar": boar, "mole": mole,
         "pumpkin": pumpkin, "queen": queen, "combine": combine}
