"""기록 동기화(net/sync.py) 테스트: 기록 해시, 요약, 켤 때·켜 있는 동안의 판단(표), 다른 기기 사용 중 판단,
동기화 상태 파일, 엔진(가짜 서버, 임시 저장 폴더). 진짜 저장 폴더는 건드리지 않습니다."""
import copy
import json
import os
import shutil
import tempfile
import unittest

from net_fake import FakeSupabase

from ssalmeok.core.farm import new_farm
from ssalmeok.net import sync as S
from ssalmeok.net.client import AuthError, Client
from ssalmeok.storage.save import parse_import

KEY = "sb_publishable_test"
NOW = 1_800_000_000.0                       # 2027-01-15 쯤
ISO_NOW = "2027-01-15T08:00:00+00:00"


def iso(t):
    import datetime
    return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).isoformat()


def farm(coins=0, exp=0, gems=0, animals=None):
    f = new_farm()
    f.update(coins=coins, exp=exp, gems=gems, animals=animals or {})
    return f


A = (100, farm(coins=5, exp=100))            # 기록 A
B = (200, farm(coins=9, exp=200, animals={"cat": 1}))
H_A = S.record_hash(*A)
H_B = S.record_hash(*B)


def row(rec, updated_at="s1", device="other", name="노트북"):
    return {"user_id": "u", "total": rec[0], "farm": rec[1], "level": 1, "updated_at": updated_at,
            "device_id": device, "device_name": name}


class HashSummaryTest(unittest.TestCase):
    def test_hash_is_stable(self):
        f = copy.deepcopy(A[1])
        f["crops"][0]["progress"] = 0              # 서버(jsonb)를 거치면 0.0 이 0 이 될 수 있음
        reordered = dict(reversed(list(f.items())))
        self.assertEqual(S.record_hash(A[0], reordered), H_A)
        self.assertEqual(S.record_hash("100", json.loads(json.dumps(A[1]))), H_A)
        self.assertNotEqual(H_A, H_B)
        self.assertNotEqual(S.record_hash(101, A[1]), H_A)

    def test_summary(self):
        s = S.summary(*B, when="t")
        self.assertEqual(s, {"level": 6, "coins": 9, "gems": 0, "animals": 1, "total": 200, "time": "t"})
        self.assertEqual(S.summary(None, None)["total"], 0)        # 이상한 서버 값도 깨지지 않음

    def test_parse_time_and_lease(self):
        self.assertAlmostEqual(S.parse_time("2027-01-15T08:00:00Z"), S.parse_time(ISO_NOW))
        self.assertIsNone(S.parse_time("nope"))
        self.assertIsNone(S.parse_time(None))
        meta = {"device_id": "other", "updated_at": iso(NOW - 119)}
        self.assertTrue(S.other_device_active(meta, "me", NOW))
        self.assertFalse(S.other_device_active(dict(meta, updated_at=iso(NOW - 121)), "me", NOW))
        self.assertFalse(S.other_device_active(dict(meta, device_id="me"), "me", NOW))
        self.assertFalse(S.other_device_active(dict(meta, updated_at="bad"), "me", NOW))
        self.assertFalse(S.other_device_active(None, "me", NOW))

    def test_due(self):
        self.assertTrue(S.due(None, 0))
        self.assertFalse(S.due(100, 159))
        self.assertTrue(S.due(100, 160))


