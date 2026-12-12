"""운영 우편 (이슈 #69, 설계 docs/plans/2026-12-06-운영-우편.md) 의 화면 없는 부분:
- core/game.py 의 Game.grant / mail_bonus (물건을 값 없이 넣기, 한 번만)
- net/mail.py 의 정리·검사 함수와 Mailbox (가짜 서버 online_fake / admin_fake)
- view/mail.py, view/arcade.py, view/admin.py 의 글자"""
import time
import unittest

from admin_fake import AdminCloud
from online_fake import KEY
from test_net_account import FakeAuth

from ssalmeok.core.animals import ANIMALS
from ssalmeok.core.balance.arcade import MAIL_KEY_BASE
from ssalmeok.core.balance.basket import BASKET_MAX, BASKET_STEP
from ssalmeok.core.balance.boosts import BOOSTS, RETIRED_LEVEL_BOOSTS
from ssalmeok.core.balance.crops import CROPS
from ssalmeok.core.balance.gacha import SLOT_MAX, WALK_SLOT_MAX
from ssalmeok.core.farm import new_farm
from ssalmeok.core.game import Game
from ssalmeok.net import mail as N
from ssalmeok.net.admin import ADMIN_MESSAGES, AdminApiError, AdminError
from ssalmeok.net.client import Client
from ssalmeok.view import admin as A
from ssalmeok.view import arcade as V
from ssalmeok.view import mail as M


def it(kind, id="", n=1):
    return {"kind": kind, "id": id, "n": n}


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def game():
    c = Clock()
    return Game(new_farm(), clock=c, mono=c)


LOCKED = next(c for c in CROPS if c["unlock"] > 1 and not c.get("hidden"))      # 레벨 조건이 있는 작물
FIRST = CROPS[0]                                                                # 처음부터 가진 작물


