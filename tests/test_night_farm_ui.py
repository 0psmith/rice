"""밤의 농장 지키기 화면(ui/windows/arcade/night_farm/view.py)과 오락실 창 연결 테스트 (offscreen, 가짜 서버):
소개 -> 판(그때 서버 판이 열림) -> 강화 고르기 -> 끝, 멈춤·나가기, 포커스 잃음, 자정, 110분, [크게]."""
import math
import random
import unittest
from unittest import mock

from test_arcade_ui import ArcadeUICase, buttons
from test_window import APP

from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtGui import QCursor  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QWidget  # noqa: E402

from ssalmeok.core.arcade.night_farm.enemies import Enemy  # noqa: E402
from ssalmeok.core.balance import night_farm as B  # noqa: E402
from ssalmeok.storage.save import KEEP_ON_IMPORT, NOT_EXPORTED  # noqa: E402
from ssalmeok.ui.theme.consts import ARCADE_W  # noqa: E402
from ssalmeok.ui.windows.arcade.night_farm import view as V  # noqa: E402
from ssalmeok.ui.windows.arcade.night_farm.hud import card_rect  # noqa: E402
from ssalmeok.ui.windows.arcade.night_farm.pointer import Pointer  # noqa: E402
from ssalmeok.view import night_farm as T  # noqa: E402

GID = "night_farm"
DAY = "2026-12-17"


class FakePointer:
    """마우스 잡기 대신: 잡았는지와 움직인 양"""
    def __init__(self):
        self.held, self.dx = False, 0.0

    def grab(self):
        self.held = True

    def release(self):
        self.held = False

    def take(self):
        dx, self.dx = self.dx, 0.0
        return dx


class NightFarmUICase(ArcadeUICase):
    def open_game(self, day=DAY, login=False):
        """오락실 창을 열고 소개 화면까지. 그림을 모두 읽은 상태"""
        win = self.window()
        if login:
            self.login_as("u1")
        win.open_arcade()
        self.idle()
        aw = win.arcade_win
        v = aw.view_for(GID)
        v.pointer = FakePointer()
        v.today = lambda: self.day
        self.day = day
        aw.play(GID, rng=random.Random(1))
        v.timer.stop()                      # 시간은 advance 로만
        v.art.load_all()
        v.advance(0.01)
        return win, aw, v

    def started(self, **kw):
        win, aw, v = self.open_game(**kw)
        v.begin()
        v.timer.stop()
        return win, aw, v

    def clear_wave(self, v):
        """지금 웨이브를 끝냄 -> 강화 고르기"""
        w = v.world
        for _ in range(200):
            v.advance(0.05)
            if w.wave and w.wait <= 0:
                break
        w.queue, w.portals, w.en = [], [], []
        for _ in range(40):
            v.advance(0.05)
            if w.state == "pick":
                return
        self.fail("강화 화면이 나오지 않음")


