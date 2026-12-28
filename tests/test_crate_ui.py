"""딱 열 상자의 움직임 계산(view/crate.py), 화면(ui/windows/arcade/crate.py)과 오락실 창 연결 테스트 (offscreen, 가짜 서버, 임시 저장 폴더):
드래그로 거두기, 상자가 나는 동안에도 고르기, 섞기, 멈춤, 끝과 나가기, 해 보기, 크게, 글꼴, 그림 파일."""
import random
import unittest
from unittest import mock

from test_arcade_ui import ArcadeUICase, texts
from test_window import APP

from PySide6.QtCore import QEvent, QPoint, Qt  # noqa: E402
from PySide6.QtGui import QFontMetrics, QImage, QKeyEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QPushButton  # noqa: E402

from ssalmeok.core.arcade.crate import check  # noqa: E402
from ssalmeok.core.arcade.crate.world import SIZE, Crop, moves  # noqa: E402
from ssalmeok.core.balance import crate as B  # noqa: E402
from ssalmeok.core.balance.cosmetics import FONTS  # noqa: E402
from ssalmeok.paths import resource_path  # noqa: E402
from ssalmeok.ui.theme.style import register_fonts  # noqa: E402
from ssalmeok.ui.windows.arcade import crate as C  # noqa: E402
from ssalmeok.view import crate as T  # noqa: E402

GID = "crate"
MONDAY = "2027-01-04"


class MotionTest(unittest.TestCase):
    def test_everything_settles_in_place(self):
        """움직임이 끝나면 칸의 제자리·원래 크기·반듯함 (멈춘 그림으로 바뀔 때 튀지 않음)"""
        rest = (0, 0, 1, 1, 0)
        for name, got in (("drop", T.drop(T.DROP, 300)), ("fall", T.fall(T.FALL_WAIT + T.fall_seconds(3), 3, 32)),
                          ("mix", T.mix(T.MIX_FLY, 90, -60, 0.5)), ("ripen", T.ripen(T.RIPE_POP))):
            for a, b in zip(got, rest):
                self.assertAlmostEqual(a, b, places=6, msg=name)

    def test_starts_where_it_was(self):
        self.assertIsNone(T.drop(-0.01, 300))
        self.assertAlmostEqual(T.drop(0, 300)[1], -300)
        self.assertAlmostEqual(T.fall(0, 2, 32)[1], -64)                # 상자가 튀어나오는 동안 제자리에 있다가
        self.assertAlmostEqual(T.mix(0, 90, -60, 0.5)[0], 90)
        self.assertAlmostEqual(T.mix(0, 90, -60, 0.5)[1], -60)

    def test_fits_in_rule_times(self):
        """판을 까는 움직임은 INTRO, 섞는 움직임은 MIX_SECONDS 안에 끝나 바로 고를 수 있음"""
        self.assertLessEqual(T.deal_delay(B.COLS - 1, 0, B.ROWS) + 0.02 + T.DROP, B.INTRO)
        self.assertLessEqual(T.MIX_WAIT + 0.16 + T.MIX_FLY, B.MIX_SECONDS)
        self.assertLessEqual(5 * T.JUMP_GAP + T.JUMP, T.FLY)             # 작물이 다 들어간 뒤 날아감

    def test_crate_flies_to_score(self):
        x, y, s, _, lid = T.crate_box(T.CRATE, 100, 300, C.SCORE_AT, False)
        self.assertAlmostEqual(x, C.SCORE_AT[0])
        self.assertAlmostEqual(y, C.SCORE_AT[1])
        self.assertAlmostEqual(s, 0.5)
        self.assertEqual(lid, 1)
        self.assertEqual(T.crate_box(0.3, 100, 300, C.SCORE_AT, False)[4], 0)       # 작물이 뛰어드는 동안 열려 있음

    def test_pile(self):
        self.assertEqual(T.pile(0), [])
        self.assertEqual(len(T.pile(17)), 17)
        self.assertEqual(len(T.pile(500)), T.PILE_MAX)
        self.assertEqual([r for _, r in T.pile(500)].count(0), 7)
        for n in (1, 8, 28):
            for row in {r for _, r in T.pile(n)}:
                self.assertAlmostEqual(sum(c for c, r in T.pile(n) if r == row), 0)        # 줄마다 가운데

    def test_best_line(self):
        self.assertEqual(T.best_line(5, None), "")
        self.assertEqual(T.best_line(5, 1200), "최고 1,200")
        self.assertEqual(T.best_line(1201, 1200), T.NEW_BEST)


