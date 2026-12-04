"""매크로 의심 경고 화면 테스트 (offscreen): 기본 화면의 빨간 띠, 작물 카드 경고, 상단 🔒, 미니 화면의 작은 띠·칸 덧칠,
디버그 창의 '매크로 경고 보기'. 움직임 계산(view/macro.py)은 화면 없이 확인합니다.
실행:  uv run python -m unittest discover tests"""
import re
import unittest

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from test_window import APP, WindowCase
from test_farm import rich_farm

from ssalmeok.core.balance import macro as rule  # noqa: E402
from ssalmeok.ui.main_window import MainWindow  # noqa: E402
from ssalmeok.view import macro as look  # noqa: E402


class ViewMacroTest(unittest.TestCase):
    def test_band_timeline(self):
        start = look.band_frame(0.0)
        self.assertLess(start["y"] + start["h"], 0)                     # 처음에는 화면 밖 (위)
        top = look.band_frame(look.SLIDE_IN)
        self.assertEqual((top["y"], top["h"], top["font"]), (0, look.BAND_THICK, look.BAND_FONT_THICK))
        flashes = [look.band_frame(t)["flash"] for t in (0.26, 0.455, 0.715, 0.975)]
        self.assertEqual(flashes, [1.0, 0.0, 1.0, 0.0])                 # 두 번 번쩍
        end = look.band_frame(look.band_in_secs())
        self.assertEqual((end["y"], end["h"], end["font"], end["flash"], end["done"]),
                         (0, look.BAND_THIN, look.BAND_FONT_THIN, 0.0, True))
        self.assertLess(look.band_in_secs(), 1.5)                       # 1초쯤 뒤 얇은 띠
        mini = look.band_frame(look.band_in_secs(True), mini=True)
        self.assertEqual((mini["y"], mini["h"]), (0, look.MINI_BAND_H))  # 미니는 처음부터 얇은 띠
        self.assertEqual(look.band_out_y(0.0, 26), 0)
        self.assertLess(look.band_out_y(look.SLIDE_OUT, 26) + 26, 0)    # 다 올라가면 화면 밖

    def test_card_timeline(self):
        f = look.card_frame(0.0)
        self.assertEqual((f["tint"], f["pop"], f["sweat"]), (0.0, 0.0, 0.0))
        shakes = {look.card_frame(t / 100)["shake"] for t in range(26, 85)}
        self.assertTrue(min(shakes) < 0 < max(shakes))                  # 좌우로 흔들림
        late = [look.card_frame(2.0 + t / 10) for t in range(40)]
        self.assertTrue(all(x["settled"] and x["shake"] == 0 and x["tint"] == 1.0 and x["pop"] == 1.0 for x in late))
        self.assertEqual({x["sweat_dy"] for x in late} >= {0, 6}, True)  # 땀방울은 계속 떨어짐 (되풀이)
        self.assertTrue(any(x["sweat"] == 0 for x in late))

    def test_texts_show_no_numbers(self):
        """화면 글에는 기준 숫자를 쓰지 않음"""
        for text in (look.BAND_TEXT, look.MINI_BAND_TEXT, look.CARD_TEXT, look.SURPRISE, look.LOCK):
            self.assertIsNone(re.search(r"\d", text), text)
        for n in (rule.PRESS_CAP, rule.FAST_RATE, rule.SUSPECT_WINDOW, rule.SUSPECT_SECONDS, rule.CLEAR_SECONDS):
            self.assertNotIn(str(n), look.BAND_TEXT + look.MINI_BAND_TEXT + look.CARD_TEXT)


