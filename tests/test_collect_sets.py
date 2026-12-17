"""세트 도전과제 (이슈 #262, 설계 docs/plans/2026-12-17-세트-도전과제.md) 테스트: 정한 아이템을 모으면 보상을 한 번 받음.
규칙(core/quest.py 의 clean_set·set_rows), 화면 글자(view/quests.py, view/sets_admin.py), 관리자 통신(net/admin.py),
받기(ui/quest.py), 도전과제 창의 세트 줄과 펼치기, 콘텐츠 관리 창 '도전과제' 탭(만들기·고치기·숨기기·삭제).
가짜 서버만 씁니다. SSALMEOK_SHOTS 에 폴더를 주면 창 그림(set-*)을 저장합니다."""
import copy
import unittest
from unittest import mock

import test_quest_ui
import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from admin_fake import AdminCloud
from online_fake import err
from test_content_admin import ContentAdminCase, wait_until
from test_online_ui import buttons, texts
from test_quest_service import QuestCase
from test_quest_ui import claim_buttons
from test_window import APP

from PySide6.QtWidgets import QPushButton  # noqa: E402

from ssalmeok.core.balance.cosmetics import EFFECTS, SKINS  # noqa: E402
from ssalmeok.core.balance.quests import SET_NEED_MAX, SETS_MAX  # noqa: E402
from ssalmeok.core.animals import ANIMALS  # noqa: E402
from ssalmeok.core.farm import new_farm  # noqa: E402
from ssalmeok.core.quest import ach_rows, clean_config, clean_set, has_badge, ready_ids, set_rows  # noqa: E402
from ssalmeok.net.admin import ADMIN_MESSAGES, Admin, AdminApiError, AdminError  # noqa: E402
from ssalmeok.ui.windows import quests as W  # noqa: E402
from ssalmeok.view import content_admin as A  # noqa: E402
from ssalmeok.view import quests as V  # noqa: E402
from ssalmeok.view import sets_admin as S  # noqa: E402

SKIN = next(s["id"] for s in SKINS if s["id"] != "green")
SKIN2 = next(s["id"] for s in SKINS if s["id"] not in ("green", SKIN))
EFFECT = EFFECTS[0]["id"]
ANIMAL = ANIMALS[0]["id"]


def a_set(**kw):
    row = {"id": "set_1", "name": "봄 모으기", "gems": 5, "count": 3,
           "need": [{"kind": "skin", "id": SKIN}, {"kind": "effect", "id": EFFECT}, {"kind": "animal", "id": ANIMAL}],
           "items": [{"kind": "skin", "id": SKIN2, "n": 1}]}
    row.update(kw)
    return row


def full_farm():
    farm = new_farm()
    farm["skins"].append(SKIN)
    farm["effects"].append(EFFECT)
    farm["animals"][ANIMAL] = 2
    return farm


