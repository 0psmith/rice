"""updater / version 단위 테스트 (화면·네트워크 없이, 받기는 로컬 HTTP 서버로).
실행:  uv run python -m unittest discover tests"""
import functools
import hashlib
import http.server
import os
import pathlib
import sys
import tempfile
import threading
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src")]

import updater  # noqa: E402
from version import is_newer, parse_version  # noqa: E402


def rel(tag, body="", assets=True, draft=False, pre=False):
    a = []
    if assets:
        a = [{"name": updater.ASSET_NAME, "browser_download_url": f"http://x/{tag}/exe", "size": 10},
             {"name": updater.SHA_NAME, "browser_download_url": f"http://x/{tag}/sha"}]
    return {"tag_name": tag, "body": body, "assets": a, "draft": draft, "prerelease": pre,
            "html_url": f"http://x/{tag}"}


class VersionTest(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(parse_version("2.3"), (2, 3, 0))
        self.assertEqual(parse_version("v2.3.1"), (2, 3, 1))
        self.assertIsNone(parse_version("공지"))
        self.assertIsNone(parse_version("2.3-beta"))

    def test_newer(self):
        self.assertTrue(is_newer("v2.10", "2.9"))       # 글자 비교가 아니라 숫자 비교
        self.assertFalse(is_newer("2.3", "2.3.0"))
        self.assertFalse(is_newer("bad", "2.3"))


class PickTest(unittest.TestCase):
    def test_none_when_not_newer(self):
        self.assertIsNone(updater.pick_update([rel("v2.3"), rel("v2.2")], "2.3"))

    def test_picks_newest_and_collects_skipped_notes(self):
        rels = [rel("v2.4", "넷"), rel("v2.6", "여섯", draft=True), rel("v2.5", "다섯"), rel("v2.3", "셋")]
        info = updater.pick_update(rels, "2.3")
        self.assertEqual(info["version"], "2.5")
        self.assertEqual(info["notes"], [("2.5", "다섯"), ("2.4", "넷")])
        self.assertEqual(info["url"], "http://x/v2.5/exe")

    def test_skips_prerelease_and_missing_assets(self):
        rels = [rel("v2.6", pre=True), rel("v2.5", "다섯", assets=False), rel("v2.4", "넷")]
        info = updater.pick_update(rels, "2.3")
        self.assertEqual(info["version"], "2.4")
        self.assertEqual(info["notes"], [("2.4", "넷")])


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


class DownloadTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = pathlib.Path(self.tmp.name)
        self.payload = os.urandom(200_000)
        (d / "app.exe").write_bytes(self.payload)
        (d / "app.sha").write_text(hashlib.sha256(self.payload).hexdigest() + "  app.exe\n")
        (d / "bad.sha").write_text("0" * 64)
        handler = functools.partial(_Quiet, directory=self.tmp.name)
        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}"
        self.dest = str(d / "out.new")

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.tmp.cleanup()

    def info(self, sha="app.sha"):
        return {"url": f"{self.base}/app.exe", "sha_url": f"{self.base}/{sha}", "size": len(self.payload)}

    def test_ok(self):
        seen = []
        updater.download(self.info(), self.dest, lambda g, t: seen.append((g, t)))
        self.assertEqual(pathlib.Path(self.dest).read_bytes(), self.payload)
        self.assertEqual(seen[-1], (len(self.payload), len(self.payload)))

    def test_bad_sha_removes_file(self):
        with self.assertRaises(updater.UpdateError):
            updater.download(self.info("bad.sha"), self.dest)
        self.assertFalse(os.path.exists(self.dest))

    def test_cancel(self):
        with self.assertRaises(updater.UpdateError):
            updater.download(self.info(), self.dest, cancelled=lambda: True)
        self.assertFalse(os.path.exists(self.dest))

    def test_missing_sha(self):
        with self.assertRaises(updater.UpdateError):
            updater.download(self.info("nope.sha"), self.dest)


class InstallTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.exe = os.path.join(self.tmp.name, "쌀먹_qt.exe")
        pathlib.Path(self.exe).write_bytes(b"old")

    def tearDown(self):
        self.tmp.cleanup()

    def test_swap_and_cleanup(self):
        new = self.exe + updater.NEW_SUFFIX
        pathlib.Path(new).write_bytes(b"new")
        pathlib.Path(self.exe + updater.OLD_SUFFIX).write_bytes(b"older")     # 지난번에 남은 것
        updater.install(new, self.exe)
        self.assertEqual(pathlib.Path(self.exe).read_bytes(), b"new")
        self.assertEqual(pathlib.Path(self.exe + updater.OLD_SUFFIX).read_bytes(), b"old")
        self.assertFalse(os.path.exists(new))
        updater.cleanup_old(self.exe)
        self.assertFalse(os.path.exists(self.exe + updater.OLD_SUFFIX))
        self.assertTrue(os.path.exists(self.exe))

    def test_rollback_when_new_missing(self):
        with self.assertRaises(updater.UpdateError):
            updater.install(self.exe + updater.NEW_SUFFIX, self.exe)
        self.assertEqual(pathlib.Path(self.exe).read_bytes(), b"old")
        self.assertFalse(os.path.exists(self.exe + updater.OLD_SUFFIX))

    def test_cleanup_keeps_new_when_asked(self):
        pathlib.Path(self.exe + updater.NEW_SUFFIX).write_bytes(b"downloading")
        pathlib.Path(self.exe + updater.OLD_SUFFIX).write_bytes(b"old")
        updater.cleanup_old(self.exe, new=False)
        self.assertTrue(os.path.exists(self.exe + updater.NEW_SUFFIX))
        self.assertFalse(os.path.exists(self.exe + updater.OLD_SUFFIX))


class RestartArgsTest(unittest.TestCase):
    def test_after_update_pid(self):
        self.assertEqual(updater.after_update_pid(["x.exe", "--after-update", "123"]), 123)
        self.assertIsNone(updater.after_update_pid(["x.exe"]))
        self.assertIsNone(updater.after_update_pid(["x.exe", "--after-update"]))

    def test_clean_env(self):
        env = updater.clean_env({"_PYI_APPLICATION_HOME_DIR": "x", "_MEIPASS2": "y", "QT_PLUGIN_PATH": "z",
                                 "PATH": "C:\\a", "KEEP": "1"})
        self.assertEqual(env["PYINSTALLER_RESET_ENVIRONMENT"], "1")
        self.assertEqual(env["KEEP"], "1")
        for k in ("_PYI_APPLICATION_HOME_DIR", "_MEIPASS2", "QT_PLUGIN_PATH"):
            self.assertNotIn(k, env)


if __name__ == "__main__":
    unittest.main()
