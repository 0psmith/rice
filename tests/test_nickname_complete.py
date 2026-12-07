"""닉네임 자동완성 테스트: view/nickname.py 규칙(Qt 없음), 위젯(ui/widgets/nickname.py: 기다렸다 찾기, 늦은 답 버림, 키보드·클릭,
여러 이름 칸), 권한 창·친구 찾기·관리 창 운영 우편 받는 사람 칸에 붙은 모습 (offscreen, 가짜 서버).
환경 변수 SSALMEOK_SHOTS 에 폴더를 주면 목록이 뜬 창 그림을 저장합니다 (예: .ai/nickname_complete)."""
import os
import time
import unittest

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from test_admin import AdminUICase
from test_online_ui import OnlineUICase, buttons, texts
from test_window import APP

from PySide6.QtCore import QEvent, QPoint, Qt  # noqa: E402
from PySide6.QtGui import QKeyEvent, QPainter, QPixmap  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QPlainTextEdit, QVBoxLayout, QWidget  # noqa: E402

from ssalmeok.net.mail import parse_names  # noqa: E402
from ssalmeok.ui.theme.consts import ADMIN_TABS, MYPAGE_TABS  # noqa: E402
from ssalmeok.ui.widgets.nickname import NameCompleter, NicknameEdit, attach_names  # noqa: E402
from ssalmeok.view import nickname as V  # noqa: E402

SHOTS = os.environ.get("SSALMEOK_SHOTS")


def typekeys(widget, text):
    """글자를 한 자씩 쳐 넣음 (QTest.keyClicks 는 한글을 못 쳐서 글자 이벤트로 보냄)"""
    for ch in text:
        for kind in (QEvent.KeyPress, QEvent.KeyRelease):
            APP.sendEvent(widget, QKeyEvent(kind, 0, Qt.NoModifier, ch))


def shot_popup(widget, popup, name):
    """창 그림에 따로 뜬 목록 창을 제자리에 겹쳐 저장 (SSALMEOK_SHOTS 가 있을 때만). 창 밖으로 나온 부분도 담음"""
    if not SHOTS:
        return
    APP.processEvents()
    os.makedirs(SHOTS, exist_ok=True)
    win = widget.grab()
    pop = popup.grab()
    at = widget.mapFromGlobal(popup.pos())
    x0, y0 = min(0, at.x()), min(0, at.y())
    w = max(win.width(), at.x() + pop.width()) - x0
    h = max(win.height(), at.y() + pop.height()) - y0
    out = QPixmap(w, h)
    out.fill(Qt.white)
    p = QPainter(out)
    p.drawPixmap(-x0, -y0, win)
    p.drawPixmap(at.x() - x0, at.y() - y0, pop)
    p.end()
    out.save(os.path.join(SHOTS, f"{name}.png"))


def rows(*names, role="user"):
    return [{"user_id": f"id-{n}", "nickname": n, "role": role} for n in names]