class CrateUICase(ArcadeUICase):
    def started(self, day=MONDAY, best=None, ready=True):
        """오락실 창에서 보통 길(play)로 판을 시작. 시간은 시험이 advance 로만 보냄"""
        win = self.window()
        aw = self.open(win)
        aw.best[GID] = best
        v = aw.view_for(GID)
        self.day = day
        v.today = lambda: self.day
        aw.arcade.begin = mock.Mock()
        aw.play(GID, rng=random.Random(1))
        v.timer.stop()
        APP.processEvents()
        if ready:
            self.run_for(v, B.INTRO + 0.1)
        return win, aw, v

    @staticmethod
    def run_for(v, seconds, dt=0.05):
        for _ in range(round(seconds / dt)):
            v.advance(dt)

    @staticmethod
    def at(v, cell, dx=0, dy=0):
        x, y = C.middle(cell[1] * B.COLS + cell[0])
        return QPoint(round((x + dx) * v.field.k), round((y + dy) * v.field.k))

    def drag(self, v, rect, release=True):
        a, b = self.at(v, rect[:2]), self.at(v, rect[2:])
        QTest.mousePress(v.field, Qt.LeftButton, pos=a)
        QTest.mouseMove(v.field, b)
        v.on_drag(v.field.cell(b))                                  # offscreen 에서는 누른 채 움직임이 오지 않을 수 있음
        if release:
            QTest.mouseRelease(v.field, Qt.LeftButton, pos=b)

    @staticmethod
    def move(v):
        return next(moves(v.world.cells))[1]

    @staticmethod
    def rows(v, rows):
        """왼쪽 위에 이 숫자만 남김 (오른쪽 아래에 묶을 수 있는 한 쌍)"""
        w = v.world
        w.cells = [None] * SIZE
        for y, row in enumerate(rows):
            for x, n in enumerate(row):
                w.cells[y * B.COLS + x] = Crop(n) if n else None
        w.cells[-1], w.cells[-2] = Crop(5), Crop(5)


