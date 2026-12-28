"""오락실 소리를 창에 붙인 모습 (offscreen, 가짜 재생기): 맵 소리 버튼 <-> 설정, 화면마다 배경음악, 멈춤·숨김, 닫으면 장치를 닫음,
게임 화면의 효과음. 진짜 소리는 내지 않습니다 (offscreen 은 원래 NullPlayer, 여기서는 FakePlayer 로 바꿔 끼움)."""
import unittest
from unittest import mock

from kept_word_rain import keep
from test_arcade_sound import FakePlayer
import test_arcade_ui as AU
from test_arcade_ui import ArcadeUICase, texts
from test_window import APP

import random  # noqa: E402

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QLabel  # noqa: E402

from ssalmeok.core.arcade.whack import combo_mult  # noqa: E402

from ssalmeok.ui import sound as S  # noqa: E402
from ssalmeok.ui.theme.consts import SETTINGS_TABS  # noqa: E402
from ssalmeok.ui.widgets.rows import Switch  # noqa: E402
from ssalmeok.view import sound as V  # noqa: E402


def setUpModule():
    keep(unittest.addModuleCleanup)     # 예시 게임 단어 소나기는 오락실에서 뺐으므로 시험에서만 되돌림


SOUND_TAB = SETTINGS_TABS.index("소리")


def calls(p, kind):
    return [c[1] for c in p.calls if c[0] == kind]


class SoundCase(ArcadeUICase):
    def setUp(self):
        super().setUp()
        self.player = FakePlayer()
        p = mock.patch.object(S, "make_player", lambda *a: self.player)
        p.start()
        self.addCleanup(p.stop)

    def arcade(self, on=True):
        win = self.window()
        win.ctl.settings[V.KEY] = on
        return win, self.open(win)


class ButtonTest(SoundCase):
    def test_map_button_and_settings_follow_one_setting(self):
        win, aw = self.arcade(on=False)
        self.assertFalse(aw.map.sound_on)
        self.assertFalse(aw.map.sound_btn.dimmed)
        aw.map.sound_btn.click()
        APP.processEvents()
        self.assertIs(win.ctl.settings[V.KEY], True)
        self.assertTrue(aw.map.sound_on)
        self.assertIn("bgm_map", calls(self.player, "loop"))
        win.open_settings(SOUND_TAB)                            # 설정 창 소리 탭의 음소거는 뒤집은 값
        APP.processEvents()
        sw = self.switch_of(win.settings_win, V.MUTE_NAME)
        self.assertFalse(sw.on)
        sw.cb(True)                                             # 음소거 켬 = 소리 끔
        APP.processEvents()
        self.assertIs(win.ctl.settings[V.KEY], False)
        self.assertFalse(aw.map.sound_on)
        self.assertEqual(self.player.calls[-2:], [("stop", "bgm_map"), ("close",)])
        self.assertTrue(self.switch_of(win.settings_win, V.MUTE_NAME).on)

    def test_volume_sliders(self):
        win, aw = self.arcade()
        win.open_settings(SOUND_TAB)
        APP.processEvents()
        sw = win.settings_win
        sfx, music = sw.volume_sliders[V.SFX_VOL_KEY], sw.volume_sliders[V.MUSIC_VOL_KEY]
        self.assertEqual((sfx.value(), music.value()), (V.VOL_DEFAULT, V.VOL_DEFAULT))
        self.assertTrue(sfx.isEnabled())
        aw.hide()                                               # 오락실 창이 숨어 있어도 효과음 크기는 한 번 들려 줌
        APP.processEvents()
        sfx.setValue(40)                                        # 방향키·누름처럼 끌지 않고 바꿈 -> 바로 저장
        APP.processEvents()
        self.assertEqual(win.ctl.settings[V.SFX_VOL_KEY], 40)
        self.assertIn(("sfx_volume", V.gain_of(40)), self.player.calls)
        self.assertEqual(calls(self.player, "play")[-1], "ui_start")
        aw.show()
        APP.processEvents()
        sw.volume_sliders[V.MUSIC_VOL_KEY].setValue(70)
        APP.processEvents()
        self.assertEqual(win.ctl.settings[V.MUSIC_VOL_KEY], 70)
        self.assertEqual(self.player.calls[-1], ("volume", "bgm_map", V.MUSIC["bgm_map"] * V.gain_of(70)))

    def test_sound_tab_listed(self):
        self.assertIn("소리", SETTINGS_TABS)
        self.assertEqual(SETTINGS_TABS[-1], "기록")

    @staticmethod
    def switch_of(w, title):
        lb = next(lb for lb in w.findChildren(QLabel) if lb.text() == title)
        p = lb.parentWidget()
        while not p.findChildren(Switch):
            p = p.parentWidget()
        (sw,) = p.findChildren(Switch)
        return sw

    def test_per_computer_setting(self):
        from ssalmeok.storage import save as store
        for key in (V.KEY,) + V.VOLUME_KEYS:
            self.assertIn(key, store.NOT_EXPORTED)
            self.assertIn(key, store.KEEP_ON_IMPORT)


