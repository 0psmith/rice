"""밤의 농장 지키기: 맵 다섯 개와 맵 위의 계산"""
import math
import unittest

from ssalmeok.core.arcade.night_farm.maps import MAPS, SIZE
from ssalmeok.core.balance import night_farm as B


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
    def test_all_maps(self):
        self.assertEqual(tuple(MAPS), B.MAP_IDS)
        for m in MAPS.values():
            with self.subTest(m.id):
                self.assertEqual((len(m.rows), {len(r) for r in m.rows}), (SIZE, {SIZE}))
                self.assertTrue(all(m.grid[y][x] for y in range(SIZE) for x in range(SIZE)
                                    if x in (0, SIZE - 1) or y in (0, SIZE - 1)))
                self.assertTrue({v for r in m.grid for v in r} <= {0, 1, 2})
                free = {(x, y) for y in range(SIZE) for x in range(SIZE) if not m.grid[y][x]}
                self.assertGreater(len(free), 220)
                self.assertTrue(joined(free))
                # 보스가 다닐 수 있게: 모든 빈칸이 2x2 빈 묶음에 들고, 그 묶음(왼쪽 위 칸)들도 이어져 있음
                big = {(x, y) for x, y in free if {(x + 1, y), (x, y + 1), (x + 1, y + 1)} <= free}
                self.assertTrue(joined(big))
                covered = {(x + a, y + b) for x, y in big for a in (0, 1) for b in (0, 1)}
                self.assertEqual(sorted(free - covered), [])
                self.assertFalse(m.solid(*m.start[:2], 0.9))
                self.assertGreaterEqual(len(m.lamps), 6)
                for x, y in m.lamps:
                    self.assertFalse(m.solid(x, y, 0.1), (x, y))
                self.assertEqual(len(m.free), len(free))

    def test_maps_differ(self):
        self.assertEqual(len({m.rows for m in MAPS.values()}), len(MAPS))

    def test_cast(self):
        m = MAPS["paddy"]
        x, y, _ = m.start
        for i in range(48):
            a = i * math.tau / 48
            dist, side, wall, mx, my = m.cast(x, y, math.cos(a), math.sin(a))
            self.assertEqual(wall, m.grid[my][mx])
            self.assertTrue(wall)
            hx, hy = x + math.cos(a) * (dist + 1e-6), y + math.sin(a) * (dist + 1e-6)
            self.assertTrue(mx - 1e-3 <= hx <= mx + 1 + 1e-3 and my - 1e-3 <= hy <= my + 1 + 1e-3)
            self.assertFalse(m.solid(x + math.cos(a) * (dist - .02), y + math.sin(a) * (dist - .02), 0))

    def test_sees(self):
        m = MAPS["paddy"]
        x, y, _ = m.start
        self.assertTrue(m.sees(x, y, x + 0.5, y))
        self.assertFalse(m.sees(x, y, -1.0, y))

    def test_flow_leads_home(self):
        for m in MAPS.values():
            x, y, _ = m.start
            flow = m.flow(x, y)
            self.assertEqual(flow[int(y)][int(x)], 0)
            for fx, fy in m.free:
                self.assertGreaterEqual(flow[int(fy)][int(fx)], 0)


if __name__ == "__main__":
    unittest.main()
