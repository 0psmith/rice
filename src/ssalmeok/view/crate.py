"""오락실 '딱 열 상자' 화면의 글자와 움직임 계산 (Qt 없음, 순수 함수). 규칙은 core/arcade/crate/, 그리기는 ui/windows/arcade/crate.py

움직임 함수는 지난 초를 받아 (dx, dy, 가로 배율, 세로 배율, 각도(라디안)) 같은 값을 돌려줍니다. 칸의 제자리가 (0, 0) 입니다.
원칙: 찾는 동안은 조용하게, 거둘 때는 화려하게. 규칙이 먼저 바뀌고 그림은 뒤따라가므로 연출을 기다리는 일이 없습니다."""
import math

OVER_TITLE = "개 거뒀어요"
NEW_BEST = "최고 기록!"
NEW_BEST_RIBBON = "새 최고 기록!"
BIG_TEXT = "한가득!"
MIX_TEXT = "섞어요!"

DROP = 0.5                  # 판을 깔 때 작물 하나가 떨어지는 시간
FALL_WAIT = 0.16            # 거둔 뒤 위 작물이 떨어지기까지 (상자가 먼저 튀어나옴)
SPROUT_POP = 0.3            # 새싹이 돋는 시간
RIPE_POP = 0.35             # 새싹이 작물로 바뀌는 시간
JUMP, JUMP_GAP = 0.38, 0.03         # 거둘 때 작물이 상자로 뛰는 시간, 하나씩 늦어지는 시간
LID = 0.36                  # 뚜껑이 닫히기 시작하는 때 (0.1초 동안)
SHUT = 0.44                 # 닫히며 별과 잎이 튀는 때
FLY = 0.6                   # 점수판으로 날기 시작하는 때
CRATE = 1.0                 # 상자가 점수판에 닿는 때 = 거두기 한 번의 길이
MARK_OK, MARK_NO = 0.25, 0.32       # 네모가 사라지는 시간 (거둠 / 틀림)
MIX_WAIT, MIX_FLY = 0.22, 0.6       # 섞기: 떨며 기다림, 새 자리로 나는 시간
PILE_MAX = 28               # 끝에 쌓는 상자 수의 상한
PILE_WAIT, PILE_GAP, PILE_FALL = 0.55, 0.045, 0.3
END_HOLD = 1.6              # 다 쌓은 뒤 결과로 넘어갈 때까지
MISSED_TEXT = "아! 여기도 10이었네"
MISSED_MAX = 5              # 끝나고 보여 줄, 10을 만들 수 있었던 곳의 수
MISSED_WAIT, MISSED_GAP, MISSED_HOLD = 0.45, 0.24, 1.7      # 첫 곳이 보일 때까지, 한 곳씩 늦어지는 시간, 다 보인 뒤 머무는 시간
MISSED_SKIP = 0.5           # 다 보인 뒤 이만큼 지나면 눌러서 넘길 수 있음 (끝나는 순간의 드래그로 넘어가지 않게)


def rule_line(rule):
    """오늘의 규칙 ('오늘: 시계 밭')"""
    return f"오늘: {rule.values['name']}"


def best_line(score, best):
    """이번 주 내 최고 줄. 넘으면 '최고 기록!', 아직 기록이 없거나 모르면(로그인 전) 빈 글"""
    if not best:
        return ""
    return NEW_BEST if score > best else f"최고 {best:,}"


def clamp(v, lo=0.0, hi=1.0):
    return max(lo, min(hi, v))


def back(t):
    """0 -> 1, 살짝 넘었다 돌아옴"""
    t = clamp(t) - 1
    return 1 + 2.4 * t ** 3 + 1.4 * t ** 2


def ease_out(t):
    return 1 - (1 - clamp(t)) ** 3


def ease(t):
    t = clamp(t)
    return t * t * (3 - 2 * t)


def bounce(t):
    """0 -> 1, 바닥에 닿은 뒤 두 번 작게 튐"""
    t = clamp(t)
    if t < 0.62:
        return (t / 0.62) ** 2
    if t < 0.84:
        return 1 - 0.10 * (1 - ((t - 0.73) / 0.11) ** 2)
    return 1 - 0.03 * (1 - ((t - 0.92) / 0.08) ** 2)


def hump(t):
    """0 -> 1 -> 0 (밖에서는 0)"""
    return math.sin(t * math.pi) if 0 < t < 1 else 0.0


def _land(t, start, seconds, amount):
    """바닥에 닿아 납작해졌다 돌아옴: (내려앉는 px, 가로 배율, 세로 배율)"""
    s = hump((t - start) / seconds) * amount
    return s * 16, 1 + s, 1 - s


