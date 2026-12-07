"""오락실 판 흐름(ui/arcade.py 의 ArcadeService)과 Controller.arcade_* 테스트: 판 시작·끝, 보석(서버 값과 앱 쪽 남은 수 중 작은 쪽),
로그인 안 함(서버에 쓰지 않음), 끝낼 때 서버가 닫힘(앱 규칙, 다시 보내지 않음), 같이 치는 기기(0개), 주간 보상 우편함(직접 받기, 한 번만).
가짜 서버(online_fake.FakeCloud)와 임시 저장 폴더만 씁니다. 화면 없이(offscreen) 돕니다."""
import contextlib
import gc
import copy
import time
import unittest
from unittest import mock

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from net_fake import closed_url
from test_online_service import OnlineCase
from test_window import APP

from ssalmeok.core.arcade import GAME_BY_ID, kst_day  # noqa: E402
from ssalmeok.core.balance.arcade import CONFIG_RANGES, DEFAULT_CONFIG, MAIL_KEY_BASE  # noqa: E402
from ssalmeok.core.farm import new_farm  # noqa: E402
from ssalmeok.storage.save import load  # noqa: E402
from ssalmeok.ui import arcade as ui_arcade  # noqa: E402
from ssalmeok.ui.arcade import ArcadeService  # noqa: E402
from ssalmeok.view.arcade import bonus_text, mail_text, ops_bonus_text, post_text  # noqa: E402

GAME = "word_rain"
COUNTS = {"words": 40, "letters": 200, "stage": 2}     # 서버 점검(60초, 초당 10글자)을 통과하는 횟수: 점수 12000 까지
SCORE = 5000                                            # 보석 5000 // 500 = 10개


class ArcadeCase(OnlineCase):
    def service(self, uid=None, farm=None, total=0):
        """로그인(uid 가 있으면 기억한 로그인으로 되살림)한 Controller + OnlineService + ArcadeService"""
        if uid:
            if uid not in self.cloud.users:
                self.cloud.add_user(uid, "쌀먹왕")
        svc = self.make(total=total, farm=farm, token=f"ref-{uid}" if uid else None)
        svc.start()
        self.idle()
        self.assertEqual(svc.logged_in, bool(uid))
        self.arc = ArcadeService(self.ctl)
        self.ctl.arcade = self.arc
        self.results, self.bonuses = [], []
        self.arc.finished.connect(self.results.append)
        self.arc.bonus.connect(self.bonuses.append)
        return self.arc

    def close_server(self):
        """이 앱의 서버 주소를 닫힌 주소로 (다시 시도하지 않게: Windows 는 닫힌 포트에 연결을 여러 번 시도해 느림)"""
        client = self.ctl.online.client
        client.url, client.retries = closed_url(), 0

    def arcade_calls(self, name=None):
        """가짜 서버가 받은 오락실 요청 경로 (name 을 주면 그것만)"""
        return [r.path for r in self.cloud.srv.requests if "/rpc/arcade_" in r.path
                and (name is None or r.path.endswith(f"/arcade_{name}"))]

    def play(self, score=SCORE, counts=COUNTS, seconds=60.0, shift=60.0):
        """판 하나: begin -> (서버 시계를 shift 초 앞으로) -> end. 결과 dict"""
        self.arc.begin(GAME)
        self.idle()
        self.cloud.time_shift += shift
        self.arc.end(GAME, score, counts, seconds)
        self.idle()
        self.assertEqual(len(self.results), 1, "결과가 한 번 나와야 해요")
        return self.results[-1]