class GrantTest(unittest.TestCase):
    def setUp(self):
        self.g = game()

    def test_animal_adds_like_gacha_and_keeps_unknown(self):
        aid = ANIMALS[0]["id"]
        res = self.g.grant([it("animal", aid, 2), it("animal", "not_downloaded_yet")])
        self.assertEqual([(r["got"], r["why"]) for r in res], [(2, None), (1, None)])
        self.assertEqual(self.g.farm["animals"][aid], 2)                       # 둘째는 중복 (뽑기 교환 규칙 그대로)
        self.assertEqual(self.g.farm["animals"]["not_downloaded_yet"], 1)       # 아직 못 받은 펫도 기록에
        self.assertEqual(self.g.farm["animal_on"], [])                         # 켜지는 않음 (뽑기와 같음)
        self.assertEqual(self.g.dup_count(), 1)

    def test_cosmetics_once_owned_and_hidden(self):
        f = self.g.farm
        res = self.g.grant([it("skin", "green"), it("skin", "some_hidden_skin"), it("effect", "snow"), it("font", "default"),
                            it("font", "new_font")])
        self.assertEqual([r["why"] for r in res], ["owned", None, None, "owned", None])
        self.assertIn("some_hidden_skin", f["skins"])
        self.assertIn("snow", f["effects"])
        self.assertIn("new_font", f["fonts"])
        self.assertEqual(f["skin"], "green")                                    # 고르지는 않음
        self.assertEqual(self.g.grant([it("skin", "some_hidden_skin")])[0]["why"], "owned")

    def test_crop_ignores_level_and_unknown_crop(self):
        res = self.g.grant([it("crop", LOCKED["id"]), it("crop", FIRST["id"]), it("crop", "no_such_crop")])
        self.assertEqual([r["why"] for r in res], [None, "owned", "unknown"])
        self.assertIsNotNone(self.g.crop_state(LOCKED["name"]))                 # 레벨 1이어도 열림
        self.assertEqual(self.g.farm["coins"], new_farm()["coins"])             # 값은 치르지 않음

    def test_level_up_until_max(self):
        top = len(FIRST["levels"])
        res = self.g.grant([it("level", FIRST["id"], 100), it("level", LOCKED["id"], 1)])
        self.assertEqual((res[0]["got"], res[0]["why"]), (top - 1, "max"))
        self.assertEqual(self.g.crop_state(FIRST["name"])["level"], top)
        self.assertEqual((res[1]["got"], res[1]["why"]), (0, "no_crop"))

    def test_counted_features_stop_at_max(self):
        res = self.g.grant([it("basket", n=100), it("slot", n=100), it("walk_slot", n=100), it("auto"), it("auto")])
        self.assertEqual(self.g.basket_cap(), BASKET_MAX)
        self.assertEqual(res[0]["got"], (BASKET_MAX - new_farm()["basket"]["cap"]) // BASKET_STEP)
        self.assertEqual(self.g.farm["animal_slots"], SLOT_MAX)
        self.assertEqual(self.g.farm["walk_slots"], WALK_SLOT_MAX)
        self.assertEqual([r["why"] for r in res], ["max", "max", "max", None, "owned"])
        self.assertTrue(self.g.farm["auto"])

    def test_boosts_start_extend_and_busy(self):
        b = BOOSTS[0]
        res = self.g.grant([it("boost", b["id"], 2), it("lboost", str(RETIRED_LEVEL_BOOSTS[0]["mult"]), 3)])
        self.assertEqual([(r["got"], r["why"]) for r in res], [(2, None), (0, "retired")])   # 레벨 부스터는 더 주지 않음 (이슈 #215)
        self.assertAlmostEqual(self.g.boost_left("crop"), 2 * b["secs"], delta=1)
        self.assertEqual(self.g.boost_left("level"), 0)
        self.g.boost = {"id": "other", "mult": 3, "until": self.g.mono() + 60}   # 다른 부스트가 켜져 있으면
        self.assertEqual(self.g.grant([it("boost", b["id"])])[0]["why"], "busy")
        self.assertEqual(self.g.grant([it("boost", "b5")])[0]["why"], "unknown")     # 없앤 부스트는 못 줌
        self.assertEqual(self.g.grant([it("lboost", "5")])[0]["why"], "retired")           # 레벨 부스터는 어느 배수든 받을 수 없음 (이슈 #215)

    def test_bad_rows(self):
        res = self.g.grant([it("car", "x"), it("animal", "cat", 0), it("animal", "cat", 101), it("animal", "Bad Id"),
                            {"kind": "animal"}, "x"])
        self.assertEqual([(r["got"], r["why"]) for r in res], [(0, "unknown")] * 6)
        self.assertEqual(self.g.farm["animals"], {})

    def test_mail_bonus_once(self):
        key = MAIL_KEY_BASE + 7
        got = self.g.mail_bonus(key, 3, 40, [it("skin", "pink_x")])
        self.assertEqual([r["got"] for r in got], [1])
        self.assertIsNone(self.g.mail_bonus(key, 3, 40, [it("skin", "pink_x")]))
        self.assertEqual(self.g.gems, new_farm()["gems"] + 3)
        self.assertEqual(self.g.farm["coins"], new_farm()["coins"] + 40)
        self.assertEqual(self.g.mail_bonus(key + 1, 0, 0), [])
        self.assertIsNone(self.g.mail_bonus(-1, 1))
        self.assertTrue(self.g.arcade_bonus(5, 1))
        self.assertFalse(self.g.arcade_bonus(5, 1))

    def test_buy_still_works(self):
        """buy 를 _give 로 나눈 뒤에도 같음"""
        self.g.farm["coins"] = 10 ** 9
        self.assertTrue(self.g.buy("basket"))
        self.assertEqual(self.g.basket_cap(), new_farm()["basket"]["cap"] + BASKET_STEP)
        self.assertTrue(self.g.buy("level", FIRST["name"]))
        self.assertEqual(self.g.crop_state(FIRST["name"])["level"], 2)


class CleanTest(unittest.TestCase):
    def test_item_problem(self):
        ok = [it("animal", "cat", 100), it("basket", "", 5), it("skin", "green"), it("lboost", "2", 3)]
        self.assertEqual([N.item_problem(x) for x in ok], [None] * 4)
        bad = {"shape": {"kind": "animal", "id": "cat"}, "kind": it("car", "x"), "id": it("basket", "x"),
               "n": it("skin", "green", 2)}
        for why, x in bad.items():
            self.assertEqual(N.item_problem(x), why)
        self.assertEqual(N.item_problem(it("animal", "Cat")), "id")
        self.assertEqual(N.item_problem(it("animal", "cat", 0)), "n")
        self.assertEqual(N.item_problem(it("animal", "cat", True)), "n")

    def test_clean_items(self):
        rows = [it("animal", "cat", 2), it("skin", "green", 5), it("car", "x"), "x", {"kind": "auto", "id": "", "n": 1,
                                                                                        "extra": 1}]
        self.assertEqual(N.clean_items(rows), [it("animal", "cat", 2), it("skin", "green", 1), it("auto")])
        self.assertEqual(N.clean_items(None), [])
        self.assertEqual(len(N.clean_items([it("animal", "cat")] * 30)), 20)

    def test_clean_mailbox_merges_newest_first(self):
        d = {"now": "2026-12-06T05:00:00+00:00",
             "mail": [{"id": 2, "title": " 점검 ", "body": "글", "gems": 5000, "coins": 7, "items": [it("animal", "cat")],
                       "created_at": "2026-12-06T04:00:00+00:00", "expires_at": None, "claimed_at": None},
                      {"id": 0, "title": "x"}, {"id": 3, "title": ""}],
             "arcade": [{"id": 2, "game": "word_rain", "week": "2026-11-23", "rank": 1, "gems": 50,
                         "created_at": "2026-11-30T00:00:00+00:00", "claimed_at": None}]}
        got = N.clean_mailbox(d)
        self.assertIsNotNone(got["now"])
        self.assertEqual([(m["kind"], m["id"], m["key"]) for m in got["mail"]], [("ops", 2, MAIL_KEY_BASE + 2), ("arcade", 2, 2)])
        ops = got["mail"][0]
        self.assertEqual((ops["title"], ops["gems"], ops["coins"], ops["items"]), ("점검", N.GEMS_MAX, 7, [it("animal", "cat")]))
        self.assertEqual(got["mail"][1]["items"], [])

    def test_clean_mailbox_sender(self):
        """서버가 보낸 우편(환영 우편, 20261226000000_welcome_mail.sql)은 sender 'SYSTEM', 관리자 우편·예전 서버는 None"""
        rows = [{"id": 1, "title": "달팽이 선물", "sender": "SYSTEM"}, {"id": 2, "title": "점검", "sender": None},
                {"id": 3, "title": "예전"}, {"id": 4, "title": "이상", "sender": 5}]
        got = {m["id"]: m["sender"] for m in N.clean_ops_rows(rows)}
        self.assertEqual(got, {1: "SYSTEM", 2: None, 3: None, 4: None})

    def test_reward_and_expiry(self):
        self.assertFalse(N.has_reward({"gems": 0, "coins": 0, "items": []}))
        self.assertTrue(N.has_reward({"items": [it("auto")]}))
        self.assertFalse(N.expired({"expires_at": None}, 10))
        self.assertTrue(N.expired({"expires_at": 10}, 10))
        self.assertFalse(N.expired({"expires_at": 11}, 10))

    def test_parse_names(self):
        self.assertEqual(N.parse_names(" 가나 , 다라\n\n가나,ABC\nabc "), ["가나", "다라", "ABC"])

    def test_send_problems(self):
        now = 1000.0
        self.assertEqual(N.send_problems("제목", "", 0, 0, ["a"], False, None, now), [])
        self.assertEqual(N.send_problems(" ", "x" * 501, 1001, 0, [], False, now + 60, now),
                         ["mail_title", "mail_body", "mail_reward", "mail_to_invalid", "mail_expiry_invalid"])
        self.assertEqual(N.send_problems("t", "", 0, 0, [], True, now + 3600, now, [it("car")]), ["mail_items"])
        self.assertEqual(N.send_problems("t", "", 0, 0, [], True, None, now, [it("auto")] * 21), ["mail_items"])
        for k in ("mail_title", "mail_body", "mail_reward", "mail_items", "mail_to_invalid", "mail_expiry_invalid"):
            self.assertIn(k, ADMIN_MESSAGES)

    def test_clean_sent_list(self):
        rows = N.clean_sent_list([{"id": 1, "title": "t", "recipients": 2, "claimed": 5, "to_all": True,
                                   "items": [it("slot", "", 2)], "by": ""}, {"id": "x"}])
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["claimed"], rows[0]["to_all"], rows[0]["by"], rows[0]["items"]), (2, True, None,
                                                                                                    [it("slot", "", 2)]))


