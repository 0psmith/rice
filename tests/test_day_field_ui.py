"""낮의 들판 지키기 화면(ui/windows/arcade/day_field/view.py)과 오락실 창 연결 테스트 (offscreen, 가짜 서버, 임시 저장 폴더):
소개 -> 판(그때 서버 판이 열림) -> 카드·상자 -> 끝, 고정 간격 규칙, 멈춤·나가기, 포커스 잃음, 자정, 110분, [크게], 느린 PC,
캐릭터 고르기, 디버그 키(디버그 모드에서만), 공개 전 게임을 디버그 모드에서만 여는 길(DEBUG_GAMES, 지금은 비어 있어 시험이 바꿔 끼움)."""
import datetime
import random
import unittest
from unittest import mock

from test_arcade_ui import ArcadeUICase, buttons, texts
from test_window import APP

from PySide6.QtCore import QEvent, QPoint, Qt  # noqa: E402
from PySide6.QtGui import QFocusEvent, QKeyEvent  # noqa: E402
from PySide6.QtWidgets import QPushButton  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from ssalmeok.core import animals  # noqa: E402
from ssalmeok.core.arcade import KST  # noqa: E402
from ssalmeok.core.arcade.day_field import COUNT_KEYS, check  # noqa: E402
from ssalmeok.core.arcade.day_field.world import Input  # noqa: E402
from ssalmeok.core.balance import day_field as B  # noqa: E402
from ssalmeok.storage.save import KEEP_ON_IMPORT, NOT_EXPORTED  # noqa: E402
from ssalmeok.ui.theme.consts import ARCADE_W  # noqa: E402
from ssalmeok.ui.windows.arcade import window as AW  # noqa: E402
from ssalmeok.ui.windows.arcade.day_field import view as V  # noqa: E402
from ssalmeok.ui.windows.arcade.day_field.hud import START_RECT, Hud, card_rect, chest_done, pet_rect  # noqa: E402
from ssalmeok.ui.windows.arcade.day_field.fx import SLOW_SCALE  # noqa: E402
from ssalmeok.view import day_field as T  # noqa: E402
from ssalmeok.view.day_field import DEFAULT_PET  # noqa: E402

GID = "day_field"
DAY = "2026-12-20"
CFG = {"swarm_kps": B.KPS_DEFAULT}


def noon(day):
    """한국 날짜 day 의 정오 (epoch 초)"""
    return datetime.datetime.fromisoformat(day + "T12:00:00").replace(tzinfo=KST).timestamp()


class Clock:
    """가짜 단조 시계"""
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


def spy_steps(v):
    """world.step 에 넘긴 (dt, 입력)을 모음"""
    calls, real = [], v.world.step

    def step(dt, inp):
        calls.append((dt, inp))
        return real(dt, inp)
    v.world.step = step
    return calls


class DayFieldUICase(ArcadeUICase):
    def open_game(self, debug=True, day=DAY, fake_day=True, farm_animals=None, pet=None, login=False):
        """오락실 창을 열고 보통 길(play)로 소개 화면까지 (debug: 기본 창이 디버그 모드인지). 그림을 모두 읽은 상태. fake_day=False 면 server_now 를 쓰는 진짜 날짜.
        login=True 면 가짜 서버에 로그인하고 서버 판 열기를 가짜로 바꾸지 않음 (판이 정말 가짜 서버로 감)"""
        win = self.window()
        win.debug = debug
        if login:
            self.login_as("u1")
        if farm_animals is not None:
            win.ctl.game.farm["animals"] = dict(farm_animals)
        if pet is not None:
            win.ctl.settings[V.PET_KEY] = pet
        win.open_arcade()
        self.idle()
        aw = win.arcade_win
        v = aw.view_for(GID)
        self.day = day
        if fake_day:
            v.today = lambda: self.day
        if not login:
            aw.arcade.begin = mock.Mock()   # 서버 판 열기는 시험이 따로 봄
        aw.play(GID, rng=random.Random(1))
        v.timer.stop()                      # 시간은 advance / tick 으로만
        v.art.load_all()
        v.advance(0.01)
        return win, aw, v

    def started(self, **kw):
        win, aw, v = self.open_game(**kw)
        QTest.keyClick(v.field, Qt.Key_Return)
        v.timer.stop()
        self.assertTrue(v.running)
        v.world.spawning = False            # 시험이 다루기 쉽게 적이 저절로 나오지 않음
        return win, aw, v

    def to_pick(self, v):
        """레벨을 하나 올려 카드 화면으로"""
        w = v.world
        w.level += 1
        w.pending.append(w.level)
        v.advance(B.STEP)
        self.assertEqual(w.state, "pick")


