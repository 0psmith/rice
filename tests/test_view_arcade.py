"""오락실 화면 글자(view/arcade.py) 확인."""
import unittest

from ssalmeok.view import arcade


class ArcadeTextTest(unittest.TestCase):
    def test_today(self):
        self.assertEqual(arcade.today_text(12, 30), "오늘 받은 보석 12 / 30")

    def test_card(self):
        g = {"id": "words", "name": "단어 소나기", "desc": "떨어지는 단어를 쳐요"}
        self.assertEqual(arcade.card_lines(g, 1234),
                         ("단어 소나기", "떨어지는 단어를 쳐요", "이번 주 최고 1,234점"))
        self.assertEqual(arcade.card_lines(g, 0)[2], "이번 주 기록 없음")
        self.assertEqual(arcade.card_lines(g, None)[2], "이번 주 기록 없음")

    def test_result_server(self):
        res = {"score": 1500, "gems": 5, "rank": 3, "best": 2400, "mode": "server"}
        self.assertEqual(arcade.result_lines(res), [
            "1,500점", "보석 5개를 받았어요", "이번 주 3등 · 내 최고 2,400점"])
        # 순위 공개를 끈 사람: 등수 없음
        res = {"score": 1500, "gems": 3, "rank": None, "best": None, "mode": "server"}
        self.assertEqual(arcade.result_lines(res)[2], "이번 주 내 최고 1,500점")

    def test_result_no_gems_and_capped(self):
        res = {"score": 10, "gems": 0, "rank": 9, "best": 10, "mode": "server", "capped": True}
        lines = arcade.result_lines(res)
        self.assertEqual(lines[1], "받은 보석이 없어요")
        self.assertEqual(lines[-1], "오늘 받을 수 있는 보석을 다 받았어요")

    def test_result_modes(self):
        base = {"score": 100, "gems": 2, "rank": None, "best": 100}
        msgs = {
            "local": "로그인하면 주간 순위에 올라가요",
            "offline": "서버에 연결되지 않아 이번 판은 순위에 올라가지 않아요",
            "helper": "주 기기에서 하면 보석을 받아요",
            "rejected": "이번 판은 기록으로 인정되지 않았어요",
            "short": "10초보다 짧은 판은 보석이 없어요",
        }
        for mode, msg in msgs.items():
            lines = arcade.result_lines({**base, "mode": mode})
            self.assertEqual(lines[0], "100점")
            self.assertEqual(lines[-1], msg)
            self.assertEqual(len(lines), 3)
        short = arcade.result_lines({**base, "mode": "short", "min_seconds": 20})
        self.assertEqual(short[-1], "20초보다 짧은 판은 보석이 없어요")

    def test_board(self):
        board = {"week": "2026-W49",
                 "top": [{"rank": 1, "nickname": "가", "score": 12345, "at": "x", "me": False},
                         {"rank": 2, "nickname": "나", "score": 900, "at": "y", "me": True}],
                 "me": {"best": 900, "rank": 2},
                 "last": {"nickname": "다", "score": 1234}}
        self.assertEqual(arcade.board_rows(board),
                         [(1, "가", "12,345점", False), (2, "나", "900점", True)])
        self.assertEqual(arcade.last_text(board), "지난 주 1등: 다 · 1,234점")
        self.assertEqual(arcade.last_text({"top": [], "me": None, "last": None}),
                         "지난 주 기록이 없어요")
        self.assertEqual(arcade.board_rows({"top": []}), [])
        cleaned = {"top": [{"rank": 1, "nickname": "가", "score": 500},       # clean_board 모양: 줄에 'me' 없음
                           {"rank": 1, "nickname": "나", "score": 500},       # 동점
                           {"rank": 3, "nickname": "다", "score": 10}],
                   "me": {"best": 500, "rank": 1}}
        self.assertEqual([r[3] for r in arcade.board_rows(cleaned, "나")], [False, True, False])
        self.assertEqual([r[3] for r in arcade.board_rows(cleaned)], [False, False, False])
        self.assertEqual([r[3] for r in arcade.board_rows({**cleaned, "me": None}, "나")], [False, False, False])

    def test_full_digits(self):
        res = {"score": 12345, "gems": 1234, "rank": 1, "best": 20000, "mode": "server"}
        self.assertEqual(arcade.result_lines(res), [
            "12,345점", "보석 1,234개를 받았어요", "이번 주 1등 · 내 최고 20,000점"])
        self.assertEqual(arcade.today_text(12345, 30000), "오늘 받은 보석 12,345 / 30,000")

    def test_bonus(self):
        self.assertEqual(arcade.bonus_text("단어 소나기", 50),
                         "지난 주 '단어 소나기' 1등! 보석 50개를 받았어요")


if __name__ == "__main__":
    unittest.main()