class NoDeviceTest(ArcadeUICase):
    """offscreen 그대로(NullPlayer): 맵 버튼은 흐리고, 설정 스위치는 막히고 까닭을 보임"""
    def test_unavailable(self):
        win = self.window()
        aw = self.open(win)
        self.assertTrue(aw.map.sound_btn.dimmed)
        aw.toggle_sound()
        self.assertNotIn(V.KEY, win.ctl.settings)
        win.open_settings(SOUND_TAB)
        APP.processEvents()
        self.assertIn(V.SWITCH_NO, texts(win.settings_win))
        self.assertFalse(win.settings_win.volume_sliders[V.SFX_VOL_KEY].isEnabled())


class FlowTest(SoundCase):
    def test_music_follows_pages(self):
        win, aw = self.arcade()
        self.assertEqual(calls(self.player, "loop"), ["bgm_map"])
        view = self.play(aw)
        self.assertEqual(calls(self.player, "loop"), ["bgm_map", "bgm_word_rain"])
        self.assertIn("ui_start", calls(self.player, "play"))
        self.assertIn("wr_ok", calls(self.player, "open"))     # 판을 시작할 때 미리 염
        view.pause()
        self.assertIn("pause", calls(self.player, "play"))
        self.assertEqual(calls(self.player, "pause"), ["bgm_word_rain"])
        view.resume()
        self.assertEqual(calls(self.player, "resume"), ["bgm_word_rain"])
        view.model.hp = 0
        view.model.over = True
        view.advance(0.01)                                       # 판이 끝남 -> 결과 화면
        APP.processEvents()
        self.assertIn("over", calls(self.player, "play"))
        self.assertEqual(aw.page_name(), "result")
        self.assertEqual(calls(self.player, "stop")[-1], "bgm_word_rain")
        aw.show_list()
        self.assertEqual(calls(self.player, "loop")[-1], "bgm_map")
        aw.close()
        APP.processEvents()
        self.assertEqual(self.player.calls[-1], ("close",))
        win.open_arcade()                                        # 다시 열면 맵 곡부터
        APP.processEvents()
        self.assertEqual(calls(self.player, "loop")[-1], "bgm_map")

    def test_hidden_window_pauses_music(self):
        _, aw = self.arcade()
        aw.hide()
        APP.processEvents()
        self.assertEqual(calls(self.player, "pause"), ["bgm_map"])
        aw.show()
        APP.processEvents()
        self.assertEqual(calls(self.player, "resume"), ["bgm_map"])

    def test_leaving_a_paused_game_releases_hold(self):
        """멈춘 판을 [나가기]로 그만두면 맵 곡이 멈춘 채 남지 않음"""
        _, aw = self.arcade()
        view = self.play(aw)
        view.pause()
        aw.show_list()
        self.assertEqual(aw.sound.holds, set())
        self.assertEqual(calls(self.player, "loop")[-1], "bgm_map")

    def test_word_sounds(self):
        _, aw = self.arcade()
        view = self.play(aw, words=["abc"])
        word = view.model.drops[0].word if view.model.drops else None
        if word is None:
            self.run_until(view, lambda: bool(view.model.drops))
            word = view.model.drops[0].word
        view.edit.setText("zzz")
        view.submit()
        self.assertIn("wr_miss", calls(self.player, "play"))
        view.edit.setText(word)
        view.submit()
        self.assertIn("wr_ok", calls(self.player, "play"))

    def test_whack_sounds(self):
        _, aw = self.arcade()
        aw.play("whack", rng=random.Random(1))
        APP.processEvents()
        view = aw.view
        view.model.targets.clear()
        n = 1
        while combo_mult(n) == 1:                                # 다음 잡기에서 점수 배수가 오르는 콤보까지
            n += 1
        view.model.combo = n - 1
        AU.WhackTest.put(view, 4)
        QTest.mouseClick(view.field, Qt.LeftButton, pos=view.field.hole_center(4))
        AU.WhackTest.put(view, 0, "chick")
        QTest.mouseClick(view.field, Qt.LeftButton, pos=view.field.hole_center(0))
        played = calls(self.player, "play")
        for sid in ("wh_hit", "wh_combo", "wh_chick"):
            self.assertIn(sid, played)

    def test_map_pick_sound(self):
        _, aw = self.arcade()
        aw.map.pick(0)
        APP.processEvents()
        self.assertIn("ui_pick", calls(self.player, "play"))

    def test_off_makes_no_calls(self):
        _, aw = self.arcade(on=False)
        self.play(aw)
        aw.map.pick(0)
        self.assertEqual(self.player.calls, [])


if __name__ == "__main__":
    unittest.main()
