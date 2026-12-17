"""쌀먹 - 오락실 세 번째 게임 '밤의 농장 지키기' 규칙 (Qt 없음). 설계 docs/plans/2026-12-17-밤의-농장-지키기.md

한국 날짜로 그날의 밤(맵·규칙·보스·웨이브)이 정해지고, 1인칭으로 20웨이브를 버팁니다. 웨이브가 끝날 때마다 강화 하나를 고릅니다.
- tonight.py: 날짜 -> 오늘의 밤      - maps.py: 맵 5개
- waves.py: 웨이브에 나올 적         - upgrades.py: 강화 후보
- world.py: 한 판 (World.step)       - enemies.py: 적과 보스의 행동
숫자는 core/balance/night_farm.py 에 있습니다. 화면은 ui/windows/arcade/night_farm/ 입니다."""
from ssalmeok.core.balance import night_farm as B

COUNT_KEYS = ("wave", "kills", "elites", "bosses")


def check(score, counts, seconds, cfg):
    """서버 `private.arcade_check_night_farm`과 같은 식. 문제가 없으면 None, 있으면 까닭("counts"/"wave"/"kills"/"score").
    seconds 는 서버가 잰 흐른 초이고, 앱은 서버 답을 기다리지 않고 시작하므로 10초 여유를 줍니다."""
    if not isinstance(counts, dict) or any(
            not isinstance(counts.get(k), int) or isinstance(counts.get(k), bool) or counts[k] < 0 for k in COUNT_KEYS):
        return "counts"
    wave, kills, elites, bosses = (counts[k] for k in COUNT_KEYS)
    secs = max(seconds, 0) + 10
    if not 1 <= wave <= B.LAST_WAVE or wave > 1 + secs / B.CHECK_WAVE_SECONDS:
        return "wave"
    if (kills > secs * cfg["max_kps"] or kills > B.CHECK_KILLS_PER_WAVE * wave or elites + bosses > kills
            or bosses > wave // 5):
        return "kills"
    best = (B.COMBO_MAX * (B.CHECK_KILL_POINTS * kills + B.CHECK_ELITE_POINTS * elites + B.CHECK_BOSS_POINTS * bosses)
            + B.WAVE_BONUS * wave * (wave + 1) // 2 + (B.DAWN_BONUS if wave == B.LAST_WAVE else 0))
    if score < 0 or score > B.CHECK_RULE_MULT * best:
        return "score"
    return None