class FlowTest(NightFarmUICase):
    def test_intro_then_play(self):
        _, aw, v = self.open_game(login=True)
        self.assertEqual(aw.page_name(), "game")
        self.assertTrue(v.intro)
        self.assertFalse(v.running)
        self.assertFalse(v.pointer.held)
        self.assertIsNone(aw.arcade.run)                 # 소개 화면에서는 서버 판이 열리지 않음
        self.idle()
        self.assertEqual(self.cloud.arcade_runs, {})
        QTest.mouseClick(v.field, Qt.LeftButton, pos=QPoint(240, 200))
        self.assertTrue(v.running)
        self.assertFalse(v.intro)
        self.assertFalse(v.fire)                         # 시작하려고 누른 것은 발사가 아님
        self.assertTrue(v.pointer.held)
        self.idle()
        self.assertEqual([r["game"] for r in self.cloud.arcade_runs.values()], [GID])

    def test_click_while_loading_waits(self):
        _, aw, v = self.open_game()
        v.prepare("2026-12-18")
        self.day = "2026-12-18"
        QTest.mouseClick(v.field, Qt.LeftButton)
        self.assertTrue(v.intro)
        v.advance(0.01)                                  # 조금씩 읽음
        self.assertLess(len(v.art.jobs), v.art.total)
        v.art.load_all()
        v.advance(0.01)
        QTest.keyClick(v.field, Qt.Key_Space)
        self.assertTrue(v.running)

    def test_again_skips_intro_on_the_same_day(self):
        _, aw, v = self.started()
        v.finish()
        aw.play(GID)
        v.timer.stop()
        self.assertTrue(v.running)
        self.assertEqual((v.world.score, v.world.wave), (0, 0))
        v.finish()
        self.day = "2026-12-18"
        aw.play(GID)
        v.timer.stop()
        self.assertTrue(v.intro)
        self.assertFalse(v.running)
        self.assertEqual(v.art.night.day, "2026-12-18")

    def test_night_fixed_at_start(self):
        """소개를 켜 둔 사이 날짜가 바뀌면 새 밤을 소개하고, 판 도중에 바뀌면 그대로"""
        _, aw, v = self.open_game()
        self.day = "2026-12-18"
        v.begin()
        self.assertTrue(v.intro)
        self.assertEqual(v.art.night.day, "2026-12-18")
        v.art.load_all()
        v.advance(0.01)
        v.begin()
        v.timer.stop()
        self.assertTrue(v.running)
        self.day = "2026-12-19"
        for _ in range(20):
            v.advance(0.05)
        self.assertEqual(v.world.night.day, "2026-12-18")
        self.assertTrue(v.running)

    def test_falling_ends_and_sends_score(self):
        _, aw, v = self.started(login=True)
        self.idle()
        self.cloud.time_shift += 60
        w = v.world
        w.wave, w.score, w.kills = 2, 700, 3
        w.hurt(999, w.x + 1, w.y)
        for _ in range(60):
            v.advance(0.05)
        self.assertFalse(v.running)
        self.assertFalse(v.pointer.held)
        self.idle()
        self.assertEqual(aw.page_name(), "result")
        run = next(iter(self.cloud.arcade_runs.values()))
        self.assertEqual((run["status"], run["score"]), ("done", 700))

    def test_limit_ends_the_run_even_while_paused(self):
        """110분이 지나면 멈춰 있어도 그때까지의 점수로 끝냄"""
        _, aw, v = self.started()
        self.assertTrue(v.limit.isActive())
        self.assertEqual(v.limit.interval(), 110 * 60 * 1000)
        got = []
        v.ended.connect(lambda *a: got.append(a))
        v.world.score = 1234
        v.pause()
        v.limit.timeout.emit()
        self.assertEqual([g[0] for g in got], [1234])
        self.assertFalse(v.running)
        self.assertFalse(v.limit.isActive())

    def test_closing_the_window_drops_the_run_and_the_art(self):
        _, aw, v = self.started()
        aw.close()
        self.assertFalse(v.running)
        self.assertFalse(v.pointer.held)
        self.assertIsNone(v.art)
        self.assertIsNone(aw.arcade.run)
        self.assertFalse(v.timer.isActive())

    def settled(self, state):
        """승패가 정해져 쓰러짐·새벽 연출이 나오는 중인 판"""
        _, aw, v = self.started(login=True)
        self.idle()
        self.cloud.time_shift += 60
        w = v.world
        w.wave, w.score, w.kills = 2, 700, 3
        if state == "over":
            w.hurt(999, w.x + 1, w.y)
        else:
            w.state = "dawn"
        v.advance(0.05)
        self.assertEqual(w.state, state)
        self.assertTrue(v.running)
        return aw, v

    def sent(self):
        self.idle()
        return [(r["status"], r["score"]) for r in self.cloud.arcade_runs.values()]

    def test_closing_after_the_end_keeps_the_score(self):
        for state in ("over", "dawn"):
            with self.subTest(state):
                self.cloud.arcade_runs.clear()
                aw, v = self.settled(state)
                aw.close()
                self.assertEqual(self.sent(), [("done", 700)])
                self.assertIsNone(v.art)
                self.assertEqual(aw.page_name(), "list")

    def test_quit_after_the_end_shows_the_result(self):
        aw, v = self.settled("dawn")
        aw.confirm = mock.Mock(side_effect=AssertionError("끝난 판이라 묻지 않아야 함"))
        v.quit_asked.emit()
        self.assertEqual(self.sent(), [("done", 700)])
        self.assertEqual(aw.page_name(), "result")

    def test_the_end_does_not_pause(self):
        """연출 중에 Esc 를 누르거나 포커스를 잃어도 멈추지 않고 점수가 감"""
        aw, v = self.settled("dawn")
        QTest.keyClick(v.field, Qt.Key_Escape)
        v.pause()
        self.assertFalse(v.paused)
        for _ in range(100):
            v.advance(0.05)
        self.assertEqual(self.sent(), [("done", 700)])

    def test_quit_from_intro_goes_to_the_map(self):
        _, aw, v = self.open_game()
        aw.confirm = mock.Mock(side_effect=AssertionError("묻지 않아야 함"))
        QTest.keyClick(v.field, Qt.Key_Escape)
        self.assertEqual(aw.page_name(), "list")
        self.assertFalse(v.intro)
        self.assertFalse(v.timer.isActive())

    def test_quit_during_play_asks(self):
        _, aw, v = self.started()
        aw.confirm = mock.Mock(return_value=False)
        v.quit_asked.emit()
        self.assertTrue(v.running)
        self.assertFalse(v.paused)
        v.timer.stop()
        aw.confirm.return_value = True
        v.quit_asked.emit()
        self.assertEqual(aw.page_name(), "list")
        self.assertFalse(v.running)
        self.assertIsNone(aw.arcade.run)


