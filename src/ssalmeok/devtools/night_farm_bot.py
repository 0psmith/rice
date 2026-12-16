"""밤의 농장 지키기를 혼자 하는 봇 (Qt 없음). 밸런스 맞추기(scripts/night_farm_balance.py)와 테스트가 씁니다.

사람처럼 보이는 적에게만 반응하고, 조준은 초당 turn 만큼만 돌고 조금씩 빗나갑니다. skill 이 크면 조준이 빠르고 정확합니다."""
import math
import random

from ssalmeok.core.arcade.night_farm.tonight import tonight
from ssalmeok.core.arcade.night_farm.world import Input, World

DT = 1 / 30


def angle_to(w, x, y):
    return (math.atan2(y - w.y, x - w.x) - w.ang + math.pi) % math.tau - math.pi


class Bot:
    def __init__(self, seed, skill=1.0):
        self.rng = random.Random(seed)
        self.skill = skill
        self.err, self.err_in, self.side, self.side_in = 0.0, 0.0, 1, 0.0

    def play(self, day, max_seconds=3600, on_step=None):
        """그날의 밤을 끝까지(또는 max_seconds 초까지) 하고 World 를 돌려줌. on_step(world, events) 는 프레임마다 부름"""
        w = World(tonight(day), random.Random(self.rng.random()))
        while w.state in ("play", "pick") and w.time < max_seconds:
            if w.state == "pick":
                w.pick(self.rng.choice(w.offers))
                continue
            ev = w.step(DT, self.think(w))
            if on_step:
                on_step(w, ev)
        return w

    def think(self, w):
        rng = self.rng
        self.err_in -= DT
        if self.err_in <= 0:
            self.err, self.err_in = rng.gauss(0, 0.05 / self.skill), 0.35
        self.side_in -= DT
        if self.side_in <= 0:
            self.side, self.side_in = rng.choice((-1, 1)), rng.uniform(0.5, 1.6)
        far = w.night.rule.get("fog", 12.0)
        seen = []
        for e in w.en:
            d = math.hypot(e.x - w.x, e.y - w.y)
            if d < far and not e.under and w.map.sees(w.x, w.y, e.x, e.y):
                seen.append((d, e))
        inp = Input()
        if seen:
            d, e = min(seen, key=lambda s: s[0] - (2 if s[1].st in ("windup", "charge") else 0))
            off = angle_to(w, e.x, e.y) + self.err
            most = 5.0 * self.skill * DT
            inp.turn = max(-most, min(most, off))
            inp.fire = abs(off) < 0.12 + e.r / max(d, 0.6) * 0.8
            crowd = sum(1 for _, o in seen if math.hypot(o.x - e.x, o.y - e.y) < 2)
            if w.have[2] and w.ammo[2] and d > 3.2 and (crowd >= 3 or e.boss):
                inp.gun = 2
            elif w.have[1] and w.ammo[1] > 5 and (d > 3 or e.boss or e.elite):
                inp.gun = 1
            else:
                inp.gun = 0
            inp.side = self.side
            inp.fwd = -1 if d < 4 else 1 if d > 8 else 0
            if d < 1.5 or (e.st == "charge" and d < 3):
                inp.dash = True
        else:
            goal = None
            items = [(math.hypot(i[0] - w.x, i[1] - w.y), i) for i in w.items]
            if items:
                goal = min(items, key=lambda i: i[0])[1][:2]
            elif w.en:
                e = min(w.en, key=lambda e: math.hypot(e.x - w.x, e.y - w.y))
                goal = (e.x, e.y)
            if goal:
                x, y = self.route(w, *goal)
                off = angle_to(w, x, y)
                inp.turn = max(-5 * DT, min(5 * DT, off))
                inp.fwd = 1 if abs(off) < 0.8 else 0
        if any(math.hypot(b[0] - w.x, b[1] - w.y) < 1.6 for b in w.bad) and rng.random() < 0.1 * self.skill:
            inp.dash, inp.side = True, self.side
        return inp

    @staticmethod
    def route(w, x, y):
        """(x, y) 로 가는 길의 다음 자리"""
        if w.map.sees(w.x, w.y, x, y):
            return x, y
        flow, cx, cy = w.map.flow(x, y), int(w.x), int(w.y)
        _, nx, ny = min((flow[b][a], a, b) for a, b in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)) if flow[b][a] >= 0)
        return nx + 0.5, ny + 0.5
