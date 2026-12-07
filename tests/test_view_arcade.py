"""오락실 화면 글자(view/arcade.py) 확인."""
import unittest

from ssalmeok.view import arcade


class ArcadeTextTest(unittest.TestCase):
    def test_no_gem_texts(self):
        """판 보석 글자는 없음 (이슈 #162)"""
        self.assertFalse(hasattr(arcade, "today_text"))

    def test_card(self):
        g = {"id": "words", "name": "단어 소나기", "desc": "떨어지는 단어를 쳐요"}
        self.assertEqual(arcade.card_lines(g, 1234),
                         ("단어 소나기", "떨어지는 단어를 쳐요", "이번 주 최고 1,234점"))
        self.assertEqual(arcade.card_lines(g, 0)[2], "이번 주 기록 없음")
        self.assertEqual(arcade.card_lines(g, None)[2], "이번 주 기록 없음")

    def test_result_server(self):
        res = {"score": 1500, "rank": 3, "best": 2400, "mode": "server"}
        self.assertEqual(arcade.result_lines(res), ["1,500점", "이번 주 3등 · 내 최고 2,400점"])
        # 순위 공개를 끈 사람: 등수 없음
        res = {"score": 1500, "rank": None, "best": None, "mode": "server"}
        self.assertEqual(arcade.result_lines(res), ["1,500점", "이번 주 내 최고 1,500점"])

    def test_result_has_no_gems(self):
        """예전 모양(gems·capped)이 들어와도 보석 줄은 없음"""
        res = {"score": 10, "gems": 5, "rank": 9, "best": 10, "mode": "server", "capped": True}
        lines = arcade.result_lines(res)
        self.assertEqual(lines, ["10점", "이번 주 9등 · 내 최고 10점"])
        self.assertFalse(any("보석" in t for t in lines))

    def test_result_modes(self):
        base = {"score": 100, "rank": None, "best": 100}
        msgs = {
            "local": "로그인하면 주간 순위와 일일 퀘스트에 들어가요",
            "offline": "서버에 연결되지 않아 이번 판은 기록되지 않았어요",
            "rejected": "이번 판은 기록으로 인정되지 않았어요",
            "short": "10초보다 짧은 판은 일일 퀘스트에 들어가지 않아요",
        }
        for mode, msg in msgs.items():
            lines = arcade.result_lines({**base, "mode": mode})
            self.assertEqual(lines[0], "100점")
            self.assertEqual(lines[-1], msg)
        self.assertEqual(len(arcade.result_lines({**base, "mode": "local"})), 2)
        short = arcade.result_lines({**base, "rank": 4, "mode": "short", "min_seconds": 20})
        self.assertEqual(short, ["100점", "이번 주 4등 · 내 최고 100점", "20초보다 짧은 판은 일일 퀘스트에 들어가지 않아요"])
        self.assertEqual(arcade.result_lines({**base, "mode": "helper"}), ["100점"])    # 모르는 모드: 점수만

    def test_quest_line(self):
        cfg = {"daily": [{"id": "login", "type": "login", "target": 1},
                         {"id": "arcade", "type": "arcade", "name": "오락실 3회 완료", "target": 3, "gems": 30}]}
        self.assertEqual(arcade.quest_target(cfg), 3)
        self.assertEqual(arcade.quest_target({"daily": [dict(cfg["daily"][1], hidden=True)]}), 0)
        self.assertEqual(arcade.quest_target(None), 0)
        self.assertEqual(arcade.quest_text(2, 3), "오늘 오락실 2 / 3판 (일일 퀘스트)")
        self.assertEqual(arcade.quest_text(5, 3), "오늘 오락실 3 / 3판 (일일 퀘스트)")
        self.assertEqual(arcade.quest_text(None, 3), "")       # 예전 서버: 판 수를 모름
        self.assertEqual(arcade.quest_text(2, 0), "")          # 퀘스트를 숨김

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
        res = {"score": 12345, "rank": 1, "best": 20000, "mode": "server"}
        self.assertEqual(arcade.result_lines(res), ["12,345점", "이번 주 1등 · 내 최고 20,000점"])
        self.assertEqual(arcade.quest_text(1234, 10000), "오늘 오락실 1,234 / 10,000판 (일일 퀘스트)")

    def test_bonus(self):
        self.assertEqual(arcade.bonus_text("단어 소나기", 50),
                         "지난 주 '단어 소나기' 1등! 보석 50개를 받았어요")
        self.assertEqual(arcade.bonus_text("단어 소나기", 30, 2),
                         "지난 주 '단어 소나기' 2등! 보석 30개를 받았어요")


