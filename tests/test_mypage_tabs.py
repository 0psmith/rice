"""마이페이지 탭 테스트: 도감 탭(이슈 #157)과 내동물·친구 탭 옮기기(이슈 #158).
- 도감 규칙(view/collection.py, Qt 없음): 네 작은 탭의 칸·가진 것·수, 숨긴 항목은 가졌을 때만, 색상 스킨은 배경에서 뺌.
- 창(offscreen): 내동물 탭에서 동물 켜기, 뽑기 창에 '내 동물' 탭이 없음, 도감 칸('?'·구석의 수)과 수만 바뀌면 칸을 다시 만들지 않음,
  처음 열 때만 만듦, 친구 탭(로그인 전 안내, 가짜 서버로 목록), 순위 창에 친구 탭이 없음.
환경 변수 SSALMEOK_SHOTS 에 폴더를 주면 그림(157-collection-crops.png, 157-collection-animals.png, 158-animals.png,
158-friends.png, 158-ranking.png)을 저장합니다 (예: .ai/shots)."""
import os
import unittest
from unittest import mock

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from test_online_ui import OnlineUICase, buttons, texts
from test_window import APP

from PySide6.QtWidgets import QLabel  # noqa: E402

from ssalmeok.core import animals as animal_list  # noqa: E402
from ssalmeok.core import content as C  # noqa: E402
from ssalmeok.core.balance.cosmetics import DEFAULT_SKIN, EFFECTS  # noqa: E402
from ssalmeok.core.balance.crops import CROPS  # noqa: E402
from ssalmeok.core.farm import new_crop, new_farm  # noqa: E402
from ssalmeok.core.fmt import fmt  # noqa: E402
from ssalmeok.ui.theme.consts import COLL_BOX, COLL_COLS, COLLECTION_TABS, GACHA_TABS, MYPAGE_TABS  # noqa: E402
from ssalmeok.ui.widgets.common import ClickCard  # noqa: E402
from ssalmeok.ui.theme.skinart import ART  # noqa: E402
from ssalmeok.ui.windows.mypage_animals import DexBox  # noqa: E402
from ssalmeok.view import collection as V  # noqa: E402
from ssalmeok.view import mypage as M  # noqa: E402

SHOTS = os.environ.get("SSALMEOK_SHOTS")
ANIMALS_TAB, DEX_TAB, FRIENDS_TAB = (MYPAGE_TABS.index(n) for n in ("내동물", "도감", "친구"))
ART_SKIN, COLOR_SKIN = "study", "pink"           # 배경 그림이 있는 스킨 / 없는 스킨 (test_cosmetic_tabs 와 같음)


def collection_farm():
    """작물 둘(첫 작물은 1,234번 수확), 동물 둘(고양이 평생 5마리), 배경 스킨 하나, 효과 하나"""
    f = new_farm()
    names = [c["name"] for c in CROPS[:2]]
    f["crops"] = [new_crop(n) for n in names]
    f["animals"] = {"cat": 2, "dog": 1}
    f["skins"] = [DEFAULT_SKIN, ART_SKIN, COLOR_SKIN]
    f["effects"] = [EFFECTS[0]["id"]]
    f["life"] = {"harvest": {names[0]: 1234, "옛작물": 9}, "animals": {"cat": 5, "dog": 1}, "coins": 0, "gems": 0}
    return f