class ViewRulesTest(unittest.TestCase):
    def test_should_search(self):
        for text, want in (("", False), ("   ", False), (None, False), ("가", True), (" 가 ", True), ("　", False)):
            self.assertEqual(V.should_search(text), want, repr(text))
        self.assertEqual(V.query_of("  쌀 먹 "), "쌀 먹")

    def test_current_token(self):
        t = "가나, 다라\n마바"
        self.assertEqual(V.current_token(t, 0), (0, 2, "가나"))
        self.assertEqual(V.current_token(t, 2), (0, 2, "가나"))            # 쉼표 바로 앞도 앞 이름
        self.assertEqual(V.current_token(t, 3), (3, 6, "다라"))            # 쉼표 바로 뒤는 다음 이름 (앞 공백은 뺌)
        self.assertEqual(V.current_token(t, 5), (3, 6, "다라"))
        self.assertEqual(V.current_token(t, len(t)), (7, 9, "마바"))      # 줄바꿈 뒤 새 이름
        self.assertEqual(V.current_token("a,", 2), (2, 2, ""))
        self.assertEqual(V.current_token("관리 이자, ", 3), (0, 5, "관리 이자"))   # 이름 안의 공백은 이름의 일부
        self.assertEqual(V.current_token("abc", 99), (0, 3, "abc"))        # 커서가 밖이어도 안으로 맞춤
        self.assertEqual(V.current_token("", 0), (0, 0, ""))
        self.assertEqual(V.current_token("a\r\nb", 2), (2, 2, ""))         # \r\n 사이

    def test_apply_pick_appends_separator_at_end(self):
        def case(text, cur, name, want):
            self.assertEqual(V.apply_pick(text, cur, name), (want, len(want)))
        case("관", 1, "관리자", "관리자, ")
        case("a, 관", 4, "관리자", "a, 관리자, ")
        case("a,관", 3, "관리자", "a, 관리자, ")                        # 쉼표 바로 뒤에 붙여 쳐도 보기 좋게
        case("a\n관", 3, "관리자", "a\n관리자, ")                       # 줄바꿈 뒤는 공백 없이
        case("관리 이", 4, "관리 이자", "관리 이자, ")                      # 이름 안 공백

    def test_apply_pick_in_the_middle_keeps_the_rest(self):
        t = "가나, 다, 마바"
        out, pos = V.apply_pick(t, 5, "다라")                       # 가운데 이름만 바꿈, 뒤에 구분이 있으니 더 붙이지 않음
        self.assertEqual(out, "가나, 다라, 마바")
        self.assertEqual(pos, len("가나, 다라"))
        self.assertEqual(V.apply_pick("가\n다", 0, "가나")[0], "가나\n다")
        self.assertEqual(parse_names(out), ["가나", "다라", "마바"])

    def test_apply_pick_only_replaces_the_token(self):
        text = "첫째, 둘째\n셋"
        for cur in range(len(text) + 1):
            start, end, _ = V.current_token(text, cur)
            out, _ = V.apply_pick(text, cur, "새이름")
            self.assertEqual(out[:start], text[:start])
            self.assertTrue(out[start:].lstrip().startswith("새이름"))
            self.assertEqual(out[len(out) - len(text[end:]):] if text[end:] else "", text[end:])

    def test_taken_names(self):
        self.assertEqual(V.taken_names("Aa, bb, c", 9), {"aa", "bb"})        # 지금 치는 c 는 뺌
        self.assertEqual(V.taken_names("Aa, 관리 이자\nzz", 6), {"aa", "zz"})

    def test_visible_rows(self):
        got = V.visible_rows(rows("가나", "가다", "가라"), "가", taken={"가다"})
        self.assertEqual([r["nickname"] for r in got], ["가나", "가라"])
        self.assertEqual(V.visible_rows(rows("가나"), "가나"), [])                   # 다 쳤는데 그 이름뿐이면 보일 필요 없음
        self.assertEqual(len(V.visible_rows(rows("가나다", "가나"), "가나")), 2)     # 더 긴 이름이 있으면 보임
        self.assertEqual(len(V.visible_rows(rows("가나"), "가")), 1)
        junk = [None, "x", {"nickname": ""}, {"nickname": None}, {"user_id": "1"}] + rows("가나")
        self.assertEqual([r["nickname"] for r in V.visible_rows(junk, "가")], ["가나"])
        self.assertEqual(len(V.visible_rows(rows(*[f"가{i}" for i in range(30)]), "가")), V.MAX_ROWS)

    def test_item_text(self):
        self.assertEqual(V.item_text({"nickname": "쌀먹", "role": "user"}), "쌀먹")
        self.assertEqual(V.item_text({"nickname": "쌀먹", "role": "admin"}), "쌀먹 · 관리자")
        self.assertEqual(V.item_text({"nickname": "쌀먹", "role": "owner"}), "쌀먹 · 주인")
        self.assertEqual(V.item_text({"nickname": "쌀먹", "role": "pet_admin"}), "쌀먹")      # 모르는 권한은 일반
        self.assertEqual(V.item_text({"nickname": "쌀먹", "role": "admin"}, "친구"), "쌀먹 · 친구")


class StubSocial:
    def __init__(self):
        self.calls = []

    def find_profiles(self, query, include_self=False):
        self.calls.append((query, include_self))
        return rows(query + "1", query + "2")


