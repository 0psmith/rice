"""온라인 기능 관리(ui/online.py 의 OnlineService) 테스트: 켤 때 로그인 되살리기, 로그인·첫 닉네임, 동기화 시작 판단과
충돌·다른 기기 질문 -> Game.replace 길, 60초마다 올리기, 끌 때 시간 제한, 로그인 풀림, 로그아웃, 연결, 계정 합치기.
가짜 서버(online_fake.FakeCloud)와 임시 저장 폴더만 씁니다. 화면 없이(offscreen) 돕니다."""
import copy
import glob
import json
import os
import time
import unittest

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from net_fake import closed_url, free_ports
from online_fake import KEY, FakeCloud, MemStore, browser_return, iso
from test_window import APP, WindowCase

from ssalmeok.core.farm import new_farm  # noqa: E402
from ssalmeok.core.game import Game  # noqa: E402
from ssalmeok.net import sync as S  # noqa: E402
from ssalmeok.net.client import Client  # noqa: E402
from ssalmeok.storage.save import parse_import  # noqa: E402
from ssalmeok.ui.controller import Controller  # noqa: E402
from ssalmeok.view.online import CONFLICT, OFF, OFFLINE, OTHER_DEVICE, OUTDATED, SYNCED  # noqa: E402


def farm_with(coins, exp, animals=None):
    f = new_farm()
    f.update(coins=coins, exp=exp, animals=animals or {})
    return f


def server_row(uid, total, farm, device="other-device", name="노트북", updated=None):
    return {"user_id": uid, "total": total, "farm": farm, "level": 1, "app_version": "2.3", "device_id": device,
            "device_name": name, "updated_at": updated or iso(time.time() - 3600)}


class FakeAsker:
    def __init__(self, conflict=None, other=False):
        self.conflict_choice = conflict
        self.other_choice = other
        self.conflicts = []
        self.others = []

    def conflict(self, local, server, save_dir):
        self.conflicts.append((local, server, save_dir))
        return self.conflict_choice

    def other_device(self, name):
        self.others.append(name)
        return self.other_choice


class OnlineCase(WindowCase):
    """Controller 하나와 가짜 서버에 붙은 OnlineService (창 없이)"""

    def setUp(self):
        super().setUp()
        self.cloud = FakeCloud()
        self.addCleanup(self.cloud.close)
        os.makedirs(self.dir, exist_ok=True)

    def make(self, total=0, farm=None, token=None, client=None, asker=None):
        game = Game(farm or new_farm(), clock=time.time, mono=time.monotonic)
        game.total = total
        self.ctl = Controller(game, {"qt_pos": [1, 2], "topmost": True})
        self.kinds = []
        self.ctl.changed.connect(self.kinds.append)
        self.store = MemStore(token)
        self.opened = []
        self.svc = self.ctl.start_online(self.dir, client=client or self.cloud.client(), store=self.store,
                                         open_url=self.opened.append, ports=free_ports(3), device_name="이 PC")
        self.svc.enabled = True
        self.asker = asker or FakeAsker()
        self.svc.asker = self.asker
        self.addCleanup(self.svc.timer.stop)
        return self.svc

    def idle(self):
        self.assertTrue(self.svc.wait_idle(10), "스레드 일이 끝나지 않았어요")

    def wait_pending(self):
        end = time.monotonic() + 5
        while self.svc._pending is None and time.monotonic() < end:
            APP.processEvents()
            time.sleep(0.005)
        self.assertIsNotNone(self.svc._pending, "브라우저 로그인이 시작되지 않았어요")
        return self.svc._pending

    def login(self, uid, provider="google"):
        self.svc.login(provider)
        pending = self.wait_pending()
        self.assertEqual(self.opened[-1], pending.url)
        self.assertEqual(browser_return(pending, f"code=code-{uid}"), 200)
        self.idle()

    def saves_posted(self):
        return [r.json() for r in self.cloud.srv.find("POST", "/rest/v1/saves")]


