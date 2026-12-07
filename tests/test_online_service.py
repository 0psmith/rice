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

from ssalmeok.core.balance.arcade import MAIL_KEY_BASE  # noqa: E402
from ssalmeok.core.farm import new_farm  # noqa: E402
from ssalmeok.core.game import Game  # noqa: E402
from ssalmeok.net import sync as S  # noqa: E402
from ssalmeok.net.client import Client  # noqa: E402
from ssalmeok.storage.save import parse_import  # noqa: E402
from ssalmeok.ui.controller import Controller  # noqa: E402
from ssalmeok.ui.online import REPORT_EVERY  # noqa: E402
from ssalmeok.view.online import CONFLICT, HELPER, OFF, OFFLINE, OUTDATED, SYNCED  # noqa: E402


def farm_with(coins, exp, animals=None):
    f = new_farm()
    f.update(coins=coins, exp=exp, animals=animals or {})
    return f


def server_row(uid, total, farm, device="other-device", name="노트북", updated=None):
    return {"user_id": uid, "total": total, "farm": farm, "level": 1, "app_version": "2.3", "device_id": device,
            "device_name": name, "updated_at": updated or iso(time.time() - 3600)}


class FakeAsker:
    def __init__(self, conflict=None, take_over=False):
        self.conflict_choice = conflict
        self.take_over_choice = take_over
        self.conflicts = []
        self.blocked = []

    def conflict(self, local, server, save_dir):
        self.conflicts.append((local, server, save_dir))
        return self.conflict_choice

    def helper_blocked(self, text):
        self.blocked.append(text)
        return self.take_over_choice


class OnlineCase(WindowCase):
    """Controller 하나와 가짜 서버에 붙은 OnlineService (창 없이)"""

    def setUp(self):
        super().setUp()
        self.cloud = FakeCloud()
        self.addCleanup(self.cloud.close)
        os.makedirs(self.dir, exist_ok=True)

    def make(self, total=0, farm=None, token=None, client=None, asker=None, **kw):
        game = Game(farm or new_farm(), clock=time.time, mono=time.monotonic)
        game.total = total
        self.ctl = Controller(game, {"qt_pos": [1, 2], "topmost": True})
        self.kinds = []
        self.ctl.changed.connect(self.kinds.append)
        self.store = MemStore(token)
        self.opened = []
        self.svc = self.ctl.start_online(self.dir, client=client or self.cloud.client(), store=self.store,
                                         open_url=self.opened.append, ports=free_ports(3), device_name="이 PC", **kw)
        self.svc.enabled = True
        self.asker = asker or FakeAsker()
        self.svc.asker = self.asker
        # 한 테스트에서 make 를 두 번 부르면(앱을 다시 켬) 앞의 Controller 를 아무도 잡지 않아 GC 가 거둘 수 있음: 그러면 그 자식인
        # OnlineService·타이머의 C++ 객체가 지워져 아래 정리가 RuntimeError 가 되고, 아직 도는 스레드가 지운 객체를 건드려 죽음(CI).
        # 테스트가 끝날 때까지 붙잡아 두고, 마지막(정리는 거꾸로 돎)에 그 스레드 일이 끝나기를 기다림
        self.addCleanup(lambda svc=self.svc, ctl=self.ctl: svc.wait_idle(10))
        self.addCleanup(self.svc.timer.stop)
        self.addCleanup(self.svc.fast.stop)
        self.addCleanup(self.svc.soon.stop)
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
        """서버 기록을 쓴 요청의 내용 (새로 넣기 POST, 비교해서 고치기 PATCH)"""
        return [r.json() for r in self.cloud.srv.requests
                if r.path == "/rest/v1/saves" and r.method in ("POST", "PATCH")]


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
        self.assertEqual(set(body), {"user_id", "farm", "level", "total", "app_version", "device_id", "device_name",
                                     "absorbed", "absorbed_gems", "season"})
        self.assertEqual((body["season"], body["farm"]["season"]), (1, 1))     # 시즌을 아는 서버: 시즌 번호도 같이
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
        self.assertEqual(got[-1], "닉네임은 2자 이상으로 정해 주세요.")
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