def deal_delay(x, y, rows):
    """판을 깔 때 칸 (x, y)의 작물이 떨어지기 시작하는 때: 왼쪽 아래부터 차례로"""
    return 0.1 + x * 0.014 + (rows - 1 - y) * 0.024


def drop(t, height):
    """판을 깔 때 height 만큼 위에서 떨어짐. 아직 차례가 아니면 None"""
    if t < 0:
        return None
    down, sx, sy = _land(t, 0.31, 0.16, 0.16)
    return 0.0, down - (1 - bounce(t / DROP)) * height, sx, sy, 0.0


def fall_seconds(rows):
    return 0.24 + 0.05 * rows


def fall(t, rows, cell):
    """내리막 밭: rows 칸 위에서 떨어짐"""
    d = fall_seconds(rows)
    t -= FALL_WAIT
    down, sx, sy = _land(t, d * 0.62, 0.14, 0.18)
    return 0.0, down - (1 - bounce(t / d)) * rows * cell, sx, sy, 0.0


def mix(t, dx, dy, spin):
    """섞기: 있던 자리(제자리에서 dx, dy 떨어진 곳)에서 떨다가 떠올라 돌며 제자리로"""
    if t < 0:
        return dx + math.sin(t * 60), dy, 1.0, 1.0, 0.0
    p = ease(t / MIX_FLY)
    up = math.sin(p * math.pi)
    return dx * (1 - p), dy * (1 - p) - up * 26, 1.0, 1.0, up * spin


def ripen(t):
    """새싹이 작물로 바뀜"""
    s = back(t / RIPE_POP)
    return 0.0, 0.0, s, s, 0.0


def wiggle(t, n):
    """합이 10이 된 네모 안의 작물이 통통거림 (n: 칸마다 엇갈리게)"""
    b = math.sin(t * 16 + n)
    return max(0.0, b) * 3, b * 0.06


def twinkle(t, n):
    """황금 사과의 반짝임 크기 0~1. 2초쯤에 한 번, 사과마다 때가 다름"""
    return hump((t * 0.45 + n * 0.37) % 1 / 0.16)


def crate_box(t, x, y, to, big):
    """거둔 상자: (x, y, 배율, 납작함, 뚜껑 0~1). (x, y)에서 튀어나와 닫힌 뒤 곡선으로 to 까지"""
    s = (1.25 if big else 1.0) * back((t - 0.02) / 0.2)
    squash = hump((t - 0.4) / 0.16) * 0.16
    lid = clamp((t - LID) / 0.1)
    if t > FLY:
        p = ease((t - FLY) / (CRATE - FLY))
        mx, my = (x + to[0]) / 2 + (-30 if x < to[0] - 184 else 30), min(y, 120) - 70
        x, y = ((1 - p) ** 2 * a + 2 * (1 - p) * p * m + p * p * b for a, m, b in ((x, mx, to[0]), (y, my, to[1])))
        s *= 1 - 0.5 * p
    return x, y, s, squash, lid


def jump(t, i, x, y, bx, by):
    """거둔 작물이 상자로 뛰어듦: (x, y, 배율, 각도). 이미 들어갔으면 None. i: 상자에 가까운 차례"""
    p = (t - JUMP_GAP * min(i, 5)) / JUMP
    if p >= 1:
        return None
    p = clamp(p)
    q = ease(p)
    return (x + (bx - x) * q, y + (by - 4 - y) * q - math.sin(p * math.pi) * (26 + 3 * i),
            1 - 0.45 * p * p, (1 if x < bx else -1) * p * 0.6)


def pile(crates):
    """끝에 쌓는 상자 자리 [(가운데에서 떨어진 칸, 아래에서 몇 번째 줄)]. 아래 줄부터 7, 6, 5 …개"""
    left, row, out = min(crates, PILE_MAX), 0, []
    while left > 0:
        n = min(7 - row, left)
        out += [(j - (n - 1) / 2, row) for j in range(n)]
        left -= n
        row += 1
    return out


def missed_at(i):
    """놓친 곳 i 번째가 나타나는 때 (시간이 끝난 뒤)"""
    return MISSED_WAIT + i * MISSED_GAP


def missed_seconds(n):
    """놓친 곳 n 군데를 보여 주는 시간. 없으면 0"""
    return missed_at(n - 1) + MISSED_HOLD if n else 0.0


def end_seconds(crates):
    """끝 연출에서 상자를 다 쌓는 때"""
    return PILE_WAIT + min(crates, PILE_MAX) * PILE_GAP + PILE_FALL
