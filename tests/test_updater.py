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
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QObject  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from ssalmeok.ui.windows.update import UpdateManager  # noqa: E402
from ssalmeok.update import updater  # noqa: E402
from ssalmeok.update.version import is_newer, parse_version  # noqa: E402

APP = QApplication.instance() or QApplication([])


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


class ApiUrlTest(unittest.TestCase):
    """SSALMEOK_UPDATE_API 는 소스 실행이거나 SSALMEOK_UPDATE_TEST=1 을 함께 줄 때만 따름"""

    def url(self, frozen, **env):
        base = {k: v for k, v in os.environ.items() if not k.startswith("SSALMEOK_UPDATE")}
        with mock.patch.dict(os.environ, {**base, **env}, clear=True),                 mock.patch.object(sys, "frozen", frozen, create=True):
            return updater.api_url()

    def test_default(self):
        self.assertEqual(self.url(True), updater.API_URL)
        self.assertEqual(self.url(False), updater.API_URL)

    def test_source_run_honors_override(self):
        self.assertEqual(self.url(False, SSALMEOK_UPDATE_API="http://t/x"), "http://t/x")

    def test_exe_ignores_override_without_opt_in(self):
        self.assertEqual(self.url(True, SSALMEOK_UPDATE_API="http://t/x"), updater.API_URL)
        self.assertEqual(self.url(True, SSALMEOK_UPDATE_API="http://t/x", SSALMEOK_UPDATE_TEST="0"), updater.API_URL)

    def test_exe_honors_override_with_opt_in(self):
        self.assertEqual(self.url(True, SSALMEOK_UPDATE_API="http://t/x", SSALMEOK_UPDATE_TEST="1"), "http://t/x")


class _FakeWin(QObject):
    """UpdateManager 가 쓰는 MainWindow 쪽 속성만 흉내"""

    def __init__(self):
        super().__init__()
        self.settings = {"auto_update": False}
        self.settings_win = None
        self.update_win = None
        self.restarted = []
        self.ctl = mock.Mock()                       # 다시 켜기 직전 write_carry() 를 부름

    def restart_for_update(self, exe):
        self.restarted.append(exe)


