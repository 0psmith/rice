"""오락실 소리 흐름 (ui/sound.py): 설정을 따름, 효과음 거름, 배경음악 바꾸기·멈추기, 끄면 장치를 닫음"""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from ssalmeok.core.farm import new_farm
from ssalmeok.core.game import Game
from ssalmeok.ui import sound as S
from ssalmeok.ui.controller import Controller
from ssalmeok.view.sound import KEY, MUSIC, MUSIC_VOL_KEY, SFX_VOL_KEY, VOL_DEFAULT, gain_of

app = QApplication.instance() or QApplication([])


class FakePlayer:
    ok = True

    def __init__(self):
        self.calls, self.open_ids = [], set()

    def opened(self, sid):
        return sid in self.open_ids

    def open(self, sid, path, voices=1, loop=False):
        self.open_ids.add(sid)
        self.calls.append(("open", sid, voices, loop))
        assert path.endswith(f"{sid}.wav"), path

    def close(self):
        self.open_ids = set()
        self.calls.append(("close",))

    def __getattr__(self, name):
        return lambda *a: self.calls.append((name,) + a)


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


def make(on=True, player=None):
    ctl = Controller(Game(new_farm()), {})
    ctl.save_now = lambda *a, **k: None
    ctl.settings[KEY] = on
    clock = Clock()
    snd = S.ArcadeSound(ctl, player=player or FakePlayer(), clock=clock)
    return ctl, snd, snd.player, clock


def names(p, kind):
    return [c[1] for c in p.calls if c[0] == kind]


class SfxTest(unittest.TestCase):
    def test_off_by_default_makes_no_sound(self):
        ctl = Controller(Game(new_farm()), {})
        snd = S.ArcadeSound(ctl, player=FakePlayer())
        self.assertFalse(snd.enabled())
        snd.sfx("ui_pick")
        snd.music("bgm_map")
        self.assertEqual(snd.player.calls, [])

    def test_sfx_opens_lazily_and_plays(self):
        _, snd, p, _ = make()
        snd.sfx("df_gem")
        self.assertEqual(p.calls, [("sfx_volume", gain_of(VOL_DEFAULT)), ("open", "df_gem", 3, False), ("play", "df_gem")])

    def test_cooldown_and_held(self):
        _, snd, p, clock = make()
        snd.sfx("df_gem")
        snd.sfx("df_gem")                       # 쿨다운 안
        clock.t += 1
        snd.hold(True)
        snd.sfx("df_gem")                       # 멈춘 동안은 내지 않음
        snd.hold(False)
        snd.sfx("df_gem")
        self.assertEqual(names(p, "play"), ["df_gem", "df_gem"])

    def test_unknown_id_is_ignored(self):
        _, snd, p, _ = make()
        snd.sfx("nope")
        self.assertEqual(p.calls, [])

    def test_prepare_opens_common_and_game_sounds(self):
        _, snd, p, _ = make()
        snd.prepare("whack")
        got = set(names(p, "open"))
        self.assertIn("ui_pick", got)
        self.assertIn("over", got)
        self.assertIn("wh_hit", got)
        self.assertNotIn("df_gem", got)
        self.assertNotIn("bgm_whack", got)      # 배경음악은 낼 때 염

    def test_unavailable_player(self):
        class Dead(FakePlayer):
            ok = False
        _, snd, p, _ = make(player=Dead())
        self.assertFalse(snd.available())
        self.assertFalse(snd.enabled())
        snd.sfx("ui_pick")
        self.assertEqual(p.calls, [])


class MusicTest(unittest.TestCase):
    def test_switch_tracks(self):
        _, snd, p, _ = make()
        snd.music("bgm_map")
        snd.music("bgm_map")                    # 같은 곡이면 처음부터 다시 내지 않음
        snd.music("bgm_whack")
        snd.music(None)
        self.assertEqual([c for c in p.calls if c[0] != "open"],
                         [("loop", "bgm_map", MUSIC["bgm_map"] * gain_of(VOL_DEFAULT)), ("stop", "bgm_map"),
                          ("loop", "bgm_whack", MUSIC["bgm_whack"] * gain_of(VOL_DEFAULT)), ("stop", "bgm_whack")])
        self.assertIn(("open", "bgm_map", 1, True), p.calls)

    def test_hold_pauses_and_resumes(self):
        _, snd, p, _ = make()
        snd.music("bgm_whack")
        snd.hold(True)
        snd.hold(True)
        snd.hold(False)
        self.assertEqual([c[0] for c in p.calls if c[0] != "open"], ["loop", "pause", "resume"])

    def test_held_track_change_starts_after_release(self):
        _, snd, p, _ = make()
        snd.hold(True)
        snd.music("bgm_map")
        self.assertEqual(names(p, "loop"), [])
        snd.hold(False)
        self.assertEqual(names(p, "loop"), ["bgm_map"])

    def test_turning_off_stops_and_closes_then_on_restarts(self):
        ctl, snd, p, _ = make()
        snd.music("bgm_map")
        ctl.set_switch(KEY, False)               # 설정이 바뀌면 저절로 따름
        self.assertEqual(p.calls[-2:], [("stop", "bgm_map"), ("close",)])
        ctl.set_switch(KEY, True)
        self.assertEqual([c for c in p.calls if c[0] == "loop"][-1], ("loop", "bgm_map", MUSIC["bgm_map"] * gain_of(VOL_DEFAULT)))
        self.assertTrue(p.opened("bgm_map"))

    def test_close_forgets_track(self):
        _, snd, p, _ = make()
        snd.music("bgm_map")
        snd.close()
        self.assertEqual(p.calls[-2:], [("stop", "bgm_map"), ("close",)])
        snd.hold(False)
        self.assertEqual(names(p, "loop"), ["bgm_map"])


