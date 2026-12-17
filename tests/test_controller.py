"""controller 와 바뀜 알림(changed) 테스트, 그리고 4단계에서 구조로 고친 화면 결함(U1, U2, U4, U5, U6, U12)의 회귀 테스트.
화면 없이(offscreen) 돌고, 저장은 임시 폴더 또는 가짜 save 로 합니다.
실행:  uv run python -m unittest discover tests"""
import os
import unittest
from unittest import mock

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from test_window import APP, WindowCase, wait_until
from test_game import Clock, FakeRng

from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QPushButton  # noqa: E402

import ssalmeok.storage.save as store  # noqa: E402
from ssalmeok.core.animals import ANIMALS  # noqa: E402
from ssalmeok.core.balance.boosts import BOOSTS  # noqa: E402
from ssalmeok.core.farm import clean_farm, give_animal, new_farm  # noqa: E402
from ssalmeok.core.game import Game  # noqa: E402
from ssalmeok.ui.controller import Controller  # noqa: E402
from ssalmeok.ui.theme.consts import MYPAGE_TABS, PREVIEW_MS, SETTINGS_TABS  # noqa: E402
from ssalmeok.ui.widgets.popup import modal  # noqa: E402
from ssalmeok.ui.windows.gacha import PopPicture  # noqa: E402
from ssalmeok.ui.windows.mypage_animals import DexBox  # noqa: E402
from ssalmeok.view.shop import SHOP_TAB_SECTIONS  # noqa: E402

A0, A1 = ANIMALS[0]["id"], ANIMALS[1]["id"]
_patches = []


def setUpModule():
    """이 파일 동안은 저장 위치를 통째로 임시 폴더로 (test_window 와 같음)"""
    d = os.path.join(test_window._TMP.name, "쌀먹")
    _patches[:] = [mock.patch.object(store, "SAVE_DIR", d), mock.patch.object(store, "SAVE_PATH", os.path.join(d, "data.json"))]
    for p in _patches:
        p.start()


def tearDownModule():
    for p in _patches:
        p.stop()


