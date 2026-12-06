"""관리자 권한으로 다시 켜기(이슈 #108): 규칙·ShellExecute 결과 구분(platform/elevation.py), 명령줄, 설정 창의 줄과 UAC 취소.
진짜 UAC 는 절대 띄우지 않습니다: ShellExecuteW 를 부르는 shell_execute 와 지금 권한 확인은 모두 바꿔 끼웁니다."""
import os
import unittest
from unittest import mock

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from test_window import APP, WindowCase

from ssalmeok.platform import elevation, single_instance  # noqa: E402
from ssalmeok.update import updater  # noqa: E402
from ssalmeok.view import elevation as text  # noqa: E402

SETTINGS = "ssalmeok.ui.windows.settings.elevation.offered"


class RulesTest(unittest.TestCase):
    def test_can_offer(self):
        L, F, D = elevation.ELEVATION_LIMITED, elevation.ELEVATION_FULL, elevation.ELEVATION_DEFAULT
        self.assertTrue(elevation.can_offer("win32", False, L))
        self.assertFalse(elevation.can_offer("win32", True, F))        # 이미 관리자
        self.assertFalse(elevation.can_offer("win32", False, D))       # 표준 사용자(다른 계정 암호를 물음): 저장 폴더가 갈라짐
        self.assertFalse(elevation.can_offer("win32", False, None))    # 못 읽음
        self.assertFalse(elevation.can_offer("darwin", False, L))      # macOS 는 노출하지 않음
        self.assertFalse(elevation.can_offer("linux", False, L))

    def test_classify(self):
        self.assertEqual(elevation.classify(42), elevation.OK)
        self.assertEqual(elevation.classify(33), elevation.OK)
        self.assertEqual(elevation.classify(5, 0), elevation.CANCELLED)
        self.assertEqual(elevation.classify(0, elevation.ERROR_CANCELLED), elevation.CANCELLED)
        self.assertEqual(elevation.classify(2), elevation.FAILED)      # 파일을 못 찾음
        self.assertEqual(elevation.classify(None), elevation.FAILED)

    def test_params(self):
        cmd = ["C:\\a b\\쌀먹.exe", "--no-debug", "--restart", "42"]
        self.assertEqual(elevation.params_of(cmd), "--no-debug --restart 42")
        self.assertEqual(elevation.params_of(["x.exe"]), "")
        self.assertEqual(elevation.params_of(["py", "-m", "ssalmeok", "a b"]), '-m ssalmeok "a b"')

    def test_not_supported_off_windows(self):
        with mock.patch.object(elevation, "supported", return_value=False), \
                mock.patch.object(elevation, "shell_execute") as se:
            self.assertEqual(elevation.relaunch_as_admin(["x.exe", "--restart", "1"]), elevation.FAILED)
            self.assertFalse(elevation.offered())
        se.assert_not_called()


@unittest.skipUnless(os.name == "nt", "Windows 전용")
class RelaunchTest(unittest.TestCase):
    def run_with(self, ret, err=0, env=None):
        with mock.patch.object(elevation, "shell_execute", return_value=(ret, err)) as se:
            out = elevation.relaunch_as_admin(["C:\\a\\쌀먹.exe", "--restart", "42"], "C:\\a", env)
        return out, se

    def test_ok_uses_runas(self):
        out, se = self.run_with(42)
        self.assertEqual(out, elevation.OK)
        se.assert_called_once_with("runas", "C:\\a\\쌀먹.exe", "--restart 42", "C:\\a")

    def test_uac_cancelled(self):
        self.assertEqual(self.run_with(5)[0], elevation.CANCELLED)
        self.assertEqual(self.run_with(0, elevation.ERROR_CANCELLED)[0], elevation.CANCELLED)

    def test_failed_and_exception(self):
        self.assertEqual(self.run_with(2)[0], elevation.FAILED)
        with mock.patch.object(elevation, "shell_execute", side_effect=OSError("x")):
            self.assertEqual(elevation.relaunch_as_admin(["x.exe"]), elevation.FAILED)

    def test_env_swapped_only_during_call(self):
        seen = {}

        def fake(verb, exe, params, cwd):
            seen.update(os.environ)
            return 42, 0
        before = dict(os.environ)
        with mock.patch.object(elevation, "shell_execute", side_effect=fake):
            elevation.relaunch_as_admin(["x.exe"], None, {"ONLY_FOR_CALL": "1"})
        self.assertEqual(seen, {"ONLY_FOR_CALL": "1"})
        self.assertEqual(dict(os.environ), before)

    def test_real_checks_do_not_raise(self):
        """진짜 권한 확인(UAC 를 띄우지 않는 읽기 전용 호출)"""
        self.assertIsInstance(elevation.is_admin(), bool)
        self.assertIn(elevation.elevation_type(), (None, 1, 2, 3))

    def test_other_privilege_mutex_counts_as_running(self):
        """관리자 권한으로 켠 쌀먹의 뮤텍스를 일반 권한이 열지 못하면(접근 거부) '이미 켜져 있음'"""
        denied = mock.Mock()
        denied.CreateMutexW.return_value = None
        with mock.patch.object(single_instance, "_k32", return_value=denied), \
                mock.patch.object(single_instance.ctypes, "get_last_error", return_value=single_instance.ERROR_ACCESS_DENIED):
            self.assertFalse(single_instance._try("Local\\ssalmeok-test-denied"))
            self.assertFalse(single_instance.acquire("Local\\ssalmeok-test-denied"))
        with mock.patch.object(single_instance, "_k32", return_value=denied), \
                mock.patch.object(single_instance.ctypes, "get_last_error", return_value=6):
            self.assertTrue(single_instance._try("Local\\ssalmeok-test-other"))      # 다른 까닭으로 못 만들면 막지 않음(예전 그대로)


