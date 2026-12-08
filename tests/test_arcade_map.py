"""오락실 맵 배치·판정·말풍선 위치 규칙(view/arcade_map.py) 테스트. Qt 없이 가짜 게임 목록·그림 크기·불투명 픽셀로 확인합니다."""
import unittest

from ssalmeok.view.arcade_map import (LIFT, LIFT_MS, MAP_H, MAP_W, SCALE, SLOTS, SOON, Spot, bubble_place, hit, layout,
                                      lift_step, outline, plaque_rect, step_slot)

GAMES2 = [{"id": "word_rain", "slot": 2}, {"id": "whack", "slot": 3}]
SIZES = {"word_rain": (48, 80), "whack": (72, 64), SOON: (48, 80)}


def full(w, h):
    """모든 픽셀이 불투명한 그림"""
    return frozenset((x, y) for x in range(w) for y in range(h))


class LayoutTest(unittest.TestCase):
    def test_constants(self):
        self.assertEqual(SCALE, 2)
        self.assertEqual((MAP_W, MAP_H), (480, 448))
        self.assertEqual(SLOTS, ((80, 150), (160, 150), (40, 204), (120, 204), (200, 204)))

    def test_layout_all_slots_and_order(self):
        spots = layout(GAMES2, SIZES)
        self.assertEqual([s.slot for s in spots], [0, 1, 2, 3, 4])          # 뒷줄 먼저 (그리는 순서)
        self.assertEqual([s.gid for s in spots], [SOON, SOON, "word_rain", "whack", SOON])
        self.assertEqual(spots[3], Spot(3, "whack", 2 * (120 - 36), 2 * (204 - 64), 144, 128))
        self.assertEqual(spots[0], Spot(0, SOON, 2 * (80 - 24), 2 * (150 - 80), 96, 160))

    def test_layout_follows_slot_change(self):
        spots = layout([{"id": "word_rain", "slot": 0}], SIZES)
        self.assertEqual(spots[0].gid, "word_rain")
        self.assertEqual(spots[2].gid, SOON)

    def test_layout_ignores_bad_slot(self):
        """범위 밖·겹친 slot 은 맵에 세우지 않음 (먼저 온 게임이 그 칸)"""
        spots = layout([{"id": "a", "slot": 9}, {"id": "b", "slot": 1}, {"id": "c", "slot": 1}],
                       {"a": (48, 80), "b": (48, 80), "c": (48, 80), SOON: (48, 80)})
        self.assertEqual([s.gid for s in spots], [SOON, "b", SOON, SOON, SOON])


