"""닉네임 규칙 테스트 (#21 12자 제한, #22 바꿀 때 보석 10개).
- 글자 수 규칙(net/account.py)과 가짜 서버(online_fake.FakeCloud, 서버 트리거 흉내)의 같은 규칙, 오류 이름 -> 한국어
- 화면 글(view/online.py), 보석 빼기(Game.pay_gems)
- Controller.change_nickname: 서버에서 바뀐 뒤에만 보석을 뺌, 실패하면 그대로, 같이 치기 중이면 막음, 처음 닉네임은 무료
- 계정 창(offscreen): [닉네임 바꾸기] 켜짐/꺼짐, 편집기(글자 수·보석 값·확인 상자), 처음 닉네임 칸의 12자 제한
가짜 서버와 임시 저장 폴더만 씁니다. SSALMEOK_SHOTS 에 폴더를 주면 계정 창 그림을 저장합니다."""
import unittest

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from online_fake import KEY, FakeCloud
from test_online_service import OnlineCase, farm_with
from test_online_ui import OnlineUICase, buttons, texts
from test_window import APP

from ssalmeok.core.balance.account import NICK_GEMS  # noqa: E402
from ssalmeok.core.farm import new_farm  # noqa: E402
from ssalmeok.core.game import Game  # noqa: E402
from ssalmeok.net.account import Account, AccountError, check_nickname, nickname_problem  # noqa: E402
from ssalmeok.net.client import Client  # noqa: E402
from ssalmeok.view import online as V  # noqa: E402


class _Auth:
    def __init__(self, uid):
        self.user_id = uid

    def access_token(self, force=False):
        return f"acc-{self.user_id}"


class RuleTest(unittest.TestCase):
    def test_twelve_characters(self):
        self.assertEqual(NICK_GEMS, 10)
        for ok in ("가" * 12, "a" * 12, "쌀먹ab12가나다라마바", " " + "가" * 12 + " "):
            self.assertEqual(check_nickname(ok), ok.strip())
        for bad in ("가" * 13, "a" * 13, "쌀먹ab12가나다라마바사"):
            with self.assertRaises(AccountError) as cm:
                check_nickname(bad)
            self.assertEqual(cm.exception.code, "nickname_invalid")
            self.assertEqual(str(cm.exception), f"닉네임은 12자까지예요 (지금 {len(bad)}자).")
        self.assertEqual(nickname_problem("a"), "닉네임은 2자 이상으로 정해 주세요.")
        self.assertEqual(nickname_problem("ab\x00"), "닉네임에 쓸 수 없는 글자가 있어요.")


class ServerRuleTest(unittest.TestCase):
    """가짜 서버도 서버 트리거와 같은 규칙: 앱 검사를 건너뛰고 보내도 막고, 오류 이름은 한국어로"""

    def setUp(self):
        self.cloud = FakeCloud()
        self.addCleanup(self.cloud.close)
        self.cloud.add_user("u1", "쌀먹왕")
        self.cloud.add_user("u2", "남의이름")
        self.cloud.add_user("new")
        self.client = Client(self.cloud.srv.url, KEY, token=_Auth("u1").access_token, sleep=lambda s: None)
        self.acc = Account(self.client, _Auth("u1"))

    def raw_patch(self, nick):
        try:
            self.client.update("profiles", {"nickname": nick}, {"user_id": "eq.u1"})
        except Exception as e:      # noqa: BLE001 (오류 이름을 봄)
            return e
        return None

    def test_server_rejects_long(self):
        e = self.raw_patch("가" * 13)                      # 앱 검사를 건너뛰고 보냄
        self.assertTrue(e.matches("nickname_invalid"))
        self.assertEqual(str(e), "닉네임은 2~12자로 정해 주세요.")
        self.assertEqual(self.cloud.users["u1"]["profile"]["nickname"], "쌀먹왕")
        self.assertIsNone(self.raw_patch(" " + "가" * 12 + " "))     # 앞뒤 공백은 서버가 자름
        self.assertEqual(self.cloud.users["u1"]["profile"]["nickname"], "가" * 12)
        new = Client(self.cloud.srv.url, KEY, token=_Auth("new").access_token, sleep=lambda s: None)
        with self.assertRaises(Exception) as cm:
            new.rpc("create_profile", {"nickname": "a" * 13})
        self.assertTrue(cm.exception.matches("nickname_invalid"))

    def test_update_profile_errors(self):
        with self.assertRaises(AccountError) as cm:
            self.acc.update_profile(nickname="남의이름")
        self.assertEqual((cm.exception.code, str(cm.exception)), ("nickname_taken", "이미 다른 사람이 쓰는 닉네임이에요."))
        self.assertEqual(self.acc.update_profile(nickname="쌀먹킹")["nickname"], "쌀먹킹")
        self.assertIn("쌀먹킹", self.cloud.taken)
        self.assertNotIn("쌀먹왕", self.cloud.taken)                 # 예전 이름은 다른 사람이 쓸 수 있음
        self.assertEqual(self.acc.update_profile(nickname="쌀먹KING".lower())["nickname"], "쌀먹king")
        self.cloud.users["u1"]["profile"] = None                     # 고칠 줄이 없으면 바뀐 것이 아님
        with self.assertRaises(AccountError) as cm:
            self.acc.update_profile(nickname="새이름")
        self.assertEqual(cm.exception.code, "no_profile")


