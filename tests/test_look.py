"""배경 그림 스킨에서 글자가 잘 보이게 하는 부분의 테스트 (화면 없이 offscreen, 저장은 임시 폴더).
- 테두리 글자(OutlineLabel): 배경 그림 스킨에서만 켜짐, 크기 힌트에 테두리 포함
- 설정 '작물 칸 투명도'(card_clear): 기본은 불투명, 배경 그림 스킨에서만 카드 바탕이 비침, 예전 스위치 이어 받기, 설정 창 일반 탭 슬라이더
- 진행 바: 같은 값이면 setValue 를 부르지 않고, 바꿀 때도 그 자리에서 다시 그리지 않음 (모아서 한 번에)
실행:  uv run python -m unittest discover tests"""
import unittest
from unittest import mock

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from test_window import APP, WindowCase
from test_farm import rich_farm

from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, QRectF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QFont, QWheelEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QLabel, QProgressBar  # noqa: E402

from ssalmeok.ui.controller import SWITCHES  # noqa: E402
from ssalmeok.ui.theme.style import OUTLINE_PX, build_stylesheet, card_rule, has_art, outline_px, skin_colors  # noqa: E402
from ssalmeok.ui.widgets import tips  # noqa: E402
from ssalmeok.ui.widgets.common import set_bar_value  # noqa: E402
from ssalmeok.ui.widgets.outline import OutlineLabel  # noqa: E402
from ssalmeok.ui.widgets.rows import Slider  # noqa: E402
from ssalmeok.view.cards import CLEAR_MAX, LEGACY_CLEAR, card_alpha, card_clear, clean_card_clear  # noqa: E402

ART_SKIN, SOLID_SKIN = "study", "green"
GROW = [{"id": "데이지", "level": 1, "stage": 1, "progress": 1.0},
        {"id": "쌀", "level": 1, "stage": 2, "progress": 2.0},
        {"id": "호두", "level": 1, "stage": 0, "progress": 0.5}]


def topbar_labels(win):
    tb = win.topbar
    out = [tb.total_lbl, tb.exp_lbl, tb.bonus_lbl, tb.lvl_lbl, tb.lvl_sub, tb.cps_lbl]
    out += [m["lbl"] for m in tb.money.values()] + [w["text"] for w in tb.bw.values()]
    return out


def mini_labels(win):
    mp = win.mini_page
    return [mp.total_lbl, mp.lvl_lbl, mp.clock_lbl, mp.up, mp.down]


class Case(WindowCase):
    def window(self, settings=None, **farm_items):
        f = rich_farm()
        f["skins"] = sorted(set(f["skins"]) | {ART_SKIN, SOLID_SKIN})
        f["crops"] = [dict(c) for c in GROW]
        f.update(farm_items)
        s = {"auto_update": False, "walk_normal": False, "walk_mini": False}
        s.update(settings or {})
        self.write_save(1000, s, f)
        win = self.make_window()
        win.show()
        APP.processEvents()
        return win

    def set_skin(self, win, sid):
        win.ctl.set_skin(sid)
        APP.processEvents()

    def tearDown(self):
        tips.hide_all()
        super().tearDown()


# ---------- 테두리 글자 ----------
class OutlineRuleTest(unittest.TestCase):
    def test_rule_by_skin(self):
        """배경 그림 스킨이면 두께 OUTLINE_PX, 단색 스킨이면 0을 꼭 적음 (안 적으면 스킨을 바꿔도 이전 두께가 남음)"""
        self.assertTrue(has_art(ART_SKIN, "normal"))
        self.assertFalse(has_art(SOLID_SKIN, "normal"))
        self.assertEqual(outline_px(ART_SKIN, "mini"), OUTLINE_PX)
        self.assertIn(f"qproperty-outlineWidth: {OUTLINE_PX};", build_stylesheet(ART_SKIN, "default"))
        self.assertIn("qproperty-outlineWidth: 0;", build_stylesheet(SOLID_SKIN, "default"))