class StubSvc:
    """OnlineService 흉내: call 을 쌓아 두었다가 테스트가 원하는 순서로 답함"""
    enabled = True

    def __init__(self):
        self.logged_in = True
        self.social = StubSocial()
        self.pending = []

    def call(self, work, done):
        self.pending.append((work, done))

    def answer(self, i=0, err=""):
        work, done = self.pending[i]
        done(None if err else work(), err)


def pump(ms=0):
    end = time.monotonic() + ms / 1000
    while True:
        APP.processEvents()
        if time.monotonic() >= end:
            return
        time.sleep(0.005)


class WidgetBase(unittest.TestCase):
    def setUp(self):
        self.svc = StubSvc()
        self.host = QWidget()
        self.host.resize(360, 240)
        self.lay = QVBoxLayout(self.host)
        self.addCleanup(self.host.deleteLater)

    def show(self, edit):
        self.lay.addWidget(edit)
        self.host.show()
        edit.setFocus()
        self.host.activateWindow()
        pump(20)
        self.assertTrue(edit.hasFocus() or edit.window().isActiveWindow())

    def type(self, edit, text):
        typekeys(edit, text)

    def wait_calls(self, n):
        end = time.monotonic() + 3
        while len(self.svc.pending) < n and time.monotonic() < end:
            pump(10)
        self.assertGreaterEqual(len(self.svc.pending), n)