class RestoreTest(OnlineCase):
    def test_nothing_remembered(self):
        svc = self.make()
        svc.start()
        self.idle()
        self.assertFalse(svc.logged_in)
        self.assertEqual(svc.status, OFF)
        self.assertEqual(self.cloud.srv.requests, [])          # 로그인하지 않았으면 서버에 아무것도 묻지 않음
        self.assertFalse(os.path.exists(os.path.join(self.dir, S.STATE_NAME)))   # sync.json 도 만들지 않음
        self.assertIn(frozenset({"online"}), self.kinds)

    def test_offline_at_start_is_quiet_and_retries(self):
        svc = self.make(token="ref-u1", client=Client(closed_url(), KEY, retries=0, sleep=lambda s: None))
        svc.start()
        self.idle()
        self.assertEqual(svc.status, OFFLINE)
        self.assertTrue(svc.restore_retry)
        self.assertEqual(svc.error, "")                         # 오프라인은 오류 글 없이 상태만
        self.assertEqual(self.store.token, "ref-u1")            # 기억한 로그인은 그대로
        svc.client.url = self.cloud.url                         # 다시 연결됨
        self.cloud.add_user("u1", "쌀먹왕")
        svc.tick()
        self.idle()
        self.assertTrue(svc.logged_in)
        self.assertEqual(svc.status, SYNCED)

    def test_restore_uploads_when_server_empty(self):
        self.cloud.add_user("u1", "쌀먹왕", providers=("google", "kakao"))
        svc = self.make(total=50, farm=farm_with(7, 50), token="ref-u1")
        svc.start()
        self.idle()
        self.assertTrue(svc.logged_in)
        self.assertEqual(svc.nickname, "쌀먹왕")
        self.assertEqual(svc.status, SYNCED)
        self.assertEqual([i["provider"] for i in svc.identities()], ["google", "kakao"])
        [body] = self.saves_posted()
        self.assertEqual(body["total"], 50)
        self.assertEqual(body["farm"]["coins"], 7)
        self.assertEqual(body["device_name"], "이 PC")
        # 올리는 것은 농장 기록과 횟수뿐 (창 설정 같은 컴퓨터별 값은 없음)
        self.assertEqual(set(body), {"user_id", "farm", "level", "total", "app_version", "device_id", "device_name"})
        self.assertNotIn("qt_pos", json.dumps(body))

    def test_refresh_rejected_means_logged_out(self):
        self.cloud.refresh_ok = False
        svc = self.make(token="ref-u1")
        svc.start()
        self.idle()
        self.assertFalse(svc.logged_in)
        self.assertEqual(svc.status, OFF)
        self.assertIsNone(self.store.token)


class LoginTest(OnlineCase):
    def test_first_login_nickname(self):
        svc = self.make(total=0)
        self.login("new")
        self.assertTrue(svc.logged_in)
        self.assertTrue(svc.need_profile)
        self.assertEqual(svc.status, OFF)
        self.assertEqual(self.store.token, "ref-new")
        self.cloud.taken.add("겹침")
        got = []
        svc.create_profile("겹침", got.append)
        self.idle()
        self.assertEqual(got, ["이미 다른 사람이 쓰는 닉네임이에요."])
        self.assertTrue(svc.need_profile)
        svc.create_profile("a", got.append)                     # 서버에 보내기 전에 막음
        self.idle()
        self.assertEqual(got[-1], "닉네임은 2~12자로 정해 주세요.")
        svc.create_profile("새 농부", got.append)
        self.idle()
        self.assertEqual(got[-1], "")
        self.assertFalse(svc.need_profile)
        self.assertEqual(svc.nickname, "새 농부")
        self.assertEqual(svc.status, SYNCED)
        self.assertEqual(len(self.saves_posted()), 1)           # 서버가 비어 있어 이 컴퓨터 기록을 묻지 않고 올림
        self.assertEqual(self.asker.conflicts, [])

    def test_cancel_login(self):
        svc = self.make()
        svc.login("kakao")
        pending = self.wait_pending()
        self.assertEqual(svc.login_kind, "login")
        svc.cancel_login()
        self.idle()
        self.assertIsNone(svc.login_kind)
        self.assertFalse(svc.logged_in)
        self.assertEqual(svc.error, "")
        self.assertTrue(pending.cancelled.is_set())

    def test_cleanup_new_account(self):
        svc = self.make()
        self.login("new")
        svc.cleanup_new()
        self.idle()
        self.assertFalse(svc.logged_in)
        self.assertNotIn("new", self.cloud.users)
        self.assertIn("연결하기", svc.notice)
        self.assertIsNone(self.store.token)

    def test_link_identity_taken(self):
        self.cloud.add_user("u1", "쌀먹왕")
        svc = self.make(token="ref-u1")
        svc.start()
        self.idle()
        svc.link("kakao")
        pending = self.wait_pending()
        self.assertEqual(self.opened[-1], "https://example.invalid/link")
        browser_return(pending, "error=server_error&error_code=identity_already_exists&error_description=x")
        self.idle()
        self.assertEqual(svc.identity_taken, "kakao")
        self.assertIn("계정 합치기", svc.error)
        self.assertTrue(svc.logged_in)                          # 주 로그인은 그대로

    def test_logout_uploads_then_forgets(self):
        self.cloud.add_user("u1", "쌀먹왕", save=server_row("u1", 10, farm_with(1, 10)))
        svc = self.make(total=10, farm=farm_with(1, 10), token="ref-u1")
        svc.start()
        self.idle()
        self.ctl.game.total = 99
        svc.logout()
        self.idle()
        self.assertFalse(svc.logged_in)
        self.assertEqual(svc.status, OFF)
        self.assertIsNone(self.store.token)
        self.assertEqual(self.saves_posted()[-1]["total"], 99)
        self.assertEqual(self.cloud.srv.find("POST", "/auth/v1/logout")[0].method, "POST")
        st = S.load_state(self.dir)
        self.assertNotIn("user_id", st)
        self.assertEqual(self.ctl.game.total, 99)               # 이 컴퓨터 기록은 그대로