class ViewTest(unittest.TestCase):
    def test_texts(self):
        self.assertEqual(V.NICK_PLACEHOLDER, "닉네임 (2~12자)")
        self.assertEqual(V.nick_count_text(" 쌀먹 "), "2/12자")
        self.assertEqual(V.nick_cost_text(1234), "보석 10개가 들어요 · 가진 보석 1,234개")
        self.assertEqual(V.nick_gems_short(10), "")
        self.assertEqual(V.nick_gems_short(3), "보석이 10개 있어야 닉네임을 바꿀 수 있어요 (지금 3개).")
        self.assertEqual(V.nick_confirm_text(" 새이름 "), "보석 10개를 써서 닉네임을 '새이름'(으)로 바꿀까요?")
        self.assertEqual(V.NICK_CHANGED, "닉네임을 바꿨어요. 보석 10개를 썼어요.")

    def test_problem(self):
        self.assertIsNone(V.nick_problem("  "))                     # 빈 칸: 글 없이 막음
        self.assertEqual(V.nick_problem("새이름"), "")                # 처음 정하기: 보석을 보지 않음
        self.assertEqual(V.nick_problem("가" * 13), "닉네임은 12자까지예요 (지금 13자).")
        self.assertEqual(V.nick_problem("쌀먹왕 ", "쌀먹왕", 50), V.NICK_SAME)
        self.assertEqual(V.nick_problem("새이름", "쌀먹왕", 9), V.nick_gems_short(9))
        self.assertEqual(V.nick_problem("새이름", "쌀먹왕", 10), "")
        self.assertEqual(V.nick_problem("가" * 13, "쌀먹왕", 0), "닉네임은 12자까지예요 (지금 13자).")   # 글이 먼저


class PayGemsTest(unittest.TestCase):
    def test_pay(self):
        g = Game(new_farm())
        g.gems = 25
        self.assertEqual(g.pay_gems(10), 10)
        self.assertEqual(g.gems, 15)
        for bad in (0, -3, True, 1.5, None):
            self.assertEqual(g.pay_gems(bad), 0)
        g.gems = 4
        self.assertEqual(g.pay_gems(10), 4)                          # 가진 만큼만, 0 아래로 내리지 않음
        self.assertEqual(g.gems, 0)
        self.assertNotIn("dev", g.farm)