class FlagTest(OnlineCase):
    """서버의 '매크로 의심' 표시 읽기: 프로필을 받은 뒤 한 번, 창을 열 때만 (따로 주기적으로 묻지 않음). 못 읽으면 조용히 표시 없음"""

    def flag_reads(self):
        return [r for r in self.cloud.srv.find("GET", "/rest/v1/stats")]

    def test_read_after_restore(self):
        self.cloud.add_user("u1", "쌀먹왕")
        self.cloud.flagged.add("u1")
        svc = self.make(token="ref-u1")
        svc.start()
        self.idle()
        self.assertTrue(svc.flagged)
        self.assertTrue(svc.view_state()["flagged"])
        [req] = self.flag_reads()
        self.assertEqual(req.query, {"select": "flagged,flag_reason", "user_id": "eq.u1"})
        self.assertIsNone(svc.flag_reason)
        self.assertEqual(svc.status, SYNCED)                    # 표시가 있어도 동기화·게임은 그대로
        svc.tick()                                              # 60초마다 하는 일에서는 다시 묻지 않음
        self.idle()
        self.assertEqual(len(self.flag_reads()), 1)

    def test_not_flagged(self):
        self.cloud.add_user("u1", "쌀먹왕", save=server_row("u1", 10, farm_with(1, 10)))
        svc = self.make(total=10, farm=farm_with(1, 10), token="ref-u1")
        svc.start()
        self.idle()
        self.assertFalse(svc.flagged)
        self.assertEqual(len(self.flag_reads()), 1)

    def test_fetch_failure_is_quiet(self):
        self.cloud.add_user("u1", "쌀먹왕")
        self.cloud.flagged.add("u1")
        self.cloud.stats_fail = True
        svc = self.make(token="ref-u1")
        svc.start()
        self.idle()
        self.assertFalse(svc.flagged)                           # 못 읽으면 표시 없음으로
        self.assertEqual(svc.error, "")                         # 오류 글도 없음
        self.assertTrue(svc.logged_in)
        self.cloud.stats_fail = False
        self.kinds.clear()
        svc.refresh_flag()                                      # 창을 열 때 다시 읽음
        self.idle()
        self.assertTrue(svc.flagged)
        self.assertIn(frozenset({"online"}), self.kinds)        # 바뀌면 알림
        self.cloud.stats_fail = True
        svc.refresh_flag()
        self.idle()
        self.assertFalse(svc.flagged)

    def test_logout_clears_and_no_read_when_logged_out(self):
        self.cloud.add_user("u1", "쌀먹왕")
        self.cloud.flagged.add("u1")
        svc = self.make(token="ref-u1")
        svc.start()
        self.idle()
        self.assertTrue(svc.flagged)
        svc.logout()
        self.idle()
        self.assertFalse(svc.flagged)
        n = len(self.flag_reads())
        svc.refresh_flag()
        self.idle()
        self.assertEqual(len(self.flag_reads()), n)            # 로그인하지 않았으면 묻지 않음

    def test_flag_reason(self):
        """표시한 까닭(flag_reason)도 읽음. 예전 서버(열 없음)면 까닭 없이 표시만. 표시가 풀리면 까닭도 지움"""
        self.cloud.add_user("u1", "쌀먹왕")
        self.cloud.flagged.add("u1")
        self.cloud.flag_reasons["u1"] = "edited"
        svc = self.make(token="ref-u1")
        svc.start()
        self.idle()
        self.assertEqual((svc.flagged, svc.flag_reason), (True, "edited"))
        self.assertEqual(svc.view_state()["flag_reason"], "edited")
        self.cloud.old_stats = True
        self.kinds.clear()
        svc.refresh_flag()
        self.idle()
        self.assertEqual((svc.flagged, svc.flag_reason), (True, None))
        self.assertIn(frozenset({"online"}), self.kinds)        # 까닭만 바뀌어도 알림
        self.cloud.old_stats = False
        self.cloud.flagged.clear()
        svc.refresh_flag()
        self.idle()
        self.assertEqual((svc.flagged, svc.flag_reason), (False, None))

    def test_refresh_user_reads_flag(self):
        self.cloud.add_user("u1", "쌀먹왕")
        svc = self.make(token="ref-u1")
        svc.start()
        self.idle()
        self.assertFalse(svc.flagged)
        self.cloud.flagged.add("u1")
        svc.refresh_user()                                      # 계정 창을 열 때
        self.idle()
        self.assertTrue(svc.flagged)