class InputTest(NightFarmUICase):
    def test_keys_move_and_turn(self):
        _, _, v = self.started()
        w = v.world
        x, y, ang = w.x, w.y, w.ang
        QTest.keyPress(v.field, Qt.Key_W)
        for _ in range(10):
            v.advance(0.03)
        self.assertGreater(abs(w.x - x) + abs(w.y - y), 0.3)
        QTest.keyRelease(v.field, Qt.Key_W)
        self.assertEqual(v.held, set())
        QTest.keyPress(v.field, Qt.Key_Right)
        v.advance(0.03)
        self.assertNotEqual(w.ang, ang)
        QTest.keyRelease(v.field, Qt.Key_Right)
        ang = w.ang
        v.pointer.dx = 100
        v.advance(0.01)
        self.assertAlmostEqual((w.ang - ang) % math.tau, 100 * V.MOUSE_TURN, places=4)

    def test_korean_letters_move_too(self):
        """키 자리를 모르는 환경에서도 한글 자모로 움직임 (ㅈ = W)"""
        self.assertEqual([V.LETTERS[c] for c in (0x3148, 0x3141, 0x3134, 0x3147)], ["w", "a", "s", "d"])
        self.assertEqual([ord(c) for c in "ㅈㅁㄴㅇ"], [0x3148, 0x3141, 0x3134, 0x3147])

    def test_turn_during_hit_stop_is_kept(self):
        """잡는 순간 잠깐 멈칫하는 동안 움직인 시점은 버리지 않음"""
        _, _, v = self.started()
        v.fx.freeze = 0.03
        ang = v.world.ang
        v.pointer.dx = 50
        v.advance(0.016)
        self.assertEqual(v.world.ang, ang)
        for _ in range(3):
            v.advance(0.016)
        self.assertAlmostEqual((v.world.ang - ang) % math.tau, 50 * V.MOUSE_TURN, places=4)

    def test_fire_holds_and_stops(self):
        _, _, v = self.started()
        QTest.mousePress(v.field, Qt.LeftButton)
        self.assertTrue(v.fire)
        v.advance(0.016)
        self.assertGreater(v.world.cd, 0)
        QTest.mouseRelease(v.field, Qt.LeftButton)
        self.assertFalse(v.fire)

    def test_wheel_and_digits_change_guns(self):
        _, _, v = self.started()
        w = v.world
        v.roll(1)
        v.advance(0.016)
        self.assertEqual((w.gun, w.next_gun), (0, None))        # 하나뿐이면 그대로
        w.have, w.ammo = [True, True, True], [-1, 50, 5]
        QTest.keyClick(v.field, Qt.Key_3)
        for _ in range(30):
            v.advance(0.016)
        self.assertEqual(w.gun, 2)
        v.roll(1)
        for _ in range(30):
            v.advance(0.016)
        self.assertEqual(w.gun, 0)
        v.roll(-1)
        for _ in range(30):
            v.advance(0.016)
        self.assertEqual(w.gun, 2)

    def test_long_frame_is_capped(self):
        _, _, v = self.started()
        before = v.world.time
        v.advance(5.0)
        self.assertLessEqual(v.world.time - before, V.MAX_DT + 1e-9)

    def test_focus_loss_releases_keys(self):
        _, aw, v = self.started()
        QTest.keyPress(v.field, Qt.Key_W)
        QTest.mousePress(v.field, Qt.LeftButton)
        v.field.clearFocus()
        v.pause()
        self.assertEqual(v.held, set())
        self.assertFalse(v.fire)
        self.assertTrue(v.paused)
        self.assertFalse(v.pointer.held)
        self.assertFalse(v.timer.isActive())
        self.assertTrue(v.pause_btns.isVisibleTo(v))
        x, y = v.world.x, v.world.y
        v.resume()
        v.timer.stop()
        self.assertTrue(v.pointer.held)
        for _ in range(10):
            v.advance(0.03)
        self.assertAlmostEqual(v.world.x, x, places=3)
        self.assertAlmostEqual(v.world.y, y, places=3)

    def test_escape_pauses_and_resumes(self):
        _, aw, v = self.started()
        QTest.keyClick(v.field, Qt.Key_Escape)
        self.assertTrue(v.paused)
        QTest.keyClick(v.field, Qt.Key_Escape)      # 멈춘 뒤 Esc 는 이어 하기 (실수로 긴 판을 잃지 않게)
        self.assertFalse(v.paused)
        self.assertTrue(aw.isVisible())
        v.timer.stop()


