"""5단계 화면 결함(U3, U7, U8, U9, U10, U11, U13)과 보강 기능(F1 우클릭 메뉴, F3 아이콘 말풍선)의 회귀 테스트.
화면 없이(offscreen) 돌고, 저장은 임시 폴더로 합니다.
실행:  uv run python -m unittest discover tests"""
import os
import random
import tempfile
import unittest
from unittest import mock

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from kept_word_rain import keep
from test_window import APP, WindowCase
from test_farm import rich_farm

from PySide6.QtCore import QEvent, QPoint  # noqa: E402
from PySide6.QtGui import QFontMetrics, QGuiApplication, QHelpEvent, QMovie, QPixmap  # noqa: E402
from PySide6.QtWidgets import QAbstractButton, QAbstractScrollArea, QLabel, QToolTip, QVBoxLayout, QWidget  # noqa: E402

import ssalmeok.storage.save as store  # noqa: E402
from ssalmeok.core.animals import ANIMALS  # noqa: E402
from ssalmeok.core.balance.boosts import BOOSTS, RETIRED_LEVEL_BOOSTS  # noqa: E402
from ssalmeok.core.balance.cosmetics import EFFECT_BY_ID, FONT_BY_ID, FONTS  # noqa: E402
from ssalmeok.core.balance.crops import CROPS  # noqa: E402
from ssalmeok.core.fmt import fmt  # noqa: E402
from ssalmeok.ui.main import animals as animals_mod  # noqa: E402
from ssalmeok.ui.main.cards import inner_width  # noqa: E402
from ssalmeok.ui.main.topbar import BUTTONS  # noqa: E402
from ssalmeok.ui.theme.consts import ARCADE_H, ARCADE_W, BOOST_ROWS, NORMAL_W  # noqa: E402
from ssalmeok.ui.theme.images import get_movie  # noqa: E402
from ssalmeok.ui.theme.skinart import ART, SkinArt, effect_folder, frame_key, pixmaps_bytes  # noqa: E402
from ssalmeok.ui.theme import style  # noqa: E402
from ssalmeok.ui.theme.style import font_spec, register_fonts, tip_stylesheet  # noqa: E402
from ssalmeok.ui.widgets import tips  # noqa: E402
from ssalmeok.ui.widgets.common import set_tip  # noqa: E402
from ssalmeok.ui.widgets.popup import beside_pos, clamp_pos  # noqa: E402

A0 = ANIMALS[0]["id"]
RAIN = ("rain", "normal", effect_folder(EFFECT_BY_ID["rain"]))      # ART.count 인자: 비 효과의 기본 화면 그림
NO_FX = {e["group"]: None for e in EFFECT_BY_ID.values()}           # 설정 effect_pick: 효과를 모두 끔
_patches = []


def setUpModule():
    """이 파일 동안은 저장 위치를 통째로 임시 폴더로 (test_window 와 같음)"""
    keep(unittest.addModuleCleanup)     # 예시 게임 단어 소나기는 오락실에서 뺐으므로 시험에서만 되돌림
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
        if "crops" in farm_items and "field" not in farm_items:
            f["field"] = [st["id"] for st in f["crops"]][:6]           # 가진 작물을 밭에 (이슈 #217)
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
        self.assertGreater(inner_width(7), strip.viewport().width())   # 7장이면 넘치지만 밭이 6칸이라 7장은 없음 (이슈 #217)

    def test_seven_crops_show_six_cards(self):
        """작물이 7개여도 카드는 밭 6장 (휠·가로 막대 없음, 이슈 #217)"""
        win = self.window(crops=crops(7))
        self.assertEqual(len(win.strip.cards), 6)
        self.assertEqual(win.strip.horizontalScrollBar().maximum(), 0)


