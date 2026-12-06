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
        self.assertEqual(s, {"level": 6, "coins": 9, "gems": 0, "animals": 1, "basket": 0, "total": 200, "time": "t"})
        f = dict(B[1], basket={"cap": 100, "crops": {"쌀": {"n": {"1": 3, "2": 1}, "coins": 81}}})
        self.assertEqual(S.summary(B[0], f)["basket"], 4)           # 팔지 않은 바구니도 고르기 상자에 보임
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

    def test_prefer_server(self):
        """이 컴퓨터 저장 파일이 앱 밖에서 바뀜(prefer_server): 서버 기록이 있고 다르면 묻지 않고 받음"""
        synced_a = {"user_id": "u", "last_synced_local_hash": H_A, "last_synced_server_updated_at": "s1"}
        old = iso(NOW - 3600)
        cases = [
            ("서버 비었음: 이 기록을 올림", {}, A, None, S.UPLOAD),
            ("처음, 다른 기록: 묻지 않고 받음", {}, A, row(B, old), S.DOWNLOAD),
            ("이 기기만 바뀜: 그래도 받음", synced_a, B, row(A, "s1"), S.DOWNLOAD),
            ("같은 기록", synced_a, A, row(A, "s1"), S.NOTHING),
            ("다른 기기가 2분 안에 올림: 같이 치기", synced_a, B, row(A, iso(NOW - 30)), S.OTHER_DEVICE),
            ("더 새 버전 기록: 그대로 멈춤", synced_a, B, dict(row(A, old), app_version="99.0.0"), S.OUTDATED),
        ]
        for name, state, local, server, want in cases:
            with self.subTest(name):
                d = S.decide_start(state, *local, server, "me", "u", NOW, prefer_server=True)
                self.assertEqual(d.action, want)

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


class InboxTest(unittest.TestCase):
    """같이 치기: 우편함(기기마다 누적) -> 이번에 반영할 양과 새 반영 위치"""

    def rows(self, **devs):
        return [{"device_id": d, "presses": p, "clicks": c, "device_name": d.upper(), "updated_at": iso(NOW - 5)}
                for d, (p, c) in devs.items()]

    def test_delta_counts_each_press_once(self):
        p, c, a = S.inbox_delta(self.rows(mac=(100, 4), pad=(7, 0)), {})
        self.assertEqual((p, c), (107, 4))
        self.assertEqual(a, {"mac": {"presses": 100, "clicks": 4}, "pad": {"presses": 7, "clicks": 0}})
        self.assertEqual(S.inbox_delta(self.rows(mac=(100, 4), pad=(7, 0)), a)[:2], (0, 0))     # 다시 읽어도 0
        self.assertEqual(S.inbox_delta(self.rows(mac=(130, 5), pad=(7, 0)), a)[:2], (30, 1))

    def test_delta_restart_cap_and_prune(self):
        a = {"mac": {"presses": 500, "clicks": 9}, "gone": {"presses": 3, "clicks": 0}}
        p, c, new = S.inbox_delta(self.rows(mac=(20, 1)), a)     # 서버 줄이 새로 생김 (누적이 작아짐): 처음부터
        self.assertEqual((p, c), (20, 1))
        self.assertNotIn("gone", new)                             # 우편함에 없는 기기는 잊음
        p, c, new = S.inbox_delta(self.rows(a=(80, 0), b=(80, 0)), {}, max_presses=100)
        self.assertEqual(p, 100)                                  # 한 번에 상한까지, 나머지는 다음에
        self.assertEqual(new["a"]["presses"] + new["b"]["presses"], 100)
        self.assertEqual(S.inbox_delta(self.rows(a=(80, 0), b=(80, 0)), new, max_presses=100)[0], 60)

    def test_clean_absorbed_and_active(self):
        self.assertEqual(S.clean_absorbed({"x": {"presses": -3, "clicks": "a"}, "": {}, 5: {}, "y": 3}),
                         {"x": {"presses": 0, "clicks": 0}})
        self.assertEqual(S.clean_absorbed(None), {})
        many = {f"d{i}": {"presses": i, "clicks": 0} for i in range(30)}
        self.assertEqual(len(S.clean_absorbed(many)), S.ABSORBED_MAX)
        rows = self.rows(mac=(1, 0)) + [{"device_id": "old", "device_name": "옛것", "updated_at": iso(NOW - 600)},
                                         {"device_id": "me", "device_name": "나", "updated_at": iso(NOW)}]
        self.assertEqual(S.active_devices(rows, "me", NOW), ["MAC"])


