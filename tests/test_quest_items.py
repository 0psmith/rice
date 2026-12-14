"""도전과제 물건 보상과 1회성 과제 테스트 (이슈 #224, 설계 docs/plans/2026-12-13-도전과제-물건-보상.md).
설정 줄의 items·1회성 max(core/quest.py), 새 진행도(평생 타자·동물 켬·서버가 센 대표·친구), 도전과제 탭 맨 위,
Game.toggle_animal 의 seen 표시, 보상 글(view/quests.py), 서버 답 정리(net/quest.py), 받기(ui/quest.py: grant 의 물건을 Game.grant 로),
서버 진행도 다시 읽기(poke), 관리 창 퀘스트 탭의 물건 고르기(view/admin.py, ui/windows/admin.py), 플레이 기록 글.
가짜 서버(online_fake.FakeCloud·admin_fake.AdminCloud)와 임시 저장 폴더만 씁니다. SSALMEOK_SHOTS 에 폴더를 주면
창 그림(224-quest-achievements, 224-admin-quest-items)을 저장합니다."""
import copy
import unittest
from unittest import mock

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from test_admin import AdminUICase
from test_online_ui import buttons, texts
from test_quest_service import QuestCase
import test_quest_ui
from test_quest_ui import claim_buttons

from ssalmeok.core.balance.quests import (ACH_STEPS, DEFAULT_QUESTS, ONE_TIME_KINDS, QUEST_ITEMS_MAX, QUEST_KEY_BASE,
                                          SEEN_KEYS, SERVER_KINDS)
from PySide6.QtWidgets import QScrollArea

from ssalmeok.core.farm import new_farm
from ssalmeok.core.game import Game
from ssalmeok.core.quest import ach_progress, ach_rows, clean_config, clean_items, clean_line, ready_ids
from ssalmeok.net import quest as NQ
from ssalmeok.ui.windows import admin as WA
from ssalmeok.ui.windows import quests as WQ
from ssalmeok.view import admin as A
from ssalmeok.view import game_log as G
from ssalmeok.view import quests as V

SQUIRREL = {"kind": "animal", "id": "flying_squirrel", "n": 1}
TUTORIAL = ("showcase_animal", "showcase_crop", "frame_set", "animal_screen", "animal_taskbar", "friend_first", "friend_visit")


def ach_line(**kw):
    line = {"id": "an", "type": "animals", "name": "동물 모음", "step": 10, "gems": 5}
    line.update(kw)
    return line


# 도전과제 탭에 보이는 1회성 과제 순서 (기본 설정 순서, 이슈 #256)
ONE_TIME_ORDER = ["keys_reach", "animal_screen", "animal_taskbar", "friend_first", "friend_visit",
                  "showcase_animal", "showcase_crop", "frame_set"]


