"""오락실 '딱 열 상자' 한 판 (Qt 없음). 숫자가 적힌 작물을 네모로 묶어 합이 꼭 10이면 거둡니다. 숫자는 balance/crate.py

`step(dt)`로 시간을 보내고 `take(네모)`로 묶습니다. 네모는 (x0, y0, x1, y1) 칸 번호이고 양 끝을 포함합니다.
칸은 Crop 객체라, 화면은 같은 작물이 어디서 어디로 갔는지 객체로 따라갈 수 있습니다.
상태: in(판을 까는 중) / play / mix(묶을 곳이 없어 섞는 중) / over. 남은 시간은 play 에서만 갑니다.

step 과 take 뒤의 일은 step 이 돌려주는 목록에 차례로 들어 있습니다:
("deal",) 새 판 · ("crate", 네모, [(칸, Crop)], 황금이 들었는지) · ("clock", 는 초) · ("fall", [(Crop, 있던 칸, 새 칸)]) ·
("mix", [(Crop, 있던 칸, 새 칸)]) · ("grow", 칸, Crop) · ("tick", 남은 초) · ("over",)"""
import math

from ssalmeok.core.balance import crate as B

SIZE = B.COLS * B.ROWS


class Crop:
    """칸에 놓인 것 하나. v: 1~9 / GOLD / STONE, clock: 시계가 붙음, ripe: 다 자람(새싹이면 False, 빈칸으로 침)"""
    __slots__ = ("v", "clock", "ripe")

    def __init__(self, v, clock=False, ripe=True):
        self.v, self.clock, self.ripe = v, clock, ripe


def fits(total, gold, n):
    """숫자의 합 total, 황금 사과 gold 개, 모두 n 개인 묶음이 10이 되는지. 황금 사과는 저마다 1~9"""
    return n >= 2 and total + gold <= B.GOAL <= total + 9 * gold


def moves(cells):
    """묶을 수 있는 네모를 하나씩 (개수, 네모). 가장자리 줄이 모두 빈 네모는 더 작은 것과 같으므로 뺌"""
    for y0 in range(B.ROWS):
        total, gold, count, bad = ([0] * B.COLS for _ in range(4))
        top = [cells[y0 * B.COLS + x] for x in range(B.COLS)]
        for y1 in range(y0, B.ROWS):
            row = cells[y1 * B.COLS:(y1 + 1) * B.COLS]
            for x, c in enumerate(row):
                if c is None or not c.ripe:
                    continue
                if c.v == B.STONE:
                    bad[x] = 1
                    continue
                count[x] += 1
                if c.v == B.GOLD:
                    gold[x] += 1
                else:
                    total[x] += c.v
            for x0 in range(B.COLS):
                if bad[x0] or not count[x0]:
                    continue
                s = g = n = 0
                in_top = in_row = False
                for x1 in range(x0, B.COLS):
                    if bad[x1]:
                        break
                    s, g, n = s + total[x1], g + gold[x1], n + count[x1]
                    if s + g > B.GOAL:
                        break
                    in_top = in_top or (top[x1] is not None and top[x1].ripe)
                    in_row = in_row or (row[x1] is not None and row[x1].ripe)
                    if count[x1] and in_top and in_row and fits(s, g, n):
                        yield n, (x0, y0, x1, y1)


def missed(cells, limit, rng):
    """끝난 판에서 묶을 수 있었던 네모를 겹치지 않게 limit 개까지, 작은 것부터. 크기가 같으면 무작위(한쪽에 몰리지 않게).
    서로 맞닿지 않는 것을 먼저 고르고(붙으면 한 덩어리로 보임), 모자랄 때만 맞닿은 것도 고름"""
    found = [rect for _, rect in moves(cells)]
    rng.shuffle(found)
    found.sort(key=_area)
    out = []
    for gap in (1, 0):
        for r in found:
            if len(out) >= limit:
                break
            if all(r[2] + gap < o[0] or o[2] + gap < r[0] or r[3] + gap < o[1] or o[3] + gap < r[1] for o in out):
                out.append(r)
    return sorted(out, key=_area)


def _area(r):
    return (r[2] - r[0] + 1) * (r[3] - r[1] + 1)


