"""정책 예약 적용의 앱 쪽 테스트 (docs/plans/2026-12-04-정책-예약-적용.md, 가짜 서버 online_fake.FakeCloud):
- 서버 시각 차이(ServerClock): 서버 답의 now 와 이 컴퓨터 시계의 차이, 왕복의 가운데, 받아 둔 값은 켤 때만.
- PetSync: 켤 때 한 번 전체를 받고, 1분마다 정책 번호(policy_head)만 물어 바뀌었을 때만 다시 받음.
  배율 예약은 그 서버 시각에 타이머로 바꾸고 그때 서버를 부르지 않음. 정책 함수가 없는 예전 서버는 예전처럼(5분마다 전체, game_rates).
- 받았다고 알리기(policy_seen): 로그인한 앱만, 새 번호를 적용한 뒤와 5분마다. 서버 번호가 더 크면 다시 받음.
- 뽑기 값: 동물 확률, 코인 배수, 가격 배수(반올림, 1 이상, 보이는 가격 == 빼는 가격).
진짜 저장 폴더와 네트워크는 쓰지 않습니다."""
import os
import random
import tempfile
import time
import unittest
from unittest import mock

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from net_fake import closed_url
from online_fake import KEY, FakeCloud
from test_online_service import OnlineCase
from test_season_online import FakeOnline, wait_until

from ssalmeok.core import animals  # noqa: E402
from ssalmeok.core.balance.gacha import GACHA_COST  # noqa: E402
from ssalmeok.core.balance.rates import DEFAULT_RATES  # noqa: E402
from ssalmeok.core.farm import new_crop, new_farm  # noqa: E402
from ssalmeok.core.game import Game  # noqa: E402
from ssalmeok.net import game as net_game  # noqa: E402
from ssalmeok.net import policy as P  # noqa: E402
from ssalmeok.net.client import Client  # noqa: E402
from ssalmeok.net.pets import PetCache  # noqa: E402
from ssalmeok.ui import pet_sync  # noqa: E402
from ssalmeok.ui.controller import Controller  # noqa: E402
from ssalmeok.ui.theme import consts  # noqa: E402
from ssalmeok.view import gacha as VG  # noqa: E402


class FakeTime:
    """이 컴퓨터 시계 흉내 (진짜 시계에서 시작, advance 로 앞으로)"""

    def __init__(self):
        self.t = time.time()

    def __call__(self):
        return self.t

    def advance(self, secs):
        self.t += secs


