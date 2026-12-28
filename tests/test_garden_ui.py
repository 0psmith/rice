"""또르르 텃밭 화면(ui/windows/arcade/garden.py)과 오락실 창 연결 테스트 (offscreen, 가짜 서버, 임시 저장 폴더):
마우스·키보드로 놓기, 멈춤, 긴 프레임, 날짜 규칙, 110분, 끝과 나가기, 글꼴."""
import random
import unittest
from unittest import mock

from test_arcade_ui import ArcadeUICase, texts
from test_window import APP

from PySide6.QtCore import QEvent, QPoint, QRect, Qt  # noqa: E402
from PySide6.QtGui import QImage, QKeyEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QLabel, QPushButton  # noqa: E402

from ssalmeok.core.arcade.garden import COUNT_KEYS, check  # noqa: E402
from ssalmeok.core.balance import garden as B  # noqa: E402
from ssalmeok.core.balance.cosmetics import FONTS  # noqa: E402
from ssalmeok.paths import resource_path  # noqa: E402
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
        """복숭아를 선 위까지 쌓아 넘치게 함 (서로 다른 종류라 합쳐지지 않게)"""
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
        self.assertEqual((round(x), (k,)), (70, kind))

    def test_right_click_does_nothing(self):
        _, _, v = self.started()
        QTest.mouseClick(v.field, Qt.RightButton, pos=self.at(v, 70))
        self.assertEqual(v.world.drops, 0)

    def test_mouse_outside_plot_is_clamped(self):
        """텃밭 밖(오른쪽 칸)에서 눌러도 밭 안 끝에 놓임"""
        _, _, v = self.started()
        r = B.RADII[v.world.now[0]]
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
        self.assertEqual(v.aim, B.W - B.RADII[v.world.now[0]])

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

    def test_guide_follows_still_mouse_when_crop_shrinks(self):
        """벽 옆에 마우스를 둔 채 큰 것 다음에 작은 것이 나와도 안내선·스페이스·클릭이 모두 같은 자리"""
        _, _, v = self.started()
        v.world.now, v.world.next = (4,), (0,)            # 감 다음 블루베리
        QTest.mouseMove(v.field, self.at(v, 3))
        v.on_press(3)
        self.assertEqual(v.world.now, (0,))
        self.assertEqual(v.world.clamp(v.aim), B.RADII[0])
        self.run_for(v, 1.0)
        self.key(v, QEvent.KeyPress, Qt.Key_Space)
        self.assertEqual(v.world.drops, 2)
        self.assertAlmostEqual(v.world.balls()[-1][1], B.RADII[0], delta=0.5)

    def test_esc_pauses_then_resumes(self):
        """Esc 두 번에 창이 닫혀 판을 잃지 않음 (밤의 농장·낮의 들판과 같음)"""
        _, aw, v = self.started()
        QTest.keyClick(v.field, Qt.Key_Escape)
        self.assertTrue(v.paused)
        QTest.keyClick(v.field, Qt.Key_Escape)
        v.timer.stop()
        self.assertFalse(v.paused)
        self.assertTrue(v.running)
        self.assertTrue(aw.isVisible())

    def test_double_click_on_pause_only_resumes(self):
        _, _, v = self.started()
        now = [100.0]
        v.clock = lambda: now[0]
        v.pause()
        v.on_press(100)
        now[0] += 0.15
        v.on_press(100)
        v.timer.stop()
        self.assertEqual((v.paused, v.world.drops), (False, 0))
        now[0] += 0.5
        v.on_press(100)
        self.assertEqual(v.world.drops, 1)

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
        self.assertEqual(v.field.rule_text(), "오늘: 기운 밭")
        aw.play(GID, rng=random.Random(1))
        v.timer.stop()
        self.assertEqual(v.world.rule.id, "plain")
        self.assertEqual(v.field.rule_text(), "오늘: 보통 밭")

    def test_no_trial_keys(self):
        """해 보기 때 쓰던 F5·F6 은 없음 (F6 으로 규칙을 고를 수 있으면 순위가 공평하지 않음)"""
        _, _, v = self.started()
        w = v.world
        for k in (Qt.Key_F5, Qt.Key_F6):
            self.assertFalse(v.on_key(k, True, False))
        self.assertIs(v.world, w)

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


