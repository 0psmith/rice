"""온라인 화면 테스트 (offscreen): 계정 창의 상태별 모습(로그인 전 / 로그인 중 / 닉네임 정하기 / 로그인 뒤 로그인 방법 1개·2개),
계정 합치기 화면, 같이 치기(주 기기·같이 치는 기기) 모습, 동기화 고르기 상자, 순위 창(누적·기간 순위)·마이페이지 친구 탭, 권한 창, 권한별 우클릭 메뉴, 상단 바 동기화 표시, 설정 창의 온라인 줄.
가짜 서버(online_fake.FakeCloud)와 임시 저장 폴더만 씁니다.
환경 변수 SSALMEOK_SHOTS 에 폴더를 주면 창 그림을 그 폴더에 저장합니다 (검토용, 예: .ai/online_ui)."""
import datetime
import os
import time
import unittest
from unittest import mock

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from online_fake import FakeCloud, browser_return
from test_online_service import FakeAsker, farm_with, server_row
from test_window import APP, WindowCase

from PySide6.QtWidgets import QFrame, QLabel, QPushButton  # noqa: E402
from ssalmeok.ui.widgets.dialog import AppDialog  # noqa: E402

from ssalmeok.net import config  # noqa: E402
from ssalmeok.net import sync as S  # noqa: E402
from ssalmeok.storage import save as store  # noqa: E402
from ssalmeok.ui.controller import KINDS  # noqa: E402
from ssalmeok.ui.theme.consts import MYPAGE_TABS  # noqa: E402
from ssalmeok.ui.windows.account import AccountWindow  # noqa: E402
from ssalmeok.ui.widgets.common import ClickCard  # noqa: E402
from ssalmeok.ui.windows.sync_choice import ConflictDialog, HelperBlockedDialog  # noqa: E402
from ssalmeok.view import online as V  # noqa: E402