# ---------- 글꼴마다 상단 바가 넘치거나 창 높이가 달라지지 않음 ----------
class FontFitTest(Case):
    def setUp(self):
        super().setUp()
        self._ok = [f["ok"] for f in FONTS]
        self.addCleanup(self._restore_ok)

    def _restore_ok(self):
        for f, ok in zip(FONTS, self._ok):
            f["ok"] = ok

    def test_galmuri_sizes(self):
        """도트 글꼴: 본문 11px, 이름·제목 14px(갈무리14), 큰 글자는 두 글꼴 배수 중 가까운 것, 아주 작은 표시는 기본 글꼴"""
        register_fonts()
        if not FONT_BY_ID["galmuri"]["ok"] or ("alt", "galmuri") not in style.FAMILY:
            self.skipTest("갈무리 글꼴 파일 없음")
        body, alt = style.FAMILY["galmuri"], style.FAMILY[("alt", "galmuri")]
        self.assertNotEqual(body, alt)
        sizes = {pt: font_spec("galmuri", pt)[:3] for pt in (9, 10, 12, 13, 14, 18, 30, 34)}
        self.assertEqual(sizes[9], (body, "px", 11))
        self.assertEqual(sizes[10], (body, "px", 11))
        for pt in (12, 13, 14):
            self.assertEqual(sizes[pt], (alt, "px", 14))
        self.assertFalse(font_spec("galmuri", 12, "bold")[3])          # 흉내 낸 굵게는 쓰지 않음 (도트가 번짐)
        self.assertEqual(sizes[18], (body, "px", 22))
        self.assertEqual(sizes[30], (body, "px", 44))
        self.assertEqual(sizes[34], (body, "px", 44))
        self.assertEqual(font_spec("galmuri", 6)[:3], font_spec("default", 6)[:3])

    def test_topbar_fits_and_height_same_for_every_font(self):
        register_fonts()
        fonts = [f["id"] for f in FONTS if f["ok"]]
        self.assertGreater(len(fonts), 1)
        f = rich_farm()
        f.update(coins=123_456_789_012, fonts=list(fonts))
        self.write_save(1_234_567_890, {"auto_update": False, "walk_normal": False, "walk_mini": False}, f)
        win = self.make_window()
        win.show()
        APP.processEvents()
        win.ctl.debug_boost("crop", BOOSTS[-1]["id"])          # 부스트 두 줄과 배율 표시까지 켠 가장 넓은 때
        win.ctl.debug_boost("level", 5)
        win.ctl.set_rates({"exp": 2.0, "grow": 1.5, "coin": 1.0, "gem": 1.0})
        heights = set()
        for fid in fonts:
            win.ctl.set_font(fid)
            win.tick()
            win.ui_flush()
            APP.processEvents()
            tb = win.topbar
            self.assertLessEqual(tb.layout().minimumSize().width(), tb.width(), fid)     # 넘치면 버튼이 눌려 밀림
            self.assertTrue(tb.bonus_lbl.width() >= tb.bonus_lbl.sizeHint().width() or not tb.bonus_lbl.text(), fid)
            heights.add(win.height())
        self.assertEqual(len(heights), 1, heights)                   # 글꼴을 바꿔도 창 높이는 그대로

    def check_fits(self, page, fid, name):
        """page 안의 보이는 글자가 잘리지 않고 ARCADE_W 를 넘지 않음"""
        for lb in page.findChildren(QLabel):
            if not lb.isVisibleTo(page) or not lb.text():
                continue
            what = f"{fid} {name} {lb.text()!r}"
            right = lb.mapTo(page, lb.rect().topRight()).x()
            self.assertLessEqual(right, ARCADE_W, what)
            if lb.wordWrap():
                self.assertGreaterEqual(lb.height(), lb.heightForWidth(lb.width()), what)
            else:
                self.assertGreaterEqual(lb.width(), lb.sizeHint().width(), what)
                self.assertGreaterEqual(lb.height(), lb.sizeHint().height(), what)
        for b in page.findChildren(QAbstractButton):
            if b.isVisibleTo(page):
                self.assertGreaterEqual(b.width(), b.sizeHint().width(), f"{fid} {name} {b.text()!r}")

    def test_arcade_fits_every_font(self):
        """오락실 목록(순위 펼침)·게임·결과 화면이 어느 글꼴로도 ARCADE_W 를 넘지 않고 글자가 잘리지 않음"""
        register_fonts()
        fonts = [f["id"] for f in FONTS if f["ok"]]
        self.assertGreater(len(fonts), 1)
        win = self.window(fonts=list(fonts))
        win.open_arcade()
        aw = win.arcade_win
        widths = set()
        for fid in fonts:
            win.ctl.set_font(fid)
            aw.show_list()
            aw.notice = "지난 주 '단어 소나기' 1등! 보석 1,000개를 받았어요"
            aw.expanded = None
            aw.toggle_board("word_rain")                                   # 로그인 전 안내 (맵 위 순위 판, 우편 띠)
            APP.processEvents()
            self.check_fits(aw.map, fid, "board")
            aw.toggle_board("word_rain")                                   # 말풍선으로 돌아감
            APP.processEvents()
            self.check_fits(aw.map, fid, "bubble")
            aw.pick("whack")                                               # 설명이 가장 긴 게임
            APP.processEvents()
            self.check_fits(aw.map, fid, "bubble whack")
            widths.add(aw.width())
            aw.play("word_rain", words=["모내기볍씨", "가을걷이논", "abcdef"], rng=random.Random(3))
            view = aw.view
            for _ in range(200):
                view.advance(0.1)
            APP.processEvents()
            self.assertTrue(view.model.drops, fid)
            self.check_fits(aw.game_page, fid, "game")
            self.assertGreaterEqual(view.edit.height(), view.edit.sizeHint().height(), fid)
            fm = QFontMetrics(view.field.word_font())
            for d in view.model.drops:
                r = view.word_rect(d, fm)
                self.assertGreaterEqual(r.x(), 0, fid)
                self.assertLessEqual(r.right(), ARCADE_W, fid)
            widths.add(aw.width())
            view.model.score = 123_456_789
            view.model.hp = 1
            while aw.page_name() == "game":
                view.advance(0.1)
            APP.processEvents()
            self.check_fits(aw.result_page, fid, "result")
            widths.add(aw.width())
            self.assertLessEqual(aw.height(), ARCADE_H + 40, fid)
        self.assertEqual(widths, {ARCADE_W + 2})                           # 둘레 테두리 1px 씩
        aw.close()

    def test_whack_fits_every_font(self):
        """두더지 잡기 위 줄(점수 999,999 · 단계 6 · 콤보 99 (×3))과 남은 시간이 어느 글꼴로도 잘리지 않고, 창 크기가 목록과 같음"""
        register_fonts()
        fonts = [f["id"] for f in FONTS if f["ok"]]
        self.assertGreater(len(fonts), 1)
        win = self.window(fonts=list(fonts))
        win.open_arcade()
        aw = win.arcade_win
        for fid in fonts:
            win.ctl.set_font(fid)
            aw.show_list()
            APP.processEvents()
            size = aw.size()
            aw.play("whack", rng=random.Random(3))
            view = aw.view
            m = view.model
            m.score, m.stage, m.combo, m.time_left = 999_999, 6, 99, 59.5
            view.update_labels()
            APP.processEvents()
            self.assertEqual([view.score_lbl.text(), view.stage_lbl.text(), view.combo_lbl.text(), view.time_lbl.text()],
                             ["점수 999,999", "단계 6", "콤보 99 (×3)", "60초"], fid)
            self.check_fits(aw.game_page, fid, "whack")
            self.assertEqual(aw.size(), size, fid)                          # 목록 <-> 게임에서 창 크기가 그대로
        aw.close()