# ---------- 규칙 (Qt 없음) ----------
class CollectionRulesTest(unittest.TestCase):
    def tearDown(self):
        C.reload()
        ART.clear()                     # 그림 수 캐시도 (앱에서는 content_sync 가 비움)
        animal_list.reload()

    @staticmethod
    def hide(kind, iid):
        """내장 항목을 서버에서 숨긴 것처럼 (그림은 내장 그대로)"""
        item = C.bundled_item(kind, iid)
        C.apply_server([{"kind": kind, "id": iid, "data": item["data"], "files": item["files"], "status": "hidden"}])

    def test_tabs_match(self):
        self.assertEqual(len(COLLECTION_TABS), len(V.COLLECTION_KINDS))
        self.assertEqual([V.COLLECTION_NAMES[k] for k in V.COLLECTION_KINDS], COLLECTION_TABS)

    def test_crops(self):
        f = collection_farm()
        cells = V.collection_cells("crop", f)
        self.assertEqual([c["id"] for c in cells], [c["name"] for c in CROPS])        # 지금 표 순서, 표에 없는 작물은 없음
        self.assertEqual(V.owned_count(cells), 2)
        first = cells[0]
        self.assertEqual((first["owned"], first["count"]), (True, 1234))
        self.assertEqual(V.badge_text("crop", first), fmt(1234))
        self.assertEqual(V.badge_text("crop", cells[1]), "")                           # 0번이면 수 없음
        self.assertEqual(V.count_text("crop", cells), f"작물 2 / {len(CROPS)}")
        self.assertEqual(V.cell_name(cells[-1]), V.UNKNOWN_NAME)
        self.assertIn("여태 수확 1,234개", V.cell_tip("crop", first))
        self.assertIn("아직 없어요", V.cell_tip("crop", cells[-1]))

    def test_hidden_crop_only_when_owned(self):
        last = CROPS[-1]
        self.hide("crop", last["id"])
        f = collection_farm()
        ids = [c["id"] for c in V.collection_cells("crop", f)]
        self.assertNotIn(last["name"], ids)                                             # 안 가진 숨긴 작물은 '?'로도 세지 않음
        self.assertEqual(len(ids), len(CROPS) - 1)
        f["crops"].append(new_crop(last["name"]))
        cells = V.collection_cells("crop", f)
        self.assertIn(last["name"], [c["id"] for c in cells])
        self.assertTrue(next(c for c in cells if c["id"] == last["name"])["owned"])

    def test_skins_only_with_art(self):
        f = collection_farm()
        cells = V.collection_cells("skin", f, ART.has_art)
        ids = [c["id"] for c in cells]
        self.assertIn(ART_SKIN, ids)
        self.assertNotIn(COLOR_SKIN, ids)                                               # 색상 스킨은 배경 칸이 아님
        self.assertTrue(all(ART.has_art(i) for i in ids))
        self.assertTrue(next(c for c in cells if c["id"] == ART_SKIN)["owned"])
        self.assertEqual(V.collection_cells("skin", f), [])                             # has_art 를 모르면 칸 없음
        self.assertEqual(V.badge_text("skin", cells[0]), "")

    def test_hidden_skin_only_when_owned(self):
        self.hide("skin", ART_SKIN)
        f = collection_farm()
        f["skins"].remove(ART_SKIN)
        self.assertNotIn(ART_SKIN, [c["id"] for c in V.collection_cells("skin", f, lambda _s: True)])
        f["skins"].append(ART_SKIN)
        self.assertIn(ART_SKIN, [c["id"] for c in V.collection_cells("skin", f, lambda _s: True)])

    def test_animals_and_hidden_pet(self):
        animal_list.set_animals([{"id": "cat", "name": "고양이"}, {"id": "dog", "name": "강아지"},
                                 {"id": "owl", "name": "부엉이", "hidden": True}, {"id": "fox", "name": "여우"}])
        f = collection_farm()
        cells = V.collection_cells("animal", f)
        self.assertEqual([c["id"] for c in cells], ["cat", "dog", "fox"])               # 안 가진 숨긴 펫은 뺌
        self.assertEqual(V.count_text("animal", cells), "동물 2 / 3")
        self.assertEqual(V.badge_text("animal", cells[0]), "5")                          # 평생 얻은 수
        self.assertIn("여태 얻은 수 5마리", V.cell_tip("animal", cells[0]))
        f["animals"]["owl"] = 1
        self.assertEqual(V.count_text("animal", V.collection_cells("animal", f)), "동물 3 / 4")

    def test_effects(self):
        f = collection_farm()
        cells = V.collection_cells("effect", f)
        self.assertEqual([c["id"] for c in cells], [e["id"] for e in EFFECTS])
        self.assertEqual(V.owned_count(cells), 1)
        self.assertEqual(V.count_text("effect", cells), f"효과 1 / {len(EFFECTS)}")

    def test_shape_ignores_counts(self):
        f = collection_farm()
        before = V.shape("crop", V.collection_cells("crop", f))
        f["life"]["harvest"][CROPS[1]["name"]] = 7
        self.assertEqual(V.shape("crop", V.collection_cells("crop", f)), before)
        f["crops"].append(new_crop(CROPS[2]["name"]))
        self.assertNotEqual(V.shape("crop", V.collection_cells("crop", f)), before)


