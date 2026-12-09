"""서버 펫 - Qt 없는 부분 테스트: 동물 목록 바꿔 끼우기(core.animals.set_animals / apply_server), 숨긴 펫이 뽑기와 도감 전체 수에서
빠지는지, 목록에서 사라진 펫이 저장 기록에 남는지, 서버 캐시의 시트 그림·지문·주소 버전, 펫 올리기 스크립트의 계획.
진짜 서버에는 닿지 않습니다 (가짜 서버 net_fake). resources/animals 는 읽기만 합니다."""
import importlib.util
import json
import os
import random
import shutil
import struct
import tempfile
import unittest
import zlib

from net_fake import FakeSupabase

from ssalmeok.core import animals
from ssalmeok.core.farm import clean_farm, new_farm
from ssalmeok.core.game import Game
from ssalmeok.core.petfiles import PetError, png_info_bytes, sha_of
from ssalmeok.net import pets as P
from ssalmeok.net.client import Client
from ssalmeok.paths import resource_path
from ssalmeok.view import gacha as vg

KEY = "sb_publishable_test"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def make_gif(w=32, h=32, frames=3, seed=0):
    out = bytearray(b"GIF89a" + struct.pack("<HHBBB", w, h, 0x80, 0, 0) + b"\x00\x00\x00\xff\xff\xff")
    out += b"\x21\xfe\x01" + bytes([seed & 0xFF]) + b"\x00"             # 주석 (내용을 다르게)
    for _ in range(frames):
        out += b"\x21\xf9\x04\x00\x0a\x00\x00\x00"
        out += b"\x2c" + struct.pack("<HHHHB", 0, 0, 1, 1, 0)
        out += b"\x02\x02\x44\x01\x00"
    return bytes(out + b"\x3b")


def make_png(w=96, h=96):
    raw = b"".join(b"\x00" + b"\x00\x00\x00\x00" * w for _ in range(h))
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def server_pet(aid, hidden=False, **kw):
    """PetCache.animals 모양 서버 펫"""
    return dict({"id": aid, "name": f"서버 {aid}", "weight": 1.0, "hidden": hidden, "files": {}, "server": True,
                 "rev": 1}, **kw)


class RestoreAnimals(unittest.TestCase):
    def setUp(self):
        self.addCleanup(self._restore)

    @staticmethod
    def _restore():
        animals.apply_server([])
        animals.reload()


class SetAnimalsTest(RestoreAnimals):
    def test_set_animals_in_place_keeps_extra_keys(self):
        lst, by_id = animals.ANIMALS, animals.ANIMAL_BY_ID
        gen = animals.generation()
        animals.set_animals([{"id": "a", "name": "", "weight": "x", "files": {"walk": "/p"}, "hidden": True, "rev": 3},
                             {"id": "a", "name": "겹침"}, {"name": "id 없음"}, "junk", {"id": 7, "weight": -1}])
        self.assertIs(animals.ANIMALS, lst)
        self.assertIs(animals.ANIMAL_BY_ID, by_id)
        self.assertEqual([a["id"] for a in lst], ["a", "7"])
        self.assertEqual(by_id["a"], {"id": "a", "name": "a", "weight": 1.0, "files": {"walk": "/p"}, "hidden": True,
                                      "rev": 3})
        self.assertEqual(by_id["7"]["weight"], 1.0)
        self.assertGreater(animals.generation(), gen)

    def test_apply_server_merges_and_reports_changes(self):
        n = len(animals.BUILTIN)
        first = animals.BUILTIN[0]["id"]
        gen = animals.generation()
        self.assertEqual(animals.apply_server([]), [])                      # 처음: 바뀐 것 없음
        self.assertEqual(animals.generation(), gen)
        got = animals.apply_server([server_pet("zz_owl"), server_pet(first, name="서버가 이김")])
        self.assertEqual(got, sorted(["zz_owl", first]))
        self.assertEqual(len(animals.ANIMALS), n + 1)
        self.assertEqual(animals.ANIMALS[0]["name"], "서버가 이김")             # 같은 id 는 그 자리에서 서버 것
        self.assertEqual(animals.ANIMALS[-1]["id"], "zz_owl")
        gen = animals.generation()
        self.assertEqual(animals.apply_server([server_pet("zz_owl"), server_pet(first, name="서버가 이김")]), [])
        self.assertEqual(animals.generation(), gen)                         # 같으면 그대로
        self.assertEqual(animals.apply_server([server_pet("zz_owl", hidden=True)]), sorted(["zz_owl", first]))
        self.assertTrue(animals.ANIMAL_BY_ID["zz_owl"]["hidden"])
        self.assertNotEqual(animals.ANIMALS[0]["name"], "서버가 이김")          # 서버에서 빠지면 내장 펫으로 돌아옴

    def test_reload_keeps_server_pets(self):
        animals.apply_server([server_pet("zz_owl")])
        animals.reload()                                                    # 디버그 창에서 animals.json 을 고친 뒤
        self.assertIn("zz_owl", animals.ANIMAL_BY_ID)