class MailboxApiTest(unittest.TestCase):
    def setUp(self):
        self.cloud = AdminCloud()
        self.addCleanup(self.cloud.close)
        for uid, nick, role in (("a", "에이", "user"), ("b", "Bee", "user"), ("boss", "관리", "owner")):
            self.cloud.add_user(uid, nick, role=role)

    def box(self, uid):
        auth = FakeAuth(uid, f"acc-{uid}")
        return N.Mailbox(Client(self.cloud.url, KEY, token=auth.access_token, sleep=lambda s: None), auth)

    def test_send_inbox_claim(self):
        boss = self.box("boss")
        self.assertEqual(boss.admin_recipients(["에이", "bee", "없음"]), {"count": 2, "missing": ["없음"]})
        with self.assertRaises(AdminApiError) as cm:
            boss.admin_send("점검", "", 1, 0, ["에이", "없음"], False)
        self.assertIn("없음", str(cm.exception))
        self.assertEqual(self.cloud.ops_mail, {})                          # 아무에게도 보내지 않음
        items = [it("animal", "cat", 2), it("basket", "", 1)]
        sent = boss.admin_send("점검 보상", "미안해요\r\n", 30, 1000, ["에이", "BEE"], False, time.time() + 3600, items)
        self.assertEqual(sent["recipients"], 2)
        self.assertEqual(self.cloud.mail_sends[-1]["p_items"], items)
        self.assertEqual(self.cloud.mail_sends[-1]["p_body"], "미안해요")
        a = self.box("a")
        rows = a.inbox()
        self.assertEqual([(m["kind"], m["title"], m["items"]) for m in rows], [("ops", "점검 보상", items)])
        self.assertEqual(a.claim(rows), 1)
        self.assertEqual(a.claim(rows), 0)                                  # 두 번 받지 않음
        listed = boss.admin_list()
        self.assertEqual((listed[0]["recipients"], listed[0]["claimed"], listed[0]["items"]), (2, 1, items))

    def test_app_checks_before_sending(self):
        boss = self.box("boss")
        with self.assertRaises(AdminError) as cm:
            boss.admin_send("t", "", 0, 0, ["에이"], False, items=[it("car")])
        self.assertEqual(str(cm.exception), ADMIN_MESSAGES["mail_invalid"])
        with self.assertRaises(AdminError):
            boss.admin_recipients([], False)
        self.assertEqual(self.cloud.mail_sends, [])

    def test_not_admin(self):
        with self.assertRaises(AdminApiError) as cm:
            self.box("a").admin_list()
        self.assertTrue(cm.exception.matches("not_admin"))

    def test_old_server_falls_back_to_arcade(self):
        self.cloud.mail_old = True
        self.cloud.arcade_mail.append({"id": 1, "user_id": "a", "game": "word_rain", "week": self.cloud.arcade_week(1),
                                       "gems": 50, "rank": 1, "claimed_at": None})
        rows = self.box("a").inbox()
        self.assertEqual([(m["kind"], m["key"]) for m in rows], [("arcade", 1)])


