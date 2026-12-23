"""낮의 들판 지키기: 무기·보조 표, 레벨업 카드, 보물상자"""
import datetime
import unittest

from ssalmeok.core.arcade.day_field.cards import ITEMS, apply, can_take, chest, offer
from ssalmeok.core.arcade.day_field.today import today
from ssalmeok.core.balance import day_field as B

WEAPONS = ("seed", "sickle", "can", "popcorn", "bees", "scarecrow", "ducks", "pumpkin", "pepper", "spark")
PASSIVES = ("rice", "feet", "magnet", "compost", "busy", "wide", "boots", "clover")
FIELD = today("2026-12-20")


def days(n, start="2026-12-20"):
    d = datetime.date.fromisoformat(start)
    return [(d + datetime.timedelta(days=i)).isoformat() for i in range(n)]


class TablesTest(unittest.TestCase):
    def test_items(self):
        self.assertEqual({k for k, v in ITEMS.items() if v["kind"] == "weapon"}, set(WEAPONS))
        self.assertEqual({k for k, v in ITEMS.items() if v["kind"] == "passive"}, set(PASSIVES))
        self.assertEqual(ITEMS["riceball"]["kind"], "food")
        self.assertEqual(ITEMS["seed"]["name"], "볍씨 튕기기")
        self.assertEqual(ITEMS["magnet"]["name"], "자석 바구니")
        self.assertEqual(ITEMS["riceball"]["name"], "주먹밥")
        for i in WEAPONS + PASSIVES:
            self.assertEqual(ITEMS[i]["max"], B.ITEM_MAX)

    def test_level_tables(self):
        for i in WEAPONS:
            self.assertEqual(len(B.WEAPONS[i]), B.ITEM_MAX, i)
            for row in B.WEAPONS[i]:
                self.assertTrue({"damage", "cooldown"} <= set(row), i)
            for key in B.WEAPONS[i][0]:      # 모든 단계가 같은 칸을 가짐, 값은 단계마다 줄지 않음 (cooldown 은 늘지 않음)
                vals = [row[key] for row in B.WEAPONS[i]]
                self.assertEqual(vals, sorted(vals, reverse=key in ("cooldown", "hit_gap")), (i, key))
        for i in PASSIVES:
            self.assertEqual(len(B.PASSIVES[i]), B.ITEM_MAX, i)
        self.assertEqual(B.PASSIVES["rice"][4], {"hp": 100})
        self.assertEqual(B.PASSIVES["busy"][4], {"cooldown": 0.6})


class VarietyTest(unittest.TestCase):
    def test_next_day_weapons_differ(self):
        """60일: 새 아이템을 먼저 고르며 16레벨까지 가면, 다음 날과 겹치는 무기가 (시작 무기를 뺀 3칸 중) 평균 1개 이하"""
        got = []
        for day in days(60):
            f = today(day)
            owned = {f.start: 1}
            for n in range(2, 17):
                cards = offer(f, n, owned)
                owned = apply(owned, next((i for i in cards if i not in owned), cards[0]))
            got.append({i for i in owned if i in WEAPONS and i != f.start})
        same = [len(a & b) for a, b in zip(got, got[1:])]
        self.assertLessEqual(sum(same) / len(same), 1.0)


class OfferTest(unittest.TestCase):
    def test_offer_deterministic(self):
        owned = {"seed": 2, "rice": 1}
        for n in range(1, 30):
            self.assertEqual(offer(FIELD, n, owned), offer(FIELD, n, dict(owned)))
        self.assertNotEqual([offer(FIELD, n, owned) for n in range(1, 30)], [offer(today("2026-12-21"), n, owned) for n in range(1, 30)])

    def test_seed_weapon_start(self):
        for n in range(1, 40):
            got = offer(FIELD, n, {"seed": 1})
            self.assertEqual(len(got), 3, n)
            self.assertEqual(len(set(got)), 3)
            self.assertTrue(all(i in ITEMS and i != "riceball" for i in got))

    def test_offer_respects_slots(self):
        weapons_full = {"seed": 1, "sickle": 1, "can": 1, "popcorn": 1}
        passives_full = {"rice": 1, "feet": 1, "magnet": 1, "compost": 1}
        for n in range(1, 60):
            got = offer(FIELD, n, weapons_full)
            self.assertFalse((set(WEAPONS) - set(weapons_full)) & set(got), n)
            self.assertEqual(len(got), 3)
            got = offer(FIELD, n, {"seed": 1, **passives_full})
            self.assertFalse((set(PASSIVES) - set(passives_full)) & set(got), n)
            self.assertEqual(len(got), 3)

    def test_offer_skips_max(self):
        owned = {"seed": 5, "sickle": 5}
        for n in range(1, 60):
            self.assertFalse({"seed", "sickle"} & set(offer(FIELD, n, owned)), n)

    def test_offer_all_max_riceball(self):
        owned = {i: 5 for i in WEAPONS[:4] + PASSIVES[:4]}
        for n in range(1, 20):
            self.assertEqual(offer(FIELD, n, owned), ["riceball"])

    def test_offer_few_left(self):
        owned = {i: 5 for i in WEAPONS[:4] + PASSIVES[:4]}
        owned["seed"] = 4
        self.assertEqual(offer(FIELD, 3, owned), ["seed"])

    def test_offer_does_not_change_owned(self):
        owned = {"seed": 1}
        offer(FIELD, 1, owned)
        self.assertEqual(owned, {"seed": 1})


