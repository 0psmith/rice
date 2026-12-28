"""쌀먹 - 오락실 '딱 열 상자' (Qt 없음, 이슈 #319, 설계 docs/plans/2026-12-28-오락실-딱-열-상자.md).
날짜로 정하는 오늘의 규칙 today, 한 판 world. 숫자는 balance/crate.py

check 는 서버 private.arcade_check_crate 와 같은 식입니다. 고치면 둘을 같이 고치고 같은 표본(tests/crate_checks.json)으로 확인합니다."""
from ssalmeok.core.balance import crate as B

COUNT_KEYS = ("crates",)        # 서버로 보내는 횟수 칸: 거둔 횟수 (net/arcade.py 의 COUNT_KEYS 와 같음)


def check(score, counts, seconds, cfg):
    """판이 말이 되는지. 문제가 없으면 None, 있으면 까닭 'counts' / 'crates' / 'score'.
    seconds 는 서버가 잰 초(멈춘 시간도 들어감)라, 한 판이 갈 수 있는 가장 긴 시간까지만 침"""
    crates = counts.get("crates") if isinstance(counts, dict) else None
    if isinstance(crates, bool) or not isinstance(crates, int) or crates < 0:
        return "counts"
    if crates > (min(max(seconds, 0), B.MAX_SECONDS) + 10) * cfg.get("max_bps", 2):
        return "crates"
    if score is None or score < 2 * crates or score > (4 * crates + 10 if crates else 0):
        return "score"
    return None
