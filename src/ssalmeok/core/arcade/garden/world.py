"""또르르 텃밭 - 한 판의 규칙 (Qt 없음). step() 을 B.STEP 초마다 부르면 일어난 일 목록을 돌려줍니다.

일어난 일 (튜플):
- ("drop", 종류)                                    작물을 놓음 (쌍둥이 밭은 작물마다 하나씩)
- ("merge", 새 종류 또는 None, x, y, 점수, 연쇄 수)    둘이 합쳐짐 (None 은 호박 둘이 사라진 것)
- ("danger",)                                       넘침 선에 걸친 작물이 생김 (없다가 생길 때 한 번)
- ("soon", x) / ("mole", x)                         두더지가 칠 자리가 정해짐 / 두더지가 침
- ("wind", 방향)                                    바람이 바뀜 (1 오른쪽, -1 왼쪽)
- ("over",) / ("limit",)                            넘쳐서 끝 / 시간 상한으로 끝

넘침은 작물마다 따로 잽니다: 생긴 지 GRACE 초가 지난 작물의 위 끝이 선(y = 0)보다 OVER_SECONDS 초 이어서 위에 있으면 끝."""
from ssalmeok.core.arcade.garden import COUNT_KEYS
from ssalmeok.core.arcade.garden.physics import Space
from ssalmeok.core.balance import garden as B

WATCH_EVERY = 4         # 넘침 선은 이 스텝마다 한 번 봄 (1/30초. 매 스텝 보면 계산의 절반이 여기에 듦)
TWIN_LAP = 1            # 같은 작물 둘이 나란히 떨어질 때 겹쳐 두는 폭(px). 딱 닿게만 두면 합쳐질지가 소수점에 달림
DROP_GAP = 4            # 놓은 작물의 아래 끝이 넘침 선보다 이만큼 위에서 시작함(px)


