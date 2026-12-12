"""관리자 기능 테스트: net/admin.py(배율·시즌·매크로 의심 RPC, 오류를 한국어로), view/admin.py(글자), 관리 창(배율·시즌·매크로
의심 탭, offscreen), 권한 창의 관리자 주기, 권한별 우클릭 메뉴, 친구·순위 창의 '이번 시즌'.
가짜 서버(admin_fake.AdminCloud, net_fake.FakeSupabase)와 임시 저장 폴더만 씁니다.
환경 변수 SSALMEOK_SHOTS 에 폴더를 주면 창 그림을 저장합니다 (예: .ai/admin)."""
import datetime
import os
import time
import unittest
from unittest import mock

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from admin_fake import AdminCloud
from net_fake import FakeSupabase
from test_net_account import KEY, FakeAuth
from test_online_ui import OnlineUICase, buttons, texts
from test_window import APP, WindowCase

from PySide6.QtWidgets import QLineEdit  # noqa: E402

from ssalmeok.core.balance.rates import DEFAULT_RATES  # noqa: E402
from ssalmeok.net import admin as N  # noqa: E402
from ssalmeok.net import policy as P  # noqa: E402
from ssalmeok.net import config  # noqa: E402
from ssalmeok.net.client import ApiError, AuthError, Client  # noqa: E402
from ssalmeok.net.social import Social, clean_season, kst_day  # noqa: E402
from ssalmeok.ui.windows import admin as W  # noqa: E402
from ssalmeok.ui.windows.roles import ADMIN_NOTE  # noqa: E402
from ssalmeok.ui.widgets.common import ClickCard  # noqa: E402
from ssalmeok.update.version import VERSION  # noqa: E402
from ssalmeok.view import admin as A  # noqa: E402
from ssalmeok.view import online as V  # noqa: E402


# ---------------------------------------------------------------------------
# net/admin.py
# ---------------------------------------------------------------------------
class NetBase(unittest.TestCase):
    def setUp(self):
        self.srv = FakeSupabase()
        self.addCleanup(self.srv.close)
        self.auth = FakeAuth()
        self.client = Client(self.srv.url, KEY, token=self.auth.access_token, sleep=lambda s: None)
        self.adm = N.Admin(self.client, self.auth)

    def sent(self):
        return [(r.path.rsplit("/", 1)[-1], r.json()) for r in self.srv.requests]


class NetAdminTest(NetBase):
    def test_rates_parse(self):
        self.srv.on("POST", "/rest/v1/rpc/game_rates", (200, {"exp": 2, "grow": "1.5", "coin": 99, "gem": None,
                                                              "gacha_animal": "0.5", "gacha_cost": 0.05}))
        self.assertEqual(self.adm.rates(), dict(DEFAULT_RATES, exp=2.0, grow=1.5, gacha_animal=0.5))
        self.auth.user_id = None                                    # 배율 읽기는 로그인하지 않아도 됨
        self.assertEqual(self.adm.rates()["exp"], 2.0)
        self.assertEqual(N.clean_rates(None), DEFAULT_RATES)
        self.assertEqual(N.clean_rates([{"exp": 3}])["exp"], 3.0)
        self.assertEqual(N.clean_rates({"exp": True, "gem": float("nan")}), DEFAULT_RATES)
        self.assertEqual(N.clean_rates({"gacha_animal": 2})["gacha_animal"], 0.2)    # 확률은 1까지

    def test_policy_and_old_server(self):
        self.srv.on("POST", "/rest/v1/rpc/game_policy", (200, {
            "now": "2026-12-04T05:00:00+00:00", "version": 7, "rates": {"exp": 2},
            "next": {"rates": {"exp": 3, "gacha_animal": 0.4}, "at": "2026-12-04T05:06:00+00:00"}}))
        pol = self.adm.policy()
        self.assertEqual((pol["version"], pol["rates"]["exp"], pol["next"]["rates"]["gacha_animal"]), (7, 2.0, 0.4))
        self.assertEqual(pol["next"]["at"] - pol["now"], 360)
        self.srv.on("POST", "/rest/v1/rpc/game_policy", (404, {"code": "PGRST202", "message": "no function"}))
        self.srv.on("POST", "/rest/v1/rpc/game_rates", (200, {"exp": 2}))
        pol = self.adm.policy()                                     # 예전 서버: 지금 배율만, 예약 없음
        self.assertEqual((pol["rates"]["exp"], pol["next"]), (2.0, None))

    def test_set_rates_sends_checked_values(self):
        at = "2026-12-04T05:06:00+00:00"
        self.srv.on("POST", "/rest/v1/rpc/admin_set_rates", (200, {"exp": 2.5, "rates": {"exp": 2.5, "grow": 1},
                                                                   "at": at}))
        got = self.adm.set_rates({"exp": 2.4999})
        self.assertEqual(self.sent(), [("admin_set_rates", {"p_rates": {"exp": 2.5}})])   # 시각을 안 정하면 p_at 없음
        self.assertEqual((got["rates"]["exp"], got["rates"]["gacha_animal"]), (2.5, 0.2))
        self.assertEqual(got["at"], P.parse_time(at))
        # 시각을 정하면 p_at (ISO, UTC) 을 붙임. 서버 시각 기준 90초 ~ 30일
        when = P.server_now() + 600
        self.adm.set_rates({"gacha_animal": 0.333, "gacha_cost": 2}, when)
        self.assertEqual(self.sent()[-1], ("admin_set_rates", {"p_rates": {"gacha_animal": 0.33, "gacha_cost": 2.0},
                                                               "p_at": P.iso_time(when)}))
        for bad, code in ((P.server_now() + 30, "policy_too_soon"), (P.server_now() + 31 * 86400, "policy_too_late")):
            with self.assertRaises(N.AdminError) as cm:
                self.adm.set_rates({"exp": 2}, bad)
            self.assertTrue(cm.exception.matches(code))
            self.assertEqual(str(cm.exception), N.ADMIN_MESSAGES[code])
        self.assertEqual(len(self.sent()), 2)                       # 앱에서 거른 것은 보내지 않음
        # 예전 모양 답 (맨 위에만 배율)
        self.assertEqual(N.clean_set({"exp": 2})["rates"]["exp"], 2.0)

    def test_policy_status(self):
        st = N.clean_status({
            "version": 12, "now": "2026-12-04T05:00:00+00:00", "online": 3, "seen": 5,
            "rates_next": {"rates": {"exp": 2}, "at": "2026-12-04T05:06:00+00:00"},
            "content_next": [{"kind": "skin", "id": "b", "at": "2026-12-04T06:00:00+00:00"},
                             {"kind": "font", "id": "a", "at": "2026-12-04T05:30:00+00:00"}, {"kind": "x"}],
            "users": [{"nickname": None, "version": 11, "app_version": None, "seen_at": "2026-12-04T04:50:00+00:00"},
                      {"nickname": "가", "version": "12", "app_version": "2.9.0",
                       "seen_at": "2026-12-04T04:59:00+00:00"}, "x"]})
        self.assertEqual((st["version"], st["online"], st["seen"]), (12, 3, 3))      # 받은 수는 켜 있는 수를 넘지 않음
        self.assertEqual(st["rates_next"]["rates"]["exp"], 2.0)
        self.assertEqual([c["id"] for c in st["content_next"]], ["a", "b"])           # 이른 순
        self.assertEqual([u["nickname"] for u in st["users"]], ["가", None])           # 늦게 알린 순
        self.assertEqual(st["users"][0]["version"], 12)
        self.assertEqual(N.clean_status(None)["users"], [])

    def test_set_rates_rejects_before_sending(self):
        for bad in ({}, None, {"exp": 0.04}, {"exp": 10.01}, {"exp": "2"}, {"exp": True}, {"speed": 2},
                    {"exp": float("inf")}, [("exp", 2)]):
            with self.assertRaises(N.AdminError, msg=bad) as cm:
                self.adm.set_rates(bad)
            self.assertTrue(cm.exception.matches("rates_invalid"))
            self.assertEqual(str(cm.exception), "배율은 0.1부터 10까지(뽑기 동물 확률은 1%부터 100%까지) 정할 수 있어요.")
        self.assertEqual(N.check_rates({"exp": 0.1, "gem": 10}), {"exp": 0.1, "gem": 10.0})
        self.assertEqual(N.check_rates({"gacha_animal": 0.01, "gacha_coin": 10, "gacha_cost": 0.1}),
                         {"gacha_animal": 0.01, "gacha_coin": 10.0, "gacha_cost": 0.1})
        for bad in ({"gacha_animal": 0.004}, {"gacha_animal": 1.01}, {"gacha_cost": 0.04}):
            with self.assertRaises(N.AdminError):
                N.check_rates(bad)
        self.assertEqual(self.srv.requests, [])

    def test_server_errors_in_korean(self):
        for name, text in N.ADMIN_MESSAGES.items():
            self.srv.on("POST", "/rest/v1/rpc/admin_flagged", (400, {"code": "P0001", "message": name}))
            with self.assertRaises(N.AdminApiError) as cm:
                self.adm.flagged()
            self.assertTrue(cm.exception.matches(name))
            self.assertIsInstance(cm.exception, ApiError)
            self.assertEqual(str(cm.exception), text)
        self.srv.on("POST", "/rest/v1/rpc/admin_flagged", (400, {"code": "P0001", "message": "not_found"}))
        with self.assertRaises(ApiError) as cm:                     # 관리 오류가 아니면 원래 글 그대로
            self.adm.flagged()
        self.assertNotIsInstance(cm.exception, N.AdminApiError)
        self.assertEqual(str(cm.exception), "찾지 못했어요.")
        self.srv.on("POST", "/rest/v1/rpc/admin_flagged", (401, {"code": "PGRST301", "message": "jwt expired"}))
        with self.assertRaises(AuthError):                          # 로그인 풀림은 그대로 (OnlineService 가 처리)
            self.adm.flagged()

    def test_not_admin_text(self):
        self.srv.on("POST", "/rest/v1/rpc/admin_set_rates", (400, {"code": "P0001", "message": "not_admin"}))
        with self.assertRaises(N.AdminApiError) as cm:
            self.adm.set_rates({"coin": 2})
        self.assertEqual(str(cm.exception), "관리자만 쓸 수 있어요.")

    def test_needs_login(self):
        self.auth.user_id = None
        for call in (lambda: self.adm.set_rates({"exp": 2}), self.adm.flagged, lambda: self.adm.clear_flag("u"),
                     lambda: self.adm.start_season("a", "a", "2.8.0")):
            with self.assertRaises(AuthError):
                call()
        self.assertEqual(self.srv.requests, [])

    def test_start_season(self):
        self.srv.on("POST", "/rest/v1/rpc/admin_start_season", (200, {"season": 2, "name": "겨울", "archived": "12"}))
        got = self.adm.start_season(" 겨울 ", "겨울  ", "2.8.0")
        self.assertEqual(self.sent(), [("admin_start_season",
                                        {"p_name": "겨울", "p_confirm": "겨울", "p_min_version": "2.8.0"})])
        self.assertEqual(got, {"season": 2, "name": "겨울", "archived": 12})

    def test_start_season_checks(self):
        for (name, confirm), code in ((("", ""), "season_name_invalid"), (("가" * 41, "가" * 41), "season_name_invalid"),
                                      (("겨울", "겨울!"), "season_confirm_mismatch"), ((None, None), "season_name_invalid")):
            with self.assertRaises(N.AdminError) as cm:
                self.adm.start_season(name, confirm, "2.8.0")
            self.assertTrue(cm.exception.matches(code), (name, confirm))
        with self.assertRaises(N.AdminError) as cm:
            self.adm.start_season("겨울", "겨울", "")
        self.assertTrue(cm.exception.matches("version_invalid"))
        self.assertEqual(self.srv.requests, [])

    def test_flagged_and_clear(self):
        self.srv.on("POST", "/rest/v1/rpc/admin_flagged", (200, [
            {"user_id": "a", "nickname": "가", "level": 12, "total": "12345", "flag_reason": "speed",
             "updated_at": "2026-12-04T04:05:00+00:00"},
            {"user_id": "b", "nickname": None, "level": None, "total": -3, "flag_reason": None},
            {"nickname": "user_id 없음"}, "junk"]))
        rows = self.adm.flagged()
        self.assertEqual([r["user_id"] for r in rows], ["a", "b"])
        self.assertEqual((rows[0]["total"], rows[0]["level"], rows[0]["flag_reason"]), (12345, 12, "speed"))
        self.assertEqual((rows[1]["nickname"], rows[1]["level"], rows[1]["total"], rows[1]["flag_reason"]),
                         ("", 1, 0, None))
        self.srv.on("POST", "/rest/v1/rpc/admin_clear_flag", (204, None))
        self.assertTrue(self.adm.clear_flag("a"))
        self.assertEqual(self.sent()[-1], ("admin_clear_flag", {"target": "a"}))
        with self.assertRaises(ValueError):
            self.adm.clear_flag("")

    def test_current_season(self):
        self.srv.on("POST", "/rest/v1/rpc/current_season",
                    (200, [{"id": 3, "name": "겨울", "started_at": "2026-11-30T15:00:00+00:00"}]))
        self.auth.user_id = None                                    # 누구나
        s = self.adm.current_season()
        self.assertEqual((s["id"], s["name"], s["start_day"]), (3, "겨울", datetime.date(2026, 12, 1)))
        self.assertEqual(Social(self.client, self.auth).current_season(), s)


