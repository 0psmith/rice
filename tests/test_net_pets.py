"""서버 펫(net/pets.py) 테스트: GIF 헤더(devtools 와 같은 결과), 행 정리(위험한 경로 거르기), 받을 펫 고르기,
캐시 맞추기(가짜 서버, 임시 저장 폴더), 오프라인, 내장 펫과 합치기, 숨긴 펫. resources/animals 는 읽기만 합니다."""
import json
import os
import shutil
import struct
import tempfile
import unittest

from net_fake import FakeSupabase

from ssalmeok.devtools import pets as devpets
from ssalmeok.net import pets as P
from ssalmeok.net.client import Client

KEY = "sb_publishable_test"


def make_gif(w=32, h=32, frames=3):
    out = bytearray(b"GIF89a" + struct.pack("<HHBBB", w, h, 0x80, 0, 0) + b"\x00\x00\x00\xff\xff\xff")
    out += b"\x21\xff\x0bNETSCAPE2.0\x03\x01\x00\x00\x00"
    for _ in range(frames):
        out += b"\x21\xf9\x04\x00\x0a\x00\x00\x00"
        out += b"\x2c" + struct.pack("<HHHHB", 0, 0, 1, 1, 0)
        out += b"\x02\x02\x44\x01\x00"
    return bytes(out + b"\x3b")


def pet_row(aid, rev=1, status="active", motions=("walk", "idle", "rest"), name=None, weight=1):
    return {"id": aid, "name": name or aid, "weight": weight, "status": status, "fps": 8, "rev": rev,
            "updated_at": "t", "motions": {m: {"path": f"{aid}/{aid}_{m}_32px.gif", "size": 32, "frames": 3}
                                           for m in motions}}


class GifTest(unittest.TestCase):
    def test_same_as_devtools(self):
        for data in (make_gif(), make_gif(64, 48, 7), make_gif(frames=1)):
            self.assertEqual(P.gif_info_bytes(data), devpets.gif_info_bytes(data))
        for bad in (b"", b"PNG...", make_gif()[:20]):
            with self.assertRaises(P.PetCacheError):
                P.gif_info_bytes(bad)

    def test_check_limits(self):
        with self.assertRaises(P.PetCacheError):
            P.check_gif(make_gif(1000, 32))
        with self.assertRaises(P.PetCacheError):
            P.check_gif(make_gif() + b"\0" * (P.MAX_GIF_BYTES + 1))


class RowTest(unittest.TestCase):
    def test_parse_row(self):
        p = P.parse_row(pet_row("cat", rev=3, status="hidden"))
        self.assertEqual((p["id"], p["rev"], p["status"], p["fps"]), ("cat", 3, "hidden", 8))
        self.assertEqual(set(p["motions"]), {"walk", "idle", "rest"})
        self.assertEqual(P.parse_row(dict(pet_row("cat"), status="weird"))["status"], "active")
        self.assertEqual(P.parse_row(dict(pet_row("cat"), weight=-1))["weight"], 1.0)

    def test_rejects_bad_rows_and_paths(self):
        self.assertIsNone(P.parse_row({"id": "Cat!", "motions": {}}))
        self.assertIsNone(P.parse_row({"id": "../x", "motions": {}}))
        self.assertIsNone(P.parse_row("junk"))
        bad_paths = ["../cat/a.gif", "dog/a.gif", "cat/../../a.gif", "cat/a.png", "cat/sub/a.gif", "/cat/a.gif",
                     "cat/.hidden.gif", "cat\\a.gif", None]
        for path in bad_paths:
            with self.subTest(path):
                self.assertIsNone(P.parse_row({"id": "cat", "motions": {"walk": {"path": path}}}))
        p = P.parse_row({"id": "cat", "motions": {"walk": {"path": "cat/cat_walk_32px.gif"}, "fly": {"path": "cat/x.gif"},
                                                  "idle": {"path": "../x.gif"}}})
        self.assertEqual(list(p["motions"]), ["walk"])

    def test_plan_sync(self):
        pets = [P.parse_row(pet_row(a, rev=r)) for a, r in (("a", 1), ("b", 2), ("c", 1), ("d", 1))]
        files = {m: f"x/x_{m}_32px.gif" for m in P.MOTIONS}
        index = {"a": {"rev": 1, "files": {m: f"a/a_{m}_32px.gif" for m in P.MOTIONS}},
                 "b": {"rev": 1, "files": {m: f"b/b_{m}_32px.gif" for m in P.MOTIONS}},
                 "c": {"rev": 1, "files": files}}
        self.assertEqual(P.plan_sync(pets, index, exists=lambda p: True), ["b", "c", "d"])
        self.assertEqual(P.plan_sync(pets[:1], index, exists=lambda p: False), ["a"])     # 파일이 없어짐


