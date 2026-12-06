"""오락실 통신 테스트: net/arcade.py (서버 약속 supabase/migrations/20261216000000_arcade.sql)와 가짜 서버
(online_fake.FakeCloud 의 arcade_*, admin_fake.AdminCloud 의 admin_arcade_*)가 서버와 같은 규칙으로 답하는지.
진짜 네트워크는 쓰지 않고, 서버 시계는 cloud.time_shift 로 앞으로 돌립니다."""
import datetime
import time
import unittest

from admin_fake import AdminCloud
from net_fake import FakeSupabase
from online_fake import KEY, FakeCloud
from test_net_account import FakeAuth

from ssalmeok.net import admin as AD
from ssalmeok.net import arcade as N
from ssalmeok.net.client import ApiError, AuthError, Client

try:
    from ssalmeok.core.arcade import clean_config
except ImportError:                                  # Task 1 이 아직 들어오지 않음
    clean_config = None

DAY = 86400.0
WEDNESDAY_NOON = datetime.datetime(2026, 12, 9, 3, 0, tzinfo=datetime.timezone.utc).timestamp()   # 한국 시각 수요일 낮 12시


def counts(words=20, letters=100, stage=2):
    return {"words": words, "letters": letters, "stage": stage}


GOOD = counts()      # 20초 안에 칠 수 있는 100글자, 20단어면 2단계까지, 점수는 6000까지
BIG = counts(220, 220, 15)   # 20초에 칠 수 있는 가장 많은 글자(220), 점수는 99000까지


class Base(unittest.TestCase):
    CLOUD = FakeCloud

    def setUp(self):
        self.cloud = self.CLOUD()
        self.addCleanup(self.cloud.close)
        self.cloud.time_shift = WEDNESDAY_NOON - time.time()      # 주·날짜 경계에 걸리지 않게 서버 시계를 수요일 낮으로
        for uid, nick, role in (("a", "에이", "user"), ("b", "비", "user"), ("c", "씨", "user"), ("boss", "관리", "owner")):
            self.cloud.add_user(uid, nick, role=role)
        self.api = self.arcade("a")

    def arcade(self, uid):
        auth = FakeAuth(uid, f"acc-{uid}")
        return N.Arcade(Client(self.cloud.url, KEY, token=auth.access_token, sleep=lambda s: None), auth)

    def play(self, api, score, secs=20, cts=None, game="word_rain"):
        """판 하나를 시작하고 secs 초 뒤에 끝냄 (서버 시계를 돌림). 끝내기 결과"""
        rid = api.start(game)
        self.cloud.time_shift += secs
        return api.finish(rid, score, cts or BIG, game)

    def sent(self, name):
        return [r.json() for r in self.cloud.srv.find("POST", f"/rest/v1/rpc/{name}")]