class PlayTest(CrateUICase):
    def test_drag_takes_ten(self):
        _, _, v = self.started()
        self.rows(v, [[4, 6]])
        self.drag(v, (0, 0, 1, 0), release=False)
        self.assertIsNotNone(v.ok_at)
        QTest.mouseRelease(v.field, Qt.LeftButton, pos=self.at(v, (1, 0)))
        self.assertEqual((v.world.score, v.world.crates), (2, 1))
        self.assertIsNone(v.sel)
        self.assertEqual(len(v.fly), 1)                             # 연출은 다음 화면을 기다리지 않고 바로 시작
        self.assertEqual(v.shown, 0)
        self.run_for(v, T.CRATE + 0.1)
        self.assertEqual((v.shown, v.fly), (2, []))

    def test_wrong_drag_shakes_and_keeps(self):
        _, _, v = self.started()
        self.rows(v, [[4, 5]])
        self.drag(v, (0, 0, 1, 0))
        self.assertEqual(v.world.score, 0)
        self.assertEqual([m[2] for m in v.marks], [False])
        QTest.mouseClick(v.field, Qt.LeftButton, pos=self.at(v, (0, 0)))        # 한 칸만 누른 것은 틀린 것이 아님
        self.assertEqual(len(v.marks), 1)

    def test_drag_any_direction_and_outside(self):
        """오른쪽 아래에서 왼쪽 위로도, 판 밖까지 끌어도 가장 가까운 칸으로"""
        _, _, v = self.started()
        self.rows(v, [[4, 0], [0, 6]])
        self.drag(v, (1, 1, 0, 0))
        self.assertEqual(v.world.score, 2)
        self.assertEqual(v.field.cell(QPoint(0, 0)), (0, 0))
        self.assertEqual(v.field.cell(QPoint(C.FIELD_W - 1, C.FIELD_H + 50)), (B.COLS - 1, B.ROWS - 1))
        self.assertEqual(v.field.cell(QPoint(-90, 200)), (0, 5))

    def test_next_drag_while_crate_flies(self):
        """거둔 상자가 나는 동안에도 다음 것을 거둘 수 있음"""
        _, _, v = self.started()
        for n in range(1, 4):
            self.drag(v, self.move(v))
            self.assertEqual(v.world.crates, n)
            v.advance(0.05)
        self.assertEqual(len(v.fly), 3)
        self.run_for(v, 1.2)
        self.assertEqual(v.shown, v.world.score)

    def test_right_click_and_intro_do_nothing(self):
        _, _, v = self.started(ready=False)
        QTest.mousePress(v.field, Qt.LeftButton, pos=self.at(v, (0, 0)))
        self.assertIsNone(v.sel)                                    # 까는 중에는 고르지 못함
        self.run_for(v, B.INTRO + 0.1)
        QTest.mousePress(v.field, Qt.RightButton, pos=self.at(v, (0, 0)))
        self.assertIsNone(v.sel)

    def test_sum_is_not_shown(self):
        """고르는 동안 지금 합을 알려 주는 글자가 없음"""
        _, aw, v = self.started()
        self.rows(v, [[4, 3]])
        self.drag(v, (0, 0, 1, 0), release=False)
        self.assertEqual(v.texts, [])
        self.assertNotIn("7", texts(aw))

    def test_sel_turns_green_only_at_ten(self):
        _, _, v = self.started()
        self.rows(v, [[4, 6, 1]])
        self.drag(v, (0, 0, 1, 0), release=False)
        self.assertIsNotNone(v.ok_at)
        v.on_drag((2, 0))
        self.assertIsNone(v.ok_at)
        v.on_drag((1, 0))
        self.assertIsNotNone(v.ok_at)

    def test_mix_drops_selection_and_moves_crops(self):
        _, _, v = self.started()
        self.rows(v, [[4, 6, 1, 2, 9]])
        v.world.cells[-1] = v.world.cells[-2] = None
        self.drag(v, (0, 0, 1, 0))
        self.assertEqual(v.world.state, "mix")
        left = v.world.left
        self.run_for(v, B.STUCK_WAIT + 0.1)
        self.assertEqual(v.T - v.mixed < 0.2, True)
        self.assertEqual(len(v.anim), 3)
        self.assertFalse(v.field.grab().isNull())
        self.drag(v, (2, 0, 3, 0), release=False)
        self.assertIsNone(v.sel)
        self.run_for(v, B.MIX_SECONDS + 0.1)
        self.assertEqual(v.world.state, "play")
        self.assertAlmostEqual(v.world.left, left, delta=0.2)

    def test_clock_text_when_crate_lands(self):
        _, _, v = self.started()
        self.rows(v, [[4, 6]])
        v.world.cells[0].clock = True
        self.drag(v, (0, 0, 1, 0))
        self.run_for(v, T.CRATE + 0.1)
        self.assertIn("+3초", [q[0] for q in v.texts])

    def test_parts_are_capped(self):
        _, _, v = self.started()
        for _ in range(50):
            v.puff(100, 100, 30, C.STAR, 50, 50, 1, 100)
        self.assertEqual(len(v.parts), C.PARTS_MAX)

    def test_long_frame_is_capped(self):
        _, _, v = self.started()
        left = v.world.left
        v.advance(5.0)
        self.assertAlmostEqual(v.world.left, left - C.MAX_FRAME)

    def test_rule_fixed_at_start(self):
        """판 도중 자정이 지나도 규칙은 그대로, 다음 판은 새 날의 규칙"""
        _, aw, v = self.started()
        first = v.world.rule.id
        self.day = "2027-01-05"
        self.run_for(v, 0.5)
        self.assertEqual(v.world.rule.id, first)
        aw.play(GID, rng=random.Random(1))
        v.timer.stop()
        self.assertNotEqual(v.world.rule.id, first)