class PlaqueTest(unittest.TestCase):
    def test_under_cabinet_centered(self):
        spot = layout(GAMES2, SIZES)[3]
        x, y, w, h = plaque_rect(spot, 60, 12)
        self.assertEqual((w, h), (74, 18))
        self.assertEqual(x + w // 2, spot.x + spot.w // 2)
        self.assertEqual(y, spot.y + spot.h + 4)

    def test_kept_inside_map(self):
        spot = Spot(2, SOON, 0, 100, 20, 20)
        x, y, w, h = plaque_rect(spot, 100, 12)
        self.assertEqual(x, 0)
        spot = Spot(4, SOON, MAP_W - 20, 100, 20, 20)
        x, y, w, h = plaque_rect(spot, 100, 12)
        self.assertEqual(x + w, MAP_W)


class HitTest(unittest.TestCase):
    def setUp(self):
        self.spots = layout(GAMES2, SIZES)
        self.opaque = {g: full(*SIZES[g]) for g in SIZES}

    def at(self, slot, ox, oy):
        """칸 slot 게임기의 원본 픽셀 (ox, oy) 가운데의 화면 좌표"""
        s = self.spots[slot]
        return s.x + ox * SCALE + 1, s.y + oy * SCALE + 1

    def test_hit_cabinet(self):
        self.assertEqual(hit(self.spots, {}, self.opaque, *self.at(3, 10, 10)), 3)
        self.assertIsNone(hit(self.spots, {}, self.opaque, 1, 1))                 # 맨 위 왼쪽 벽

    def test_hit_front_before_back(self):
        """앞줄(칸 2)과 뒷줄(칸 0)이 겹친 곳은 앞줄"""
        back, front = self.spots[0], self.spots[2]
        px, py = front.x + front.w - 2, front.y + 2
        self.assertTrue(back.x <= px < back.x + back.w and back.y <= py < back.y + back.h)
        self.assertEqual(hit(self.spots, {}, self.opaque, px, py), 2)

    def test_hit_transparent_falls_through(self):
        back, front = self.spots[0], self.spots[2]
        px, py = front.x + front.w - 2, front.y + 2
        self.opaque[SOON] = frozenset()                                           # 칸 0 도 SOON
        opaque = dict(self.opaque, word_rain=frozenset())                         # 앞줄 투명
        opaque[SOON] = full(*SIZES[SOON])
        self.assertEqual(hit(self.spots, {}, opaque, px, py), 0)                  # 뒤의 게임기
        opaque[SOON] = frozenset()
        self.assertIsNone(hit(self.spots, {}, opaque, px, py))                    # 둘 다 투명 -> 빈 바닥

    def test_hit_plaque_first(self):
        """뒷줄 이름표가 앞줄 게임기 위에 겹친 곳은 뒷줄 게임기"""
        front = self.spots[2]
        px, py = front.x + 4, front.y + 4
        plaques = {0: (px - 10, py - 5, 40, 18)}
        self.assertEqual(hit(self.spots, plaques, self.opaque, px, py), 0)


class BubbleTest(unittest.TestCase):
    def setUp(self):
        self.spots = layout(GAMES2, SIZES)

    def test_bubble_above_and_clamped(self):
        spot = self.spots[2]                                       # 맨 왼쪽 앞줄
        x, y, tail_x, up = bubble_place(spot, 250, 150)
        self.assertEqual(x, 6)
        self.assertFalse(up)
        self.assertEqual(y, spot.y - 8 - 150)
        self.assertEqual(tail_x, spot.x + spot.w // 2)

    def test_bubble_right_edge(self):
        spot = self.spots[4]
        x, y, tail_x, up = bubble_place(spot, 250, 150)
        self.assertEqual(x + 250, MAP_W - 6)
        self.assertEqual(tail_x, spot.x + spot.w // 2)

    def test_tail_stays_inside_box(self):
        spot = Spot(2, SOON, 0, 300, 10, 20)
        x, y, tail_x, up = bubble_place(spot, 250, 150)
        self.assertEqual(tail_x, x + 12)

    def test_bubble_below_when_no_room(self):
        spot = self.spots[0]                                       # 뒷줄: 위 공간 140
        x, y, tail_x, up = bubble_place(spot, 250, 130)
        self.assertTrue(up)
        self.assertEqual(y, spot.y + spot.h + 8)
        self.assertLessEqual(y + 130, MAP_H - 6)

    def test_bubble_too_tall_both_ways_goes_top(self):
        """위·아래 어디에도 다 들어가지 않으면 맵 맨 위에 (게임기 윗부분을 조금 덮음, 꼬리 아래)"""
        spot = self.spots[0]
        x, y, tail_x, up = bubble_place(spot, 250, 200)
        self.assertFalse(up)
        self.assertEqual(y, 6)

    def test_bubble_respects_top(self):
        """위에 우편 띠가 있으면(top) 그 아래로만: 위에 안 들어가면 아래, 그것도 안 되면 top"""
        spot = self.spots[2]
        x, y, tail_x, up = bubble_place(spot, 250, 150, top=100)
        self.assertGreaterEqual(y, 100)
        x, y, tail_x, up = bubble_place(spot, 250, 60, top=100)
        self.assertEqual(y, spot.y - 8 - 60)                       # 띠 아래에 다 들어가면 그대로 위


class StepTest(unittest.TestCase):
    def test_step_slot(self):
        self.assertEqual(step_slot(None, 1), 2)                    # 화면 왼쪽부터: 2, 0, 3, 1, 4
        self.assertEqual(step_slot(2, 1), 0)
        self.assertEqual(step_slot(0, 1), 3)
        self.assertEqual(step_slot(4, 1), 4)                       # 끝에서 멈춤
        self.assertEqual(step_slot(None, -1), 4)
        self.assertEqual(step_slot(2, -1), 2)
        self.assertEqual(step_slot(1, -1), 3)


class HoverTest(unittest.TestCase):
    """호버: 게임기가 LIFT 도트 떠오르고(LIFT_MS 동안) 실루엣 바깥 한 도트 테두리"""

    def test_constants(self):
        self.assertEqual((LIFT, LIFT_MS), (2, 120))

    def test_outline_of_block(self):
        """2x2 블록의 테두리는 상하좌우로 맞닿은 바깥 8칸 (대각선 모서리는 뺌)"""
        self.assertEqual(outline(full(2, 2)), {(-1, 0), (-1, 1), (2, 0), (2, 1), (0, -1), (1, -1), (0, 2), (1, 2)})

    def test_outline_skips_inside(self):
        self.assertTrue(outline(full(3, 3)).isdisjoint(full(3, 3)))
        self.assertEqual(outline(frozenset()), frozenset())

    def test_lift_step(self):
        self.assertEqual(lift_step(0, LIFT, LIFT_MS // 2), 1)
        self.assertEqual(lift_step(0, LIFT, 1000), LIFT)              # 넘치지 않음
        self.assertEqual(lift_step(LIFT, 0, LIFT_MS // 2), 1)
        self.assertEqual(lift_step(LIFT, 0, 1000), 0)
        self.assertEqual(lift_step(1, 1, 16), 1)


if __name__ == "__main__":
    unittest.main()
