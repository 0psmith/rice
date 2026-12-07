"""오락실 창(ui/windows/arcade)과 단어 소나기 화면 테스트 (offscreen): 우클릭 메뉴, 목록(카드·오늘 받은 보석·순위 펼치기),
탭(게임 / 명예의 전당), 게임 화면(친 단어 맞히기, Space, 멈춤), 결과 화면(받은 보석), 창을 닫으면 판 버리기, 우편함 창과 새 우편 안내, 명예의 전당.
가짜 서버(online_fake.FakeCloud)와 임시 저장 폴더만 씁니다. 한글 조합(IME)은 offscreen 에서 흉내 낼 수 없어서
영어 글자로 치고, 조합 중인 글자를 넣는 도우미(with_preedit)는 따로 확인합니다.
환경 변수 SSALMEOK_SHOTS 에 폴더를 주면 목록·게임·멈춤·결과·순위·우편함 화면 그림을 그 폴더에 저장합니다 (검토용, 예: .ai/arcade)."""
import os
import random
import time
import unittest
from unittest import mock

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from online_fake import FakeCloud
from test_online_service import FakeAsker
from test_window import APP, WindowCase

from PySide6.QtCore import QEvent, QPoint, QRectF, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtGui import QPixmap  # noqa: E402
from PySide6.QtWidgets import QLabel, QPushButton  # noqa: E402
from ssalmeok.ui.widgets.dialog import AppDialog  # noqa: E402

from ssalmeok.core.arcade import GAMES, kst_day  # noqa: E402
from ssalmeok.core.arcade.whack import GAME_SECONDS, MISS_PENALTY, Target  # noqa: E402
from ssalmeok.net import config  # noqa: E402
from ssalmeok.ui.theme.consts import ARCADE_TABS, ARCADE_W  # noqa: E402
from ssalmeok.paths import resource_path  # noqa: E402
from ssalmeok.ui.windows.arcade import whack as W  # noqa: E402
from ssalmeok.ui.windows.arcade.word_rain import MAX_DT, with_preedit  # noqa: E402
from ssalmeok.view.admin import arcade_name  # noqa: E402

SHOTS = os.environ.get("SSALMEOK_SHOTS")
if SHOTS:                                   # 그림으로 볼 때만: offscreen 에는 한글 글꼴이 없어 기본 글꼴(맑은 고딕)을 직접 등록
    from PySide6.QtGui import QFontDatabase
    for _name in ("malgun.ttf", "malgunbd.ttf"):
        _path = os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts", _name)
        if os.path.exists(_path):
            QFontDatabase.addApplicationFont(_path)

GAME = "word_rain"
WORDS = ["abc", "xyz", "kiwi"]
LOGIN = "로그인하면 주간 순위를 볼 수 있어요"


def texts(widget):
    """창 안에 보이는 글자와 버튼 글자"""
    return [w.text() for w in widget.findChildren(QLabel) + widget.findChildren(QPushButton)
            if w.isVisibleTo(widget) and w.text()]


def buttons(widget, text):
    return [b for b in widget.findChildren(QPushButton) if b.text() == text and b.isVisibleTo(widget)]


class ArcadeUICase(WindowCase):
    def setUp(self):
        super().setUp()
        self.cloud = FakeCloud()
        self.addCleanup(self.cloud.close)
        for p in (mock.patch.dict(os.environ, {config.URL_ENV: self.cloud.url, config.KEY_ENV: "sb_publishable_test"}),
                  mock.patch("ssalmeok.ui.main_window.MainWindow.start_pet_sync")):
            p.start()
            self.addCleanup(p.stop)

    def window(self):
        win = self.make_window()
        self.svc = win.online
        self.svc.asker = FakeAsker()
        self.svc.wait_idle(5)
        self.svc.ports = None
        win.show()
        APP.processEvents()
        return win

    def idle(self):
        self.assertTrue(self.svc.wait_idle(10))
        APP.processEvents()

    def login_as(self, uid, nick="쌀먹왕"):
        self.cloud.add_user(uid, nick)
        svc = self.svc
        svc.auth.refresh(f"ref-{uid}")
        svc._got_profile(svc.account.my_profile())
        self.idle()

    def open(self, win):
        win.open_arcade()
        self.idle()
        return win.arcade_win

    def open_hall(self, win):
        """오락실 창을 열어 명예의 전당 탭으로"""
        aw = self.open(win)
        aw.select_tab(ARCADE_TABS.index("명예의 전당"))
        self.idle()
        return aw

    def shot(self, widget, name):
        APP.processEvents()
        if SHOTS:
            os.makedirs(SHOTS, exist_ok=True)
            widget.grab().save(os.path.join(SHOTS, f"{name}.png"))

    def play(self, aw, words=WORDS, seed=1):
        aw.play(GAME, words=list(words), rng=random.Random(seed))
        APP.processEvents()
        return aw.view

    @staticmethod
    def run_until(view, cond, limit=3000):
        """게임 시간을 MAX_DT 씩 보내며 cond() 가 될 때까지"""
        for _ in range(limit):
            if cond():
                return True
            view.advance(MAX_DT)
        return cond()


class MenuTest(ArcadeUICase):
    def test_menu_has_arcade_logged_out(self):
        win = self.window()
        self.assertFalse(self.svc.logged_in)
        acts = {a.text(): a for a in win.build_menu().actions()[0].menu().actions()}     # 대메뉴 > 오락실
        self.assertIn("오락실", acts)
        acts["오락실"].trigger()
        self.idle()
        self.assertIsNotNone(win.arcade_win)
        self.assertTrue(win.arcade_win.isVisible())
        self.assertIn(win.arcade_win, win.popups())

    def test_menu_has_arcade_without_online(self):
        win = self.window()
        self.svc.enabled = False
        sub = {a.text(): a for a in win.build_menu().actions()[0].menu().actions()}     # 대메뉴
        self.assertTrue(sub["오락실"].isEnabled())
        self.assertTrue(sub["마이페이지"].isEnabled())                     # 마이페이지는 온라인 기능이 없어도 열림 (이슈 #156)
        self.assertFalse(sub["순위 (온라인 꺼짐)"].isEnabled())             # 순위는 막힘


