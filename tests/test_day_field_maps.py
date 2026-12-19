"""낮의 들판 지키기: 맵 다섯 개와 맵 위의 계산"""
import unittest

from ssalmeok.core.arcade.day_field import maps as M
from ssalmeok.core.arcade.day_field.maps import CELL, MAPS
from ssalmeok.core.balance import day_field as B


def joined(cells):
    """칸 집합이 상하좌우로 모두 이어져 있는지"""
    cells = set(cells)
    todo, seen = [next(iter(cells))], set()
    while todo:
        x, y = todo.pop()
        if (x, y) in seen or (x, y) not in cells:
            continue
        seen.add((x, y))
        todo += [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
    return seen == cells


class MapTest(unittest.TestCase):
    def test_ids_and_names(self):
        self.assertEqual(tuple(MAPS), B.MAP_IDS)
        for m in MAPS.values():
            self.assertEqual(m.id, next(k for k, v in MAPS.items() if v is m))
            self.assertTrue(m.name)

    def test_size_and_fence(self):
        for m in MAPS.values():
            with self.subTest(m.id):
                self.assertEqual((m.size, CELL), (64, 32))
                self.assertEqual((len(m.grid), {len(r) for r in m.grid}), (64, {64}))
                self.assertTrue({v for r in m.grid for v in r} <= {0, 1, 2})
                self.assertTrue(all(m.grid[y][x] == 1 for y in range(64) for x in range(64)
                                    if x in (0, 63) or y in (0, 63)))

    def test_all_free_connected(self):
        for m in MAPS.values():
            with self.subTest(m.id):
                self.assertGreater(len(m.free), 2000)
                self.assertEqual(len(m.free), sum(v == 0 for r in m.grid for v in r))
                self.assertTrue(joined(m.free))

    def test_no_narrow_passage(self):
        for m in MAPS.values():
            with self.subTest(m.id):
                free = set(m.free)
                covered = set()
                for x, y in free:
                    if {(x + 1, y), (x, y + 1), (x + 1, y + 1)} <= free:
                        covered |= {(x, y), (x + 1, y), (x, y + 1), (x + 1, y + 1)}
                self.assertEqual(sorted(free - covered), [])

    def test_start_clear(self):
        for m in MAPS.values():
            with self.subTest(m.id):
                self.assertEqual(m.start, (32, 32))
                self.assertEqual(m.start_px, (32 * CELL + CELL // 2,) * 2)
                sx, sy = m.start
                self.assertTrue(all(m.grid[y][x] == 0 for y in range(sy - 10, sy + 11) for x in range(sx - 10, sx + 11)))

    def test_creek_has_four_bridges(self):
        grid = MAPS["creek"].grid
        water_rows = [y for y in range(64) if 2 in grid[y]]
        self.assertTrue(water_rows)
        self.assertEqual(water_rows, list(range(water_rows[0], water_rows[-1] + 1)))     # 물은 줄 하나로 이어짐
        self.assertTrue(all(grid[y][x] == 2 for y in water_rows for x in (1, 62)))        # 양쪽 끝까지 물
        crossing = [x for x in range(1, 63) if all(grid[y][x] == 0 for y in water_rows)]
        runs = [r for r in zip(crossing, crossing[1:]) if r[1] != r[0] + 1]
        self.assertEqual(len(runs) + 1, 4)
        self.assertEqual(len(crossing), 16)                                               # 다리마다 4칸 너비
        for m in MAPS.values():
            if m.id != "creek":
                self.assertFalse(any(2 in r for r in m.grid), m.id)

    def test_blocked(self):
        m = MAPS["paddy"]
        self.assertTrue(m.blocked(0, 0) and m.blocked(-1, 5) and m.blocked(5, 64) and m.blocked(63, 63))
        self.assertFalse(m.blocked(32, 32))
        self.assertTrue(MAPS["creek"].blocked(15, 45))                                    # 물

    def test_solid_matches_grid(self):
        for m in MAPS.values():
            with self.subTest(m.id):
                for y in range(64):
                    for x in range(64):
                        cx, cy = x * CELL + CELL / 2, y * CELL + CELL / 2
                        self.assertEqual(m.solid(cx, cy, 8), m.grid[y][x] != 0)
                        self.assertEqual(m.blocked(x, y), m.grid[y][x] != 0)
                self.assertTrue(m.solid(-5, 100, 8) and m.solid(100, 2048 + 5, 8))        # 맵 밖
                # 빈칸 가운데에서 반지름이 이웃 장애물에 닿으면 solid
                self.assertFalse(m.solid(1 * CELL + 16, 1 * CELL + 16, 8))
                self.assertTrue(m.solid(1 * CELL + 16, 1 * CELL + 16, 17))                # 울타리(0 번 칸)에 닿음
                self.assertFalse(m.solid(1 * CELL + 16, 1 * CELL + 16, 16))

    def test_solid_circle_corner(self):
        m = MAPS["paddy"]
        x, y = next((x, y) for y in range(2, 62) for x in range(2, 62)
                    if m.grid[y][x] and not m.grid[y + 1][x + 1] and not m.grid[y + 1][x] and not m.grid[y][x + 1])
        cx, cy = (x + 1) * CELL, (y + 1) * CELL                                           # 장애물 오른쪽 아래 모서리
        self.assertTrue(m.solid(cx + 5, cy + 5, 8))                                       # 모서리까지 7.07px
        self.assertFalse(m.solid(cx + 7, cy + 7, 8))                                      # 9.9px

    def test_decors(self):
        for m in MAPS.values():
            with self.subTest(m.id):
                self.assertGreater(len(m.decors), 20)
                for kind, cx, cy in m.decors:
                    self.assertIn(kind, range(3))
                    self.assertFalse(m.blocked(cx, cy))

    def test_flow_points_home(self):
        for m in MAPS.values():
            with self.subTest(m.id):
                flow = m.flow_to(*m.start)
                self.assertEqual(flow, m.flow)
                self.assertEqual(flow[32][32], 0)
                for y in range(64):
                    for x in range(64):
                        self.assertEqual(flow[y][x] < 0, m.blocked(x, y))
                for x, y in m.free[::7]:
                    for _ in range(200):
                        dx, dy = m.step_dir(x, y, flow)
                        if (dx, dy) == (0, 0):
                            break
                        self.assertFalse(m.blocked(x + dx, y + dy))
                        self.assertFalse(dx and dy and (m.blocked(x + dx, y) or m.blocked(x, y + dy)))   # 모서리를 가로지르지 않음
                        self.assertLess(flow[y + dy][x + dx], flow[y][x])
                        x, y = x + dx, y + dy
                    self.assertEqual((x, y), m.start)

    def test_flow_to_other_cell(self):
        m = MAPS["orchard"]
        flow = m.flow_to(5, 5)
        self.assertEqual(flow[5][5], 0)
        self.assertEqual(flow[5][6], 1)
        self.assertGreater(max(max(r) for r in flow), 50)
        self.assertEqual(m.flow_to(0, 0), [[-1] * 64 for _ in range(64)])                 # 막힌 칸이 목표면 모두 -1
        self.assertEqual(m.flow_to(-3, 99)[1][1], -1)                                     # 맵 밖 목표도 죽지 않음

    def test_step_dir_stuck(self):
        m = MAPS["paddy"]
        flow = m.flow_to(*m.start)
        self.assertEqual(m.step_dir(*m.start, flow), (0, 0))
        self.assertEqual(m.step_dir(0, 0, flow), (0, 0))                                  # 막힌 칸
        self.assertEqual(m.step_dir(-4, 3, flow), (0, 0))                                 # 맵 밖
        self.assertEqual(m.step_dir(5, 5, m.flow_to(0, 0)), (0, 0))                       # 닿을 수 없음

    def test_same_every_time(self):
        """날짜와 무관한 고정 맵: 다시 만들어도 같고, 모양 지문이 정해진 값과 같음"""
        for map_id, build in M.BUILDERS.items():
            self.assertEqual(build(), MAPS[map_id].grid)
        again = {m.id: m.decors for m in (M.make(i) for i in B.MAP_IDS)}
        self.assertEqual(again, {m.id: m.decors for m in MAPS.values()})
        self.assertGreater(len({tuple(map(tuple, m.grid)) for m in MAPS.values()}), 4)


if __name__ == "__main__":
    unittest.main()
