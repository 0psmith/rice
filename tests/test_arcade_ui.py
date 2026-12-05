"""오락실 창(ui/windows/arcade)과 단어 소나기 화면 테스트 (offscreen): 우클릭 메뉴, 목록(카드·오늘 받은 보석·순위 펼치기),
게임 화면(친 단어 맞히기, Space, 멈춤), 결과 화면(받은 보석), 창을 닫으면 판 버리기, 우편함 창과 새 우편 안내, 명예의 전당.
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

from PySide6.QtCore import QEvent, QPoint, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QLabel, QMessageBox, QPushButton  # noqa: E402

from ssalmeok.core.arcade import GAMES  # noqa: E402
from ssalmeok.net import config  # noqa: E402
from ssalmeok.ui.theme.consts import ARCADE_W  # noqa: E402
from ssalmeok.ui.windows.arcade.word_rain import MAX_DT, with_preedit  # noqa: E402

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
        self.assertFalse(sub["계정 (온라인 꺼짐)"].isEnabled())         # 온라인 기능이 없으면 계정·순위는 막힘


class ListTest(ArcadeUICase):
    def test_cards_and_today(self):
        win = self.window()
        aw = self.open(win)
        self.assertEqual(aw.page_name(), "list")
        self.assertEqual(len(aw.cards), len(GAMES))
        self.assertEqual(len(aw.cards), 1)
        t = texts(aw)
        self.assertIn("오늘 받은 보석 0 / 30", t)
        self.assertIn(GAMES[0]["name"], t)
        self.assertIn("이번 주 기록 없음", t)
        self.assertTrue(buttons(aw, "시작"))
        self.shot(aw, "list")

    def test_open_refreshes_config(self):
        win = self.window()
        with mock.patch.object(win.ctl.start_arcade(), "refresh") as refresh:
            win.open_arcade()
            refresh.assert_called_once()

    def test_today_follows_money(self):
        win = self.window()
        aw = self.open(win)
        win.ctl.arcade_reward(7)
        APP.processEvents()
        self.assertIn("오늘 받은 보석 7 / 30", texts(aw))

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
        self.assertEqual(len(gate), 1)                          # 받는 중이면 다시 묻지 않음
        real(*gate[0])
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
        win.ctl.arcade_reward(3)
        APP.processEvents()
        self.assertIn("오늘 받은 보석 3 / 30", texts(aw))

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
        self.assertIn("오늘 받은 보석 10 / 30", t)
        self.assertEqual(win.ctl.game.gems, gems + 10)
        self.assertTrue(buttons(aw, "다시"))
        self.shot(aw, "result")
        buttons(aw, "목록으로")[0].click()
        self.assertEqual(aw.page_name(), "list")
        self.assertIn("오늘 받은 보석 10 / 30", texts(aw))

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

    def test_logged_out(self):
        win = self.window()
        mw = self.open_mail(win)
        self.assertIn("로그인하면 우편함을 볼 수 있어요", texts(mw))

    def test_empty(self):
        win = self.logged_in()
        mw = self.open_mail(win)
        self.assertIn("아직 받은 우편이 없어요. 오락실 주간 순위 1~3등이면 월요일에 보상이 와요.", texts(mw))

    def test_helper_cannot_claim(self):
        self.mail()
        win = self.logged_in()
        self.svc.helping = True
        mw = self.open_mail(win)
        self.assertIn("같이 치는 기기에서는 받을 수 없어요. 주 기기에서 받아 주세요.", texts(mw))
        self.assertTrue(buttons(mw, "받기"))
        self.assertFalse(any(b.isEnabled() for b in buttons(mw, "받기")))


class FameTest(ArcadeUICase):
    """오락실 목록 맨 위 명예의 전당: 이번 주 1~3등(받을 사람), 지난 주 1~3등과 받은 보석, 정산까지 남은 시간"""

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
        aw = self.open(win)
        t = self.fame_texts(aw)
        self.assertIn("명예의 전당", t)
        self.assertIn("로그인하면 이번 주 1~3등과 지난 주 수상자를 볼 수 있어요", t)
        self.assertIn("보상 1등 50 · 2등 30 · 3등 15", t)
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
        aw = self.open(win)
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
        aw = self.open(win)
        self.idle()
        t = self.fame_texts(aw)
        self.assertIn("이번 주 기록이 아직 없어요", t)
        self.assertIn("지난 주 기록이 없어요", t)

    def test_countdown_and_reload_once_after_end(self):
        win = self.window()
        self.login_as("u1")
        aw = self.open(win)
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
    TEXT = "'단어 소나기' 주간 보상이 왔어요. 우클릭 → 우편함에서 받아요"

    def test_notice_in_arcade_window(self):
        win = self.window()
        aw = self.open(win)
        with mock.patch.object(QMessageBox, "exec") as box_exec, mock.patch.object(QMessageBox, "open") as box_open:
            win.ctl.arcade.mail_arrived.emit(self.TEXT)
            APP.processEvents()
            box_exec.assert_not_called()
            box_open.assert_not_called()
        self.assertIn(self.TEXT, texts(aw))
        self.assertIsNone(win.arcade_box)
        buttons(aw, "우편함 열기")[0].click()
        self.idle()
        self.assertTrue(win.mailbox_win.isVisible())

    def test_window_closed_shows_box(self):
        win = self.window()
        win.ctl.start_arcade().mail_arrived.emit(self.TEXT)
        APP.processEvents()
        box = win.arcade_box
        self.assertIsNotNone(box)
        self.assertTrue(box.isVisible())
        self.assertIn("우편함", box.text())
        box.close()

    def test_mailbox_open_no_box(self):
        win = self.window()
        win.open_mailbox()
        self.idle()
        win.ctl.arcade.mail_arrived.emit(self.TEXT)
        APP.processEvents()
        self.assertIsNone(win.arcade_box)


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