class CoreTest(unittest.TestCase):
    def test_clean_set(self):
        self.assertEqual(clean_set(dict(a_set(), zzz=1)), a_set())                  # 모르는 칸은 뺌
        self.assertEqual(clean_set(a_set(hidden=True))["hidden"], True)
        self.assertNotIn("hidden", clean_set(a_set(hidden=False)))
        need = a_set()["need"]
        for bad in (None, [], a_set(id="animals"), a_set(id="set_0"), a_set(name=""), a_set(name="가" * 21), a_set(need=[]),
                    a_set(need=need + need[:1]), a_set(need=[{"kind": "font", "id": "a"}], count=1),
                    a_set(need=[{"kind": "skin", "id": "A"}], count=1), a_set(need=[{"kind": "skin", "id": "a", "n": 1}], count=1),
                    a_set(need=[{"kind": "animal", "id": f"a{i}"} for i in range(SET_NEED_MAX + 1)]),
                    a_set(count=0), a_set(count=4), a_set(gems=-1), a_set(gems=1001), a_set(gems=0, items=[]), a_set(items=None),
                    a_set(items=[{"kind": "skin", "id": "a", "n": 2}]), a_set(hidden=1)):
            self.assertIsNone(clean_set(bad), bad)

    def test_config_keeps_good_sets_only(self):
        self.assertNotIn("sets", clean_config({}))                                  # 예전 서버와 같은 모양
        self.assertNotIn("sets", clean_config({"sets": "x"}))
        got = clean_config({"sets": [a_set(), a_set(name="같은 id"), a_set(id="set_2", count=9), a_set(id="set_3")]})
        self.assertEqual([s["id"] for s in got["sets"]], ["set_1", "set_3"])
        self.assertEqual(got["sets"][0]["name"], "봄 모으기")
        many = clean_config({"sets": [a_set(id=f"set_{i}") for i in range(1, SETS_MAX + 5)]})
        self.assertEqual(len(many["sets"]), SETS_MAX)
        self.assertEqual(clean_config(got), got)                                    # 캐시에서 다시 읽어도 그대로

    def test_progress(self):
        cfg = clean_config({"sets": [a_set()]})
        farm = new_farm()
        row = set_rows(cfg, farm)[0]
        self.assertEqual((row["got"], row["count"], row["progress"], row["ready"]), (0, 3, 0, 0))
        farm["rent"]["effect"][EFFECT] = 99999999999                                # 기간제는 세지 않음
        farm["animals"][ANIMAL] = 5                                                 # 여러 마리는 1개
        row = set_rows(cfg, farm)[0]
        self.assertEqual((row["got"], row["ready"]), (1, 0))
        self.assertEqual([n["owned"] for n in row["need"]], [False, False, True])
        row = ach_rows(cfg, full_farm())[0]                                         # 도전과제 줄 맨 위
        self.assertEqual((row["id"], row["ready"], row["gems"], row["upto"], row["done"]), ("set_1", 1, 5, 1, False))

    def test_claimed_once_even_if_count_changes(self):
        for count in (1, 2, 3):
            cfg = clean_config({"sets": [a_set(count=count)]})
            row = ach_rows(cfg, full_farm(), {"set_1": 1})[0]
            self.assertTrue(row["done"])
            self.assertEqual(row["ready"], 0)

    def test_partial_hidden_and_badge(self):
        farm = new_farm()
        farm["skins"].append(SKIN)
        cfg = {"sets": [a_set(count=1)]}
        self.assertEqual(ready_ids(cfg, farm, "2026-12-17"), ([], ["set_1"]))
        self.assertTrue(has_badge(cfg, farm, "2026-12-17", logged_in=True))
        self.assertEqual(set_rows({"sets": [a_set(hidden=True)]}, farm), [])