class RunTest(Base):
    def test_start_and_finish_give_gems(self):
        rid = self.api.start("word_rain")
        self.assertIsInstance(rid, int)
        self.assertGreater(rid, 0)
        self.cloud.time_shift += 20
        got = self.api.finish(rid, 1700, GOOD, "word_rain")                     # 1700 // 500 = 3
        self.assertEqual(got, {"gems": 3, "score": 1700, "best": 1700, "rank": 1, "cap_left": 27, "status": "done"})

    def test_too_short_gives_no_gems_but_ranks(self):
        got = self.play(self.api, 1000, secs=5, cts=counts(5, 40, 1))       # min_seconds 10 보다 짧음
        self.assertEqual((got["gems"], got["status"], got["rank"], got["best"]), (0, "done", 1, 1000))

    def test_daily_cap_and_next_day(self):
        first = self.play(self.api, 90000)                         # 180 보석이지만 하루 30
        self.assertEqual((first["gems"], first["cap_left"]), (30, 0))
        second = self.play(self.api, 2000)
        self.assertEqual((second["gems"], second["cap_left"]), (0, 0))
        self.cloud.time_shift += DAY                                # 다음 날
        third = self.play(self.api, 2000)
        self.assertEqual((third["gems"], third["cap_left"]), (4, 26))

    def test_cap_counts_all_games_partial(self):
        self.play(self.api, 12000)                                  # 24 보석
        got = self.play(self.api, 12000)                            # 남은 6
        self.assertEqual((got["gems"], got["cap_left"]), (6, 0))

    def test_rejected_checks(self):
        cases = (("letters", 2000, counts(5, 5000, 2)),             # 글자가 너무 많음
                 ("letters", 500, counts(50, 20, 1)),               # 단어가 글자보다 많음
                 ("stage", 500, counts(14, 100, 2)),                # 14단어면 1단계
                 ("score", 100000, counts(20, 100, 2)),             # 점수가 글자 x 10 x 단계 x 3 보다 큼
                 ("stage", 500, {"words": "x", "letters": 100, "stage": 2}),     # 앱이 0 으로 정리해서 보냄
                 ("stage", 500, {"words": 20, "letters": 100}))
        for reason, score, cts in cases:
            with self.subTest(reason=reason, counts=cts):
                got = self.play(self.api, score, cts=cts)
                self.assertEqual((got["status"], got["gems"], got["best"], got["rank"]), ("rejected", 0, None, None))
                self.assertEqual(self.cloud.arcade_runs[max(self.cloud.arcade_runs)]["reason"], reason)
        self.assertEqual(self.api.board("word_rain")["top"], [])

    def test_server_rejects_missing_counts(self):
        rid = self.api.start("word_rain")                           # 앱을 거치지 않고 이상한 횟수를 바로 보냄
        self.cloud.time_shift += 20
        got = self.api.client.rpc("arcade_finish", {"p_run_id": rid, "p_score": 500, "p_counts": {"words": "x"}})
        self.assertEqual((got["status"], got["gems"]), ("rejected", 0))
        self.assertEqual(self.cloud.arcade_runs[rid]["reason"], "counts")

    def test_boundaries_are_inclusive(self):
        # 20초: 글자 최대 20 x 10 + 20 = 220, 단계는 1 + 30 // 15 = 3, 점수 최대 220 x 10 x 3 x 3
        got = self.play(self.api, 220 * 10 * 3 * 3, cts=counts(30, 220, 3))
        self.assertEqual(got["status"], "done")

    def test_second_finish_and_foreign_run_invalid(self):
        rid = self.api.start("word_rain")
        self.cloud.time_shift += 20
        self.assertEqual(self.api.finish(rid, 1000, GOOD, "word_rain")["status"], "done")
        with self.assertRaises(ApiError) as cm:
            self.api.finish(rid, 1000, GOOD, "word_rain")
        self.assertTrue(cm.exception.matches("arcade_run_invalid"))
        self.assertEqual(str(cm.exception), N.ARCADE_MESSAGES["arcade_run_invalid"])
        mine = self.api.start("word_rain")
        with self.assertRaises(ApiError) as cm:                     # 남의 판
            self.arcade("b").finish(mine, 100, GOOD, "word_rain")
        self.assertTrue(cm.exception.matches("arcade_run_invalid"))
        with self.assertRaises(ApiError):                           # 없는 판
            self.api.finish(999, 100, GOOD, "word_rain")

    def test_two_hours_later_is_invalid_and_void_on_next_start(self):
        rid = self.api.start("word_rain")
        self.cloud.time_shift += 7300
        with self.assertRaises(ApiError) as cm:
            self.api.finish(rid, 100, GOOD, "word_rain")
        self.assertTrue(cm.exception.matches("arcade_run_invalid"))
        self.api.start("word_rain")
        self.assertEqual(self.cloud.arcade_runs[rid]["status"], "void")

    def test_unknown_game_and_busy(self):
        with self.assertRaises(ApiError) as cm:
            self.api.start("pong")
        self.assertTrue(cm.exception.matches("arcade_game_invalid"))
        self.assertEqual(str(cm.exception), N.ARCADE_MESSAGES["arcade_game_invalid"])
        with self.assertRaises(ApiError) as cm:
            self.api.board("pong")
        self.assertTrue(cm.exception.matches("arcade_game_invalid"))
        for _ in range(60):                                         # 한 게임은 1시간에 60번까지
            self.api.start("word_rain")
        with self.assertRaises(ApiError) as cm:
            self.api.start("word_rain")
        self.assertTrue(cm.exception.matches("arcade_busy"))
        self.assertEqual(str(cm.exception), N.ARCADE_MESSAGES["arcade_busy"])
        self.cloud.time_shift += 3700                               # 1시간이 지나면 다시 시작할 수 있음
        self.assertGreater(self.api.start("word_rain"), 0)

    def test_busy_is_per_game(self):
        for _ in range(60):
            self.api.start("word_rain")
        self.assertGreater(self.api.start("whack"), 0)              # 다른 게임은 따로 셈

    def test_whack_run_checked_and_capped_per_game(self):
        """두더지 판은 가짜 서버(= 서버 private.arcade_check_whack)가 확인하고, 하루 보석은 게임 칸에 따로 쌓임."""
        day = self.cloud.kst_date(self.cloud.server_time())
        rid = self.api.start("whack")
        self.cloud.time_shift += 60
        got = self.api.finish(rid, 1500, {"hits": 20, "taps": 25, "stage": 3}, "whack")
        self.assertEqual(got, {"gems": 3, "score": 1500, "best": 1500, "rank": 1, "cap_left": 27, "status": "done"})
        self.assertEqual(self.cloud.arcade_daily, {("a", day, "whack"): 3})
        rid = self.api.start("whack")
        self.cloud.time_shift += 60
        bad = self.api.finish(rid, 1500, {"hits": 30, "taps": 25, "stage": 3}, "whack")
        self.assertEqual((bad["status"], bad["gems"]), ("rejected", 0))
        self.assertEqual(self.cloud.arcade_runs[rid]["reason"], "taps")

    def test_sends_whole_numbers_only(self):
        rid = self.api.start("word_rain")
        self.cloud.time_shift += 20
        self.api.finish(rid, 1700.0, {"words": 20.0, "letters": 100, "stage": 2, "extra": "x"}, "word_rain")
        sent = self.sent("arcade_finish")[-1]
        self.assertEqual(sent, {"p_run_id": rid, "p_score": 1700, "p_counts": {"words": 20, "letters": 100, "stage": 2}})
        self.assertIs(type(sent["p_score"]), int)
        self.assertTrue(all(type(v) is int for v in sent["p_counts"].values()))
        rid = self.api.start("word_rain")
        self.api.finish(rid, -5, None, "word_rain")                              # 이상한 값도 정수로 보냄 (서버가 거절)
        sent = self.sent("arcade_finish")[-1]
        self.assertEqual((sent["p_score"], sent["p_counts"]), (0, {"words": 0, "letters": 0, "stage": 0}))

    def test_finish_sends_game_counts(self):
        rid = self.api.start("whack")
        self.cloud.time_shift += 60
        self.api.finish(rid, 1500, {"hits": 20, "taps": 25, "stage": 3, "words": 9}, "whack")
        self.assertEqual(self.sent("arcade_finish")[-1]["p_counts"], {"hits": 20, "taps": 25, "stage": 3})

    def test_needs_login(self):
        guest = self.arcade("a")
        guest.auth.user_id = None
        n = len(self.cloud.srv.requests)
        for call in (lambda: guest.start("word_rain"), lambda: guest.finish(1, 1, GOOD, "word_rain"), lambda: guest.board("word_rain"),
                     guest.inbox, lambda: guest.claim([1]), lambda: guest.admin_top("word_rain"),
                     lambda: guest.admin_void(1), lambda: guest.admin_config({"daily_cap": 5})):
            with self.assertRaises(AuthError):
                call()
        self.assertEqual(len(self.cloud.srv.requests), n)           # 서버에는 보내지도 않음

    @unittest.skipIf(clean_config is None, "Task 1 clean_config 아직 없음")
    def test_config_without_login(self):
        guest = self.arcade("a")
        guest.auth.user_id = None
        cfg = guest.config()
        self.assertEqual(cfg, clean_config(self.cloud.arcade_cfg()))
        self.assertEqual(cfg["games"]["word_rain"]["stage_words"], 15)


