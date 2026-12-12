"""레벨디자인 v3 (이슈 #216, docs/plans/2026-12-12-레벨디자인-v3.md. 처음은 v2 이슈 #153): 숫자 표가 level_design.py 그대로인지, 그림,
v1·v2 기록을 옮기는 규칙(core/farm.py 의 fit_table)과 그것을 부르는 곳(Game·동기화·Controller 안내)."""
import copy
import pathlib
import struct
import unittest
from unittest import mock

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from test_store import TempSave

from ssalmeok.core import content  # noqa: E402
from ssalmeok.core.balance import basket, crops, level_design, levels  # noqa: E402
from ssalmeok.core.balance.legacy_v1 import CROPS_V1, refund_of  # noqa: E402
from ssalmeok.core.farm import (COIN_MAX, COUNT_MAX, TABLE_VERSION, clean_farm, clean_farm_report, fit_table,  # noqa: E402
                                new_crop, new_farm, season_reset, table_of)
from ssalmeok.core.game import Game  # noqa: E402
from ssalmeok.net import sync as S  # noqa: E402
from ssalmeok.ui.controller import Controller  # noqa: E402
from ssalmeok.view.level_design import moved_note  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
LV25 = 285000                   # 레벨 25 가 되는 경험치 (v3)


def crop(name, level=1, stage=0, progress=0.0):
    return dict(new_crop(name), level=level, stage=stage, progress=progress)


def old_record():
    """v1 기록 (table 없음): 레벨 25. 호두(해금 250)·고구마(30)는 회수, 데이지·쌀(5)·감자(예전 표에 없음)·별·구아바(지금 표에 없음)는 둠"""
    return {"coins": 1000, "exp": LV25, "auto": True,
            "crops": [crop("데이지", 5), crop("쌀", 3, 2, 7.0), crop("호두", 3, 1, 2.0), crop("고구마", 2), crop("별", 45),
                      crop("감자", 2), crop("구아바", 3)],
            "basket": {"cap": 300, "crops": {"호두": {"n": {"3": 2}, "coins": 300}}},
            "life": {"coins": 77}}


REFUND = (300 + 800 + 1300) + (6100000 + 890000)


def png_size(path):
    with open(path, "rb") as f:
        head = f.read(24)
    assert head[:8] == b"\x89PNG\r\n\x1a\n", path
    return struct.unpack(">II", head[16:24])