class SocialSeasonTest(NetBase):
    def test_season_period(self):
        soc = Social(self.client, self.auth)
        self.srv.on("POST", "/rest/v1/rpc/period_leaderboard", (200, []))
        soc.period_leaderboard("all", "season")
        self.assertEqual(self.sent(), [("period_leaderboard", {"scope": "global", "period": "season", "back": 0,
                                                               "lim": 50})])
        with self.assertRaises(ValueError):                         # 지난 시즌은 보지 않음
            soc.period_leaderboard("all", "season", back=1)

    def test_admin_role_allowed(self):
        soc = Social(self.client, self.auth)
        self.srv.on("POST", "/rest/v1/rpc/set_role", (200, {"role": "admin"}))
        soc.set_role("a", "admin")
        self.assertEqual(self.sent(), [("set_role", {"target": "a", "new_role": "admin"})])

    def test_clean_season_and_kst_day(self):
        self.assertEqual(kst_day("2026-10-31T15:00:00+00:00"), datetime.date(2026, 11, 1))
        self.assertEqual(kst_day("2026-10-31T15:00:00Z"), datetime.date(2026, 11, 1))
        self.assertEqual(kst_day("2026-11-01T00:00:00"), datetime.date(2026, 11, 1))
        self.assertEqual(kst_day("2026-11-01"), datetime.date(2026, 11, 1))
        for bad in (None, "", "bad-date-xx", 5):
            self.assertIsNone(kst_day(bad))
        self.assertIsNone(clean_season([]))
        self.assertIsNone(clean_season({"id": "x"}))
        self.assertIsNone(clean_season({"id": True}))
        self.assertEqual(clean_season({"id": 2, "name": " "})["name"], "시즌 2")
        self.assertIsNone(clean_season({"id": 2})["start_day"])


# ---------------------------------------------------------------------------
# view/admin.py, view/online.py
# ---------------------------------------------------------------------------
class ViewAdminTest(unittest.TestCase):
    def test_roles(self):
        # 펫 담당(pet_admin)은 없앤 권한: 서버가 아직 주더라도 일반으로 보이고 아무 관리 창도 못 엶
        self.assertEqual([V.role_name(r) for r in ("owner", "admin", "pet_admin", "user", None)],
                         ["주인", "관리자", "일반", "일반", "일반"])
        self.assertEqual([V.known_role(r) for r in ("owner", "admin", "pet_admin", "user", None)],
                         ["owner", "admin", "user", "user", "user"])
        self.assertEqual([V.can_admin(r) for r in ("owner", "admin", "pet_admin", "user", None)],
                         [True, True, False, False, False])
        self.assertFalse(hasattr(V, "can_manage_pets"))
        self.assertNotIn("pet_admin", V.ROLE_NAMES)

    def test_rate_texts(self):
        self.assertEqual([A.rate_text(v) for v in (1, 1.5, 1.25, 10, "x")], ["×1", "×1.5", "×1.25", "×10", "×?"])
        self.assertEqual(A.rate_desc("exp"), "레벨이 오르는 속도")
        self.assertEqual(A.server_rate_text(2), "지금 서버 ×2")
        self.assertEqual(A.server_rate_text(None), "")
        self.assertEqual([name for _, name, _ in A.RATE_ROWS], ["경험치", "작물 자라는 속도", "수확 코인", "클릭 보석 확률",
                                                                "뽑기 동물 확률", "뽑기 코인", "뽑기 가격"])
        self.assertEqual(A.rates_summary({"exp": 2}, ("exp", "grow", "coin", "gem")),
                         "경험치 ×2 · 작물 자라는 속도 ×1 · 수확 코인 ×1 · 클릭 보석 확률 ×1")
        self.assertIn("뽑기 동물 확률 20% · 뽑기 코인 ×1 · 뽑기 가격 ×1", A.rates_summary({}))
        self.assertEqual([A.rate_text(v, "gacha_animal") for v in (0.2, 0.05, 1, "x")], ["20%", "5%", "100%", "?"])
        self.assertEqual((A.reset_text("exp"), A.reset_text("gacha_animal")), ("기본값(1)", "기본값(20%)"))
        self.assertEqual(A.server_rate_text(1, "exp", 2), "지금 서버 ×1 → 예약 ×2")
        self.assertEqual(A.server_rate_text(0.2, "gacha_animal", 0.2), "지금 서버 20%")
        self.assertIn("1,000타", A.rate_desc("gacha_coin"))
        self.assertEqual(A.gacha_coin_example(1, 1200), "내 농장이면 ×1 → 1,200코인 (1,000타 수입 그대로)")
        self.assertEqual(A.gacha_coin_example(2.5, 3000), "내 농장이면 ×2.5 → 3,000코인 (2,500타 수입만큼)")

    def test_time_texts(self):
        self.assertEqual([A.left_text(s) for s in (-1, 30, 60, 125, 3600, 3700, 90000, None)],
                         ["바뀌었어요", "곧", "1분 남음", "3분 남음", "1시간 남음", "1시간 2분 남음", "1일 1시간 남음", ""])
        now = 1_800_000_000.0
        self.assertIsNone(A.at_problem(None, now))
        self.assertIsNone(A.at_problem(now + 120, now))
        self.assertEqual(A.at_problem(now + 89, now), N.ADMIN_MESSAGES["policy_too_soon"])
        self.assertEqual(A.at_problem(now + 31 * 86400, now), N.ADMIN_MESSAGES["policy_too_late"])
        self.assertIn("2분 뒤", N.ADMIN_MESSAGES["policy_too_soon"])
        self.assertIn("30일", N.ADMIN_MESSAGES["policy_too_late"])
        start = A.start_at(now)
        self.assertTrue(now + 600 <= start < now + 900 and start % 300 == 0)
        self.assertTrue(A.at_text(now + 125, now).endswith("(3분 남음)"))
        title, desc = A.next_lines({"rates": dict(DEFAULT_RATES, exp=2.0, gacha_animal=0.4), "at": now + 125},
                                   DEFAULT_RATES, now)
        self.assertTrue(title.endswith("에 바뀌어요 (3분 남음)"))
        self.assertEqual(desc, "경험치 ×1 → ×2 · 뽑기 동물 확률 20% → 40%")
        self.assertEqual(A.next_lines(None, DEFAULT_RATES, now), (A.NEXT_NONE, ""))
        self.assertTrue(A.rates_done(now + 125, now).startswith("예약했어요. "))

    def test_status_texts(self):
        st = {"version": 42, "online": 15, "seen": 12}
        self.assertEqual(A.status_lines(st), ("켜 있는 15명 중 12명이 최신 정책을 받았어요", "정책 번호 42"))
        self.assertEqual(A.status_lines({"online": 0})[0], "지금 켜 있는 사람이 없어요")
        u = {"nickname": "가", "version": 42, "app_version": "2.9.0", "seen_at": 1_800_000_000.0}
        name, line, when = A.user_row(u, 42)
        self.assertEqual((name, line), ("가", "앱 v2.9.0 · 정책 42 (최신)"))
        self.assertTrue(when.startswith("마지막으로 알린 때: "))
        self.assertEqual(A.user_row(dict(u, nickname=None, version=40, app_version=None), 42)[:2],
                         (A.NO_NICK, "앱 버전 모름 · 정책 40 (예전)"))
        self.assertTrue(A.content_next_line({"kind": "skin", "id": "aurora", "at": 1_800_000_125.0}, 1_800_000_000.0)
                        .startswith("스킨 aurora · "))

    def test_rate_rules(self):
        self.assertEqual([A.clamp_rate(v) for v in (0, 0.1, 5, 11, "x", float("nan"))], [0.1, 0.1, 5.0, 10.0, 1.0, 1.0])
        self.assertEqual([A.clamp_rate(v, "gacha_animal") for v in (0, 0.5, 2, "x")], [0.01, 0.5, 1.0, 0.2])
        self.assertFalse(A.needs_confirm({"gacha_animal": 1}))         # 확률은 묻지 않음
        base = {"exp": 1.0, "grow": 1.0, "coin": 1.3, "gem": 1.0}
        self.assertEqual(A.changed_rates(dict(base), base), {})
        self.assertEqual(A.changed_rates(dict(base, exp=2.0, coin=1.3), base), {"exp": 2.0})
        self.assertEqual(A.changed_rates({"exp": 20}, {}), {"exp": 10.0})
        self.assertFalse(A.needs_confirm({"exp": 3}))
        self.assertTrue(A.needs_confirm({"exp": 1, "gem": 3.1}))

    def test_season_texts(self):
        self.assertTrue(A.season_ready("겨울", " 겨울 "))
        for name, confirm in (("", ""), ("  ", "  "), ("겨울", "여름"), ("가" * 41, "가" * 41), (None, None)):
            self.assertFalse(A.season_ready(name, confirm), (name, confirm))
        self.assertEqual(A.version_line("2.8.0"), "이 버전보다 낮은 앱은 기록을 올리지 못하게 돼요: v2.8.0")
        for word in ("레벨·코인·작물·총 타자 수", "동물·스킨·글꼴·효과·보석은 그대로", "서버에 보관", "되돌릴 수 없어요"):
            self.assertIn(word, A.SEASON_WARN)
        s = {"id": 2, "name": "겨울", "start_day": datetime.date(2026, 12, 1)}
        self.assertEqual(A.season_lines(s), ("겨울", "12월 1일 시작 · 시즌 번호 2"))
        self.assertEqual(A.season_lines(None), (A.SEASON_UNKNOWN, ""))
        self.assertEqual(A.season_done({"name": "겨울", "archived": 1234}),
                         "'겨울' 시즌을 시작했어요. 지난 시즌 기록 1,234개를 서버에 보관했어요.")

    def test_season_head(self):
        s = {"id": 2, "name": "겨울", "start_day": datetime.date(2026, 12, 1)}
        self.assertEqual(V.season_head(s), "겨울 · 12월 1일부터")
        self.assertEqual(V.season_head(None, datetime.date(2026, 11, 1)), "이번 시즌 · 11월 1일부터")
        self.assertEqual(V.season_head(None), "이번 시즌")
        self.assertEqual([p for p, _ in V.PERIOD_TABS], ["total", "season", "day", "week", "month"])
        self.assertFalse(V.has_back("season"))
        self.assertTrue(V.has_back("week"))

    def test_flag_texts(self):
        self.assertEqual([A.reason_name(r) for r in N.FLAG_REASONS + (None, "new")],
                         ["너무 빠름", "하루에 너무 많음", "처음부터 큰 기록", "레벨이 맞지 않음", "디버그 기능 사용",
                          "저장 파일 변경", "예전 표시", "new"])
        r = {"nickname": "가", "level": 12, "total": 12345, "flag_reason": "speed",
             "updated_at": "2026-12-04T04:05:00+00:00"}
        nick, line, when, extra = A.flag_row(r)
        self.assertEqual((nick, line, extra), ("가", "Lv. 12 · 총 12,345회 · 너무 빠름", ""))
        self.assertTrue(when.startswith("마지막으로 올린 때: 12월 4일"))
        for reason in ("debug", "edited"):
            self.assertEqual(A.flag_row(dict(r, flag_reason=reason))[3], A.FLAG_AGAIN_NOTE)
            self.assertIn(A.FLAG_AGAIN_NOTE, A.clear_confirm(dict(r, flag_reason=reason)))
        self.assertNotIn(A.FLAG_AGAIN_NOTE, A.clear_confirm(r))

    def test_texts_have_no_threshold_numbers(self):
        """매크로 기준 숫자를 화면 글에 쓰지 않음"""
        from ssalmeok.core.balance import macro
        nums = {str(getattr(macro, n)) for n in dir(macro) if n.isupper() and isinstance(getattr(macro, n), int)}
        for text in (A.FLAG_HEAD, A.FLAG_DESC, A.FLAG_EMPTY, A.FLAG_AGAIN_NOTE, *A.REASON_NAMES.values()):
            for n in nums:
                self.assertNotIn(n, text)


