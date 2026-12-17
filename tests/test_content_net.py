"""서버 콘텐츠 - 받기·캐시·저장 테스트 (net/content.py, 화면 없음): 가짜 Supabase(tests/online_fake.FakeCloud 의 content 표와
버킷)에 대고 캐시 맞추기(바뀐 파일만, 지문·그림 크기 확인, 다 받았을 때만 목록에 적기, 사라지면 숨김), 오프라인·이상한 답
(캐시 그대로, ContentCacheError), 내장 파일 다시 쓰기, 서버에 저장(바뀐 파일만 올리기, 검사, 관리자만, 숨기기 지킴).
진짜 서버와 진짜 저장 폴더는 쓰지 않습니다."""
import hashlib
import http.server
import json
import os
import shutil
import tempfile
import threading
import unittest

from content_files import crop_data, crop_files, effect_data, font_bytes, font_data, make_png, restore_content, \
    sheet_files, skin_data
from net_fake import closed_url
from online_fake import KEY, FakeCloud

from ssalmeok.core import content as C
from ssalmeok.net import content as N
from ssalmeok.net import policy as P
from ssalmeok.net.client import Client


class Stub:
    """정해 둔 답 하나만 하는 로컬 HTTP 서버 (프록시 차단 페이지 흉내)"""

    def __init__(self, status, ctype, body):
        class Handler(http.server.BaseHTTPRequestHandler):
            def _do(self):
                self.send_response(status)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            do_GET = do_POST = do_PATCH = _do

            def log_message(self, *a):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()

    @property
    def url(self):
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class FakeAuth:
    logged_in = True


