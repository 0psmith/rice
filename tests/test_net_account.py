"""계정(net/account.py)과 친구·순위(net/social.py) 테스트: 닉네임 검사, 서버 오류를 알기 쉬운 오류로 바꾸기,
Edge Function 부르기, 친구 목록 나누기. 가짜 Supabase 서버만 씁니다."""
import datetime
import unittest

from net_fake import FakeSupabase

from ssalmeok.net.account import Account, AccountError, check_nickname
from ssalmeok.net.client import ApiError, AuthError, Client
from ssalmeok.core.farm import COUNT_MAX
from ssalmeok.net.social import Social, clean_card, clean_my_periods, clean_period_row, parse_day, split_friendships

KEY = "sb_publishable_test"


class FakeAuth:
    """로그인 상태 흉내 (user_id, access_token, logout)"""

    def __init__(self, user_id="me", token="jwt"):
        self.user_id = user_id
        self.token = token
        self.logged_out = 0

    def access_token(self, force=False):
        return self.token if self.user_id else None

    def logout(self):
        self.logged_out += 1
        self.user_id = None


class Base(unittest.TestCase):
    def setUp(self):
        self.srv = FakeSupabase()
        self.auth = FakeAuth()
        self.client = Client(self.srv.url, KEY, token=self.auth.access_token, sleep=lambda s: None)
        self.acc = Account(self.client, self.auth)
        self.soc = Social(self.client, self.auth)

    def tearDown(self):
        self.srv.close()


class NicknameTest(unittest.TestCase):
    def test_rules(self):
        self.assertEqual(check_nickname("  쌀먹왕 "), "쌀먹왕")
        self.assertEqual(check_nickname("ab"), "ab")
        self.assertEqual(check_nickname("가" * 12), "가" * 12)
        for bad in ("", " ", "a", "가" * 13, None, "ab\x00c", "a​b"):
            with self.assertRaises(AccountError) as cm:
                check_nickname(bad)
            self.assertEqual(cm.exception.code, "nickname_invalid")


