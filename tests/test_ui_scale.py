"""화면 크기(앱 배율, 이슈 #87): 규칙(view/scale.py), 설정만 읽기(storage/save.py read_settings), 다시 켜기 명령·환경 변수
(update/updater.py), 설정 창 일반 탭의 '화면 크기' 줄과 큰 모니터 안내 (offscreen)."""
import json
import os
import tempfile
import unittest
from unittest import mock

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from test_window import APP, WindowCase

from PySide6.QtWidgets import QLabel, QMessageBox  # noqa: E402

import ssalmeok.storage.save as store  # noqa: E402
from ssalmeok.update import updater  # noqa: E402
from ssalmeok.view import scale  # noqa: E402
from ssalmeok.storage import seal  # noqa: E402


class RulesTest(unittest.TestCase):
    def test_clean(self):
        for v in scale.SCALES:
            self.assertEqual(scale.clean_scale(v), v)
        for bad in (None, True, 0, 90, 110, 150.0, "150", [], 300):
            self.assertEqual(scale.clean_scale(bad), 100)
        self.assertEqual(scale.ui_scale({}), 100)
        self.assertEqual(scale.ui_scale({"ui_scale": 175}), 175)
        self.assertEqual(scale.ui_scale(None), 100)

    def test_text(self):
        self.assertEqual(scale.scale_text(150), "150%")
        self.assertEqual(scale.factor_text(125), "1.25")
        self.assertEqual(scale.factor_text(200), "2")
        self.assertEqual(scale.factor_text(175), "1.75")

    def test_env_value(self):
        self.assertIsNone(scale.env_value(100, {}))
        self.assertEqual(scale.env_value(150, {}), "1.5")
        self.assertIsNone(scale.env_value(150, {"QT_SCALE_FACTOR": "1.2"}))    # 사용자가 정한 값이 이김

    def test_apply_env(self):
        env = {}
        self.assertEqual(scale.apply_env(env, {"ui_scale": 200}), 200)
        self.assertEqual(env["QT_SCALE_FACTOR"], "2")
        self.assertEqual(scale.running_scale(env), 200)
        env = {}
        self.assertIsNone(scale.apply_env(env, {"ui_scale": 100}))
        self.assertNotIn("QT_SCALE_FACTOR", env)
        self.assertEqual(scale.running_scale(env), 100)
        env = {"QT_SCALE_FACTOR": "1.3"}                                          # 사용자가 정해 둠
        self.assertIsNone(scale.apply_env(env, {"ui_scale": 150}))
        self.assertEqual(env["QT_SCALE_FACTOR"], "1.3")
        self.assertTrue(scale.env_override(env))
        self.assertIsNone(scale.running_scale(env))
        self.assertFalse(scale.needs_restart({"ui_scale": 150}, env))
        env = {"QT_SCALE_FACTOR": "2", scale.SCALE_MARK_ENV: "200"}            # 지난 실행이 넣고 남은 값
        self.assertIsNone(scale.apply_env(env, {"ui_scale": 100}))
        self.assertEqual(env, {})
        self.assertEqual(scale.apply_env({}, {"ui_scale": "이상함"}), None)

    def test_strip_env(self):
        env = {"QT_SCALE_FACTOR": "1.5", scale.SCALE_MARK_ENV: "150", "KEEP": "1"}
        self.assertEqual(scale.strip_env(env), {"KEEP": "1"})
        env = {"QT_SCALE_FACTOR": "1.5"}                                          # 사용자 값은 그대로
        self.assertEqual(scale.strip_env(env), {"QT_SCALE_FACTOR": "1.5"})

    def test_needs_restart(self):
        self.assertFalse(scale.needs_restart({}, {}))
        self.assertTrue(scale.needs_restart({"ui_scale": 150}, {}))
        env = {"QT_SCALE_FACTOR": "1.5", scale.SCALE_MARK_ENV: "150"}
        self.assertFalse(scale.needs_restart({"ui_scale": 150}, env))
        self.assertTrue(scale.needs_restart({"ui_scale": 100}, env))

    def test_should_hint(self):
        self.assertTrue(scale.should_hint({}, 2560, 1.0, {}))
        self.assertTrue(scale.should_hint({}, 3840, 1.0, {}))
        self.assertFalse(scale.should_hint({}, 2559, 1.0, {}))
        self.assertFalse(scale.should_hint({}, 2560, 1.25, {}))                # Windows 배율을 이미 올림
        self.assertFalse(scale.should_hint({}, 1728, 2.0, {}))                 # Mac 레티나
        self.assertFalse(scale.should_hint({"ui_scale_hint_seen": True}, 2560, 1.0, {}))
        self.assertFalse(scale.should_hint({"ui_scale": 150}, 2560, 1.0, {}))
        self.assertFalse(scale.should_hint({}, 2560, 1.0, {"QT_SCALE_FACTOR": "1"}))


