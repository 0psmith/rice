"""농장 데이터(new_farm / clean_farm)와 숫자 표시(fmt) 테스트.
실행:  uv run python -m unittest discover tests"""
import json
import unittest

from ssalmeok.core.farm import clean_farm, new_farm
from ssalmeok.core.fmt import fmt


def rich_farm():
    """가진 게 많은 멀쩡한 농장 (모든 항목에 기본값이 아닌 값)"""
    f = new_farm()
    f.update({"coins": 5_000_000, "auto": True, "gems": 300, "exp": 2_000_000,
              "skins": ["green", "blue", "study"], "skin": "study", "effects": ["rain", "snow"],
              "fonts": ["default", "gaegu"], "font": "gaegu",
              "animals": {"cat": 3, "dog": 1, "fox": 2}, "animal_slots": 5, "animal_on": ["cat", "fox"],
              "walk_slots": 2, "walk_on": ["dog"]})
    f["crops"] = [{"id": "데이지", "level": 20, "stage": 3, "progress": 0.0},
                  {"id": "쌀", "level": 4, "stage": 1, "progress": 12.0},
                  {"id": "호두", "level": 1, "stage": 2, "progress": 7.5}]
    f["field"] = ["데이지", "쌀", "호두"]      # 밭 (이슈 #217): 가진 작물 모두 (농장 순서 그대로)
    return f


class CleanFarmTest(unittest.TestCase):
    def test_new_farm_is_clean(self):
        self.assertEqual(clean_farm(new_farm()), new_farm())

    def test_round_trip_is_identity(self):
        f = rich_farm()
        self.assertEqual(clean_farm(json.loads(json.dumps(f))), f)

    def test_covers_every_key(self):
        """new_farm 과 clean_farm 이 같은 항목을 다룸 (CLAUDE.md: 항목을 추가하면 둘 다 고침)"""
        self.assertEqual(set(clean_farm(rich_farm())), set(new_farm()))

    def test_not_a_farm(self):
        for bad in (None, [], "x"):
            self.assertEqual(clean_farm(bad), new_farm(), bad)
        old = {k: v for k, v in new_farm().items() if k != "table"}   # 표 판 번호가 없는 dict 는 예전(v1) 기록: 번호도 없게 둠
        for bad in ({}, {"crops": None}):
            self.assertEqual(clean_farm(bad), old, bad)

    def test_crops_cleanup(self):
        f = new_farm()
        f["crops"] = [{"id": "없는 작물", "level": 1}, {"id": "쌀", "level": 99, "stage": 3, "progress": 5},
                      {"id": "쌀", "level": 2}, {"id": "호두", "level": 0, "stage": -1, "progress": -3}]
        c = clean_farm(f)
        self.assertEqual(c["crops"], [
            {"id": "없는 작물", "level": 1, "stage": 0, "progress": 0.0},  # 표에 없는 작물도 지우지 않음 (서버 콘텐츠)
            {"id": "쌀", "level": 20, "stage": 3, "progress": 0.0},       # 최고 레벨로, 다 자랐으면 진행 0
            {"id": "호두", "level": 1, "stage": 0, "progress": 0.0},
            {"id": "데이지", "level": 1, "stage": 0, "progress": 0.0},    # 빠진 기본 작물은 뒤에 채움
        ])

    def test_ids_and_lists_cleanup(self):
        f = rich_farm()
        f.update({"skins": ["blue", "Nope!", "blue"], "skin": "pink", "fonts": ["gaegu", "nope"], "font": "nope",
                  "effects": ["rain", "nope", "rain", "비 효과"], "animals": {"cat": 2, "dog": 0},
                  "animal_slots": 1, "animal_on": ["cat", "dog", "cat"], "walk_slots": 99, "walk_on": ["cat", "fox"]})
        c = clean_farm(f)
        self.assertEqual(c["skins"], ["green", "blue"])         # id 모양이 아닌 것은 뺌
        self.assertEqual(c["skin"], "green")                    # 가지지 않은 스킨은 고를 수 없음
        self.assertEqual(c["fonts"], ["default", "gaegu", "nope"])   # 표에 없어도 id 모양이면 남김 (서버 콘텐츠)
        self.assertEqual(c["font"], "nope")                     # 가진 것이면 고른 것도 그대로 (화면만 기본 글꼴)
        self.assertEqual(c["effects"], ["rain", "nope"])
        self.assertEqual(c["animals"], {"cat": 2})
        self.assertEqual((c["animal_slots"], c["animal_on"]), (3, ["cat"]))
        self.assertEqual((c["walk_slots"], c["walk_on"]), (10, ["cat"]))

    def test_old_file_without_new_keys(self):
        """예전 저장 파일(글꼴·효과·동물·경험치 항목 없음)도 읽힘"""
        old = {"coins": 77, "crops": [{"id": "데이지", "level": 3, "stage": 1, "progress": 4}], "auto": False,
               "skins": ["green"], "skin": "green"}
        c = clean_farm(old)
        self.assertEqual(c["coins"], 77)
        self.assertEqual(c["exp"], 0)
        self.assertEqual(c["fonts"], ["default"])
        self.assertEqual(c["animals"], {})
        self.assertEqual([st["id"] for st in c["crops"]], ["데이지"])     # 빠진 기본 작물만 채움 (v2: 데이지뿐)
        self.assertNotIn("table", c)                                      # 예전 기록: 옮기기 전 (fit_table 이 옮김)