class FlowTest(DayFieldUICase):
    def test_intro_then_began(self):
        """소개 화면에서는 서버 판이 열리지 않고, Enter 로 넘기면 began 한 번과 함께 판이 시작됨 (보통 길)"""
        win = self.window()
        win.open_arcade()
        self.idle()
        aw = win.arcade_win
        v = aw.view_for(GID)
        v.today = lambda: DAY
        aw.arcade.begin = mock.Mock()
        got = []
        v.began.connect(lambda: got.append(1))
        aw.play(GID, rng=random.Random(1))
        v.timer.stop()
        self.assertEqual(aw.page_name(), "game")
        self.assertTrue(v.intro)
        self.assertFalse(v.running)
        v.art.load_all()
        v.advance(0.01)
        aw.arcade.begin.assert_not_called()
        QTest.keyClick(v.field, Qt.Key_Return)
        v.timer.stop()
        self.assertEqual(got, [1])
        self.assertTrue(v.running)
        self.assertFalse(v.intro)
        self.assertEqual(v.world.field.day, DAY)
        aw.arcade.begin.assert_called_once_with(GID)
        QTest.keyClick(v.field, Qt.Key_Return)          # 판 중의 Enter 는 다시 시작하지 않음
        self.assertEqual(got, [1])

    def test_debug_run_never_calls_the_server_to_begin(self):
        """공개 전(GAMES 에 없음) 게임을 디버그 길로 열면 서버 판을 열지 않음 (모르는 게임이라 서버가 받지 않음).
        낮의 들판은 공개했으므로 DEBUG_GAMES 와 GAME_BY_ID 를 시험이 공개 전처럼 바꿔 끼움"""
        win = self.window()
        win.debug = True
        win.open_arcade()
        self.idle()
        aw = win.arcade_win
        aw.arcade.begin = mock.Mock()
        with mock.patch.dict(AW.GAME_BY_ID), mock.patch.object(AW, "DEBUG_GAMES", (GID,)):
            AW.GAME_BY_ID.pop(GID)
            aw.play_debug(GID, rng=random.Random(1))
            v = aw.view
            v.timer.stop()
            v.art.load_all()
            v.advance(0.01)
            QTest.keyClick(v.field, Qt.Key_Space)
            v.timer.stop()
            self.assertTrue(v.running)
            aw.arcade.begin.assert_not_called()

    def test_result_screen_shows_game_name_and_list_card(self):
        """공개한 게임이라 결과 화면 제목이 게임 이름이고, 오락실 맵의 말풍선에도 이름·조작·설명이 보임"""
        _, aw, v = self.started()
        v.finish()
        self.idle()
        self.assertEqual(aw.page_name(), "result")
        self.assertIn("낮의 들판 지키기", texts(aw))
        aw.show_list()
        self.idle()
        aw.pick(GID)
        self.idle()
        t = texts(aw)
        self.assertIn("낮의 들판 지키기", t)
        self.assertIn("키보드", t)
        self.assertIn(AW.GAME_BY_ID[GID]["desc"], t)

    def test_retry_shows_intro_same_day(self):
        """같은 날 [다시] 도 소개(동물 고르기)부터라 동물을 다시 고를 수 있고, Enter 로 출발 (이슈 #295)"""
        _, aw, v = self.started()
        got = []
        v.began.connect(lambda: got.append(1))
        v.finish()
        self.idle()
        self.assertEqual(aw.page_name(), "result")
        [again] = buttons(aw, "다시")
        again.click()
        v.timer.stop()
        self.assertEqual(aw.page_name(), "game")
        self.assertTrue(v.intro)
        self.assertFalse(v.running)
        self.assertEqual(got, [])
        QTest.keyClick(v.field, Qt.Key_Return)
        v.timer.stop()
        self.assertTrue(v.running)
        self.assertEqual(got, [1])
        self.assertEqual((v.world.time, v.world.score), (0.0, 0))
        v.finish()
        self.idle()
        self.day = "2026-12-21"                             # 날짜가 바뀌면 다시 소개부터
        buttons(aw, "다시")[0].click()
        v.timer.stop()
        self.assertTrue(v.intro)
        self.assertFalse(v.running)
        self.assertEqual(v.field_day, "2026-12-21")

    def test_field_fixed_at_start(self):
        """들판은 판이 시작할 때의 한국 날짜(server_now)로 정하고, 판 도중 자정이 지나도 그대로"""
        with mock.patch.object(V, "server_now", return_value=noon(DAY)):
            _, aw, v = self.open_game(fake_day=False)
            QTest.keyClick(v.field, Qt.Key_Return)
            v.timer.stop()
        self.assertTrue(v.running)
        self.assertEqual(v.world.field.day, DAY)
        field = v.world.field
        with mock.patch.object(V, "server_now", return_value=noon("2026-12-21")):
            self.assertEqual(v.today(), "2026-12-21")     # 시계는 정말 다음 날
            for _ in range(30):
                v.advance(0.05)
            self.assertTrue(v.running)
            self.assertIs(v.world.field, field)
            self.assertEqual(v.world.field.day, DAY)
            self.assertEqual(v.art.field.day, DAY)

    def test_intro_redone_if_day_changes_before_start(self):
        """소개를 켜 둔 사이 날짜가 바뀌면 새 들판을 소개함 (판은 아직 시작하지 않음)"""
        _, aw, v = self.open_game()
        self.day = "2026-12-21"
        QTest.keyClick(v.field, Qt.Key_Return)
        self.assertTrue(v.intro)
        self.assertFalse(v.running)
        self.assertEqual(v.field_day, "2026-12-21")
        v.art.load_all()
        v.advance(0.01)
        QTest.keyClick(v.field, Qt.Key_Return)
        v.timer.stop()
        self.assertEqual(v.world.field.day, "2026-12-21")

    def test_ends_at_110_minutes(self):
        """판을 연 지 110분(멈춘 시간 포함)이 지나면 그때까지의 점수로 끝냄"""
        _, aw, v = self.started()
        self.assertTrue(v.limit.isActive())
        self.assertEqual(v.limit.interval(), 6600 * 1000)
        got = []
        v.ended.connect(lambda *a: got.append(a))
        for _ in range(20):
            v.advance(0.05)
        v.pause()
        self.assertTrue(v.paused)
        self.assertTrue(v.limit.isActive())                 # 멈춰 있어도 돎
        score, t = v.world.score, v.world.time
        v.limit.timeout.emit()
        self.assertEqual(len(got), 1)
        self.assertEqual((got[0][0], got[0][2]), (score, t))
        self.assertIsNone(check(*got[0], CFG))
        self.assertFalse(v.running)
        self.assertFalse(v.limit.isActive())

    def test_dusk_emits_ended(self):
        """30분을 버팀 -> 해 질 녘 연출 뒤 ended(점수, 횟수, 초). 횟수는 네 칸이고 check 를 통과"""
        _, aw, v = self.started()
        got = []
        v.ended.connect(lambda *a: got.append(a))
        w = v.world
        w.time = B.LIMIT_SECONDS - 0.01
        v.advance(0.05)
        self.assertEqual(w.state, "dusk")
        self.assertTrue(v.settled())
        self.assertEqual(got, [])                           # 연출이 먼저
        for _ in range(200):
            v.advance(0.05)
            if got:
                break
        self.assertEqual(len(got), 1)
        score, counts, seconds = got[0]
        self.assertEqual(set(counts), set(COUNT_KEYS))
        self.assertEqual(counts["alive"], B.LIMIT_SECONDS)
        self.assertEqual(score, w.score)
        self.assertEqual(seconds, B.LIMIT_SECONDS)
        self.assertIsNone(check(score, counts, seconds, CFG))
        self.assertFalse(v.running)
        self.idle()
        self.assertEqual(aw.page_name(), "result")

    def test_falling_ends(self):
        _, aw, v = self.started()
        got = []
        v.ended.connect(lambda *a: got.append(a))
        v.world.hurt(999)
        v.advance(0.05)
        self.assertEqual(v.world.state, "over")
        for _ in range(100):
            v.advance(0.05)
        self.assertEqual(len(got), 1)
        self.assertEqual(set(got[0][1]), set(COUNT_KEYS))
        self.assertIsNone(check(*got[0], CFG))

    def test_play_passes_best(self):
        """[시작]하면 이번 주 내 최고를 게임 화면에 넘김 (없으면 None)"""
        win = self.window()
        win.open_arcade()
        self.idle()
        aw = win.arcade_win
        v = aw.view_for(GID)
        aw.arcade.begin = mock.Mock()
        aw.best[GID] = 777
        aw.play(GID, rng=random.Random(1))
        v.timer.stop()
        self.assertEqual(v.best_score, 777)
        aw.best.pop(GID)
        aw.play(GID, rng=random.Random(1))
        v.timer.stop()
        self.assertIsNone(v.best_score)

    def test_best_banner_once(self):
        """판 도중 처음으로 이번 주 최고를 넘으면 금색 띠 한 번, 그 뒤로는 다시 안 뜸"""
        _, aw, v = self.started()
        w = v.world
        v.best_score = w.score + 1000
        v.advance(B.STEP)
        self.assertIsNone(v.fx.gold)
        self.assertFalse(v.new_best)
        w.kill_points += 2000
        v.advance(B.STEP)
        self.assertEqual(v.fx.gold[0], T.BEST_BANNER)
        self.assertTrue(v.new_best)
        v.fx.gold = None
        w.kill_points += 2000
        v.advance(B.STEP)
        self.assertIsNone(v.fx.gold)

    def test_no_best_line_without_best(self):
        _, aw, v = self.started()
        got = []
        real = Hud.text
        for best in (None, 0):
            v.best_score = best
            with mock.patch.object(Hud, "text", lambda h, p, x, y, s, *a, **k: (got.append(s), real(h, p, x, y, s, *a, **k))):
                v.field.grab()
            self.assertTrue(got)
            self.assertFalse(any("이번 주 최고" in s for s in got))
        v.best_score = 10 ** 9
        with mock.patch.object(Hud, "text", lambda h, p, x, y, s, *a, **k: (got.append(s), real(h, p, x, y, s, *a, **k))):
            v.field.grab()
        self.assertTrue(any("이번 주 최고" in s for s in got))

    # ----- 가짜 서버까지 (begin 을 가짜로 바꾸지 않음) -----
    def runs(self):
        self.idle()
        return list(self.cloud.arcade_runs.values())

    def server_started(self):
        """로그인한 채 소개 화면까지: 서버 판은 아직 없고, 넘기면(began) arcade_start 로 하나 열림"""
        win, aw, v = self.open_game(debug=False, login=True)
        self.idle()
        self.assertEqual(self.cloud.arcade_runs, {})        # 소개 화면에서는 서버 판이 없음
        QTest.keyClick(v.field, Qt.Key_Return)
        v.timer.stop()
        self.assertTrue(v.running)
        v.world.spawning = False
        [run] = self.runs()
        self.assertEqual((run["game"], run["status"]), (GID, "open"))
        return win, aw, v

    def assert_done(self, w):
        [run] = self.runs()
        self.assertEqual((run["status"], run["reason"]), ("done", None), run)
        self.assertEqual(run["score"], w.score)
        self.assertEqual(run["counts"], w.counts())
        self.assertIsNone(check(run["score"], run["counts"], run["seconds"], CFG))
        return run

    def test_dusk_reaches_the_server(self):
        """30분을 버팀 -> 해 질 녘 뒤 arcade_finish 가 done (점수·네 칸 횟수가 서버에 닿고 check 를 통과)"""
        _, aw, v = self.server_started()
        self.cloud.time_shift += B.LIMIT_SECONDS
        w = v.world
        w.kills, w.kill_points = 40, 40
        w.time = B.LIMIT_SECONDS - 0.01
        v.advance(0.05)
        self.assertEqual(w.state, "dusk")
        for _ in range(200):
            v.advance(0.05)
            if not v.running:
                break
        self.assertFalse(v.running)
        run = self.assert_done(w)
        self.assertEqual(run["counts"]["alive"], B.LIMIT_SECONDS)
        self.assertNotIn("clear", run["counts"])
        self.assertEqual(aw.page_name(), "result")

    def test_falling_reaches_the_server(self):
        _, aw, v = self.server_started()
        self.cloud.time_shift += 60
        w = v.world
        w.time, w.kills, w.kill_points = 50.0, 12, 12
        w.hurt(999)
        for _ in range(100):
            v.advance(0.05)
        self.assertFalse(v.running)
        run = self.assert_done(w)
        self.assertEqual(set(run["counts"]), set(COUNT_KEYS))
        self.assertEqual(aw.page_name(), "result")

    def test_closing_during_the_fall_keeps_the_score(self):
        """쓰러진 뒤 연출 중에 창을 닫아도 점수는 서버로 감 (done)"""
        _, aw, v = self.server_started()
        self.cloud.time_shift += 60
        w = v.world
        w.time, w.kills, w.kill_points = 50.0, 12, 12
        w.hurt(999)
        v.advance(0.05)
        self.assertEqual(w.state, "over")
        self.assertTrue(v.settled())
        aw.close()
        self.assert_done(w)
        self.assertIsNone(v.art)

    def test_pause_quit_buttons(self):
        _, aw, v = self.started()
        QTest.keyClick(v.field, Qt.Key_Escape)
        self.assertTrue(v.paused)
        self.assertFalse(v.timer.isActive())
        self.assertTrue(v.pause_btns.isVisibleTo(v))
        v.field.grab()                                      # 멈춤 화면이 그려짐
        QTest.keyClick(v.field, Qt.Key_Escape)              # 멈춘 뒤 Esc 는 이어 하기
        self.assertFalse(v.paused)
        v.timer.stop()
        asked = []
        v.quit_asked.connect(lambda: asked.append(1))
        v.pause()
        [leave] = buttons(v.pause_btns, "나가기")
        aw.confirm = mock.Mock(return_value=True)
        leave.click()
        self.assertEqual(asked, [1])
        self.assertEqual(aw.page_name(), "list")
        self.assertFalse(v.running)
        self.assertFalse(v.timer.isActive())
        aw.play(GID, rng=random.Random(2))           # 같은 날도 소개부터 (이슈 #295)
        QTest.keyClick(v.field, Qt.Key_Return)
        v.timer.stop()
        self.assertTrue(v.running)
        aw.confirm = mock.Mock(return_value=False)
        buttons(v, "‹ 나가기")[0].click()
        self.assertEqual(asked, [1, 1])
        aw.confirm.assert_called_once()
        self.assertTrue(v.running)                           # [계속하기] 면 이어 함
        self.assertFalse(v.paused)
        v.timer.stop()

    def test_quit_from_intro_goes_to_the_map(self):
        _, aw, v = self.open_game()
        aw.confirm = mock.Mock(side_effect=AssertionError("묻지 않아야 함"))
        QTest.keyClick(v.field, Qt.Key_Escape)
        self.assertEqual(aw.page_name(), "list")
        self.assertFalse(v.intro)
        self.assertFalse(v.timer.isActive())

    def test_closing_the_window_drops_the_art(self):
        _, aw, v = self.started()
        aw.close()
        self.assertFalse(v.running)
        self.assertIsNone(v.art)
        self.assertFalse(v.timer.isActive())