class ViewTest(unittest.TestCase):
    def test_quest_line(self):
        row = ach_rows(clean_config({"sets": [a_set()]}), full_farm())[0]
        line = V.ach_line(row, 5)
        self.assertEqual(line[:2], ("set_1", "봄 모으기 (3/3)"))
        self.assertTrue(line[2].startswith("보석 5개 · 스킨: "))
        self.assertEqual(line[3], V.READY)
        self.assertEqual(V.ach_line(row, 5, logged_in=False)[3], V.LOGIN)
        self.assertEqual(V.ach_line(dict(row, count=2), 5)[1], "봄 모으기 (2/2)")           # 더 모아도 필요 수에서 멈춤
        done = ach_rows(clean_config({"sets": [a_set()]}), full_farm(), {"set_1": 1})[0]
        self.assertEqual(V.ach_line(done, 5)[1::2], ("봄 모으기 (완료)", V.DONE))
        self.assertEqual(V.need_text(a_set()["need"], 3), "배경 1 · 효과 1 · 동물 1")
        self.assertEqual(V.need_text(a_set()["need"], 2), "배경 1 · 효과 1 · 동물 1 중 2개")
        self.assertIn("뽑기에서", V.need_cell({"kind": "animal", "id": ANIMAL, "owned": False})[1])
        self.assertEqual(V.need_cell({"kind": "skin", "id": "not_yet", "owned": False})[0], "not_yet")   # 모르는 것은 코드로

    def test_find_by_name_or_id(self):
        name = ANIMALS[0]["name"]
        self.assertIn(("animal", ANIMAL), [f[:2] for f in S.find_items(name)])
        self.assertIn(("animal", ANIMAL), [f[:2] for f in S.find_items(ANIMAL.upper())])
        self.assertEqual({f[0] for f in S.find_items("", "effect")}, {"effect"})
        self.assertEqual({f[0] for f in S.find_items("")}, {"skin", "effect", "animal"})           # 내장 테두리는 없음
        self.assertEqual(S.find_items("이런 아이템은 없음"), [])

    def test_draft(self):
        d = S.new_draft()
        self.assertEqual(len(S.problems(d)), 3)                         # 이름, 모을 것, 보상
        for it in a_set()["need"]:
            self.assertTrue(S.add_need(d, it["kind"], it["id"]))
        self.assertFalse(S.add_need(d, "skin", SKIN))                   # 같은 것은 한 번
        self.assertEqual(d["count"], 3)                                 # 기본은 전부
        d["count"] = 2
        S.add_need(d, "skin", SKIN2)
        self.assertEqual(d["count"], 2)                                 # 줄여 둔 필요 수는 그대로
        S.remove_need(d, 3)
        S.remove_need(d, 2)
        S.remove_need(d, 1)
        self.assertEqual((len(d["need"]), d["count"]), (1, 1))
        self.assertTrue(S.add_reward(d, "animal", ANIMAL, 2))
        self.assertTrue(S.add_reward(d, "animal", ANIMAL, 3))
        self.assertEqual(d["items"], [{"kind": "animal", "id": ANIMAL, "n": 5}])
        d["name"] = " 봄 "
        self.assertEqual(S.problems(d), [])
        self.assertEqual(S.payload(d)["name"], "봄")
        self.assertEqual(S.draft_of(a_set())["hidden"], False)
        self.assertIn("3명", S.delete_text(a_set(claimed=3)))
        self.assertEqual(S.change_text(a_set(claimed=0)), "")
        self.assertIn("다시 받을 수 없어요", S.change_text(a_set(claimed=2)))


class ClaimTest(QuestCase):
    def test_claim_set_once(self):
        self.cloud.set_rows = [a_set()]
        q = self.service(farm=full_farm())
        q.cfg = clean_config({"sets": [a_set()]})
        self.assertIn("set_1", q.ready()[1])
        gems = self.ctl.game.gems
        self.assertTrue(q.claim(daily=[], ach=["set_1"]))
        self.settle()
        self.assertEqual(self.ctl.game.gems, gems + 5)
        self.assertIn(SKIN2, self.ctl.game.farm["skins"])
        self.assertEqual(self.cloud.quest_ach[("u1", "set_1")], 1)
        self.assertNotIn("set_1", q.ready()[1])
        self.assertEqual(q.lines()[1][0][3], V.DONE)
        self.assertFalse(q.claim(daily=[], ach=["set_1"]))

    def test_server_decides_and_deleted_set(self):
        """앱에 남은 설정으로 받으려 해도 서버에서 지운 세트면 거절되고 농장은 그대로"""
        self.cloud.set_rows = [a_set(deleted=True)]
        q = self.service(farm=full_farm())
        q.cfg = clean_config({"sets": [a_set()]})
        gems = self.ctl.game.gems
        self.assertTrue(q.claim(daily=[], ach=["set_1"]))
        self.settle()
        self.assertEqual(self.ctl.game.gems, gems)
        self.assertNotIn(SKIN2, self.ctl.game.farm["skins"])
        self.assertIn(V.WHY_TEXT["unknown"], V.refused_text([{"id": "set_1", "why": "unknown"}]))