# ---------------------------------------------------------------------------
# 창 (offscreen)
# ---------------------------------------------------------------------------
class AdminUICase(OnlineUICase):
    def setUp(self):
        WindowCase.setUp(self)
        self.cloud = AdminCloud()
        self.addCleanup(self.cloud.close)
        for p in (mock.patch.dict(os.environ, {config.URL_ENV: self.cloud.url, config.KEY_ENV: "sb_publishable_test"}),
                  mock.patch("ssalmeok.ui.main_window.MainWindow.start_pet_sync")):
            p.start()
            self.addCleanup(p.stop)

    def shot(self, widget, name):
        if os.environ.get("SSALMEOK_SHOTS"):
            APP.processEvents()
            os.makedirs(os.environ["SSALMEOK_SHOTS"], exist_ok=True)
            widget.grab().save(os.path.join(os.environ["SSALMEOK_SHOTS"], f"{name}.png"))

    def calls(self, name):
        return [r.json() for r in self.cloud.srv.find("POST", f"/rest/v1/rpc/{name}")]

    def open_admin(self, role="admin"):
        self.cloud.add_user("u1", "관리왕", role=role)
        win = self.window()
        self.login_as("u1")
        win.open_admin()
        self.idle()
        return win, win.admin_win

    def tab(self, aw, i):
        aw.select_tab(i)
        self.idle()


class AdminRatesTest(AdminUICase):
    def test_rates_tab(self):
        self.cloud.rates = {"exp": 2, "grow": 1, "coin": 1.25, "gem": 1}
        win, aw = self.open_admin()
        self.assertTrue(aw.isVisible())
        t = texts(aw)
        for name in ("배율", "시즌", "매크로 의심", "적용 현황", "경험치", "작물 자라는 속도", "수확 코인", "클릭 보석 확률",
                     "뽑기 동물 확률", "뽑기 코인", "뽑기 가격", "적용", A.AT_HEAD, A.AT_SWITCH, A.AT_DEFAULT, A.NEXT_NONE):
            self.assertIn(name, t)
        self.assertIn("레벨이 오르는 속도", t)
        self.assertIn("지금 서버 ×2", t)
        self.assertIn("지금 서버 ×1.25", t)
        self.assertIn("지금 서버 20%", t)
        self.assertEqual(len(buttons(aw, A.reset_text("exp"))), 6)
        self.assertEqual(len(buttons(aw, A.reset_text("gacha_animal"))), 1)
        self.assertEqual(aw.spins["exp"].value(), 2.0)
        self.assertEqual((aw.spins["exp"].minimum(), aw.spins["exp"].maximum()), (0.1, 10.0))
        ga = aw.spins["gacha_animal"]                               # 확률은 % 로 보이고 서버에는 0.01 ~ 1
        self.assertEqual((ga.minimum(), ga.maximum(), ga.value(), ga.rate(), ga.suffix()), (1, 100, 20, 0.2, "%"))
        self.assertFalse(aw.picker.on)                              # 적용 시각: 기본은 꺼짐 (= 2분 뒤)
        self.assertIsNone(aw.picker.value())
        game = win.ctl.game                                         # 뽑기 코인 칸 아래 미리보기: 입력 칸 값을 따라감
        self.assertIn(A.gacha_coin_example(1, game.gacha_coins(1)), texts(aw))
        aw.spins["gacha_coin"].setValue(2)
        self.assertEqual(aw.gacha_eg.text(), A.gacha_coin_example(2, game.gacha_coins(2)))
        aw.reset_rate("gacha_coin")
        self.assertEqual(aw.gacha_eg.text(), A.gacha_coin_example(1, game.gacha_coins(1)))
        self.shot(aw, "admin_rates")

        [apply] = buttons(aw, "적용")
        apply.click()                                               # 바꾼 것이 없으면 보내지 않음
        self.idle()
        self.assertEqual(self.calls("admin_set_rates"), [])
        self.assertIn(A.RATES_SAME, texts(aw))

        aw.spins["grow"].setValue(1.5)
        aw.step("gem", 1)                                           # [+] 한 번 = 0.1
        aw.reset_rate("exp")                                        # [기본값(1)]
        with mock.patch.object(W.AdminWindow, "confirm", return_value=True) as ask:
            buttons(aw, "적용")[0].click()
            self.idle()
        ask.assert_not_called()                                     # 3 이하면 묻지 않음
        self.assertEqual(self.calls("admin_set_rates"), [{"p_rates": {"exp": 1.0, "grow": 1.5, "gem": 1.1}}])
        self.assertEqual(self.cloud.current_rates()["exp"], 2)                # 바로 바뀌지 않음 (예약)
        nxt = self.cloud.rate_next()
        self.assertEqual({k: nxt["rates"][k] for k in ("exp", "grow", "coin", "gem")},
                         {"exp": 1.0, "grow": 1.5, "coin": 1.25, "gem": 1.1})   # 수확 코인 1.25 그대로
        t = texts(aw)
        self.assertTrue(any(x.startswith("예약했어요. ") for x in t), t)
        self.assertIn("지금 서버 ×1 → 예약 ×1.1", t)                          # 클릭 보석: 지금 값과 예약 값
        self.assertTrue(any(x.endswith("에 바뀌어요 (2분 남음)") or x.endswith("에 바뀌어요 (3분 남음)") for x in t), t)
        self.assertEqual(aw.spins["gem"].value(), 1.1)                      # 칸에는 예약 값
        self.shot(aw, "admin_rates_done")
        # 예약 값에서 하나만 더 고치면 그 칸만 보냄 (나머지 예약 칸은 서버가 이어 받음)
        aw.spins["gacha_animal"].setValue(35)
        buttons(aw, "적용")[0].click()
        self.idle()
        self.assertEqual(self.calls("admin_set_rates")[-1], {"p_rates": {"gacha_animal": 0.35}})
        self.assertEqual((self.cloud.rate_next()["rates"]["grow"], self.cloud.rate_next()["rates"]["gacha_animal"]),
                         (1.5, 0.35))

    def test_apply_time_picker(self):
        win, aw = self.open_admin()
        aw.picker.set_on(True)                                      # 켜면 10분 뒤쯤 (5분 단위)
        at = aw.picker.value()
        self.assertTrue(time.time() + 600 <= at < time.time() + 900, at - time.time())
        aw.picker.step(3600)                                        # [+1시간]
        self.assertEqual(aw.picker.value(), at + 3600)
        self.shot(aw, "admin_rates_time")
        aw.refresh()                                                # 다시 그려도 고른 시각이 남음
        self.assertTrue(aw.picker.on)
        self.assertEqual(aw.picker.value(), at + 3600)
        aw.spins["exp"].setValue(2)
        buttons(aw, "적용")[0].click()
        self.idle()
        self.assertEqual(self.calls("admin_set_rates"), [{"p_rates": {"exp": 2.0}, "p_at": P.iso_time(at + 3600)}])
        self.assertEqual(self.cloud.rate_next()["at"], at + 3600)
        self.assertFalse(aw.picker.on)                              # 보낸 뒤에는 다시 '2분 뒤'
        # 너무 가까운 / 먼 시각: 보내지 않고 창 안에 안내
        for secs, code in ((30, "policy_too_soon"), (40 * 86400, "policy_too_late")):
            aw.picker.set_on(True)
            aw.picker.set_value(time.time() + secs)
            aw.spins["coin"].setValue(aw.spins["coin"].value() + 0.1)
            buttons(aw, "적용")[0].click()
            self.idle()
            self.assertIn(N.ADMIN_MESSAGES[code], texts(aw))
        self.assertEqual(len(self.calls("admin_set_rates")), 1)

    def test_server_too_soon_in_korean(self):
        """앱의 시계가 틀려 앱 검사를 지나도 서버가 거절하면 같은 한국어"""
        win, aw = self.open_admin()
        self.cloud.srv.on("POST", "/rest/v1/rpc/admin_set_rates", (400, {"code": "P0001", "message": "policy_too_soon"}))
        aw.spins["exp"].setValue(2)
        buttons(aw, "적용")[0].click()
        self.idle()
        self.assertIn(N.ADMIN_MESSAGES["policy_too_soon"], texts(aw))

    def test_spin_range_and_typing(self):
        win, aw = self.open_admin()
        spin = aw.spins["coin"]
        spin.setValue(50)
        self.assertEqual(spin.value(), 10.0)
        spin.setValue(0)
        self.assertEqual(spin.value(), 0.1)
        spin.lineEdit().setText("2.5")                              # 칸에 쓰고 Enter 없이 [적용]
        buttons(aw, "적용")[0].click()
        self.idle()
        self.assertEqual(self.calls("admin_set_rates")[-1], {"p_rates": {"coin": 2.5}})

    def test_big_rate_asks_first(self):
        win, aw = self.open_admin()
        aw.spins["exp"].setValue(5)
        with mock.patch.object(W.AdminWindow, "confirm", return_value=False) as ask:
            buttons(aw, "적용")[0].click()
            self.idle()
        self.assertEqual(ask.call_args[0][1], A.BIG_CONFIRM)
        self.assertEqual(self.calls("admin_set_rates"), [])          # 취소하면 보내지 않음
        with mock.patch.object(W.AdminWindow, "confirm", return_value=True):
            buttons(aw, "적용")[0].click()
            self.idle()
        self.assertEqual(self.cloud.rate_next()["rates"]["exp"], 5)

    def test_not_admin_from_server(self):
        win, aw = self.open_admin()
        self.cloud.users["u1"]["profile"]["role"] = "user"         # 그새 서버에서 관리자가 아니게 됨
        aw.spins["coin"].setValue(2)
        buttons(aw, "적용")[0].click()
        self.idle()
        self.assertIn("관리자만 쓸 수 있어요.", texts(aw))
        self.assertIsNone(self.cloud.rate_next())
        self.assertEqual(self.svc.error, "")                        # 계정 창 오류로 번지지 않음

    def test_load_failed_quiet(self):
        self.cloud.srv.on("POST", "/rest/v1/rpc/game_policy", (500, {"message": "서버 오류 흉내"}))
        win, aw = self.open_admin()
        t = texts(aw)
        self.assertIn("배율을 불러오지 못했어요.", t)
        self.assertEqual(buttons(aw, "적용"), [])                    # 서버 값을 모르면 적용하지 않음

    def test_plain_user_sees_notice(self):
        win, aw = self.open_admin("admin")
        self.svc.profile["role"] = "user"
        self.svc.changed()
        self.assertIn(A.NOT_ADMIN, texts(aw))
        self.assertEqual(buttons(aw, "적용"), [])


