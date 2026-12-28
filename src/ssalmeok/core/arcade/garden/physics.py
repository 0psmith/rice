"""또르르 텃밭의 2D 물리 (Qt 없음). pymunk 를 아는 유일한 파일이고, 밖에서는 번호와 좌표만 씁니다.

- 좌표는 화면처럼 오른쪽·아래가 +, 텃밭 안쪽이 (0, 0) ~ (width, height). 위는 열려 있고 벽은 WALL_UP 만큼 더 높습니다.
- step() 한 번은 늘 STEP 초입니다. 같은 순서로 넣고 같은 횟수를 돌리면 같은 결과입니다 (같은 컴퓨터 기준).
- 충돌 콜백은 닿은 쌍을 모으기만 합니다. 합치기(지우고 더하기)는 step() 이 끝난 뒤 부른 쪽이 합니다."""
import math

import pymunk

from ssalmeok.core.balance.garden import STEP

GRAVITY = 900.0         # 아래로 당기는 빠르기 (px/초²)
ITERATIONS = 30         # 한 스텝에 겹침을 푸는 횟수
BIAS = 0.7 ** 60        # 1초 뒤에 남는 겹침의 비율 (1/60초마다 30%씩 풂)
MASS = 0.06             # 반지름 1px 당 무게. 넓이가 아니라 반지름에 비례: 큰 작물이 너무 무거우면 작은 작물을 찌그러뜨림
WALL = 20               # 벽·바닥 두께의 반. 안쪽 면이 0·width·height 에 오도록 바깥에 둠
WALL_UP = 400           # 벽이 텃밭 위로 더 올라가는 높이


class Space:
    """텃밭 하나의 물리. peg 은 가운데 박힌 돌 (x, y, r) 또는 None, valley 는 바닥 가운데가 양 끝보다 낮은 깊이(0 이면 평평)"""

    def __init__(self, width, height, *, gx=0.0, friction=0.4, elasticity=0.1, peg=None, valley=0):
        self.width, self.height = width, height
        self.friction, self.elasticity = friction, elasticity
        self._sp = pymunk.Space()
        self.push(gx)
        self._sp.iterations = ITERATIONS
        self._sp.collision_bias = BIAS
        self._shapes = {}       # 번호 -> (pymunk.Circle, 반지름, 종류) (넣은 차례)
        self._kinds = set()     # 콜백을 걸어 둔 종류
        self._pairs = set()     # 이번 스텝에 닿은 같은 종류의 번호 쌍
        self._next = 0
        w, h, t = width, height, WALL
        for a, b in (((-t, -WALL_UP), (-t, h + t)), ((w + t, -WALL_UP), (w + t, h + t)), ((-t, h + t), (w + t, h + t))):
            self._static(pymunk.Segment(self._sp.static_body, a, b, t))
        self._slope = valley / (width / 2)      # 비탈의 기울기
        if valley:
            n = t / math.hypot(1, self._slope)              # 두께의 반만큼 비탈의 바깥(아래)으로 밀어 윗면을 맞춤
            for x, way in ((0, -1), (w, 1)):
                dx, dy = way * n * self._slope, n
                self._static(pymunk.Segment(self._sp.static_body, (x + dx, h - valley + dy), (w / 2 + dx, h + dy), t))
        if peg is not None:
            x, y, r = peg
            self._static(pymunk.Circle(self._sp.static_body, r, (x, y)))

    def push(self, gx):
        """옆으로 미는 힘을 바꿈 (px/초²)"""
        self._sp.gravity = (gx, GRAVITY)

    def floor(self, x, r):
        """가운데가 x 인 반지름 r 의 작물이 바닥에 닿는 가운데 y (박힌 돌은 빼고)"""
        return self.height - self._slope * abs(x - self.width / 2) - r * math.hypot(1, self._slope)

    def kick(self, x, reach, speed):
        """바닥의 x 를 쳐서 위의 작물을 튀김: 가장자리가 reach 안이면 가까울수록 세게(최대 speed) 위로, 옆으로는 조금 벌어짐"""
        for shape, r, _ in self._shapes.values():
            dx = shape.body.position.x - x
            near = 1 - max(0.0, abs(dx) - r) / reach
            if near > 0:
                shape.body.velocity += (dx, -speed * near)

    def _static(self, shape):
        shape.friction, shape.elasticity = self.friction, self.elasticity
        self._sp.add(shape)

    def _touch(self, arbiter, space, data):
        a, b = arbiter.shapes
        self._pairs.add((min(a.no, b.no), max(a.no, b.no)))

    def add(self, x, y, r, kind):
        """(x, y) 에 반지름 r 인 작물을 놓고 그 번호를 돌려줌"""
        no, self._next = self._next, self._next + 1
        body = pymunk.Body()
        body.position = (x, y)
        shape = pymunk.Circle(body, r)
        shape.mass = MASS * r
        shape.friction, shape.elasticity = self.friction, self.elasticity
        shape.no = no
        shape.collision_type = kind + 1         # 0 은 벽·돌. 같은 종류끼리만 콜백이 불리게 종류마다 다르게 둠(콜백이 가장 비쌈)
        if kind not in self._kinds:
            self._kinds.add(kind)
            self._sp.on_collision(kind + 1, kind + 1, begin=self._touch, post_solve=self._touch)
        self._sp.add(body, shape)
        self._shapes[no] = shape, r, kind
        return no

    def remove(self, no):
        shape = self._shapes.pop(no)[0]
        self._sp.remove(shape, shape.body)

    def step(self):
        """STEP 초를 보내고, 닿아 있는 같은 종류의 번호 쌍을 작은 번호 차례로 돌려줌"""
        self._pairs.clear()
        self._sp.step(STEP)
        return sorted(self._pairs)

    def balls(self):
        """작물 목록 [(번호, x, y, 각도(라디안), 반지름, 종류)] (넣은 차례)"""
        out = []
        for no, (s, r, kind) in self._shapes.items():
            body = s.body
            x, y = body.position
            out.append((no, x, y, body.angle, r, kind))
        return out
