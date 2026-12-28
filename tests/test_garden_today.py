"""또르르 텃밭의 숫자표, 날짜마다의 텃밭(today), 점수 확인(check: 서버와 같은 표본 garden_checks.json)"""
import datetime
import json
import unittest
from pathlib import Path

from ssalmeok.core.arcade import garden
from ssalmeok.core.arcade.garden.today import today
from ssalmeok.core.balance import garden as B


def days(start, n):
    d = datetime.date.fromisoformat(start)
    return [(d + datetime.timedelta(i)).isoformat() for i in range(n)]


class NumbersTest(unittest.TestCase):
    def test_points(self):
        self.assertEqual(B.POINTS, (10, 30, 60, 100, 150, 210, 280, 360, 450, 550, 660))

    def test_crops(self):
        self.assertEqual(B.CROPS, ("블루베리", "밤", "딸기", "귤", "감", "사과", "배", "참외", "복숭아", "수박", "호박"))
        self.assertEqual(len(B.RADII), 11)
        self.assertEqual(list(B.RADII), sorted(set(B.RADII)))

    def test_rules_are_complete(self):
        self.assertEqual(tuple(B.RULES), B.RULE_IDS + B.NEW_IDS)
        for rid, r in B.RULES.items():
            self.assertEqual(set(r), {"name", "desc", "gx", "friction", "elasticity", "weights", "width", "peg",
                                      "mole", "wind", "twin", "valley"}, rid)
            self.assertEqual(len(r["weights"]), B.DROP_KINDS, rid)
            self.assertGreater(r["width"], 2 * B.RADII[-1], rid)        # 호박도 들어가는 폭
            self.assertLessEqual(r["width"], 270, rid)                  # 더 넓으면 왼쪽 나무 틀이 화면 밖으로 나감

    def test_new_fields_not_dated_yet(self):
        """새 밭은 아직 날짜에 나오지 않음 (디버그 창에서만 고름)"""
        self.assertEqual(B.NEW_IDS, ("mole", "wind", "twin", "valley"))
        self.assertFalse({today(d).id for d in days("2026-12-23", 800)} & set(B.NEW_IDS))


class TodayTest(unittest.TestCase):
    def test_every_week_has_all_rules(self):
        """순위 주간(월~일)마다 일곱 규칙이 한 번씩"""
        for w in range(200):
            monday = (datetime.date(2027, 1, 4) + datetime.timedelta(7 * w)).isoformat()
            self.assertEqual({today(d).id for d in days(monday, 7)}, set(B.RULE_IDS), monday)

    def test_no_same_rule_two_days_in_a_row(self):
        ids = [today(d).id for d in days("2026-12-23", 400)]
        self.assertFalse([i for i in range(1, 400) if ids[i] == ids[i - 1]])

    def test_pinned_days(self):
        """날짜마다의 텃밭은 게시한 뒤 바뀌면 안 됨"""
        self.assertEqual([today(d).id for d in days("2027-01-04", 7)], PINNED)

    def test_bad_day_falls_back(self):
        for bad in (None, "", "내일", "2027-13-01"):
            self.assertEqual(today(bad), today("1970-01-01"))


class CheckTest(unittest.TestCase):
    def test_check_samples(self):
        rows = json.loads((Path(__file__).parent / "garden_checks.json").read_text(encoding="utf-8"))
        self.assertGreater(len(rows), 20)
        for r in rows:
            with self.subTest(r["name"]):
                self.assertEqual(garden.check(r["score"], r["counts"], r["seconds"], r["cfg"]), r["want"])

    def test_same_samples_in_pgtap(self):
        """서버 시험(pgTAP)이 같은 표본을 같은 답으로 확인함"""
        sql = (Path(__file__).parents[1] / "supabase" / "tests" / "41_arcade_garden.test.sql").read_text(encoding="utf-8")
        for r in json.loads((Path(__file__).parent / "garden_checks.json").read_text(encoding="utf-8")):
            want = "null" if r["want"] is None else f"'{r['want']}'"
            counts, cfg = json.dumps(r["counts"], ensure_ascii=False), json.dumps(r["cfg"])
            self.assertIn(f"select is(private.arcade_check_garden({r['score']}, '{counts}', {r['seconds']}, '{cfg}'), {want}, "
                          f"'{r['name']}');", sql, r["name"])

    def test_same_points_on_server(self):
        sql = (Path(__file__).parents[1] / "supabase" / "migrations" / "20270101000094_arcade_garden.sql").read_text(encoding="utf-8")
        self.assertIn(f"array[{', '.join(map(str, B.POINTS))}]", sql)
        self.assertIn(f"i <= {B.DROP_KINDS} then", sql)

    def test_count_keys(self):
        self.assertEqual(garden.COUNT_KEYS, ("drops",) + tuple(f"m{k}" for k in range(1, 12)))

    def test_not_a_dict(self):
        self.assertEqual(garden.check(0, None, 10, {"max_dps": 2}), "counts")


PINNED = ["plain", "slip", "narrow", "tilt", "chestnut", "bounce", "stone"]      # 2027-01-04(월) ~ 01-10(일)


if __name__ == "__main__":
    unittest.main()