class CancelRaceTest(unittest.TestCase):
    """C9: 받는 도중 [취소]를 눌렀는데 받기가 그대로 끝나도 설치하거나 다시 켜면 안 됨"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.exe = os.path.join(self.tmp.name, "app.exe")
        pathlib.Path(self.exe).write_bytes(b"old")
        self.win = _FakeWin()
        self.errors = []
        self.win.update_win = mock.Mock(show_error=self.errors.append)
        self.gate = threading.Event()               # 풀리기 전까지 가짜 받기가 끝나지 않음
        self.started = threading.Event()
        self.patches = [
            mock.patch.object(sys, "executable", self.exe),
            mock.patch.object(updater, "can_self_update", lambda: True),
            mock.patch.object(updater, "download", self.fake_download),
            mock.patch.object(updater, "check", lambda *a, **k: None),     # 5초 뒤 확인이 네트워크로 가지 않게
        ]
        for p in self.patches:
            p.start()
        self.mgr = UpdateManager(self.win)

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.mgr.timer.stop()
        self.tmp.cleanup()

    def fake_download(self, info, dest, progress=None, cancelled=None, timeout=30):
        """받기는 끝까지 간 파일을 남기는 가짜 (취소 확인은 일부러 안 함 = 마지막 청크를 읽는 중이라는 상황)"""
        pathlib.Path(dest).write_bytes(b"new")
        self.started.set()
        self.gate.wait(5)
        return dest

    def pump(self, until, secs=5):
        end = time.time() + secs
        while not until() and time.time() < end:
            APP.processEvents()
            time.sleep(0.005)
        self.assertTrue(until(), "시간 안에 끝나지 않음")

    def test_cancel_then_finish_does_not_install(self):
        self.mgr.start_download({"version": "9.9"})
        self.assertTrue(self.started.wait(5))
        self.mgr.stop_download()                    # 취소를 누름
        self.gate.set()                             # 그래도 받기는 끝남
        self.pump(lambda: not self.mgr.downloading)
        self.assertEqual(pathlib.Path(self.exe).read_bytes(), b"old")        # 바뀌지 않음
        self.assertFalse(os.path.exists(self.exe + updater.OLD_SUFFIX))
        self.assertFalse(os.path.exists(self.exe + updater.NEW_SUFFIX))      # 받은 파일 지움
        time.sleep(0.5)
        APP.processEvents()
        self.assertEqual(self.win.restarted, [])                             # 다시 켜지 않음
        self.assertEqual(self.errors, ["받기를 멈췄어요"])

    def test_no_cancel_installs_and_restarts(self):
        self.mgr.start_download({"version": "9.9"})
        self.assertTrue(self.started.wait(5))
        self.gate.set()
        self.pump(lambda: not self.mgr.downloading)
        self.assertEqual(pathlib.Path(self.exe).read_bytes(), b"new")
        self.pump(lambda: self.win.restarted, 3)                             # 300ms 뒤 다시 켬
        self.assertEqual(self.win.restarted, [self.exe])
        self.win.ctl.write_carry.assert_called_once_with()                   # 부스트를 넘길 파일을 먼저 씀

    def test_carry_failure_does_not_block_restart(self):
        self.win.ctl.write_carry.side_effect = OSError("disk")
        self.mgr.start_download({"version": "9.9"})
        self.assertTrue(self.started.wait(5))
        self.gate.set()
        self.pump(lambda: self.win.restarted, 5)
        self.assertEqual(self.win.restarted, [self.exe])

    def test_cancel_writes_no_carry(self):
        self.mgr.start_download({"version": "9.9"})
        self.assertTrue(self.started.wait(5))
        self.mgr.stop_download()
        self.gate.set()
        self.pump(lambda: not self.mgr.downloading)
        time.sleep(0.5)
        APP.processEvents()
        self.win.ctl.write_carry.assert_not_called()

    def test_can_retry_after_cancel(self):
        self.mgr.start_download({"version": "9.9"})
        self.assertTrue(self.started.wait(5))
        self.mgr.stop_download()
        self.gate.set()
        self.pump(lambda: not self.mgr.downloading)
        self.started.clear()
        self.mgr.start_download({"version": "9.9"})                          # 다시 시도: 이전 취소가 남아 있으면 안 됨
        self.assertTrue(self.started.wait(5))
        self.pump(lambda: not self.mgr.downloading)
        self.assertEqual(pathlib.Path(self.exe).read_bytes(), b"new")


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


class TimerOwnershipTest(unittest.TestCase):
    """타이머는 관리자가 가짐: 관리자가 사라지면 첫 확인도 다시 켜기도 울리지 않음"""

    def test_first_check_dies_with_manager(self):
        calls = []
        with mock.patch.object(updater, "check", lambda *a, **k: calls.append(1)), \
                mock.patch("ssalmeok.ui.windows.update.UPDATE_FIRST_MS", 30):
            win = _FakeWin()
            win.settings["auto_update"] = True
            mgr = UpdateManager(win)
            self.assertTrue(mgr.first.isActive())
            mgr.deleteLater()
            win.deleteLater()
            end = time.time() + 0.4
            while time.time() < end:
                APP.sendPostedEvents(None, 52)         # QEvent.DeferredDelete
                APP.processEvents()
                time.sleep(0.01)
        self.assertEqual(calls, [])

    def test_first_check_fires_when_alive(self):
        calls = []
        with mock.patch.object(updater, "check", lambda *a, **k: calls.append(1)), \
                mock.patch("ssalmeok.ui.windows.update.UPDATE_FIRST_MS", 20):
            win = _FakeWin()
            win.settings["auto_update"] = True
            mgr = UpdateManager(win)
            end = time.time() + 3
            while not calls and time.time() < end:
                APP.processEvents()
                time.sleep(0.01)
            mgr.timer.stop()
        self.assertEqual(calls, [1])
