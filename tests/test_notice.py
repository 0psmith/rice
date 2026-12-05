"""서버 공지와 버전별 패치노트 테스트 (docs/plans/2026-12-05-서버-공지.md):
- net/notice.py: 답 정리, notice.json 캐시.
- view/info.py: 공지 고르기(서버 / 앱에 든 공지 / 없음), 버전 고르기 목록, 지금 버전 노트 고르기.
- net/admin.py: 공지 읽기·바꾸기 (4000자, 공지 함수가 없는 예전 서버).
- PetSync: 전체 받기에서 공지를 받아 두고 바뀌면 notice_changed. 못 받으면 정책 번호를 적지 않음.
- 공지 창: 서버 공지, 버전 고르기 버튼과 펼침 목록. 관리 창 공지 탭: 고치기·미리보기·적용.
가짜 서버(online_fake.FakeCloud, admin_fake.AdminCloud)와 임시 저장 폴더만 씁니다.
환경 변수 SSALMEOK_SHOTS 에 폴더를 주면 창 그림을 저장합니다."""
import json
import os
import tempfile
import unittest
from unittest import mock

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from net_fake import FakeSupabase
from test_admin import AdminUICase, NetBase
from test_net_account import KEY
from test_online_ui import buttons, texts
from test_policy import PolicySyncCase
from test_window import APP, WindowCase

from PySide6.QtWidgets import QPlainTextEdit  # noqa: E402

from ssalmeok.net import admin as N  # noqa: E402
from ssalmeok.net import notice as net_notice  # noqa: E402
from ssalmeok.net.client import Client  # noqa: E402
from ssalmeok.ui import pet_sync  # noqa: E402
from ssalmeok.ui.windows import admin as W  # noqa: E402
from ssalmeok.update.version import VERSION  # noqa: E402
from ssalmeok.view import admin as A  # noqa: E402
from ssalmeok.view import info as I  # noqa: E402

NOTES = [("2.10.0", "- 열"), ("2.9.0", "- 아홉"), ("1.0", "- 하나")]


class NoticeCacheTest(unittest.TestCase):
    def test_clean(self):
        self.assertEqual(net_notice.clean_notice({"text": "- a", "updated_at": "2026-12-05T00:00:00+00:00"}),
                         {"text": "- a", "updated_at": "2026-12-05T00:00:00+00:00"})
        self.assertEqual(net_notice.clean_notice([{"text": "", "updated_at": None}]), {"text": "", "updated_at": ""})
        self.assertEqual(len(net_notice.clean_notice({"text": "가" * 5000})["text"]), net_notice.NOTICE_MAX)
        for bad in (None, [], "글", {"text": 3}, {"updated_at": "x"}):
            with self.assertRaises(net_notice.NoticeError):
                net_notice.clean_notice(bad)

    def test_cache_round_trip(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(net_notice.load_cache(d))                     # 받은 적 없음
            self.assertTrue(net_notice.save_cache(os.path.join(d, "새 폴더"), {"text": "- 공지", "updated_at": "t"}))
            self.assertEqual(net_notice.load_cache(os.path.join(d, "새 폴더")), {"text": "- 공지", "updated_at": "t"})
            with open(os.path.join(d, net_notice.CACHE_NAME), "w", encoding="utf-8") as f:
                f.write("{깨짐")
            self.assertIsNone(net_notice.load_cache(d))
            with open(os.path.join(d, net_notice.CACHE_NAME), "w", encoding="utf-8") as f:
                json.dump({"text": 5}, f)
            self.assertIsNone(net_notice.load_cache(d))


class ViewNoticeTest(unittest.TestCase):
    def test_notice_source(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, I.NOTICE_NAME), "w", encoding="utf-8") as f:
                f.write("- 앱에 든 공지\n")
            self.assertEqual(I.notice_markdown(None, d), "- 앱에 든 공지")          # 받은 적 없음
            self.assertEqual(I.notice_markdown({"text": "- 서버 공지\n"}, d), "- 서버 공지")
            self.assertEqual(I.notice_markdown({"text": "  "}, d), I.NO_NOTICE)    # 서버가 공지를 비움: 기본 공지로 돌아가지 않음
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(I.notice_markdown(None, d), I.NO_NOTICE)

    def test_repo_bundled_notice_mentions_gems(self):
        """앱에 든 기본 공지에 보석 얻는 법이 있음 (이슈 #3)"""
        text = I.notice_markdown(None)
        self.assertIn("보석", text)
        self.assertIn("클릭", text)

    def test_choices(self):
        self.assertEqual(I.note_choices(NOTES, current="2.9.0"),
                         [("2.10.0", "v2.10.0"), ("2.9.0", "v2.9.0 (지금 버전)"), ("1.0", "v1.0")])
        self.assertEqual(I.note_choices([("v2.4", "- a")], current="2.4"), [("v2.4", "v2.4 (지금 버전)")])
        self.assertEqual(I.default_note(NOTES, current="2.9.0"), 1)
        self.assertEqual(I.default_note(NOTES, current="9.9.9"), 0)                # 지금 버전 노트가 없으면 가장 새 것
        self.assertEqual(I.default_note([], current="2.9.0"), -1)

    def test_one_note(self):
        self.assertEqual(I.note_markdown(NOTES, 1), "- 아홉")
        self.assertEqual(I.note_markdown(NOTES, -1), I.NO_NOTES)
        self.assertEqual(I.note_markdown(NOTES, 3), I.NO_NOTES)
        self.assertEqual(I.note_markdown([], 0), I.NO_NOTES)


