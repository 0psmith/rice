"""쌀먹 - 오락실 두 번째 게임 '두더지 잡기' 규칙 (Qt 없음).

3x3 구멍에서 두더지가 올라왔다가 들어갑니다. 올라와 있는 동안 클릭해 잡으면 점수를 얻고,
연속으로 잡을수록 콤보 배수가 오릅니다. 놓치면 콤보가 끊기고, 빈 곳을 누르면(헛방) 0.5초,
병아리를 누르면 3초가 깎입니다. 한 판은 60초이고 10초마다 단계가 올라 점점 빨라집니다.
화면 없이 `step(dt)`와 `tap(구멍)`만으로 돌아갑니다(난수 `rng`를 바꿔 넣을 수 있음).
점수와 센 수(잡은 수·누른 수·최고 단계)는 서버가 판을 확인할 때 같은 규칙(`check`)으로 따져 봅니다.
"""
from dataclasses import dataclass

# ── 규칙 상수 ─────────────────────────────────────────────
GAME_SECONDS = 60       # 한 판 길이(초)
STAGE_SECONDS = 10      # 실제로 흐른 게임 시간이 이만큼 지날 때마다 단계가 1 오름
MAX_STAGE = 6
HOLES = 9               # 구멍 3x3 (0~8, 왼쪽 위부터 가로로)
POINTS = 30             # 두더지 하나의 기본 점수 (x 단계 x 콤보 배수). 10 -> 30 (이슈 #122, 서버 20261227000000_whack_points.sql)
GOLD_MULT = 3           # 황금 두더지 점수 배수
MISS_PENALTY = 0.5      # 헛방 벌칙(남은 시간 초)
CHICK_PENALTY = 3.0     # 병아리를 때린 벌칙(남은 시간 초)

# ── 움직임 시간 ───────────────────────────────────────────
RISE = 0.12             # 올라오는 시간, 내려가는 시간(초)
HIT_SHOW = 0.25         # 맞은 그림을 그대로 보이는 시간(초)
FIRST_SPAWN = 0.6       # 시작하고 첫 대상이 나올 때까지(초)

# ── 단계표 (단계 1부터, 인덱스는 단계 - 1) ───────────────────
UP_TIME = (1.2, 1.0, 0.85, 0.7, 0.6, 0.5)           # 맞힐 수 있는 시간(초)
SPAWN_GAP = (0.9, 0.75, 0.6, 0.5, 0.42, 0.35)       # 새 대상이 나오는 간격(초)
MAX_UP = (1, 2, 2, 3, 3, 4)                         # 한 번에 맞힐 수 있는 대상 수

# ── 특별 대상 (한 번 뽑은 난수 r 하나로 정함) ────────────────
GOLD_CHANCE = 0.05
HELMET_CHANCE = 0.15    # 단계 3부터
CHICK_CHANCE = 0.15     # 단계 2부터
GOLD_LIFE = 0.6         # 황금은 맞힐 수 있는 시간이 UP_TIME x 이것
HELMET_STAGE = 3
CHICK_STAGE = 2

_EPS = 1e-9             # 시간 비교에서 소수점 오차를 받아 주는 값


def combo_mult(combo):
    """연속으로 잡은 수(이번 것 포함)에 따른 점수 배수: 10 이상 3, 5 이상 2, 아니면 1."""
    if combo >= 10:
        return 3
    if combo >= 5:
        return 2
    return 1


@dataclass
class Target:
    """구멍에서 올라온 대상 하나. kind: mole / gold / helmet / chick.

    life는 맞힐 수 있는 초(올라오기 시작한 때부터), age는 올라온 지 지난 초입니다.
    맞으면 hit_at에 그때의 age가 들어가고, 그림은 HIT_SHOW 동안 그대로 보이다 내려갑니다.
    """
    hole: int
    kind: str
    life: float
    age: float = 0.0
    hp: int = 1                     # 헬멧 두더지는 2
    hit_at: float | None = None
    bare: bool = False              # 헬멧이 벗겨짐

    def hittable(self):
        return self.hit_at is None and self.age < self.life

    def height(self):
        """올라온 정도 0~1 (0 = 구멍 속, 1 = 다 올라옴)."""
        if self.hit_at is None:
            if self.age < RISE:
                return max(0.0, self.age / RISE)
            if self.age <= self.life:
                return 1.0
            return max(0.0, 1.0 - (self.age - self.life) / RISE)
        sink = self.hit_at + HIT_SHOW
        if self.age <= sink:
            return min(1.0, self.age / RISE)
        return max(0.0, 1.0 - (self.age - sink) / RISE)

    def done(self):
        """다 내려가 구멍 속으로 사라졌는지."""
        end = self.life if self.hit_at is None else self.hit_at + HIT_SHOW
        return self.age >= end + RISE


@dataclass
class Tap:
    """클릭 한 번의 결과. kind: hit(잡음) / helmet(헬멧만 벗김) / chick(병아리를 때림) / miss(헛방)."""
    kind: str
    points: int = 0
    penalty: float = 0.0            # 깎인 남은 시간(초)
    hole: int | None = None