SHOTS = os.environ.get("SSALMEOK_SHOTS")
if SHOTS:                                   # 그림으로 볼 때만: offscreen 에는 한글 글꼴이 없어 기본 글꼴(맑은 고딕)을 직접 등록
    from PySide6.QtGui import QFontDatabase
    for _path in (os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts", "malgun.ttf"),
                  os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts", "malgunbd.ttf")):
        if os.path.exists(_path):
            QFontDatabase.addApplicationFont(_path)


def texts(widget):
    """창 안의 글자와 버튼 글자 (보이는 것만)"""
    out = []
    for w in widget.findChildren(QLabel) + widget.findChildren(QPushButton):
        if w.isVisibleTo(widget) and w.text():
            out.append(w.text())
    return out


def buttons(widget, text):
    return [b for b in widget.findChildren(QPushButton) if b.text() == text and b.isVisibleTo(widget)]


class OnlineUICase(WindowCase):
    def setUp(self):
        super().setUp()
        self.cloud = FakeCloud()
        self.addCleanup(self.cloud.close)
        for p in (mock.patch.dict(os.environ, {config.URL_ENV: self.cloud.url, config.KEY_ENV: "sb_publishable_test"}),
                  # 서버 펫 받기는 이 테스트 대상이 아님. 끝난 창의 스레드가 나중에 동물 목록(전역)을 바꾸지 않게 켜지 않음
                  mock.patch("ssalmeok.ui.main_window.MainWindow.start_pet_sync")):
            p.start()
            self.addCleanup(p.stop)

    def window(self):
        win = self.make_window()
        self.svc = win.online
        self.svc.asker = FakeAsker()
        self.svc.wait_idle(5)
        self.svc.ports = None
        return win

    def idle(self):
        self.assertTrue(self.svc.wait_idle(10))
        APP.processEvents()

    def login_as(self, uid):
        """브라우저 없이 로그인한 상태로 (가짜 서버의 refresh 로 세션을 받음)"""
        svc = self.svc
        svc.auth.refresh(f"ref-{uid}")
        svc._got_profile(svc.account.my_profile())
        self.idle()

    def shot(self, widget, name):
        APP.processEvents()
        if SHOTS:
            os.makedirs(SHOTS, exist_ok=True)
            widget.grab().save(os.path.join(SHOTS, f"{name}.png"))

    def wait_pending(self):
        end = time.monotonic() + 5
        while self.svc._pending is None and time.monotonic() < end:
            APP.processEvents()
            time.sleep(0.005)
        self.assertIsNotNone(self.svc._pending)
        return self.svc._pending


class AccountWindowTest(OnlineUICase):
    def test_kinds(self):
        self.assertIn("online", KINDS)

    def test_logged_out(self):
        win = self.window()
        self.assertFalse(win.topbar.sync_dot.isVisibleTo(win))       # 로그인하지 않았으면 표시 없음
        win.open_account()
        acc = win.account_win
        t = texts(acc)
        for p in config.PROVIDERS:
            self.assertIn(f"{V.provider_name(p)}로 로그인", t)
        self.assertEqual(len(buttons(acc, "로그인")), len(config.PROVIDERS))
        self.assertIn(V.PRIVACY_NOTE, t)
        self.assertTrue(any("키를 누른 횟수" in x for x in t))
        self.shot(acc, "account_logged_out")
        win.open_settings()                                          # 설정 창 일반 탭 맨 위의 계정 구역 (이슈 #208)
        self.assertTrue(buttons(win.settings_win, "계정"))
        self.shot(win.settings_win, "settings_account_section")

    def test_login_waiting_and_cancel(self):
        win = self.window()
        opened = []
        self.svc.open_url = opened.append
        win.open_account()
        buttons(win.account_win, "로그인")[0].click()
        self.wait_pending()
        APP.processEvents()
        acc = win.account_win
        self.assertTrue(any("브라우저에서 Google 로그인" in x for x in texts(acc)))
        self.assertEqual(len(opened), 1)
        self.shot(acc, "account_waiting")
        buttons(acc, "브라우저 다시 열기")[0].click()
        self.assertEqual(len(opened), 2)
        buttons(acc, "취소")[0].click()
        self.idle()
        self.assertIsNone(self.svc.login_kind)
        self.assertTrue(buttons(acc, "로그인"))

    def test_first_login_nickname(self):
        win = self.window()
        self.login_as("new")
        win.open_account()
        acc = win.account_win
        self.assertTrue(buttons(acc, "시작하기"))
        self.assertTrue(buttons(acc, "빈 계정 지우기"))
        self.assertFalse(win.topbar.sync_dot.isVisibleTo(win) and self.svc.status == V.SYNCED)
        self.cloud.taken.add("겹침")
        acc.nick_edit.setText("겹침")
        buttons(acc, "시작하기")[0].click()
        self.idle()
        self.assertIn("이미 다른 사람이 쓰는 닉네임이에요.", texts(acc))   # 칸 아래에 바로 보임
        self.assertEqual(acc.nick_edit.text(), "겹침")                   # 쓰던 글은 그대로
        self.shot(acc, "account_first_login")
        acc.nick_edit.setText("새 농부")
        buttons(acc, "시작하기")[0].click()
        self.idle()
        self.assertEqual(self.svc.nickname, "새 농부")
        self.assertIn("새 농부", texts(acc))
        self.assertTrue(buttons(acc, "닉네임 바꾸기"))

    def test_first_login_opens_nickname(self):
        """닉네임이 없는 계정으로 로그인하면 계정 창이 저절로 열려 닉네임부터 정함 (같은 로그인에서 한 번만)"""
        win = self.window()
        self.assertIsNone(win.account_win)
        self.login_as("new")
        self.idle()
        acc = win.account_win
        self.assertIsNotNone(acc)
        self.assertTrue(acc.isVisible())
        self.assertTrue(buttons(acc, "시작하기"))
        acc.close()
        self.svc.changed()                          # 다른 바뀜이 와도 닫은 창을 또 열지 않음
        self.idle()
        self.assertFalse(acc.isVisible())
        acc.nick_edit.setText("새 농부")
        buttons(acc, "시작하기")[0].click()
        self.idle()
        self.assertFalse(win._nick_asked)            # 닉네임을 정하면 표시가 풀림

    def test_named_login_does_not_open_account(self):
        self.cloud.add_user("u1", "쌀먹왕", providers=("google",))
        win = self.window()
        self.login_as("u1")
        self.idle()
        self.assertTrue(win.account_win is None or not win.account_win.isVisible())

    def test_unlink_only_with_two_methods(self):
        self.cloud.add_user("u1", "쌀먹왕", providers=("google",))
        win = self.window()
        self.login_as("u1")
        win.open_account()
        self.idle()
        acc = win.account_win
        [cut] = buttons(acc, "연결 끊기")
        self.assertFalse(cut.isEnabled())                                # 하나뿐이면 끊을 수 없음
        self.assertEqual(cut.toolTip(), "로그인 방법이 하나뿐이라 끊을 수 없어요")
        self.assertEqual(len(buttons(acc, "연결하기")), len(config.PROVIDERS) - 1)
        self.assertIn(V.status_text(V.SYNCED), texts(acc))
        self.shot(acc, "account_logged_in_one_method")
        self.cloud.users["u1"]["providers"].append("kakao")
        self.svc.refresh_user()
        self.idle()
        cuts = buttons(acc, "연결 끊기")
        self.assertEqual(len(cuts), 2)
        self.assertTrue(all(b.isEnabled() for b in cuts))
        self.shot(acc, "account_logged_in_two_methods")

    def test_identity_taken_offers_merge_and_merge_flow(self):
        self.cloud.add_user("u1", "주계정", providers=("google",), save=server_row("u1", 10, farm_with(1, 10)))
        self.cloud.add_user("u2", "부계정", providers=("kakao",), save=server_row("u2", 700, farm_with(5, 700)))
        win = self.window()
        win.ctl.game.total = 10
        win.ctl.game.farm.update(farm_with(1, 10))
        self.svc.asker.conflict_choice = S.SERVER
        self.login_as("u1")
        win.open_account()
        self.idle()
        acc = win.account_win
        self.svc.identity_taken = "kakao"
        self.svc.changed()
        APP.processEvents()
        [merge] = buttons(acc, "계정 합치기")
        merge.click()
        browser_return(self.wait_pending(), "code=code-u2")
        self.idle()
        self.assertTrue(buttons(acc, "합칠 계정 기록 남기기"))
        self.assertTrue(any("'부계정' 계정을" in x for x in texts(acc)))
        self.shot(acc, "account_merge_choose")
        with mock.patch.object(AccountWindow, "confirm", return_value=True):
            buttons(acc, "이 계정 기록 남기기")[0].click()
        self.idle()
        self.assertEqual(self.cloud.merged, [("u1", "u2", "primary")])
        self.assertTrue(buttons(acc, "카카오 연결하기"))
        self.shot(acc, "account_merge_done")

    def test_delete_needs_two_confirms(self):
        self.cloud.add_user("u1", "쌀먹왕")
        win = self.window()
        self.login_as("u1")
        win.open_account()
        acc = win.account_win
        with mock.patch.object(AccountWindow, "confirm", side_effect=[True, False]):
            buttons(acc, "계정 삭제...")[0].click()
        self.idle()
        self.assertIn("u1", self.cloud.users)
        with mock.patch.object(AccountWindow, "confirm", side_effect=[True, True]):
            buttons(acc, "계정 삭제...")[0].click()
        self.idle()
        self.assertNotIn("u1", self.cloud.users)
        self.assertFalse(self.svc.logged_in)
        self.assertTrue(any("이 컴퓨터의 기록은 그대로" in x for x in texts(acc)))


class TopBarAndMenuTest(OnlineUICase):
    @staticmethod
    def menu_texts(win):
        """우클릭 메뉴 글자 (메뉴 > 안의 글자도 같이)"""
        out = []
        for a in win.build_menu().actions():
            out.append(a.text())
            if a.text() == "메뉴":
                out += [b.text() for b in a.menu().actions()]
        return out

    def test_sync_dot(self):
        self.cloud.add_user("u1", "쌀먹왕")
        win = self.window()
        w = win.width()
        self.login_as("u1")
        dot = win.topbar.sync_dot
        self.assertTrue(dot.isVisibleTo(win))
        self.assertIn("쌀먹왕", dot.toolTip())
        self.assertEqual(win.width(), w)                              # 1008px 그대로
        self.svc.status = V.CONFLICT
        self.svc.changed()
        self.assertIn("골라 주세요", dot.toolTip())
        self.shot(win, "main_with_sync_dot")
        dot.click_action()                                            # 누르면 계정 창
        self.assertTrue(win.account_win.isVisible())

    def test_outdated_server_record(self):
        """다른 기기의 더 새 버전이 쓴 기록: 상자 없이 상태만, 계정 창에 안내와 [업데이트 확인]"""
        row = dict(server_row("u1", 900, farm_with(80, 900)), app_version="99.0")
        self.cloud.add_user("u1", "쌀먹왕", save=row)
        win = self.window()
        self.login_as("u1")
        self.assertEqual(self.svc.status, V.OUTDATED)
        self.assertEqual((self.svc.asker.conflicts, self.svc.asker.blocked), ([], []))
        dot = win.topbar.sync_dot
        self.assertIn("v99.0", dot.toolTip())
        self.assertIn("업데이트", dot.toolTip())
        self.assertIn("v99.0", V.account_line(self.svc.view_state()))
        win.open_account()
        self.idle()
        acc = win.account_win
        shown = texts(acc)
        self.assertIn(V.status_text(V.OUTDATED, "", "99.0"), shown)
        self.assertIn(V.outdated_text("99.0"), shown)
        self.assertIn("업데이트하면 다시 이어져요", V.outdated_text("99.0"))
        self.assertIn("지워지지 않게", V.outdated_text("99.0"))
        self.assertEqual(buttons(acc, "여기서 이어 하기") + buttons(acc, "기록 고르기"), [])
        self.shot(acc, "account_outdated")
        with mock.patch.object(win.updates, "check") as check:
            [upd] = buttons(acc, "업데이트 확인")
            upd.click()
        check.assert_called_once_with(True)                           # 설정 창의 '지금 확인'과 같은 길
        win.updates.status = "최신 버전이에요"
        win.updates.checked.emit(None, "", True)                      # 확인 결과가 오면 안내에 같이 보임
        APP.processEvents()
        self.assertTrue(any("최신 버전이에요" in t for t in texts(acc)))
        self.assertEqual(self.cloud.users["u1"]["save"]["app_version"], "99.0")
        self.assertEqual(self.cloud.srv.find("POST", "/rest/v1/saves"), [])

    def test_menu_by_role(self):
        self.cloud.add_user("u1", "쌀먹왕", role="user")
        win = self.window()
        t = self.menu_texts(win)
        self.assertIn("마이페이지", t)
        self.assertIn("순위", t)
        self.assertNotIn("권한", t)
        self.assertNotIn("콘텐츠 관리", t)
        self.login_as("u1")
        t = self.menu_texts(win)
        self.assertNotIn("권한", t)
        self.assertNotIn("콘텐츠 관리", t)
        win.open_roles()                                              # 주인이 아니면 열리지 않음
        self.assertIsNone(win.roles_win)
        self.svc.profile["role"] = "pet_admin"                        # 없앤 권한: 일반과 같음
        self.svc.changed()
        t = self.menu_texts(win)
        self.assertNotIn("권한", t)
        self.assertNotIn("콘텐츠 관리", t)
        self.svc.profile["role"] = "owner"
        self.svc.changed()
        t = self.menu_texts(win)
        self.assertIn("권한", t)
        self.assertIn("콘텐츠 관리", t)
        self.assertNotIn("펫 관리", t)                                # 펫은 콘텐츠 관리 창의 펫 탭에서
        win.ctl.set_switch("mini", True)                              # 미니 화면 메뉴도 같음
        APP.processEvents()
        self.assertIn("권한", self.menu_texts(win))

    def test_pet_sync_told_on_login_and_role(self):
        self.cloud.add_user("u1", "쌀먹왕")
        win = self.window()
        calls = []
        win.pet_sync = mock.Mock(check_now=lambda: calls.append(1))
        self.login_as("u1")
        n = len(calls)
        self.assertGreaterEqual(n, 1)
        self.svc.profile["role"] = "admin"
        self.svc.changed()
        self.assertEqual(len(calls), n + 1)


class DialogTest(OnlineUICase):
    def test_conflict_dialog(self):
        win = self.window()
        local = S.summary(500, farm_with(30, 500), time.time())
        server = S.summary(900, farm_with(80, 900, {"cat": 1}), "2026-12-04T03:00:00+00:00")
        dlg = ConflictDialog(win, local, server, self.dir)
        dlg.show()
        t = texts(dlg)
        self.assertIn("이 컴퓨터 기록", t)
        self.assertIn("서버 기록", t)
        self.assertIn("500회", t)
        self.assertIn("900회", t)
        self.assertTrue(any("백업 파일" in x for x in t))
        self.shot(dlg, "dialog_conflict")
        dlg.by_value[S.SERVER].click()
        self.assertEqual(dlg.choice, S.SERVER)

    def test_helper_blocked_dialog(self):
        win = self.window()
        dlg = HelperBlockedDialog(win, V.helper_block_text("회사PC"))
        dlg.show()
        self.assertTrue(any("주 기기(회사PC)의 농장에 같이 치는 중" in x for x in texts(dlg)))
        self.shot(dlg, "dialog_helper_blocked")
        dlg.by_value[True].click()
        self.assertIs(dlg.choice, True)


class MultiDeviceUITest(OnlineUICase):
    """같은 계정으로 두 기기: 계정 창의 역할 표시, 상단 바 표시, 같이 치는 중 사기 막기"""

    def test_account_as_main(self):
        self.cloud.add_user("u1", "쌀먹왕", save=server_row("u1", 900, farm_with(80, 900), device="old"))
        win = self.window()
        self.login_as("u1")
        self.assertEqual(self.svc.status, V.SYNCED)
        with self.cloud.lock:                                         # 맥북이 같이 치는 중
            self.cloud.inbox["u1"] = {"mac": {"device_id": "mac", "device_name": "맥북", "presses": 40, "clicks": 0,
                                              "seq": 1, "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S+00:00",
                                                                                    time.gmtime())}}
        total = self.ctl_total(win)
        self.svc.absorb()
        self.idle()
        self.idle()
        self.assertEqual(self.svc.helpers, ["맥북"])
        self.assertEqual(self.ctl_total(win), total + 40)               # 맥북에서 친 40번이 이 농장에 더해짐
        self.assertEqual(self.cloud.users["u1"]["save"]["absorbed"]["mac"]["presses"], 40)
        st = self.svc.view_state()
        self.assertIn("이 컴퓨터가 주 기기예요 · 같이 치는 기기: 맥북", V.account_line(st))
        self.assertIn("같이 치는 기기: 맥북", win.topbar.sync_dot.toolTip())
        win.open_account()
        self.idle()
        acc = win.account_win
        self.assertIn("이 컴퓨터가 주 기기예요 · 같이 치는 기기: 맥북", texts(acc))
        self.shot(acc, "account_main")
        win.refresh_all()                                             # 창을 띄우지 않은 테스트: 그림용으로 직접 그림
        self.shot(win, "main_window_main")

    def test_account_as_helper(self):
        row = server_row("u1", 900, farm_with(80, 900), device="office", name="회사PC", updated=iso_now())
        self.cloud.add_user("u1", "쌀먹왕", save=row)
        win = self.window()
        self.login_as("u1")
        svc = self.svc
        self.assertTrue(svc.helping)
        self.assertEqual((svc.status, svc.other_name), (V.HELPER, "회사PC"))
        self.assertEqual((win.ctl.game.total, win.ctl.game.farm["coins"]), (900, 80))   # 주 기기 농장을 보여 줌
        dot = win.topbar.sync_dot
        self.assertEqual(dot.status, V.HELPER)
        self.assertIn("같이 치는 중", dot.toolTip())
        win.open_account()
        self.idle()
        acc = win.account_win
        shown = texts(acc)
        self.assertIn("같이 치기 중 · 주 기기: 회사PC", shown)
        [take] = buttons(acc, "여기를 주 기기로")
        self.shot(acc, "account_helper")
        win.refresh_all()
        self.shot(win, "main_window_helper")
        # 같이 치는 중에는 사기를 막고 안내 상자 (여기서는 [닫기])
        coins = win.ctl.game.farm["coins"]
        self.assertFalse(win.ctl.buy("level", win.ctl.game.farm["crops"][0]["id"]))
        APP.processEvents()
        self.assertEqual(len(svc.asker.blocked), 1)
        self.assertIn("회사PC", svc.asker.blocked[0])
        self.assertEqual(win.ctl.game.farm["coins"], coins)
        self.assertEqual(self.cloud.srv.find("PATCH", "/rest/v1/saves"), [])
        # [여기를 주 기기로]: 이 컴퓨터가 주 기기가 됨
        take.click()
        self.idle()
        self.idle()
        self.assertFalse(svc.helping)
        self.assertEqual(svc.status, V.SYNCED)
        self.assertEqual(self.cloud.users["u1"]["save"]["device_name"], svc.sync.device_name)

    @staticmethod
    def ctl_total(win):
        return win.ctl.game.total