class World:
    def __init__(self, rule, rng):
        self.rule, self.rng = rule, rng
        self.score = 0              # 거둔 작물 수
        self.crates = 0             # 거둔 횟수
        self.time = 0.0             # 흐른 게임 시간
        self.left = B.SECONDS
        self.state = "in"
        self._events = []
        self._sprouts = []          # [Crop, 다 자랄 때까지 남은 초]
        self._grow = rule.values["grow"]
        self._stuck = False         # 묶을 곳이 없어 섞기를 기다림
        self.deal()

    def deal(self):
        """새 판을 깖"""
        v = self.rule.values
        self.cells = [Crop(n) for n in self.rng.choices(range(1, 10), v["weights"], k=SIZE)]
        self._sprouts = []
        at = self.rng.sample(range(SIZE), v["gold"] + v["stone"] + v["clock"])
        for i, k in enumerate(at):
            if i < v["gold"]:
                self.cells[k].v = B.GOLD
            elif i < v["gold"] + v["stone"]:
                self.cells[k].v = B.STONE
            elif self.crates == 0:                  # 시계는 처음 판에만 (판이 끝없이 늘지 않게)
                self.cells[k].clock = True
        self.state, self._wait = "in", B.INTRO
        self._events.append(("deal",))

    def counts(self):
        """서버에 보낼 횟수"""
        return {"crates": self.crates}

    # ----- 묶기 -----
    def inside(self, rect):
        """네모 안의 (칸, Crop) 목록 (빈칸·새싹은 뺌)"""
        x0, y0, x1, y1 = rect
        at = (y * B.COLS + x for y in range(y0, y1 + 1) for x in range(x0, x1 + 1))
        return [(i, self.cells[i]) for i in at if self.cells[i] is not None and self.cells[i].ripe]

    def ok(self, rect):
        """이 네모를 지금 거둘 수 있는지"""
        got = [c for _, c in self.inside(rect)]
        if self.state != "play" or any(c.v == B.STONE for c in got):
            return False
        return fits(sum(c.v for c in got if c.v != B.GOLD), sum(c.v == B.GOLD for c in got), len(got))

    def take(self, rect):
        """네모를 거둠. 합이 10이 아니거나 지금 거둘 수 없으면 False (벌은 없음)"""
        if not self.ok(rect):
            return False
        got = self.inside(rect)
        for i, _ in got:
            self.cells[i] = None
        self.score += len(got)
        self.crates += 1
        self._events.append(("crate", rect, got, any(c.v == B.GOLD for _, c in got)))
        plus = B.CLOCK_PLUS * sum(c.clock for _, c in got)
        if plus:
            self.left += plus
            self._events.append(("clock", plus))
        if self.rule.values["fall"]:
            self._fall(range(rect[0], rect[2] + 1))
        self._look()
        return True

    def _fall(self, columns):
        moved = []
        for x in columns:
            to = B.ROWS - 1
            for y in range(B.ROWS - 1, -1, -1):
                c = self.cells[y * B.COLS + x]
                if c is None:
                    continue
                if to != y:
                    self.cells[y * B.COLS + x], self.cells[to * B.COLS + x] = None, c
                    moved.append((c, y * B.COLS + x, to * B.COLS + x))
                to -= 1
        if moved:
            self._events.append(("fall", moved))

    def _look(self):
        """묶을 곳이 없으면 섞기를 예약. 이때부터 남은 시간은 멈춤"""
        if next(moves(self.cells), None) is None:
            self.state, self._wait, self._stuck = "mix", B.STUCK_WAIT, True

    def _mix(self):
        """작물의 자리를 서로 바꿈 (돌과 빈칸은 그대로). 여러 번 해도 묶을 곳이 없으면 새 판"""
        for c, _ in self._sprouts:
            c.ripe = True
        self._sprouts = []
        self._stuck = False
        old = {i: c for i, c in enumerate(self.cells) if c is not None and c.v != B.STONE}
        at = list(old)
        for _ in range(B.MIX_TRIES):
            to = self.rng.sample(at, len(at))
            for a, b in zip(at, to):
                self.cells[b] = old[a]
            if next(moves(self.cells), None) is not None:
                self._wait = B.MIX_SECONDS
                self._events.append(("mix", [(old[a], a, b) for a, b in zip(at, to)]))
                return
        self.deal()

    # ----- 시간 -----
    def step(self, dt):
        """dt초를 보내고 그동안 일어난 일을 돌려줌 (take 로 거둔 일도 여기서 나옴)"""
        if self.state in ("in", "mix"):
            self._wait -= dt
            if self._wait <= 0:
                if self._stuck:
                    self._mix()
                else:
                    self.state = "play"
        elif self.state == "play":
            self._play(min(dt, self.left))
        out, self._events = self._events, []
        return out

    def _play(self, dt):
        before = math.ceil(self.left)
        self.time += dt
        self.left -= dt
        for s in self._sprouts:
            s[1] -= dt
            if s[1] <= 0:
                s[0].ripe = True
        if any(c.ripe for c, _ in self._sprouts):       # 다 자란 작물이 마지막 묶을 곳을 막을 수 있음
            self._sprouts = [s for s in self._sprouts if not s[0].ripe]
            self._look()
        if self.rule.values["grow"]:
            self._grow -= dt
            if self._grow <= 0:
                self._grow += self.rule.values["grow"]
                empty = [i for i, c in enumerate(self.cells) if c is None]
                if empty:
                    i = self.rng.choice(empty)
                    self.cells[i] = Crop(self.rng.choices(range(1, 10), self.rule.values["weights"])[0], ripe=False)
                    self._sprouts.append([self.cells[i], B.SPROUT])
                    self._events.append(("grow", i, self.cells[i]))
        if self.left <= 1e-9:
            self.left = 0.0
            self.state = "over"
            self._events.append(("over",))
        elif math.ceil(self.left) < before and math.ceil(self.left) <= B.LAST_SECONDS:
            self._events.append(("tick", math.ceil(self.left)))
