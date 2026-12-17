"""밤의 농장 지키기 - 웨이브마다 나올 적의 차례 (날짜로 정해짐, Qt 없음)"""
from ssalmeok.core.arcade.night_farm.tonight import chance
from ssalmeok.core.balance import night_farm as B


def _pick(kinds, x):
    """몫(w)대로 고름. x 는 0 이상 1 미만"""
    x *= sum(B.ENEMIES[k]["w"] for k in kinds)
    for k in kinds:
        x -= B.ENEMIES[k]["w"]
        if x < 0:
            return k
    return kinds[-1]


def elite_chance(night, n):
    if n < B.ELITE_FROM:
        return 0.0
    base = B.ELITE_WAVE_CHANCE if night.waves[n - 1] == "elite" else B.ELITE_CHANCE
    return min(0.75, base * night.rule.get("elite", 1.0))


def wave_queue(night, n):
    """n 웨이브(1~20)에 나올 적 [(종류, 정예인가)]. 같은 밤이면 늘 같은 차례. 보스 웨이브는 보스가 맨 앞"""
    kind = night.waves[n - 1]
    if kind == "boss":
        return [(night.bosses[n // 5 - 1], False)] + [("hopper", False)] * B.BOSS_HOPPERS
    open_kinds = [k for k, e in B.ENEMIES.items() if e["from"] <= n]
    count = round((B.COUNT_BASE + B.COUNT_STEP * n) * B.WAVES[kind]["mult"])
    elite = elite_chance(night, n)
    out = []
    for i in range(count):
        kinds = open_kinds
        if kind == "swarm" and chance("swarm", night.day, n, i) < 0.8:
            kinds = [k for k in open_kinds if k in B.SWARM_KINDS]
        out.append((_pick(kinds, chance("kind", night.day, n, i)), chance("elite", night.day, n, i) < elite))
    # 이번 웨이브부터 새로 나오는 적은 꼭 하나 보여 줌
    for j, k in enumerate(k for k in open_kinds if B.ENEMIES[k]["from"] == n):
        if all(q[0] != k for q in out):
            out[min(j + 2, len(out) - 1)] = (k, False)
    return out
