"""서버 콘텐츠 - 규칙 테스트 (core/content.py, 화면 없음): 종류별 정보 검사와 지킬 것, 파일 검사(그림 크기·글꼴 머리),
내장 콘텐츠 목록(지금 표와 resources/ 그림), 내장 + 서버 합치기(서버가 이김, 숨김, 순서), 표를 그 자리에서 바꿔 끼우기,
농장 기록이 표에 없는 작물·스킨을 지우지 않는지, 상점 줄(숨긴 것은 가진 것만, 바뀐 가격). 진짜 서버와 저장 폴더는 쓰지 않습니다."""
import copy
import json
import os
import shutil
import tempfile
import unittest

from content_files import crop_data, crop_files, effect_data, font_bytes, font_data, make_png, restore_content, \
    sheet_files, skin_data

from ssalmeok.core import content as C
from ssalmeok.core.balance import cosmetics, crops
from ssalmeok.core.farm import clean_farm, clean_farm_report, fit_crops, new_crop, new_farm
from ssalmeok.core.game import Game
from ssalmeok.view.cosmetics import can_preview
from ssalmeok.view.info import level_rows
from ssalmeok.view.shop import SHOP_TAB_SECTIONS, shop_entries, tab_items


def info(fmt, w=0, h=0, size=1000):
    return {"format": fmt, "w": w, "h": h, "bytes": size}


