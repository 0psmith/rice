"""마이페이지 테스트 (이슈 #156): 글자·고르기 규칙(view/mypage.py, Qt 없음), 대표 저장·읽기(net/showcase.py, 가짜 서버),
마이페이지 창(내 농장 탭: 로그인 전/후, 만렙 작물 없음, 동물 5마리 제한, 저장), 대메뉴가 마이페이지 창을 여는지,
친구 농장 보기의 대표 작물·동물(5마리). 내동물·도감·친구 탭은 tests/test_mypage_tabs.py. 가짜 서버(online_fake.FakeCloud)와 임시 저장 폴더만 씁니다.
환경 변수 SSALMEOK_SHOTS 에 폴더를 주면 창 그림(156-mypage.png, 156-other.png 등)을 저장합니다 (예: .ai/shots)."""
import os
import time
import unittest
from unittest import mock

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from PySide6.QtWidgets import QFrame, QLabel
from online_fake import KEY, FakeCloud
from test_net_account import FakeAuth
from test_online_ui import OnlineUICase, buttons, texts
from test_window import APP

from ssalmeok.core.balance.cosmetics import DEFAULT_SKIN
from ssalmeok.core.balance.crops import CROPS, CROP_BY_NAME
from ssalmeok.core.farm import new_crop, new_farm
from ssalmeok.net.client import ApiError, Client, OnlineError
from ssalmeok.net.showcase import ANIMALS_MAX, Showcase, check_pick, clean_showcase
from ssalmeok.ui.theme.consts import MYPAGE_TABS, PICK_TABS
from ssalmeok.ui.windows.farm_card import FarmCard
from ssalmeok.view import mypage as M
from ssalmeok.view.menu import menu_entries

SHOTS = os.environ.get("SSALMEOK_SHOTS")
ANIMALS = {"cat": 1, "dog": 2, "fox": 1, "tiger": 1, "rabbit": 3, "lion": 1, "hippo": 1}


def top(name):
    return len(CROP_BY_NAME[name]["levels"])


def rich_farm(maxed=3):
    """작물 넷(앞 maxed 개는 최고 레벨), 동물 7종, 평생 기록이 있는 농장"""
    f = new_farm()
    names = [c["name"] for c in CROPS[:4]]
    f["crops"] = [dict(new_crop(n), level=top(n) if i < maxed else 1) for i, n in enumerate(names)]
    f["animals"] = dict(ANIMALS)
    f["skins"] = ["green", "blue", "spring"]
    f["skin"] = "spring"                                        # 배경 그림이 있는 스킨 (위 카드에 첫 프레임)
    f["effects"] = ["snow"]
    f["counts"] = {"keys": 1234567, "clicks": 8901}
    f["life"] = {"harvest": {}, "animals": dict(ANIMALS), "coins": 98765432, "gems": 4321}
    f["exp"] = 0
    return f


