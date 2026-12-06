"""설치판(인스톨러) 관련 테스트: 판 구분, 판마다 고르는 자산, 설치 파일 명령줄, 설치판 업데이트 흐름, 자동 실행(레지스트리),
그리고 installer/ssalmeok.iss 가 앱과 같은 이름(뮤텍스, Run 값, 설치판 표시 파일, 자산 이름)을 쓰는지.
자동 실행 테스트는 진짜 Run 키가 아니라 테스트마다 다른 HKCU 키를 쓰고 끝나면 지웁니다.
실행:  uv run python -m unittest discover tests"""
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QObject  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from ssalmeok.platform import autostart, single_instance  # noqa: E402
from ssalmeok.ui.windows.update import UpdateManager  # noqa: E402
from ssalmeok.update import updater  # noqa: E402

APP = QApplication.instance() or QApplication([])
ROOT = pathlib.Path(__file__).resolve().parent.parent
ISS = ROOT / "installer" / "ssalmeok.iss"


def rel(tag, portable=True, setup=True):
    a = []
    if portable:
        a += [{"name": updater.ASSET_NAME, "browser_download_url": f"http://x/{tag}/exe", "size": 10},
              {"name": updater.SHA_NAME, "browser_download_url": f"http://x/{tag}/exe.sha"}]
    if setup:
        a += [{"name": updater.SETUP_ASSET_NAME, "browser_download_url": f"http://x/{tag}/setup", "size": 20},
              {"name": updater.SETUP_SHA_NAME, "browser_download_url": f"http://x/{tag}/setup.sha"}]
    return {"tag_name": tag, "body": tag, "assets": a, "draft": False, "prerelease": False, "html_url": f"http://x/{tag}"}


@unittest.skipUnless(os.name == "nt", "Windows 전용 (Mac 의 exe 는 늘 MAC 판, tests/test_mac.py)")
class EditionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.exe = os.path.join(self.tmp.name, "쌀먹_qt.exe")
        pathlib.Path(self.exe).write_bytes(b"x")

    def test_source(self):
        self.assertEqual(updater.edition(self.exe, frozen=False), updater.SOURCE)

    def test_portable_without_marker(self):
        self.assertEqual(updater.edition(self.exe, frozen=True), updater.PORTABLE)

    def test_installed_with_marker(self):
        pathlib.Path(self.tmp.name, updater.INSTALLED_MARKER).write_text("x", encoding="utf-8")
        self.assertEqual(updater.edition(self.exe, frozen=True), updater.INSTALLED)
        self.assertEqual(updater.edition(self.exe, frozen=False), updater.SOURCE)     # py 실행은 표시가 있어도 소스

    def test_default_uses_running_program(self):
        with mock.patch.object(sys, "frozen", True, create=True), mock.patch.object(sys, "executable", self.exe):
            self.assertEqual(updater.edition(), updater.PORTABLE)
            pathlib.Path(self.tmp.name, updater.INSTALLED_MARKER).write_text("x", encoding="utf-8")
            self.assertEqual(updater.edition(), updater.INSTALLED)
            self.assertTrue(updater.can_self_update())                 # 두 판 모두 업데이트 가능


class PickByEditionTest(unittest.TestCase):
    def test_each_edition_gets_its_asset(self):
        rels = [rel("v2.4")]
        inst = updater.pick_update(rels, "2.3", updater.INSTALLED)
        port = updater.pick_update(rels, "2.3", updater.PORTABLE)
        self.assertEqual((inst["url"], inst["sha_url"], inst["edition"]),
                         ("http://x/v2.4/setup", "http://x/v2.4/setup.sha", updater.INSTALLED))
        self.assertEqual((port["url"], port["sha_url"], port["edition"]),
                         ("http://x/v2.4/exe", "http://x/v2.4/exe.sha", updater.PORTABLE))
        self.assertEqual(inst["size"], 20)

    def test_installed_needs_setup_asset(self):
        """설치 파일이 없는 릴리스(예: 인스톨러 전 릴리스)는 설치판이 건너뜀. 포터블은 그대로 받음"""
        rels = [rel("v2.5", setup=False), rel("v2.4")]
        inst = updater.pick_update(rels, "2.3", updater.INSTALLED)
        self.assertEqual(inst["version"], "2.4")
        self.assertIsNone(updater.pick_update([rel("v2.5", setup=False)], "2.3", updater.INSTALLED))
        self.assertEqual(updater.pick_update(rels, "2.3", updater.PORTABLE)["version"], "2.5")

    def test_portable_needs_portable_asset(self):
        self.assertIsNone(updater.pick_update([rel("v2.5", portable=False)], "2.3", updater.PORTABLE))

    def test_source_run_checks_portable_asset(self):
        with mock.patch.object(updater, "can_self_update", lambda: False):
            info = updater.pick_update([rel("v2.4", setup=False)], "2.3")
        self.assertEqual(info["edition"], updater.SOURCE)
        self.assertEqual(info["url"], "http://x/v2.4/exe")


