"""단어 소나기 규칙(core/arcade/word_rain.py)과 단어 목록 확인. 화면 없이 가짜 난수로 돌립니다."""
import os
import random
import tempfile
import unittest

from ssalmeok.core.arcade import word_rain as wr
from ssalmeok.core.arcade.word_rain import Drop, WordRain, load_words
from ssalmeok.paths import resource_path

WORDS = ["벼이삭", "호미", "논두렁", "참새", "수확", "허수아비", "고구마", "소나기"]
WORD_FILE = resource_path("arcade/word_rain/words_ko.txt")


class FakeRng:
    """정해 둔 값을 돌려 가며 내놓는 가짜 난수 (random.Random과 같은 쓰임새만 흉내)."""

    def __init__(self, values=(0.5,)):
        self.values = list(values)
        self.i = 0

    def random(self):
        v = self.values[self.i % len(self.values)]
        self.i += 1
        return v

    def choice(self, seq):
        return seq[int(self.random() * len(seq)) % len(seq)]


def make(words=WORDS, rng=None):
    return WordRain(list(words), rng or FakeRng())


class SubmitTest(unittest.TestCase):
    def test_submit_scores(self):
        g = make()
        g.drops = [Drop("벼이삭", 50, 100, "normal")]
        self.assertEqual(g.submit("벼이삭"), 30)  # 3글자 x 10 x 단계 1
        self.assertEqual(g.score, 30)
        self.assertEqual(g.drops, [])
        g.drops = [Drop("벼이삭", 50, 100, "gold")]
        self.assertEqual(g.submit("벼이삭"), 90)  # 황금은 3배
        # 틀린 글자 / 빈 입력은 0점이고 떨어지는 단어는 그대로
        g.drops = [Drop("호미", 10, 50, "normal")]
        self.assertEqual(g.submit("호무"), 0)
        self.assertEqual(g.submit(""), 0)
        self.assertEqual(len(g.drops), 1)
        self.assertEqual(g.score, 120)

    def test_submit_strips_spaces(self):
        g = make()
        g.drops = [Drop("호미", 10, 50, "normal")]
        self.assertEqual(g.submit("  호미 "), 20)

    def test_lowest_same_word_removed(self):
        g = make()
        a = Drop("참새", 10, 100, "normal")
        b = Drop("참새", 90, 300, "normal")
        g.drops = [a, b]
        g.submit("참새")
        self.assertEqual(g.drops, [a])
        g.drops = [b, a]  # 순서가 달라도 가장 아래(y가 큰) 쪽
        g.submit("참새")
        self.assertEqual(g.drops, [a])


class FloorTest(unittest.TestCase):
    def test_floor_hits_hp_and_over(self):
        g = make()
        g.drops = [Drop("호미", 10 * i, g.height - 1, "normal") for i in range(wr.HP)]
        hit = g.step(0.5)
        self.assertEqual(hit, ["호미"] * wr.HP)
        self.assertEqual(g.hp, 0)
        self.assertTrue(g.over)
        # 끝난 뒤에는 아무 일도 없다
        g.drops = [Drop("참새", 10, g.height - 1, "normal")]
        self.assertEqual(g.step(1.0), [])
        self.assertEqual(g.drops[0].y, g.height - 1)
        self.assertEqual(g.submit("참새"), 0)
        self.assertEqual(g.score, 0)
        self.assertEqual(len(g.drops), 1)

    def test_one_word_costs_one_hp(self):
        g = make()
        g.drops = [Drop("호미", 10, g.height - 1, "normal")]
        self.assertEqual(g.step(0.5), ["호미"])
        self.assertEqual(g.hp, wr.HP - 1)
        self.assertFalse(g.over)
        self.assertEqual(g.drops, [])


class StageTest(unittest.TestCase):
    def _fall(self, g, dt=0.5):
        probe = Drop("호미", 10, 0, "normal")
        g.drops = [probe]
        g.step(dt)
        return probe.y

    def test_stage_up(self):
        g = make()
        d1 = self._fall(g)
        for _ in range(wr.STAGE_WORDS):
            self.assertEqual(g.stage, 1)
            g.drops = [Drop("벼이삭", 50, 100, "normal")]
            self.assertEqual(g.submit("벼이삭"), 30)
        self.assertEqual(g.stage, 2)
        self.assertEqual(g.words, wr.STAGE_WORDS)
        self.assertGreater(self._fall(g), d1)
        g.drops = [Drop("벼이삭", 50, 100, "normal")]
        self.assertEqual(g.submit("벼이삭"), 60)  # 단계 2는 2배

    def test_spawn_gets_faster_with_stage(self):
        self.assertLess(wr.spawn_interval(2), wr.spawn_interval(1))
        self.assertLessEqual(wr.spawn_interval(50), wr.spawn_interval(10))
        self.assertGreater(wr.spawn_interval(50), 0)
        self.assertGreater(wr.fall_speed(3), wr.fall_speed(2))

    def test_new_words_spawn_over_time(self):
        g = make()
        self.assertEqual(g.drops, [])
        g.step(wr.FIRST_SPAWN + 0.01)
        self.assertEqual(len(g.drops), 1)
        d = g.drops[0]
        self.assertIn(d.word, WORDS)
        self.assertIn(d.kind, ("normal", "gold", "ice"))
        self.assertGreaterEqual(d.x, 0)
        self.assertLessEqual(d.x, g.width)