# ---------- 규칙 (Qt 없음) ----------
class ViewTest(unittest.TestCase):
    def test_titles(self):
        self.assertEqual(M.farm_title("쌀먹왕"), "쌀먹왕님의 농장")
        self.assertEqual(M.farm_title(""), "내 농장")
        self.assertEqual(M.farm_title(None), "내 농장")
        self.assertEqual(M.level_text(0), "Lv.1")

    def test_stats(self):
        rows = M.stat_rows(rich_farm(), 1234567, 8901)
        self.assertEqual([r[0] for r in rows], ["총 타자수", "총 마우스 입력", "작물", "동물", "보유 스킨", "보유 효과"])
        # 총 코인·총 보석은 없앰 (이슈 #220)
        vals = {r[0]: r[1] for r in rows}
        self.assertEqual(vals["총 타자수"], "1.23M회")
        self.assertEqual(vals["총 마우스 입력"], "8,901회")
        self.assertEqual((vals["작물"], vals["동물"], vals["보유 스킨"], vals["보유 효과"]), ("4종", "7종", "3개", "1개"))
        self.assertIn("1,234,567회", rows[0][2])               # 줄인 숫자는 말풍선에 전체
        self.assertEqual(rows[1][2], "평생 센 클릭")            # 줄이지 않은 숫자는 설명만

    def test_friend_card(self):
        """친구 농장 카드 (이슈 #210): 서버 카드 칸으로 내 농장과 같은 통계 줄, 예전 서버면 None"""
        data = {"level": 12, "skin": "spring", "keys_all": 1234567, "clicks_all": 8901, "crop_count": 4, "animal_count": 7,
                "skin_count": 3, "effect_count": 1, "animals": ["tiger", "fox"],
                "showcase": {"crop": "쌀", "crop_level": 20, "animals": ["tiger", "fox"]}}
        card = M.friend_card(data, "친구1")
        self.assertEqual((card["title"], card["level"], card["skin"]), ("친구1님의 농장", "Lv.12", "spring"))
        self.assertEqual(card["stats"], M.stat_rows(rich_farm(), 1234567, 8901))       # 내 농장 카드와 같은 줄
        self.assertEqual((card["animals"], card["crop"]), (["tiger", "fox"], "쌀"))
        self.assertIn("쌀 Lv.20", card["crop_tip"])
        # 대표가 없으면 동물 앞 5마리, 대표 작물 없음, 이상한 레벨·스킨은 1·기본 스킨
        bare = dict(data, showcase=None, animals=["a", "b", "c", "d", "e", "f"], level="x", skin=None)
        card = M.friend_card(bare, "")
        self.assertEqual((card["animals"], card["crop"], card["crop_tip"]), (["a", "b", "c", "d", "e"], None, ""))
        self.assertEqual((card["level"], card["title"]), ("Lv.1", "?님의 농장"))
        self.assertEqual(card["skin"], DEFAULT_SKIN)
        # 예전 서버 (카드 칸 없음)
        self.assertIsNone(M.friend_card({"level": 3, "total": 10, "animal_count": 1, "animals": ["cat"], "skin": "green"}, "x"))

    def test_max_crops(self):
        f = rich_farm(maxed=2)
        names = [c["name"] for c in CROPS[:2]]
        self.assertEqual(M.max_crops(f), [(n, top(n)) for n in names])
        self.assertEqual(M.max_crops(new_farm()), [])          # 처음 농장: 만렙 작물 없음
        f["crops"].append({"id": "모르는작물", "level": 99, "stage": 0, "progress": 0.0})
        self.assertNotIn("모르는작물", [n for n, _ in M.max_crops(f)])     # 표에 없는 작물은 고를 수 없음

    def test_owned_animals_order(self):
        f = new_farm()
        f["animals"] = {"zz_server": 1, "tiger": 1, "cat": 2, "dog": 0}
        self.assertEqual(M.owned_animals(f), ["cat", "tiger", "zz_server"])     # 목록 순서, 모르는 id 는 뒤, 0마리는 뺌

    def test_toggle_animal_limit(self):
        pick = M.empty_pick()
        for a in ["cat", "dog", "fox", "tiger", "rabbit"]:
            pick, note = M.toggle_animal(pick, a)
            self.assertEqual(note, "")
        self.assertEqual(len(pick["animals"]), ANIMALS_MAX)
        same, note = M.toggle_animal(pick, "lion")
        self.assertEqual(note, M.FULL_NOTE)
        self.assertEqual(same["animals"], pick["animals"])
        less, note = M.toggle_animal(pick, "fox")
        self.assertEqual(less["animals"], ["cat", "dog", "tiger", "rabbit"])

    def test_toggle_crop_and_fit(self):
        f = rich_farm(maxed=1)
        a, b = CROPS[0]["name"], CROPS[1]["name"]
        pick = M.toggle_crop(M.empty_pick(), a)
        self.assertEqual(pick["crop"], a)
        self.assertIsNone(M.toggle_crop(pick, a)["crop"])
        self.assertEqual(M.toggle_crop(pick, b)["crop"], b)
        fitted = M.fit_pick({"crop": b, "animals": ["cat", "nope", "cat", "dog"]}, f)
        self.assertEqual(fitted, {"crop": None, "animals": ["cat", "dog"], "frame": None})     # 만렙 아닌 작물·없는 동물은 뺌
        self.assertTrue(M.same_pick(None, M.empty_pick()))
        self.assertFalse(M.same_pick({"crop": a, "animals": []}, M.empty_pick()))

    def test_other_farm(self):
        many = {"animals": [f"a{i}" for i in range(12)]}
        v = M.other_farm(many)                                  # 예전 서버: 동물 목록만 -> 앞 5마리
        self.assertEqual((v["animals"], v["crop"], v["picked"]), (["a0", "a1", "a2", "a3", "a4"], None, False))
        self.assertEqual(M.other_animal_head(v), "동물")
        v = M.other_farm({"animals": ["fox", "cat"], "showcase": {"crop": "쌀", "crop_level": 20, "animals": ["fox", "cat"]}})
        self.assertEqual((v["animals"], v["crop"], v["crop_level"], v["picked"]), (["fox", "cat"], "쌀", 20, True))
        self.assertEqual(M.other_animal_head(v), "대표 동물")
        v = M.other_farm({"animals": ["ant"], "showcase": {"crop": None, "crop_level": None, "animals": []}})
        self.assertEqual((v["animals"], v["picked"]), (["ant"], False))
        self.assertEqual(M.crop_label("쌀", 20), "쌀 Lv.20")
        self.assertEqual(M.other_farm(None)["animals"], [])

    def test_clean_and_check(self):
        self.assertIsNone(clean_showcase(None))
        self.assertEqual(clean_showcase({"crop": "  ", "animals": ["cat", "cat", "BAD", 3] + [f"x{i}" for i in range(9)]}),
                         {"crop": None, "crop_level": None, "animals": ["cat", "x0", "x1", "x2", "x3"], "frame": None})
        self.assertIsNone(check_pick("쌀", ["cat"]))
        self.assertIsNotNone(check_pick("쌀", ["cat"] * 2))
        self.assertIsNotNone(check_pick(None, [f"a{i}" for i in range(6)]))
        self.assertIsNotNone(check_pick("가" * 41, []))

    def test_menu_mypage_not_online_only(self):
        e = {x["id"]: x for x in menu_entries(online=False)}
        self.assertTrue(e["account"]["enabled"])                # 온라인 기능이 없어도 마이페이지는 열림 (통계)
        self.assertFalse(e["ranking"]["enabled"])

    def test_tabs(self):
        self.assertEqual(MYPAGE_TABS, ["내 농장", "내동물", "효과", "도감", "친구"])
        self.assertEqual([n for _, n in PICK_TABS], ["작물", "동물", "테두리"])


