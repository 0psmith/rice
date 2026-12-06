"""실시간 초인종을 앱에 붙인 것(ui/live.py 의 LiveLink, ADR 0006 2단계) 테스트.
진짜 Supabase 에는 닿지 않습니다: 웹소켓은 tests/test_realtime.py 의 가짜 Realtime 서버(127.0.0.1, 평문 ws), REST 는 가짜 서버
(online_fake.FakeCloud). 초인종마다 그 뒤의 REST 읽기, 알림 중 조회 간격, 끊기면 원래 간격, 로그아웃·역할 바뀜, 끄기를 봅니다.
실행:  uv run python -m unittest discover -s tests -p test_live.py"""
import tempfile
import time
import unittest
from unittest import mock

from PySide6.QtCore import QObject, Signal

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from online_fake import iso
from test_online_service import FakeAsker, OnlineCase, farm_with, server_row
from test_policy import PolicySyncCase
from test_realtime import FakeRealtime, change_payload
from test_window import APP

from ssalmeok.net import realtime as rt  # noqa: E402
from ssalmeok.net import sync as S  # noqa: E402
from ssalmeok.ui import live as L  # noqa: E402
from ssalmeok.ui.arcade import MAIL_LIVE_MS, ArcadeService  # noqa: E402
from ssalmeok.ui.realtime import RealtimeBridge  # noqa: E402
from ssalmeok.ui.theme import consts  # noqa: E402
from ssalmeok.view.online import HELPER, LIVE_TIP, SYNCED, status_tip  # noqa: E402

CLOSED_WS = "ws://127.0.0.1:9/realtime/v1/websocket?apikey=anon&vsn=1.0.0"


def factory(url):
    """가짜 서버에 붙는 실시간 연결 (다시 연결을 빨리)"""
    def make(token):
        return RealtimeBridge(token=token, url=url, heartbeat_s=5, backoff_base=0.05, backoff_cap=0.2,
                              log=lambda m: None)
    return make