class ValidateTest(unittest.TestCase):
    def test_bundled_data_passes(self):
        for kind in C.KINDS:
            for b in C.bundled(kind):
                clean, errors = C.validate(kind, b["data"], id=b["id"])
                self.assertEqual(errors, [], (kind, b["id"]))
                self.assertEqual(clean["name"], b["data"]["name"])

    def test_skin(self):
        good = skin_data()
        clean, errors = C.validate("skin", dict(good, colors=dict(good["colors"], BG="#ABCDEF")))
        self.assertEqual(errors, [])
        self.assertEqual(clean["colors"]["BG"], "#abcdef")
        for bad, word in ((dict(good, colors=dict(good["colors"], HOT="red")), "HOT"),
                          (dict(good, colors={k: v for k, v in good["colors"].items() if k != "ON_HOT"}), "ON_HOT"),
                          (dict(good, price=-1), "가격"), (dict(good, price=True), "가격"), (dict(good, price=1.5), "가격"),
                          (dict(good, name="  "), "이름"), (dict(good, name="가" * 41), "40자")):
            _, errors = C.validate("skin", bad)
            self.assertTrue(any(word in e for e in errors), (bad, errors))

    def test_effect(self):
        self.assertEqual(C.validate("effect", effect_data())[1], [])
        self.assertEqual(C.validate("effect", {k: v for k, v in effect_data().items() if k != "group"})[0]["group"],
                         "weather")
        for fps in (0, 31, 2.5, None):
            self.assertTrue(C.validate("effect", effect_data(fps=fps))[1], fps)
        self.assertTrue(C.validate("effect", dict(effect_data(), group="light"))[1])

    def test_thumb_frame(self):
        """썸네일 프레임 (이슈 #209): 스킨·효과만, 없으면 1, 1~THUMB_FRAME_MAX 정수, 글꼴·작물에는 없음"""
        for kind, good in (("skin", skin_data()), ("effect", effect_data())):
            self.assertEqual(C.validate(kind, good)[0]["thumb_frame"], 1)                   # 없으면 기본 1
            clean, errors = C.validate(kind, dict(good, thumb_frame=6))
            self.assertEqual((errors, clean["thumb_frame"]), ([], 6))
            self.assertEqual(C.validate(kind, dict(good, thumb_frame=6.0))[0]["thumb_frame"], 6)
            self.assertEqual(C.validate(kind, dict(good, thumb_frame=C.THUMB_FRAME_MAX))[1], [])
            for bad in (0, -1, C.THUMB_FRAME_MAX + 1, 2.5, "6", True, None):
                clean, errors = C.validate(kind, dict(good, thumb_frame=bad))
                self.assertTrue(any("썸네일 프레임" in e for e in errors), (kind, bad, errors))
                self.assertEqual(clean["thumb_frame"], 1)
        self.assertNotIn("thumb_frame", C.validate("font", dict(font_data(), thumb_frame=3))[0])
        self.assertNotIn("thumb_frame", C.validate("crop", dict(crop_data(), thumb_frame=3))[0])

    def test_old_apps_ignore_the_field(self):
        """예전 앱은 이 칸을 모릅니다: 칸이 없어도, 있어도 validate 가 아는 칸만 돌려주므로 문제 없이 통과해야 함"""
        clean, errors = C.validate("effect", dict(effect_data(), thumb_frame=6, 새칸="무시"))
        self.assertEqual(errors, [])
        self.assertNotIn("새칸", clean)

    def test_clamp_frame(self):
        self.assertEqual([C.clamp_frame(f, 8) for f in (1, 6, 8, 9, 500)], [1, 6, 8, 8, 8])
        self.assertEqual([C.clamp_frame(f, 8) for f in (0, -3, None, "x", True)], [1, 1, 1, 1, 1])
        self.assertEqual(C.clamp_frame(6, 1), 1)                                           # 한 프레임짜리 시트
        self.assertEqual(C.clamp_frame(6, 0), 1)

    def test_font(self):
        clean, errors = C.validate("font", font_data())
        self.assertEqual(errors, [])
        self.assertEqual((clean["pixel"], clean["scale"], clean["bold"]), (None, 1.0, False))
        self.assertEqual(C.validate("font", dict(font_data(), pixel=11, scale=2, bold=True))[1], [])
        for bad in (dict(font_data(), family=""), dict(font_data(), scale=0.4), dict(font_data(), scale=2.1),
                    dict(font_data(), pixel=5), dict(font_data(), pixel=65), dict(font_data(), bold="yes")):
            self.assertTrue(C.validate("font", bad)[1], bad)

    def test_crop(self):
        self.assertEqual(C.validate("crop", crop_data())[1], [])
        self.assertEqual(C.validate("crop", crop_data(unlock=500))[1], [])       # 레벨디자인 v3: 1~500레벨
        for bad in (crop_data(unlock=0), crop_data(unlock=501), crop_data(price=-5), crop_data(steps=(1, 2)),
                    crop_data(steps=(1, 0, 3)), crop_data(levels=()), crop_data(levels=((10, 5),)),
                    crop_data(levels=((10, 0), (0, 5))), crop_data(levels=((10, 0), (11, -1))),
                    crop_data(levels=[(i + 1, 0 if i == 0 else 1) for i in range(21)]), crop_data(name=""),
                    crop_data(name="가" * 21)):
            self.assertTrue(C.validate("crop", bad)[1], bad)

    def test_protected_and_name_rules(self):
        green = C.bundled_item("skin", "green")["data"]
        self.assertTrue(C.validate("skin", dict(green, price=10), id="green")[1])
        self.assertEqual(C.validate("skin", dict(green, price=10))[1], [])      # id 없이는 가격만 봄
        dflt = C.bundled_item("font", "default")["data"]
        self.assertTrue(C.validate("font", dict(dflt, price=1), id="default")[1])
        rice = C.bundled_item("crop", "rice")["data"]
        errors = C.validate("crop", dict(rice, name="현미"), id="rice")[1]
        self.assertTrue(any("바꿀 수 없어요" in e for e in errors), errors)
        self.assertEqual(C.validate("crop", dict(rice, price=5), id="rice")[1], [])
        errors = C.validate("crop", crop_data(name="쌀"), id="newrice")[1]
        self.assertTrue(any("다른 작물" in e for e in errors), errors)
        self.assertEqual(C.locked_name("crop", "rice"), "쌀")
        self.assertTrue(C.name_locked("crop", "daisy"))
        self.assertFalse(C.name_locked("crop", "gooseberry"))
        self.assertFalse(C.name_locked("skin", "green"))

    def test_hide_rules(self):
        self.assertFalse(C.can_hide("skin", "green"))
        self.assertFalse(C.can_hide("font", "default"))
        self.assertFalse(C.can_hide("crop", "daisy"))               # 처음부터 가진 작물
        self.assertTrue(C.can_hide("crop", "rice"))                 # 레벨디자인 v2: 쌀은 10레벨에 사는 작물
        self.assertFalse(C.can_hide("crop", "x", crop_data(price=0, unlock=1)))
        self.assertTrue(C.can_hide("crop", "walnut"))
        self.assertTrue(C.can_hide("skin", "blue"))
        self.assertIn("숨길 수 없어요", C.hide_error("skin", "green"))

    def test_missing_slots(self):
        self.assertEqual(C.missing_slots("skin", "x", []), [])
        self.assertEqual(C.missing_slots("effect", "x", ["normal"]), ["mini"])
        self.assertEqual(C.missing_slots("font", "default", []), [])
        self.assertEqual(C.missing_slots("font", "x", []), ["font"])
        self.assertEqual(C.missing_slots("crop", "x", ["seed"]), ["growing", "harvest"])

    def test_unknown_kind_and_bad_id(self):
        self.assertEqual(C.validate("pet", {})[1], ["모르는 종류예요"])
        self.assertIsNotNone(C.check_id("Bad-Id"))
        self.assertIsNone(C.check_id("ok_id_1"))


