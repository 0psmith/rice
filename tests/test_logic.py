"""화면 없이 계산하는 줄 목록 테스트 (상점·뽑기·레벨 표·작물 정보). 줄 전체가 아니라 핵심 값만 확인합니다.
실행:  uv run python -m unittest discover tests"""
import unittest

from ssalmeok.core.animals import ANIMALS
from ssalmeok.core.balance.cosmetics import EFFECTS, FONTS, SKINS
from ssalmeok.core.balance.crops import CROPS
from ssalmeok.core.balance.levels import LEVELS
from ssalmeok.core.farm import new_crop, new_farm
from ssalmeok.core.game import Game
from ssalmeok.view.gacha import dex_cells
from ssalmeok.view.info import crop_rows, level_rows
from ssalmeok.view.shop import SHOP_TAB_SECTIONS, shop_entries, tab_items

NO_ART = lambda sid: False                     # noqa: E731  (배경 그림 없음으로 봄)


def sample_game():
    f = new_farm()
    f.update({"coins": 2000, "gems": 3, "exp": LEVELS[19], "skins": ["green", "blue"], "skin": "blue",
              "effects": ["rain"], "animals": {ANIMALS[0]["id"]: 2, ANIMALS[1]["id"]: 1},
              "animal_on": [ANIMALS[0]["id"]]})
    f["crops"][0]["level"] = 20                     # 데이지 최고 레벨 (레벨디자인 v3)
    f["crops"].append(new_crop("쌀"))               # 5레벨에 산 쌀 (레벨디자인 v3)
    return Game(f, clock=lambda: 1000.0)


def rows(items):
    return [r for kind, r in items if kind == "row"]


class ShopLogicTest(unittest.TestCase):
    def test_headers_in_order(self):
        heads = [e[1:] for e in shop_entries(sample_game(), NO_ART) if e[0] == "header"]
        self.assertEqual([t for _, t in heads], ["신규 작물", "작물 레벨업", "기능", "색상", "배경", "효과", "글꼴"])
        self.assertEqual([sid for sid, _ in heads], SHOP_TAB_SECTIONS)

    def test_new_crops_tab(self):
        r = rows(tab_items(sample_game(), 0, NO_ART))
        self.assertEqual([x["name"] for x in r], [c["name"] for c in CROPS[2:]])
        self.assertEqual((r[0]["name"], r[0]["note"], r[0]["price"]), ("보리", "", 4500))   # Lv. 20 이라 열림
        self.assertEqual((r[1]["name"], r[1]["note"]), ("감자", ""))                         # 해금 Lv. 20
        self.assertEqual(r[2]["note"], "Lv. 30에 열려요")

    def test_level_tab(self):
        r = rows(tab_items(sample_game(), 1, NO_ART))
        self.assertEqual([x["arg"] for x in r], ["데이지", "쌀"])
        self.assertEqual((r[0]["note"], r[0]["price"]), ("최고 레벨", None))
        self.assertEqual(r[1]["desc"], "작물 Lv. 1 → Lv. 2 · 수확 19 → 20코인")
        self.assertEqual(r[1]["price"], 90)

    def test_feature_tab_and_boost_note(self):
        """기능 탭: 코인 줄(자동 수확·작물 부스트)과 보석 줄(레벨 부스터·동물 칸, 예전 뽑기 > 기능)이 함께, 줄마다 재화"""
        g = sample_game()                              # 코인 2000, 보석 3
        items = tab_items(g, 2, NO_ART)
        self.assertEqual([t for kind, t in items if kind == "sub"], ["작물", "레벨 부스터", "동물 칸"])
        r = rows(items)
        self.assertEqual([x["act"] for x in r], ["auto", "basket", "boost", "lboost", "slot", "walk_slot"])
        self.assertEqual([x["name"] for x in r],
                         ["자동 수확", "바구니 확장", "30분 2배", "레벨 2배 (5분)", "화면 안 동물 칸 늘리기", "작업표시줄 동물 칸 늘리기"])
        self.assertEqual([x["cur"] for x in r], ["coin", "coin", "coin", "gem", "gem", "gem"])
        self.assertEqual((r[0]["price"], r[1]["price"]), (77777, 1100))
        self.assertEqual([x["price"] for x in r[3:]], [1, 2, 3])
        self.assertEqual([x["can_buy"] for x in (r[0], r[1], *r[3:])], [False, True, True, True, True])   # 코인 / 보석으로 따로 봄
        g.farm["gems"] = 1
        self.assertEqual([x["can_buy"] for x in rows(tab_items(g, 2, NO_ART))[3:]], [True, False, False])
        g.start_boost("b2")
        notes = [x["note"] for x in rows(tab_items(g, 2, NO_ART))]
        self.assertEqual(notes, ["", "", "사용 중", "", "", ""])

    def test_feature_tab_level_boost_and_slots(self):
        """예전 뽑기 > 기능 줄 시험 (view.gacha.feature_rows -> view.shop)"""
        g = sample_game()
        r = {x["act"]: x for x in rows(tab_items(g, 2, NO_ART))}
        self.assertIn("(3칸 → 4칸, 최대 10칸)", r["slot"]["desc"])
        self.assertEqual(r["lboost"]["desc"], "5분 동안 레벨이 2배로 올라요")
        g.buy_level_boost(2)
        r = {x["act"]: x for x in rows(tab_items(g, 2, NO_ART))}
        self.assertEqual((r["lboost"]["note"], r["lboost"]["tag"], r["lboost"]["can_buy"]),
                         ("", "사용 중 (사면 5분 추가)", True))          # 같은 배수: 사면 시간 추가
        g2 = sample_game()
        g2.restore_carry({"level": {"mult": 5, "left": 100}})              # 없앤 5배가 업데이트로 넘어와 켜져 있음
        lb = next(x for x in rows(tab_items(g2, 2, NO_ART)) if x["act"] == "lboost")
        self.assertEqual(lb["note"], "다른 부스터 사용 중")
        g.farm["animal_slots"] = 10
        r = {x["act"]: x for x in rows(tab_items(g, 2, NO_ART))}
        self.assertEqual((r["slot"]["price"], r["slot"]["note"]), (None, "최대"))

    def test_skin_effect_font_tabs(self):
        g = sample_game()
        colors = rows(tab_items(g, 3, NO_ART))
        self.assertEqual(len(colors), len(SKINS))
        by = {x["arg"]: x for x in colors}
        self.assertEqual((by["green"]["act"], by["green"]["btn"]), ("equip", "적용"))
        self.assertEqual((by["blue"]["act"], by["blue"]["note"]), ("equip", "사용 중"))
        self.assertEqual((by["pink"]["act"], by["pink"]["price"]), ("skin", 1000))
        bg = tab_items(g, 4, NO_ART)                                   # 배경 탭에는 효과가 없음 (효과 탭이 따로)
        self.assertFalse([x for x in rows(bg) if x["act"].startswith("effect")])
        fx = tab_items(g, 5, NO_ART)
        eff = {x["arg"]: x for x in rows(fx)}
        self.assertEqual(len(eff), len(EFFECTS))
        self.assertEqual((eff["rain"]["act"], eff["rain"]["note"]), ("effect_have", "구매 완료"))
        self.assertEqual(eff["snow"]["price"], 5000)
        fonts = rows(tab_items(g, 6, NO_ART))
        self.assertEqual([x["arg"] for x in fonts], [f["id"] for f in FONTS])
        self.assertEqual(fonts[0]["act"], "equip_font")


