"""앱 모양 공통 상자 ui/widgets/dialog.py (이슈 #139): 확인·고르기·안내, QMessageBox 를 쓰지 않음, 안내는 말풍선."""
import os
import pathlib
import re
from unittest import mock

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from test_window import APP, WindowCase

from PySide6.QtCore import QTimer  # noqa: E402

from ssalmeok.core.balance.crops import CROPS  # noqa: E402
from ssalmeok.ui.widgets import dialog  # noqa: E402
from ssalmeok.ui.widgets.dialog import AppDialog, choose, confirm, main_of, notice  # noqa: E402

SRC = pathlib.Path(__file__).resolve().parent.parent / "src" / "ssalmeok"


def press(text):
    """다음에 뜨는 기다리는 상자에서 text 버튼을 누름 (None 이면 Esc)"""
    def go():
        box = APP.activeModalWidget()
        if text is None:
            box.reject()
            return
        next(b for b in box.buttons() if b.text() == text).click()
    QTimer.singleShot(0, go)


class AppDialogTest(WindowCase):
    def test_no_qmessagebox_left(self):
        """앱 코드에는 QMessageBox 가 없음 (영어 OK/Yes/No 버튼이 다시 생기지 않게)"""
        found = []
        for path in SRC.rglob("*.py"):
            for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                code = line.split("#", 1)[0]
                if re.search(r"\bQMessageBox\b", code) and '"""' not in line and "QMessageBox 는" not in line:
                    found.append(f"{path.name}:{i}")
        self.assertEqual(found, [])

    def test_confirm(self):
        win = self.make_window()
        press("지우기")
        self.assertIs(confirm(win, "제목", "글", "지우기", danger=True), True)
        press("취소")
        self.assertIs(confirm(win, "제목", "글", "지우기"), False)
        press(None)                                                   # Esc 는 아니요
        self.assertIs(confirm(win, "제목", "글", "지우기"), False)

    def test_button_looks(self):
        win = self.make_window()
        seen = {}

        def look():
            box = APP.activeModalWidget()
            seen.update({b.text(): b.objectName() for b in box.buttons()})
            seen["_title"] = box.windowTitle()
            box.reject()
        QTimer.singleShot(0, look)
        confirm(win, "계정 삭제", "정말요?", "삭제", danger=True)
        self.assertEqual(seen, {"취소": "ghost", "삭제": "danger", "_title": "계정 삭제"})
        seen.clear()
        QTimer.singleShot(0, look)
        confirm(win, "교환", "할까요?", "교환")
        self.assertEqual(seen["교환"], "buy")

    def test_choose_escape(self):
        win = self.make_window()
        press(None)
        self.assertEqual(choose(win, "t", "x", [("a", 1, "ghost"), ("b", 2, "buy")], escape="esc"), "esc")
        press("b")
        self.assertEqual(choose(win, "t", "x", [("a", 1, "ghost"), ("b", 2, "buy")]), 2)

    def test_notice_does_not_wait(self):
        win = self.make_window()
        got = []
        box = notice(win, "안내", "글", [("닫기", False, "ghost"), ("열기", True, "buy")], got.append)
        self.assertTrue(box.isVisible())
        self.assertFalse(box.isModal())
        box.by_value[True].click()
        APP.processEvents()
        self.assertEqual(got, [True])

    def test_colors_follow_main_window(self):
        win = self.make_window()
        win.open_settings()
        sw = win.settings_win
        self.assertIs(main_of(sw), win)                               # 별도 창에서 띄워도 기본 창 색
        box = AppDialog(sw, "t", "x")
        self.addCleanup(box.deleteLater)
        self.assertEqual(box.colors(), (win.line, win.bg))
        lonely = AppDialog(None, "t", "x")                             # 부모 없음 (Mac 권한 안내)
        self.addCleanup(lonely.deleteLater)
        self.assertEqual(lonely.colors(), (dialog.DIALOG_LINE, dialog.DIALOG_BG))

    def test_levelup_short_is_bubble(self):
        """레벨업 코인 부족 안내는 상자 없이 말풍선"""
        win = self.make_window()
        win.open_crop_info(CROPS[0]["name"])
        w = win.crop_win
        with mock.patch("ssalmeok.ui.windows.info.show_note") as note, \
                mock.patch.object(AppDialog, "exec", side_effect=AssertionError("상자를 띄우면 안 됨")):
            w.notify("코인이 모자라요")
        note.assert_called_once_with(w.up_btn, "코인이 모자라요")

    def test_load_note_is_bubble(self):
        win = self.make_window()
        win.load_note = "저장 파일을 되돌렸어요"
        with mock.patch("ssalmeok.ui.main_window.show_note") as note:
            win.show_load_note()
        self.assertEqual(note.call_args[0][1], "저장 파일을 되돌렸어요")
        self.assertEqual(win.load_note, "")

    def test_shots(self):
        if not os.environ.get("SSALMEOK_SHOTS"):
            self.skipTest("SSALMEOK_SHOTS 없음")
        win = self.make_window()
        win.show()
        for name, danger in (("confirm", False), ("danger", True)):
            def shot(name=name):
                box = APP.activeModalWidget()
                box.grab().save(os.path.join(os.environ["SSALMEOK_SHOTS"], f"dialog_{name}.png"))
                box.reject()
            QTimer.singleShot(50, shot)
            confirm(win, "계정 삭제" if danger else "중복 교환",
                    "정말 지울까요? 지운 계정은 되돌릴 수 없어요." if danger else "중복 동물 3마리를 보석 6개로 바꿀까요?",
                    "계정 삭제" if danger else "교환", danger=danger)
