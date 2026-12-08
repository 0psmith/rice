"""프레스티지 회차 표시와 다음 시즌 보상 미리보기 테스트 (이슈 #192).
- 글자 (Qt 없음): view/online.py 의 prestige_text·row_prestige, view/mypage.py 의 my_prestige·next_reward
- 서버 줄 읽기 (net/social.py 의 prestige_count, 가짜 서버로 leaderboard·period_leaderboard·friend_farm, 칸이 없는 예전 서버)
- 창: 마이페이지 내 농장(회차·보상 미리보기, 키를 치면 미리보기 글자만 고침), 친구 농장 카드, 순위 줄
환경 변수 SSALMEOK_SHOTS 에 폴더를 주면 창 그림(192-mypage.png 등)을 저장합니다 (예: .ai/shots)."""
import os
import unittest
from unittest import mock

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from online_fake import KEY, FakeCloud
from test_mypage import rich_farm
from test_net_account import FakeAuth
from test_online_ui import OnlineUICase, texts
from test_window import APP

from ssalmeok.core.balance.levels import LEVELS
from ssalmeok.core.balance.prestige import PRESTIGE_COINS
from ssalmeok.net.client import Client
from ssalmeok.net.social import Social, prestige_count, with_prestige
from ssalmeok.view import mypage as M
from ssalmeok.view.online import PRESTIGE_TIP, prestige_text, rank_cells, row_prestige

SHOTS = os.environ.get("SSALMEOK_SHOTS")
COINS = dict(PRESTIGE_COINS)


def exp_for(level):
    """그 레벨이 되는 경험치"""
    return LEVELS[level - 1]


# ---------- 글자 (Qt 없음) ----------
class TextTest(unittest.TestCase):
    def test_prestige_count(self):
        for value, want in ((3, 3), (0, 0), (10000, 10000), (10001, 0), (-1, 0), (2.0, 2), (2.5, 0), ("7", 7),
                            (" 7 ", 7), ("x", 0), ("-1", 0), ("٣", 0), (True, 0), (None, 0), ([3], 0)):
            self.assertEqual(prestige_count(value), want, repr(value))

    def test_with_prestige(self):
        self.assertEqual(with_prestige({"nickname": "a"}), {"nickname": "a", "prestige": 0})      # 예전 서버: 칸 없음
        self.assertEqual(with_prestige({"prestige": "4"})["prestige"], 4)
        self.assertIsNone(with_prestige(None))

    def test_prestige_text(self):
        self.assertEqual(prestige_text(3), "3회차")
        self.assertEqual(prestige_text(1234), "1,234회차")
        for n in (0, None, -2, "abc", 10001, True):
            self.assertEqual(prestige_text(n), "", repr(n))
        self.assertEqual(row_prestige({"prestige": 2}), "2회차")
        self.assertEqual(row_prestige({"nickname": "x"}), "")          # 예전 서버 줄
        self.assertEqual(row_prestige(None), "")
        self.assertTrue(PRESTIGE_TIP)

    def test_rank_cells_unchanged(self):
        """순위 줄 칸 글자는 예전 그대로 (웹 정답 파일과 같음), 회차는 따로"""
        self.assertEqual(rank_cells({"rank": 1, "nickname": "a", "level": 3, "total": 10, "animal_count": 2, "prestige": 5}),
                         ("1", "a", "Lv. 3", "10회", "동물 2"))

    def test_my_prestige(self):
        f = rich_farm()
        self.assertEqual(M.my_prestige(f), "")                          # 새 농장: 0회차는 보이지 않음
        f["prestige"] = {"n": 3, "last": {"season": 2, "level": 40, "coins": 910, "gems": 0}}
        self.assertEqual(M.my_prestige(f), "3회차")
        f["prestige"] = {"n": "3"}                                      # 농장 칸은 정리된 정수만 (이상하면 0)
        self.assertEqual(M.my_prestige(f), "")
        del f["prestige"]
        self.assertEqual(M.my_prestige(f), "")

    def test_next_reward_low(self):
        for exp in (0, exp_for(9)):
            text, tip = M.next_reward(exp)
            self.assertEqual(text, M.REWARD_LOW)
            self.assertEqual(text, "10레벨부터 다음 시즌 보상을 받아요")
            self.assertEqual(tip, M.REWARD_TIP)

    def test_next_reward(self):
        text, tip = M.next_reward(exp_for(10))
        self.assertEqual(text, f"다음 시즌이 시작되면 받는 보상: 코인 {COINS[10]:,}")
        self.assertIn("Lv 10 기준", tip)
        text, tip = M.next_reward(exp_for(419))                         # 10 단위로 내림: 410
        self.assertEqual(text, f"다음 시즌이 시작되면 받는 보상: 코인 {COINS[410]:,}")
        self.assertIn("Lv 410", tip)

    def test_next_reward_gems(self):
        with mock.patch("ssalmeok.core.prestige.PRESTIGE_GEMS_PER_100", 2):
            self.assertEqual(M.next_reward(exp_for(412))[0],
                             f"다음 시즌이 시작되면 받는 보상: 코인 {COINS[410]:,} · 보석 8")
            self.assertEqual(M.next_reward(exp_for(50))[0], f"다음 시즌이 시작되면 받는 보상: 코인 {COINS[50]:,}")


