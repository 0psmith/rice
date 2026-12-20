"""낮의 들판 지키기 - 맵 다섯 개와 맵 위의 계산(부딪힘, 적이 따라갈 길). Qt 없음. 설계 docs/plans/2026-12-20-낮의-들판-지키기.md

맵은 모두 64x64칸(칸 CELL=32px, 2048x2048px)이고 둘레는 울타리입니다. 칸 값(grid[cy][cx]): 0 빈칸, 1 장애물(볏짚·나무·하우스·돌·해바라기),
2 물. 1과 2는 사람과 적이 모두 못 지나고 까마귀만 넘습니다. 모든 빈칸은 이어져 있고, 빈칸은 모두 2x2 빈 묶음에 들어
(폭 2칸 미만의 통로와 막다른 길이 없음) 갇혀 죽지 않습니다(tests/test_day_field_maps.py).

무엇이 어디 있는지는 맵마다 배치 함수로 만들고 모듈을 읽을 때 한 번 만듭니다. 맵은 날짜와 상관없이 늘 같습니다
(흩어 놓을 때만 seed.roll 로 고정된 값을 씀).
- start: 시작 칸 (cx, cy), 늘 맵 가운데이고 둘레 10칸(체비쇼프 거리)은 모두 빈칸. start_px 는 그 칸 가운데의 픽셀 좌표.
- decors: 걸림 없는 바닥 장식 목록 [(종류, cx, cy)]. 종류는 0~2이고 그림은 맵마다 다릅니다(화면이 map id 와 종류로 고름). 빈칸 위에만 있음.
- free: 빈칸 목록 [(cx, cy)] (적이 나올 자리·상자 자리 고르기).
- flow: 시작 칸까지 몇 칸인지 적은 표 (막힌 칸 -1). flow_to(cx, cy)는 다른 칸을 목표로 같은 표를 새로 굽습니다(캐릭터 칸, 0.25초마다).
  적은 step_dir(cx, cy, flow)이 알려 주는 쪽으로 한 칸씩 갑니다."""
import math

from ssalmeok.core.arcade import seed

CELL = 32
SIZE = 64
CENTER = SIZE // 2
CLEAR = 10                  # 시작 칸 둘레에서 비워 두는 칸 수


