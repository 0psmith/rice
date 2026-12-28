"""오락실 소리 규칙 (view/sound.py): 목록·파일, 게임 일 -> 소리, 화면 -> 배경음악, 쿨다운"""
import unittest
import wave

from ssalmeok.paths import resource_path
from ssalmeok.view import sound as S


class SoundTableTest(unittest.TestCase):
    def test_every_sound_has_a_wav(self):
        for sid in S.ALL:
            path = resource_path(f"sounds/{sid}.wav")
            with wave.open(str(path), "rb") as f:
                self.assertEqual((f.getnchannels(), f.getsampwidth(), f.getframerate()), (1, 2, 22050), sid)
                self.assertGreater(f.getnframes(), 0, sid)

    def test_music_loops_are_short_enough(self):
        for sid in S.MUSIC:
            with wave.open(str(resource_path(f"sounds/{sid}.wav")), "rb") as f:
                self.assertLess(f.getnframes() / f.getframerate(), 40, sid)
                self.assertGreater(f.getnframes() / f.getframerate(), 8, sid)

    def test_sfx_are_short(self):
        for sid in S.SFX:
            with wave.open(str(resource_path(f"sounds/{sid}.wav")), "rb") as f:
                self.assertLess(f.getnframes() / f.getframerate(), 3.0, sid)

    def test_table_shapes(self):
        for sid, (cool, voices) in S.SFX.items():
            self.assertGreaterEqual(cool, 0)
            self.assertIn(voices, (1, 2, 3), sid)
        for vol in S.MUSIC.values():
            self.assertTrue(0 < vol <= 1)
        self.assertEqual(len(set(S.ALL)), len(S.ALL))


class EventSoundTest(unittest.TestCase):
    def test_day_field_events(self):
        self.assertEqual(S.event_sound("day_field", ("kill", None, 1)), "df_kill")
        self.assertEqual(S.event_sound("day_field", ("pickup", "gem")), "df_gem")
        self.assertEqual(S.event_sound("day_field", ("pickup", "food")), "df_item")
        self.assertEqual(S.event_sound("day_field", ("surge", "ring", None)), "df_surge")
        self.assertIsNone(S.event_sound("day_field", ("spawn", None)))
        self.assertIsNone(S.event_sound("day_field", ("swing", 0, 0, 0)))

    def test_night_farm_events(self):
        self.assertEqual(S.event_sound("night_farm", ("shot", 0)), "nf_shot")
        self.assertEqual(S.event_sound("night_farm", ("wave", 5, "boss", None)), "nf_boss")
        self.assertIsNone(S.event_sound("night_farm", ("wave", 4, "normal", None)))
        self.assertIsNone(S.event_sound("word_rain", ("kill",)))

    def test_garden_events(self):
        ev = lambda *e: S.event_sounds("garden", [e])  # noqa: E731
        self.assertEqual(ev("drop", 0), ["gd_drop"])
        for kind, sid in ((1, "gd_merge1"), (4, "gd_merge1"), (5, "gd_merge2"), (7, "gd_merge2"), (8, "gd_merge3"),
                          (10, "gd_merge3"), (None, "gd_merge3")):        # None: 호박 둘이 사라짐
            self.assertEqual(ev("merge", kind, 10.0, 20.0, 30, 1), [sid], kind)
        self.assertEqual(ev("merge", 3, 10.0, 20.0, 30, 2), ["gd_merge1", "gd_chain"])
        self.assertEqual(ev("danger"), ["gd_danger"])
        self.assertEqual(ev("mole", 100.0), ["gd_mole"])
        self.assertEqual(ev("wind", -1), ["gd_wind"])
        self.assertEqual(ev("soon", 100.0), [])
        self.assertEqual(ev("over"), ["over"])
        self.assertEqual(ev("limit"), ["over"])
        for sid in ("gd_drop", "gd_merge1", "gd_merge2", "gd_merge3", "gd_chain", "gd_danger", "gd_mole", "gd_wind"):
            self.assertIn(sid, S.SFX)

    def test_mapped_names_are_real_events(self):
        """표에 적은 일 이름이 규칙 코드에 실제로 있는지 (이름이 바뀌면 소리가 조용히 사라지지 않게)"""
        import inspect
        from ssalmeok.core.arcade import day_field, night_farm
        from ssalmeok.core.arcade.day_field import enemies as df_en, weapons as df_wp, world as df_world
        from ssalmeok.core.arcade.crate import world as ct_world
        from ssalmeok.core.arcade.garden import world as gd_world
        from ssalmeok.core.arcade.night_farm import world as nf_world
        src = {"day_field": "".join(inspect.getsource(m) for m in (df_world, df_en, df_wp, day_field)),
               "night_farm": "".join(inspect.getsource(m) for m in (nf_world, night_farm)),
               "garden": inspect.getsource(gd_world), "crate": inspect.getsource(ct_world)}
        for game, table in S._EVENTS.items():
            for name in table:
                self.assertIn(f'("{name}"', src[game], (game, name))
        self.assertIn('("pickup"', src["day_field"])
        self.assertIn('("wave"', src["night_farm"])
        self.assertIn('("merge"', src["garden"])

    def test_event_sounds_once_each(self):
        evs = [("hit", 1, 2, "seed"), ("hit", 1, 2, "seed"), ("kill", 1, 1), ("hit", 1, 1, "seed")]
        self.assertEqual(S.event_sounds("day_field", evs), ["df_hit", "df_kill"])
        for sid in S.event_sounds("day_field", evs):
            self.assertIn(sid, S.SFX)

    def test_every_mapped_sound_exists(self):
        for table in S._EVENTS.values():
            for sid in table.values():
                self.assertIn(sid, S.SFX)
        for sid in ("df_gem", "df_item", "nf_boss"):
            self.assertIn(sid, S.SFX)