class AccountTest(Base):
    def test_my_profile_shapes(self):
        self.srv.on("POST", "/rest/v1/rpc/my_profile", (200, []), (200, [{"nickname": "a"}]), (200, {"nickname": "b"}),
                    (200, None))
        self.assertIsNone(self.acc.my_profile())
        self.assertEqual(self.acc.my_profile()["nickname"], "a")
        self.assertEqual(self.acc.my_profile()["nickname"], "b")
        self.assertIsNone(self.acc.my_profile())
        self.assertEqual(self.srv.requests[0].headers["authorization"], "Bearer jwt")

    def test_my_flag(self):
        """의심 표시: stats 의 본인 줄 flagged, flag_reason 만 읽음. 줄이 없거나(기록을 올린 적 없음) 모양이 이상하면 (False, None)"""
        self.srv.on("GET", "/rest/v1/stats", (200, [{"flagged": True, "flag_reason": "speed"}]),
                    (200, [{"flagged": True, "flag_reason": None}]), (200, [{"flagged": True}]),
                    (200, [{"flagged": True, "flag_reason": 3}]),
                    (200, [{"flagged": False, "flag_reason": "edited"}]), (200, []),
                    (200, [{"flagged": "true"}]), (200, None))
        self.assertEqual(self.acc.my_flag(), (True, "speed"))
        for _ in range(3):
            self.assertEqual(self.acc.my_flag(), (True, None))     # 예전 표시(까닭 없음)·이상한 모양
        for _ in range(4):
            self.assertEqual(self.acc.my_flag(), (False, None))
        q = self.srv.requests[0].query
        self.assertEqual(q, {"select": "flagged,flag_reason", "user_id": "eq.me"})
        self.assertEqual(self.srv.requests[0].headers["authorization"], "Bearer jwt")

    def test_my_flag_old_server(self):
        """flag_reason 열이 없는 예전 서버(400)면 flagged 만 다시 읽음"""
        self.srv.on("GET", "/rest/v1/stats", (400, {"code": "42703", "message": "column stats.flag_reason does not exist"}),
                    (200, [{"flagged": True}]))
        self.assertEqual(self.acc.my_flag(), (True, None))
        self.assertEqual([r.query["select"] for r in self.srv.requests], ["flagged,flag_reason", "flagged"])

    def test_my_flag_errors(self):
        self.srv.on("GET", "/rest/v1/stats", (500, {"message": "boom"}))
        with self.assertRaises(ApiError):
            self.acc.my_flag()
        self.auth.user_id = None
        with self.assertRaises(AuthError):
            self.acc.my_flag()

    def test_report_device(self):
        from ssalmeok.net.account import os_name
        from ssalmeok.update.version import VERSION
        self.srv.on("POST", "/rest/v1/rpc/report_device", (204, None))
        self.assertIsNone(self.acc.report_device("dev-1", "회사PC", os="mac", edition="mac"))
        self.assertEqual(self.srv.requests[0].json(), {"p_device_id": "dev-1", "p_device_name": "회사PC",
                                                       "p_app_version": VERSION, "p_os": "mac", "p_edition": "mac"})
        self.acc.report_device("dev-1", "회사PC")                 # 주지 않으면 지금 실행 중인 운영체제와 판
        body = self.srv.requests[1].json()
        self.assertEqual(body["p_os"], os_name())
        self.assertEqual(body["p_edition"], "source")             # 테스트는 소스로 실행
        self.assertEqual((os_name("win32"), os_name("darwin"), os_name("linux")), ("windows", "mac", "linux"))
        self.auth.user_id = None
        with self.assertRaises(AuthError):
            self.acc.report_device("dev-1", "회사PC")
        self.assertEqual(len(self.srv.requests), 2)               # 로그인하지 않았으면 보내지 않음

    def test_create_profile(self):
        self.srv.on("POST", "/rest/v1/rpc/create_profile", (200, {"user_id": "me", "nickname": "쌀먹"}))
        self.assertEqual(self.acc.create_profile(" 쌀먹 ")["nickname"], "쌀먹")
        self.assertEqual(self.srv.requests[0].json(), {"nickname": "쌀먹"})

    def test_create_profile_errors(self):
        cases = [((400, {"code": "P0001", "message": "nickname_taken"}), "nickname_taken"),
                 ((409, {"code": "23505", "message": "duplicate key value violates unique constraint"}), "nickname_taken"),
                 ((400, {"code": "P0001", "message": "nickname_invalid"}), "nickname_invalid"),
                 ((400, {"code": "23514", "message": "check"}), "nickname_invalid")]
        for resp, code in cases:
            self.srv.on("POST", "/rest/v1/rpc/create_profile", resp)
            with self.assertRaises(AccountError) as cm:
                self.acc.create_profile("닉네임")
            self.assertEqual(cm.exception.code, code)
            self.assertTrue(str(cm.exception))

    def test_invalid_nickname_not_sent(self):
        with self.assertRaises(AccountError):
            self.acc.create_profile("x")
        self.assertEqual(self.srv.requests, [])

    def test_needs_login(self):
        self.auth.user_id = None
        with self.assertRaises(AuthError):
            self.acc.my_profile()
        with self.assertRaises(AuthError):
            self.soc.leaderboard()
        self.assertEqual(self.srv.requests, [])

    def test_update_profile(self):
        self.srv.on("PATCH", "/rest/v1/profiles", (200, [{"nickname": "새이름", "public_rank": True}]))
        p = self.acc.update_profile(nickname="새이름", public_rank=1)
        self.assertEqual(p["nickname"], "새이름")
        r = self.srv.requests[0]
        self.assertEqual(r.query, {"user_id": "eq.me"})
        self.assertEqual(r.json(), {"nickname": "새이름", "public_rank": True})
        self.srv.on("PATCH", "/rest/v1/profiles", (409, {"code": "23505", "message": "dup"}))
        with self.assertRaises(AccountError) as cm:
            self.acc.update_profile(nickname="겹침")
        self.assertEqual(cm.exception.code, "nickname_taken")

    def test_delete_account(self):
        self.srv.on("POST", "/functions/v1/account-delete", (200, {"ok": True}))
        self.assertTrue(self.acc.delete_account())
        self.assertEqual(self.auth.logged_out, 1)
        self.assertEqual(self.srv.requests[0].headers["authorization"], "Bearer jwt")

    def test_cleanup_new(self):
        self.srv.on("POST", "/functions/v1/account-cleanup-new", (200, {"ok": True}))
        self.assertTrue(self.acc.cleanup_new_account())
        self.assertEqual(self.auth.logged_out, 1)

    def test_cleanup_not_new(self):
        for resp in ((200, {"error": "not_new"}), (400, {"error": "not_new"})):
            self.auth.user_id = "me"
            self.srv.on("POST", "/functions/v1/account-cleanup-new", resp)
            with self.assertRaises(AccountError) as cm:
                self.acc.cleanup_new_account()
            self.assertEqual(cm.exception.code, "not_new")
        self.assertEqual(self.auth.logged_out, 0)

    def test_bad_reply(self):
        self.srv.on("POST", "/functions/v1/account-delete", (200, {"something": 1}))
        with self.assertRaises(AccountError) as cm:
            self.acc.delete_account()
        self.assertEqual(cm.exception.code, "bad_reply")

    def test_merge(self):
        self.srv.on("POST", "/functions/v1/account-merge", (200, {"ok": True, "freed_providers": ["kakao"]}))
        self.assertEqual(self.acc.merge_accounts("sec-jwt", "secondary"), ["kakao"])
        r = self.srv.requests[0]
        self.assertEqual(r.json(), {"secondary_access_token": "sec-jwt", "keep_save": "secondary"})
        self.assertEqual(r.headers["authorization"], "Bearer jwt")       # 주 계정 토큰으로 부름
        with self.assertRaises(ValueError):
            self.acc.merge_accounts("sec", "both")
        with self.assertRaises(AccountError):
            self.acc.merge_accounts("", "primary")