class ControllerTest(unittest.TestCase):
    """동작마다 알맞은 종류를 알리고 저장하는지 (save 는 가짜)"""

    def setUp(self):
        self.clock = Clock(1000.0)
        f = new_farm()
        f.update({"coins": 10**7, "gems": 100, "animals": {A0: 3, A1: 1}})
        self.game = Game(f, clock=self.clock, rng=FakeRng(0.0))
        self.settings = {}
        self.ctl = Controller(self.game, self.settings)
        self.got = []
        self.ctl.changed.connect(self.got.append)
        p = mock.patch("ssalmeok.ui.controller.save", return_value=True)
        self.save = p.start()
        self.addCleanup(p.stop)

    def take(self):
        out, self.got[:] = list(self.got), []
        return out

    def check(self, kinds, saved=True):
        self.assertEqual(self.take(), [frozenset(kinds)])
        self.assertEqual(self.save.call_count, 1 if saved else 0)
        self.save.reset_mock()

    def test_buy(self):
        self.assertTrue(self.ctl.buy("level", "데이지"))
        self.check({"money", "crops"})
        self.assertTrue(self.ctl.buy("boost", BOOSTS[0]["id"]))
        self.check({"money"})
        self.assertFalse(self.ctl.buy("skin", "green"))             # 이미 산 것: 알림·저장 없음
        self.assertEqual(self.take(), [])
        self.save.assert_not_called()

    def test_buy_cosmetics_applies_and_ends_preview(self):
        self.ctl.preview("skin", "pink")
        self.check({"cosmetics"}, saved=False)
        self.assertEqual(self.ctl.look_ids()[0], "pink")
        self.assertTrue(self.ctl.buy("skin", "pink"))
        self.check({"money", "cosmetics"})
        self.assertEqual((self.game.farm["skin"], self.ctl.pv["skin"]), ("pink", None))
        self.ctl.preview("effect", "snow")
        self.take()
        self.assertTrue(self.ctl.buy("effect", "snow"))
        self.check({"money", "cosmetics", "settings"})
        self.assertTrue(self.ctl.effect_on("snow"))
        self.assertIsNone(self.ctl.pv["effect"])

    def test_preview_ends_after_time(self):
        """미리보기는 PREVIEW_MS 뒤 저절로 끝나고, 다른 것을 미리보기하면 처음부터 다시 셈 (이슈 #264)"""
        self.assertEqual(PREVIEW_MS, 15_000)
        self.assertEqual(self.ctl.preview_left(), 0)
        self.ctl.preview("skin", "pink")
        self.assertTrue(self.ctl.pv_timer.isActive())
        self.assertEqual(self.ctl.preview_left(), 15)
        self.ctl.pv_timer.start(3000)                                # 시간이 흐른 것처럼
        self.assertEqual(self.ctl.preview_left(), 3)
        self.ctl.preview("skin", "pink")                             # 이미 보는 것: 그대로
        self.assertEqual(self.ctl.preview_left(), 3)
        self.ctl.preview("effect", "snow")
        self.assertEqual(self.ctl.preview_left(), 15)
        self.take()
        self.ctl.pv_timer.start(1)
        self.assertTrue(wait_until(lambda: not any(self.ctl.pv.values())))
        self.check({"cosmetics"}, saved=False)                       # 함께 끝나고 저장은 안 함
        self.assertFalse(any(self.ctl.pv.values()))
        self.assertEqual(self.ctl.preview_left(), 0)
        self.ctl.preview("skin", "pink")
        self.ctl.end_preview()                                       # 직접 끝내면 타이머도 멈춤
        self.assertFalse(self.ctl.pv_timer.isActive())

    def test_preview_rules(self):
        self.ctl.preview("skin", "green")                            # 산 것은 미리보기 안 함
        self.ctl.end_preview()                                       # 미리보기가 없으면 알림 없음
        self.assertEqual(self.take(), [])
        self.ctl.preview("font", "default")
        self.assertEqual(self.take(), [])

    def test_select_skin_font_effect(self):
        self.game.farm["skins"].append("blue")
        self.ctl.set_skin("blue")
        self.check({"cosmetics"})
        self.ctl.set_skin("blue")                                    # 그대로면 알림 없음
        self.ctl.set_skin("pink")                                    # 안 산 것
        self.ctl.set_font("default")
        self.assertEqual(self.take(), [])
        self.game.farm["effects"] = ["rain", "snow"]
        self.ctl.set_effect_on("snow", True)
        self.check({"cosmetics", "settings"})
        self.assertEqual(self.ctl.fx_ids(), ["snow"])
        self.ctl.set_effect_on("snow", False)
        self.check({"cosmetics", "settings"})
        self.assertEqual(self.ctl.fx_ids(), [])

    def test_gem_actions(self):
        res = self.ctl.pull()
        self.assertEqual(res["kind"], "animal")
        self.check({"money", "animals"})
        self.assertTrue(self.ctl.buy_slot(walk=True))
        self.check({"money", "animals"})
        self.assertEqual(self.take(), [])
        gained = self.ctl.exchange_dups()                            # A0 4마리(뽑은 것 포함) -> 중복 3마리 x 2
        self.assertEqual(gained, 6)
        self.check({"money", "animals"})
        self.assertEqual(self.ctl.exchange_dups(), 0)
        self.assertEqual(self.take(), [])
        self.game.farm["gems"] = 0
        self.assertIsNone(self.ctl.pull())
        self.assertEqual(self.take(), [])

    def test_toggle_animal(self):
        self.assertEqual(self.ctl.toggle_animal(False, A0), "on")
        self.check({"animals"})
        self.assertIsNone(self.ctl.toggle_animal(False, ANIMALS[2]["id"]))     # 가지지 않은 동물
        self.assertEqual(self.take(), [])
        self.assertEqual(self.game.farm["animal_on"], [A0])

    def test_switches(self):
        self.ctl.set_switch("show_strip", False)
        self.check({"settings"})
        self.assertFalse(self.ctl.switch("show_strip"))
        self.ctl.set_switch("mini_crops", False)                    # 자동 수확이 없으면 못 끔
        self.assertEqual(self.take(), [])
        self.ctl.set_switch("topmost", True)                        # 항상 위도 바로 저장
        self.check({"settings"})
        self.assertTrue(self.ctl.switch("walk_taskbar"))           # 기본은 켬 (이슈 #133)
        self.ctl.set_switch("walk_taskbar", False)
        self.check({"settings"})
        self.assertFalse(self.ctl.switch("walk_taskbar"))
        mons = [{"dev": "A", "primary": True}, {"dev": "B", "primary": False}]
        self.ctl.set_walk_monitor("B", mons)
        self.check({"settings"})
        self.assertEqual(self.settings["walk_monitor"], "B")

    def test_reset_and_import_emit_all(self):
        self.settings.update({"mini_crops": False, "topmost": True})
        self.ctl.preview("skin", "pink")
        self.take()
        self.ctl.reset()
        self.check({"all"})
        want = new_farm()
        give_animal(want, "snail")                                   # 초기화한 농장에는 기본 동물 달팽이가 있음 (이슈 #213)
        self.assertEqual(self.game.farm, want)
        self.assertNotIn("mini_crops", self.settings)
        self.assertIsNone(self.ctl.pv["skin"])
        same = self.settings
        farm = new_farm()
        farm["coins"] = 55
        self.ctl.import_data(321, {"show_strip": False, "topmost": False}, farm)
        self.check({"all"})
        self.assertIs(self.ctl.settings, same)                       # 같은 dict 를 그대로 씀
        self.assertEqual((self.game.total, self.game.farm["coins"]), (321, 55))
        self.assertEqual((self.settings["show_strip"], self.settings["topmost"]), (False, True))   # 항상 위는 지금 값

    def test_reset_gives_starter_snail(self):
        """개인 초기화 뒤에도 기본 동물 달팽이 1마리가 남음 (이슈 #213). 그림을 아직 못 받은 서버 펫이어도 id 로 남고,
        평생 얻은 수에도 세며, 켜 두지는 않음. new_farm() 기본값은 그대로 (새 계정은 환영 우편으로 받음)"""
        self.assertNotIn("snail", new_farm()["animals"])
        self.game.farm["animals"].update({"cat": 3, "snail": 2})
        self.game.farm["animal_on"] = ["cat"]
        self.ctl.reset()
        farm = self.game.farm
        self.assertEqual(farm["animals"], {"snail": 1})
        self.assertEqual(farm["life"]["animals"], {"snail": 1})
        self.assertEqual(farm["animal_on"], [])
        self.assertEqual(clean_farm(farm), farm)                     # 저장 파일 정리가 달팽이를 지우지 않음
        self.ctl.reset()                                             # 다시 초기화해도 늘 1마리 (쌓이지 않음)
        self.assertEqual(self.game.farm["animals"], {"snail": 1})
        self.assertEqual(self.game.farm["life"]["animals"], {"snail": 1})

    def test_press_is_batched(self):
        self.ctl.press(5)
        self.assertEqual(self.take(), [])
        self.assertTrue(self.ctl.unsaved)
        self.ctl.flush()
        self.assertEqual(self.take(), [frozenset({"money"})])
        self.ctl.flush()
        self.assertEqual(self.take(), [])
        self.save.assert_not_called()

    def test_harvest_and_expired(self):
        self.game.farm["crops"][0]["stage"] = 3
        self.assertTrue(self.ctl.harvest("데이지"))
        self.check({"money"}, saved=False)
        self.assertIsNone(self.ctl.harvest("데이지"))
        self.ctl.buy("boost", BOOSTS[0]["id"])
        self.take()
        self.save.reset_mock()
        self.clock.t += 10**6
        self.ctl.tick()
        self.assertEqual(self.take(), [frozenset({"money"})])

    def test_hold_batches(self):
        with self.ctl.hold():
            self.ctl.pull()
            self.ctl.toggle_animal(False, A0)
            self.assertEqual(self.take(), [])
        self.assertEqual(self.take(), [frozenset({"money", "animals"})])

    def test_save_with_position(self):
        pos = ["qt_pos", (10, 20)]
        self.ctl.pos_source = lambda: tuple(pos)
        self.ctl.save_now()
        self.assertEqual(self.settings["qt_pos"], [10, 20])
        self.save.reset_mock()
        self.ctl.autosave()                                          # 바뀐 게 없음
        self.save.assert_not_called()
        pos[1] = (11, 20)                                            # 창을 옮김
        self.ctl.autosave()
        self.assertEqual(self.save.call_count, 1)
        self.save.reset_mock()
        self.save.return_value = False                               # 저장 실패면 다음에 다시
        self.ctl.press(1)
        self.ctl.autosave()
        self.ctl.autosave()
        self.assertEqual(self.save.call_count, 2)


