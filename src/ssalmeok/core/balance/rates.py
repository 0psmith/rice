"""쌀먹 - 서버에서 정하는 배율 (관리자가 바꿈, docs/plans/2026-12-04-관리자-기능.md).
배율 4가지는 모두 1이 기본이고 0.1 ~ 10 입니다 (서버 game_rates() 와 같은 규칙: 이상한 값은 1).
- exp:  키 입력 1번에 오르는 레벨 경험치 (레벨 부스터 배수와 곱함)
- grow: 키 입력 1번에 자라는 작물 진행 (작물 부스트 배수와 곱함)
- coin: 수확할 때 받는 코인 (손으로 수확, 자동 수확 모두)
- gem:  마우스 클릭 1번에 보석을 얻을 확률 (GEM_CHANCE 에 곱함, 1을 넘지 않음)
총 키 입력 횟수(순위·매크로 기준)는 배율과 상관없습니다. 규칙은 core/game.py 의 Game 이 씁니다."""
import math

RATE_KEYS = ("exp", "grow", "coin", "gem")
RATE_MIN = 0.1
RATE_MAX = 10.0
DEFAULT_RATES = dict.fromkeys(RATE_KEYS, 1.0)


def clean_rate(v):
    """배율 하나: 0.1 ~ 10 사이의 유한한 숫자면 float, 아니면(글자·참거짓·범위 밖) 1.0"""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return 1.0
    v = float(v)
    if not math.isfinite(v) or v < RATE_MIN or v > RATE_MAX:
        return 1.0
    return v


def clean_rates(d):
    """{exp, grow, coin, gem} 네 칸이 다 있는 배율 dict. 없거나 이상한 칸은 1.0 (dict 가 아니면 모두 1.0)"""
    if not isinstance(d, dict):
        return dict(DEFAULT_RATES)
    return {k: clean_rate(d.get(k, 1.0)) for k in RATE_KEYS}


def is_default(rates):
    """모든 배율이 1이면 True"""
    return all(clean_rates(rates)[k] == 1.0 for k in RATE_KEYS)
