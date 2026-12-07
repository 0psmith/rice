"""macOS 지원 테스트. Mac 전용 부분 중 순수 계산과 파일·Qt 만 쓰는 부분을 어느 운영체제에서나 확인합니다
(이 PC 가 Windows 여도 돌아감): 저장 폴더, 키 이벤트 고르기, 키 세기(가짜 탭), Dock 위 동물 위치, 자동 실행 plist,
판 구분과 Mac 자산, .app 바꾸기와 되돌리기, 이전 프로그램 기다리기, 한 번만 실행(QLockFile/QLocalServer), 권한 안내 창.
진짜 Quartz 이벤트 탭, 입력 모니터링 권한, ditto, open 은 Mac 에서만 확인할 수 있습니다 (docs/adr/0003-macOS.md).
실행:  uv run python -m unittest discover tests"""
import os
import pathlib
import plistlib
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QObject  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from ssalmeok.ui.widgets.dialog import AppDialog  # noqa: E402

import ssalmeok.storage.save as store  # noqa: E402
from ssalmeok.platform import autostart  # noqa: E402
from ssalmeok.platform.mac import events, launch_agent, single  # noqa: E402
from ssalmeok.platform.mac.keys import MacKeyPoller  # noqa: E402
from ssalmeok.ui.windows import permission as permission_ui  # noqa: E402
from ssalmeok.ui.windows.update import UpdateManager  # noqa: E402
from ssalmeok.update import updater  # noqa: E402
from ssalmeok.view.monitors import walker_geo  # noqa: E402
from ssalmeok.view.sprites import ANIMAL_BASE, ANIMAL_ZOOM  # noqa: E402

APP = QApplication.instance() or QApplication([])


def pump(until, secs=5.0):
    end = time.time() + secs
    while not until() and time.time() < end:
        APP.processEvents()
        time.sleep(0.005)
    return until()


def make_app(parent, name="쌀먹.app", content=b"old"):
    """가짜 .app 폴더 (Contents/MacOS/쌀먹 실행 파일 하나). 실행 파일 경로를 돌려줌"""
    exe = pathlib.Path(parent, name, "Contents", "MacOS", "쌀먹")
    exe.parent.mkdir(parents=True)
    exe.write_bytes(content)
    return str(exe)


# ---------- 저장 폴더 ----------

class SaveDirTest(unittest.TestCase):
    def test_mac_uses_application_support(self):
        d = store.default_save_dir("darwin", {"APPDATA": "C:\\nope"}, os.path.join("Users", "me"))
        self.assertEqual(d, os.path.join("Users", "me", "Library", "Application Support", "쌀먹"))

    def test_windows_uses_appdata(self):
        self.assertEqual(store.default_save_dir("win32", {"APPDATA": "A"}, "H"), os.path.join("A", "쌀먹"))
        self.assertEqual(store.default_save_dir("win32", {}, "H"), os.path.join("H", "쌀먹"))     # APPDATA 가 없으면 사용자 폴더

    def test_current_platform(self):
        self.assertEqual(store.default_save_dir(), store.default_save_dir(sys.platform, os.environ, os.path.expanduser("~")))


# ---------- 키 이벤트 고르기 ----------