class StepTest(DayFieldUICase):
    def test_accumulator_caps_long_frame(self):
        """화면이 1초 멎었다 돌아오면 0.05초 몫(STEP 3번)만 보냄"""
        _, _, v = self.started()
        clock = Clock()
        v.clock = clock
        v._last = clock()
        calls = spy_steps(v)
        before = v.world.time
        clock.t += 1.0
        v.tick()
        self.assertEqual(len(calls), round(B.MAX_FRAME / B.STEP))
        self.assertEqual(len(calls), 3)
        self.assertTrue(all(dt == B.STEP for dt, _ in calls))
        self.assertAlmostEqual(v.world.time - before, B.MAX_FRAME, places=9)

    def test_fixed_step(self):
        """시계가 0.1초 흐르면 (프레임 5개) STEP 으로만 6번"""
        _, _, v = self.started()
        clock = Clock()
        v.clock = clock
        v._last = clock()
        calls = spy_steps(v)
        for _ in range(5):
            clock.t += 0.02
            v.tick()
        self.assertEqual(len(calls), 6)
        self.assertTrue(all(dt == B.STEP for dt, _ in calls))
        clock.t += 0.005                                    # STEP 보다 짧은 프레임: 모아 두기만
        v.tick()
        self.assertEqual(len(calls), 6)

    def test_hitstop_holds_the_rules(self):
        """히트스톱 동안은 규칙에 시간을 넘기지 않음 (화면은 그대로 흐름)"""
        _, _, v = self.started()
        calls = spy_steps(v)
        v.fx.freeze = 0.05
        v.advance(0.03)
        self.assertEqual(calls, [])
        for _ in range(4):
            v.advance(0.03)
        self.assertGreater(len(calls), 0)

    def test_slowmo_same_pace_at_any_refresh(self):
        """느린 동작이 이어지는 동안 규칙이 나아가는 빠르기는 60Hz·144Hz 화면에서 같음 (한 STEP 안)"""
        steps = {}
        for hz in (60, 144):
            _, aw, v = self.started()
            calls = spy_steps(v)
            v.fx.slow = 100.0                               # 1초 내내 느린 동작
            for _ in range(hz):
                v.advance(1 / hz)
            steps[hz] = len(calls)
            aw.close()
        expect = 1.0 * SLOW_SCALE / B.STEP
        for hz, n in steps.items():
            self.assertAlmostEqual(n, expect, delta=1, msg=steps)
        self.assertLessEqual(abs(steps[60] - steps[144]), 1, steps)

    def test_keys_move(self):
        _, _, v = self.started()
        calls = spy_steps(v)
        x, y = v.world.x, v.world.y
        QTest.keyPress(v.field, Qt.Key_Right)
        QTest.keyPress(v.field, Qt.Key_S)
        for _ in range(10):
            v.advance(0.03)
        self.assertEqual(calls[-1][1], Input(1, 1))
        self.assertGreater(v.world.x, x)
        self.assertGreater(v.world.y, y)
        QTest.keyRelease(v.field, Qt.Key_Right)
        QTest.keyRelease(v.field, Qt.Key_S)
        self.assertEqual(v.held, set())
        APP.sendEvent(v.field, QKeyEvent(QEvent.KeyPress, 0x3141, Qt.NoModifier, "ㅁ"))     # 한글 자판 ㅁ = A
        v.advance(0.03)
        self.assertEqual(calls[-1][1], Input(-1, 0))

    def test_focus_loss_releases_keys(self):
        """방향키를 누른 채 포커스를 잃으면 멈추고, 돌아왔을 때 저절로 걷지 않음"""
        _, _, v = self.started()
        calls = spy_steps(v)
        QTest.keyPress(v.field, Qt.Key_Right)
        for _ in range(5):
            v.advance(0.03)
        self.assertEqual(calls[-1][1], Input(1, 0))
        moved = v.world.x
        APP.sendEvent(v.field, QFocusEvent(QEvent.FocusOut, Qt.ActiveWindowFocusReason))     # 떼기 전에 포커스를 잃음
        self.assertTrue(v.paused)
        self.assertEqual(v.held, set())
        self.assertFalse(v.timer.isActive())
        v.resume()
        v.timer.stop()
        n = len(calls)
        for _ in range(10):
            v.advance(0.03)
        self.assertGreater(len(calls), n)
        self.assertTrue(all(inp == Input(0, 0) for _, inp in calls[n:]))
        self.assertAlmostEqual(v.world.x, moved, places=6)

    def test_slow_pc_goes_low(self):
        """2초 평균 그리기가 15ms 면 이펙트를 줄이고(fx.low), 규칙 결과는 같음"""
        _, aw, v = self.started()
        for _ in range(V.SLOW_FRAMES):
            v.watch(0.005)
        APP.processEvents()
        self.assertFalse(v.fx.low)
        for _ in range(V.SLOW_FRAMES):
            v.watch(0.015)
        APP.processEvents()
        self.assertTrue(v.fx.low)
        v.field.grab()

        def run(low):
            aw.play(GID, rng=random.Random(7))       # 같은 날도 소개부터 (이슈 #295)
            u = aw.view
            QTest.keyClick(u.field, Qt.Key_Return)
            u.timer.stop()
            self.assertTrue(u.running)
            self.assertFalse(u.fx.low)                      # 판마다 원래대로
            u.fx.low = low
            QTest.keyPress(u.field, Qt.Key_D)
            for i in range(400):
                u.advance(0.016 + (i % 3) * 0.004)
                if u.world.state != "play":
                    break
            QTest.keyRelease(u.field, Qt.Key_D)
            w = u.world
            return w.time, w.x, w.y, w.score, w.kills, len(w.en), w.state
        self.assertEqual(run(False), run(True))

    def test_draws_every_screen(self):
        """소개·판·카드·상자·멈춤·끝 화면이 그려짐 (보통과 [크게])"""
        _, _, v = self.open_game()
        v.field.grab()
        QTest.keyClick(v.field, Qt.Key_Return)
        v.timer.stop()
        v.world.spawning = True
        for _ in range(30):
            v.advance(0.05)
        v.field.grab()
        self.to_pick(v)
        v.field.grab()