def iso_now():
    from online_fake import iso
    return iso()


class SocialWindowTest(OnlineUICase):
    def setup_social(self):
        self.cloud.add_user("u1", "쌀먹왕")
        self.cloud.add_user("u2", "친구1")
        self.cloud.add_user("u3", "모르는사람")
        self.cloud.leaders = [
            {"rank": 1, "user_id": "u3", "nickname": "모르는사람", "level": 20, "total": 99999, "animal_count": 9},
            {"rank": 2, "user_id": "u2", "nickname": "친구1", "level": 12, "total": 12345, "animal_count": 5},
            {"rank": 3, "user_id": "u1", "nickname": "쌀먹왕", "level": 3, "total": 500, "animal_count": 1}]
        self.cloud.friend_rows = [
            {"id": 1, "user_id": "u2", "nickname": "친구1", "status": "accepted", "direction": "friend"},
            {"id": 2, "user_id": "u4", "nickname": "요청온사람", "status": "pending", "direction": "incoming"},
            {"id": 3, "user_id": "u5", "nickname": "요청한사람", "status": "pending", "direction": "outgoing"}]
        self.cloud.farms["u2"] = {"user_id": "u2", "nickname": "친구1", "level": 12, "total": 12345, "animal_count": 3,
                                  "animals": ["cat", "fox", "unknown_pet"], "skin": "green"}

    def test_needs_login(self):
        win = self.window()
        win.open_social()
        self.assertTrue(buttons(win.social_win, "계정 창 열기"))
        self.shot(win.social_win, "social_logged_out")
        buttons(win.social_win, "계정 창 열기")[0].click()
        self.assertTrue(win.account_win.isVisible())

    def test_ranks_friends_and_farm(self):
        self.setup_social()
        win = self.window()
        self.login_as("u1")
        win.open_social()
        self.idle()
        sw = win.social_win
        t = texts(sw)
        self.assertIn("모르는사람", t)
        self.assertIn("쌀먹왕 (나)", t)
        self.assertIn("Lv. 12", t)
        rows = [r for r in sw.findChildren(ClickCard) if r.isVisibleTo(sw)]
        self.assertEqual(len(rows), 3)
        self.assertEqual([r.property("me") for r in rows], [None, None, "true"])     # 내 줄 강조
        self.shot(sw, "social_ranks")
        rows[1].clicked.emit()                                     # 친구 줄을 누르면 농장 요약
        self.idle()
        t = texts(sw)
        self.assertIn("친구1님의 농장", t)
        self.assertIn("Lv. 12", t)
        self.assertIn(V.skin_name("green"), t)
        self.shot(sw, "social_farm")
        rows = [r for r in sw.findChildren(ClickCard) if r.isVisibleTo(sw)]
        self.assertEqual([r.property("sel") for r in rows], [None, "true", None])    # 농장을 보는 줄만 굵은 테두리 (이슈 #258)
        self.assertEqual(rows[2].property("me"), "true")
        self.assertTrue(rows[0].clickable)                         # 친구가 아니어도 전체 순위 1위라 눌림 (이슈 #286)
        rows[0].clicked.emit()                                     # 서버가 not_friend 로 거절(여기서는 농장을 넣지 않음): 안내만
        self.idle()
        self.assertEqual(sw.msg, V.TOP_FARM_REFUSED)
        self.assertIsNone(sw.farm)
        self.assertIsNone(sw.picked)
        self.assertEqual(sw.windowTitle(), "순위")                 # 친구 탭은 마이페이지로 (이슈 #158)
        self.assertFalse(getattr(sw, "tab_btns", None))
        self.assertFalse(buttons(sw, "친구 요청") or buttons(sw, "찾기"))
        self.assertTrue(buttons(sw, "친구"))                       # 순위의 전체 / 친구 고르기는 그대로
        # 친구 관리: 마이페이지 친구 탭
        win.open_mypage(MYPAGE_TABS.index("친구"))
        self.idle()
        mp = win.mypage_win
        ft = mp.friends_tab
        t = texts(mp)
        for name in ("친구1", "요청온사람", "요청한사람"):
            self.assertIn(name, t)
        self.assertTrue(buttons(mp, "수락"))
        self.assertTrue(buttons(mp, "거절"))
        self.assertTrue(buttons(mp, "취소"))
        buttons(mp, "농장 보기")[0].click()                       # 친구 농장 요약 (순위 창과 같은 카드)
        self.idle()
        self.assertIn("친구1님의 농장", texts(mp))
        ft.search_edit.setText("모르")
        buttons(mp, "찾기")[0].click()
        self.idle()
        self.assertTrue(buttons(mp, "친구 요청"))
        self.shot(mp, "social_friends")
        buttons(mp, "친구 요청")[0].click()
        self.idle()
        self.assertIn("친구 요청을 보냈어요.", texts(mp))
        self.assertEqual(self.cloud.srv.find("POST", "/rest/v1/rpc/send_friend_request")[0].json(), {"target": "u3"})

    def setup_top(self):
        """전체 순위 7줄: 1~5위와 6위는 친구가 아닌 사람(u3, u6~u10), 7위가 나. 1위(u3)·6위(u10)는 서버에 농장이 있음"""
        c = self.cloud
        c.add_user("u1", "쌀먹왕")
        names = {"u3": "일등", "u6": "이등", "u7": "삼등", "u8": "사등", "u9": "오등", "u10": "육등"}
        for uid, nick in names.items():
            c.add_user(uid, nick)
        c.leaders = [{"rank": i + 1, "user_id": uid, "nickname": nick, "level": 40 - i, "total": 9000 - i,
                      "animal_count": 1} for i, (uid, nick) in enumerate(names.items())]
        c.leaders.append({"rank": 7, "user_id": "u1", "nickname": "쌀먹왕", "level": 3, "total": 500, "animal_count": 1})
        for uid in ("u3", "u10"):
            c.farms[uid] = {"user_id": uid, "nickname": names[uid], "level": 40, "total": 9000, "animal_count": 1,
                            "animals": ["cat"], "skin": "green"}
            c.strangers.add(uid)

    def visible_rows(self, sw):
        return [r for r in sw.findChildren(ClickCard) if r.isVisibleTo(sw)]

    def test_top_ranks_farm(self):
        """전체 순위 1~5위 줄은 친구가 아니어도 눌러서 농장 카드, 6위 아래 친구 아닌 줄은 못 누름 (이슈 #286)"""
        self.setup_top()
        win = self.window()
        self.login_as("u1")
        win.open_social()
        self.idle()
        sw = win.social_win
        rows = self.visible_rows(sw)
        self.assertEqual([r.clickable for r in rows], [True] * 5 + [False, True])   # 1~5위, 6위(못 누름), 나
        rows[5].clicked.emit()                                     # 6위: 연결 안 됨
        self.idle()
        self.assertIsNone(sw.farm)
        self.assertEqual(self.cloud.srv.find("POST", "/rest/v1/rpc/friend_farm"), [])
        rows[0].clicked.emit()                                     # 1위: 친구가 아니어도 농장 카드
        self.idle()
        self.assertIn("일등님의 농장", texts(sw))
        self.assertEqual(sw.msg, "")
        self.assertEqual(self.cloud.quest_marks, set())            # 친구 농장 구경 과제로 세지 않음
        self.shot(sw, "social_top_farm")
        self.assertEqual(self.cloud.srv.find("POST", "/rest/v1/rpc/friend_farm")[-1].json(), {"other": "u3"})
        # 친구 순위 목록에서는 등수가 친구끼리라 예전처럼 나·친구만
        sw.set_scope("friends")
        self.idle()
        self.assertFalse(V.can_view_farm({"rank": 1, "user_id": "u3"}, False, False, "friends"))

    def test_top_ranks_period(self):
        """기간 순위(이번 기간)의 1~5위도 눌림, 지난 기간 순위는 친구가 아니면 못 누름"""
        self.setup_top()
        c = self.cloud
        c.leaders = []
        c.period_rows = {("global", "day", 0): [{"rank": 1, "user_id": "u10", "nickname": "육등", "presses": 500, "level": 1}],
                         ("global", "day", 1): [{"rank": 1, "user_id": "u10", "nickname": "육등", "presses": 300, "level": 1}]}
        win = self.window()
        self.login_as("u1")
        win.open_social()
        self.idle()
        sw = win.social_win
        sw.set_period("day")
        self.idle()
        [row] = self.visible_rows(sw)
        self.assertTrue(row.clickable)
        row.clicked.emit()
        self.idle()
        self.assertIn("육등님의 농장", texts(sw))
        sw.close_farm()
        sw.toggle_back()                                           # 어제 순위: 서버가 이번 기간만 보므로 못 누름
        self.idle()
        [row] = self.visible_rows(sw)
        self.assertFalse(row.clickable)

    def test_top_ranks_old_server(self):
        """마이그레이션 전 서버: 상위 줄을 눌러도 not_friend 라 오류 대신 안내 한 줄"""
        self.setup_top()
        self.cloud.top_farm_old = True
        win = self.window()
        self.login_as("u1")
        win.open_social()
        self.idle()
        sw = win.social_win
        self.visible_rows(sw)[0].clicked.emit()
        self.idle()
        self.assertEqual(sw.msg, V.TOP_FARM_REFUSED)
        self.assertIsNone(sw.farm)
        self.assertIn(V.TOP_FARM_REFUSED, texts(sw))
        self.assertNotIn("친구에게만 할 수 있어요.", texts(sw))                # 서버 오류 글은 보이지 않음

    def test_logout_clears(self):
        self.setup_social()
        win = self.window()
        self.login_as("u1")
        win.open_social()
        self.idle()
        self.svc.logout()
        self.idle()
        self.assertTrue(buttons(win.social_win, "계정 창 열기"))
        self.assertEqual(win.social_win.ranks, {})