class FieldMap:
    def __init__(self, map_id, name, grid, decors, start=(CENTER, CENTER), size=SIZE):
        self.id, self.name, self.size = map_id, name, size
        self.grid = grid
        self.start = start
        self.start_px = (start[0] * CELL + CELL // 2, start[1] * CELL + CELL // 2)
        self.decors = tuple(decors)
        self.free = [(x, y) for y in range(size) for x in range(size) if not grid[y][x]]
        # 칸 번호(y*size+x)마다 빈 이웃 (적이 길을 찾을 때 매번 이웃을 검사하지 않게)
        self._near = [() for _ in range(size * size)]
        for x, y in self.free:
            self._near[y * size + x] = tuple(
                ny * size + nx for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1))
                if 0 <= nx < size and 0 <= ny < size and not grid[ny][nx])
        self.flow = self.flow_to(*start)

    def blocked(self, cx, cy):
        """그 칸이 장애물·물·울타리(또는 맵 밖)인지"""
        return not (0 <= cx < self.size and 0 <= cy < self.size) or self.grid[cy][cx] != 0

    def solid(self, x, y, r):
        """픽셀 좌표 (x, y) 를 가운데로 한 반지름 r 의 원이 장애물·물·울타리·맵 밖과 겹치는지(닿기만 하면 아님)"""
        for cy in range(math.floor((y - r) / CELL), math.floor((y + r) / CELL) + 1):
            for cx in range(math.floor((x - r) / CELL), math.floor((x + r) / CELL) + 1):
                if self.blocked(cx, cy):
                    dx = x - min(max(x, cx * CELL), cx * CELL + CELL)       # 칸 네모에서 가장 가까운 점까지
                    dy = y - min(max(y, cy * CELL), cy * CELL + CELL)
                    if dx * dx + dy * dy < r * r:
                        return True
        return False

    def flow_to(self, cx, cy):
        """(cx, cy) 칸까지 몇 칸인지 적은 표 flow[y][x] (막힌 칸·닿을 수 없는 칸은 -1). 맵 밖 목표는 가까운 가장자리 칸으로 봄.
        목표가 막힌 칸이면 모두 -1. 상하좌우 너비 우선 탐색 한 번(64x64)이라 0.25초마다 불러도 됨"""
        n = self.size
        goal = min(max(cy, 0), n - 1) * n + min(max(cx, 0), n - 1)
        dist = [-1] * (n * n)
        if not self.grid[goal // n][goal % n]:
            dist[goal] = 0
            todo = [goal]
            near = self._near
            for c in todo:
                d = dist[c] + 1
                for nb in near[c]:
                    if dist[nb] < 0:
                        dist[nb] = d
                        todo.append(nb)
        return [dist[y * n:(y + 1) * n] for y in range(n)]

    def step_dir(self, cx, cy, flow):
        """(cx, cy) 칸에서 flow 의 목표 쪽으로 한 걸음: (dx, dy) 각각 -1·0·1. 이웃 8칸 중 거리가 가장 작은 쪽
        (모서리를 가로지르는 비스듬한 걸음은 두 옆칸이 모두 비었을 때만, 같으면 상하좌우가 먼저). 목표에 있거나 막혔거나 닿을 수 없으면 (0, 0)"""
        n = self.size
        if not (0 <= cx < n and 0 <= cy < n) or flow[cy][cx] <= 0:
            return 0, 0
        best, pick = flow[cy][cx], (0, 0)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
            nx, ny = cx + dx, cy + dy
            if not (0 <= nx < n and 0 <= ny < n) or not 0 <= flow[ny][nx] < best:
                continue
            if dx and dy and (flow[cy][nx] < 0 or flow[ny][cx] < 0):
                continue
            best, pick = flow[ny][nx], (dx, dy)
        return pick


# ── 맵 만들기 ─────────────────────────────────────────────

def _blank():
    return [[1 if x in (0, SIZE - 1) or y in (0, SIZE - 1) else 0 for x in range(SIZE)] for y in range(SIZE)]


def _put(grid, x, y, w, h, value=1, gap=2):
    """(x, y) 에서 w x h 칸을 value 로 채움. 둘레 gap 칸 안에 다른 장애물·물·울타리가 있거나 시작 둘레 빈 자리에 걸치면 안 놓고 False
    (모든 길이 2칸 이상 되게 하는 규칙은 여기 하나)"""
    if x < 1 or y < 1 or x + w > SIZE - 1 or y + h > SIZE - 1:
        return False
    lo, hi = CENTER - CLEAR, CENTER + CLEAR
    if x <= hi and x + w - 1 >= lo and y <= hi and y + h - 1 >= lo:
        return False
    for yy in range(max(y - gap, 0), min(y + h + gap, SIZE)):
        for xx in range(max(x - gap, 0), min(x + w + gap, SIZE)):
            if grid[yy][xx]:
                return False
    for yy in range(y, y + h):
        for xx in range(x, x + w):
            grid[yy][xx] = value
    return True


def _scatter(grid, map_id, name, pitch, jitter, odds):
    """pitch 칸짜리 바둑판 칸마다 odds 확률로 2x2 한 덩이를 jitter 칸 안에서 흩어 놓음 (볏짚·돌)"""
    for j in range((SIZE - 3) // pitch + 1):
        for i in range((SIZE - 3) // pitch + 1):
            if seed.chance("day_field|map", map_id, name, i, j) < odds:
                dx = seed.roll("day_field|map", map_id, name, "x", i, j) % (jitter + 1)
                dy = seed.roll("day_field|map", map_id, name, "y", i, j) % (jitter + 1)
                _put(grid, 3 + i * pitch + dx, 3 + j * pitch + dy, 2, 2)


def _paddy():
    """논두렁: 탁 트인 논에 볏짚 더미(2x2)가 듬성듬성"""
    grid = _blank()
    _scatter(grid, "paddy", "straw", pitch=8, jitter=3, odds=0.6)
    return grid


def _orchard():
    """과수원: 나무(2x2)가 6칸 간격으로 줄지어 서고 사이 길(4칸)로 다님"""
    grid = _blank()
    for j in range(10):
        for i in range(10):
            _put(grid, 3 + 6 * i, 3 + 6 * j, 2, 2)
    return grid


GREENHOUSE_ROWS = (        # (맨 윗줄 y, 하우스 (x, 너비) 목록) 하우스는 높이 4. 한 줄은 통로가 8칸, 한 줄은 4칸씩
    (3, ((3, 25), (36, 25))),
    (10, ((3, 12), (19, 26), (49, 12))),
    (17, ((3, 25), (36, 25))),
    (45, ((3, 12), (19, 26), (49, 12))),
    (52, ((3, 25), (36, 25))),
)


def _greenhouse():
    """비닐하우스 단지: 긴 하우스(높이 4)가 줄마다 놓이고 사이 통로가 넓음"""
    grid = _blank()
    for y, houses in GREENHOUSE_ROWS:
        for x, w in houses:
            _put(grid, x, y, w, 4)
    return grid


WATER_TOP, WATER_ROWS = 44, 4
BRIDGES = (8, 22, 38, 52)       # 다리 왼쪽 칸 (너비 4)


def _creek():
    """개울가: 맵을 가로지르는 개울(물, 4줄)에 다리 4개, 양쪽 기슭에 돌이 드문드문"""
    grid = _blank()
    for y in range(WATER_TOP, WATER_TOP + WATER_ROWS):
        for x in range(1, SIZE - 1):
            grid[y][x] = 0 if any(b <= x < b + 4 for b in BRIDGES) else 2
    _scatter(grid, "creek", "stone", pitch=8, jitter=3, odds=0.45)
    return grid


def _sunflower():
    """해바라기밭: 한가운데는 탁 트이고 가장자리에 해바라기(2x2) 무리가 두 겹으로 늘어섬"""
    grid = _blank()
    for ring, (edge, odds) in enumerate(((3, 0.75), (7, 0.35))):
        for k in range(3, SIZE - 4, 4):
            for side, (x, y) in enumerate(((k, edge), (k, SIZE - 2 - edge), (edge, k), (SIZE - 2 - edge, k))):
                if seed.chance("day_field|map", "sunflower", ring, side, k) < odds:
                    _put(grid, x, y, 2, 2)
    return grid


BUILDERS = {"paddy": _paddy, "orchard": _orchard, "greenhouse": _greenhouse, "creek": _creek, "sunflower": _sunflower}
NAMES = {"paddy": "논두렁", "orchard": "과수원", "greenhouse": "비닐하우스 단지", "creek": "개울가", "sunflower": "해바라기밭"}
DECOR_KINDS = 3
DECOR_COUNT = 80


def _decors(map_id, grid):
    """빈칸 위에 흩어 놓은 바닥 장식 (종류, cx, cy). 늘 같은 자리"""
    out, seen = [], set()
    for i in range(DECOR_COUNT * 4):
        cx = 1 + seed.roll("day_field|map", map_id, "decor", "x", i) % (SIZE - 2)
        cy = 1 + seed.roll("day_field|map", map_id, "decor", "y", i) % (SIZE - 2)
        if grid[cy][cx] or (cx, cy) in seen:
            continue
        seen.add((cx, cy))
        out.append((seed.roll("day_field|map", map_id, "decor", "kind", i) % DECOR_KINDS, cx, cy))
        if len(out) == DECOR_COUNT:
            break
    return out


def make(map_id):
    grid = BUILDERS[map_id]()
    return FieldMap(map_id, NAMES[map_id], grid, _decors(map_id, grid))


MAPS = {map_id: make(map_id) for map_id in BUILDERS}
