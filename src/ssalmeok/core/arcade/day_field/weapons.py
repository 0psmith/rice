"""낮의 들판 지키기 - 무기 6종의 자동 공격 (Qt 없음). World.step 이 프레임마다 fire(world, dt) 다음 update(world, dt) 를 부릅니다.

단계별 숫자는 core/balance/day_field.py 의 WEAPONS 이고, 보조(거름 피해, 부지런함 간격, 넓은 밭 범위)와 규칙(소나기 물뿌리개)을
곱한 값은 spec(world, id) 입니다. 회전 낫은 늘 돌고(간격 0), 부지런함은 같은 적을 다시 베는 간격(hit_gap)을 줄입니다.

world.shots 의 Shot.kind (화면이 그림):
- "seed" 볍씨 (x, y, vx, vy). 바람 부는 날에는 바람 쪽으로 휨
- "sickle" 낫 날 (x, y, angle 도는 각도, r 베는 반지름)
- "spray" 물줄기 (x, y 뿌린 자리, angle 방향, r 길이, r2 부채꼴 반각(라디안), life 남은 시간). 피해는 뿌릴 때 한 번
- "popcorn" 떨어지는 옥수수 (x, y 떨어질 자리, life 터지기까지, r 터지는 반지름)
- "bee" 꿀벌 (x, y, target 쫓는 적)
- "scarecrow" 허수아비 (x, y, life 터지기까지, r 끌어당기는 반지름, r2 터지는 반지름)
world.bad 에는 보스의 깃털 "feather" (x, y, vx, vy, angle) 가 같은 Shot 으로 들어 있습니다."""
import heapq
import math

from ssalmeok.core.arcade.day_field.spawn import camera
from ssalmeok.core.balance import day_field as B

SEED_R = 4                  # 볍씨가 맞는 반지름
BLADE_R = 14                # 낫 날이 베는 반지름 (넓은 밭으로 커짐)
BEE_R = 6
BEE_GAP = 0.35              # 꿀벌이 쏜 뒤 다음 적을 쏘기까지
BEE_FAR = 450               # 꿀벌이 쫓을 적을 찾는 거리
POP_FALL = 0.45             # 옥수수가 떨어져 터지기까지
SCARE_AHEAD = 40            # 허수아비를 세우는 자리 (바라보는 쪽 앞)
PUSH = {"seed": 8, "sickle": 14, "popcorn": 20, "bees": 4, "scarecrow": 36}    # 맞은 적이 밀리는 거리(px). 물뿌리개는 표의 push
AREA = {"sickle": ("radius",), "can": ("range",), "popcorn": ("radius",), "scarecrow": ("pull", "radius")}


class Shot:
    """투사체·무기 그림 하나 (칸 뜻은 맨 위 설명)"""
    __slots__ = ("kind", "x", "y", "vx", "vy", "life", "angle", "r", "r2", "dmg", "speed", "left", "hits", "target", "gap")

    def __init__(self, kind, x, y, vx=0.0, vy=0.0, life=0.0, angle=0.0, r=0.0, r2=0.0, dmg=0.0, speed=0.0, left=0):
        self.kind, self.x, self.y, self.vx, self.vy, self.life = kind, x, y, vx, vy, life
        self.angle, self.r, self.r2, self.dmg, self.speed, self.left = angle, r, r2, dmg, speed, left
        self.hits, self.target, self.gap = set(), None, 0.0


def spec(w, wid):
    """지금 단계의 무기 숫자에 보조·규칙을 곱한 dict (가지지 않은 무기는 1단계)"""
    level = min(max(w.owned.get(wid, 1), 1), B.ITEM_MAX)
    s = dict(B.WEAPONS[wid][level - 1])
    s["damage"] *= w.dmg_mult
    s["cooldown"] *= w.cd_mult
    if "hit_gap" in s:
        s["hit_gap"] *= w.cd_mult
    area = w.area_mult
    for key in AREA.get(wid, ()):
        s[key] *= area
    if wid == "can":
        s["range"] *= w.rule.get("spray_range", 1.0)
    return s


def _away(w, e, push):
    """캐릭터에서 적 쪽으로 push 만큼 (밀어내는 방향)"""
    dx, dy = e.x - w.x, e.y - w.y
    d = math.hypot(dx, dy) or 1.0
    return dx / d * push, dy / d * push