class BoardTest(Base):
    def test_ranking_ties_and_ineligible(self):
        self.cloud.add_user("d", "디")
        self.cloud.add_user("e", "이")
        self.cloud.add_user("f", "에프")
        self.cloud.users["d"]["profile"]["public_rank"] = False       # 순위 공개를 껐음
        self.cloud.flagged.add("e")                                  # 매크로 의심
        self.cloud.users["f"]["save"] = {"farm": {"dev": "debug"}, "total": 1}   # 디버그로 고친 농장
        for uid, score in (("a", 3000), ("b", 3000), ("c", 1000), ("d", 9000), ("e", 9000), ("f", 9000)):
            self.play(self.arcade(uid), score)
        board = self.api.board("word_rain")
        self.assertEqual([(t["rank"], t["nickname"], t["score"]) for t in board["top"]],
                         [(1, "에이", 3000), (1, "비", 3000), (3, "씨", 1000)])        # 같은 점수는 같은 등수, 먼저 낸 사람이 위
        self.assertEqual(board["me"], {"best": 3000, "rank": 1})
        self.assertIsNone(board["last"])
        self.assertIsInstance(board["top"][0]["at"], float)
        self.assertIsInstance(board["week"], str)
        mine = self.arcade("d").board("word_rain")
        self.assertEqual(mine["me"], {"best": 9000, "rank": None})   # 판은 있지만 순위 대상이 아님

    def test_best_of_week_only(self):
        self.play(self.api, 1000)
        self.play(self.api, 3000)
        self.play(self.api, 2000)
        board = self.api.board("word_rain")
        self.assertEqual([t["score"] for t in board["top"]], [3000])    # 한 사람은 한 줄 (최고 점수)
        self.assertEqual(board["me"], {"best": 3000, "rank": 1})
        self.assertEqual(self.play(self.api, 500)["best"], 3000)

    def test_weekly_settlement_once_ties_win(self):
        self.play(self.api, 4000)
        self.play(self.arcade("b"), 4000)
        self.play(self.arcade("c"), 1000)
        self.cloud.time_shift += 8 * DAY                              # 다음 주
        board = self.arcade("c").board("word_rain")                   # 정산은 아무나 부를 때 한 번
        self.assertEqual(board["top"], [])
        self.assertIsNone(board["me"])
        self.assertEqual(board["last"]["score"], 4000)
        self.assertIn(board["last"]["nickname"], ("에이", "비"))
        self.assertEqual(len(self.cloud.arcade_weeks), 1)
        self.arcade("a").board("word_rain")
        self.assertEqual(len(self.cloud.arcade_weeks), 1)             # 다시 정산하지 않음
        a_mail = self.api.inbox()
        b_mail = self.arcade("b").inbox()
        self.assertEqual(len(a_mail), 1)
        self.assertEqual(len(b_mail), 1)
        self.assertEqual({k: a_mail[0][k] for k in ("game", "gems")}, {"game": "word_rain", "gems": 50})
        self.assertEqual([(m["rank"], m["gems"]) for m in self.arcade("c").inbox()], [(3, 15)])   # 1등이 둘이면 다음은 3등
        self.assertEqual(self.api.inbox(), a_mail)                    # 받기 전에는 그대로
        self.assertEqual(len(self.cloud.arcade_mail), 3)              # 우편함에 두 번 들어가지 않음
        self.assertEqual(self.api.claim([a_mail[0]["id"], 999]), 1)
        self.assertEqual(self.api.claim([a_mail[0]["id"]]), 0)        # 이미 받음
        self.assertEqual(self.api.inbox(), [])
        self.assertEqual(self.api.claim([b_mail[0]["id"]]), 0)        # 남의 것은 못 받음
        self.assertEqual(len(self.arcade("b").inbox()), 1)

    def test_inbox_settles_without_board_and_claim_empty(self):
        self.play(self.api, 2000)
        self.cloud.time_shift += 8 * DAY
        mail = self.api.inbox()                                       # 우편함만 불러도 정산
        self.assertEqual([m["gems"] for m in mail], [50])
        n = len(self.sent("arcade_claim"))
        self.assertEqual(self.api.claim([]), 0)
        self.assertEqual(len(self.sent("arcade_claim")), n)           # 빈 목록은 보내지 않음
        self.assertEqual(self.api.claim([mail[0]["id"], mail[0]["id"], "x", True, 0]), 1)
        self.assertEqual(self.sent("arcade_claim")[-1], {"p_ids": [mail[0]["id"]]})

    def test_no_bonus_when_zero(self):
        self.cloud.arcade["weekly_bonus"] = 0
        self.play(self.api, 2000)
        self.cloud.time_shift += 8 * DAY
        self.assertEqual(self.api.inbox(), [])

    def test_settlement_top_three_with_ties(self):
        for uid, score in (("a", 3000), ("b", 2000), ("c", 2000)):
            self.play(self.arcade(uid), score)
        self.cloud.add_user("d", "디")
        self.play(self.arcade("d"), 1000)                             # 4등 (2등이 둘이라 3등은 없음)
        self.cloud.time_shift += 8 * DAY
        got = {u: [(m["rank"], m["gems"]) for m in self.arcade(u).inbox()] for u in ("a", "b", "c", "d")}
        self.assertEqual(got, {"a": [(1, 50)], "b": [(2, 30)], "c": [(2, 30)], "d": []})
        board = self.api.board("word_rain")
        self.assertEqual([(p["rank"], p["nickname"], p["score"], p["gems"]) for p in board["last_podium"]],
                         [(1, "에이", 3000, 50), (2, "비", 2000, 30), (2, "씨", 2000, 30)])
        self.assertEqual(board["last"]["nickname"], "에이")             # 예전 칸 그대로

    def test_zero_prize_stays_in_podium_without_mail(self):
        self.cloud.arcade["weekly_bonus_3"] = 0
        for uid, score in (("a", 3000), ("b", 2000), ("c", 1000)):
            self.play(self.arcade(uid), score)
        self.cloud.time_shift += 8 * DAY
        self.assertEqual(self.arcade("c").inbox(), [])
        self.assertEqual([(p["rank"], p["gems"]) for p in self.api.board("word_rain")["last_podium"]],
                         [(1, 50), (2, 30), (3, 0)])

    def test_podium_is_a_snapshot(self):
        self.play(self.api, 3000)
        self.cloud.time_shift += 8 * DAY
        self.api.inbox()                                              # 정산
        self.cloud.flagged.add("a")                                   # 정산 뒤 의심 표시가 붙어도
        self.assertEqual([p["nickname"] for p in self.arcade("b").board("word_rain")["last_podium"]], ["에이"])

    def test_ends_at_is_next_monday_kst(self):
        board = self.api.board("word_rain")
        monday = datetime.datetime(2026, 12, 13, 15, 0, tzinfo=datetime.timezone.utc).timestamp()   # 12월 14일 0시 KST
        self.assertEqual(board["ends_at"], monday)

    def test_mailbox_keeps_claimed_newest_first(self):
        self.play(self.api, 3000)
        self.cloud.time_shift += 8 * DAY
        self.play(self.api, 3000)
        self.cloud.time_shift += 7 * DAY
        mail = self.api.mailbox()
        self.assertEqual([(m["rank"], m["gems"], m["claimed_at"]) for m in mail], [(1, 50, None), (1, 50, None)])
        self.assertGreater(mail[0]["id"], mail[1]["id"])               # 최근 것이 위
        self.api.claim([mail[1]["id"]])
        again = self.api.mailbox()
        self.assertEqual([m["id"] for m in again], [m["id"] for m in mail])   # 받은 것도 남음
        self.assertIsNone(again[0]["claimed_at"])
        self.assertIsInstance(again[1]["claimed_at"], float)
        self.assertEqual([m["id"] for m in self.api.inbox()], [mail[0]["id"]])

    def test_mailbox_on_old_server_falls_back_to_inbox(self):
        self.play(self.api, 3000)
        self.cloud.time_shift += 8 * DAY
        self.cloud.arcade_old = True                                  # arcade_mailbox 가 없는 서버 (404)
        mail = self.api.mailbox()
        self.assertEqual([(m["rank"], m["gems"], m["claimed_at"]) for m in mail], [(1, 50, None)])
        self.api.claim([mail[0]["id"]])
        self.assertEqual(self.api.mailbox(), [])                      # 예전 서버는 받은 내역을 주지 않음

    def test_week_with_only_ineligible_has_no_winner(self):
        self.cloud.users["a"]["profile"]["public_rank"] = False
        self.play(self.api, 2000)
        self.cloud.time_shift += 8 * DAY
        self.assertEqual(self.api.inbox(), [])
        self.assertIsNone(self.api.board("word_rain")["last"])