class CheckFileTest(unittest.TestCase):
    def test_sheets(self):
        for kind in ("skin", "effect"):
            self.assertIsNone(C.check_file(kind, "normal", info("png", 1008 * 8, 400)))
            self.assertIsNone(C.check_file(kind, "mini", info("png", 216, 216)))
            self.assertIn("세로", C.check_file(kind, "normal", info("png", 1008, 401)))
            self.assertIn("1008px 의 배수", C.check_file(kind, "normal", info("png", 1000, 400)))
            self.assertIn("216px 의 배수", C.check_file(kind, "mini", info("png", 300, 216)))
            self.assertIn("PNG", C.check_file(kind, "mini", info("gif", 216, 216)))
            self.assertIn("너무 커요", C.check_file(kind, "normal", info("png", 1008, 400, 11 * 1024 * 1024)))
        self.assertEqual(C.frames_of("skin", "normal", info("png", 1008 * 8, 400)), 8)

    def test_grid_sheets(self):
        """여러 줄 시트 (이슈 #265): 가로·세로 모두 프레임 크기의 배수면 됨"""
        for w, h, n in ((8064, 1600, 32), (8064, 2400, 48), (10080, 2400, 60), (1008, 800, 2), (8064, 400, 8)):
            self.assertIsNone(C.check_file("effect", "normal", info("png", w, h)))
            self.assertEqual(C.frames_of("effect", "normal", info("png", w, h)), n)
        self.assertEqual(C.frames_of("skin", "mini", info("png", 216 * 8, 216 * 4)), 32)
        self.assertIn("400px 의 배수", C.check_file("effect", "normal", info("png", 8064, 1500)))
        self.assertIn("세로", C.check_file("effect", "normal", info("png", 8064, 0)))
        self.assertIn("너무 많아요", C.check_file("effect", "normal", info("png", 10080, 400 * 20)))

    def test_sheet_cells(self):
        grid = C.sheet_grid(8064, 1600, C.SHEET_FRAME["normal"])            # 비율만 보면 한 줄 2장이지만 8 x 4
        self.assertEqual(grid, (8, 4))
        self.assertEqual([C.sheet_cell(8064, 1600, grid, i) for i in (0, 7, 8, 31)],
                         [(0, 0, 1008, 400), (7056, 0, 1008, 400), (0, 400, 1008, 400), (7056, 1200, 1008, 400)])
        self.assertEqual(C.sheet_grid(504, 100, C.SHEET_FRAME["normal"]), (2, 1))    # 프레임 크기가 다르면 비율로 한 줄
        self.assertEqual(C.sheet_grid(0, 0, C.SHEET_FRAME["mini"]), (1, 1))

    def test_crop_images(self):
        self.assertIsNone(C.check_file("crop", "seed", info("png", 16, 16)))
        self.assertIsNone(C.check_file("crop", "harvest", info("png", 128, 128)))
        self.assertIn("정사각형", C.check_file("crop", "seed", info("png", 16, 32)))
        self.assertIn("16~128", C.check_file("crop", "seed", info("png", 8, 8)))
        self.assertIn("16~128", C.check_file("crop", "seed", info("png", 256, 256)))
        self.assertIsNotNone(C.check_file("crop", "sprout", info("png", 16, 16)))

    def test_fonts_and_sniff(self):
        self.assertEqual(C.sniff(font_bytes())["format"], "ttf")
        self.assertEqual(C.font_format(b"OTTO" + b"\0" * 20), "otf")
        self.assertIsNone(C.font_format(b"ttcf" + b"\0" * 20))
        self.assertIsNone(C.check_file("font", "font", C.sniff(font_bytes())))
        self.assertIn("TTF", C.check_file("font", "font", C.sniff(make_png(16, 16))))
        png = C.sniff(make_png(1008, 400))
        self.assertEqual((png["format"], png["w"], png["h"]), ("png", 1008, 400))
        self.assertIsNone(C.sniff(b"<html>blocked</html>")["format"])
        self.assertIn("빈 파일", C.check_file("crop", "seed", C.sniff(b"")))


