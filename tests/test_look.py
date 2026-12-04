"""배경 그림 스킨에서 글자가 잘 보이게 하는 부분의 테스트 (화면 없이 offscreen, 저장은 임시 폴더).
- 테두리 글자(OutlineLabel): 배경 그림 스킨에서만 켜짐, 크기 힌트에 테두리 포함
- 설정 '작물 칸 반투명'(card_translucent): 기본은 꺼짐, 켜면 배경 그림 스킨에서만 카드 바탕이 비침, 설정 창 스위치
- 진행 바: 같은 값이면 setValue 를 부르지 않고, 바꿀 때도 그 자리에서 다시 그리지 않음 (모아서 한 번에)
실행:  uv run python -m unittest discover tests"""
import unittest
from unittest import mock

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from test_window import APP, WindowCase
from test_farm import rich_farm

from PySide6.QtCore import QEvent, QObject, QPoint, QRectF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QFont  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QLabel, QProgressBar  # noqa: E402

from ssalmeok.ui.controller import SWITCHES  # noqa: E402
from ssalmeok.ui.theme.style import GLASS_ALPHA, OUTLINE_PX, build_stylesheet, has_art, outline_px, skin_colors  # noqa: E402
from ssalmeok.ui.widgets import tips  # noqa: E402
from ssalmeok.ui.widgets.common import set_bar_value  # noqa: E402
from ssalmeok.ui.widgets.outline import OutlineLabel  # noqa: E402
from ssalmeok.ui.widgets.rows import Switch  # noqa: E402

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


class GlassTest(Case):
    def test_default_off(self):
        self.assertIs(SWITCHES["card_translucent"], False)
        win = self.window(skin=ART_SKIN)
        self.assertFalse(win.ctl.switch("card_translucent"))
        self.assertTrue(win.strip.cards)
        for c in win.strip.cards:
            self.assertFalse(c.property("glass"))
        panel = QColor(skin_colors(ART_SKIN)["PANEL"])
        self.assertEqual(card_pixel(win, win.strip.cards[1]).rgb(), panel.rgb())

    def test_rule_only_for_art_skins(self):
        q = QColor(skin_colors(ART_SKIN)["PANEL"])
        self.assertIn(f'QFrame#card[glass="true"] {{ background: rgba({q.red()}, {q.green()}, {q.blue()}, {GLASS_ALPHA}); }}',
                      build_stylesheet(ART_SKIN, "default"))
        self.assertNotIn('QFrame#card[glass="true"]', build_stylesheet(SOLID_SKIN, "default"))

    def test_switch_on_art_skin_shows_background(self):
        win = self.window(skin=ART_SKIN)
        card = win.strip.cards[1]
        panel = QColor(skin_colors(ART_SKIN)["PANEL"])
        win.ctl.set_switch("card_translucent", True)
        APP.processEvents()
        self.assertTrue(all(c.property("glass") for c in win.strip.cards))
        self.assertNotEqual(card_pixel(win, card).rgb(), panel.rgb())      # 배경 그림이 비침
        self.assertTrue(self.read_save()["settings"]["card_translucent"])  # 저장됨
        win.ctl.set_switch("card_translucent", False)
        APP.processEvents()
        self.assertFalse(card.property("glass"))
        self.assertEqual(card_pixel(win, card).rgb(), panel.rgb())

    def test_solid_skin_unchanged(self):
        win = self.window({"card_translucent": True}, skin=SOLID_SKIN)
        card = win.strip.cards[1]
        self.assertTrue(card.property("glass"))                         # 표시는 붙지만
        panel = QColor(skin_colors(SOLID_SKIN)["PANEL"])
        self.assertEqual(card_pixel(win, card).rgb(), panel.rgb())      # 단색 스킨이라 그대로 불투명
        self.set_skin(win, ART_SKIN)                                    # 배경 그림 스킨으로 바꾸면 바로 비침
        self.assertNotEqual(card_pixel(win, card).rgb(), QColor(skin_colors(ART_SKIN)["PANEL"]).rgb())

    def test_new_cards_follow_setting(self):
        """작물이 늘어 카드를 다시 만들어도 반투명 표시가 그대로"""
        win = self.window({"card_translucent": True}, skin=ART_SKIN)
        crops = win.game.farm["crops"]
        crops.append({"id": "밤", "level": 1, "stage": 0, "progress": 0.0})
        win.strip.rebuild(crops, win.ctl.harvest, win.open_crop_info)
        self.assertEqual(len(win.strip.cards), 4)
        self.assertTrue(all(c.property("glass") for c in win.strip.cards))

    def test_settings_window_switch(self):
        """설정 창 배경 탭에 스위치가 있고, 누르면 기본 화면 카드가 바로 바뀜"""
        win = self.window(skin=ART_SKIN)
        win.open_settings()
        sw = win.settings_win
        sw.select_tab(2)                                   # 배경
        APP.processEvents()
        names = [lb for lb in sw.findChildren(QLabel) if lb.text() == "작물 칸 반투명 (기본 화면)" and lb.isVisible()]
        self.assertEqual(len(names), 1)
        card = names[0].parentWidget().parentWidget()      # 글(mid) -> 카드 줄
        switches = card.findChildren(Switch)
        self.assertEqual(len(switches), 1)
        self.assertFalse(switches[0].on)
        QTest.mouseClick(switches[0], Qt.LeftButton)
        APP.processEvents()
        self.assertTrue(win.ctl.switch("card_translucent"))
        self.assertTrue(all(c.property("glass") for c in win.strip.cards))
        # 다시 만든 설정 창의 스위치도 켜짐으로 보임
        names = [lb for lb in sw.findChildren(QLabel) if lb.text() == "작물 칸 반투명 (기본 화면)" and lb.isVisible()]
        self.assertTrue(names[0].parentWidget().parentWidget().findChildren(Switch)[0].on)

    def test_mini_cells_unaffected(self):
        """미니 화면 작물 칸은 이 설정과 상관없이 그대로"""
        win = self.window({"mini": True, "card_translucent": True}, skin=ART_SKIN)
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