class PickTest(DayFieldUICase):
    def test_card_ignores_input_briefly(self):
        """카드가 뜬 뒤 0.4초 안의 1·Enter·Space 는 고르지 않고, 뒤에는 고름"""
        _, _, v = self.started()
        w = v.world
        QTest.keyPress(v.field, Qt.Key_Right)               # 걷던 중
        self.to_pick(v)
        offers = list(w.offers)
        for key in (Qt.Key_1, Qt.Key_Return, Qt.Key_Space):
            QTest.keyClick(v.field, key)
        QTest.mouseClick(v.field, Qt.LeftButton, pos=card_rect(0).center())
        self.assertEqual(w.state, "pick")
        while v.pick_t < B.CARD_LOCK - 0.05:
            v.advance(0.03)
            QTest.keyClick(v.field, Qt.Key_2)
        self.assertEqual(w.state, "pick")
        for _ in range(3):
            v.advance(0.03)
        self.assertGreaterEqual(v.pick_t, B.CARD_LOCK)
        before = w.owned.get(offers[1], 0)
        QTest.keyClick(v.field, Qt.Key_2)
        self.assertEqual(w.state, "play")
        self.assertEqual(w.owned.get(offers[1], 0), before + 1)

    def test_arrows_enter_and_click_pick(self):
        _, _, v = self.started()
        w = v.world
        self.to_pick(v)
        v.pick_t = 1.0
        self.assertEqual(v.hover, 0)
        QTest.keyClick(v.field, Qt.Key_Right)
        QTest.keyClick(v.field, Qt.Key_Right)
        self.assertEqual(v.hover, 2)
        third = w.offers[2]
        before = w.owned.get(third, 0)
        QTest.keyClick(v.field, Qt.Key_Space)
        self.assertEqual(w.state, "play")
        self.assertEqual(w.owned.get(third, 0), before + 1)
        self.to_pick(v)
        self.assertLess(v.pick_t, B.CARD_LOCK)              # 새 카드마다 다시 잠금
        v.pick_t = 1.0
        second = w.offers[1]
        before = w.owned.get(second, 0)
        QTest.mouseClick(v.field, Qt.LeftButton, pos=card_rect(1, len(w.offers)).center())
        self.assertEqual(w.owned.get(second, 0), before + 1)
        self.assertEqual(w.state, "play")

    def test_chest_skip(self):
        """상자 연출 중 Enter -> 연출 끝까지, 한 번 더 -> 받고 이어 함"""
        _, _, v = self.started()
        w = v.world
        w.add_item(w.x, w.y, "chest", big=True)
        v.advance(B.STEP)
        self.assertEqual(w.state, "chest")
        items = list(w.chest_items)
        took = []
        real = w.take_chest
        w.take_chest = lambda: took.append(1) or real()
        v.advance(0.05)
        self.assertLess(v.chest_t, chest_done(len(items)))
        QTest.keyClick(v.field, Qt.Key_Return)
        self.assertGreaterEqual(v.chest_t, chest_done(len(items)))
        self.assertEqual(w.state, "chest")
        self.assertEqual(took, [])
        v.field.grab()
        QTest.keyClick(v.field, Qt.Key_Space)
        self.assertEqual(took, [1])
        self.assertIn(w.state, ("play", "pick"))


