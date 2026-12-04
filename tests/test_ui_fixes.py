"""5단계 화면 결함(U3, U7, U8, U9, U10, U11, U13)과 보강 기능(F1 우클릭 메뉴, F3 아이콘 말풍선)의 회귀 테스트.
화면 없이(offscreen) 돌고, 저장은 임시 폴더로 합니다.
실행:  uv run python -m unittest discover tests"""
import os
import tempfile
import unittest
from unittest import mock

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from test_window import APP, WindowCase
from test_farm import rich_farm

from PySide6.QtGui import QGuiApplication, QMovie, QPixmap  # noqa: E402
from PySide6.QtWidgets import QAbstractButton, QAbstractScrollArea, QLabel, QVBoxLayout, QWidget  # noqa: E402

import ssalmeok.storage.save as store  # noqa: E402
from ssalmeok.core.animals import ANIMALS  # noqa: E402
from ssalmeok.core.balance.boosts import BOOSTS  # noqa: E402
from ssalmeok.core.balance.crops import CROPS  # noqa: E402
from ssalmeok.core.fmt import fmt  # noqa: E402
from ssalmeok.ui.main import animals as animals_mod  # noqa: E402
from ssalmeok.ui.main.cards import inner_width  # noqa: E402
from ssalmeok.ui.main.topbar import BUTTONS  # noqa: E402
from ssalmeok.ui.theme.consts import BOOST_ROWS, NORMAL_W  # noqa: E402
from ssalmeok.ui.theme.images import get_movie  # noqa: E402
from ssalmeok.ui.theme.skinart import ART, SkinArt, frame_key, pixmaps_bytes  # noqa: E402
from ssalmeok.ui.theme.style import tip_stylesheet  # noqa: E402
from ssalmeok.ui.widgets import tips  # noqa: E402
from ssalmeok.ui.widgets.common import set_tip  # noqa: E402
from ssalmeok.ui.widgets.popup import clamp_pos  # noqa: E402

A0 = ANIMALS[0]["id"]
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


def crops(n, stage=0):
    return [{"id": c["name"], "level": 1, "stage": stage, "progress": 0.0} for c in CROPS[:n]]


def area_of(widget):
    a = (QGuiApplication.screenAt(widget.frameGeometry().center()) or QGuiApplication.primaryScreen()).availableGeometry()
    return a.x(), a.y(), a.width(), a.height()


class Case(WindowCase):
    def window(self, settings=None, **farm_items):
        f = rich_farm()
        f.update(farm_items)
        s = {"auto_update": False, "walk_normal": False, "walk_mini": False}
        s.update(settings or {})
        self.write_save(1000, s, f)
        win = self.make_window()
        win.show()
        APP.processEvents()
        return win

    def tearDown(self):
        tips.hide_all()
        super().tearDown()


# ---------- U3: 작물 6장이 정확히 보임 ----------
class CardsFitTest(Case):
    def test_six_cards_fit_without_scroll(self):
        win = self.window(crops=crops(6))
        strip = win.strip
        self.assertEqual(win.width(), NORMAL_W)
        self.assertEqual(len(strip.cards), 6)
        self.assertLessEqual(strip.inner.width(), strip.viewport().width())
        self.assertEqual(strip.horizontalScrollBar().maximum(), 0)     # 휠로 움직일 거리가 없음
        strip.scroll_units(1)
        self.assertEqual(strip.horizontalScrollBar().value(), 0)
        self.assertGreater(inner_width(7), strip.viewport().width())   # 7장부터는 넘김

    def test_seven_cards_scroll(self):
        win = self.window(crops=crops(7))
        self.assertGreater(win.strip.horizontalScrollBar().maximum(), 0)


# ---------- U10: 키보드 포커스를 받는 컨트롤이 없음 ----------
class FocusTest(Case):
    def test_no_keyboard_focus_in_main_and_mini(self):
        win = self.window(crops=crops(3, stage=3))                      # 다 자라서 수확 버튼이 보임
        for page in (win.normal_page, win.mini_page):
            controls = page.findChildren(QAbstractButton) + page.findChildren(QAbstractScrollArea)
            self.assertTrue(controls)
            for w in controls:
                self.assertEqual(w.focusPolicy(), w.focusPolicy().NoFocus, f"{type(w).__name__} {w.objectName()}")
        card = win.strip.cards[0]
        self.assertTrue(card.btn.isVisible())