# ---------- 서버 시각 ----------
class ServerClockTest(unittest.TestCase):
    def test_offset_from_round_trip_middle(self):
        local = FakeTime()
        c = P.ServerClock(local)
        self.assertEqual((c.offset, c.known), (0.0, False))
        self.assertEqual(c.now(), local())                          # 모르면 이 컴퓨터 시계 그대로
        sent = local()
        server = sent + 3600 + 1                                    # 서버는 1시간 빠름, 왕복 2초
        local.advance(2)
        self.assertAlmostEqual(c.observe(server, sent=sent, got=local()), 3600)
        self.assertTrue(c.known)
        self.assertAlmostEqual(c.now(), local() + 3600)
        local.advance(10)                                           # 시계가 가면 서버 시각도 같이
        self.assertAlmostEqual(c.now(), local() + 3600)
        self.assertEqual(c.observe(None), c.offset)                 # now 가 없는 답은 무시

    def test_restore_only_before_first_answer(self):
        c = P.ServerClock(FakeTime())
        for bad in (True, "5", float("nan"), None):
            self.assertFalse(c.restore(bad))
        self.assertTrue(c.restore(-120))
        self.assertEqual(c.offset, -120.0)
        self.assertFalse(c.known)
        c.observe(c.local() + 30)
        self.assertFalse(c.restore(999))                            # 서버 답으로 맞춘 뒤에는 받아 둔 값을 쓰지 않음
        self.assertAlmostEqual(c.offset, 30)

    def test_head_sets_offset_against_fake_server(self):
        cloud = FakeCloud()
        self.addCleanup(cloud.close)
        cloud.time_shift = -5400                                    # 이 컴퓨터 시계가 1시간 30분 빠름
        c = P.ServerClock()
        got = P.head(cloud.client(), c)
        self.assertEqual(got["version"], cloud.policy_version)
        self.assertAlmostEqual(c.offset, -5400, delta=2)
        self.assertAlmostEqual(c.now(), cloud.server_time(), delta=2)

    def test_times_and_schedule_rules(self):
        self.assertEqual(P.parse_time("2026-12-04T05:07:00Z"), P.parse_time("2026-12-04T14:07:00+09:00"))
        self.assertIsNone(P.parse_time("어제"))
        self.assertEqual(P.parse_time(P.iso_time(1_800_000_000.4)), 1_800_000_000.0)
        pol = {"rates": dict(DEFAULT_RATES), "next": {"rates": dict(DEFAULT_RATES, exp=2.0), "at": 1000.0},
               "version": 3}
        self.assertEqual(P.rates_at(pol, 999.9)["exp"], 1.0)
        self.assertEqual(P.rates_at(pol, 1000.0)["exp"], 2.0)       # 그 시각부터 바뀜
        self.assertEqual((P.next_due(pol, 999), P.next_due(pol, 1000)), (1000.0, None))
        self.assertEqual(P.rates_at({"rates": None, "next": None}, 0), DEFAULT_RATES)

    def test_answers_are_checked(self):
        for bad in (None, "x", {"version": -1, "now": "2026-12-04T05:00:00Z"}, {"version": 3}, {"version": True, "now": 1}):
            with self.assertRaises(P.PolicyError, msg=bad):
                P.clean_head(bad)
        pol = P.clean_policy([{"version": "4", "now": "2026-12-04T05:00:00Z", "rates": {"gacha_animal": 0.5},
                               "next": {"rates": {"exp": 2}, "at": "nope"}}])
        self.assertEqual((pol["version"], pol["rates"]["gacha_animal"], pol["next"]), (4, 0.5, None))


# ---------- PetSync: 1분 확인, 예약, 예전 서버 ----------
class SeenOnline(FakeOnline):
    """로그인한 OnlineService 흉내: report_policy 를 적어 둠"""

    def __init__(self, logged_in=True):
        super().__init__()
        self.logged_in = logged_in
        self.reports = []
        self.answer = None

    def report_policy(self, version, done=None):
        if not self.logged_in:
            return False
        self.reports.append(version)
        if done is not None and self.answer is not None:
            done(self.answer)
        return True


class PolicySyncCase(unittest.TestCase):
    def setUp(self):
        self.addCleanup(lambda: (animals.apply_server([]), animals.reload()))
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = mock.patch.object(pet_sync, "_log")
        self.log = p.start()
        self.addCleanup(p.stop)
        self.cloud = FakeCloud()
        self.addCleanup(self.cloud.close)
        self.local = FakeTime()
        self.clock = P.ServerClock(self.local)

    def controller(self, online=None):
        ctl = Controller(Game(new_farm(), clock=time.time, mono=time.monotonic), {})
        ctl.online = online or SeenOnline()
        return ctl

    def sync(self, ctl=None, client=None):
        ctl = ctl or self.controller()
        s = pet_sync.PetSync(ctl, cache=PetCache(self.tmp.name, client or self.cloud.client()), clock=self.clock)
        self.addCleanup(s.stop)
        return s

    def wait(self, s):
        self.assertTrue(wait_until(lambda: not s.busy, 10))

    def rpc(self, name):
        return sum(1 for r in self.cloud.srv.requests if r.path == f"/rest/v1/rpc/{name}")

    def reads(self, table):
        return sum(1 for r in self.cloud.srv.requests if r.method == "GET" and r.path == f"/rest/v1/{table}")