class FlowTest(CrateUICase):
    def finish_time(self, v, limit=400):
        v.world.left = 0.05
        for _ in range(limit):
            if not v.running:
                return
            v.advance(0.05)
        self.fail("끝나지 않음")

    def test_end_sends_score_once(self):
        _, aw, v = self.started()
        aw.arcade.end = mock.Mock()
        for _ in range(3):
            self.drag(v, self.move(v))
            v.advance(0.05)
        self.finish_time(v)
        aw.arcade.end.assert_called_once()
        gid, score, counts, seconds = aw.arcade.end.call_args[0]
        self.assertEqual((gid, score, counts), (GID, v.world.score, {"crates": 3}))
        self.assertIsNone(check(score, counts, seconds, {"max_bps": 2}))

    def test_leaving_at_end_still_sends(self):
        """끝 연출 중에 나가거나 창을 닫아도 점수를 보냄, 묻지 않음"""
        _, aw, v = self.started()
        aw.arcade.end = mock.Mock()
        aw.confirm = mock.Mock()
        v.world.left = 0.05
        self.run_for(v, 0.3)
        self.assertTrue(v.settled())
        v.pause()
        self.assertFalse(v.paused)
        v.quit_asked.emit()
        aw.confirm.assert_not_called()
        aw.arcade.end.assert_called_once()

    def test_click_skips_end_only_after_pile(self):
        """시간이 끝나는 순간의 누름으로 끝 장면이 지나가지 않음"""
        _, _, v = self.started()
        v.world.left = 0.05
        self.run_for(v, 0.2)
        QTest.mouseClick(v.field, Qt.LeftButton, pos=QPoint(100, 100))
        self.assertTrue(v.running)
        self.run_for(v, T.missed_seconds(T.MISSED_MAX) + 0.1)
        QTest.mouseClick(v.field, Qt.LeftButton, pos=QPoint(100, 100))
        self.assertTrue(v.running)                                  # 상자를 쌓는 중에도 아직
        self.run_for(v, T.end_seconds(0) + 0.2)
        QTest.mouseClick(v.field, Qt.LeftButton, pos=QPoint(100, 100))
        self.assertFalse(v.running)

    def test_missed_places_shown_then_pile(self):
        """시간이 끝나면 10을 만들 수 있었던 곳이 하나씩 나타나고, 그다음 상자를 쌓음"""
        _, aw, v = self.started()
        self.assertEqual((v.missed, v.revealed()), ([], []))
        v.world.left = 0.05
        self.run_for(v, 0.2)
        self.assertEqual(len(v.missed), T.MISSED_MAX)
        self.assertEqual(v.revealed(), [])
        self.run_for(v, T.missed_at(1))
        self.assertIn(len(v.revealed()), (1, 2))
        self.run_for(v, T.missed_at(T.MISSED_MAX - 1))
        self.assertEqual([r for r, _ in v.revealed()], v.missed)
        self.assertEqual(v.end_t, 0)
        self.shot(aw, "crate_missed")
        self.assertFalse(v.field.grab().isNull())
        self.run_for(v, T.MISSED_HOLD + 0.3)
        self.assertGreater(v.end_t, 0)
        self.assertTrue(v.running)
        self.run_for(v, 0.5)
        shot, plain = v.field.grab().toImage(), v.field.background().toImage()       # 푯말이 남지 않고 규칙 줄로 돌아옴
        self.assertEqual([(x, y) for x in range(20, C.TEXT_RIGHT - 10, 3) for y in range(4, 26, 3)
                          if shot.pixelColor(x, y) != plain.pixelColor(x, y)], [])

    def test_click_skips_missed_places(self):
        """다 보인 뒤에는 눌러서 상자 쌓기로 넘어감. 다 보이기 전의 누름으로는 넘어가지 않음"""
        _, _, v = self.started()
        v.world.left = 0.05
        self.run_for(v, 0.6)
        v.on_press((3, 3))
        self.assertLess(v.miss_t, T.missed_at(T.MISSED_MAX - 1))
        self.run_for(v, T.missed_at(T.MISSED_MAX - 1) + T.MISSED_SKIP)
        v.on_press((3, 3))
        self.assertEqual(v.miss_t, T.missed_seconds(T.MISSED_MAX))
        self.run_for(v, 0.1)
        self.assertGreater(v.end_t, 0)

    def test_nothing_missed(self):
        """남은 곳이 없으면 바로 상자 쌓기"""
        _, _, v = self.started()
        v.world.cells = [None] * SIZE
        v.world.left = 0.05
        self.run_for(v, 0.2)
        self.assertEqual(v.missed, [])
        self.assertGreater(v.end_t, 0)

    def test_time_up_while_dragging(self):
        _, _, v = self.started()
        self.drag(v, self.move(v), release=False)
        v.world.left = 0.05
        self.run_for(v, 0.2)
        self.assertIsNone(v.sel)
        v.on_release()
        self.assertEqual(v.world.score, 0)

    def test_quit_asks_and_drops_run(self):
        _, aw, v = self.started()
        aw.arcade.end, aw.arcade.cancel = mock.Mock(), mock.Mock()
        aw.confirm = mock.Mock(return_value=False)
        v.quit_asked.emit()
        v.timer.stop()
        self.assertTrue(v.running and not v.paused)
        aw.confirm = mock.Mock(return_value=True)
        v.quit_asked.emit()
        self.assertFalse(v.running)
        aw.arcade.cancel.assert_called()
        aw.arcade.end.assert_not_called()

    def test_pause_hides_board_and_resume_click_only_resumes(self):
        _, aw, v = self.started()
        self.drag(v, self.move(v), release=False)
        left = v.world.left
        QTest.keyClick(v.field, Qt.Key_Escape)
        self.assertTrue(v.paused)
        self.assertIsNone(v.sel)
        self.run_for(v, 1)
        self.assertEqual(v.world.left, left)
        shot = v.field.grab().toImage()
        x, y = 40, 60
        self.assertEqual(shot.pixelColor(x, y), shot.pixelColor(x + C.CELL, y))         # 판이 보이지 않음
        self.shot(aw, "crate_pause")
        QTest.mousePress(v.field, Qt.LeftButton, pos=QPoint(20, 380))
        v.timer.stop()
        self.assertFalse(v.paused)
        self.assertIsNone(v.sel)

    def test_esc_twice_keeps_window(self):
        _, aw, v = self.started()
        QTest.keyClick(v.field, Qt.Key_Escape)
        QTest.keyClick(v.field, Qt.Key_Escape)
        v.timer.stop()
        self.assertTrue(v.running and not v.paused and aw.isVisible())
        APP.sendEvent(v.field, QKeyEvent(QEvent.KeyPress, Qt.Key_Escape, Qt.NoModifier, "", True))        # 꾹 누름
        self.assertFalse(v.paused)

    def test_limit_ends_with_score(self):
        _, aw, v = self.started()
        aw.arcade.end = mock.Mock()
        self.assertEqual(v.limit.interval(), 110 * 60 * 1000)
        self.drag(v, self.move(v))
        v.pause()
        v.limit.timeout.emit()
        aw.arcade.end.assert_called_once()

    def test_new_best(self):
        _, _, v = self.started(best=1)
        self.assertEqual(v.best_lbl.text(), "최고 1")
        self.drag(v, self.move(v))
        v.advance(0.05)
        self.assertEqual(v.best_lbl.text(), T.NEW_BEST)
        v.world.left = 0.05
        self.run_for(v, T.missed_seconds(T.MISSED_MAX) + T.end_seconds(1) + 0.4)
        self.assertTrue(v.cheered)
        self.assertFalse(v.field.grab().isNull())

    def test_forget_frees(self):
        _, aw, v = self.started()
        v.field.grab()
        aw.close()
        self.assertIsNone(v.world)
        self.assertEqual((C._ART, C._BAKED), ({}, {}))
        self.assertFalse(v.field.grab().isNull())


