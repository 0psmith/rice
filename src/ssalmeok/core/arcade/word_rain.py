"""쌀먹 - 오락실 첫 게임 '단어 소나기' 규칙 (Qt 없음).

위에서 단어가 떨어지고, 입력한 글이 화면의 단어와 같으면 그 단어가 사라지며 점수를 얻습니다.
단어가 바닥에 닿으면 체력이 줄고, 0이 되면 끝납니다. 일정 수를 없앨 때마다 단계가 올라
더 빨리, 더 자주 떨어집니다. 화면 없이 `step(dt)`와 `submit(글)`만으로 돌아갑니다
(난수 `rng`를 바꿔 넣을 수 있음). 점수와 센 수(글자·단어·단계)는 서버가 판을 확인할 때
같은 규칙으로 따져 봅니다: 점수 <= 글자 수 x 10 x 단계 x GOLD_MULT, 단계 <= 1 + 단어 수 // STAGE_WORDS.
"""
import unicodedata
from dataclasses import dataclass

# ── 규칙 상수 ─────────────────────────────────────────────
HP = 10                 # 시작 체력 (단어가 바닥에 닿을 때마다 1)
STAGE_WORDS = 15        # 이만큼 없앨 때마다 단계가 1 오름
ICE_SECONDS = 5         # 얼음 단어를 맞히면 느려지는 시간(초)
ICE_FACTOR = 0.4        # 얼음 동안 시간이 흐르는 비율 (이동·나오는 간격 모두)
GOLD_MULT = 3           # 황금 단어 점수 배수
LETTER_POINTS = 10      # 글자 하나당 기본 점수 (x 단계)
MIN_LEN, MAX_LEN = 2, 6  # 단어 글자 수 범위

# ── 속도 곡선 (한 판이 보통 2~5분 걸리게) ───────────────────
BASE_SPEED = 30.0       # 단계 1에서 떨어지는 속도 (px/초)
SPEED_GROWTH = 1.13     # 단계마다 곱해지는 속도 배수
BASE_INTERVAL = 2.6     # 단계 1에서 새 단어가 나오는 간격(초)
INTERVAL_DECAY = 0.88   # 단계마다 곱해지는 간격 배수
MIN_INTERVAL = 0.55     # 아무리 단계가 높아도 이보다 촘촘하지는 않음
FIRST_SPAWN = 1.0       # 시작하고 첫 단어가 나올 때까지(초)

# ── 특별 단어 (한 번 뽑은 난수 r 하나로 정함) ────────────────
GOLD_CHANCE = 0.06
ICE_CHANCE = 0.05

# ── 자리 ─────────────────────────────────────────────────
CHAR_W = 24             # 글자 하나 폭(px) 어림. 단어가 오른쪽 끝을 넘지 않게 x를 정할 때만 씀
MARGIN = 8


def fall_speed(stage):
    """단계별 떨어지는 속도 (px/초)."""
    return BASE_SPEED * SPEED_GROWTH ** (stage - 1)


def spawn_interval(stage):
    """단계별 새 단어가 나오는 간격 (초)."""
    return max(MIN_INTERVAL, BASE_INTERVAL * INTERVAL_DECAY ** (stage - 1))


@dataclass
class Drop:
    """떨어지는 단어 하나. x, y는 단어 왼쪽 위 (y가 클수록 아래). kind: normal / gold / ice."""
    word: str
    x: float
    y: float
    kind: str = "normal"


def _norm(text):
    return unicodedata.normalize("NFC", text).strip()


def load_words(path):
    """단어 파일을 읽습니다. 빈 줄과 `#` 줄은 빼고, 2~6글자만 남깁니다."""
    words = []
    with open(path, encoding="utf-8-sig") as f:
        for line in f:
            w = _norm(line)
            if not w or w.startswith("#"):
                continue
            if MIN_LEN <= len(w) <= MAX_LEN:
                words.append(w)
    return words


class WordRain:
    """단어 소나기 한 판. `step`으로 시간을 보내고 `submit`으로 단어를 칩니다."""

    def __init__(self, words, rng, width=480, height=480):
        if not words:
            raise ValueError("단어가 없습니다")
        self.words_list = list(words)
        self.rng = rng
        self.width = width
        self.height = height
        self.drops = []
        self.score = 0
        self.hp = HP
        self.stage = 1
        self.words = 0        # 없앤 단어 수
        self.letters = 0      # 맞힌 글자 수 합
        self.over = False
        self.elapsed = 0.0    # 지난 시간(초, 얼음과 상관없이 실제 시간)
        self.ice_left = 0.0   # 얼음으로 느려지는 시간이 남은 초
        self._spawn_in = FIRST_SPAWN

    def counts(self):
        """서버에 보낼 센 수."""
        return {"words": self.words, "letters": self.letters, "stage": self.stage}

    # ── 시간 ──────────────────────────────────────────────
    def step(self, dt):
        """dt초를 보냅니다. 이번에 바닥에 닿은 단어 목록을 돌려줍니다(체력이 그만큼 줄어듦)."""
        if self.over or dt <= 0:
            return []
        self.elapsed += dt
        # 얼음이 도중에 끝나면 느린 만큼 + 보통 만큼
        slow = min(dt, self.ice_left)
        self.ice_left = max(0.0, self.ice_left - dt)
        eff = slow * ICE_FACTOR + (dt - slow)

        dy = fall_speed(self.stage) * eff
        for d in self.drops:
            d.y += dy
        hit = []
        # 가장 아래부터 처리해, 체력이 0이 되면 나머지는 그대로 둔다
        for d in sorted(self.drops, key=lambda d: -d.y):
            if d.y < self.height:
                break
            self.drops.remove(d)
            hit.append(d.word)
            self.hp -= 1
            if self.hp <= 0:
                self.hp = 0
                self.over = True
                return hit
        self._spawn_in -= eff
        while self._spawn_in <= 0:
            self._spawn()
            self._spawn_in += spawn_interval(self.stage)
        return hit

    def _spawn(self):
        # 화면에 이미 있는 단어는 되도록 피한다 (몇 번만 다시 뽑음)
        on_screen = {d.word for d in self.drops}
        word = self.rng.choice(self.words_list)
        for _ in range(5):
            if word not in on_screen:
                break
            word = self.rng.choice(self.words_list)
        room = max(0, self.width - 2 * MARGIN - CHAR_W * len(word))
        x = MARGIN + self.rng.random() * room
        r = self.rng.random()
        kind = "gold" if r < GOLD_CHANCE else "ice" if r < GOLD_CHANCE + ICE_CHANCE else "normal"
        self.drops.append(Drop(word, x, 0.0, kind))

    # ── 입력 ──────────────────────────────────────────────
    def submit(self, text):
        """친 글을 확인합니다. 맞으면 가장 아래의 같은 단어를 없애고 얻은 점수를, 아니면 0을 돌려줍니다."""
        if self.over:
            return 0
        text = _norm(text)
        if not text:
            return 0
        same = [d for d in self.drops if d.word == text]
        if not same:
            return 0
        d = max(same, key=lambda d: d.y)
        self.drops.remove(d)
        points = len(d.word) * LETTER_POINTS * self.stage
        if d.kind == "gold":
            points *= GOLD_MULT
        elif d.kind == "ice":
            self.ice_left = float(ICE_SECONDS)
        self.score += points
        self.words += 1
        self.letters += len(d.word)
        self.stage = 1 + self.words // STAGE_WORDS
        return points