class CleanTest(unittest.TestCase):
    """서버가 이상한 값을 줘도 정리해서 돌려줌 (순수 함수와 가짜 서버 답)"""

    def setUp(self):
        self.srv = FakeSupabase()
        self.addCleanup(self.srv.close)
        auth = FakeAuth("me", "jwt")
        self.api = N.Arcade(Client(self.srv.url, KEY, token=auth.access_token, sleep=lambda s: None), auth)

    def reply(self, name, body):
        self.srv.on("POST", f"/rest/v1/rpc/{name}", (200, body))

    def test_start(self):
        self.reply("arcade_start", {"run_id": 7, "started_at": "x"})
        self.assertEqual(self.api.start("word_rain"), 7)
        for bad in ({"run_id": "x"}, {"run_id": None}, {"run_id": True}, {"run_id": -3}, {}, None, "x", []):
            self.reply("arcade_start", bad)
            self.assertEqual(self.api.start("word_rain"), 0, bad)
        self.reply("arcade_start", {"run_id": "12"})
        self.assertEqual(self.api.start("word_rain"), 12)

    def test_finish(self):
        self.reply("arcade_finish", {"gems": "x", "score": None, "best": "y", "rank": -1, "cap_left": [], "status": "??"})
        self.assertEqual(self.api.finish(1, 5, GOOD, "word_rain"),
                         {"gems": 0, "score": 0, "best": None, "rank": None, "cap_left": 0, "status": "rejected"})
        self.reply("arcade_finish", {"gems": -4, "score": 1.9e3, "best": 2000, "rank": "3", "cap_left": "7", "status": "done"})
        self.assertEqual(self.api.finish(1, 5, GOOD, "word_rain"),
                         {"gems": 0, "score": 1900, "best": 2000, "rank": 3, "cap_left": 7, "status": "done"})
        for bad in (None, [], "x", 5):
            self.reply("arcade_finish", bad)
            self.assertEqual(self.api.finish(1, 5, GOOD, "word_rain")["gems"], 0)
        # 거절된 판(또는 모르는 상태)이면 서버가 보석을 줬다고 해도 0
        for st in ("rejected", "??", None):
            self.reply("arcade_finish", {"gems": 9, "score": 5, "status": st})
            self.assertEqual(self.api.finish(1, 5, GOOD, "word_rain")["gems"], 0, st)

    def test_clean_counts_per_game(self):
        self.assertEqual(N.clean_counts({"hits": 3, "taps": 5, "stage": 2, "words": 9}, "whack"),
                         {"hits": 3, "taps": 5, "stage": 2})
        self.assertEqual(N.clean_counts({"words": 1}, "word_rain"), {"words": 1, "letters": 0, "stage": 0})
        self.assertEqual(N.clean_counts({"hits": 1}, "nope"), {})

    def test_score_and_counts_are_clamped_to_server_limit(self):
        self.reply("arcade_finish", {"status": "done"})
        self.api.finish(1, 5 * 10 ** 12, {"words": 10 ** 10, "letters": 7, "stage": 1}, "word_rain")
        sent = self.srv.find("POST", "/rest/v1/rpc/arcade_finish")[-1].json()
        self.assertEqual(sent["p_score"], 10 ** 9)
        self.assertEqual(sent["p_counts"], {"words": 10 ** 9, "letters": 7, "stage": 1})

    def test_board(self):
        self.reply("arcade_board", {
            "week": "2026-12-14", "top": [{"rank": 1, "nickname": "가", "score": 10, "at": "2026-12-14T01:00:00+00:00"},
                                          {"rank": "2", "nickname": None, "score": "7", "at": "no"}, "junk", None, {"score": 9},
                                          {"rank": "x", "score": 8}, {"rank": 0, "score": 8}],
            "me": {"best": 7, "rank": None}, "last": {"nickname": "나", "score": "5"}})
        got = self.api.board("word_rain")
        self.assertEqual(got["week"], "2026-12-14")
        self.assertEqual([(t["rank"], t["nickname"], t["score"]) for t in got["top"]], [(1, "가", 10), (2, "", 7)])       # 등수 없는 줄은 뺌
        self.assertIsNone(got["top"][1]["at"])
        self.assertEqual(got["me"], {"best": 7, "rank": None})
        self.assertEqual(got["last"], {"nickname": "나", "score": 5})
        for bad in (None, [], "x", {"top": "x", "me": "x", "last": "x", "week": 3}):
            self.reply("arcade_board", bad)
            self.assertEqual(self.api.board("word_rain"), {"week": None, "top": [], "me": None, "last": None,
                                                           "last_podium": [], "ends_at": None})
        self.reply("arcade_board", {"me": {"best": "x"}, "last": {"nickname": "나"}})
        got = self.api.board("word_rain")
        self.assertEqual((got["me"], got["last"]), (None, {"nickname": "나", "score": 0}))

    def test_board_podium_and_ends_at(self):
        self.reply("arcade_board", {
            "last_podium": [{"rank": 1, "nickname": "가", "score": 90, "gems": 50}, {"rank": "2", "nickname": "나", "score": "80"},
                            {"rank": 4, "nickname": "라", "score": 1, "gems": 1}, {"rank": 3, "nickname": "", "score": 1},
                            {"rank": 3, "nickname": None}, "junk", None],
            "ends_at": "2026-12-13T15:00:00+00:00"})
        got = self.api.board("word_rain")
        self.assertEqual(got["last_podium"], [{"rank": 1, "nickname": "가", "score": 90, "gems": 50},
                                              {"rank": 2, "nickname": "나", "score": 80, "gems": 0}])   # 4등·닉네임 없는 줄은 뺌
        self.assertEqual(got["ends_at"], datetime.datetime(2026, 12, 13, 15, tzinfo=datetime.timezone.utc).timestamp())
        self.reply("arcade_board", {"last_podium": "x", "ends_at": "no"})
        got = self.api.board("word_rain")
        self.assertEqual((got["last_podium"], got["ends_at"]), ([], None))

    def test_board_top_is_capped_at_fifty(self):
        self.reply("arcade_board", {"top": [{"rank": i, "nickname": "x", "score": i} for i in range(1, 80)]})
        self.assertEqual(len(self.api.board("word_rain")["top"]), 50)

    def test_inbox(self):
        self.reply("arcade_inbox", [{"id": 3, "game": "word_rain", "week": "2026-12-07", "gems": 50},
                                    {"id": "x", "game": "word_rain", "gems": 1}, {"id": 4, "game": "", "gems": 1},
                                    {"id": 5, "game": "word_rain", "week": 9, "gems": "x"}, "junk", None])
        self.assertEqual(self.api.inbox(), [{"id": 3, "game": "word_rain", "week": "2026-12-07", "gems": 50, "rank": 1,
                                             "claimed_at": None},
                                            {"id": 5, "game": "word_rain", "week": None, "gems": 0, "rank": 1, "claimed_at": None}])
        self.reply("arcade_inbox", [{"id": 1, "game": "g", "rank": 2}, {"id": 2, "game": "g", "rank": "3"},
                                    {"id": 3, "game": "g", "rank": 4}, {"id": 4, "game": "g", "rank": 0},
                                    {"id": 5, "game": "g", "rank": True, "claimed_at": "2026-12-14T01:00:00+00:00"}])
        got = self.api.inbox()
        self.assertEqual([m["rank"] for m in got], [2, 3, 1, 1, 1])     # 1~3 밖이거나 이상하면 1
        self.assertIsInstance(got[4]["claimed_at"], float)
        for bad in (None, {}, "x", 5):
            self.reply("arcade_inbox", bad)
            self.assertEqual(self.api.inbox(), [])

    def test_claim(self):
        for body, want in ((2, 2), ("3", 3), (-1, 0), (None, 0), ("x", 0), (True, 0), ({}, 0)):
            self.reply("arcade_claim", body)
            self.assertEqual(self.api.claim([1, 2]), want, body)

    def test_admin_results(self):
        self.reply("admin_arcade_top", [{"run_id": 4, "nickname": "가", "score": "9", "seconds": "12.5",
                                         "at": "2026-12-14T01:00:00+00:00"},
                                        {"run_id": 0, "nickname": "나"}, "junk", {"run_id": 5, "seconds": "x"}])
        got = self.api.admin_top("word_rain")
        self.assertEqual([(t["run_id"], t["nickname"], t["score"], t["seconds"]) for t in got],
                         [(4, "가", 9, 12.5), (5, "", 0, 0.0)])
        self.assertIsInstance(got[0]["at"], float)
        self.assertIsNone(got[1]["at"])
        self.reply("admin_arcade_top", None)
        self.assertEqual(self.api.admin_top("word_rain"), [])
        self.reply("admin_arcade_void", True)
        self.assertIs(self.api.admin_void(3), True)

    def test_local_checks(self):
        n = len(self.srv.requests)
        with self.assertRaises(AD.AdminError) as cm:
            self.api.admin_config("x")
        self.assertTrue(cm.exception.matches("arcade_config_invalid"))
        with self.assertRaises(AD.AdminError) as cm:
            self.api.start("")
        self.assertTrue(cm.exception.matches("arcade_game_invalid"))
        with self.assertRaises(AD.AdminError):
            self.api.admin_void("x")
        self.assertEqual(len(self.srv.requests), n)