class NetNoticeTest(NetBase):
    def test_read_and_set(self):
        self.srv.on("POST", "/rest/v1/rpc/game_notice", (200, {"text": "- 공지", "updated_at": "t"}))
        self.auth.user_id = None                                    # 읽기는 로그인하지 않아도 됨
        self.assertEqual(self.adm.notice(), {"text": "- 공지", "updated_at": "t"})
        self.auth.user_id = "u1"
        self.srv.on("POST", "/rest/v1/rpc/admin_set_notice", (200, {"text": "- 새 공지", "updated_at": "t2"}))
        self.assertEqual(self.adm.set_notice("- 새 공지\r\n\n  "), {"text": "- 새 공지", "updated_at": "t2"})
        self.assertEqual(self.sent()[-1], ("admin_set_notice", {"p_text": "- 새 공지"}))

    def test_too_long_is_not_sent(self):
        n = len(self.srv.requests)
        with self.assertRaises(N.AdminError) as cm:
            self.adm.set_notice("가" * (net_notice.NOTICE_MAX + 1))
        self.assertTrue(cm.exception.matches("notice_invalid"))
        self.assertIn("4,000자", str(cm.exception))
        with self.assertRaises(N.AdminError):
            self.adm.set_notice(None)
        self.assertEqual(len(self.srv.requests), n)

    def test_server_errors(self):
        self.srv.on("POST", "/rest/v1/rpc/admin_set_notice", (400, {"code": "P0001", "message": "not_admin"}))
        with self.assertRaises(N.AdminApiError) as cm:
            self.adm.set_notice("- 공지")
        self.assertEqual(str(cm.exception), "관리자만 쓸 수 있어요.")

    def test_old_server(self):
        srv = FakeSupabase()                                        # 공지 함수가 없음 (404)
        self.addCleanup(srv.close)
        adm = N.Admin(Client(srv.url, KEY, token=self.auth.access_token, sleep=lambda s: None), self.auth)
        for call in (adm.notice, lambda: adm.set_notice("- a")):
            with self.assertRaises(N.AdminError) as cm:
                call()
            self.assertTrue(cm.exception.matches("notice_missing"))


