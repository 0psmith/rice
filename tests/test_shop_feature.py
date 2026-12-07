"""상점 > 기능 탭과 뽑기 창 탭 테스트 (#24, 화면 없이 offscreen).
뽑기 창의 기능 탭(레벨 부스터·동물 칸, 보석)을 상점 기능 탭으로 옮기고, 뽑기 창에는 뽑기 / 내 동물만 남깁니다.
환경 변수 SSALMEOK_SHOTS 에 폴더를 주면 창 그림을 그 폴더에 저장합니다 (검토용, 예: .ai/shop).
실행:  uv run python -m unittest discover tests"""
import os
import unittest

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from test_window import APP, WindowCase

from PySide6.QtWidgets import QLabel, QPushButton  # noqa: E402

from ssalmeok.core.farm import new_farm  # noqa: E402
from ssalmeok.ui.theme.consts import MYPAGE_TABS  # noqa: E402
from ssalmeok.ui.widgets.common import MoneyBox  # noqa: E402
from ssalmeok.view.shop import SHOP_TAB_SECTIONS  # noqa: E402

FEATURE = SHOP_TAB_SECTIONS.index("feature")


def shot(widget, name):
    folder = os.environ.get("SSALMEOK_SHOTS")
    if folder:
        os.makedirs(folder, exist_ok=True)
        widget.grab().save(os.path.join(folder, f"{name}.png"))


def texts(widget):
    return [lb.text() for lb in widget.findChildren(QLabel)]


class ShopFeatureTabTest(WindowCase):
    def window(self, **farm_over):
        farm = new_farm()
        farm.update(farm_over)
        self.write_save(0, {"auto_update": False}, farm)
        win = self.make_window()
        win.show()
        APP.processEvents()
        return win

    def open_feature(self, win):
        win.open_shop()
        shop = win.shop_win
        shop.select_tab(FEATURE)
        APP.processEvents()
        return shop

    def buy_button(self, shop, key):
        return next(b for b in shop._rows[key].findChildren(QPushButton) if b.text() == "구매")

    def test_lists_coin_and_gem_rows(self):
        win = self.window(coins=1000, gems=3)
        shop = self.open_feature(win)
        shot(shop, "shop_feature")
        body = texts(shop.scroll.widget())
        for name in ("자동 수확", "30분 2배", "레벨 2배 (5분)", "화면 안 동물 칸 늘리기", "작업표시줄 동물 칸 늘리기",
                     "작물", "레벨 부스터", "동물 칸"):
            self.assertIn(name, body)
        self.assertFalse(any("5배" in t for t in body), body)                  # 없앤 5배 부스터는 안 보임
        kinds = {key: {b.kind for b in frame.findChildren(MoneyBox)} for key, frame in shop._rows.items()}
        self.assertEqual(kinds[("auto", None)], {"coin"})
        self.assertEqual(kinds[("boost", "b2")], {"coin"})
        for key in (("lboost", 2), ("slot", None), ("walk_slot", None)):
            self.assertEqual(kinds[key], {"gem"}, key)                          # 보석 줄은 보석 그림·숫자
        self.assertEqual(shop.gem_box.label.text(), "3")                       # 제목줄에 보석도

    def test_buy_gem_rows_from_shop(self):
        win = self.window(coins=0, gems=10)
        shop = self.open_feature(win)
        g = win.game
        slots, walks = g.farm["animal_slots"], g.farm["walk_slots"]
        self.buy_button(shop, ("lboost", 2)).click()
        APP.processEvents()
        self.assertEqual((g.gems, g.lvl_mult()), (9, 2))
        self.assertIn("사용 중 (사면 5분 추가)", texts(shop._rows[("lboost", 2)]))
        self.buy_button(shop, ("slot", None)).click()
        APP.processEvents()
        self.assertEqual(g.farm["animal_slots"], slots + 1)
        self.buy_button(shop, ("walk_slot", None)).click()
        APP.processEvents()
        self.assertEqual(g.farm["walk_slots"], walks + 1)
        self.assertEqual(shop.gem_box.label.text(), str(g.gems))
        shot(shop, "shop_feature_bought")

    def test_gem_shortage_and_blocked(self):
        win = self.window(coins=0, gems=0)
        shop = self.open_feature(win)
        lack = [b for b in shop._rows[("slot", None)].findChildren(MoneyBox) if b.label.objectName() == "lack"]
        self.assertEqual([b.kind for b in lack], ["gem"])
        self.assertEqual(lack[0].label.text(), "2 부족")
        self.assertEqual([b.text() for b in shop._rows[("lboost", 2)].findChildren(QPushButton)], [])
        win.ctl.debug_add(gems=1)                                             # 보석이 생기면 부족 -> 구매 버튼
        APP.processEvents()
        self.assertTrue(self.buy_button(shop, ("lboost", 2)))
        win.game.restore_carry({"level": {"mult": 5, "left": 60}})           # 없앤 5배가 업데이트로 넘어와 켜져 있음
        win.ctl.emit({"money"})
        APP.processEvents()
        self.assertIn("다른 부스터 사용 중", texts(shop._rows[("lboost", 2)]))
        shot(shop, "shop_feature_blocked")


class GachaTabsTest(WindowCase):
    def test_pull_pickup_and_dex(self):
        self.write_save(0, {"auto_update": False}, new_farm())
        win = self.make_window()
        win.show()
        win.open_gacha()
        APP.processEvents()
        g = win.gacha_win
        self.assertEqual([b.text() for b in g.tab_btns], ["뽑기", "픽업", "이력"])       # '내 동물'은 마이페이지로 (이슈 #158)
        self.assertEqual(g.tab, 0)                                            # 처음은 뽑기 탭
        self.assertTrue(any("모은 동물" in t for t in texts(g.scroll.widget())))
        shot(g, "gacha_pull")
        g.my_animals_btn.click()                                              # [내 동물]: 마이페이지 내동물 탭
        APP.processEvents()
        m = win.mypage_win
        self.assertTrue(m.isVisible())
        self.assertEqual(m.tab, MYPAGE_TABS.index("내동물"))
        self.assertTrue(any("화면 안에 나올 동물" in t for t in texts(m.scroll.widget())))
        shot(m, "gacha_dex")


if __name__ == "__main__":
    unittest.main()