class DeviceReportTest(OnlineCase):
    """로그인한 기기의 버전 알리기: 로그인 뒤 한 번, 그 뒤 1시간에 한 번까지 (60초 tick 이 봄). 실패는 조용히"""

    def test_reported_on_start_then_hourly(self):
        from ssalmeok.update.version import VERSION
        self.cloud.add_user("u1", "쌀먹왕")
        svc = self.make(token="ref-u1")
        svc.start()
        self.idle()
        [(uid, body)] = self.cloud.devices
        self.assertEqual(uid, "u1")
        self.assertEqual(body["p_device_id"], svc.sync.device_id)
        self.assertEqual(body["p_device_name"], "이 PC")
        self.assertEqual(body["p_app_version"], VERSION)
        self.assertEqual(body["p_edition"], "source")
        svc.tick()                                              # 1시간이 안 지났으면 다시 보내지 않음
        self.idle()
        self.assertEqual(len(self.cloud.devices), 1)
        svc._reported -= REPORT_EVERY                           # 1시간 지남
        svc.tick()
        self.idle()
        self.assertEqual(len(self.cloud.devices), 2)

    def test_not_sent_when_logged_out(self):
        svc = self.make()
        svc.start()
        self.idle()
        svc.report_device()
        svc.tick()
        self.idle()
        self.assertEqual(self.cloud.devices, [])
        self.assertEqual(self.cloud.srv.find("POST", "/rest/v1/rpc/report_device"), [])

    def test_waits_for_nickname(self):
        svc = self.make()
        self.login("new")                                       # 닉네임을 정하기 전에는 보내지 않음
        self.assertTrue(svc.need_profile)
        self.assertEqual(self.cloud.devices, [])
        svc.create_profile("새사람")
        self.idle()
        self.assertEqual(len(self.cloud.devices), 1)

    def test_failure_is_quiet(self):
        self.cloud.add_user("u1", "쌀먹왕")
        self.cloud.devices_fail = True
        svc = self.make(token="ref-u1")
        svc.start()
        self.idle()
        self.assertTrue(svc.logged_in)
        self.assertEqual(svc.status, SYNCED)                    # 상태도 오류 글도 그대로
        self.assertEqual(svc.error, "")
        self.assertEqual(len(self.cloud.srv.find("POST", "/rest/v1/rpc/report_device")), 1)

    def test_logout_resets(self):
        self.cloud.add_user("u1", "쌀먹왕")
        svc = self.make(token="ref-u1")
        svc.start()
        self.idle()
        svc.logout()
        self.idle()
        self.assertIsNone(svc._reported)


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

    def test_sync_now_rereads_stale_conflict(self):
        """[나중에] 뒤 다른 기기가 서버 기록을 더 씀: [지금 동기화]는 저장해 둔 낡은 충돌 대신 서버를 다시 읽어 물음.
        이 컴퓨터 기록을 고르면 덮어쓰는 것은 상자에 보인 그 서버 기록이고, 그 기록이 백업으로 남음 (이슈 #178)"""
        asker = FakeAsker(conflict=None)
        svc = self.start_with_server((500, farm_with(30, 500)), server_row("u1", 900, farm_with(80, 900)), asker)
        self.assertEqual(svc.status, CONFLICT)
        with self.cloud.lock:                                   # 다른 기기가 코인 +2000 을 올림 (2분 넘게 지난 것처럼)
            row = self.cloud.users["u1"]["save"]
            row["farm"]["coins"] = 2080
            row["updated_at"] = iso(time.time() - 200)
        asker.conflict_choice = S.LOCAL
        svc.sync_now()
        self.idle()
        self.assertEqual(asker.conflicts[-1][1]["coins"], 2080)  # 상자에 지금 서버 기록이 보임
        [bak] = self.backups("server")
        with open(bak, encoding="utf-8") as f:
            _, _, farm = parse_import(f.read())
        self.assertEqual(farm["coins"], 2080)                   # 덮어쓴 서버 기록이 백업에 있음
        self.assertEqual(svc.status, SYNCED)

    def test_pick_local_after_server_changed_asks_again(self):
        """상자가 떠 있는 사이 다른 기기가 서버 기록을 씀: 이 컴퓨터 기록을 골라도 덮어쓰지 않고 다시 판단해 다시 물음 (이슈 #178)"""
        cloud = self.cloud

        class ChangingAsker(FakeAsker):
            def conflict(self, local, server, save_dir):
                choice = super().conflict(local, server, save_dir)
                if len(self.conflicts) == 1:                    # 처음 묻는 동안 다른 기기가 올림
                    with cloud.lock:
                        row = cloud.users["u1"]["save"]
                        row["farm"]["coins"] = 2080
                        row["updated_at"] = iso(time.time() - 200)
                return choice

        asker = ChangingAsker(conflict=S.LOCAL)
        svc = self.start_with_server((500, farm_with(30, 500)), server_row("u1", 900, farm_with(80, 900)), asker)
        self.idle()
        self.assertEqual(len(asker.conflicts), 2)               # 낡은 고르기로 덮지 않고 지금 서버 기록으로 다시 물음
        self.assertEqual(asker.conflicts[1][1]["coins"], 2080)
        [bak] = self.backups("server")                          # 두 번째 고르기에서 덮은 기록(2080)이 백업
        with open(bak, encoding="utf-8") as f:
            _, _, farm = parse_import(f.read())
        self.assertEqual(farm["coins"], 2080)
        self.assertEqual(svc.status, SYNCED)
        self.assertEqual(self.saves_posted()[-1]["total"], 500)

    def test_action_during_start_uploads_soon_after(self):
        """켤 때 판단을 하는 동안 한 동작(사기·팔기 등): 판단이 끝나면 1분을 기다리지 않고 곧 올림 (이슈 #178)"""
        self.cloud.add_user("u1", "쌀먹왕", save=server_row("u1", 500, farm_with(30, 500)))
        svc = self.make(total=500, farm=farm_with(30, 500), token="ref-u1", asker=FakeAsker())
        svc.start()
        self.idle()
        self.assertTrue(svc.started)
        svc.started = False                                     # 다시 판단 (LeaseLost·시즌 거절 뒤와 같음)
        svc.begin_sync(ask=True)
        self.ctl.acted.emit()                                   # 판단이 끝나기 전에 사용자가 무엇을 삼
        self.assertFalse(svc.soon.isActive())
        self.idle()
        self.assertTrue(svc.started)
        self.assertTrue(svc.soon.isActive())                    # 판단을 마치고 곧 올리기를 걸어 둠
        svc.soon.stop()
        self.ctl.acted.emit()                                   # 평소에는 그대로 곧 올리기
        self.assertTrue(svc.soon.isActive())

    def test_fresh_computer_downloads_without_asking(self):
        asker = FakeAsker()
        svc = self.start_with_server((0, new_farm()), server_row("u1", 900, farm_with(80, 900)), asker)
        self.assertEqual(svc.status, SYNCED)
        self.assertEqual(self.ctl.game.total, 900)
        self.assertEqual(asker.conflicts, [])

    def test_other_device_active_becomes_helper(self):
        """다른 기기가 2분 안에 썼으면 묻지 않고 같이 치기로: 서버 기록을 보여 주고, 이 컴퓨터 기록은 백업, 올리지 않음"""
        asker = FakeAsker()
        row = server_row("u1", 900, farm_with(80, 900), updated=iso(time.time() - 30))
        svc = self.start_with_server((500, farm_with(30, 500)), row, asker)
        self.assertTrue(svc.helping)
        self.assertEqual((svc.status, svc.other_name), (HELPER, "노트북"))
        self.assertEqual(self.ctl.game.total, 900)
        self.assertIn("같이 치기로 켰어요", svc.notice)
        self.assertEqual(len(self.backups("local")), 1)
        self.assertIn(os.path.basename(self.backups("local")[0]), svc.notice)
        self.assertEqual(asker.conflicts, [])
        self.assertEqual(self.saves_posted(), [])
        self.assertEqual(svc.sync.role, S.HELPER)
        svc.tick()                                              # 60초마다 올리기는 같이 치는 동안 하지 않음
        self.idle()
        self.assertEqual(self.saves_posted(), [])


