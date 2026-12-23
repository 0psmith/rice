"""쌀먹 - 오락실 네 번째 게임 '낮의 들판 지키기' 규칙 (Qt 없음). 설계 docs/plans/2026-12-20-낮의-들판-지키기.md,
끝없는 판 docs/plans/2026-12-20-낮의-들판-끝없는-판.md

한국 날짜로 그날의 들판(맵·규칙·보스)이 정해지고, 위에서 내려다보며 버팁니다. 5:00 뒤로는 끝없이 세져서 결국 쓰러지고(30분 상한),
레벨이 오를 때마다 카드 하나를 고릅니다.
- today.py: 날짜 -> 오늘의 들판
- maps.py: 맵 다섯, 장애물 판정, 적이 따라갈 흐름 표
- cards.py: 레벨업 카드, 보물상자
- world.py: 한 판 (World.step -> 일어난 일 목록), enemies.py: 적·보스 행동, weapons.py: 무기 10종,
  spawn.py: 적이 나오는 양과 자리, 한계 단계, 보스 시간표
숫자는 core/balance/day_field.py 에 있습니다. 화면은 ui/windows/arcade/day_field/ 입니다."""
from ssalmeok.core.arcade.day_field import spawn
from ssalmeok.core.balance import day_field as B

COUNT_KEYS = ("alive", "kills", "elites", "bosses")
V1_COUNT_KEYS = ("alive", "kills", "elites", "bosses", "clear", "hp")       # 2.16 (10분 클리어) 앱이 보내는 칸


def _counts(counts, keys):
    """칸이 모두 0 이상 정수(참거짓 아님)면 그 값들, 아니면 None"""
    if not isinstance(counts, dict) or any(
            not isinstance(counts.get(k), int) or isinstance(counts.get(k), bool) or counts[k] < 0 for k in keys):
        return None
    return [counts[k] for k in keys]


def check(score, counts, seconds, cfg):
    """서버 `private.arcade_check_day_field`와 같은 식. 문제가 없으면 None, 있으면 까닭("counts"/"alive"/"kills"/"score").
    seconds 는 서버가 잰 흐른 초이고, 앱은 서버 답을 기다리지 않고 시작하므로 10초 여유를 줍니다.
    cfg 는 서버 설정의 이 게임 칸 {"swarm_kps": 초당 최대 처치}.
    counts 에 clear 칸이 있으면 예전 앱(10분 클리어)의 판이라 예전 식(check_v1)으로 봅니다. 서버는 min_app_version 이
    app_config 의 day_field_endless_from 이상이 되면 이런 판을 'counts' 로 거절합니다(앱은 이 모양을 보내지 않음)."""
    if isinstance(counts, dict) and "clear" in counts:
        return check_v1(score, counts, seconds, cfg)
    got = _counts(counts, COUNT_KEYS)
    if got is None:
        return "counts"
    alive, kills, elites, bosses = got
    secs = max(seconds, 0) + 10
    if alive > B.LIMIT_SECONDS or alive > secs:
        return "alive"
    if kills > secs * cfg["swarm_kps"] or elites + bosses > kills or bosses > spawn.boss_count(alive):
        return "kills"
    heat = 1 + B.HEAT_PER_MIN * (alive // 60)
    best = (B.ALIVE_POINTS * alive + heat * (B.CHECK_KILL_POINTS * kills + B.CHECK_ELITE_EXTRA * elites)
            + B.BOSS_SCORE // 2 * bosses * (bosses + 1))
    if score < 0 or score > B.CHECK_RULE_MULT * best:
        return "score"
    return None


def check_v1(score, counts, seconds, cfg):
    """예전 앱(2.16, 10분을 버티면 클리어)의 판 확인. 서버 `private.arcade_check_day_field_v1`과 같은 식.
    그때의 숫자(10분, 5:00·9:00 보스, 클리어 5000 + 체력 1%당 30)를 그대로 박아 둡니다(숫자표가 바뀌어도 그대로)."""
    got = _counts(counts, V1_COUNT_KEYS)
    if got is None:
        return "counts"
    alive, kills, elites, bosses, clear, hp = got
    secs = max(seconds, 0) + 10
    if (alive > 600 or alive > secs or clear > 1 or hp > 100
            or (clear == 1 and alive != 600) or (clear == 0 and hp != 0)):
        return "alive"
    if kills > secs * cfg["swarm_kps"] or elites + bosses > kills or bosses > (alive >= 300) + (alive >= 540):
        return "kills"
    best = 10 * alive + 5 * kills + 20 * elites + 1000 * bosses + clear * (5000 + 30 * hp)
    if score < 0 or score > 1.2 * best:
        return "score"
    return None
