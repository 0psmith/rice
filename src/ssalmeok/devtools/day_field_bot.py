"""낮의 들판 지키기를 혼자 하는 봇 (Qt 없음). 밸런스 맞추기(scripts/day_field_balance.py)와 테스트가 씁니다.

판은 화면과 같이 늘 STEP(1/60초)으로만 나아가고, World 는 step·pick·take_chest 로만 움직입니다(필드를 고치지 않음).
- "simple": 가장 가까운 적의 반대쪽으로 걷고(막힌 쪽은 피하고, 울타리 가까이서는 가운데 쪽으로 틂) 첫 카드·상자를 그대로
  받습니다. 보석을 일부러 줍지 않는, 게임을 처음 하는 사람.
- "good": 둘레 적이 적은 쪽으로 돌며 보석·물건을 줍고 보스의 공격을 피합니다. 카드는 무기 칸을 먼저 채웁니다.
사람처럼 THINK 프레임마다 한 번만 방향을 정합니다. slip 은 그때 새 방향 대신 지난 방향을 그대로 두는 확률(0~1)로,
사람마다 다른 실수(늦게 반응함)를 흉내 내 같은 실력 안에서도 버틴 시간이 퍼지게 합니다.
cards="random" 이면 카드를 아무거나 골라(무기끼리 세기를 비교할 때), start=(무기 id, 단계) 는 오늘의 시작 무기 대신 그것으로 시작합니다."""
import math
import random

from ssalmeok.core.arcade.day_field.today import today
from ssalmeok.core.arcade.day_field.world import Input, World
from ssalmeok.core.balance import day_field as B