class StartAndHeadTest(PolicySyncCase):
    def test_start_fetches_everything_once(self):
        self.cloud.rates = {"exp": 2}
        s = self.sync()
        with mock.patch.object(pet_sync, "PET_SYNC_FIRST_MS", 0):
            s.start()
        self.wait(s)
        self.assertEqual(self.rpc("policy_head"), 0)                 # 켤 때는 번호를 묻지 않고 바로 전체
        self.assertEqual((self.rpc("game_policy"), self.reads("pets"), self.reads("content")), (1, 1, 1))
        self.assertEqual(s.version, self.cloud.policy_version)
        self.assertEqual(s.ctl.game.rates["exp"], 2.0)
        self.assertEqual((s.timer.interval(), s.seen_timer.interval()), (consts.POLICY_CHECK_MS, consts.POLICY_SEEN_MS))
        self.assertEqual((consts.POLICY_CHECK_MS, consts.POLICY_SEEN_MS), (60_000, 300_000))
        state = net_game.load_state(self.tmp.name)                   # 다음에 켤 때 쓸 값
        self.assertEqual((state["version"], state["rates"]["exp"]), (self.cloud.policy_version, 2.0))

    def test_minute_check_refetches_only_when_version_changes(self):
        s = self.sync()
        s.check_now()
        self.wait(s)
        game, pets, content = self.rpc("game_policy"), self.reads("pets"), self.reads("content")
        for _ in range(3):                                           # 번호가 같으면 번호만
            self.assertTrue(s.tick())
            self.wait(s)
        self.assertEqual(self.rpc("policy_head"), 3)
        self.assertEqual((self.rpc("game_policy"), self.reads("pets"), self.reads("content")), (game, pets, content))
        self.cloud.rates = {"coin": 3}                               # (서버 안에서) 배율이 바뀌고 번호가 오름
        self.cloud.bump()
        self.assertTrue(s.tick())
        self.wait(s)
        self.assertEqual(self.rpc("game_policy"), game + 1)
        self.assertEqual((self.reads("pets"), self.reads("content")), (pets + 1, content + 1))
        self.assertEqual(s.ctl.game.rates["coin"], 3.0)
        self.assertEqual(s.version, self.cloud.policy_version)

    def test_unknown_version_fetches_everything(self):
        """한 번도 다 받지 못했으면(번호 모름) 1분 확인도 전체를 받음"""
        s = self.sync()
        self.assertIsNone(s.version)
        s.tick()
        self.wait(s)
        self.assertEqual((self.rpc("policy_head"), self.rpc("game_policy")), (1, 1))
        self.assertEqual(s.version, self.cloud.policy_version)

    def test_failed_content_keeps_version_unknown(self):
        """콘텐츠를 다 받지 못하면 번호를 적지 않아 다음 1분 확인에서 다시 받음"""
        s = self.sync()
        with mock.patch.object(pet_sync.PetSync, "_fetch_content",
                               return_value={"result": None, "error": ("failed", "흉내")}):
            s.check_now()
            self.wait(s)
        self.assertIsNone(s.version)
        s.tick()
        self.wait(s)
        self.assertEqual(s.version, self.cloud.policy_version)

    def test_offline_head_is_quiet(self):
        s = self.sync(client=Client(closed_url(), KEY, retries=0))
        s.version = 5
        s.tick()
        self.wait(s)
        self.assertEqual(s.last, pet_sync.OFFLINE)
        self.assertEqual(s.version, 5)