class AdminStatusTest(AdminUICase):
    def test_status_tab(self):
        self.cloud.add_user("u2", "보리")
        self.cloud.add_user("u3", None)
        now = self.cloud.server_time()
        self.cloud.seen = {"u2": {"version": self.cloud.policy_version, "app_version": "2.9.0", "seen_at": now - 30},
                           "u3": {"version": 0, "app_version": None, "seen_at": now - 120},
                           "old": {"version": 1, "app_version": "2.8.0", "seen_at": now - 3600}}   # 15분 넘음: 빠짐
        self.cloud.rate_schedule = [{"rates": dict(DEFAULT_RATES, exp=2), "at": now + 125}]
        self.cloud.content[("skin", "aurora")] = {"kind": "skin", "id": "aurora", "data": {}, "files": {},
                                                  "status": "active", "sort": 0, "rev": 1,
                                                  "effective_at": P.iso_time(now + 600), "prev": None}
        win, aw = self.open_admin()
        self.tab(aw, W.STATUS)
        t = texts(aw)
        v = self.cloud.policy_version
        self.assertIn("켜 있는 2명 중 1명이 최신 정책을 받았어요", t)
        self.assertIn(f"정책 번호 {v}", t)
        self.assertTrue(any(x.startswith("스킨 aurora · ") and x.endswith("남음)") for x in t), t)
        self.assertTrue(any("에 바뀌어요 (" in x for x in t), t)
        self.assertIn("경험치 ×1 → ×2", t)
        self.assertIn("보리", t)
        self.assertIn(f"앱 v2.9.0 · 정책 {v} (최신)", t)
        self.assertIn(A.NO_NICK, t)
        self.assertIn("앱 버전 모름 · 정책 0 (예전)", t)
        self.assertEqual(len(self.calls("admin_policy_status")), 1)
        self.shot(aw, "admin_status")
        aw.auto_status()                                            # 30초마다 다시 받음 (이 탭이 보일 때만)
        self.idle()
        self.assertEqual(len(self.calls("admin_policy_status")), 2)
        self.tab(aw, W.RATES)
        aw.auto_status()
        self.idle()
        self.assertEqual(len(self.calls("admin_policy_status")), 2)

    def test_status_empty_and_failed(self):
        win, aw = self.open_admin()
        self.tab(aw, W.STATUS)
        t = texts(aw)
        for text in ("지금 켜 있는 사람이 없어요", A.NEXT_NONE, A.CONTENT_NEXT_NONE, A.USERS_NONE):
            self.assertIn(text, t)
        self.shot(aw, "admin_status_empty")
        self.cloud.admin_fail = True
        aw.status = None
        self.tab(aw, W.STATUS)
        self.assertIn(A.STATUS_FAILED, texts(aw))


class AdminSeasonTest(AdminUICase):
    def test_season_tab_and_start(self):
        self.cloud.add_user("u2", "친구", save={"total": 5})
        win, aw = self.open_admin("owner")
        self.tab(aw, W.SEASON)
        t = texts(aw)
        self.assertIn("시즌 1", t)
        self.assertIn("11월 1일 시작 · 시즌 번호 1", t)
        self.shot(aw, "admin_season")
        with mock.patch.object(W.SeasonDialog, "ask", return_value=("겨울 시즌", "겨울 시즌")):
            buttons(aw, A.SEASON_START)[0].click()
            self.idle()
        self.assertEqual(self.calls("admin_start_season"),
                         [{"p_name": "겨울 시즌", "p_confirm": "겨울 시즌", "p_min_version": VERSION}])
        self.assertEqual(self.cloud.min_version, VERSION)
        t = texts(aw)
        kept = sum(1 for u in self.cloud.users.values() if u.get("save"))        # 가짜 서버가 보관한 기록 수
        self.assertIn(f"'겨울 시즌' 시즌을 시작했어요. 지난 시즌 기록 {kept}개를 서버에 보관했어요.", t)
        self.assertIn("겨울 시즌", t)                                # 지금 시즌을 다시 받음
        self.assertTrue(any(x.endswith("시즌 번호 2") for x in t))
        self.shot(aw, "admin_season_done")

    def test_cancel_sends_nothing(self):
        win, aw = self.open_admin()
        self.tab(aw, W.SEASON)
        with mock.patch.object(W.SeasonDialog, "ask", return_value=None):
            buttons(aw, A.SEASON_START)[0].click()
            self.idle()
        self.assertEqual(self.calls("admin_start_season"), [])

    def test_dialog_needs_matching_names(self):
        win, aw = self.open_admin()
        dlg = W.SeasonDialog(win, VERSION)
        self.addCleanup(dlg.deleteLater)
        t = texts(dlg)
        self.assertIn(A.SEASON_WARN, t)
        self.assertIn(A.SEASON_CONFIRM_LABEL, t)
        self.assertIn(A.version_line(VERSION), t)
        name, confirm = dlg.findChildren(QLineEdit)
        self.assertFalse(dlg.start_btn.isEnabled())
        name.setText("겨울")
        self.assertFalse(dlg.start_btn.isEnabled())
        confirm.setText("겨")
        self.assertFalse(dlg.start_btn.isEnabled())
        dlg.pick("start")                                           # 꺼져 있을 때는 눌러도 닫히지 않음
        self.assertIsNone(dlg.choice)
        confirm.setText("겨울 ")
        self.assertTrue(dlg.start_btn.isEnabled())
        dlg.show()
        self.shot(dlg, "admin_season_dialog")
        name.setText("  ")
        confirm.setText("  ")
        self.assertFalse(dlg.start_btn.isEnabled())
        name.setText("봄")
        confirm.setText("봄")
        with mock.patch.object(W.AppDialog, "exec", lambda d: d.pick("start")):
            self.assertEqual(dlg.ask(), ("봄", "봄"))

    def test_server_mismatch_in_korean(self):
        win, aw = self.open_admin()
        self.tab(aw, W.SEASON)
        def mismatched(adm, name, confirm, version):                # 앱 확인을 건너뛰고 서버가 거절하게
            return adm._rpc("admin_start_season", {"p_name": name, "p_confirm": "여름", "p_min_version": version})
        with mock.patch.object(W.SeasonDialog, "ask", return_value=("겨울", "겨울")), \
                mock.patch.object(N.Admin, "start_season", mismatched):
            buttons(aw, A.SEASON_START)[0].click()
            self.idle()
        self.assertIn(N.ADMIN_MESSAGES["season_confirm_mismatch"], texts(aw))
        self.assertEqual(len(self.cloud.seasons), 1)