class RunTest(ArcadeCase):
    def test_logged_in_server_gems_saved(self):
        arc = self.service("u1")
        gems = self.ctl.game.gems
        res = self.play()
        self.assertEqual(res["mode"], "server")
        self.assertEqual(res["gems"], 10)
        self.assertEqual((res["score"], res["rank"], res["best"]), (SCORE, 1, SCORE))
        self.assertFalse(res["capped"])
        self.assertEqual(res["min_seconds"], DEFAULT_CONFIG["min_seconds"])
        self.assertEqual(self.ctl.game.gems, gems + 10)
        self.assertEqual(self.ctl.game.farm["arcade"]["gems"], 10)
        self.assertEqual(self.ctl.game.farm["arcade"]["by_game"], {GAME: 10})     # 서버 값은 그 판의 게임 칸에
        self.assertEqual(len(self.arcade_calls("start")), 1)
        self.assertEqual(len(self.arcade_calls("finish")), 1)
        saved = self.read_save()                            # 보석은 바로 저장
        self.assertEqual(saved["farm"]["gems"], gems + 10)
        self.assertIn(frozenset({"money"}), self.kinds)
        self.assertIsNone(arc.run)

    def test_not_logged_in_no_server_writes(self):
        arc = self.service(None)
        arc.refresh()                                       # 설정 읽기(익명)만 허용
        self.idle()
        gems = self.ctl.game.gems
        res = self.play()
        self.assertEqual(res["mode"], "local")
        self.assertEqual(res["gems"], 10)                   # 앱 규칙: 5000 // 500
        self.assertEqual(self.ctl.game.gems, gems + 10)
        self.assertEqual(set(self.arcade_calls()), {"/rest/v1/rpc/arcade_config"})
        writes = [r.path for r in self.cloud.srv.requests if r.path != "/rest/v1/rpc/arcade_config"]
        self.assertEqual(writes, [])

    def test_server_closed_at_end_is_offline_once(self):
        arc = self.service("u1")
        gems = self.ctl.game.gems
        arc.begin(GAME)
        self.idle()
        self.assertTrue(arc.run["id"])
        self.close_server()                                 # 끝낼 때 서버가 닫힘
        arc.end(GAME, SCORE, COUNTS, 60.0)
        self.idle()
        [res] = self.results
        self.assertEqual(res["mode"], "offline")
        self.assertEqual(res["gems"], 10)                   # 앱 규칙대로
        self.assertEqual(self.ctl.game.gems, gems + 10)
        self.ctl.online.client.url = self.cloud.url         # 다시 연결돼도 다시 보내지 않음
        arc.refresh()
        self.idle()
        self.assertEqual(self.arcade_calls("finish"), [])
        self.assertEqual(len(self.results), 1)
        self.assertEqual(self.ctl.game.gems, gems + 10)

    def test_run_invalid_is_offline(self):
        """잃어버린 답을 다시 보내 arcade_run_invalid 가 와도 앱 규칙으로 한 번만 (서버 답은 쓴 적 없음)"""
        arc = self.service("u1")
        gems = self.ctl.game.gems
        arc.begin(GAME)
        self.idle()
        self.cloud.arcade_runs[arc.run["id"]]["status"] = "done"
        self.cloud.time_shift += 60
        arc.end(GAME, SCORE, COUNTS, 60.0)
        self.idle()
        [res] = self.results
        self.assertEqual(res["mode"], "offline")
        self.assertEqual(self.ctl.game.gems, gems + 10)

    def test_helper_gets_nothing(self):
        arc = self.service("u1")
        self.ctl.online.helping = True
        gems = self.ctl.game.gems
        res = self.play()
        self.assertEqual(res["mode"], "helper")
        self.assertEqual(res["gems"], 0)
        self.assertEqual(self.ctl.game.gems, gems)
        self.assertEqual(self.arcade_calls("start") + self.arcade_calls("finish"), [])
        self.assertIsNone(arc.run)

    def test_became_helper_while_finishing(self):
        """끝을 보낸 뒤 답이 오기 전에 같이 치는 기기가 됨: 보석을 주지 않고 helper"""
        arc = self.service("u1")
        gems = self.ctl.game.gems
        arc.begin(GAME)
        self.idle()
        self.cloud.time_shift += 60
        arc.end(GAME, SCORE, COUNTS, 60.0)
        self.ctl.online.helping = True
        self.idle()
        [res] = self.results
        self.assertEqual((res["mode"], res["gems"]), ("helper", 0))
        self.assertEqual(self.ctl.game.gems, gems)

    def test_local_left_smaller_than_server(self):
        """다른 기기에서 받은 뒤 동기화돼 앱 쪽 남은 수(2)가 서버(30)보다 적음 -> 작은 쪽만큼만"""
        farm = new_farm()
        farm["arcade"] = {"day": kst_day(time.time()), "gems": DEFAULT_CONFIG["daily_cap"] - 2, "claimed": [],
                          "by_game": {GAME: DEFAULT_CONFIG["daily_cap"] - 2}}
        self.service("u1", farm=farm)
        gems = self.ctl.game.gems
        res = self.play()
        self.assertEqual(res["mode"], "server")
        self.assertEqual(res["gems"], 2)
        self.assertTrue(res["capped"])
        self.assertEqual(self.ctl.game.gems, gems + 2)
        self.assertEqual(self.ctl.game.arcade_left(GAME, self.arc.cfg), 0)

    def test_server_grant_capped_per_game(self):
        """서버가 준 보석은 그 판의 게임 칸에만 쌓이고, 다른 게임의 남은 수는 그대로"""
        arc = self.service("u1")
        res = self.play()
        self.assertEqual(res["mode"], "server")
        self.assertEqual(self.ctl.game.farm["arcade"]["by_game"][GAME], res["gems"])
        self.assertEqual(arc.left(GAME), DEFAULT_CONFIG["daily_cap"] - res["gems"])
        self.assertEqual(arc.left("whack"), DEFAULT_CONFIG["daily_cap"])

    def test_whack_server_grant_lands_in_whack_only(self):
        """로그인한 두더지 판: 서버가 준 보석(1500 // 500 = 3)은 farm arcade.by_game["whack"]에만 쌓이고, word_rain 상한은 그대로."""
        arc = self.service("u1")
        cap = DEFAULT_CONFIG["daily_cap"]
        gems = self.ctl.game.gems
        counts = {"hits": 20, "taps": 25, "stage": 3}
        arc.begin("whack")
        self.idle()
        self.cloud.time_shift += 60.0
        arc.end("whack", 1500, counts, 60.0)
        self.idle()
        [res] = self.results
        self.assertEqual((res["mode"], res["gems"], res["score"]), ("server", 3, 1500))
        self.assertEqual(self.ctl.game.gems, gems + 3)
        self.assertEqual(self.ctl.game.farm["arcade"]["by_game"], {"whack": 3})
        self.assertEqual(arc.left("whack"), cap - 3)
        self.assertEqual(arc.left(GAME), cap)
        self.assertEqual(self.cloud.arcade_daily, {("u1", self.cloud.kst_date(self.cloud.server_time()), "whack"): 3})

    def test_local_grant_uses_run_game(self):
        """로그인하지 않은 판은 앱 규칙으로, 그 판의 게임 하루 상한만 씀"""
        arc = self.service(None)
        cap = DEFAULT_CONFIG["daily_cap"]
        arc.begin("whack")
        arc.end("whack", cap * DEFAULT_CONFIG["gem_score"], {}, 60.0)
        [res] = self.results
        self.assertEqual((res["mode"], res["gems"]), ("local", cap))
        self.assertEqual(arc.left("whack"), 0)
        self.assertEqual(arc.left(GAME), cap)
        self.assertEqual(self.ctl.game.farm["arcade"]["by_game"], {"whack": cap})

    def test_short_run(self):
        self.service(None)
        gems = self.ctl.game.gems
        res = self.play(seconds=5.0)
        self.assertEqual(res["mode"], "short")
        self.assertEqual(res["gems"], 0)
        self.assertEqual(self.ctl.game.gems, gems)

    def test_local_cap(self):
        farm = new_farm()
        farm["arcade"] = {"day": kst_day(time.time()), "gems": DEFAULT_CONFIG["daily_cap"] - 3, "claimed": [],
                          "by_game": {GAME: DEFAULT_CONFIG["daily_cap"] - 3}}
        self.service(None, farm=farm)
        res = self.play()
        self.assertEqual((res["mode"], res["gems"], res["capped"]), ("local", 3, True))

    def test_end_while_start_pending(self):
        """시작 답이 오기 전에 끝남: 답을 받은 뒤 끝을 보냄"""
        self.cloud.arcade = {"min_seconds": 0}
        arc = self.service("u1")
        arc.refresh()
        self.idle()
        self.assertEqual(arc.cfg["min_seconds"], 0)
        gems = self.ctl.game.gems
        arc.begin(GAME)
        arc.end(GAME, 600, {"words": 5, "letters": 20, "stage": 1}, 1.0)
        self.idle()
        [res] = self.results
        self.assertEqual(res["mode"], "server")
        self.assertEqual(res["gems"], 1)
        self.assertEqual(self.ctl.game.gems, gems + 1)
        self.assertEqual(len(self.arcade_calls("finish")), 1)

    def test_start_failure_logged_in_is_offline(self):
        arc = self.service("u1")
        self.close_server()
        arc.begin(GAME)
        self.idle()
        self.assertFalse(arc.run["id"])
        arc.end(GAME, SCORE, COUNTS, 60.0)
        self.idle()
        [res] = self.results
        self.assertEqual((res["mode"], res["gems"]), ("offline", 10))

    def test_today(self):
        farm = new_farm()
        farm["arcade"] = {"day": kst_day(time.time()), "gems": 12, "claimed": [], "by_game": {GAME: 12}}
        arc = self.service(None, farm=farm)
        self.assertEqual(arc.today(GAME), (12, DEFAULT_CONFIG["daily_cap"]))
        self.assertEqual(arc.left(GAME), DEFAULT_CONFIG["daily_cap"] - 12)
        self.assertEqual(arc.today("whack"), (0, DEFAULT_CONFIG["daily_cap"]))