# ---------- 설정 ----------
class ConfigTest(unittest.TestCase):
    def test_defaults(self):
        self.assertEqual(clean_config(DEFAULT_QUESTS), DEFAULT_QUESTS)
        lines = {x["type"]: x for x in DEFAULT_QUESTS["achievements"]}
        self.assertEqual(lines["keys_reach"], {"id": "keys_reach", "type": "keys_reach", "name": "타자 950,914회 달성",
                                               "step": 950914, "gems": 0, "max": 1, "items": [SQUIRREL]})
        self.assertEqual(ACH_STEPS["keys_reach"][0] <= 950914 <= ACH_STEPS["keys_reach"][1], True)
        names = {"showcase_animal": "대표동물 등록해보기", "showcase_crop": "대표작물 등록해보기", "frame_set": "테두리 적용해보기",
                 "animal_screen": "화면 안 동물 등록해보기", "animal_taskbar": "작업표시줄 동물 등록해보기",
                 "friend_first": "처음으로 친구 등록해보기", "friend_visit": "친구농장 구경해보기"}
        for kind, name in names.items():
            self.assertEqual(lines[kind], {"id": kind, "type": kind, "name": name, "step": 1, "gems": 5, "max": 1})
        self.assertEqual(set(ONE_TIME_KINDS), set(names) | {"keys_reach"})
        self.assertTrue(set(SERVER_KINDS) <= set(ONE_TIME_KINDS))
        self.assertIn("animal_screen", SEEN_KEYS)
        self.assertIn("animal_taskbar", SEEN_KEYS)

    def test_clean_items(self):
        self.assertEqual(clean_items([]), [])
        self.assertEqual(clean_items([{"kind": "animal", "id": "cat", "n": 3.0}, {"kind": "frame", "id": "gold", "n": 1}]),
                         [{"kind": "animal", "id": "cat", "n": 3}, {"kind": "frame", "id": "gold", "n": 1}])
        bad = ([{"kind": "font", "id": "a", "n": 1}], [{"kind": "skin", "id": "a", "n": 2}], [{"kind": "animal", "id": "a", "n": 101}],
               [{"kind": "animal", "id": "", "n": 1}], [{"kind": "animal", "id": "A", "n": 1}], [{"kind": "animal", "id": "a", "n": True}],
               [{"kind": "animal", "id": "a", "n": 1, "x": 1}], [{"kind": "animal", "id": "a"}], ["x"], {"kind": "animal"},
               [{"kind": "animal", "id": f"a{i}", "n": 1} for i in range(QUEST_ITEMS_MAX + 1)])
        for b in bad:
            self.assertIsNone(clean_items(b), b)
        self.assertEqual(len(clean_items([{"kind": "animal", "id": f"a{i}", "n": 1} for i in range(QUEST_ITEMS_MAX)])), QUEST_ITEMS_MAX)

    def test_clean_line(self):
        got = clean_line("achievements", ach_line(items=[{"kind": "skin", "id": "night", "n": 1}], zzz=1))
        self.assertEqual(got["items"], [{"kind": "skin", "id": "night", "n": 1}])
        self.assertNotIn("items", clean_line("achievements", ach_line(items=[])))           # 빈 목록은 뺌
        self.assertNotIn("items", clean_line("achievements", ach_line(items=None)))
        self.assertIsNone(clean_line("achievements", ach_line(items=[{"kind": "font", "id": "a", "n": 1}])))   # 줄 전체를 뺌
        daily = {"id": "g", "type": "gacha", "name": "x", "target": 1, "gems": 5, "items": [SQUIRREL]}
        self.assertNotIn("items", clean_line("daily", daily))                               # 일일 줄은 물건 없음
        one = {"id": "fv", "type": "friend_visit", "name": "x", "step": 1, "gems": 5}
        self.assertEqual(clean_line("achievements", one)["max"], 1)                         # 1회성은 max 1
        self.assertEqual(clean_line("achievements", dict(one, max=9))["max"], 1)
        self.assertIsNone(clean_line("achievements", dict(one, max=0)))                     # 범위 밖이면 그래도 뺌
        self.assertIsNone(clean_line("achievements", dict(one, step=2)))                    # 튜토리얼 과제는 단계 1
        self.assertIsNotNone(clean_line("achievements", {"id": "k", "type": "keys_reach", "name": "x", "step": 50000, "gems": 0}))