class AdminFlagsTest(AdminUICase):
    def setup_flags(self):
        c = self.cloud
        c.add_user("u2", "빠른손")
        c.add_user("u3", "고친파일")
        c.add_user("u4", "옛날표시")
        c.flagged |= {"u2", "u3", "u4"}
        c.flag_reasons.update({"u2": "speed", "u3": "edited"})
        c.flag_rows = {"u2": {"level": 30, "total": 1234567}, "u3": {"level": 2, "total": 300}}
        win, aw = self.open_admin()
        self.tab(aw, W.FLAGS)
        return win, aw

    def test_list_and_clear(self):
        win, aw = self.setup_flags()
        t = texts(aw)
        self.assertIn("빠른손", t)
        self.assertIn("Lv. 30 · 총 1,234,567회 · 너무 빠름", t)
        self.assertIn("Lv. 2 · 총 300회 · 저장 파일 변경", t)
        self.assertIn("Lv. 1 · 총 0회 · 예전 표시", t)
        self.assertEqual(t.count(A.FLAG_AGAIN_NOTE), 1)             # 디버그·파일 변경 표시에만
        self.assertTrue(any(x.startswith("마지막으로 올린 때: ") for x in t))
        self.assertEqual(len(buttons(aw, "풀기")), 3)
        self.shot(aw, "admin_flags")
        with mock.patch.object(W.AdminWindow, "confirm", return_value=False) as ask:
            buttons(aw, "풀기")[0].click()
            self.idle()
        self.assertIn("빠른손님의 매크로 의심 표시를 풀까요?", ask.call_args[0][1])
        self.assertEqual(self.cloud.cleared, [])
        with mock.patch.object(W.AdminWindow, "confirm", return_value=True):
            buttons(aw, "풀기")[0].click()
            self.idle()
        self.assertEqual(self.cloud.cleared, ["u2"])
        t = texts(aw)
        self.assertIn("빠른손님의 표시를 풀었어요.", t)
        self.assertNotIn("빠른손", t)                                # 목록을 다시 받음
        self.assertEqual(len(buttons(aw, "풀기")), 2)
        self.assertEqual(len(self.calls("admin_flagged")), 2)

    def test_empty(self):
        win, aw = self.open_admin()
        self.tab(aw, W.FLAGS)
        self.assertIn(A.FLAG_EMPTY, texts(aw))
        self.shot(aw, "admin_flags_empty")

    def test_failed(self):
        self.cloud.admin_fail = True
        win, aw = self.open_admin()
        self.tab(aw, W.FLAGS)
        t = texts(aw)
        self.assertIn(A.FLAG_FAILED, t)
        self.assertIn("서버에 문제가 생겼어요. 잠시 뒤에 다시 해 주세요.", t)


class AdminMenuAndRolesTest(AdminUICase):
    @staticmethod
    def menu_texts(win):
        return [a.text() for a in win.build_menu().actions()]

    def test_menu_by_role(self):
        self.cloud.add_user("u1", "쌀먹왕", role="user")
        win = self.window()
        self.login_as("u1")
        expect = {"user": (False, False, False), "pet_admin": (False, False, False), "admin": (False, True, True),
                  "owner": (True, True, True)}
        for role, (roles, admin, content) in expect.items():
            self.svc.profile["role"] = role
            self.svc.changed()
            t = self.menu_texts(win)
            self.assertEqual(("권한" in t, "관리" in t, "콘텐츠 관리" in t), (roles, admin, content), role)
            self.assertNotIn("펫 관리", t)                          # 펫은 콘텐츠 관리 창의 펫 탭에서
        self.svc.profile["role"] = "pet_admin"
        win.open_admin()                                            # 관리자가 아니면 열리지 않음
        self.assertIsNone(win.admin_win)
        self.svc.profile["role"] = "admin"
        next(a for a in win.build_menu().actions() if a.text() == "관리").trigger()
        self.idle()
        self.assertTrue(win.admin_win.isVisible())

    def test_owner_gives_and_removes_admin(self):
        self.cloud.add_user("u1", "주인장", role="owner")
        self.cloud.add_user("u2", "관리친구", role="user")
        win = self.window()
        self.login_as("u1")
        win.open_roles()
        rw = win.roles_win
        self.assertIn(ADMIN_NOTE, texts(rw))
        self.assertEqual(ADMIN_NOTE, "관리자: 콘텐츠 관리(스킨·효과·글꼴·작물·펫)와 배율·시즌·매크로 의심 풀기를 할 수 있어요.")
        self.assertFalse(any("펫 담당" in t for t in texts(rw)))
        rw.edit.setText("관리")
        buttons(rw, "찾기")[0].click()
        self.idle()
        self.assertEqual(buttons(rw, "펫 담당으로"), [])
        self.assertEqual(buttons(rw, "일반으로"), [])                # 일반이면 [관리자로] 하나
        buttons(rw, "관리자로")[0].click()
        self.idle()
        self.assertEqual(self.cloud.users["u2"]["profile"]["role"], "admin")
        t = texts(rw)
        self.assertIn("지금 권한: 관리자", t)
        self.assertIn("관리친구의 권한을 '관리자'(으)로 바꿨어요.", t)
        self.assertEqual(buttons(rw, "펫 담당으로") + buttons(rw, "관리자로"), [])     # 관리자면 [일반으로] 하나
        self.shot(rw, "roles_admin")
        buttons(rw, "일반으로")[0].click()
        self.idle()
        self.assertEqual(self.cloud.users["u2"]["profile"]["role"], "user")
        self.assertIn("지금 권한: 일반", texts(rw))

    def test_owner_row_has_no_buttons(self):
        self.cloud.add_user("u1", "주인장", role="owner")
        win = self.window()
        self.login_as("u1")
        win.open_roles()
        rw = win.roles_win
        rw.edit.setText("주인")
        buttons(rw, "찾기")[0].click()
        self.idle()
        self.assertIn("지금 권한: 주인", texts(rw))
        self.assertEqual(buttons(rw, "일반으로") + buttons(rw, "관리자로"), [])


class SeasonRanksTest(AdminUICase):
    def setup_ranks(self):
        c = self.cloud
        c.add_user("u1", "쌀먹왕")
        c.add_user("u2", "친구1")
        c.seasons.append({"id": 2, "name": "겨울 시즌", "started_at": "2026-11-30T15:00:00+00:00"})    # 한국 시각 12월 1일
        c.friend_rows = [{"id": 1, "user_id": "u2", "nickname": "친구1", "status": "accepted", "direction": "friend"}]
        c.period_rows = {("global", "season", 0): [
            {"rank": 1, "user_id": "u2", "nickname": "친구1", "presses": 54321, "level": 12},
            {"rank": 2, "user_id": "u1", "nickname": "쌀먹왕", "presses": 1234, "level": 3}]}
        win = self.window()
        self.login_as("u1")
        win.open_social()
        self.idle()
        return win, win.social_win

    def test_season_period(self):
        win, sw = self.setup_ranks()
        t = texts(sw)
        for name in ("누적", "이번 시즌", "오늘", "이번 주", "이번 달", "전체", "친구", "새로 고침"):
            self.assertIn(name, t)
        self.shot(sw, "ranks_total")
        n = len(self.calls("current_season"))                      # (켤 때 앱이 시즌을 물을 수도 있음)
        [b] = buttons(sw, "이번 시즌")
        b.click()
        self.idle()
        t = texts(sw)
        self.assertIn("겨울 시즌 · 12월 1일부터", t)
        self.assertIn("54,321번", t)
        self.assertFalse([x for x in t if x.startswith("◀") or x.endswith("▶")])     # 지난 시즌 보기 없음
        self.assertFalse([x for x in t if x.startswith("내 기록")])
        self.assertEqual(self.calls("period_leaderboard")[-1], {"scope": "global", "period": "season", "back": 0, "lim": 50})
        self.assertEqual(len(self.calls("current_season")), n + 1)
        rows = [r for r in sw.findChildren(ClickCard) if r.isVisibleTo(sw)]
        self.assertEqual([r.property("me") for r in rows], [None, "true"])
        self.shot(sw, "ranks_season")
        # 줄이 창 너비 안에 다 들어감 (버튼이 잘리지 않음)
        bar = buttons(sw, "새로 고침")[0]
        self.assertLessEqual(bar.mapTo(sw, bar.rect().topRight()).x(), sw.width())

    def test_season_unknown_uses_row_date(self):
        self.cloud.season_fail = True
        win, sw = self.setup_ranks()
        buttons(sw, "이번 시즌")[0].click()
        self.idle()
        t = texts(sw)
        self.assertIn("이번 시즌 · 12월 1일부터", t)                 # 시즌 이름을 못 받으면 순위 줄의 시작일
        self.assertEqual(sw.msg, "")                                 # 조용히