class MailCase(ArcadeCase):
    NAME = GAME_BY_ID[GAME]["name"]

    def mail(self, rid=1, gems=50, rank=1, uid="u1"):
        self.cloud.arcade_mail.append({"id": rid, "user_id": uid, "game": GAME, "week": self.cloud.arcade_week(1),
                                       "gems": gems, "rank": rank, "claimed_at": None})

    def service(self, uid=None, farm=None, total=0):
        arc = super().service(uid, farm, total)
        self.arrived = []
        arc.mail_arrived.connect(self.arrived.append)
        return arc

    def refresh(self):
        self.arc.refresh()
        self.idle()

    def claim(self, ids=None, upload=True):
        """받기. upload: 받은 동작이 걸어 둔 곧 올리기(SOON_MS)가 지난 것처럼 올림 (보상이 있는 우편의 '받음'은 그 뒤에 감, 이슈 #178)"""
        started = self.arc.claim(ids)
        self.idle()
        if upload:
            self.upload_soon()
        self.idle()                                          # 받음 알린 뒤 우편함을 다시 받음
        return started

    def upload_soon(self):
        on = self.ctl.online
        if on.soon.isActive():
            on.soon.stop()
            on._upload_soon()
            self.idle()
            self.idle()


class MailTest(MailCase):
    """주간 보상 우편함: 자동으로 받지 않고 claim() 으로만 받음. 받은 것도 mail 에 남음."""

    def test_refresh_does_not_claim(self):
        self.mail()
        self.service("u1")
        gems = self.ctl.game.gems
        self.refresh()
        self.assertEqual(self.ctl.game.gems, gems)
        self.assertEqual(self.arcade_calls("claim"), [])
        self.assertEqual([m["id"] for m in self.arc.mail], [1])
        self.assertEqual([m["id"] for m in self.arc.unclaimed()], [1])
        self.assertEqual(self.arrived, [mail_text(self.NAME, 1)])
        self.assertEqual(self.bonuses, [])

    def test_arrived_once_per_new_mail(self):
        self.mail()
        self.service("u1")
        self.refresh()
        self.refresh()
        self.assertEqual(len(self.arrived), 1)                # 같은 우편은 한 번만 알림
        self.mail(rid=2)
        self.mail(rid=3)
        self.refresh()
        self.assertEqual(self.arrived[1:], [mail_text(None, 2)])

    def test_claim_all_keeps_row(self):
        self.mail(rank=2, gems=30)
        self.service("u1")
        gems = self.ctl.game.gems
        self.refresh()
        self.assertTrue(self.claim())
        self.assertEqual(self.ctl.game.gems, gems + 30)
        self.assertEqual(self.bonuses, [bonus_text(self.NAME, 30, 2)])
        self.assertEqual(self.read_save()["farm"]["gems"], gems + 30)
        self.assertIsNotNone(self.cloud.arcade_mail[0]["claimed_at"])
        self.assertEqual([m["id"] for m in self.arc.mail], [1])           # 받은 우편도 남음
        self.assertIsNotNone(self.arc.mail[0]["claimed_at"])
        self.assertEqual(self.arc.unclaimed(), [])
        self.assertFalse(self.claim())                                    # 받을 것이 없음
        self.assertEqual(self.ctl.game.gems, gems + 30)

    def test_claim_waits_for_upload(self):
        """보상이 있는 우편의 '받음'은 그 번호가 든 농장을 서버에 올린 뒤에 알림 (이슈 #178)"""
        self.mail()
        self.service("u1")
        gems = self.ctl.game.gems
        self.refresh()
        self.claim(upload=False)
        self.assertEqual(self.ctl.game.gems, gems + 50)
        self.assertEqual(self.arc.unclaimed(), [])                        # 이 농장은 받았으니 받을 것으로 보이지 않음
        self.assertEqual(self.arcade_calls("claim"), [])                  # 아직 올리지 않음: 서버에 알리지 않음
        self.assertIsNone(self.cloud.arcade_mail[0]["claimed_at"])
        self.upload_soon()                                                # 받은 동작이 걸어 둔 곧 올리기
        self.idle()
        self.assertEqual(self.cloud.users["u1"]["save"]["farm"]["gems"], gems + 50)
        self.assertEqual(len(self.arcade_calls("claim")), 1)              # 올린 뒤에 받음을 알림
        self.assertIsNotNone(self.cloud.arcade_mail[0]["claimed_at"])

    def test_claim_not_sent_while_upload_fails(self):
        """농장을 올리지 못하면 '받음'도 알리지 않음: 그 사이 다른 기기가 주 기기가 되어 이 농장이 버려져도
        서버 우편은 받지 않은 채라 다시 받을 수 있음 (이슈 #178)"""
        self.mail()
        self.service("u1")
        gems = self.ctl.game.gems
        self.refresh()
        self.cloud.srv.on("PATCH", "/rest/v1/saves", (500, {"message": "boom"}))
        self.claim()
        self.assertEqual(self.ctl.game.gems, gems + 50)
        self.assertEqual(self.arcade_calls("claim"), [])
        self.assertIsNone(self.cloud.arcade_mail[0]["claimed_at"])
        self.cloud.srv.on("PATCH", "/rest/v1/saves", self.cloud._patch_save)    # 다시 닿음: 다음 올리기 뒤에 알림
        self.ctl.online.periodic()
        self.idle()
        self.idle()
        self.assertEqual(len(self.arcade_calls("claim")), 1)
        self.assertIsNotNone(self.cloud.arcade_mail[0]["claimed_at"])

    def test_claim_one(self):
        self.mail(rid=1)
        self.mail(rid=2, rank=2, gems=30)
        self.service("u1")
        gems = self.ctl.game.gems
        self.refresh()
        self.claim([2])
        self.assertEqual(self.ctl.game.gems, gems + 30)
        self.assertEqual([m["id"] for m in self.arc.unclaimed()], [1])

    def test_claim_lost_is_resent_without_gems(self):
        self.mail()
        self.service("u1")
        gems = self.ctl.game.gems
        self.refresh()
        self.cloud.srv.on("POST", "/rest/v1/rpc/arcade_claim", (500, {"message": "boom"}))   # 받음 알리기가 실패
        self.claim()
        self.assertEqual(self.ctl.game.gems, gems + 50)
        self.assertEqual(self.read_save()["farm"]["gems"], gems + 50)    # 받음 알리기 전에 저장
        self.assertIsNone(self.cloud.arcade_mail[0]["claimed_at"])
        self.assertEqual(self.arc.unclaimed(), [])                       # 이 농장은 받았으니 받을 것으로 보이지 않음
        # 앱을 다시 켬 (같은 농장): 보석은 더하지 않고 받음만 알림
        total, _settings, farm = load()
        self.cloud.srv.on("POST", "/rest/v1/rpc/arcade_claim", self.cloud._arcade_claim)
        self.service("u1", farm=farm, total=total)
        gc.collect()                                                     # 앞의 Controller 를 거둬도 정리(타이머 멈춤)가 깨지지 않음
        self.ctl.press(3)                                                # 저장할 것이 남아 있어도
        self.refresh()
        self.idle()
        self.assertEqual(self.ctl.game.gems, gems + 50)
        self.assertEqual((self.bonuses, self.arrived), ([], []))
        self.assertIsNotNone(self.cloud.arcade_mail[0]["claimed_at"])
        self.assertFalse(self.ctl.unsaved)

    def test_save_failure_sends_no_claim(self):
        self.mail()
        self.service("u1")
        self.refresh()
        with mock.patch.object(self.ctl, "save_now", return_value=False):
            self.claim()
        self.assertEqual(self.arcade_calls("claim"), [])                 # 저장하지 못하면 서버에 받음을 알리지 않음
        self.assertIsNone(self.cloud.arcade_mail[0]["claimed_at"])

    def test_claim_pays_settled_gems_after_admin_lowers_prize(self):
        """정산 뒤 관리자가 보상을 낮춰도 우편에 적힌 만큼 줌 (몇 주 뒤에 받을 수 있으므로)"""
        self.mail(gems=50)
        self.cloud.arcade["weekly_bonus"] = 20
        self.service("u1")
        gems = self.ctl.game.gems
        self.refresh()
        self.assertEqual(self.arc.cfg["weekly_bonus"], 20)
        self.claim()
        self.assertEqual(self.ctl.game.gems, gems + 50)

    def test_claim_clamped_to_range_max(self):
        self.mail(gems=5000)                                  # 서버 값이 이상해도 보상 칸의 가장 큰 값(1000)까지
        self.service("u1")
        gems = self.ctl.game.gems
        self.refresh()
        self.claim()
        self.assertEqual(self.ctl.game.gems, gems + CONFIG_RANGES["weekly_bonus"][1])
        self.assertIsNotNone(self.cloud.arcade_mail[0]["claimed_at"])

    def test_many_mail_at_most_claimed_keep_per_claim(self):
        """CLAIMED_KEEP 보다 많으면 한 번에 그만큼만: 밀려난 번호를 두 번 주지 않음.
        서버 우편함은 최근 30통만 보여 주므로 CLAIMED_KEEP(50)을 20 으로 낮춰 봄"""
        keep = 20
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(mock.patch("ssalmeok.ui.arcade.CLAIMED_KEEP", keep))
        stack.enter_context(mock.patch("ssalmeok.core.game.CLAIMED_KEEP", keep))
        for i in range(1, keep + 6):
            self.mail(rid=i)
        self.service("u1")
        gems = self.ctl.game.gems
        self.refresh()
        self.claim()
        self.assertEqual(self.ctl.game.gems, gems + keep * 50)
        self.assertEqual(sum(m["claimed_at"] is not None for m in self.cloud.arcade_mail), keep)
        self.claim()
        self.assertEqual(self.ctl.game.gems, gems + (keep + 5) * 50)
        self.assertEqual(len(self.bonuses), keep + 5)
        self.assertFalse(self.claim())

    def test_not_logged_in_no_inbox(self):
        self.service(None)
        self.refresh()
        self.assertEqual(self.arcade_calls(), ["/rest/v1/rpc/arcade_config"])
        self.assertEqual(self.arc.mail, [])
        self.assertFalse(self.arc.claim())

    def test_helper_sees_mail_but_cannot_claim(self):
        self.mail()
        self.service("u1")
        self.ctl.online.helping = True
        gems = self.ctl.game.gems
        self.refresh()
        self.assertEqual(len(self.arc.mail), 1)
        self.assertFalse(self.claim())
        self.assertEqual(self.ctl.game.gems, gems)
        self.assertEqual(self.arcade_calls("claim"), [])

    def test_logout_clears_mail(self):
        self.mail()
        self.service("u1")
        self.refresh()
        seen = []
        self.arc.mail_changed.connect(lambda: seen.append(1))
        self.ctl.online.logout()
        self.idle()
        self.assertEqual(self.arc.mail, [])
        self.assertTrue(seen)

    def test_old_server_mailbox(self):
        self.cloud.arcade_old = True
        self.mail()
        self.service("u1")
        gems = self.ctl.game.gems
        self.refresh()
        self.assertEqual([m["id"] for m in self.arc.unclaimed()], [1])
        self.claim()
        self.assertEqual(self.ctl.game.gems, gems + 50)
        self.assertEqual(self.arc.unclaimed(), [])

    def test_config_applied(self):
        self.cloud.arcade = {"daily_cap": 7, "gem_score": 100}
        arc = self.service(None)
        seen = []
        arc.changed.connect(lambda: seen.append(1))
        arc.refresh()
        self.idle()
        self.assertEqual((arc.cfg["daily_cap"], arc.cfg["gem_score"]), (7, 100))
        self.assertTrue(seen)