class SyncDecisionTest(OnlineCase):
    def start_with_server(self, local, server, asker):
        self.cloud.add_user("u1", "쌀먹왕", save=server)
        svc = self.make(total=local[0], farm=copy.deepcopy(local[1]), token="ref-u1", asker=asker)
        svc.start()
        self.idle()
        return svc

    def backups(self, label):
        return glob.glob(os.path.join(self.dir, f"{S.BACKUP_PREFIX}*-{label}.bak"))

    def test_conflict_pick_server(self):
        local = (500, farm_with(30, 500))
        asker = FakeAsker(conflict=S.SERVER)
        svc = self.start_with_server(local, server_row("u1", 900, farm_with(80, 900, {"cat": 1})), asker)
        [(l_sum, s_sum, where)] = asker.conflicts
        self.assertEqual((l_sum["total"], s_sum["total"], s_sum["animals"]), (500, 900, 1))
        self.assertEqual(where, self.dir)
        self.assertEqual(svc.status, SYNCED)
        g = self.ctl.game
        self.assertEqual((g.total, g.farm["coins"], g.farm["animals"]), (900, 80, {"cat": 1}))
        self.assertIn(frozenset({"all"}), self.kinds)          # 불러오기와 같은 길: 모든 화면을 다시 그림
        saved = self.read_save()                                # 이 컴퓨터 저장 파일도 서버 기록으로
        self.assertEqual(saved["total"], 900)
        self.assertEqual(saved["settings"]["qt_pos"], [1, 2])  # 창 설정은 그대로
        [bak] = self.backups("local")                           # 고르지 않은 이 컴퓨터 기록은 백업으로
        with open(bak, encoding="utf-8") as f:
            total, settings, farm = parse_import(f.read())
        self.assertEqual((total, farm["coins"]), (500, 30))
        self.assertNotIn("qt_pos", settings)
        self.assertIn(os.path.basename(bak), svc.notice)
        self.assertEqual(self.saves_posted(), [])               # 받기만 함

    def test_conflict_pick_local(self):
        local = (500, farm_with(30, 500))
        svc = self.start_with_server(local, server_row("u1", 900, farm_with(80, 900)), FakeAsker(conflict=S.LOCAL))
        self.assertEqual(svc.status, SYNCED)
        self.assertEqual(self.ctl.game.total, 500)
        self.assertEqual(self.saves_posted()[-1]["total"], 500)
        self.assertEqual(len(self.backups("server")), 1)

    def test_conflict_later_then_sync_now(self):
        asker = FakeAsker(conflict=None)
        svc = self.start_with_server((500, farm_with(30, 500)), server_row("u1", 900, farm_with(80, 900)), asker)
        self.assertEqual(svc.status, CONFLICT)
        self.assertTrue(svc.dismissed)
        svc.tick()                                              # 나중에를 눌렀으면 다시 묻지 않음
        self.idle()
        self.assertEqual(len(asker.conflicts), 1)
        self.assertEqual(svc.status, CONFLICT)
        self.assertEqual(self.saves_posted(), [])               # 서버 기록을 덮어쓰지 않음
        asker.conflict_choice = S.SERVER
        svc.sync_now()                                          # [기록 고르기]
        self.idle()
        self.assertEqual(len(asker.conflicts), 2)
        self.assertEqual(svc.status, SYNCED)
        self.assertEqual(self.ctl.game.total, 900)

    def test_fresh_computer_downloads_without_asking(self):
        asker = FakeAsker()
        svc = self.start_with_server((0, new_farm()), server_row("u1", 900, farm_with(80, 900)), asker)
        self.assertEqual(svc.status, SYNCED)
        self.assertEqual(self.ctl.game.total, 900)
        self.assertEqual(asker.conflicts, [])

    def test_other_device_take_over(self):
        asker = FakeAsker(other=True)
        row = server_row("u1", 900, farm_with(80, 900), updated=iso(time.time() - 30))
        svc = self.start_with_server((500, farm_with(30, 500)), row, asker)
        self.assertEqual(asker.others, ["노트북"])
        self.assertEqual(svc.status, SYNCED)
        self.assertEqual(self.ctl.game.total, 900)
        body = self.saves_posted()[-1]                          # 바로 이 기기 이름으로 올려 '여기서 하는 중'으로
        self.assertEqual((body["total"], body["device_name"]), (900, "이 PC"))
        self.assertEqual(len(self.backups("local")), 1)

    def test_other_device_later(self):
        asker = FakeAsker(other=False)
        row = server_row("u1", 900, farm_with(80, 900), updated=iso(time.time() - 30))
        svc = self.start_with_server((500, farm_with(30, 500)), row, asker)
        self.assertEqual(svc.status, OTHER_DEVICE)
        self.assertEqual(svc.other_name, "노트북")
        svc.tick()
        self.idle()
        self.assertEqual(len(asker.others), 1)                  # 다시 묻지 않음
        self.assertEqual(svc.status, OTHER_DEVICE)
        self.assertEqual(self.ctl.game.total, 500)
        self.assertEqual(self.saves_posted(), [])


