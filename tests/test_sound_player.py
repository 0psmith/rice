"""오락실 소리 재생기 (platform/sound.py): MCI 명령, 오류 처리, 화면 없는 실행"""
import contextlib
import io
import sys
import unittest

from ssalmeok.platform import sound as P


class FakeSend:
    def __init__(self, fail=()):
        self.cmds, self.fail = [], tuple(fail)

    def __call__(self, cmd):
        self.cmds.append(cmd)
        return 263 if any(f in cmd for f in self.fail) else 0


def quiet():
    return contextlib.redirect_stderr(io.StringIO())


class MciTest(unittest.TestCase):
    def test_sfx_voices_rotate(self):
        s = FakeSend()
        p = P.MciPlayer(send=s)
        p.open("df_kill", r"C:\쌀먹\resources\sounds\df_kill.wav", voices=2)
        self.assertEqual(s.cmds, ['open "C:\\쌀먹\\resources\\sounds\\df_kill.wav" type waveaudio alias ss_df_kill_0',
                                  'open "C:\\쌀먹\\resources\\sounds\\df_kill.wav" type waveaudio alias ss_df_kill_1'])
        s.cmds.clear()
        p.play("df_kill"); p.play("df_kill"); p.play("df_kill")
        self.assertEqual(s.cmds, ["play ss_df_kill_0 from 0", "play ss_df_kill_1 from 0", "play ss_df_kill_0 from 0"])
        p.open("df_kill", "x.wav", voices=2)         # 이미 열었으면 다시 열지 않음
        self.assertEqual(len(s.cmds), 3)

    def test_music_loops_with_volume(self):
        s = FakeSend()
        p = P.MciPlayer(send=s)
        p.open("bgm_map", "m.wav", voices=3, loop=True)
        p.loop("bgm_map", 0.35)
        p.pause("bgm_map"); p.resume("bgm_map"); p.stop("bgm_map")
        self.assertEqual(s.cmds, ['open "m.wav" type mpegvideo alias ss_bgm_map_0', "setaudio ss_bgm_map_0 volume to 350",
                                  "play ss_bgm_map_0 from 0 repeat", "pause ss_bgm_map_0", "resume ss_bgm_map_0",
                                  "stop ss_bgm_map_0"])

    def test_failed_open_is_skipped_once(self):
        s = FakeSend(fail=("open",))
        p = P.MciPlayer(send=s)
        with quiet() as err:
            p.open("wr_ok", "a.wav", voices=2)
            p.open("wr_ok", "a.wav", voices=2)
            p.play("wr_ok")
        self.assertEqual(len(s.cmds), 1)             # 한 번 실패하면 다시 열지 않고, 내지도 않음
        self.assertFalse(p.opened("wr_ok"))
        self.assertIn("MCI 오류 263", err.getvalue())

    def test_unopened_and_close(self):
        s = FakeSend()
        p = P.MciPlayer(send=s)
        p.play("nope"); p.loop("nope"); p.pause("nope")
        self.assertEqual(s.cmds, [])
        p.open("a", "a.wav", voices=2)
        p.open("bgm", "b.wav", loop=True)
        s.cmds.clear()
        p.close()
        self.assertEqual(sorted(s.cmds), ["close ss_a_0", "close ss_a_1", "close ss_bgm_0"])
        self.assertFalse(p.opened("a"))

    def test_send_raising_is_an_error(self):
        def boom(cmd):
            raise OSError("no device")
        p = P.MciPlayer(send=boom)
        with quiet():
            p.open("a", "a.wav")
        self.assertFalse(p.opened("a"))


class Recorder:
    """안쪽 재생기 흉내: 부른 차례와 스레드를 적음"""
    def __init__(self):
        self.calls, self.threads = [], set()

    def __getattr__(self, name):
        def call(*args):
            import threading
            self.threads.add(threading.get_ident())
            self.calls.append((name,) + args)
        return call