class HoldReasonTest(unittest.TestCase):
    def test_all_reasons_must_release(self):
        """판을 멈춘 채 창을 숨겼다 보여도 곡은 멈춘 그대로 (판을 이어 해야 다시)"""
        _, snd, p, _ = make()
        snd.music("bgm_whack")
        snd.hold(True, "game")
        snd.hold(True, "window")
        snd.hold(False, "window")
        self.assertEqual(names(p, "resume"), [])
        snd.hold(False, "game")
        self.assertEqual(names(p, "resume"), ["bgm_whack"])

    def test_view_helpers(self):
        class View:
            pass
        v = View()
        S.sfx(v, "ui_pick")                     # sound 가 없으면 조용히
        S.hold(v, True)
        _, snd, p, _ = make()
        v.sound = snd
        S.events(v, "day_field", [("pickup", "gem", 1, 2), ("pickup", "gem", 3, 4), ("hit", 1)])
        self.assertEqual(names(p, "play"), ["df_gem", "df_hit"])
        S.hold(v, True)
        self.assertEqual(snd.holds, {"game"})


class VolumeTest(unittest.TestCase):
    def test_sfx_gain_applied_before_first_open(self):
        ctl, snd, p, _ = make()
        ctl.settings[SFX_VOL_KEY] = 40
        snd.sfx("ui_pick")
        self.assertEqual(p.calls[:2], [("sfx_volume", gain_of(40)), ("open", "ui_pick", 1, False)])
        snd.sfx("ui_start")
        self.assertEqual(names(p, "sfx_volume"), [gain_of(40)])           # 같은 크기면 다시 알리지 않음

    def test_zero_sfx_is_silent(self):
        ctl, snd, p, _ = make()
        ctl.settings[SFX_VOL_KEY] = 0
        snd.sfx("ui_pick")
        self.assertEqual(names(p, "play"), [])

    def test_music_volume_scales_and_follows_setting(self):
        ctl, snd, p, _ = make()
        ctl.settings[MUSIC_VOL_KEY] = 50
        snd.music("bgm_map")
        self.assertEqual(p.calls[-1], ("loop", "bgm_map", MUSIC["bgm_map"] * gain_of(50)))
        ctl.set_sound_volume(MUSIC_VOL_KEY, 100)
        self.assertEqual(p.calls[-1], ("volume", "bgm_map", MUSIC["bgm_map"]))
        ctl.set_sound_volume(SFX_VOL_KEY, 30)
        self.assertEqual(p.calls[-1], ("sfx_volume", gain_of(30)))

    def test_music_preview_while_dragging(self):
        ctl, snd, p, _ = make()
        snd.music("bgm_map")
        snd.preview_music(20)
        self.assertEqual(p.calls[-1], ("volume", "bgm_map", MUSIC["bgm_map"] * gain_of(20)))
        self.assertNotIn(MUSIC_VOL_KEY, ctl.settings)              # 끄는 동안은 저장하지 않음
        snd.preview_music(None)                                    # 끄다 말면 저장한 값으로 (기본 50%)
        self.assertEqual(p.calls[-1], ("volume", "bgm_map", MUSIC["bgm_map"] * gain_of(50)))

    def test_sample_ignores_window_hold(self):
        """설정 창에서 크기를 바꾸면 오락실 창이 숨어 있어도 한 번 들려 줌 (음소거면 없음)"""
        ctl, snd, p, _ = make()
        snd.hold(True, "window")
        snd.sample()
        self.assertEqual(names(p, "play"), ["ui_start"])
        ctl.settings[KEY] = False
        snd.sample()
        self.assertEqual(names(p, "play"), ["ui_start"])


class ControllerVolumeTest(unittest.TestCase):
    def test_set_sound_volume(self):
        ctl = Controller(Game(new_farm()), {})
        ctl.save_now = lambda *a, **k: None
        got = []
        ctl.changed.connect(got.append)
        ctl.set_sound_volume(SFX_VOL_KEY, 73.6)
        self.assertEqual(ctl.settings[SFX_VOL_KEY], 74)
        ctl.set_sound_volume(SFX_VOL_KEY, 74)                     # 같은 값이면 알리지 않음
        ctl.set_sound_volume("topmost", 1)                          # 소리 크기가 아닌 키는 무시
        self.assertEqual(len(got), 1)
        self.assertNotIn("topmost", ctl.settings)


class EnsureTest(unittest.TestCase):
    def test_one_per_controller(self):
        ctl = Controller(Game(new_farm()), {})
        a = S.ensure(ctl)
        self.assertIs(S.ensure(ctl), a)
        self.assertFalse(a.available())          # offscreen 은 소리 없음


if __name__ == "__main__":
    unittest.main()