class HiddenTest(RestoreAnimals):
    def setUp(self):
        super().setUp()
        animals.set_animals([{"id": "cat", "name": "고양이"}, {"id": "dog", "name": "강아지"},
                             {"id": "owl", "name": "부엉이", "hidden": True, "weight": 1000}])

    def test_pull_never_gives_hidden(self):
        g = Game(new_farm(), rng=random.Random(1))
        g.gems = 10 ** 9
        got = set()
        for _ in range(400):
            res = g.do_pull()
            if res["kind"] == "animal":
                got.add(res["id"])
        self.assertEqual(got, {"cat", "dog"})

    def test_pull_with_everything_hidden_gives_coins(self):
        """뽑을 동물이 없으면 동물 몫도 코인 (보석 몫은 그대로)"""
        animals.set_animals([{"id": "owl", "name": "부엉이", "hidden": True}])
        g = Game(new_farm(), rng=random.Random(2))
        g.gems = 10 ** 6
        kinds = {g.do_pull()["kind"] for _ in range(60)}
        self.assertEqual(kinds, {"coin", "gem"})

    def test_dex_and_total(self):
        g = Game(new_farm(), rng=random.Random(3))
        self.assertEqual([c["id"] for c in vg.dex_cells(g.farm, False)], ["cat", "dog"])
        self.assertEqual((vg.pull_info(g)["got"], vg.pull_info(g)["total"]), (0, 2))
        g.farm["animals"].update({"owl": 1, "cat": 2})                       # 숨기기 전에 뽑아 둔 사람
        self.assertEqual([c["id"] for c in vg.dex_cells(g.farm, False)], ["cat", "dog", "owl"])
        self.assertEqual((vg.pull_info(g)["got"], vg.pull_info(g)["total"]), (2, 3))
        self.assertEqual(g.toggle_animal(False, "owl"), "on")              # 가진 숨긴 펫은 계속 켤 수 있음

    def test_hidden_counts_in_dup_exchange(self):
        g = Game(new_farm())
        g.farm["animals"].update({"owl": 3})
        self.assertEqual(g.dup_count(), 2)


class UnknownIdTest(RestoreAnimals):
    def test_farm_keeps_unknown_ids(self):
        farm = new_farm()
        farm["animals"] = {"cat": 1, "gone_pet": 2}
        farm["animal_on"] = ["gone_pet", "cat"]
        farm["walk_on"] = ["gone_pet"]
        back = clean_farm(json.loads(json.dumps(farm)), strict=True)
        self.assertEqual(back["animals"], {"cat": 1, "gone_pet": 2})
        self.assertEqual(back["animal_on"], ["gone_pet", "cat"])
        self.assertEqual(back["walk_on"], ["gone_pet"])

    def test_views_skip_unknown_and_free_slots(self):
        animals.set_animals([{"id": "cat", "name": "고양이"}, {"id": "dog", "name": "강아지"}])
        g = Game(new_farm())
        f = g.farm
        f["animals"] = {"cat": 1, "dog": 1, "gone_pet": 1}
        f["animal_slots"] = 1
        f["animal_on"] = ["gone_pet"]
        self.assertEqual([c["id"] for c in vg.dex_cells(f, False)], ["cat", "dog"])     # 안 보이지만 깨지지 않음
        self.assertEqual(vg.dex_modes(f)[0][1], 0)                                      # 안 보이는 동물은 세지 않음
        self.assertEqual(vg.pull_info(g)["got"], 2)
        self.assertEqual(g.toggle_animal(False, "cat"), "on")              # 안 보이는 펫이 차지한 칸을 비우고 켬
        self.assertEqual(f["animal_on"], ["cat"])
        self.assertEqual(f["animals"]["gone_pet"], 1)                       # 가진 기록은 그대로
        self.assertEqual(g.toggle_animal(False, "dog"), "full")
        self.assertIsNotNone(vg.result_lines({"kind": "animal", "id": "gone_pet", "count": 1}))
        animals.apply_server([server_pet("gone_pet")])                       # 다시 나타나면 보임
        self.assertIn("gone_pet", [c["id"] for c in vg.dex_cells(f, False)])