class IceTest(unittest.TestCase):
    def _fall(self, g, dt=0.1):
        probe = Drop("호미", 10, 0, "normal")
        g.drops = [probe]
        g.step(dt)
        return probe.y

    def test_ice_slows(self):
        g = make()
        normal = self._fall(g)
        g.drops = [Drop("참새", 10, 100, "ice")]
        self.assertEqual(g.submit("참새"), 20)
        slowed = self._fall(g)
        self.assertLess(slowed, normal)
        self.assertGreater(slowed, 0)
        # 5초가 지나면 원래대로
        g.drops = []
        for _ in range(int(wr.ICE_SECONDS / 0.5)):
            g.drops = []
            g.step(0.5)
        self.assertEqual(g.ice_left, 0)
        self.assertAlmostEqual(self._fall(g), normal)

    def test_ice_partial_step(self):
        # 얼음이 끝나는 순간을 걸친 한 걸음은 느린 만큼 + 보통 만큼
        g = make()
        g.ice_left = 0.05
        probe = Drop("호미", 10, 0, "normal")
        g.drops = [probe]
        g.step(0.1)
        v = wr.fall_speed(1)
        self.assertAlmostEqual(probe.y, v * (0.05 * wr.ICE_FACTOR + 0.05))


class RulesMatchServerTest(unittest.TestCase):
    def test_counts_match_server_rule(self):
        rng = random.Random(7)
        g = WordRain(list(WORDS), rng)
        dt = 0.1
        for _ in range(200000):
            if g.over:
                break
            if g.drops and rng.random() < 0.05:  # 서툰 타자: 가끔 가장 아래 단어를 침
                g.submit(max(g.drops, key=lambda d: d.y).word)
            else:
                g.step(dt)
            self.assertLessEqual(g.score, g.letters * 10 * g.stage * wr.GOLD_MULT)
            self.assertEqual(g.stage, 1 + g.words // wr.STAGE_WORDS)
        self.assertTrue(g.over, "판은 결국 끝나야 합니다")
        c = g.counts()
        self.assertEqual(c, {"words": g.words, "letters": g.letters, "stage": g.stage})
        self.assertLessEqual(g.score, c["letters"] * 10 * c["stage"] * wr.GOLD_MULT)
        self.assertLessEqual(c["stage"], 1 + c["words"] // wr.STAGE_WORDS)

    def test_constants(self):
        self.assertEqual(wr.HP, 10)
        self.assertEqual(wr.STAGE_WORDS, 15)
        self.assertEqual(wr.ICE_SECONDS, 5)
        self.assertEqual(wr.GOLD_MULT, 3)

    def test_needs_words(self):
        with self.assertRaises(ValueError):
            WordRain([], FakeRng())


class WordFileTest(unittest.TestCase):
    def test_load_words_filters(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "w.txt")
            with open(p, "w", encoding="utf-8", newline="\n") as f:
                f.write("# 주석\n\n벼\n논두렁\n  호미  \n일이삼사오육칠\n참새\n")
            self.assertEqual(load_words(p), ["논두렁", "호미", "참새"])

    def test_word_file(self):
        words = load_words(WORD_FILE)
        self.assertGreaterEqual(len(words), 400)
        self.assertEqual(len(set(words)), len(words), "중복 단어가 있습니다")
        for w in words:
            self.assertTrue(2 <= len(w) <= 6, w)
            self.assertTrue(all("가" <= c <= "힣" for c in w), w)  # 한글 음절만
        # 파일 쪽 점검: 거른 것 없이 그대로여야 한다 (2~6글자 밖 줄이 섞여 있지 않음)
        with open(WORD_FILE, "rb") as f:
            raw = f.read()
        self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), "BOM 없이 저장해야 합니다")
        # 줄바꿈은 LF/CRLF 어느 쪽이든 됨 (Windows 의 GitHub 자동 빌드는 받아 올 때 CRLF 로 바꿈, load_words 는 둘 다 읽음)
        lines = [ln for ln in raw.decode("utf-8").splitlines() if ln and not ln.startswith("#")]
        self.assertEqual(lines, words)


if __name__ == "__main__":
    unittest.main()
