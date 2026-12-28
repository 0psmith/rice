"""퀘스트 창(ui/windows/quests.py)과 대메뉴 빨간 점 테스트 (offscreen, 이슈 #160·#161).
줄 글자('로그인하기 (1/1)'·'보석 1개'), [수령] 켜짐/꺼짐, [모두 받기], 받은 뒤 '받음', 탭(일일 / 주간 준비 중 / 도전과제),
로그인하지 않았을 때의 [로그인], 대메뉴 버튼과 펼침 판 '도전과제' 칸의 빨간 점을 봅니다.
가짜 서버(online_fake.FakeCloud)와 임시 저장 폴더만 씁니다. SSALMEOK_SHOTS 에 폴더를 주면 창 그림(quest-daily, quest-achievements)을 저장합니다."""
import time
import unittest

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from test_online_ui import OnlineUICase, buttons, texts
from test_window import APP

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QPushButton  # noqa: E402

from ssalmeok.core.animals import ANIMALS  # noqa: E402
from ssalmeok.core.balance.quests import QUEST_KEY_BASE  # noqa: E402
from ssalmeok.ui.theme.consts import BASKET_FULL_RED  # noqa: E402
from ssalmeok.ui.widgets.count_badge import badge_text  # noqa: E402
from ssalmeok.ui.windows import quests as W  # noqa: E402
from ssalmeok.view import quests as V  # noqa: E402


def claim_buttons(win):
    """[수령] 버튼 {퀘스트 id: 버튼}"""
    return {b.property("quest_id"): b for b in win.findChildren(QPushButton)
            if b.text() == V.CLAIM and b.isVisibleTo(win)}


