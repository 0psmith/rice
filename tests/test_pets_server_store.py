"""서버 펫 저장할 곳(net/pet_store.ServerPetStore) 테스트: 가짜 Supabase(pets 표와 pets 버킷을 흉내)에 대고
목록(숨긴 펫 포함, 미리보기 캐시), 새 펫(그림 올리기 -> 행 insert 모양), 수정(바꾼 모션만 올리고 나머지는 그대로),
id 바꾸기 거절, 지우기 대신 숨기기, 오류를 한국어로 바꾸기. 진짜 서버에는 닿지 않습니다."""
import json
import os
import shutil
import struct
import tempfile
import unittest
import urllib.parse

from net_fake import FakeSupabase

from ssalmeok.core.petfiles import PetError, sha_of
from ssalmeok.net import pet_store as S
from ssalmeok.net.client import ApiError, AuthError, Client, NetError, parse_error

KEY = "sb_publishable_test"


def make_gif(w=32, h=32, frames=3, seed=0):
    out = bytearray(b"GIF89a" + struct.pack("<HHBBB", w, h, 0x80, 0, 0) + b"\x00\x00\x00\xff\xff\xff")
    out += b"\x21\xfe\x01" + bytes([seed & 0xFF]) + b"\x00"
    for _ in range(frames):
        out += b"\x21\xf9\x04\x00\x0a\x00\x00\x00" + b"\x2c" + struct.pack("<HHHHB", 0, 0, 1, 1, 0) + b"\x02\x02\x44\x01\x00"
    return bytes(out + b"\x3b")


class FakePetServer:
    """pets 표와 pets 버킷을 흉내 내는 가짜 서버 (FakeSupabase 위에). admin=False 면 RLS 처럼 막음"""

    def __init__(self):
        self.srv = FakeSupabase()
        self.srv._answer = self.answer
        self.rows = {}
        self.objects = {}
        self.admin = True
        self.fail = {}                  # (method, path 앞부분) -> (상태, 본문)

    def close(self):
        self.srv.close()

    @property
    def url(self):
        return self.srv.url

    @property
    def requests(self):
        return self.srv.requests

    def answer(self, req):
        for (method, prefix), resp in self.fail.items():
            if req.method == method and req.path.startswith(prefix):
                return resp[0], resp[1], None
        if req.path == "/rest/v1/pets":
            return self.table(req)
        if req.path.startswith("/storage/v1/object/public/pets/"):
            key = urllib.parse.unquote(req.path.split("/storage/v1/object/public/pets/", 1)[1])
            return (200, self.objects[key], None) if key in self.objects else (404, {"message": "not found"}, None)
        if req.method == "POST" and req.path.startswith("/storage/v1/object/pets/"):
            if not self.admin:
                return 400, {"statusCode": "403", "error": "Unauthorized",
                             "message": "new row violates row-level security policy"}, None
            key = urllib.parse.unquote(req.path.split("/storage/v1/object/pets/", 1)[1])
            self.objects[key] = req.body
            return 200, {"Key": f"pets/{key}"}, None
        return 404, {"message": "no route"}, None

    def table(self, req):
        if req.method == "GET":
            rows = sorted(self.rows.values(), key=lambda r: r["id"])
            want = req.query.get("id")
            if want:
                rows = [r for r in rows if f"eq.{r['id']}" == want]
            return 200, rows, None
        if req.method == "POST":
            if not self.admin:
                return 403, {"code": "42501", "message": 'new row violates row-level security policy for table "pets"'}, None
            for row in req.json():
                if row["id"] in self.rows:
                    return 409, {"code": "23505", "message": "duplicate key value violates unique constraint"}, None
                self.rows[row["id"]] = dict({"status": "active", "fps": None}, **row, rev=1)
            return 201, None, None
        if req.method == "PATCH":
            aid = req.query["id"].split(".", 1)[1]
            if not self.admin or aid not in self.rows:
                return 200, [], None                    # RLS: 고칠 수 있는 줄이 없음
            row = self.rows[aid]
            row.update(req.json())
            row["rev"] += 1
            return 200, [row], None
        return 405, {"message": "no"}, None


class FakeAuth:
    logged_in = True
    user_id = "u1"


class StoreCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ssalmeok_petstore_")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.fake = FakePetServer()
        self.addCleanup(self.fake.close)
        self.client = Client(self.fake.url, KEY, token=lambda force=False: "user-token", retries=0, sleep=lambda s: None)
        self.store = S.ServerPetStore(self.client, FakeAuth(), save_dir=os.path.join(self.tmp, "save"))
        self.src = os.path.join(self.tmp, "src")
        os.makedirs(self.src)
        self.gifs = {}
        for i, m in enumerate(("walk", "idle", "rest")):
            self.gifs[m] = self.write(f"{m}_pic.gif", make_gif(frames=i + 2, seed=i))

    def write(self, name, data):
        p = os.path.join(self.src, name)
        with open(p, "wb") as f:
            f.write(data)
        return p

    def reqs(self, method=None, prefix=""):
        return [r for r in self.fake.requests if (method is None or r.method == method) and r.path.startswith(prefix)]