# ---------- 진행도와 줄 ----------
class ProgressTest(unittest.TestCase):
    def test_farm_kinds(self):
        farm = new_farm()
        self.assertEqual(ach_progress("keys_reach", farm), farm["counts"]["keys"])
        farm["counts"]["keys"] = 960000
        self.assertEqual(ach_progress("keys_reach", farm), 960000)
        self.assertEqual((ach_progress("animal_screen", farm), ach_progress("animal_taskbar", farm)), (0, 0))
        farm["animal_on"] = ["cat"]
        self.assertEqual((ach_progress("animal_screen", farm), ach_progress("animal_taskbar", farm)), (1, 0))
        farm["animal_on"], farm["quest"]["seen"] = [], ["animal_taskbar"]
        self.assertEqual((ach_progress("animal_screen", farm), ach_progress("animal_taskbar", farm)), (0, 1))

    def test_server_kinds(self):
        farm = new_farm()
        for k in SERVER_KINDS:
            self.assertEqual(ach_progress(k, farm), 0)                         # 로그인 전: 0
            self.assertEqual(ach_progress(k, farm, server={k: 1}), 1)
        self.assertEqual(ach_progress("friend_first", farm, server={"friend_first": True}), 0)     # 이상한 값은 0

    def test_toggle_animal_marks_seen(self):
        g = Game(new_farm())
        g.farm["animals"] = {"cat": 1}
        self.assertEqual(g.toggle_animal(False, "cat"), "on")
        self.assertEqual(g.toggle_animal(False, "cat"), "off")
        self.assertIn("animal_screen", g.farm["quest"]["seen"])                # 꺼도 켠 적은 남음
        self.assertNotIn("animal_taskbar", g.farm["quest"]["seen"])
        self.assertEqual(ach_progress("animal_screen", g.farm), 1)
        g.toggle_animal(True, "cat")
        self.assertIn("animal_taskbar", g.farm["quest"]["seen"])
        self.assertIsNone(g.toggle_animal(True, "dog"))                        # 없는 동물은 표시도 없음
        self.assertEqual(g.farm["quest"]["seen"].count("animal_taskbar"), 1)

    def test_rows_one_time_first(self):
        cfg = clean_config(DEFAULT_QUESTS)
        farm = new_farm()
        farm["counts"]["keys"] = 1_000_000
        rows = ach_rows(cfg, farm, {}, server={"showcase_animal": 1})
        kinds = [r["type"] for r in rows]
        self.assertEqual(kinds[:8], ONE_TIME_ORDER)                             # 1회성 과제가 맨 위 (설정 순서)
        self.assertEqual(kinds[8], "animals")
        by = {r["type"]: r for r in rows}
        self.assertTrue(by["keys_reach"]["one_time"])
        self.assertFalse(by["animals"]["one_time"])
        self.assertEqual(by["keys_reach"]["items"], [SQUIRREL])
        self.assertEqual(by["animals"]["items"], [])
        self.assertEqual((by["keys_reach"]["ready"], by["keys_reach"]["gems"]), (1, 0))
        self.assertEqual(by["showcase_animal"]["ready"], 1)
        self.assertEqual(by["showcase_crop"]["ready"], 0)
        done = ach_rows(cfg, farm, {"keys_reach": 950914}, server={})
        self.assertTrue(next(r for r in done if r["type"] == "keys_reach")["done"])
        _d, a = ready_ids(cfg, farm, "2026-12-13", (), {}, True, 0, None, {"friend_visit": 1})
        self.assertIn("keys_reach", a)
        self.assertIn("friend_visit", a)
        self.assertNotIn("friend_first", a)