# ---------------------------------------------------------------------------
# 오락실 탭 (view/admin.py 의 arcade_* + 관리 창 '오락실' 탭)
# ---------------------------------------------------------------------------
class ViewArcadeTest(unittest.TestCase):
    def test_problems_ranges(self):
        self.assertEqual(A.arcade_problems({}), [])
        ok = {"weekly_bonus": 1000, "min_seconds": 600,
              "games": {"word_rain": {"max_lps": 30, "stage_words": 5}}}
        self.assertEqual(A.arcade_problems(ok), [])
        top = {"weekly_bonus": 0, "min_seconds": 0,
               "games": {"word_rain": {"max_lps": 1, "stage_words": 100}}}
        self.assertEqual(A.arcade_problems(top), [])
        for key, bad in (("weekly_bonus", -1), ("weekly_bonus_2", 1001), ("weekly_bonus", 1001), ("min_seconds", 601),
                         ("min_seconds", -1)):
            p = A.arcade_problems({key: bad})
            self.assertEqual(len(p), 1, (key, bad))
            self.assertIn(A.arcade_name(key), p[0])
        for f, bad in (("max_lps", 0), ("max_lps", 31), ("stage_words", 4), ("stage_words", 101)):
            p = A.arcade_problems({"games": {"word_rain": {f: bad}}})
            self.assertEqual(len(p), 1, (f, bad))
            self.assertIn(A.arcade_name("word_rain." + f), p[0])
        self.assertEqual(len(A.arcade_problems({"weekly_bonus": -1, "min_seconds": 999})), 2)
        # 판 보석 칸(이슈 #162)은 관리 창이 모르는 칸: 보내려 하면 문제 글
        self.assertEqual(len(A.arcade_problems({"gem_score": 500, "daily_cap": 30})), 2)

    def test_arcade_keys_per_game(self):
        self.assertEqual([k for k in A.arcade_keys() if "." in k],
                         ["word_rain.max_lps", "word_rain.stage_words", "whack.max_cps"])

    def test_max_cps_range(self):
        self.assertEqual(len(A.arcade_problems({"games": {"whack": {"max_cps": 31}}})), 1)
        self.assertEqual(len(A.arcade_problems({"games": {"whack": {"max_cps": 0}}})), 1)
        self.assertEqual(A.arcade_problems({"games": {"whack": {"max_cps": 30}}}), [])
        self.assertEqual(len(A.arcade_problems({"games": {"word_rain": {"max_cps": 5}}})), 1)   # 그 게임 칸이 아님
        self.assertEqual(A.arcade_unit("whack.max_cps"), "번")

    def test_bonus_rows_and_order(self):
        self.assertEqual(A.ARCADE_CONFIG_KEYS, ("weekly_bonus", "weekly_bonus_2", "weekly_bonus_3", "min_seconds"))
        self.assertEqual([k for k, *_ in A.ARCADE_ROWS], list(A.ARCADE_CONFIG_KEYS))
        self.assertEqual([A.arcade_name(k) for k in ("weekly_bonus", "weekly_bonus_2", "weekly_bonus_3")],
                         ["1등 보상", "2등 보상", "3등 보상"])
        self.assertEqual(A.arcade_range("weekly_bonus_3"), (0, 1000))
        good = {"weekly_bonus": 50, "weekly_bonus_2": 30, "weekly_bonus_3": 30}
        self.assertIsNone(A.arcade_order_problem(good))
        for bad in (dict(good, weekly_bonus_2=51), dict(good, weekly_bonus_3=31), dict(good, weekly_bonus=29)):
            self.assertEqual(A.arcade_order_problem(bad), "보상은 1등 ≥ 2등 ≥ 3등이어야 해요.")
        self.assertIsNone(A.arcade_order_problem({"weekly_bonus": 50}))     # 칸이 다 없으면 따지지 않음
        self.assertIsNone(A.arcade_order_problem(dict(good, weekly_bonus_2="x")))   # 숫자가 아닌 칸은 범위 검사가 맡음

    def test_problems_types(self):
        for bad in (True, "100", None, 150.5, float("nan")):
            self.assertEqual(len(A.arcade_problems({"weekly_bonus": bad})), 1, bad)
        self.assertEqual(A.arcade_problems({"weekly_bonus": 200.0}), [])     # 소수점 없는 숫자는 정수로
        self.assertEqual(len(A.arcade_problems({"nope": 1})), 1)             # 모르는 칸
        self.assertEqual(len(A.arcade_problems({"games": {"nope": {"max_lps": 5}}})), 1)
        self.assertEqual(len(A.arcade_problems({"games": {"word_rain": {"nope": 5}}})), 1)
        self.assertEqual(len(A.arcade_problems({"games": 3})), 1)

    def test_changed_only(self):
        base = A.arcade_values({"gem_score": 500, "daily_cap": 30, "weekly_bonus": 50, "min_seconds": 10,
                                "games": {"word_rain": {"max_lps": 10, "stage_words": 15}}})
        self.assertNotIn("gem_score", base)                                   # 판 보석 칸은 입력 칸에 넣지 않음 (이슈 #162)
        self.assertNotIn("daily_cap", base)
        self.assertEqual(base["weekly_bonus"], 50)
        self.assertEqual(base["word_rain.max_lps"], 10)
        self.assertEqual(A.arcade_changed(dict(base), base), {})
        vals = dict(base, min_seconds=20, **{"word_rain.stage_words": 20})
        self.assertEqual(A.arcade_changed(vals, base), {"min_seconds": 20, "games": {"word_rain": {"stage_words": 20}}})
        self.assertEqual(A.arcade_changed(dict(base, weekly_bonus=60), base), {"weekly_bonus": 60})
        self.assertEqual(A.arcade_changed({"weekly_bonus": 7}, {}), {"weekly_bonus": 7})      # 모르는 칸은 보냄
        self.assertEqual(A.arcade_changed({"gem_score": 7, "daily_cap": 1}, {}), {})          # 판 보석 칸은 보내지 않음

    def test_top_row_text(self):
        t = A.arcade_top_row(2, {"run_id": 7, "nickname": "빠른손", "score": 12345, "seconds": 75.4, "at": None})
        self.assertEqual(t[0], "2등 빠른손")
        self.assertIn("12,345점", t[1])
        self.assertIn("1분 15초", t[1])
        self.assertEqual(A.seconds_text(45.2), "45초")
        self.assertEqual(A.seconds_text(60), "1분")
        self.assertEqual(A.seconds_text(3725), "1시간 2분")
        self.assertEqual(A.seconds_text(-3), "0초")
        t = A.arcade_top_row(1, {"nickname": "", "score": 0, "seconds": 0, "at": 0})
        self.assertIn(A.NO_NICK, t[0])

    def test_confirm_text(self):
        text = A.arcade_void_confirm({"nickname": "빠른손", "score": 1500, "seconds": 20.0})
        self.assertIn("빠른손", text)
        self.assertIn("1,500점", text)
        self.assertIn("이미 받은 보석", text)           # 준 보석은 그대로임을 알림

    def test_texts(self):
        self.assertIn("다음에 끝나는 판", A.ARCADE_NOTE)
        self.assertIn("1분", A.ARCADE_NOTE)
        self.assertEqual(W.ARCADE, 4)
        self.assertEqual(W.ADMIN_TABS[W.ARCADE], "오락실")
        self.assertEqual(len(W.ADMIN_TABS), 9)


