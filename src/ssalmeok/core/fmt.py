"""쌀먹 - 숫자 표시(fmt)와 읽기 쉬운 가격으로 반올림(round_price)."""


def round_price(x):
    """읽기 쉬운 값으로: 위 두 자리만 남기고 반올림 (최소 10)"""
    if x < 10:
        return 10
    digits = len(str(int(x)))
    step = 10 ** (digits - 2) if digits > 2 else 1
    return max(10, int(round(x / step)) * step)


UNITS = ["K", "M", "B", "T"]
UNIT_FROM = 10_000          # 이 숫자부터 단위를 붙임 (그 아래는 전체 숫자)


def fmt(n):
    """큰 숫자를 K, M, B, T로 줄입니다 (소수점은 최대 두 자리, 끝의 0은 뗌). 예: 12345 -> 12.35K"""
    n = int(n)
    if n < UNIT_FROM:
        return f"{n:,}"
    k = 1
    while k < len(UNITS) and n >= 1000 ** (k + 1):
        k += 1
    div = 1000 ** k
    hundredths = (n * 100 + div // 2) // div          # 소수 둘째 자리까지 반올림
    if hundredths >= 100_000 and k < len(UNITS):      # 999,999 -> 1000K 가 아니라 1M
        k += 1
        div = 1000 ** k
        hundredths = (n * 100 + div // 2) // div
    whole, frac = divmod(hundredths, 100)
    text = f"{whole:,}" + (("." + f"{frac:02d}".rstrip("0")) if frac else "")
    return text + UNITS[k - 1]