class ScheduleTest(PolicySyncCase):
    def test_rates_switch_at_server_time_without_calling_server(self):
        self.cloud.time_shift = 7200                                 # 서버 시계가 2시간 앞섬 (이 컴퓨터 시계가 틀림)
        at = self.cloud.server_time() + 600
        self.cloud.rate_schedule = [{"rates": dict(DEFAULT_RATES, exp=3.0, gacha_cost=2.0), "at": at}]
        s = self.sync()
        s.check_now()
        self.wait(s)
        self.assertAlmostEqual(self.clock.offset, 7200, delta=2)
        self.assertEqual(s.ctl.game.rates["exp"], 1.0)                # 아직
        self.assertAlmostEqual(s.due_at, at, delta=0.01)
        self.assertTrue(s.due.isActive())
        self.assertAlmostEqual(s.due.interval(), 600_000 + pet_sync.DUE_SLACK_MS, delta=3000)   # 서버 시각 기준 10분
        n = len(self.cloud.srv.requests)
        self.local.advance(599)                                      # 1초 전: 그대로
        s.apply_schedule()
        self.assertEqual(s.ctl.game.rates["exp"], 1.0)
        self.local.advance(2)                                        # 지남 (타이머가 울린 것처럼)
        s.due.timeout.emit()
        self.assertEqual((s.ctl.game.rates["exp"], s.ctl.game.gacha_cost()), (3.0, GACHA_COST * 2))
        self.assertEqual(len(self.cloud.srv.requests), n)            # 그때 서버를 부르지 않음
        self.assertIsNone(s.due_at)
        self.assertFalse(s.due.isActive())

    def test_cached_schedule_works_offline_next_start(self):
        at = self.cloud.server_time() + 600
        self.cloud.rate_schedule = [{"rates": dict(DEFAULT_RATES, gacha_animal=0.5), "at": at}]
        s = self.sync()
        s.check_now()
        self.wait(s)
        s.stop()
        # 다시 켬 (오프라인): 받아 둔 예약과 서버 시각 차이로 그 시각에 바뀜
        local = FakeTime()
        clock = P.ServerClock(local)
        ctl = self.controller()
        off = pet_sync.PetSync(ctl, cache=PetCache(self.tmp.name, Client(closed_url(), KEY, retries=0)), clock=clock)
        self.addCleanup(off.stop)
        with mock.patch.object(pet_sync, "PET_SYNC_FIRST_MS", 10**9):
            off.start()
        self.assertEqual(ctl.game.animal_chance(), 0.2)
        self.assertAlmostEqual(off.due_at, at, delta=0.01)
        local.advance(at - clock.now() + 1)
        off.apply_schedule()
        self.assertEqual(ctl.game.animal_chance(), 0.5)

    def test_long_wait_is_capped(self):
        """며칠 뒤 예약: 타이머는 1시간마다 깨어 다시 맞춤 (절전·시계 변경 대비)"""
        self.cloud.rate_schedule = [{"rates": dict(DEFAULT_RATES, exp=2.0), "at": self.cloud.server_time() + 3 * 86400}]
        s = self.sync()
        s.check_now()
        self.wait(s)
        self.assertEqual(s.due.interval(), consts.DUE_MAX_MS)
        self.assertEqual(consts.DUE_MAX_MS, 3600_000)


class LegacyServerTest(PolicySyncCase):
    def test_old_server_falls_back_to_game_rates_every_five_minutes(self):
        self.cloud.drop_policy()
        self.cloud.rates = {"exp": 2}
        s = self.sync()
        s.check_now()
        self.wait(s)
        self.assertEqual(s.mode, pet_sync.LEGACY)
        self.assertEqual(s.ctl.game.rates["exp"], 2.0)
        self.assertEqual(self.rpc("game_rates"), 1)
        self.assertIsNone(s.version)
        self.assertEqual(s.ctl.online.reports, [])                   # 번호가 없으니 알리지 않음
        pets = self.reads("pets")
        self.assertFalse(s.tick())                                   # 5분이 안 지남: 묻지 않음
        self.assertEqual(self.reads("pets"), pets)
        self.assertEqual(self.rpc("policy_head"), 0)
        s._last_full = time.monotonic() - consts.PET_SYNC_EVERY_MS / 1000
        self.assertTrue(s.tick())                                    # 5분 지남: 전체
        self.wait(s)
        self.assertEqual((self.reads("pets"), self.rpc("game_rates")), (pets + 1, 2))
        self.assertEqual(self.rpc("policy_head"), 0)

    def test_head_404_switches_to_legacy(self):
        s = self.sync()
        s.version = 1
        self.cloud.drop_policy()
        s.tick()
        self.wait(s)
        self.assertEqual(s.mode, pet_sync.LEGACY)
        self.assertEqual(self.rpc("game_rates"), 1)
        self.assertEqual(self.reads("pets"), 1)

    def test_server_upgraded_back_to_policy(self):
        self.cloud.drop_policy()
        s = self.sync()
        s.check_now()
        self.wait(s)
        self.cloud.srv.on("POST", "/rest/v1/rpc/game_policy", self.cloud._game_policy)
        self.cloud.srv.on("POST", "/rest/v1/rpc/policy_head", self.cloud._policy_head)
        s.check_now()
        self.wait(s)
        self.assertEqual(s.mode, pet_sync.POLICY)
        self.assertEqual(s.version, self.cloud.policy_version)