class AdminArcadeTest(AdminUICase):
    def add_run(self, uid, score, seconds=60.0, game="word_rain", status="done", ago=100):
        c = self.cloud
        rid = len(c.arcade_runs) + 1
        end = c.server_time() - ago
        c.arcade_runs[rid] = {"id": rid, "user_id": uid, "game": game, "started_at": end - seconds, "ended_at": end,
                              "seconds": seconds, "score": score, "counts": {}, "gems": 0, "week": c.arcade_week(0),
                              "status": status, "reason": None}
        return rid

    @staticmethod
    def arc_open(aw):
        """고급이 접혀 있으면 True (그때는 [펼치기]가 보임)"""
        return bool(buttons(aw, "펼치기"))

    def open_arcade(self, role="admin"):
        win, aw = self.open_admin(role)
        self.tab(aw, W.ARCADE)
        return win, aw

    def test_tab_shows_numbers(self):
        win, aw = self.open_arcade()
        self.assertEqual(aw.tab, W.ARCADE)
        t = texts(aw)
        for name in ("오락실", "1등 보상", "2등 보상", "3등 보상", "최소 판 시간", "적용", "고급", "펼치기",
                     A.ARCADE_NOTE):
            self.assertIn(name, t)
        for gone in ("점수당 보석", "게임마다 하루 상한"):                    # 판 보석 칸은 없음 (이슈 #162)
            self.assertNotIn(gone, t)
        self.assertEqual({k: s.value() for k, s in aw.arc_spins.items()},
                         {"weekly_bonus": 50, "weekly_bonus_2": 30, "weekly_bonus_3": 15, "min_seconds": 10})   # 고급은 접혀 있음
        self.assertNotIn("초당 최대 글자", t)
        self.assertEqual(len(self.calls("arcade_config")), 1)               # 설정은 로그인 없이 받는 공개 RPC
        self.shot(aw, "arcade_admin_default")

    def test_advanced_toggle(self):
        win, aw = self.open_arcade()
        buttons(aw, "펼치기" if self.arc_open(aw) else "접기")[0].click()
        self.idle()
        t = texts(aw)
        self.assertIn("초당 최대 글자", t)
        self.assertIn("단계당 단어", t)
        self.assertIn("단어 소나기", t)
        self.assertEqual(aw.arc_spins["word_rain.max_lps"].value(), 10)
        self.assertEqual(aw.arc_spins["word_rain.stage_words"].value(), 15)
        self.shot(aw, "arcade_admin_advanced")
        aw.arc_spins["min_seconds"].setValue(30)                             # 접어도 고친 값은 남음
        buttons(aw, "펼치기" if self.arc_open(aw) else "접기")[0].click()
        self.idle()
        self.assertNotIn("초당 최대 글자", texts(aw))
        self.assertEqual(aw.arc_spins["min_seconds"].value(), 30)

    def test_apply_sends_only_changed(self):
        win, aw = self.open_arcade()
        buttons(aw, "적용")[0].click()                                       # 바뀐 것이 없으면 보내지 않음
        self.idle()
        self.assertEqual(self.calls("admin_arcade_config"), [])
        self.assertIn(A.ARCADE_SAME, texts(aw))
        aw.arc_spins["min_seconds"].setValue(30)
        aw.arc_spins["weekly_bonus"].setValue(100)
        buttons(aw, "적용")[0].click()
        self.idle()
        self.assertEqual(self.calls("admin_arcade_config"), [{"p_config": {"weekly_bonus": 100, "min_seconds": 30}}])
        cfg = self.cloud.arcade_cfg()
        self.assertEqual((cfg["weekly_bonus"], cfg["min_seconds"], cfg["daily_cap"]), (100, 30, 0))
        self.assertIn(A.ARCADE_DONE, texts(aw))
        self.assertEqual(aw.arc_spins["min_seconds"].value(), 30)
        # 다음 적용은 새로 바꾼 칸만 (이미 적용한 칸은 다시 보내지 않음)
        aw.arc_spins["weekly_bonus_3"].setValue(5)
        buttons(aw, "적용")[0].click()
        self.idle()
        self.assertEqual(self.calls("admin_arcade_config")[-1], {"p_config": {"weekly_bonus_3": 5}})
        self.assertEqual(self.cloud.arcade_cfg()["weekly_bonus_3"], 5)
        self.assertEqual(self.cloud.arcade_cfg()["weekly_bonus"], 100)

    def test_apply_game_fields(self):
        win, aw = self.open_arcade()
        buttons(aw, "펼치기" if self.arc_open(aw) else "접기")[0].click()
        self.idle()
        aw.arc_spins["word_rain.max_lps"].setValue(12)
        aw.arc_spins["word_rain.stage_words"].setValue(20)
        buttons(aw, "적용")[0].click()
        self.idle()
        self.assertEqual(self.calls("admin_arcade_config"),
                         [{"p_config": {"games": {"word_rain": {"max_lps": 12, "stage_words": 20}}}}])
        self.assertEqual(self.cloud.arcade_cfg()["games"]["word_rain"], {"max_lps": 12, "stage_words": 20})
        self.assertEqual(self.cloud.arcade_cfg()["weekly_bonus"], 50)

    def test_out_of_range_disables_apply(self):
        win, aw = self.open_arcade()
        spin = aw.arc_spins["min_seconds"]
        spin.setValue(601)                                                   # 600 보다 큼
        [ap] = buttons(aw, "적용")
        self.assertFalse(ap.isEnabled())
        self.assertIn(A.arcade_problems({"min_seconds": 601})[0], texts(aw))
        self.shot(aw, "arcade_admin_problem")
        ap.click()
        self.idle()
        self.assertEqual(self.calls("admin_arcade_config"), [])
        aw.arc_spins["weekly_bonus_3"].setValue(1001)
        self.assertEqual(len([x for x in texts(aw) if "3등 보상" in x and "1,000" in x]), 1)
        spin.setValue(600)
        aw.arc_spins["weekly_bonus_3"].setValue(15)
        self.assertTrue(buttons(aw, "적용")[0].isEnabled())
        self.assertFalse([x for x in texts(aw) if "정해 주세요" in x])

    def test_bonus_order_disables_apply(self):
        win, aw = self.open_arcade()
        aw.arc_spins["weekly_bonus_2"].setValue(60)                          # 2등 > 1등(50)
        [ap] = buttons(aw, "적용")
        self.assertFalse(ap.isEnabled())
        self.assertIn(A.ARCADE_ORDER, texts(aw))
        ap.click()
        self.idle()
        self.assertEqual(self.calls("admin_arcade_config"), [])
        aw.arc_spins["weekly_bonus"].setValue(60)                            # 1등도 올리면 됨
        self.assertTrue(buttons(aw, "적용")[0].isEnabled())
        buttons(aw, "적용")[0].click()
        self.idle()
        self.assertEqual(self.calls("admin_arcade_config"), [{"p_config": {"weekly_bonus": 60, "weekly_bonus_2": 60}}])
        self.assertEqual(self.cloud.arcade_cfg()["weekly_bonus_2"], 60)

    def test_server_rejection_shown(self):
        win, aw = self.open_arcade()
        aw.arc_spins["min_seconds"].setValue(20)
        self.cloud.admin_fail = True
        buttons(aw, "적용")[0].click()
        self.idle()
        self.assertIn("서버에 문제가 생겼어요. 잠시 뒤에 다시 해 주세요.", texts(aw))
        self.assertEqual(aw.arc_spins["min_seconds"].value(), 20)            # 고친 값은 그대로

    def test_void_list_and_void(self):
        c = self.cloud
        c.add_user("p1", "빠른손")
        c.add_user("p2", "느린손")
        r1 = self.add_run("p1", 9000, 75.0)
        r2 = self.add_run("p2", 4000, 30.0, ago=3600)
        self.add_run("p1", 10, 5.0, status="rejected")                       # 순위에 안 오른 판은 안 보임
        win, aw = self.open_arcade()
        t = texts(aw)
        self.assertIn("1등 빠른손", t)
        self.assertIn("2등 느린손", t)
        self.assertTrue(any("9,000점" in x and "1분 15초" in x for x in t), t)
        self.assertEqual(len(buttons(aw, A.VOID_TEXT)), 2)
        self.assertEqual(self.calls("admin_arcade_top"), [{"p_game": "word_rain", "p_per_user": True}])
        self.shot(aw, "arcade_admin_void_list")
        with mock.patch.object(W.AdminWindow, "confirm", return_value=False) as ask:
            buttons(aw, A.VOID_TEXT)[0].click()
            self.idle()
        self.assertIn("빠른손", ask.call_args[0][1])
        self.assertEqual(self.calls("admin_arcade_void"), [])
        self.assertEqual(c.arcade_runs[r1]["status"], "done")
        with mock.patch.object(W.AdminWindow, "confirm", return_value=True):
            buttons(aw, A.VOID_TEXT)[0].click()
            self.idle()
        self.assertEqual(self.calls("admin_arcade_void"), [{"p_run_id": r1}])
        self.assertEqual(c.arcade_runs[r1]["status"], "void")
        self.assertEqual(c.arcade_runs[r2]["status"], "done")
        t = texts(aw)
        self.assertNotIn("1등 빠른손", t)
        self.assertIn("1등 느린손", t)                                       # 목록을 다시 받음
        self.assertEqual(len(buttons(aw, A.VOID_TEXT)), 1)
        self.assertIn(A.arcade_voided_text("빠른손"), t)
        self.assertEqual(len(self.calls("admin_arcade_top")), 2)

    def test_top_per_user_and_all_switch(self):
        """기본은 사람마다 최고 판 하나 (오락실 순위와 같음), '모든 판 보기'를 켜면 같은 사람의 판도 모두"""
        c = self.cloud
        c.add_user("p1", "빠른손")
        c.add_user("p2", "느린손")
        r1 = self.add_run("p1", 9000, 75.0, ago=500)
        r2 = self.add_run("p1", 8000, 60.0, ago=400)
        self.add_run("p2", 8500, 30.0, ago=300)
        win, aw = self.open_arcade()
        t = texts(aw)
        self.assertIn(A.ARCADE_TOP_ALL, t)
        self.assertIn(A.ARCADE_TOP_DESC, t)
        self.assertFalse(aw.arc_all_switch.on)
        self.assertEqual([r["run_id"] for r in aw.arc_top], [r1, 3])
        self.assertIn("1등 빠른손", t)
        self.assertIn("2등 느린손", t)
        self.assertFalse(any("8,000점" in x for x in t), t)
        self.assertEqual(len(buttons(aw, A.VOID_TEXT)), 2)
        aw.arc_all_switch.cb(True)                                           # 스위치를 켬
        self.idle()
        self.assertTrue(aw.arc_all)
        self.assertTrue(aw.arc_all_switch.on)
        self.assertEqual(self.calls("admin_arcade_top")[-1], {"p_game": "word_rain", "p_per_user": False})
        self.assertEqual([r["run_id"] for r in aw.arc_top], [r1, 3, r2])
        t = texts(aw)
        self.assertIn("3등 빠른손", t)
        self.assertIn(A.ARCADE_TOP_DESC_ALL, t)
        self.assertNotIn(A.ARCADE_TOP_DESC, t)
        self.assertEqual(len(buttons(aw, A.VOID_TEXT)), 3)
        self.shot(aw, "arcade_admin_all_runs")
        aw.select_tab(W.RATES)                                               # 다른 탭에 갔다 와도 창이 열려 있는 동안 기억
        self.tab(aw, W.ARCADE)
        self.assertTrue(aw.arc_all_switch.on)
        self.assertEqual(self.calls("admin_arcade_top")[-1]["p_per_user"], False)
        aw.arc_all_switch.cb(False)
        self.idle()
        self.assertEqual([r["run_id"] for r in aw.arc_top], [r1, 3])

    def test_void_shows_next_best_of_same_player(self):
        c = self.cloud
        c.add_user("p1", "빠른손")
        c.add_user("p2", "느린손")
        r1 = self.add_run("p1", 9000, 75.0, ago=500)
        r2 = self.add_run("p1", 8000, 60.0, ago=400)
        r3 = self.add_run("p2", 8500, 30.0, ago=300)
        win, aw = self.open_arcade()
        self.assertEqual([r["run_id"] for r in aw.arc_top], [r1, r3])
        with mock.patch.object(W.AdminWindow, "confirm", return_value=True):
            buttons(aw, A.VOID_TEXT)[0].click()
            self.idle()
        self.assertEqual(c.arcade_runs[r1]["status"], "void")
        self.assertEqual([r["run_id"] for r in aw.arc_top], [r3, r2])         # 빠른손의 다음 최고 판이 올라옴
        t = texts(aw)
        self.assertIn("1등 느린손", t)
        self.assertIn("2등 빠른손", t)
        self.assertTrue(any("8,000점" in x for x in t), t)
        self.assertEqual(self.calls("admin_arcade_top")[-1], {"p_game": "word_rain", "p_per_user": True})

    def test_top_old_server_falls_back(self):
        """p_per_user 를 모르는 예전 서버: 모든 판을 받아 앱이 사람마다 첫 판만 남김"""
        c = self.cloud
        c.arcade_top_old = True
        c.add_user("p1", "빠른손")
        c.add_user("p2", "느린손")
        r1 = self.add_run("p1", 9000, 75.0, ago=500)
        self.add_run("p1", 8000, 60.0, ago=400)
        r3 = self.add_run("p2", 8500, 30.0, ago=300)
        win, aw = self.open_arcade()
        self.assertEqual([r["run_id"] for r in aw.arc_top], [r1, r3])
        self.assertEqual(self.calls("admin_arcade_top")[-2:],
                         [{"p_game": "word_rain", "p_per_user": True}, {"p_game": "word_rain"}])
        aw.arc_all_switch.cb(True)
        self.idle()
        self.assertEqual(len(aw.arc_top), 3)

    def test_all_switch_while_loading(self):
        """상위 판을 받는 중에 스위치를 바꾸면, 받은 뒤 바뀐 보기로 다시 받음"""
        c = self.cloud
        c.add_user("p1", "빠른손")
        self.add_run("p1", 9000, 75.0, ago=500)
        self.add_run("p1", 8000, 60.0, ago=400)
        win, aw = self.open_arcade()
        aw.load_arcade_top()                                                 # 받는 중 (사람별)
        aw.arc_all = True                                                    # 그 사이에 스위치를 켬 (다시 받기는 load 가 함)
        self.idle()
        self.idle()
        self.assertEqual(len(aw.arc_top), 2)
        self.assertEqual(self.calls("admin_arcade_top")[-1]["p_per_user"], False)

    def test_game_switch_while_loading(self):
        """상위 판을 받는 중에 다른 게임을 고르면, 받은 뒤 새 게임의 목록을 다시 받음"""
        from ssalmeok.core import arcade as core_arcade
        c = self.cloud
        c.add_user("p1", "소나기손")
        c.add_user("p2", "두번째손")
        self.add_run("p1", 7000, 60.0)
        self.add_run("p2", 3000, 60.0, game="second")
        extra = {"id": "second", "name": "둘째 게임", "desc": "", "icon": ""}
        games = core_arcade.GAMES + [extra]
        with (mock.patch.object(core_arcade, "GAMES", games),
              mock.patch.object(W, "GAMES", games), mock.patch.dict(core_arcade.GAME_BY_ID, {"second": extra}),
              mock.patch.dict(type(c).ARCADE_GAMES, {"second": {}})):
            win, aw = self.open_arcade()
            self.assertIn("1등 소나기손", texts(aw))
            self.assertEqual(len(buttons(aw, "둘째 게임")), 1)
            aw.load_arcade_top()                                             # 받는 중 (결과는 아직 안 돌아옴)
            self.assertIn("arc_top", aw.loading)
            aw.pick_arc_game("second")                                       # 그 사이에 다른 게임을 고름
            self.idle()
            self.idle()
            self.assertEqual(aw.arc_game, "second")
            t = texts(aw)
            self.assertIn("1등 두번째손", t)
            self.assertNotIn("1등 소나기손", t)
            self.assertEqual(self.calls("admin_arcade_top")[-1], {"p_game": "second", "p_per_user": True})
            buttons(aw, "단어 소나기")[0].click()                            # 다시 돌아와도 맞음
            self.idle()
            self.idle()
            self.assertIn("1등 소나기손", texts(aw))

    def test_void_buttons_disabled_while_reloading(self):
        self.cloud.add_user("p1", "빠른손")
        self.add_run("p1", 9000, 75.0)
        win, aw = self.open_arcade()
        [b] = buttons(aw, A.VOID_TEXT)
        self.assertTrue(b.isEnabled())
        aw.load_arcade_top()                                                 # 무효 뒤 목록을 다시 받는 중
        aw.refresh()
        self.assertFalse(buttons(aw, A.VOID_TEXT)[0].isEnabled())
        self.idle()
        self.assertTrue(buttons(aw, A.VOID_TEXT)[0].isEnabled())

    def test_apply_tip_explains_problem(self):
        win, aw = self.open_arcade()
        self.assertEqual(aw.arc_apply.toolTip(), "")
        aw.arc_spins["min_seconds"].setValue(601)
        self.assertFalse(aw.arc_apply.isEnabled())
        self.assertIn(A.arcade_problems({"min_seconds": 601})[0], aw.arc_apply.toolTip())
        aw.arc_spins["min_seconds"].setValue(10)
        self.assertEqual(aw.arc_apply.toolTip(), "")

    def test_empty_top(self):
        win, aw = self.open_arcade()
        self.assertIn(A.ARCADE_TOP_EMPTY, texts(aw))
        self.assertEqual(buttons(aw, A.VOID_TEXT), [])

    def test_not_admin_notice(self):
        win, aw = self.open_arcade()
        before = len(self.calls("admin_arcade_top"))
        self.svc.profile["role"] = "user"                                    # 권한이 내려가면 다른 탭처럼 안내 카드만
        self.svc.changed()
        t = texts(aw)
        self.assertIn(A.NOT_ADMIN, t)
        self.assertEqual(buttons(aw, "적용"), [])
        self.assertEqual(buttons(aw, A.VOID_TEXT), [])
        aw.reload()
        self.idle()
        self.assertEqual(len(self.calls("admin_arcade_top")), before)       # 서버에 묻지도 않음
        self.shot(aw, "arcade_admin_not_admin")

    def test_config_failed_note(self):
        self.cloud.srv.on("POST", "/rest/v1/rpc/arcade_config", lambda r: (500, {"message": "x"}))
        win, aw = self.open_arcade()
        self.assertIn(A.ARCADE_FAILED, texts(aw))
        self.assertEqual(buttons(aw, "적용"), [])