class BundledTest(unittest.TestCase):
    def test_covers_every_table_entry_with_files(self):
        self.assertEqual([b["id"] for b in C.bundled("skin")], [s["id"] for s in C._BUILTIN["skin"]])
        self.assertEqual([b["id"] for b in C.bundled("effect")], [e["id"] for e in C._BUILTIN["effect"]])
        self.assertEqual([b["id"] for b in C.bundled("font")], [f["id"] for f in C._BUILTIN["font"]])
        self.assertEqual([b["data"]["name"] for b in C.bundled("crop")], [c["name"] for c in C._BUILTIN["crop"]])
        self.assertEqual(len(C.bundled("crop")), 51)                 # 레벨디자인 v3
        art = {"spring", "summer", "autumn", "winter", "spring_night", "summer_night", "autumn_night", "winter_night",
               "xmas_outdoor", "xmas_indoor", "study"}
        for b in C.bundled("skin"):
            for slot, path in b["files"].items():
                self.assertEqual(path is not None, b["id"] in art, (b["id"], slot))
        for kind in ("effect", "crop"):
            for b in C.bundled(kind):
                for slot, path in b["files"].items():
                    self.assertTrue(path and os.path.isfile(path), (kind, b["id"], slot))
                    self.assertIsNone(C.check_file(kind, slot, C.file_info(path)), (kind, b["id"], slot))
        for b in C.bundled("skin"):
            for slot, path in b["files"].items():
                if path:
                    self.assertIsNone(C.check_file("skin", slot, C.file_info(path)), (b["id"], slot))
        fonts = {b["id"]: b["files"]["font"] for b in C.bundled("font")}
        self.assertIsNone(fonts["default"])
        for fid in ("galmuri", "gaegu", "dohyeon"):
            self.assertEqual(C.file_info(fonts[fid])["format"], "ttf", fid)
        self.assertEqual(C.bundled_item("crop", "rice")["data"]["name"], "쌀")
        self.assertTrue(C.bundled_item("crop", "rice")["files"]["harvest"].endswith("rice_4_harvest.png"))

    def test_live_tables_resolve_files(self):
        self.assertTrue(C.file_of("skin", "study", "normal").endswith("study_normal_sheet.png"))
        self.assertIsNone(C.file_of("skin", "green", "normal"))
        self.assertTrue(C.file_of("effect", "glow_large", "mini").endswith(os.path.join("light", "glow_large_mini_sheet.png")))
        self.assertTrue(C.crop_file("쌀", 0).endswith("rice_1_seed.png"))
        self.assertTrue(C.crop_file("쌀", 1).endswith("sprout.png"))
        self.assertTrue(C.crop_file("국화", 3).endswith("chrysanthemum_4_harvest.png"))
        self.assertIsNone(C.crop_file("없는 작물", 1))
        self.assertEqual(crops.CROP_BY_NAME["쌀"]["id"], "rice")
        self.assertIs(C.SKINS, cosmetics.SKINS)
        self.assertIs(C.CROP_BY_NAME, crops.CROP_BY_NAME)