class InboxGemDeltaTest(unittest.TestCase):
    """흔들기 보석: 우편함 gems(기기마다 누적) -> 이번에 더할 보석과 새 반영 위치 (inbox_delta 와 같은 규칙)"""

    def test_delta_and_positions(self):
        rows = [{"device_id": "a", "gems": 5}, {"device_id": "b", "gems": 2}]
        self.assertEqual(S.inbox_gem_delta(rows, {"a": 3}), (4, {"a": 5, "b": 2}))
        self.assertEqual(S.inbox_gem_delta(rows, {"a": 5, "b": 2}), (0, {"a": 5, "b": 2}))   # 다시 읽어도 0

    def test_restart_cap_prune_and_missing(self):
        self.assertEqual(S.inbox_gem_delta([{"device_id": "a", "gems": 1}], {"a": 3}), (1, {"a": 1}))  # 줄이 새로 생김
        rows = [{"device_id": "a", "gems": 5}, {"device_id": "b", "gems": 2}]
        g, new = S.inbox_gem_delta(rows, {}, max_gems=3)
        self.assertEqual(g, 3)                                      # 한 번에 상한까지, 위치는 덜 옮김
        self.assertEqual(sum(new.values()), 3)
        self.assertEqual(S.inbox_gem_delta(rows, new, max_gems=3)[0], 3)
        self.assertEqual(S.inbox_gem_delta([{"device_id": "a", "gems": 2}], {"gone": 4}), (2, {"a": 2}))   # 없는 기기는 지움
        self.assertEqual(S.inbox_gem_delta([{"device_id": "a", "presses": 9}], {}), (0, {"a": 0}))       # gems 칸 없음 = 0
        self.assertEqual(S.inbox_gem_delta([{"device_id": "a", "gems": "x"}, {"device_id": "b", "gems": -4}], {}),
                         (0, {"a": 0, "b": 0}))

    def test_clean_absorbed_gems(self):
        self.assertEqual(S.clean_absorbed_gems({"x": -3, "y": "a", "": 2, 5: 1, "z": {"n": 1}, "w": 7, "t": True}),
                         {"x": 0, "y": 0, "w": 7, "t": 0})
        self.assertEqual(S.clean_absorbed_gems(None), {})
        many = {f"d{i}": i for i in range(30)}
        kept = S.clean_absorbed_gems(many)
        self.assertEqual(len(kept), S.ABSORBED_MAX)
        self.assertNotIn("d0", kept)                                # 큰 것부터 남김
        self.assertIn("d29", kept)
        self.assertEqual(S.REMOTE_MAX_GEMS, 1000)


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

        def saves_patch(req):                       # 시각이 그대로일 때만 고침 (비교해서 고치기)
            r = self.server_row
            if r is None or req.query.get("updated_at") != "eq." + str(r.get("updated_at")):
                return 200, []
            self.n_patch += 1
            self.server_row = dict(r, **req.json(), updated_at=iso(NOW + self.n_patch))
            return 200, [self.server_row]
        self.n_patch = 0
        self.srv.on("GET", "/rest/v1/saves", saves_get)
        self.srv.on("POST", "/rest/v1/saves", saves_post)
        self.srv.on("PATCH", "/rest/v1/saves", saves_patch)

    def tearDown(self):
        self.srv.close()
        shutil.rmtree(self.dir, ignore_errors=True)

    def writes(self):
        """서버 기록을 쓴 요청 (새로 넣기 POST, 고치기 PATCH)"""
        return [r for r in self.srv.requests if r.method in ("POST", "PATCH") and r.path == "/rest/v1/saves"]

    def state_file(self):
        with open(os.path.join(self.dir, S.STATE_NAME), encoding="utf-8") as f:
            return json.load(f)

    def test_absorbed_gems_travel_with_record(self):
        self.eng.set_absorbed_gems({"phone": 4, "bad": -1})
        self.assertEqual(self.eng.absorbed_gems(), {"phone": 4, "bad": 0})
        self.eng.upload(*A)
        self.assertEqual(self.server_row["absorbed_gems"], {"phone": 4, "bad": 0})
        self.server_row = dict(self.server_row, absorbed_gems={"pad": 7, "x": "y"})
        self.eng.download()
        self.assertEqual(self.eng.absorbed_gems(), {"pad": 7, "x": 0})      # 받은 기록의 반영 위치로
        self.assertEqual(self.state_file()["absorbed_gems"], {"pad": 7, "x": 0})
        self.auth.user_id = "other"                                         # 다른 계정: 같이 치기 정보와 같이 지움
        self.eng.set_role(S.MAIN)
        self.assertEqual(self.eng.absorbed_gems(), {})

    def test_old_server_without_absorbed_gems(self):
        posted = []

        def old_post(req):
            body = req.json()
            posted.append(body)
            if "absorbed_gems" in body:
                return 400, {"code": "PGRST204", "message": "Could not find the 'absorbed_gems' column"}
            self.server_row = dict(body, updated_at=iso(NOW))
            return 201, [self.server_row]

        def old_get(req):
            if "absorbed_gems" in req.query.get("select", "").split(","):
                return 400, {"code": "42703", "message": "column saves.absorbed_gems does not exist"}
            r = self.server_row
            return 200, [] if r is None else [dict(r)]
        self.srv.on("POST", "/rest/v1/saves", old_post)
        self.srv.on("GET", "/rest/v1/saves", old_get)
        self.eng.upload(*A)                                     # 쓰기에서 알게 됨: 그 칸을 빼고 한 번 더
        self.assertEqual(len(posted), 2)
        self.assertNotIn("absorbed_gems", posted[1])
        self.assertTrue(self.eng.old_gems)
        self.assertEqual(self.eng.fetch_server()["total"], A[0])
        fresh = S.SyncEngine(self.client, self.auth, self.dir, clock=self.clock, app_version="9.9")
        self.assertIsNotNone(fresh.fetch_server())              # 읽기에서 알게 됨: 예전 칸으로 다시 읽음
        self.assertTrue(fresh.old_gems)
        self.server_row = None
        fresh.upload(*A)
        self.assertNotIn("absorbed_gems", posted[-1])           # 그 뒤 올리기에서는 빼고 보냄
        self.assertEqual(len(posted), 3)

    def test_check_violation_is_not_old_server(self):
        from ssalmeok.net.client import ApiError
        bad = ApiError(400, "23514", 'new row for relation "saves" violates check constraint "saves_absorbed_gems_check"')
        self.assertFalse(S.old_gem_columns(bad))
        self.assertTrue(S.old_gem_columns(ApiError(400, "42703", "column saves.absorbed_gems does not exist")))
        self.assertFalse(S.old_gem_columns(ApiError(400, "PGRST204", "Could not find the 'season' column")))
        posted = []

        def refuse(req):
            posted.append(req.json())
            return 400, {"code": "23514", "message": bad.message}
        self.srv.on("POST", "/rest/v1/saves", refuse)
        with self.assertRaises(ApiError):
            self.eng.upload(*A)
        self.assertEqual(len(posted), 1)                        # 빼고 다시 올리지 않음
        self.assertFalse(self.eng.old_gems)

    def test_positions_written_once(self):
        saves = []
        real = S.save_state
        S.save_state = lambda d, st: (saves.append(dict(st)), real(d, st))[1]
        try:
            self.eng.set_positions({"a": {"presses": 3, "clicks": 1}}, {"a": 2})
        finally:
            S.save_state = real
        self.assertEqual(len(saves), 1)
        self.assertEqual((self.eng.absorbed(), self.eng.absorbed_gems()), ({"a": {"presses": 3, "clicks": 1}}, {"a": 2}))
        self.eng.set_positions(absorbed_gems={"a": 5})          # None 인 쪽은 그대로
        self.assertEqual((self.eng.absorbed()["a"]["presses"], self.eng.absorbed_gems()), (3, {"a": 5}))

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
        self.assertEqual(set(body), {"user_id", "farm", "level", "total", "app_version", "device_id", "device_name",
                                     "absorbed", "absorbed_gems"})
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
        self.assertEqual(len(self.writes()), 1)
        self.assertEqual(self.eng.tick(*B, force=True).action, S.UPLOAD)   # 끌 때
        self.assertEqual(len(self.writes()), 2)
        self.assertEqual(self.srv.find("GET")[-1].query["select"], S.META_COLUMNS)
        self.assertEqual(self.eng.tick(*B, force=True).action, S.NOTHING)
        self.assertEqual(len(self.writes()), 2)

    def test_tick_other_device_does_not_upload(self):
        self.eng.upload(*A)
        self.server_row = dict(self.server_row, device_id="phone", device_name="맥북", updated_at=iso(NOW - 20))
        d = self.eng.tick(*B, force=True)
        self.assertEqual((d.action, d.device_name), (S.OTHER_DEVICE, "맥북"))
        self.assertEqual(len(self.writes()), 1)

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
        self.assertEqual(len(self.writes()), 0)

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
        self.assertEqual(self.writes(), [])
        self.assertNotIn("last_synced_local_hash", self.state_file())  # 기준점을 남기지 않음
        self.assertEqual(self.files(), before)                         # 백업도 만들지 않음

    def test_newer_server_meanwhile_stops_tick_and_exit_upload(self):
        self.eng.upload(*A)
        self.server_row = dict(self.server_row, app_version="10.0", device_id="mac", updated_at=iso(NOW - 600))
        d = self.eng.tick(*B, force=True)                             # 60초마다 / 끌 때 같은 길
        self.assertEqual((d.action, d.server_version), (S.OUTDATED, "10.0"))
        self.assertEqual(len(self.writes()), 1)
        self.assertEqual(self.server_row["app_version"], "10.0")       # 서버 기록 그대로
        self.assertEqual(self.srv.find("GET")[-1].query["select"], S.META_COLUMNS)

    def test_upload_checks_version_first(self):
        self.server_row = self.newer_row()
        with self.assertRaises(S.ServerNewerError) as cm:
            self.eng.upload(*A)
        self.assertEqual(cm.exception.version, "10.0")
        self.assertIn("v10.0", str(cm.exception))
        self.assertEqual(self.writes(), [])
        self.assertEqual(self.srv.find("GET")[-1].query["select"], S.META_COLUMNS)
        with self.assertRaises(S.ServerNewerError):                    # 미리 읽은 행을 줘도 확인
            self.eng.upload(*A, checked=self.server_row)
        self.assertEqual(self.writes(), [])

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
        self.assertEqual(self.writes(), [])
        self.assertEqual(self.files(), before)
        with self.assertRaises(S.ServerNewerError):
            self.eng.resolve(S.SERVER, *A, self.newer_row(B))
        self.assertEqual(self.files(), before)

    def test_take_over_refuses_newer(self):
        self.server_row = self.newer_row(updated_at=iso(NOW - 10))
        before = self.files()
        with self.assertRaises(S.ServerNewerError):
            self.eng.take_over(*A, claim=True)
        self.assertEqual(self.writes(), [])
        self.assertEqual(self.files(), before)

    def test_same_or_older_version_is_normal(self):
        for v in ("9.9", "9.8", None):
            with self.subTest(version=v):
                self.server_row = self.newer_row(B, version=v, updated_at=iso(NOW - 10))
                got, _ = self.eng.take_over(*A, claim=True)
                self.assertEqual(got[0], 200)
                self.assertEqual((self.server_row["device_id"], self.server_row["app_version"]),
                                 (self.eng.device_id, "9.9"))

    # ----- 같이 치기 (엔진) -----
    def add_rpc(self, name, fn):
        self.srv.on("POST", f"/rest/v1/rpc/{name}", fn)

    def test_upload_to_existing_row_is_compare_and_swap(self):
        self.eng.upload(*A)                                          # 새로 넣기 (서버 행 없음)
        self.eng.upload(*B)                                          # 있는 행은 시각을 확인하며 고치기
        patch = self.srv.find("PATCH", "/rest/v1/saves")[-1]
        self.assertEqual(patch.query["updated_at"], "eq." + iso(NOW))
        self.assertNotIn("user_id", patch.json())
        self.server_row = dict(self.server_row, updated_at=iso(NOW + 99))   # 그 사이 다른 기기가 씀
        with self.assertRaises(S.LeaseLostError):
            self.eng.upload(*A, checked=dict(self.server_row, updated_at=iso(NOW + 1)))
        self.assertEqual(self.server_row["total"], 200)              # 덮어쓰지 않음

    def test_count_push_and_resend_with_same_seq(self):
        got = []

        def push(req):
            b = req.json()
            got.append(b)
            if len(got) == 1:
                return 503, {"message": "x"}                         # 첫 응답을 잃음 (클라이언트가 같은 번호로 다시)
            return 200, {"presses": b["p_presses"], "clicks": b["p_clicks"], "seq": b["p_seq"], "applied": len(got) == 2}
        self.add_rpc("push_presses", push)
        self.eng.count(30, 2)
        self.eng.count(5, 0)
        self.assertEqual(self.eng.unsent(), (35, 2))
        self.assertTrue(self.eng.persist())
        self.assertFalse(self.eng.persist())                         # 바뀐 것이 없으면 쓰지 않음
        self.assertEqual(self.state_file()["outbox"], {"presses": 35, "clicks": 2})
        self.assertEqual(self.eng.push(), {"presses": 35, "clicks": 2})
        self.assertEqual([g["p_seq"] for g in got], [1, 1])
        self.assertEqual(set(got[0]), {"p_device_id", "p_device_name", "p_presses", "p_clicks", "p_seq"})
        self.assertEqual(self.eng.unsent(), (0, 0))
        st = self.state_file()
        self.assertEqual((st["push_seq"], st.get("inflight")), (1, None))
        self.eng.count(1, 0)
        self.eng.push()
        self.assertEqual(got[-1]["p_seq"], 2)

    def test_push_resyncs_seq_after_lost_state(self):
        calls = []

        def push(req):
            b = req.json()
            calls.append(b["p_seq"])
            if b["p_seq"] <= 7:                                      # 서버는 이미 7번까지 받음
                return 200, {"presses": 70, "clicks": 0, "seq": 7, "applied": False}
            return 200, {"presses": 70 + b["p_presses"], "clicks": 0, "seq": b["p_seq"], "applied": True}
        self.add_rpc("push_presses", push)
        self.eng.count(4, 0)
        self.assertEqual(self.eng.push(), {"presses": 74, "clicks": 0})
        self.assertEqual(calls, [1, 8])
        self.assertEqual(self.eng.pending({"absorbed": {self.eng.device_id: {"presses": 70, "clicks": 0}}}), 4)

    def test_touch_and_claim(self):
        self.add_rpc("touch_save", lambda req: (200, iso(NOW + 5) if self.server_row["device_id"] ==
                                                 req.json()["p_device_id"] else None))
        self.eng.upload(*A)
        self.assertEqual(self.eng.touch(), iso(NOW + 5))
        self.assertEqual(self.state_file()["last_synced_server_updated_at"], iso(NOW + 5))
        self.server_row = dict(row(B, iso(NOW - 600), device="mac", name="맥북"),
                               absorbed={self.eng.device_id: {"presses": 3, "clicks": 0}})
        self.assertIsNone(self.eng.touch())                          # 다른 기기가 이어 받음
        self.eng.count(9, 0)
        total, f = self.eng.claim(self.server_row)                   # 이 기기가 주 기기가 됨 (서버 내용 그대로)
        self.assertEqual(total, 200)
        self.assertEqual(self.server_row["device_id"], self.eng.device_id)
        self.assertEqual(self.server_row["total"], 200)
        self.assertEqual(self.eng.absorbed(), {self.eng.device_id: {"presses": 3, "clicks": 0}})
        self.assertEqual(self.eng.unsent(), (9, 0))                  # 밀린 것은 그대로 (먼저 보내 두고 반영)
        self.assertEqual(self.eng.role, S.MAIN)

    def test_become_helper_backup_and_owner_change(self):
        self.eng.upload(*A)
        self.assertIsNone(self.eng.become_helper(*A))                # 올린 그대로면 백업하지 않음
        self.assertEqual(self.eng.role, S.HELPER)
        self.eng.set_role(S.MAIN)
        path = self.eng.become_helper(*B, settings={})               # 올리지 못한 것이 있으면 백업
        self.assertTrue(path.endswith("-local.bak"))
        self.eng.count(5, 1)
        self.auth.user_id = "other"                                  # 다른 계정으로 로그인
        self.server_row = None
        self.eng.check_start(*A)
        self.assertEqual((self.eng.unsent(), self.eng.role), ((0, 0), S.MAIN))

    def test_download_adopts_absorbed_and_clears_outbox(self):
        self.server_row = dict(row(B, iso(NOW - 3600)), absorbed={"mac": {"presses": 11, "clicks": 1}})
        self.eng.count(3, 0)
        self.eng.download()
        self.assertEqual(self.eng.absorbed(), {"mac": {"presses": 11, "clicks": 1}})
        self.assertEqual(self.eng.unsent(), (0, 0))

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
