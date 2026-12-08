"""오락실 맵 위젯(ui/windows/arcade/map.py) 테스트 (offscreen, 창 없이 위젯만): 게임기 고르기·풀기, ←/→·Esc,
말풍선(게임 / 준비 중), 순위 판(줄·버튼·뒤로), 우편 띠."""
import unittest

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from test_window import APP

from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QLabel, QPushButton  # noqa: E402

from ssalmeok.core.arcade import GAMES  # noqa: E402
from ssalmeok.ui.windows.arcade.map import ArcadeMap  # noqa: E402
from ssalmeok.view.arcade_map import SCALE, SOON_TEXT  # noqa: E402


def texts(w):
    return [x.text() for x in w.findChildren(QLabel) + w.findChildren(QPushButton) if x.isVisibleTo(w) and x.text()]


def buttons(w, text):
    return [b for b in w.findChildren(QPushButton) if b.text() == text and b.isVisibleTo(w)]


class MapCase(unittest.TestCase):
    def setUp(self):
        self.map = ArcadeMap()
        self.map.set_games(GAMES)
        self.map.show()
        APP.processEvents()
        self.addCleanup(self.map.deleteLater)

    def point(self, slot):
        """칸 slot 게임기의 불투명 픽셀 하나 (가운데에 가까운 것)의 화면 좌표"""
        s = self.map.spot(slot)
        cx, cy = s.w // SCALE // 2, s.h // SCALE // 2
        ox, oy = min(self.map.opaque[s.gid], key=lambda p: abs(p[0] - cx) + abs(p[1] - cy))
        return QPoint(s.x + ox * SCALE + 1, s.y + oy * SCALE + 1)

    def click(self, pos):
        QTest.mouseClick(self.map, Qt.LeftButton, pos=pos)
        APP.processEvents()


class PickTest(MapCase):
    def test_five_spots(self):
        self.assertEqual(len(self.map.spots), 5)
        self.assertEqual(self.map.spot(2).gid, "word_rain")
        self.assertEqual(self.map.spot(0).gid, "soon")

    def test_click_cabinet_picks_and_again_unpicks(self):
        got = []
        self.map.picked.connect(got.append)
        self.click(self.point(2))
        self.assertEqual(self.map.picked_slot, 2)
        self.click(self.point(2))
        self.assertIsNone(self.map.picked_slot)
        self.assertEqual(got, [2, None])

    def test_click_other_cabinet_moves(self):
        self.click(self.point(2))
        self.click(self.point(3))
        self.assertEqual(self.map.picked_slot, 3)

    def test_click_empty_floor_unpicks(self):
        self.click(self.point(2))
        self.click(QPoint(4, 4))                               # 맨 위 왼쪽 벽
        self.assertIsNone(self.map.picked_slot)

    def test_press_and_release_elsewhere_does_nothing(self):
        QTest.mousePress(self.map, Qt.LeftButton, pos=self.point(2))
        QTest.mouseRelease(self.map, Qt.LeftButton, pos=self.point(3))
        APP.processEvents()
        self.assertIsNone(self.map.picked_slot)

    def test_keys_step(self):
        self.map.setFocus()
        QTest.keyClick(self.map, Qt.Key_Right)
        self.assertEqual(self.map.picked_slot, 2)
        QTest.keyClick(self.map, Qt.Key_Right)
        self.assertEqual(self.map.picked_slot, 0)
        QTest.keyClick(self.map, Qt.Key_Escape)
        self.assertIsNone(self.map.picked_slot)

    def test_bubble_follows_pick(self):
        self.map.pick(3)
        self.map.bubble.show_game(GAMES[1], "이번 주 기록 없음")
        self.map.place_bubble()
        APP.processEvents()
        b = self.map.bubble
        self.assertTrue(b.isVisible())
        self.assertTrue(0 <= b.x() and b.x() + b.width() <= self.map.width())
        self.assertTrue(0 <= b.y() and b.y() + b.height() <= self.map.height())
        self.map.pick(None)
        self.assertFalse(b.isVisible())