class MergeTest(unittest.TestCase):
    def setUp(self):
        self.addCleanup(restore_content)
        self.tmp = tempfile.mkdtemp(prefix="ssalmeok_content_core_")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def files(self, kind, iid, blobs):
        out = {}
        for slot, data in blobs.items():
            path = os.path.join(self.tmp, kind, iid, f"{slot}.png" if kind != "font" else "font.ttf")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(data)
            out[slot] = path
        return out

    def item(self, kind, iid, data, blobs=None, status="active", sort=0, rev=1):
        return {"kind": kind, "id": iid, "data": data, "files": self.files(kind, iid, blobs or {}),
                "status": status, "sort": sort, "rev": rev}

    def test_in_place_override_hidden_and_order(self):
        skins_obj, by_obj, crops_obj = cosmetics.SKINS, cosmetics.SKIN_BY_ID, crops.CROP_BY_NAME
        gen = C.generation()
        items = [self.item("skin", "zeta", skin_data("제타"), sheet_files(), sort=5),
                 self.item("skin", "alpha", skin_data("알파"), sort=9),
                 self.item("skin", "beta", skin_data("베타"), sort=1),
                 self.item("skin", "blue", dict(skin_data("새 파랑", 1234)), sheet_files((0, 0, 255))),
                 self.item("skin", "pink", skin_data("분홍", 1000, "pink"), status="hidden"),
                 self.item("crop", "gooseberry", crop_data(), crop_files())]
        changed = C.apply_server(items)
        self.assertIn(("skin", "zeta"), changed)
        self.assertGreater(C.generation(), gen)
        self.assertIs(cosmetics.SKINS, skins_obj)
        self.assertIs(cosmetics.SKIN_BY_ID, by_obj)
        self.assertIs(crops.CROP_BY_NAME, crops_obj)
        ids = [s["id"] for s in cosmetics.SKINS]
        self.assertEqual(ids[:len(C._BUILTIN["skin"])], [s["id"] for s in C._BUILTIN["skin"]])   # 내장 순서 그대로
        self.assertEqual(ids[len(C._BUILTIN["skin"]):], ["beta", "zeta", "alpha"])               # 서버 것은 sort 순서
        blue = cosmetics.SKIN_BY_ID["blue"]
        self.assertEqual((blue["name"], blue["price"], blue["server"]), ("새 파랑", 1234, True))
        self.assertTrue(C.file_of("skin", "blue", "normal").startswith(self.tmp))
        self.assertTrue(cosmetics.SKIN_BY_ID["pink"]["hidden"])
        self.assertFalse(C.sellable("skin", "pink"))
        self.assertTrue(C.sellable("skin", "zeta"))
        self.assertEqual(crops.CROP_BY_NAME["구스베리"]["levels"], [(50, 0), (60, 100)])
        self.assertTrue(C.crop_file("구스베리", 3).startswith(self.tmp))
        self.assertEqual(C.apply_server(items), [])                 # 같으면 아무것도 안 함
        self.assertEqual(C.apply_server([]), sorted(changed))       # 서버 것이 빠지면 내장으로
        self.assertNotIn("zeta", cosmetics.SKIN_BY_ID)
        self.assertEqual(cosmetics.SKIN_BY_ID["blue"]["price"], cosmetics.SKIN_PRICE)
        self.assertNotIn("구스베리", crops.CROP_BY_NAME)

    def test_thumb_frame_default_and_server_override(self):
        """내장은 1, 서버가 정하면 그 값 (서버가 이김), 내려가면 다시 1, 없는 항목은 1"""
        for kind in ("skin", "effect"):
            for b in C.bundled(kind):
                self.assertEqual(b["data"]["thumb_frame"], 1)
        self.assertEqual(C.thumb_frame_of("effect", "rain"), 1)
        self.assertEqual(C.thumb_frame_of("effect", "없는효과"), 1)
        self.assertEqual(C.thumb_frame_of("font", "default"), 1)
        fx = dict(effect_data("참 잘했어요"), thumb_frame=6)
        C.apply_server([self.item("effect", "good_job", fx, sheet_files()),
                        self.item("effect", "snow", dict(C.bundled_item("effect", "snow")["data"], thumb_frame=3),
                                  sheet_files()),
                        self.item("skin", "plain", skin_data("평범"), sheet_files())])
        self.assertEqual(C.thumb_frame_of("effect", "good_job"), 6)
        self.assertEqual(C.thumb_frame_of("effect", "snow"), 3)                             # 내장 효과도 서버가 이김
        self.assertEqual(C.thumb_frame_of("effect", "rain"), 1)
        self.assertEqual(C.thumb_frame_of("skin", "plain"), 1)                              # 칸이 없는 서버 항목은 기본 1
        self.assertEqual(C.get("effect", "snow")["fps"], C.bundled_item("effect", "snow")["data"]["fps"])
        C.apply_server([])
        self.assertEqual(C.thumb_frame_of("effect", "snow"), 1)

    def test_protected_and_bad_items(self):
        green = dict(C.bundled_item("skin", "green")["data"], price=99, name="초록")
        items = [self.item("skin", "green", green, status="hidden"),
                 self.item("crop", "daisy", dict(C.bundled_item("crop", "daisy")["data"], name="꽃", price=7),
                           crop_files(), status="hidden"),
                 self.item("crop", "dupe", crop_data(name="쌀"), crop_files()),
                 self.item("skin", "badcolor", dict(skin_data(), colors={"BG": "#000000"})),
                 self.item("effect", "nofile", effect_data()),
                 self.item("skin", "Bad-Id", skin_data()),
                 {"kind": "pet", "id": "cat"}, "garbage"]
        C.apply_server(items)
        g = cosmetics.SKIN_BY_ID["green"]
        self.assertEqual((g["name"], g["price"], g["hidden"]), ("초록", 0, False))     # 숨김·가격은 지킴
        self.assertIn("데이지", crops.CROP_BY_NAME)                   # 작물 이름은 내장 이름 그대로
        self.assertNotIn("꽃", crops.CROP_BY_NAME)
        self.assertEqual(crops.CROP_BY_NAME["데이지"]["price"], 7)
        self.assertFalse(crops.CROP_BY_NAME["데이지"]["hidden"])      # 처음부터 가진 작물은 숨기지 않음
        self.assertEqual([c["id"] for c in crops.CROPS if c["name"] == "쌀"], ["rice"])      # 이름이 겹치는 서버 작물은 뺌
        for sid in ("badcolor", "Bad-Id"):
            self.assertNotIn(sid, cosmetics.SKIN_BY_ID)
        self.assertNotIn("nofile", cosmetics.EFFECT_BY_ID)

    def test_fonts_keep_ok_and_new_font_needs_registration(self):
        cosmetics.FONT_BY_ID["gaegu"]["ok"] = True              # 화면 쪽이 등록했다고 침
        C.apply_server([self.item("font", "srvfont", font_data(), {"font": font_bytes()})])
        self.assertTrue(cosmetics.FONT_BY_ID["gaegu"]["ok"])    # 같은 파일이면 이어 받음
        f = cosmetics.FONT_BY_ID["srvfont"]
        self.assertFalse(f["ok"])                               # 새 글꼴은 등록해 봐야 ok
        self.assertEqual(f["file"], "font.ttf")
        self.assertTrue(cosmetics.FONT_BY_ID["default"]["ok"])

    def test_reload_keeps_server(self):
        C.apply_server([self.item("effect", "srvrain", effect_data(), sheet_files())])
        self.assertIn("srvrain", cosmetics.EFFECT_BY_ID)
        C.reload()
        self.assertIn("srvrain", cosmetics.EFFECT_BY_ID)
        self.assertEqual([i["id"] for i in C.server_items()], ["srvrain"])