class TrialTest(CrateUICase):
    def test_debug_buttons_and_every_rule_paints(self):
        """디버그 창의 일곱 규칙 버튼이 그 규칙으로 열고, 순위에 들어가지 않으며, 여러 순간이 그려짐"""
        win, aw, v = self.started(best=10)
        win.debug = True
        aw.arcade.begin.reset_mock()
        win.open_debug()
        APP.processEvents()
        buttons = {b.text(): b for b in win.debug_win.findChildren(QPushButton)}
        for rid in B.RULE_IDS:
            buttons[B.RULES[rid]["name"]].click()
            APP.processEvents()
            v.timer.stop()
            self.assertEqual(v.world.rule.id, rid)
            self.assertIsNone(v.best_score)
            self.run_for(v, 0.4)
            self.assertFalse(v.field.grab().isNull())
            self.run_for(v, 0.8)
            for _ in range(8):
                self.drag(v, self.move(v))
                self.run_for(v, 0.3)
            self.shot(aw, f"crate_{rid}")
            self.assertFalse(v.field.grab().isNull())
            v.world.left = 5.5
            self.run_for(v, 0.3)
            self.assertFalse(v.field.grab().isNull())
            v.world.left = 0.05
            self.run_for(v, 1.0)
            self.shot(aw, f"crate_{rid}_end")
            self.assertFalse(v.field.grab().isNull())
        aw.arcade.begin.assert_not_called()

    def test_only_in_debug(self):
        _, aw, v = self.started()
        aw.play_trial("clock", GID)
        aw.play(GID, trial="clock")
        v.timer.stop()
        self.assertIsNone(v.trial)