class FlagNoticeTest(OnlineUICase):
    """서버가 '매크로 의심' 표시를 했을 때 계정 창 맨 위와 순위 창 순위표 위의 빨간 안내"""

    def flagged_window(self, flagged=True, fail=False):
        self.cloud.add_user("u1", "쌀먹왕")
        self.cloud.leaders = [
            {"rank": 1, "user_id": "u2", "nickname": "친구1", "level": 12, "total": 12345, "animal_count": 5}]
        if flagged:
            self.cloud.flagged.add("u1")
        self.cloud.stats_fail = fail
        win = self.window()
        self.login_as("u1")
        return win

    @staticmethod
    def warn_rows(widget):
        from PySide6.QtWidgets import QFrame
        return [f for f in widget.findChildren(QFrame, "warnrow") if f.isVisibleTo(widget)]

    def test_texts_have_no_numbers(self):
        """기준 숫자(초당·하루 몇 번)는 화면 글 어디에도 쓰지 않음"""
        for text in (V.FLAG_TITLE, V.FLAG_DESC, V.FLAG_RANK_NOTE, V.TAMPER_DESC, V.TAMPER_RANK_NOTE,
                     V.IMPORT_DEBUG, V.IMPORT_MARKED, store.IMPORT_EDITED, store.IMPORT_NO_SEAL):
            self.assertFalse(any(c.isdigit() for c in text), text)

    def test_account_flagged(self):
        win = self.flagged_window()
        self.assertTrue(self.svc.flagged)
        win.open_account()
        self.idle()
        acc = win.account_win
        [row] = self.warn_rows(acc)
        t = texts(row)
        self.assertEqual(t, [V.FLAG_TITLE, V.FLAG_DESC])
        lay = acc.scroll.widget().layout()
        self.assertIs(lay.itemAt(0).widget(), row)              # 맨 위
        self.assertIn("빠졌어요", V.FLAG_TITLE)
        self.shot(acc, "account_flagged")

    def test_tamper_reason(self):
        """까닭이 디버그·파일 변경('debug' / 'edited')이면 매크로 대신 그 안내"""
        self.cloud.flag_reasons["u1"] = "debug"
        win = self.flagged_window()
        self.assertEqual(self.svc.flag_reason, "debug")
        win.open_account()
        self.idle()
        [row] = self.warn_rows(win.account_win)
        self.assertEqual(texts(row), [V.FLAG_TITLE, V.TAMPER_DESC])
        self.shot(win.account_win, "account_flagged_tamper")
        win.open_social()
        self.idle()
        [row] = self.warn_rows(win.social_win)
        self.assertEqual(texts(row), [V.TAMPER_RANK_NOTE])
        self.assertIn("디버그 기능이나 저장 파일을 바꾼 흔적이 있어 전체 순위에서 빠졌어요.", texts(row)[0])

    def check_no_notice(self, win):
        win.open_account()
        self.idle()
        self.assertFalse(self.svc.flagged)
        self.assertEqual(self.warn_rows(win.account_win), [])
        self.assertNotIn(V.FLAG_TITLE, texts(win.account_win))
        self.assertEqual(self.svc.error, "")

    def test_account_not_flagged(self):
        self.check_no_notice(self.flagged_window(flagged=False))

    def test_account_fetch_failed(self):
        self.check_no_notice(self.flagged_window(flagged=True, fail=True))

    def test_ranks_flagged(self):
        win = self.flagged_window()
        win.open_social()
        self.idle()
        sw = win.social_win
        [row] = self.warn_rows(sw)
        self.assertEqual(texts(row), [V.FLAG_RANK_NOTE])
        self.assertIn("친구1", texts(sw))                       # 순위표는 그대로 보임
        self.shot(sw, "social_ranks_flagged")
        sw.set_scope("friends")
        self.idle()
        self.assertEqual(len(self.warn_rows(sw)), 1)

    def test_ranks_not_flagged_or_failed(self):
        win = self.flagged_window(flagged=True, fail=True)
        win.open_social()
        self.idle()
        self.assertEqual(self.warn_rows(win.social_win), [])
        self.assertEqual(win.social_win.msg, "")                # 못 읽어도 오류 안내 없음
        self.cloud.stats_fail = False
        win.social_win.reload()                                 # [새로 고침]으로 다시 읽음
        self.idle()
        self.assertEqual(len(self.warn_rows(win.social_win)), 1)
        self.cloud.flagged.clear()
        win.social_win.reload()
        self.idle()
        self.assertEqual(self.warn_rows(win.social_win), [])