# ---------- U7: 별도 창이 화면 밖으로 나가지 않음 ----------
class PopupPlaceTest(Case):
    def test_clamp_pos(self):
        area = (0, 0, 1000, 800)
        self.assertEqual(clamp_pos(100, 100, 480, 500, area), (100, 100))
        self.assertEqual(clamp_pos(900, 700, 480, 500, area), (520, 300))
        self.assertEqual(clamp_pos(-50, -20, 480, 500, area), (0, 0))
        self.assertEqual(clamp_pos(500, 500, 1200, 900, area), (0, 0))       # 더 크면 왼쪽 위(제목줄)가 보이게
        self.assertEqual(clamp_pos(1900, 50, 300, 200, (1920, 0, 1280, 1024)), (1920, 50))   # 오른쪽 모니터

    def test_popups_inside_screen_from_corner(self):
        win = self.window({"mini": True})
        ax, ay, aw, ah = area_of(win)
        win.move(ax + aw - win.width(), ay + ah - win.height())        # 미니 창을 오른쪽 아래 구석에
        APP.processEvents()
        for opener, attr in ((win.open_shop, "shop_win"), (win.open_gacha, "gacha_win"), (win.open_notice, "notice_win"),
                             (win.open_levels, "levels_win"), (win.open_settings, "settings_win"),
                             (lambda: win.open_crop_info("데이지"), "crop_win")):
            opener()
            APP.processEvents()
            w = getattr(win, attr)
            g = w.frameGeometry()
            self.assertGreaterEqual(g.x(), ax, attr)
            self.assertGreaterEqual(g.y(), ay, attr)
            if g.width() <= aw:
                self.assertLessEqual(g.x() + g.width(), ax + aw, attr)
            if g.height() <= ah:
                self.assertLessEqual(g.y() + g.height(), ay + ah, attr)
            w.close()


# ---------- U8 / F3: 말풍선 ----------
class TipsTest(Case):
    def test_tip_pos(self):
        area = (0, 0, 1000, 800)
        self.assertEqual(tips.tip_pos(100, 100, 30, 30, 60, 20, area), (100, 78))      # 위쪽, 왼쪽 끝 맞춤
        self.assertEqual(tips.tip_pos(980, 100, 20, 30, 60, 20, area), (940, 78))      # 오른쪽 끝을 넘지 않음
        self.assertEqual(tips.tip_pos(10, 5, 30, 30, 60, 20, area), (10, 37))          # 위에 자리가 없으면 아래
        self.assertEqual(tips.tip_pos(-30, 100, 30, 30, 60, 20, area), (0, 78))
        self.assertEqual(tips.tip_pos(100, 100, 30, 30, 60, 20), (100, 78))            # 화면을 모르면 그대로

    def test_hide_if_within(self):
        box = QWidget()
        lay = QVBoxLayout(box)
        inner, outer = QLabel("a"), QLabel("b")
        lay.addWidget(inner)
        set_tip(inner, "안")
        set_tip(outer, "밖")
        box.show()
        outer.show()
        tips._show(outer)
        tips.hide_if_within(box)
        self.assertTrue(tips._tip.isVisible())                         # 다른 곳 말풍선은 그대로
        tips._show(inner)
        tips.hide_if_within(box)
        self.assertFalse(tips._tip.isVisible())
        box.close()
        outer.close()

    def test_shop_rebuild_keeps_head_tip(self):
        """U8: 상점 줄을 새로 만들어도 머리의 코인 숫자 말풍선은 꺼지지 않음. 목록 안 말풍선만 꺼짐."""
        win = self.window(coins=123_456_789)
        win.open_shop()
        shop = win.shop_win
        APP.processEvents()
        head = shop.coin_box.label
        self.assertTrue(head.toolTip())
        tips._show(head)
        shop.rebuild()
        APP.processEvents()
        self.assertTrue(tips._tip.isVisible())
        self.assertIs(tips._current, head)
        row = next(w for w in shop.scroll.widget().findChildren(QWidget) if w.isVisible())
        set_tip(row, "줄")
        tips._show(row)
        shop.rebuild()
        self.assertFalse(tips._tip.isVisible())

    def test_icon_buttons_have_app_tips(self):
        """F3: 상단 아이콘 버튼마다 이름 말풍선. QToolTip 이 아니라 앱 말풍선(스킨 색·글꼴)으로 뜸."""
        win = self.window()
        want = {"shop": "상점", "gacha": "뽑기", "notice": "공지·패치노트", "settings": "설정",
                "minimize": "최소화", "close": "닫기"}
        self.assertEqual({k for k, *_ in BUTTONS}, set(want))
        for key, name in want.items():
            btn = win.topbar.buttons[key]
            self.assertEqual(btn.toolTip(), name)
            tips._show(btn)
            self.assertTrue(tips._tip.isVisible())
            self.assertEqual(tips._tip.text(), name)
        self.assertEqual(tips._tip.styleSheet(), tip_stylesheet(*win.ctl.look_ids()))

    def test_mini_icons_have_tips(self):
        """F3: 미니 화면의 아이콘(부스트 그림)도 말풍선이 있음"""
        win = self.window({"mini": True})
        self.assertTrue(win.ctl.buy("boost", BOOSTS[0]["id"]))
        self.assertEqual(win.ctl.buy_level_boost(2), "ok")
        win.tick()
        for kind in BOOST_ROWS:
            lbl = win.mini_page.boost[kind]["lbl"]
            self.assertTrue(lbl.isVisible(), kind)
            self.assertTrue(lbl.toolTip(), kind)

    def test_tip_stays_on_screen_at_right_edge(self):
        win = self.window()
        ax, ay, aw, ah = area_of(win)
        win.move(ax + aw - win.width(), ay + 200)                       # 창 오른쪽 끝 = 화면 오른쪽 끝
        APP.processEvents()
        btn = win.topbar.buttons["close"]
        tips._show(btn)
        t = tips._tip.frameGeometry()
        self.assertLessEqual(t.x() + t.width(), ax + aw)
        self.assertGreaterEqual(t.x(), ax)
        self.assertGreaterEqual(t.y(), ay)