# ---------- 화면 글자 ----------
class TextTest(unittest.TestCase):
    def test_reward_and_bonus(self):
        self.assertEqual(V.reward_text(5), "보석 5개")
        self.assertEqual(V.reward_text(0), "보석 0개")
        self.assertEqual(V.reward_text(0, [{"kind": "animal", "id": "nope_pet", "n": 1}]), "동물: nope_pet")
        self.assertEqual(V.reward_text(5, [{"kind": "animal", "id": "nope_pet", "n": 2}]), "보석 5개 · 동물: nope_pet ×2")
        self.assertEqual(V.bonus_text(3), "보석 3개를 받았어요!")
        self.assertEqual(V.bonus_text(0, [{"kind": "animal", "id": "nope_pet", "n": 1}]), "보상을 받았어요! 동물: nope_pet")

    def test_ach_line(self):
        cfg = clean_config(DEFAULT_QUESTS)
        farm = new_farm()
        rows = {r["type"]: r for r in ach_rows(cfg, farm, {})}
        sq = rows["keys_reach"]
        _id, title, reward, state = V.ach_line(sq, 0)
        self.assertEqual(title, "타자 950,914회 달성 (0/950,914)")             # 목표 타자 과제만 진행도를 보임 (이슈 #256)
        over = dict(sq, progress=1_000_000, ready=1)                          # 목표에서 멈춰 보임
        self.assertEqual(V.ach_line(over, 0)[1], "타자 950,914회 달성 (950,914/950,914)")
        self.assertTrue(reward.startswith("동물: "))
        self.assertEqual(state, V.WAIT)
        _id, title, reward, _st = V.ach_line(rows["showcase_animal"], 5, logged_in=False)
        self.assertEqual((title, reward), ("대표동물 등록해보기", "보석 5개"))
        self.assertIn("동물 모으기(1) (0/10)", V.ach_line(rows["animals"], 5)[1])   # 보통 과제는 그대로
        self.assertEqual(V.ach_line(rows["auto"], 20)[1], "자동 수확을 구매함")      # 최대 1단계인 보통 과제도 이름만
        self.assertEqual(V.ach_line(rows["crops"], 10)[1], "작물 모으기(1) (0/1)")   # 처음 작물은 빼고 셈
        self.assertEqual(V.ach_line(rows["basket_full"], 20)[1], "바구니를 꽉 채워 봤음")
        done = {r["type"]: r for r in ach_rows(cfg, farm, {"keys_reach": 950914})}["keys_reach"]
        self.assertEqual(V.ach_line(done, 0)[1:], ("타자 950,914회 달성 (완료)", V.reward_text(0, [SQUIRREL]), V.DONE))

    def test_game_log_quest_items(self):
        title, detail, _tail = G.row_lines({"kind": "quest", "data": {
            "grant": 9, "gems": 0, "gems_bal": [3, 3], "ach": {"keys_reach": [0, 950914]},
            "items": [{"kind": "animal", "id": "flying_squirrel", "n": 1, "got": 1, "why": None}]}})
        self.assertIn("물건", title)
        self.assertIn("1개 중 1개 받음", detail)
        title, _detail, _tail = G.row_lines({"kind": "quest", "data": {"grant": 2, "gems": 5, "gems_bal": [0, 5]}})
        self.assertNotIn("물건", title)


# ---------- 서버 답 ----------
class NetTest(unittest.TestCase):
    def test_clean_state(self):
        got = NQ.clean_state({"day": "2026-12-13", "progress": {"friend_first": 1, "showcase_crop": "0", "nope": 1, "frame_set": -1},
                              "pending": [{"id": 4, "gems": 0, "items": [SQUIRREL, {"kind": "zzz", "id": "a", "n": 1}]},
                                          {"id": 5, "gems": 2, "items": []}]})
        self.assertEqual(got["progress"], {"friend_first": 1, "showcase_crop": 0})
        self.assertEqual(got["pending"], [{"id": 4, "gems": 0, "items": [SQUIRREL]}, {"id": 5, "gems": 2}])
        self.assertEqual(NQ.clean_state({"day": "x"})["progress"], {})                # 예전 서버

    def test_clean_claim(self):
        got = NQ.clean_claim({"grant": {"id": 3, "gems": 0, "items": [{"kind": "skin", "id": "night", "n": 4},
                                                                       {"kind": "animal", "id": "cat", "n": 100},
                                                                       {"kind": "animal", "id": "cat", "n": 101}]}, "done": ["k"]})
        self.assertEqual(got["grant"], {"id": 3, "gems": 0, "items": [{"kind": "skin", "id": "night", "n": 1},
                                                                      {"kind": "animal", "id": "cat", "n": 100}]})