class DownloadPathTest(unittest.TestCase):
    def test_paths(self):
        exe = os.path.join("C:\\", "x", "쌀먹_qt.exe")
        self.assertEqual(updater.download_path({"edition": updater.PORTABLE}, exe), exe + updater.NEW_SUFFIX)
        self.assertEqual(updater.download_path({}, exe), exe + updater.NEW_SUFFIX)
        with tempfile.TemporaryDirectory() as t, mock.patch.object(tempfile, "gettempdir", lambda: t):
            p = updater.download_path({"edition": updater.INSTALLED}, exe)
            self.assertEqual(p, os.path.join(t, updater.UPDATE_DIR_NAME, updater.SETUP_ASSET_NAME))
            self.assertTrue(os.path.isdir(os.path.dirname(p)))
            pathlib.Path(p).write_bytes(b"setup")
            updater.cleanup_setup()
            self.assertFalse(os.path.exists(os.path.dirname(p)))


class SetupCommandTest(unittest.TestCase):
    def test_command_line(self):
        self.assertEqual(updater.setup_command("C:\\t\\ssalmeok_setup.exe", 1234),
                         ["C:\\t\\ssalmeok_setup.exe", "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/oldpid=1234"])
        self.assertEqual(updater.setup_command("s.exe")[-1], f"/oldpid={os.getpid()}")

    @unittest.skipUnless(os.name == "nt", "Windows 전용 (Windows 경로를 씀)")
    def test_run_setup_detached_with_clean_env(self):
        with mock.patch.object(subprocess, "Popen") as popen, \
                mock.patch.dict(os.environ, {"_PYI_APPLICATION_HOME_DIR": "x"}):
            updater.run_setup("C:\\t\\ssalmeok_setup.exe", 99)
        args, kw = popen.call_args
        self.assertEqual(args[0], ["C:\\t\\ssalmeok_setup.exe", *updater.SETUP_ARGS, "/oldpid=99"])
        self.assertEqual(kw["cwd"], "C:\\t")
        self.assertEqual(kw["env"]["PYINSTALLER_RESET_ENVIRONMENT"], "1")
        self.assertNotIn("_PYI_APPLICATION_HOME_DIR", kw["env"])
        if os.name == "nt":
            self.assertTrue(kw["creationflags"] & subprocess.DETACHED_PROCESS)

    def test_run_setup_failure(self):
        with mock.patch.object(subprocess, "Popen", side_effect=FileNotFoundError(2, "없음")):
            with self.assertRaises(updater.UpdateError):
                updater.run_setup("C:\\nope\\ssalmeok_setup.exe", 1)


class _FakeWin(QObject):
    def __init__(self):
        super().__init__()
        self.settings = {"auto_update": False}
        self.settings_win = None
        self.update_win = None
        self.restarted = []
        self.closed = 0
        self.ctl = mock.Mock()

    def restart_for_update(self, exe):
        self.restarted.append(exe)

    def quit_app(self):
        self.closed += 1