class ThreadedTest(unittest.TestCase):
    def test_runs_in_order_on_one_other_thread(self):
        import threading
        rec = Recorder()
        p = P.ThreadedPlayer(lambda: rec)
        p.open("a", "a.wav", 2)
        p.open("a", "a.wav", 2)                     # 두 번째는 줄에 넣지 않음
        self.assertTrue(p.opened("a"))
        p.play("a"); p.loop("m", 0.3); p.pause("m"); p.resume("m"); p.stop("m"); p.close()
        self.assertTrue(p.wait())
        self.assertEqual([c[0] for c in rec.calls], ["open", "play", "loop", "pause", "resume", "stop", "close"])
        self.assertEqual(rec.calls[0], ("open", "a", "a.wav", 2, False))
        self.assertEqual(len(rec.threads), 1)
        self.assertNotIn(threading.get_ident(), rec.threads)
        self.assertFalse(p.opened("a"))             # close 하면 다시 열어야 함

    def test_late_sfx_is_dropped(self):
        now = [0.0]
        rec = Recorder()
        gate = __import__("threading").Event()
        p = P.ThreadedPlayer(lambda: (gate.wait(2), rec)[1], clock=lambda: now[0])
        p.play("old")                               # 넣은 때 0
        p.stop("m")                                 # 효과음이 아닌 일은 늦어도 함
        now[0] = 1.0
        p.play("new")
        gate.set()
        self.assertTrue(p.wait())
        self.assertEqual(rec.calls, [("stop", "m"), ("play", "new")])

    def test_inner_errors_do_not_kill_the_thread(self):
        class Boom:
            def play(self, sid):
                raise RuntimeError("x")

            def stop(self, sid):
                self.stopped = sid
        b = Boom()
        p = P.ThreadedPlayer(lambda: b)
        with quiet():
            p.play("a"); p.stop("b")
            self.assertTrue(p.wait())
        self.assertEqual(b.stopped, "b")

    def test_make_failing_falls_back_to_null(self):
        def bad():
            raise OSError("no winmm")
        with quiet():
            p = P.ThreadedPlayer(bad)
            p.play("a")
            self.assertTrue(p.wait())
        self.assertIsInstance(p.inner, P.NullPlayer)


class MakeTest(unittest.TestCase):
    def test_headless_is_null(self):
        for plat in ("offscreen", "minimal"):
            p = P.make_player(plat)
            self.assertIsInstance(p, P.NullPlayer)
            self.assertFalse(p.ok)
            p.open("a", "a.wav"); p.play("a"); p.loop("a"); p.close()

    @unittest.skipUnless(sys.platform == "win32", "Windows 만")
    def test_windows_makes_mci(self):
        """Windows 는 MCI 를 소리 전용 스레드에서 (명령 하나가 ~10ms 라 화면 스레드에서 부르면 프레임이 끊김)"""
        p = P.make_player("windows")
        self.assertIsInstance(p, P.ThreadedPlayer)
        self.assertTrue(p.wait())
        self.assertIsInstance(p.inner, P.MciPlayer)

    def test_mac_player_imports_lazily(self):
        """pyobjc 가 없는 Windows 에서도 모듈은 import 됨 (MacPlayer 를 만들 때만 AppKit 을 읽음)"""
        if sys.platform != "darwin":
            with self.assertRaises(ImportError):
                P.MacPlayer()


class ScaledWavTest(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def write(self, name, samples):
        import array
        import os
        import wave
        path = os.path.join(self.tmp.name, name)
        with wave.open(path, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(22050)
            w.writeframes(array.array("h", samples).tobytes())
        return path

    @staticmethod
    def read(path):
        import array
        import wave
        with wave.open(path, "rb") as w:
            return list(array.array("h", w.readframes(w.getnframes())))

    def test_scaled_copy(self):
        import os
        src = self.write("a.wav", [1000, -2000, 32767, -32768])
        out = os.path.join(self.tmp.name, "cache")
        got = P.scaled_wav(src, 0.5, out)
        self.assertNotEqual(got, src)
        self.assertEqual(self.read(got), [500, -1000, 16384, -16384])
        self.assertEqual(P.scaled_wav(src, 0.5, out), got)         # 이미 있으면 그대로
        self.assertEqual(P.scaled_wav(src, 1.0, out), src)         # 100% 는 원본

    def test_mci_sfx_volume(self):
        import os
        src = self.write("hit.wav", [1000] * 10)
        s = FakeSend()
        p = P.MciPlayer(send=s, cache=os.path.join(self.tmp.name, "c"))
        p.open("bgm", src, loop=True)
        p.open("hit", src, 2)
        p.sfx_volume(0.5)                                           # 효과음만 닫힘 (배경음악은 그대로)
        self.assertTrue(p.opened("bgm"))
        self.assertFalse(p.opened("hit"))
        self.assertIn("close ss_hit_0", s.cmds)
        self.assertNotIn("close ss_bgm_0", s.cmds)
        p.open("hit", src, 1)
        self.assertIn("hit_50.wav", s.cmds[-1])
        p.volume("bgm", 0.25)
        self.assertEqual(s.cmds[-1], "setaudio ss_bgm_0 volume to 250")
        n = len(s.cmds)
        p.sfx_volume(0.5)                                           # 같은 값이면 아무것도 안 함
        self.assertEqual(len(s.cmds), n)
        self.assertTrue(p.opened("hit"))

    def test_threaded_sfx_volume_forgets_sfx(self):
        rec = Recorder()
        p = P.ThreadedPlayer(lambda: rec)
        p.open("bgm", "b.wav", loop=True)
        p.open("hit", "h.wav", 2)
        p.sfx_volume(0.3)
        p.volume("bgm", 0.2)
        self.assertTrue(p.opened("bgm"))
        self.assertFalse(p.opened("hit"))
        self.assertTrue(p.wait())
        self.assertEqual(rec.calls[-2:], [("sfx_volume", 0.3), ("volume", "bgm", 0.2)])