# ---------- 받기 (QuestService) ----------
class ClaimItemsTest(QuestCase):
    def test_claim_squirrel(self):
        farm = new_farm()
        farm["counts"]["keys"] = 1_000_000
        q = self.service(farm=farm)
        self.assertIn("keys_reach", q.ready()[1])
        gems = self.ctl.game.gems
        log = mock.Mock()
        self.ctl.game_log = log
        self.assertTrue(q.claim(ach=["keys_reach"]))
        self.settle()
        self.ctl.game_log = None
        self.assertEqual(self.ctl.game.farm["animals"].get("flying_squirrel"), 1)          # Game.grant 로 동물
        self.assertEqual(self.ctl.game.gems, gems)                                         # 보석 0
        self.assertEqual(self.cloud.quest_grants[0]["items"], [SQUIRREL])
        self.assertIsNotNone(self.cloud.quest_grants[0]["delivered_at"])
        self.assertIn(QUEST_KEY_BASE + 1, self.server_farm()["arcade"]["claimed"])
        self.assertEqual(self.server_farm()["animals"].get("flying_squirrel"), 1)
        self.assertEqual(q.notice, V.bonus_text(0, [SQUIRREL]))
        data = log.record.call_args[0][1]
        self.assertEqual(data["items"], [dict(SQUIRREL, got=1, why=None)])
        self.assertNotIn("keys_reach", q.ready()[1])
        row = next(r for r in q.achievements() if r["type"] == "keys_reach")
        self.assertTrue(row["done"])

    def test_settle_restores_items(self):
        q = self.service()
        self.cloud.quest_grants.append({"id": 7, "user_id": "u1", "gems": 0, "items": [SQUIRREL], "detail": {}, "delivered_at": None})
        q.refresh()
        self.settle()
        self.assertEqual(self.ctl.game.farm["animals"].get("flying_squirrel"), 1)
        self.assertIsNotNone(self.cloud.quest_grants[0]["delivered_at"])
        self.assertIn(V.bonus_text(0, [SQUIRREL]), q.notice)
        q.refresh()                                                        # 두 번 넣지 않음
        self.settle()
        self.assertEqual(self.ctl.game.farm["animals"].get("flying_squirrel"), 1)

    def test_server_progress_and_poke(self):
        q = self.service()
        self.assertEqual(q.server(), {k: 0 for k in SERVER_KINDS})
        self.assertNotIn("showcase_animal", q.ready()[1])
        self.cloud.showcases["u1"] = {"crop": None, "animals": ["cat"], "frame": None}
        self.cloud.farms["u2"] = {"nickname": "친구", "animals": []}
        self.svc.social.friend_farm("u2")                                 # 친구 농장을 보면 서버가 표시를 남김
        from ssalmeok.ui.quest import poke
        poke(self.ctl)
        self.assertTrue(q.soon.isActive())
        q.soon.stop()
        q.refresh()
        self.settle()
        self.assertEqual(q.server()["showcase_animal"], 1)
        self.assertEqual(q.server()["friend_visit"], 1)
        self.assertIn("showcase_animal", q.ready()[1])
        gems = self.ctl.game.gems
        self.assertTrue(q.claim(ach=["showcase_animal", "friend_visit"]))
        self.settle()
        self.assertEqual(self.ctl.game.gems, gems + 10)
        self.assertEqual(self.cloud.quest_grants[0].get("items"), [])

    def test_old_server_no_progress(self):
        self.cloud.quest_items_old = True
        self.cloud.showcases["u1"] = {"crop": "쌀", "animals": ["cat"], "frame": None}
        q = self.service()
        self.assertEqual(q.server(), {})
        self.assertNotIn("showcase_animal", q.ready()[1])                 # 서버가 세지 않으면 받을 수 없음

    def test_poke_logged_out(self):
        self.service(uid=None)
        self.q.poke()
        self.assertFalse(self.q.soon.isActive())