class TablesTest(unittest.TestCase):
    def test_tables_come_from_level_design(self):
        self.assertEqual(levels.LEVELS, list(level_design.LEVELS))
        self.assertEqual(crops.AUTO_PRICE, level_design.AUTO_PRICE)
        self.assertEqual(crops.AUTO_PRICE, 77777)
        self.assertEqual(list(basket.BASKET_PRICES), list(level_design.BASKET_PRICES))
        self.assertEqual([c["name"] for c in crops.CROPS], [c["name"] for c in level_design.CROPS])
        for mine, src in zip(crops.CROPS, level_design.CROPS):
            self.assertEqual((mine["unlock"], mine["price"], list(mine["steps"])), (src["unlock"], src["price"], list(src["steps"])))
            self.assertEqual([tuple(x) for x in mine["levels"]], [tuple(x) for x in src["levels"]])
        self.assertEqual(content.CROP_IMG, {c["name"]: c["id"] for c in level_design.CROPS})

    def test_spot_values(self):
        self.assertEqual(len(levels.LEVELS), 500)
        self.assertEqual(levels.LEVELS[:4], [0, 1300, 4000, 8000])
        self.assertEqual(levels.LEVELS[-1], 21_060_000)
        self.assertEqual(sorted(levels.LEVELS), levels.LEVELS)
        self.assertEqual((levels.level_of(-5), levels.level_of(1299), levels.level_of(1300), levels.level_of(10 ** 12)), (1, 1, 2, 500))
        self.assertEqual(len(crops.CROPS), 51)
        self.assertTrue(all(len(c["levels"]) == 20 == content.MAX_LEVELS for c in crops.CROPS))
        self.assertEqual([c["name"] for c in crops.CROPS if c["price"] == 0 and c["unlock"] <= 1], ["데이지"])
        last = crops.CROPS[-1]
        self.assertEqual((last["name"], last["unlock"], last["price"]), ("국화", 500, 94_000))     # 엑셀 94,199.99 -> round_price
        self.assertEqual(crops.CROP_BY_NAME["코스모스"]["price"], 81_000)                      # 엑셀 81,368.68
        self.assertEqual(crops.CROP_BY_NAME["쌀"]["levels"][:3], [(19, 0), (20, 90), (21, 108)])   # 엑셀 19.57 -> 20 (레벨마다 +1)
        self.assertEqual(crops.CROP_BY_NAME["데이지"]["levels"][-1], (23, 533))
        self.assertEqual(crops.CROP_BY_NAME["보리"]["levels"][1][0], 34)                        # 엑셀 33.99 -> 34
        self.assertLessEqual(max(c["price"] for c in crops.CROPS), content.MAX_PRICE)
        self.assertEqual(len(basket.BASKET_PRICES), 19)
        self.assertEqual(sum(basket.BASKET_PRICES), 758_300)
        # 예전 12종은 이름과 그림 id 가 그대로 (기록의 작물 이름이 저장 키)
        old_ids = {"데이지": "daisy", "쌀": "rice", "호두": "walnut"}
        for name, cid in old_ids.items():
            self.assertEqual(content.CROP_IMG[name], cid)
        self.assertEqual({c["name"] for c in CROPS_V1} - set(crops.CROP_BY_NAME), {"인삼", "별"})    # v3 51종에 없는 예전 작물

    def test_ranges_fit_js_and_caps(self):
        """가장 큰 값도 웹의 정수 한계(2^53) 안, 바구니 한 작물 값(최고 수확 x 2,000칸 x 배율 10)도 COIN_MAX 안"""
        top_coin = max(x[0] for c in crops.CROPS for x in c["levels"])
        self.assertLess(top_coin * basket.BASKET_MAX * 10, COIN_MAX)
        self.assertLess(COIN_MAX, 2 ** 53)
        total_cost = max(c["price"] + sum(x[1] for x in c["levels"]) for c in crops.CROPS)
        self.assertLess(total_cost, 2 ** 53)

    def test_images(self):
        old = {content.CROP_IMG[c["name"]] for c in CROPS_V1 if c["name"] in content.CROP_IMG}   # 예전 작물은 원래 그림 그대로
        self.assertEqual(len(old), 10)
        for c in level_design.CROPS:
            for stage in ("1_seed", "3_growing", "4_harvest"):
                path = ROOT / "resources" / "images" / f"{c['id']}_{stage}.png"
                self.assertTrue(path.is_file(), path.name)
                if c["id"] not in old:
                    self.assertEqual(png_size(path), (16, 16), path.name)       # 새로 넣은 그림은 16px
        for c in crops.CROPS:
            self.assertIsNotNone(content.crop_file(c["name"], 0), c["name"])