# ---------------------------------------------------------------------------
# 퀘스트 탭 (이슈 #160·#161, 설계 8.9)
# ---------------------------------------------------------------------------
class ViewQuestAdminTest(unittest.TestCase):
    def setUp(self):
        from ssalmeok.core.balance.quests import DEFAULT_QUESTS
        self.cfg = DEFAULT_QUESTS

    def test_draft_payload_round_trip(self):
        d = A.quest_draft(self.cfg)
        self.assertTrue(all(r["hidden"] is False for r in d["daily"]))
        self.assertEqual(d["achievements"][0]["max"], 0)                 # 끝없음
        self.assertFalse(A.quest_changed(d, A.quest_draft(self.cfg)))
        p = A.quest_payload(d)
        self.assertEqual(p["daily"], self.cfg["daily"])                  # 숨김 거짓·최대 0 은 보내지 않음
        self.assertEqual(p["achievements"], self.cfg["achievements"])
        self.assertNotIn("weekly", p)                                    # 주간은 보내지 않아 서버가 그대로 둠
        d["daily"][0]["name"] = "  접속하기 "
        d["achievements"][0]["hidden"] = True
        self.assertTrue(A.quest_changed(d, A.quest_draft(self.cfg)))
        p = A.quest_payload(d)
        self.assertEqual(p["daily"][0]["name"], "접속하기")
        self.assertIs(p["achievements"][0]["hidden"], True)

    def test_new_line_and_limit(self):
        d = A.quest_draft(self.cfg)
        line = A.quest_new_line("keys", d)
        self.assertEqual((line["id"], line["type"], line["target"]), ("keys", "keys", 1000))     # 일일에 'keys' 는 아직 없음
        d["daily"].append(line)
        self.assertEqual(A.quest_new_line("keys", d)["id"], "keys4")              # keys2·keys3 은 이미 있음
        self.assertEqual(A.quest_new_line("sell", d)["id"], "sell2")
        d["daily"].pop()
        self.assertEqual(A.quest_new_line("login", {"daily": []})["id"], "login")
        while A.quest_can_add(d):
            d["daily"].append(A.quest_new_line("gacha", d))
        self.assertEqual(len(d["daily"]), 12)
        self.assertEqual(A.quest_problems(d), [])
        d["daily"].append(A.quest_new_line("gacha", d))
        self.assertIn("일일 퀘스트는 12줄까지예요.", A.quest_problems(d))

    def test_problems(self):
        d = A.quest_draft(self.cfg)
        self.assertEqual(A.quest_problems(d), [])
        d["daily"][2]["target"] = 5                                     # 타자 목표는 1,000 부터
        d["daily"][0]["name"] = " "
        d["achievements"][0]["gems"] = 5000
        d["achievements"][1]["max"] = 200000
        probs = A.quest_problems(d)
        self.assertIn("일일 3번째 줄(타자치기 (1)): 목표는 1,000~1,000,000이에요.", probs)
        self.assertIn("일일 1번째 줄: 이름은 1~20자예요.", probs)
        self.assertIn("도전과제 1번째 줄(동물 모음): 보석은 0~1,000이에요.", probs)
        self.assertTrue(any("최대 단계" in p for p in probs))
        self.assertIn("오늘 타자 수", A.quest_type_line("daily", d["daily"][2]))

    def test_crop_max_line(self):
        """만렙 찍은 작물 개수 (이슈 #207): 종류 이름·'최대 0이면 작물 표의 작물 수까지', 최대 0 은 보내지 않음, 범위 검사"""
        d = A.quest_draft(self.cfg)
        row = next(r for r in d["achievements"] if r["type"] == "crop_max")
        self.assertEqual(row["max"], 0)
        line = A.quest_type_line("achievements", row)
        self.assertIn("만렙 작물 수", line)
        self.assertIn(A.QUEST_TABLE_MAX["crop_max"], line)
        self.assertNotIn(A.QUEST_TABLE_MAX["crop_max"], A.quest_type_line("achievements", d["achievements"][0]))
        self.assertNotIn("max", next(x for x in A.quest_payload(d)["achievements"] if x["type"] == "crop_max"))
        self.assertEqual(A.quest_problems(d), [])
        row["step"], row["max"] = 101, 51
        self.assertTrue(any("만렙 찍은 작물 개수" in p and "단계" in p for p in A.quest_problems(d)))
        row["step"] = 1
        self.assertEqual(A.quest_problems(d), [])
        self.assertEqual(next(x for x in A.quest_payload(d)["achievements"] if x["type"] == "crop_max")["max"], 51)


class AdminQuestTest(AdminUICase):
    def open_quests(self, role="admin"):
        win, aw = self.open_admin(role)
        self.tab(aw, W.QUEST)
        return win, aw

    def name_edits(self, aw):
        """이름 칸 (숫자 칸 안의 QLineEdit 은 뺌)"""
        from PySide6.QtWidgets import QAbstractSpinBox
        return [e for e in aw.findChildren(QLineEdit) if e.isVisibleTo(aw) and not isinstance(e.parent(), QAbstractSpinBox)]

    def test_tab_shows_config(self):
        win, aw = self.open_quests()
        self.assertEqual(W.ADMIN_TABS[W.QUEST], "퀘스트")
        t = texts(aw)
        for s in (A.QUEST_DAILY_HEAD, A.QUEST_WEEKLY_SOON, A.QUEST_ACH_HEAD, A.QUEST_ADD, A.QUEST_REVERT, "적용"):
            self.assertIn(s, t)
        names = [e.text() for e in self.name_edits(aw)]
        self.assertIn("로그인하기", names)
        self.assertIn("동물 모음", names)
        self.assertIn("만렙 찍은 작물 개수", names)                     # 이슈 #207
        self.assertEqual(len(names), 8 + 11)
        self.assertTrue(any(A.QUEST_TABLE_MAX["crop_max"] in x for x in t))
        self.assertEqual(len(self.calls("quest_config")), 1)
        self.assertEqual(buttons(aw, A.QUEST_REMOVE), [])                 # 서버에 있던 줄은 뺄 수 없음
        self.shot(aw, "quest-admin")

    def test_apply_edits_and_hidden(self):
        win, aw = self.open_quests()
        aw.confirm = lambda *a, **k: True
        buttons(aw, "적용")[0].click()                                   # 바뀐 것이 없으면 보내지 않음
        self.idle()
        self.assertEqual(self.cloud.quest_sets, [])
        self.assertIn(A.QUEST_SAME, texts(aw))
        self.name_edits(aw)[0].setText("접속하기")
        aw.q_draft["achievements"][0]["gems"] = 7
        row = aw.q_draft["daily"][1]
        aw.set_quest_hidden(row, W.Switch(aw.ctl, False, None), True)
        buttons(aw, "적용")[0].click()
        self.idle()
        self.assertEqual(len(self.cloud.quest_sets), 1)
        sent = self.cloud.quest_sets[0]
        self.assertEqual(sent["daily"][0]["name"], "접속하기")
        self.assertIs(sent["daily"][1]["hidden"], True)
        self.assertEqual(sent["achievements"][0]["gems"], 7)
        self.assertEqual(self.cloud.quests["daily"][0]["name"], "접속하기")
        self.assertIn(A.QUEST_DONE, texts(aw))
        self.assertFalse(A.quest_changed(aw.q_draft, aw.q_base))         # 돌려받은 설정이 새 기준

    def test_add_remove_line(self):
        win, aw = self.open_quests()
        aw.confirm = lambda *a, **k: True
        aw.q_add_kind = "harvest"
        buttons(aw, A.QUEST_ADD)[0].click()
        self.idle()
        self.assertEqual(aw.q_draft["daily"][-1]["id"], "harvest2")
        self.assertEqual(len(buttons(aw, A.QUEST_REMOVE)), 1)            # 새 줄만 뺄 수 있음
        buttons(aw, A.QUEST_REMOVE)[0].click()
        self.idle()
        self.assertEqual(len(aw.q_draft["daily"]), 8)
        while A.quest_can_add(aw.q_draft):
            buttons(aw, A.QUEST_ADD)[0].click()
            self.idle()
        self.assertFalse(buttons(aw, A.QUEST_ADD)[0].isEnabled())        # 12줄까지
        buttons(aw, "적용")[0].click()
        self.idle()
        self.assertEqual(len(self.cloud.quests["daily"]), 12)
        self.assertEqual(buttons(aw, A.QUEST_REMOVE), [])                 # 적용한 줄은 이제 서버에 있던 줄

    def test_problem_blocks_apply_and_revert(self):
        win, aw = self.open_quests()
        aw.confirm = lambda *a, **k: True
        self.name_edits(aw)[0].setText("")
        self.assertFalse(aw.q_apply.isEnabled())
        self.assertTrue(aw.q_problem.isVisibleTo(aw))
        self.assertIn("이름은 1~20자", aw.q_problem.text())
        buttons(aw, A.QUEST_REVERT)[0].click()
        self.idle()
        self.assertEqual(self.name_edits(aw)[0].text(), "로그인하기")
        self.assertTrue(aw.q_apply.isEnabled())
        self.assertEqual(self.cloud.quest_sets, [])

    def test_confirm_cancel_sends_nothing(self):
        win, aw = self.open_quests()
        aw.confirm = lambda *a, **k: False
        self.name_edits(aw)[0].setText("접속")
        buttons(aw, "적용")[0].click()
        self.idle()
        self.assertEqual(self.cloud.quest_sets, [])

    def test_old_server(self):
        self.cloud.drop_quests()
        win, aw = self.open_quests()
        t = texts(aw)
        self.assertIn(A.QUEST_FAILED, t)
        self.assertIn(N.ADMIN_MESSAGES["quest_missing"], t)


if __name__ == "__main__":
    unittest.main()