class OpsMailTest(MailCase):
    """운영 우편 (이슈 #69): 오락실 우편과 한 목록, 보석·코인 받기(한 번만, 저장 뒤 서버), 글만 있는 우편, 기한, 같이 치는 기기"""

    def ops(self, **kw):
        kw.setdefault("title", "점검 보상")
        return self.cloud.add_ops_mail(["u1"], **kw)

    def box(self, mid):
        return next(b for b in self.cloud.ops_box if b["mail_id"] == mid and b["user_id"] == "u1")

    def mail_calls(self, name):
        return [r.json() for r in self.cloud.srv.find("POST", f"/rest/v1/rpc/mail_{name}")]

    def test_refresh_merges_and_announces(self):
        self.mail()
        mid = self.ops(gems=30, coins=1000)
        self.service("u1")
        self.refresh()
        self.assertEqual([(m["kind"], m["id"]) for m in self.arc.mail], [("ops", mid), ("arcade", 1)])
        self.assertEqual(self.arc.mail[0]["key"], MAIL_KEY_BASE + mid)
        self.assertEqual(self.arrived, [post_text(None, 2)])
        self.assertEqual(self.arcade_calls("mailbox"), [])                  # 새 서버: mail_inbox 하나로 둘 다
        self.ops(title="두 번째")
        self.refresh()
        self.assertEqual(self.arrived[1:], [post_text("두 번째", 1)])

    def test_claim_adds_gems_and_coins_once(self):
        mid = self.ops(gems=30, coins=1000)
        self.service("u1")
        gems, coins = self.ctl.game.gems, self.ctl.game.farm["coins"]
        self.refresh()
        self.assertTrue(self.claim())
        self.assertEqual((self.ctl.game.gems, self.ctl.game.farm["coins"]), (gems + 30, coins + 1000))
        self.assertIn(MAIL_KEY_BASE + mid, self.ctl.game.farm["arcade"]["claimed"])
        saved = self.read_save()["farm"]
        self.assertEqual((saved["gems"], saved["coins"]), (gems + 30, coins + 1000))
        self.assertIsNotNone(self.box(mid)["claimed_at"])
        self.assertEqual(self.mail_calls("claim"), [{"p_ids": [mid]}])
        self.assertEqual(self.bonuses, [ops_bonus_text("점검 보상", 30, 1000)])
        self.assertFalse(self.claim())                                      # 받을 것이 없음
        self.assertFalse(self.ctl.arcade_bonus(MAIL_KEY_BASE + mid, 30, 1000))
        self.assertEqual(self.ctl.game.gems, gems + 30)

    def test_welcome_mail_unknown_pet(self):
        """환영 우편(이슈 #112): 보낸 이 SYSTEM, 이 앱이 아직 받지 못한 서버 펫(달팽이)도 기록에 id 로 넣고 한 번만 받음"""
        from ssalmeok.core.animals import ANIMAL_BY_ID
        pet = "snail_test_only"
        self.assertNotIn(pet, ANIMAL_BY_ID)
        mid = self.ops(title="달팽이 선물", items=[{"kind": "animal", "id": pet, "n": 1}], system=True)
        self.service("u1")
        self.refresh()
        self.assertEqual(self.arc.mail[0]["sender"], "SYSTEM")
        self.assertTrue(self.claim())
        self.assertEqual(self.ctl.game.farm["animals"].get(pet), 1)
        self.assertEqual(self.read_save()["farm"]["animals"].get(pet), 1)  # 저장해도 지우지 않음 (펫을 받으면 보임)
        self.assertIsNotNone(self.box(mid)["claimed_at"])
        self.assertFalse(self.claim())
        self.assertEqual(self.ctl.game.farm["animals"].get(pet), 1)

    def test_claim_items_once(self):
        """물건(동물·스킨·바구니·자동 수확)을 값 없이 넣고, 알림 종류에 animals·cosmetics·crops, 다시 받지 않음"""
        items = [{"kind": "animal", "id": "cat", "n": 2}, {"kind": "skin", "id": "green", "n": 1},
                 {"kind": "basket", "id": "", "n": 2}, {"kind": "auto", "id": "", "n": 1}]
        mid = self.ops(items=items)
        self.service("u1")
        cap, coins = self.ctl.game.basket_cap(), self.ctl.game.farm["coins"]
        self.refresh()
        self.kinds.clear()
        self.assertTrue(self.claim())
        g = self.ctl.game
        self.assertEqual(g.farm["animals"].get("cat"), 2)
        self.assertEqual(g.basket_cap(), cap + 200)
        self.assertTrue(g.farm["auto"])
        self.assertEqual(g.farm["coins"], coins)                            # 값은 치르지 않음
        self.assertTrue({"money", "animals", "crops"} <= set().union(*self.kinds))
        self.assertEqual(self.read_save()["farm"]["animals"].get("cat"), 2)  # 받음 알리기 전에 저장
        self.assertIsNotNone(self.box(mid)["claimed_at"])
        self.assertEqual(len(self.bonuses), 1)
        self.assertIn("스킨: 기본 녹색 (이미 가짐)", self.bonuses[0])
        self.assertIn("동물:", self.bonuses[0])
        self.assertFalse(self.claim([MAIL_KEY_BASE + mid]))
        self.assertIsNone(self.ctl.mail_bonus(MAIL_KEY_BASE + mid, 0, 0, items))
        self.assertEqual(g.farm["animals"].get("cat"), 2)

    def test_same_number_both_kinds(self):
        """오락실 우편 1번과 운영 우편 1번은 다른 우편 (농장에 적는 번호가 겹치지 않음)"""
        self.mail(rid=1, gems=50)
        mid = self.ops(gems=7)
        self.assertEqual(mid, 1)
        self.service("u1")
        gems = self.ctl.game.gems
        self.refresh()
        self.claim([1])                                                     # 오락실 1번만
        self.assertEqual(self.ctl.game.gems, gems + 50)
        self.assertEqual([m["kind"] for m in self.arc.unclaimed()], ["ops"])
        self.claim([MAIL_KEY_BASE + 1])
        self.assertEqual(self.ctl.game.gems, gems + 57)

    def test_message_only_not_written_to_farm(self):
        mid = self.ops(body="이벤트 안내")
        self.service("u1")
        self.refresh()
        claimed = list(self.ctl.game.farm["arcade"]["claimed"])
        self.assertTrue(self.claim())
        self.assertEqual(self.ctl.game.farm["arcade"]["claimed"], claimed)
        self.assertIsNotNone(self.box(mid)["claimed_at"])
        self.assertEqual(self.bonuses, [])
        self.assertEqual(self.arc.unclaimed(), [])

    def test_expired_not_claimable(self):
        mid = self.ops(gems=10, expires_at=self.cloud.server_time() + 3600)
        self.cloud.ops_mail[mid]["expires_at"] = self.cloud.server_time() - 5
        self.service("u1")
        gems = self.ctl.game.gems
        self.refresh()
        self.assertEqual(len(self.arc.mail), 1)
        self.assertTrue(self.arc.expired(self.arc.mail[0]))
        self.assertEqual(self.arc.unclaimed(), [])
        self.assertEqual(self.arrived, [])                                  # 기한이 지난 우편은 '왔어요' 없음
        self.assertFalse(self.claim([MAIL_KEY_BASE + mid]))
        self.assertEqual(self.ctl.game.gems, gems)
        self.assertEqual(self.mail_calls("claim"), [])

    def test_lost_claim_resent_without_reward(self):
        mid = self.ops(gems=30, coins=5)
        self.service("u1")
        gems = self.ctl.game.gems
        self.refresh()
        self.cloud.srv.on("POST", "/rest/v1/rpc/mail_claim", (500, {"message": "boom"}))
        self.claim()
        self.assertEqual(self.ctl.game.gems, gems + 30)
        self.assertIsNone(self.box(mid)["claimed_at"])
        self.assertEqual(self.arc.unclaimed(), [])                          # 이 농장은 받음
        total, _settings, farm = load()
        self.cloud.srv.on("POST", "/rest/v1/rpc/mail_claim", self.cloud._mail_claim)
        self.service("u1", farm=farm, total=total)
        gc.collect()
        self.refresh()
        self.idle()
        self.assertEqual(self.ctl.game.gems, gems + 30)                     # 다시 더하지 않음
        self.assertIsNotNone(self.box(mid)["claimed_at"])
        self.assertEqual((self.bonuses, self.arrived), ([], []))

    def test_save_failure_sends_no_claim(self):
        mid = self.ops(gems=30)
        self.service("u1")
        self.refresh()
        with mock.patch.object(self.ctl, "save_now", return_value=False):
            self.claim()
        self.assertEqual(self.mail_calls("claim"), [])
        self.assertIsNone(self.box(mid)["claimed_at"])

    def test_helper_blocked_but_message_ok(self):
        paid = self.ops(gems=30)
        note = self.ops(title="안내", body="글만")
        self.service("u1")
        self.refresh()
        blocked = []
        self.ctl.blocked.connect(blocked.append)
        self.ctl.online.helping = True
        self.ctl.online.other_name = "폰"
        gems = self.ctl.game.gems
        self.assertFalse(self.claim([MAIL_KEY_BASE + paid]))
        self.assertEqual(len(blocked), 1)                                   # [여기를 주 기기로] 상자로 가는 신호
        self.assertIn("폰", blocked[0])
        self.assertFalse(self.claim())                                      # 모두 받기도 (보상이 섞이면) 막음
        self.assertEqual(len(blocked), 2)
        self.assertEqual(self.ctl.game.gems, gems)
        self.assertTrue(self.claim([MAIL_KEY_BASE + note]))                 # 글만 있는 우편은 확인할 수 있음
        self.assertIsNotNone(self.box(note)["claimed_at"])
        self.assertIsNone(self.box(paid)["claimed_at"])

    def test_old_server_without_mail_inbox(self):
        self.cloud.mail_old = True
        self.mail()
        self.ops(gems=30)
        self.service("u1")
        self.refresh()
        self.assertEqual([m["kind"] for m in self.arc.mail], ["arcade"])    # 운영 우편은 모름
        self.assertEqual(len(self.arcade_calls("mailbox")), 1)
        self.claim()
        self.assertIsNotNone(self.cloud.arcade_mail[0]["claimed_at"])

    def test_minute_tick_reads_mail_and_config_every_30(self):
        self.service("u1")
        for _ in range(ui_arcade.CONFIG_EVERY):
            self.arc.tick()
            self.idle()
        self.assertEqual(len(self.cloud.srv.find("POST", "/rest/v1/rpc/mail_inbox")), ui_arcade.CONFIG_EVERY)
        self.assertEqual(len(self.arcade_calls("config")), 1)               # 설정은 30번에 한 번

    def test_minute_tick_not_logged_in_asks_nothing(self):
        self.service(None)
        for _ in range(ui_arcade.CONFIG_EVERY - 1):
            self.arc.tick()
            self.idle()
        self.assertEqual([r.path for r in self.cloud.srv.requests if "/rpc/mail_" in r.path or "/rpc/arcade_" in r.path], [])
        self.assertEqual(ui_arcade.MAIL_CHECK_MS, 60 * 1000)