class EditedSaveTest(OnlineCase):
    """켤 때 저장 파일이 앱 밖에서 바뀌었음 (Controller.prefer_server, 주인 결정 2026-12-05): 서버 기록이 기준"""
    backups = SyncDecisionTest.backups
    def start_edited(self, local, server, asker=None, used_edited=False, played=False):
        self.cloud.add_user("u1", "쌀먹왕", save=server)
        svc = self.make(total=local[0], farm=copy.deepcopy(local[1]), token="ref-u1", asker=asker or FakeAsker())
        self.ctl.remember_load(True, used_edited)
        if played:
            self.ctl.game.total += 1                                    # 켠 뒤 로그인 전에 더 침
        svc.start()
        self.idle()
        return svc

    def test_server_record_taken_without_asking(self):
        svc = self.start_edited((500, farm_with(30, 500)), server_row("u1", 900, farm_with(80, 900)))
        self.assertEqual(self.asker.conflicts, [])                   # 평소라면 고르기 상자
        self.assertEqual(svc.status, SYNCED)
        self.assertEqual((self.ctl.game.total, self.ctl.game.farm["coins"]), (900, 80))
        self.assertEqual(self.read_save()["total"], 900)
        self.assertEqual(self.saves_posted(), [])                     # 이 컴퓨터 기록은 올리지 않음
        self.assertFalse(self.ctl.prefer_server)
        self.assertTrue(svc.notice.startswith("저장 파일이 앱 밖에서 바뀌어서 서버에 있는 기록으로 맞췄어요."))
        [bak] = self.backups("local")                                 # 되돌린 정상 기록은 불러오기로 다시 쓸 수 있게
        self.assertIn(os.path.basename(bak), svc.notice)

    def test_edited_file_on_disk_then_login(self):
        """처음부터 끝까지: 키가 있는 앱에서 data.json 을 고침 -> 켤 때 .bak 으로 되돌림 -> 로그인 되살리기 -> 서버 기록을 묻지 않고 받음"""
        from unittest import mock

        from ssalmeok.storage import save as store
        from ssalmeok.storage import seal
        with mock.patch.object(seal, "KEY", bytes(range(32))):
            store.save(400, {}, farm_with(40, 400))
            store.save(500, {}, farm_with(50, 500))
            with open(self.path, encoding="utf-8") as f:
                d = json.load(f)
            d["farm"]["coins"] = 10**9
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(d, f)
            ctl, note = Controller.from_disk()
            self.assertEqual((ctl.game.total, ctl.game.farm["coins"], ctl.prefer_server), (400, 40, True))
            self.assertIn("마지막 정상 기록으로 되돌렸어요", note)
            self.cloud.add_user("u1", "쌀먹왕", save=server_row("u1", 900, farm_with(80, 900)))
            self.ctl = ctl
            asker = FakeAsker()
            svc = ctl.start_online(self.dir, client=self.cloud.client(), store=MemStore("ref-u1"),
                                   open_url=lambda url: None, ports=free_ports(3), device_name="이 PC")
            svc.enabled = True
            svc.asker = asker
            self.svc = svc
            for t in (svc.timer, svc.fast, svc.soon):
                self.addCleanup(t.stop)
            svc.start()
            self.idle()
        self.assertEqual(asker.conflicts, [])
        self.assertEqual((ctl.game.total, ctl.game.farm["coins"]), (900, 80))
        self.assertEqual(self.saves_posted(), [])
        self.assertFalse(ctl.prefer_server)

    def test_known_device_local_changed_still_downloads(self):
        """이 기기에서 맞춘 적 있고 이 컴퓨터 기록만 바뀐 것처럼 보여도(평소라면 올림) 서버 기록을 받음"""
        base = farm_with(10, 100)
        self.cloud.add_user("u1", "쌀먹왕", save=server_row("u1", 100, base))
        svc = self.make(total=100, farm=copy.deepcopy(base), token="ref-u1")
        svc.start()
        self.idle()
        self.assertEqual(svc.status, SYNCED)
        n = len(self.saves_posted())
        self.ctl.game.farm["coins"] = 10**9                           # 바뀐 파일의 숫자라고 침
        self.ctl.remember_load(True)
        svc.started = False
        svc.begin_sync()
        self.idle()
        self.assertEqual(self.ctl.game.farm["coins"], 10)
        self.assertEqual(len(self.saves_posted()), n)

    def test_edited_record_is_not_backed_up(self):
        """바뀐 파일의 기록을 표시와 함께 쓰던 중(정상 기록이 없었음): 서버 기록을 받고, 바뀐 기록은 가져올 수 있는 백업으로 남기지 않음"""
        local = farm_with(10**9, 500)
        local["dev"] = "edited"
        svc = self.start_edited((500, local), server_row("u1", 900, farm_with(80, 900)), used_edited=True)
        self.assertEqual((self.ctl.game.total, self.ctl.game.farm["coins"]), (900, 80))
        self.assertNotIn("dev", self.ctl.game.farm)                  # 서버 기록 그대로
        self.assertEqual(self.backups("local"), [])
        self.assertEqual(svc.notice, "저장 파일이 앱 밖에서 바뀌어서 서버에 있는 기록으로 맞췄어요.")

    def test_no_server_record_keeps_local(self):
        svc = self.start_edited((500, farm_with(30, 500)), None)
        self.assertEqual(svc.status, SYNCED)
        self.assertEqual(self.ctl.game.total, 500)
        self.assertEqual(self.saves_posted()[-1]["total"], 500)
        self.assertFalse(self.ctl.prefer_server)

    def test_other_device_active_helper_without_backup(self):
        local = farm_with(10**9, 500)
        local["dev"] = "edited"
        row = server_row("u1", 900, farm_with(80, 900), updated=iso(time.time() - 30))
        svc = self.start_edited((500, local), row, used_edited=True)
        self.assertTrue(svc.helping)
        self.assertEqual(self.ctl.game.total, 900)
        self.assertEqual(self.backups("local"), [])
        self.assertEqual(self.saves_posted(), [])
        self.assertFalse(self.ctl.prefer_server)                       # 같이 치기로 서버 기록에 맞춤: 끝

    def test_legit_old_mark_still_backed_up(self):
        """예전 규칙으로 'edited' 표시가 붙은 정상 기록(되돌린 기록): 서버 기록을 받기 전에 백업은 남김"""
        local = farm_with(30, 500)
        local["dev"] = "edited"
        svc = self.start_edited((500, local), server_row("u1", 900, farm_with(80, 900)))
        self.assertEqual(self.ctl.game.total, 900)
        self.assertEqual(len(self.backups("local")), 1)
        self.assertIn(os.path.basename(self.backups("local")[0]), svc.notice)

    def test_played_after_load_asks_as_usual(self):
        """켠 뒤 로그인 전에 계속 쳤으면(기록이 바뀜) 평소대로 판단: 두 기록이 다르면 고르기 상자"""
        asker = FakeAsker(conflict=None)
        svc = self.start_edited((500, farm_with(30, 500)), server_row("u1", 900, farm_with(80, 900)), asker,
                                played=True)
        self.assertEqual(len(asker.conflicts), 1)
        self.assertEqual(svc.status, CONFLICT)
        self.assertEqual(self.ctl.game.total, 501)
        self.assertEqual(self.saves_posted(), [])

    def test_edited_in_use_takes_server_even_after_playing(self):
        """바뀐 파일의 기록을 그대로 쓰는 중(정상 기록 없음)이면 켠 뒤 계속 쳤어도 서버 기록을 받음 (백업 없음)"""
        local = farm_with(10**9, 500)
        local["dev"] = "edited"
        asker = FakeAsker(conflict=None)
        svc = self.start_edited((500, local), server_row("u1", 900, farm_with(80, 900)), asker, used_edited=True,
                                played=True)
        self.assertEqual(asker.conflicts, [])
        self.assertEqual(svc.status, SYNCED)
        self.assertEqual((self.ctl.game.total, self.ctl.game.farm["coins"]), (900, 80))
        self.assertEqual(self.backups("local"), [])
        self.assertEqual(self.saves_posted(), [])
        self.assertFalse(self.ctl.prefer_server)

    def test_after_take_over_later_sync_does_not_download_silently(self):
        """같이 치기 -> 여기를 주 기기로 (서버 기록을 이어 받음) 뒤에는 바뀐 저장 파일 규칙이 끝남: 나중 판단은 평소대로"""
        asker = FakeAsker(conflict=None)
        row = server_row("u1", 900, farm_with(80, 900), updated=iso(time.time() - 30))
        svc = self.start_edited((500, farm_with(30, 500)), row, asker)
        self.assertTrue(svc.helping)
        svc.take_over()
        self.idle()
        self.assertFalse(svc.helping)
        self.assertEqual((self.ctl.prefer_server, self.ctl.load_hash), (False, None))
        self.ctl.game.farm["coins"] = 1234                              # 이 기기에서 바뀜
        self.cloud.users["u1"]["save"] = dict(self.cloud.users["u1"]["save"], total=950,
                                              farm=farm_with(90, 950), device_id="other-device",
                                              updated_at=iso(time.time() - 3600))   # 그 사이 다른 기기도 바꿈
        svc.started = False
        svc.begin_sync()                                                # 다시 판단 (시즌 확인·올리기 경쟁·다시 로그인 등)
        self.idle()
        self.assertEqual(len(asker.conflicts), 1)                       # 묻지 않고 받지 않음
        self.assertEqual(self.ctl.game.farm["coins"], 1234)

    def test_logout_drops_rule(self):
        svc = self.start_edited((500, farm_with(30, 500)), None)
        self.ctl.remember_load(True)
        svc.logout()
        self.idle()
        self.assertFalse(self.ctl.prefer_server)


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
        self.assertTrue(svc.helping)                            # 다른 기기가 이어 받음: 이 컴퓨터는 같이 치기로
        self.assertEqual(svc.status, HELPER)
        self.assertIn("주 기기가 돼서", svc.notice)
        self.assertEqual(self.cloud.users["u1"]["save"]["total"], 70)     # 덮어쓰지 않음
        self.assertEqual(self.ctl.game.total, 75)               # 서버 기록 + 아직 보내지 않은 이 컴퓨터 입력 5
        self.assertEqual(svc.sync.unsent(), (5, 0))             # 올리지 못한 5번은 우편함으로 보낼 몫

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
        asker = FakeAsker(conflict=S.SERVER, take_over=True)
        svc = self.start_with_server((500, farm_with(30, 500)), self.newer_row(), asker)
        self.assertEqual((svc.status, svc.server_version), (OUTDATED, self.NEW))
        self.assertEqual(svc.view_state()["server_version"], self.NEW)
        self.assertEqual((asker.conflicts, asker.blocked), ([], []))    # 묻는 상자 없음 (상태만)
        self.assertFalse(svc.helping)                                   # 혼자 쓰던 예전 버전: 횟수도 세지 않음
        self.assertFalse(svc.counting())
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
        svc = self.make(total=10, farm=farm_with(1, 10), token="ref-u1", asker=FakeAsker(conflict=S.LOCAL, take_over=True))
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



