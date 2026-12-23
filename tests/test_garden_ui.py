"""또르르 텃밭 화면(ui/windows/arcade/garden.py)과 오락실 창 연결 테스트 (offscreen, 가짜 서버, 임시 저장 폴더):
마우스·키보드로 놓기, 멈춤, 긴 프레임, 날짜 규칙, 110분, 끝과 나가기, 글꼴."""
import random
import unittest
from unittest import mock

from test_arcade_ui import ArcadeUICase, texts
from test_window import APP

from PySide6.QtCore import QEvent, QPoint, QRect, Qt  # noqa: E402
from PySide6.QtGui import QKeyEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QLabel  # noqa: E402

from ssalmeok.core.arcade.garden import COUNT_KEYS, check  # noqa: E402
from ssalmeok.core.balance import garden as B  # noqa: E402
from ssalmeok.core.balance.cosmetics import FONTS  # noqa: E402
from ssalmeok.ui.theme.style import register_fonts  # noqa: E402
from ssalmeok.ui.windows.arcade import garden as G  # noqa: E402
from ssalmeok.view import garden as T  # noqa: E402

GID = "garden"
PLAIN, TILT = "2027-01-04", "2027-01-07"        # 보통 밭인 날, 기운 밭인 날
CFG = {"max_dps": B.DPS_DEFAULT}


class GardenUICase(ArcadeUICase):
    def started(self, day=PLAIN, best=None):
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
        return win, aw, v

    @staticmethod
    def run_for(v, seconds):
        for _ in range(round(seconds / 0.05)):
            v.advance(0.05)

    @staticmethod
    def at(v, x):
        """텃밭 안 x 를 마당 위 자리로"""
        return QPoint(round(v.field.left() + x), 200)

    @staticmethod
    def key(v, kind, key, repeat=False):
        APP.sendEvent(v.field, QKeyEvent(kind, key, Qt.NoModifier, "", repeat))

    def overflow(self, v):
        """배추를 선 위까지 쌓아 넘치게 함 (서로 다른 종류라 합쳐지지 않게)"""
        for i in range(5):
            v.world.put(8 if i % 2 else 9, 130, 260 - 125 * i)
        for _ in range(400):
            v.advance(0.05)
            if v.world.state != "play":
                return
        self.fail("넘치지 않음")