# ---------- U9: 배경 그림 캐시 ----------
class ArtCacheTest(unittest.TestCase):
    def art(self, n_entries):
        one = pixmaps_bytes([QPixmap(100, 100)])
        art = SkinArt(max_bytes=n_entries * one)
        art.build = lambda *a, **k: [QPixmap(100, 100)]
        return art

    def test_lru_bound_keeps_pinned(self):
        art = self.art(3)
        art.frames("cur", "normal", 10, 10)
        art.pin("backdrop", [frame_key("cur", "normal", 10, 10)])
        for sid in ("b", "c", "d", "e", "f"):
            art.frames(sid, "normal", 10, 10)
            self.assertLessEqual(art.bytes, art.max_bytes)
            self.assertIn(frame_key("cur", "normal", 10, 10), art.scaled)      # 지금 쓰는 그림은 안 지움
        self.assertEqual(len(art.scaled), 3)
        self.assertEqual(art.bytes, sum(art.sizes.values()))

    def test_least_recently_used_goes_first(self):
        art = self.art(3)
        for sid in ("a", "b", "c"):
            art.frames(sid, "normal", 10, 10)
        art.frames("a", "normal", 10, 10)                                     # a 를 다시 씀 -> b 가 가장 오래됨
        art.frames("d", "normal", 10, 10)
        self.assertNotIn(frame_key("b", "normal", 10, 10), art.scaled)
        self.assertIn(frame_key("a", "normal", 10, 10), art.scaled)

    def test_new_entry_kept_even_if_over_budget(self):
        art = self.art(1)
        art.pin("backdrop", [frame_key("a", "normal", 10, 10)])
        art.frames("a", "normal", 10, 10)
        got = art.frames("b", "normal", 10, 10)                               # 넘쳐도 방금 만든 것과 pin 한 것은 남김
        self.assertTrue(got)
        self.assertIn(frame_key("a", "normal", 10, 10), art.scaled)
        self.assertIn(frame_key("b", "normal", 10, 10), art.scaled)

    def test_real_cache_is_bounded(self):
        """실제 캐시는 개수가 아니라 바이트로 묶임 (예전: 10개, 약 130MB까지 쌓이고 clear 로 쓰는 그림까지 지움)"""
        self.assertLessEqual(ART.max_bytes, 64 * 1024 * 1024)


# ---------- U11: 최소화·숨김 중에는 그리기만 쉼 ----------
class RenderPauseTest(Case):
    def running(self, win):
        """(이름, 켜져 있어야 하는지 확인할 수 있는지, 지금 켜져 있는지)"""
        bd = win.backdrop
        out = {"bg": bd.bg_timer.isActive(), "fx": bd.fx_timer.isActive(), "strip": win.animals.timer.isActive()}
        for kind in BOOST_ROWS:
            mv = get_movie(kind)
            if mv is not None:
                out["movie_" + kind] = mv.state() == QMovie.Running
        return out

    def test_minimize_pauses_rendering_not_game(self):
        win = self.window({"bg_anim": True}, skin="study", animals={A0: 1}, animal_on=[A0])
        win.ctl.preview("effect", "rain")
        self.assertTrue(win.ctl.buy("boost", BOOSTS[0]["id"]))
        self.assertEqual(win.ctl.buy_level_boost(2), "ok")
        win.tick()
        APP.processEvents()
        before = self.running(win)
        expect = {"bg": ART.count("study", "normal") > 1, "fx": True, "strip": win.assets.available(A0)}
        for k, v in expect.items():
            if v:
                self.assertTrue(before[k], k)
        for k in before:
            if k.startswith("movie_"):
                self.assertTrue(before[k], k)

        win.showMinimized()
        APP.processEvents()
        self.assertTrue(win.isMinimized())
        self.assertFalse(any(self.running(win).values()), self.running(win))
        for t in (win.tick_timer, win.flush_timer, win.save_timer, win.poller.timer):   # 게임은 계속 진행
            self.assertTrue(t.isActive())
        total = win.game.total
        win.on_press(5)
        win.ui_flush()
        win.tick()
        self.assertEqual(win.game.total, total + 5)
        self.assertTrue(win._stale)                                                 # 글자 갱신은 돌아올 때

        win.showNormal()
        APP.processEvents()
        self.assertFalse(win.isMinimized())
        after = self.running(win)
        for k, v in before.items():
            self.assertEqual(after[k], v, k)
        self.assertFalse(win._stale)
        self.assertEqual(win.topbar.total_lbl.text(), fmt(win.game.total))

    def test_mini_mode_stops_strip(self):
        win = self.window(animals={A0: 1}, animal_on=[A0])
        if not win.assets.available(A0):
            self.skipTest("동물 그림 없음")
        self.assertTrue(win.animals.timer.isActive())
        win.set_mode(True)
        APP.processEvents()
        self.assertFalse(win.animals.timer.isActive())
        win.set_mode(False)
        APP.processEvents()
        self.assertTrue(win.animals.timer.isActive())

    def test_hidden_stops_rendering(self):
        win = self.window({"bg_anim": True}, skin="study")
        win.ctl.preview("effect", "rain")
        APP.processEvents()
        win.hide()
        APP.processEvents()
        self.assertFalse(any(self.running(win).values()))
        self.assertTrue(win.tick_timer.isActive())


