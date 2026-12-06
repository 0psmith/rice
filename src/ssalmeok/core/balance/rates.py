"""쌀먹 - 서버에서 정하는 배율과 뽑기 값 (관리자가 바꿈, docs/plans/2026-12-04-관리자-기능.md,
docs/plans/2026-12-04-정책-예약-적용.md). 서버 game_rates() / game_policy() 와 같은 규칙: 이상한 값은 그 칸의 기본값.
배수 (기본 1, 0.1 ~ 10):
- exp:  키 입력 1번에 오르는 레벨 경험치 (레벨 부스터 배수와 곱함)
- grow: 키 입력 1번에 자라는 작물 진행 (작물 부스트 배수와 곱함)
- coin: 수확할 때 바구니에 담기는 값 (손으로 수확, 자동 수확 모두. 수확할 때 곱해 저장하므로 팔 때의 배율과 상관없음, 바구니 D3)
- gem:  마우스 클릭 1번에 보석을 얻을 확률 (GEM_CHANCE 에 곱함, 1을 넘지 않음)
- gacha_coin: 뽑기에서 코인이 나왔을 때 받는 코인 (지금 1,000타당 수입 x GACHA_COIN_RATIO x 이 배수)
- gacha_cost: 뽑기 1회 가격(보석). 곱한 뒤 반올림하고 1보다 작게 하지 않음 (Game.gacha_cost)
확률 그대로 (배수가 아님):
- gacha_animal: 뽑기에서 동물이 나올 확률 (0.01 ~ 1, 기본은 core/balance/gacha.py 의 ANIMAL_CHANCE).
  나머지는 코인 : 보석 = COIN_GEM_SPLIT(7 : 1)로 나눔 (보석 확률은 따로 정하지 않음, Game.gacha_odds)
총 키 입력 횟수(순위·매크로 기준)는 배율과 상관없습니다. 규칙은 core/game.py 의 Game 이 씁니다."""
import math

from ssalmeok.core.balance.gacha import ANIMAL_CHANCE

MULT_KEYS = ("exp", "grow", "coin", "gem")                  # 예전부터 있던 배수 네 가지
GACHA_KEYS = ("gacha_animal", "gacha_coin", "gacha_cost")   # 뽑기 값 세 가지 (정책 예약 적용부터)
RATE_KEYS = MULT_KEYS + GACHA_KEYS
RATE_MIN = 0.1                  # 배수의 범위 (gacha_animal 은 RATE_RANGES 를 봄)
RATE_MAX = 10.0
RATE_RANGES = {k: (RATE_MIN, RATE_MAX) for k in RATE_KEYS}
RATE_RANGES["gacha_animal"] = (0.01, 1.0)
DEFAULT_RATES = dict.fromkeys(RATE_KEYS, 1.0)
DEFAULT_RATES["gacha_animal"] = float(ANIMAL_CHANCE)


def clean_rate(v, key="exp"):
    """배율 하나: 그 칸의 범위 안의 유한한 숫자면 float, 아니면(글자·참거짓·범위 밖) 그 칸의 기본값"""
    default = DEFAULT_RATES.get(key, 1.0)
    lo, hi = RATE_RANGES.get(key, (RATE_MIN, RATE_MAX))
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return default
    v = float(v)
    if not math.isfinite(v) or v < lo or v > hi:
        return default
    return v


def clean_rates(d):
    """RATE_KEYS 일곱 칸이 다 있는 배율 dict. 없거나 이상한 칸은 기본값 (dict 가 아니면 모두 기본값)"""
    if not isinstance(d, dict):
        return dict(DEFAULT_RATES)
    return {k: clean_rate(d.get(k, DEFAULT_RATES[k]), k) for k in RATE_KEYS}


def is_default(rates):
    """모든 칸이 기본값이면 True"""
    r = clean_rates(rates)
    return all(r[k] == DEFAULT_RATES[k] for k in RATE_KEYS)