class PeriodicTest(OnlineCase):
    def started(self):
        self.cloud.add_user("u1", "쌀먹왕")
        svc = self.make(total=10, farm=farm_with(1, 10), token="ref-u1")
        svc.start()
        self.idle()
        self.assertEqual(svc.status, SYNCED)
        return svc

    def test_uploads_only_when_changed(self):
        svc = self.started()
        n = len(self.saves_posted())
        svc.tick()
        self.idle()
        self.assertEqual(len(self.saves_posted()), n)           # 바뀐 것이 없으면 서버에 가지 않음
        self.ctl.press(5)
        svc.tick()
        self.idle()
        self.assertEqual(self.saves_posted()[-1]["total"], 15)
        self.assertEqual(svc.status, SYNCED)
        self.assertFalse(self.ctl.unsaved)                      # 올리기 전에 이 컴퓨터에도 저장
        self.assertEqual(self.read_save()["total"], 15)

    def test_other_device_wrote_meanwhile(self):
        svc = self.started()
        self.cloud.users["u1"]["save"] = server_row("u1", 70, farm_with(3, 70), updated=iso(time.time() - 10))
        self.ctl.press(5)
        svc.tick()
        self.idle()
        self.assertEqual(self.asker.others, ["노트북"])
        self.assertEqual(svc.status, OTHER_DEVICE)
        self.assertEqual(self.cloud.users["u1"]["save"]["total"], 70)     # 덮어쓰지 않음

    def test_offline_then_back(self):
        svc = self.started()
        url = svc.client.url
        svc.client.url = closed_url()
        svc.client.retries = 0
        self.ctl.press(3)
        svc.tick()
        self.idle()
        self.assertEqual(svc.status, OFFLINE)
        svc.client.url = url
        svc.tick()
        self.idle()
        self.assertEqual(svc.status, SYNCED)
        self.assertEqual(self.saves_posted()[-1]["total"], 13)

    def test_lost_login(self):
        svc = self.started()
        svc.auth.session.expires_at = 0                         # 토큰 만료 -> 새로 받기 실패
        self.cloud.refresh_ok = False
        self.ctl.press(1)
        svc.tick()
        self.idle()
        self.assertFalse(svc.logged_in)
        self.assertEqual(svc.status, OFF)
        self.assertIn("다시 로그인", svc.error)

    def test_exit_upload(self):
        svc = self.started()
        self.ctl.press(4)
        svc.shutdown()
        self.assertEqual(self.saves_posted()[-1]["total"], 14)
        self.assertFalse(svc.timer.isActive())
        svc.shutdown()                                          # 두 번 불러도 괜찮음

    def test_exit_upload_has_time_limit(self):
        svc = self.started()
        self.cloud.slow_save = 4.0
        self.cloud.srv.server.handle_error = lambda *a: None   # 앱이 기다리다 끊은 연결의 서버 쪽 오류는 조용히
        self.ctl.press(4)
        t = time.monotonic()
        svc.shutdown(timeout=1.0)
        self.assertLess(time.monotonic() - t, 2.0)              # 서버가 느려도 창 닫기를 오래 붙잡지 않음

    def test_exit_skips_when_conflict(self):
        svc = self.started()
        svc.status = CONFLICT
        self.ctl.press(4)
        n = len(self.saves_posted())
        svc.shutdown()
        self.assertEqual(len(self.saves_posted()), n)