# ---------- 서버 줄 읽기 (가짜 서버) ----------
class NetTest(unittest.TestCase):
    def setUp(self):
        self.cloud = FakeCloud()
        self.addCleanup(self.cloud.close)
        self.cloud.add_user("u1", "나", save={"farm": {"prestige": {"n": 2}}})
        self.cloud.add_user("u2", "친구1", save={"farm": {"prestige": {"n": 5}}})
        auth = FakeAuth("u1", "acc-u1")
        self.social = Social(Client(self.cloud.srv.url, KEY, token=auth.access_token, sleep=lambda s: None), auth)

    def test_leaderboard(self):
        self.cloud.leaders = [{"rank": 1, "user_id": "u2", "nickname": "친구1", "level": 9, "total": 10, "prestige": 5},
                              {"rank": 2, "user_id": "u1", "nickname": "나", "level": 3, "total": 5, "prestige": "2"},
                              {"rank": 3, "user_id": "u3", "nickname": "옛날", "level": 1, "total": 1}]
        rows = self.social.leaderboard("all")
        self.assertEqual([r["prestige"] for r in rows], [5, 2, 0])      # 글자 숫자도 받고, 칸이 없으면 0

    def test_period_leaderboard(self):
        self.cloud.period_rows[("global", "day", 0)] = [
            {"rank": 1, "user_id": "u2", "nickname": "친구1", "presses": 30, "level": 9, "prestige": 5},
            {"rank": 2, "user_id": "u1", "nickname": "나", "presses": 20, "level": 3}]
        rows = self.social.period_leaderboard("all", "day")
        self.assertEqual([r["prestige"] for r in rows], [5, 0])
        self.assertEqual(rows[0]["presses"], 30)

    def test_friend_farm(self):
        self.cloud.farms["u2"] = {"user_id": "u2", "nickname": "친구1", "level": 12, "total": 100, "animals": []}
        self.assertEqual(self.social.friend_farm("u2")["prestige"], 5)  # 서버 기록의 prestige.n
        self.cloud.prestige_old = True                                  # 예전 서버: 칸 없음 -> 0
        self.assertEqual(self.social.friend_farm("u2")["prestige"], 0)