# ---------- U10: 키보드 포커스를 받는 컨트롤이 없음 ----------
class FocusTest(Case):
    def test_no_keyboard_focus_in_main_and_mini(self):
        win = self.window(crops=crops(3, stage=3))                      # 다 자라서 수확 버튼이 보임
        for page in (win.normal_page, win.mini_page):
            controls = page.findChildren(QAbstractButton) + page.findChildren(QAbstractScrollArea)
            if page is win.normal_page:
                self.assertTrue(controls)                               # (미니는 스크롤이 없어져 컨트롤이 없을 수 있음, 이슈 #217)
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

    def test_beside_pos(self):
        area = (0, 0, 1920, 1040)
        # 기본 창이 화면 아래 가운데 (양옆 자리 없음) → 위, 가운데 맞춤
        self.assertEqual(beside_pos((456, 690, 1008, 350), 482, 600, area), (719, 82))
        # 넓은 화면: 오른쪽, 윗변 맞춤
        self.assertEqual(beside_pos((100, 600, 1008, 350), 482, 600, (0, 0, 2560, 1400)), (1116, 600))
        # 미니 창이 오른쪽 아래 구석 → 왼쪽
        self.assertEqual(beside_pos((1704, 824, 216, 216), 482, 600, area), (1214, 440))
        # 기본 창이 화면 위 가운데 → 아래
        self.assertEqual(beside_pos((456, 0, 1008, 350), 482, 600, area), (719, 358))
        # 어디에 둬도 겹치면 가장 덜 가리는 자리 (화면 밖으로는 안 나감)
        x, y = beside_pos((0, 200, 1920, 640), 482, 600, area)
        self.assertTrue(0 <= x <= 1920 - 482 and 0 <= y <= 1040 - 600)

    def test_popup_does_not_cover_window(self):
        win = self.window({})
        ax, ay, aw, ah = area_of(win)
        win.move(ax + (aw - win.width()) // 2, ay + ah - win.height())    # 화면 아래 가운데
        APP.processEvents()
        win.open_settings()
        APP.processEvents()
        s = win.settings_win
        main, pop = win.frameGeometry(), s.frameGeometry()
        if pop.height() + main.height() + 8 <= ah or pop.width() + main.width() + 8 <= aw:
            self.assertFalse(main.intersects(pop))
        s.move(s.x() - 30, s.y() + 10)                               # 사용자가 옮겨 두면
        moved = (s.x(), s.y())
        s.close()
        win.open_settings()
        APP.processEvents()
        self.assertEqual((s.x(), s.y()), moved)                     # 다시 열 때 그 자리
        s.close()

    def test_popups_inside_screen_from_corner(self):
        win = self.window({"mini": True})
        ax, ay, aw, ah = area_of(win)
        win.move(ax + aw - win.width(), ay + ah - win.height())        # 미니 창을 오른쪽 아래 구석에
        APP.processEvents()
        for opener, attr in ((win.open_shop, "shop_win"), (win.open_gacha, "gacha_win"), (win.open_notice, "notice_win"),
                             (win.open_arcade, "arcade_win"),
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
        """F3: 상단 아이콘 버튼마다 이름 말풍선. QToolTip 이 아니라 앱 말풍선(스킨 색·글꼴)으로 뜸.
        이슈 #28: 상점·뽑기·공지 버튼은 대메뉴 하나로 묶음 (판 안의 버튼 말풍선은 test_main_menu)"""
        win = self.window()
        want = {"menu": "메뉴", "settings": "설정", "minimize": "최소화", "close": "닫기"}
        self.assertEqual({k for k, *_ in BUTTONS}, set(want) | {"mail"})     # 우편함은 로그인했을 때만 (test_mail_button)
        self.assertEqual(win.topbar.buttons["mail"].toolTip(), "우편함")
        for key, name in want.items():
            btn = win.topbar.buttons[key]
            self.assertEqual(btn.toolTip(), name)
            tips._show(btn)
            self.assertTrue(tips._tip.isVisible())
            self.assertEqual(tips._tip.text(), name)
        self.assertEqual(tips._tip.styleSheet(), tip_stylesheet(*win.ctl.look_ids()))

    def test_money_icon_tips(self):
        """이슈 #6: 상단 재화 그림 말풍선은 무엇인지와 얻는 법, 숫자 말풍선은 단위로 줄이지 않은 전체 숫자"""
        win = self.window(coins=123_456_789)
        want = {"coin": "코인\n작물 수확 시 얻음", "gem": "보석\n마우스 클릭 시 확률로 얻음"}
        for kind, tip in want.items():
            m = win.topbar.money[kind]
            self.assertIsNotNone(m["pic"])
            self.assertEqual(m["pic"].toolTip(), tip)
            tips._show(m["pic"])
            self.assertEqual(tips._tip.text(), tip)
        self.assertEqual(win.topbar.money["coin"]["lbl"].toolTip(), "123,456,789 코인")

    def test_mini_icons_have_tips(self):
        """F3: 미니 화면의 아이콘(부스트 그림)도 말풍선이 있음"""
        win = self.window({"mini": True})
        self.assertTrue(win.ctl.buy("boost", BOOSTS[0]["id"]))
        win.game.start_level_boost(RETIRED_LEVEL_BOOSTS[0])
        win.tick()
        for kind in BOOST_ROWS:
            lbl = win.mini_page.boost[kind]["lbl"]
            self.assertTrue(lbl.isVisible(), kind)
            self.assertTrue(lbl.toolTip(), kind)

    def test_filter_only_on_tipped_widgets(self):
        """앱 전체 이벤트 필터 없이, set_tip 으로 말풍선을 단 위젯만 필터를 받음. 들어가면 뜨고 나가면 숨고 Qt 기본 말풍선은 막음."""
        tips.install(APP)
        with mock.patch.object(tips, "_show", wraps=tips._show) as shown:
            box = QWidget()
            lay = QVBoxLayout(box)
            plain, tipped, later = QLabel("a"), QLabel("b"), QLabel("c")
            for w in (plain, tipped, later):
                lay.addWidget(w)
            plain.setToolTip("set_tip 이 아님")
            set_tip(tipped, "말풍선")
            box.show()
            APP.processEvents()
            shown.reset_mock()
            APP.sendEvent(plain, QEvent(QEvent.Enter))
            APP.sendEvent(box, QEvent(QEvent.Enter))
            shown.assert_not_called()                                      # 앱 전체 필터가 없어서 set_tip 을 안 거친 위젯은 모름
            self.assertFalse(tips._tip is not None and tips._tip.isVisible())

            APP.sendEvent(tipped, QEvent(QEvent.Enter))
            self.assertTrue(tips._tip.isVisible())
            self.assertEqual(tips._tip.text(), "말풍선")
            self.assertIs(tips._current, tipped)
            for w, slow in ((tipped, False), (plain, True)):                # 느린 기본 말풍선은 set_tip 위젯에서만 막음
                APP.sendEvent(w, QHelpEvent(QEvent.ToolTip, QPoint(1, 1), w.mapToGlobal(QPoint(1, 1))))
                self.assertEqual(QToolTip.isVisible(), slow)
            QToolTip.hideText()
            set_tip(tipped, "새 글")                                         # 떠 있는 동안 글자가 바뀌면 같이 고침
            self.assertEqual(tips._tip.text(), "새 글")
            APP.sendEvent(tipped, QEvent(QEvent.Leave))
            self.assertFalse(tips._tip.isVisible())

            set_tip(later, "나중에")                                         # 창을 만든 뒤에 단 말풍선도 바로 뜸
            set_tip(later, "나중에 2")
            APP.sendEvent(later, QEvent(QEvent.Enter))
            self.assertTrue(tips._tip.isVisible())
            self.assertEqual(tips._tip.text(), "나중에 2")
            APP.sendEvent(tipped, QEvent(QEvent.Enter))                     # 다른 위젯으로 옮기면 그 말풍선으로
            self.assertIs(tips._current, tipped)
            APP.sendEvent(later, QEvent(QEvent.Leave))                      # 지난 위젯에서 나간 것은 지금 말풍선을 안 숨김
            self.assertTrue(tips._tip.isVisible())
            box.close()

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
        out = {"bg": bd.bg_on, "fx": bd.fx_on, "anim": bd.timer.isActive(), "strip": win.animals.timer.isActive()}
        for kind in BOOST_ROWS:
            mv = get_movie(kind)
            if mv is not None:
                out["movie_" + kind] = mv.state() == QMovie.Running
        return out

    def test_minimize_pauses_rendering_not_game(self):
        win = self.window({"bg_anim": True}, skin="study", animals={A0: 1}, animal_on=[A0])
        win.ctl.preview("effect", "rain")
        self.assertTrue(win.ctl.buy("boost", BOOSTS[0]["id"]))
        win.game.start_level_boost(RETIRED_LEVEL_BOOSTS[0])
        win.tick()
        APP.processEvents()
        before = self.running(win)
        expect = {"bg": ART.count("study", "normal") > 1, "fx": True, "anim": True, "strip": win.assets.available(A0)}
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


# ---------- 배경·효과를 타이머 하나로: 그림이 바뀐 때만 다시 그림 ----------
class AnimClockTest(Case):
    def start(self, win, jitter=()):
        """가짜 시계로 바꾸고 타이머를 처음부터 다시 맞춘 뒤, 타이머가 울리는 대신 tick 을 직접 부를 함수를 돌려줌.
        돌려준 함수 run(초)는 (창 전체 다시 그리기 횟수, 효과만 다시 그리기 횟수)를 돌려줌."""
        bd = win.backdrop
        now = [1000.0]
        bd.clock = lambda: now[0]
        bd.timer.stop()
        bd.bg_on = False
        bd.sync_timer()
        counts = {"win": 0, "fx": 0}
        patches = [mock.patch.object(win, "update", lambda *a: counts.__setitem__("win", counts["win"] + 1)),
                   mock.patch.object(bd.fx, "update", lambda *a: counts.__setitem__("fx", counts["fx"] + 1))]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

        def run(secs):
            counts["win"] = counts["fx"] = 0
            ms = bd.timer.interval()
            for i in range(round(secs * 1000 / ms)):
                now[0] += ms / 1000 + (jitter[i % len(jitter)] if jitter else 0)
                bd.tick()
            return counts["win"], counts["fx"]
        return run

    def need(self, *keys):
        for key in keys:
            if ART.count(*key) <= 1:
                self.skipTest(f"그림이 여러 장이 아님: {key}")

    def test_skin_and_rain_share_one_timer(self):
        """배경 4fps + 비 8fps: 타이머 하나(125ms), 초당 다시 그리기는 8번 (예전: 따로 돌아 12번). 배경은 초당 4장 그대로."""
        self.need(("study", "normal"), RAIN)
        win = self.window({"bg_anim": True}, skin="study")
        win.ctl.preview("effect", "rain")
        APP.processEvents()
        bd = win.backdrop
        self.assertTrue(bd.bg_on and bd.fx_on)
        self.assertEqual(bd.timer.interval(), 125)
        run = self.start(win, jitter=(0.006, -0.006, 0.004, -0.009))
        i0 = bd.bg_i
        whole, fx_only = run(4)
        self.assertEqual(bd.bg_i - i0, 16)                         # 4초에 16장 (초당 4장)
        self.assertEqual(whole, 16)                                # 배경이 넘어갈 때만 창 전체
        self.assertEqual(whole + fx_only, 32)                      # 다시 그리기는 초당 8번 = 더 빠른 쪽

    def test_fx_only_repaints_when_frame_changes(self):
        """효과만 움직일 때도 프레임 번호가 바뀐 때만 다시 그림 (울리는 때가 조금 흔들려도 초당 fps 번)"""
        self.need(RAIN)
        win = self.window({"bg_anim": False}, skin="study")
        win.ctl.preview("effect", "rain")
        APP.processEvents()
        bd = win.backdrop
        self.assertFalse(bd.bg_on)
        run = self.start(win, jitter=(0.01, -0.01, 0.0, 0.02, -0.02))
        whole, fx_only = run(2)
        self.assertEqual(whole, 0)
        self.assertEqual(fx_only, 16)

    def test_bg_only_keeps_speed(self):
        """배경만 움직이면 250ms 타이머, 조금 일찍 울려도 매번 한 장씩 넘김"""
        self.need(("study", "normal"))
        win = self.window({"bg_anim": True, "effect_pick": NO_FX}, skin="study")
        APP.processEvents()
        bd = win.backdrop
        self.assertFalse(bd.fx_on)
        self.assertEqual(bd.timer.interval(), 250)
        run = self.start(win, jitter=(-0.02, 0.02, -0.01))
        i0 = bd.bg_i
        whole, fx_only = run(3)
        self.assertEqual(bd.bg_i - i0, 12)
        self.assertEqual((whole, fx_only), (12, 0))

    def test_switch_off_and_skin_change(self):
        """배경 움직임을 끄면 효과만, 효과도 없으면 타이머가 멈춤. 스킨을 바꾸면 배경은 첫 장부터."""
        self.need(("study", "normal"), RAIN)
        win = self.window({"bg_anim": True, "effect_pick": NO_FX}, skin="study")
        win.ctl.set_effect_on("rain", True)
        APP.processEvents()
        bd = win.backdrop
        self.assertTrue(bd.bg_on and bd.fx_on)
        win.ctl.set_switch("bg_anim", False)
        APP.processEvents()
        self.assertFalse(bd.bg_on)
        self.assertTrue(bd.timer.isActive() and bd.fx_on)
        win.ctl.set_effect_on("rain", False)
        APP.processEvents()
        self.assertFalse(bd.timer.isActive() or bd.fx_on or bd.bg_on)
        win.ctl.set_switch("bg_anim", True)
        APP.processEvents()
        self.assertTrue(bd.timer.isActive() and bd.bg_on)
        bd.bg_i = 7
        win.ctl.preview("skin", next(k for k in ("spring", "summer", "autumn", "winter") if k != "study"))
        APP.processEvents()
        self.assertEqual(bd.bg_i, 0)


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
    POPUPS = {"설정": "settings_win"}
    SUB_POPUPS = {"상점": "shop_win", "뽑기": "gacha_win", "오락실": "arcade_win", "마이페이지": "mypage_win", "순위": "social_win",
                  "공지": "notice_win"}

    @staticmethod
    def texts(menu):
        return ["-" if a.isSeparator() else a.text() for a in menu.actions()]

    def check_menu(self, win, switch_text):
        menu = win.build_menu()
        # 레벨 표·작물 레벨 표는 뺌 (주인 결정: 레벨 표는 레벨 글자를, 작물 레벨 표는 카드 이름을 눌러 엶). 로그인 전: 권한·관리 없음
        self.assertEqual(self.texts(menu), ["메뉴", "항상 위에 표시", "설정", "-", switch_text, "최소화", "-", "종료"])
        self.assertIs(menu.parentWidget(), win)                      # 창의 스타일시트(스킨 색·글꼴)를 물려받음
        acts = {a.text(): a for a in menu.actions()}
        sub = {a.text(): a for a in acts["메뉴"].menu().actions()}
        for text, attr in list(self.POPUPS.items()) + list(self.SUB_POPUPS.items()):
            (acts[text] if text in acts else sub[text]).trigger()
            APP.processEvents()
            w = getattr(win, attr)
            self.assertIsNotNone(w, text)
            self.assertTrue(w.isVisible(), text)
            w.close()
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


class MarkdownIndentTest(WindowCase):
    """공지·패치노트 글 상자: 목록이 탭을 넣은 것처럼 왼쪽에 크게 밀리지 않음 (이슈 #78)"""

    def test_notice_lists_start_near_left(self):
        from ssalmeok.ui.widgets.common import MD_INDENT, MD_MARGIN
        from ssalmeok.ui.windows.info import NoticeWindow
        win = self.make_window()
        win.open_notice()
        APP.processEvents()
        nw = win.findChildren(NoticeWindow)[0]
        for box in (nw.notice, nw.note):
            doc = box.document()
            self.assertEqual(doc.indentWidth(), MD_INDENT)
            self.assertEqual(doc.documentMargin(), MD_MARGIN)
        nw.note.setMarkdown("- 하나\n  - 둘")
        lists = [b.textList() for b in (nw.note.document().firstBlock(), nw.note.document().lastBlock())]
        self.assertTrue(all(lists))
        self.assertLessEqual(lists[0].format().indent() * nw.note.document().indentWidth(), MD_INDENT)

    def test_update_and_admin_boxes_use_same_box(self):
        from ssalmeok.ui.widgets.common import MD_INDENT, text_box
        t = text_box(100, 50)
        self.assertTrue(t.isReadOnly())
        self.assertEqual((t.width(), t.height()), (100, 50))
        self.assertEqual(t.document().indentWidth(), MD_INDENT)


class SliderSnapTest(unittest.TestCase):
    """설정 슬라이더: 끄는 동안 방향키 한 칸 단위로 맞춰 50% 같은 값도 고를 수 있음 (이슈 #85)"""

    def test_drag_snaps_to_step(self):
        from ssalmeok.ui.widgets.rows import Slider
        sl = Slider(0, 100, 5)
        got = []
        sl.valueChanged.connect(got.append)
        sl.setSliderDown(True)
        for v in (49, 51, 52, 53, 98, 100):
            sl.setSliderPosition(v)
        sl.setSliderDown(False)
        self.assertEqual(got, [50, 55, 100])
        self.assertTrue(all(v % 5 == 0 for v in got))
        self.assertEqual(sl.value(), 100)


class TabRowsTest(unittest.TestCase):
    """탭 줄 나누기 (ui/widgets/popup.py tab_rows, 이슈 #90)"""

    def test_wraps_when_too_wide(self):
        from ssalmeok.ui.widgets.popup import tab_rows
        self.assertEqual(tab_rows([50, 50, 50], 200, 2), [[0, 1, 2]])
        self.assertEqual(tab_rows([80, 80, 80], 200, 2), [[0, 1], [2]])
        self.assertEqual(tab_rows([300, 50], 200, 2), [[0], [1]])          # 한 줄에 적어도 하나
        self.assertEqual(tab_rows([], 200, 2), [])