class BubbleTest(MapCase):
    def test_bubble_game_and_soon(self):
        b = self.map.bubble
        starts, boards = [], []
        b.start.connect(lambda: starts.append(1))
        b.board.connect(lambda: boards.append(1))
        b.show_game(GAMES[0], "이번 주 최고 300점")
        self.map.pick(2)
        self.map.place_bubble()
        APP.processEvents()
        t = texts(b)
        for x in (GAMES[0]["name"], "키보드", GAMES[0]["desc"], "이번 주 최고 300점", "시작", "이번 주 순위 ›"):
            self.assertIn(x, t)
        buttons(b, "시작")[0].click()
        buttons(b, "이번 주 순위 ›")[0].click()
        self.assertEqual((starts, boards), ([1], [1]))
        b.show_soon()
        APP.processEvents()
        t = texts(b)
        self.assertIn(SOON_TEXT, t)
        self.assertFalse(buttons(b, "시작"))
        self.assertNotIn(GAMES[0]["name"], t)

    def test_enter_starts_picked_game(self):
        starts = []
        self.map.bubble.start.connect(lambda: starts.append(1))
        self.map.bubble.show_game(GAMES[0], "")
        self.map.pick(2)
        self.map.place_bubble()
        self.map.setFocus()
        QTest.keyClick(self.map, Qt.Key_Return)
        self.assertEqual(starts, [1])


class BoardTest(MapCase):
    def test_board_panel_rows_and_buttons(self):
        p = self.map.board
        backs, starts, retry = [], [], []
        p.back.connect(lambda: backs.append(1))
        p.start.connect(lambda: starts.append(1))
        rows = [(i, f"사람{i}", f"{1000 - i}점", i == 2) for i in range(1, 11)]
        p.set_content("단어 소나기 · 이번 주 순위", GAMES[0]["icon"], ["지난 주 기록이 없어요"], rows,
                      [("내 최고 300점 · 12등", "gold")], [("다시 불러오기", lambda: retry.append(1), "arcmap_ghost")])
        self.map.show_board(True)
        APP.processEvents()
        t = texts(p)
        for x in ("단어 소나기 · 이번 주 순위", "지난 주 기록이 없어요", "사람1", "사람10", "991점", "내 최고 300점 · 12등",
                  "다시 불러오기", "‹ 뒤로", "시작"):
            self.assertIn(x, t)
        self.assertFalse(self.map.bubble.isVisible())
        buttons(p, "다시 불러오기")[0].click()
        buttons(p, "시작")[0].click()
        buttons(p, "‹ 뒤로")[0].click()
        self.assertEqual((backs, starts, retry), ([1], [1], [1]))

    def test_escape_on_board_goes_back(self):
        backs = []
        self.map.board.back.connect(lambda: backs.append(1))
        self.map.pick(2)
        self.map.show_board(True)
        self.map.setFocus()
        QTest.keyClick(self.map, Qt.Key_Escape)
        self.assertEqual(backs, [1])
        self.assertEqual(self.map.picked_slot, 2)             # 순위 판만 닫고 고른 칸은 그대로


class StripTest(MapCase):
    def test_mail_strip(self):
        s = self.map.strip
        opened, gone = [], []
        s.open_mail.connect(lambda: opened.append(1))
        s.dismiss.connect(lambda: gone.append(1))
        s.set_text("단어 소나기 주간 1등 보상이 왔어요")
        s.show()
        APP.processEvents()
        self.assertIn("단어 소나기 주간 1등 보상이 왔어요", texts(s))
        buttons(s, "우편함 열기")[0].click()
        buttons(s, "닫기")[0].click()
        self.assertEqual((opened, gone), ([1], [1]))


if __name__ == "__main__":
    unittest.main()