class PetSyncNoticeTest(PolicySyncCase):
    def test_full_fetch_saves_notice_and_signals(self):
        s = self.sync()
        got = []
        s.notice_changed.connect(lambda: got.append(1))
        s.check_now()
        self.wait(s)
        APP.processEvents()
        self.assertEqual(net_notice.load_cache(self.tmp.name)["text"], "- 서버 공지")
        self.assertEqual(got, [1])
        self.assertEqual(s.version, self.cloud.policy_version)
        s.check_now()                                               # 같은 공지면 알리지 않음
        self.wait(s)
        APP.processEvents()
        self.assertEqual(got, [1])
        self.cloud.notice = {"text": "- 바뀐 공지", "updated_at": "t"}
        self.cloud.bump()
        s.tick()
        self.wait(s)
        APP.processEvents()
        self.assertEqual(net_notice.load_cache(self.tmp.name)["text"], "- 바뀐 공지")
        self.assertEqual(got, [1, 1])

    def test_failed_notice_keeps_version_unknown(self):
        """공지를 받지 못하면 번호를 적지 않아 다음 1분 확인에서 다시 받음"""
        self.cloud.srv.on("POST", "/rest/v1/rpc/game_notice", (500, {"message": "흉내"}))
        s = self.sync()
        s.check_now()
        self.wait(s)
        self.assertIsNone(s.version)
        self.assertIsNone(net_notice.load_cache(self.tmp.name))

    def test_old_server_without_notice(self):
        """공지 함수가 없는 서버: 공지 없이도 정책 번호를 적고, 받아 둔 공지는 그대로"""
        net_notice.save_cache(self.tmp.name, {"text": "- 지난 공지", "updated_at": ""})
        self.cloud.drop_notice()
        s = self.sync()
        s.check_now()
        self.wait(s)
        self.assertEqual(s.version, self.cloud.policy_version)
        self.assertEqual(net_notice.load_cache(self.tmp.name)["text"], "- 지난 공지")


class NoticeWindowTest(WindowCase):
    def shot(self, widget, name):
        if os.environ.get("SSALMEOK_SHOTS"):
            APP.processEvents()
            os.makedirs(os.environ["SSALMEOK_SHOTS"], exist_ok=True)
            widget.grab().save(os.path.join(os.environ["SSALMEOK_SHOTS"], f"{name}.png"))

    def open(self, notes=NOTES):
        win = self.make_window()
        with mock.patch("ssalmeok.ui.windows.info.release_notes", return_value=list(notes)):
            win.open_notice()
        APP.processEvents()
        return win, win.notice_win

    def test_bundled_notice_and_current_version(self):
        notes = [("99.0.0", "- 미래"), (VERSION, "- 지금 노트"), ("1.0", "- 옛날")]
        win, nw = self.open(notes)
        self.assertIn("보석", nw.notice.toPlainText())                # 받은 공지가 없으면 앱에 든 공지
        self.assertEqual(nw.picked, 1)
        self.assertEqual(nw.pick_btn.text(), f"v{VERSION} (지금 버전)  ▼")
        self.assertEqual(nw.note.toPlainText().strip(), "지금 노트")
        self.assertNotIn("미래", nw.note.toPlainText())                # 다른 버전은 같이 보이지 않음
        self.assertEqual(nw.versions(), ["v99.0.0", f"v{VERSION} (지금 버전)", "v1.0"])
        nw.pick(2)
        self.assertEqual(nw.note.toPlainText().strip(), "옛날")
        self.assertEqual(nw.pick_btn.text(), "v1.0  ▼")
        self.shot(nw, "notice_window")

    def test_server_notice_and_live_update(self):
        net_notice.save_cache(self.dir, {"text": "- 서버에서 온 공지", "updated_at": ""})
        win, nw = self.open()
        self.assertEqual(nw.notice.toPlainText().strip(), "서버에서 온 공지")
        net_notice.save_cache(self.dir, {"text": "- 새 공지", "updated_at": ""})
        pet_sync.find(win.ctl).notice_changed.emit()                 # 받은 공지가 바뀌면 열린 창도 바로
        APP.processEvents()
        self.assertEqual(nw.notice.toPlainText().strip(), "새 공지")

    def test_no_notes(self):
        win, nw = self.open([])
        self.assertFalse(nw.pick_btn.isEnabled())
        self.assertEqual(nw.note.toPlainText(), I.NO_NOTES)

    def test_repo_notes_default_to_current_version(self):
        win = self.make_window()
        win.open_notice()
        APP.processEvents()
        nw = win.notice_win
        self.assertTrue(nw.pick_btn.text().startswith(f"v{VERSION} (지금 버전)"))
        self.assertGreater(len(nw.versions()), 1)


