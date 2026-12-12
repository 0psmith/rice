"""관리 창 '우편' 탭 (이슈 #69, ui/windows/admin.py, 글자 view/admin.py·view/mail.py, 가짜 서버 admin_fake.AdminCloud).
SSALMEOK_SHOTS=<폴더> 로 돌리면 탭 그림을 저장합니다 (검토용)."""
import os
import unittest
from unittest import mock

from test_admin import APP, AdminUICase
from test_online_ui import buttons, texts

from PySide6.QtGui import QFontDatabase  # noqa: E402
from PySide6.QtWidgets import QComboBox, QLineEdit, QPlainTextEdit, QScrollArea  # noqa: E402

from ssalmeok.core.animals import ANIMALS  # noqa: E402
from ssalmeok.ui.windows import admin as W  # noqa: E402
from ssalmeok.view import admin as A  # noqa: E402
from ssalmeok.view import mail as M  # noqa: E402

if os.environ.get("SSALMEOK_SHOTS"):        # 그림으로 볼 때만 한글 글꼴(맑은 고딕)을 등록
    for _name in ("malgun.ttf", "malgunbd.ttf"):
        _path = os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts", _name)
        if os.path.exists(_path):
            QFontDatabase.addApplicationFont(_path)


class AdminMailTest(AdminUICase):
    def shot(self, widget, name):
        """창 그림과 함께 스크롤 목록 전체(아래 물건·보낸 우편까지) 그림도"""
        super().shot(widget, name)
        sc = next((s for s in widget.findChildren(QScrollArea) if s.isVisible() and s.widget() is not None), None)
        if sc is not None:
            super().shot(sc.widget(), f"{name}_full")

    def open_mail(self):
        self.cloud.add_user("a", "에이")
        self.cloud.add_user("b", "비")
        win, aw = self.open_admin()
        self.tab(aw, W.MAIL)
        return win, aw

    def fill(self, aw, to="에이, 비", title="점검 보상"):
        aw.findChildren(QPlainTextEdit)[0].setPlainText(to)
        aw.findChildren(QLineEdit)[0].setText(title)
        APP.processEvents()

    def pick(self, aw, kind, id=None, n=1):
        """물건 고르기: 종류 -> (물건) -> 개수 -> [더하기]"""
        kinds = aw.findChildren(QComboBox)[0]
        kinds.setCurrentIndex(M.PICK_KINDS.index(kind))
        APP.processEvents()
        what = aw.findChildren(QComboBox)[1]
        if id is not None:
            what.setCurrentIndex(what.findData(id))
        aw.mail_draft["pick_n"] = n
        buttons(aw, A.MAIL_ITEM_ADD)[0].click()
        APP.processEvents()

    def test_tab_and_validation(self):
        win, aw = self.open_mail()
        self.assertEqual(W.ADMIN_TABS[W.MAIL], "우편")
        t = texts(aw)
        for want in (A.MAIL_HEAD, A.MAIL_ALL, A.MAIL_TO, A.MAIL_TITLE, A.MAIL_BODY, A.MAIL_REWARD_HEAD, A.MAIL_ITEMS_HEAD,
                     A.MAIL_ITEMS_EMPTY, A.MAIL_EXPIRY, A.MAIL_SENT_HEAD, A.MAIL_SENT_EMPTY):
            self.assertIn(want, t)
        send = buttons(aw, A.MAIL_SEND)[0]
        self.assertFalse(send.isEnabled())                                 # 제목·받는 사람이 없음
        self.fill(aw)
        self.assertTrue(send.isEnabled())
        self.assertTrue(any(x.startswith("닉네임 2명 · '점검 보상' · 보상 없음 (글만)") for x in texts(aw)), texts(aw))

    def test_items_add_remove_and_send(self):
        win, aw = self.open_mail()
        self.fill(aw)
        aid = ANIMALS[1]["id"]
        self.pick(aw, "animal", aid, 2)
        self.pick(aw, "animal", aid, 1)                                    # 같은 것이면 개수를 더함
        self.pick(aw, "basket", n=3)
        self.pick(aw, "skin", "green")
        self.assertEqual(aw.mail_draft["items"], [{"kind": "animal", "id": aid, "n": 3}, {"kind": "basket", "id": "", "n": 3},
                                                  {"kind": "skin", "id": "green", "n": 1}])
        t = texts(aw)
        self.assertIn(M.item_text({"kind": "animal", "id": aid, "n": 3}), t)
        self.assertIn("바구니 확장 +300칸", t)
        self.assertNotIn("lboost", M.PICK_KINDS)                            # 레벨 부스터는 더 보내지 않음 (이슈 #215)
        self.assertEqual(M.item_choices("lboost"), [])
        self.assertEqual(len(buttons(aw, A.MAIL_ITEM_REMOVE)), 3)
        buttons(aw, A.MAIL_ITEM_REMOVE)[2].click()
        APP.processEvents()
        self.assertEqual(len(aw.mail_draft["items"]), 2)
        aw.findChildren(QLineEdit)[0].setText("점검 보상")                   # 다시 그려도 쓰던 값 그대로
        self.shot(aw, "admin_mail")
        with mock.patch.object(W.AdminWindow, "confirm", return_value=True) as confirm:
            buttons(aw, A.MAIL_SEND)[0].click()
            self.idle()
            APP.processEvents()
            self.idle()
        self.assertIn("2명", confirm.call_args[0][1])
        self.assertIn("바구니 확장 +300칸", confirm.call_args[0][1])
        self.assertEqual(self.calls("admin_mail_recipients")[-1], {"p_nicknames": ["에이", "비"], "p_all": False})
        sent = self.calls("admin_send_mail")
        self.assertEqual(len(sent), 1)
        aw_items = [{"kind": "animal", "id": aid, "n": 3}, {"kind": "basket", "id": "", "n": 3}]
        self.assertEqual(sent[0]["p_items"], aw_items)
        self.assertEqual(len(self.cloud.ops_box), 2)
        self.assertIn(A.mail_sent_text({"recipients": 2}), texts(aw))
        self.assertEqual(aw.mail_draft["items"], [])                        # 보낸 뒤 칸을 비움
        self.assertIn("점검 보상", texts(aw))                                 # 최근 보낸 우편 목록
        self.assertTrue(any(A.mail_reward(0, 0, aw_items) in x for x in texts(aw)))
        self.shot(aw, "admin_mail_sent")

    def test_unknown_nickname_sends_nothing(self):
        win, aw = self.open_mail()
        self.fill(aw, to="에이, 없는사람")
        with mock.patch.object(W.AdminWindow, "confirm", return_value=True) as confirm:
            buttons(aw, A.MAIL_SEND)[0].click()
            self.idle()
            APP.processEvents()
        confirm.assert_not_called()
        self.assertIn(A.mail_missing(["없는사람"]), texts(aw))
        self.assertEqual(self.calls("admin_send_mail"), [])

    def test_to_all_and_cancel(self):
        win, aw = self.open_mail()
        aw.set_mail_all(True)
        self.idle()
        aw.findChildren(QLineEdit)[0].setText("전체 안내")
        APP.processEvents()
        with mock.patch.object(W.AdminWindow, "confirm", return_value=False) as confirm:
            buttons(aw, A.MAIL_SEND)[0].click()
            self.idle()
            APP.processEvents()
        self.assertIn("지금 있는 모든 계정 3명", confirm.call_args[0][1])
        self.assertEqual(self.calls("admin_send_mail"), [])                 # 취소하면 보내지 않음

    def test_full_items_disables_add(self):
        win, aw = self.open_mail()
        aw.mail_draft["items"] = [{"kind": "animal", "id": f"a{i}", "n": 1} for i in range(20)]
        aw.refresh()
        APP.processEvents()
        self.assertFalse(buttons(aw, A.MAIL_ITEM_ADD)[0].isEnabled())


if __name__ == "__main__":
    unittest.main()
