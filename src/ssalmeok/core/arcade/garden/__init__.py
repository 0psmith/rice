"""오락실 '또르르 텃밭' 규칙 (Qt 없음). 같은 작물끼리 닿으면 한 단계 큰 작물로 합쳐지고, 넘치면 끝납니다.
설계 docs/plans/2026-12-23-또르르-텃밭.md (이슈 #309).

- today.py: 날짜 -> 오늘의 텃밭 규칙
- physics.py: 2D 물리. pymunk 는 이 파일에서만 import 함
숫자는 core/balance/garden.py, 화면은 ui/windows/arcade/garden.py 입니다."""
from ssalmeok.core.balance import garden as B

COUNT_KEYS = ("drops",) + tuple(f"m{k}" for k in range(1, len(B.CROPS) + 1))     # 놓은 수, k단계 작물 둘을 합친 횟수


def check(score, counts, seconds, cfg):
    """서버 `private.arcade_check_garden`과 같은 식. 문제가 없으면 None, 있으면 까닭("counts"/"drops"/"merges"/"score").
    seconds 는 서버가 잰 흐른 초이고, 앱은 서버 답을 기다리지 않고 시작하므로 10초 여유를 줍니다.
    cfg 는 서버 설정의 이 게임 칸 {"max_dps": 초당 최대 놓기}.

    k단계 작물은 (떨어뜨린 수 + 앞 단계를 합친 횟수)만큼 생기고 합칠 때마다 둘씩 씁니다. 6단계부터는 떨어지지 않으므로
    앞 단계를 합친 횟수로만 채워야 하고, 1~5단계에서 모자란 만큼은 떨어뜨린 것이어야 합니다."""
    if not isinstance(counts, dict) or any(
            not isinstance(counts.get(k), int) or isinstance(counts.get(k), bool) or counts[k] < 0 for k in COUNT_KEYS):
        return "counts"
    drops, *merges = (counts[k] for k in COUNT_KEYS)
    if drops > (max(seconds, 0) + 10) * cfg["max_dps"]:
        return "drops"
    short = [max(0, 2 * m - before) for before, m in zip([0] + merges, merges)]
    if any(short[B.DROP_KINDS:]) or sum(short[:B.DROP_KINDS]) > drops:
        return "merges"
    if score != sum(m * p for m, p in zip(merges, B.POINTS)):
        return "score"
    return None
