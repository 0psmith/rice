"""낮의 들판 지키기 - 언제 어떤 적이 얼마나, 어디서 나오는지 (Qt 없음)

양은 30초 칸마다의 표(core/balance/day_field.py 의 SPAWN_RATE·SPAWN_FROM), 5:00 뒤 한계 단계,
오늘의 들판(많이 나오는 적 2종, 규칙)으로 정합니다. 보스가 나오는 때(boss_due)도 여기서 정합니다(서버 점수 확인과 같은 식).
자리는 캐릭터 위치에 따라 달라지므로 판마다의 난수(rng)로 고릅니다."""
from ssalmeok.core.balance import day_field as B


def slot(t):
    """t 초가 표의 몇째 칸인지 (칸 길이 SPAWN_STEP, 표 밖은 끝으로 맞춤)"""
    return min(max(int(t // B.SPAWN_STEP), 0), len(B.SPAWN_RATE) - 1)


def stage(t):
    """한계 단계: LIMIT_FROM 전에는 0, 그 뒤 1분마다 1, 2, 3 …"""
    return 0 if t < B.LIMIT_FROM else int((t - B.LIMIT_FROM) // 60) + 1


def boss_due(n):
    """n번째(0부터) 보스가 나오는 초: 중간 보스, 오늘의 보스, 그 뒤 LIMIT_BOSS_FROM 부터 LIMIT_BOSS_EVERY 마다"""
    if n == 0:
        return B.MID_BOSS_AT
    if n == 1:
        return B.BOSS_AT
    return B.LIMIT_BOSS_FROM + (n - 2) * B.LIMIT_BOSS_EVERY


def boss_count(alive):
    """alive 초까지 나온 보스 수 (서버 private.arcade_check_day_field 와 같은 식)"""
    n = (alive >= B.MID_BOSS_AT) + (alive >= B.BOSS_AT)
    if alive >= B.LIMIT_BOSS_FROM:
        n += 1 + int(alive - B.LIMIT_BOSS_FROM) // B.LIMIT_BOSS_EVERY
    return n


def surge_at(i):
    """i번째(0부터) 해충 떼 자리의 초 (보스 앞뒤라 쉬는 자리도 셈)"""
    return B.SURGE_FROM + i * B.SURGE_EVERY


def surge_on(t):
    """t 초의 떼 자리에 떼가 오는가 (보스가 나오는 때와 SURGE_BOSS_GAP 초 안이면 쉼)"""
    n = 0
    while boss_due(n) < t + B.SURGE_BOSS_GAP:
        if abs(boss_due(n) - t) < B.SURGE_BOSS_GAP:
            return False
        n += 1
    return True


def surge_kind(i):
    """i번째 떼 자리의 종류: 짝수 'ring'(포위), 홀수 'pack'(몰이)"""
    return "ring" if i % 2 == 0 else "pack"


def surge_times(until):
    """until 초까지 떼가 오는 초들"""
    i = 0
    while surge_at(i) <= until:
        if surge_on(surge_at(i)):
            yield surge_at(i)
        i += 1


def rate(t, field):
    """그 시각에 나올 일반 적 [(종류, 초당 수)]. 처음 나오는 칸이 지난 적만, 비중은 weight (오늘 많이 나오는 적은 HOT_WEIGHT 배).
    한계 단계마다 양이 LIMIT_SPAWN 배"""
    m = slot(t)
    weight = {k: e["weight"] * (B.HOT_WEIGHT if k in field.hot else 1)
              for k, e in B.ENEMIES.items() if B.SPAWN_FROM[k] <= m}
    total = B.SPAWN_RATE[m] * field.rule.get("spawn", 1.0) * B.LIMIT_SPAWN ** stage(t)
    whole = sum(weight.values())
    return [(k, total * w / whole) for k, w in weight.items()]


def elite_rate(t, field):
    """그 시각의 정예 초당 수 (ELITE_FROM 전에는 0, 한계 구간은 더 자주, 장날은 두 배)"""
    if t < B.ELITE_FROM:
        return 0.0
    return field.rule.get("elite", 1.0) / (B.LIMIT_ELITE_EVERY if t >= B.LIMIT_FROM else B.ELITE_EVERY)


def camera(x, y, size):
    """캐릭터 (x, y) 를 가운데 둔 카메라의 왼쪽 위. 맵 끝에서는 맵 밖이 보이지 않게 멈춤"""
    return (min(max(x - B.VIEW_W / 2, 0), size - B.VIEW_W),
            min(max(y - B.VIEW_H / 2, 0), size - B.VIEW_H))


def ring_spot(fmap, x, y, r, rng, tries=12):
    """카메라 바깥 SPAWN_RING 고리에서 반지름 r 이 장애물에 걸리지 않는 자리 (x, y). 맵 끝이라 못 찾으면 None"""
    size = fmap.size * 32
    left, top = camera(x, y, size)
    w, h = B.VIEW_W, B.VIEW_H
    near, far = B.SPAWN_RING
    for _ in range(tries):
        out = rng.uniform(near, far)
        side = rng.random() * 2 * (w + h)
        if side < w:                                    # 위
            px, py = left + side, top - out
        elif side < 2 * w:                              # 아래
            px, py = left + side - w, top + h + out
        elif side < 2 * w + h:                          # 왼쪽
            px, py = left - out, top + side - 2 * w
        else:                                           # 오른쪽
            px, py = left + w + out, top + side - 2 * w - h
        if r < px < size - r and r < py < size - r and not fmap.solid(px, py, r):
            return px, py
    return None