class ChangeNicknameTest(OnlineCase):
    def start(self, gems=25):
        self.cloud.add_user("u1", "쌀먹왕")
        self.cloud.add_user("u2", "남의이름")
        farm = farm_with(5, 10)
        farm["gems"] = gems
        svc = self.make(total=10, farm=farm, token="ref-u1")
        svc.start()
        self.idle()
        self.assertEqual(svc.nickname, "쌀먹왕")
        self.kinds.clear()
        return svc

    def profile_patches(self):
        return [r for r in self.cloud.srv.requests if r.method == "PATCH" and r.path == "/rest/v1/profiles"]

    def test_success_pays_after_server(self):
        svc = self.start(25)
        got = []
        self.assertEqual(self.ctl.change_nickname(" 새이름 ", got.append), "sent")
        self.assertEqual(self.ctl.game.gems, 25)                     # 서버 답을 받기 전에는 빼지 않음
        self.idle()
        self.assertEqual(got, [""])
        self.assertEqual(svc.nickname, "새이름")
        self.assertEqual(self.ctl.game.gems, 15)
        self.assertEqual(svc.notice, V.NICK_CHANGED)
        self.assertIn(frozenset({"money"}), self.kinds)
        self.assertFalse(self.ctl.unsaved)                           # 바로 저장함
        self.assertEqual(self.read_save()["farm"]["gems"], 15)
        self.assertNotIn("dev", self.ctl.game.farm)                  # 순위에서 빠지는 표시를 남기지 않음

    def test_failure_keeps_gems(self):
        svc = self.start(25)
        got = []
        self.assertEqual(self.ctl.change_nickname("남의이름", got.append), "sent")
        self.idle()
        self.assertEqual(got, ["이미 다른 사람이 쓰는 닉네임이에요."])
        self.assertEqual(self.ctl.game.gems, 25)
        self.assertEqual(svc.nickname, "쌀먹왕")
        self.assertEqual(self.ctl.change_nickname("가" * 13, got.append), "sent")      # 앱 검사에서 막힘 (보내지 않음)
        self.idle()
        self.assertEqual(got[-1], "닉네임은 12자까지예요 (지금 13자).")
        self.assertEqual(self.ctl.game.gems, 25)
        self.assertEqual(len(self.profile_patches()), 1)
        self.assertNotIn(frozenset({"money"}), self.kinds)

    def test_not_enough_or_same(self):
        self.start(9)
        self.assertEqual(self.ctl.change_nickname("새이름"), "gems")
        self.ctl.game.gems = 10
        self.assertEqual(self.ctl.change_nickname(" 쌀먹왕"), "same")
        self.idle()
        self.assertEqual(self.profile_patches(), [])
        self.assertEqual(self.ctl.game.gems, 10)

    def test_spent_meanwhile(self):
        """서버 답을 기다리는 동안 보석을 다른 데 썼으면 가진 만큼만 뺌 (0 아래로 내리지 않음)"""
        self.start(12)
        self.assertEqual(self.ctl.change_nickname("새이름"), "sent")
        self.ctl.game.gems = 3
        self.idle()
        self.assertEqual(self.ctl.game.gems, 0)

    def test_helper_blocked(self):
        svc = self.start(25)
        blocked = []
        self.ctl.blocked.connect(blocked.append)
        svc.helping, svc.other_name = True, "회사PC"
        try:
            self.assertEqual(self.ctl.change_nickname("새이름"), "blocked")
        finally:
            svc.helping = False
        self.assertEqual(blocked, [V.helper_block_text("회사PC")])
        self.idle()
        self.assertEqual(self.profile_patches(), [])
        self.assertEqual((svc.nickname, self.ctl.game.gems), ("쌀먹왕", 25))

    def test_first_nickname_free(self):
        farm = new_farm()
        farm["gems"] = 3
        svc = self.make(total=0, farm=farm)
        self.login("new")
        got = []
        svc.create_profile("가" * 13, got.append)
        self.idle()
        self.assertEqual(got, ["닉네임은 12자까지예요 (지금 13자)."])
        svc.create_profile("새 농부", got.append)
        self.idle()
        self.assertEqual((got[-1], svc.nickname), ("", "새 농부"))
        self.assertEqual(self.ctl.game.gems, 3)                      # 처음 정하기는 무료

    def test_logged_out(self):
        self.make(total=0)
        self.assertEqual(self.ctl.change_nickname("새이름"), "offline")