class WindowTest(test_quest_ui.QuestUITest):
    # 바탕 클래스의 테스트는 여기서 다시 돌리지 않음
    for _name in [n for n in dir(test_quest_ui.QuestUITest) if n.startswith("test_")]:
        locals()[_name] = None
    del _name

    def test_set_row_open_and_claim(self):
        self.cloud.set_rows = [a_set(), a_set(id="set_2", name="둘째 세트", need=[{"kind": "skin", "id": "not_yet"}], count=1)]

        def give(farm):
            farm["skins"].append(SKIN)
            farm["effects"].append(EFFECT)
        win, q = self.logged_in_window(give)
        q.cfg = clean_config({"sets": self.cloud.set_rows})
        qw = self.open(win)
        qw.select_tab(W.ACH_TAB)
        t = texts(qw)
        self.assertIn("봄 모으기 (2/3)", t)
        self.assertIn("배경 1 · 효과 1 · 동물 1", t)
        self.assertFalse(claim_buttons(qw)["set_1"].isEnabled())
        self.assertNotIn(ANIMALS[0]["name"], t)
        opener = next(b for b in qw.findChildren(QPushButton) if b.property("set_id") == "set_1")
        self.assertEqual(opener.text(), V.SET_OPEN)
        opener.click()
        APP.processEvents()
        self.assertIn(ANIMALS[0]["name"], texts(qw))                    # 없는 것도 이름이 보임
        self.assertEqual(len(buttons(qw, V.SET_CLOSE)), 1)
        self.shot(qw, "set-quest-open")
        win.ctl.game.farm["animals"][ANIMAL] = 1                        # 마지막 하나를 얻음
        win.ctl.emit({"animals"})
        self.settle(q)
        self.assertIn("봄 모으기 (3/3)", texts(qw))
        claim_buttons(qw)["set_1"].click()
        self.settle(q)
        self.assertIn("봄 모으기 (완료)", texts(qw))
        self.assertIn(SKIN2, win.ctl.game.farm["skins"])
        self.shot(qw, "set-quest-done")
        buttons(qw, V.SET_CLOSE)[0].click()
        APP.processEvents()
        self.assertEqual(buttons(qw, V.SET_CLOSE), [])
        qw.close()


