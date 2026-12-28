"""또르르 텃밭의 숫자표, 날짜마다의 텃밭(today), 점수 확인(check: 서버와 같은 표본 garden_checks.json)"""
import collections
import datetime
import json
import unittest
from pathlib import Path

from ssalmeok.core.arcade import garden
from ssalmeok.core.arcade.garden import today as T
from ssalmeok.core.arcade.garden.today import today
from ssalmeok.core.arcade.seed import rotation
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
                                      "mole", "wind", "valley"}, rid)
            self.assertEqual(len(r["weights"]), B.DROP_KINDS, rid)
            self.assertGreater(r["width"], 2 * B.RADII[-1], rid)        # 호박도 들어가는 폭
            self.assertLessEqual(r["width"], 270, rid)                  # 더 넓으면 왼쪽 나무 틀이 화면 밖으로 나감

    def test_ids_are_fixed(self):
        """밭의 수와 순서는 날짜마다의 텃밭을 정하므로 게시한 뒤 바꾸지 않음"""
        self.assertEqual(B.RULE_IDS, ("plain", "tilt", "slip", "bounce", "chestnut", "narrow", "stone"))
        self.assertEqual(B.NEW_IDS, ("mole", "wind", "valley"))
        self.assertEqual(datetime.date.fromisoformat(B.NEW_FROM).weekday(), 0)      # 순위 주간의 첫날(월요일)


class TodayTest(unittest.TestCase):
    @staticmethod
    def weeks(n):
        """NEW_FROM 부터 n주: 주마다 일곱 날의 밭"""
        ids = [today(d).id for d in days(B.NEW_FROM, 7 * n)]
        return [ids[i:i + 7] for i in range(0, 7 * n, 7)]

    def test_days_before_new_fields_unchanged(self):
        """NEW_FROM 전날까지는 처음 게시한 식 그대로: 순위 주간(월~일)마다 옛 일곱 밭이 한 번씩"""
        first = datetime.date.fromisoformat(B.NEW_FROM)
        for i in range(1, 700):
            d = first - datetime.timedelta(i)
            self.assertEqual(today(d.isoformat()).id, rotation(B.RULE_IDS, d.toordinal() - 1, "garden"), d)
        for w in range(1, 100):
            monday = (first - datetime.timedelta(7 * w)).isoformat()
            self.assertEqual({today(d).id for d in days(monday, 7)}, set(B.RULE_IDS), monday)

    def test_new_weeks(self):
        """NEW_FROM 부터는 한 주에 보통 밭 한 번과 나머지 아홉 중 여섯. 한 주 빠진 밭은 다음 주에 꼭 나오고, 고르게 나옴"""
        weeks = self.weeks(520)
        others = set(B.RULE_IDS[1:] + B.NEW_IDS)
        for w, ids in enumerate(weeks):
            self.assertEqual((len(set(ids)), ids.count("plain")), (7, 1), w)
        for a, b in zip(weeks, weeks[1:]):
            self.assertEqual(others - set(a) - set(b), set())
        got = collections.Counter(i for ids in weeks for i in ids)
        self.assertLessEqual(max(got[r] for r in others) - min(got[r] for r in others), 1)
        self.assertEqual(set(B.NEW_IDS) - set(weeks[0]), set())         # 첫 주에 새 밭이 모두 나옴

    def test_order_of_asking_does_not_matter(self):
        """먼 날을 먼저 물어도 같은 답"""
        want = [today(d).id for d in days(B.NEW_FROM, 70)]
        T._made.clear()
        T._weeks = T._new_weeks()
        self.assertEqual([today(d).id for d in reversed(days(B.NEW_FROM, 70))], want[::-1])

    def test_no_same_rule_two_days_in_a_row(self):
        ids = [today(d).id for d in days("2026-12-23", 3000)]
        self.assertFalse([i for i in range(1, 3000) if ids[i] == ids[i - 1]])

    def test_pinned_days(self):
        """날짜마다의 텃밭은 게시한 뒤 바뀌면 안 됨"""
        self.assertEqual([today(d).id for d in days("2027-01-04", 7)], PINNED)
        self.assertEqual([today(d).id for d in days(B.NEW_FROM, 14)], PINNED_NEW)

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
PINNED_NEW = ["plain", "wind", "tilt", "mole", "bounce", "valley", "narrow",             # B.NEW_FROM 부터 두 주
              "wind", "stone", "chestnut", "narrow", "slip", "plain", "mole"]


if __name__ == "__main__":
    unittest.main()