class NicknameEditTest(WidgetBase):
    def make(self, **kw):
        ed = NicknameEdit(self.svc, "", "닉네임 앞부분", **kw)
        self.show(ed)
        return ed

    def test_debounce_waits_until_typing_stops(self):
        ed = self.make()
        self.type(ed, "쌀")
        pump(100)
        self.type(ed, "먹")
        pump(100)
        self.assertEqual(self.svc.pending, [])                      # 아직 0.3초가 안 지남
        self.wait_calls(1)
        pump(400)
        self.assertEqual(len(self.svc.pending), 1)                  # 두 글자가 한 번의 찾기
        self.svc.answer()
        self.assertEqual(self.svc.social.calls, [("쌀먹", True)])

    def test_blank_does_not_search(self):
        ed = self.make()
        self.type(ed, "   ")
        pump(450)
        self.assertEqual(self.svc.pending, [])

    def test_popup_lists_rows_and_keeps_focus(self):
        ed = self.make()
        self.type(ed, "쌀")
        self.wait_calls(1)
        self.svc.answer()
        pop = ed.names.popup
        self.assertTrue(pop.isVisible())
        self.assertEqual([pop.item(i).text() for i in range(pop.count())], ["쌀1", "쌀2"])
        self.assertTrue(ed.hasFocus() or ed.window().isActiveWindow())     # 목록이 포커스를 가져가지 않음
        self.assertEqual(pop.width(), ed.width())
        self.type(ed, "a")                                               # 계속 칠 수 있음
        self.assertEqual(ed.text(), "쌀a")

    def test_stale_reply_is_ignored(self):
        ed = self.make()
        self.type(ed, "가")
        self.wait_calls(1)
        self.type(ed, "나")                                             # 답이 오기 전에 또 침
        self.wait_calls(2)
        self.svc.answer(1)                                              # 새 것이 먼저 옴
        self.assertEqual([ed.names.popup.item(i).text() for i in range(ed.names.popup.count())], ["가나1", "가나2"])
        self.svc.answer(0)                                              # 늦은 옛 답은 버림
        self.assertEqual([ed.names.popup.item(i).text() for i in range(ed.names.popup.count())], ["가나1", "가나2"])

    def test_stale_reply_after_clearing_does_not_open(self):
        ed = self.make()
        self.type(ed, "가")
        self.wait_calls(1)
        ed.selectAll()
        QTest.keyClick(ed, Qt.Key_Backspace)                            # 다 지움
        self.svc.answer(0)
        self.assertFalse(ed.names.is_open())

    def test_errors_and_logged_out_are_silent(self):
        ed = self.make()
        self.type(ed, "가")
        self.wait_calls(1)
        self.svc.answer(0, err="네트워크 오류")
        self.assertFalse(ed.names.is_open())
        self.svc.pending.clear()
        self.svc.logged_in = False                                      # 로그인하지 않음: 묻지도 않음
        self.type(ed, "나")
        pump(450)
        self.assertEqual(self.svc.pending, [])
        self.assertFalse(ed.names.is_open())

    def test_exact_single_match_hides(self):
        ed = self.make()
        self.svc.social.find_profiles = lambda q, include_self=False: rows("쌀먹")
        self.type(ed, "쌀먹")
        self.wait_calls(1)
        self.svc.answer()
        self.assertFalse(ed.names.is_open())

    def test_keyboard_pick(self):
        ed = self.make()
        got = []
        ed.picked.connect(got.append)
        self.type(ed, "쌀")
        self.wait_calls(1)
        self.svc.answer()
        QTest.keyClick(ed, Qt.Key_Down)
        QTest.keyClick(ed, Qt.Key_Down)
        QTest.keyClick(ed, Qt.Key_Up)
        self.assertEqual(ed.names.popup.currentRow(), 0)
        QTest.keyClick(ed, Qt.Key_Down)
        self.assertEqual(ed.names.popup.currentRow(), 1)
        QTest.keyClick(ed, Qt.Key_Return)
        self.assertEqual((ed.text(), got), ("쌀2", ["쌀2"]))
        self.assertFalse(ed.names.is_open())
        pump(450)
        self.assertEqual(len(self.svc.pending), 1)                      # 고른 글로 다시 찾지 않음

    def test_enter_without_selection_passes_through_and_cancels(self):
        ed = self.make()
        entered = []
        ed.returnPressed.connect(lambda: entered.append(ed.text()))
        self.type(ed, "쌀")
        self.wait_calls(1)
        self.svc.answer()
        QTest.keyClick(ed, Qt.Key_Return)                               # 고른 줄이 없으니 평소대로
        self.assertEqual(entered, ["쌀"])
        self.type(ed, "먹")
        QTest.keyClick(ed, Qt.Key_Return)                               # 기다리던 찾기는 취소
        pump(450)
        self.assertEqual(len(self.svc.pending), 1)

    def test_escape_closes_and_only_once(self):
        ed = self.make()
        self.type(ed, "쌀")
        self.wait_calls(1)
        self.svc.answer()
        QTest.keyClick(ed, Qt.Key_Escape)
        self.assertFalse(ed.names.is_open())
        self.assertEqual(ed.text(), "쌀")

    def test_mouse_pick_and_click_outside(self):
        ed = self.make()
        got = []
        ed.picked.connect(got.append)
        self.type(ed, "쌀")
        self.wait_calls(1)
        self.svc.answer()
        pop = ed.names.popup
        item = pop.item(1)
        QTest.mouseClick(pop.viewport(), Qt.LeftButton, Qt.NoModifier, pop.visualItemRect(item).center())
        self.assertEqual((ed.text(), got), ("쌀2", ["쌀2"]))
        self.assertFalse(pop.isVisible())
        self.type(ed, "x")                                              # 다시 열고 밖을 누르면 닫힘
        self.wait_calls(2)
        self.svc.answer(1)
        self.assertTrue(pop.isVisible())
        QTest.mouseClick(self.host, Qt.LeftButton, Qt.NoModifier, QPoint(5, self.host.height() - 5))
        self.assertFalse(pop.isVisible())

    def test_focus_out_closes_and_late_reply_stays_closed(self):
        ed = self.make()
        self.type(ed, "쌀")
        self.wait_calls(1)
        self.svc.answer()
        self.assertTrue(ed.names.is_open())
        ed.clearFocus()
        pump(20)
        self.assertFalse(ed.names.is_open())

    def test_include_self_and_context_options(self):
        ed = self.make(include_self=False, context=lambda r: "친구" if r["nickname"] == "쌀1" else "")
        self.type(ed, "쌀")
        self.wait_calls(1)
        self.svc.answer()
        self.assertEqual(self.svc.social.calls, [("쌀", False)])
        pop = ed.names.popup
        self.assertEqual([pop.item(i).text() for i in range(pop.count())], ["쌀1 · 친구", "쌀2"])
        QTest.keyClick(ed, Qt.Key_Down)
        QTest.keyClick(ed, Qt.Key_Return)
        self.assertEqual(ed.text(), "쌀1")                              # 칸에는 닉네임만

    def test_scrolls_when_many(self):
        ed = self.make()
        self.svc.social.find_profiles = lambda q, include_self=False: rows(*[f"쌀{i:02d}" for i in range(20)])
        self.type(ed, "쌀")
        self.wait_calls(1)
        self.svc.answer()
        pop = ed.names.popup
        self.assertEqual(pop.count(), 20)
        self.assertLess(pop.height(), 20 * pop.sizeHintForRow(0))      # 6줄쯤만 보이고 나머지는 스크롤
        self.assertGreaterEqual(pop.height(), V.SHOWN_ROWS * pop.sizeHintForRow(0))