# ---------- 창 ----------
class WindowTest(OnlineUICase):
    def setUp(self):
        super().setUp()
        p = mock.patch("ssalmeok.ui.main.menu_panel.screen_area", return_value=None)
        p.start()
        self.addCleanup(p.stop)

    def shot(self, widget, name):
        APP.processEvents()
        if SHOTS:
            os.makedirs(SHOTS, exist_ok=True)
            widget.grab().save(os.path.join(SHOTS, f"{name}.png"))

    def prestige_farm(self, n=3, level=412):
        f = rich_farm()
        f["exp"] = exp_for(level)
        f["prestige"] = {"n": n, "last": {"season": 2, "level": 400, "coins": COINS[400], "gems": 0}}
        return f

    def test_mypage(self):
        self.write_save(1000, {}, self.prestige_farm())
        win = self.window()
        win.open_mypage()
        self.idle()
        w = win.mypage_win
        t = texts(w)
        self.assertIn("3회차", t)
        reward = f"다음 시즌이 시작되면 받는 보상: 코인 {COINS[410]:,}"
        self.assertIn(reward, t)
        self.shot(w, "192-mypage")
        # 키를 치면(money) 미리보기 글자만 고침 (창을 다시 만들지 않음)
        lbl = w.reward_lbl
        win.game.farm["exp"] = exp_for(503)
        w.on_changed(frozenset({"money"}))
        self.assertIs(w.reward_lbl, lbl)
        self.assertEqual(lbl.text(), f"다음 시즌이 시작되면 받는 보상: 코인 {COINS[500]:,}")

    def test_mypage_new_player(self):
        f = rich_farm()                                                 # 0회차, 1레벨
        self.write_save(0, {}, f)
        win = self.window()
        win.open_mypage()
        self.idle()
        t = texts(win.mypage_win)
        self.assertFalse(any(s.endswith("회차") for s in t))           # 0회차는 보이지 않음
        self.assertIn(M.REWARD_LOW, t)
        self.shot(win.mypage_win, "192-mypage-new")

    def login_window(self):
        self.cloud.add_user("u1", "쌀먹왕")
        self.write_save(1000, {}, self.prestige_farm())
        win = self.window()
        self.login_as("u1")
        self.idle()
        return win

    def test_friend_farm_card(self):
        self.cloud.add_user("u2", "친구1", save={"farm": {"prestige": {"n": 4}}})
        self.cloud.friend_rows = [{"id": 1, "user_id": "u2", "nickname": "친구1", "status": "accepted", "direction": "friend"}]
        self.cloud.farms["u2"] = {"user_id": "u2", "nickname": "친구1", "level": 12, "total": 12345, "animal_count": 1,
                                  "animals": ["cat"], "skin": "green"}
        win = self.login_window()
        win.open_mypage(3)
        self.idle()
        tab = win.mypage_win.friends_tab
        tab.show_farm("u2", "친구1")
        self.idle()
        self.assertIn("4회차", texts(win.mypage_win))
        self.shot(win.mypage_win, "192-friend-farm")
        self.cloud.prestige_old = True                                  # 예전 서버: 회차 없음
        tab.show_farm("u2", "친구1")
        self.idle()
        self.assertNotIn("4회차", texts(win.mypage_win))

    def test_rank_rows(self):
        self.cloud.leaders = [{"rank": 1, "user_id": "u2", "nickname": "고수", "level": 300, "total": 9_000_000,
                               "animal_count": 9, "prestige": 12},
                              {"rank": 2, "user_id": "u1", "nickname": "쌀먹왕", "level": 412, "total": 1000,
                               "animal_count": 7, "prestige": 0},
                              {"rank": 3, "user_id": "u3", "nickname": "옛날", "level": 1, "total": 1}]
        win = self.login_window()
        win.open_social()
        self.idle()
        t = texts(win.social_win)
        self.assertIn("12회차", t)
        self.assertEqual([s for s in t if s.endswith("회차")], ["12회차"])     # 0·칸 없음은 보이지 않음
        self.assertIn("쌀먹왕 (나)", t)
        self.shot(win.social_win, "192-ranking")
        self.cloud.period_rows[("global", "day", 0)] = [
            {"rank": 1, "user_id": "u2", "nickname": "고수", "presses": 300, "level": 300, "prestige": 12}]
        win.social_win.set_period("day")
        self.idle()
        self.assertIn("12회차", texts(win.social_win))


if __name__ == "__main__":
    unittest.main()
