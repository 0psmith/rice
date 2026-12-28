"""오락실 '딱 열 상자'를 저절로 하는 봇 (시험·scripts/crate_balance.py 전용, exe 에는 없음).

사람을 흉내 냅니다: 묶을 곳이 많을수록 빨리 찾고, 적은 수로 된 네모를 먼저 봅니다. 찾는 데 걸리는 시간은 가정이므로
점수 자체가 아니라 규칙끼리의 차이만 봅니다. slow 가 클수록 느림 (SPEEDS: 느림·보통·빠름·아주 빠름)"""
from ssalmeok.core.arcade.crate.world import World, moves

SPEEDS = (26, 14, 6, 2)
DRAG = 0.55                                         # 드래그 한 번에 드는 초
SEE = {2: 1.0, 3: 0.45, 4: 0.2}                     # 묶음의 개수 -> 눈에 띄는 정도
SEE_BIG = 0.08


def weight(n, rect):
    x0, y0, x1, y1 = rect
    return SEE.get(n, SEE_BIG) / (1 + 0.15 * ((x1 - x0 + 1) * (y1 - y0 + 1) - n))      # 빈칸이 많이 끼면 덜 보임


def play(rule, rng, slow):
    """한 판을 끝까지. 끝난 World 와 [섞은 횟수, 새 판을 깐 횟수]"""
    w, seen = World(rule, rng), [0, -1]
    while w.state != "over":
        dt = 0.05
        if w.state == "play":
            found = list(moves(w.cells))
            see = [weight(*m) for m in found]
            dt = DRAG + rng.expovariate(1) * slow / sum(see) ** 0.7
        for ev in w.step(dt):
            seen[0] += ev[0] == "mix"
            seen[1] += ev[0] == "deal"
        if w.state == "play" and dt > 0.05:
            w.take(rng.choices(found, see)[0][1])
    return w, seen