class GachaLogicTest(unittest.TestCase):
    def test_dex_cells(self):
        g = sample_game()
        cells = dex_cells(g.farm, False)
        self.assertEqual([c["id"] for c in cells], [a["id"] for a in ANIMALS])
        self.assertEqual((cells[0]["n"], cells[0]["on"]), (2, True))
        self.assertEqual((cells[1]["n"], cells[1]["on"]), (1, False))
        self.assertFalse(any(c["on"] for c in dex_cells(g.farm, True)))

    def test_toggle_animal(self):
        """예전 view.gacha.toggle_on 시험: 규칙은 Game.toggle_animal 로 옮김 (안내 글자는 view.gacha.toggle_message)"""
        from ssalmeok.view.gacha import toggle_message
        g = sample_game()
        f = g.farm
        a0, a1 = ANIMALS[0]["id"], ANIMALS[1]["id"]
        self.assertEqual(g.toggle_animal(False, a0), "off")
        self.assertEqual(f["animal_on"], [])
        self.assertEqual(g.toggle_animal(True, a1), "on")
        self.assertEqual(f["walk_on"], [a1])
        res = g.toggle_animal(True, a0)
        self.assertEqual(res, "full")
        self.assertEqual(toggle_message(res, True), "작업표시줄 칸이 가득 찼어요 (상점 > 기능에서 칸을 늘릴 수 있어요)")


class InfoLogicTest(unittest.TestCase):
    def test_level_rows(self):
        r = level_rows(LEVELS[9])
        self.assertEqual(len(r), len(LEVELS))
        self.assertEqual((r[9]["text"], r[9]["state"], r[9]["unlock"]), ("Lv. 10 ◀", "cur", ["보리"]))
        self.assertEqual((r[0]["text"], r[0]["gap"], r[0]["state"]), ("Lv. 1 ✓", "-", "past"))
        self.assertEqual((r[1]["need"], r[1]["gap"]), ("1,300", "+1,300"))
        self.assertEqual((r[499]["text"], r[499]["need"], r[499]["unlock"]), ("Lv. 500", "21,060,000", ["국화"]))
        self.assertEqual(r[10]["state"], "future")

    def test_crop_rows(self):
        r = crop_rows("데이지", 2)
        self.assertEqual(len(r), 20)
        self.assertEqual((r[0]["cost"], r[0]["coins"], r[0]["state"]), ("-", "4", "past"))
        self.assertEqual((r[1]["text"], r[1]["cost"], r[1]["state"]), ("Lv. 2 ◀", "20", "cur"))


if __name__ == "__main__":
    unittest.main()