class PetTest(DayFieldUICase):
    def known(self, n):
        return [a["id"] for a in animals.ANIMALS if a["id"] != DEFAULT_PET][:n]

    def test_pet_remembered(self):
        """소개에서 ← → 로 고르면 설정 day_field_pet 에 기억하고, 그 동물로 시작함"""
        a, b = self.known(2)
        win, aw, v = self.open_game(farm_animals={a: 1, b: 2})
        self.assertEqual(v.pets, [a, b])
        self.assertEqual(v.pet, a)
        seen = []
        win.ctl.changed.connect(seen.append)
        win.ctl.unsaved = False
        QTest.keyClick(v.field, Qt.Key_Right)
        self.assertEqual(v.pet, b)
        self.assertEqual(win.ctl.settings[V.PET_KEY], b)
        self.assertTrue(win.ctl.unsaved)                    # 자동 저장이 씀
        self.assertEqual(seen, [])                          # 기본 창 전체를 다시 맞추지 않음
        win.ctl.changed.disconnect(seen.append)
        v.field.grab()
        QTest.keyClick(v.field, Qt.Key_Left)
        self.assertEqual(win.ctl.settings[V.PET_KEY], a)
        QTest.keyClick(v.field, Qt.Key_D)                   # D 도 오른쪽
        self.assertEqual(win.ctl.settings[V.PET_KEY], b)
        QTest.keyClick(v.field, Qt.Key_Return)
        v.timer.stop()
        self.assertEqual(v.art.pet_id, b)
        self.assertIn(V.PET_KEY, NOT_EXPORTED)
        self.assertIn(V.PET_KEY, KEEP_ON_IMPORT)

    def test_click_picks_pet_without_starting(self):
        """소개에서 동물 칸을 누르면 고르기만 하고 출발하지 않음. 빈 곳도 출발하지 않고, 출발 글자를 누르면 출발 (이슈 #295)"""
        a, b = self.known(2)
        win, aw, v = self.open_game(farm_animals={a: 1, b: 1})
        v.art.load_all()
        aw.arcade.begin = mock.Mock()
        self.assertEqual(v.pet, a)
        QTest.mouseClick(v.field, Qt.LeftButton, pos=pet_rect(1, 0).center())
        self.assertTrue(v.intro)
        self.assertFalse(v.running)
        self.assertEqual(v.pet, b)
        self.assertEqual(win.ctl.settings[V.PET_KEY], b)
        QTest.mouseClick(v.field, Qt.LeftButton, pos=pet_rect(0, 1).center())
        self.assertEqual(v.pet, a)
        QTest.mouseClick(v.field, Qt.LeftButton, pos=QPoint(20, 20))
        self.assertTrue(v.intro)
        aw.arcade.begin.assert_not_called()
        QTest.mouseClick(v.field, Qt.LeftButton, pos=START_RECT.center())
        v.timer.stop()
        self.assertFalse(v.intro)
        self.assertTrue(v.running)
        self.assertEqual(v.art.pet_id, a)
        aw.arcade.begin.assert_called_once_with(GID)

    def test_remembered_pet_picked_next_time(self):
        a, b = self.known(2)
        _, _, v = self.open_game(farm_animals={a: 1, b: 1}, pet=b)
        self.assertEqual(v.pet, b)

    def test_missing_pet_falls_back(self):
        """기억해 둔 동물이 이 컴퓨터 동물 목록에 없으면 판은 그대로 돌고 캐릭터는 기본 햄스터"""
        self.assertNotIn("gone_pet", animals.ANIMAL_BY_ID)
        _, _, v = self.open_game(farm_animals={"gone_pet": 1}, pet="gone_pet")
        self.assertEqual(v.pets, [DEFAULT_PET])
        self.assertEqual(v.pet, DEFAULT_PET)
        QTest.keyClick(v.field, Qt.Key_Return)
        v.timer.stop()
        self.assertTrue(v.running)
        self.assertEqual(v.art.pet_id, DEFAULT_PET)
        for _ in range(20):
            v.advance(0.05)
        self.assertGreater(v.world.time, 0.5)
        v.field.grab()

    def test_pet_lost_between_runs(self):
        """지난 판의 동물이 그새 목록에서 빠지면 [다시] 에서 햄스터로 바뀌어 시작함"""
        a = self.known(1)[0]
        _, aw, v = self.open_game(farm_animals={a: 1})
        QTest.keyClick(v.field, Qt.Key_Return)
        v.timer.stop()
        self.assertEqual(v.art.pet_id, a)
        v.finish()
        self.idle()
        with mock.patch.dict(animals.ANIMAL_BY_ID):
            del animals.ANIMAL_BY_ID[a]
            buttons(aw, "다시")[0].click()
            v.timer.stop()
            self.assertTrue(v.intro)                        # 같은 날도 소개부터
            self.assertEqual(v.pet, DEFAULT_PET)
            QTest.keyClick(v.field, Qt.Key_Return)
            v.timer.stop()
            self.assertTrue(v.running)
            self.assertEqual(v.art.pet_id, DEFAULT_PET)
            v.advance(0.05)


