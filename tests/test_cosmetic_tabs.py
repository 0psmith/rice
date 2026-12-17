"""#25 상점·설정의 배경/효과 탭 나누기, #27 설정 목록은 가진 것만 보이기 (규칙은 view, 화면은 offscreen 창)."""
import unittest

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from test_window import APP, WindowCase

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QLabel, QPushButton  # noqa: E402

from ssalmeok.core import content as C  # noqa: E402
from ssalmeok.core.balance.cosmetics import DEFAULT_FONT, DEFAULT_SKIN, FONTS  # noqa: E402
from ssalmeok.core.farm import new_farm  # noqa: E402
from ssalmeok.core.game import Game  # noqa: E402
from ssalmeok.ui.theme.consts import MYPAGE_TABS, SETTINGS_TABS, SHOP_TABS  # noqa: E402
from ssalmeok.ui.theme.skinart import ART  # noqa: E402
from ssalmeok.ui.widgets.rows import Switch  # noqa: E402
from ssalmeok.view.cosmetics import OWNED_EMPTY, owned_effects, owned_fonts, owned_skins  # noqa: E402
from ssalmeok.view.shop import SHOP_TAB_SECTIONS, tab_items  # noqa: E402

ART_SKIN, COLOR_SKIN = "study", "pink"           # 배경 그림이 있는 스킨 / 없는 스킨
HIDDEN_SKIN = "blue"


def has_art(sid):
    return ART.has_art(sid)


class TabNamesTest(unittest.TestCase):
    def test_tabs_split(self):
        """상점은 '배경'(스킨)과 '효과'가 따로 있고, 설정의 효과는 마이페이지로 옮김(이슈 #263). 상점은 구역 id 와 같은 순서"""
        self.assertEqual(len(SHOP_TABS), len(SHOP_TAB_SECTIONS))
        self.assertEqual(SHOP_TABS.index("효과"), SHOP_TABS.index("배경") + 1)
        self.assertIn("배경", SETTINGS_TABS)
        self.assertNotIn("효과", SETTINGS_TABS)
        self.assertIn("효과", MYPAGE_TABS)
        self.assertEqual(SHOP_TAB_SECTIONS.index("effect"), SHOP_TAB_SECTIONS.index("background") + 1)
        self.assertEqual(SHOP_TABS.index("효과"), SHOP_TAB_SECTIONS.index("effect"))
        self.assertEqual(SHOP_TABS.index("배경"), SHOP_TAB_SECTIONS.index("background"))


class ShopSplitTest(unittest.TestCase):
    def rows(self, tab_id):
        g = Game(new_farm(), clock=lambda: 0.0)
        g.farm["coins"] = 10 ** 6
        g.farm["effects"] = ["rain"]
        g.farm["skins"].append(ART_SKIN)
        return [r for kind, r in tab_items(g, SHOP_TAB_SECTIONS.index(tab_id), has_art) if kind == "row"]

    def test_background_has_only_skins(self):
        rows = self.rows("background")
        self.assertTrue(rows)
        self.assertTrue(all(r["act"] in ("skin", "equip") for r in rows))
        self.assertTrue(all(has_art(r["arg"]) for r in rows))
        self.assertIn(ART_SKIN, [r["arg"] for r in rows])

    def test_effect_has_only_effects(self):
        rows = self.rows("effect")
        self.assertTrue(rows)
        self.assertTrue(all(r["act"] in ("effect", "effect_have") for r in rows))
        have = {r["arg"]: r for r in rows}
        self.assertEqual(have["rain"]["act"], "effect_have")
        self.assertIn("효과 탭", have["rain"]["desc"])
        self.assertEqual(have["snow"]["act"], "effect")


class OwnedRulesTest(unittest.TestCase):
    def tearDown(self):
        C.reload()

    def test_skins_only_owned_by_art(self):
        farm = new_farm()
        self.assertEqual([s["id"] for s in owned_skins(farm)], [DEFAULT_SKIN])
        farm["skins"] += [COLOR_SKIN, ART_SKIN]
        self.assertEqual([s["id"] for s in owned_skins(farm)], [DEFAULT_SKIN, COLOR_SKIN, ART_SKIN])
        self.assertEqual([s["id"] for s in owned_skins(farm, has_art, True)], [ART_SKIN])
        self.assertEqual([s["id"] for s in owned_skins(farm, has_art, False)], [DEFAULT_SKIN, COLOR_SKIN])

    def test_default_skin_and_font_always_owned(self):
        farm = new_farm()
        farm["skins"], farm["fonts"] = [], []
        self.assertEqual([s["id"] for s in owned_skins(farm)], [DEFAULT_SKIN])
        self.assertEqual([f["id"] for f in owned_fonts(farm)], [DEFAULT_FONT])

    def test_effects_only_owned(self):
        farm = new_farm()
        self.assertEqual(owned_effects(farm), [])
        farm["effects"] = ["snow"]
        self.assertEqual([e["id"] for e in owned_effects(farm)], ["snow"])

    def test_fonts_only_owned(self):
        farm = new_farm()
        other = next(f["id"] for f in FONTS if f["id"] != DEFAULT_FONT)
        self.assertNotIn(other, [f["id"] for f in owned_fonts(farm)])
        farm["fonts"].append(other)
        self.assertEqual([f["id"] for f in owned_fonts(farm)], [DEFAULT_FONT, other])

    def test_hidden_item_kept_only_when_owned(self):
        blue = C.bundled_item("skin", HIDDEN_SKIN)
        C.apply_server([{"kind": "skin", "id": HIDDEN_SKIN, "data": blue["data"], "files": {}, "status": "hidden"}])
        farm = new_farm()
        self.assertNotIn(HIDDEN_SKIN, [s["id"] for s in owned_skins(farm)])
        farm["skins"].append(HIDDEN_SKIN)
        self.assertIn(HIDDEN_SKIN, [s["id"] for s in owned_skins(farm)])