class DecideStartTest(unittest.TestCase):
    def test_table(self):
        synced_a = {"user_id": "u", "last_synced_local_hash": H_A, "last_synced_server_updated_at": "s1"}
        other_user = dict(synced_a, user_id="someone")
        old = iso(NOW - 3600)
        recent = iso(NOW - 30)
        zero = (0, farm())
        C = (300, farm(coins=1, exp=300))
        cases = [
            # (이름, 상태, 이 기기 기록, 서버 행, 기대)
            ("서버 비었음, 처음", {}, A, None, S.UPLOAD),
            ("서버 비었음, 동기화한 적 있음", synced_a, B, None, S.UPLOAD),
            ("처음, 같은 기록", {}, A, row(A, old), S.NOTHING),
            ("처음, 다른 기록", {}, A, row(B, old), S.CONFLICT),
            ("처음, 이 기기는 빈 기록", {}, zero, row(B, old), S.DOWNLOAD),
            ("다른 사용자 기준점", other_user, A, row(B, old), S.CONFLICT),
            ("아무것도 안 바뀜", synced_a, A, row(A, "s1"), S.NOTHING),
            ("이 기기만 바뀜", synced_a, B, row(A, "s1"), S.UPLOAD),
            ("서버만 바뀜", synced_a, A, row(B, "s2"), S.DOWNLOAD),
            ("둘 다 바뀜", synced_a, B, row(C, "s2"), S.CONFLICT),
            ("둘 다 같은 내용으로 바뀜", synced_a, B, row(B, "s2"), S.NOTHING),
            ("서버 시각만 바뀌고 내용은 그대로", synced_a, B, row(A, "s2"), S.UPLOAD),
            ("서버 시각 그대로(다른 내용이어도 기준점)", synced_a, B, row(C, "s1"), S.UPLOAD),
            ("다른 기기가 2분 안에 올림", synced_a, B, row(C, recent), S.OTHER_DEVICE),
            ("이 기기가 2분 안에 올림", synced_a, B, row(A, recent, device="me"), S.UPLOAD),
            ("다른 기기가 오래전에 올림, 서버만 바뀜", synced_a, A, row(B, old), S.DOWNLOAD),
        ]
        for name, state, local, server, want in cases:
            with self.subTest(name):
                d = S.decide_start(state, *local, server, "me", "u", NOW)
                self.assertEqual(d.action, want)
                self.assertEqual(d.local["total"], S.normalize(*local)[0])
                if server:
                    self.assertEqual(d.server["total"], server["total"])
                else:
                    self.assertIsNone(d.server)

    def test_other_device_name(self):
        d = S.decide_start({}, *A, row(B, iso(NOW - 5), name="거실 PC"), "me", "u", NOW)
        self.assertEqual((d.action, d.device_name), (S.OTHER_DEVICE, "거실 PC"))
        self.assertEqual(d.server["coins"], 9)


class DecidePeriodicTest(unittest.TestCase):
    def test_table(self):
        st = {"user_id": "u", "last_synced_local_hash": H_A, "last_synced_server_updated_at": "s1"}
        mine = {"device_id": "me", "device_name": "나", "updated_at": "s1"}
        cases = [
            ("바뀐 것 없음", st, A, mine, S.NOTHING),
            ("이 기기가 바뀜", st, B, mine, S.UPLOAD),
            ("서버 행이 사라짐", st, A, None, S.UPLOAD),
            ("다른 기기가 방금 올림", st, B, {"device_id": "x", "device_name": "맥", "updated_at": iso(NOW - 10)},
             S.OTHER_DEVICE),
            ("다른 기기가 예전에 올림", st, B, {"device_id": "x", "updated_at": iso(NOW - 600)}, S.CONFLICT),
            ("같은 기기, 시각만 다름", st, B, dict(mine, updated_at="s9"), S.UPLOAD),
            ("기준점 없음, 서버 있음", {}, A, mine, S.CONFLICT),
            ("기준점 없음, 서버 없음", {}, A, None, S.UPLOAD),
            ("다른 사용자 기준점", dict(st, user_id="v"), A, mine, S.CONFLICT),
        ]
        for name, state, local, meta, want in cases:
            with self.subTest(name):
                self.assertEqual(S.decide_periodic(state, *local, meta, "me", "u", NOW).action, want)
        d = S.decide_periodic(st, *B, {"device_id": "x", "device_name": "맥", "updated_at": iso(NOW - 10)}, "me", "u", NOW)
        self.assertEqual(d.device_name, "맥")