class SheetCacheTest(unittest.TestCase):
    """서버 펫 캐시: 시트 그림, 지문, 주소 버전, 숨기기만 바뀌면 다시 받지 않기"""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="ssalmeok_pets_")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.srv = FakeSupabase()
        self.addCleanup(self.srv.close)
        self.cache = P.PetCache(self.dir, Client(self.srv.url, KEY, sleep=lambda s: None, retries=0))
        self.files = {"bear/bear_sheet.png": make_png(), "fox/fox_walk_32px.gif": make_gif(seed=1),
                      "fox/fox_idle_32px.gif": make_gif(seed=2), "fox/fox_rest_32px.gif": make_gif(seed=3)}
        self.rows = [
            {"id": "bear", "name": "곰", "weight": 1, "status": "active", "rev": 1, "fps": None,
             "motions": {"sheet": {"path": "bear/bear_sheet.png", "sha": sha_of(self.files["bear/bear_sheet.png"]),
                                   "frames": {"walk": 4}, "fps": {"walk": 10}}}},
            {"id": "fox", "name": "여우", "weight": 0.5, "status": "active", "rev": 1, "fps": None,
             "motions": {m: {"path": f"fox/fox_{m}_32px.gif", "size": 32, "frames": 3,
                             "sha": sha_of(self.files[f"fox/fox_{m}_32px.gif"])} for m in P.MOTIONS}}]
        self.srv.on("GET", "/rest/v1/pets", lambda r: (200, self.rows))

        def obj(req):
            key = req.path.split("/storage/v1/object/public/pets/", 1)[1]
            return (200, self.files[key]) if key in self.files else (404, {"message": "not found"})
        for key in self.files:
            self.srv.on("GET", f"/storage/v1/object/public/pets/{key}", obj)

    def downloads(self):
        return [r for r in self.srv.requests if r.path.startswith("/storage/")]

    def test_sheet_pet(self):
        res = self.cache.sync()
        self.assertEqual(sorted(res["updated"]), ["bear", "fox"])
        bear = {a["id"]: a for a in self.cache.animals()}["bear"]
        self.assertEqual(set(bear["files"]), {"sheet"})
        self.assertTrue(os.path.isfile(bear["files"]["sheet"]))
        self.assertEqual(bear["frames"], {"walk": 4})                       # 시트 자르기용 칸 수
        self.assertEqual(bear["fps"], {"walk": 10})
        fox = {a["id"]: a for a in self.cache.animals()}["fox"]
        self.assertEqual(fox["frames"], {"walk": 3, "idle": 3, "rest": 3})
        self.assertEqual(fox["rev"], 1)
        versions = {r.path.rsplit("/", 1)[1]: r.query.get("v") for r in self.downloads()}
        self.assertEqual(versions["fox_walk_32px.gif"], sha_of(self.files["fox/fox_walk_32px.gif"]))   # ?v=지문

    def add_bear_gifs(self):
        """곰에 시트와 모션 GIF 가 같이 있는 행 (예전에 올린 GIF 가 남은 펫)"""
        for i, m in enumerate(P.MOTIONS):
            key = f"bear/bear_{m}_32px.gif"
            self.files[key] = make_gif(seed=10 + i)
            self.srv.on("GET", f"/storage/v1/object/public/pets/{key}",
                        lambda r, k=key: (200, self.files[k]))
            self.rows[0]["motions"][m] = {"path": key, "size": 32, "frames": 3, "sha": sha_of(self.files[key])}

    def test_sheet_pet_skips_gifs(self):
        """시트가 있으면 GIF 는 받지 않음 (화면·편집기 모두 시트만 씀, 이슈 #198)"""
        self.add_bear_gifs()
        self.cache.sync()
        got = sorted(r.path.rsplit("/", 1)[1] for r in self.downloads() if "/bear/" in r.path)
        self.assertEqual(got, ["bear_sheet.png"])
        bear = {a["id"]: a for a in self.cache.animals()}["bear"]
        self.assertEqual(set(bear["files"]), {"sheet"})
        self.assertEqual(bear["frames"], {"walk": 4})
        self.assertEqual(P.plan_sync([P.parse_row(r) for r in self.rows], self.cache.load_index()["pets"],
                                     root=self.cache.root), [])                          # 다음 확인에도 다시 받지 않음
        self.assertEqual(self.cache.bad_files(), set())

    def test_old_cache_gifs_trimmed_without_redownload(self):
        """예전 앱이 시트 펫의 GIF 까지 받아 둔 캐시: 시트는 다시 받지 않고 GIF 칸과 파일만 치움"""
        self.add_bear_gifs()
        root = self.cache.root
        for key, data in self.files.items():                 # 예전 캐시: 모든 칸을 받아 둠
            dest = os.path.join(root, *key.split("/"))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, "wb") as f:
                f.write(data)
        bear = P.parse_row(self.rows[0])
        fox = P.parse_row(self.rows[1])
        index = {"version": P.INDEX_VERSION, "pets": {
            p["id"]: {"id": p["id"], "rev": 1, "files": {m: it["path"] for m, it in p["motions"].items()},
                      "shas": {m: it["sha"] for m, it in p["motions"].items()}, "frames": {}}
            for p in (bear, fox)}}
        self.cache._save_index(index)
        res = self.cache.sync()
        self.assertEqual(res["updated"], [])
        self.assertEqual(self.downloads(), [])
        entry = self.cache.load_index()["pets"]["bear"]
        self.assertEqual(set(entry["files"]), {"sheet"})
        self.assertEqual(set(entry["shas"]), {"sheet"})
        for m in P.MOTIONS:
            self.assertFalse(os.path.exists(os.path.join(root, "bear", f"bear_{m}_32px.gif")))
            self.assertTrue(os.path.exists(os.path.join(root, "fox", f"fox_{m}_32px.gif")))    # 시트 없는 펫은 그대로
        self.assertTrue(os.path.isfile(os.path.join(root, "bear", "bear_sheet.png")))
        self.assertIn("bear", {a["id"] for a in self.cache.animals()})

    def test_bad_paths_for_sheet(self):
        for path in ("bear/sheet.png", "bear/other_sheet.png", "bear/bear_sheet.gif", "bear/Bear_sheet.png", "x/bear_sheet.png"):
            with self.subTest(path):
                self.assertIsNone(P.parse_row({"id": "bear", "motions": {"sheet": {"path": path}}}))

    def test_sha_mismatch_not_cached(self):
        self.files["fox/fox_idle_32px.gif"] = make_gif(seed=99)            # 서버 정보와 다른 내용 (예전 캐시 등)
        res = self.cache.sync()
        self.assertIn("fox", res["failed"])
        self.assertNotIn("fox", [a["id"] for a in self.cache.animals()])

    def test_hide_does_not_redownload(self):
        self.cache.sync()
        n = len(self.downloads())
        self.rows[1] = dict(self.rows[1], status="hidden", rev=2)          # 숨기면 서버 rev 가 오름
        res = self.cache.sync()
        self.assertEqual(res["updated"], [])
        self.assertEqual(len(self.downloads()), n)
        self.assertTrue({a["id"]: a for a in self.cache.animals()}["fox"]["hidden"])
        self.files["fox/fox_walk_32px.gif"] = make_gif(seed=7)               # 그림을 바꾸면 다시 받음
        self.rows[1]["motions"]["walk"]["sha"] = sha_of(self.files["fox/fox_walk_32px.gif"])
        self.rows[1]["rev"] = 3
        self.assertEqual(self.cache.sync()["updated"], ["fox"])

    def test_failed_redownload_keeps_old_rev(self):
        self.cache.sync()
        self.rows[1] = json.loads(json.dumps(self.rows[1]))
        self.rows[1]["rev"] = 2
        self.rows[1]["motions"]["walk"]["sha"] = "0" * 16                    # 받을 수 없는 새 그림
        self.assertIn("fox", self.cache.sync()["failed"])
        self.assertIn("fox", P.plan_sync([P.parse_row(self.rows[1])], self.cache.load_index()["pets"],
                                         root=self.cache.root))              # 다음 확인 때 다시 시도

    def test_png_info(self):
        self.assertEqual(png_info_bytes(make_png(256, 96)), {"width": 256, "height": 96})
        with self.assertRaises(PetError):
            png_info_bytes(b"GIF89a....")
        with self.assertRaises(P.PetCacheError):
            P.check_sheet(make_png(5000, 10))