# ---------- U13: 경로에 [ ] 가 있어도 64px GIF 를 찾음 ----------
class GifGlobTest(unittest.TestCase):
    def test_bracket_in_install_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = os.path.join(tmp, "쌀먹 [v2.3]")
            aid = "zz_test"
            folder = os.path.join(root, animals_mod.ANIMAL_DIR, aid)
            os.makedirs(folder)
            path = os.path.join(folder, f"{aid}_idle_64px.gif")
            open(path, "wb").close()
            with mock.patch.object(animals_mod, "resource_path", lambda rel: os.path.join(root, rel)):
                self.assertEqual(os.path.normcase(animals_mod.gif_path(aid, "idle")), os.path.normcase(path))
                self.assertIsNone(animals_mod.gif_path(aid, "walk"))


# ---------- F1: 우클릭 메뉴 ----------
class MenuTest(Case):
    POPUPS = {"상점": "shop_win", "뽑기": "gacha_win", "공지·패치노트": "notice_win", "레벨 표": "levels_win",
              "설정": "settings_win", "계정": "account_win", "친구·순위": "social_win"}

    @staticmethod
    def texts(menu):
        return ["-" if a.isSeparator() else a.text() for a in menu.actions()]

    def check_menu(self, win, switch_text):
        menu = win.build_menu()
        self.assertEqual(self.texts(menu), ["상점", "뽑기", "공지·패치노트", "레벨 표", "작물 레벨 표", "설정", "-",
                                            "계정", "친구·순위", "-",           # 온라인 (로그인 전: 권한·펫 관리 없음)
                                            switch_text, "최소화", "-", "종료"])
        self.assertIs(menu.parentWidget(), win)                      # 창의 스타일시트(스킨 색·글꼴)를 물려받음
        acts = {a.text(): a for a in menu.actions()}
        for text, attr in self.POPUPS.items():
            acts[text].trigger()
            APP.processEvents()
            w = getattr(win, attr)
            self.assertIsNotNone(w, text)
            self.assertTrue(w.isVisible(), text)
            w.close()
        sub = acts["작물 레벨 표"].menu()
        self.assertEqual([a.text() for a in sub.actions()], [st["id"] for st in win.game.farm["crops"]])
        sub.actions()[1].trigger()
        APP.processEvents()
        self.assertTrue(win.crop_win.isVisible())
        self.assertEqual(win.crop_win.crop, win.game.farm["crops"][1]["id"])
        win.crop_win.close()
        return menu, acts

    def test_menu_normal_and_mini(self):
        win = self.window()
        self.assertIn("QMenu::separator", win.styleSheet())
        _, acts = self.check_menu(win, "미니 화면으로")
        acts["미니 화면으로"].trigger()
        APP.processEvents()
        self.assertTrue(win.mini)
        _, acts = self.check_menu(win, "기본 화면으로")
        acts["최소화"].trigger()
        APP.processEvents()
        self.assertTrue(win.isMinimized())
        win.showNormal()
        APP.processEvents()
        menu = win.build_menu()
        next(a for a in menu.actions() if a.text() == "기본 화면으로").trigger()
        APP.processEvents()
        self.assertFalse(win.mini)

    def test_quit_action_closes(self):
        win = self.window()
        with mock.patch.object(type(win), "close") as fake:
            next(a for a in win.build_menu().actions() if a.text() == "종료").trigger()
            fake.assert_called_once()


if __name__ == "__main__":
    unittest.main()