class AdminNoticeTest(AdminUICase):
    def open_notice(self, role="admin"):
        win, aw = self.open_admin(role)
        self.tab(aw, W.NOTICE)
        return win, aw

    def edit(self, aw):
        return aw.findChildren(QPlainTextEdit)[0]

    def test_tab_shows_server_notice(self):
        win, aw = self.open_notice()
        self.assertEqual(W.ADMIN_TABS[W.NOTICE], "공지")
        t = texts(aw)
        self.assertIn(A.NOTICE_HEAD, t)
        self.assertIn(A.NOTICE_PREVIEW, t)
        self.assertIn(A.notice_count("- 서버 공지", net_notice.NOTICE_MAX), t)
        self.assertEqual(self.edit(aw).toPlainText(), "- 서버 공지")
        self.assertFalse(buttons(aw, A.NOTICE_REVERT)[0].isEnabled())
        self.shot(aw, "admin_notice")

    def test_apply(self):
        win, aw = self.open_notice()
        self.edit(aw).setPlainText("- 보석은 클릭으로\n")
        self.assertEqual(aw.notice_draft, "- 보석은 클릭으로\n")
        self.assertTrue(buttons(aw, A.NOTICE_REVERT)[0].isEnabled())
        before = self.cloud.policy_version
        with mock.patch.object(W.AdminWindow, "confirm", return_value=True), \
                mock.patch.object(pet_sync, "ensure") as ensure:
            buttons(aw, A.APPLY_TEXT)[0].click()
            self.idle()
        self.assertEqual(self.calls("admin_set_notice"), [{"p_text": "- 보석은 클릭으로"}])     # 끝의 줄바꿈은 지우고 보냄
        self.assertEqual(self.cloud.notice["text"], "- 보석은 클릭으로")
        self.assertEqual(self.cloud.policy_version, before + 1)
        self.assertIn(A.NOTICE_DONE, texts(aw))
        self.assertIsNone(aw.notice_draft)
        self.assertEqual(self.edit(aw).toPlainText(), "- 보석은 클릭으로")
        ensure.return_value.check_now.assert_called_once()           # 이 컴퓨터도 바로 받음

    def test_cancel_and_same_send_nothing(self):
        win, aw = self.open_notice()
        self.edit(aw).setPlainText("- 다른 글")
        with mock.patch.object(W.AdminWindow, "confirm", return_value=False):
            buttons(aw, A.APPLY_TEXT)[0].click()
            self.idle()
        self.edit(aw).setPlainText("- 서버 공지\n\n")                 # 끝의 빈 줄만 다름
        buttons(aw, A.APPLY_TEXT)[0].click()
        self.idle()
        self.assertEqual(self.calls("admin_set_notice"), [])
        self.assertIn(A.NOTICE_SAME, texts(aw))

    def test_too_long_disables_apply(self):
        win, aw = self.open_notice()
        self.edit(aw).setPlainText("가" * (net_notice.NOTICE_MAX + 3))
        self.assertFalse(buttons(aw, A.APPLY_TEXT)[0].isEnabled())
        self.assertIn(A.notice_problem("가" * (net_notice.NOTICE_MAX + 3), net_notice.NOTICE_MAX), texts(aw))
        buttons(aw, A.NOTICE_REVERT)[0].click()
        APP.processEvents()
        self.assertEqual(self.edit(aw).toPlainText(), "- 서버 공지")
        self.assertTrue(buttons(aw, A.APPLY_TEXT)[0].isEnabled())

    def test_old_server_message(self):
        self.cloud.drop_notice()
        win, aw = self.open_notice()
        self.assertIn(N.ADMIN_MESSAGES["notice_missing"], texts(aw))
        self.assertEqual(aw.findChildren(QPlainTextEdit), [])

    def test_view_texts(self):
        self.assertEqual(A.notice_count("가" * 1234, 4000), "1,234 / 4,000자")
        self.assertIsNone(A.notice_problem("가" * 4000, 4000))
        self.assertIn("1자를 줄여", A.notice_problem("가" * 4001, 4000))
        self.assertFalse(A.notice_changed("- a\r\n\n ", "- a"))
        self.assertTrue(A.notice_changed("- b", "- a"))
        self.assertEqual(A.notice_updated({"updated_at": ""}), "")


if __name__ == "__main__":
    unittest.main()