class ServerNewerTest(unittest.TestCase):
    """더 새 버전이 쓴 서버 기록: 이 앱은 그 기록의 새 작물·스킨 등을 몰라 정리하며 지우므로 올리지도 받지도 않음"""

    def test_server_newer(self):
        cases = [("2.5", "2.4", "2.5"), ("v2.5", "2.4", "2.5"), ("2.4.1", "2.4", "2.4.1"), ("10.0", "9.9", "10.0"),
                 ("2.4", "2.4", ""), ("2.4.0", "2.4", ""), ("2.3", "2.4", ""),
                 (None, "2.4", ""), ("", "2.4", ""), ("dev", "2.4", ""), ("2.5-beta", "2.4", ""), (3, "2.4", ""),
                 ("2.5", "garbage", "")]
        for server_v, app_v, want in cases:
            with self.subTest(server=server_v, app=app_v):
                self.assertEqual(S.server_newer({"app_version": server_v}, app_v), want)
        self.assertEqual(S.server_newer({}, "2.4"), "")               # 버전 칸이 없음 (예전 기록)
        self.assertEqual(S.server_newer(None, "2.4"), "")
        self.assertIn("app_version", S.META_COLUMNS.split(","))     # 60초마다 읽는 가벼운 읽기에 같이 읽음

    def test_decide_start(self):
        synced_a = {"user_id": "u", "last_synced_local_hash": H_A, "last_synced_server_updated_at": "s1"}
        new = dict(row(B, "s2"), app_version="2.5")
        for name, state, local, server in [
                ("서버만 바뀜", synced_a, A, new),
                ("이 기기만 바뀜", synced_a, B, dict(row(A, "s1"), app_version="2.5")),
                ("같아 보이는 기록", synced_a, B, new),
                ("처음, 이 기기는 빈 기록", {}, (0, farm()), new),
                ("처음, 다른 기록", {}, A, new),
                ("다른 기기가 2분 안에 올림", synced_a, A, dict(new, updated_at=iso(NOW - 10)))]:
            with self.subTest(name):
                d = S.decide_start(state, *local, server, "me", "u", NOW, app_version="2.4")
                self.assertEqual((d.action, d.server_version), (S.OUTDATED, "2.5"))
                self.assertEqual(d.server["total"], server["total"])
        # 같은 버전·예전 버전이면 평소대로
        for v in ("2.4", "2.3", None, "garbage"):
            with self.subTest(version=v):
                d = S.decide_start(synced_a, *A, dict(row(B, "s2"), app_version=v), "me", "u", NOW, app_version="2.4")
                self.assertEqual(d.action, S.DOWNLOAD)
        self.assertEqual(S.decide_start({}, *A, None, "me", "u", NOW, app_version="2.4").action, S.UPLOAD)

    def test_decide_periodic(self):
        st = {"user_id": "u", "last_synced_local_hash": H_A, "last_synced_server_updated_at": "s1"}
        mine = {"device_id": "me", "device_name": "나", "updated_at": "s1"}
        for name, state, local, meta in [
                ("이 기기가 바뀜, 서버 그대로인데 버전만 새것", st, B, dict(mine, app_version="2.5")),
                ("다른 기기가 새 버전으로 올림", st, B, {"device_id": "x", "updated_at": iso(NOW - 600), "app_version": "2.5"}),
                ("기준점 없음", {}, A, dict(mine, app_version="2.5"))]:
            with self.subTest(name):
                d = S.decide_periodic(state, *local, meta, "me", "u", NOW, app_version="2.4")
                self.assertEqual((d.action, d.server_version), (S.OUTDATED, "2.5"))
        self.assertEqual(S.decide_periodic(st, *B, dict(mine, app_version="2.4"), "me", "u", NOW, app_version="2.4").action,
                         S.UPLOAD)
        self.assertEqual(S.decide_periodic(st, *B, dict(mine, app_version="2.5"), "me", "u", NOW, app_version="2.5").action,
                         S.UPLOAD)                                   # 업데이트하면 다시 올림