class OutlineLabelTest(unittest.TestCase):
    def label(self, text, width, align=None, size=34):
        lb = OutlineLabel(text)
        f = QFont("Malgun Gothic")
        f.setPointSize(size)
        f.setBold(True)
        lb.setFont(f)
        if align is not None:
            lb.setAlignment(align)
        lb.outlineWidth = width
        lb.outlineColor = QColor("#123456")
        self.addCleanup(lb.deleteLater)
        return lb

    def test_off_is_plain_label(self):
        lb = self.label("12,345", 0)
        plain = QLabel("12,345")
        plain.setFont(lb.font())
        self.assertFalse(lb.outlined())
        self.assertEqual(lb.sizeHint(), plain.sizeHint())
        self.assertEqual(lb.outline_pad(), (0, 0))

    def test_size_hint_includes_stroke(self):
        """두꺼운 테두리면 크기 힌트가 테두리 여백만큼 커지고, 힌트 크기로 두면 테두리까지 창 안에 다 들어감"""
        for align in (None, Qt.AlignRight, Qt.AlignHCenter | Qt.AlignBottom, Qt.AlignCenter):
            for text in ("12,345", "초당 3회\n최고 12회", "Wjg"):
                for width in (OUTLINE_PX, 12):
                    lb = self.label(text, width, align)
                    off = self.label(text, 0, align)
                    px, py = lb.outline_pad()
                    hint = lb.sizeHint()
                    # QLabel 크기 + 테두리 여백 (글꼴에 따라 QLabel 이 글자 덩어리보다 작으면 덩어리 크기로 맞춘 뒤)
                    self.assertGreaterEqual(hint.width(), off.sizeHint().width() + 2 * px)
                    self.assertGreaterEqual(hint.height(), off.sizeHint().height() + 2 * py)
                    if width == 12:
                        self.assertGreater(px, 0)            # 6px 넘게 삐져나가는 테두리는 여백이 꼭 생김
                    lb.resize(hint)
                    path = lb.text_shape()[0]
                    half = width / 2
                    drawn = path.boundingRect().adjusted(-half, -half, half, half).translated(lb.text_origin())
                    self.assertTrue(QRectF(lb.rect()).contains(drawn), (text, align, width, drawn, hint))

    def test_repaints_only_on_change(self):
        """두께·색을 같은 값으로 다시 넣으면 다시 그리지 않음"""
        lb = self.label("Lv. 7", OUTLINE_PX)
        with mock.patch.object(lb, "update") as upd:
            lb.outlineWidth = OUTLINE_PX
            lb.outlineColor = QColor("#123456")
            upd.assert_not_called()
            lb.outlineColor = QColor("#654321")
            upd.assert_called_once()