STEP = B.STEP
THINK = 4                   # 방향을 정하는 간격(프레임). 60fps 에서 초당 15번
DIRS = [(dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy]
UNIT = [(dx / math.hypot(dx, dy), dy / math.hypot(dx, dy)) for dx, dy in DIRS]
SEE = 230                   # good 봇이 피할 적을 보는 거리
EDGE = 200                  # 맵 가장자리에서 이 거리 안이면 가운데 쪽으로 틂
EDGE_PUSH = 1.5             # 울타리에 닿았을 때 가운데 쪽으로 미는 몫 (적을 피하는 몫 1 보다 커서 울타리에 붙어 갇히지 않음)
WEAPON_ORDER = ("sickle", "bees", "spark", "popcorn", "pepper", "pumpkin", "ducks", "can", "scarecrow", "seed")
PASSIVE_ORDER = ("rice", "busy", "compost", "boots", "wide", "magnet", "clover", "feet")


class Bot:
    def __init__(self, seed, skill="good", slip=0.0, cards="best", start=None):
        if skill not in ("simple", "good"):
            raise ValueError(skill)
        if not 0.0 <= slip <= 1.0:
            raise ValueError(slip)
        if cards not in ("best", "random"):
            raise ValueError(cards)
        self.seed, self.skill, self.slip, self.cards, self.start = seed, skill, slip, cards, start
        self.rng = random.Random(seed)
        self.slips = random.Random(seed ^ 0x5EED)      # slip 은 따로 뽑음 (slip 0 이면 예전 판과 같게)
        self.deal = random.Random(seed ^ 0xCA2D)       # 카드를 아무거나 고를 때
        self.inp, self.last, self.turn, self.turn_in = Input(), (1.0, 0.0), 1, 0.0

    def play(self, day, max_seconds=1900, on_step=None):
        """그날의 들판을 끝까지(쓰러지거나 30분 해 질 녘, 또는 max_seconds 초까지) 하고 World 를 돌려줌.
        on_step(world, events) 는 프레임마다 부름"""
        w = World(today(day), random.Random(self.rng.random()))
        if self.start:
            w.owned = {self.start[0]: self.start[1]}
        n = 0
        while w.state in ("play", "pick", "chest") and w.time < max_seconds:
            if w.state == "pick":
                if not w.offers or not w.pick(self.choose(w)):     # 고를 카드가 없으면 끝없이 돌지 않게 멈춤
                    break
                continue
            if w.state == "chest":
                if not w.take_chest():
                    break
                continue
            if n % THINK == 0 and not (self.slip and self.slips.random() < self.slip):
                self.inp = self.simple(w) if self.skill == "simple" else self.good(w)
            n += 1
            ev = w.step(STEP, self.inp)
            if on_step:
                on_step(w, ev)
        return w

    # ── 카드 ──────────────────────────────────────────────
    def choose(self, w):
        offers = w.offers
        if self.cards == "random":
            return self.deal.randrange(len(offers))
        if self.skill == "simple":
            return 0
        if B.FOOD_ID in offers and w.hp < 0.4 * w.max_hp:
            return offers.index(B.FOOD_ID)

        def rank(item):
            have = w.owned.get(item, 0)
            if item in B.WEAPON_IDS:
                return (0 if not have else 1, have, WEAPON_ORDER.index(item))
            if item in B.PASSIVE_IDS:
                return (2, PASSIVE_ORDER.index(item), have)
            return (3, 0, 0)
        return min(range(len(offers)), key=lambda i: rank(offers[i]))

    # ── 걷기 ──────────────────────────────────────────────
    @staticmethod
    def _open(w, ux, uy, reach=(18, 40)):
        """그쪽으로 reach 만큼 가도 장애물에 걸리지 않는지 (가까운 것부터 0~1)"""
        solid, r = w.map.solid, B.PLAYER_R
        free = 0.0
        for d in reach:
            if solid(w.x + ux * d, w.y + uy * d, r):
                break
            free += 1 / len(reach)
        return free

    def _pick_dir(self, w, want_x, want_y, keep=0.0):
        """원하는 방향(want)에 가장 가까운 8방향 중 막히지 않은 쪽. keep 은 지난 방향을 이어 가려는 몫"""
        best, pick = -1e18, (0, 0)
        lx, ly = self.last
        for (dx, dy), (ux, uy) in zip(DIRS, UNIT):
            open_ = self._open(w, ux, uy)
            score = ux * want_x + uy * want_y + keep * (ux * lx + uy * ly) - (1 - open_) * 3.0
            if score > best:
                best, pick, unit = score, (dx, dy), (ux, uy)
        self.last = unit
        return Input(*pick)

    def simple(self, w):
        best, near = 1e18, None
        for e in w.en:
            if not e.dead:
                q = (e.x - w.x) ** 2 + (e.y - w.y) ** 2
                if q < best:
                    best, near = q, e
        if near is None:
            return Input()
        dx, dy = w.x - near.x, w.y - near.y
        d = math.hypot(dx, dy) or 1.0
        wx, wy = self._edge(w)
        return self._pick_dir(w, dx / d + wx, dy / d + wy)

    @staticmethod
    def _edge(w, near=EDGE):
        """맵 가장자리(울타리)에서 near 안이면 가운데 쪽으로 미는 몫 (구석에 갇히지 않게, 축마다 0~EDGE_PUSH)"""
        size = w.map.size * 32
        push = []
        for v in (w.x, w.y):
            push.append(EDGE_PUSH * (max(0.0, 1 - v / near) - max(0.0, 1 - (size - v) / near)))
        return push[0], push[1]

    def good(self, w):
        x, y = w.x, w.y
        ax = ay = 0.0                                   # 피하는 쪽
        crowd = 0.0
        for e in w.near(x, y, SEE):
            dx, dy = x - e.x, y - e.y
            d = max(math.hypot(dx, dy) - e.r, 6.0)
            k = (4.0 if e.boss else 2.0 if e.elite else 1.0) * e.dmg / 6
            if e.st in ("windup", "charge") and e.kind in ("boar", "beetle"):
                # 돌진하는 길에서 옆으로 비킴
                side = -e.ty * dx + e.tx * dy
                sx, sy = (-e.ty, e.tx) if side >= 0 else (e.ty, -e.tx)
                ax += sx * 6 * k / d
                ay += sy * 6 * k / d
            f = k / (d * d) * 400
            ax += dx / (d + e.r) * f
            ay += dy / (d + e.r) * f
            crowd += f
            if e.kind == "toad" and e.st in ("crouch", "jump"):
                tx, ty = x - e.tx, y - e.ty
                q = math.hypot(tx, ty) or 1.0
                if q < B.TOAD["r"] + 50:
                    ax += tx / q * 8
                    ay += ty / q * 8
                    crowd += 8
        for b in w.bad:                                 # 깃털: 날아오는 줄에서 옆으로
            dx, dy = x - b.x, y - b.y
            q = math.hypot(dx, dy)
            if q < 160 and dx * b.vx + dy * b.vy > 0:
                v = math.hypot(b.vx, b.vy) or 1.0
                side = (-b.vy * dx + b.vx * dy) / v
                s = 1 if side >= 0 else -1
                ax += -b.vy / v * s * 3
                ay += b.vx / v * s * 3
                crowd += 3
        gx, gy = self._goal(w, crowd)
        self.turn_in -= THINK * STEP
        if self.turn_in <= 0:
            self.turn, self.turn_in = self.rng.choice((-1, 1)), self.rng.uniform(4, 9)
        # 적이 둘레에 있으면 피하는 방향에 옆으로 도는 몫을 더해 크게 돎 (가만히 서서 둘러싸이지 않게)
        cx, cy = ax - ay * 0.6 * self.turn, ay + ax * 0.6 * self.turn
        size = w.map.size * 32
        mid_x, mid_y = (size / 2 - x) / size, (size / 2 - y) / size    # 맵 가장자리로 몰리지 않게
        want_x, want_y = cx + gx + mid_x * 1.5, cy + gy + mid_y * 1.5
        return self._pick_dir(w, want_x, want_y, keep=0.4)

    def _goal(self, w, crowd):
        """주울 것 쪽 (위험이 클수록 약하게). 상자·자석은 늘, 주먹밥은 다쳤을 때, 보석은 가까운 것"""
        x, y = w.x, w.y
        pull = 1.0 / (1.0 + crowd)
        best, goal = 1e18, None
        for it in w.items:
            if it.kind == "food" and w.hp > 0.7 * w.max_hp:
                continue
            q = (it.x - x) ** 2 + (it.y - y) ** 2
            if q < 400 ** 2 and q < best:
                best, goal = q, (it.x, it.y, 2.0)
        if goal is None:
            far = 260 ** 2
            for g in w.gems:
                if g.pull <= 0:
                    q = (g.x - x) ** 2 + (g.y - y) ** 2 - g.value * 400
                    if q < far and q < best:
                        best, goal = q, (g.x, g.y, 1.0)
        if goal is None:
            return 0.0, 0.0
        dx, dy = goal[0] - x, goal[1] - y
        d = math.hypot(dx, dy) or 1.0
        return dx / d * goal[2] * pull, dy / d * goal[2] * pull