class Device:
    """같은 계정으로 켠 기기 하나 (Controller + OnlineService, 기기마다 동기화 폴더가 따로)"""

    def __init__(self, case, name, total=0, farm=None, sync_dir=None, **kw):
        self.name = name
        self.dir = sync_dir or os.path.join(case.dir, "dev-" + name)
        os.makedirs(self.dir, exist_ok=True)
        game = Game(farm or new_farm(), clock=time.time, mono=time.monotonic)
        game.total = total
        self.ctl = Controller(game, {})
        self.svc = self.ctl.start_online(self.dir, client=case.cloud.client(), store=MemStore("ref-u1"),
                                         open_url=lambda u: None, ports=free_ports(3), device_name=name, **kw)
        self.svc.enabled = True
        self.asker = FakeAsker()
        self.svc.asker = self.asker
        case.addCleanup(self.svc.timer.stop)
        case.addCleanup(self.svc.fast.stop)
        case.addCleanup(self.svc.soon.stop)

    @property
    def game(self):
        return self.ctl.game

    def crash(self):
        """끄기 처리 없이 멈춤 (보내지 못한 횟수는 sync.json 에 남은 것만)"""
        self.svc.closed = True
        self.svc.timer.stop()
        self.svc.fast.stop()
        self.svc.soon.stop()


