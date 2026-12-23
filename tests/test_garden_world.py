"""또르르 텃밭의 한 판(core/arcade/garden/world.py): 합치기, 놓기, 넘침, 상한, 점수 확인"""
import random
import unittest

from ssalmeok.core.arcade import garden
from ssalmeok.core.arcade.garden.today import Rule
from ssalmeok.core.arcade.garden.world import WATCH_EVERY, World
from ssalmeok.core.balance import garden as B


def world(rule="plain", seed=1):
    return World(Rule("2027-01-04", rule), random.Random(seed))


def run(w, seconds):
    out = []
    for _ in range(round(seconds / B.STEP)):
        out += w.step()
    return out


def names(events):
    return [e[0] for e in events]


class MergeTest(unittest.TestCase):
    def test_two_same_merge_into_next(self):
        w = world()
        w.put(0, 100, 320)
        w.put(0, 116, 320)
        [ev] = [e for e in run(w, 0.5) if e[0] == "merge"]
        self.assertEqual((ev[1], ev[4], ev[5]), (1, 10, 1))
        self.assertAlmostEqual(ev[2], 108, delta=3)
        self.assertEqual([b[5] for b in w.balls()], [1])
        self.assertEqual((w.score, w.merges), (10, [1] + [0] * 10))

    def test_three_touching_merge_only_two(self):
        """같은 작물 셋이 한꺼번에 닿으면 둘만 합쳐지고 하나는 남음"""
        w = world()
        for x in (100, 117, 134):
            w.put(0, x, 321)
        w.step()
        self.assertEqual(sorted(b[5] for b in w.balls()), [0, 1])
        self.assertEqual(w.merges[0], 1)

    def test_two_pumpkins_vanish(self):
        w = world()
        w.put(10, 79, 250)
        w.put(10, 181, 120)
        evs = [e for e in run(w, 3) if e[0] == "merge"]
        self.assertEqual([(e[1], e[4]) for e in evs], [(None, 660)])
        self.assertEqual((w.balls(), w.score, w.merges[10]), ([], 660, 1))

    def test_merged_crop_stays_inside(self):
        w = world()
        w.put(9, 66, 264)
        w.put(9, 70, 150)
        for _ in range(240):
            w.step()
            for _, x, y, _, r, _ in w.balls():
                self.assertTrue(r - 4 <= x <= w.width - r + 4 and y <= B.H - r + 4, (x, y, r))
        self.assertEqual([b[5] for b in w.balls()], [10])

    def test_chain_counts_up(self):
        """합쳐서 생긴 작물이 곧 또 합쳐지면 연쇄 2"""
        w = world()
        w.put(1, 100, 317)
        w.put(0, 116, 321)
        w.put(0, 133, 321)
        chains = [e[5] for e in run(w, 0.9) if e[0] == "merge"]
        self.assertEqual(chains, [1, 2])


class DropTest(unittest.TestCase):
    def test_cooldown(self):
        w = world()
        self.assertTrue(w.ready)
        self.assertTrue(w.drop(130))
        self.assertFalse(w.ready)
        self.assertFalse(w.drop(130))
        run(w, 0.59)
        self.assertFalse(w.drop(130))
        run(w, 0.02)
        self.assertTrue(w.drop(130))
        self.assertEqual(w.drops, 2)

    def test_now_and_next(self):
        w = world()
        first, second = w.now, w.next
        w.drop(130)
        self.assertEqual(w.balls()[0][5], first)
        self.assertEqual(w.now, second)
        self.assertIn(("drop", first), w.step())

    def test_drop_clamps_to_edges(self):
        for x in (-50, 9999):
            w = world("narrow")
            w.drop(x)
            _, bx, _, _, r, _ = w.balls()[0]
            self.assertTrue(r <= bx <= w.width - r, bx)
        self.assertEqual(world().clamp(-50), B.RADII[world().now])

    def test_only_first_five_kinds(self):
        w, seen = world(), set()
        for _ in range(300):
            seen.add(w.now)
            w.now, w.next = w.next, w.draw()
        self.assertEqual(seen, {0, 1, 2, 3, 4})

    def test_same_seed_same_order(self):
        def order(seed):
            w = world(seed=seed)
            return [w.now, w.next] + [w.draw() for _ in range(20)]
        self.assertEqual(order(3), order(3))
        self.assertNotEqual(order(3), order(4))


class EndTest(unittest.TestCase):
    def stuck(self):
        """가운데에만 계속 떨어뜨려 넘침 선에 막 걸친 판"""
        w = world()
        while w.danger == 0 and w.drops < 400:
            w.drop(130)
            w.step()
        self.assertGreater(w.danger, 0)
        return w

    def test_over_needs_two_seconds(self):
        w = self.stuck()
        left = round(B.OVER_SECONDS / B.STEP)
        w._wait = 99                                    # 더 놓지 않음
        while w.state == "play" and w.danger > 0:
            left -= 1
            w.step()
        if w.state == "play":                           # 스스로 내려가면 끝나지 않는 것이 맞음
            self.skipTest("걸친 작물이 내려감: 씨앗을 바꿔야 함")
        self.assertLessEqual(abs(left), WATCH_EVERY)
        self.assertEqual((w.state, w.danger), ("over", 1.0))
        self.assertEqual(w.step(), [])                  # 끝난 판은 더 가지 않음
        self.assertFalse(w.drop(130))

    def test_falling_crop_is_not_over(self):
        w = world()
        w.drop(130)
        self.assertNotIn("danger", names(run(w, 1.5)))
        self.assertEqual(w.danger, 0)

    def test_leaving_line_resets_timer(self):
        w = self.stuck()
        for no in list(w._over):                        # 걸친 작물이 빠짐
            w.space.remove(no)
        run(w, WATCH_EVERY * B.STEP)
        self.assertEqual((w.danger, w.state), (0, "play"))

    def test_new_crop_has_grace(self):
        """걸친 자리에 생긴 지 1초가 안 된 작물은 세지 않음"""
        w = self.stuck()
        for no in list(w._over):
            w._born[no] = w.time
        run(w, WATCH_EVERY * B.STEP)
        self.assertEqual(w.danger, 0)

    def test_limit(self):
        w = world()
        w.time = B.LIMIT_SECONDS - B.STEP / 2
        self.assertIn(("limit",), w.step())
        self.assertEqual(w.state, "limit")


class CheckTest(unittest.TestCase):
    def test_check_accepts_every_world(self):
        for rid in B.RULE_IDS:
            for seed in range(3):
                w, rng = world(rid, seed), random.Random(seed)
                most = 400 if seed == 0 else 40             # 하나는 넘칠 때까지, 나머지는 짧게
                while w.state == "play" and w.drops < most:
                    if w.ready:
                        w.drop(rng.uniform(0, w.width))
                    w.step()
                with self.subTest(rule=rid, seed=seed):
                    self.assertEqual(set(w.counts()), set(garden.COUNT_KEYS))
                    self.assertGreater(w.score, 0)
                    self.assertIsNone(garden.check(w.score, w.counts(), w.time, {"max_dps": B.DPS_DEFAULT}))


if __name__ == "__main__":
    unittest.main()