class ListTest(ArcadeUICase):
    def test_cards_and_today(self):
        win = self.window()
        aw = self.open(win)
        self.assertEqual(aw.page_name(), "list")
        self.assertEqual(len(aw.cards), len(GAMES))
        self.assertEqual(len(aw.cards), 2)
        t = texts(aw)
        self.assertIn("오늘 보석 0 / 30", t)
        self.assertIn(GAMES[0]["name"], t)
        self.assertIn("이번 주 기록 없음", t)
        self.assertTrue(buttons(aw, "시작"))
        self.shot(aw, "list")

    def test_today_per_card(self):
        win = self.window()
        win.ctl.game.farm["arcade"] = {"day": kst_day(time.time()), "gems": 12, "claimed": [], "by_game": {"word_rain": 12}}
        aw = self.open(win)
        self.assertEqual(list(aw.today_lbls), [g["id"] for g in GAMES])
        lb = aw.today_lbls["word_rain"]
        self.assertEqual(lb.text(), "오늘 보석 12 / 30")
        self.assertTrue(aw.cards[0].isAncestorOf(lb))           # 목록 아래 한 줄이 아니라 카드 안
        self.assertEqual(texts(aw).count("오늘 보석 12 / 30"), 1)

    def test_open_refreshes_config(self):
        win = self.window()
        with mock.patch.object(win.ctl.start_arcade(), "refresh") as refresh:
            win.open_arcade()
            refresh.assert_called_once()

    def test_today_follows_money(self):
        win = self.window()
        aw = self.open(win)
        win.ctl.arcade_reward(7, "word_rain")
        APP.processEvents()
        self.assertIn("오늘 보석 7 / 30", texts(aw))

    def test_board_logged_out(self):
        win = self.window()
        aw = self.open(win)
        aw.toggle_board(GAME)
        self.idle()
        self.assertIn("로그인하면 주간 순위를 볼 수 있어요", texts(aw))
        aw.toggle_board(GAME)                                   # 다시 누르면 접힘
        self.assertNotIn("로그인하면 주간 순위를 볼 수 있어요", texts(aw))

    def test_board_click_on_card(self):
        win = self.window()
        aw = self.open(win)
        card = aw.cards[0]
        QTest.mouseClick(card, Qt.LeftButton, pos=QPoint(20, 20))     # 카드 왼쪽 (시작 버튼이 아닌 곳)
        self.idle()
        self.assertEqual(aw.expanded, GAME)
        self.assertEqual(aw.page_name(), "list")

    def test_board_loading_and_rows(self):
        win = self.window()
        self.login_as("u1")
        arc = win.ctl.start_arcade()
        gate = []
        real = arc.board

        def slow(gid, done):                                    # 답이 오기 전 '불러오는 중…'
            gate.append((gid, done))
        with mock.patch.object(arc, "board", slow):
            aw = self.open(win)                                 # 열 때 내 최고 점수를 보려고 순위를 받기 시작
            aw.toggle_board(GAME)
            APP.processEvents()
            self.assertIn("불러오는 중…", texts(aw))
        self.assertEqual([g for g, _ in gate].count(GAME), 1)   # 받는 중이면 다시 묻지 않음
        self.assertEqual(len(gate), len(GAMES))                 # 열 때 게임마다 한 번씩
        for args in gate:
            real(*args)
        self.idle()
        t = texts(aw)
        self.assertNotIn("불러오는 중…", t)
        self.assertIn("지난 주 기록이 없어요", t)

    def test_board_error_in_korean(self):
        win = self.window()
        self.login_as("u1")
        from ssalmeok.net.client import NetError
        with mock.patch.object(win.ctl.start_arcade(), "board",
                               lambda gid, done: done(None, NetError("서버에 연결하지 못했어요"))):
            aw = self.open(win)
            aw.toggle_board(GAME)
            APP.processEvents()
        t = texts(aw)
        self.assertTrue(any("서버에 연결하지 못했어요" in x for x in t), t)
        self.assertTrue(buttons(aw, "다시 불러오기"))
        buttons(aw, "다시 불러오기")[0].click()                  # 진짜 (가짜 서버) 로 다시
        self.idle()
        self.assertIn("지난 주 기록이 없어요", texts(aw))


class ReviewFixTest(ArcadeUICase):
    def test_click_survives_money(self):
        """[시작]을 누른 채 키 입력·클릭(money)이 와도 목록을 다시 만들지 않아 클릭을 잃지 않음"""
        win = self.window()
        aw = self.open(win)
        b = buttons(aw, "시작")[0]
        QTest.mousePress(b, Qt.LeftButton)
        win.ctl.click()                                         # 전역 폴러가 같은 클릭을 셈
        win.ctl.press(3)
        win.ctl.flush()
        APP.processEvents()
        self.assertIn(b, buttons(aw, "시작"))                   # 같은 버튼이 그대로
        QTest.mouseRelease(b, Qt.LeftButton)
        APP.processEvents()
        self.assertEqual(aw.page_name(), "game")

    def test_card_click_survives_money(self):
        win = self.window()
        aw = self.open(win)
        card = aw.cards[0]
        QTest.mousePress(card, Qt.LeftButton, pos=QPoint(20, 20))
        win.ctl.click()
        win.ctl.flush()
        APP.processEvents()
        self.assertIs(aw.cards[0], card)
        QTest.mouseRelease(card, Qt.LeftButton, pos=QPoint(20, 20))
        APP.processEvents()
        self.assertEqual(aw.expanded, GAME)

    def test_today_still_updates_without_rebuild(self):
        win = self.window()
        aw = self.open(win)
        before = aw.scroll.widget()
        win.ctl.press(5)
        win.ctl.flush()
        APP.processEvents()
        self.assertIs(aw.scroll.widget(), before)
        win.ctl.arcade_reward(3, "word_rain")
        APP.processEvents()
        self.assertIn("오늘 보석 3 / 30", texts(aw))

    def test_expanded_board_after_reopen_logged_out(self):
        win = self.window()
        aw = self.open(win)
        aw.toggle_board(GAME)
        self.assertIn(LOGIN, texts(aw))
        aw.close()
        APP.processEvents()
        self.open(win)
        t = texts(aw)
        self.assertIn(LOGIN, t)
        self.assertNotIn("불러오는 중…", t)

    def test_expanded_board_after_logout(self):
        win = self.window()
        self.login_as("u1", "타자왕")
        aw = self.open(win)
        aw.toggle_board(GAME)
        self.idle()
        self.assertIn("지난 주 기록이 없어요", texts(aw))
        self.svc.logout()
        self.idle()
        t = texts(aw)
        self.assertIn(LOGIN, t)
        self.assertNotIn("불러오는 중…", t)

    def test_expanded_board_reloads_after_game(self):
        """판이 끝나 순위를 버린 뒤 목록으로 돌아오면 펼친 순위를 다시 받음 (불러오는 중…에 멈추지 않음)"""
        win = self.window()
        self.login_as("u1", "타자왕")
        aw = self.open(win)
        aw.toggle_board(GAME)
        self.idle()
        view = self.play(aw)
        self.idle()
        self.cloud.time_shift += 60
        view.model.score = 300
        view.model.words, view.model.letters = 30, 100
        self.assertTrue(self.run_until(view, lambda: aw.page_name() == "result"))
        self.idle()
        buttons(aw, "목록으로")[0].click()
        self.idle()
        t = texts(aw)
        self.assertNotIn("불러오는 중…", t)
        self.assertIn("타자왕", t)

    def test_waiting_has_no_buttons_and_ignores_stale_result(self):
        win = self.window()
        aw = self.open(win)
        view = self.play(aw)
        with mock.patch.object(aw.arcade, "end"):               # 서버 답을 기다리는 중
            self.assertTrue(self.run_until(view, lambda: aw.page_name() == "result"))
        self.assertIn("결과를 확인하는 중…", texts(aw))
        self.assertFalse(buttons(aw, "다시"))
        self.assertFalse(buttons(aw, "목록으로"))
        stale = {"score": aw.last_score + 999, "gems": 4, "rank": None, "best": None, "mode": "local",
                 "capped": False, "min_seconds": 10, "seconds": 12.0}
        aw.arcade.finished.emit(stale)                          # 닫은 뒤 늦게 온 지난 판의 답
        APP.processEvents()
        self.assertIn("결과를 확인하는 중…", texts(aw))
        mine = dict(stale, score=aw.last_score, seconds=aw.last_seconds, gems=0)
        aw.arcade.finished.emit(mine)
        APP.processEvents()
        self.assertNotIn("결과를 확인하는 중…", texts(aw))
        self.assertTrue(buttons(aw, "다시"))