# ---------- 창 ----------
class MyPageTabsWindowTest(OnlineUICase):
    def setUp(self):
        super().setUp()
        p = mock.patch("ssalmeok.ui.main.menu_panel.screen_area", return_value=None)
        p.start()
        self.addCleanup(p.stop)

    def window_with(self, farm, total=1000):
        self.write_save(total, {}, farm)
        return self.window()

    def shot(self, widget, name):
        APP.processEvents()
        if SHOTS:
            os.makedirs(SHOTS, exist_ok=True)
            widget.grab().save(os.path.join(SHOTS, f"{name}.png"))

    @staticmethod
    def labels(widget, text):
        return [lb for lb in widget.findChildren(QLabel) if lb.text() == text and lb.isVisibleTo(widget)]

    def assert_fills(self, w):
        """도감 칸 격자가 목록 너비를 채움: 첫 열과 끝 열이 양쪽 끝 가까이, 열 간격이 고름 (이슈 #208)"""
        APP.processEvents()
        view = w.scroll.viewport()
        boxes = [b for b in w.scroll.widget().findChildren(ClickCard, "dexbox") if b.isVisibleTo(w)]
        xs = sorted({b.mapTo(view, b.rect().topLeft()).x() for b in boxes})
        self.assertEqual(len(xs), COLL_COLS)
        left, right = xs[0], view.width() - (xs[-1] + COLL_BOX)
        self.assertLess(left, 30)
        self.assertLess(right, 30)
        self.assertLessEqual(abs(left - right), 2)
        steps = [b - a for a, b in zip(xs, xs[1:])]
        self.assertLessEqual(max(steps) - min(steps), 1)

    def test_animals_tab_toggles(self):
        """내동물 탭: 예전 뽑기 창 '내 동물'과 같이 칸을 눌러 켜고, 뽑기 창에는 그 탭이 없음"""
        win = self.window_with(collection_farm())
        self.assertNotIn("내 동물", GACHA_TABS)
        win.open_gacha()
        self.assertEqual([b.text() for b in win.gacha_win.tab_btns], GACHA_TABS)
        win.gacha_win.close()
        win.open_mypage(ANIMALS_TAB)
        self.idle()
        w = win.mypage_win
        self.assertEqual(w.tab, ANIMALS_TAB)
        boxes = [b for b in w.scroll.widget().findChildren(DexBox) if b.cb is not None]
        self.assertEqual(len(boxes), 2)                                     # 가진 동물 둘만 누를 수 있음
        w.animals_tab.toggle_animal("cat")
        self.idle()
        self.assertEqual(win.game.farm["animal_on"], ["cat"])
        self.assertTrue(any(t.startswith("화면 안 1/") for t in texts(w)))
        self.assertTrue(buttons(w, "중복 일괄 교환 (+2)"))                  # 고양이 2마리 = 중복 1
        self.shot(w, "158-animals")
        w.animals_tab.select_dex_mode(1)
        w.animals_tab.toggle_animal("dog")
        self.idle()
        self.assertEqual(win.game.farm["walk_on"], ["dog"])

    def test_collection_tabs(self):
        win = self.window_with(collection_farm())
        win.open_mypage()
        self.idle()
        w = win.mypage_win
        self.assertIsNone(w.scrolls[DEX_TAB].widget())                       # 도감은 처음 열 때 만듦
        w.select_tab(DEX_TAB)
        self.idle()
        dex = w.dex_tab
        t = texts(w)
        self.assertIn(f"작물 2 / {len(CROPS)}", t)
        self.assertEqual(len(self.labels(w, V.UNKNOWN)), len(CROPS) - 2)    # 없는 작물은 '?'
        self.assertEqual(len(self.labels(w, fmt(1234))), 1)                 # 첫 작물 구석에 평생 수확 수
        self.assert_fills(w)
        self.shot(w, "157-collection-crops")
        # 수만 바뀜(수확): 칸을 다시 만들지 않고 구석의 수만 고침
        content = w.scroll.widget()
        win.game.farm["life"]["harvest"][CROPS[1]["name"]] = 42
        win.ctl.changed.emit(frozenset({"money"}))
        self.idle()
        self.assertIs(w.scroll.widget(), content)
        self.assertEqual(len(self.labels(w, "42")), 1)
        # 작물이 늘면 다시 만듦
        win.game.farm["crops"].append(new_crop(CROPS[2]["name"]))
        win.ctl.changed.emit(frozenset({"crops"}))
        self.idle()
        self.assertIsNot(w.scroll.widget(), content)
        self.assertIn(f"작물 3 / {len(CROPS)}", texts(w))
        # 다른 작은 탭
        dex.select_sub(COLLECTION_TABS.index("동물"))
        self.idle()
        cells = V.collection_cells("animal", win.game.farm)
        self.assertIn(V.count_text("animal", cells), texts(w))
        self.assertEqual(len(self.labels(w, "5")), 1)                       # 고양이 평생 5마리
        self.shot(w, "157-collection-animals")
        dex.select_sub(COLLECTION_TABS.index("배경"))
        self.idle()
        cells = V.collection_cells("skin", win.game.farm, ART.has_art)
        self.assertIn(V.count_text("skin", cells), texts(w))
        self.assertNotIn(V.UNKNOWN_NAME, [c["name"] for c in cells])
        self.assert_fills(w)
        self.shot(w, "157-collection-skins")
        dex.select_sub(COLLECTION_TABS.index("효과"))
        self.idle()
        self.assertIn(f"효과 1 / {len(EFFECTS)}", texts(w))
        # 다른 탭에 있는 동안 바뀌면 열 때 다시 만듦 (보이지 않는 탭은 만들지 않음)
        w.select_tab(ANIMALS_TAB)
        before = w.scrolls[DEX_TAB].widget()
        win.game.farm["effects"].append(EFFECTS[1]["id"])
        win.ctl.changed.emit(frozenset({"cosmetics"}))
        self.idle()
        self.assertIs(w.scrolls[DEX_TAB].widget(), before)
        w.select_tab(DEX_TAB)
        self.idle()
        self.assertIn(f"효과 2 / {len(EFFECTS)}", texts(w))

    def test_friends_tab_needs_login(self):
        win = self.window()
        win.open_mypage(FRIENDS_TAB)
        self.idle()
        w = win.mypage_win
        self.assertIn(M.FRIENDS_LOGIN[0], texts(w))
        buttons(w, "계정 창 열기")[0].click()
        self.assertTrue(win.account_win.isVisible())
        win.online.enabled = False
        win.open_mypage(FRIENDS_TAB)
        self.idle()
        self.assertIn(M.FRIENDS_OFF, texts(w))

    def test_friends_tab_and_ranking(self):
        c = self.cloud
        c.add_user("u1", "쌀먹왕")
        c.add_user("u2", "친구1")
        c.leaders = [{"rank": 1, "user_id": "u2", "nickname": "친구1", "level": 12, "total": 12345, "animal_count": 5},
                     {"rank": 2, "user_id": "u1", "nickname": "쌀먹왕", "level": 3, "total": 500, "animal_count": 1}]
        c.friend_rows = [{"id": 1, "user_id": "u2", "nickname": "친구1", "status": "accepted", "direction": "friend"},
                         {"id": 2, "user_id": "u4", "nickname": "요청온사람", "status": "pending", "direction": "incoming"}]
        c.farms["u2"] = {"user_id": "u2", "nickname": "친구1", "level": 12, "total": 12345, "animal_count": 2,
                         "animals": ["cat", "fox"], "skin": "green"}
        win = self.window()
        self.login_as("u1")
        win.open_mypage(FRIENDS_TAB)
        self.idle()
        w = win.mypage_win
        t = texts(w)
        self.assertIn("친구1", t)
        self.assertIn("요청온사람", t)
        self.assertTrue(buttons(w, "농장 보기"))
        self.shot(w, "158-friends")
        buttons(w, "농장 보기")[0].click()
        self.idle()
        self.assertIn("친구1님의 농장", texts(w))
        # 순위 창: 순위만 (전체 / 친구 고르기는 그대로)
        win.open_social()
        self.idle()
        sw = win.social_win
        self.assertEqual(sw.windowTitle(), "순위")
        self.assertFalse(buttons(sw, "친구 요청") or buttons(sw, "찾기") or buttons(sw, "끊기"))
        self.assertIn("친구1", texts(sw))
        self.shot(sw, "158-ranking")
        self.svc.logout()                                                  # 로그아웃하면 친구 탭은 안내로
        self.idle()
        self.assertIn(M.FRIENDS_LOGIN[0], texts(w))
        self.assertIsNone(w.friends_tab.friends)


if __name__ == "__main__":
    unittest.main()
