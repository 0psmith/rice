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
        self.assertIsNone(N.parse_row(dict(good, files={"sprout": {"path": "skin/neon/a.png"}})))
        self.assertIsNone(N.parse_row(dict(good, kind="pet")))
        self.assertIsNone(N.parse_row(dict(good, id="Neon")))
        self.assertIsNone(N.parse_row("x"))


class CacheTest(ContentCase):
    def test_sync_downloads_checks_and_applies(self):
        self.cloud.put_content("skin", "neon", skin_data(), sheet_files((255, 0, 0)))
        self.cloud.put_content("crop", "blueberry", crop_data(), crop_files())
        self.cloud.put_content("font", "srvfont", font_data(), {"font": font_bytes()})
        self.cloud.put_content("effect", "srvrain", effect_data(), sheet_files((0, 255, 0), frames=2), status="hidden")
        cache = self.cache()
        res = cache.sync()
        self.assertEqual(sorted(res["updated"]), ["crop/blueberry", "effect/srvrain", "font/srvfont", "skin/neon"])
        self.assertEqual(res["failed"], {})
        self.assertEqual(len(self.downloads()), 2 + 3 + 1 + 2)
        items = {(i["kind"], i["id"]): i for i in cache.items()}
        self.assertEqual(items[("effect", "srvrain")]["status"], "hidden")
        for it in items.values():
            for p in it["files"].values():
                self.assertTrue(p.startswith(os.path.join(self.save_dir, "content")) and os.path.isfile(p))
        self.assertTrue(C.apply_server(cache.items()))
        self.assertIn("neon", C.SKIN_BY_ID)
        self.assertIn("블루베리", C.CROP_BY_NAME)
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
        self.cloud.put_content("crop", "blueberry", crop_data(), crop_files())
        cache = self.cache()
        cache.sync()
        os.remove(cache.file_path("crop/blueberry/seed.png"))
        self.assertEqual(cache.items(), [])                         # 파일이 다 있는 것만
        self.assertEqual(cache.sync()["updated"], ["crop/blueberry"])
        self.assertEqual(len(cache.items()), 1)

    def test_gone_becomes_hidden(self):
        self.cloud.put_content("skin", "neon", skin_data(), {})
        cache = self.cache()
        cache.sync()
        del self.cloud.content[("skin", "neon")]
        self.assertEqual(cache.sync()["gone"], ["skin/neon"])
        self.assertEqual(cache.items()[0]["status"], "hidden")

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
        self.cloud.put_content("crop", "blueberry", crop_data(), crop_files())
        for key in list(self.cloud.content_objects):
            self.cloud.content_objects[key] = b"<html>login</html>"
        for slot, f in self.cloud.content[("crop", "blueberry")]["files"].items():
            f["sha"] = None
        res = self.cache().sync()
        self.assertIn("crop/blueberry", res["failed"])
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
        self.assertEqual(sorted(self.uploads()), ["/storage/v1/object/content/skin/neon/mini.png",
                                                  "/storage/v1/object/content/skin/neon/normal.png"])
        srv = self.cloud.content[("skin", "neon")]
        self.assertEqual((srv["status"], srv["sort"], srv["rev"]), ("active", 3, 1))
        normal = srv["files"]["normal"]
        with open(files["normal"], "rb") as f:
            self.assertEqual(normal["sha"], hashlib.sha256(f.read()).hexdigest())
        self.assertEqual((normal["w"], normal["h"], normal["path"]), (1008, 400, "skin/neon/normal.png"))
        self.assertEqual(row["files"]["normal"]["path"], "skin/neon/normal.png")
        # 같은 파일로 다시 저장: 올리지 않고 정보만
        s.save("skin", "neon", skin_data(price=900), files)
        self.assertEqual(len(self.uploads()), 2)
        self.assertEqual(self.cloud.content[("skin", "neon")]["data"]["price"], 900)
        self.assertEqual(self.cloud.content[("skin", "neon")]["sort"], 3)    # 주지 않은 순서는 그대로
        # 한 칸만 바꿈 / 주지 않은 칸은 그대로 / None 은 비우기
        s.save("skin", "neon", skin_data(), {"mini": self.local("m2.png", make_png(432, 216, (1, 1, 1)))})
        self.assertEqual(self.uploads()[-1], "/storage/v1/object/content/skin/neon/mini.png")
        self.assertEqual(len(self.uploads()), 3)
        self.assertEqual(set(self.cloud.content[("skin", "neon")]["files"]), {"normal", "mini"})
        s.save("skin", "neon", skin_data(), {"normal": None, "mini": None})
        self.assertEqual(self.cloud.content[("skin", "neon")]["files"], {})
        # 받아 보면 같은 모양
        cache = self.cache()
        cache.sync()
        self.assertEqual(cache.items()[0]["data"]["price"], 500)

    def test_list_includes_hidden_with_previews(self):
        self.cloud.put_content("crop", "blueberry", crop_data(), crop_files(), status="hidden")
        self.cloud.put_content("skin", "neon", skin_data(), sheet_files())
        s = self.store("joe")                               # 읽기는 누구나
        rows = s.list()
        self.assertEqual([(r["kind"], r["id"], r["hidden"]) for r in rows],
                         [("crop", "blueberry", True), ("skin", "neon", False)])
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
                 ("crop", "blueberry", crop_data(), {"seed": self.local("s.png", make_png(16, 32))}),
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
        s.save("crop", "blueberry", crop_data(), files)
        restore_content()
        C.apply_server(self.cache().items() if self.cache().sync() else [])
        with self.assertRaises(N.ContentInvalidError) as cm:
            s.save("crop", "blueberry", crop_data(name="딸기2"), files)
        self.assertIn("바꿀 수 없어요", str(cm.exception))
        self.cloud.content[("crop", "blueberry")]["data"]["name"] = "블루베리"
        restore_content()                                   # 앱이 몰라도 서버가 막음
        with self.assertRaises(N.ContentError) as cm:
            s.save("crop", "blueberry", crop_data(name="딸기2"), files)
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
        for kind, iid in (("skin", "green"), ("font", "default"), ("crop", "rice")):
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