class AccountNickUITest(OnlineUICase):
    def open(self, gems):
        self.cloud.add_user("u1", "쌀먹왕", role="admin")
        self.cloud.add_user("u2", "남의이름")
        win = self.window()
        self.login_as("u1")
        self.set_gems(win, gems)
        win.open_account()
        self.idle()
        return win, win.account_win

    def set_gems(self, win, gems):
        win.ctl.game.gems = gems
        win.ctl.changed.emit(frozenset({"money"}))
        APP.processEvents()

    def test_button_states(self):
        win, acc = self.open(25)
        [b] = buttons(acc, "닉네임 바꾸기")
        self.assertTrue(b.isEnabled())
        self.assertEqual(b.toolTip(), "보석 10개로 닉네임을 바꿔요")
        self.assertIn("쌀먹왕", texts(acc))
        self.assertIn("권한: 관리자", texts(acc))
        self.assertIsNone(acc.nick_edit)                             # 칸은 누르기 전에는 없음
        self.assertFalse(any("보석이" in t for t in texts(acc)))
        self.shot(acc, "nick_card")
        self.set_gems(win, 7)
        [b] = buttons(acc, "닉네임 바꾸기")
        self.assertFalse(b.isEnabled())
        self.assertEqual(b.toolTip(), V.nick_gems_short(7))
        self.assertIn(V.nick_gems_short(7), texts(acc))              # 꺼진 까닭이 카드에도 보임
        self.shot(acc, "nick_card_no_gems")

    def test_editor_and_change(self):
        win, acc = self.open(25)
        buttons(acc, "닉네임 바꾸기")[0].click()
        APP.processEvents()
        self.assertEqual(acc.nick_edit.text(), "쌀먹왕")
        self.assertEqual(buttons(acc, "바꾸기"), [acc.nick_ok])
        self.assertFalse(acc.nick_ok.isEnabled())                             # 그대로면 못 누름 (말풍선만)
        self.assertEqual(acc.nick_ok.toolTip(), V.NICK_SAME)
        self.assertIn(V.nick_cost_text(25), texts(acc))
        self.assertIn("3/12자", texts(acc))
        self.assertTrue(buttons(acc, "취소"))
        self.shot(acc, "nick_editor")
        acc.nick_edit.setText("가" * 13)
        self.assertFalse(acc.nick_ok.isEnabled())
        self.assertIn("닉네임은 12자까지예요 (지금 13자).", texts(acc))
        self.assertIn("13/12자", texts(acc))
        self.shot(acc, "nick_editor_too_long")
        asked = []
        acc.confirm = lambda title, text, yes, *a, **k: asked.append(text) or False
        acc.nick_edit.setText("남의이름")
        self.assertTrue(acc.nick_ok.isEnabled())
        acc.nick_ok.click()                                                   # 확인 상자에서 취소: 아무것도 안 함
        self.idle()
        self.assertEqual(asked, ["보석 10개를 써서 닉네임을 '남의이름'(으)로 바꿀까요?"])
        self.assertEqual(self.cloud.users["u1"]["profile"]["nickname"], "쌀먹왕")
        acc.confirm = lambda *a, **k: True
        acc.nick_ok.click()                                                   # 겹치는 이름: 서버가 거절, 보석 그대로
        self.idle()
        self.assertIn("이미 다른 사람이 쓰는 닉네임이에요.", texts(acc))
        self.assertEqual(win.ctl.game.gems, 25)
        self.assertEqual(acc.nick_edit.text(), "남의이름")
        self.shot(acc, "nick_editor_taken")
        acc.nick_edit.setText("새이름")
        buttons(acc, "바꾸기")[0].click()
        self.idle()
        self.assertEqual(self.svc.nickname, "새이름")
        self.assertEqual(win.ctl.game.gems, 15)
        self.assertIsNone(acc.nick_edit)                             # 편집기가 닫힘
        self.assertIn(V.NICK_CHANGED, texts(acc))
        self.assertIn("새이름", texts(acc))
        self.shot(acc, "nick_changed")

    def test_editor_gems_drop(self):
        win, acc = self.open(10)
        buttons(acc, "닉네임 바꾸기")[0].click()
        acc.nick_edit.setText("새이름")
        self.assertEqual(buttons(acc, "바꾸기"), [acc.nick_ok])
        self.assertTrue(acc.nick_ok.isEnabled())
        self.set_gems(win, 9)                                        # 편집기를 연 채 보석이 줄면 바로 꺼짐 (다시 그리지 않음)
        self.assertFalse(acc.nick_ok.isEnabled())
        self.assertIn(V.nick_gems_short(9), texts(acc))
        self.assertEqual(acc.nick_edit.text(), "새이름")

    def test_first_nickname_limit(self):
        win = self.window()
        self.login_as("new")
        win.open_account()
        self.idle()
        acc = win.account_win                                       # 버튼은 창을 다시 그리면 새로 생기므로 늘 acc.nick_ok 로 봄
        self.assertEqual(buttons(acc, "시작하기"), [acc.nick_ok])
        self.assertFalse(acc.nick_ok.isEnabled())                          # 빈 칸
        self.assertTrue(any(V.NICK_FREE_NOTE in t for t in texts(acc)))
        acc.nick_edit.setText("가" * 13)
        self.assertFalse(acc.nick_ok.isEnabled())
        self.assertIn("닉네임은 12자까지예요 (지금 13자).", texts(acc))
        self.shot(acc, "nick_first_too_long")
        acc.nick_edit.setText("새 농부")
        self.assertTrue(acc.nick_ok.isEnabled())
        self.assertEqual(acc.nick_edit.placeholderText(), "닉네임 (2~12자)")


if __name__ == "__main__":
    unittest.main()
