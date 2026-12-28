"""또르르 텃밭을 자동으로 하는 봇 (테스트·scripts/garden_balance.py 용, 배포 앱에는 없음).

- random: 아무 데나 놓음. 처음 하는 사람보다 못함
- greedy: 자리 21곳을 재어 같은 작물 위를 가장 좋게, 다음으로 낮고 비슷한 크기 위를 고름. 몇 수 앞은 보지 않음"""
import math
import random

from ssalmeok.core.arcade.garden.world import World
from ssalmeok.core.balance import garden as B

SPOTS = 21              # greedy 가 재는 자리 수
PACE = 0.1              # 놓을 수 있게 된 뒤 더 기다리는 시간(초). 굴러가던 것이 조금 멎게


class Strain:
    """Bot.play 의 on_step 으로 넘겨 0.5초마다 물리가 무리하는지 잼: 멎은 작물끼리 가장 깊은 겹침(px), 벽 밖에 두 번 이어서 있던 횟수
    (떨어진 작물이 닿는 순간 한 스텝만 깊이 들어갔다 나오는 것은 뚫은 것이 아님), 가장 많은 작물 수"""

    def __init__(self):
        self.deep, self.out, self.most = 0.0, 0, 0
        self._n, self._last, self._gone = 0, {}, set()

    def __call__(self, w):
        self._n += 1
        if self._n % 60:
            return
        balls = w.balls()
        self.most = max(self.most, len(balls))
        still = [b for b in balls if b[0] in self._last and math.dist(b[1:3], self._last[b[0]]) < 0.5]
        for i, a in enumerate(still):
            for b in still[i + 1:]:
                self.deep = max(self.deep, a[4] + b[4] - math.dist(a[1:3], b[1:3]))
        gone = {b[0] for b in balls
                if not (b[4] - 5 <= b[1] <= w.width - b[4] + 5 and b[2] <= w.space.floor(b[1], b[4]) + 5)}
        self.out += len(gone & self._gone)
        self._gone = gone
        self._last = {b[0]: b[1:3] for b in balls}


class Bot:
    def __init__(self, seed, skill="greedy"):
        self.seed, self.skill = seed, skill

    def play(self, rule, max_drops=1000, on_step=None):
        """한 판을 끝까지(또는 max_drops 개를 놓을 때까지) 하고 World 를 돌려줌. on_step(world) 은 스텝마다 부름"""
        w, rng = World(rule, random.Random(self.seed)), random.Random(self.seed + 7919)
        wait = 0.0
        while w.state == "play" and w.drops < max_drops:
            wait = wait + B.STEP if w.ready else 0.0
            if wait > PACE:
                w.drop(rng.uniform(0, w.width) if self.skill == "random" else self.pick(w))
                if w.drops >= max_drops:
                    break
            w.step()
            if on_step is not None:
                on_step(w)
        return w

    @staticmethod
    def pick(w):
        """greedy 가 고른 x"""
        kind, r = w.now, B.RADII[w.now]
        balls, best = w.balls(), None
        for i in range(SPOTS):
            x = r + (w.width - 2 * r) * i / (SPOTS - 1)
            y, on = w.space.floor(x, r), None           # 곧장 떨어졌을 때 멎는 높이와 그때 닿는 작물
            for _, bx, by, _, br, bk in balls:
                dx, reach = abs(bx - x), br + r
                if dx < reach:
                    top = by - math.sqrt(reach * reach - dx * dx)
                    if top < y:
                        y, on = top, bk
            value = y
            if on == kind:
                value += 400
            elif on is not None:
                value -= 4 * abs(on - kind) + (40 if on < kind else 0)
            if best is None or value > best[0]:
                best = value, x
        return best[1]