class FarmSafetyTest(unittest.TestCase):
    """표에 없는 작물·스킨은 기록에서 지우지 않고, 보이지도 자라지도 않음. 표에 들어오면 다시 보임"""

    def setUp(self):
        self.addCleanup(restore_content)
        self.tmp = tempfile.mkdtemp(prefix="ssalmeok_content_farm_")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def farm(self):
        f = new_farm()
        f["crops"].append(new_crop("쌀"))
        f["crops"].append({"id": "구스베리", "level": 2, "stage": 1, "progress": 3.0})
        f["field"] = ["데이지", "쌀", "구스베리"]       # 표에 없는 작물도 밭 칸은 남음 (이슈 #217)
        f["skins"].append("neon")
        f["skin"] = "neon"
        f["effects"] = ["srvrain"]
        return f

    def test_clean_keeps_unknown(self):
        f, problems = clean_farm_report(json.loads(json.dumps(self.farm())))
        self.assertEqual(problems, [])
        self.assertEqual(f["crops"][-1], {"id": "구스베리", "level": 2, "stage": 1, "progress": 3.0})
        self.assertEqual((f["skins"], f["skin"], f["effects"]), (["green", "neon"], "neon", ["srvrain"]))
        self.assertEqual(clean_farm(f, strict=True), f)

    def test_unknown_crop_not_grown_or_sold(self):
        g = Game(clean_farm(self.farm()), clock=lambda: 0.0)
        self.assertEqual([st["id"] for st in g.crops()], ["데이지", "쌀"])
        self.assertIsNone(g.crop_state("구스베리"))
        g.grow(1000)
        self.assertEqual(g.farm["crops"][-1], {"id": "구스베리", "level": 2, "stage": 1, "progress": 3.0})
        self.assertIsNone(g.price_for("crop", "구스베리"))
        self.assertIsNone(g.price_for("level", "구스베리"))
        self.assertIsNone(g.harvest("구스베리"))
        g.farm["auto"] = True
        g.press(500, 1.0)
        self.assertGreater(g.income_per_1000(), 0)
        names = [r["name"] for kind, r in tab_items(g, 1, lambda s: False) if kind == "row"]
        self.assertNotIn("구스베리", names)

    def test_crop_comes_back_when_known(self):
        g = Game(clean_farm(self.farm()), clock=lambda: 0.0)
        files = {}
        for slot, data in crop_files().items():
            files[slot] = os.path.join(self.tmp, slot + ".png")
            with open(files[slot], "wb") as f:
                f.write(data)
        C.apply_server([{"kind": "crop", "id": "gooseberry", "data": crop_data(), "files": files, "rev": 1}])
        self.assertEqual([st["id"] for st in g.crops()][-1], "구스베리")
        self.assertEqual(g.harvest_coins(g.crop_state("구스베리")), 60)
        self.assertEqual(g.price_for("level", "구스베리"), None)       # 표의 최고 레벨 (2)
        g.grow(1000)
        self.assertEqual(g.crop_state("구스베리")["stage"], 3)

    def test_fit_crops_after_levels_shrink(self):
        f = clean_farm(dict(new_farm(), crops=[new_crop("데이지"), new_crop("쌀")]))
        f["crops"][1]["level"] = 20
        rice = dict(C.bundled_item("crop", "rice")["data"], levels=[[20, 0], [21, 100]])
        files = {s: p for s, p in C.bundled_item("crop", "rice")["files"].items()}
        C.apply_server([{"kind": "crop", "id": "rice", "data": rice, "files": files, "rev": 2}])
        g = Game(f, clock=lambda: 0.0)
        self.assertEqual(g.base_coins(g.crop_state("쌀")), 21)        # 표보다 높아도 넘지 않음
        self.assertTrue(fit_crops(f))
        self.assertEqual(g.crop_state("쌀")["level"], 2)
        self.assertFalse(fit_crops(f))
        shop_entries(g, lambda s: False)                              # 레벨업 줄도 오류 없음

    def test_server_crop_over_max_levels_ignored(self):
        """작물 만렙(20)보다 긴 레벨표를 가진 서버 행(예전 v2 50줄 고구마)은 쓰지 않고 내장 모습 (이슈 #243)"""
        self.assertEqual(C.MAX_LEVELS, 20)
        base = C.bundled_item("crop", "rice")
        long = dict(base["data"], levels=[[i + 1, 0 if i == 0 else 1] for i in range(50)])
        files = dict(base["files"])
        C.apply_server([{"kind": "crop", "id": "rice", "data": long, "files": files, "rev": 3}])
        rice = crops.CROP_BY_NAME["쌀"]
        self.assertFalse(rice["server"])
        self.assertEqual(len(rice["levels"]), 20)