class StartTest(ArcadeCase):
    def test_mail_checked_again_later(self):
        self.make()
        with mock.patch.object(ui_arcade, "ARCADE_FIRST_MS", 0), mock.patch.object(ui_arcade, "MAIL_CHECK_MS", 5), \
                mock.patch.object(ArcadeService, "refresh") as refresh:
            self.ctl.start_arcade()
            end = time.monotonic() + 2
            while refresh.call_count < 3 and time.monotonic() < end:
                APP.processEvents()
                time.sleep(0.005)
            self.assertGreaterEqual(refresh.call_count, 3)               # 켠 뒤 한 번, 그 뒤 MAIL_CHECK_MS 마다
            self.ctl.arcade._timer.stop()                                # 5ms 타이머가 다음 테스트의 refresh 를 부르지 않게

    def test_start_arcade_once_and_refresh_later(self):
        self.make()
        self.assertIsNone(self.ctl.arcade)
        with mock.patch.object(ui_arcade, "ARCADE_FIRST_MS", 0), \
                mock.patch.object(ArcadeService, "refresh") as refresh:
            arc = self.ctl.start_arcade()
            self.assertIs(self.ctl.start_arcade(), arc)
            self.assertIs(self.ctl.arcade, arc)
            end = time.monotonic() + 2
            while not refresh.called and time.monotonic() < end:
                APP.processEvents()
                time.sleep(0.005)
            self.assertEqual(refresh.call_count, 1)
        self.assertEqual(arc.cfg, ui_arcade.clean_config(None))

    def test_controller_reward_and_bonus(self):
        self.make()
        gems = self.ctl.game.gems
        cfg = copy.deepcopy(DEFAULT_CONFIG)
        cfg["daily_cap"] = 4
        self.assertEqual(self.ctl.arcade_reward(10, GAME, cfg), 4)
        self.assertEqual(self.ctl.arcade_reward(10, GAME, cfg), 0)
        self.assertEqual(self.ctl.arcade_reward(10, "whack", cfg), 4)         # 다른 게임은 따로 셈
        self.assertTrue(self.ctl.arcade_bonus(3, 50))
        self.assertFalse(self.ctl.arcade_bonus(3, 50))
        self.assertEqual(self.ctl.game.gems, gems + 58)
        self.assertEqual(self.read_save()["farm"]["gems"], gems + 58)
        self.assertIn(frozenset({"money"}), self.kinds)


if __name__ == "__main__":
    unittest.main()