class World:
    """텃밭 한 판. rule 은 today.Rule, rng 는 떨어지는 작물을 고를 random.Random"""

    def __init__(self, rule, rng):
        self.rule, self.rng = rule, rng
        v = rule.values
        self.width = v["width"]
        self.weights = v["weights"]
        self.space = Space(self.width, B.H, gx=v["gx"], friction=v["friction"], elasticity=v["elasticity"], peg=v["peg"],
                           valley=v["valley"])
        self.time = 0.0
        self.score = 0
        self.drops = 0
        self.merges = [0] * len(B.CROPS)        # k번 칸: k 종류 둘을 합친 횟수
        self.state = "play"
        self.danger = 0.0                       # 가장 오래 걸친 작물이 끝까지 간 비율 (0 ~ 1)
        self.now, self.next = self.draw(), self.draw()      # 한 번에 떨어질 작물 종류들 (하나, 쌍둥이 밭은 왼쪽·오른쪽 둘)
        self.mole = None                        # 두더지가 칠 자리 x (알린 때부터 칠 때까지)
        self.wind = 0                           # 지금 바람 (1 오른쪽, -1 왼쪽, 0 없음)
        self._mole_at = None                    # 두더지가 칠 때
        self._calm = 0.0                        # 이때까지는 넘침을 세지 않음
        self._turning = False                   # 다음을 놓을 수 있게 되면 바람이 바뀜
        self._wait = 0.0                        # 다음을 놓을 수 있을 때까지 남은 초
        self._born = {}                         # 번호 -> 생긴 때
        self._chain = {}                        # 합쳐서 생긴 작물 번호 -> 몇 번째 연쇄로 생겼는지
        self._over = {}                         # 번호 -> 넘침 선에 이어서 걸친 초
        self._steps = 0
        self._events = []
        if v["wind"]:
            self.wind = 1
            self.space.push(v["wind"])

    # ----- 놓기 -----
    def draw(self):
        """다음에 떨어질 작물 종류들"""
        return tuple(self.rng.choices(range(B.DROP_KINDS), self.weights, k=2 if self.rule.values["twin"] else 1))

    @property
    def ready(self):
        """지금 놓을 수 있는지"""
        return self.state == "play" and self._wait <= 1e-9

    @property
    def half(self):
        """지금 놓을 것의 너비의 반"""
        return sum(B.RADII[k] for k in self.now)

    def clamp(self, x):
        """지금 작물을 놓을 수 있는 자리로 맞춘 x (둘이면 그 가운데)"""
        return min(max(x, self.half), self.width - self.half)

    def pieces(self, x):
        """x 에 놓으면 떨어질 것들 [(종류, 가운데 x)]"""
        x = self.clamp(x)
        if len(self.now) == 1:
            return [(self.now[0], x)]
        a, b = self.now
        lap = TWIN_LAP / 2 if a == b else 0
        return [(a, x - self.half + B.RADII[a] + lap), (b, x + self.half - B.RADII[b] - lap)]

    def drop(self, x):
        """지금 작물을 x 에 떨어뜨림. 놓을 수 없는 때면 False"""
        if not self.ready:
            return False
        for kind, cx in self.pieces(x):
            self.put(kind, cx, -B.RADII[kind] - DROP_GAP)
            self._events.append(("drop", kind))
        self.drops += len(self.now)
        self._wait = B.COOLDOWN * len(self.now)         # 둘이면 두 배: 초당 놓은 수가 다른 밭과 같음
        self.now, self.next = self.next, self.draw()
        if self.rule.values["mole"]:
            if self.mole_left == B.MOLE_WARN:
                self.mole = self.rng.uniform(B.MOLE_EDGE, self.width - B.MOLE_EDGE)
                self._events.append(("soon", self.mole))
            elif self.mole_left == 0:
                self._mole_at = self.time + B.MOLE_DELAY
                self._wait = B.MOLE_WAIT
        if self.wind and self.drops % B.WIND_EVERY == 0:
            self._turning = True
            self._wait = B.WIND_WAIT
        return True

    @property
    def mole_left(self):
        """두더지가 칠 때까지 더 놓을 수 (0 이면 곧 침)"""
        return -self.drops % B.MOLE_EVERY

    @property
    def wind_left(self):
        """바람이 바뀔 때까지 더 놓을 수 (0 이면 곧 바뀜)"""
        return 0 if self._turning else B.WIND_EVERY - self.drops % B.WIND_EVERY

    def put(self, kind, x, y):
        """작물 하나를 그 자리에 둠 (놓기·합치기가 씀). 번호를 돌려줌"""
        no = self.space.add(x, y, B.RADII[kind], kind)
        self._born[no] = self.time
        return no

    def balls(self):
        """작물 목록 [(번호, x, y, 각도, 반지름, 종류)]"""
        return self.space.balls()

    def counts(self):
        """서버로 보내는 확인용 횟수"""
        return dict(zip(COUNT_KEYS, [self.drops, *self.merges]))

    # ----- 시간 -----
    def step(self):
        """B.STEP 초를 보내고 일어난 일 목록을 돌려줌. 끝난 판이면 빈 목록"""
        if self.state != "play":
            return []
        self.time += B.STEP
        self._wait = max(0.0, self._wait - B.STEP)
        if self._turning and self.ready:
            self._turn_wind()
        if self._mole_at is not None and self.time >= self._mole_at:
            self._hit()
        pairs = self.space.step()
        if pairs:
            self._merge(pairs)
        self._steps += 1
        if self._steps % WATCH_EVERY == 0:
            self._watch_line()
        if self.state == "play" and self.time >= B.LIMIT_SECONDS:
            self._finish("limit")
        out, self._events = self._events, []
        return out

    def _turn_wind(self):
        self._turning = False
        self.wind = -self.wind
        self.space.push(self.rule.values["wind"] * self.wind)
        self._events.append(("wind", self.wind))

    def _hit(self):
        """두더지가 침. 튀어 오른 작물 때문에 끝나지 않게 잠깐 넘침을 세지 않음"""
        self.space.kick(self.mole, B.MOLE_REACH, B.MOLE_KICK)
        self._events.append(("mole", self.mole))
        self._calm = self.time + B.MOLE_CALM
        self._over, self.danger = {}, 0.0
        self.mole = self._mole_at = None

    def _merge(self, pairs):
        at = {b[0]: b for b in self.space.balls()}
        for a, b in pairs:
            if a not in at or b not in at:          # 이번 스텝에 이미 다른 것과 합쳐짐
                continue
            (_, ax, ay, _, _, kind), (_, bx, by, _, _, _) = at.pop(a), at.pop(b)
            chain = 1 + max(self._chained(a), self._chained(b))
            for no in (a, b):
                self.space.remove(no)
                for d in (self._born, self._chain, self._over):
                    d.pop(no, None)
            x, y, new = (ax + bx) / 2, (ay + by) / 2, None
            if kind + 1 < len(B.CROPS):
                new, r = kind + 1, B.RADII[kind + 1]
                x, y = min(max(x, r), self.width - r), min(y, self.space.floor(x, r))
                self._chain[self.put(new, x, y)] = chain
            self.score += B.POINTS[kind]
            self.merges[kind] += 1
            self._events.append(("merge", new, x, y, B.POINTS[kind], chain))

    def _chained(self, no):
        """번호 no 가 방금 합쳐서 생긴 작물이면 그 연쇄 수, 아니면 0"""
        return self._chain.get(no, 0) if self.time - self._born[no] <= B.CHAIN_SECONDS else 0

    def _watch_line(self):
        before, over = self.danger, {}
        for no, _, y, _, r, _ in self.space.balls() if self.time >= self._calm else ():
            if y - r < 0 and self.time - self._born[no] > B.GRACE:
                over[no] = self._over.get(no, 0.0) + B.STEP * WATCH_EVERY
        self._over = over
        self.danger = min(1.0, (max(over.values(), default=0.0) + 1e-9) / B.OVER_SECONDS) if over else 0.0
        if self.danger > 0 and before == 0:
            self._events.append(("danger",))
        if self.danger >= 1.0:
            self._finish("over")

    def _finish(self, state):
        self.state = state
        self._events.append((state,))