class ServerStoreTest(StoreCase):
    def test_add_uploads_then_inserts(self):
        row = self.store.add("t_dog", " 새 강아지 ", "0.3", self.gifs)
        ups = self.reqs("POST", "/storage/v1/object/pets/")
        self.assertEqual([r.path for r in ups], [f"/storage/v1/object/pets/t_dog/t_dog_{m}_32px.gif" for m in ("walk", "idle", "rest")])
        for r in ups:
            self.assertEqual(r.headers["content-type"], "image/gif")
            self.assertEqual(r.headers["x-upsert"], "true")
            self.assertEqual(r.headers["authorization"], "Bearer user-token")
            self.assertEqual(r.headers["cache-control"], f"max-age={S.CACHE_SECONDS}")
        ins = self.reqs("POST", "/rest/v1/pets")
        self.assertEqual(len(ins), 1)
        body = ins[0].json()
        self.assertEqual(len(body), 1)
        sent = body[0]
        self.assertEqual(set(sent), {"id", "name", "weight", "motions"})     # 서버가 받는 열만 (status/rev 없음)
        self.assertEqual((sent["id"], sent["name"], sent["weight"]), ("t_dog", "새 강아지", 0.3))
        with open(self.gifs["idle"], "rb") as f:
            idle = f.read()
        self.assertEqual(sent["motions"]["idle"], {"path": "t_dog/t_dog_idle_32px.gif", "size": 32, "frames": 3,
                                                   "sha": sha_of(idle)})
        self.assertEqual(self.fake.objects["t_dog/t_dog_idle_32px.gif"], idle)
        self.assertEqual(row["id"], "t_dog")
        # 목록: 미리보기 그림이 캐시에 받아짐
        rows = self.store.list()
        self.assertEqual([r["id"] for r in rows], ["t_dog"])
        self.assertTrue(all(os.path.isfile(rows[0]["files"][m]) for m in ("walk", "idle", "rest")))
        self.assertIsNone(rows[0]["files"]["sheet"])
        self.assertFalse(rows[0]["hidden"])

    def test_add_checks_before_network(self):
        cases = [("Bad Id", "이름", "1", self.gifs, "영문 소문자"),
                 ("ok", "", "1", self.gifs, "이름"),
                 ("ok", "이름", "0", self.gifs, "0보다"),
                 ("ok", "이름", "5000", self.gifs, "1000"),
                 ("ok", "가" * 41, "1", self.gifs, "40자"),
                 ("a" * 33, "이름", "1", self.gifs, "32자"),
                 ("ok", "이름", "1", {"walk": self.gifs["walk"]}, "세 모션")]
        for aid, name, w, src, word in cases:
            with self.subTest(aid=aid, name=name, w=w):
                with self.assertRaises(PetError) as cm:
                    self.store.add(aid, name, w, src)
                self.assertIn(word, str(cm.exception))
        bad = self.write("bad.gif", b"not a gif")
        with self.assertRaises(PetError):
            self.store.add("ok", "이름", "1", dict(self.gifs, rest=bad))
        self.assertEqual(self.reqs("POST"), [])                              # 아무것도 올리지 않음

    def test_add_existing_id(self):
        self.store.add("t_dog", "강아지", "", self.gifs)
        with self.assertRaises(PetError) as cm:
            self.store.add("t_dog", "또", "", self.gifs)
        self.assertIn("이미", str(cm.exception))
        self.assertEqual(len(self.reqs("POST", "/storage/")), 3)            # 두 번째는 올리기 전에 멈춤

    def test_update_only_changed_motion(self):
        self.store.add("t_dog", "강아지", "", self.gifs)
        before = json.loads(json.dumps(self.fake.rows["t_dog"]["motions"]))
        self.fake.rows["t_dog"]["motions"]["sheet"] = {"path": "t_dog/t_dog_sheet.png", "sha": "ab" * 8}
        n = len(self.reqs("POST", "/storage/"))
        big = self.write("big_rest.gif", make_gif(64, 64, frames=5, seed=9))
        got = self.store.update("t_dog", "t_dog", "새 이름", "2", {"rest": big})
        ups = self.reqs("POST", "/storage/")[n:]
        self.assertEqual([r.path for r in ups], ["/storage/v1/object/pets/t_dog/t_dog_rest_64px.gif"])
        patch = self.reqs("PATCH", "/rest/v1/pets")[-1]
        self.assertEqual(patch.query["id"], "eq.t_dog")
        body = patch.json()
        self.assertEqual(set(body), {"name", "weight", "motions"})
        self.assertEqual((body["name"], body["weight"]), ("새 이름", 2))
        self.assertEqual(body["motions"]["walk"], before["walk"])           # 안 바꾼 모션 그대로
        self.assertEqual(body["motions"]["sheet"]["path"], "t_dog/t_dog_sheet.png")
        self.assertEqual((body["motions"]["rest"]["size"], body["motions"]["rest"]["frames"]), (64, 5))
        self.assertEqual(got["id"], "t_dog")
        self.assertEqual(self.fake.rows["t_dog"]["rev"], 2)

    def test_update_refuses_rename(self):
        self.store.add("t_dog", "강아지", "", self.gifs)
        with self.assertRaises(PetError) as cm:
            self.store.update("t_dog", "t_cat", "강아지", "", {})
        self.assertIn("바꿀 수 없어요", str(cm.exception))
        self.assertEqual(self.reqs("PATCH"), [])
        self.assertFalse(S.ServerPetStore.can_rename)

    def test_hide_and_unhide_instead_of_delete(self):
        self.store.add("t_dog", "강아지", "", self.gifs)
        self.store.set_hidden("t_dog", True)
        self.assertEqual(self.reqs("PATCH", "/rest/v1/pets")[-1].json(), {"status": "hidden"})
        rows = self.store.list()
        self.assertTrue(rows[0]["hidden"])
        self.assertIn("숨김", rows[0]["note"])
        self.store.set_hidden("t_dog", False)
        self.assertEqual(self.reqs("PATCH", "/rest/v1/pets")[-1].json(), {"status": "active"})
        self.assertEqual(self.reqs("DELETE"), [])
        with self.assertRaises(PetError):
            self.store.delete("t_dog")                                       # 서버 펫은 지우지 않음
        self.assertTrue(S.ServerPetStore.hide_only)

    def test_no_permission(self):
        self.fake.admin = False
        with self.assertRaises(PetError) as cm:
            self.store.add("t_dog", "강아지", "", self.gifs)                # 버킷 RLS (400 + statusCode 403)
        self.assertEqual(str(cm.exception), S.NO_PERMISSION)
        self.fake.admin = True
        self.store.add("t_dog", "강아지", "", self.gifs)
        self.fake.admin = False
        with self.assertRaises(PetError) as cm:
            self.store.set_hidden("t_dog", True)                             # PATCH 가 0줄 (RLS)
        self.assertEqual(str(cm.exception), S.NO_PERMISSION)

    def test_not_logged_in(self):
        auth = FakeAuth()
        auth.logged_in = False
        store = S.ServerPetStore(self.client, auth, save_dir=os.path.join(self.tmp, "save"))
        with self.assertRaises(PetError) as cm:
            store.add("t_dog", "강아지", "", self.gifs)
        self.assertIn("로그인", str(cm.exception))

    def test_offline(self):
        store = S.ServerPetStore(Client("http://127.0.0.1:9", KEY, retries=0, timeout=1), FakeAuth(),
                                 save_dir=os.path.join(self.tmp, "save"))
        from unittest import mock
        with mock.patch.object(store.client, "_once", side_effect=ConnectionRefusedError()):
            with self.assertRaises(PetError) as cm:
                store.list()
        self.assertIn("연결", str(cm.exception))