class PeriodRanksTest(OnlineUICase):
    """친구·순위 창 순위 탭의 기간 고르기 (누적 / 오늘 / 이번 주 / 이번 달). 가짜 서버의 오늘은 2026-12-04(금)"""

    def setup_periods(self):
        c = self.cloud
        c.add_user("u1", "쌀먹왕")
        c.add_user("u2", "친구1")
        c.add_user("u3", "모르는사람")
        c.leaders = [
            {"rank": 1, "user_id": "u3", "nickname": "모르는사람", "level": 20, "total": 99999, "animal_count": 9},
            {"rank": 2, "user_id": "u1", "nickname": "쌀먹왕", "level": 3, "total": 500, "animal_count": 1}]
        c.friend_rows = [{"id": 1, "user_id": "u2", "nickname": "친구1", "status": "accepted", "direction": "friend"}]
        c.farms["u2"] = {"user_id": "u2", "nickname": "친구1", "level": 12, "total": 12345, "animal_count": 0,
                         "animals": [], "skin": "green"}
        c.period_rows = {
            ("global", "day", 0): [
                {"rank": 1, "user_id": "u2", "nickname": "친구1", "presses": 4321, "level": 12},
                {"rank": 2, "user_id": "u1", "nickname": "쌀먹왕", "presses": 1234, "level": 3},
                {"rank": 3, "user_id": "u3", "nickname": "모르는사람", "presses": 7, "level": 20}],
            ("friends", "day", 0): [
                {"rank": 1, "user_id": "u2", "nickname": "친구1", "presses": 4321, "level": 12},
                {"rank": 2, "user_id": "u1", "nickname": "쌀먹왕", "presses": 1234, "level": 3}],
            ("global", "week", 0): [
                {"rank": 1, "user_id": "u1", "nickname": "쌀먹왕", "presses": 23456, "level": 3}],
            ("global", "week", 1): [
                {"rank": 1, "user_id": "u3", "nickname": "모르는사람", "presses": 99000, "level": 20}],
            ("global", "month", 0): [
                {"rank": 1, "user_id": "u3", "nickname": "모르는사람", "presses": 1234567, "level": 20},
                {"rank": 2, "user_id": "u1", "nickname": "쌀먹왕", "presses": 54321, "level": 3}]}
        c.my_presses = {"day": 1234, "week": 23456, "month": 54321}
        win = self.window()
        self.login_as("u1")
        win.open_social()
        self.idle()
        return win, win.social_win

    @staticmethod
    def rows(sw):
        return [r for r in sw.findChildren(ClickCard) if r.isVisibleTo(sw)]

    def calls(self, name):
        return [r.json() for r in self.cloud.srv.find("POST", f"/rest/v1/rpc/{name}")]

    def pick(self, sw, text):
        [b] = buttons(sw, text)
        b.click()
        self.idle()

    def test_total_unchanged_by_default(self):
        win, sw = self.setup_periods()
        self.assertEqual(sw.period, "total")
        t = texts(sw)
        for name in ("누적", "오늘", "이번 주", "이번 달", "전체", "친구", "새로 고침"):
            self.assertIn(name, t)
        self.assertIn("100K회", t)                             # 누적 순위 (레벨·총 입력) 그대로
        self.assertIn("동물 9", t)
        self.assertNotIn(V.my_periods_text({"day": {}}), " ".join(t))
        self.assertEqual(self.calls("period_leaderboard"), [])  # 누적만 볼 때는 기간 순위를 묻지 않음
        self.assertEqual(self.calls("my_periods"), [])
        self.assertEqual([b.isChecked() for b in buttons(sw, "누적")], [True])

    def test_day_week_month(self):
        win, sw = self.setup_periods()
        self.pick(sw, "오늘")
        t = texts(sw)
        self.assertIn("오늘 · 12월 4일", t)
        self.assertIn("내 기록: 오늘 1,234번 · 이번 주 23,456번 · 이번 달 54,321번", t)
        self.assertIn("4,321번", t)
        self.assertIn("1,234번", t)
        self.assertIn("Lv. 12", t)                              # 레벨은 작게 같이
        self.assertNotIn("100K회", t)
        rows = self.rows(sw)
        self.assertEqual([r.property("me") for r in rows], [None, "true", None])       # 내 줄 강조
        self.assertIn("쌀먹왕 (나)", t)
        self.assertEqual(self.calls("period_leaderboard")[-1], {"scope": "global", "period": "day", "back": 0, "lim": 50})
        self.assertEqual(len(self.calls("my_periods")), 1)
        self.shot(sw, "period_day")
        rows[0].clicked.emit()                                  # 친구 줄을 누르면 농장 요약 (누적과 같음)
        self.idle()
        self.assertIn("친구1님의 농장", texts(sw))
        self.assertEqual([r.property("sel") for r in self.rows(sw)], ["true", None, None])   # 기간 순위도 같은 강조
        sw.close_farm()
        self.assertEqual([r.property("sel") for r in self.rows(sw)], [None, None, None])     # 닫으면 풀림

        sw.set_scope("friends")                                 # 전체 / 친구도 기간 순위에 그대로 ('친구'는 창 탭에도 있음)
        self.idle()
        self.assertEqual(self.calls("period_leaderboard")[-1]["scope"], "friends")
        self.assertEqual(len(self.rows(sw)), 2)
        self.shot(sw, "period_day_friends")
        self.pick(sw, "전체")
        n_mine = len(self.calls("my_periods"))                 # 전체 / 친구를 바꾸면 창 전체를 다시 받음 (누적과 같음)

        self.pick(sw, "이번 주")
        t = texts(sw)
        self.assertIn("이번 주 · 11월 30일(월) ~ 12월 6일(일)", t)
        self.assertIn("23,456번", t)
        self.assertEqual(len(self.rows(sw)), 1)
        self.shot(sw, "period_week")
        self.pick(sw, "◀ 지난주")                               # 바로 전 기간
        t = texts(sw)
        self.assertIn("지난주 · 11월 23일(월) ~ 11월 29일(일)", t)
        self.assertIn("99,000번", t)
        self.assertTrue(buttons(sw, "이번 주 ▶"))
        self.assertEqual(self.calls("period_leaderboard")[-1], {"scope": "global", "period": "week", "back": 1, "lim": 50})
        self.shot(sw, "period_week_prev")
        self.pick(sw, "이번 주 ▶")
        self.assertIn("23,456번", texts(sw))

        self.pick(sw, "이번 달")
        t = texts(sw)
        self.assertIn("이번 달 · 12월", t)
        self.assertIn("1,234,567번", t)
        self.assertTrue(buttons(sw, "◀ 지난달"))               # 기간을 바꾸면 다시 '이번'
        self.shot(sw, "period_month")
        self.assertEqual(len(self.calls("my_periods")), n_mine)     # 기간을 바꿀 때는 내 기록을 다시 묻지 않음

        self.pick(sw, "누적")
        t = texts(sw)
        self.assertIn("100K회", t)
        self.assertFalse([x for x in t if x.startswith("내 기록")])

    def test_empty_period(self):
        win, sw = self.setup_periods()
        self.pick(sw, "이번 주")
        sw.set_scope("friends")                                 # 친구 범위의 이번 주 기록 없음
        self.idle()
        t = texts(sw)
        self.assertIn(V.PERIOD_EMPTY, t)
        self.assertEqual(self.rows(sw), [])
        self.assertIn("이번 주 · 11월 30일(월) ~ 12월 6일(일)", t)     # 날짜는 내 기록 줄에서
        self.pick(sw, "◀ 지난주")
        t = texts(sw)
        self.assertIn(V.PERIOD_EMPTY, t)
        self.assertIn("지난주 · 11월 23일(월) ~ 11월 29일(일)", t)
        self.shot(sw, "period_empty")

    def test_fetch_failed_quiet(self):
        self.cloud.period_fail = True
        self.cloud.mine_fail = True
        win, sw = self.setup_periods()
        # 서버 답이 없으면 날짜는 이 컴퓨터의 오늘(kst_today): 가짜 서버와 같은 2026-12-04 로 고정 (실행한 날에 따라 바뀌지 않게)
        with mock.patch.object(AppDialog, "exec", side_effect=AssertionError("상자를 띄우면 안 됨")),                 mock.patch("ssalmeok.ui.windows.social.kst_today", return_value=datetime.date(2026, 12, 4)):
            self.pick(sw, "오늘")
            t = texts(sw)
            self.assertIn("순위를 불러오지 못했어요.", t)        # 누적 순위와 같은 조용한 안내
            self.assertFalse([x for x in t if x.startswith("내 기록")])    # 내 기록 줄은 없으면 그냥 안 보임
            self.assertIn("오늘 · 12월 4일", t)
            self.assertEqual(self.svc.error, "")
            self.shot(sw, "period_failed")
            self.cloud.period_fail = False
            self.cloud.mine_fail = False
            self.pick(sw, "새로 고침")
            t = texts(sw)
        self.assertIn("4,321번", t)
        self.assertIn("내 기록: 오늘 1,234번 · 이번 주 23,456번 · 이번 달 54,321번", t)

    def test_period_remembered_while_running(self):
        win, sw = self.setup_periods()
        self.pick(sw, "이번 달")
        sw.close()
        n = len(self.calls("period_leaderboard"))
        win.open_social()                                       # 다시 열면 같은 기간을 다시 받음
        self.idle()
        self.assertIs(win.social_win, sw)
        self.assertEqual(sw.period, "month")
        self.assertEqual([b.isChecked() for b in buttons(sw, "이번 달")], [True])
        self.assertEqual(self.calls("period_leaderboard")[n:], [{"scope": "global", "period": "month", "back": 0, "lim": 50}])
        self.assertEqual(len(self.calls("my_periods")), 2)       # 창을 열 때(새로 고침) 내 기록도 다시
        self.assertIn("1,234,567번", texts(sw))
        self.assertNotIn("period", win.ctl.settings)            # 저장하지 않음

    def test_flag_notice_stays(self):
        self.cloud.flagged.add("u1")
        win, sw = self.setup_periods()
        self.pick(sw, "오늘")
        rows = [f for f in sw.findChildren(QFrame, "warnrow") if f.isVisibleTo(sw)]
        self.assertEqual(len(rows), 1)
        self.assertEqual(texts(rows[0]), [V.FLAG_RANK_NOTE])
        self.shot(sw, "period_flagged")

    def test_logout_clears_periods(self):
        win, sw = self.setup_periods()
        self.pick(sw, "오늘")
        self.svc.logout()
        self.idle()
        self.assertEqual((sw.periods, sw.mine), ({}, None))
        self.assertTrue(buttons(sw, "계정 창 열기"))


