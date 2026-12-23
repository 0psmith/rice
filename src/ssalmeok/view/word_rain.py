"""오락실 '단어 소나기' 화면 규칙 (Qt 없음): 비 오는 논의 날씨, 모 자리와 쓰러질 모, 개구리·모 그림 고르기.
그리기는 ui/windows/arcade/word_rain.py 가 하고, 판 규칙은 core/arcade/word_rain.py 의 WordRain 입니다.
설계 docs/plans/2026-12-23-단어-소나기-그림.md (이슈 #302)."""
from ssalmeok.core.arcade.word_rain import HP

# ── 날씨 (0 이슬비, 1 비, 2 천둥) ───────────────────────────
WEATHERS = 3
RAIN_LINES = (40, 90, 150)          # 날씨마다 비 줄기 수
SCENE_SHADE = (0, 38, 76)           # 날씨마다 풍경 위에 덮는 어둠 (알파 0~255)
WEATHER_FADE = 1.5                  # 날씨가 바뀔 때 섞어 넘기는 시간(초)
BOLT_GAP = (6.0, 12.0)              # 천둥 날씨에서 번개 사이 (초)
FLASH_SECONDS = 0.15                # 번개 때 마당이 하얗게 번쩍이는 시간

# ── 모 (체력) ────────────────────────────────────────────
SEEDLINGS = HP                      # 모 10포기 = 체력 10
SEED_X0, SEED_DX = 24, 40           # i 번째 모 가운데 x = SEED_X0 + SEED_DX * i
SEED_BASE = 392                     # 모 밑동 y (마당 좌표)
BEND_SECONDS = 0.3                  # 맞아서 휜 뒤 쓰러질 때까지

# ── 개구리 ───────────────────────────────────────────────
FROG_X, FROG_BASE = 448, 396        # 개구리 가운데 x, 발 y
FROG_MOOD_SECONDS = 0.8             # 기뻐함·놀람이 이어지는 시간
FROG_IDLE, FROG_CHEER, FROG_OOPS, FROG_COLD = 0, 2, 3, 4


def weather_of(stage):
    """단계 -> 날씨. 1~2 이슬비, 3~5 비, 6 이상 천둥."""
    if stage <= 2:
        return 0
    return 1 if stage <= 5 else 2


def seedling_x(i):
    return SEED_X0 + SEED_DX * i


def knock(standing, x):
    """논에 닿은 단어 가운데 x 에서 가장 가까운 서 있는 모의 번호 (같으면 왼쪽). 서 있는 모가 없으면 None."""
    best = None
    for i, up in enumerate(standing):
        if up and (best is None or abs(seedling_x(i) - x) < abs(seedling_x(best) - x)):
            best = i
    return best


def seedling_frame(i, clock, bend_left, fallen):
    """i 번째 모의 그림 번호: 0·1 흔들림(모마다 엇갈림), 2 휨, 3 쓰러짐."""
    if fallen:
        return 3
    if bend_left > 0:
        return 2
    return int(clock * 1.5 + i * 0.37) % 2


def frog_frame(clock, mood, mood_left, ice):
    """개구리 그림 번호. 기뻐함·놀람(남은 시간이 있을 때) > 떪(얼음 동안) > 가만히(0·1 번갈아)."""
    if mood_left > 0 and mood in (FROG_CHEER, FROG_OOPS):
        return mood
    if ice:
        return FROG_COLD
    return int(clock * 2) % 2


def weather_mix(prev, cur, since):
    """날씨가 prev -> cur 로 바뀐 지 since 초: (아래 날씨, 위 날씨, 위 날씨의 불투명도 0~1)."""
    if prev == cur or since >= WEATHER_FADE:
        return cur, cur, 1.0
    return prev, cur, max(0.0, since / WEATHER_FADE)