class PlayTest(GardenUICase):
    def test_click_drops_at_mouse(self):
        _, _, v = self.started()
        kind = v.world.now
        QTest.mouseClick(v.field, Qt.LeftButton, pos=self.at(v, 70))
        self.assertEqual(v.world.drops, 1)
        (_, x, _, _, _, k), = v.world.balls()
        self.assertEqual((round(x), k), (70, kind))

    def test_right_click_does_nothing(self):
        _, _, v = self.started()
        QTest.mouseClick(v.field, Qt.RightButton, pos=self.at(v, 70))
        self.assertEqual(v.world.drops, 0)

    def test_mouse_outside_plot_is_clamped(self):
        """텃밭 밖(오른쪽 칸)에서 눌러도 밭 안 끝에 놓임"""
        _, _, v = self.started()
        r = B.RADII[v.world.now]
        QTest.mouseClick(v.field, Qt.LeftButton, pos=QPoint(G.FIELD_W - 4, 200))
        self.assertAlmostEqual(v.world.balls()[0][1], B.W - r, delta=0.01)

    def test_arrows_move_and_space_drops(self):
        _, _, v = self.started()
        x = v.aim
        self.key(v, QEvent.KeyPress, Qt.Key_Left)
        self.run_for(v, 0.2)
        self.assertAlmostEqual(v.aim, x - G.MOVE_SPEED * 0.2, delta=0.01)
        self.key(v, QEvent.KeyRelease, Qt.Key_Left)
        x = v.aim
        self.run_for(v, 0.2)
        self.assertEqual(v.aim, x)
        self.key(v, QEvent.KeyPress, Qt.Key_Space)
        self.assertEqual(v.world.drops, 1)
        self.assertAlmostEqual(v.world.balls()[0][1], x, delta=0.01)

    def test_arrow_stops_at_wall(self):
        """벽에 닿은 채 오래 눌러도, 반대로 누르면 바로 움직임"""
        _, _, v = self.started()
        self.key(v, QEvent.KeyPress, Qt.Key_Right)
        self.run_for(v, 3)
        self.assertEqual(v.aim, B.W - B.RADII[v.world.now])

    def test_held_space_drops_once(self):
        _, _, v = self.started()
        self.key(v, QEvent.KeyPress, Qt.Key_Space)
        for _ in range(40):
            self.key(v, QEvent.KeyPress, Qt.Key_Space, repeat=True)
            v.advance(0.05)
        self.assertEqual(v.world.drops, 1)

    def test_resume_click_does_not_drop(self):
        _, _, v = self.started()
        self.key(v, QEvent.KeyPress, Qt.Key_Left)
        v.pause()
        self.assertTrue(v.paused)
        self.assertEqual(v.held, set())             # 멈춘 사이 뗀 키가 눌린 채로 남지 않음
        self.key(v, QEvent.KeyPress, Qt.Key_Space)
        self.assertEqual(v.world.drops, 0)
        QTest.mouseClick(v.field, Qt.LeftButton, pos=QPoint(20, 380))
        v.timer.stop()
        self.assertFalse(v.paused)
        self.assertEqual(v.world.drops, 0)

    def test_long_frame_is_capped(self):
        _, _, v = self.started()
        n = [0]
        real = v.world.step

        def step():
            n[0] += 1
            return real()
        v.world.step = step
        v.advance(5.0)
        self.assertEqual(n[0], round(B.MAX_FRAME / B.STEP))

    def test_rule_fixed_at_start(self):
        """판 도중 자정이 지나도 규칙은 그대로, 다음 판은 새 날의 규칙"""
        _, aw, v = self.started(day=TILT)
        self.assertEqual(v.world.rule.id, "tilt")
        self.day = PLAIN
        self.run_for(v, 0.5)
        self.assertEqual(v.world.rule.id, "tilt")
        self.assertIn("오늘: 기운 밭", texts(v))
        aw.play(GID, rng=random.Random(1))
        v.timer.stop()
        self.assertEqual(v.world.rule.id, "plain")
        self.assertIn("오늘: 보통 밭", texts(v))

    def test_trial_keys(self):
        """임시(작업 7에서 뺌): F5 는 도는 그림 전환, F6 은 다음 날 규칙으로 새 판"""
        _, _, v = self.started()
        self.key(v, QEvent.KeyPress, Qt.Key_F5)
        self.assertFalse(v.turning)
        v.drop()
        self.key(v, QEvent.KeyPress, Qt.Key_F6)
        v.timer.stop()
        self.assertEqual((v.world.rule.id, v.world.drops), ("slip", 0))

    def test_every_rule_paints(self):
        """일곱 규칙 모두 그려짐 (좁은 밭은 가운데에, 돌멩이 밭은 돌까지)"""
        _, aw, v = self.started()
        for i, rid in enumerate(("plain", "slip", "narrow", "tilt", "chestnut", "bounce", "stone")):
            self.day = f"2027-01-{4 + i:02d}"
            aw.play(GID, rng=random.Random(1))
            v.timer.stop()
            self.assertEqual(v.world.rule.id, rid)
            self.assertEqual(v.field.left(), G.PLOT_X + (B.W - v.world.width) / 2)
            for k in range(11):
                v.world.put(k, 40 + 17 * k, 40 + 20 * k)
            self.run_for(v, 1.0)
            self.shot(aw, f"garden_{rid}")
            self.assertFalse(v.field.grab().isNull())