class MacroWindowTest(WindowCase):
    def make(self, mini=False, debug=False):
        farm = rich_farm()
        self.write_save(1000, {"auto_update": False, "mini": mini}, farm)
        win = MainWindow(debug=debug)
        win.updates.timer.stop()
        self.addCleanup(self.close_window, win)
        win.show()
        APP.processEvents()
        return win

    def suspect(self, win, on):
        win.game.pin_suspect(on)
        win.ctl.sync_suspect()
        APP.processEvents()

    def test_normal_band_cards_lock(self):
        win = self.make()
        self.assertTrue(win.band.isHidden())
        self.assertTrue(all(c.overlay.isHidden() for c in win.strip.cards))
        self.assertTrue(win.topbar.lock_lbl.isHidden())
        self.suspect(win, True)
        self.assertFalse(win.band.isHidden())
        self.assertEqual(win.band.state, "in")
        self.assertTrue(win.band.anim.state() == win.band.anim.State.Running)
        self.assertTrue(win.strip.fx.timer.isActive())                 # 흔들림·땀방울
        self.assertTrue(all(not c.overlay.isHidden() for c in win.strip.cards))
        self.assertFalse(win.topbar.lock_lbl.isHidden())
        win.band.anim.setCurrentTime(500)                             # 0.5초: 두꺼운 띠
        self.assertEqual((win.band.y(), win.band.frame["h"]), (0, look.BAND_THICK))
        win.band.anim.setCurrentTime(win.band.anim.duration())        # 애니메이션 끝 -> 얇은 띠로 붙어 있음
        APP.processEvents()
        self.assertEqual(win.band.state, "on")
        self.assertEqual((win.band.y(), win.band.frame["h"]), (0, look.BAND_THIN))
        self.assertEqual(win.band.width(), win.normal_page.width())
        self.assertEqual(win.width(), 1008)                            # 창 크기는 그대로 (겹쳐 그림)
        win.grab()                                                     # 그리기 오류 없음
        self.suspect(win, False)
        self.assertEqual(win.band.state, "out")                        # 위로 올라가며 사라짐
        win.band.anim.setCurrentTime(win.band.anim.duration())
        APP.processEvents()
        self.assertTrue(win.band.isHidden())
        self.assertTrue(all(c.overlay.isHidden() for c in win.strip.cards))
        self.assertTrue(win.topbar.lock_lbl.isHidden())
        self.assertFalse(win.strip.fx.timer.isActive())                # 의심이 아니면 타이머가 돌지 않음
        self.assertFalse(win.band.anim.state() == win.band.anim.State.Running)

    def test_no_timers_when_minimized(self):
        win = self.make()
        self.suspect(win, True)
        win.showMinimized()
        APP.processEvents()
        self.assertFalse(win.strip.fx.timer.isActive())
        win.showNormal()
        APP.processEvents()
        self.assertTrue(win.strip.fx.timer.isActive())

    def test_shake_keeps_strip_size(self):
        win = self.make()
        width = win.strip.inner.width()
        self.suspect(win, True)
        for t in (0.3, 0.45, 0.6, 0.7):
            win.strip.fx.seek(t)
            APP.processEvents()
            self.assertEqual(win.strip.inner.width(), width)
        win.strip.fx.seek(2.0)
        self.assertEqual(win.strip._shake, 0)                          # 흔들림이 끝나면 제자리

    def test_new_card_while_suspected(self):
        win = self.make()
        self.suspect(win, True)
        ids = win.strip.card_ids()
        win.strip.rebuild(win.game.farm["crops"][:1], win.ctl.harvest, win.open_crop_info)
        self.assertNotEqual(win.strip.card_ids(), ids)
        self.assertFalse(win.strip.cards[0].overlay.isHidden())

    def test_mini_compact_band(self):
        win = self.make(mini=True)
        self.assertTrue(win.mini)
        mp = win.mini_page
        self.suspect(win, True)
        self.assertFalse(mp.band.isHidden())
        self.assertEqual(mp.band.text, look.MINI_BAND_TEXT)
        self.assertTrue(all(c.suspect for c in mp._cells))
        self.assertTrue(win.band.isHidden() or win.normal_page.isHidden())     # 큰 띠는 보이지 않음
        self.assertFalse(win.strip.fx.timer.isActive())                # 기본 화면이 안 보이면 카드 타이머도 안 돎
        mp.band.anim.setCurrentTime(mp.band.anim.duration())
        APP.processEvents()
        self.assertEqual((mp.band.y(), mp.band.frame["h"]), (0, look.MINI_BAND_H))
        win.grab()
        win.set_mode(False)                                            # 의심 중에 기본 화면으로: 얇은 띠가 바로 있음
        APP.processEvents()
        self.assertFalse(win.band.isHidden())
        self.assertEqual(win.band.frame["h"], look.BAND_THIN)
        self.suspect(win, False)
        mp.band.anim.setCurrentTime(mp.band.anim.duration())
        self.assertTrue(mp.band.isHidden())
        self.assertFalse(any(c.suspect for c in mp._cells))

    def test_debug_button(self):
        win = self.make(debug=True)
        win.open_debug()
        dw = win.debug_win
        self.assertEqual(dw.game_tab.toggle_macro(), "매크로 경고를 켰어요 (한 번 더 누르면 꺼져요)")
        APP.processEvents()
        self.assertTrue(win.game.suspect)
        self.assertFalse(win.band.isHidden())
        self.assertIn("껐어요", dw.game_tab.toggle_macro())
        self.assertFalse(win.game.suspect)


if __name__ == "__main__":
    unittest.main()