class InstalledUpdateFlowTest(unittest.TestCase):
    """설치판: 받은 설치 파일로 exe 를 바꾸지 않고, carry -> 저장 -> 설치 파일 실행 -> 창 닫기 순서"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.exe = os.path.join(self.tmp.name, "app.exe")
        pathlib.Path(self.exe).write_bytes(b"old")
        self.setup = os.path.join(self.tmp.name, "upd", updater.SETUP_ASSET_NAME)
        os.makedirs(os.path.dirname(self.setup))
        self.win = _FakeWin()
        self.errors = []
        self.win.update_win = mock.Mock(show_error=self.errors.append)
        self.order = []
        self.win.ctl.write_carry.side_effect = lambda: self.order.append("carry")
        self.win.ctl.save_now.side_effect = lambda: self.order.append("save")
        self.ran = []
        self.run_error = None
        self.patches = [
            mock.patch.object(sys, "executable", self.exe),
            mock.patch.object(updater, "can_self_update", lambda: True),
            mock.patch.object(updater, "download_path", lambda info, exe=None: self.setup),
            mock.patch.object(updater, "download", self.fake_download),
            mock.patch.object(updater, "run_setup", self.fake_run),
            mock.patch.object(updater, "check", lambda *a, **k: None),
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
        pathlib.Path(dest).write_bytes(b"setup")
        return dest

    def fake_run(self, path, pid=None):
        if self.run_error:
            raise updater.UpdateError(self.run_error)
        self.order.append("run")
        self.ran.append(path)

    def pump(self, until, secs=5):
        end = time.time() + secs
        while not until() and time.time() < end:
            APP.processEvents()
            time.sleep(0.005)
        self.assertTrue(until(), "시간 안에 끝나지 않음")

    def test_runs_setup_and_closes(self):
        self.mgr.start_download({"version": "9.9", "edition": updater.INSTALLED})
        self.pump(lambda: self.win.closed)
        self.assertEqual(self.ran, [self.setup])
        self.assertEqual(self.order, ["carry", "save", "run"])
        self.assertEqual(pathlib.Path(self.exe).read_bytes(), b"old")          # exe 는 설치 파일이 바꿈
        self.assertFalse(os.path.exists(self.exe + updater.OLD_SUFFIX))
        self.assertEqual(self.win.restarted, [])                                # 포터블식 다시 켜기는 안 함

    def test_setup_launch_failure_keeps_running(self):
        self.run_error = "설치 파일을 실행하지 못했어요 (x)"
        self.mgr.start_download({"version": "9.9", "edition": updater.INSTALLED})
        self.pump(lambda: self.errors)
        self.assertEqual(self.errors, [self.run_error])
        self.assertEqual(self.win.closed, 0)
        self.win.ctl.discard_carry.assert_called_once_with()                    # 넘길 파일은 쓰지 않으니 지움
        self.assertFalse(os.path.exists(self.setup))

    def test_cancel_does_not_run_setup(self):
        gate = threading.Event()

        def slow(info, dest, progress=None, cancelled=None, timeout=30):
            pathlib.Path(dest).write_bytes(b"setup")
            gate.wait(5)
            return dest

        with mock.patch.object(updater, "download", slow):
            self.mgr.start_download({"version": "9.9", "edition": updater.INSTALLED})
            self.mgr.stop_download()
            gate.set()
            self.pump(lambda: not self.mgr.downloading)
        time.sleep(0.5)
        APP.processEvents()
        self.assertEqual(self.ran, [])
        self.assertEqual(self.win.closed, 0)
        self.assertFalse(os.path.exists(self.setup))


@unittest.skipUnless(os.name == "nt", "Windows 전용")
class AutostartTest(unittest.TestCase):
    """진짜 Run 키 대신 HKCU\\Software\\ssalmeok-test-<pid> 를 쓰고 끝나면 키째 지움"""

    def setUp(self):
        import winreg
        self.winreg = winreg
        self.key = f"Software\\ssalmeok-test-{os.getpid()}"
        self.addCleanup(self.drop_key)
        self.exe = "C:\\Users\\x\\AppData\\Local\\Programs\\쌀먹\\쌀먹_qt.exe"

    def drop_key(self):
        try:
            self.winreg.DeleteKey(self.winreg.HKEY_CURRENT_USER, self.key)
        except OSError:
            pass

    def kw(self, exe=None):
        return {"exe": exe or self.exe, "key": self.key, "name": autostart.VALUE_NAME}

    def test_on_off(self):
        self.assertEqual(autostart.state(**self.kw()), autostart.OFF)
        self.assertIsNone(autostart.set_enabled(True, **self.kw()))
        self.assertEqual(autostart.read(self.key), f'"{self.exe}"')
        self.assertEqual(autostart.state(**self.kw()), autostart.ON)
        self.assertEqual(autostart.state(**self.kw(self.exe.upper())), autostart.ON)     # 대소문자 무시
        self.assertIsNone(autostart.set_enabled(False, **self.kw()))
        self.assertIsNone(autostart.read(self.key))
        self.assertEqual(autostart.state(**self.kw()), autostart.OFF)

    def test_other_location(self):
        other = "D:\\portable\\쌀먹_qt.exe"
        autostart.set_enabled(True, **self.kw(other))
        self.assertEqual(autostart.state(**self.kw()), autostart.OTHER)
        autostart.set_enabled(False, **self.kw())                  # 다른 위치를 가리키는 값은 끄기로 지우지 않음
        self.assertEqual(autostart.read(self.key), f'"{other}"')
        autostart.set_enabled(True, **self.kw())                   # 켜면 이 exe 로 바뀜
        self.assertEqual(autostart.state(**self.kw()), autostart.ON)
        autostart.set_enabled(False, **self.kw())

    def test_source_run_is_unsupported(self):
        with mock.patch.object(autostart, "supported", lambda: False):
            self.assertEqual(autostart.state(key=self.key), autostart.UNSUPPORTED)
            self.assertIsNotNone(autostart.set_enabled(True, key=self.key))
        self.assertIsNone(autostart.read(self.key))

    def test_exe_of(self):
        self.assertEqual(autostart.exe_of('"C:\\a b\\x.exe" --min'), "C:\\a b\\x.exe")
        self.assertEqual(autostart.exe_of("C:\\x.exe --min"), "C:\\x.exe")
        self.assertEqual(autostart.exe_of(""), "")
        self.assertEqual(autostart.exe_of(None), "")


class InstallerScriptTest(unittest.TestCase):
    """installer/ssalmeok.iss 가 앱 코드와 같은 이름을 쓰는지 (어긋나면 설치판 업데이트·자동 실행·한 번만 실행이 조용히 깨짐)"""

    @classmethod
    def setUpClass(cls):
        cls.text = ISS.read_text(encoding="utf-8-sig")

    def define(self, name):
        m = re.search(rf'^#define {name} "([^"]*)"', self.text, re.M)
        self.assertIsNotNone(m, name)
        return m.group(1)

    def test_names_match_app(self):
        self.assertEqual(self.define("AppMutexName"), single_instance.MUTEX_NAME)
        self.assertEqual(self.define("RunKey"), autostart.RUN_KEY)
        self.assertEqual(self.define("RunValueName"), autostart.VALUE_NAME)
        self.assertIn("AppMutex={#AppMutexName}", self.text)
        self.assertRegex(self.text, rf"(?m)^OutputBaseFilename={re.escape(updater.SETUP_ASSET_NAME[:-4])}$")
        self.assertRegex(self.text, rf'(?m)^Source: "{re.escape(updater.INSTALLED_MARKER)}"; DestDir: "{{app}}"')
        self.assertTrue((ISS.parent / updater.INSTALLED_MARKER).is_file())

    def test_shortcuts_have_app_id(self):
        """바로가기의 AppUserModelID 가 앱이 쓰는 값과 같음 (다르면 고정한 아이콘과 켜진 창이 따로 보임, #111)"""
        from ssalmeok import app
        self.assertEqual(self.define("AppUserModelID"), app.APP_USER_MODEL_ID)
        icons = re.search(r"(?ms)^\[Icons\]\s*$(.*?)^\[", self.text).group(1)
        lines = [line for line in icons.splitlines() if line.startswith("Name:")]
        self.assertTrue(lines)
        for line in lines:
            self.assertIn('AppUserModelID: "{#AppUserModelID}"', line)

    def test_per_user_and_relaunch(self):
        self.assertRegex(self.text, r"(?m)^PrivilegesRequired=lowest$")
        self.assertIn(r"DefaultDirName={localappdata}\Programs\{#AppName}", self.text)
        self.assertIn('Parameters: "{} {{code:OldPid}}"'.format(updater.AFTER_UPDATE_ARG), self.text)
        self.assertIn("{param:oldpid|}", self.text)
        self.assertEqual(updater.SETUP_PID_ARG, "/oldpid=")

    def test_never_touches_save_dir(self):
        """제거·설치가 저장 폴더(%APPDATA%\\쌀먹)를 건드리지 않음"""
        for const in ("{userappdata}", "{appdata}", "{%APPDATA", "{commonappdata}"):
            self.assertNotIn(const, self.text)


if __name__ == "__main__":
    unittest.main()