class MergeTest(unittest.TestCase):
    def test_merge(self):
        builtin = [{"id": "cat", "name": "고양이", "weight": 1.0}, {"id": "dog", "name": "강아지", "weight": 1.0}]
        server = [{"id": "dog", "name": "새 강아지", "weight": 2.0, "hidden": False, "files": {}},
                  {"id": "owl", "name": "부엉이", "weight": 0.5, "hidden": True, "files": {}}]
        got = P.merge_animals(builtin, server)
        self.assertEqual([a["id"] for a in got], ["cat", "dog", "owl"])
        self.assertEqual(got[1]["name"], "새 강아지")
        self.assertFalse(got[0]["hidden"])
        self.assertEqual([a["id"] for a in P.gacha_pool(got)], ["cat", "dog"])
        self.assertNotIn("hidden", builtin[0])                  # 원래 목록은 바꾸지 않음


class CacheTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="ssalmeok_pets_")
        self.srv = FakeSupabase()
        self.client = Client(self.srv.url, KEY, sleep=lambda s: None, retries=0)
        self.cache = P.PetCache(self.dir, self.client)
        self.rows = [pet_row("owl"), pet_row("cat", name="서버 고양이", weight=3)]
        self.srv.on("GET", "/rest/v1/pets", lambda r: (200, self.rows))
        self.gifs = {}
        for aid in ("owl", "cat"):
            for m in P.MOTIONS:
                self.gifs[f"{aid}/{aid}_{m}_32px.gif"] = make_gif(frames=4)

        def obj(req):
            key = req.path.split("/storage/v1/object/public/pets/", 1)[1]
            return (200, self.gifs[key]) if key in self.gifs else (404, {"message": "not found"})
        for key in list(self.gifs) + ["owl/bad.gif"]:
            self.srv.on("GET", f"/storage/v1/object/public/pets/{key}", obj)

    def tearDown(self):
        self.srv.close()
        shutil.rmtree(self.dir, ignore_errors=True)

    def downloads(self):
        return [r for r in self.srv.requests if r.path.startswith("/storage/")]

    def test_reuse_bundled_files(self):
        """지문이 같은 내장 파일은 내려받지 않고 복사, 다르거나 없으면 내려받음"""
        bundled = os.path.join(self.dir, "bundled")
        for key, data in self.gifs.items():
            os.makedirs(os.path.join(bundled, key.split("/")[0]), exist_ok=True)
            with open(os.path.join(bundled, *key.split("/")), "wb") as f:
                f.write(data if key.startswith("owl/") else b"GIF89a-old")
        for r in self.rows:
            for m, it in r["motions"].items():
                it["sha"] = P.sha_of(self.gifs[it["path"]])
        cache = P.PetCache(self.dir, self.client, bundled=bundled)
        res = cache.sync()
        self.assertEqual(sorted(res["updated"]), ["cat", "owl"])
        self.assertEqual(cache.reused, 3)                               # owl 3개는 내장 파일
        self.assertEqual(sorted(r.path.rsplit("/", 1)[1] for r in self.downloads()),
                         sorted(f"cat_{m}_32px.gif" for m in P.MOTIONS))  # cat 은 내용이 달라 내려받음
        with open(os.path.join(self.dir, "pets", "owl", "owl_walk_32px.gif"), "rb") as f:
            self.assertEqual(f.read(), self.gifs["owl/owl_walk_32px.gif"])

    def test_sync_and_cache(self):
        res = self.cache.sync()
        self.assertFalse(res["offline"])
        self.assertEqual(sorted(res["updated"]), ["cat", "owl"])
        self.assertEqual(len(self.downloads()), 6)
        for r in self.downloads():
            self.assertNotIn("authorization", r.headers)
        path = os.path.join(self.dir, "pets", "owl", "owl_walk_32px.gif")
        with open(path, "rb") as f:
            self.assertEqual(f.read(), self.gifs["owl/owl_walk_32px.gif"])
        with open(os.path.join(self.dir, "pets", "index.json"), encoding="utf-8") as f:
            idx = json.load(f)
        self.assertEqual(idx["pets"]["owl"]["frames"], {"walk": 4, "idle": 4, "rest": 4})
        # 두 번째: 바뀐 것이 없으면 그림을 다시 받지 않음
        res = self.cache.sync()
        self.assertEqual(res["updated"], [])
        self.assertEqual(len(self.downloads()), 6)
        # rev 가 오르면 그 펫만 다시
        self.rows[0] = pet_row("owl", rev=2)
        res = self.cache.sync()
        self.assertEqual(res["updated"], ["owl"])
        self.assertEqual(len(self.downloads()), 9)

    def test_animals_and_merge(self):
        self.rows[0] = pet_row("owl", status="hidden")
        self.cache.sync()
        animals = {a["id"]: a for a in self.cache.animals()}
        self.assertTrue(animals["owl"]["hidden"])
        self.assertFalse(animals["cat"]["hidden"])
        self.assertEqual(animals["cat"]["fps"], {"walk": 8, "idle": 8, "rest": 8})
        self.assertTrue(os.path.isfile(animals["cat"]["files"]["walk"]))
        self.assertEqual(animals["cat"]["dir"], os.path.join(self.dir, "pets", "cat"))
        merged = self.cache.merged([{"id": "cat", "name": "고양이", "weight": 1.0},
                                    {"id": "dog", "name": "강아지", "weight": 1.0}])
        self.assertEqual([a["id"] for a in merged], ["cat", "dog", "owl"])
        self.assertEqual((merged[0]["name"], merged[0]["weight"]), ("서버 고양이", 3.0))
        self.assertEqual([a["id"] for a in P.gacha_pool(merged)], ["cat", "dog"])

    def test_metadata_updates_without_redownload(self):
        self.cache.sync()
        self.rows[1] = pet_row("cat", name="이름만 바뀜", status="hidden")
        self.cache.sync()
        self.assertEqual(len(self.downloads()), 6)
        cat = {a["id"]: a for a in self.cache.animals()}["cat"]
        self.assertEqual(cat["name"], "이름만 바뀜")
        self.assertTrue(cat["hidden"])

    def test_bad_gif_not_cached(self):
        self.gifs["owl/owl_idle_32px.gif"] = b"not a gif"
        res = self.cache.sync()
        self.assertIn("owl", res["failed"])
        self.assertEqual(res["updated"], ["cat"])
        self.assertNotIn("owl", [a["id"] for a in self.cache.animals()])
        self.assertFalse(os.path.exists(os.path.join(self.dir, "pets", "owl", "owl_walk_32px.gif")))  # 하나도 안 씀
        self.gifs["owl/owl_idle_32px.gif"] = make_gif()
        self.assertEqual(self.cache.sync()["updated"], ["owl"])                                       # 다음에 다시

    def test_missing_file_404(self):
        del self.gifs["cat/cat_rest_32px.gif"]
        res = self.cache.sync()
        self.assertIn("cat", res["failed"])

    def test_offline_keeps_cache(self):
        self.cache.sync()
        before = self.cache.animals()
        offline = P.PetCache(self.dir, Client("http://127.0.0.1:9", KEY, retries=0, timeout=1))
        from unittest import mock
        with mock.patch.object(offline.client, "_once", side_effect=ConnectionRefusedError()):
            res = offline.sync()
        self.assertTrue(res["offline"])
        self.assertEqual(offline.animals(), before)

    def test_removed_from_server_becomes_hidden(self):
        self.cache.sync()
        self.rows = [pet_row("cat")]
        res = self.cache.sync()
        self.assertEqual(res["gone"], ["owl"])
        owl = {a["id"]: a for a in self.cache.animals()}["owl"]
        self.assertTrue(owl["hidden"])                          # 가진 사람에게는 계속 보이게 남김
        self.rows = [pet_row("cat"), pet_row("owl")]
        self.cache.sync()
        self.assertFalse({a["id"]: a for a in self.cache.animals()}["owl"]["hidden"])

    def test_deleted_file_redownloaded(self):
        self.cache.sync()
        os.remove(os.path.join(self.dir, "pets", "cat", "cat_idle_32px.gif"))
        self.assertNotIn("cat", [a["id"] for a in self.cache.animals()])
        self.assertEqual(self.cache.sync()["updated"], ["cat"])


if __name__ == "__main__":
    unittest.main()