class SizeTest(DayFieldUICase):
    def test_big_and_back(self):
        win, aw, v = self.open_game()
        self.assertEqual(v.field.width(), ARCADE_W)
        small = aw.size()
        with mock.patch.object(V.DayFieldView, "can_big", lambda self: True):
            v.set_big(False)                                # 이 화면에 들어감: 단추가 켜짐
            self.assertTrue(v.big_btn.isEnabled())
            QTest.mouseClick(v.big_btn, Qt.LeftButton)
            APP.processEvents()
            self.assertEqual((v.field.width(), v.field.height()), (960, 800))
            self.assertEqual(v.sizeHint().width(), 960)
            self.assertGreaterEqual(aw.width(), 960)
            self.assertTrue(win.ctl.switch("arcade_big"))
            v.field.grab()
            aw.show_list()
            APP.processEvents()
            self.assertEqual(v.field.width(), ARCADE_W)
            self.assertEqual(aw.size(), small)
            self.assertTrue(win.ctl.switch("arcade_big"))  # 고른 것은 기억함

    def test_big_blocked_on_small_screen(self):
        win, _, v = self.open_game()
        with mock.patch.object(V.DayFieldView, "can_big", lambda self: False):
            v.set_big(False)
            self.assertFalse(v.big_btn.isEnabled())
            v.toggle_big()
        self.assertEqual(v.field.width(), ARCADE_W)
        self.assertFalse(win.ctl.switch("arcade_big"))