class FakeScreen:
    """Windows 커서 대신 (platform/pointer.py 와 같은 함수). 좌표는 화면 배율과 상관없는 실제 점"""
    def __init__(self):
        self.x, self.y, self.box = 757, 433, None

    def place(self):
        return self.x, self.y

    def put(self, x, y):
        self.x, self.y = x, y

    def fence(self, box):
        self.box = box


class FakeMac:
    """macOS 마우스 잡기 대신 (platform/mac/pointer.py 와 같은 함수)"""
    def __init__(self, ok=True):
        self.ok, self.moves, self.freed = ok, [], 0

    def hold(self):
        return self.ok

    def free(self):
        self.freed += 1

    def delta(self):
        return self.moves.pop(0) if self.moves else 0.0


class PointerTest(unittest.TestCase):
    def test_mac_reads_delta_and_frees(self):
        """macOS: 커서를 옮기지 않고 움직인 양만 읽음. 놓으면 커서를 되돌림. 잡지 못하면 바로 놓음"""
        w = QWidget()
        self.addCleanup(w.deleteLater)
        w.show()
        p = Pointer(w)
        self.assertIsNone(p.mac)                # 화면 없는 실행(offscreen)에서는 어느 운영체제든 진짜 커서를 건드리지 않음
        p.win, p.mac = None, FakeMac()
        p.grab()
        self.assertTrue(p.held)
        p.mac.moves = [7.0, -3.0]
        self.assertEqual([p.take(), p.take(), p.take()], [7.0, -3.0, 0.0])
        p.release()
        self.assertEqual(p.mac.freed, 1)
        self.assertNotEqual(w.cursor().shape(), Qt.BlankCursor)
        p.mac = FakeMac(ok=False)
        p.grab()
        self.assertFalse(p.held)
        self.assertNotEqual(w.cursor().shape(), Qt.BlankCursor)
        self.assertEqual(p.take(), 0.0)

    def test_windows_reads_real_dots_and_stays_inside(self):
        """좌우로 천천히 움직여도 같은 양으로 읽고, 커서는 마당 안에 가둠. 놓으면 풂"""
        w = QWidget()
        self.addCleanup(w.deleteLater)
        w.resize(401, 301)
        w.show()
        s = FakeScreen()
        p = Pointer(w)
        p.win = s
        p.grab()
        self.assertEqual(p.take(), 0.0)
        left, top, right, bottom = s.box
        self.assertTrue(left < s.x < right and top < s.y < bottom)
        self.assertLessEqual(right - left, 401 * w.devicePixelRatioF())
        for step in (1, -1, 2, -2):
            got = 0
            for _ in range(60):
                s.x += step
                got += p.take()
            self.assertEqual(got, step * 60)
        p.release()
        self.assertIsNone(s.box)

    def test_reads_only_the_movement(self):
        """커서를 가운데로 되돌려 놓고 움직인 양만 읽음. 놓으면 0"""
        w = QWidget()
        self.addCleanup(w.deleteLater)
        w.resize(400, 300)
        w.move(100, 100)
        w.show()
        p = Pointer(w)
        self.assertEqual(p.take(), 0.0)
        p.grab()
        self.assertEqual(p.take(), 0.0)
        QCursor.setPos(QPoint(*p.base) + QPoint(30, 12))
        self.assertEqual(p.take(), 30.0)
        self.assertEqual((QCursor.pos().x(), QCursor.pos().y()), p.base)
        self.assertEqual(p.take(), 0.0)
        self.assertEqual(w.cursor().shape(), Qt.BlankCursor)
        p.release()
        p.release()
        self.assertNotEqual(w.cursor().shape(), Qt.BlankCursor)
        self.assertEqual(p.take(), 0.0)