class MailTextTest(unittest.TestCase):
    def test_mail_text(self):
        self.assertEqual(arcade.mail_text("단어 소나기", 1), "'단어 소나기' 주간 보상이 왔어요")
        self.assertEqual(arcade.mail_text(None, 3), "주간 보상 우편이 3개 왔어요")
        self.assertEqual(arcade.post_text("점검 보상", 1), "'점검 보상' 우편이 왔어요")
        self.assertEqual(arcade.post_text(None, 2), "우편이 2개 왔어요")

    def test_bubble(self):
        """상단 우편함 버튼 말풍선 (이슈 #101): 첫 줄은 새 우편 안내, 둘째 줄은 누르면 열린다는 안내"""
        self.assertEqual(arcade.mail_bubble("우편이 2개 왔어요"), ("우편이 2개 왔어요", "눌러서 우편함 열기"))
        self.assertGreater(arcade.MAIL_BUBBLE_MS, 1000)

    def test_badge(self):
        self.assertEqual(arcade.mail_badge(0), "우편함")
        self.assertEqual(arcade.mail_badge(2), "우편함 (2)")

    def test_mail_row(self):
        row = {"id": 1, "game": "word_rain", "week": "2026-11-30", "rank": 2, "gems": 30, "claimed_at": None}
        self.assertEqual(arcade.mail_row(row, "단어 소나기", False),
                         ("'단어 소나기' 2등", "11월 30일 ~ 12월 6일 · 보석 30개", ""))
        got = dict(row, claimed_at=1765033200.0)                  # 2025-12-07 0:00 KST
        self.assertEqual(arcade.mail_row(got, "단어 소나기", True)[2], "받음 · 12월 7일")
        self.assertEqual(arcade.mail_row(row, "단어 소나기", True)[2], "받음")       # 받은 때를 모름 (이 컴퓨터가 먼저 받음)
        self.assertEqual(arcade.mail_row(dict(row, week=None), "단어 소나기", False)[1], "보석 30개")
        self.assertEqual(arcade.mail_row(dict(row, week="2026-12-28"), "단어 소나기", False)[1],
                         "12월 28일 ~ 1월 3일 · 보석 30개")


class FameTextTest(unittest.TestCase):
    def test_countdown(self):
        day, hour = 86400, 3600
        self.assertEqual(arcade.countdown_text(2 * day + 5 * hour + 12 * 60 + 59), "정산까지 2일 5시간 12분")
        self.assertEqual(arcade.countdown_text(2 * day + 3 * 60), "정산까지 2일 0시간 3분")
        self.assertEqual(arcade.countdown_text(5 * hour + 12 * 60), "정산까지 5시간 12분")
        self.assertEqual(arcade.countdown_text(12 * 60 + 30), "정산까지 12분")
        self.assertEqual(arcade.countdown_text(60), "정산까지 1분")
        for s in (59, 0, -100):
            self.assertEqual(arcade.countdown_text(s), "곧 정산돼요")

    def test_rules_text(self):
        cfg = {"daily_cap": 30, "weekly_bonus": 50, "weekly_bonus_2": 30, "weekly_bonus_3": 15}     # 예전 칸이 있어도 하루 상한은 말하지 않음
        self.assertEqual(arcade.rules_text(cfg), "주간 1~3등 보상(보석 50·30·15)은 게임마다 따로예요 · 끝낸 판은 일일 퀘스트에 들어가요")
        self.assertEqual(arcade.rules_text({"weekly_bonus": 1000, "weekly_bonus_2": 0, "weekly_bonus_3": 0}),
                         "주간 1~3등 보상(보석 1,000·0·0)은 게임마다 따로예요 · 끝낸 판은 일일 퀘스트에 들어가요")
        self.assertEqual(arcade.rules_text({}), "주간 1~3등 보상(보석 50·30·15)은 게임마다 따로예요 · 끝낸 판은 일일 퀘스트에 들어가요")

    def test_podium_rows(self):
        board = {"top": [{"rank": 1, "nickname": "가", "score": 500}, {"rank": 2, "nickname": "나", "score": 400},
                         {"rank": 2, "nickname": "다", "score": 400}, {"rank": 4, "nickname": "라", "score": 10}],
                 "me": {"best": 400, "rank": 2}}
        self.assertEqual(arcade.podium_rows(board, "다"),
                         [(1, "가", "500점", False), (2, "나", "400점", False), (2, "다", "400점", True)])
        self.assertEqual(arcade.podium_rows({"top": []}), [])

    def test_last_podium_rows(self):
        board = {"last_podium": [{"rank": 1, "nickname": "가", "score": 1234, "gems": 50},
                                 {"rank": 3, "nickname": "다", "score": 70, "gems": 0}]}
        self.assertEqual(arcade.last_podium_rows(board), [(1, "가", "1,234점", "보석 50"), (3, "다", "70점", "")])
        self.assertEqual(arcade.last_podium_rows({}), [])


if __name__ == "__main__":
    unittest.main()