def _nearest(w, x, y, far):
    best, pick = far * far, None
    for e in w.en:
        if not e.dead:
            q = (e.x - x) ** 2 + (e.y - y) ** 2
            if q < best:
                best, pick = q, e
    return pick


# ── 쏘기 (쐈으면 True, 쏠 상대가 없으면 False 라 간격을 기다리지 않음) ──
def _seed(w, s):
    far = s["range"] ** 2
    near = [((e.x - w.x) ** 2 + (e.y - w.y) ** 2, e) for e in w.en if not e.dead]
    near = [c for c in near if c[0] < far]
    if not near:
        return False
    targets = [e for _, e in heapq.nsmallest(s["count"], near, key=lambda c: c[0])]
    speed = s["speed"]
    for i in range(s["count"]):
        e = targets[i % len(targets)]
        a = math.atan2(e.y - w.y, e.x - w.x) + (i // len(targets)) * 0.18 * (1 if i % 2 else -1)
        w.shots.append(Shot("seed", w.x, w.y, math.cos(a) * speed, math.sin(a) * speed, life=s["range"] / speed,
                            dmg=s["damage"], speed=speed, left=s["pierce"]))
    return True


def _can(w, s):
    a, reach = w.aim, s["range"]
    half = math.radians(s["arc"]) / 2
    c, ax, ay = math.cos(half), math.cos(a), math.sin(a)
    for e in w.near(w.x, w.y, reach):
        dx, dy = e.x - w.x, e.y - w.y
        d = math.hypot(dx, dy) or 1e-6
        if d < e.r or (dx * ax + dy * ay) / d >= c:
            w.damage(e, s["damage"], "can", dx / d * s["push"], dy / d * s["push"])
    w.ev.append(("splash", w.x, w.y, a, reach))
    w.shots.append(Shot("spray", w.x, w.y, life=s["time"], angle=a, r=reach, r2=half))
    return True


def _popcorn(w, s):
    left, top = camera(w.x, w.y, w.map.size * 32)
    seen = [e for e in w.en if not e.dead and left <= e.x <= left + B.VIEW_W and top <= e.y <= top + B.VIEW_H]
    for _ in range(s["count"]):
        if seen:
            e = w.rng.choice(seen)
            x, y = e.x, e.y
        else:
            x, y = left + w.rng.random() * B.VIEW_W, top + w.rng.random() * B.VIEW_H
        w.shots.append(Shot("popcorn", x, y, life=POP_FALL, r=s["radius"], dmg=s["damage"]))
    return True


def _bees(w, s):
    if not any(not e.dead for e in w.en):
        return False
    for i in range(s["count"]):
        b = Shot("bee", w.x, w.y, life=s["life"], dmg=s["damage"], speed=s["speed"], angle=i * math.tau / s["count"])
        w.shots.append(b)
    return True


def _scarecrow(w, s):
    x, y = w.x + math.cos(w.aim) * SCARE_AHEAD, w.y + math.sin(w.aim) * SCARE_AHEAD
    if w.map.solid(x, y, 8):
        x, y = w.x, w.y
    w.shots.append(Shot("scarecrow", x, y, life=s["life"], r=s["pull"], r2=s["radius"], dmg=s["damage"]))
    return True


FIRE = {"seed": _seed, "can": _can, "popcorn": _popcorn, "bees": _bees, "scarecrow": _scarecrow}


def _sickle(w, dt, s):
    """낫 날 count 개가 캐릭터 둘레를 돎. 같은 적은 hit_gap 마다 한 번 벰"""
    blades = [b for b in w.shots if b.kind == "sickle"]
    n = s["count"]
    if len(blades) != n:
        w.shots = [b for b in w.shots if b.kind != "sickle"]
        blades = [Shot("sickle", w.x, w.y) for _ in range(n)]
        w.shots.extend(blades)
    w.blade = (w.blade + s["spin"] * dt) % math.tau
    reach, gap = BLADE_R * w.area_mult, s["hit_gap"]
    for i, b in enumerate(blades):
        a = w.blade + math.tau * i / n
        b.angle, b.r = a, reach
        b.x, b.y = w.x + math.cos(a) * s["radius"], w.y + math.sin(a) * s["radius"]
        cut = False
        for e in w.near(b.x, b.y, reach):
            if e.cut <= w.time:
                e.cut = w.time + gap
                w.damage(e, s["damage"], "sickle", *_away(w, e, PUSH["sickle"]))
                cut = True
        if cut:
            w.ev.append(("swing", b.x, b.y, a))


def fire(w, dt):
    """가진 무기마다 간격이 다 되었으면 쏨"""
    has_sickle = False
    for wid, level in list(w.owned.items()):
        if level <= 0 or wid not in B.WEAPONS:
            continue
        s = spec(w, wid)
        if wid == "sickle":
            has_sickle = True
            _sickle(w, dt, s)
            continue
        left = w.cd.get(wid, 0.0) - dt
        if left <= 0:
            left = s["cooldown"] if FIRE[wid](w, s) else 0.0
        w.cd[wid] = left
    if not has_sickle and any(b.kind == "sickle" for b in w.shots):
        w.shots = [b for b in w.shots if b.kind != "sickle"]


# ── 날아가는 것 ───────────────────────────────────────────
def _fly_seed(w, s, dt):
    wx, wy = w.wind
    if wx or wy:
        s.vx += wx * s.speed * dt
        s.vy += wy * s.speed * dt
    n = 1 + int(math.hypot(s.vx, s.vy) * dt / 8)
    for _ in range(n):
        s.x += s.vx * dt / n
        s.y += s.vy * dt / n
        if w.map.blocked(int(s.x) >> 5, int(s.y) >> 5):
            return False
        for e in w.near(s.x, s.y, SEED_R):
            if e not in s.hits:
                s.hits.add(e)
                d = math.hypot(s.vx, s.vy) or 1.0
                w.damage(e, s.dmg, "seed", s.vx / d * PUSH["seed"], s.vy / d * PUSH["seed"])
                s.left -= 1
                if s.left < 0:
                    return False
    return s.life > 0


def _fly_bee(w, b, dt):
    t = b.target
    if t is None or t.dead:
        t = b.target = _nearest(w, b.x, b.y, BEE_FAR)
    b.gap -= dt
    if t is None:                                       # 쫓을 적이 없으면 캐릭터 둘레를 돎
        b.angle += 4 * dt
        b.x, b.y = w.x + math.cos(b.angle) * 30, w.y + math.sin(b.angle) * 30
        return b.life > 0
    dx, dy = t.x - b.x, t.y - b.y
    d = math.hypot(dx, dy) or 1e-6
    if d < t.r + BEE_R:
        if b.gap <= 0:
            w.damage(t, b.dmg, "bees", dx / d * PUSH["bees"], dy / d * PUSH["bees"])
            w.ev.append(("sting", b.x, b.y))
            b.gap, b.target = BEE_GAP, None
    else:
        step = min(d, b.speed * dt)
        b.vx, b.vy = dx / d * b.speed, dy / d * b.speed
        b.x += dx / d * step
        b.y += dy / d * step
    return b.life > 0


def _burst(w, s, src, name):
    """s 자리에서 반지름 s.r(허수아비는 r2) 안의 적에게 피해, 바깥으로 밀어냄"""
    r = s.r2 if src == "scarecrow" else s.r
    for e in w.near(s.x, s.y, r):
        dx, dy = e.x - s.x, e.y - s.y
        d = math.hypot(dx, dy) or 1.0
        w.damage(e, s.dmg, src, dx / d * PUSH[src], dy / d * PUSH[src])
    w.ev.append((name, s.x, s.y, r))


def update(w, dt):
    keep = []
    for s in w.shots:
        k = s.kind
        if k == "sickle":
            keep.append(s)
            continue
        s.life -= dt
        if k == "seed":
            if _fly_seed(w, s, dt):
                keep.append(s)
        elif k == "bee":
            if _fly_bee(w, s, dt):
                keep.append(s)
        elif k == "popcorn" or k == "scarecrow":
            if s.life <= 0:
                _burst(w, s, "popcorn" if k == "popcorn" else "scarecrow", "pop" if k == "popcorn" else "boom")
            else:
                keep.append(s)
        elif s.life > 0:                                # spray: 그림만 잠깐 남음
            keep.append(s)
    w.shots = keep