class GameTest(ArcadeUICase):
    def test_type_word_scores(self):
        win = self.window()
        aw = self.open(win)
        view = self.play(aw, words=["abc"])
        self.assertEqual(aw.page_name(), "game")
        self.assertTrue(self.run_until(view, lambda: view.model.drops))
        QTest.keyClicks(view.edit, "abc")
        QTest.keyClick(view.edit, Qt.Key_Return)
        self.assertGreater(view.model.score, 0)
        self.assertEqual(view.edit.text(), "")                  # 비교한 뒤 바로 지움
        self.assertIn(f"점수 {view.model.score:,}", texts(aw))

    def test_space_submits_and_wrong_clears(self):
        win = self.window()
        aw = self.open(win)
        view = self.play(aw, words=["abc"])
        self.assertTrue(self.run_until(view, lambda: view.model.drops))
        QTest.keyClicks(view.edit, "zzz")
        QTest.keyClick(view.edit, Qt.Key_Space)
        self.assertEqual(view.model.score, 0)                   # 틀림: 벌점 없이 지우기만
        self.assertEqual(view.edit.text(), "")
        QTest.keyClicks(view.edit, "abc")
        QTest.keyClick(view.edit, Qt.Key_Space)
        self.assertEqual(view.model.score, 30)
        self.assertEqual(view.edit.text(), "")

    def test_focus_loss_pauses(self):
        win = self.window()
        aw = self.open(win)
        view = self.play(aw)
        view.advance(0.05)
        with mock.patch.object(aw, "isActiveWindow", return_value=False):
            aw.changeEvent(QEvent(QEvent.ActivationChange))
        self.assertTrue(view.paused)
        self.assertFalse(view.timer.isActive())
        before = view.model.elapsed
        view.advance(MAX_DT)
        view.tick()
        self.assertEqual(view.model.elapsed, before)            # 멈춘 동안 시간이 가지 않음
        self.shot(aw, "pause")
        QTest.mouseClick(view.field, Qt.LeftButton)             # 누르면 계속
        self.assertFalse(view.paused)
        view.advance(MAX_DT)
        self.assertGreater(view.model.elapsed, before)

    def test_minimize_pauses_and_key_resumes(self):
        win = self.window()
        aw = self.open(win)
        view = self.play(aw)
        with mock.patch.object(aw, "isMinimized", return_value=True):
            aw.changeEvent(QEvent(QEvent.WindowStateChange))
        self.assertTrue(view.paused)
        QTest.keyClick(view.edit, Qt.Key_Return)                # Enter 는 이어 하기만
        self.assertFalse(view.paused)
        self.assertEqual(view.model.score, 0)

    def test_dt_clamped(self):
        win = self.window()
        aw = self.open(win)
        view = self.play(aw)
        view.advance(5.0)                                       # 오래 멈춘 프레임도 MAX_DT 만큼만
        self.assertAlmostEqual(view.model.elapsed, MAX_DT)

    def test_end_shows_gems(self):
        win = self.window()
        aw = self.open(win)
        gems = win.ctl.game.gems
        view = self.play(aw)
        self.shot_game(aw, view)
        view.model.score = 5000                                 # 앱 규칙(로그인 안 함): 5000 // 500 = 10개
        self.assertTrue(self.run_until(view, lambda: aw.page_name() == "result"))
        self.idle()
        self.assertGreaterEqual(view.model.elapsed, 10)
        t = texts(aw)
        self.assertIn("5,000점", t)
        self.assertIn("보석 10개를 받았어요", t)
        self.assertIn("로그인하면 주간 순위에 올라가요", t)
        self.assertIn("오늘 보석 10 / 30", t)
        self.assertEqual(win.ctl.game.gems, gems + 10)
        self.assertTrue(buttons(aw, "다시"))
        self.shot(aw, "result")
        buttons(aw, "목록으로")[0].click()
        self.assertEqual(aw.page_name(), "list")
        self.assertIn("오늘 보석 10 / 30", texts(aw))

    def shot_game(self, aw, view):
        self.run_until(view, lambda: len(view.model.drops) >= 4)
        view.model.drops[0].kind = "gold"
        view.model.drops[1].kind = "ice"
        QTest.keyClicks(view.edit, view.model.drops[2].word[:1])
        self.shot(aw, "game")
        view.edit.clear()

    def test_again_starts_new_game(self):
        win = self.window()
        aw = self.open(win)
        view = self.play(aw)
        self.run_until(view, lambda: aw.page_name() == "result")
        self.idle()
        buttons(aw, "다시")[0].click()
        self.assertEqual(aw.page_name(), "game")
        self.assertTrue(aw.view.running)
        self.assertEqual(aw.view.model.score, 0)

    def test_close_mid_game_cancels(self):
        win = self.window()
        aw = self.open(win)
        gems = win.ctl.game.gems
        view = self.play(aw)
        view.model.score = 5000
        view.advance(MAX_DT)
        arc = win.ctl.arcade
        self.assertIsNotNone(arc.run)
        with mock.patch.object(arc, "end") as end:
            aw.close()
            APP.processEvents()
            end.assert_not_called()
        self.assertIsNone(arc.run)
        self.assertFalse(view.running)
        self.assertEqual(win.ctl.game.gems, gems)
        win.open_arcade()
        self.assertEqual(aw.page_name(), "list")

    def test_logged_in_result_and_board(self):
        win = self.window()
        self.login_as("u1", "타자왕")
        aw = self.open(win)
        view = self.play(aw)
        self.idle()                                             # 서버에 판 시작을 알림
        self.cloud.time_shift += 60
        view.model.score = 300
        view.model.words, view.model.letters = 30, 100
        self.assertTrue(self.run_until(view, lambda: aw.page_name() == "result"))
        self.idle()
        t = texts(aw)
        self.assertIn("300점", t)
        self.assertTrue(any(x.startswith("이번 주 1등") for x in t), t)
        buttons(aw, "목록으로")[0].click()
        self.idle()
        self.assertIn("이번 주 최고 300점", texts(aw))
        aw.toggle_board(GAME)
        self.idle()
        t = texts(aw)
        self.assertIn("타자왕", t)
        self.shot(aw, "board")