class OutlineWindowTest(Case):
    def test_topbar_on_for_art_skin_off_for_solid(self):
        win = self.window(skin=ART_SKIN)
        panel = QColor(skin_colors(ART_SKIN)["PANEL"])
        for lb in topbar_labels(win):
            self.assertIsInstance(lb, OutlineLabel)
            self.assertEqual(lb.outlineWidth, OUTLINE_PX, lb.objectName())
            self.assertEqual(lb.outlineColor, panel)
        self.set_skin(win, SOLID_SKIN)
        for lb in topbar_labels(win):
            self.assertEqual(lb.outlineWidth, 0, lb.objectName())
        self.set_skin(win, ART_SKIN)
        self.assertEqual(win.topbar.total_lbl.outlineWidth, OUTLINE_PX)

    def test_preview_changes_outline(self):
        """상점 미리보기로 스킨을 바꿔도 테두리가 따라감"""
        win = self.window(skin=SOLID_SKIN)
        self.assertEqual(win.topbar.total_lbl.outlineWidth, 0)
        win.ctl.pv["skin"] = ART_SKIN
        win.ctl.changed.emit(frozenset({"cosmetics"}))
        APP.processEvents()
        self.assertEqual(win.topbar.total_lbl.outlineWidth, OUTLINE_PX)
        win.ctl.end_preview()
        APP.processEvents()
        self.assertEqual(win.topbar.total_lbl.outlineWidth, 0)

    def test_mini_labels(self):
        win = self.window({"mini": True}, skin=ART_SKIN)
        win.mini_page.update_clock()
        for lb in mini_labels(win):
            self.assertIsInstance(lb, OutlineLabel)
            self.assertEqual(lb.outlineWidth, OUTLINE_PX)
        self.assertTrue(win.mini_page.clock_lbl.outlined())
        self.set_skin(win, SOLID_SKIN)
        for lb in mini_labels(win):
            self.assertEqual(lb.outlineWidth, 0)

    def test_window_width_kept(self):
        win = self.window(skin=ART_SKIN)
        from ssalmeok.ui.theme.consts import NORMAL_W
        self.assertEqual(win.width(), NORMAL_W)
        win.grab()                                         # 테두리 글자를 실제로 그려 봄 (오류 없이)


# ---------- 작물 칸 반투명 ----------
def card_pixel(win, card):
    """카드 안 빈 곳(오른쪽 위 모서리 근처)의 색"""
    img = win.grab().toImage()
    p = card.mapTo(win, QPoint(card.width() - 6, 5))
    return QColor(img.pixel(p.x(), p.y()))


class CardClearRuleTest(unittest.TestCase):
    """설정 값 읽기·정리 (view/cards.py)와 카드 줄 규칙 (style.card_rule)"""

    def test_clean(self):
        for v, want in [(0, 0), (40, 40), (37.6, 38), (-5, 0), (150, 100), ("50", 0), (None, 0), (True, 0),
                        (float("nan"), 0)]:
            self.assertEqual(clean_card_clear(v), want, v)

    def test_read_setting(self):
        self.assertEqual(card_clear({}), 0)                                  # 기본은 불투명
        self.assertEqual(card_clear({"card_clear": 60}), 60)
        self.assertEqual(card_clear({"card_clear": 999}), CLEAR_MAX)
        self.assertEqual(card_clear({"card_translucent": True}), LEGACY_CLEAR)   # 예전 스위치를 켜 둔 설정
        self.assertEqual(card_clear({"card_translucent": False}), 0)
        self.assertEqual(card_clear({"card_translucent": True, "card_clear": 0}), 0)   # 새 값이 이김

    def test_alpha(self):
        self.assertEqual(card_alpha(0), 255)
        self.assertEqual(card_alpha(100), 0)
        self.assertEqual(card_alpha(LEGACY_CLEAR), 191)                      # 예전 반투명(190)과 거의 같음

    def test_rule_only_for_art_skins(self):
        q = QColor(skin_colors(ART_SKIN)["PANEL"])
        self.assertEqual(card_rule(ART_SKIN, 40),
                         f"QFrame#card {{ background: rgba({q.red()}, {q.green()}, {q.blue()}, {card_alpha(40)}); }}")
        self.assertEqual(card_rule(ART_SKIN, 0), "")
        self.assertEqual(card_rule(SOLID_SKIN, 40), "")
        self.assertNotIn("glass", build_stylesheet(ART_SKIN, "default"))


def slider_row(sw, name="작물 칸 투명도 (기본 화면)"):
    """설정 창에서 그 이름 줄의 슬라이더 (보이는 것)"""
    names = [lb for lb in sw.findChildren(QLabel) if lb.text() == name and lb.isVisible()]
    if not names:
        return None
    row = names[0].parentWidget().parentWidget()      # 글(mid) -> 카드 줄
    sliders = row.findChildren(Slider)
    return sliders[0] if sliders else None