class SeenTest(PolicySyncCase):
    def test_reports_after_apply_and_every_five_minutes(self):
        s = self.sync()
        s.check_now()
        self.wait(s)
        v = self.cloud.policy_version
        self.assertEqual(s.ctl.online.reports, [v])                  # 새 번호를 적용한 뒤 바로
        s.tick()
        self.wait(s)
        self.assertEqual(s.ctl.online.reports, [v])                  # 같은 번호: 1분 확인으로는 다시 알리지 않음
        s.seen_timer.timeout.emit()                                  # 5분 타이머
        self.assertEqual(s.ctl.online.reports, [v, v])

    def test_not_logged_in_sends_nothing(self):
        s = self.sync(self.controller(SeenOnline(logged_in=False)))
        s.check_now()
        self.wait(s)
        self.assertFalse(s.report_seen())
        self.assertEqual(self.rpc("policy_seen"), 0)

    def test_higher_server_version_refetches(self):
        online = SeenOnline()
        s = self.sync(self.controller(online))
        s.check_now()
        self.wait(s)
        game = self.rpc("game_policy")
        online.answer = {"version": s.version + 1, "now": time.time()}
        self.cloud.bump()
        s.report_seen()
        self.wait(s)
        self.assertEqual(self.rpc("game_policy"), game + 1)
        self.assertEqual(s.version, self.cloud.policy_version)
        online.answer = {"version": s.version, "now": time.time()}  # 같은 번호면 다시 받지 않음
        s.report_seen()
        self.wait(s)
        self.assertEqual(self.rpc("game_policy"), game + 1)


class ReportPolicyServiceTest(OnlineCase):
    """OnlineService.report_policy: 로그인했을 때만 policy_seen (번호와 앱 버전)"""

    def test_logged_in_only(self):
        self.cloud.add_user("u1", "쌀먹왕")
        svc = self.make()
        self.assertFalse(svc.report_policy(1))                       # 로그인 전: 보내지 않음
        self.assertEqual(self.cloud.seen, {})
        self.login("u1")
        got = []
        self.assertTrue(svc.report_policy(self.cloud.policy_version, got.append))
        self.idle()
        self.assertEqual(self.cloud.seen["u1"]["version"], self.cloud.policy_version)
        from ssalmeok.update.version import VERSION
        self.assertEqual(self.cloud.seen["u1"]["app_version"], VERSION)
        self.assertEqual(got[0]["version"], self.cloud.policy_version)
        self.assertFalse(svc.report_policy(None))
        self.assertTrue(svc.report_policy(self.cloud.policy_version + 5, got.append))   # 서버가 거절: 조용히
        self.idle()
        self.assertEqual(len(got), 1)