class FitTableTest(unittest.TestCase):
    def test_refund_of(self):
        self.assertEqual(refund_of("호두", 3), 2400)
        self.assertEqual(refund_of("쌀", 1), 0)
        self.assertEqual(refund_of("별", 20), 445_800_000)
        self.assertEqual(refund_of("별", 45), 445_800_000)       # 예전 최고 20 까지로 셈
        self.assertEqual(refund_of("호두", 0), 300)
        self.assertIsNone(refund_of("보리", 3))

    def test_new_farm_marked_and_season_keeps(self):
        f = new_farm()
        self.assertEqual(f["table"], TABLE_VERSION)
        self.assertIsNone(fit_table(f))
        self.assertEqual(season_reset(f, 3)["table"], TABLE_VERSION)

    def test_moves_once(self):
        f = clean_farm(old_record())
        self.assertNotIn("table", f)
        self.assertEqual(table_of(f), 1)
        moved = fit_table(f)
        self.assertEqual(moved, {"crops": ["호두", "고구마"], "coins": REFUND})
        self.assertEqual([c["id"] for c in f["crops"]], ["데이지", "쌀", "별", "감자", "구아바"])
        self.assertEqual(f["crops"][2]["level"], 45)                       # 지금 표에 없는 작물은 레벨도 그대로
        self.assertEqual(f["crops"][1], crop("쌀", 3, 2, 7.0))           # 해금 레벨에 닿은 작물은 그대로
        self.assertEqual(f["coins"], 1000 + REFUND)
        self.assertEqual((f["auto"], f["basket"]["cap"], f["basket"]["crops"]["호두"]["coins"]), (True, 300, 300))
        self.assertEqual(f["life"]["coins"], 77)                           # 환불은 번 코인이 아님
        self.assertEqual(f["table"], TABLE_VERSION)
        before = copy.deepcopy(f)
        self.assertIsNone(fit_table(f))                                    # 한 번만
        self.assertEqual(f, before)

    def test_unlock_boundary_and_starters(self):
        lv5 = levels.LEVELS[4]                                             # 쌀 해금 (v3)
        keep = clean_farm({"exp": lv5, "crops": [crop("쌀", 4)]})
        self.assertEqual(fit_table(keep), {"crops": [], "coins": 0})
        take = clean_farm({"exp": lv5 - 1, "crops": [crop("쌀", 4)]})
        self.assertEqual(fit_table(take), {"crops": ["쌀"], "coins": 100 + 170 + 250})
        self.assertEqual([c["id"] for c in take["crops"]], ["데이지"])
        daisy = clean_farm({"exp": 0, "crops": [crop("데이지", 50)]})
        self.assertEqual(fit_table(daisy), {"crops": [], "coins": 0})      # 처음 작물은 회수하지 않음
        self.assertEqual(daisy["crops"][0]["level"], 20)                   # 레벨은 clean_farm 이 지금 표의 만렙 안으로

    def test_v2_record_only_fits_levels(self):
        """v2 기록(table 2): 회수·환불 없음 (이슈 #216, 전체 초기화와 같이 게시). 작물 레벨은 clean_farm 이 만렙(20) 안으로"""
        f = clean_farm({"table": 2, "exp": 0, "coins": 7,
                        "crops": [crop("데이지", 45), crop("국화", 33, 2, 5.0), crop("쌀", 7), crop("별", 40)]})
        self.assertEqual(table_of(f), 2)
        self.assertEqual(fit_table(f), {"crops": [], "coins": 0})
        self.assertEqual([(c["id"], c["level"]) for c in f["crops"]], [("데이지", 20), ("국화", 20), ("쌀", 7), ("별", 40)])
        self.assertEqual((f["crops"][1]["stage"], f["crops"][1]["progress"]), (2, 5.0))   # 자람은 그대로
        self.assertEqual((f["coins"], f["table"]), (7, TABLE_VERSION))
        self.assertIsNone(fit_table(f))

    def test_bad_marker_and_hand_made_farm(self):
        f, problems = clean_farm_report(dict(old_record(), table="x"))
        self.assertEqual(problems, ["table"])
        self.assertEqual(fit_table(f)["coins"], REFUND)
        for d in ({"table": 0}, {"table": True}, {"table": 2.5}, {"table": 10 ** 6 + 1}):
            self.assertEqual(clean_farm_report(d)[1], ["table"], d)
        self.assertEqual(clean_farm_report({"table": 4})[0]["table"], 4)  # 더 새 판도 지우지 않음
        hand = {"crops": None, "exp": "x"}
        self.assertEqual(fit_table(hand), {"crops": [], "coins": 0})       # 손으로 만든 농장도 오류 없이
        self.assertEqual(hand["table"], TABLE_VERSION)

    def test_game_and_replace(self):
        g = Game(clean_farm(old_record()), clock=lambda: 0.0)
        self.assertEqual(g.table_moved["coins"], REFUND)
        g.replace(0, clean_farm(old_record()))
        self.assertEqual(g.table_moved["crops"], ["호두", "고구마"])
        g.replace(0, new_farm())
        self.assertIsNone(g.table_moved)

    def test_sync_normalize_and_hash(self):
        total, f = S.normalize(0, old_record())
        self.assertEqual((f["table"], f["coins"]), (TABLE_VERSION, 1000 + REFUND))
        moved = clean_farm(old_record())
        fit_table(moved)
        self.assertEqual(S.record_hash(0, old_record()), S.record_hash(0, moved))   # 옮긴 쪽과 안 옮긴 쪽이 같은 기록
        plain = {"coins": 5, "crops": [crop("데이지")]}
        self.assertEqual(S.record_hash(0, plain), S.record_hash(0, dict(plain, table=TABLE_VERSION)))

    def test_basket_coins_above_count_max(self):
        big = COUNT_MAX * 5
        f, problems = clean_farm_report({"basket": {"cap": 2000, "crops": {"별": {"n": {"50": 2000}, "coins": big}}},
                                         "life": {"coins": big, "gems": COUNT_MAX + 1}})
        self.assertEqual(f["basket"]["crops"]["별"]["coins"], big)
        self.assertEqual(f["life"]["coins"], big)
        self.assertEqual(problems, ["life.gems"])
        self.assertEqual(clean_farm_report({"life": {"coins": COIN_MAX + 1}})[1], ["life.coins"])


