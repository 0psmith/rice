"""또르르 텃밭의 물리(core/arcade/garden/physics.py): 바닥·벽, 같은 종류가 닿음, 지우기, 같은 입력이면 같은 결과"""
import random
import unittest

from ssalmeok.core.arcade.garden.physics import Space


def run(sp, steps):
    """steps 번 돌리며 닿은 쌍을 모은 집합"""
    seen = set()
    for _ in range(steps):
        got = sp.step()
        assert got == sorted(set(got))
        seen.update(got)
    return seen


class SpaceTest(unittest.TestCase):
    def test_ball_rests_on_floor(self):
        sp = Space(260, 330)
        sp.add(100, 200, 20, 0)
        run(sp, 240)
        [(_, x, y, _, r, kind)] = sp.balls()
        self.assertAlmostEqual(y, 330 - 20, delta=2)
        self.assertAlmostEqual(x, 100, delta=0.5)
        self.assertEqual((r, kind), (20, 0))

    def test_walls_hold(self):
        for gx in (400, -400):
            sp = Space(260, 330, gx=gx)
            sp.add(130, 100, 15, 0)
            for _ in range(600):
                sp.step()
                [(_, x, _, _, r, _)] = sp.balls()
                self.assertTrue(r - 2 <= x <= 260 - r + 2, (gx, x))

    def test_peg_blocks(self):
        """돌 바로 위에 떨어진 작물은 돌을 지나 바닥으로 곧장 떨어지지 않음"""
        sp = Space(260, 330, peg=(130, 240, 14))
        sp.add(130, 100, 10, 0)
        sp.add(130, 226 - 10, 10, 0)            # 돌 위에 가만히 얹은 것
        for i in range(240):
            sp.step()
            for _, x, y, _, r, _ in sp.balls():     # 부딪힌 순간은 한 스텝에 움직인 만큼(약 4px)까지 겹칠 수 있음
                self.assertGreaterEqual(((x - 130) ** 2 + (y - 240) ** 2) ** 0.5, 14 + r - (4 if i < 200 else 2))

    def test_valley_floor(self):
        """V자 바닥: 가장자리에 놓아도 가운데로 굴러가 floor() 가 말한 높이에 멎음"""
        sp = Space(270, 330, valley=45)
        self.assertEqual(Space(270, 330).floor(40, 20), 310)
        self.assertAlmostEqual(sp.floor(0, 0), 285)
        self.assertAlmostEqual(sp.floor(135, 0), 330)
        self.assertLess(sp.floor(135, 20), 310)                 # 두 비탈에 걸쳐 바닥에는 안 닿음
        sp.add(30, 100, 20, 0)
        run(sp, 2400)                                           # 하나뿐이면 그릇 속 구슬처럼 한참 오감
        [(_, x, y, _, r, _)] = sp.balls()
        self.assertAlmostEqual(x, 135, delta=8)
        self.assertAlmostEqual(y, sp.floor(x, r), delta=2)

    def test_push_changes_side_force(self):
        sp = Space(260, 330)
        sp.add(130, 100, 10, 0)
        sp.push(150)
        run(sp, 30)
        right = sp.balls()[0][1]
        self.assertGreater(right, 130)
        sp.push(-150)
        run(sp, 90)
        self.assertLess(sp.balls()[0][1], right)

    def test_kick_lifts_only_near(self):
        """튀기기: 그 자리에서 reach 안(작물 가장자리까지)만 위로, 가까울수록 세게, 옆으로 벌어짐"""
        sp = Space(260, 330)
        for x in (60, 100, 230):
            sp.add(x, 320, 10, x)
        run(sp, 60)
        sp.kick(60, 60, 400)
        run(sp, 10)
        near, mid, far = sp.balls()
        self.assertLess(near[2], mid[2])
        self.assertLess(mid[2], 318)
        self.assertGreater(mid[1], 100)
        self.assertAlmostEqual(far[2], 320, delta=1)

    def test_same_kind_contact_reported_once(self):
        sp = Space(260, 330)
        a, b = sp.add(100, 310, 20, 3), sp.add(135, 310, 20, 3)
        self.assertEqual(sp.step(), [(a, b)])

    def test_resting_contact_keeps_reporting(self):
        """닿은 채 가만히 있어도 다음 스텝에 또 알림 (한 번 놓친 쌍이 영영 안 합쳐지지 않게)"""
        sp = Space(80, 330)
        pair = (sp.add(20, 309, 21, 3), sp.add(60, 309, 21, 3))
        run(sp, 240)
        self.assertIn(pair, run(sp, 3))

    def test_different_kind_not_reported(self):
        sp = Space(260, 330)
        sp.add(100, 310, 20, 3)
        sp.add(135, 310, 20, 4)
        self.assertEqual(run(sp, 60), set())

    def test_big_crop_does_not_crush_small(self):
        """호박·수박이 구석의 작은 작물을 눌러도, 멎은 뒤 겹침과 벽 뚫림이 2px 안"""
        sp = Space(260, 330)
        for x, r, kind in ((245, 13, 1), (234, 26, 4), (180, 78, 10), (190, 66, 9), (90, 56, 8)):
            sp.add(x, -r, r, kind)
            run(sp, 120)
        run(sp, 360)
        balls = sp.balls()
        for i, (_, x, y, _, r, _) in enumerate(balls):
            self.assertTrue(r - 2 <= x <= 260 - r + 2 and y <= 330 - r + 2, (x, y, r))
            for _, bx, by, _, br, _ in balls[i + 1:]:
                self.assertLessEqual(r + br - ((x - bx) ** 2 + (y - by) ** 2) ** 0.5, 2)

    def test_removed_ball_is_gone(self):
        sp = Space(260, 330)
        a, b = sp.add(100, 310, 20, 3), sp.add(135, 310, 20, 3)
        sp.remove(a)
        self.assertEqual(run(sp, 60), set())
        self.assertEqual([x[0] for x in sp.balls()], [b])

    def test_same_input_same_result(self):
        def play():
            sp, rng = Space(260, 330, gx=50), random.Random(5)
            for _ in range(20):
                sp.add(rng.uniform(30, 230), -20, rng.choice((9, 17, 26)), rng.randrange(3))
                run(sp, 30)
            return sp.balls()
        self.assertEqual(play(), play())


if __name__ == "__main__":
    unittest.main()