class FieldDefenseTest(unittest.TestCase):
    """C2: 항목 하나가 이상해도 그 항목만 기본값이 되고 나머지(코인·보석·동물·스킨)는 남음"""
    def clean(self, mutate):
        d = json.loads(json.dumps(rich_farm()))
        mutate(d)
        return clean_farm(d)

    def assert_rest_kept(self, c, *changed):
        good = rich_farm()
        for k in good:
            if k not in changed:
                self.assertEqual(c[k], good[k], k)

    def test_bad_crop_entry_only_drops_that_crop(self):
        c = self.clean(lambda d: d["crops"].extend(["x", None, {"id": ["list"]}]))
        self.assert_rest_kept(c)

    def test_bad_crop_field(self):
        def mut(d):
            d["crops"][1]["stage"] = "two"
            d["crops"][2]["progress"] = float("nan")
            d["crops"][2]["level"] = -4
        c = self.clean(mut)
        self.assertEqual(c["crops"][1], {"id": "쌀", "level": 4, "stage": 0, "progress": 12.0})
        self.assertEqual(c["crops"][2], {"id": "호두", "level": 1, "stage": 2, "progress": 0.0})
        self.assert_rest_kept(c, "crops")

    def test_bad_numbers(self):
        for bad in (float("inf"), float("nan"), -5, "많이", None, [1]):
            c = self.clean(lambda d: d.update(coins=bad))
            self.assertEqual(c["coins"], 0, bad)
            self.assert_rest_kept(c, "coins")

    def test_bad_animal_count(self):
        c = self.clean(lambda d: d["animals"].update(dog="two", eagle=-1))
        self.assertEqual(c["animals"], {"cat": 3, "fox": 2})
        self.assertEqual(c["walk_on"], [])                  # dog 가 없어져 꺼짐
        self.assert_rest_kept(c, "animals", "walk_on")

    def test_null_lists(self):
        for key in ("skins", "fonts", "effects", "animal_on", "walk_on", "crops"):
            c = self.clean(lambda d: d.update({key: None}))
            self.assertEqual(c[key], new_farm()[key], key)
            changed = {"skins": ("skins", "skin"), "fonts": ("fonts", "font"),
                       "crops": ("crops", "field")}.get(key, (key,))   # 작물이 처음으로 돌아가면 밭도 (이슈 #217)
            self.assert_rest_kept(c, *changed)

    def test_animals_not_dict(self):
        c = self.clean(lambda d: d.update(animals=None))
        self.assertEqual((c["animals"], c["animal_on"], c["walk_on"]), ({}, [], []))
        self.assertEqual(c["gems"], 300)

    def test_strict_raises_with_field_names(self):
        d = rich_farm()
        d["coins"] = float("inf")
        d["crops"].append(None)
        with self.assertRaises(ValueError) as cm:
            clean_farm(d, strict=True)
        self.assertIn("coins", str(cm.exception))
        self.assertIn("crops[3]", str(cm.exception))
        self.assertEqual(clean_farm(rich_farm(), strict=True), rich_farm())   # 멀쩡하면 그대로

    def test_strict_keeps_unknown_ids(self):
        """다른 버전·서버 콘텐츠의 작물·스킨 id 는 문제로 보지 않고 그대로 남김 (산 것이 사라지지 않게)"""
        d = rich_farm()
        d["skins"].append("future_skin")
        d["crops"].append({"id": "미래 작물", "level": 30, "stage": 2, "progress": 4.0})
        c = clean_farm(d, strict=True)
        self.assertEqual(c["skins"], rich_farm()["skins"] + ["future_skin"])
        self.assertEqual(c["crops"][-1], {"id": "미래 작물", "level": 30, "stage": 2, "progress": 4.0})
        self.assertEqual(clean_farm(json.loads(json.dumps(c)), strict=True), c)


class FmtTest(unittest.TestCase):
    def test_samples(self):
        cases = {0: "0", 999: "999", 9999: "9,999", 10000: "10K", 12345: "12.35K", 99999: "100K",
                 999_999: "1M", 1_234_567: "1.23M", 999_999_999: "1B", 10**12: "1T", 10**15: "1,000T"}
        for n, text in cases.items():
            self.assertEqual(fmt(n), text, n)


if __name__ == "__main__":
    unittest.main()