# ---------- 통신 (가짜 서버) ----------
class NetTest(unittest.TestCase):
    def setUp(self):
        self.cloud = FakeCloud()
        self.addCleanup(self.cloud.close)
        farm = rich_farm()
        self.cloud.add_user("u1", "쌀먹왕", save={"farm": farm})
        auth = FakeAuth("u1", "acc-u1")
        self.sc = Showcase(Client(self.cloud.srv.url, KEY, token=auth.access_token, sleep=lambda s: None), auth)

    def test_save_and_read(self):
        self.assertEqual(self.sc.mine(), {"crop": None, "crop_level": None, "animals": [], "frame": None, "frames_ok": True})
        crop = CROPS[0]["name"]
        got = self.sc.save(crop, ["fox", "cat"])
        self.assertEqual((got["crop"], got["animals"]), (crop, ["fox", "cat"]))
        self.assertEqual(self.sc.mine()["animals"], ["fox", "cat"])
        self.assertEqual(self.cloud.showcase_calls[-1], {"crop": crop, "animals": ["fox", "cat"]})
        self.sc.save(None, [])                                  # 비우면 정하지 않은 사람
        self.assertNotIn("u1", self.cloud.showcases)

    def test_errors(self):
        with self.assertRaises(OnlineError):
            self.sc.save(None, [f"a{i}" for i in range(6)])    # 6마리: 보내지 않음
        self.assertEqual(self.cloud.showcase_calls, [])
        with self.assertRaises(ApiError) as cm:
            self.sc.save(None, ["unicorn"])                     # 가지지 않은 동물
        self.assertTrue(cm.exception.matches("showcase_not_owned"))
        self.assertIn("서버 기록에 없는", str(cm.exception))

    def test_old_server(self):
        self.cloud.showcase_old = True
        self.assertIsNone(self.sc.mine())                       # 예전 서버: 대표 기능만 끔


