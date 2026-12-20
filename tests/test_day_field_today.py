"""낮의 들판 지키기: 오늘의 들판(날짜 -> 맵·규칙·보스·많이 나오는 적), 점수 확인"""
import datetime
import json
import pathlib
import unittest

from ssalmeok.core.arcade.day_field import COUNT_KEYS, check
from ssalmeok.core.arcade.day_field.today import today
from ssalmeok.core.balance import day_field as B

CASES = json.loads((pathlib.Path(__file__).parent / "day_field_checks.json").read_text(encoding="utf-8"))


def days(n, start="2026-12-20"):
    d = datetime.date.fromisoformat(start)
    return [(d + datetime.timedelta(days=i)).isoformat() for i in range(n)]


class TodayTest(unittest.TestCase):
    def test_same_day_same_field(self):
        self.assertEqual(today("2026-12-20"), today("2026-12-20"))
        self.assertNotEqual(today("2026-12-20"), today("2026-12-21"))

    def test_pinned_days(self):
        """날짜마다의 들판은 게시한 뒤 바뀌면 안 됨 (앱마다 다른 들판이 됨). 일부러 바꿀 때만 고침"""
        got = {d: (f.map_id, f.rule_id, f.mid_boss, f.boss, f.hot) for d in PINNED for f in [today(d)]}
        self.assertEqual(got, PINNED)

    def test_no_repeat_two_days_in_a_row(self):
        fields = [today(d) for d in days(400)]
        for a, b in zip(fields, fields[1:]):
            self.assertNotEqual(a.map_id, b.map_id, b.day)
            self.assertNotEqual(a.rule_id, b.rule_id, b.day)
            self.assertNotEqual(a.boss, b.boss, b.day)

    def test_each_block_covers_all(self):
        start = datetime.date(2027, 1, 1).toordinal()
        for size, key, all_ids in ((5, lambda f: f.map_id, B.MAP_IDS), (6, lambda f: f.rule_id, tuple(B.RULES)),
                                   (3, lambda f: f.boss, B.BOSS_IDS)):
            first = start - start % size
            for block in range(40):
                got = [key(today(datetime.date.fromordinal(first + block * size + i).isoformat())) for i in range(size)]
                self.assertEqual(sorted(got), sorted(all_ids))

    def test_mid_boss_differs_from_boss(self):
        for d in days(400):
            f = today(d)
            self.assertNotEqual(f.mid_boss, f.boss, d)
            self.assertIn(f.mid_boss, B.BOSS_IDS)

    def test_hot_two_distinct_enemies(self):
        for d in days(400):
            hot = today(d).hot
            self.assertEqual(len(hot), 2)
            self.assertNotEqual(hot[0], hot[1])
            self.assertTrue(all(h in B.ENEMIES for h in hot))

    def test_rule_mult_in_range(self):
        for rule_id, rule in B.RULES.items():
            self.assertLessEqual(1.0, rule["mult"], rule_id)
            self.assertLessEqual(rule["mult"], B.CHECK_RULE_MULT, rule_id)
        f = today("2026-12-20")
        self.assertEqual(f.mult, B.RULES[f.rule_id]["mult"])
        self.assertIs(f.rule, B.RULES[f.rule_id])

    def test_table_order(self):
        self.assertEqual(tuple(B.RULES), ("sunny", "harvest", "shower", "windy", "market", "heat"))
        self.assertEqual(tuple(B.ENEMIES), ("aphid", "hopper", "caterpillar", "mouse", "crow", "boar"))

    def test_bad_day_still_gives_a_field(self):
        self.assertEqual(today("이상한 날").day, "1970-01-01")
        self.assertEqual(today(None), today("1970-01-01"))