def until(cond, timeout=8.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        APP.processEvents()
        if cond():
            return True
        time.sleep(0.01)
    APP.processEvents()
    return bool(cond())


def broadcast(event, payload):
    return {"type": "broadcast", "event": event, "payload": payload}


class FakeLive(QObject):
    """LiveLink 흉내 (시그널과 살아 있는지만)"""
    rang = Signal(str, object)
    live_changed = Signal(str, bool)

    def __init__(self):
        super().__init__()
        self.policy_live = False
        self.user_live = False


# ---------- 순수 ----------
class PresenceApplyTest(unittest.TestCase):
    def test_state_then_diff(self):
        st = rt.presence_apply({}, "state", {"pc": {"metas": [{"phx_ref": "a", "role": "main"}]},
                                             "bad": "x", "empty": {"metas": []}})
        self.assertEqual(st, {"pc": [{"phx_ref": "a", "role": "main"}]})
        st = rt.presence_apply(st, "diff", {"joins": {"web": {"metas": [{"phx_ref": "b", "role": "helper"}]}},
                                            "leaves": {}})
        self.assertEqual(sorted(st), ["pc", "web"])
        st = rt.presence_apply(st, "diff", {"joins": {}, "leaves": {"pc": {"metas": [{"phx_ref": "a"}]}}})
        self.assertEqual(sorted(st), ["web"])
        self.assertEqual(rt.presence_apply(st, "diff", None), st)       # 모양이 틀리면 그대로


class BellTest(unittest.TestCase):
    def test_rings_are_collected_and_busy_retries(self):
        calls = []
        answers = [False, True]
        bell = L.Bell(lambda: calls.append(1) or answers.pop(0), delay_ms=10)
        with mock.patch.object(L, "RETRY_MS", 10):
            for _ in range(5):
                bell.ring()
            self.assertTrue(until(lambda: len(calls) == 2, 3))           # 바빠서(False) 한 번 더, 몰린 알림은 한 번
            APP.processEvents()
            time.sleep(0.05)
            APP.processEvents()
        self.assertEqual(len(calls), 2)
        self.assertFalse(bell.pending)


# ---------- OnlineService ----------
class LiveCase(OnlineCase):
    def setUp(self):
        super().setUp()
        self.rt = FakeRealtime()
        self.addCleanup(self.rt.close)

    def live(self, total=0, farm=None, token=None, url=None, asker=None):
        svc = self.make(total=total, farm=farm, token=token, asker=asker, realtime=factory(url or self.rt.url))
        self.addCleanup(svc.live.close, 0.2)
        # 기다리는 초인종이 테스트가 끝난 뒤 스레드 일을 시작하지 않게 (wait_idle 정리보다 먼저 돎)
        self.addCleanup(lambda: [b.stop() for b in (svc._bell_mirror, svc._bell_absorb, svc._bell_touch)])
        return svc

    def joins(self, topic):
        return self.rt.events("phx_join", topic)

    def gets(self, table):
        return sum(1 for r in self.cloud.srv.requests if r.method == "GET" and r.path == f"/rest/v1/{table}")

    def rpc(self, name):
        return sum(1 for r in self.cloud.srv.requests if r.path == f"/rest/v1/rpc/{name}")

    def settle(self):
        """스레드 일과 기다리는 초인종이 모두 끝날 때까지"""
        svc = self.svc
        for _ in range(50):
            self.idle()
            APP.processEvents()
            bells = (svc._bell_mirror, svc._bell_absorb, svc._bell_touch)
            if not any(b.pending for b in bells) and svc.jobs == 0:
                return
            time.sleep(0.05)
        self.fail("초인종 일이 끝나지 않았어요")


class OffTest(LiveCase):
    def test_injected_client_without_realtime_is_off(self):
        svc = self.make()
        svc.start()
        self.idle()
        self.assertFalse(svc.live.enabled)                              # 테스트의 가짜 서버는 실시간을 주지 않으면 연결하지 않음
        self.assertEqual(svc._absorb_every(), S.ABSORB_IDLE_EVERY)

    def test_unreachable_realtime_keeps_polling(self):
        self.cloud.add_user("u1", "쌀먹왕")
        svc = self.live(token="ref-u1", url=CLOSED_WS)
        svc.start()
        self.settle()
        self.assertEqual(svc.status, SYNCED)
        self.assertTrue(until(lambda: svc.live.state == rt.FAILED, 5))
        self.assertFalse(svc.live.user_live)
        self.assertEqual(svc._absorb_every(), S.ABSORB_IDLE_EVERY)      # 닿지 않으면 예전 간격 그대로
        self.assertNotIn(LIVE_TIP, status_tip(svc.view_state()))


class PolicyChannelTest(LiveCase):
    def test_policy_channel_without_login(self):
        svc = self.live()
        svc.start()
        self.idle()
        self.assertTrue(until(lambda: svc.live.policy_live))
        join = self.joins("realtime:policy")[-1]["payload"]
        self.assertTrue(join["config"]["private"])
        self.assertEqual(join["config"]["postgres_changes"], [])
        self.assertNotIn("access_token", join)                          # 로그인 안 함: 공개 키만
        self.assertEqual([d for d in self.rt.events("phx_join") if d["topic"].startswith("realtime:user:")], [])
        self.assertEqual(self.cloud.srv.requests, [])                   # REST 는 여전히 아무것도 묻지 않음
        got = []
        svc.live.rang.connect(lambda k, v: got.append((k, v)))
        self.rt.push("realtime:policy", "broadcast", broadcast("policy", {"version": 7}))
        self.assertTrue(until(lambda: got == [("policy", 7)]))

    def test_pet_sync_rings_on_policy(self):
        from ssalmeok.net.pets import PetCache
        from ssalmeok.ui.pet_sync import PetSync
        svc = self.live()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        ps = PetSync(self.ctl, cache=PetCache(tmp.name, self.cloud.client()))
        ps.attach_live()
        ps.bell.spread_ms = 0
        self.addCleanup(ps.stop)
        svc.start()
        self.assertTrue(until(lambda: svc.live.policy_live))
        self.assertTrue(ps.live_ok())
        before = ps.heads
        self.rt.push("realtime:policy", "broadcast", broadcast("policy", {"version": 5}))
        self.assertTrue(until(lambda: ps.heads == before + 1 and not ps.busy))


class MainDeviceTest(LiveCase):
    def start_main(self):
        self.cloud.add_user("u1", "쌀먹왕")
        svc = self.live(total=10, farm=farm_with(1, 10), token="ref-u1")
        svc.start()
        self.settle()
        self.assertEqual((svc.status, svc.helping), (SYNCED, False))
        self.assertTrue(until(lambda: svc.live.user_live))
        return svc

    def test_main_listens_inbox_only_and_absorbs(self):
        svc = self.start_main()
        join = self.joins("realtime:user:u1")[-1]["payload"]
        cfg = join["config"]
        self.assertEqual(cfg["postgres_changes"], [{"event": "*", "schema": "public", "table": "press_inbox",
                                                    "filter": "user_id=eq.u1"}])   # 주 기기는 saves 를 듣지 않음
        self.assertTrue(cfg["private"])
        self.assertEqual(cfg["presence"], {"enabled": True, "key": svc.sync.device_id})
        self.assertEqual(join["access_token"], "acc-u1")
        self.assertTrue(until(lambda: self.rt.events("presence", "realtime:user:u1")))
        track = self.rt.events("presence", "realtime:user:u1")[-1]["payload"]["payload"]
        self.assertEqual((track["role"], track["device"], track["name"]), ("main", svc.sync.device_id, "이 PC"))
        self.assertEqual(svc._absorb_every(), S.ABSORB_LIVE_EVERY)      # 알림 중: 2분
        self.assertIn(LIVE_TIP, status_tip(svc.view_state()))
        self.settle()
        n = self.gets("press_inbox")
        self.rt.push("realtime:user:u1", "postgres_changes", change_payload([1000], table="press_inbox"))
        self.assertTrue(until(lambda: self.gets("press_inbox") == n + 1))   # 알림 -> 곧 우편함 읽기
        self.settle()
        n = self.gets("press_inbox")
        self.rt.push("realtime:user:u1", "postgres_changes", change_payload([1000], table="saves"))
        time.sleep(0.5)
        self.settle()
        self.assertEqual(self.gets("press_inbox"), n)                   # 모르는 표 알림은 무시

    def test_drop_falls_back_then_refills(self):
        svc = self.start_main()
        self.settle()
        n = self.gets("press_inbox")
        self.rt.drop()
        self.assertTrue(until(lambda: not svc.live.user_live, 5))
        self.assertEqual(svc._absorb_every(), S.ABSORB_IDLE_EVERY)      # 끊기면 원래 간격
        self.assertTrue(until(lambda: svc.live.user_live, 8))            # 다시 들어감
        self.assertTrue(until(lambda: self.gets("press_inbox") > n))     # 놓친 것을 한 번 읽음
        self.assertEqual(svc._absorb_every(), S.ABSORB_LIVE_EVERY)

    def test_other_main_in_presence_touches(self):
        svc = self.start_main()
        self.settle()
        n = self.rpc("touch_save")
        self.rt.push("realtime:user:u1", "presence_state",
                     {"other-pc": {"metas": [{"phx_ref": "x", "role": "main", "device": "other-pc"}]}})
        self.assertTrue(until(lambda: self.rpc("touch_save") == n + 1))  # 이어 받겼는지 REST 로 확인
        self.settle()
        self.assertFalse(svc.helping)                                    # 서버 기록은 그대로 이 기기: 그대로 주 기기

    def test_token_refresh_reaches_joined_channels(self):
        svc = self.start_main()
        self.assertTrue(until(lambda: svc.live.policy_live and svc.live.user_live))
        # 정책 채널은 로그인 전(토큰 없이) 먼저 들어갈 수 있어, 로그인 토큰을 처음 알릴 수 있음: 그 뒤부터 셈
        svc.fast_tick()
        time.sleep(0.2)
        before = len(self.rt.events("access_token"))
        svc.fast_tick()
        time.sleep(0.2)
        self.assertEqual(len(self.rt.events("access_token")), before)   # 토큰이 그대로면 다시 보내지 않음
        svc.auth.session.access_token = "acc-u1-new"                     # REST 가 토큰을 새로 받은 것처럼
        svc.fast_tick()

        def fresh():
            return self.rt.events("access_token")[before:]
        self.assertTrue(until(lambda: {d["topic"] for d in fresh()} == {"realtime:policy", "realtime:user:u1"}))
        self.assertTrue(all(d["payload"]["access_token"] == "acc-u1-new" for d in fresh()))

    def test_logout_leaves_user_channel(self):
        svc = self.start_main()
        svc.logout()
        self.settle()
        self.assertTrue(until(lambda: self.rt.events("phx_leave", "realtime:user:u1")))
        self.assertIsNone(svc.live.user_name)
        self.assertFalse(svc.live.user_live)
        self.assertTrue(svc.live.policy_live)                            # 정책 알림은 그대로
        self.assertEqual(svc._absorb_every(), S.ABSORB_IDLE_EVERY)

    def test_shutdown_is_quick(self):
        svc = self.start_main()
        bridge = svc.live.bridge
        t0 = time.monotonic()
        svc.shutdown()
        self.assertLess(time.monotonic() - t0, 1.5)
        self.assertTrue(svc.live.closed)
        self.assertFalse(svc.live.user_live or svc.live.policy_live)
        self.assertTrue(until(lambda: bridge.client.state == rt.CLOSED, 3))


class HelperDeviceTest(LiveCase):
    def start_helper(self):
        row = server_row("u1", 900, farm_with(80, 900), device="other-pc", updated=iso(time.time() - 10))
        self.cloud.add_user("u1", "쌀먹왕", save=row)
        svc = self.live(total=500, farm=farm_with(30, 500), token="ref-u1", asker=FakeAsker())
        svc.start()
        self.settle()
        self.assertTrue(svc.helping)
        self.assertEqual(svc.status, HELPER)
        self.assertTrue(until(lambda: svc.live.saves_live))
        return svc

    def keep_main_alive(self):
        self.cloud.users["u1"]["save"]["updated_at"] = iso()

    def test_helper_listens_saves_and_mirrors(self):
        svc = self.start_helper()
        cfg = self.joins("realtime:user:u1")[-1]["payload"]["config"]
        self.assertEqual([c["table"] for c in cfg["postgres_changes"]], ["saves"])
        self.assertEqual(svc._mirror_every(), S.MIRROR_LIVE_EVERY)
        self.settle()
        n = self.gets("saves")
        self.keep_main_alive()
        self.rt.push("realtime:user:u1", "postgres_changes", change_payload([1000], table="saves"))
        self.assertTrue(until(lambda: self.gets("saves") == n + 1))      # 알림 -> 곧 서버 기록으로 맞춤
        self.settle()
        self.assertTrue(svc.helping)

    def test_main_gone_from_presence(self):
        svc = self.start_helper()
        self.settle()
        meta = {"phx_ref": "m1", "role": "main", "device": "other-pc"}
        self.rt.push("realtime:user:u1", "presence_state", {"other-pc": {"metas": [meta]}})
        self.assertTrue(until(lambda: svc.live._mains == {"other-pc"}))
        self.keep_main_alive()
        n = self.gets("saves")
        self.rt.push("realtime:user:u1", "presence_diff", {"joins": {}, "leaves": {"other-pc": {"metas": [meta]}}})
        self.assertTrue(until(lambda: svc.live.main_gone))
        self.assertTrue(until(lambda: self.gets("saves") == n + 1))      # 빠지면 바로 한 번 읽음
        self.settle()
        self.assertTrue(svc.helping)                                     # updated_at 이 2분 안: 아직 이어 받지 않음
        self.assertEqual(svc._mirror_every(), S.MIRROR_EVERY)            # 그 뒤는 원래 간격 (이어 받기가 늦지 않게)
        self.rt.push("realtime:user:u1", "presence_diff", {"joins": {"other-pc": {"metas": [meta]}}, "leaves": {}})
        self.assertTrue(until(lambda: not svc.live.main_gone))
        self.assertEqual(svc._mirror_every(), S.MIRROR_LIVE_EVERY)

    def test_take_over_switches_channel_to_main(self):
        svc = self.start_helper()
        self.settle()
        svc.take_over()
        self.settle()
        self.assertFalse(svc.helping)
        self.assertTrue(until(lambda: svc.live.inbox_live))
        self.assertTrue(self.rt.events("phx_leave", "realtime:user:u1"))
        cfg = self.joins("realtime:user:u1")[-1]["payload"]["config"]
        self.assertEqual([c["table"] for c in cfg["postgres_changes"]], ["press_inbox"])


# ---------- PetSync / ArcadeService (가짜 LiveLink) ----------
class PetSyncLiveTest(PolicySyncCase):
    def test_bell_and_interval(self):
        s = self.sync()
        fake = FakeLive()
        s.attach_live(fake)
        s.bell.spread_ms = 0
        s.check_now()
        self.wait(s)
        heads = s.heads
        fake.rang.emit("policy", s.version)                             # 이미 다 받은 번호: 묻지 않음
        APP.processEvents()
        self.assertFalse(s.bell.pending)
        fake.rang.emit("policy", None)                                  # 번호를 모르는 알림: 물음
        self.assertTrue(until(lambda: s.heads == heads + 1 and not s.busy))
        fake.policy_live = True
        self.assertFalse(s.tick())                                      # 알림이 살아 있음: 10분 안에는 묻지 않음
        self.assertEqual(s.heads, heads + 1)
        s._last_ask -= consts.POLICY_LIVE_MS / 1000
        self.assertTrue(s.tick())                                       # 10분이 지나면 물음
        self.wait(s)
        self.assertEqual(s.heads, heads + 2)
        fake.policy_live = False
        self.assertTrue(s.tick())                                       # 끊김: 1분마다
        self.wait(s)
        fake.live_changed.emit(L.POLICY, True)                          # 다시 들어감: 한 번 물음
        self.assertTrue(until(lambda: s.heads == heads + 4 and not s.busy))
        self.assertEqual(consts.POLICY_LIVE_MS, 10 * 60 * 1000)


class ArcadeLiveTest(LiveCase):
    def test_mail_bell_and_interval(self):
        self.cloud.add_user("u1", "쌀먹왕")
        svc = self.make(token="ref-u1")
        svc.start()
        self.idle()
        arc = ArcadeService(self.ctl)
        fake = FakeLive()
        arc.attach_live(fake)
        arc.mail_bell.spread_ms = arc.config_bell.spread_ms = 0
        n = self.rpc("mail_inbox")
        fake.rang.emit("mail", "ops")
        self.assertTrue(until(lambda: self.rpc("mail_inbox") == n + 1))
        self.idle()
        c = self.rpc("arcade_config")
        fake.rang.emit("policy", 3)                                     # 정책이 바뀜: 오락실 설정도 받음
        self.assertTrue(until(lambda: self.rpc("arcade_config") == c + 1))
        self.idle()
        fake.user_live = True
        n = self.rpc("mail_inbox")
        arc.tick()                                                      # 알림이 살아 있음: 방금 읽었으니 건너뜀
        self.idle()
        self.assertEqual(self.rpc("mail_inbox"), n)
        arc._last_mail -= MAIL_LIVE_MS / 1000
        arc.tick()                                                      # 10분 지남: 읽음
        self.idle()
        self.assertEqual(self.rpc("mail_inbox"), n + 1)
        fake.user_live = False
        arc.tick()                                                      # 끊김: 1분마다
        self.idle()
        self.assertEqual(self.rpc("mail_inbox"), n + 2)
        fake.live_changed.emit(L.USER, True)                            # 들어감: 한 번 읽음
        self.assertTrue(until(lambda: self.rpc("mail_inbox") == n + 3))
        self.idle()

    def test_real_mail_broadcast(self):
        self.cloud.add_user("u1", "쌀먹왕")
        svc = self.live(token="ref-u1")
        svc.start()
        self.settle()
        arc = ArcadeService(self.ctl)
        self.ctl.arcade = arc
        arc.attach_live()
        arc.mail_bell.spread_ms = 0
        self.assertTrue(until(lambda: svc.live.user_live))
        self.assertTrue(until(lambda: not arc.mail_bell.pending))       # 들어가며 한 번 읽음
        self.idle()
        n = self.rpc("mail_inbox")
        self.rt.push("realtime:user:u1", "broadcast", broadcast("mail", {"kind": "arcade"}))
        self.assertTrue(until(lambda: self.rpc("mail_inbox") == n + 1))
        self.idle()


if __name__ == "__main__":
    unittest.main()