# ---------- 퀘스트 창 ----------
class QuestWindowItemsTest(test_quest_ui.QuestUITest):
    """퀘스트 창 도우미(logged_in_window·open·settle)만 빌려 씀: 물려받은 테스트는 test_quest_ui 에서 돌므로 여기서는 끔"""

    def test_one_time_rows_on_top(self):
        def edit(farm):
            farm["counts"]["keys"] = 1_000_000
            farm["animals"] = {"cat": 1}
            farm["animal_on"] = ["cat"]
        win, q = self.logged_in_window(edit)
        qw = self.open(win)
        qw.select_tab(WQ.ACH_TAB)
        self.settle(q)
        t = texts(qw)
        self.assertIn("화면 안 동물 등록해보기", t)
        self.assertIn("대표동물 등록해보기", t)
        self.assertTrue(any(x.startswith("동물: ") for x in t))           # 날다람쥐 과제의 보상 글
        btns = claim_buttons(qw)
        self.assertTrue(btns["keys_reach"].isEnabled())
        self.assertTrue(btns["animal_screen"].isEnabled())
        self.assertFalse(btns["showcase_animal"].isEnabled())
        order = [b.property("quest_id") for b in sorted(btns.values(), key=lambda b: b.mapTo(qw, b.rect().topLeft()).y())]
        self.assertEqual(order[:8], ONE_TIME_ORDER)
        self.shot(qw, "224-quest-achievements")
        btns["keys_reach"].click()
        self.settle(q)
        self.assertEqual(win.ctl.game.farm["animals"].get("flying_squirrel"), 1)


for _name in [n for n in vars(test_quest_ui.QuestUITest) if n.startswith("test_")]:
    setattr(QuestWindowItemsTest, _name, None)     # 물려받은 테스트는 돌리지 않음 (None 은 unittest 가 모음에서 뺌)


# ---------- 관리 창 ----------
class AdminItemsViewTest(unittest.TestCase):
    def setUp(self):
        self.cfg = clean_config(DEFAULT_QUESTS)

    def test_draft_and_payload(self):
        d = A.quest_draft(self.cfg)
        rows = {r["type"]: r for r in d["achievements"]}
        self.assertEqual(rows["keys_reach"]["items"], [SQUIRREL])
        self.assertEqual(rows["animals"]["items"], [])
        self.assertEqual(rows["friend_visit"]["max"], 1)
        p = A.quest_payload(d)
        self.assertEqual(p["achievements"], self.cfg["achievements"])      # 빈 물건은 보내지 않음, 1회성 max 1 그대로
        self.assertFalse(A.quest_changed(d, A.quest_draft(self.cfg)))
        A.quest_add_item(rows["animals"], "frame", "gold", 3)
        A.quest_add_item(rows["animals"], "animal", "cat", 2)
        A.quest_add_item(rows["animals"], "animal", "cat", 2)
        A.quest_add_item(rows["animals"], "font", "x", 1)                  # 도전과제 물건 종류가 아님
        self.assertEqual(rows["animals"]["items"], [{"kind": "frame", "id": "gold", "n": 1}, {"kind": "animal", "id": "cat", "n": 4}])
        self.assertTrue(A.quest_changed(d, A.quest_draft(self.cfg)))
        self.assertEqual(A.quest_problems(d), [])
        A.quest_remove_item(rows["animals"], 0)
        self.assertEqual(rows["animals"]["items"], [{"kind": "animal", "id": "cat", "n": 4}])
        for i in range(QUEST_ITEMS_MAX + 2):
            A.quest_add_item(rows["animals"], "animal", f"a{i}", 1)
        self.assertEqual(len(rows["animals"]["items"]), QUEST_ITEMS_MAX)
        self.assertFalse(A.quest_can_add_item(rows["animals"]))
        rows["animals"]["items"].append({"kind": "animal", "id": "zz", "n": 1})
        self.assertTrue(any("보상 물건" in x for x in A.quest_problems(d)))

    def test_texts(self):
        d = A.quest_draft(self.cfg)
        rows = {r["type"]: r for r in d["achievements"]}
        self.assertEqual(A.QUEST_PICK_KINDS, ["animal", "skin", "effect", "frame"])
        self.assertIn(A.QUEST_ONE_TIME, A.quest_type_line("achievements", rows["friend_visit"]))
        self.assertIn("목표 10,000~100,000,000", A.quest_type_line("achievements", rows["keys_reach"]))
        self.assertTrue(A.quest_fixed_step("achievements", rows["friend_visit"]))
        self.assertFalse(A.quest_fixed_step("achievements", rows["keys_reach"]))
        self.assertTrue(A.quest_one_time(rows["keys_reach"]))
        self.assertEqual(A.quest_item_line(rows["animals"]), A.QUEST_ITEMS_EMPTY)
        for kind in ONE_TIME_KINDS:
            self.assertIn(kind, A.QUEST_ACH_NAMES)