class CanTakeApplyTest(unittest.TestCase):
    def test_can_take(self):
        self.assertTrue(can_take({}, "seed"))
        self.assertTrue(can_take({"seed": 4}, "seed"))
        self.assertFalse(can_take({"seed": 5}, "seed"))
        self.assertFalse(can_take({}, "nothing"))
        full = {"seed": 1, "sickle": 1, "can": 1, "popcorn": 1}
        self.assertFalse(can_take(full, "bees"))
        self.assertTrue(can_take(full, "can"))             # 가진 것은 칸이 차도 올릴 수 있음
        self.assertTrue(can_take(full, "rice"))            # 보조 칸은 따로 셈
        self.assertTrue(can_take(full, "riceball"))

    def test_apply(self):
        owned = {"seed": 1}
        got = apply(owned, "seed")
        self.assertEqual(got, {"seed": 2})
        self.assertEqual(owned, {"seed": 1})
        self.assertEqual(apply(owned, "rice"), {"seed": 1, "rice": 1})
        self.assertEqual(apply(owned, "riceball"), {"seed": 1})
        self.assertIsNot(apply(owned, "riceball"), owned)


class ChestTest(unittest.TestCase):
    def test_chest_counts(self):
        owned = {"seed": 1}
        for k in range(10):
            self.assertEqual(len(chest(FIELD, k, owned, False)), 1)
        sizes = [len(chest(FIELD, k, owned, True)) for k in range(400)]
        self.assertEqual(set(sizes), {3, 5})
        self.assertAlmostEqual(sizes.count(5) / 400, 1 / 3, delta=0.07)

    def test_chest_deterministic(self):
        owned = {"seed": 1, "rice": 2}
        self.assertEqual(chest(FIELD, 3, owned, True), chest(FIELD, 3, dict(owned), True))
        self.assertEqual(owned, {"seed": 1, "rice": 2})

    def test_chest_fills_riceball(self):
        owned = {i: 5 for i in WEAPONS[:4] + PASSIVES[:4]}
        owned["seed"] = 4
        owned["rice"] = 4
        for k in range(30):
            got = chest(FIELD, k, owned, True)
            self.assertEqual(sorted(i for i in got if i != "riceball"), ["rice", "seed"])
            self.assertEqual(got.count("riceball"), len(got) - 2)

    def test_chest_all_max_is_all_riceball(self):
        owned = {i: 5 for i in WEAPONS[:4] + PASSIVES[:4]}
        got = chest(FIELD, 0, owned, True)
        self.assertEqual(got, ["riceball"] * len(got))
        self.assertEqual(chest(FIELD, 0, owned, False), ["riceball"])

    def test_chest_no_duplicate_overflow(self):
        """상자 안에서 같은 것을 여러 번 골라도 최대를 넘지 않고 새 칸도 넘지 않음"""
        for day in days(20):
            f = today(day)
            for k in range(20):
                owned = {"seed": 4, "rice": 3}
                got = chest(f, k, owned, True)
                cur = dict(owned)
                for i in got:
                    if i != "riceball":
                        self.assertTrue(can_take(cur, i), (day, k, got))
                    cur = apply(cur, i)
                self.assertTrue(all(v <= B.ITEM_MAX for v in cur.values()))
                self.assertLessEqual(sum(1 for i in cur if ITEMS[i]["kind"] == "weapon"), B.SLOT_MAX)
                self.assertLessEqual(sum(1 for i in cur if ITEMS[i]["kind"] == "passive"), B.SLOT_MAX)

    def test_chest_one_item_can_repeat_when_few_choices(self):
        owned = {i: 5 for i in WEAPONS[:4] + PASSIVES[:4]}
        owned["seed"] = 1
        got = chest(FIELD, 0, owned, True)
        self.assertEqual(got.count("seed"), min(len(got), 4))
        self.assertEqual(got.count("riceball"), len(got) - got.count("seed"))


if __name__ == "__main__":
    unittest.main()