class FriendsSplitTest(unittest.TestCase):
    def test_table(self):
        rows = [
            {"id": 1, "requester": "me", "addressee": "a", "status": "accepted", "created_at": "t1"},
            {"id": 2, "requester": "b", "addressee": "me", "status": "pending", "created_at": "t2"},
            {"id": 3, "requester": "me", "addressee": "c", "status": "pending", "created_at": "t3"},
            {"id": 4, "requester": "a", "addressee": "me", "status": "pending", "created_at": "t4"},   # 같은 사람 두 번
            {"id": 5, "requester": "x", "addressee": "y", "status": "accepted"},                       # 남의 관계
            {"id": 6, "requester": "me", "addressee": "me", "status": "accepted"},                     # 이상한 행
            "junk",
        ]
        got = split_friendships(rows, "me", {"a": "가", "b": "나", "c": "다"})
        self.assertEqual([(i["id"], i["user_id"], i["nickname"]) for i in got["friends"]], [(1, "a", "가")])
        self.assertEqual([i["user_id"] for i in got["incoming"]], ["b"])
        self.assertEqual([i["user_id"] for i in got["outgoing"]], ["c"])
        self.assertEqual(split_friendships([], "me"), {"friends": [], "incoming": [], "outgoing": []})


class CleanCardTest(unittest.TestCase):
    """friend_farm 의 농장 카드 칸 읽기 (20270101000020_friend_card.sql, 이슈 #210)"""
    NEW = {"level": 7, "keys_all": 12345, "clicks_all": 67, "crop_count": 4, "animal_count": 3, "skin_count": 2,
           "effect_count": 1, "animals": ["cat", "dog", "fox"]}

    def test_new_server(self):
        self.assertEqual(clean_card(self.NEW), {"keys_all": 12345, "clicks_all": 67, "crop_count": 4, "animal_count": 3,
                                                "skin_count": 2, "effect_count": 1})

    def test_old_server_is_none(self):
        """새 칸이 하나도 없으면 예전 서버: None (화면은 예전 카드)"""
        old = {"level": 4, "total": 100, "animal_count": 2, "animals": ["cat"], "skin": "green", "prestige": 0}
        self.assertIsNone(clean_card(old))
        for bad in (None, [], "x", 3):
            self.assertIsNone(clean_card(bad))

    def test_bad_values_become_zero(self):
        d = dict(self.NEW, keys_all=-1, clicks_all=1.5, crop_count="4", skin_count=True, effect_count=COUNT_MAX + 1)
        got = clean_card(d)
        self.assertEqual((got["keys_all"], got["clicks_all"], got["crop_count"], got["skin_count"], got["effect_count"]),
                         (0, 0, 0, 0, 0))
        self.assertEqual(clean_card(dict(self.NEW, keys_all=COUNT_MAX))["keys_all"], COUNT_MAX)

    def test_partial_and_animal_fallback(self):
        """새 칸이 일부만 와도 카드로 읽고 없는 칸은 0, 동물 수가 이상하면 받은 동물 목록 길이"""
        got = clean_card({"keys_all": 9, "animals": ["cat", "dog"], "animal_count": None})
        self.assertEqual(got, {"keys_all": 9, "clicks_all": 0, "crop_count": 0, "animal_count": 2,
                               "skin_count": 0, "effect_count": 0})
        self.assertEqual(clean_card({"keys_all": 9, "animals": "cat"})["animal_count"], 0)