class FakeAuth:
    def __init__(self, user_id="u"):
        self.user_id = user_id

    def access_token(self, force=False):
        return "jwt" if self.user_id else None


class EngineTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="ssalmeok_sync_")
        self.srv = FakeSupabase()
        self.auth = FakeAuth()
        self.clock = lambda: NOW
        self.client = Client(self.srv.url, KEY, token=self.auth.access_token, sleep=lambda s: None)
        self.eng = S.SyncEngine(self.client, self.auth, self.dir, device_name="테스트PC", clock=self.clock,
                                app_version="9.9")
        self.server_row = None

        def saves_get(req):
            r = self.server_row
            if r is None:
                return 200, []
            cols = req.query.get("select", "*").split(",")
            return 200, [{k: v for k, v in r.items() if k in cols}]

        def saves_post(req):
            body = req.json()
            self.server_row = dict(body, updated_at=iso(NOW))
            return 201, [self.server_row]
        self.srv.on("GET", "/rest/v1/saves", saves_get)
        self.srv.on("POST", "/rest/v1/saves", saves_post)

    def tearDown(self):
        self.srv.close()
        shutil.rmtree(self.dir, ignore_errors=True)

    def state_file(self):
        with open(os.path.join(self.dir, S.STATE_NAME), encoding="utf-8") as f:
            return json.load(f)

    def test_device_id_created_once(self):
        dev = self.eng.device_id
        self.assertEqual(self.state_file()["device_id"], dev)
        again = S.SyncEngine(self.client, self.auth, self.dir)
        self.assertEqual(again.device_id, dev)

    def test_broken_state_file(self):
        with open(os.path.join(self.dir, S.STATE_NAME), "w", encoding="utf-8") as f:
            f.write("{broken")
        st = S.load_state(self.dir)
        self.assertTrue(st["device_id"])

    def test_first_login_empty_server_uploads(self):
        d, server = self.eng.check_start(*A)
        self.assertEqual(d.action, S.UPLOAD)
        self.assertIsNone(server)
        self.eng.upload(*A)
        post = self.srv.find("POST", "/rest/v1/saves")[0]
        body = post.json()
        self.assertEqual(set(body), {"user_id", "farm", "level", "total", "app_version", "device_id", "device_name"})
        self.assertEqual((body["user_id"], body["total"], body["level"], body["device_name"], body["app_version"]),
                         ("u", 100, S.summary(*A)["level"], "테스트PC", "9.9"))
        self.assertNotIn("settings", body)
        self.assertNotIn("settings", body["farm"])
        self.assertEqual(post.query, {"on_conflict": "user_id"})
        self.assertIn("resolution=merge-duplicates", post.headers["prefer"])
        st = self.state_file()
        self.assertEqual((st["user_id"], st["last_synced_local_hash"], st["last_synced_server_updated_at"]),
                         ("u", H_A, iso(NOW)))
        # 다음 켤 때: 아무것도 안 바뀜
        self.assertEqual(self.eng.check_start(*A)[0].action, S.NOTHING)

    def test_tick(self):
        self.eng.upload(*A)
        self.assertEqual(self.eng.tick(*B).action, S.NOTHING)       # 방금 올렸음: 60초 전에는 안 봄
        self.assertEqual(len(self.srv.find("POST")), 1)
        self.assertEqual(self.eng.tick(*B, force=True).action, S.UPLOAD)   # 끌 때
        self.assertEqual(len(self.srv.find("POST")), 2)
        self.assertEqual(self.srv.find("GET")[-1].query["select"], S.META_COLUMNS)
        self.assertEqual(self.eng.tick(*B, force=True).action, S.NOTHING)
        self.assertEqual(len(self.srv.find("POST")), 2)

    def test_tick_other_device_does_not_upload(self):
        self.eng.upload(*A)
        self.server_row = dict(self.server_row, device_id="phone", device_name="맥북", updated_at=iso(NOW - 20))
        d = self.eng.tick(*B, force=True)
        self.assertEqual((d.action, d.device_name), (S.OTHER_DEVICE, "맥북"))
        self.assertEqual(len(self.srv.find("POST")), 1)

    def test_conflict_choose_server_keeps_local_backup(self):
        self.server_row = row(B, iso(NOW - 3600))
        d, server = self.eng.check_start(*A)
        self.assertEqual(d.action, S.CONFLICT)
        (total, f), path = self.eng.resolve(S.SERVER, *A, server, settings={"topmost": True, "qt_pos": [1, 2]})
        self.assertEqual((total, f["coins"]), (200, 9))
        self.assertTrue(os.path.basename(path).startswith("data.json.sync-"))
        self.assertTrue(path.endswith("-local.bak"))
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        t2, st2, f2 = parse_import(text)                             # 불러오기로 다시 쓸 수 있는 모양
        self.assertEqual((t2, f2["coins"]), (100, 5))
        self.assertNotIn("qt_pos", json.loads(text)["settings"])
        self.assertEqual(self.state_file()["last_synced_local_hash"], H_B)
        self.assertEqual(len(self.srv.find("POST")), 0)

    def test_conflict_choose_local_keeps_server_backup(self):
        self.server_row = row(B, iso(NOW - 3600))
        d, server = self.eng.check_start(*A)
        got, path = self.eng.resolve(S.LOCAL, *A, server)
        self.assertIsNone(got)
        self.assertTrue(path.endswith("-server.bak"))
        with open(path, encoding="utf-8") as fh:
            self.assertEqual(parse_import(fh.read())[0], 200)
        self.assertEqual(self.server_row["total"], 100)
        with self.assertRaises(ValueError):
            self.eng.resolve("both", *A, server)

    def test_take_over(self):
        self.server_row = row(B, iso(NOW - 10))
        self.assertEqual(self.eng.check_start(*A)[0].action, S.OTHER_DEVICE)
        (total, f), path = self.eng.take_over(*A)
        self.assertEqual(total, 200)
        self.assertTrue(os.path.exists(path))
        self.eng.upload(total, f)                                    # 그 뒤부터 이 기기가 씀
        self.assertEqual(self.server_row["device_id"], self.eng.device_id)

    # ----- 더 새 버전이 쓴 서버 기록 (엔진은 9.9) -----
    def newer_row(self, rec=B, version="10.0", updated_at=None):
        return dict(row(rec, updated_at or iso(NOW - 3600)), app_version=version)

    def files(self):
        return sorted(os.listdir(self.dir))

    def test_newer_server_at_start_does_nothing(self):
        self.server_row = self.newer_row()
        before = self.files()
        d, server = self.eng.check_start(*A)
        self.assertEqual((d.action, d.server_version), (S.OUTDATED, "10.0"))
        self.assertEqual(server["total"], 200)
        self.assertEqual(self.srv.find("POST"), [])
        self.assertNotIn("last_synced_local_hash", self.state_file())  # 기준점을 남기지 않음
        self.assertEqual(self.files(), before)                         # 백업도 만들지 않음

    def test_newer_server_meanwhile_stops_tick_and_exit_upload(self):
        self.eng.upload(*A)
        self.server_row = dict(self.server_row, app_version="10.0", device_id="mac", updated_at=iso(NOW - 600))
        d = self.eng.tick(*B, force=True)                             # 60초마다 / 끌 때 같은 길
        self.assertEqual((d.action, d.server_version), (S.OUTDATED, "10.0"))
        self.assertEqual(len(self.srv.find("POST")), 1)
        self.assertEqual(self.server_row["app_version"], "10.0")       # 서버 기록 그대로
        self.assertEqual(self.srv.find("GET")[-1].query["select"], S.META_COLUMNS)

    def test_upload_checks_version_first(self):
        self.server_row = self.newer_row()
        with self.assertRaises(S.ServerNewerError) as cm:
            self.eng.upload(*A)
        self.assertEqual(cm.exception.version, "10.0")
        self.assertIn("v10.0", str(cm.exception))
        self.assertEqual(self.srv.find("POST"), [])
        self.assertEqual(self.srv.find("GET")[-1].query["select"], S.META_COLUMNS)
        with self.assertRaises(S.ServerNewerError):                    # 미리 읽은 행을 줘도 확인
            self.eng.upload(*A, checked=self.server_row)
        self.assertEqual(self.srv.find("POST"), [])

    def test_server_trigger_refusal_becomes_newer_error(self):
        """확인과 올리기 사이에 새 버전이 써서 서버 트리거가 거절하면 ServerNewerError 로"""
        self.srv.on("POST", "/rest/v1/saves", lambda req: (400, {"code": "P0001", "message": "save_version_older",
                                                                 "details": "10.0", "hint": None}))
        with self.assertRaises(S.ServerNewerError) as cm:
            self.eng.upload(*A, checked=None)
        self.assertEqual(cm.exception.version, "10.0")
        self.assertFalse(self.state_file().get("last_synced_hash"))     # 올린 것으로 적지 않음

    def test_download_refuses_newer(self):
        self.server_row = self.newer_row()
        with self.assertRaises(S.ServerNewerError):
            self.eng.download()
        self.assertNotIn("last_synced_local_hash", self.state_file())

    def test_resolve_refuses_newer(self):
        self.server_row = row(B, iso(NOW - 3600))                      # 고르기를 띄울 때는 예전 버전 기록
        d, server = self.eng.check_start(*A)
        self.assertEqual(d.action, S.CONFLICT)
        self.server_row = self.newer_row(B)                            # 고르는 사이 새 버전이 씀
        before = self.files()
        with self.assertRaises(S.ServerNewerError):
            self.eng.resolve(S.LOCAL, *A, server)
        self.assertEqual(self.srv.find("POST"), [])
        self.assertEqual(self.files(), before)
        with self.assertRaises(S.ServerNewerError):
            self.eng.resolve(S.SERVER, *A, self.newer_row(B))
        self.assertEqual(self.files(), before)

    def test_take_over_refuses_newer(self):
        self.server_row = self.newer_row(updated_at=iso(NOW - 10))
        before = self.files()
        with self.assertRaises(S.ServerNewerError):
            self.eng.take_over(*A, claim=True)
        self.assertEqual(self.srv.find("POST"), [])
        self.assertEqual(self.files(), before)

    def test_same_or_older_version_is_normal(self):
        for v in ("9.9", "9.8", None):
            with self.subTest(version=v):
                self.server_row = self.newer_row(B, version=v, updated_at=iso(NOW - 10))
                got, _ = self.eng.take_over(*A, claim=True)
                self.assertEqual(got[0], 200)
                self.assertEqual((self.server_row["device_id"], self.server_row["app_version"]),
                                 (self.eng.device_id, "9.9"))

    def test_backup_names_do_not_collide(self):
        p1 = S.write_backup(self.dir, *A, now=NOW)
        p2 = S.write_backup(self.dir, *A, now=NOW)
        self.assertNotEqual(p1, p2)

    def test_needs_login(self):
        self.auth.user_id = None
        with self.assertRaises(AuthError):
            self.eng.check_start(*A)
        self.assertEqual(self.srv.requests, [])

    def test_forget(self):
        self.eng.upload(*A)
        dev = self.eng.device_id
        self.eng.forget()
        self.assertEqual(self.state_file(), {"device_id": dev, "version": S.STATE_VERSION})


if __name__ == "__main__":
    unittest.main()