class MusicTest(unittest.TestCase):
    def test_music_for(self):
        self.assertEqual(S.music_for("list", None), "bgm_map")
        self.assertEqual(S.music_for("game", "day_field"), "bgm_day_field")
        self.assertEqual(S.music_for("game", "word_rain"), "bgm_word_rain")
        self.assertIsNone(S.music_for("game", "no_such_game"))
        self.assertIsNone(S.music_for("result", "whack"))

    def test_every_game_has_music(self):
        from ssalmeok.core.arcade import GAMES
        for g in GAMES:
            self.assertEqual(S.music_for("game", g["id"]), f"bgm_{g['id']}")


class GateTest(unittest.TestCase):
    def test_cooldown(self):
        now = [0.0]
        g = S.Gate(lambda: now[0])
        cool = S.SFX["df_hit"][0]
        self.assertTrue(g.allow("df_hit"))
        self.assertFalse(g.allow("df_hit"))
        self.assertTrue(g.allow("df_kill"))          # 다른 소리는 따로
        now[0] += cool + 0.001
        self.assertTrue(g.allow("df_hit"))


class NewBestTest(unittest.TestCase):
    def test_new_best(self):
        self.assertTrue(S.new_best({"score": 120, "best": 120}, None))
        self.assertTrue(S.new_best({"score": 120, "best": 120}, 100))
        self.assertFalse(S.new_best({"score": 120, "best": 120}, 120))     # 같은 점수는 새 기록 아님
        self.assertFalse(S.new_best({"score": 90, "best": 120}, 100))
        self.assertFalse(S.new_best({"score": 0, "best": 0}, None))
        self.assertFalse(S.new_best({"score": 50}, None))                   # 오프라인 등: 서버 최고 없음


class VolumeTest(unittest.TestCase):
    def test_volume_of(self):
        self.assertEqual(S.volume_of({}, S.SFX_VOL_KEY), S.VOL_DEFAULT)
        self.assertEqual(S.volume_of({S.SFX_VOL_KEY: 40}, S.SFX_VOL_KEY), 40)
        self.assertEqual(S.volume_of({S.SFX_VOL_KEY: 140}, S.SFX_VOL_KEY), 100)
        self.assertEqual(S.volume_of({S.SFX_VOL_KEY: -5}, S.SFX_VOL_KEY), 0)
        self.assertEqual(S.volume_of({S.SFX_VOL_KEY: True}, S.SFX_VOL_KEY), S.VOL_DEFAULT)     # bool 은 숫자로 치지 않음
        self.assertEqual(S.volume_of({S.SFX_VOL_KEY: "50"}, S.SFX_VOL_KEY), S.VOL_DEFAULT)
        self.assertEqual(S.volume_of({S.MUSIC_VOL_KEY: 33.4}, S.MUSIC_VOL_KEY), 33)

    def test_text_and_keys(self):
        self.assertEqual(S.volume_text(70), "70%")
        self.assertEqual(S.VOLUME_KEYS, (S.SFX_VOL_KEY, S.MUSIC_VOL_KEY))
        self.assertEqual(S.clean_volume(105), 100)

    def test_gain_curve_is_decibels(self):
        """슬라이더 % -> 진폭 배수: 0 은 무음, 100 은 그대로, 그 사이는 dB 로 고르게 (VOL_RANGE_DB 40: 50% = -20 dB)"""
        self.assertEqual(S.gain_of(0), 0.0)
        self.assertEqual(S.gain_of(100), 1.0)
        self.assertAlmostEqual(S.gain_of(50), 0.1)
        self.assertAlmostEqual(S.gain_of(10), 10 ** (-36 / 20))
        steps = [S.gain_of(v) for v in range(0, 101, S.VOL_STEP)]
        self.assertEqual(steps, sorted(set(steps)))                         # 칸마다 커짐
        ratios = [b / a for a, b in zip(steps[1:], steps[2:])]
        for r in ratios:
            self.assertAlmostEqual(r, ratios[0])                            # 칸마다 같은 dB 만큼
        self.assertEqual(S.gain_of(-3), 0.0)
        self.assertEqual(S.gain_of(140), 1.0)

    def test_default_is_half(self):
        """기본 50% (= -20 dB). 합성한 파일이 최대치 가까이라 100% 는 너무 큼 (주인 확인 2026-12-21)"""
        self.assertEqual(S.VOL_DEFAULT, 50)

    def test_music_levels(self):
        """곡마다 크기는 가장 큰 곡이 1 (파일 크기에 곱함, 1 을 넘으면 깨짐)"""
        self.assertEqual(max(S.MUSIC.values()), 1.0)
        self.assertTrue(all(0 < v <= 1 for v in S.MUSIC.values()))