class RefreshTest(WindowCase):
    """창들이 changed 를 받아 다시 그리는지 (예전의 'sig' 판단 때문에 생긴 결함들)"""

    def window(self, **farm):
        f = new_farm()
        f.update(farm)
        self.write_save(0, {"auto_update": False, "walk_normal": False}, f)
        win = self.make_window()
        win.show()
        APP.processEvents()
        return win

    @staticmethod
    def labels(widget):
        from PySide6.QtWidgets import QLabel
        return [lb.text() for lb in widget.findChildren(QLabel)]

    def test_u1_gacha_after_reset(self):
        """U1/C5: 초기화 뒤 마이페이지 '내동물' 탭에 예전 칸이 남지 않고, 가지지 않은 동물은 켜지지 않음"""
        win = self.window(animals={A0: 1})
        win.open_mypage(MYPAGE_TABS.index("내동물"))
        g = win.mypage_win
        self.assertEqual(len([b for b in g.scroll.widget().findChildren(DexBox) if b.cb is not None]), 1)
        win.ctl.reset()
        APP.processEvents()
        self.assertEqual([b for b in g.scroll.widget().findChildren(DexBox) if b.cb is not None], [])
        self.assertIsNone(win.ctl.toggle_animal(False, A0))
        g.animals_tab.toggle_animal(A0)                              # 혹시 남은 콜백이 불려도
        self.assertEqual(win.game.farm["animal_on"], [])
        self.assertEqual(win.animals.sprites, {})

    def test_u2_pull_and_feature_tabs_after_reset_import(self):
        """U2: 초기화·불러오기 뒤 뽑기 탭의 예전 결과, 상점 기능 탭의 예전 칸 수·가격이 남지 않음"""
        win = self.window(gems=5)
        win.game.rng = FakeRng(0.99)                                 # 코인
        win.open_gacha(0)
        g = win.gacha_win
        g.do_pull()
        self.assertTrue(any("받았어요" in t for t in self.labels(g.scroll.widget())))
        win.ctl.reset()
        APP.processEvents()
        self.assertFalse(any("받았어요" in t for t in self.labels(g.scroll.widget())))
        win.open_shop()
        shop = win.shop_win
        shop.select_tab(SHOP_TAB_SECTIONS.index("feature"))
        farm = new_farm()
        farm.update({"animal_slots": 6, "gems": 3})
        win.ctl.import_data(0, {}, farm)
        APP.processEvents()
        texts = self.labels(shop.scroll.widget())
        self.assertTrue(any("(6칸 → 7칸" in t for t in texts), texts)

    def test_u4_pop_anim_survives_last_pull(self):
        """U4: 보석이 딱 한 번 뽑을 만큼일 때도 결과 그림이 튀어나옴 (창을 한 번만 다시 그림)"""
        win = self.window(gems=5)
        win.game.rng = FakeRng(0.0)                                  # 동물
        win.open_gacha(0)
        g = win.gacha_win
        g.do_pull()
        APP.processEvents()
        pics = g.scroll.widget().findChildren(PopPicture)
        self.assertEqual(len(pics), 1)
        self.assertIsNotNone(pics[0].anim)

    def test_u5_rebuild_waits_for_modal(self):
        """U5: 확인 상자가 떠 있는 동안에는 다시 그리지 않고(누른 버튼이 지워지지 않게), 닫힌 뒤에 그림"""
        win = self.window(gems=50)
        win.open_settings()
        sw = win.settings_win
        sw.select_tab(SETTINGS_TABS.index("동물"))
        win.open_shop()
        g = win.shop_win
        g.select_tab(SHOP_TAB_SECTIONS.index("feature"))
        before_s, before_g = sw.scroll.widget(), g.scroll.widget()
        with modal():
            win.ctl.set_switch("show_strip", False)                  # 설정 창이 그려야 할 바뀜
            sw.refresh()                                             # 업데이트 확인 결과가 직접 부르는 길
            win.ctl.buy_slot()                                       # 상점 기능 탭이 그려야 할 바뀜
            APP.processEvents()
            self.assertIs(sw.scroll.widget(), before_s)
            self.assertIs(g.scroll.widget(), before_g)
            self.assertTrue(before_s.isVisible())
        APP.processEvents()
        self.assertIsNot(sw.scroll.widget(), before_s)
        self.assertIsNot(g.scroll.widget(), before_g)

    def test_u6_settings_follow_gacha(self):
        """U6: 마이페이지 내동물 탭에서 동물을 켜면 설정 창 숫자도 바뀌고, '마이페이지 열기'는 '내동물' 탭으로 엶 (이슈 #158)"""
        win = self.window(animals={A0: 1})
        win.open_settings()
        sw = win.settings_win
        sw.select_tab(SETTINGS_TABS.index("동물"))
        self.assertTrue(any("켜 둔 동물 0/3마리" in t for t in self.labels(sw.scroll.widget())))
        win.open_mypage()
        win.mypage_win.select_tab(MYPAGE_TABS.index("내동물"))
        win.mypage_win.animals_tab.toggle_animal(A0)
        APP.processEvents()
        self.assertTrue(any("켜 둔 동물 1/3마리" in t for t in self.labels(sw.scroll.widget())))
        win.mypage_win.select_tab(0)
        btn = next(b for b in sw.scroll.widget().findChildren(QPushButton) if b.text() == "마이페이지 열기")
        btn.click()
        self.assertEqual(win.mypage_win.tab, MYPAGE_TABS.index("내동물"))

    @mock.patch("ssalmeok.ui.windows.shop.SHOP_FLASH_MS", 60_000)   # 느린 컴퓨터(CI)에서 확인 전에 반짝임이 끝나지 않게
    def test_u12_flash_for_cosmetics(self):
        """U12: 스킨·글꼴·효과를 사도 산 줄이 반짝임"""
        win = self.window(coins=10**6)
        win.open_shop()
        shop = win.shop_win
        shop.ask_term = lambda act, arg: "perm"     # 기간제/영구 고르기 상자 대신 (이슈 #159)
        shop.select_tab(SHOP_TAB_SECTIONS.index("color"))
        shop.press_buy("skin", "pink")
        APP.processEvents()
        self.assertEqual(shop._rows[("skin", "pink")].property("flash"), "true")
        shop.select_tab(SHOP_TAB_SECTIONS.index("effect"))
        shop.press_buy("effect", "snow")
        APP.processEvents()
        self.assertEqual(shop._rows[("effect", "snow")].property("flash"), "true")

    def test_hidden_window_redraws_on_show(self):
        """숨겨진 창은 바뀐 것만 적어 두었다가 다시 보일 때 그림"""
        win = self.window(coins=500)
        win.open_shop()
        shop = win.shop_win
        shop.close()
        APP.processEvents()
        win.ctl.buy("level", "데이지")
        self.assertTrue(shop._pending)
        shop.show()
        APP.processEvents()
        self.assertFalse(shop._pending)
        self.assertEqual(shop.coin_box.label.text(), str(win.game.farm["coins"]))

    def test_main_view_follows_controller(self):
        """기본 화면이 controller 알림으로 바뀜: 스킨, 동물 줄, 작물 카드, 미니 전환"""
        from ssalmeok.core.balance.levels import LEVELS
        from ssalmeok.ui.theme.style import skin_colors
        win = self.window(coins=10**6, exp=LEVELS[9], animals={A0: 1})
        win.ctl.buy("skin", "pink")
        self.assertEqual(win.bg, skin_colors("pink")["BG"])
        win.ctl.toggle_animal(False, A0)
        self.assertEqual(set(win.animals.sprites), {A0} if win.assets.available(A0) else set())
        self.assertTrue(win.ctl.buy("crop", "쌀"))                  # Lv. 10 작물 (레벨디자인 v2)
        self.assertIn("쌀", win.strip.card_ids())
        win.ctl.set_switch("mini", True)
        APP.processEvents()
        self.assertTrue(win.mini)
        self.assertIn("qt_pos", win.settings)                       # 바꾸기 전 화면의 위치를 적어 둠
        self.assertIn("qt_mini_pos", win.settings)
        self.assertIn("쌀", win.mini_page.cell_ids())
        win.set_mode(False)
        APP.processEvents()
        self.assertFalse(win.mini)