def load_push_pets():
    spec = importlib.util.spec_from_file_location("push_pets", os.path.join(ROOT, "scripts", "push_pets.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class PushPetsPlanTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pp = load_push_pets()
        cls.local = cls.pp.collect_local(resource_path("animals"))

    def test_collect_real_resources(self):
        by_id = {p["id"]: p for p in self.local}
        self.assertEqual([p["id"] for p in self.local], [a["id"] for a in animals.load_animals()])
        self.assertEqual([p["id"] for p in self.local if p["problem"]], [])
        self.assertEqual(set(by_id["bear_moon"]["motions"]), {"sheet"})                       # 시트만 있는 내장 펫
        self.assertEqual(by_id["bear_moon"]["motions"]["sheet"]["path"], "bear_moon/bear_moon_sheet.png")
        self.assertEqual(set(by_id["g_shiba"]["motions"]), {"walk", "idle", "rest"})
        self.assertEqual(by_id["g_shiba"]["weight"], 0.5)
        santa = by_id["jin_kosongi_santa"]["motions"]["walk"]
        self.assertEqual((santa["path"], santa["size"]), ("jin_kosongi_santa/jin_kosongi_santa_walk_64px.gif", 64))
        for p in self.local:                                                # 서버의 경로 규칙과 같음
            for e in p["motions"].values():
                self.assertRegex(e["path"], rf"^{p['id']}/{p['id']}_[a-z0-9_]+\.(gif|png)$")

    def test_plan(self):
        pp = self.pp
        local = [p for p in self.local if p["id"] in ("cat", "g_shiba", "g_fox", "g_cat")]
        shiba = next(p for p in local if p["id"] == "g_shiba")
        fox = next(p for p in local if p["id"] == "g_fox")
        rows = [{"id": "g_shiba", "name": shiba["name"], "weight": 0.5, "status": "hidden",
                 "motions": json.loads(json.dumps(shiba["motions"]))},
                {"id": "g_fox", "name": "고친 이름", "weight": fox["weight"], "motions": json.loads(json.dumps(fox["motions"]))},
                {"id": "g_cat", "name": "x", "weight": 1, "motions": {}}]
        rows[2]["motions"] = {}
        plan = {p["id"]: p for p in pp.plan_push(local, rows)}
        self.assertEqual(plan["cat"]["action"], "new")
        self.assertEqual(plan["cat"]["uploads"], ["cat/cat_sheet.png"])
        self.assertEqual(set(plan["cat"]["row"]), {"id", "name", "weight", "motions"})      # status 는 적지 않음
        self.assertEqual(plan["g_shiba"]["action"], "same")                 # 같으면 건너뜀 (숨김도 그대로)
        self.assertEqual(plan["g_fox"]["action"], "differs")                # 서버에서 고친 펫은 그대로 둠
        over = {p["id"]: p for p in pp.plan_push(local, rows, overwrite=True)}
        self.assertEqual(over["g_fox"]["action"], "update")
        self.assertEqual(over["g_fox"]["uploads"], [])                      # 그림은 지문이 같아 다시 올리지 않음
        self.assertEqual(len(over["g_cat"]["uploads"]), 3)
        bad = [dict(local[0], problem="그림이 없어요")]
        self.assertEqual(pp.plan_push(bad, [])[0]["action"], "skip")
        self.assertIn("합계", pp.summary(plan.values())[-1])

    def test_collect_problems(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        with open(os.path.join(tmp, "animals.json"), "w", encoding="utf-8") as f:
            json.dump([{"id": "Bad-Id", "name": "x"}, {"id": "empty", "name": "빈"}, {"id": "ok", "name": "좋음", "weight": 2}], f)
        os.makedirs(os.path.join(tmp, "ok"))
        with open(os.path.join(tmp, "ok", "ok_idle_32px.gif"), "wb") as f:
            f.write(make_gif())
        got = {p["id"]: p for p in self.pp.collect_local(tmp)}
        self.assertIn("서버 규칙", got["Bad-Id"]["problem"])
        self.assertIn("그림이 없어요", got["empty"]["problem"])
        self.assertEqual((got["ok"]["problem"], list(got["ok"]["motions"])), ("", ["idle"]))

    def test_dry_run_does_not_log_in(self):
        """--apply 가 없으면 목록만 읽고 로그인·올리기는 하지 않음 (가짜 서버)"""
        srv = FakeSupabase()
        self.addCleanup(srv.close)
        srv.on("GET", "/rest/v1/pets", (200, []))
        from unittest import mock
        with mock.patch.dict(os.environ, {"SSALMEOK_SUPABASE_URL": srv.url, "SSALMEOK_SUPABASE_KEY": KEY}), \
                mock.patch.object(self.pp, "login", side_effect=AssertionError("로그인하면 안 됨")), \
                mock.patch("sys.stdout"):
            self.assertEqual(self.pp.main([]), 0)
        self.assertEqual([(r.method, r.path) for r in srv.requests], [("GET", "/rest/v1/pets")])


if __name__ == "__main__":
    unittest.main()
