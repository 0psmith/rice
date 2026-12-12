"""작물이 얻은 순서가 아니라 작물 표 순서로 보임 (이슈 #212). 저장 형식(농장 'crops' 순서)은 그대로."""
import unittest

from ssalmeok.core.balance.crops import CROPS
from ssalmeok.core.balance.levels import LEVELS
from ssalmeok.core.farm import clean_farm, known_crops, new_crop, new_farm
from ssalmeok.core.game import Game
from ssalmeok.view import basket as vb
from ssalmeok.view.shop import tab_items


def table_index(name):
    return next(i for i, c in enumerate(CROPS) if c["name"] == name)


def make(crops, field=None, exp=0):
    f = new_farm()
    f["crops"] = crops
    f["exp"] = exp
    f["coins"] = 10 ** 6
    if field is not None:
        f["field"] = field
    else:
        f.pop("field")
    return Game(clean_farm(f), clock=lambda: 0.0)


class CropOrderTest(unittest.TestCase):
    def test_table_order_not_acquired_order(self):
        """감자·고구마를 거꾸로 얻어도 감자 다음 고구마"""
        self.assertLess(table_index("감자"), table_index("고구마"))
        g = make([new_crop("데이지"), new_crop("고구마"), new_crop("감자")])
        self.assertEqual([st["id"] for st in g.crops()], ["데이지", "감자", "고구마"])
        self.assertEqual([st["id"] for st in g.farm["crops"]], ["데이지", "고구마", "감자"])   # 저장 순서는 그대로

    def test_states_are_the_same_objects(self):
        """정렬한 목록도 농장의 그 작물 상태 (고치면 기록이 바뀜)"""
        g = make([new_crop("데이지"), new_crop("고구마"), new_crop("감자")])
        g.crop_state("고구마")["level"] = 3
        self.assertEqual(g.farm["crops"][1]["level"], 3)

    def test_unknown_crop_stays_only_in_record(self):
        f = new_farm()
        f["crops"] = [new_crop("고구마"), {"id": "없는작물", "level": 1, "stage": 0, "progress": 0.0}, new_crop("데이지")]
        self.assertEqual([st["id"] for st in known_crops(f)], ["데이지", "고구마"])
        self.assertEqual(len(f["crops"]), 3)

    def test_shop_level_tab_follows_table(self):
        g = make([new_crop("데이지"), new_crop("고구마"), new_crop("감자")], exp=LEVELS[29])
        rows = [r["name"] for kind, r in tab_items(g, 1, lambda s: False) if kind == "row"]
        self.assertEqual(rows, ["데이지", "감자", "고구마"])

    def test_field_keeps_field_order_full_list_table_order(self):
        """밭 구역은 밭 순서, 전체 목록은 표 순서 (이슈 #217 과 같이)"""
        g = make([new_crop("데이지"), new_crop("고구마"), new_crop("감자")], field=["고구마", "데이지", "감자"])
        self.assertEqual([st["id"] for st in g.field_crops()], ["고구마", "데이지", "감자"])
        self.assertEqual([r["name"] for r in vb.field_rows(g)], ["고구마", "데이지", "감자"])
        owned = [r["name"] for r in vb.basket_rows(g) if r["field"] is not None]
        self.assertEqual(owned, ["데이지", "감자", "고구마"])

    def test_default_field_uses_table_order(self):
        g = make([new_crop("데이지"), new_crop("고구마"), new_crop("감자")])
        self.assertEqual(g.farm["field"], ["데이지", "감자", "고구마"])


if __name__ == "__main__":
    unittest.main()