class WindowTabsTest(WindowCase):
    def window(self, **farm_items):
        f = new_farm()
        f.update(farm_items)
        self.write_save(1000, {"auto_update": False, "walk_normal": False, "walk_mini": False}, f)
        win = self.make_window()
        win.show()
        APP.processEvents()
        return win

    @staticmethod
    def texts(win_):
        w = win_.scroll.widget()
        return [lb.text() for lb in w.findChildren(QLabel)] + [b.text() for b in w.findChildren(QPushButton)]

    def shop_tab(self, win, name):
        win.open_shop()
        win.shop_win.select_tab(SHOP_TABS.index(name))
        APP.processEvents()
        return self.texts(win.shop_win)

    def settings_tab(self, win, name):
        win.open_settings()
        win.settings_win.select_tab(SETTINGS_TABS.index(name))
        APP.processEvents()
        return self.texts(win.settings_win)

    def effects_tab(self, win):
        win.open_mypage(MYPAGE_TABS.index("효과"))
        APP.processEvents()
        return self.texts(win.mypage_win)

    def test_shop_background_and_effect_tabs(self):
        win = self.window(coins=10 ** 6)
        bg = self.shop_tab(win, "배경")
        self.assertIn("서재", bg)
        self.assertNotIn("비 효과", bg)
        fx = self.shop_tab(win, "효과")
        self.assertIn("비 효과", fx)
        self.assertNotIn("서재", fx)

    def test_settings_empty_guidance(self):
        """처음 상태: 가진 배경 그림 스킨·효과가 없으면 안내 한 줄, 글꼴·색상은 기본이 있어 안내 없음"""
        win = self.window()
        self.assertEqual(self.settings_tab(win, "배경").count(OWNED_EMPTY), 1)
        self.assertEqual(self.effects_tab(win).count(OWNED_EMPTY), 1)
        for tab in ("색상", "글꼴"):
            t = self.settings_tab(win, tab)
            self.assertNotIn(OWNED_EMPTY, t, tab)
        self.assertIn("기본 녹색", self.settings_tab(win, "색상"))
        self.assertNotIn("바다 파랑", self.settings_tab(win, "색상"))

    def test_settings_owned_only(self):
        win = self.window(skins=[DEFAULT_SKIN, COLOR_SKIN, ART_SKIN], effects=["snow"],
                          fonts=[DEFAULT_FONT, FONTS[1]["id"]])
        bg = self.settings_tab(win, "배경")
        self.assertIn("서재", bg)
        self.assertNotIn(OWNED_EMPTY, bg)
        self.assertNotIn("봄 들판", bg)                           # 안 가진 배경 그림 스킨
        self.assertNotIn("눈 효과", bg)                           # 효과는 효과 탭
        color = self.settings_tab(win, "색상")
        self.assertIn("벚꽃 분홍", color)
        self.assertNotIn("서재", color)
        fx = self.effects_tab(win)
        self.assertIn("눈 효과", fx)
        self.assertNotIn("비 효과", fx)
        self.assertNotIn(OWNED_EMPTY, fx)
        fonts = self.settings_tab(win, "글꼴")
        self.assertIn(FONTS[1]["name"], fonts)
        self.assertNotIn(FONTS[2]["name"], fonts)
        for tab in ("색상", "배경", "글꼴"):
            self.assertNotIn("상점에서 살 수 있어요", self.settings_tab(win, tab))   # 안 가진 줄의 예전 안내는 없음

    def test_effect_toggle_in_effect_tab(self):
        """마이페이지 효과 탭의 스위치를 누르면 켜지고 꺼지며 다시 그려짐 (로그인 없이)"""
        win = self.window(effects=["snow"])
        self.effects_tab(win)
        before = win.ctl.effect_on("snow")
        for want in (not before, before):
            switch, = win.mypage_win.scroll.widget().findChildren(Switch)
            self.assertEqual(switch.on, not want)
            QTest.mouseClick(switch, Qt.LeftButton)
            APP.processEvents()
            self.assertEqual(win.ctl.effect_on("snow"), want)
        switch, = win.mypage_win.scroll.widget().findChildren(Switch)
        self.assertEqual(switch.on, before)


if __name__ == "__main__":
    unittest.main()
