"""단어 소나기 화면 규칙(view/word_rain.py): 날씨, 모 자리·쓰러질 모, 그림 번호, 날씨 섞기."""
import unittest

from ssalmeok.core.arcade.word_rain import HP
from ssalmeok.ui.theme.consts import ARCADE_W
from ssalmeok.view import word_rain as V


class WeatherTest(unittest.TestCase):
    def test_weather_by_stage(self):
        self.assertEqual([V.weather_of(s) for s in range(1, 9)], [0, 0, 1, 1, 1, 2, 2, 2])

    def test_tables_cover_weathers(self):
        self.assertEqual(len(V.RAIN_LINES), V.WEATHERS)
        self.assertEqual(len(V.SCENE_SHADE), V.WEATHERS)

    def test_mix(self):
        self.assertEqual(V.weather_mix(1, 1, 0.0), (1, 1, 1.0))
        self.assertEqual(V.weather_mix(0, 1, V.WEATHER_FADE), (1, 1, 1.0))
        lo, hi, a = V.weather_mix(0, 1, V.WEATHER_FADE / 2)
        self.assertEqual((lo, hi), (0, 1))
        self.assertAlmostEqual(a, 0.5)


class SeedlingTest(unittest.TestCase):
    def test_one_per_hp_inside_field_left_of_frog(self):
        self.assertEqual(V.SEEDLINGS, HP)
        xs = [V.seedling_x(i) for i in range(V.SEEDLINGS)]
        self.assertGreaterEqual(xs[0] - 16, 0)
        self.assertLess(xs[-1] + 16, V.FROG_X - 24)      # 모 줄과 개구리가 겹치지 않음
        self.assertLessEqual(V.FROG_X + 24, ARCADE_W)

    def test_knock_nearest_standing(self):
        up = [True] * V.SEEDLINGS
        self.assertEqual(V.knock(up, 0), 0)
        self.assertEqual(V.knock(up, 500), V.SEEDLINGS - 1)
        self.assertEqual(V.knock(up, V.seedling_x(4) + 3), 4)
        up[4] = False
        self.assertEqual(V.knock(up, V.seedling_x(4)), 3)        # 같은 거리면 왼쪽
        self.assertIsNone(V.knock([False] * V.SEEDLINGS, 100))

    def test_frames(self):
        self.assertEqual(V.seedling_frame(0, 0.0, 0.0, True), 3)
        self.assertEqual(V.seedling_frame(0, 0.0, 0.1, False), 2)
        self.assertIn(V.seedling_frame(3, 1.2, 0.0, False), (0, 1))
        self.assertNotEqual(V.seedling_frame(0, 0.0, 0, False), V.seedling_frame(0, 0.7, 0, False))


class FrogTest(unittest.TestCase):
    def test_mood_beats_cold_beats_idle(self):
        self.assertEqual(V.frog_frame(0.0, V.FROG_CHEER, 0.3, True), V.FROG_CHEER)
        self.assertEqual(V.frog_frame(0.0, V.FROG_OOPS, 0.3, False), V.FROG_OOPS)
        self.assertEqual(V.frog_frame(0.0, V.FROG_CHEER, 0.0, True), V.FROG_COLD)
        self.assertEqual({V.frog_frame(t / 4, None, 0, False) for t in range(4)}, {0, 1})


if __name__ == "__main__":
    unittest.main()