if __name__ == "__main__":
    unittest.main()


class FakeCounter:
    """controller.online 대신: 같이 치기로 보낼 횟수만 모음"""

    def __init__(self, helping=True):
        self.helping = helping
        self.sent = [0, 0]

    def count(self, presses=0, clicks=0):
        self.sent[0] += presses
        self.sent[1] += clicks


class MacroControllerTest(unittest.TestCase):
    """매크로 의심: suspect_changed 는 바뀔 때만, 같이 치기로 보내는 것은 센 횟수만"""

    def setUp(self):
        from ssalmeok.core.balance.macro import CLEAR_SECONDS, PRESS_CAP
        self.cap, self.clear = PRESS_CAP, CLEAR_SECONDS
        self.mono = Clock(1000.0)
        self.game = Game(new_farm(), clock=Clock(5000.0), mono=self.mono, rng=FakeRng(0.99))
        self.ctl = Controller(self.game, {})
        self.online = self.ctl.online = FakeCounter()
        self.events = []
        self.ctl.suspect_changed.connect(self.events.append)
        p = mock.patch("ssalmeok.ui.controller.save", return_value=True)
        p.start()
        self.addCleanup(p.stop)

    def macro(self, secs, rate=30):
        for i in range(int(secs * rate)):
            self.mono.t += 1 / rate
            self.ctl.press(1)

    def test_helper_sends_counted_only(self):
        for _ in range(100):                                  # 같은 순간에 100번 (몰아 침)
            self.ctl.press(1)
        self.assertEqual(self.online.sent, [self.cap, 0])
        self.assertEqual(self.game.total, self.cap)

    def test_mac_batch_with_times(self):
        times = [self.mono.t - 3 + i / 12 for i in range(36)]
        self.ctl.press(36, times)
        self.assertEqual(self.online.sent, [36, 0])

    def test_signal_on_transitions_only(self):
        self.macro(155)
        self.assertEqual(self.events, [True])
        sent = self.online.sent[0]
        self.macro(5)
        self.assertEqual(self.online.sent[0], sent)           # 의심 중에는 보내지 않음
        self.assertEqual(self.events, [True])                 # 계속 의심 중이어도 다시 알리지 않음
        for _ in range(self.clear * 10 + 20):                 # 조용히 있으면 tick 이 풀림을 알림
            self.mono.t += 0.1
            self.ctl.tick()
        self.assertEqual(self.events, [True, False])
        self.ctl.tick()
        self.assertEqual(self.events, [True, False])

    def test_debug_toggle(self):
        self.assertTrue(self.ctl.debug_toggle_suspect())
        self.ctl.tick()
        self.mono.t += 60
        self.ctl.tick()                                        # 붙잡아 두어 풀리지 않음
        self.assertFalse(self.ctl.debug_toggle_suspect())
        self.assertEqual(self.events, [True, False])