class TextTest(unittest.TestCase):
    def test_item_text(self):
        aid, name = ANIMALS[0]["id"], ANIMALS[0]["name"]
        self.assertEqual(M.item_text(it("animal", aid, 2)), f"동물: {name} ×2")
        self.assertEqual(M.item_text(it("animal", "zzz")), "동물: zzz")
        self.assertEqual(M.item_text(it("level", FIRST["id"], 3)), f"작물 레벨업: {FIRST['name']} +3")
        self.assertEqual(M.item_text(it("basket", "", 2)), "바구니 확장 +200칸")
        self.assertEqual(M.item_text(it("slot", "", 1)), "화면 안 동물 칸 +1")
        self.assertEqual(M.item_text(it("auto")), "자동 수확")
        self.assertEqual(M.item_text(it("boost", BOOSTS[0]["id"], 2)), f"작물 부스트: {BOOSTS[0]['name']} ×2")

    def test_items_text_marks_owned(self):
        g = game()
        self.assertEqual(M.items_text([it("skin", "green"), it("auto")], g), "스킨: 기본 녹색 (이미 가짐) · 자동 수확")
        self.assertEqual(M.items_text([it("skin", "green")]), "스킨: 기본 녹색")       # game 없이는 까닭 없음

    def test_granted_text(self):
        res = [{"kind": "basket", "id": "", "n": 5, "got": 3, "why": "max"},
               {"kind": "auto", "id": "", "n": 1, "got": 0, "why": "owned"},
               {"kind": "slot", "id": "", "n": 1, "got": 1, "why": None}]
        self.assertEqual(M.granted_text(res), "바구니 확장 +300칸 (최대) · 자동 수확 (이미 가짐) · 화면 안 동물 칸 +1")

    def test_choices_and_add(self):
        self.assertEqual(M.item_choices("basket"), [("", "바구니 확장")])
        self.assertEqual([c[0] for c in M.item_choices("animal")], [a["id"] for a in ANIMALS if a.get("id")])
        self.assertNotIn("b5", [c[0] for c in M.item_choices("boost")])
        items = M.add_item([], "animal", "cat", 2)
        items = M.add_item(items, "animal", "cat", 99)
        items = M.add_item(items, "skin", "green", 5)
        items = M.add_item(items, "skin", "green", 5)
        self.assertEqual(items, [it("animal", "cat", 100), it("skin", "green", 1)])
        self.assertFalse(M.has_count("skin"))
        self.assertTrue(M.has_count("slot"))

    def test_ops_row_and_bonus(self):
        row = {"title": "점검 보상", "body": "미안해요", "gems": 30, "coins": 1000, "expires_at": None,
               "items": [it("auto")], "claimed_at": None}
        title, desc, state = V.ops_mail_row(row, False, False)
        self.assertEqual((title, desc, state), ("점검 보상", "미안해요\n보석 30 · 코인 1,000\n자동 수확", ""))
        self.assertEqual(V.claim_label({"items": [it("auto")]}), "받기")
        self.assertEqual(V.claim_label({}), "확인")
        self.assertEqual(V.ops_bonus_text("t", 0, 0, [{"kind": "auto", "id": "", "n": 1, "got": 1, "why": None}]),
                         "'t' 우편을 받았어요: 자동 수확")
        self.assertEqual(V.ops_mail_row(row, False, True)[2], V.EXPIRED)

    def test_ops_row_sender(self):
        """보낸 이가 있으면(서버가 보낸 우편) 설명 맨 아래 줄에 '보낸 이: SYSTEM', 없으면 줄 없음"""
        row = {"title": "달팽이 선물", "body": "환영해요", "gems": 0, "coins": 0, "expires_at": None,
               "items": [it("animal", "snail")], "claimed_at": None, "sender": "SYSTEM"}
        desc = V.ops_mail_row(row, False, False)[1]
        self.assertEqual(desc.splitlines()[0], "환영해요")
        self.assertEqual(desc.splitlines()[-1], "보낸 이: SYSTEM")
        self.assertNotIn("보낸 이", V.ops_mail_row(dict(row, sender=None), False, False)[1])
        self.assertEqual(V.sender_text(None), "")

    def test_admin_texts(self):
        self.assertEqual(A.mail_reward(0, 0), "보상 없음 (글만)")
        self.assertEqual(A.mail_reward(1, 2, [it("auto")]), "보석 1 · 코인 2 · 자동 수확")
        self.assertIn("2명", A.mail_confirm(2, False, "t", 1, 0, [it("auto")]))
        self.assertIn("자동 수확", A.mail_preview("t", 0, 0, None, ["a"], False, [it("auto")]))
        self.assertEqual(A.mail_problems("t", "", 0, 0, ["a"], False, None, 0.0, [it("car")]),
                         [ADMIN_MESSAGES["mail_items"]])


if __name__ == "__main__":
    unittest.main()