class ErrorMapTest(unittest.TestCase):
    def err(self, status, body):
        return parse_error(status, json.dumps(body).encode())

    def test_map(self):
        cases = [
            (self.err(403, {"code": "42501", "message": "new row violates row-level security policy"}), S.NO_PERMISSION),
            (self.err(401, {"code": "42501", "message": "permission denied for table pets"}), "로그인"),
            (self.err(400, {"statusCode": "403", "error": "Unauthorized", "message": "new row violates row-level security policy"}),
             S.NO_PERMISSION),
            (self.err(400, {"code": "P0001", "message": "pet_invalid"}), "펫 정보가 올바르지 않아요"),
            (self.err(400, {"code": "P0001", "message": "pet_id_immutable"}), "바꿀 수 없어요"),
            (self.err(409, {"code": "23505", "message": "duplicate key"}), "이미"),
            (self.err(400, {"code": "23514", "message": "check"}), "펫 정보가 올바르지 않아요"),
            (self.err(400, {"statusCode": "413", "error": "Payload too large", "message": "The object exceeded the maximum allowed size"}),
             "너무 커요"),
            (self.err(503, {"message": "paused"}), "잠시 뒤"),
            (NetError(), "연결"),
            (ValueError("x"), "ValueError"),
        ]
        for e, word in cases:
            with self.subTest(e=repr(e)):
                got = S.pet_error(e, "t_dog")
                self.assertIsInstance(got, PetError)
                self.assertIn(word, str(got))
        self.assertIsInstance(self.err(401, {}), AuthError)
        self.assertIsInstance(self.err(403, {}), ApiError)


if __name__ == "__main__":
    unittest.main()