class SocialTest(Base):
    def test_leaderboard(self):
        self.srv.on("POST", "/rest/v1/rpc/leaderboard", (200, [{"rank": 1, "nickname": "a"}, "junk"]))
        self.assertEqual(self.soc.leaderboard("friends", 10), [{"rank": 1, "nickname": "a"}])   # 객체 줄만 그대로
        self.assertEqual(self.srv.requests[0].json(), {"scope": "friends", "lim": 10})
        self.soc.leaderboard("all", 5)          # 전체 순위는 서버 이름 'global' 로 보냄
        self.assertEqual(self.srv.requests[1].json(), {"scope": "global", "lim": 5})
        with self.assertRaises(ValueError):
            self.soc.leaderboard("world")

    def test_period_leaderboard(self):
        self.srv.on("POST", "/rest/v1/rpc/period_leaderboard", (200, [
            {"rank": 1, "user_id": "a", "nickname": "가", "presses": "1234", "level": 3,
             "d_from": "2026-11-30", "d_to": "2026-12-07"},
            {"rank": 2, "user_id": "b", "presses": None, "d_from": "bad", "d_to": None},
            "junk"]))
        rows = self.soc.period_leaderboard("all", "week")
        self.assertEqual(self.srv.requests[0].json(), {"scope": "global", "period": "week", "back": 0, "lim": 50})
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["presses"], 1234)
        self.assertEqual((rows[0]["d_from"], rows[0]["d_to"]),
                         (datetime.date(2026, 11, 30), datetime.date(2026, 12, 7)))
        self.assertEqual(rows[0]["nickname"], "가")
        self.assertEqual((rows[1]["presses"], rows[1]["d_from"], rows[1]["d_to"]), (0, None, None))
        self.soc.period_leaderboard("friends", "month", back=1, limit=10)
        self.assertEqual(self.srv.requests[1].json(), {"scope": "friends", "period": "month", "back": 1, "lim": 10})

    def test_period_leaderboard_checks_args(self):
        for kw in ({"scope": "world"}, {"period": "year"}, {"back": -1}, {"back": 367}, {"back": "1"}, {"back": True}):
            with self.assertRaises(ValueError, msg=kw):
                self.soc.period_leaderboard(**kw)
        self.assertEqual(self.srv.requests, [])                    # 잘못된 값은 보내지 않음
        self.auth.user_id = None
        with self.assertRaises(AuthError):
            self.soc.period_leaderboard()
        with self.assertRaises(AuthError):
            self.soc.my_periods()

    def test_period_server_errors(self):
        self.srv.on("POST", "/rest/v1/rpc/period_leaderboard", (400, {"code": "P0001", "message": "period_invalid"}))
        with self.assertRaises(ApiError) as cm:
            self.soc.period_leaderboard("all", "day")
        self.assertTrue(cm.exception.matches("period_invalid"))

    def test_my_periods(self):
        self.srv.on("POST", "/rest/v1/rpc/my_periods", (200, [
            {"period": "day", "presses": 12, "d_from": "2026-12-04", "d_to": "2026-12-05"},
            {"period": "week", "presses": "300", "d_from": "2026-11-30", "d_to": "2026-12-07"},
            {"period": "month", "presses": -5, "d_from": "2026-12-01", "d_to": "2027-01-01"},
            {"period": "day", "presses": 99},                              # 같은 기간 두 번: 처음 것
            {"period": "year", "presses": 1}, "junk"]))
        got = self.soc.my_periods()
        self.assertEqual(sorted(got), ["day", "month", "week"])
        self.assertEqual(got["day"], {"presses": 12, "d_from": datetime.date(2026, 12, 4),
                                      "d_to": datetime.date(2026, 12, 5)})
        self.assertEqual(got["week"]["presses"], 300)
        self.assertEqual(got["month"]["presses"], 0)
        self.assertEqual(got["month"]["d_to"], datetime.date(2027, 1, 1))
        self.assertEqual(self.srv.requests[0].path, "/rest/v1/rpc/my_periods")

    def test_period_parsing_helpers(self):
        self.assertEqual(parse_day("2026-12-04T00:00:00+09:00"), datetime.date(2026, 12, 4))
        self.assertEqual(parse_day(datetime.date(2026, 1, 2)), datetime.date(2026, 1, 2))
        for bad in (None, "", "2026-13-01", 20261204):
            self.assertIsNone(parse_day(bad))
        self.assertIsNone(clean_period_row("junk"))
        self.assertEqual(clean_my_periods(None), {})

    def test_find_profiles(self):
        self.assertEqual(self.soc.find_profiles("  "), [])
        self.assertEqual(self.srv.requests, [])
        self.srv.on("POST", "/rest/v1/rpc/find_profiles", (200, [{"user_id": "me"}, {"user_id": "a", "nickname": "쌀"}]))
        self.assertEqual(self.soc.find_profiles(" 쌀 "), [{"user_id": "a", "nickname": "쌀"}])
        self.assertEqual(self.srv.requests[0].json(), {"query": "쌀"})
        # 자동완성(권한·우편 받는 사람 칸)은 나도 보이게 요청함
        self.assertEqual(self.soc.find_profiles("쌀", include_self=True),
                         [{"user_id": "me"}, {"user_id": "a", "nickname": "쌀"}])

    def test_requests_and_roles(self):
        for name in ("send_friend_request", "respond_friend_request", "remove_friend", "set_role", "friend_farm"):
            self.srv.on("POST", f"/rest/v1/rpc/{name}", (200, None))
        self.soc.send_friend_request("a")
        self.soc.respond_friend_request("7", True)
        self.soc.remove_friend("a")
        self.soc.set_role("a", "admin")
        self.assertEqual([r.json() for r in self.srv.requests],
                         [{"target": "a"}, {"request_id": 7, "accept": True}, {"other": "a"},
                          {"target": "a", "new_role": "admin"}])
        for bad in ("boss", "pet_admin"):                   # 펫 담당은 없앤 권한 (서버도 거절)
            with self.assertRaises(ValueError):
                self.soc.set_role("a", bad)

    def test_server_errors_pass_through(self):
        self.srv.on("POST", "/rest/v1/rpc/friend_farm", (400, {"code": "P0001", "message": "not_friend"}))
        with self.assertRaises(ApiError) as cm:
            self.soc.friend_farm("a")
        self.assertTrue(cm.exception.matches("not_friend"))
        self.assertIn("친구", str(cm.exception))
        self.srv.on("POST", "/rest/v1/rpc/set_role", (400, {"code": "P0001", "message": "not_owner"}))
        with self.assertRaises(ApiError) as cm:
            self.soc.set_role("a", "user")
        self.assertTrue(cm.exception.matches("not_owner"))

    def test_friend_farm_shapes(self):
        self.srv.on("POST", "/rest/v1/rpc/friend_farm", (200, [{"level": 3}]), (200, {"level": 4, "prestige": 2}), (200, None))
        self.assertEqual(self.soc.friend_farm("a"), {"level": 3})                   # 줄 목록이면 첫 줄
        self.assertEqual(self.soc.friend_farm("a"), {"level": 4, "prestige": 2})     # 예전 앱용 회차 칸은 읽지 않고 그대로 둠
        self.assertIsNone(self.soc.friend_farm("a"))                                # 서버 기록이 없음

    def test_friends(self):
        self.srv.on("GET", "/rest/v1/friendships", (200, [
            {"id": 1, "requester": "me", "addressee": "a", "status": "accepted", "created_at": "t"},
            {"id": 2, "requester": "b", "addressee": "me", "status": "pending", "created_at": "t"}]))
        self.srv.on("GET", "/rest/v1/profiles", (200, [{"user_id": "a", "nickname": "가"}, {"user_id": "b", "nickname": "나"}]))
        got = self.soc.friends()
        self.assertEqual(got["friends"][0]["nickname"], "가")
        self.assertEqual(got["incoming"][0]["nickname"], "나")
        f = self.srv.find("GET", "/rest/v1/friendships")[0].query
        self.assertEqual(f["or"], "(requester.eq.me,addressee.eq.me)")
        self.assertEqual(self.srv.find("GET", "/rest/v1/profiles")[0].query["user_id"], "in.(a,b)")

    def test_my_friends_rpc(self):
        self.srv.on("POST", "/rest/v1/rpc/my_friends", (200, [
            {"id": 1, "user_id": "a", "nickname": "가", "status": "accepted", "direction": "friend", "created_at": "t"},
            {"id": 2, "user_id": "b", "nickname": "나", "status": "pending", "direction": "incoming", "created_at": "t"},
            {"id": 3, "user_id": "c", "nickname": None, "status": "pending", "direction": "outgoing", "created_at": "t"},
            {"id": 4, "user_id": "a", "nickname": "가", "status": "pending", "direction": "outgoing"},   # 같은 사람 두 번
            {"id": 5, "user_id": "me", "nickname": "나야", "direction": "friend"},                       # 나 자신
            {"id": 6, "user_id": "d", "direction": "이상함"}, "줄 아님"]))
        got = self.soc.my_friends()
        self.assertEqual([i["user_id"] for i in got["friends"]], ["a"])
        self.assertEqual(got["incoming"], [{"id": 2, "user_id": "b", "nickname": "나", "since": "t"}])
        self.assertEqual(got["outgoing"][0]["nickname"], "")
        self.auth.user_id = None
        with self.assertRaises(AuthError):
            self.soc.my_friends()


if __name__ == "__main__":
    unittest.main()