class QuestUITest(OnlineUICase):
    def wait(self, cond, timeout=10.0):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            APP.processEvents()
            if cond():
                return True
            time.sleep(0.005)
        return False

    def settle(self, q):
        self.assertTrue(self.wait(lambda: self.svc.jobs == 0 and not q.busy and not q.loading and not q._settling))
        self.idle()

    def logged_in_window(self, farm_edit=None):
        self.cloud.add_user("u1", "쌀먹왕")
        win = self.window()
        if farm_edit:
            farm_edit(win.ctl.game.farm)
        self.login_as("u1")
        q = win.ctl.quest
        self.assertTrue(self.wait(lambda: q.loaded()), "받은 기록을 받지 못함")
        self.settle(q)
        win.sync_quests()
        return win, q

    def open(self, win):
        win.open_quests()
        self.settle(win.ctl.quest)
        return win.quest_win

    def test_daily_rows_buttons_and_dot(self):
        win, q = self.logged_in_window()
        # 대메뉴 빨간 점: 로그인하기를 받을 수 있음
        self.assertEqual(win.topbar.buttons["menu"].badge, BASKET_FULL_RED)
        self.assertEqual(win.menu_panel.badges, {"achievements": BASKET_FULL_RED})
        win.toggle_menu()
        APP.processEvents()
        self.assertEqual(win.menu_panel.buttons["achievements"].badge, BASKET_FULL_RED)
        self.assertFalse(win.menu_panel.buttons["achievements"].dimmed)
        win.menu_panel.buttons["achievements"].click()               # 대메뉴 '도전과제' -> 퀘스트 창
        self.settle(q)
        qw = win.quest_win
        self.assertTrue(qw is not None and qw.isVisible())
        self.assertEqual(qw.tab, W.DAILY_TAB)
        t = texts(qw)
        for s in ("로그인하기 (1/1)", "뽑기 1회 하기 (0/1)", "타자치기 (1) (0/10,000)", "오락실 3회 완료 (0/3)", "보석 1개",
                  "보석 30개", V.CLAIM_ALL, V.DAILY_HINT):
            self.assertIn(s, t)
        btns = claim_buttons(qw)
        self.assertTrue(btns["login"].isEnabled())
        self.assertFalse(btns["gacha"].isEnabled())                 # 다 하지 않은 줄은 흐리게 막힘
        self.assertEqual(len(btns), 8)
        self.shot(qw, "quest-daily")
        gems = win.ctl.game.gems
        btns["login"].click()
        self.settle(q)
        self.assertEqual(win.ctl.game.gems, gems + 1)
        self.assertIn(QUEST_KEY_BASE + 1, win.ctl.game.farm["arcade"]["claimed"])
        t = texts(qw)
        self.assertIn(V.CLAIMED_TEXT, t)                            # 받은 줄은 '받음'
        self.assertIn(V.bonus_text(1), t)
        self.assertNotIn("login", claim_buttons(qw))
        self.assertFalse(buttons(qw, V.CLAIM_ALL)[0].isEnabled())   # 받을 것이 없으면 [모두 받기]는 그 자리에서 흐리게
        win.sync_quests()
        self.assertIsNone(win.topbar.buttons["menu"].badge)         # 받을 것이 없으면 점도 없음
        self.assertEqual(win.menu_panel.badges, {})
        qw.close()

    def badges(self, qw):
        return [b.text if b.isVisibleTo(qw) else "" for b in qw.badges]

    def test_tab_badges(self):
        """탭의 숫자 뱃지: 받을 수 있는 줄 수, 받으면 줄고 없으면 사라짐, 뱃지를 눌러도 탭이 바뀜 (이슈 #324)"""
        win, q = self.logged_in_window(lambda f: f["animals"].update({a["id"]: 1 for a in ANIMALS[:12]}))
        qw = self.open(win)
        APP.processEvents()
        daily, ach = (V.total_ready(rows) for rows in q.lines())
        self.assertEqual(daily, 1)
        self.assertGreater(ach, 0)
        self.assertEqual(self.badges(qw), ["1", "", str(ach)])
        self.shot(qw, "quest-badges")
        for btn, badge in zip(qw.tab_btns, qw.badges):              # 글자를 가리지 않고 버튼 안에 들어감
            if badge.isVisibleTo(qw):
                self.assertGreaterEqual(badge.x(), 12 + btn.fontMetrics().horizontalAdvance(btn.text()))
                self.assertLessEqual(badge.geometry().right(), btn.width())
        wide = qw.tab_btns[0].width()
        claim_buttons(qw)["login"].click()
        self.settle(q)
        APP.processEvents()
        self.assertEqual(self.badges(qw), ["", "", str(ach)])
        self.assertLess(qw.tab_btns[0].width(), wide)               # 원래 폭으로
        spot = qw.badges[2].geometry().center()
        QTest.mouseClick(qw.windowHandle(), Qt.LeftButton, pos=qw.tab_btns[2].mapTo(qw, spot))
        self.assertEqual(qw.tab, 2)
        buttons(qw, V.CLAIM_ALL)[0].click()
        self.settle(q)
        APP.processEvents()
        self.assertEqual(self.badges(qw), ["", "", ""])
        self.assertFalse(q.badge())                                 # 대메뉴 빨간 점과 같은 기준
        qw.close()

    def test_badge_rules(self):
        row = ("a", "제목", "보석 1개", V.READY)
        wait = row[:3] + (V.WAIT,)
        self.assertEqual(V.tab_counts([row, wait], [row, row]), (1, 0, 2))
        self.assertEqual(V.tab_counts([row], [row], helping=True), (0, 0, 0))       # 같이 치는 기기에서는 받을 수 없음
        self.assertEqual([badge_text(n) for n in (0, 7, 99, 100)], ["", "7", "99", "99+"])

    def test_rows_do_not_shift_while_claiming(self):
        """[수령]을 누르면 받는 중 → 받음으로 바뀌어도 [모두 받기]와 줄들의 자리가 그대로 (이슈 #200)"""
        win, q = self.logged_in_window()
        qw = self.open(win)
        APP.processEvents()

        def spots():
            APP.processEvents()
            ys = {qid: b.mapTo(qw, b.rect().topLeft()).y() for qid, b in claim_buttons(qw).items() if qid != "login"}
            (all_btn,) = buttons(qw, V.CLAIM_ALL)
            return all_btn.mapTo(qw, all_btn.rect().topLeft()).y(), ys

        before = spots()
        self.assertTrue(buttons(qw, V.CLAIM_ALL)[0].isEnabled())
        claim_buttons(qw)["login"].click()
        self.assertTrue(q.busy)
        self.assertIn(V.BUSY, texts(qw))
        self.assertFalse(buttons(qw, V.CLAIM_ALL)[0].isEnabled())      # 받는 중에는 그 자리에서 흐리게
        self.assertEqual(spots(), before)
        self.shot(qw, "quest-busy")
        self.settle(q)
        self.assertIn(V.bonus_text(1), texts(qw))
        self.assertNotIn(V.BUSY, texts(qw))
        self.assertEqual(spots(), before)
        self.shot(qw, "quest-claimed")
        qw.close()

    def test_achievements_tab(self):
        def give(farm):
            farm["animals"] = {f"a{i}": 1 for i in range(12)}
        win, q = self.logged_in_window(give)
        qw = self.open(win)
        qw.select_tab(W.WEEKLY_TAB)
        self.assertIn(V.WEEKLY_SOON, texts(qw))
        self.assertEqual(claim_buttons(qw), {})
        qw.select_tab(W.ACH_TAB)
        t = texts(qw)
        self.assertIn("동물 모으기(1) (12/10)", t)
        self.assertIn("보석 5개", t)
        self.assertIn(V.ACH_HINT, t)
        btns = claim_buttons(qw)
        self.assertTrue(btns["animals"].isEnabled())
        self.assertFalse(btns["keys"].isEnabled())
        self.shot(qw, "quest-achievements")
        gems = win.ctl.game.gems
        buttons(qw, V.CLAIM_ALL)[0].click()                         # 이 탭의 것만 (일일 로그인하기는 그대로)
        self.settle(q)
        self.assertEqual(win.ctl.game.gems, gems + 5)
        self.assertIn("동물 모으기(2) (12/20)", texts(qw))
        self.assertIn("login", q.ready()[0])
        qw.close()

    def test_not_logged_in(self):
        win = self.window()
        win.ctl.game.farm["quest"]["n"]["gacha"] = 1                 # 뽑기는 했지만 로그인하지 않음
        win.ctl.game.farm["quest"]["day"] = win.ctl.game.quest_today()
        qw = self.open(win)
        t = texts(qw)
        self.assertIn(V.LOGIN_HINT, t)
        self.assertIn("로그인하기 (0/1)", t)                        # 진행도는 보임
        self.assertIn("뽑기 1회 하기 (1/1)", t)
        self.assertEqual(claim_buttons(qw)["login"].isEnabled(), False)
        self.assertNotIn("gacha", claim_buttons(qw))                # 다 한 줄은 [수령] 대신 [로그인]
        self.assertEqual(len(buttons(qw, V.LOGIN_BUTTON)), 1)
        self.assertEqual(self.cloud.quest_calls, [])                # 로그인하지 않으면 서버에 묻지 않음
        win.sync_quests()
        self.assertIsNone(win.topbar.buttons["menu"].badge)
        self.assertEqual(self.badges(qw), ["", "", ""])
        buttons(qw, V.LOGIN_BUTTON)[0].click()
        APP.processEvents()
        self.assertTrue(win.account_win is not None and win.account_win.isVisible())     # 계정 창 (로그인)
        qw.close()

    def test_old_server_no_dot(self):
        self.cloud.drop_quests()
        win, _q = None, None
        self.cloud.add_user("u1", "쌀먹왕")
        win = self.window()
        self.login_as("u1")
        q = win.ctl.quest
        self.assertTrue(self.wait(lambda: q.missing))
        win.sync_quests()
        self.assertIsNone(win.topbar.buttons["menu"].badge)
        qw = self.open(win)
        self.assertIn(V.MISSING, texts(qw))
        self.assertFalse(any(b.isEnabled() for b in claim_buttons(qw).values()))
        qw.close()


if __name__ == "__main__":
    unittest.main()