# ---------- 뽑기 값 ----------
class GachaRatesTest(unittest.TestCase):
    def game(self, **rates):
        g = Game(new_farm(), clock=lambda: 1000.0, rng=random.Random(7))
        g.set_rates(dict(DEFAULT_RATES, **rates))
        return g

    def test_price_rounding_and_minimum(self):
        cases = {1: GACHA_COST, 2: 10, 1.5: 8, 1.1: 6, 1.09: 5, 0.3: 2, 0.5: 3, 0.1: 1}
        for r, want in cases.items():
            self.assertEqual(self.game(gacha_cost=r).gacha_cost(), want, r)   # 반올림 (0.5 는 올림)
        self.assertGreaterEqual(min(self.game(gacha_cost=r / 10).gacha_cost() for r in range(1, 101)), 1)

    def test_shown_price_is_charged_price(self):
        for r in (0.1, 0.3, 0.7, 1, 1.3, 2.5, 10):
            g = self.game(gacha_cost=r)
            g.gems = 1000
            shown = VG.pull_info(g)["cost"]
            before = g.gems
            self.assertIsNotNone(g.do_pull())
            self.assertEqual(before - g.gems, shown, r)
            g.gems = shown - 1
            self.assertFalse(VG.pull_info(g)["can"])
            self.assertIsNone(g.do_pull())                              # 모자라면 빼지 않음
            self.assertEqual(g.gems, shown - 1)

    def test_animal_chance_is_absolute(self):
        # 나머지(1 - 동물)는 코인 : 보석 = 7 : 1 (이슈 #19)
        self.assertEqual(VG.pull_info(self.game())["odds"], "동물 20% · 코인 70% · 보석 10%")
        self.assertEqual(VG.pull_info(self.game(gacha_animal=0.35))["odds"], "동물 35% · 코인 56.88% · 보석 8.12%")
        self.assertEqual(VG.pull_info(self.game(gacha_animal=0.01))["odds"], "동물 1% · 코인 86.62% · 보석 12.38%")
        self.assertEqual(VG.pull_info(self.game(gacha_animal=1.0))["odds"], "동물 100% · 코인 0% · 보석 0%")
        for p in (0.01, 0.5, 1.0):
            g = self.game(gacha_animal=p)
            g.gems = 10**6
            res = [g.do_pull()["kind"] for _ in range(2000)]
            share = res.count("animal") / len(res)
            self.assertAlmostEqual(share, p, delta=0.04, msg=p)
        g = self.game(gacha_animal=1.0)
        g.gems = 100
        self.assertEqual({g.do_pull()["kind"] for _ in range(10)}, {"animal"})

    def test_coin_multiplier(self):
        base = self.game(gacha_animal=0.01)
        double = self.game(gacha_animal=0.01, gacha_coin=2)
        for g in (base, double):                        # 새 농장 수입 x 1/3 은 최소 10 에 걸리므로 수입을 늘림
            g.farm["crops"].append(dict(new_crop("국화"), level=20))
            g.farm["field"].append("국화")                  # 밭 작물만 수입에 셈 (이슈 #217)
        self.assertGreater(base.gacha_coins(), 0)
        self.assertAlmostEqual(double.gacha_coins() / base.gacha_coins(), 2, delta=0.2)
        double.gems = 100
        double.rng = random.Random(1)
        coins = double.farm["coins"]
        res = next(r for r in iter(double.do_pull, None) if r["kind"] == "coin")
        self.assertEqual(res["amount"], double.gacha_coins())
        self.assertGreaterEqual(double.farm["coins"], coins + res["amount"])

    def test_coin_reward_is_income_per_1000(self):
        """배율 1이면 뽑기 코인 = 1,000타당 수입 x 1/3 (레벨디자인 v3 이슈 #216. 2.9 ~ v2 는 수입 그대로, 2.9 전에는 x3).
        rate 를 주면 그 배율로 셈. 읽기 쉬운 값으로 반올림하고 최소 10"""
        from ssalmeok.core.fmt import round_price
        g = self.game()
        self.assertEqual(g.gacha_coins(), 10)                                      # 데이지 1레벨 수입 13.3 x 1/3 = 4.4
        g.farm["crops"].append(dict(new_crop("국화"), level=20))
        g.farm["field"].append("국화")                      # 밭 작물만 수입에 셈 (이슈 #217)
        self.assertGreater(g.income_per_1000(), 1000)
        self.assertEqual(g.gacha_coins(), round_price(g.income_per_1000() * (1 / 3)))
        self.assertEqual(g.gacha_coins(), 530)                                     # (13.3 + 1,570) / 3 = 527.8
        self.assertEqual(g.gacha_coins(2.5), round_price(g.income_per_1000() * (1 / 3) * 2.5))
        self.assertEqual(self.game(gacha_coin=3).gacha_coins(), self.game().gacha_coins(3))

    def test_defaults_unchanged(self):
        g = Game(new_farm(), clock=lambda: 1000.0)
        self.assertEqual((g.gacha_cost(), g.animal_chance()), (GACHA_COST, 0.2))


if __name__ == "__main__":
    unittest.main()