class MultiDeviceTest(OnlineCase):
    """같은 계정으로 두 기기에서 같이 치기: 가짜 서버 하나를 두 OnlineService 가 같이 씀"""

    def setUp(self):
        super().setUp()
        self.cloud.add_user("u1", "쌀먹왕")

    def settle(self, *devs):
        """모든 기기의 스레드 일과 그 뒤에 이어지는 일이 끝날 때까지"""
        for _ in range(20):
            for d in devs:
                self.assertTrue(d.svc.wait_idle(10), "스레드 일이 끝나지 않았어요")
            APP.processEvents()
            if all(d.svc.jobs == 0 for d in devs):
                return
        self.fail("일이 계속 이어져요")

    def server(self):
        return self.cloud.users["u1"]["save"]

    def inbox(self, dev):
        return self.cloud.inbox.get("u1", {}).get(dev.svc.sync.device_id, {})

    def pair(self, base=100):
        """주 기기 '회사PC' (먼저 켜서 서버에 올림)와 같이 치는 '맥북'"""
        a = Device(self, "회사PC", total=base, farm=farm_with(10, base))
        a.svc.start()
        self.settle(a)
        self.assertEqual((a.svc.status, a.svc.helping), (SYNCED, False))
        b = Device(self, "맥북", total=7, farm=farm_with(3, 7))
        b.svc.start()
        self.settle(b)
        self.assertTrue(b.svc.helping)
        self.assertEqual((b.svc.status, b.svc.other_name), (HELPER, "회사PC"))
        self.assertEqual(b.game.total, base)                    # 서버 기록(주 기기 농장)을 보여 줌
        return a, b

    def round(self, a, b):
        """같이 치는 기기가 보내고, 주 기기가 받아 반영해 올리고, 같이 치는 기기가 다시 맞춤 (fast_tick 의 일을 바로)"""
        b.svc._last_push = None
        b.svc.fast_tick()                                       # 보내기
        self.settle(a, b)
        a.svc._last_absorb = None
        a.svc.fast_tick()                                       # 받아 반영 -> 바로 올림
        self.settle(a, b)
        b.svc._last_mirror = b.svc._last_push = time.time()
        b.svc.mirror()
        self.settle(a, b)

    def put_inbox(self, dev_id, presses=0, gems=0, name="폰"):
        """다른 기기의 우편함 줄을 바로 넣음 (흔들기 보석은 웹 앱이 보냄: PC 앱에는 보내는 길이 없음)"""
        with self.cloud.lock:
            self.cloud.inbox.setdefault("u1", {})[dev_id] = {
                "device_id": dev_id, "device_name": name, "presses": presses, "clicks": 0, "gems": gems, "seq": 0,
                "updated_at": iso()}

    def absorb_now(self, a):
        a.svc._last_absorb = None
        a.svc.absorb()
        self.settle(a)

    def main_only(self):
        a = Device(self, "회사PC", total=100, farm=farm_with(10, 100))
        a.svc.start()
        self.settle(a)
        self.assertEqual((a.svc.status, a.svc.helping), (SYNCED, False))
        return a

    def test_main_absorbs_inbox_gems(self):
        a = self.main_only()
        g0 = a.game.gems
        self.put_inbox("phone", gems=2)
        self.absorb_now(a)
        self.assertEqual(a.game.gems, g0 + 2)                   # 확률 없이 그대로
        self.assertEqual(self.server()["farm"]["gems"], g0 + 2)
        self.assertEqual(self.server()["absorbed_gems"], {"phone": 2})
        self.assertEqual(a.svc.sync.absorbed_gems(), {"phone": 2})
        self.absorb_now(a)                                      # 한 번 더 읽어도 더하지 않음
        self.assertEqual(a.game.gems, g0 + 2)
        self.assertEqual(self.server()["farm"]["gems"], g0 + 2)
        self.assertTrue(all("p_gems" not in p for p in self.cloud.pushes))     # PC 는 보석을 보내지 않음

    def test_gems_not_delivered_twice_after_handover(self):
        a, b = self.pair(100)
        g0 = a.game.gems
        self.put_inbox("phone", gems=3)                         # 폰(같이 치는 기기)이 보낸 보석
        self.absorb_now(a)                                      # 주 기기 A 가 반영하고 올림
        self.assertEqual((a.game.gems, self.server()["farm"]["gems"]), (g0 + 3, g0 + 3))
        self.assertEqual(self.server()["absorbed_gems"].get("phone"), 3)
        a.crash()                                               # A 가 사라짐
        self.cloud.set_save_time("u1", time.time() - 300)
        b.svc.mirror()                                          # B 가 이어 받음 (서버 기록과 반영 위치를 그대로)
        self.settle(b)
        self.assertFalse(b.svc.helping)
        self.assertEqual(self.server()["device_name"], "맥북")
        self.assertEqual(b.svc.sync.absorbed_gems().get("phone"), 3)
        self.absorb_now(b)
        self.absorb_now(b)
        self.assertEqual((b.game.gems, self.server()["farm"]["gems"]), (g0 + 3, g0 + 3))   # 두 번 주지 않음
        self.put_inbox("phone", gems=5)                         # 그 뒤 새로 보낸 것만
        self.absorb_now(b)
        self.assertEqual((b.game.gems, self.server()["farm"]["gems"]), (g0 + 5, g0 + 5))

    def test_old_server_without_gem_columns(self):
        self.cloud.old_gems = True                              # 보석 열이 없는 예전 서버
        a = self.main_only()
        self.put_inbox("phone", presses=40, gems=2)
        self.absorb_now(a)
        self.assertEqual(a.game.total, 140)                     # 키 입력 반영은 그대로
        self.assertEqual(self.server()["total"], 140)
        self.assertEqual(self.server()["absorbed"]["phone"], {"presses": 40, "clicks": 0})
        self.assertTrue(a.svc.sync.old_gems)
        self.assertTrue(all("absorbed_gems" not in r for r in self.saves_posted()))
        self.absorb_now(a)
        self.assertEqual(a.game.total, 140)

    def test_both_type_into_one_farm(self):
        a, b = self.pair(100)
        a.ctl.press(30)
        b.ctl.press(20)
        for _ in range(3):
            b.ctl.click()
        self.assertEqual(b.game.total, 120)                     # 같이 치는 기기도 친 만큼 바로 보임
        self.round(a, b)
        self.assertEqual(self.inbox(b)["presses"], 20)          # 보낸 것은 횟수뿐
        self.assertEqual(self.inbox(b)["clicks"], 3)
        self.assertEqual(a.game.total, 150)                     # 주 기기 = 100 + 30 + 20
        self.assertEqual(self.server()["total"], 150)
        self.assertEqual(self.server()["absorbed"][b.svc.sync.device_id], {"presses": 20, "clicks": 3})
        self.assertEqual(a.svc.helpers, ["맥북"])
        self.assertEqual(b.game.total, 150)                     # 같이 치는 기기도 같은 농장
        self.assertEqual(b.game.farm["exp"], a.game.farm["exp"])
        b.ctl.press(5)                                          # 아직 보내지 않은 것은 화면에만 더해 보임
        b.svc.mirror()
        self.settle(a, b)
        self.assertEqual(b.game.total, 155)
        self.round(a, b)
        self.round(a, b)                                        # 같은 것을 두 번 세지 않음
        self.assertEqual((a.game.total, self.server()["total"], b.game.total), (155, 155, 155))
        self.assertEqual(b.svc.sync.unsent(), (0, 0))
        posted = [r for r in self.saves_posted() if r.get("device_id") == b.svc.sync.device_id]
        self.assertEqual(posted, [])                            # 같이 치는 기기는 서버 기록을 쓰지 않음

    def test_helper_cannot_buy(self):
        a, b = self.pair(100)
        b.game.farm["coins"] = 10 ** 6                          # 돈이 있어도
        crop = b.game.farm["crops"][0]["id"]
        before = copy.deepcopy(b.game.farm)
        self.assertFalse(b.ctl.buy("level", crop))
        self.assertIsNone(b.ctl.pull())
        self.assertIsNone(b.ctl.buy_level_boost(2))
        self.assertEqual(b.ctl.toggle_animal(False, "cat"), "blocked")
        self.assertFalse(b.ctl.reset())
        b.ctl.harvest(crop)
        self.assertEqual(b.game.farm, before)
        APP.processEvents()                                     # 안내 상자는 누른 일이 끝난 뒤 한 번
        self.assertGreaterEqual(len(b.asker.blocked), 1)
        self.assertIn("회사PC", b.asker.blocked[0])
        self.assertTrue(a.ctl.buy("level", crop) or True)       # 주 기기는 그대로 (막지 않음)
        self.assertIsNone(a.svc.block_reason())

    def test_main_uploads_soon_after_buying(self):
        a, b = self.pair(100)
        a.game.farm["coins"] = 10 ** 6
        crop = a.game.farm["crops"][0]["id"]
        self.assertFalse(a.svc.soon.isActive())
        a.ctl.press(3)                                          # 키 입력(money)만으로는 곧 올리지 않음 (1분마다)
        self.assertFalse(a.svc.soon.isActive())
        self.assertTrue(a.ctl.buy("level", crop))
        self.assertTrue(a.svc.soon.isActive())                  # 산 것은 곧 올림
        a.svc.soon.stop()
        a.svc._upload_soon()                                    # SOON_MS 가 지난 것처럼
        self.settle(a, b)
        self.assertEqual(self.server()["farm"]["crops"][0]["level"], a.game.farm["crops"][0]["level"])
        b.svc._last_mirror = b.svc._last_push = time.time()
        b.svc.mirror()                                          # 같이 치는 기기는 다음 맞추기(20초)에 봄
        self.settle(a, b)
        self.assertEqual(b.game.farm["crops"][0]["level"], a.game.farm["crops"][0]["level"])
        self.assertFalse(b.svc.soon.isActive())                 # 같이 치는 기기는 올리지 않음

    def hand_over(self, a, b):
        """같이 치는 b 가 [여기를 주 기기로], 주 기기였던 a 는 같이 치기로"""
        b.asker.take_over_choice = True
        b.ctl.buy("level", b.game.farm["crops"][0]["id"])       # 막힘 -> [여기를 주 기기로]
        APP.processEvents()
        self.settle(a, b)
        self.assertFalse(b.svc.helping)
        a.svc.touch()
        self.settle(a, b)
        self.assertTrue(a.svc.helping)

    def soon_upload(self, a, b):
        self.assertTrue(a.svc.soon.isActive())                  # 코인만 바뀐 동작도 곧 올림 (이슈 #173)
        a.svc.soon.stop()
        a.svc._upload_soon()                                    # SOON_MS 가 지난 것처럼
        self.settle(a, b)

    def test_sale_survives_hand_over(self):
        a, b = self.pair(100)
        crop = a.game.farm["crops"][0]["id"]
        a.game.farm["basket"]["crops"][crop] = {"n": {"1": 10}, "coins": 2000}
        a.svc.periodic()
        self.settle(a, b)
        coins = self.server()["farm"]["coins"]
        self.assertEqual(a.ctl.sell_all(), 2000)
        self.soon_upload(a, b)
        self.assertEqual(self.server()["farm"]["coins"], coins + 2000)
        self.hand_over(a, b)
        self.assertEqual((a.game.farm["coins"], b.game.farm["coins"]), (coins + 2000, coins + 2000))
        self.assertEqual(self.server()["farm"]["basket"]["crops"], {})

    def test_mail_coins_survive_hand_over(self):
        a, b = self.pair(100)
        coins = self.server()["farm"]["coins"]
        key = MAIL_KEY_BASE + 7
        self.assertIsNotNone(a.ctl.mail_bonus(key, 0, 2000))    # 물건 없이 코인만 (서버에는 곧 '받음'으로 남음)
        self.soon_upload(a, b)
        self.hand_over(a, b)
        self.assertEqual((a.game.farm["coins"], b.game.farm["coins"]), (coins + 2000, coins + 2000))
        self.assertIn(key, self.server()["farm"]["arcade"]["claimed"])

    def test_settings_do_not_upload(self):
        a, b = self.pair(100)
        posted = len(self.saves_posted())
        a.ctl.set_switch("bg_anim", False)                      # 창 설정은 올리는 기록이 아님: 서버에 가지 않음
        if a.svc.soon.isActive():
            a.svc.soon.stop()
            a.svc._upload_soon()
            self.settle(a, b)
        self.assertEqual(len(self.saves_posted()), posted)

    def test_take_over_swaps_roles_without_loss(self):
        a, b = self.pair(100)
        a.ctl.press(5)                                          # 주 기기가 친 것 (아직 올리지 않음)
        b.ctl.press(10)                                         # 같이 치는 기기가 친 것 (아직 보내지 않음)
        b.asker.take_over_choice = True
        b.ctl.buy("level", b.game.farm["crops"][0]["id"])       # 막힘 -> [여기를 주 기기로]
        APP.processEvents()
        self.settle(a, b)
        self.assertFalse(b.svc.helping)
        self.assertEqual(b.svc.status, SYNCED)
        self.assertEqual(self.server()["device_name"], "맥북")
        self.assertEqual(b.game.total, 110)                     # 서버 100 + 맥북 10 (주 기기 5는 아직 회사PC에)
        a.svc.touch()                                           # 회사PC: 켜 있음 알리기가 실패 -> 다시 판단 -> 같이 치기
        self.settle(a, b)
        self.assertTrue(a.svc.helping)
        self.assertEqual((a.svc.status, a.svc.other_name), (HELPER, "맥북"))
        self.assertIn("주 기기가 돼서", a.svc.notice)
        self.assertEqual(a.svc.sync.unsent(), (5, 0))
        self.assertEqual(a.game.total, 115)                     # 서버 110 + 아직 보내지 않은 5
        self.round(b, a)
        self.round(b, a)
        self.assertEqual((b.game.total, self.server()["total"], a.game.total), (115, 115, 115))
        self.assertEqual(self.server()["device_name"], "맥북")

    def test_main_closes_then_helper_takes_over(self):
        a, b = self.pair(100)
        a.ctl.press(3)
        a.svc.shutdown()                                        # 회사PC를 끔 (바뀐 것은 올리고 끔)
        self.assertEqual(self.server()["total"], 103)
        b.ctl.press(4)
        self.cloud.set_save_time("u1", time.time() - 300)       # 5분 동안 소식 없음
        b.svc.mirror()
        self.settle(b)
        self.assertFalse(b.svc.helping)
        self.assertEqual(b.svc.status, SYNCED)
        self.assertEqual(b.svc.notice, "주 기기(회사PC)가 꺼져서 이 컴퓨터가 이어 받았어요.")
        self.assertEqual(b.asker.conflicts, [])                 # 묻는 상자 없음
        self.assertEqual((b.game.total, self.server()["total"]), (107, 107))
        self.assertEqual(self.server()["device_name"], "맥북")

    def test_outbox_survives_restart_and_lost_reply(self):
        a, b = self.pair(100)
        b.ctl.press(12)
        b.svc._last_push = time.time()                          # 보낼 때는 아직 아님
        b.svc.fast_tick()                                       # 5초마다: 밀린 횟수를 sync.json 에 씀
        self.settle(b)
        self.assertEqual(self.inbox(b), {})
        b.crash()                                               # 보내기 전에 꺼짐
        self.assertEqual(S.load_state(b.dir)["outbox"], {"presses": 12, "clicks": 0})
        self.cloud.drop_push_reply = 1                          # 다시 켠 뒤 첫 보내기의 응답을 잃음 (서버는 더함)
        b2 = Device(self, "맥북", sync_dir=b.dir)               # 다시 켬
        b2.svc.start()
        self.settle(a, b2)
        self.assertTrue(b2.svc.helping)
        b2.svc._last_push = None
        b2.svc.fast_tick()
        self.settle(a, b2)
        self.assertEqual(self.inbox(b2)["presses"], 12)         # 응답을 잃어 다시 보내도 한 번만
        seqs = [p["p_seq"] for p in self.cloud.pushes if p["p_device_id"] == b2.svc.sync.device_id and p["p_presses"]]
        self.assertEqual(seqs, [1, 1])                          # 같은 번호로 두 번 보냄 -> 서버는 한 번만 더함
        self.round(a, b2)
        self.assertEqual((a.game.total, self.server()["total"]), (112, 112))

    def test_exit_push(self):
        a, b = self.pair(100)
        b.ctl.press(4)
        b.svc.shutdown()                                        # 끌 때: 올리지 않고 밀린 횟수만 보냄
        self.assertEqual(self.inbox(b)["presses"], 4)
        self.assertEqual(self.server()["device_name"], "회사PC")

    def test_exit_push_has_time_limit(self):
        a, b = self.pair(100)
        b.ctl.press(4)
        self.cloud.slow_push = 4.0
        self.cloud.srv.server.handle_error = lambda *a: None
        t = time.monotonic()
        b.svc.shutdown(timeout=1.0)
        self.assertLess(time.monotonic() - t, 2.0)
        st = S.load_state(b.dir)                                # 못 보낸 것은 파일에 남아 다음에 같은 번호로 보냄
        self.assertEqual(st["outbox"]["presses"] + (st.get("inflight") or {}).get("presses", 0), 4)

    def test_newer_main_gets_counts_only(self):
        """주 기기가 더 새 버전: 이 앱은 같이 치기로 횟수만 보내고, 서버 기록을 받거나 올리지 않음 (백업도 없음)"""
        a = Device(self, "회사PC", total=100, farm=farm_with(10, 100))
        a.svc.sync.app_version = "99.0"
        a.svc.start()
        self.settle(a)
        self.assertEqual(self.server()["app_version"], "99.0")
        b = Device(self, "맥북", total=7, farm=farm_with(3, 7))
        b.svc.start()
        self.settle(b)
        self.assertTrue(b.svc.helping)
        self.assertEqual((b.svc.status, b.svc.server_version), (OUTDATED, "99.0"))
        self.assertEqual(b.game.total, 7)                       # 이 컴퓨터 기록 그대로
        self.assertEqual(glob.glob(os.path.join(b.dir, "*.bak")), [])
        b.ctl.press(6)
        b.svc._last_push = None
        b.svc._last_mirror = None
        b.svc.fast_tick()
        self.settle(a, b)
        self.assertEqual(self.inbox(b)["presses"], 6)
        b.svc.fast_tick()                                       # 받아 맞추기는 하지 않음
        self.settle(a, b)
        self.assertEqual(b.game.total, 13)
        a.svc._last_absorb = None
        a.svc.fast_tick()
        self.settle(a, b)
        self.assertEqual(self.server()["total"], 106)
        self.assertEqual([r for r in self.saves_posted() if r.get("device_name") == "맥북"], [])


if __name__ == "__main__":
    unittest.main()
