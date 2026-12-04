"""쌀먹 - 서버 배율 표시 글자 (Qt 없음). 상단 바의 작은 표시와 말풍선에 씁니다. 배율 규칙은 core/balance/rates.py."""
from ssalmeok.core.balance.rates import RATE_KEYS, clean_rates

RATE_NAMES = {"exp": "경험치", "grow": "작물 자람", "coin": "수확 코인", "gem": "클릭 보석"}


def rate_text(v):
    """배율 숫자를 짧게: 2 -> '2', 1.5 -> '1.5', 0.25 -> '0.25'"""
    return f"{float(v):.2f}".rstrip("0").rstrip(".")


def changed_rates(rates):
    """1이 아닌 배율 [(키, 값)] (RATE_KEYS 순서)"""
    r = clean_rates(rates)
    return [(k, r[k]) for k in RATE_KEYS if r[k] != 1.0]


def rates_badge(rates):
    """상단 바 표시 (글자, 말풍선) 또는 모두 1이면 None.
    하나만 바뀌었으면 '🎉 경험치 ×2', 여럿이면 '🎉 ×2' (값이 모두 같을 때) / '🎉 ×2 외 1' (다를 때, 가장 큰 것).
    1보다 작은 배율이 있으면 🎉 대신 '배율'로 씁니다. 말풍선에는 바뀐 배율을 모두 적습니다."""
    ch = changed_rates(rates)
    if not ch:
        return None
    lead = "🎉 " if all(v > 1 for _, v in ch) else "배율 "
    if len(ch) == 1:
        k, v = ch[0]
        text = f"{lead}{RATE_NAMES[k]} ×{rate_text(v)}"
    elif len({v for _, v in ch}) == 1:
        text = f"{lead}×{rate_text(ch[0][1])}"
    else:
        top = max(v for _, v in ch)
        text = f"{lead}×{rate_text(top)} 외 {len(ch) - 1}"
    tip = "배율 이벤트 중\n" + " · ".join(f"{RATE_NAMES[k]} ×{rate_text(v)}" for k, v in ch)
    return text, tip
