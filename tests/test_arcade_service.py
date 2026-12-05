"""오락실 판 흐름(ui/arcade.py 의 ArcadeService)과 Controller.arcade_* 테스트: 판 시작·끝, 보석(서버 값과 앱 쪽 남은 수 중 작은 쪽),
로그인 안 함(서버에 쓰지 않음), 끝낼 때 서버가 닫힘(앱 규칙, 다시 보내지 않음), 같이 치는 기기(0개), 주간 1등 우편함(한 번만).
가짜 서버(online_fake.FakeCloud)와 임시 저장 폴더만 씁니다. 화면 없이(offscreen) 돕니다."""
import copy
import time
import unittest
from unittest import mock

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from net_fake import closed_url
from test_online_service import OnlineCase
from test_window import APP

from ssalmeok.core.arcade import GAME_BY_ID, kst_day  # noqa: E402
from ssalmeok.core.balance.arcade import DEFAULT_CONFIG  # noqa: E402
from ssalmeok.core.farm import new_farm  # noqa: E402
from ssalmeok.storage.save import load  # noqa: E402
from ssalmeok.ui import arcade as ui_arcade  # noqa: E402
from ssalmeok.ui.arcade import ArcadeService  # noqa: E402
from ssalmeok.view.arcade import bonus_text  # noqa: E402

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
        self.assertEqual(self.ctl.game.arcade_left(self.arc.cfg, GAME), 0)

    def test_server_grant_capped_per_game(self):
        """서버가 준 보석은 그 판의 게임 칸에만 쌓이고, 다른 게임의 남은 수는 그대로"""
        arc = self.service("u1")
        res = self.play()
        self.assertEqual(res["mode"], "server")
        self.assertEqual(self.ctl.game.farm["arcade"]["by_game"][GAME], res["gems"])
        self.assertEqual(arc.left(GAME), DEFAULT_CONFIG["daily_cap"] - res["gems"])
        self.assertEqual(arc.left("whack"), DEFAULT_CONFIG["daily_cap"])

    def test_whack_server_grant_lands_in_whack_only(self):
        """로그인한 두더지 판: 서버가 준 보석(1500 // 500 = 3)은 farm arcade.by_game["whack"]에만 쌓이고, word_rain 상한은 그대로.
        clean_counts 가 아직 두더지 칸(hits/taps/stage)을 보내지 않으므로(다음 작업) 판을 보내는 쪽만 그대로 통과시킴."""
        arc = self.service("u1")
        cap = DEFAULT_CONFIG["daily_cap"]
        gems = self.ctl.game.gems
        counts = {"hits": 20, "taps": 25, "stage": 3}
        arc.begin("whack")
        self.idle()
        self.cloud.time_shift += 60.0
        with mock.patch("ssalmeok.net.arcade.clean_counts", side_effect=dict):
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