class OutdatedTest(SyncDecisionTest):
    """서버 기록을 더 새 버전(99.0)이 씀: 이 앱(지금 버전)은 올리지도 받지도 않고, 이 컴퓨터 기록은 그대로"""
    NEW = "99.0"

    def newer_row(self, total=900, coins=80, updated=None):
        """새 버전에만 있는 스킨(이 앱은 몰라서 정리하며 뺌)과 동물을 가진 기록"""
        f = farm_with(coins, total, {"dragon_2_5": 1})
        f["skins"] = f["skins"] + ["skin_from_2_5"]
        return dict(server_row("u1", total, f, updated=updated), app_version=self.NEW)

    def save_requests(self):
        return self.cloud.srv.find(None, "/rest/v1/saves")

    def test_start_with_newer_server(self):
        asker = FakeAsker(conflict=S.SERVER, other=True)
        svc = self.start_with_server((500, farm_with(30, 500)), self.newer_row(), asker)
        self.assertEqual((svc.status, svc.server_version), (OUTDATED, self.NEW))
        self.assertEqual(svc.view_state()["server_version"], self.NEW)
        self.assertEqual((asker.conflicts, asker.others), ([], []))     # 묻는 상자 없음 (상태만)
        self.assertEqual(self.saves_posted(), [])
        self.assertIn("skin_from_2_5", self.cloud.users["u1"]["save"]["farm"]["skins"])   # 서버 기록 그대로
        self.assertEqual(self.ctl.game.total, 500)                      # 이 컴퓨터 기록 그대로
        self.assertNotIn(frozenset({"all"}), self.kinds)
        self.assertEqual(self.backups("local") + self.backups("server"), [])
        n = len(self.save_requests())
        self.ctl.press(5)
        svc.tick()                                                      # 60초마다: 서버에 다시 묻지도 않음
        self.idle()
        self.assertEqual(len(self.save_requests()), n)
        svc.shutdown()                                                  # 끌 때도 올리지 않음
        self.assertEqual(self.saves_posted(), [])
        self.assertEqual(self.ctl.game.total, 505)
        self.ctl.save_now()
        self.assertEqual(self.read_save()["total"], 505)                # 게임은 이 컴퓨터에 그대로 저장됨

    def test_newer_version_wrote_meanwhile(self):
        self.cloud.add_user("u1", "쌀먹왕")
        svc = self.make(total=10, farm=farm_with(1, 10), token="ref-u1", asker=FakeAsker(conflict=S.LOCAL, other=True))
        svc.start()
        self.idle()
        self.assertEqual(svc.status, SYNCED)
        n = len(self.saves_posted())
        self.cloud.users["u1"]["save"] = self.newer_row(70, 3)          # 다른 기기의 새 버전이 씀
        self.ctl.press(5)
        svc.tick()
        self.idle()
        self.assertEqual((svc.status, svc.server_version), (OUTDATED, self.NEW))
        self.assertEqual(len(self.saves_posted()), n)
        self.assertEqual(self.cloud.users["u1"]["save"]["total"], 70)   # 덮어쓰지 않음
        self.assertIn("skin_from_2_5", self.cloud.users["u1"]["save"]["farm"]["skins"])
        self.assertEqual(self.ctl.game.total, 15)
        self.assertEqual(self.asker.conflicts, [])
        self.ctl.press(1)
        svc.shutdown()
        self.assertEqual(len(self.saves_posted()), n)

    def test_take_over_and_logout_do_not_upload(self):
        svc = self.start_with_server((500, farm_with(30, 500)), self.newer_row(updated=iso(time.time() - 30)), FakeAsker())
        self.assertEqual(svc.status, OUTDATED)
        svc.take_over()                                                 # 화면에는 없지만 불러도 안전
        self.idle()
        self.assertEqual(svc.status, OUTDATED)
        self.assertEqual(self.ctl.game.total, 500)
        self.assertEqual(self.backups("local"), [])
        svc.logout()
        self.idle()
        self.assertEqual(self.saves_posted(), [])

    def test_resolve_raced_by_newer_version(self):
        svc = self.start_with_server((500, farm_with(30, 500)), server_row("u1", 900, farm_with(80, 900)), FakeAsker())
        self.assertEqual(svc.status, CONFLICT)
        self.cloud.users["u1"]["save"] = self.newer_row()               # 고르는 사이 새 버전이 씀
        svc.resolve(S.LOCAL)
        self.idle()
        self.assertEqual(svc.status, OUTDATED)
        self.assertEqual(self.saves_posted(), [])
        self.assertEqual(self.ctl.game.total, 500)

    def test_resumes_after_update(self):
        asker = FakeAsker(conflict=S.SERVER)
        svc = self.start_with_server((500, farm_with(30, 500)), self.newer_row(), asker)
        self.assertEqual(svc.status, OUTDATED)
        svc.sync.app_version = self.NEW                                 # 업데이트한 앱 (같은 버전)
        svc.sync_now()                                                  # [다시 확인] (업데이트 뒤에는 켤 때 판단)
        self.idle()
        self.assertEqual(len(asker.conflicts), 1)                       # 이제 평소처럼 고르기
        self.assertEqual((svc.status, svc.server_version), (SYNCED, ""))
        self.assertEqual(self.ctl.game.farm["animals"], {"dragon_2_5": 1})