class FitTest(unittest.TestCase):
    SIZE = (1008, 400)

    def test_fits(self):
        self.assertTrue(scale.fits(200, 100, self.SIZE, (2560, 1400)))
        self.assertFalse(scale.fits(200, 100, self.SIZE, (1920, 1040)))         # 1920x1080 에서 200% (너비 2016)
        self.assertTrue(scale.fits(175, 100, self.SIZE, (1920, 1040)))          # 1764
        self.assertTrue(scale.fits(100, 200, self.SIZE, (960, 520)))            # 200% 로 켠 1920 화면: 100% 로는 들어감
        self.assertFalse(scale.fits(200, 200, self.SIZE, (960, 520)))
        self.assertTrue(scale.fits(150, 100, self.SIZE, None))                  # 화면을 못 읽으면 막지 않음
        self.assertFalse(scale.fits(150, 100, (1008, 800), (2000, 1100)))       # 높이가 넘침

    def test_options(self):
        opts = scale.options(100, 100, self.SIZE, (1366, 728))                 # 작은 노트북: 125% 까지
        self.assertEqual([(v, e) for v, e, _ in opts],
                         [(100, True), (125, True), (150, False), (175, False), (200, False)])
        opts = {v: (e, ok) for v, e, ok in scale.options(200, 100, self.SIZE, (1366, 728))}
        self.assertEqual(opts[200], (True, False))                              # 저장한 값은 고른 채 (말풍선만)
        self.assertEqual(opts[100], (True, True))
        opts = {v: (e, ok) for v, e, ok in scale.options(150, 150, self.SIZE, (500, 300))}
        self.assertEqual(opts[100], (True, False))                              # 100% 는 늘 누를 수 있음

    def test_effective_scale(self):
        self.assertEqual(scale.effective_scale({}), 100)
        self.assertEqual(scale.effective_scale({"QT_SCALE_FACTOR": "1.5", scale.SCALE_MARK_ENV: "150"}), 150)
        self.assertAlmostEqual(scale.effective_scale({"QT_SCALE_FACTOR": "1.3"}), 130)
        self.assertEqual(scale.effective_scale({"QT_SCALE_FACTOR": "이상함"}), 100)


class ReadSettingsTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = self._tmp.name

    def write(self, name, obj):
        path = os.path.join(self.dir, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(obj if isinstance(obj, str) else json.dumps(obj))
        return path

    def listing(self):
        return {n: os.path.getmtime(os.path.join(self.dir, n)) for n in os.listdir(self.dir)}

    def test_missing_and_broken(self):
        self.assertEqual(store.read_settings(self.dir), {})
        self.assertEqual(store.read_settings(os.path.join(self.dir, "없음")), {})
        self.write("data.json", "{깨짐")
        self.assertEqual(store.read_settings(self.dir), {})
        self.write("data.json.bak", {"total": 0, "settings": {"ui_scale": 150}, "farm": {}})
        before = self.listing()
        self.assertEqual(store.read_settings(self.dir), {"ui_scale": 150})
        self.assertEqual(self.listing(), before)                                   # 아무 파일도 옮기거나 고치지 않음

    def test_main_first(self):
        self.write("data.json", {"total": 0, "settings": {"ui_scale": 200}, "farm": {}})
        self.write("data.json.bak", {"total": 0, "settings": {"ui_scale": 150}, "farm": {}})
        self.assertEqual(store.read_settings(self.dir)["ui_scale"], 200)
        self.write("data.json", {"total": 0, "settings": "이상함", "farm": {}})
        self.assertEqual(store.read_settings(self.dir), {})

    def test_skips_edited_like_load(self):
        self.write("data.json", {"total": 0, "settings": {"ui_scale": 200}, "farm": {}})
        self.write("data.json.bak", {"total": 0, "settings": {"ui_scale": 125}, "farm": {}})
        marks = {"200": "edited", "125": None}
        with mock.patch.object(seal, "load_mark", lambda raw, m: marks[str(raw["settings"]["ui_scale"])]):
            self.assertEqual(store.read_settings(self.dir)["ui_scale"], 125)
            marks["125"] = "edited"
            self.assertEqual(store.read_settings(self.dir)["ui_scale"], 200)     # 정상 기록이 없으면 처음 만난 것

    def test_not_exported(self):
        st = {"ui_scale": 150, "ui_scale_hint_seen": True, "topmost": True}
        out = store.build_export(0, st, {"crops": []})
        self.assertNotIn("ui_scale", out["settings"])
        self.assertNotIn("ui_scale_hint_seen", out["settings"])
        self.assertTrue(out["settings"]["topmost"])
        merged = store.merge_settings({"ui_scale": 175}, {"ui_scale": 100, "topmost": False})
        self.assertEqual(merged["ui_scale"], 175)


class RelaunchTest(unittest.TestCase):
    def test_source(self):
        cmd = updater.relaunch_command(42, ["x", "--no-debug", "--restart", "7", "--after-update", "8"],
                                       "C:\\py\\python.exe", frozen=False, platform="win32")
        self.assertEqual(cmd, ["C:\\py\\python.exe", "-m", "ssalmeok", "--no-debug", "--restart", "42"])

    def test_exe(self):
        cmd = updater.relaunch_command(42, ["C:\\a\\쌀먹.exe"], "C:\\a\\쌀먹.exe", frozen=True, platform="win32")
        self.assertEqual(cmd, ["C:\\a\\쌀먹.exe", "--restart", "42"])

    def test_mac(self):
        exe = "/Applications/쌀먹.app/Contents/MacOS/쌀먹"
        cmd = updater.relaunch_command(42, [exe], exe, frozen=True, platform="darwin")
        self.assertEqual(cmd, ["/usr/bin/open", "-n", updater.app_bundle(exe), "--args", "--restart", "42"])
        self.assertTrue(cmd[2].endswith("쌀먹.app"))

    def test_restart_pid(self):
        self.assertEqual(updater.restart_pid(["x", "--restart", "12"]), 12)
        self.assertIsNone(updater.restart_pid(["x", "--after-update", "12"]))
        self.assertIsNone(updater.after_update_pid(["x", "--restart", "12"]))

    def test_child_env_drops_our_scale(self):
        env = updater.clean_env({"QT_SCALE_FACTOR": "1.5", scale.SCALE_MARK_ENV: "150", "KEEP": "1"})
        self.assertNotIn("QT_SCALE_FACTOR", env)
        self.assertNotIn(scale.SCALE_MARK_ENV, env)
        env = updater.clean_env({"QT_SCALE_FACTOR": "1.5"})                    # 사용자가 정한 값은 넘김
        self.assertEqual(env["QT_SCALE_FACTOR"], "1.5")

    def test_relaunch_popen(self):
        with mock.patch.object(updater.subprocess, "Popen") as po, \
                mock.patch.dict(os.environ, {"QT_SCALE_FACTOR": "2", scale.SCALE_MARK_ENV: "200"}):
            updater.relaunch()
        args, kw = po.call_args
        self.assertIn("--restart", args[0])
        self.assertNotIn("QT_SCALE_FACTOR", kw["env"])


class SettingsRowTest(WindowCase):
    def labels(self, w):
        return [lb.text() for lb in w.findChildren(QLabel) if lb.isVisibleTo(w)]

    def test_row_and_restart_note(self):
        p = mock.patch("ssalmeok.ui.windows.settings.SettingsWindow.screen_avail", return_value=(3840, 2100))
        p.start()                                       # offscreen 화면(800x600)은 작아서 큰 화면인 척
        self.addCleanup(p.stop)
        win = self.make_window()
        win.open_settings(0)
        w = win.settings_win
        APP.processEvents()
        self.assertEqual(sorted(w.scale_btns), list(scale.SCALES))
        self.assertTrue(w.scale_btns[100].isChecked())
        self.assertIsNone(w.restart_btn)
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("QT_SCALE_FACTOR", None)
            os.environ.pop(scale.SCALE_MARK_ENV, None)
            w.scale_btns[150].click()
            APP.processEvents()
            self.assertEqual(win.ctl.settings["ui_scale"], 150)
            self.assertEqual(self.read_save()["settings"]["ui_scale"], 150)          # 바로 저장
            self.assertTrue(w.scale_btns[150].isChecked())
            self.assertIsNotNone(w.restart_btn)
            self.assertIn(scale.restart_note(150), " ".join(self.labels(w)))
            with mock.patch.object(updater, "relaunch") as rl, mock.patch.object(win, "close") as cl:
                w.restart_btn.click()
            rl.assert_called_once()
            cl.assert_called_once()
            w.scale_btns[100].click()                                               # 지금 실행과 같으면 안내 없음
            APP.processEvents()
            self.assertIsNone(w.restart_btn)
            w.scale_btns[100].click()                                               # 같은 값을 다시 눌러도 표시 유지
            self.assertTrue(w.scale_btns[100].isChecked())

    def test_too_big_disabled(self):
        win = self.make_window()
        win.ctl.settings["ui_scale"] = 200
        win.open_settings(0)
        w = win.settings_win
        with mock.patch.object(type(w), "screen_avail", return_value=(1366, 728)):
            w.refresh()
            APP.processEvents()
            btns = w.scale_btns
            self.assertTrue(btns[100].isEnabled())
            self.assertTrue(btns[125].isEnabled())
            self.assertFalse(btns[150].isEnabled())
            self.assertFalse(btns[175].isEnabled())
            self.assertTrue(btns[200].isEnabled() and btns[200].isChecked())    # 저장한 값은 그대로 고른 채
            self.assertEqual(btns[200].toolTip(), scale.TOO_BIG_TIP)
            self.assertEqual(btns[150].parentWidget().toolTip(), scale.TOO_BIG_TIP)
            self.assertEqual(btns[125].toolTip(), "")
            if os.environ.get("SSALMEOK_SHOTS"):
                w.grab().save(os.path.join(os.environ["SSALMEOK_SHOTS"], "settings_small_screen.png"))

    def test_hint_once(self):
        win = self.make_window()
        with mock.patch.object(scale, "should_hint", return_value=True), \
                mock.patch.object(QMessageBox, "open") as op:
            win.maybe_scale_hint()
        op.assert_called_once()
        self.assertTrue(win.ctl.settings["ui_scale_hint_seen"])
        self.assertTrue(self.read_save()["settings"]["ui_scale_hint_seen"])
        win.scale_box.close()
        # 실제 규칙: 이미 보였으면 다시 안 띄움
        with mock.patch.object(QMessageBox, "open") as op:
            win.maybe_scale_hint()
        op.assert_not_called()


if __name__ == "__main__":
    unittest.main()
