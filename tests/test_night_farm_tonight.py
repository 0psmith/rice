"""밤의 농장 지키기: 오늘의 밤(날짜 -> 맵·규칙·보스·웨이브), 강화 후보, 점수 확인"""
import datetime
import json
import pathlib
import unittest

from ssalmeok.core.arcade.night_farm import check
from ssalmeok.core.arcade.night_farm.tonight import tonight
from ssalmeok.core.arcade.night_farm.upgrades import UPGRADES, offer
from ssalmeok.core.arcade.night_farm.waves import wave_queue
from ssalmeok.core.balance import night_farm as B

CASES = json.loads((pathlib.Path(__file__).parent / "night_farm_checks.json").read_text(encoding="utf-8"))


def days(n, start="2026-12-17"):
    d = datetime.date.fromisoformat(start)
    return [(d + datetime.timedelta(days=i)).isoformat() for i in range(n)]


class TonightTest(unittest.TestCase):
    def test_same_day_same_night(self):
        self.assertEqual(tonight("2026-12-17"), tonight("2026-12-17"))
        self.assertNotEqual(tonight("2026-12-17"), tonight("2026-12-18"))

    def test_pinned_days(self):
        """날짜마다의 밤은 게시한 뒤 바뀌면 안 됨 (앱마다 다른 밤이 됨). 일부러 바꿀 때만 고침"""
        got = {d: (n.map_id, n.rule_id, n.bosses, n.waves[:5]) for d in ("2026-12-17", "2027-01-01", "2027-06-30")
               for n in [tonight(d)]}
        self.assertEqual(got, PINNED)

    def test_never_the_same_two_days_in_a_row(self):
        nights = [tonight(d) for d in days(400)]
        for a, b in zip(nights, nights[1:]):
            self.assertNotEqual(a.map_id, b.map_id, b.day)
            self.assertNotEqual(a.rule_id, b.rule_id, b.day)
            self.assertNotEqual(a.bosses[0], b.bosses[0], b.day)

    def test_each_block_has_everything_once(self):
        start = datetime.date(2027, 1, 1).toordinal()
        for size, key, all_ids in ((5, lambda n: n.map_id, B.MAP_IDS), (6, lambda n: n.rule_id, tuple(B.RULES)),
                                   (3, lambda n: n.bosses[0], tuple(B.BOSSES))):
            first = start - start % size
            for block in range(40):
                got = [key(tonight(datetime.date.fromordinal(first + block * size + i).isoformat())) for i in range(size)]
                self.assertEqual(sorted(got), sorted(all_ids))

    def test_bosses(self):
        for d in days(60):
            b = tonight(d).bosses
            self.assertEqual(len(b), 4)
            self.assertEqual(sorted(b[:3]), sorted(B.BOSSES))
            self.assertEqual(b[3], b[0])

    def test_wave_kinds(self):
        for d in days(60):
            w = tonight(d).waves
            self.assertEqual(len(w), B.LAST_WAVE)
            self.assertEqual(w[0], "normal")
            for i in range(0, B.LAST_WAVE, 5):
                self.assertEqual(w[i + 4], "boss")
                self.assertEqual(len(set(w[i:i + 4])), 4)
                self.assertNotIn("boss", w[i:i + 4])

    def test_bad_day_still_gives_a_night(self):
        self.assertEqual(tonight("이상한 날").day, tonight("1970-01-01").day)


class QueueTest(unittest.TestCase):
    def test_queue_is_fixed_and_unlocked(self):
        for d in days(30):
            night = tonight(d)
            for n in range(1, B.LAST_WAVE + 1):
                q = wave_queue(night, n)
                self.assertEqual(q, wave_queue(night, n))
                self.assertTrue(3 <= len(q) <= 100, (d, n, len(q)))
                for kind, elite in q:
                    if kind in B.BOSSES:
                        self.assertEqual(n % 5, 0)
                        self.assertFalse(elite)
                    else:
                        self.assertLessEqual(B.ENEMIES[kind]["from"], n)
                        self.assertFalse(elite and n < B.ELITE_FROM)

    def test_boss_wave_starts_with_the_boss(self):
        night = tonight("2026-12-17")
        for i, n in enumerate((5, 10, 15, 20)):
            self.assertEqual(wave_queue(night, n)[0], (night.bosses[i], False))

    def test_elite_rule_has_more_elites(self):
        def elites(rule):
            return sum(e for d in days(120) if tonight(d).rule_id == rule for n in range(1, 21) for _, e in wave_queue(tonight(d), n))
        self.assertGreater(elites("elites"), elites("calm") * 1.8)


class OfferTest(unittest.TestCase):
    def test_table(self):
        self.assertEqual(len(UPGRADES), 12)
        self.assertEqual(sum(u["max"] for u in UPGRADES.values()), 31)

    def test_same_history_same_offer(self):
        night = tonight("2026-12-17")
        self.assertEqual(offer(night, 1, {}), offer(night, 1, {}))
        self.assertEqual(len(set(offer(night, 1, {}))), 3)

    def test_always_three_for_every_pick(self):
        for d in days(20):
            night, owned = tonight(d), {}
            for n in range(1, B.LAST_WAVE):
                got = offer(night, n, owned)
                self.assertEqual(len(got), 3, (d, n))
                for uid in got:
                    self.assertLess(owned.get(uid, 0), UPGRADES[uid]["max"])
                owned[got[0]] = owned.get(got[0], 0) + 1


class CheckTest(unittest.TestCase):
    """서버 private.arcade_check_night_farm 과 같은 표본 (supabase/tests 의 pgTAP 도 이 값들을 씀)"""

    def test_same_samples_as_server(self):
        """서버 시험(pgTAP)이 같은 표본을 씀: 한쪽만 고치면 앱과 서버의 식이 달라져도 모름"""
        root = pathlib.Path(__file__).parent.parent
        sql = next((root / "supabase" / "tests").glob("*_arcade_night_farm.test.sql")).read_text(encoding="utf-8")
        for c in CASES:
            want = "null" if c["want"] is None else f"'{c['want']}'"
            line = (f"select is(private.arcade_check_night_farm({c['score']}, '{json.dumps(c['counts'], ensure_ascii=False)}', {c['seconds']}, "
                    f"'{json.dumps({'max_kps': c.get('max_kps', 8)})}'), {want}, '{c['name']}');")
            self.assertIn(line, sql, c["name"])

    def test_cases(self):
        for c in CASES:
            with self.subTest(c["name"]):
                self.assertEqual(check(c["score"], c["counts"], c["seconds"], {"max_kps": c.get("max_kps", 8)}), c["want"])


PINNED = {
    "2026-12-17": ("barn", "fog", ("combine", "queen", "pumpkin", "combine"), ("normal", "swarm", "elite", "supply", "boss")),
    "2027-01-01": ("orchard", "elites", ("combine", "pumpkin", "queen", "combine"), ("normal", "siege", "supply", "elite", "boss")),
    "2027-06-30": ("green", "rain", ("pumpkin", "combine", "queen", "pumpkin"), ("normal", "elite", "supply", "swarm", "boss")),
}

if __name__ == "__main__":
    unittest.main()