class MailboxTest(ArcadeUICase):
    """우편함 창 (ui/windows/mailbox.py) 과 우클릭 메뉴 '우편함 (N)'"""

    def mail(self, rid=1, gems=50, rank=1, uid="u1"):
        self.cloud.arcade_mail.append({"id": rid, "user_id": uid, "game": GAME, "week": self.cloud.arcade_week(1),
                                       "gems": gems, "rank": rank, "claimed_at": None})

    def logged_in(self):
        win = self.window()
        self.login_as("u1")
        return win

    def open_mail(self, win):
        win.open_mailbox()
        self.idle()
        self.idle()
        return win.mailbox_win

    def test_menu_badge(self):
        win = self.window()
        self.assertFalse([a for a in win.build_menu().actions() if a.text().startswith("우편함")])   # 로그인 전에는 없음
        self.login_as("u1")
        self.mail()
        win.ctl.arcade.refresh()
        self.idle()
        texts_ = [a.text() for a in win.build_menu().actions()]
        self.assertIn("우편함 (1)", texts_)
        win.ctl.arcade.claim()
        self.idle()
        self.idle()
        self.assertIn("우편함", [a.text() for a in win.build_menu().actions()])

    def test_open_and_claim_all(self):
        self.mail(rid=1, rank=2, gems=30)
        win = self.logged_in()
        mw = self.open_mail(win)
        self.assertTrue(mw.isVisible())
        self.assertIn(mw, win.popups())
        t = texts(mw)
        self.assertIn("'단어 소나기' 2등", t)
        self.assertEqual(len(buttons(mw, "받기")), 1)
        self.shot(mw, "mailbox")
        gems = win.ctl.game.gems
        buttons(mw, "모두 받기")[0].click()
        self.idle()
        self.idle()
        self.assertEqual(win.ctl.game.gems, gems + 30)
        t = texts(mw)
        self.assertIn("지난 주 '단어 소나기' 2등! 보석 30개를 받았어요", t)
        self.assertTrue(any(x.startswith("받음") for x in t))
        self.assertEqual(buttons(mw, "받기") + buttons(mw, "모두 받기"), [])
        self.shot(mw, "mailbox_claimed")

    def test_claim_one_button(self):
        self.mail(rid=1)
        self.mail(rid=2, rank=3, gems=15)
        win = self.logged_in()
        mw = self.open_mail(win)
        self.assertEqual(len(buttons(mw, "받기")), 2)
        gems = win.ctl.game.gems
        buttons(mw, "받기")[0].click()                     # 최근 것(3등)이 위
        self.idle()
        self.idle()
        self.assertEqual(win.ctl.game.gems, gems + 15)
        self.assertEqual(len(buttons(mw, "받기")), 1)

    def test_claim_while_money_changes(self):
        """마우스를 누른 순간 클릭이 세어져 money 바뀜이 와도 [받기]가 됨 (누른 버튼을 새로 만들지 않음, 이슈 #98)"""
        self.cloud.add_ops_mail(["u1"], title="보상", gems=7)
        win = self.logged_in()
        mw = self.open_mail(win)
        btn = buttons(mw, "받기")[0]
        gems = win.ctl.game.gems
        pos = btn.rect().center()
        QTest.mousePress(btn, Qt.LeftButton, Qt.NoModifier, pos)
        win.ctl.game.farm["coins"] += 1                 # 누른 사이 코인이 바뀜 (전체 클릭 감지·작물 자람 등)
        win.ctl.emit({"money"})
        self.idle()
        self.assertIs(buttons(mw, "받기")[0], btn)       # 같은 버튼 그대로
        QTest.mouseRelease(btn, Qt.LeftButton, Qt.NoModifier, pos)
        self.idle()
        self.idle()
        self.assertEqual(win.ctl.game.gems, gems + 7)

    def test_logged_out(self):
        win = self.window()
        mw = self.open_mail(win)
        self.assertIn("로그인하면 우편함을 볼 수 있어요", texts(mw))

    def test_empty(self):
        win = self.logged_in()
        mw = self.open_mail(win)
        self.assertIn("아직 받은 우편이 없어요. 오락실 주간 순위 1~3등이면 월요일에 보상이 와요.", texts(mw))

    def test_helper_click_shows_take_over_box(self):
        """같이 치는 기기: [받기]·[모두 받기]는 눌리고, 누르면 [여기를 주 기기로] 상자 (받지는 않음, 이슈 #69)"""
        self.mail()
        self.cloud.add_ops_mail(["u1"], title="점검 보상", gems=30)
        win = self.logged_in()
        self.svc.helping = True
        self.svc.other_name = "폰"
        mw = self.open_mail(win)
        gems = win.ctl.game.gems
        self.assertEqual(len(buttons(mw, "받기")), 2)
        self.assertTrue(all(b.isEnabled() for b in buttons(mw, "받기") + buttons(mw, "모두 받기")))
        buttons(mw, "받기")[0].click()
        self.idle()
        buttons(mw, "모두 받기")[0].click()
        self.idle()
        self.assertEqual(len(self.svc.asker.blocked), 2)                  # 누를 때마다 안내 상자
        self.assertEqual(win.ctl.game.gems, gems)
        self.assertEqual(self.cloud.srv.find("POST", "/rest/v1/rpc/mail_claim"), [])
        self.assertEqual(self.cloud.srv.find("POST", "/rest/v1/rpc/arcade_claim"), [])

    def test_system_mail_sender(self):
        """서버가 보낸 환영 우편(이슈 #112)은 설명 맨 아래에 '보낸 이: SYSTEM', 관리자 우편에는 없음"""
        self.cloud.add_ops_mail(["u1"], title="점검 보상", gems=30)
        self.cloud.add_ops_mail(["u1"], title="달팽이 선물", body="쌀먹에 오신 것을 환영해요!\n새 기본 동물 달팽이를 한 마리 보내 드려요.",
                                items=[{"kind": "animal", "id": "snail", "n": 1}], system=True)
        win = self.logged_in()
        mw = self.open_mail(win)
        t = texts(mw)
        self.assertTrue(any(x.endswith("\n보낸 이: SYSTEM") for x in t), t)
        self.assertEqual(sum("보낸 이" in x for x in t), 1)
        self.shot(mw, "mailbox_system")

    def test_ops_and_arcade_together(self):
        """운영 우편과 오락실 주간 보상이 한 목록에 (최근 것이 위), 운영 우편은 제목·내용·보상·기한"""
        self.mail(rid=1, rank=2, gems=30)
        end = self.cloud.server_time() + 7 * 86400
        self.cloud.add_ops_mail(["u1"], title="점검 보상", body="서버 점검으로 불편을 드려 죄송해요.\n작은 선물을 보내요.",
                                gems=30, coins=1000, expires_at=end)
        self.cloud.add_ops_mail(["u1"], title="공지만", body="이번 주말 이벤트가 있어요.")
        self.cloud.ops_mail[1]["items"] = [{"kind": "animal", "id": "cat", "n": 2}, {"kind": "skin", "id": "green", "n": 1},
                                           {"kind": "basket", "id": "", "n": 1}]
        old = self.cloud.add_ops_mail(["u1"], title="지난 보상", gems=5, expires_at=self.cloud.server_time() + 3600)
        self.cloud.ops_mail[old]["created_at"] -= 10 * 86400                  # 오래된 우편
        self.cloud.ops_mail[old]["expires_at"] = self.cloud.server_time() - 60
        win = self.logged_in()
        mw = self.open_mail(win)
        t = texts(mw)
        for want in ("점검 보상", "공지만", "'단어 소나기' 2등", "지난 보상", "기한 지남"):
            self.assertIn(want, t)
        self.assertTrue(any("보석 30 · 코인 1,000 · " in x and "까지\n" in x for x in t), t)
        self.assertTrue(any(x.endswith("스킨: 기본 녹색 (이미 가짐) · 바구니 확장 +100칸") for x in t), t)
        self.assertEqual(len(buttons(mw, "받기")), 2)                       # 점검 보상, 주간 보상 (기한 지남은 버튼 없음)
        self.assertEqual(len(buttons(mw, "확인")), 1)                       # 글만 있는 우편
        order = [x for x in t if x in ("점검 보상", "공지만", "'단어 소나기' 2등", "지난 보상")]
        self.assertEqual(order, ["공지만", "점검 보상", "'단어 소나기' 2등", "지난 보상"])
        self.shot(mw, "mailbox_ops")
        gems, coins = win.ctl.game.gems, win.ctl.game.farm["coins"]
        buttons(mw, "모두 받기")[0].click()
        self.idle()
        self.idle()
        self.assertEqual(win.ctl.game.gems, gems + 60)
        self.assertEqual(win.ctl.game.farm["coins"], coins + 1000)
        t = texts(mw)
        self.assertTrue(any("'점검 보상' 우편을 받았어요: 보석 30 · 코인 1,000 · 동물: " in x for x in t), t)
        self.assertEqual(win.ctl.game.farm["animals"].get("cat"), 2)
        self.assertEqual(buttons(mw, "받기") + buttons(mw, "확인") + buttons(mw, "모두 받기"), [])
        self.assertIn("기한 지남", t)
        self.shot(mw, "mailbox_ops_claimed")