class PickTest(NightFarmUICase):
    def test_pick_with_click_and_digit(self):
        _, _, v = self.started()
        self.clear_wave(v)
        w = v.world
        self.assertEqual(len(w.offers), 3)
        self.assertFalse(v.pointer.held)
        v.pick_t = 1.0
        second = w.offers[1]
        c = card_rect(1).center()
        v.point(c)
        self.assertEqual(v.hover, 1)
        v.field.grab()                                      # 강화 화면이 그려짐
        QTest.mouseClick(v.field, Qt.LeftButton, pos=c)
        self.assertEqual(w.owned, {second: 1})
        self.assertEqual(w.state, "play")
        self.assertFalse(v.fire)
        self.assertTrue(v.pointer.held)
        self.clear_wave(v)
        v.pick_t = 1.0
        third = w.offers[2]
        QTest.keyClick(v.field, Qt.Key_3)
        self.assertEqual(w.owned.get(third), 2 if third == second else 1)

    def test_pick_ignores_held_click(self):
        """쏘던 손으로 바로 누른 것은 강화를 고르지 않음"""
        _, _, v = self.started()
        QTest.mousePress(v.field, Qt.LeftButton)
        self.clear_wave(v)
        self.assertFalse(v.fire)
        v.pick_t = 0.1
        QTest.mouseClick(v.field, Qt.LeftButton, pos=card_rect(0).center())
        QTest.keyClick(v.field, Qt.Key_1)
        self.assertEqual(v.world.state, "pick")
        self.assertEqual(v.world.owned, {})

    def test_click_outside_cards_does_nothing(self):
        _, _, v = self.started()
        self.clear_wave(v)
        v.pick_t = 1.0
        QTest.mouseClick(v.field, Qt.LeftButton, pos=QPoint(5, 5))
        self.assertEqual(v.world.state, "pick")

    def test_pause_while_picking(self):
        _, _, v = self.started()
        self.clear_wave(v)
        v.pause()
        v.pick_t = 1.0
        v.resume()
        v.timer.stop()
        self.assertFalse(v.pointer.held)                    # 고르는 중에는 마우스를 잡지 않음
        self.assertEqual(v.world.state, "pick")