class MultiNameTest(WidgetBase):
    def make(self, text=""):
        ed = QPlainTextEdit()
        ed.setPlainText(text)
        ed.setFixedHeight(64)
        self.comp = attach_names(ed, self.svc)
        self.show(ed)
        cur = ed.textCursor()
        cur.movePosition(cur.MoveOperation.End)
        ed.setTextCursor(cur)
        return ed

    def open_for(self, ed, typed, names):
        n = len(self.svc.pending)
        self.type(ed, typed)
        self.wait_calls(n + 1)
        self.svc.social.find_profiles = lambda q, include_self=False: rows(*names)
        self.svc.answer(n)

    def test_completes_only_the_last_name(self):
        ed = self.make("가나, 다라, ")
        self.open_for(ed, "관", ["관리자", "관리 이자"])
        self.assertEqual(self.svc.social.calls, [])
        pop = self.comp.popup
        self.assertEqual([pop.item(i).text() for i in range(pop.count())], ["관리자", "관리 이자"])
        QTest.keyClick(ed, Qt.Key_Down)
        QTest.keyClick(ed, Qt.Key_Down)
        QTest.keyClick(ed, Qt.Key_Return)                               # 줄바꿈이 아니라 고르기
        self.assertEqual(ed.toPlainText(), "가나, 다라, 관리 이자, ")
        self.assertEqual(ed.textCursor().position(), len("가나, 다라, 관리 이자, "))
        self.assertEqual(parse_names(ed.toPlainText()), ["가나", "다라", "관리 이자"])   # 이름 안 공백이 남음
        ed.undo()                                                      # 되돌리기는 한 번에
        self.assertEqual(ed.toPlainText(), "가나, 다라, 관")

    def test_token_query_is_current_name_only(self):
        ed = self.make("가나, 다라\n관 리")
        self.type(ed, "x")
        self.wait_calls(1)
        self.assertEqual(self.svc.social.calls, [])
        self.svc.answer()
        self.assertEqual(self.svc.social.calls, [("관 리x", True)])    # 이름 안의 공백은 그대로 보냄

    def test_skips_names_already_listed(self):
        ed = self.make("관리자, ")
        self.open_for(ed, "관", ["관리자", "관리인"])
        pop = self.comp.popup
        self.assertEqual([pop.item(i).text() for i in range(pop.count())], ["관리인"])

    def test_mouse_pick_in_the_middle(self):
        ed = self.make("가나, 다, 마바")
        cur = ed.textCursor()
        cur.setPosition(len("가나, 다"))
        ed.setTextCursor(cur)
        self.type(ed, "x")
        self.wait_calls(1)
        self.svc.social.find_profiles = lambda q, include_self=False: rows("다라")
        self.svc.answer()
        pop = self.comp.popup
        QTest.mouseClick(pop.viewport(), Qt.LeftButton, Qt.NoModifier, pop.visualItemRect(pop.item(0)).center())
        self.assertEqual(ed.toPlainText(), "가나, 다라, 마바")

    def test_enter_without_selection_is_a_newline_and_cursor_move_closes(self):
        ed = self.make("가나")
        self.open_for(ed, "다", ["가나다", "가나다라"])
        self.assertTrue(self.comp.is_open())
        QTest.keyClick(ed, Qt.Key_Return)
        self.assertEqual(ed.toPlainText(), "가나다\n")
        self.assertFalse(self.comp.is_open())
        self.open_for(ed, "관", ["관리자", "관리인"])
        self.assertTrue(self.comp.is_open())
        cur = ed.textCursor()
        cur.setPosition(1)                                             # 다른 이름으로 커서가 옮겨 감
        ed.setTextCursor(cur)
        self.assertFalse(self.comp.is_open())

    def test_astral_characters_keep_cursor_right(self):
        ed = self.make("😀A, ")
        self.open_for(ed, "관", ["관리자", "관리인"])
        QTest.keyClick(ed, Qt.Key_Down)
        QTest.keyClick(ed, Qt.Key_Return)
        self.assertEqual(ed.toPlainText(), "😀A, 관리자, ")
        self.assertEqual(ed.textCursor().position(), len("😀A, 관리자, ".encode("utf-16-le")) // 2)

    def test_programmatic_change_without_focus_does_not_search(self):
        ed = self.make()
        ed.clearFocus()
        pump(20)
        ed.setPlainText("가나")
        pump(450)
        self.assertEqual(self.svc.pending, [])


class RolesWindowCompleteTest(OnlineUICase):
    def setUp(self):
        super().setUp()
        self.cloud.add_user("u1", "주인장", role="owner")
        self.cloud.add_user("u2", "펫친구", role="user")
        self.cloud.add_user("u3", "펫관리", role="admin")
        self.cloud.add_user("u4", "펫", role="user")

    def wait_popup(self, comp, want=True, ms=3000):
        end = time.monotonic() + ms / 1000
        while comp.is_open() != want and time.monotonic() < end:
            pump(10)
        self.idle()
        self.assertEqual(comp.is_open(), want)

    def test_type_pick_and_show_that_person(self):
        win = self.window()
        self.login_as("u1")
        win.open_roles()
        rw = win.roles_win
        rw.edit.setFocus()
        pump(20)
        typekeys(rw.edit, "펫")
        self.wait_popup(rw.edit.names)
        pop = rw.edit.names.popup
        self.assertEqual([pop.item(i).text() for i in range(pop.count())], ["펫친구", "펫관리 · 관리자", "펫"])   # 가짜 서버가 넣은 순서대로
        shot_popup(rw, pop, "roles_complete")
        QTest.mouseClick(pop.viewport(), Qt.LeftButton, Qt.NoModifier, pop.visualItemRect(pop.item(1)).center())
        self.idle()
        self.assertEqual(rw.query, "펫관리")
        self.assertIn("펫관리", texts(rw))                              # 고르면 바로 그 사람 줄이 보임
        self.assertIn("지금 권한: 관리자", texts(rw))
        self.assertTrue(buttons(rw, "일반으로"))

    def test_includes_me_for_roles(self):
        win = self.window()
        self.login_as("u1")
        win.open_roles()
        rw = win.roles_win
        rw.edit.setFocus()
        pump(20)
        typekeys(rw.edit, "주")
        self.wait_popup(rw.edit.names)
        self.assertEqual(rw.edit.names.popup.item(0).text(), "주인장 · 주인")

    def test_logged_out_or_offline_is_silent(self):
        win = self.window()
        self.login_as("u1")
        win.open_roles()
        rw = win.roles_win
        rw.edit.setFocus()
        pump(20)
        def broken(*_a, **_k):
            raise OSError("서버에 닿지 않음")
        self.svc.social.find_profiles = broken                          # 서버에 닿지 않음: 오류가 나도 조용히
        typekeys(rw.edit, "펫")
        pump(450)
        self.idle()
        self.assertFalse(rw.edit.names.is_open())
        self.assertFalse(any("오류" in t for t in texts(rw)))


class SocialWindowCompleteTest(OnlineUICase):
    def test_friend_search_pick_and_state(self):
        self.cloud.add_user("u1", "나야나")
        self.cloud.add_user("u2", "쌀친구")
        self.cloud.add_user("u3", "쌀관리", role="admin")
        self.cloud.friend_rows = [{"id": 1, "user_id": "u2", "nickname": "쌀친구", "status": "accepted", "direction": "out"}]
        win = self.window()
        self.login_as("u1")
        win.open_mypage(MYPAGE_TABS.index("친구"))             # 친구 찾기는 마이페이지 친구 탭 (이슈 #158)
        sw = win.mypage_win
        ft = sw.friends_tab
        self.idle()
        ed = ft.search_edit
        ed.setFocus()
        pump(20)
        typekeys(ed, "쌀")
        end = time.monotonic() + 3
        while not ed.names.is_open() and time.monotonic() < end:
            pump(10)
        self.idle()
        pop = ed.names.popup
        items = [pop.item(i).text() for i in range(pop.count())]
        first = pop.item(0).data(Qt.UserRole)
        shot_popup(sw, pop, "social_complete")
        self.assertIn("쌀관리 · 관리자", items)
        self.assertTrue(all("나야나" not in t for t in items))          # 나는 뺌
        QTest.keyClick(ed, Qt.Key_Down)
        QTest.keyClick(ed, Qt.Key_Return)
        self.idle()
        self.assertEqual(ft.search_text, first)                         # 고르면 바로 그 사람을 찾아 줄을 보임
        self.assertIsNotNone(ft.results)
        self.assertIn(first, texts(sw))


class AdminMailCompleteTest(AdminUICase):
    def test_recipients_complete_last_name(self):
        self.cloud.add_user("u2", "받는이하나")
        self.cloud.add_user("u3", "받는이둘", role="admin")
        win, aw = self.open_admin()
        self.tab(aw, ADMIN_TABS.index("우편"))
        to = [e for e in aw.findChildren(QPlainTextEdit) if e.placeholderText()][0]
        to.setPlainText("관리왕, ")
        cur = to.textCursor()
        cur.movePosition(cur.MoveOperation.End)
        to.setTextCursor(cur)
        to.setFocus()
        pump(20)
        typekeys(to, "받는")
        comp = to.findChild(NameCompleter)
        end = time.monotonic() + 3
        while not comp.is_open() and time.monotonic() < end:
            pump(10)
        self.idle()
        pop = comp.popup
        self.assertEqual({pop.item(i).text() for i in range(pop.count())}, {"받는이하나", "받는이둘 · 관리자"})
        shot_popup(aw, pop, "mail_complete")
        QTest.keyClick(to, Qt.Key_Down)
        QTest.keyClick(to, Qt.Key_Return)
        self.assertEqual(to.toPlainText(), "관리왕, 받는이하나, ")                 # 가짜 서버 순서대로 첫 줄
        self.assertEqual(aw.mail_draft["to"], "관리왕, 받는이하나, ")              # 초안에도 반영되어 보내기 검사가 같은 이름을 봄
        self.assertEqual(aw.mail_values()[0], ["관리왕", "받는이하나"])


class AdminGlogCompleteTest(AdminUICase):
    def test_glog_nickname_complete_and_view(self):
        """관리 > 기록 탭 닉네임 칸: 고르면 바로 그 사람 기록을 봄 (이슈 #92)"""
        self.cloud.add_user("u2", "기록이하나")
        win, aw = self.open_admin()
        self.tab(aw, ADMIN_TABS.index("기록"))
        ed = aw.findChildren(NicknameEdit)[0]
        ed.setFocus()
        pump(20)
        typekeys(ed, "기록")
        end = time.monotonic() + 3
        while not ed.names.is_open() and time.monotonic() < end:
            pump(10)
        self.idle()
        pop = ed.names.popup
        self.assertEqual([pop.item(i).text() for i in range(pop.count())], ["기록이하나"])
        QTest.keyClick(ed, Qt.Key_Down)
        QTest.keyClick(ed, Qt.Key_Return)
        self.idle()
        self.assertEqual(aw.glog_nick, "기록이하나")
        self.assertEqual([a.get("p_nickname") for a in self.cloud.log_asks], ["기록이하나"])


if __name__ == "__main__":
    unittest.main()
