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
        self.assertEqual((w.balls()[0][5],), first)
        self.assertEqual(w.now, second)
        self.assertIn(("drop", *first), w.step())

    def test_drop_clamps_to_edges(self):
        for x in (-50, 9999):
            w = world("narrow")
            w.drop(x)
            _, bx, _, _, r, _ = w.balls()[0]
            self.assertTrue(r <= bx <= w.width - r, bx)
        self.assertEqual(world().clamp(-50), B.RADII[world().now[0]])

    def test_only_first_five_kinds(self):
        w, seen = world(), set()
        for _ in range(300):
            seen.update(w.now)
            w.now, w.next = w.next, w.draw()
        self.assertEqual(seen, {0, 1, 2, 3, 4})

    def test_same_seed_same_order(self):
        def order(seed):
            w = world(seed=seed)
            return [w.now, w.next] + [w.draw() for _ in range(20)]
        self.assertEqual(order(3), order(3))
        self.assertNotEqual(order(3), order(4))


def throw(w, n, x=130):
    """x 에 n번 놓음 (놓을 수 있을 때까지 기다리며). 일어난 일을 모아 돌려줌. 마지막 것은 놓기만 함"""
    out = []
    for _ in range(n):
        while not w.ready:
            assert w.state == "play", w.state
            out += w.step()
        w.drop(x)
    return out


class MoleTest(unittest.TestCase):
    def test_warns_then_hits(self):
        """7번째에 자리를 알리고, 10번째 0.5초 뒤에 그 자리를 치고, 다음은 1.2초 뒤부터"""
        w = world("mole")
        throw(w, 6, 60)
        self.assertIsNone(w.mole)
        throw(w, 1, 60)
        x = w.mole
        self.assertTrue(B.MOLE_EDGE <= x <= w.width - B.MOLE_EDGE)
        self.assertEqual(w.mole_left, 3)
        self.assertIn(("soon", x), w.step())
        evs = throw(w, 3, 60)
        self.assertNotIn("mole", names(evs))
        self.assertEqual((w.drops, w.mole_left, w.mole), (10, 0, x))
        self.assertNotIn("mole", names(run(w, 0.49)))
        self.assertIn(("mole", x), run(w, 0.03))
        self.assertIsNone(w.mole)
        self.assertFalse(w.ready)
        run(w, 1.2 - 0.52 - 0.02)
        self.assertFalse(w.ready)
        run(w, 0.04)
        self.assertTrue(w.ready)

    def test_hit_moves_crops(self):
        w = world("mole")
        w.put(8, 120, B.H - 56)
        run(w, 0.5)
        w.mole, w._mole_at = 120.0, w.time
        y = w.balls()[0][2]
        run(w, 0.2)
        self.assertLess(w.balls()[0][2], y - 20)

    def test_no_end_right_after_hit(self):
        """치기 전부터 거의 2초 걸쳐 있던 작물도, 친 뒤 1.5초는 세지 않고 처음부터 다시 셈"""
        w = world("mole")
        for i in range(5):                              # 선 위까지 쌓음 (서로 다른 종류라 안 합쳐짐)
            w.put(8 if i % 2 else 9, 120, 260 - 125 * i)
        while w.danger < 0.9:
            w.step()
        hit = w.time
        w.mole, w._mole_at = 20.0, w.time
        while w.time < hit + B.MOLE_CALM - 0.05:
            w.step()
            self.assertEqual((w.state, w.danger), ("play", 0))
        while w.state == "play":
            w.step()
        self.assertGreaterEqual(w.time, hit + B.MOLE_CALM + B.OVER_SECONDS - 0.1)

    def test_other_fields_have_no_mole(self):
        w = world()
        self.assertFalse({"soon", "mole", "wind"} & set(names(throw(w, 12, 60))))
        self.assertEqual((w.mole, w.wind), (None, 0))


class WindTest(unittest.TestCase):
    def test_turns_when_next_is_ready(self):
        """5번째를 놓고 1초 뒤, 다음을 놓을 수 있게 되는 그 스텝에 바뀜: 겨냥할 때 본 바람으로 떨어짐"""
        w = world("wind")
        self.assertEqual((w.wind, w.wind_left), (1, 5))
        throw(w, 4)
        self.assertEqual((w.wind, w.wind_left), (1, 1))
        throw(w, 1)
        self.assertEqual((w.wind, w.wind_left), (1, 0))
        while not w.ready:
            self.assertEqual(w.wind, 1)
            evs = w.step()
        self.assertIn(("wind", -1), evs)
        self.assertEqual((w.wind, w.wind_left), (-1, 5))
        throw(w, 5)
        while not w.ready:
            w.step()
        self.assertEqual(w.wind, 1)

    def test_pushes_falling_crop(self):
        for way in (1, -1):
            w = world("wind")
            if way < 0:
                w._turn_wind()
            w.drop(130)
            run(w, 0.5)
            self.assertGreater((w.balls()[0][1] - 130) * way, 10)


class TwinTest(unittest.TestCase):
    def test_drops_two_side_by_side(self):
        w = world("twin")
        self.assertEqual((len(w.now), len(w.next)), (2, 2))
        w.now = (0, 4)
        self.assertEqual(w.pieces(130), [(0, 130 - 35 + 9), (4, 130 + 35 - 26)])
        w.drop(130)
        self.assertEqual(w.drops, 2)
        (_, ax, ay, _, ar, _), (_, bx, by, _, br, _) = w.balls()
        self.assertAlmostEqual(bx - ax, ar + br)
        self.assertEqual((ay + ar, by + br), (-4, -4))         # 아래 끝을 맞춤
        run(w, 1.19)
        self.assertFalse(w.ready)
        run(w, 0.02)
        self.assertTrue(w.ready)

    def test_stays_inside_at_walls(self):
        for now in ((0, 4), (4, 0), (4, 4)):
            for x in (-99, 999):
                w = world("twin")
                w.now = now
                for kind, cx in w.pieces(x):
                    self.assertTrue(B.RADII[kind] - 1e-9 <= cx <= w.width - B.RADII[kind] + 1e-9, (now, x, cx))

    def test_same_pair_merges_in_the_air(self):
        for kind in range(B.DROP_KINDS):
            for x in (-99, 77.3, 130, 999):
                w = world("twin")
                w.now = (kind, kind)
                w.drop(x)
                run(w, 0.05)
                self.assertEqual([b[5] for b in w.balls()], [kind + 1], (kind, x))

    def test_pairs_can_be_same(self):
        w = world("twin")
        got = [w.draw() for _ in range(200)]
        self.assertTrue(any(a == b for a, b in got) and any(a != b for a, b in got))


class ValleyTest(unittest.TestCase):
    def test_merged_crop_is_on_the_slope(self):
        """비탈에서 합쳐 생긴 큰 작물이 비탈에 묻히지 않음"""
        w = world("valley")
        y = w.space.floor(60, B.RADII[7])
        w.put(7, 48, y)
        w.put(7, 100, w.space.floor(100, B.RADII[7]) - 60)
        for _ in range(600):
            w.step()
            for _, x, y, _, r, _ in w.balls():
                self.assertLessEqual(y, w.space.floor(x, r) + 5)
        self.assertEqual([b[5] for b in w.balls()], [8])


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
        for rid in B.RULES:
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