class CheckTest(unittest.TestCase):
    """서버 private.arcade_check_day_field 와 같은 표본 (supabase/tests 의 pgTAP 도 이 값들을 씀)"""

    def test_count_keys(self):
        self.assertEqual(COUNT_KEYS, ("alive", "kills", "elites", "bosses", "clear", "hp"))

    def test_cases(self):
        for c in CASES:
            with self.subTest(c["name"]):
                self.assertEqual(check(c["score"], c["counts"], c["seconds"], c["cfg"]), c["want"])

    def test_same_samples_as_server(self):
        """서버 시험(pgTAP)이 같은 표본을 씀: 한쪽만 고치면 앱과 서버의 식이 달라져도 모름"""
        root = pathlib.Path(__file__).parent.parent
        sql = next((root / "supabase" / "tests").glob("*_arcade_day_field.test.sql")).read_text(encoding="utf-8")
        for c in CASES:
            want = "null" if c["want"] is None else f"'{c['want']}'"
            line = (f"select is(private.arcade_check_day_field({c['score']}, '{json.dumps(c['counts'], ensure_ascii=False)}', {c['seconds']}, "
                    f"'{json.dumps(c['cfg'])}'), {want}, '{c['name']}');")
            self.assertIn(line, sql, c["name"])

    def test_check_bounds_cover_the_table(self):
        """CHECK_* 가 숫자표의 점수를 덮음: 적 처치 점수·정예 추가 점수·보스 점수·규칙 배율을 올리면 여기서 걸림"""
        top = max(e["points"] for e in B.ENEMIES.values())
        self.assertLessEqual(top, B.CHECK_KILL_POINTS)
        self.assertLessEqual((B.ELITE_SCORE - 1) * top, B.CHECK_ELITE_EXTRA)
        for rule_id, rule in B.RULES.items():
            self.assertLessEqual(rule["mult"], B.CHECK_RULE_MULT, rule_id)

    def test_server_formula_uses_the_table(self):
        """서버 private.arcade_check_day_field 의 숫자가 숫자표(B)와 같음 (한쪽만 고치면 걸림)"""
        root = pathlib.Path(__file__).parent.parent
        sql = (root / "supabase" / "migrations" / "20270101000092_arcade_day_field.sql").read_text(encoding="utf-8")
        start = sql.index("create function private.arcade_check_day_field")
        body = " ".join(sql[start:sql.index("$$;", start)].split())
        for part in (f"coalesce((p_cfg ->> 'swarm_kps')::numeric, {B.KPS_DEFAULT:g})",
                     "greatest(coalesce(p_seconds, 0), 0) + 10",
                     f"alive > {B.FIELD_SECONDS} or alive > secs",
                     f"(clr = 1 and alive <> {B.FIELD_SECONDS})",
                     f"when alive >= {B.MID_BOSS_AT} then 1",
                     f"when alive >= {B.BOSS_AT} then 1",
                     f"p_score > {B.CHECK_RULE_MULT:g} * ({B.ALIVE_POINTS} * alive + {B.CHECK_KILL_POINTS} * kills"
                     f" + {B.CHECK_ELITE_EXTRA} * elites + {B.BOSS_SCORE} * bosses + clr * ({B.CLEAR_BONUS} + {B.HP_POINTS} * hp))"):
            self.assertIn(part, body)
        self.assertEqual((B.FIELD_SECONDS, B.MID_BOSS_AT, B.BOSS_AT, B.ALIVE_POINTS, B.BOSS_SCORE, B.CLEAR_BONUS,
                          B.HP_POINTS, B.CHECK_RULE_MULT, B.CHECK_KILL_POINTS, B.CHECK_ELITE_EXTRA),
                         (600, 300, 540, 10, 1000, 5000, 30, 1.2, 5, 20))

    def test_cases_cover_every_answer(self):
        self.assertEqual({c["want"] for c in CASES}, {None, "counts", "alive", "kills", "score"})


PINNED = {
    "2026-12-20": ("sunflower", "heat", "crow_king", "beetle", ("boar", "hopper")),
    "2027-01-01": ("orchard", "sunny", "toad", "beetle", ("crow", "caterpillar")),
    "2027-06-30": ("orchard", "market", "toad", "crow_king", ("caterpillar", "boar")),
}

if __name__ == "__main__":
    unittest.main()
