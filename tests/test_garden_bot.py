"""또르르 텃밭을 하는 봇(devtools/garden_bot.py): 같은 씨앗이면 같은 판, 잘 놓는 봇이 아무 데나 놓는 봇보다 높음"""
import unittest

from ssalmeok.core.arcade.garden.today import Rule
from ssalmeok.devtools.garden_bot import Bot, Strain

PLAIN = Rule("2027-01-04", "plain")


class BotTest(unittest.TestCase):
    def test_same_seed_same_game(self):
        a, b = (Bot(3, "greedy").play(PLAIN, 60) for _ in range(2))
        self.assertEqual((a.score, a.drops, a.balls()), (b.score, b.drops, b.balls()))

    def test_greedy_beats_random(self):
        got = {k: sum(Bot(s, k).play(PLAIN).score for s in range(4)) for k in ("random", "greedy")}
        self.assertGreater(got["greedy"], got["random"])

    def test_physics_does_not_strain(self):
        """큰 작물이 눌러도 멎은 작물끼리 2px 넘게 겹치거나 벽을 뚫지 않음 (무게가 넓이에 비례하던 때 5~6px 겹치던 판들)"""
        for rid, seed in (("plain", 10), ("slip", 22), ("mole", 3), ("wind", 4), ("twin", 5), ("valley", 6)):
            strain = Strain()
            Bot(seed, "random").play(Rule("2027-01-04", rid), on_step=strain)
            self.assertLessEqual(strain.deep, 2, (rid, seed))
            self.assertEqual(strain.out, 0, (rid, seed))

    def test_max_drops(self):
        self.assertEqual(Bot(1, "random").play(PLAIN, 5).drops, 5)


if __name__ == "__main__":
    unittest.main()