class EndTest(GardenUICase):
    def test_wall_clock_limit_ends_run(self):
        """멈춘 채로도 110분 타이머가 ended 를 한 번만 보냄"""
        _, _, v = self.started()
        got = []
        v.ended.connect(lambda *a: got.append(a))
        self.assertEqual(v.limit.interval(), 110 * 60 * 1000)
        v.pause()
        self.assertTrue(v.limit.isActive())
        v.limit.timeout.emit()
        v.limit.timeout.emit()
        self.assertEqual(len(got), 1)
        self.assertFalse(v.running)
        self.assertFalse(v.limit.isActive())

    def test_ended_sends_counts_that_pass_check(self):
        _, aw, v = self.started()
        got = []
        v.ended.connect(lambda *a: got.append(a))
        rng = random.Random(3)
        for _ in range(400):                        # 정말 넘칠 때까지 놓음
            v.aim = rng.uniform(0, B.W)
            v.drop()
            for _ in range(13):
                if v.world.state == "play":
                    v.advance(0.05)
        self.assertEqual(v.world.state, "over")
        self.assertGreater(v.world.score, 0)
        self.assertEqual(got, [])                   # 바로 끝내지 않고 넘친 모습을 잠깐 보임
        self.assertTrue(v.settled())
        self.run_for(v, G.END_SECONDS + 0.1)
        (score, counts, seconds), = got
        self.assertEqual(set(counts), set(COUNT_KEYS))
        self.assertIsNone(check(score, counts, seconds, CFG))
        self.assertEqual(aw.gid, GID)

    def test_leaving_while_settled_keeps_score(self):
        """넘친 모습을 보이는 동안 [나가기]를 눌러도 묻지 않고 점수를 보냄"""
        _, aw, v = self.started()
        got = []
        v.ended.connect(lambda *a: got.append(a))
        self.overflow(v)
        aw.confirm = mock.Mock()
        aw.ask_quit()
        self.assertEqual(len(got), 1)
        aw.confirm.assert_not_called()

    def test_quit_sends_nothing(self):
        _, aw, v = self.started()
        got = []
        v.ended.connect(lambda *a: got.append(a))
        v.drop()
        aw.confirm = lambda *a, **k: True
        aw.ask_quit()
        self.assertEqual(got, [])
        self.assertFalse(v.running)
        self.assertFalse(v.limit.isActive())
        self.assertEqual(aw.page_name(), "list")


class TextTest(GardenUICase):
    def test_texts(self):
        self.assertEqual(T.chain_text(1), "")
        self.assertEqual(T.chain_text(2), "연쇄 2!")
        self.assertEqual(T.best_line(100, None), "")
        self.assertEqual(T.best_line(100, 5100), "최고 5,100")
        self.assertEqual(T.best_line(5200, 5100), "최고 기록!")

    def test_best_shown(self):
        _, _, v = self.started(best=5100)
        self.assertIn("최고 5,100", texts(v))
        v.world.score = 5200
        v.advance(0.01)
        self.assertIn("최고 기록!", texts(v))

    def test_labels_fit_every_font(self):
        """윗줄과 오른쪽 칸 글자가 어느 글꼴·어느 규칙으로도 잘리지 않고, 창 크기가 목록과 같음"""
        register_fonts()
        fonts = [f["id"] for f in FONTS if f["ok"]]
        self.assertGreater(len(fonts), 1)
        win, aw, v = self.started(best=999_998)
        for fid in fonts:
            win.ctl.game.farm["fonts"] = list(fonts)
            win.ctl.set_font(fid)
            aw.show_list()
            APP.processEvents()
            size = aw.size()
            for i in range(7):
                self.day = f"2027-01-{4 + i:02d}"
                aw.play(GID, rng=random.Random(1))
                v.timer.stop()
                v.world.score = 999_999 if i % 2 else 888_888
                v.update_labels()
                APP.processEvents()
                self.assertEqual(aw.size(), size, fid)
                for lb in v.findChildren(QLabel):
                    if not lb.isVisibleTo(v) or not lb.text():
                        continue
                    what = f"{fid} {lb.text()!r}"
                    if lb.wordWrap():
                        self.assertGreaterEqual(lb.height(), lb.heightForWidth(lb.width()), what)
                    else:
                        self.assertGreaterEqual(lb.width(), lb.sizeHint().width(), what)
                        self.assertGreaterEqual(lb.height(), lb.sizeHint().height(), what)
                    box = QRect(lb.mapTo(v, QPoint(0, 0)), lb.size())
                    self.assertTrue(v.rect().contains(box), what)


if __name__ == "__main__":
    unittest.main()
