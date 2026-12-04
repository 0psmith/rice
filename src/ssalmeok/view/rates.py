"""쌀먹 - 서버 배율 표시 글자 (Qt 없음). 상단 바의 작은 표시와 말풍선에 씁니다. 배율 규칙은 core/balance/rates.py."""
from ssalmeok.core.balance.rates import DEFAULT_RATES, RATE_KEYS, clean_rates

RATE_NAMES = {"exp": "경험치", "grow": "작물 자람", "coin": "수확 코인", "gem": "클릭 보석",
              "gacha_animal": "뽑기 동물", "gacha_coin": "뽑기 코인", "gacha_cost": "뽑기 가격"}
PERCENT_KEYS = ("gacha_animal",)        # 배수가 아니라 확률 그대로인 칸 (글자는 '40%')
CHEAPER_KEYS = ("gacha_cost",)          # 작을수록 좋은 칸 (가격)


def rate_text(v):
    """배율 숫자를 짧게: 2 -> '2', 1.5 -> '1.5', 0.25 -> '0.25'"""
    return f"{float(v):.2f}".rstrip("0").rstrip(".")


def value_text(key, v):
    """칸 하나의 값 글자: 배수는 '×2', 확률은 '40%'"""
    if key in PERCENT_KEYS:
        return f"{rate_text(round(float(v) * 100, 2))}%"
    return f"×{rate_text(v)}"


def changed_rates(rates):
    """기본값이 아닌 칸 [(키, 값)] (RATE_KEYS 순서)"""
    r = clean_rates(rates)
    return [(k, r[k]) for k in RATE_KEYS if r[k] != DEFAULT_RATES[k]]


def good_for_player(key, v):
    """이 값이 기본보다 사람에게 좋은지 (가격은 낮을수록 좋음)"""
    if key in CHEAPER_KEYS:
        return v < DEFAULT_RATES[key]
    return v > DEFAULT_RATES[key]


def rates_badge(rates):
    """상단 바 표시 (글자, 말풍선) 또는 모두 기본값이면 None.
    하나만 바뀌었으면 '🎉 경험치 ×2' / '🎉 뽑기 동물 40%', 배수 칸 여럿이면 '🎉 ×2' (값이 모두 같을 때) /
    '🎉 ×2 외 1' (다를 때, 가장 큰 것). 뽑기 확률·가격이 섞이면 첫 칸 + '외 N'.
    사람에게 불리한 값(1보다 작은 배수, 비싼 뽑기)이 있으면 🎉 대신 '배율'로 씁니다. 말풍선에는 바뀐 칸을 모두 적습니다."""
    ch = changed_rates(rates)
    if not ch:
        return None
    lead = "🎉 " if all(good_for_player(k, v) for k, v in ch) else "배율 "
    plain = all(k not in PERCENT_KEYS + CHEAPER_KEYS for k, _ in ch)
    if len(ch) == 1:
        k, v = ch[0]
        text = f"{lead}{RATE_NAMES[k]} {value_text(k, v)}"
    elif plain and len({v for _, v in ch}) == 1:
        text = f"{lead}×{rate_text(ch[0][1])}"
    elif plain:
        top = max(v for _, v in ch)
        text = f"{lead}×{rate_text(top)} 외 {len(ch) - 1}"
    else:
        k, v = ch[0]
        text = f"{lead}{RATE_NAMES[k]} {value_text(k, v)} 외 {len(ch) - 1}"
    tip = "배율 이벤트 중\n" + " · ".join(f"{RATE_NAMES[k]} {value_text(k, v)}" for k, v in ch)
    return text, tip