# ---------- 창 ----------
class MyPageWindowTest(OnlineUICase):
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

    def test_menu_opens_mypage(self):
        win = self.window()
        win.toggle_menu()
        win.menu_panel.buttons["account"].click()
        APP.processEvents()
        self.assertTrue(win.mypage_win is not None and win.mypage_win.isVisible())
        self.assertIsNone(win.account_win)
        self.assertFalse(buttons(win.mypage_win, "계정"))        # 계정은 설정 > 일반으로 옮김 (이슈 #208)
        win.open_settings()
        self.assertEqual(win.settings_win.tab, 0)
        buttons(win.settings_win, "계정")[0].click()
        APP.processEvents()
        self.assertTrue(win.account_win.isVisible())

    def test_logged_out_shows_stats(self):
        win = self.window_with(rich_farm())
        win.open_mypage()
        self.idle()
        w = win.mypage_win
        t = texts(w)
        self.assertIn("내 농장", t)
        self.assertIn(M.level_text(win.game.exp), t)
        self.assertIn("총 타자수 1.23M회", t)
        self.assertFalse(any(x.startswith(("총 코인", "총 보석")) for x in t))     # 이슈 #220
        self.assertIn(M.LOGIN_NOTE, t)
        self.assertTrue(buttons(w, "계정 창 열기"))
        self.assertFalse(buttons(w, "저장"))
        for i in range(1, len(MYPAGE_TABS)):                    # 다른 탭도 로그인 없이 열림 (친구 탭만 로그인 안내)
            w.select_tab(i)
            self.assertEqual(M.FRIENDS_LOGIN[0] in texts(w), MYPAGE_TABS[i] == "친구")
        w.select_tab(0)
        self.shot(w, "156-mypage-logged-out")

    def test_offline_build_opens(self):
        win = self.window_with(rich_farm())
        win.online.enabled = False
        win.run_menu("account")                                 # 온라인 기능이 없어도 열림
        APP.processEvents()
        self.assertTrue(win.mypage_win.isVisible())
        self.assertIn(M.OFFLINE_NOTE, texts(win.mypage_win))

    def login_window(self, farm):
        self.cloud.add_user("u1", "쌀먹왕")
        win = self.window_with(farm)
        self.login_as("u1")
        self.idle()
        return win

    def test_pick_and_save(self):
        win = self.login_window(rich_farm())
        self.assertIsNotNone(self.cloud.users["u1"]["save"])    # 켤 때 이 컴퓨터 기록을 올림 (서버가 가진 것을 확인할 기록)
        win.open_mypage()
        self.idle()
        w = win.mypage_win
        self.assertIn("쌀먹왕님의 농장", texts(w))
        self.assertIn(M.ZONE_EMPTY, texts(w))
        crop = CROPS[0]["name"]
        self.assertEqual(w.pick_tab, "crop")
        self.assertIn(crop, texts(w))
        self.assertNotIn(CROPS[3]["name"], texts(w))            # 만렙이 아닌 작물은 고르는 칸에 없음
        self.assertFalse(buttons(w, "저장")[0].isEnabled())
        w.click_crop(crop)
        buttons(w, "동물")[0].click()
        self.assertEqual(w.pick_tab, "animal")
        for aid in ["cat", "dog", "fox", "tiger", "rabbit", "lion"]:
            w.click_animal(aid)
        self.assertEqual(w.pick()["animals"], ["cat", "dog", "fox", "tiger", "rabbit"])     # 5마리까지
        self.assertIn(M.FULL_NOTE, texts(w))
        self.assertIn("대표 동물 5/5", texts(w))
        buttons(w, "저장")[0].click()
        self.idle()
        self.assertEqual(self.cloud.showcases["u1"], {"crop": crop, "animals": ["cat", "dog", "fox", "tiger", "rabbit"]})
        self.assertIn(M.SAVED_NOTE, texts(w))
        self.assertFalse(buttons(w, "저장")[0].isEnabled())
        w.select_pick_tab("crop")
        self.shot(w, "156-mypage")
        # 다시 열면 서버에서 받은 대표 그대로
        w.close()
        w.saved = w.draft = None
        win.open_mypage()
        self.idle()
        self.assertEqual(w.pick()["crop"], crop)
        # 키를 치면(money) 통계 글자만 고침 (창을 다시 만들지 않음)
        lbl = w.stat_lbls["총 타자수"]
        win.game.farm["counts"]["keys"] = 22_222_222
        w.on_changed(frozenset({"money"}))
        self.assertIs(w.stat_lbls["총 타자수"], lbl)
        self.assertEqual(lbl.text(), "총 타자수 22.22M회")

    def test_card_slots_and_zones(self):
        """내 농장 카드: 대표 동물 5칸이 고르게 나뉘고(빈 칸은 비움, 이슈 #220), 두 구역은 바탕 없이 투명(이슈 #208)"""
        crop = CROPS[0]["name"]
        self.cloud.showcases["u1"] = {"crop": crop, "animals": ["tiger", "fox"]}
        win = self.login_window(rich_farm())
        win.open_mypage()
        self.idle()
        APP.processEvents()
        card = win.mypage_win.scroll.widget().findChildren(FarmCard)[0]
        self.assertEqual(len(card.slots), ANIMALS_MAX)
        filled = [s for s in card.slots if s.findChildren(QLabel)]
        self.assertEqual(filled, card.slots[:2])               # 고른 2마리는 앞 두 칸, 나머지 셋은 비움
        widths = {s.width() for s in card.slots}
        self.assertLessEqual(max(widths) - min(widths), 1)      # 칸 너비가 같음
        xs = [s.x() for s in card.slots]
        steps = [b - a for a, b in zip(xs, xs[1:])]
        self.assertLessEqual(max(steps) - min(steps), 1)        # 간격이 고름
        for name in ("animalzone", "badgezone"):
            fr = next(f for f in card.findChildren(QFrame) if f.property("zone") == name)
            self.assertEqual(fr.objectName(), "clear")          # 바탕 없음 (스타일시트 #clear)
            self.assertEqual(fr.styleSheet(), "")
        if SHOTS:                                               # 배경 그림은 백그라운드로 만들어짐 (그림에만 필요)
            for _ in range(100):
                if card.background() is not None:
                    break
                APP.processEvents()
                time.sleep(0.02)
        self.shot(win.mypage_win, "220-card-two-animals")

    def test_no_max_crop(self):
        win = self.login_window(rich_farm(maxed=0))
        win.open_mypage()
        self.idle()
        self.assertIn(M.CROP_NONE, texts(win.mypage_win))

    def test_old_server(self):
        self.cloud.showcase_old = True
        win = self.login_window(rich_farm())
        win.open_mypage()
        self.idle()
        t = texts(win.mypage_win)
        self.assertIn(M.OLD_SERVER_NOTE, t)
        self.assertIn("총 타자수 1.23M회", t)

    def test_other_farm_showcase(self):
        """친구 농장 보기: 대표 작물·대표 동물 (대표가 없으면 앞 5마리)"""
        crop = CROPS[0]["name"]
        self.cloud.add_user("u2", "친구1", save={"farm": {"crops": [{"id": crop, "level": top(crop)}]}})
        self.cloud.friend_rows = [{"id": 1, "user_id": "u2", "nickname": "친구1", "status": "accepted", "direction": "friend"}]
        self.cloud.farms["u2"] = {"user_id": "u2", "nickname": "친구1", "level": 12, "total": 12345, "animal_count": 8,
                                  "animals": ["cat", "dog", "fox", "hippo", "lion", "rabbit", "tiger", "beaver"],
                                  "skin": "green"}
        win = self.login_window(rich_farm())
        win.open_social()
        self.idle()
        sw = win.social_win
        sw.show_farm("u2", "친구1")
        self.idle()
        self.assertEqual(len(sw.farm["data"]["animals"]), 5)    # 대표가 없으면 앞 5마리
        self.assertIn("동물", texts(sw))
        self.cloud.showcases["u2"] = {"crop": crop, "animals": ["tiger", "fox", "cat"]}
        sw.show_farm("u2", "친구1")
        self.idle()
        t = texts(sw)
        self.assertIn("대표 동물", t)
        self.assertIn("대표 작물", t)
        self.assertIn(M.crop_label(crop, top(crop)), t)
        self.assertEqual(sw.farm["data"]["animals"], ["tiger", "fox", "cat"])
        self.shot(sw, "156-other")


    def test_friend_card_window(self):
        """친구 농장 보기 (이슈 #210): 서버가 카드 칸을 주면 순위 창·마이페이지 친구 탭 모두 그 친구의 내 농장 카드(FarmCard)"""
        crop = CROPS[0]["name"]
        self.cloud.add_user("u2", "친구1", save={"farm": {"crops": [{"id": crop, "level": top(crop)}]}})
        self.cloud.friend_rows = [{"id": 1, "user_id": "u2", "nickname": "친구1", "status": "accepted", "direction": "friend"}]
        self.cloud.farms["u2"] = {"user_id": "u2", "nickname": "친구1", "level": 12, "total": 12345, "animal_count": 7,
                                  "animals": ["cat", "dog", "fox", "hippo", "lion", "rabbit", "tiger"], "skin": "spring",
                                  "keys_all": 2345678, "clicks_all": 4321, "crop_count": 9, "skin_count": 4,
                                  "effect_count": 2, "prestige": 0}
        self.cloud.showcases["u2"] = {"crop": crop, "animals": ["tiger", "fox", "cat"]}
        win = self.login_window(rich_farm())
        win.open_social()
        self.idle()
        sw = win.social_win
        sw.show_farm("u2", "친구1")
        self.idle()
        cards = sw.scroll.widget().findChildren(FarmCard)
        self.assertEqual(len(cards), 1)
        card = cards[0]
        self.assertEqual(card.title_lbl.text(), "친구1님의 농장")
        self.assertEqual(card.lv_lbl.text(), "Lv.12")
        self.assertEqual(card.skin, "spring")
        self.assertEqual(card.stat_lbls["총 타자수"].text(), "총 타자수 2.35M회")
        self.assertEqual(card.stat_lbls["작물"].text(), "작물 9종")
        self.assertEqual(card.stat_lbls["보유 효과"].text(), "보유 효과 2개")
        self.assertEqual(sum(1 for s in card.slots if s.findChildren(QLabel)), 3)   # 대표 3마리, 칸은 5개
        self.assertNotIn("총 입력", texts(sw))                                       # 예전 요약 줄은 없음
        self.shot(sw, "210-friend-card-ranking")
        buttons(sw, "닫기")[0].click()
        self.idle()
        self.assertFalse(sw.scroll.widget().findChildren(FarmCard))
        # 마이페이지 친구 탭도 같은 카드
        win.open_mypage(MYPAGE_TABS.index("친구"))
        self.idle()
        w = win.mypage_win
        buttons(w, "농장 보기")[0].click()
        self.idle()
        cards = w.scroll.widget().findChildren(FarmCard)
        self.assertEqual(len(cards), 1)
        self.assertEqual(cards[0].stat_lbls["총 마우스 입력"].text(), "총 마우스 입력 4,321회")
        if SHOTS:
            for _ in range(100):
                if cards[0].background() is not None:
                    break
                APP.processEvents()
                time.sleep(0.02)
        self.shot(w, "210-friend-card-mypage")

    def test_friend_card_old_server(self):
        """예전 서버(카드 칸 없음): 예전 요약 카드 그대로, 깨지지 않음"""
        self.cloud.add_user("u2", "친구1")
        self.cloud.friend_rows = [{"id": 1, "user_id": "u2", "nickname": "친구1", "status": "accepted", "direction": "friend"}]
        self.cloud.farms["u2"] = {"user_id": "u2", "nickname": "친구1", "level": 5, "total": 777, "animal_count": 1,
                                  "animals": ["cat"], "skin": "green"}
        win = self.login_window(rich_farm())
        win.open_mypage(MYPAGE_TABS.index("친구"))
        self.idle()
        w = win.mypage_win
        buttons(w, "농장 보기")[0].click()
        self.idle()
        self.assertFalse(w.scroll.widget().findChildren(FarmCard))
        t = texts(w)
        self.assertIn("친구1님의 농장", t)
        self.assertIn("777회", t)
        self.shot(w, "210-friend-card-old-server")

if __name__ == "__main__":
    unittest.main()