class ContentCase(unittest.TestCase):
    def setUp(self):
        self.addCleanup(restore_content)
        self.cloud = FakeCloud()
        self.addCleanup(self.cloud.close)
        self.tmp = tempfile.mkdtemp(prefix="ssalmeok_content_net_")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.save_dir = os.path.join(self.tmp, "save")
        self.cloud.add_user("boss", "관리자", role="admin")
        self.cloud.add_user("joe", "보통", role="user")

    def anon(self, url=None):
        return Client(url or self.cloud.url, KEY, retries=0, sleep=lambda s: None, timeout=3)

    def user(self, uid):
        return Client(self.cloud.url, KEY, token=lambda force=False: f"acc-{uid}", retries=0, sleep=lambda s: None,
                      timeout=3)

    def cache(self, client=None):
        return N.ContentCache(self.save_dir, client or self.anon(), bundled=True)

    def downloads(self):
        return [r.path for r in self.cloud.srv.requests if r.path.startswith("/storage/v1/object/public/content/")]

    def local(self, name, data):
        path = os.path.join(self.tmp, "src", name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
        return path


class RowTest(unittest.TestCase):
    def test_parse_row_and_paths(self):
        good = {"kind": "skin", "id": "neon", "data": {}, "status": "hidden", "rev": 3, "sort": 2,
                "files": {"normal": {"path": "skin/neon/normal.png", "sha": "ab" * 32, "w": 1008, "h": 400, "bytes": 9}}}
        r = N.parse_row(good)
        self.assertEqual((r["status"], r["rev"], r["sort"]), ("hidden", 3, 2))
        self.assertEqual(r["files"]["normal"]["path"], "skin/neon/normal.png")
        for path in ("skin/other/normal.png", "crop/neon/normal.png", "skin/neon/../x.png", "skin/neon/.x.png",
                     "skin/neon/a/b.png", "skin/neon/normal.exe", None):
            bad = json.loads(json.dumps(good))
            bad["files"]["normal"]["path"] = path
            self.assertIsNone(N.parse_row(bad), path)
        self.assertIsNone(N.parse_row(dict(good, files={"normal": "skin/neon/a.png"})))
        later = dict(good, files=dict(good["files"], later={"path": "skin/neon/a.png"}))      # 더 새 앱이 더한 칸: 그 칸만 건너뜀
        self.assertEqual(N.parse_row(later), r)
        self.assertEqual(N.parse_row(dict(good, prev=later))["prev"]["files"], r["files"])
        self.assertIsNone(N.parse_row(dict(good, kind="pet")))
        self.assertIsNone(N.parse_row(dict(good, id="Neon")))
        self.assertIsNone(N.parse_row("x"))


class CacheTest(ContentCase):
    def test_sync_downloads_checks_and_applies(self):
        self.cloud.put_content("skin", "neon", skin_data(), sheet_files((255, 0, 0)))
        self.cloud.put_content("crop", "gooseberry", crop_data(), crop_files())
        self.cloud.put_content("font", "srvfont", font_data(), {"font": font_bytes()})
        self.cloud.put_content("effect", "srvrain", effect_data(), sheet_files((0, 255, 0), frames=2), status="hidden")
        cache = self.cache()
        res = cache.sync()
        self.assertEqual(sorted(res["updated"]), ["crop/gooseberry", "effect/srvrain", "font/srvfont", "skin/neon"])
        self.assertEqual(res["failed"], {})
        self.assertEqual(len(self.downloads()), 2 + 3 + 1 + 2)
        items = {(i["kind"], i["id"]): i for i in cache.items()}
        self.assertEqual(items[("effect", "srvrain")]["status"], "hidden")
        for it in items.values():
            for p in it["files"].values():
                self.assertTrue(p.startswith(os.path.join(self.save_dir, "content")) and os.path.isfile(p))
        self.assertTrue(C.apply_server(cache.items()))
        self.assertIn("neon", C.SKIN_BY_ID)
        self.assertIn("구스베리", C.CROP_BY_NAME)
        self.assertTrue(C.EFFECT_BY_ID["srvrain"]["hidden"])
        # 다시 맞춰도 받지 않음. 정보만 바뀌면(rev 오름, 지문 같음) 파일은 그대로
        n = len(self.downloads())
        self.assertEqual(cache.sync()["updated"], [])
        self.cloud.content[("skin", "neon")]["data"]["price"] = 777
        self.cloud.content[("skin", "neon")]["rev"] = 2
        cache.sync()
        self.assertEqual(len(self.downloads()), n)
        self.assertEqual({i["id"]: i for i in cache.items()}["neon"]["data"]["price"], 777)
        # 그림 하나가 바뀌면 그 항목만 다시 받음
        self.cloud.put_content("skin", "neon", skin_data(), sheet_files((1, 2, 3)), rev=3)
        res = cache.sync()
        self.assertEqual(res["updated"], ["skin/neon"])
        self.assertEqual(len(self.downloads()), n + 2)

    def test_bad_files_keep_old_entry(self):
        self.cloud.put_content("skin", "neon", skin_data(), sheet_files())
        cache = self.cache()
        cache.sync()
        old = cache.items()
        # 크기가 틀린 그림: 그 항목은 받지 않고 예전 것 그대로
        self.cloud.put_content("skin", "neon", skin_data("새 네온"), {"normal": make_png(1000, 400), "mini": make_png(216, 216)})
        res = cache.sync()
        self.assertIn("1008px", res["failed"]["skin/neon"])
        self.assertEqual(cache.items(), old)
        # 지문이 다른 파일 (CDN 이 옛 파일을 줌 흉내)
        self.cloud.put_content("skin", "neon", skin_data("또 네온"), sheet_files((9, 9, 9)))
        self.cloud.content_objects["skin/neon/mini.png"] = make_png(216, 216, (8, 8, 8))
        res = cache.sync()
        self.assertIn("서버 정보와 달라요", res["failed"]["skin/neon"])
        self.assertEqual(cache.items(), old)
        # 이 앱의 규칙에 맞지 않는 정보 (색 빠짐): 받지 않음
        self.cloud.put_content("skin", "neon", dict(skin_data(), colors={}), sheet_files())
        self.assertIn("skin/neon", cache.sync()["failed"])
        self.assertEqual(cache.items(), old)
        # 꼭 있어야 할 그림이 빠진 효과
        self.cloud.put_content("effect", "half", effect_data(), {"normal": make_png(1008, 400)})
        self.assertIn("effect/half", cache.sync()["failed"])
        self.assertNotIn("half", [i["id"] for i in cache.items()])

    def test_missing_file_on_disk_is_downloaded_again(self):
        self.cloud.put_content("crop", "gooseberry", crop_data(), crop_files())
        cache = self.cache()
        cache.sync()
        os.remove(cache.file_path("crop/gooseberry/seed.png"))
        self.assertEqual(cache.items(), [])                         # 파일이 다 있는 것만
        self.assertEqual(cache.sync()["updated"], ["crop/gooseberry"])
        self.assertEqual(len(cache.items()), 1)

    def test_gone_becomes_hidden(self):
        self.cloud.put_content("skin", "neon", skin_data(), {})
        cache = self.cache()
        cache.sync()
        del self.cloud.content[("skin", "neon")]
        self.assertEqual(cache.sync()["gone"], ["skin/neon"])
        self.assertEqual(cache.items()[0]["status"], "hidden")

    def test_gone_server_only_stays_hidden_in_table(self):
        """서버에만 있던 항목이 사라지면 숨김으로 남아 가진 사람은 계속 씀 (이슈 #211)"""
        self.cloud.put_content("skin", "neon", skin_data(), {})
        cache = self.cache()
        cache.sync()
        del self.cloud.content[("skin", "neon")]
        cache.sync()
        C.apply_server(cache.items())
        self.assertTrue(C.SKIN_BY_ID["neon"]["hidden"])

    def test_gone_bundled_id_falls_back_to_bundled(self):
        """내장에도 있는 id 의 서버 행을 지우면 서버 값이 내장 항목을 덮어쓰지 않음 (이슈 #211: 고구마)"""
        bundled = C.bundled_item("skin", "blue")["data"]
        self.cloud.put_content("skin", "blue", dict(skin_data("서버 파랑", price=777), name="서버 파랑"), {})
        self.cloud.put_content("skin", "neon", skin_data(), {})
        cache = self.cache()
        cache.sync()
        C.apply_server(cache.items())
        self.assertEqual(C.SKIN_BY_ID["blue"]["price"], 777)         # 서버 행이 있는 동안은 서버가 이김
        del self.cloud.content[("skin", "blue")]
        self.assertEqual(cache.sync()["gone"], ["skin/blue"])
        self.assertEqual([i["id"] for i in cache.items()], ["neon"])   # 사라진 내장 id 는 빠짐, 서버 전용은 남음
        C.apply_server(cache.items())
        self.assertEqual(C.SKIN_BY_ID["blue"]["price"], bundled["price"])
        self.assertFalse(C.SKIN_BY_ID["blue"].get("hidden"))
        # 지웠던 행이 다시 생기면 다시 서버 값 (gone 이 풀림)
        self.cloud.put_content("skin", "blue", skin_data("또 파랑", price=555), {})
        cache.sync()
        C.apply_server(cache.items())
        self.assertEqual(C.SKIN_BY_ID["blue"]["price"], 555)

    def test_offline_and_garbage_keep_cache(self):
        self.cloud.put_content("skin", "neon", skin_data(), sheet_files())
        cache = self.cache()
        cache.sync()
        before = cache.load_index()
        off = N.ContentCache(self.save_dir, self.anon(closed_url()))
        self.assertTrue(off.sync()["offline"])
        self.assertEqual(off.load_index()["items"], before["items"])
        self.cloud.content_fail = (200, {"message": "please log in to the network"})
        with self.assertRaises(N.ContentCacheError):
            cache.sync()
        self.assertEqual(cache.load_index(), before)
        self.cloud.content_fail = (500, {"message": "서버 오류"})
        with self.assertRaises(Exception):
            cache.sync()
        self.assertEqual(cache.load_index(), before)
        stub = Stub(403, "text/html; charset=utf-8", b"<html>blocked</html>")
        self.addCleanup(stub.close)
        self.assertTrue(N.ContentCache(self.save_dir, self.anon(stub.url)).sync()["offline"])
        self.assertEqual(cache.load_index(), before)
        self.assertEqual(len(cache.items()), 1)

    def test_garbage_file_is_rejected(self):
        self.cloud.put_content("crop", "gooseberry", crop_data(), crop_files())
        for key in list(self.cloud.content_objects):
            self.cloud.content_objects[key] = b"<html>login</html>"
        for slot, f in self.cloud.content[("crop", "gooseberry")]["files"].items():
            f["sha"] = None
        res = self.cache().sync()
        self.assertIn("crop/gooseberry", res["failed"])
        self.assertEqual(self.cache().items(), [])

    def test_bundled_file_reused(self):
        b = C.bundled_item("skin", "study")
        files = {}
        for slot, path in b["files"].items():
            with open(path, "rb") as f:
                files[slot] = f.read()
        self.cloud.put_content("skin", "study", dict(b["data"], price=1), files)
        cache = self.cache()
        cache.sync()
        self.assertEqual(cache.reused, 2)
        self.assertEqual(self.downloads(), [])
        self.assertEqual(len(cache.items()[0]["files"]), 2)

    def test_items_ignores_broken_index(self):
        cache = self.cache()
        os.makedirs(cache.root, exist_ok=True)
        with open(cache.index_path, "w", encoding="utf-8") as f:
            json.dump({"items": {"skin/x": {"kind": "skin", "id": "x", "paths": {"normal": "../../evil.png"}},
                                 "nope": "x", "skin/y": {"kind": "skin", "id": "z", "paths": {}}}}, f)
        self.assertEqual(cache.items(), [])
        with open(cache.index_path, "w", encoding="utf-8") as f:
            f.write("{broken")
        self.assertEqual(cache.items(), [])


class ScheduleCacheTest(ContentCase):
    """예약 적용: 적용 시각 전에는 prev, 지나면 지금 칸. prev 의 파일도 받아 둠. 가장 이른 미래 적용 시각"""

    def scheduled(self):
        """이미 적용된 '옛 네온'(빨강)을 '새 네온'(파랑, 다른 파일 이름)으로 1시간 뒤에 바꾸는 예약 + 30분 뒤 새로 나타나는 작물"""
        now = self.cloud.server_time()
        old = self.cloud.put_content("skin", "neon", skin_data("옛 네온"), sheet_files((255, 0, 0)))
        prev = {k: old[k] for k in ("data", "files", "status", "sort")}
        self.cloud.put_content("skin", "neon", skin_data("새 네온"), sheet_files((0, 0, 255)), rev=2, at=now + 3600,
                               prev=prev, names={"normal": "normal_new.png", "mini": "mini_new.png"})
        self.cloud.put_content("crop", "gooseberry", crop_data(), crop_files(), at=now + 1800)
        return now

    def test_prev_before_and_current_after(self):
        now = self.scheduled()
        cache = self.cache()
        res = cache.sync(server_now=now)
        self.assertEqual(res["failed"], {})
        self.assertEqual(len(self.downloads()), 2 + 2 + 3)          # 지금 칸 + prev 칸 + 작물
        before = {i["id"]: i for i in cache.items(now)}
        self.assertEqual(before["neon"]["data"]["name"], "옛 네온")
        self.assertTrue(before["neon"]["files"]["normal"].endswith("normal.png"))
        self.assertNotIn("gooseberry", before)                       # prev 가 없으면 그 시각까지 없음
        mid = {i["id"]: i for i in cache.items(now + 1801)}          # (시각 글자 왕복의 소수점 오차를 피해 1초 뒤)
        self.assertEqual((mid["neon"]["data"]["name"], "gooseberry" in mid), ("옛 네온", True))
        after = {i["id"]: i for i in cache.items(now + 3601)}
        self.assertEqual(after["neon"]["data"]["name"], "새 네온")
        self.assertTrue(after["neon"]["files"]["normal"].endswith("normal_new.png"))
        self.assertTrue(all(os.path.isfile(p) for i in after.values() for p in i["files"].values()))
        self.assertAlmostEqual(cache.next_change(now), now + 1800, delta=0.01)
        self.assertAlmostEqual(cache.next_change(now + 1801), now + 3600, delta=0.01)
        self.assertIsNone(cache.next_change(now + 3601))
        # 다시 맞춰도 받지 않음
        n = len(self.downloads())
        self.assertEqual(cache.sync(server_now=now)["updated"], [])
        self.assertEqual(len(self.downloads()), n)

    def test_applied_row_skips_prev(self):
        now = self.scheduled()
        cache = self.cache()
        cache.sync(server_now=now + 7200)                           # 이미 다 적용됨: prev 는 받지 않음
        self.assertEqual(len(self.downloads()), 2 + 3)
        self.assertEqual({i["id"]: i for i in cache.items(now + 7200)}["neon"]["data"]["name"], "새 네온")

    def test_bad_prev_keeps_old_entry(self):
        now = self.scheduled()
        cache = self.cache()
        cache.sync(server_now=now)
        old = cache.items(now)
        self.cloud.content[("skin", "neon")]["prev"]["data"] = dict(skin_data(), colors={})   # 이 앱 규칙에 맞지 않는 prev
        self.cloud.content[("skin", "neon")]["rev"] = 3
        self.assertIn("skin/neon", cache.sync(server_now=now)["failed"])
        self.assertEqual(cache.items(now), old)

    def test_old_server_without_columns(self):
        """effective_at·prev 열이 없는 예전 서버: 예전 열로 다시 읽고 늘 지금 칸"""
        self.cloud.put_content("skin", "neon", skin_data(), sheet_files())
        plain = self.cloud.srv._answer

        def old_server(req):
            if req.method == "GET" and req.path == "/rest/v1/content" and "effective_at" in req.query.get("select", ""):
                return 400, {"code": "42703", "message": "column content.effective_at does not exist"}, None
            return plain(req)
        self.cloud.srv._answer = old_server
        cache = self.cache()
        self.assertEqual(cache.sync()["updated"], ["skin/neon"])
        self.assertEqual(len(cache.items()), 1)
        self.assertEqual(N.parse_row({"kind": "skin", "id": "a", "data": {}, "files": {}})["at"], None)


class StoreTest(ContentCase):
    def store(self, uid="boss"):
        return N.ServerContentStore(self.user(uid), FakeAuth(), save_dir=self.save_dir)

    def uploads(self):
        return [r.path for r in self.cloud.srv.requests if r.method == "POST"
                and r.path.startswith("/storage/v1/object/content/")]

    def test_new_item_then_only_changed_files(self):
        s = self.store()
        files = {k: self.local(f"{k}.png", v) for k, v in sheet_files().items()}
        row = s.save("skin", "neon", skin_data(), files, sort=3)
        shas = {}
        for k, path in files.items():
            with open(path, "rb") as f:
                shas[k] = hashlib.sha256(f.read()).hexdigest()
        names = {k: f"skin/neon/{k}_{shas[k][:8]}.png" for k in files}      # 내용마다 새 이름 (덮어쓰지 않음)
        self.assertEqual(sorted(self.uploads()), sorted(f"/storage/v1/object/content/{p}" for p in names.values()))
        self.assertTrue(all(r.headers.get("x-upsert") == "false" for r in self.cloud.srv.requests
                            if r.path.startswith("/storage/v1/object/content/")))
        srv = self.cloud.content[("skin", "neon")]
        self.assertEqual((srv["status"], srv["sort"], srv["rev"]), ("active", 3, 1))
        normal = srv["files"]["normal"]
        self.assertEqual(normal["sha"], shas["normal"])
        self.assertEqual((normal["w"], normal["h"], normal["path"]), (1008, 400, names["normal"]))
        self.assertEqual(row["files"]["normal"]["path"], names["normal"])
        self.assertIsNotNone(row["at"])                                     # 시각을 안 보내면 서버가 2분 뒤로
        # 같은 파일로 다시 저장: 올리지 않고 정보만
        s.save("skin", "neon", skin_data(price=900), files)
        self.assertEqual(len(self.uploads()), 2)
        self.assertEqual(self.cloud.content[("skin", "neon")]["data"]["price"], 900)
        self.assertEqual(self.cloud.content[("skin", "neon")]["sort"], 3)    # 주지 않은 순서는 그대로
        # 한 칸만 바꿈 / 주지 않은 칸은 그대로 / None 은 비우기
        mini2 = make_png(432, 216, (1, 1, 1))
        s.save("skin", "neon", skin_data(), {"mini": self.local("m2.png", mini2)})
        self.assertEqual(self.uploads()[-1],
                         f"/storage/v1/object/content/skin/neon/mini_{hashlib.sha256(mini2).hexdigest()[:8]}.png")
        self.assertEqual(len(self.uploads()), 3)
        self.assertIn(names["mini"], self.cloud.content_objects)            # 예전 파일은 그대로 남음
        self.assertEqual(set(self.cloud.content[("skin", "neon")]["files"]), {"normal", "mini"})
        s.save("skin", "neon", skin_data(), {"normal": None, "mini": None})
        self.assertEqual(self.cloud.content[("skin", "neon")]["files"], {})
        # 받아 보면 같은 모양 (적용 시각이 지난 뒤)
        self.cloud.apply_now()
        cache = self.cache()
        cache.sync()
        self.assertEqual(cache.items()[0]["data"]["price"], 500)

    def test_same_file_again_is_not_overwritten(self):
        """되돌리기 등으로 예전과 같은 내용을 다시 올리면: 같은 이름이 이미 있어 서버가 거절(409)해도 그대로 씀"""
        s = self.store()
        files = {k: self.local(f"{k}.png", v) for k, v in sheet_files().items()}
        s.save("skin", "neon", skin_data(), files)
        first = dict(self.cloud.content_objects)
        s.save("skin", "neon", skin_data(), {"normal": None})
        row = s.save("skin", "neon", skin_data(), {"normal": files["normal"]})   # 지문이 서버에 없으니 다시 올림 -> 409
        self.assertEqual(self.cloud.content_objects, first)
        self.assertEqual(row["files"]["normal"]["path"], self.cloud.content[("skin", "neon")]["files"]["normal"]["path"])

    def test_schedule_time_and_errors(self):
        s = self.store()
        files = {k: self.local(f"{k}.png", v) for k, v in sheet_files().items()}
        at = self.cloud.server_time() + 3600
        row = s.save("skin", "neon", skin_data(), files, at=at)
        self.assertAlmostEqual(row["at"], at, delta=1)
        self.assertEqual(self.cloud.content[("skin", "neon")]["effective_at"], P.iso_time(at))
        with self.assertRaises(N.ContentError) as cm:
            s.save("skin", "neon", skin_data(price=1), files, at=self.cloud.server_time() + 30)
        self.assertEqual(str(cm.exception), N.SERVER_MESSAGES["policy_too_soon"])
        with self.assertRaises(N.ContentError) as cm:
            s.set_status("skin", "neon", C.HIDDEN, at=self.cloud.server_time() + 40 * 86400)
        self.assertEqual(str(cm.exception), N.SERVER_MESSAGES["policy_too_late"])
        got = s.set_status("skin", "neon", C.HIDDEN, at=at + 600)
        self.assertEqual((got["status"], got["at"]), (C.HIDDEN, P.parse_time(P.iso_time(at + 600))))

    def test_list_includes_hidden_with_previews(self):
        self.cloud.put_content("crop", "gooseberry", crop_data(), crop_files(), status="hidden")
        self.cloud.put_content("skin", "neon", skin_data(), sheet_files())
        s = self.store("joe")                               # 읽기는 누구나
        rows = s.list()
        self.assertEqual([(r["kind"], r["id"], r["hidden"]) for r in rows],
                         [("crop", "gooseberry", True), ("skin", "neon", False)])
        self.assertTrue(all(p and os.path.isfile(p) for r in rows for p in r["local"].values()))
        self.assertEqual([r["id"] for r in s.list("skin")], ["neon"])

    def test_validation_errors_before_upload(self):
        s = self.store()
        cases = [("skin", "Bad", skin_data(), {}), ("pet", "x", {}, {}),
                 ("skin", "neon", dict(skin_data(), price=-1), {}),
                 ("skin", "neon", skin_data(), {"normal": self.local("bad.png", make_png(1000, 400))}),
                 ("effect", "rainy", effect_data(), {"normal": self.local("n.png", make_png(1008, 400))}),
                 ("font", "srvfont", font_data(), {"font": self.local("f.png", make_png(16, 16))}),
                 ("crop", "rice2", crop_data(name="쌀"), crop_files()),
                 ("crop", "gooseberry", crop_data(), {"seed": self.local("s.png", make_png(16, 32))}),
                 ("skin", "green", dict(C.bundled_item("skin", "green")["data"], price=5), {}),
                 ("skin", "neon", skin_data(), {"sprout": self.local("x.png", make_png(16, 16))})]
        for kind, iid, data, files in cases:
            files = {k: (v if isinstance(v, str) else self.local(f"{k}.png", v)) for k, v in files.items()}
            with self.assertRaises(N.ContentInvalidError, msg=(kind, iid)) as cm:
                s.save(kind, iid, data, files)
            self.assertTrue(cm.exception.errors)
        self.assertEqual(self.uploads(), [])
        self.assertEqual(self.cloud.content, {})

    def test_crop_name_locked_on_server(self):
        s = self.store()
        files = {k: self.local(f"{k}.png", v) for k, v in crop_files().items()}
        s.save("crop", "gooseberry", crop_data(), files)
        self.cloud.apply_now()                              # 예약 시각이 지남
        restore_content()
        C.apply_server(self.cache().items() if self.cache().sync() else [])
        with self.assertRaises(N.ContentInvalidError) as cm:
            s.save("crop", "gooseberry", crop_data(name="딸기2"), files)
        self.assertIn("바꿀 수 없어요", str(cm.exception))
        self.cloud.content[("crop", "gooseberry")]["data"]["name"] = "구스베리"
        restore_content()                                   # 앱이 몰라도 서버가 막음
        with self.assertRaises(N.ContentError) as cm:
            s.save("crop", "gooseberry", crop_data(name="딸기2"), files)
        self.assertIn("작물 이름은 바꿀 수 없어요", str(cm.exception))

    def test_not_admin(self):
        files = {k: self.local(f"{k}.png", v) for k, v in sheet_files().items()}
        with self.assertRaises(N.ContentPermissionError) as cm:
            self.store("joe").save("skin", "neon", skin_data(), files)
        self.assertEqual(str(cm.exception), "관리자만 고칠 수 있어요.")
        with self.assertRaises(N.ContentPermissionError):           # 파일 없이 행만 (insert 가 막힘)
            self.store("joe").save("skin", "neon", skin_data(), {})
        self.store().save("skin", "neon", skin_data(), {})
        with self.assertRaises(N.ContentPermissionError):           # 고치기 (PATCH 0줄)
            self.store("joe").save("skin", "neon", skin_data(price=1), {})
        with self.assertRaises(N.ContentPermissionError):
            self.store("joe").set_status("skin", "neon", "hidden")
        self.assertEqual(self.cloud.content[("skin", "neon")]["data"]["price"], 500)

    def test_hide_and_show(self):
        s = self.store()
        s.save("skin", "neon", skin_data(), {})
        self.assertEqual(s.set_status("skin", "neon", "hidden")["status"], "hidden")
        self.assertEqual(s.set_status("skin", "neon", "active")["status"], "active")
        for kind, iid in (("skin", "green"), ("font", "default"), ("crop", "daisy")):
            with self.assertRaises(N.ContentInvalidError, msg=iid):
                s.set_status(kind, iid, "hidden")
        # 서버에 없는 내장 항목을 숨기면 내장 정보·그림으로 먼저 만듦
        row = s.set_status("skin", "study", "hidden")
        self.assertEqual((row["status"], set(row["files"])), ("hidden", {"normal", "mini"}))
        self.assertEqual(self.cloud.content[("skin", "study")]["data"]["name"], "서재")
        self.assertIsNone(s.set_status("skin", "blue", "active"))
        with self.assertRaises(N.ContentError):
            s.set_status("skin", "nothing_here", "hidden")

    def test_offline_save_is_content_error(self):
        s = N.ServerContentStore(Client(closed_url(), KEY, token=lambda force=False: "acc-boss", retries=0,
                                        sleep=lambda s: None, timeout=2), FakeAuth(), save_dir=self.save_dir)
        with self.assertRaises(N.ContentError):
            s.save("skin", "neon", skin_data(), {})
        auth = FakeAuth()
        auth.logged_in = False
        with self.assertRaises(N.ContentError) as cm:
            N.ServerContentStore(self.user("boss"), auth, save_dir=self.save_dir).save("skin", "neon", skin_data(), {})
        self.assertIn("로그인", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
