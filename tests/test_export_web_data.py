"""웹 버전이 읽는 숫자 파일(web/src/data/game-data.json)을 뽑는 스크립트(scripts/export_web_data.py) 테스트.
파이썬이 원본이고 웹은 이 파일만 읽으므로, 뽑은 값이 원본과 같고 JSON 으로 그대로 쓸 수 있는지(경로·튜플이 없는지) 봅니다.
실행:  uv run python -m unittest discover -s tests -p test_export_web_data.py"""
import importlib.util
import json
import pathlib
import subprocess
import sys
import unittest

from ssalmeok.core import content, farm
from ssalmeok.core.balance import arcade, basket, gacha, levels, macro, rates, shake
from ssalmeok.core.balance.crops import CROPS
from ssalmeok.net import config
from ssalmeok.net import game_log as net_game_log
from ssalmeok.net import pets as net_pets
from ssalmeok.update.version import VERSION

ROOT = pathlib.Path(__file__).resolve().parent.parent


def load_export():
    spec = importlib.util.spec_from_file_location("export_web_data", ROOT / "scripts" / "export_web_data.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def walk(v, path="data"):
    """모든 값 (경로, 값). dict 키는 글자여야 함"""
    yield path, v
    if isinstance(v, dict):
        for k, x in v.items():
            yield from walk(x, f"{path}.{k}")
    elif isinstance(v, (list, tuple)):
        for i, x in enumerate(v):
            yield from walk(x, f"{path}[{i}]")


class ExportWebDataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_export()
        cls.data = cls.mod.build()

    def test_values_match_python_source(self):
        d = self.data
        self.assertEqual(d["version"], VERSION)
        self.assertEqual(d["levels"], list(levels.LEVELS))
        self.assertEqual(d["crops"][0]["name"], CROPS[0]["name"])
        self.assertEqual(len(d["crops"]), len(CROPS))
        self.assertEqual(d["crops"][0]["id"], "daisy")
        self.assertEqual(d["crops"][1]["levels"][1], list(CROPS[1]["levels"][1]))
        self.assertEqual(d["gacha"]["GACHA_COST"], gacha.GACHA_COST)
        self.assertEqual(d["gacha"]["WALK_SLOT_PRICES"], gacha.WALK_SLOT_PRICES)
        self.assertEqual(d["macro"]["PRESS_CAP"], macro.PRESS_CAP)
        self.assertEqual(d["rates"]["RATE_KEYS"], list(rates.RATE_KEYS))
        self.assertEqual(d["rates"]["RATE_RANGES"]["gacha_animal"], [0.01, 1.0])
        self.assertEqual(d["rates"]["DEFAULT_RATES"], rates.DEFAULT_RATES)
        self.assertEqual(d["farm"]["COUNT_MAX"], farm.COUNT_MAX)
        self.assertNotIn("SEASON_KEEP", d["farm"])          # 전체 초기화는 아무것도 남기지 않음 (이슈 #219)
        self.assertNotIn("prestige", d)
        self.assertEqual(d["farm"]["ID_RE"], r"^[a-z0-9_]{1,32}$")
        self.assertEqual(d["farm"]["DEV_MARKS"], list(farm.DEV_MARKS))
        self.assertEqual(d["farm"]["COUNT_KEYS"], list(farm.COUNT_KEYS))
        self.assertEqual(d["farm"]["ARCADE_DAY_RE"], farm.ARCADE_DAY_RE.pattern)
        self.assertEqual(d["farm"]["ARCADE_GAME_RE"], farm.ARCADE_GAME_RE.pattern)
        self.assertEqual(d["farm"]["BASKET_LEVEL_RE"], farm.BASKET_LEVEL_RE.pattern)
        self.assertEqual(d["basket"]["BASKET_PRICES"], list(basket.BASKET_PRICES))
        self.assertEqual(d["basket"]["BASKET_STAGES"], [list(s) for s in basket.BASKET_STAGES])
        self.assertEqual((d["basket"]["BASKET_START"], d["basket"]["BASKET_STEP"], d["basket"]["BASKET_MAX"],
                          d["basket"]["BASKET_LEVEL_MAX"], d["basket"]["BASKET_SANE_MAX"]),
                         (basket.BASKET_START, basket.BASKET_STEP, basket.BASKET_MAX, basket.BASKET_LEVEL_MAX,
                          basket.BASKET_SANE_MAX))
        self.assertEqual(d["arcade"], {"ARCADE_GEMS_MAX": arcade.ARCADE_GEMS_MAX, "CLAIMED_KEEP": arcade.CLAIMED_KEEP})
        self.assertEqual(d["farm"]["LEGACY_ARCADE_GAME"], farm.LEGACY_ARCADE_GAME)

    def test_shake_numbers(self):
        s = self.data["shake"]
        self.assertEqual(s["SHAKE_PERIOD_MAX"], 10)
        self.assertEqual(s, {"SHAKE_FIRST_MIN": 60, "SHAKE_FIRST_MAX": 120, "SHAKE_GAP_MIN": 180, "SHAKE_GAP_MAX": 300,
                             "SHAKE_AWAY_RATE": 0.5, "SHAKE_WINDOW": 30, "SHAKE_NEED": 3, "SHAKE_GEMS_MIN": 1,
                             "SHAKE_GEMS_MAX": 2, "SHAKE_PERIOD_MAX": 10, "SHAKE_TAP_NEED": 5, "TAP_GEM_MIN": 50,
                             "TAP_GEM_MAX": 150, "TAP_GEM_PERIOD_MAX": 30, "GEM_PERIOD_HOURS": 3})
        self.assertEqual(24 % shake.GEM_PERIOD_HOURS, 0)      # 한국 시간 0시에 맞는 고정 구간
        self.assertEqual(shake.SHAKE_GAP_MIN, 180)

    def test_server_and_policy(self):
        d = self.data
        self.assertEqual(d["server"]["url"], config.SUPABASE_URL)
        self.assertEqual(d["server"]["key"], config.SUPABASE_KEY)
        self.assertEqual(d["server"]["providers"], list(config.PROVIDERS))
        self.assertEqual(d["policy"], {"POLICY_CHECK_MS": 60000, "POLICY_SEEN_MS": 300000, "DUE_MAX_MS": 3600000,
                                       "PET_SYNC_EVERY_MS": 300000, "POLICY_LIVE_MS": 600000,
                                       "POLICY_BELL_SPREAD_MS": 8000})
        self.assertEqual(d["sync"]["REMOTE_MAX_GEMS"], 1000)
        self.assertEqual((d["sync"]["MIRROR_LIVE_EVERY"], d["sync"]["ABSORB_LIVE_EVERY"]), (120, 120))   # 실시간 알림 중
        self.assertEqual(d["sync"]["LEASE_SECS"], 120)

    def test_game_log(self):
        """웹 플레이 기록(web/src/net/gameLog.ts)이 읽는 숫자 (이슈 #75)"""
        g = self.data["game_log"]
        self.assertEqual(g["KINDS"], list(net_game_log.KINDS))
        self.assertEqual((g["QUEUE_MAX"], g["SEND_MAX"], g["DATA_MAX"]), (1000, 20, 1500))
        self.assertEqual((g["FIRST_MS"], g["EVERY_MS"]), (60_000, 300_000))
        self.assertEqual(g["CID_RE"], net_game_log.CID_RE.pattern)
        self.assertEqual(g["BATCHES"], [1, 10])

    def test_cosmetics_have_relative_files_only(self):
        d = self.data
        self.assertEqual(d["defaults"], {"DEFAULT_SKIN": "green", "DEFAULT_FONT": "default", "RENT_PRICE": 10000,
                                         "RENT_DAYS": 7, "RENT_SECS": 7 * 86400, "RENT_KINDS": ["skin", "effect"]})
        by_id = {s["id"]: s for s in d["skins"]}
        self.assertEqual(by_id["green"]["files"], {"normal": None, "mini": None})
        self.assertEqual(by_id["study"]["files"]["normal"], "skins/study_normal_sheet.png")
        self.assertIn("price", by_id["study"]["data"])
        font = next(f for f in d["fonts"] if f["id"] == "dohyeon")
        self.assertEqual(font["files"]["font"], "fonts/DoHyeon-Regular.ttf")
        for e in d["effects"]:
            for p in e["files"].values():
                self.assertTrue(p is None or p.startswith("effects/"), p)

    def test_content_and_pet_rules(self):
        """서버 콘텐츠·펫 합치기(웹 content.ts, animals.ts)가 읽는 규칙과 내장 작물 그림"""
        d = self.data
        c = d["content"]
        self.assertEqual(c["SLOTS"], {k: list(v) for k, v in content.SLOTS.items()})
        self.assertEqual(c["REQUIRED"]["effect"], ["normal", "mini"])
        self.assertEqual((c["MAX_PRICE"], c["MAX_NAME"], c["MAX_CROP_NAME"]), (10 ** 12, 40, 20))
        self.assertEqual(c["STAGE_SLOTS"], ["seed", None, "growing", "harvest"])
        self.assertEqual(c["ID_RE"], content.ID_RE.pattern)
        self.assertEqual(c["SPROUT_FILE"], "images/sprout.png")
        self.assertEqual(d["crops"][1]["files"]["harvest"], "images/rice_4_harvest.png")
        p = d["pets"]
        self.assertEqual((p["MOTIONS"], p["SHEET"]), (list(net_pets.MOTIONS), net_pets.SHEET))
        self.assertEqual(p["SHEET_RE"], net_pets.SHEET_RE.pattern)

    def test_animals_from_builtin_list(self):
        animals = self.data["animals"]
        self.assertTrue(animals)
        self.assertTrue(all({"id", "name", "weight"} <= set(a) for a in animals))

    def test_plain_json_values(self):
        for path, v in walk(self.data):
            self.assertNotIsInstance(v, (tuple, set, pathlib.PurePath, bytes), path)
            self.assertTrue(v is None or isinstance(v, (str, int, float, bool, list, dict)), path)
            if isinstance(v, str):
                if not path.endswith("_RE"):                    # 정규식(ARCADE_DAY_RE 의 \d 등)은 역슬래시가 글자 그대로 들어감
                    self.assertNotIn("\\", v, path)
                self.assertNotIn(":/", v.replace("https://", ""), path)     # 컴퓨터 절대 경로가 섞이지 않음
            if isinstance(v, dict):
                self.assertTrue(all(isinstance(k, str) for k in v), path)
        json.dumps(self.data, ensure_ascii=False)

    def test_same_input_same_text(self):
        a = self.mod.dump(self.mod.build())
        b = self.mod.dump(self.mod.build())
        self.assertEqual(a, b)
        self.assertEqual(json.loads(a), self.data)
        self.assertTrue(a.endswith("\n"))

    def test_committed_file_is_current(self):
        """커밋된 web/src/data/game-data.json 이 지금 파이썬 숫자와 같아야 함 (scripts/check.py 도 봄)"""
        self.assertIsNone(self.mod.stale_message(), self.mod.stale_message())

    def test_no_qt_import(self):
        """뽑는 스크립트는 화면 라이브러리(PySide6)를 불러오지 않음"""
        code = ("import importlib.util,sys\n"
                f"s=importlib.util.spec_from_file_location('e', r'{ROOT / 'scripts' / 'export_web_data.py'}')\n"
                "m=importlib.util.module_from_spec(s); s.loader.exec_module(m); m.build()\n"
                "sys.exit(1 if any(k.split('.')[0]=='PySide6' for k in sys.modules) else 0)\n")
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