class AdminTabTest(ContentAdminCase):
    def setUp(self):
        with mock.patch("test_online_ui.FakeCloud", AdminCloud):
            super().setUp()

    def open_sets(self, role="admin"):
        win, cw = self.open_content(role)
        size = cw.size()
        cw.select_tab(A.WINDOW_TABS.index(A.SET_TAB))
        self.wait(cw)
        self.assertEqual(cw.size(), size)
        return win, cw, cw.sets

    def wait(self, cw):
        self.assertTrue(wait_until(lambda: not cw.loading))
        self.idle()

    def test_create_edit_hide_delete(self):
        win, cw, tab = self.open_sets()
        self.assertEqual(cw.hint.text(), S.HINT)
        self.assertIn(S.EMPTY, texts(cw))
        tab.new_btn.click()
        ed = tab.editor
        self.assertTrue(tab.editing())
        self.assertFalse(ed.save_btn.isEnabled())
        ed.name_ed.setText("봄 모으기")
        for kind, iid in (("skin", SKIN), ("effect", EFFECT), ("animal", ANIMAL)):
            ed.need_find.pick_kind(kind)
            ed.need_find.query.setText(iid)
            rows = [ed.need_find.list.item(i) for i in range(ed.need_find.list.count())]
            ed.need_find.list.setCurrentItem(next(r for r in rows if r.data(0x0100)[1] == iid))
            ed.need_find.add_btn.click()
        self.assertEqual(ed.count_box.value(), 3)
        self.assertFalse(ed.save_btn.isEnabled())                       # 보상이 아직 없음
        ed.gem_box.setValue(5)
        ed.item_find.query.setText(SKIN2)
        ed.item_find.add_btn.click()
        self.assertEqual(ed.draft["items"][0]["n"], 1)
        self.assertTrue(ed.save_btn.isEnabled())
        for _ in range(3):
            APP.processEvents()
        find = ed.need_find
        self.assertLessEqual(find.list.geometry().bottom(), find.add_btn.parentWidget().geometry().top())   # 찾은 목록이 눌리지 않음
        self.shot(cw, "set-editor")
        ed.scroll.verticalScrollBar().setValue(9999)
        APP.processEvents()
        self.shot(cw, "set-editor-bottom")
        ed.save_btn.click()
        self.assertTrue(cw.busy())
        self.wait(cw)
        self.assertFalse(tab.editing())
        self.assertEqual(self.cloud.set_rows, [a_set(items=self.cloud.set_rows[0]["items"])])
        self.assertTrue(self.ensure.return_value.check_now.called)      # 이 컴퓨터에도 바로
        self.assertIn(S.done_text(S.SAVE_DONE, "봄 모으기"), texts(cw))
        self.shot(cw, "set-list")
        # 고치기: 받은 사람이 있으면 한 번 묻고, 아니라고 하면 저장하지 않음
        self.cloud.quest_ach[("u9", "set_1")] = 1
        tab.load()
        self.wait(cw)
        self.assertEqual(tab.rows[0]["claimed"], 1)
        buttons(tab.row_widgets["set_1"], S.EDIT_TEXT)[0].click()
        ed.count_box.setValue(2)
        with mock.patch.object(cw, "confirm", return_value=False) as ask:
            ed.save_btn.click()
            self.assertIn("1명", ask.call_args[0][1])
        self.assertTrue(tab.editing())
        with mock.patch.object(cw, "confirm", return_value=True):
            ed.save_btn.click()
        self.wait(cw)
        self.assertEqual(self.cloud.set_rows[0]["count"], 2)
        # 숨기기 / 다시 보이기
        buttons(tab.row_widgets["set_1"], S.HIDE_TEXT)[0].click()
        self.wait(cw)
        self.assertTrue(self.cloud.set_rows[0]["hidden"])
        self.assertEqual(self.cloud.set_rows[0]["count"], 2)
        buttons(tab.row_widgets["set_1"], S.SHOW_TEXT)[0].click()
        self.wait(cw)
        self.assertNotIn("hidden", self.cloud.set_rows[0])
        # 삭제
        with mock.patch.object(cw, "confirm", return_value=False):
            buttons(tab.row_widgets["set_1"], S.DELETE_TEXT)[0].click()
        self.assertNotIn("deleted", self.cloud.set_rows[0])
        with mock.patch.object(cw, "confirm", return_value=True) as ask:
            buttons(tab.row_widgets["set_1"], S.DELETE_TEXT)[0].click()
            self.assertEqual(ask.call_args[1], {"danger": True})
        self.wait(cw)
        self.assertTrue(self.cloud.set_rows[0]["deleted"])
        self.assertEqual(tab.rows, [])
        self.assertIn(S.EMPTY, texts(cw))

    def test_server_error_stays_in_editor(self):
        self.cloud.set_rows = [a_set()]
        _win, cw, tab = self.open_sets()
        tab.open_editor("set_1")
        self.cloud.set_rows[0]["deleted"] = True                        # 그새 다른 관리자가 지움
        tab.editor.name_ed.setText("다른 이름")
        tab.editor.save_btn.click()
        self.wait(cw)
        self.assertTrue(tab.editing())                                  # 쓰던 것은 남음
        self.assertEqual(tab.editor.err.text(), ADMIN_MESSAGES["set_missing"])
        self.assertTrue(tab.editor.save_btn.isEnabled())

    def test_old_server_and_not_admin(self):
        self.cloud.drop_sets()
        _win, cw, tab = self.open_sets()
        self.assertTrue(any(ADMIN_MESSAGES["set_unsupported"] in t for t in texts(cw)))
        self.assertFalse(tab.new_btn.isEnabled())
        self.svc.profile = dict(self.svc.profile, role="user")
        cw.refresh()
        self.assertIn(A.NOT_ADMIN, texts(cw))

    def test_net_rules(self):
        self.cloud.set_rows = [a_set()]
        _win, cw, _tab = self.open_sets()
        api = Admin(self.svc.client, self.svc.auth)
        with self.assertRaises(AdminError):
            api.save_set(None, a_set(count=9))
        self.assertEqual(self.cloud.set_saves, [])                      # 서버에 보내기 전에 거름
        with self.assertRaises(AdminError):
            api.delete_set("animals")
        data = copy.deepcopy(a_set())
        data.pop("id")
        self.assertEqual(api.save_set(None, data)["id"], "set_2")
        self.assertNotIn("id", self.cloud.set_saves[0]["p_def"])
        with mock.patch.object(self.cloud, "_guard", return_value=err("not_admin")):
            with self.assertRaises(AdminApiError) as e:
                api.sets()
        self.assertEqual(str(e.exception), ADMIN_MESSAGES["not_admin"])


if __name__ == "__main__":
    unittest.main()