class ShopViewTest(unittest.TestCase):
    def setUp(self):
        self.addCleanup(restore_content)

    def rows(self, g, section):
        tab = SHOP_TAB_SECTIONS.index(section)
        return {r["arg"]: r for kind, r in tab_items(g, tab, lambda s: False) if kind == "row"}

    def test_hidden_price_and_preview(self):
        pink = C.bundled_item("skin", "pink")
        blue = C.bundled_item("skin", "blue")
        walnut = C.bundled_item("crop", "walnut")
        C.apply_server([{"kind": "skin", "id": "pink", "data": pink["data"], "files": {}, "status": "hidden"},
                        {"kind": "skin", "id": "blue", "data": dict(blue["data"], price=4321), "files": {}},
                        {"kind": "crop", "id": "walnut", "data": walnut["data"], "files": walnut["files"],
                         "status": "hidden"}])
        g = Game(new_farm(), clock=lambda: 0.0)
        g.farm["coins"] = 10 ** 6
        color = self.rows(g, "color")
        self.assertNotIn("pink", color)
        self.assertEqual(color["blue"]["price"], 4321)
        self.assertIsNone(g.price_for("skin", "pink"))
        self.assertFalse(can_preview(g.farm, "skin", "pink"))
        self.assertTrue(can_preview(g.farm, "skin", "blue"))
        self.assertNotIn("호두", self.rows(g, "crop_new"))
        self.assertIsNone(g.price_for("crop", "호두"))
        self.assertNotIn("호두", level_rows(10 ** 9)[9]["unlock"])
        self.assertTrue(g.buy("skin", "blue"))
        self.assertEqual(g.farm["coins"], 10 ** 6 - 4321)
        g.farm["skins"].append("pink")                              # 이미 가진 숨긴 스킨은 보이고 쓸 수 있음
        self.assertEqual(self.rows(g, "color")["pink"]["act"], "equip")
        self.assertTrue(g.select_skin("pink"))


if __name__ == "__main__":
    unittest.main()