class BonusTest(ArcadeCase):
    def mail(self, rid=1, gems=50):
        self.cloud.arcade_mail.append({"id": rid, "user_id": "u1", "game": GAME,
                                       "week": self.cloud.arcade_week(1), "gems": gems, "claimed": False})

    def test_bonus_once_even_if_claim_lost(self):
        self.mail()
        self.service("u1")
        gems = self.ctl.game.gems
        self.cloud.srv.on("POST", "/rest/v1/rpc/arcade_claim", (500, {"message": "boom"}))   # 받음 알리기가 실패
        self.arc.refresh()
        self.idle()
        self.assertEqual(self.ctl.game.gems, gems + 50)
        self.assertEqual(self.bonuses, [bonus_text(GAME_BY_ID[GAME]["name"], 50)])
        self.assertEqual(self.read_save()["farm"]["gems"], gems + 50)        # 받음 알리기 전에 저장
        self.assertFalse(self.cloud.arcade_mail[0]["claimed"])
        # 앱을 다시 켬 (같은 농장): 보석은 더하지 않고 받음만 알림
        total, _settings, farm = load()
        self.cloud.srv.on("POST", "/rest/v1/rpc/arcade_claim", self.cloud._arcade_claim)
        self.service("u1", farm=farm, total=total)
        self.assertEqual(self.ctl.game.gems, gems + 50)
        self.arc.refresh()
        self.idle()
        self.assertEqual(self.ctl.game.gems, gems + 50)
        self.assertEqual(self.bonuses, [])
        self.assertTrue(self.cloud.arcade_mail[0]["claimed"])
        self.arc.refresh()                                   # 우편함이 비면 더 묻지 않음
        self.idle()
        self.assertEqual(len(self.arcade_calls("claim")), 2)

    def test_claim_sent_even_with_unsaved_typing(self):
        """다시 켠 뒤 키를 쳐서 저장할 것이 남아 있어도(보통 상황) 저장하고 '받음'을 알림. 보석은 한 번만"""
        self.mail()
        self.service("u1")
        gems = self.ctl.game.gems
        self.cloud.srv.on("POST", "/rest/v1/rpc/arcade_claim", (500, {"message": "boom"}))
        self.arc.refresh()
        self.idle()
        self.assertFalse(self.cloud.arcade_mail[0]["claimed"])
        total, _settings, farm = load()
        self.cloud.srv.on("POST", "/rest/v1/rpc/arcade_claim", self.cloud._arcade_claim)
        self.service("u1", farm=farm, total=total)
        self.ctl.press(3)
        self.assertTrue(self.ctl.unsaved)
        self.arc.refresh()
        self.idle()
        self.assertTrue(self.cloud.arcade_mail[0]["claimed"])
        self.assertEqual(self.ctl.game.gems, gems + 50)
        self.assertEqual(self.bonuses, [])
        self.assertFalse(self.ctl.unsaved)

    def test_many_mail_at_most_claimed_keep_per_refresh(self):
        """우편함이 CLAIMED_KEEP(20)보다 많으면 한 번에 20개만: 밀려난 번호를 두 번 주지 않음"""
        for i in range(1, 26):
            self.mail(rid=i)
        self.service("u1")
        gems = self.ctl.game.gems
        self.arc.refresh()
        self.idle()
        self.assertEqual(self.ctl.game.gems, gems + 20 * 50)
        self.assertEqual(sum(m["claimed"] for m in self.cloud.arcade_mail), 20)
        self.arc.refresh()
        self.idle()
        self.assertEqual(self.ctl.game.gems, gems + 25 * 50)
        self.assertTrue(all(m["claimed"] for m in self.cloud.arcade_mail))
        self.arc.refresh()
        self.idle()
        self.assertEqual(self.ctl.game.gems, gems + 25 * 50)
        self.assertEqual(len(self.bonuses), 25)

    def test_bonus_clamped_to_weekly_bonus(self):
        self.mail(gems=500)
        self.service("u1")
        gems = self.ctl.game.gems
        self.arc.refresh()
        self.idle()
        self.assertEqual(self.ctl.game.gems, gems + DEFAULT_CONFIG["weekly_bonus"])
        self.assertTrue(self.cloud.arcade_mail[0]["claimed"])

    def test_not_logged_in_no_inbox(self):
        self.service(None)
        self.arc.refresh()
        self.idle()
        self.assertEqual(self.arcade_calls(), ["/rest/v1/rpc/arcade_config"])

    def test_helper_skips_inbox(self):
        self.mail()
        self.service("u1")
        self.ctl.online.helping = True
        gems = self.ctl.game.gems
        self.arc.refresh()
        self.idle()
        self.assertEqual(self.arcade_calls("inbox"), [])
        self.assertEqual(self.ctl.game.gems, gems)

    def test_config_applied(self):
        self.cloud.arcade = {"daily_cap": 7, "gem_score": 100}
        arc = self.service(None)
        seen = []
        arc.changed.connect(lambda: seen.append(1))
        arc.refresh()
        self.idle()
        self.assertEqual((arc.cfg["daily_cap"], arc.cfg["gem_score"]), (7, 100))
        self.assertTrue(seen)


class StartTest(ArcadeCase):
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