class AdminTest(Base):
    CLOUD = AdminCloud

    def setUp(self):
        super().setUp()
        self.boss = self.arcade("boss")

    def test_not_admin(self):
        for call in (lambda: self.api.admin_config({"daily_cap": 5}), lambda: self.api.admin_top("word_rain"),
                     lambda: self.api.admin_void(1)):
            with self.assertRaises(ApiError) as cm:
                call()
            self.assertTrue(cm.exception.matches("not_admin"))
            self.assertEqual(str(cm.exception), AD.ADMIN_MESSAGES["not_admin"])

    def test_config_change_takes_effect(self):
        got = self.boss.admin_config({"daily_cap": 5, "gem_score": 100, "games": {"word_rain": {"stage_words": 5}}})
        self.assertEqual(self.cloud.arcade["daily_cap"], 5)
        self.assertEqual(self.cloud.arcade["games"]["word_rain"]["stage_words"], 5)
        self.assertEqual(self.cloud.arcade["min_seconds"], 10)                  # 준 칸만 바뀜
        if clean_config is not None:
            self.assertEqual(got, clean_config(self.cloud.arcade_cfg()))
        before = self.cloud.policy_version
        self.boss.admin_config({"weekly_bonus": 70})
        self.assertGreater(self.cloud.policy_version, before)                    # 정책 번호가 오름
        result = self.play(self.api, 1700)                                     # 1700 // 100 = 17 이지만 하루 5
        self.assertEqual((result["gems"], result["cap_left"]), (5, 0))
        self.assertEqual(self.play(self.api, 1700, cts=counts(5, 100, 2))["status"], "done")   # 5단어면 2단계(단계당 5단어)

    def test_config_bonus_order(self):
        for bad in ({"weekly_bonus_2": 60}, {"weekly_bonus_3": 31}, {"weekly_bonus": 20}):
            with self.subTest(bad=bad):
                with self.assertRaises(ApiError) as cm:
                    self.boss.admin_config(bad)
                self.assertTrue(cm.exception.matches("arcade_config_invalid"))
        got = self.boss.admin_config({"weekly_bonus": 20, "weekly_bonus_2": 20, "weekly_bonus_3": 5})
        self.assertEqual((got["weekly_bonus"], got["weekly_bonus_2"], got["weekly_bonus_3"]), (20, 20, 5))

    def test_config_invalid(self):
        for bad in ({"daily_cap": 5000}, {"daily_cap": 1.5}, {"nope": 1}, {"games": {"pong": {"x": 1}}},
                    {"games": {"word_rain": {"max_lps": 0}}}, {"games": {"word_rain": {"nope": 1}}}, {"gem_score": "5"},
                    {"games": 3}):
            with self.subTest(bad=bad):
                with self.assertRaises(ApiError) as cm:
                    self.boss.admin_config(bad)
                self.assertTrue(cm.exception.matches("arcade_config_invalid"))
                self.assertEqual(str(cm.exception), N.ARCADE_MESSAGES["arcade_config_invalid"])
        self.assertEqual(self.cloud.arcade, self.cloud.arcade_clean(None))      # 하나도 바뀌지 않음
        self.boss.admin_config({"games": {"word_rain": {"max_lps": 12.5}}})
        self.assertEqual(self.cloud.arcade["games"]["word_rain"]["max_lps"], 12.5)

    def test_top_and_void(self):
        self.play(self.api, 3000)
        self.play(self.arcade("b"), 5000)
        self.play(self.arcade("c"), 1000)
        top = self.boss.admin_top("word_rain")
        self.assertEqual([(t["nickname"], t["score"]) for t in top], [("비", 5000), ("에이", 3000), ("씨", 1000)])
        self.assertTrue(all(t["run_id"] > 0 and 20 <= t["seconds"] < 21 and t["at"] for t in top))
        self.assertIs(self.boss.admin_void(top[0]["run_id"]), True)
        self.assertEqual([t["nickname"] for t in self.boss.admin_top("word_rain")], ["에이", "씨"])
        board = self.api.board("word_rain")
        self.assertEqual([t["nickname"] for t in board["top"]], ["에이", "씨"])   # 순위에서도 빠짐
        self.assertEqual(self.cloud.arcade_daily[("b", self.cloud.kst_date(self.cloud.server_time()), "word_rain")], 10)   # 준 보석은 그대로
        with self.assertRaises(ApiError) as cm:
            self.boss.admin_void(9999)
        self.assertTrue(cm.exception.matches("arcade_run_invalid"))
        with self.assertRaises(ApiError) as cm:
            self.boss.admin_top("pong")
        self.assertTrue(cm.exception.matches("arcade_game_invalid"))

    def test_top_per_user(self):
        """기본은 사람마다 최고 판 하나, per_user=False 면 모든 판. 무효 뒤에는 그 사람의 다음 최고 판"""
        self.play(self.api, 3000)
        self.play(self.api, 4000)
        self.play(self.arcade("b"), 3500)
        top = self.boss.admin_top("word_rain")
        self.assertEqual([(t["nickname"], t["score"]) for t in top], [("에이", 4000), ("비", 3500)])
        self.assertEqual([(t["nickname"], t["score"]) for t in self.boss.admin_top("word_rain", per_user=False)],
                         [("에이", 4000), ("비", 3500), ("에이", 3000)])
        self.boss.admin_void(top[0]["run_id"])
        self.assertEqual([(t["nickname"], t["score"]) for t in self.boss.admin_top("word_rain")], [("비", 3500), ("에이", 3000)])
        sent = [r.json() for r in self.cloud.srv.find("POST", "/rest/v1/rpc/admin_arcade_top")]
        self.assertEqual([b.get("p_per_user") for b in sent], [True, False, True])

    def test_top_old_server(self):
        """p_per_user 를 모르는 예전 서버면 p_game 만 보내고, 사람별이면 앱이 닉네임마다 첫 판만 남김"""
        self.cloud.arcade_top_old = True
        self.play(self.api, 3000)
        self.play(self.api, 4000)
        self.play(self.arcade("b"), 3500)
        self.assertEqual([(t["nickname"], t["score"]) for t in self.boss.admin_top("word_rain")], [("에이", 4000), ("비", 3500)])
        self.assertEqual(len(self.boss.admin_top("word_rain", per_user=False)), 3)
        self.assertEqual(N.per_user_best([{"nickname": "Ab"}, {"nickname": "aB"}, {"nickname": ""}, {"nickname": ""}]),
                         [{"nickname": "Ab"}, {"nickname": ""}, {"nickname": ""}])

    def test_void_removes_from_settlement(self):
        self.play(self.api, 3000)
        self.play(self.arcade("b"), 5000)
        rid = self.boss.admin_top("word_rain")[0]["run_id"]
        self.boss.admin_void(rid)
        self.cloud.time_shift += 8 * DAY
        self.assertEqual(len(self.api.inbox()), 1)                              # 에이가 1등
        self.assertEqual(self.arcade("b").inbox(), [])


class MessagesTest(unittest.TestCase):
    def test_messages_are_shared_with_admin(self):
        self.assertEqual(set(N.ARCADE_MESSAGES), {"arcade_game_invalid", "arcade_busy", "arcade_run_invalid",
                                                  "arcade_config_invalid"})
        for k, v in N.ARCADE_MESSAGES.items():
            self.assertEqual(AD.ADMIN_MESSAGES[k], v)
            self.assertTrue(v.endswith("요."), v)
            self.assertEqual(AD.admin_message(ApiError(400, "P0001", k)), v)


if __name__ == "__main__":
    unittest.main()