class SizeTest(NightFarmUICase):
    def test_big_only_in_game(self):
        win, aw, v = self.open_game()
        self.assertEqual(v.field.width(), ARCADE_W)
        small = aw.size()
        with mock.patch.object(V.NightFarmView, "can_big", lambda self: True):
            v.toggle_big()
            APP.processEvents()
            self.assertEqual((v.field.width(), v.field.height()), (960, 800))
            self.assertGreaterEqual(aw.width(), 960)
            self.assertTrue(win.ctl.switch("arcade_big"))
            v.field.grab()
            v.begin()
            v.timer.stop()
            v.finish()                                      # 결과 화면은 원래 크기
            APP.processEvents()
            self.assertEqual(aw.size(), small)
            self.assertTrue(win.ctl.switch("arcade_big"))   # 고른 것은 기억함
            aw.play(GID)
            v.timer.stop()
            APP.processEvents()
            self.assertEqual(v.field.width(), 960)
            aw.show_list()
            APP.processEvents()
            self.assertEqual(aw.size(), small)

    def test_big_blocked_on_small_screen(self):
        win, _, v = self.open_game()
        with mock.patch.object(V.NightFarmView, "can_big", lambda self: False):
            v.set_big(False)
            self.assertFalse(v.big_btn.isEnabled())
            v.toggle_big()
        self.assertEqual(v.field.width(), ARCADE_W)
        self.assertFalse(win.ctl.switch("arcade_big"))

    def test_big_is_per_computer(self):
        self.assertIn("arcade_big", NOT_EXPORTED)
        self.assertIn("arcade_big", KEEP_ON_IMPORT)

    def test_other_games_stay_small(self):
        _, aw, v = self.open_game()
        with mock.patch.object(V.NightFarmView, "can_big", lambda self: True):
            v.toggle_big()
            aw.show_list()
            aw.play("whack")
            aw.view.timer.stop()
            APP.processEvents()
            self.assertLess(aw.width(), 600)
            self.assertIsNotNone(aw.arcade.run)             # 다른 게임은 지금처럼 [시작]에서 판을 엶

    def test_slow_computer_draws_half(self):
        _, _, v = self.started()
        for _ in range(V.SLOW_FRAMES):
            v.watch(0.005)
        APP.processEvents()
        self.assertFalse(v.scene.low)
        for _ in range(V.SLOW_FRAMES):
            v.watch(0.020)
        APP.processEvents()
        self.assertTrue(v.scene.low)
        v.field.grab()
        v.finish()
        v.start()                                           # 다음 판은 다시 원래 해상도로
        v.timer.stop()
        self.assertFalse(v.scene.low)


class TextTest(unittest.TestCase):
    def test_texts(self):
        from ssalmeok.core.arcade.night_farm.tonight import tonight
        self.assertEqual(T.night_title(DAY), "12월 17일의 밤")
        info = T.intro(tonight(DAY))
        self.assertEqual((info["map"], info["rule"], info["mult"], info["boss"]), ("헛간 마당", "짙은 안개", "점수 ×1.2", "녹슨 콤바인"))
        self.assertEqual(T.combo_text(1, 1), "")
        self.assertEqual(T.combo_text(4, 1), "콤보 4")
        self.assertEqual(T.combo_text(12, 3), "콤보 12 ×3")
        self.assertEqual(T.ammo_text(-1), "∞")
        self.assertEqual(T.owned_line({"pump": 2, "wisp": 1}), "빠른 손 2 · 도깨비불 1")
        self.assertEqual(T.offer_cards(["pump"], {"pump": 1}), [("pump", "빠른 손", "산탄총 간격 -15%", 1, 3)])
        self.assertEqual(T.wave_text(0), f"웨이브 1 / {B.LAST_WAVE}")


if __name__ == "__main__":
    unittest.main()