class MergeTest(OnlineCase):
    def test_merge_keep_secondary(self):
        self.cloud.add_user("u1", "주계정", providers=("google",), save=server_row("u1", 10, farm_with(1, 10), device="x"))
        self.cloud.add_user("u2", "부계정", providers=("kakao",),
                            save=server_row("u2", 700, farm_with(50, 700, {"fox": 2}), device="y"))
        svc = self.make(total=10, farm=farm_with(1, 10), token="ref-u1")
        svc.start()
        self.idle()
        self.assertEqual(svc.status, SYNCED)
        svc.start_merge("kakao")
        pending = self.wait_pending()
        self.assertEqual(svc.login_kind, "merge")
        browser_return(pending, "code=code-u2")
        self.idle()
        self.assertEqual(svc.auth.user_id, "u1")                # 주 로그인은 그대로
        self.assertEqual(self.store.token, "ref-u1")             # 합칠 계정 로그인은 기억하지 않음
        m = svc.merge
        self.assertEqual((m["step"], m["nickname"]), ("choose", "부계정"))
        self.assertEqual((m["primary"]["total"], m["secondary"]["total"]), (10, 700))
        svc.finish_merge("secondary")
        self.idle()
        req = self.cloud.srv.find("POST", "/functions/v1/account-merge")[0]
        self.assertEqual(req.headers["authorization"], "Bearer acc-u1")
        self.assertEqual(req.json(), {"secondary_access_token": "acc-u2", "keep_save": "secondary"})
        self.assertEqual(svc.merge, {"step": "done", "freed": ["kakao"], "keep": "secondary"})
        self.assertEqual(self.ctl.game.total, 700)               # 남긴 기록을 이 컴퓨터로 (지금 기록은 백업)
        self.assertEqual(self.ctl.game.farm["animals"], {"fox": 2})
        self.assertEqual(svc.status, SYNCED)
        svc.link("kakao")                                       # 풀려난 로그인 방법 연결
        pending = self.wait_pending()
        self.cloud.users["u1"]["providers"].append("kakao")
        browser_return(pending, "code=code-u1")
        self.idle()
        self.assertEqual(svc.merge["freed"], [])
        self.assertEqual(sorted(i["provider"] for i in svc.identities()), ["google", "kakao"])

    def test_merge_same_account_refused(self):
        self.cloud.add_user("u1", "주계정")
        svc = self.make(token="ref-u1")
        svc.start()
        self.idle()
        svc.start_merge("google")
        browser_return(self.wait_pending(), "code=code-u1")
        self.idle()
        self.assertIsNone(svc.merge)
        self.assertIn("같은 계정", svc.error)
        self.assertEqual(self.cloud.srv.find("POST", "/functions/v1/account-merge"), [])


if __name__ == "__main__":
    unittest.main()
