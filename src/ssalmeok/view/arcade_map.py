"""오락실 맵(게임 탭)의 배치·판정·말풍선 위치 규칙 (Qt 없음, 순수 함수). 설계 docs/plans/2026-12-08-오락실-맵.md.
그림은 원본 해상도(배경 240x224, 게임기 72x80 이하)이고 화면에는 SCALE 배로 그립니다. 아래 좌표는 모두 화면 px
(맵 왼쪽 위가 0, 0)이고, SLOTS 와 그림 크기·불투명 픽셀만 원본 좌표입니다.
게임을 더하거나 바꿀 때는 GAMES 항목의 slot 과 resources/arcade/<id>/cabinet.png 만 고칩니다 (빈 칸은 '준비 중' 게임기)."""
from collections import namedtuple

SCALE = 2                               # 원본 그림을 화면에 키우는 배수 (정수, 최근접)
ROOM_W, ROOM_H = 240, 224               # 배경 그림 원본 크기
MAP_W, MAP_H = ROOM_W * SCALE, ROOM_H * SCALE
CAB_MAX = (72, 80)                      # 게임기 그림 원본 크기 상한 (가로, 세로)
# 게임기 자리 (원본 좌표: 가로 중심 x, 바닥 y). 0·1 은 뒷줄, 2·3·4 는 앞줄. GAMES 항목의 slot 이 이 번호
SLOTS = ((80, 150), (160, 150), (40, 204), (120, 204), (200, 204))
SOON = "soon"                           # 게임이 없는 칸의 '준비 중' 게임기 (그림 resources/arcade/soon.png)
SOON_TEXT = "새 게임을 준비하고 있어요"
INPUT_TEXT = {"keyboard": "키보드", "mouse": "마우스", "both": "키보드 + 마우스"}
PLAQUE_GAP = 4                          # 게임기 아래와 이름표 사이
BUBBLE_EDGE = 12                        # 말풍선 꼬리가 상자 모서리에서 떨어지는 최소 거리
LIFT = 2                                # 마우스를 올린 게임기가 떠오르는 높이 (원본 도트)
LIFT_MS = 120                           # 다 떠오르는 (또는 내려앉는) 데 걸리는 시간

Spot = namedtuple("Spot", "slot gid x y w h")     # 게임기 하나의 자리 (화면 px 사각형, gid 는 게임 id 또는 SOON)


def _clamp(v, lo, hi):
    return max(lo, min(v, hi))


def layout(games, sizes):
    """칸 0~4 의 게임기 자리 목록 (그리는 순서: 뒷줄 -> 앞줄, 같은 줄은 slot 순).
    games 는 GAMES 모양 목록(id, slot), sizes 는 {게임 id 또는 SOON: (원본 가로, 원본 세로)}.
    범위 밖이거나 이미 찬 칸을 가리키는 게임은 세우지 않고, 빈 칸은 SOON."""
    by_slot = {}
    for g in games:
        s = g.get("slot")
        if isinstance(s, int) and 0 <= s < len(SLOTS) and s not in by_slot:
            by_slot[s] = g["id"]
    spots = []
    for slot, (cx, floor) in enumerate(SLOTS):
        gid = by_slot.get(slot, SOON)
        w, h = sizes[gid]
        spots.append(Spot(slot, gid, (cx - w // 2) * SCALE, (floor - h) * SCALE, w * SCALE, h * SCALE))
    return sorted(spots, key=lambda s: (SLOTS[s.slot][1], s.slot))


def plaque_rect(spot, text_w, text_h, pad=7):
    """게임기 아래 이름표 사각형 (x, y, w, h): 가로 가운데, 맵 안으로 맞춤"""
    w, h = text_w + 2 * pad, text_h + 6
    x = _clamp(spot.x + spot.w // 2 - w // 2, 0, MAP_W - w)
    return x, spot.y + spot.h + PLAQUE_GAP, w, h


def _inside(rect, px, py):
    x, y, w, h = rect
    return x <= px < x + w and y <= py < y + h


def hit(spots, plaques, opaque, px, py):
    """화면 점 (px, py) 에서 눌린 칸 번호 (없으면 None). 보이는 순서대로 위에 있는 것부터:
    이름표(앞줄 -> 뒷줄) -> 앞줄 게임기 -> 뒷줄 게임기. 게임기는 그림의 불투명 픽셀만 (opaque: {gid: {(원본 x, 원본 y)}}).
    plaques 는 {slot: (x, y, w, h)}"""
    front_first = sorted(spots, key=lambda s: (-SLOTS[s.slot][1], s.slot))
    for s in front_first:
        rect = plaques.get(s.slot)
        if rect is not None and _inside(rect, px, py):
            return s.slot
    for s in front_first:
        if _inside((s.x, s.y, s.w, s.h), px, py) and ((px - s.x) // SCALE, (py - s.y) // SCALE) in opaque.get(s.gid, ()):
            return s.slot
    return None


def bubble_place(spot, bw, bh, tail=8, margin=6, top=None):
    """말풍선 자리 (x, y, 꼬리 x, up). 게임기 위에 다 들어가면 위(up=False, 꼬리 아래로), 아니면 아래(up=True, 꼬리 위로),
    둘 다 안 되면 맵 맨 위(게임기 윗부분을 조금 덮음, 꼬리 아래로). 가로는 맵 안으로 맞추고 꼬리는 게임기 가운데를 가리킴.
    top: 말풍선이 올라갈 수 있는 맨 위 (맵 위에 우편 띠가 있으면 그 아래 끝, 없으면 margin)"""
    top = margin if top is None else top
    cx = spot.x + spot.w // 2
    x = _clamp(cx - bw // 2, margin, MAP_W - margin - bw)
    tail_x = _clamp(cx, x + BUBBLE_EDGE, x + bw - BUBBLE_EDGE)
    above = spot.y - tail - bh
    if above >= top:
        return x, above, tail_x, False
    below = spot.y + spot.h + tail
    if below + bh <= MAP_H - margin:
        return x, below, tail_x, True
    return x, top, tail_x, False


def outline(opaque):
    """그림 실루엣 바로 바깥 한 도트 (원본 좌표 집합): 불투명 픽셀과 상하좌우로 맞닿은 투명 칸. 호버 테두리용"""
    out = set()
    for x, y in opaque:
        for p in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
            if p not in opaque:
                out.add(p)
    return frozenset(out)


def lift_step(cur, target, ms):
    """떠오름 높이(도트, 실수)를 target 쪽으로 ms 만큼 옮긴 값. LIFT_MS 동안 LIFT 만큼 움직이고 넘치지 않음"""
    d = LIFT * ms / LIFT_MS
    return min(cur + d, target) if cur < target else max(cur - d, target)


def step_slot(current, step):
    """←/→ 로 고를 다음 칸: 화면 왼쪽부터의 순서(x 순)로 step(±1)만큼, 끝에서 멈춤. 고른 칸이 없으면 첫 칸 / 끝 칸"""
    order = sorted(range(len(SLOTS)), key=lambda s: (SLOTS[s][0], s))
    if current not in order:
        return order[0] if step > 0 else order[-1]
    return order[_clamp(order.index(current) + step, 0, len(order) - 1)]