class TrialTest(GardenUICase):
    """디버그 창에서 고른 밭을 해 보기 (아직 날짜에 나오지 않는 새 밭, 이슈 #317)"""

    def trial(self, rid):
        win, aw, v = self.started()
        win.debug = True
        aw.arcade.begin.reset_mock()
        aw.play_trial(rid)
        v.timer.stop()
        return win, aw, v

    def test_only_in_debug(self):
        """디버그 모드가 아니면 밭을 고를 수 없음 (순위가 공평하지 않음)"""
        win, aw, v = self.started()
        w = v.world
        aw.play_trial("mole")
        self.assertIs(v.world, w)
        aw.play(GID, trial="mole")
        v.timer.stop()
        self.assertEqual((v.world.rule.id, v.trial), ("plain", None))

    def test_trial_is_not_ranked(self):
        """순위 판 도중에 골라도 그 판은 버리고, 시험 판은 서버 판을 열지 않으며 끝도 서버에 보내지 않음"""
        win, aw, v = self.started(best=10)
        aw.arcade.run = {"game": GID, "id": 77, "pending": False, "end": None}       # 하던 순위 판의 서버 번호
        win.debug = True
        aw.arcade.begin.reset_mock()
        got = []
        aw.arcade.finished.connect(got.append)
        aw.play_trial("mole")
        v.timer.stop()
        self.assertEqual(v.world.rule.id, "mole")
        self.assertIsNone(aw.arcade.run)
        self.assertIsNone(v.best_score)
        v.world.score = 999
        v.finish()
        aw.arcade.begin.assert_not_called()
        [res] = got
        self.assertIn(res["mode"], ("local", "offline"))
        self.assertEqual(aw.best[GID], 10)

    def test_again_keeps_trial_and_map_leaves_it(self):
        _, aw, v = self.trial("twin")
        v.finish()
        [b] = [b for b in aw.result_box.findChildren(QPushButton) if b.text() == "다시"]
        b.click()
        v.timer.stop()
        self.assertEqual(v.world.rule.id, "twin")
        aw.arcade.begin.assert_not_called()
        aw.play(GID, rng=random.Random(1))                  # 맵에서 다시 시작하면 오늘의 밭으로 순위 판
        v.timer.stop()
        self.assertEqual(v.world.rule.id, "plain")
        aw.arcade.begin.assert_called_once_with(GID)

    def test_debug_window_buttons(self):
        win = self.window()
        win.debug = True
        win.open_debug()
        APP.processEvents()
        buttons = {b.text(): b for b in win.debug_win.findChildren(QPushButton)}
        for rid in B.NEW_IDS:
            buttons[B.RULES[rid]["name"]].click()
            APP.processEvents()
            v = win.arcade_win.view
            v.timer.stop()
            self.assertEqual(v.world.rule.id, rid)

    def test_new_fields_paint(self):
        """새 밭 넷이 특별한 순간까지 그려지고, 텃밭 틀이 화면과 안내판 사이에 들어감"""
        for rid in B.NEW_IDS:
            _, aw, v = self.trial(rid)
            w = v.world
            self.assertGreaterEqual(v.field.left() - G.WALL, 0, rid)
            self.assertLess(v.field.left() + w.width + G.WALL, G.SIDE_X, rid)
            rng = random.Random(2)
            for _ in range(9):
                while not w.ready:
                    v.advance(0.05)
                v.aim = rng.uniform(0, w.width)
                v.drop()
            self.run_for(v, 1.3)
            v.aim = 60
            self.shot(aw, f"garden_{rid}")
            self.assertFalse(v.field.grab().isNull())
            v.drop()
            self.run_for(v, 0.65)
            self.shot(aw, f"garden_{rid}_after")
            self.assertFalse(v.field.grab().isNull())
            v.pause()
            self.assertFalse(v.field.grab().isNull())

    def test_mole_shows_then_hides(self):
        _, _, v = self.trial("mole")
        v.take([("mole", 100.0)])
        self.assertEqual(v.popped, (100.0, 0.0))
        self.run_for(v, G.MOLE_SECONDS + 0.1)
        self.assertIsNone(v.popped)


class SizeTest(GardenUICase):
    def big(self, fits=True):
        p = mock.patch.object(G.GardenView, "can_big", lambda self: fits)
        p.start()
        self.addCleanup(p.stop)

    def test_big_and_back(self):
        """[크게] 는 마당과 창을 두 배로, 고른 것은 기억하고 목록에서는 원래 크기"""
        self.big()
        win, aw, v = self.started()
        self.assertEqual((v.field.width(), v.field.height()), (G.FIELD_W, G.FIELD_H))
        QTest.mouseClick(v.big_btn, Qt.LeftButton)
        APP.processEvents()
        self.assertEqual((v.field.width(), v.field.height()), (G.FIELD_W * 2, G.FIELD_H * 2))
        self.assertGreaterEqual(aw.width(), G.FIELD_W * 2)
        self.assertTrue(win.ctl.switch("arcade_big"))
        self.shot(aw, "garden_big")
        aw.show_list()
        self.assertEqual(v.field.width(), G.FIELD_W)
        self.assertTrue(win.ctl.switch("arcade_big"))
        aw.play(GID, rng=random.Random(1))
        v.timer.stop()
        self.assertEqual(v.field.width(), G.FIELD_W * 2)

    def test_big_click_lands_under_mouse(self):
        self.big()
        _, _, v = self.started()
        v.set_big(True)
        QTest.mouseClick(v.field, Qt.LeftButton, pos=QPoint(round((v.field.left() + 70) * 2), 400))
        self.assertAlmostEqual(v.world.balls()[0][1], 70, delta=0.6)

    def test_big_keeps_run_and_works_paused(self):
        self.big()
        _, _, v = self.started()
        v.drop()
        w = v.world
        v.pause()
        v.toggle_big()
        self.assertIs(v.world, w)
        self.assertTrue(v.paused)
        self.assertTrue(v.field.rect().contains(v.pause_btns.geometry()))
        self.assertFalse(v.field.grab().isNull())

    def test_pause_buttons_below_text(self):
        """멈춤 버튼이 안내 글을 가리지 않음 (작게·크게)"""
        self.big()
        _, _, v = self.started()
        v.pause()
        for on in (False, True):
            v.set_big(on)
            top, bh, sh = v.field.pause_text()
            self.assertGreaterEqual(v.pause_btns.y(), (top + bh + 8 + sh) * v.field.k, on)

    def test_big_blocked_on_small_screen(self):
        self.big(False)
        win, _, v = self.started()
        self.assertFalse(v.big_btn.isEnabled())
        v.toggle_big()
        self.assertFalse(v.big)
        self.assertFalse(win.ctl.switch("arcade_big"))