class AdminItemsUITest(AdminUICase):
    def test_pick_items_and_apply(self):
        win, aw = self.open_admin()
        self.tab(aw, WA.QUEST)
        aw.confirm = lambda *a, **k: True
        self.assertEqual(len(buttons(aw, A.QUEST_ITEM_PICK)), len(DEFAULT_QUESTS["achievements"]))
        row = next(r for r in aw.q_draft["achievements"] if r["type"] == "animals")
        aw.toggle_quest_items(row)
        self.idle()
        self.assertEqual(len(buttons(aw, A.QUEST_ITEM_DONE)), 1)
        aw.pick_quest_item_kind("frame")
        aw.q_item["id"] = None
        self.idle()
        buttons(aw, A.QUEST_ITEM_ADD)[0].click()                           # 테두리가 없으면 고를 것이 없음
        self.idle()
        self.assertEqual(row["items"], [])
        aw.pick_quest_item_kind("animal")
        self.idle()
        aw.q_item["n"] = 3
        buttons(aw, A.QUEST_ITEM_ADD)[0].click()
        self.idle()
        self.assertEqual(len(row["items"]), 1)
        self.assertEqual((row["items"][0]["kind"], row["items"][0]["n"]), ("animal", 3))
        done = buttons(aw, A.QUEST_ITEM_DONE)[0]
        for area in aw.findChildren(QScrollArea):
            if area.isAncestorOf(done):
                area.ensureWidgetVisible(done, 0, 160)                    # 펼친 고르기가 보이게
        self.idle()
        self.shot(aw, "224-admin-quest-items")
        buttons(aw, "적용")[0].click()
        self.idle()
        sent = self.cloud.quest_sets[-1]
        an = next(x for x in sent["achievements"] if x["type"] == "animals")
        self.assertEqual(an["items"], row["items"])
        self.assertNotIn("items", next(x for x in sent["achievements"] if x["type"] == "level"))
        self.assertEqual(next(x for x in self.cloud.quests["achievements"] if x["type"] == "animals")["items"], row["items"])
        row = next(r for r in aw.q_draft["achievements"] if r["type"] == "animals")
        self.assertEqual(aw.q_pick, "animals")                             # 적용한 뒤에도 고르던 줄은 펼친 그대로
        buttons(aw, A.MAIL_ITEM_REMOVE)[0].click()
        self.idle()
        self.assertEqual(row["items"], [])

    def test_one_time_rows_have_no_max(self):
        win, aw = self.open_admin()
        self.tab(aw, WA.QUEST)
        self.shot(aw, "224-admin-quest-tab")
        t = texts(aw)
        self.assertEqual(sum(1 for x in t if x == "최대"), len(DEFAULT_QUESTS["achievements"]) - len(ONE_TIME_KINDS))
        self.assertTrue(any(A.QUEST_ONE_TIME in x for x in t))


if __name__ == "__main__":
    unittest.main()