class TabTest(ArcadeUICase):
    """목록의 탭 둘: 게임(카드·순위 펼침) / 명예의 전당. 게임·결과 화면에서는 탭 줄이 숨고 돌아오면 떠나기 전 탭"""

    def test_names_and_default(self):
        win = self.window()
        aw = self.open(win)
        self.assertEqual(ARCADE_TABS, ["게임", "명예의 전당"])
        self.assertEqual([b.text() for b in aw.tab_btns], ARCADE_TABS)
        self.assertEqual(aw.tab, ARCADE_TABS.index("게임"))
        self.assertEqual([b.isChecked() for b in aw.tab_btns], [True, False])
        self.assertTrue(all(b.isVisibleTo(aw) for b in aw.tab_btns))

    def test_games_tab_has_cards_not_hall(self):
        win = self.window()
        aw = self.open(win)
        t = texts(aw)
        self.assertEqual(len(aw.cards), len(GAMES))
        self.assertIn("오늘 보석 0 / 30", t)
        self.assertIn(GAMES[0]["name"], t)
        self.assertIsNone(aw.fame_time)
        self.assertNotIn("로그인하면 이번 주 1~3등과 지난 주 수상자를 볼 수 있어요", t)
        self.assertFalse(any(x.startswith("정산까지") or x == "곧 정산돼요" for x in t))
        self.assertIn("친 단어와 누른 자리는 그 판 안에서만 쓰고, 어디에도 남기지 않아요.", t)
        self.shot(aw, "tab_games")

    def test_hall_tab_has_fame_not_cards(self):
        win = self.window()
        aw = self.open_hall(win)
        t = texts(aw)
        self.assertEqual([b.isChecked() for b in aw.tab_btns], [False, True])
        self.assertEqual(aw.cards, [])
        self.assertEqual(aw.today_lbls, {})
        self.assertIn("로그인하면 이번 주 1~3등과 지난 주 수상자를 볼 수 있어요", t)
        self.assertIn("보석은 게임마다 하루 30개까지 · 주간 1~3등 보상(50·30·15)도 게임마다 따로예요", t)
        self.assertEqual(buttons(aw, "시작"), [])
        self.assertNotIn("오늘 보석 0 / 30", t)
        self.shot(aw, "tab_hall")

    def test_switch_back_and_forth(self):
        win = self.window()
        aw = self.open(win)
        aw.tab_btns[1].click()
        APP.processEvents()
        self.assertEqual(aw.tab, 1)
        self.assertEqual(aw.cards, [])
        aw.tab_btns[0].click()
        APP.processEvents()
        self.assertEqual(aw.tab, 0)
        self.assertEqual(len(aw.cards), len(GAMES))

    def test_tabs_hidden_during_game_and_result_and_tab_kept(self):
        win = self.window()
        aw = self.open_hall(win)
        aw.select_tab(ARCADE_TABS.index("게임"))
        view = self.play(aw)
        self.assertEqual(aw.page_name(), "game")
        self.assertFalse(aw.tabs_bar.isVisibleTo(aw))
        self.assertTrue(self.run_until(view, lambda: aw.page_name() == "result"))
        self.idle()
        self.assertFalse(aw.tabs_bar.isVisibleTo(aw))
        aw.show_list()
        self.assertTrue(aw.tabs_bar.isVisibleTo(aw))
        self.assertEqual(aw.tab, ARCADE_TABS.index("게임"))
        self.assertEqual(len(aw.cards), len(GAMES))

    def test_hall_tab_kept_after_game_page(self):
        win = self.window()
        aw = self.open_hall(win)
        aw.stack.setCurrentWidget(aw.result_page)                     # 결과 화면에 갔다 옴 (탭은 그대로 기억)
        self.assertFalse(aw.tabs_bar.isVisibleTo(aw))
        aw.show_list()
        self.assertEqual(aw.tab, ARCADE_TABS.index("명예의 전당"))
        self.assertTrue(aw.tab_btns[1].isChecked())
        self.assertIn("로그인하면 이번 주 1~3등과 지난 주 수상자를 볼 수 있어요", texts(aw))

    def test_reopen_returns_to_games_tab(self):
        win = self.window()
        aw = self.open_hall(win)
        aw.close()
        APP.processEvents()
        aw = self.open(win)
        self.assertEqual(aw.tab, ARCADE_TABS.index("게임"))
        self.assertEqual([b.isChecked() for b in aw.tab_btns], [True, False])
        self.assertEqual(len(aw.cards), len(GAMES))

    def test_expanded_board_survives_tab_switch(self):
        win = self.window()
        self.login_as("u1")
        aw = self.open(win)
        aw.toggle_board(GAME)
        self.idle()
        aw.select_tab(1)
        aw.select_tab(0)
        self.idle()
        self.assertEqual(aw.expanded, GAME)
        self.assertIn("이번 주 순위", texts(aw))

    def test_mail_notice_on_both_tabs(self):
        win = self.window()
        self.login_as("u1")
        aw = self.open(win)
        for tab in (0, 1):
            aw.select_tab(tab)
            aw.clear_notice()
            win.ctl.arcade.mail_arrived.emit("주간 보상이 왔어요")
            APP.processEvents()
            self.assertIn("주간 보상이 왔어요", texts(aw))
            self.assertTrue(buttons(aw, "우편함 열기"))
        aw.select_tab(0)                            # 탭을 옮겨도 안내는 남음
        self.assertTrue(buttons(aw, "우편함 열기"))

    def test_key_presses_do_not_rebuild_hall(self):
        win = self.window()
        aw = self.open_hall(win)
        before = aw.scroll.widget()
        win.ctl.changed.emit(frozenset({"money"}))
        APP.processEvents()
        self.assertIs(aw.scroll.widget(), before)

    def test_countdown_reload_on_games_tab(self):
        """정산 시각이 지나면 게임 탭에서도 순위를 다시 받음 (명예의 전당 글자가 없어도)"""
        win = self.window()
        self.login_as("u1")
        aw = self.open(win)
        self.idle()
        ends = aw.fame_ends()
        n = len(self.cloud.srv.find("POST", "/rest/v1/rpc/arcade_board"))
        aw.now = lambda: ends + 1
        aw.tick_fame()
        self.idle()
        self.assertGreater(len(self.cloud.srv.find("POST", "/rest/v1/rpc/arcade_board")), n)