class ArtTest(unittest.TestCase):
    """그림 파일 (만든 방법 docs/garden-art/)"""

    @staticmethod
    def image(name):
        return QImage(resource_path(f"arcade/garden/{name}.png"))

    def test_crops(self):
        """열한 종 모두 지름의 두 배 크기(돌려도 또렷하게)이고 모서리는 투명, 가운데는 불투명"""
        self.assertEqual(len(G.ART), len(B.CROPS))
        for name, r in zip(G.ART, B.RADII):
            im = self.image(name)
            self.assertEqual((im.width(), im.height()), (4 * r, 4 * r), name)
            self.assertEqual(im.pixelColor(0, 0).alpha(), 0, name)
            self.assertEqual(im.pixelColor(2 * r, 2 * r).alpha(), 255, name)

    def test_scenery(self):
        for name, size in (("scene", (G.FIELD_W, G.FIELD_H)), ("stone", (60, 60)), ("icon", (32, 32))):
            im = self.image(name)
            self.assertEqual((im.width(), im.height()), size, name)
        im = self.image("cabinet")
        self.assertTrue(0 < im.width() <= 72 and 0 < im.height() <= 80)
        self.assertEqual(im.pixelColor(0, 0).alpha(), 0)

    def test_baked_is_a_circle_of_the_physics_size(self):
        """구운 그림은 어느 각도든 판정 원과 같은 크기: 네 변에 닿고 모서리는 투명"""
        for kind, r in enumerate(B.RADII):
            for turn in (0, 5, 16):
                im = G.baked(kind, r, turn).toImage()
                self.assertEqual((im.width(), im.height()), (2 * r, 2 * r))
                self.assertEqual(im.pixelColor(0, 0).alpha(), 0)
                for x, y in ((r, 0), (r, 2 * r - 1), (0, r), (2 * r - 1, r)):
                    self.assertEqual(im.pixelColor(x, y).alpha(), 255, (kind, turn, x, y))

    def test_light_stays_while_turning(self):
        """작물은 돌아도 빛은 늘 왼쪽 위 (반 바퀴 돌린 것과 더해 무늬의 밝기 차이를 지우면 왼쪽 위가 더 밝음)"""
        def light(im, x, y):
            return sum(im.pixelColor(x + i, y + j).lightness() for i in range(-6, 7) for j in range(-6, 7))
        half = G.TURNS // 2
        for kind in range(5, 11):
            r = B.RADII[kind]
            d = round(r * 0.55)
            for turn in (0, 7):
                ims = [G.baked(kind, r, t).toImage() for t in (turn, turn + half)]
                self.assertGreater(sum(light(im, r - d, r - d) for im in ims), 1.1 * sum(light(im, r + d, r + d) for im in ims),
                                   (kind, turn))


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
        self.assertEqual([T.mole_text(n) for n in (3, 1, 0)], ["3번 뒤", "1번 뒤", "쿵!"])
        self.assertEqual([T.wind_text(n) for n in (5, 1, 0)], ["5번 뒤", "1번 뒤", "곧 바뀜"])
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
            win.debug = True
            for i in range(7 + len(B.NEW_IDS)):
                self.day = f"2027-01-{4 + i % 7:02d}"
                aw.play(GID, rng=random.Random(1), trial=B.NEW_IDS[i - 7] if i >= 7 else None)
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
                last = 0
                for name, box, need in v.field.side_boxes():    # 안내판: 글이 판 안에 들어가고 서로 겹치지 않음
                    self.assertGreaterEqual(box.height(), need, f"{fid} {name}")
                    self.assertGreaterEqual(box.top(), last, f"{fid} {name}")
                    last = box.bottom()
                self.assertLessEqual(last, G.FIELD_H, fid)


if __name__ == "__main__":
    unittest.main()