class Whack:
    """두더지 잡기 한 판. `step`으로 시간을 보내고 `tap`으로 구멍을 칩니다."""

    def __init__(self, rng):
        self.rng = rng
        self.targets = []
        self.time_left = float(GAME_SECONDS)
        self.elapsed = 0.0        # 실제로 흐른 게임 시간(초, 벌칙과 상관없음)
        self.stage = 1
        self.max_stage = 1
        self.score = 0
        self.combo = 0
        self.hits = 0             # 잡은 수
        self.taps = 0             # 마당 안을 누른 수 (헛방·병아리·헬멧 포함)
        self.over = False
        self._spawn_in = FIRST_SPAWN

    def counts(self):
        """서버에 보낼 센 수."""
        return {"hits": self.hits, "taps": self.taps, "stage": self.max_stage}

    # ── 시간 ──────────────────────────────────────────────
    def step(self, dt):
        """dt초를 보냅니다. 이번에 놓친 대상(맞히지 못하고 맞힐 수 있는 시간이 지난 두더지) 목록을 돌려줍니다."""
        if self.over or dt <= 0:
            return []
        # 판이 끝나는 때(60초, 또는 벌칙으로 남은 시간 0)를 넘어서 흐르지 않게 자름
        dt = min(dt, GAME_SECONDS - self.elapsed, max(self.time_left, 0.0))
        self.elapsed += dt
        self.time_left -= dt
        self.stage = min(MAX_STAGE, 1 + int(self.elapsed // STAGE_SECONDS))
        self.max_stage = max(self.max_stage, self.stage)

        missed = []
        for t in self.targets:
            before = t.age
            t.age += dt
            # 병아리는 놓쳐도 아무 일 없음
            if t.kind != "chick" and t.hit_at is None and before < t.life <= t.age:
                missed.append(t)
        if missed:
            self.combo = 0
        self.targets = [t for t in self.targets if not t.done()]

        if self.time_left <= _EPS or self.elapsed >= GAME_SECONDS - _EPS:
            self._finish()
            return missed

        self._spawn_in -= dt
        while self._spawn_in <= 0:
            self._spawn()
            self._spawn_in += SPAWN_GAP[self.stage - 1]
        return missed

    def _finish(self):
        self.over = True
        self.time_left = 0.0
        if GAME_SECONDS - self.elapsed <= _EPS:
            self.elapsed = float(GAME_SECONDS)

    def _spawn(self):
        up = sum(1 for t in self.targets if t.hittable())
        if up >= MAX_UP[self.stage - 1]:
            return
        used = {t.hole for t in self.targets}      # 내려가는 중인 구멍도 쓰는 중
        free = [h for h in range(HOLES) if h not in used]
        if not free:
            return
        r = self.rng.random()
        kind = "mole"
        edge = GOLD_CHANCE
        if r < edge:
            kind = "gold"
        else:
            if self.stage >= HELMET_STAGE:
                edge += HELMET_CHANCE
                if r < edge:
                    kind = "helmet"
            if kind == "mole" and self.stage >= CHICK_STAGE:
                edge += CHICK_CHANCE
                if r < edge:
                    kind = "chick"
        hole = self.rng.choice(free)
        life = UP_TIME[self.stage - 1]
        if kind == "gold":
            life *= GOLD_LIFE
        self.targets.append(Target(hole, kind, life, hp=2 if kind == "helmet" else 1))

    # ── 입력 ──────────────────────────────────────────────
    def tap(self, hole):
        """마당 안을 한 번 눌렀습니다. hole은 누른 구멍(0~8), 구멍이 아닌 곳이면 None."""
        if self.over:
            return Tap("miss")
        self.taps += 1
        target = None
        if isinstance(hole, int) and 0 <= hole < HOLES:
            for t in self.targets:
                if t.hole == hole and t.hittable():
                    target = t
                    break
        else:
            hole = None
        if target is None:
            self.combo = 0
            self._lose(MISS_PENALTY)
            return Tap("miss", penalty=MISS_PENALTY, hole=hole)
        if target.kind == "chick":
            target.hit_at = target.age
            self.combo = 0
            self._lose(CHICK_PENALTY)
            return Tap("chick", penalty=CHICK_PENALTY, hole=hole)
        if target.kind == "helmet" and target.hp == 2:
            target.hp = 1
            target.bare = True
            return Tap("helmet", hole=hole)
        target.hit_at = target.age
        self.hits += 1
        self.combo += 1
        points = POINTS * self.stage * combo_mult(self.combo)
        if target.kind == "gold":
            points *= GOLD_MULT
        self.score += points
        return Tap("hit", points=points, hole=hole)

    def _lose(self, seconds):
        self.time_left -= seconds
        if self.time_left <= _EPS:
            self._finish()


def check(score, counts, seconds, cfg):
    """서버 `private.arcade_check_whack`과 같은 식. 문제가 없으면 None, 있으면 까닭("counts"/"taps"/"stage"/"score").

    seconds는 서버가 잰 흐른 초입니다. 앱은 서버 시작 답을 기다리지 않고 판을 시작하므로
    서버가 잰 시간이 게임 시간보다 짧을 수 있어, 흐른 초에 10초 여유를 줍니다.
    """
    if not isinstance(counts, dict) or any(
            not isinstance(counts.get(k), int) or isinstance(counts.get(k), bool) or counts[k] < 0
            for k in ("hits", "taps", "stage")):
        return "counts"
    secs = max(seconds, 0) + 10
    if counts["taps"] > secs * cfg["max_cps"] or counts["hits"] > counts["taps"]:
        return "taps"
    if not 1 <= counts["stage"] <= MAX_STAGE or counts["stage"] > 1 + secs // STAGE_SECONDS:
        return "stage"
    if score < 0 or score > counts["hits"] * POINTS * counts["stage"] * 3 * GOLD_MULT:
        return "score"
    return None