class DebugTest(DayFieldUICase):
    def test_published_game_is_not_debug_only(self):
        """공개한 뒤에는 DEBUG_GAMES 가 비어 있고, 디버그 모드가 아니어도 보통 길로 열림"""
        self.assertEqual(AW.DEBUG_GAMES, ())
        win = self.window()
        self.assertFalse(win.debug)
        win.open_arcade()
        self.idle()
        aw = win.arcade_win
        aw.play_debug(GID)                                  # 비어 있으니 아무 일 없음
        self.assertEqual(aw.page_name(), "list")
        aw.play(GID, rng=random.Random(1))
        self.assertEqual(aw.page_name(), "game")
        aw.view.timer.stop()

    def test_play_leaves_the_running_game(self):
        """다른 게임(밤의 농장) 판 도중에 바로 이 게임을 열면(디버그 창의 시험 등) 하던 판은 [목록으로]처럼 버림:
        숨은 채 타이머가 돌거나 나중의 끝 알림이 새 게임 이름으로 가지 않게"""
        win = self.window()
        win.open_arcade()
        self.idle()
        aw = win.arcade_win
        aw.arcade.begin = mock.Mock()
        aw.arcade.cancel = mock.Mock()
        aw.arcade.end = mock.Mock()
        nv = aw.view_for("night_farm")
        nv.pointer = mock.Mock(held=False)
        aw.play("night_farm", rng=random.Random(1))
        nv.art.load_all()
        nv.begin()
        self.assertTrue(nv.running)
        aw.play(GID, rng=random.Random(1))
        aw.view.timer.stop()
        self.assertIs(aw.view, aw.view_for(GID))
        self.assertFalse(nv.running)
        self.assertFalse(nv.timer.isActive())
        aw.arcade.cancel.assert_called_once_with()
        nv.finish()                                         # 멈춘 판은 끝을 보내지 않음
        aw.arcade.end.assert_not_called()

    def test_play_debug_only_in_debug(self):
        """DEBUG_GAMES 의 공개 전 게임(시험이 낮의 들판으로 바꿔 끼움)은 디버그 모드에서만 열림"""
        win = self.window()
        self.assertFalse(win.debug)
        win.open_arcade()
        self.idle()
        aw = win.arcade_win
        with mock.patch.dict(AW.GAME_BY_ID), mock.patch.object(AW, "DEBUG_GAMES", (GID,)):
            AW.GAME_BY_ID.pop(GID)
            aw.play_debug(GID)
            self.assertEqual(aw.page_name(), "list")
            self.assertNotIn(GID, aw.views)
            aw.play(GID)                                    # 목록에 없는 게임은 보통 길로도 열리지 않음
            self.assertEqual(aw.page_name(), "list")
            win.debug = True
            aw.play_debug(GID, rng=random.Random(1))
            self.assertEqual(aw.page_name(), "game")
            self.assertIs(aw.view, aw.views[GID])
            aw.view.timer.stop()

    def test_debug_window_button(self):
        win = self.window()
        win.debug = True
        win.open_debug()
        APP.processEvents()
        [btn] = [b for b in win.debug_win.findChildren(QPushButton) if b.text() == "낮의 들판 시험"]
        btn.click()
        APP.processEvents()
        aw = win.arcade_win
        self.assertIsNotNone(aw)
        self.assertEqual(aw.page_name(), "game")
        self.assertTrue(aw.view.intro)
        aw.view.timer.stop()

    def test_debug_keys(self):
        """디버그 모드에서만 F5 시간 +60초, F6 레벨업, F7 큰 상자. 쓴 판은 ended 를 보내지 않음"""
        _, aw, v = self.started()
        got = []
        v.ended.connect(lambda *a: got.append(a))
        w = v.world
        t = w.time
        QTest.keyClick(v.field, Qt.Key_F5)
        self.assertAlmostEqual(w.time, t + 60, places=6)
        QTest.keyClick(v.field, Qt.Key_F6)
        v.advance(B.STEP)
        self.assertEqual(w.state, "pick")
        v.pick_t = 1.0
        QTest.keyClick(v.field, Qt.Key_1)
        self.assertEqual(w.state, "play")
        QTest.keyClick(v.field, Qt.Key_F7)
        v.advance(B.STEP)
        self.assertEqual(w.state, "chest")
        self.assertTrue(w.chest_big)
        v.finish()
        self.assertEqual(got, [])
        self.assertFalse(v.running)
        self.idle()
        self.assertEqual(aw.page_name(), "game")            # 결과는 이 화면에만
        v.field.grab()

    def test_debug_keys_ignored_without_debug(self):
        win, aw, v = self.started()
        win.debug = False
        got = []
        v.ended.connect(lambda *a: got.append(a))
        w = v.world
        t, level = w.time, w.level
        for key in (Qt.Key_F5, Qt.Key_F6, Qt.Key_F7):
            QTest.keyClick(v.field, key)
        v.advance(B.STEP)
        self.assertLess(w.time, t + 1)
        self.assertEqual((w.level, w.state, w.items), (level, "play", []))
        v.finish()
        self.assertEqual(len(got), 1)


if __name__ == "__main__":
    unittest.main()