class FameTest(ArcadeUICase):
    """오락실 명예의 전당 탭: 이번 주 1~3등(받을 사람), 지난 주 1~3등과 받은 보석, 정산까지 남은 시간"""

    def add_run(self, uid, score, back=0):
        rid = len(self.cloud.arcade_runs) + 1
        now = self.cloud.server_time() - back * 7 * 86400
        self.cloud.arcade_runs[rid] = {"id": rid, "user_id": uid, "game": GAME, "started_at": now - 60, "ended_at": now,
                                       "seconds": 60.0, "score": score, "counts": None, "gems": 0,
                                       "week": self.cloud.arcade_week(back), "status": "done", "reason": None}

    def fame_texts(self, aw):
        return texts(aw.fame_box)

    def test_logged_out(self):
        win = self.window()
        aw = self.open_hall(win)
        t = self.fame_texts(aw)
        self.assertIn("명예의 전당", t)
        self.assertIn("로그인하면 이번 주 1~3등과 지난 주 수상자를 볼 수 있어요", t)
        self.assertIn("보석은 게임마다 하루 30개까지 · 주간 1~3등 보상(50·30·15)도 게임마다 따로예요", t)
        self.assertTrue(any(x.startswith("정산까지") or x == "곧 정산돼요" for x in t))

    def test_this_week_and_last_week(self):
        win = self.window()
        self.login_as("u1")
        for uid, nick in (("b", "타자왕"), ("c", "느림보"), ("d", "넷째")):
            self.cloud.add_user(uid, nick)
        self.add_run("b", 700, back=1)
        self.add_run("c", 600, back=1)
        for uid, score in (("u1", 500), ("b", 900), ("c", 300), ("d", 100)):
            self.add_run(uid, score)
        aw = self.open_hall(win)
        self.idle()
        t = self.fame_texts(aw)
        for want in ("단어 소나기", "이번 주", "지난 주", "타자왕", "900점", "쌀먹왕", "500점", "느림보", "300점",
                     "700점", "보석 50", "600점", "보석 30"):
            self.assertIn(want, t)
        self.assertNotIn("넷째", t)                                   # 4등은 명예의 전당에 없음
        mine = [w for w in aw.fame_box.findChildren(QLabel) if w.text() == "쌀먹왕"]
        self.assertEqual([w.objectName() for w in mine], ["lhot"])     # 내 줄 강조
        self.shot(aw, "fame")

    def test_no_records(self):
        win = self.window()
        self.login_as("u1")
        aw = self.open_hall(win)
        self.idle()
        t = self.fame_texts(aw)
        self.assertIn("이번 주 기록이 아직 없어요", t)
        self.assertIn("지난 주 기록이 없어요", t)

    def test_countdown_and_reload_once_after_end(self):
        win = self.window()
        self.login_as("u1")
        aw = self.open_hall(win)
        self.idle()
        ends = aw.fame_ends()
        aw.now = lambda: ends - (5 * 3600 + 12 * 60 + 30)
        aw.tick_fame()
        self.assertEqual(aw.fame_time.text(), "정산까지 5시간 12분")
        n = len(self.cloud.srv.find("POST", "/rest/v1/rpc/arcade_board"))
        aw.now = lambda: ends + 1
        aw.tick_fame()
        self.idle()
        self.assertEqual(aw.fame_time.text(), "곧 정산돼요")
        self.assertGreater(len(self.cloud.srv.find("POST", "/rest/v1/rpc/arcade_board")), n)   # 주가 끝나면 다시 받음
        n = len(self.cloud.srv.find("POST", "/rest/v1/rpc/arcade_board"))
        aw.tick_fame()
        self.idle()
        self.assertEqual(len(self.cloud.srv.find("POST", "/rest/v1/rpc/arcade_board")), n)     # 한 번만


class MailNoticeTest(ArcadeUICase):
    """새 우편 안내: 오락실·우편함 창이 보이면 그 창이, 아니면 기본 화면 우편함 버튼 말풍선 (안내 상자 없음, 이슈 #101.
    말풍선 자체는 tests/test_mail_button.py)"""
    TEXT = "'단어 소나기' 주간 보상이 왔어요"

    def test_notice_in_arcade_window(self):
        win = self.window()
        self.login_as("u1")
        aw = self.open(win)
        with mock.patch.object(AppDialog, "exec") as box_exec, mock.patch.object(AppDialog, "show") as box_open:
            win.ctl.arcade.mail_arrived.emit(self.TEXT)
            APP.processEvents()
            box_exec.assert_not_called()
            box_open.assert_not_called()
        self.assertIn(self.TEXT, texts(aw))
        self.assertFalse(win.mail_fx.bubble.isVisible())
        buttons(aw, "우편함 열기")[0].click()
        self.idle()
        self.assertTrue(win.mailbox_win.isVisible())

    def test_window_closed_no_box(self):
        """창이 닫혀 있어도 안내 상자는 띄우지 않음 (로그인 전이면 버튼이 없어 말풍선도 없음)"""
        win = self.window()
        win.ctl.start_arcade().mail_arrived.emit(self.TEXT)
        APP.processEvents()
        self.assertFalse(hasattr(win, "arcade_box"))
        self.assertEqual([w for w in APP.topLevelWidgets() if isinstance(w, AppDialog) and w.isVisible()], [])
        self.assertFalse(win.mail_fx.bubble.isVisible())

    def test_mailbox_open_no_bubble(self):
        win = self.window()
        self.login_as("u1")
        win.open_mailbox()
        self.idle()
        win.ctl.arcade.mail_arrived.emit(self.TEXT)
        APP.processEvents()
        self.assertFalse(win.mail_fx.bubble.isVisible())


