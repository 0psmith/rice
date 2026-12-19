"""쌀먹 - 오락실 네 번째 게임 '낮의 들판 지키기' 규칙 (Qt 없음). 설계 docs/plans/2026-12-20-낮의-들판-지키기.md

한국 날짜로 그날의 들판(맵·규칙·보스)이 정해지고, 위에서 내려다보며 10분을 버팁니다. 레벨이 오를 때마다 카드 하나를 고릅니다.
- today.py: 날짜 -> 오늘의 들판
- maps.py: 맵 다섯, 장애물 판정, 적이 따라갈 흐름 표
- cards.py: 레벨업 카드, 보물상자
- world.py: 한 판 (World.step -> 일어난 일 목록), enemies.py: 적·보스 행동, weapons.py: 무기 6종, spawn.py: 적이 나오는 양과 자리
숫자는 core/balance/day_field.py 에 있습니다. 화면은 ui/windows/arcade/day_field/ 입니다."""
from ssalmeok.core.balance import day_field as B

COUNT_KEYS = ("alive", "kills", "elites", "bosses", "clear", "hp")


def check(score, counts, seconds, cfg):
    """서버 `private.arcade_check_day_field`와 같은 식. 문제가 없으면 None, 있으면 까닭("counts"/"alive"/"kills"/"score").
    seconds 는 서버가 잰 흐른 초이고, 앱은 서버 답을 기다리지 않고 시작하므로 10초 여유를 줍니다.
    cfg 는 서버 설정의 이 게임 칸 {"swarm_kps": 초당 최대 처치}."""
    if not isinstance(counts, dict) or any(
            not isinstance(counts.get(k), int) or isinstance(counts.get(k), bool) or counts[k] < 0 for k in COUNT_KEYS):
        return "counts"
    alive, kills, elites, bosses, clear, hp = (counts[k] for k in COUNT_KEYS)
    secs = max(seconds, 0) + 10
    if (alive > B.FIELD_SECONDS or alive > secs or clear > 1 or hp > 100
            or (clear == 1 and alive != B.FIELD_SECONDS) or (clear == 0 and hp != 0)):
        return "alive"
    if (kills > secs * cfg["swarm_kps"] or elites + bosses > kills
            or bosses > (alive >= B.MID_BOSS_AT) + (alive >= B.BOSS_AT)):
        return "kills"
    best = (B.ALIVE_POINTS * alive + B.CHECK_KILL_POINTS * kills + B.CHECK_ELITE_EXTRA * elites + B.BOSS_SCORE * bosses
            + clear * (B.CLEAR_BONUS + B.HP_POINTS * hp))
    if score < 0 or score > B.CHECK_RULE_MULT * best:
        return "score"
    return None