class EventsTest(unittest.TestCase):
    def test_key_down_counts_unless_repeat(self):
        self.assertEqual(events.classify(events.KEY_DOWN, lambda: False), events.KEY)
        self.assertIsNone(events.classify(events.KEY_DOWN, lambda: True))      # 길게 눌러 생긴 반복은 안 셈

    def test_clicks_never_read_key_fields(self):
        asked = []
        for t in events.CLICK_TYPES:
            self.assertEqual(events.classify(t, lambda: asked.append(t) or True), events.CLICK)
        self.assertEqual(asked, [])                     # 클릭에서는 키 정보를 아예 보지 않음

    def test_disabled_tap_is_reenabled_and_others_ignored(self):
        self.assertEqual(events.classify(events.TAP_DISABLED_BY_TIMEOUT), events.REENABLE)
        self.assertEqual(events.classify(events.TAP_DISABLED_BY_USER_INPUT), events.REENABLE)
        for t in (0, 2, 4, 5, 11, 12, 22):              # 마우스 뗌·움직임, 키 뗌, 보조키 바뀜, 스크롤
            self.assertIsNone(events.classify(t, lambda: False))

    def test_mask_only_presses(self):
        mask = events.event_mask()
        self.assertEqual(mask, (1 << 10) | (1 << 1) | (1 << 3) | (1 << 25))
        self.assertFalse(mask & (1 << 11))              # 키 뗌(kCGEventKeyUp)은 받지 않음

    def test_counter_only_counts(self):
        c = events.Counter()
        threads = [threading.Thread(target=lambda: [c.add(events.KEY) for _ in range(1000)]) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        c.add(events.CLICK)
        c.add(events.REENABLE)
        c.add(None)
        times, clicks = c.take()
        self.assertEqual((len(times), clicks), (4000, 1))
        self.assertEqual(times, sorted(times))                 # 누른 시각 순서
        self.assertEqual(c.take(), ([], 0))

    def test_counter_keeps_key_times(self):
        """화면 스레드가 늦게 가져가도 키마다 누른 시각이 남음 (게임의 매크로 막기가 실제 빠르기로 보게)"""
        now = [100.0]
        c = events.Counter(clock=lambda: now[0])
        for i in range(36):                                  # 3초 동안 초당 12번
            now[0] = 100.0 + i / 12
            c.add(events.KEY)
        c.add(events.KEY)                                    # 같은 시각은 묶어 둠
        times, clicks = c.take()
        self.assertEqual(len(times), 37)
        self.assertEqual((times[0], times[-1], times[-2]), (100.0, now[0], now[0]))
        self.assertEqual(clicks, 0)

    def test_counter_time_list_is_bounded(self):
        c = events.Counter(clock=iter(range(10**6)).__next__)
        with mock.patch.object(events.Counter, "MAX_TIMES", 5):
            for _ in range(20):
                c.add(events.KEY)
            self.assertEqual(len(c._times), 5)
        times, _ = c.take()
        self.assertEqual(len(times), 20)                     # 횟수는 그대로


# ---------- 키 세기 (가짜 탭) ----------

class FakeTap:
    made = []

    def __init__(self, add, ok=True):
        self.add = add
        self.ok = ok
        self.stopped = False
        FakeTap.made.append(self)

    def start(self):
        return self.ok

    def alive(self):
        return self.ok and not self.stopped

    def stop(self):
        self.stopped = True


class MacKeyPollerTest(unittest.TestCase):
    def setUp(self):
        FakeTap.made = []
        self.access = False
        self.presses = []
        self.times = []
        self.clicks = 0
        self.poller = MacKeyPoller(self.press, self.click, has_access=lambda: self.access,
                                   tap_factory=FakeTap)
        self.addCleanup(self.poller.stop)

    def press(self, n, times):
        self.presses.append(n)
        self.times.append(times)

    def click(self):
        self.clicks += 1

    def test_without_permission_waits_and_retries(self):
        self.poller.start()
        self.assertTrue(self.poller.timer.isActive())       # 게임 쪽 타이머는 그대로 돎
        self.assertTrue(self.poller.retry.isActive())
        self.assertEqual(FakeTap.made, [])                  # 권한 없이는 탭을 만들지 않음
        self.access = True                                  # 사용자가 설정에서 허용함
        self.assertTrue(self.poller.try_tap())
        self.assertFalse(self.poller.retry.isActive())
        self.assertEqual(len(FakeTap.made), 1)

    def test_counts_reach_screen_thread(self):
        self.access = True
        self.poller.start()
        tap = FakeTap.made[0]
        for _ in range(3):
            tap.add(events.KEY)
        tap.add(events.CLICK)
        tap.add(events.CLICK)
        self.poller.drain()
        self.assertEqual(self.presses, [3])                 # 한 번에 모아서 on_press(3, 시각들)
        self.assertEqual(len(self.times[0]), 3)
        self.assertEqual(self.clicks, 2)
        self.poller.drain()
        self.assertEqual(self.presses, [3])                 # 새로 누른 것이 없으면 안 부름

    def test_dead_tap_restarts(self):
        self.access = True
        self.poller.start()
        FakeTap.made[0].stopped = True                      # 탭 스레드가 끝남
        self.poller.drain()
        self.assertIsNone(self.poller.tap)
        self.assertTrue(self.poller.retry.isActive())
        self.poller.try_tap()
        self.assertEqual(len(FakeTap.made), 2)

    def test_failed_tap_keeps_retrying(self):
        self.access = True
        with mock.patch.object(FakeTap, "start", lambda self: False):
            self.poller.start()
        self.assertTrue(self.poller.retry.isActive())
        self.assertIsNone(self.poller.tap)

    def test_stop(self):
        self.access = True
        self.poller.start()
        tap = FakeTap.made[0]
        self.poller.stop()
        self.assertTrue(tap.stopped)
        self.assertFalse(self.poller.timer.isActive())


class MacBatchToGameTest(unittest.TestCase):
    """Mac 의 모아서 넘기기 -> Game.press: 화면 스레드가 멈췄다 풀려도 실제 빠르기로 셈"""

    def test_stalled_drain_fully_counted(self):
        from ssalmeok.core.farm import new_farm
        from ssalmeok.core.game import Game
        now = [500.0]
        game = Game(new_farm(), clock=lambda: now[0])
        poller = MacKeyPoller(lambda n, times: game.press(n, now[0], times=times), lambda: None,
                              has_access=lambda: True, tap_factory=FakeTap)
        self.addCleanup(poller.stop)
        poller.counter.clock = lambda: now[0]
        poller.start()
        tap = poller.tap
        for i in range(48):                                  # 4초 동안 초당 12번, 화면 스레드는 멈춰 있음
            now[0] = 500.0 + i / 12
            tap.add(events.KEY)
        now[0] = 504.0
        poller.drain()                                       # 한 번에 48번
        self.assertEqual(game.total, 48)
        self.assertFalse(game.suspect)
        self.assertEqual(game.update_cps(now[0]), 12)


# ---------- Dock 위 동물 ----------

class DockGeometryTest(unittest.TestCase):
    """Mac: availableGeometry(work)는 메뉴 막대(위)와 Dock 을 뺀 영역. 같은 walker_geo 가 Dock 바로 위에 동물 창을 둠"""
    H = ANIMAL_BASE * ANIMAL_ZOOM

    def test_dock_at_bottom(self):
        x, y, w, h = walker_geo((0, 25, 1512, 900))        # 화면 1512×982, 메뉴 막대 25, Dock 높이 82
        self.assertEqual((x, w), (0, 1512))
        self.assertEqual(y + h, 900)                        # 발이 Dock 윗변에 닿음
        self.assertGreater(h, self.H)

    def test_dock_on_left(self):
        x, y, w, h = walker_geo((70, 25, 1512, 982))        # 왼쪽 Dock 70px: 바닥은 화면 아래, 폭은 Dock 을 뺀 만큼
        self.assertEqual((x, w, y + h), (70, 1442, 982))

    def test_dock_hidden(self):
        x, y, w, h = walker_geo((0, 25, 1512, 978))         # 자동 숨김 Dock 은 아래 몇 px 만 비워 둠
        self.assertEqual(y + h, 978)


# ---------- 로그인 시 자동 실행 (LaunchAgent plist) ----------

class LaunchAgentTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.plist = os.path.join(self.tmp.name, "LaunchAgents", launch_agent.LABEL + ".plist")
        self.exe = make_app(os.path.join(self.tmp.name, "Applications"))
        self.app = updater.app_bundle(self.exe)

    def test_plist_content(self):
        d = plistlib.loads(launch_agent.plist_bytes("/Applications/쌀먹.app"))
        self.assertEqual(d["Label"], "com.ssalmeok.app")
        self.assertEqual(d["ProgramArguments"], ["/usr/bin/open", "-a", "/Applications/쌀먹.app"])
        self.assertIs(d["RunAtLoad"], True)
        self.assertEqual(launch_agent.app_of(d), "/Applications/쌀먹.app")
        self.assertEqual(launch_agent.app_of({"ProgramArguments": ["/bin/sh", "-c", "x"]}), "")
        self.assertTrue(launch_agent.agent_path("/Users/me").endswith(
            os.path.join("Library", "LaunchAgents", "com.ssalmeok.app.plist")))

    def test_on_off(self):
        self.assertEqual(launch_agent.state(self.exe, self.plist), autostart.OFF)
        self.assertIsNone(launch_agent.set_enabled(True, self.exe, self.plist))
        self.assertEqual(launch_agent.read(self.plist), self.app)
        self.assertEqual(launch_agent.state(self.exe, self.plist), autostart.ON)
        self.assertIsNone(launch_agent.set_enabled(False, self.exe, self.plist))
        self.assertFalse(os.path.exists(self.plist))
        self.assertEqual(launch_agent.state(self.exe, self.plist), autostart.OFF)

    def test_other_location(self):
        other = make_app(os.path.join(self.tmp.name, "Downloads"))
        launch_agent.set_enabled(True, other, self.plist)
        self.assertEqual(launch_agent.state(self.exe, self.plist), autostart.OTHER)
        launch_agent.set_enabled(False, self.exe, self.plist)      # 다른 위치를 가리키는 plist 는 끄기로 지우지 않음
        self.assertEqual(launch_agent.read(self.plist), updater.app_bundle(other))
        launch_agent.set_enabled(True, self.exe, self.plist)       # 켜면 이 앱으로 바뀜
        self.assertEqual(launch_agent.state(self.exe, self.plist), autostart.ON)

    def test_hangul_normalization(self):
        """macOS 가 한글 이름을 자모로 나눠(NFD) 돌려줘도 같은 앱으로 봄"""
        nfd = unicodedata.normalize("NFD", self.app)
        os.makedirs(os.path.dirname(self.plist))
        with open(self.plist, "wb") as f:
            f.write(launch_agent.plist_bytes(nfd))
        self.assertEqual(launch_agent.state(self.exe, self.plist), autostart.ON)

    def test_broken_plist_is_other(self):
        os.makedirs(os.path.dirname(self.plist))
        pathlib.Path(self.plist).write_bytes(b"not a plist")
        self.assertEqual(launch_agent.state(self.exe, self.plist), autostart.OTHER)

    def test_not_a_bundle(self):
        exe = os.path.join(self.tmp.name, "python3")
        self.assertIsNotNone(launch_agent.set_enabled(True, exe, self.plist))
        self.assertFalse(os.path.exists(self.plist))

    def test_autostart_dispatches_on_mac(self):
        with mock.patch.object(sys, "platform", "darwin"), \
                mock.patch.object(launch_agent, "agent_path", lambda home=None: self.plist):
            self.assertEqual(autostart.state(self.exe), autostart.OFF)
            self.assertIsNone(autostart.set_enabled(True, self.exe))
            self.assertEqual(autostart.state(self.exe), autostart.ON)
            with mock.patch.object(sys, "frozen", False, create=True):
                self.assertEqual(autostart.state(), autostart.UNSUPPORTED)
                self.assertEqual(autostart.set_enabled(True), "앱으로 실행할 때만 쓸 수 있어요")
        self.assertTrue(os.path.exists(self.plist))


# ---------- 업데이트: 판, 자산, .app 바꾸기 ----------

def rel(tag, mac=True, portable=True):
    a = []
    if portable:
        a += [{"name": updater.ASSET_NAME, "browser_download_url": f"http://x/{tag}/exe", "size": 10},
              {"name": updater.SHA_NAME, "browser_download_url": f"http://x/{tag}/exe.sha"}]
    if mac:
        a += [{"name": updater.MAC_ASSET_NAME, "browser_download_url": f"http://x/{tag}/zip", "size": 30},
              {"name": updater.MAC_SHA_NAME, "browser_download_url": f"http://x/{tag}/zip.sha"}]
    return {"tag_name": tag, "body": tag, "assets": a, "draft": False, "prerelease": False, "html_url": f"http://x/{tag}"}


class MacEditionTest(unittest.TestCase):
    def test_edition(self):
        self.assertEqual(updater.edition("/x/쌀먹.app/Contents/MacOS/쌀먹", frozen=True, platform="darwin"), updater.MAC)
        self.assertEqual(updater.edition("/x/a", frozen=False, platform="darwin"), updater.SOURCE)
        with mock.patch.object(sys, "platform", "darwin"), mock.patch.object(sys, "frozen", True, create=True):
            self.assertEqual(updater.edition(), updater.MAC)
            self.assertTrue(updater.can_self_update())

    def test_assets(self):
        self.assertEqual(updater.asset_names(updater.MAC), ("ssalmeok_mac.zip", "ssalmeok_mac.zip.sha256"))
        info = updater.pick_update([rel("v2.5", mac=False), rel("v2.4")], "2.3", updater.MAC)
        self.assertEqual(info["version"], "2.4")                       # Mac 자산이 없는 릴리스는 건너뜀
        self.assertEqual((info["url"], info["sha_url"], info["size"], info["edition"]),
                         ("http://x/v2.4/zip", "http://x/v2.4/zip.sha", 30, updater.MAC))
        self.assertEqual([v for v, _ in info["notes"]], ["2.4"])
        self.assertIsNone(updater.pick_update([rel("v2.4", mac=False)], "2.3", updater.MAC))
        self.assertEqual(updater.pick_update([rel("v2.4", portable=False)], "2.3", updater.PORTABLE), None)

    def test_download_path(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(tempfile, "gettempdir", lambda: t):
            p = updater.download_path({"edition": updater.MAC}, "/x/쌀먹.app/Contents/MacOS/쌀먹")
            self.assertEqual(p, os.path.join(t, updater.UPDATE_DIR_NAME, updater.MAC_ASSET_NAME))
            pathlib.Path(p).write_bytes(b"zip")
            updater.cleanup_setup()
            self.assertFalse(os.path.exists(os.path.dirname(p)))

    def test_app_bundle(self):
        exe = os.path.join(os.sep, "Applications", "쌀먹.app", "Contents", "MacOS", "쌀먹")
        self.assertEqual(updater.app_bundle(exe), os.path.abspath(os.path.join(os.sep, "Applications", "쌀먹.app")))
        self.assertIsNone(updater.app_bundle(os.path.join(os.sep, "usr", "bin", "python3")))
        self.assertIsNone(updater.app_bundle(os.path.join(os.sep, "x", "Contents", "MacOS", "a")))   # .app 이 아님
        self.assertIsNone(updater.app_bundle(""))

    def test_restart_command(self):
        self.assertEqual(updater.mac_restart_command("/Applications/쌀먹.app", 42),
                         ["/usr/bin/open", "-n", "/Applications/쌀먹.app", "--args", "--after-update", "42"])

    def test_restart_uses_open_on_mac(self):
        with mock.patch.object(sys, "platform", "darwin"), mock.patch.object(subprocess, "Popen") as popen:
            updater.restart(os.path.join(os.sep, "A", "쌀먹.app", "Contents", "MacOS", "쌀먹"))
        args, kw = popen.call_args
        self.assertEqual(args[0][:3], ["/usr/bin/open", "-n", os.path.abspath(os.path.join(os.sep, "A", "쌀먹.app"))])
        self.assertEqual(args[0][-2:], ["--after-update", str(os.getpid())])
        self.assertEqual(kw["env"]["PYINSTALLER_RESET_ENVIRONMENT"], "1")


class MacInstallTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.apps = os.path.join(self.tmp.name, "Applications")
        self.exe = make_app(self.apps)
        self.app = updater.app_bundle(self.exe)
        self.zip = os.path.join(self.tmp.name, "dl", updater.MAC_ASSET_NAME)
        os.makedirs(os.path.dirname(self.zip))
        pathlib.Path(self.zip).write_bytes(b"zip")

    def fake_extract(self, names=("쌀먹.app",), content=b"new"):
        def extract(zip_path, dest):
            self.assertEqual(zip_path, self.zip)
            self.assertEqual(os.path.dirname(dest), self.apps)       # .app 옆 (같은 디스크)
            for n in names:
                make_app(dest, n, content)
        return extract

    def read_exe(self):
        return pathlib.Path(self.exe).read_bytes()

    def test_swap(self):
        pathlib.Path(self.app + updater.OLD_SUFFIX).mkdir()          # 지난번에 남은 것
        updater.install_mac(self.zip, self.app, extract=self.fake_extract())
        self.assertEqual(self.read_exe(), b"new")
        old_exe = pathlib.Path(self.app + updater.OLD_SUFFIX, "Contents", "MacOS", "쌀먹")
        self.assertEqual(old_exe.read_bytes(), b"old")
        self.assertFalse(os.path.exists(os.path.join(self.apps, updater.MAC_STAGE_NAME)))   # 임시 폴더 정리
        self.assertFalse(os.path.exists(self.zip))                                          # 받은 zip 정리
        with mock.patch.object(sys, "platform", "darwin"):
            updater.cleanup_old(self.exe)                       # 새로 켜진 앱이 .app.old 를 지움
        self.assertFalse(os.path.exists(self.app + updater.OLD_SUFFIX))
        self.assertEqual(self.read_exe(), b"new")

    def test_renamed_app_keeps_its_name(self):
        """사용자가 앱 이름을 바꿔 두었어도 그 자리(이름)에 새 앱이 들어감"""
        exe = make_app(self.apps, "내 쌀먹.app")
        updater.install_mac(self.zip, updater.app_bundle(exe), extract=self.fake_extract())
        self.assertEqual(pathlib.Path(exe).read_bytes(), b"new")
        self.assertEqual(self.read_exe(), b"old")               # 다른 앱은 그대로

    def test_rollback_when_move_fails(self):
        real = os.rename
        calls = []

        def rename(a, b):
            calls.append((a, b))
            if len(calls) == 2:                                 # 새 앱을 옮기는 단계에서 실패
                raise OSError(13, "권한 없음")
            return real(a, b)

        with mock.patch.object(os, "rename", rename), self.assertRaises(updater.UpdateError):
            updater.install_mac(self.zip, self.app, extract=self.fake_extract())
        self.assertEqual(self.read_exe(), b"old")               # 되돌려짐
        self.assertFalse(os.path.exists(self.app + updater.OLD_SUFFIX))
        self.assertFalse(os.path.exists(os.path.join(self.apps, updater.MAC_STAGE_NAME)))
        self.assertFalse(os.path.exists(self.zip))

    def test_bad_zip_contents(self):
        for names in ((), ("a.app", "b.app")):
            pathlib.Path(self.zip).write_bytes(b"zip")
            with self.assertRaises(updater.UpdateError):
                updater.install_mac(self.zip, self.app, extract=self.fake_extract(names))
            self.assertEqual(self.read_exe(), b"old")
            self.assertFalse(os.path.exists(self.app + updater.OLD_SUFFIX))

    def test_extract_failure(self):
        def broken(zip_path, dest):
            raise updater.UpdateError("받은 파일을 풀지 못했어요 (x)")
        with self.assertRaises(updater.UpdateError):
            updater.install_mac(self.zip, self.app, extract=broken)
        self.assertEqual(self.read_exe(), b"old")
        self.assertFalse(os.path.exists(os.path.join(self.apps, updater.MAC_STAGE_NAME)))

    def test_missing_or_translocated_app(self):
        with self.assertRaises(updater.UpdateError):
            updater.install_mac(self.zip, None, extract=self.fake_extract())
        pathlib.Path(self.zip).write_bytes(b"zip")
        with mock.patch.object(os.path, "isdir", lambda p: True), self.assertRaises(updater.UpdateError) as cm:
            updater.install_mac(self.zip, "/private/var/folders/x/AppTranslocation/y/d/쌀먹.app",
                                extract=self.fake_extract())
        self.assertIn("응용 프로그램", str(cm.exception))

    def test_cleanup_old_keeps_stage_when_asked(self):
        stage = os.path.join(self.apps, updater.MAC_STAGE_NAME)
        os.makedirs(stage)
        os.makedirs(self.app + updater.OLD_SUFFIX)
        with mock.patch.object(sys, "platform", "darwin"):
            updater.cleanup_old(self.exe, new=False)
            self.assertTrue(os.path.isdir(stage))
            self.assertFalse(os.path.exists(self.app + updater.OLD_SUFFIX))
            updater.cleanup_old(self.exe)
            self.assertFalse(os.path.exists(stage))


class WaitPosixTest(unittest.TestCase):
    def test_returns_when_gone(self):
        answers = iter([True, True, False])
        slept = []
        self.assertTrue(updater.wait_posix(5, 20000, alive=lambda pid: next(answers), sleep=slept.append))
        self.assertEqual(len(slept), 2)

    def test_timeout(self):
        now = [0.0]

        def sleep(s):
            now[0] += s
        self.assertFalse(updater.wait_posix(5, 1000, alive=lambda pid: True, sleep=sleep, clock=lambda: now[0]))
        self.assertGreaterEqual(now[0], 1.0)

    def test_mac_wait_for_exit_uses_polling(self):
        with mock.patch.object(sys, "platform", "darwin"), mock.patch.object(updater, "wait_posix") as w:
            updater.wait_for_exit(1234, 500)
            updater.wait_for_exit(0)
        w.assert_called_once_with(1234, 500)

    @unittest.skipUnless(sys.platform == "darwin", "macOS 전용 (Windows 의 os.kill 은 프로세스를 끝내 버림)")
    def test_pid_alive_real(self):
        self.assertTrue(updater.pid_alive(os.getpid()))
        p = subprocess.Popen([sys.executable, "-c", "pass"])
        p.wait()
        self.assertFalse(updater.pid_alive(p.pid))


class _FakeWin(QObject):
    def __init__(self):
        super().__init__()
        self.settings = {"auto_update": False}
        self.settings_win = None
        self.update_win = None
        self.restarted = []
        self.ctl = mock.Mock()

    def restart_for_update(self, exe):
        self.restarted.append(exe)


class MacUpdateFlowTest(unittest.TestCase):
    """Mac 앱: 받기 -> install_mac -> carry -> 다시 켜기 (UpdateManager)"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.exe = make_app(os.path.join(self.tmp.name, "Applications"))
        self.zip = os.path.join(self.tmp.name, updater.MAC_ASSET_NAME)
        self.win = _FakeWin()
        self.errors = []
        self.win.update_win = mock.Mock(show_error=self.errors.append)
        self.installed = []
        self.install_error = None
        for p in (mock.patch.object(sys, "executable", self.exe),
                  mock.patch.object(updater, "can_self_update", lambda: True),
                  mock.patch.object(updater, "download_path", lambda info, exe=None: self.zip),
                  mock.patch.object(updater, "download", self.fake_download),
                  mock.patch.object(updater, "install_mac", self.fake_install),
                  mock.patch.object(updater, "check", lambda *a, **k: None)):
            p.start()
            self.addCleanup(p.stop)
        self.mgr = UpdateManager(self.win)
        self.addCleanup(self.mgr.timer.stop)

    def fake_download(self, info, dest, progress=None, cancelled=None, timeout=30):
        pathlib.Path(dest).write_bytes(b"zip")
        return dest

    def fake_install(self, zip_path, app_path):
        if self.install_error:
            raise updater.UpdateError(self.install_error)
        self.installed.append((zip_path, app_path))

    def test_installs_and_restarts(self):
        self.mgr.start_download({"version": "9.9", "edition": updater.MAC})
        self.assertTrue(pump(lambda: self.win.restarted))
        self.assertEqual(self.installed, [(self.zip, updater.app_bundle(self.exe))])
        self.assertEqual(self.win.restarted, [self.exe])
        self.win.ctl.write_carry.assert_called_once_with()          # 부스트를 넘길 파일을 먼저 씀

    def test_install_failure_keeps_running(self):
        self.install_error = "새 앱으로 바꾸지 못했어요 (x)"
        self.mgr.start_download({"version": "9.9", "edition": updater.MAC})
        self.assertTrue(pump(lambda: self.errors))
        self.assertEqual(self.errors, [self.install_error])
        time.sleep(0.4)
        APP.processEvents()
        self.assertEqual(self.win.restarted, [])
        self.win.ctl.write_carry.assert_not_called()


# ---------- 한 번만 실행 (QLockFile + QLocalServer) ----------

class MacSingleTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = os.path.join(self.tmp.name, "쌀먹")
        self.addCleanup(single.release, self.dir)
        self.addCleanup(single.close_servers)

    def test_lock_in_save_dir(self):
        self.assertTrue(single.acquire(save_dir=self.dir))
        self.assertTrue(os.path.isfile(os.path.join(self.dir, single.LOCK_NAME)))
        self.assertFalse(single.acquire(save_dir=self.dir))             # 이미 누가 가짐
        single.release(self.dir)
        self.assertTrue(single.acquire(save_dir=self.dir))

    def test_other_process_blocked(self):
        self.assertTrue(single.acquire(save_dir=self.dir))
        code = ("import sys; from ssalmeok.platform.mac import single; "
                "print(single.acquire(save_dir=sys.argv[1]))")
        out = subprocess.run([sys.executable, "-c", code, self.dir], capture_output=True, text=True, timeout=60)
        self.assertEqual(out.stdout.strip(), "False", out.stderr)

    def test_waits_for_release(self):
        self.assertTrue(single.acquire(save_dir=self.dir))
        code = ("import sys; from ssalmeok.platform.mac import single; "
                "print(single.acquire(wait=10, save_dir=sys.argv[1]))")
        p = subprocess.Popen([sys.executable, "-c", code, self.dir], stdout=subprocess.PIPE, text=True)
        time.sleep(1.0)
        single.release(self.dir)
        out, _ = p.communicate(timeout=60)
        self.assertEqual(out.strip(), "True")

    def test_activate_existing(self):
        name = f"ssalmeok-test-{os.getpid()}"
        called = []
        self.assertIsNotNone(single.listen(lambda: called.append(1), name))
        done = []
        t = threading.Thread(target=lambda: done.append(subprocess.run(
            [sys.executable, "-c", "import sys; from ssalmeok.platform.mac import single; "
                                   "print(single.activate_existing(sys.argv[1]))", name],
            capture_output=True, text=True, timeout=60)))
        t.start()
        self.assertTrue(pump(lambda: called and done, 30))
        t.join()
        self.assertEqual(done[0].stdout.strip(), "True", done[0].stderr)

    def test_activate_without_server(self):
        self.assertFalse(single.activate_existing(f"ssalmeok-test-none-{os.getpid()}"))


# ---------- 권한 안내 창 ----------

class PermissionGuideTest(unittest.TestCase):
    def test_text(self):
        self.assertIn("터미널", permission_ui.guide_text(frozen=False))
        self.assertNotIn("터미널", permission_ui.guide_text(frozen=True))
        self.assertIn("누른 횟수만", permission_ui.guide_text(frozen=True))

    def test_no_box_when_allowed(self):
        with mock.patch.object(permission_ui.permission, "has_access", lambda: True), \
                mock.patch.object(permission_ui.permission, "request_access") as req:
            self.assertIsNone(permission_ui.ask_if_needed(None))
        req.assert_not_called()

    def test_box_when_missing(self):
        with mock.patch.object(permission_ui.permission, "has_access", lambda: False), \
                mock.patch.object(permission_ui.permission, "request_access") as req, \
                mock.patch.object(permission_ui, "open_settings") as opened:
            box = permission_ui.ask_if_needed(None)
            self.addCleanup(box.close)
            req.assert_called_once_with()
            texts = [b.text() for b in box.buttons()]
            self.assertIn("시스템 설정 열기", texts)
            go = next(b for b in box.buttons() if b.text() == "시스템 설정 열기")
            go.click()
            opened.assert_called_once_with()
        self.assertIsInstance(box, AppDialog)

    def test_settings_url(self):
        self.assertEqual(permission_ui.permission.SETTINGS_URL,
                         "x-apple.systempreferences:com.apple.preference.security?Privacy_ListenEvent")


if __name__ == "__main__":
    unittest.main()
