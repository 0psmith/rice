"""낮의 들판 지키기 - 언제 어떤 적이 얼마나, 어디서 나오는지 (Qt 없음)

양은 분마다의 표(core/balance/day_field.py 의 SPAWN_RATE·SPAWN_FROM)와 오늘의 들판(많이 나오는 적 2종, 규칙)으로 정합니다.
자리는 캐릭터 위치에 따라 달라지므로 판마다의 난수(rng)로 고릅니다."""
from ssalmeok.core.balance import day_field as B


def minute(t):
    """t 초가 몇 분째인지 (0~9, 표 밖은 끝으로 맞춤)"""
    return min(max(int(t // 60), 0), len(B.SPAWN_RATE) - 1)


def rate(t, field):
    """그 시각에 나올 일반 적 [(종류, 초당 수)]. 처음 나오는 분이 지난 적만, 비중은 weight (오늘 많이 나오는 적은 HOT_WEIGHT 배)"""
    m = minute(t)
    weight = {k: e["weight"] * (B.HOT_WEIGHT if k in field.hot else 1)
              for k, e in B.ENEMIES.items() if B.SPAWN_FROM[k] <= m}
    total = B.SPAWN_RATE[m] * field.rule.get("spawn", 1.0)
    whole = sum(weight.values())
    return [(k, total * w / whole) for k, w in weight.items()]


def elite_rate(t, field):
    """그 시각의 정예 초당 수 (ELITE_FROM 전에는 0, 장날은 두 배)"""
    if t < B.ELITE_FROM:
        return 0.0
    return field.rule.get("elite", 1.0) / B.ELITE_EVERY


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