class RelaunchCommandTest(unittest.TestCase):
    def test_same_command_as_restart(self):
        """관리자로 켜는 명령줄도 일반 다시 켜기와 같고 --restart <pid> 를 넣음 (새 프로그램이 이 프로세스 끝나기를 기다림)"""
        cmd = updater.relaunch_command(77, ["C:\\a\\쌀먹.exe", "--restart", "5"], "C:\\a\\쌀먹.exe", frozen=True, platform="win32")
        self.assertEqual(cmd, ["C:\\a\\쌀먹.exe", "--restart", "77"])
        self.assertEqual(updater.restart_pid(cmd), 77)
        self.assertEqual(elevation.params_of(cmd), "--restart 77")


class SettingsRowTest(WindowCase):
    def general(self, offered):
        win = self.make_window()
        with mock.patch(SETTINGS, return_value=offered):
            win.open_settings(0)
            APP.processEvents()
            w = win.settings_win
            w.refresh()
            APP.processEvents()
        return win, w

    def test_hidden_when_not_offered(self):
        win, w = self.general(False)
        self.assertIsNone(w.admin_btn)

    def test_shown_and_runs_admin_restart(self):
        win, w = self.general(True)
        self.assertIsNotNone(w.admin_btn)
        self.assertEqual(w.admin_btn.text(), text.BTN)
        with mock.patch.object(win, "restart_app") as ra:
            w.admin_btn.click()
        ra.assert_called_once_with(admin=True)

    def test_ok_closes_after_save_and_carry(self):
        win, _ = self.general(True)
        with mock.patch.object(elevation, "relaunch_as_admin", return_value=elevation.OK) as rl, \
                mock.patch.object(win.ctl, "write_carry") as wc, mock.patch.object(win.ctl, "save_now") as sv, \
                mock.patch.object(win, "close") as cl:
            win.restart_app(admin=True)
        cmd = rl.call_args.args[0]
        self.assertIn("--restart", cmd)
        wc.assert_called_once()
        sv.assert_called_once()
        cl.assert_called_once()

    def test_uac_cancel_keeps_running(self):
        win, _ = self.general(True)
        for result, note in ((elevation.CANCELLED, text.CANCELLED_NOTE), (elevation.FAILED, text.FAILED_NOTE)):
            with mock.patch.object(elevation, "relaunch_as_admin", return_value=result), \
                    mock.patch.object(win.ctl, "discard_carry") as dc, mock.patch.object(win, "close") as cl, \
                    mock.patch.object(updater, "relaunch") as plain, mock.patch("ssalmeok.ui.main_window.show_note") as sn:
                win.restart_app(admin=True)
            cl.assert_not_called()                      # 그대로 계속 실행
            dc.assert_called_once()                     # 넘길 파일은 지움
            plain.assert_not_called()                   # 일반 권한으로 몰래 다시 켜지 않음
            self.assertEqual(sn.call_args.args[1], note)

    def test_plain_restart_unchanged(self):
        win, _ = self.general(False)
        with mock.patch.object(updater, "relaunch") as rl, mock.patch.object(elevation, "relaunch_as_admin") as ad, \
                mock.patch.object(win, "close") as cl:
            win.restart_app()
        rl.assert_called_once()
        ad.assert_not_called()
        cl.assert_called_once()


if __name__ == "__main__":
    unittest.main()