class WhackTest(ArcadeUICase):
    """두더지 잡기 화면: 마당 클릭(더블클릭 포함)이 규칙으로 가는지, 멈춤, 끝, 창 닫기"""

    def play_whack(self, aw, seed=1):
        aw.play("whack", rng=random.Random(seed))
        APP.processEvents()
        return aw.view

    @staticmethod
    def put(view, hole, kind="mole", age=0.5):
        """구멍에 다 올라온 대상을 직접 넣음 (난수 없이)"""
        t = Target(hole, kind, 1.2, age=age, hp=2 if kind == "helmet" else 1)
        view.model.targets.append(t)
        return t

    def test_sheets_match_files(self):
        for name, (w, h, n) in W.SHEETS.items():
            pm = QPixmap(resource_path(f"arcade/whack/{name}.png"))
            self.assertFalse(pm.isNull(), name)
            self.assertEqual((pm.width(), pm.height()), (w * n, h), name)

    def test_whack_listed(self):
        win = self.window()
        aw = self.open(win)
        self.assertEqual([g["id"] for g in GAMES], ["word_rain", "whack"])
        card = aw.cards[1]
        names = [lb.text() for lb in card.findChildren(QLabel)]
        self.assertIn("두더지 잡기", names)
        lb = aw.today_lbls["whack"]
        self.assertEqual(lb.text(), "오늘 보석 0 / 30")
        self.assertTrue(card.isAncestorOf(lb))
        self.shot(aw, "whack_list")

    def test_page_size_stable(self):
        """목록 <-> 두더지 잡기 화면을 바꿔도 창 크기가 그대로"""
        win = self.window()
        aw = self.open(win)
        size = aw.size()
        view = self.play_whack(aw)
        self.assertIsInstance(view, W.WhackView)
        self.assertEqual(aw.page_name(), "game")
        self.assertEqual(aw.size(), size)
        aw.show_list()
        APP.processEvents()
        self.assertEqual(aw.size(), size)

    def test_hit_by_click(self):
        win = self.window()
        aw = self.open(win)
        view = self.play_whack(aw)
        self.put(view, 4)
        QTest.mouseClick(view.field, Qt.LeftButton, pos=view.field.hole_center(4))
        self.assertEqual(view.model.hits, 1)
        self.assertEqual(view.model.taps, 1)
        self.assertGreater(view.model.score, 0)
        self.assertIn(f"점수 {view.model.score:,}", texts(aw))
        self.assertTrue(view.fx)                                # +점수 효과

    def test_double_click_counts_as_tap(self):
        win = self.window()
        aw = self.open(win)
        view = self.play_whack(aw)
        pos = view.field.hole_center(0)
        QTest.mouseDClick(view.field, Qt.LeftButton, pos=pos)  # 이 Qt 의 QTest 는 더블클릭 이벤트 하나만 보냄
        self.assertEqual(view.model.taps, 1)                    # 더블클릭 이벤트 하나 = 한 번 (두 번 세지 않음)
        QTest.mouseClick(view.field, Qt.LeftButton, pos=pos)    # 진짜 빠른 두 번 클릭: 누름·뗌 다음에 더블클릭·뗌
        QTest.mouseDClick(view.field, Qt.LeftButton, pos=pos)
        self.assertEqual(view.model.taps, 3)                    # 누름 + 더블클릭 = 2 (빠른 두 번째 클릭을 잃지 않음)

    def test_empty_click_is_miss(self):
        win = self.window()
        aw = self.open(win)
        view = self.play_whack(aw)
        QTest.mouseClick(view.field, Qt.LeftButton, pos=view.field.hole_center(8))
        self.assertEqual(view.model.taps, 1)
        self.assertEqual(view.model.hits, 0)
        self.assertAlmostEqual(view.model.time_left, GAME_SECONDS - MISS_PENALTY)
        self.assertGreater(view.bar.flash_left, 0)              # 시간 막대가 빨갛게

    def test_click_while_paused_resumes_only(self):
        win = self.window()
        aw = self.open(win)
        view = self.play_whack(aw)
        self.put(view, 4)
        view.pause()
        self.assertTrue(view.paused)
        self.assertIsNone(view.field.hole_at(view.field.hole_center(4)))     # 멈춘 동안은 가린 대상을 칠 수 없음
        QTest.mouseClick(view.field, Qt.LeftButton, pos=view.field.hole_center(4))
        self.assertFalse(view.paused)
        self.assertEqual(view.model.taps, 0)
        self.assertEqual(view.model.time_left, GAME_SECONDS)

    def test_focus_loss_pauses(self):
        win = self.window()
        aw = self.open(win)
        view = self.play_whack(aw)
        view.advance(0.05)
        with mock.patch.object(aw, "isActiveWindow", return_value=False):
            aw.changeEvent(QEvent(QEvent.ActivationChange))
        self.assertTrue(view.paused)
        before = view.model.elapsed
        view.advance(MAX_DT)
        self.assertEqual(view.model.elapsed, before)
        self.shot(aw, "whack_pause")

    def test_escape_pauses(self):
        win = self.window()
        aw = self.open(win)
        view = self.play_whack(aw)
        QTest.keyClick(view.field, Qt.Key_Escape)               # 마당에서 Esc: 창을 닫지 않고 멈춤
        self.assertTrue(view.paused)
        self.assertTrue(aw.isVisible())

    def test_dt_clamped(self):
        win = self.window()
        aw = self.open(win)
        view = self.play_whack(aw)
        view.advance(5.0)
        self.assertAlmostEqual(view.model.elapsed, W.MAX_DT)

    def test_hole_at_is_whole_column(self):
        """맞을 수 있는 동안은 그 구멍 칸 전체(다 올라온 머리 높이 ~ 구멍 바닥)가 판정 범위. 덜 올라왔어도 구멍 아래를 눌러 맞힘 (이슈 #68)"""
        win = self.window()
        aw = self.open(win)
        view = self.play_whack(aw)
        f = view.field
        hole = f.hole_rect(4)
        x = hole.center().x()
        t = self.put(view, 4, age=0.5)                                      # 다 올라옴
        head = f.lip_y(4) - W.SPRITE
        self.assertEqual(f.hole_at(QPoint(x, head + 2)), 4)                 # 다 올라온 머리
        self.assertEqual(f.hole_at(QPoint(x, hole.bottom())), 4)            # 구멍 바닥
        self.assertIsNone(f.hole_at(QPoint(x, head - W.HIT_PAD - 2)))       # 머리 위 여유 밖
        self.assertIsNone(f.hole_at(QPoint(hole.left() + 2, hole.center().y())))   # 그림 너비 밖
        t.age = 0.03                                                        # 막 올라오는 중: 머리가 아직 낮아도
        self.assertEqual(f.hole_at(QPoint(x, head + 2)), 4)                 # 높은 자리
        self.assertEqual(f.hole_at(QPoint(x, hole.bottom() - 4)), 4)        # 낮은 자리(구멍 안) 모두 맞음
        self.assertIsNone(f.hole_at(f.hole_center(3)))                      # 빈 이웃 구멍은 헛방
        self.assertIsNone(f.hole_at(f.hole_center(1)))
        self.assertIsNone(f.hole_at(f.hole_center(7)))
        t.hit_at = t.age                                                    # 맞은 대상은 칠 수 없음
        self.assertIsNone(f.hole_at(f.hole_center(4)))

    def test_hit_columns_do_not_overlap(self):
        """구멍마다의 판정 기둥은 서로 겹치지 않고 마당 안에 들어감"""
        win = self.window()
        aw = self.open(win)
        view = self.play_whack(aw)
        f = view.field
        rects = [f.hit_rect(i) for i in range(9)]
        for i, a in enumerate(rects):
            self.assertTrue(QRectF(0, 0, W.ARCADE_W, W.FIELD_H).contains(a), i)
            for j in range(i + 1, 9):
                self.assertTrue(a.intersected(rects[j]).isEmpty(), (i, j))
        for i in range(9):                                                  # 대상 하나씩: 자기 기둥 밖(이웃 기둥)은 헛방
            self.put(view, i, age=0.5)
        for i in range(9):
            self.assertEqual(f.hole_at(rects[i].center().toPoint()), i)

    def test_sprite_frames(self):
        t = Target(0, "mole", 1.2, age=0.1)
        self.assertEqual(W.sprite_of(t), ("mole", 0))
        t.age = 0.5
        self.assertEqual(W.sprite_of(t), ("mole", 1))                       # 0.4초마다 0·1
        t.hit_at = 0.5
        self.assertEqual(W.sprite_of(t), ("mole", 2))
        self.assertEqual(W.sprite_of(Target(0, "gold", 0.7, age=0.1)), ("mole_gold", 0))
        self.assertEqual(W.sprite_of(Target(0, "chick", 1.2, age=0.1, hit_at=0.1)), ("chick", 2))
        h = Target(0, "helmet", 1.2, age=0.3, hp=2)
        self.assertEqual(W.sprite_of(h), ("mole_helmet", 0))
        h.hp, h.bare = 1, True
        self.assertEqual(W.sprite_of(h, bare_at=0.3), ("mole_helmet", 2))   # 헬멧이 튕겨 나가는 0.2초
        h.age = 0.6
        self.assertEqual(W.sprite_of(h, bare_at=0.3), ("mole", 1))
        h.hit_at = 0.6
        self.assertEqual(W.sprite_of(h, bare_at=0.5), ("mole", 2))

    def test_helmet_then_hit(self):
        win = self.window()
        aw = self.open(win)
        view = self.play_whack(aw)
        self.put(view, 2, kind="helmet")
        pos = view.field.hole_center(2)
        QTest.mouseClick(view.field, Qt.LeftButton, pos=pos)
        self.assertEqual((view.model.hits, view.model.score), (0, 0))
        QTest.mouseClick(view.field, Qt.LeftButton, pos=pos)
        self.assertEqual(view.model.hits, 1)

    def test_chick_flashes(self):
        win = self.window()
        aw = self.open(win)
        view = self.play_whack(aw)
        self.put(view, 6, kind="chick")
        QTest.mouseClick(view.field, Qt.LeftButton, pos=view.field.hole_center(6))
        self.assertAlmostEqual(view.model.time_left, GAME_SECONDS - 3.0)
        self.assertGreater(view.red_left, 0)
        self.assertTrue(any(f[0] == "text" and f[3] == "-3초" for f in view.fx), view.fx)

    def test_labels(self):
        win = self.window()
        aw = self.open(win)
        view = self.play_whack(aw)
        self.assertIn("콤보 -", texts(aw))
        self.assertIn("단계 1", texts(aw))
        self.assertIn("60초", texts(aw))
        view.model.combo = 3
        view.update_labels()
        self.assertIn("콤보 3", texts(aw))
        self.assertEqual(view.combo_lbl.objectName(), "ltext")
        view.model.combo = 7
        view.model.time_left = 37.2
        view.update_labels()
        self.assertIn("콤보 7 (×2)", texts(aw))
        self.assertEqual(view.combo_lbl.objectName(), "lgold")          # 배수가 붙으면 금색
        self.assertIn("38초", texts(aw))
        self.assertEqual([W.combo_text(n) for n in (0, 1, 2, 4, 5, 9, 10, 99)],
                         ["콤보 -", "콤보 -", "콤보 2", "콤보 4", "콤보 5 (×2)", "콤보 9 (×2)", "콤보 10 (×3)", "콤보 99 (×3)"])

    def test_run_ends_and_reports(self):
        win = self.window()
        aw = self.open(win)
        view = self.play_whack(aw)
        self.shot_game(aw, view)
        got = []
        view.ended.connect(lambda *a: got.append(a))
        with mock.patch.object(aw.arcade, "end") as end:
            self.assertTrue(self.run_until(view, lambda: aw.page_name() == "result", limit=1000))
            APP.processEvents()
            self.assertEqual(len(got), 1)
            end.assert_called_once()
            game, score, counts, seconds = end.call_args.args
        self.assertEqual(game, "whack")
        self.assertEqual(set(counts), {"hits", "taps", "stage"})
        self.assertAlmostEqual(seconds, GAME_SECONDS)
        self.assertFalse(view.running)

    def test_result_shows_gems(self):
        win = self.window()
        aw = self.open(win)
        gems = win.ctl.game.gems
        view = self.play_whack(aw)
        view.model.score = 1500                                 # 앱 규칙(로그인 안 함): 1500 // 500 = 3개
        self.assertTrue(self.run_until(view, lambda: aw.page_name() == "result", limit=1000))
        self.idle()
        t = texts(aw)
        self.assertIn("두더지 잡기", t)
        self.assertIn("1,500점", t)
        self.assertEqual(win.ctl.game.gems, gems + 3)
        self.assertIn("오늘 보석 3 / 30", t)
        self.shot(aw, "whack_result")
        buttons(aw, "다시")[0].click()
        self.assertEqual(aw.page_name(), "game")
        self.assertIs(aw.view, view)
        self.assertEqual(view.model.score, 0)

    def test_close_mid_run_cancels(self):
        win = self.window()
        aw = self.open(win)
        gems = win.ctl.game.gems
        view = self.play_whack(aw)
        view.model.score = 5000
        view.advance(MAX_DT)
        arc = win.ctl.arcade
        self.assertIsNotNone(arc.run)
        with mock.patch.object(arc, "end") as end:
            aw.close()
            APP.processEvents()
            end.assert_not_called()
        self.assertIsNone(arc.run)
        self.assertFalse(view.running)
        self.assertEqual(win.ctl.game.gems, gems)
        win.open_arcade()
        self.assertEqual(aw.page_name(), "list")

    def test_switch_games(self):
        """단어 소나기 -> 두더지 잡기: 화면을 게임마다 따로 만들고 고른 것만 보임"""
        win = self.window()
        aw = self.open(win)
        rain = self.play(aw)
        aw.show_list()
        view = self.play_whack(aw)
        self.assertIsNot(view, rain)
        self.assertFalse(rain.running)
        self.assertFalse(rain.isVisibleTo(aw))
        self.assertTrue(view.isVisibleTo(aw))

    def test_admin_name(self):
        self.assertEqual(arcade_name("whack.max_cps"), "두더지 잡기 초당 최대 클릭")

    def shot_game(self, aw, view):
        """게임 중 그림: 대상 여럿(두더지·황금·헬멧·병아리, 맞은 것 하나)과 +점수 효과"""
        for hole, kind in ((0, "mole"), (2, "gold"), (4, "helmet"), (6, "chick"), (8, "mole")):
            self.put(view, hole, kind)
        view.model.targets[-1].age = 0.06                       # 올라오는 중
        QTest.mouseClick(view.field, Qt.LeftButton, pos=view.field.hole_center(0))
        view.advance(0.05)
        self.shot(aw, "whack_game")


class PreeditTest(unittest.TestCase):
    def test_with_preedit(self):
        self.assertEqual(with_preedit("모내", 2, "기"), "모내기")
        self.assertEqual(with_preedit("", 0, "벼"), "벼")
        self.assertEqual(with_preedit("abc", 1, "X"), "aXbc")
        self.assertEqual(with_preedit("abc", 99, "X"), "abcX")
        self.assertEqual(with_preedit("abc", 3, ""), "abc")

    def test_width_constant(self):
        self.assertEqual(ARCADE_W, 480)


if __name__ == "__main__":
    unittest.main()