class RolesWindowTest(OnlineUICase):
    def test_owner_sets_admin(self):
        self.cloud.add_user("u1", "주인장", role="owner")
        self.cloud.add_user("u2", "펫친구", role="user")
        self.cloud.add_user("u3", "펫담당", role="pet_admin")     # 서버에 아직 남은 예전 권한: 일반으로 보임
        win = self.window()
        self.login_as("u1")
        win.open_roles()
        rw = win.roles_win
        self.assertTrue(rw.isVisible())
        rw.edit.setText("펫")
        buttons(rw, "찾기")[0].click()
        self.idle()
        t = texts(rw)
        self.assertEqual(t.count("지금 권한: 일반"), 2)
        self.assertFalse(any("펫 담당" in x for x in t))
        self.assertEqual(buttons(rw, "펫 담당으로"), [])
        self.assertEqual(len(buttons(rw, "관리자로")), 2)
        buttons(rw, "관리자로")[0].click()
        self.idle()
        self.assertEqual(self.cloud.users["u2"]["profile"]["role"], "admin")
        self.assertIn("지금 권한: 관리자", texts(rw))
        self.assertTrue(buttons(rw, "일반으로"))
        self.shot(rw, "roles")
        self.svc.profile["role"] = "user"                          # 주인이 아니게 되면 창 내용도 막힘
        self.svc.changed()
        self.assertIn("주인만 쓸 수 있어요", texts(rw))

    def test_server_refusal_in_korean(self):
        self.cloud.add_user("u1", "주인장", role="owner")
        self.cloud.add_user("u2", "펫친구", role="user")
        win = self.window()
        self.login_as("u1")
        win.open_roles()
        rw = win.roles_win
        rw.edit.setText("펫")
        buttons(rw, "찾기")[0].click()
        self.idle()
        self.cloud.users["u1"]["profile"]["role"] = "user"         # 그새 서버에서 주인이 아니게 됨
        buttons(rw, "관리자로")[0].click()
        self.idle()
        self.assertIn("이 일은 앱 주인만 할 수 있어요.", texts(rw))


if __name__ == "__main__":
    unittest.main()