class NoteTest(unittest.TestCase):
    def test_moved_note(self):
        self.assertIsNone(moved_note(None))
        self.assertIsNone(moved_note({"crops": [], "coins": 0}))
        self.assertEqual(moved_note({"crops": ["호두"], "coins": 2400}),
                         "레벨 표가 새로 바뀌었어요. 아직 해금 레벨이 안 된 작물 1종(호두)은 거둬 가고, 산 값과 레벨업 비용 2,400코인을 돌려드렸어요.")
        self.assertIn("4종(쌀, 호두, 밤 외 1종)", moved_note({"crops": ["쌀", "호두", "밤", "딸기"], "coins": 5}))
        self.assertTrue(moved_note({"crops": ["쌀"], "coins": 0}).endswith("거둬 갔어요."))


class ControllerNoteTest(TempSave):
    def test_from_disk_notes_once_and_saves(self):
        self.write({"total": 0, "settings": {}, "farm": old_record()})
        with mock.patch("ssalmeok.ui.content_sync.apply_cached"):
            ctl, note = Controller.from_disk()
        self.assertIn("2종(호두, 고구마)", note)
        self.assertTrue(ctl.unsaved)
        self.assertIsNone(ctl.game.table_moved)
        self.assertEqual(ctl.game.farm["table"], TABLE_VERSION)
        ctl.save_now()
        self.assertEqual(self.read()["farm"]["table"], TABLE_VERSION)
        with mock.patch("ssalmeok.ui.content_sync.apply_cached"):
            _, again = Controller.from_disk()
        self.assertFalse(again)                                             # 다음에 켤 때는 안내 없음

    def test_replace_emits_note_but_mirror_does_not(self):
        self.write({"total": 0, "settings": {}, "farm": new_farm()})
        with mock.patch("ssalmeok.ui.content_sync.apply_cached"):
            ctl, _ = Controller.from_disk()
        notes = []
        ctl.note.connect(notes.append)
        ctl._replace(0, clean_farm(old_record()))
        self.assertEqual(len(notes), 1)
        self.assertIn("돌려드렸어요", notes[0])
        ctl.apply_mirror(0, clean_farm(old_record()))
        self.assertEqual(len(notes), 1)
        self.assertIsNone(ctl.game.table_moved)


if __name__ == "__main__":
    unittest.main()