class CardClearTest(Case):
    def test_default_opaque(self):
        self.assertNotIn("card_translucent", SWITCHES)
        win = self.window(skin=ART_SKIN)
        self.assertEqual(win.ctl.card_clear(), 0)
        self.assertTrue(win.strip.cards)
        self.assertEqual(win.strip.inner.styleSheet(), "")
        panel = QColor(skin_colors(ART_SKIN)["PANEL"])
        self.assertEqual(card_pixel(win, win.strip.cards[1]).rgb(), panel.rgb())

    def test_set_on_art_skin_shows_background(self):
        win = self.window(skin=ART_SKIN)
        card = win.strip.cards[1]
        panel = QColor(skin_colors(ART_SKIN)["PANEL"])
        win.ctl.set_card_clear(30)
        APP.processEvents()
        light = card_pixel(win, card)
        self.assertNotEqual(light.rgb(), panel.rgb())                  # 배경 그림이 비침
        self.assertEqual(self.read_save()["settings"]["card_clear"], 30)   # 저장됨
        win.ctl.set_card_clear(90)
        APP.processEvents()
        strong = card_pixel(win, card)
        # 더 투명하면 PANEL 과 더 멀어짐
        dist = lambda c: abs(c.red() - panel.red()) + abs(c.green() - panel.green()) + abs(c.blue() - panel.blue())
        self.assertGreater(dist(strong), dist(light))
        win.ctl.set_card_clear(0)
        APP.processEvents()
        self.assertEqual(card_pixel(win, card).rgb(), panel.rgb())

    def test_border_kept(self):
        """카드 줄에 따로 입힌 규칙은 바탕만 바꾸고 창 스타일시트의 테두리는 그대로"""
        win = self.window({"card_clear": 100}, skin=ART_SKIN)
        card = win.strip.cards[1]
        img = win.grab().toImage()
        p = card.mapTo(win, QPoint(card.width() // 2, 0))
        self.assertEqual(QColor(img.pixel(p.x(), p.y())).rgb(), QColor(skin_colors(ART_SKIN)["LINE"]).rgb())

    def test_legacy_switch_carried_over(self):
        """예전 '작물 칸 반투명'을 켜 둔 설정은 25%로 이어 받고, 새 값을 저장하면 예전 키는 지움"""
        win = self.window({"card_translucent": True}, skin=ART_SKIN)
        self.assertEqual(win.ctl.card_clear(), LEGACY_CLEAR)
        self.assertNotEqual(card_pixel(win, win.strip.cards[1]).rgb(), QColor(skin_colors(ART_SKIN)["PANEL"]).rgb())
        win.ctl.set_card_clear(LEGACY_CLEAR)                 # 같은 값이어도 새 키로 옮겨 적음
        saved = self.read_save()["settings"]
        self.assertEqual(saved["card_clear"], LEGACY_CLEAR)
        self.assertNotIn("card_translucent", saved)

    def test_solid_skin_unchanged(self):
        win = self.window({"card_clear": 60}, skin=SOLID_SKIN)
        card = win.strip.cards[1]
        panel = QColor(skin_colors(SOLID_SKIN)["PANEL"])
        self.assertEqual(card_pixel(win, card).rgb(), panel.rgb())      # 단색 스킨이라 그대로 불투명
        self.set_skin(win, ART_SKIN)                                    # 배경 그림 스킨으로 바꾸면 바로 비침
        self.assertNotEqual(card_pixel(win, card).rgb(), QColor(skin_colors(ART_SKIN)["PANEL"]).rgb())
        self.set_skin(win, SOLID_SKIN)
        self.assertEqual(card_pixel(win, card).rgb(), panel.rgb())

    def test_new_cards_follow_setting(self):
        """작물이 늘어 카드를 다시 만들어도 투명도가 그대로"""
        win = self.window({"card_clear": 60}, skin=ART_SKIN)
        crops = win.game.farm["crops"]
        crops.append({"id": "밤", "level": 1, "stage": 0, "progress": 0.0})
        win.strip.rebuild(crops, win.ctl.harvest, win.open_crop_info)
        APP.processEvents()
        self.assertEqual(len(win.strip.cards), 4)
        panel = QColor(skin_colors(ART_SKIN)["PANEL"]).rgb()
        win.strip.horizontalScrollBar().setValue(0)
        APP.processEvents()
        for c in win.strip.cards[:4]:
            self.assertNotEqual(card_pixel(win, c).rgb(), panel)

    def test_settings_slider_in_general_tab(self):
        """설정 창 일반 탭에 슬라이더가 있고(배경 탭의 예전 스위치는 없음), 끄는 동안은 미리 보기만, 놓으면 저장"""
        win = self.window(skin=ART_SKIN)
        win.open_settings()
        sw = win.settings_win
        sw.select_tab(2)                                   # 배경: 예전 스위치 없음
        APP.processEvents()
        self.assertFalse([lb for lb in sw.findChildren(QLabel) if lb.text() == "작물 칸 반투명 (기본 화면)"
                          and lb.isVisible()])
        sw.select_tab(0)                                   # 일반
        APP.processEvents()
        sl = slider_row(sw)
        self.assertIsNotNone(sl)
        self.assertEqual((sl.value(), sl.maximum()), (0, CLEAR_MAX))
        card = win.strip.cards[1]
        panel = QColor(skin_colors(ART_SKIN)["PANEL"]).rgb()
        sl.setSliderDown(True)                             # 끄는 중
        sl.setValue(70)
        APP.processEvents()
        self.assertNotEqual(card_pixel(win, card).rgb(), panel)          # 바로 미리 보임
        self.assertEqual(win.ctl.card_clear(), 0)                       # 아직 저장 안 함
        self.assertNotIn("card_clear", self.read_save()["settings"])
        sl.setSliderDown(False)                            # 놓음 -> sliderReleased
        APP.processEvents()
        self.assertEqual(win.ctl.card_clear(), 70)
        self.assertEqual(self.read_save()["settings"]["card_clear"], 70)
        self.assertNotEqual(card_pixel(win, card).rgb(), panel)
        sl = slider_row(sw)                                # 다시 만든 설정 창의 슬라이더도 그 값
        self.assertEqual(sl.value(), 70)
        sl.setValue(0)                                     # 끌지 않고 바꿈(방향키·누르기): 바로 저장
        APP.processEvents()
        self.assertEqual(win.ctl.card_clear(), 0)
        self.assertEqual(card_pixel(win, card).rgb(), panel)

    def test_drag_cancelled_when_hidden(self):
        """끄는 도중에 설정 창이 닫히면 미리 보던 것을 되돌림 (저장한 값으로)"""
        win = self.window(skin=ART_SKIN)
        win.open_settings()
        sw = win.settings_win
        sw.select_tab(0)
        APP.processEvents()
        sl = slider_row(sw)
        sl.setSliderDown(True)
        sl.setValue(80)
        APP.processEvents()
        self.assertNotEqual(win.strip.inner.styleSheet(), "")
        sw.hide()
        APP.processEvents()
        self.assertEqual(win.strip.inner.styleSheet(), "")
        self.assertEqual(win.ctl.card_clear(), 0)

    def test_wheel_ignored(self):
        """목록을 휠로 굴리다가 슬라이더 위를 지나도 값이 바뀌지 않음"""
        win = self.window(skin=ART_SKIN)
        win.open_settings()
        sw = win.settings_win
        sw.select_tab(0)
        APP.processEvents()
        sl = slider_row(sw)
        pos = QPoint(sl.width() // 2, sl.height() // 2)
        ev = QWheelEvent(QPointF(pos), QPointF(sl.mapToGlobal(pos)), QPoint(0, 0), QPoint(0, -120),
                         Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
        APP.sendEvent(sl, ev)
        APP.processEvents()
        self.assertEqual(sl.value(), 0)
        self.assertEqual(win.ctl.card_clear(), 0)

    def test_mini_cells_unaffected(self):
        """미니 화면 작물 칸은 이 설정과 상관없이 그대로"""
        win = self.window({"mini": True, "card_clear": 80}, skin=ART_SKIN)
        panel = skin_colors(ART_SKIN)["PANEL"]
        for cell in win.mini_page._cells:
            self.assertEqual(cell.colors[0], panel)


# ---------- 진행 바: 모아서 다시 그리기 ----------
class PaintCounter(QObject):
    def __init__(self):
        super().__init__()
        self.n = 0

    def eventFilter(self, obj, e):
        if e.type() == QEvent.Paint:
            self.n += 1
        return False


class BarBatchTest(Case):
    def test_set_bar_value_defers_paint(self):
        """값이 같으면 아무것도 안 하고, 바뀌면 그 자리에서 그리지 않고 다음 그리기 때 그림"""
        win = self.window()
        bar = win.strip.cards[0].bar
        APP.processEvents()
        counter = PaintCounter()
        bar.installEventFilter(counter)
        self.addCleanup(bar.removeEventFilter, counter)
        self.assertFalse(set_bar_value(bar, bar.value()))
        new = 50 if bar.value() != 50 else 60
        self.assertTrue(set_bar_value(bar, new))
        self.assertEqual(bar.value(), new)
        self.assertEqual(counter.n, 0)                     # QProgressBar.setValue 만 쓰면 여기서 바로 그려짐
        self.assertTrue(bar.updatesEnabled())
        APP.processEvents()
        self.assertGreater(counter.n, 0)

    def test_plain_setvalue_paints_immediately(self):
        """(비교) 그냥 setValue 는 그 자리에서 다시 그림: 모으는 이유"""
        win = self.window()
        bar = win.strip.cards[0].bar
        APP.processEvents()
        counter = PaintCounter()
        bar.installEventFilter(counter)
        self.addCleanup(bar.removeEventFilter, counter)
        bar.setValue(90 if bar.value() != 90 else 10)
        self.assertGreater(counter.n, 0)

    def test_card_setvalue_not_called_when_unchanged(self):
        win = self.window()
        card = win.strip.cards[0]
        st = dict(win.game.farm["crops"][0])
        card.update_card(st, 10)
        with mock.patch.object(QProgressBar, "setValue") as sv:
            card.update_card(st, 10)
            card.update_card(dict(st), 10)
            sv.assert_not_called()
            card._last.pop("bar")                          # 기억이 없어도 바 값이 같으면 부르지 않음
            card.update_card(st, 10)
            sv.assert_not_called()

    def test_topbar_bar_not_set_when_unchanged(self):
        win = self.window()
        tb = win.topbar
        tb.update_top(win.game)
        with mock.patch.object(QProgressBar, "setValue") as sv:
            tb.update_top(win.game)
            sv.assert_not_called()

    def test_refresh_paints_cards_once(self):
        """카드 줄 전체를 고쳐도 진행 바는 그 자리에서 그려지지 않고, 다음 그리기에서 한 번씩만"""
        win = self.window()
        bars = [c.bar for c in win.strip.cards if c._mode == "grow"]
        self.assertGreaterEqual(len(bars), 2)
        APP.processEvents()
        counters = []
        for b in bars:
            pc = PaintCounter()
            b.installEventFilter(pc)
            self.addCleanup(b.removeEventFilter, pc)
            counters.append(pc)
        for st in win.game.farm["crops"]:
            st["progress"] += 3.0
        win.strip.refresh(win.game.farm["crops"], win.game.harvest_coins)
        self.assertEqual([pc.n for pc in counters], [0] * len(bars))
        APP.processEvents()
        self.assertTrue(all(pc.n == 1 for pc in counters), [pc.n for pc in counters])


if __name__ == "__main__":
    unittest.main()