class SizeTest(CrateUICase):
    def big(self, fits=True):
        p = mock.patch.object(C.CrateView, "can_big", lambda self: fits)
        p.start()
        self.addCleanup(p.stop)

    def test_big_drag_and_fold(self):
        self.big()
        win, aw, v = self.started()
        QTest.mouseClick(v.big_btn, Qt.LeftButton)
        APP.processEvents()
        self.assertEqual((v.field.width(), v.field.height()), (C.FIELD_W * 2, C.FIELD_H * 2))
        self.assertTrue(win.ctl.switch("arcade_big"))
        self.rows(v, [[4, 6]])
        self.drag(v, (0, 0, 1, 0))
        self.assertEqual(v.world.score, 2)
        self.shot(aw, "crate_big")
        self.assertFalse(v.field.grab().isNull())
        aw.show_list()
        self.assertEqual(v.field.width(), C.FIELD_W)

    def test_big_blocked_on_small_screen(self):
        self.big(False)
        _, _, v = self.started()
        self.assertFalse(v.big_btn.isEnabled())
        v.toggle_big()
        self.assertFalse(v.big)


class FontTest(CrateUICase):
    def test_rule_line_and_digits_fit_every_font(self):
        """모든 글꼴·규칙에서 규칙 줄이 점수판에 닿지 않고 설명이 잘리지 않으며, 숫자가 칸을 벗어나지 않음"""
        register_fonts()
        _, _, v = self.started()
        for f in FONTS:
            v.font_id = lambda fid=f["id"]: fid
            for rid in B.RULE_IDS:
                v.world.rule = type(v.world.rule)(MONDAY, rid)
                nf, df, w, desc = v.field.rule_fonts()
                self.assertEqual(desc, B.RULES[rid]["desc"], (f["id"], rid))
                self.assertLessEqual(C.BOARD.x() + w + 10 + QFontMetrics(df).horizontalAdvance(desc), C.TEXT_RIGHT, (f["id"], rid))
            digit = QFontMetrics(v.field.font(11))
            self.assertLessEqual(digit.horizontalAdvance("8"), 2 * (C.CELL / 2 + C.PAD - 10), f["id"])
            self.assertFalse(v.field.grab().isNull())


    def test_window_keeps_size_every_font(self):
        """맵의 말풍선과 게임 화면이 어느 글꼴로도 잘리지 않고, 목록과 창 크기가 같음"""
        register_fonts()
        win, aw, v = self.started(best=999_999)
        fonts = [f["id"] for f in FONTS if f["ok"]]
        self.assertGreater(len(fonts), 1)
        with mock.patch.object(win.ctl, "look_ids", lambda: (win.ctl.game.farm["skin"], self.fid)):
            for self.fid in fonts:
                aw.show_list()
                aw.pick(GID)
                APP.processEvents()
                size = aw.size()
                aw.play(GID, rng=random.Random(1))
                v.timer.stop()
                APP.processEvents()
                self.assertEqual(aw.size(), size, self.fid)
                for x in (v.best_lbl, v.big_btn):
                    self.assertGreaterEqual(x.width(), x.sizeHint().width(), self.fid)


class ArtTest(unittest.TestCase):
    """그림 파일 (만든 방법 docs/crate-art/)"""

    def test_sizes(self):
        for name, size in (("box", (18, 12)), ("lid", (20, 6)), ("box_gold", (18, 12)), ("lid_gold", (20, 6)), ("stone", (16, 16)),
                           ("clock", (9, 9)), ("icon", (32, 32))):
            im = QImage(resource_path(f"arcade/crate/{name}.png"))
            self.assertEqual((im.width(), im.height()), size, name)
        im = QImage(resource_path("arcade/crate/cabinet.png"))
        self.assertTrue(0 < im.width() <= 72 and 0 < im.height() <= 80)
        self.assertEqual(im.pixelColor(0, 0).alpha(), 0)

    def test_crops_exist(self):
        self.assertEqual(len(C.CROPS), B.GOLD)
        for name in C.CROPS:
            im = QImage(resource_path(f"images/{name}_4_harvest.png"))
            self.assertEqual((im.width(), im.height()), (16, 16), name)


if __name__ == "__main__":
    unittest.main()
