"""오락실 소리 재생기 (platform/sound.py): MCI 명령, 오류 처리, 화면 없는 실행"""
import contextlib
import io
import sys
import unittest

from ssalmeok.platform import sound as P


class FakeSend:
    """send(명령) -> 오류 코드, query(명령) -> 답 글자 (answers 에서, 없으면 '')"""
    def __init__(self, fail=(), answers=None):
        self.cmds, self.fail = [], tuple(fail)
        self.answers = dict(answers or {})

    def __call__(self, cmd):
        self.cmds.append(cmd)
        return 263 if any(f in cmd for f in self.fail) else 0

    def query(self, cmd):
        self.cmds.append(cmd)
        return self.answers.get(cmd, "")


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

    def test_music_loops_at_full_level(self):
        """크기 1 이면 원본 파일 그대로, setaudio 는 쓰지 않음 (0~1000 이 진폭인지 dB 인지 문서에 없음)"""
        s = FakeSend()
        p = P.MciPlayer(send=s, query=s.query)
        p.open("bgm_map", "m.wav", voices=3, loop=True)
        self.assertEqual(s.cmds, [])                    # 배경음악은 크기를 알 때(loop) 엶
        self.assertTrue(p.opened("bgm_map"))
        p.loop("bgm_map", 1.0)
        p.pause("bgm_map"); p.resume("bgm_map"); p.stop("bgm_map")
        self.assertEqual(s.cmds, ['open "m.wav" type mpegvideo alias ss_bgm_map_0',
                                  "play ss_bgm_map_0 from 0 repeat", "pause ss_bgm_map_0", "resume ss_bgm_map_0",
                                  "stop ss_bgm_map_0"])
        self.assertFalse(any("setaudio" in c for c in s.cmds))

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
        self.assertEqual(sorted(s.cmds), ["close ss_a_0", "close ss_a_1"])     # 틀지 않은 배경음악은 열지도 않았음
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
        self.assertIn("hit_5000.wav", s.cmds[-1])
        n = len(s.cmds)
        p.sfx_volume(0.5)                                           # 같은 값이면 아무것도 안 함
        self.assertEqual(len(s.cmds), n)
        self.assertTrue(p.opened("hit"))

    def player(self, answers=None):
        import os
        s = FakeSend(answers=answers)
        return s, P.MciPlayer(send=s, query=s.query, cache=os.path.join(self.tmp.name, "c"))

    def test_music_level_is_a_scaled_copy(self):
        src = self.write("bgm.wav", [1000] * 10)
        s, p = self.player()
        p.open("bgm", src, loop=True)
        p.loop("bgm", 0.25)
        opened = s.cmds[0]
        self.assertIn("bgm_2500.wav", opened)
        self.assertIn("type mpegvideo alias ss_bgm_0", opened)
        self.assertEqual(s.cmds[1], "play ss_bgm_0 from 0 repeat")
        path = opened.split('"')[1]
        self.assertEqual(self.read(path), [250] * 10)

    def test_music_volume_change_resumes_where_it_was(self):
        """크기를 바꾸면 새 사본으로 다시 열고 같은 자리부터 이어 틂 (repeat 는 끝에서 곡 처음으로 돌아감)"""
        src = self.write("bgm.wav", [1000] * 10)
        s, p = self.player({"status ss_bgm_0 position": "5123"})
        p.open("bgm", src, loop=True)
        p.loop("bgm", 0.5)
        s.cmds.clear()
        p.volume("bgm", 0.2)
        self.assertEqual(s.cmds[:2], ["status ss_bgm_0 position", "close ss_bgm_0"])
        self.assertIn("bgm_2000.wav", s.cmds[2])
        self.assertEqual(s.cmds[3:], ["play ss_bgm_0 from 5123 repeat"])
        s.cmds.clear()
        p.volume("bgm", 0.2)                                        # 같은 크기면 아무것도 안 함
        self.assertEqual(s.cmds, [])

    def test_unknown_position_restarts_the_song(self):
        """위치를 못 읽어도 곡은 멈추지 않음 (처음부터)"""
        src = self.write("bgm.wav", [1000] * 10)
        s, p = self.player()
        p.open("bgm", src, loop=True)
        p.loop("bgm", 0.5)
        p.volume("bgm", 0.2)
        self.assertEqual(s.cmds[-1], "play ss_bgm_0 from 0 repeat")

    def test_music_volume_change_while_paused_stays_paused(self):
        src = self.write("bgm.wav", [1000] * 10)
        s, p = self.player({"status ss_bgm_0 position": "800"})
        p.open("bgm", src, loop=True)
        p.loop("bgm", 0.5)
        p.pause("bgm")
        s.cmds.clear()
        p.volume("bgm", 0.3)
        self.assertEqual(s.cmds[-2:], ["play ss_bgm_0 from 800 repeat", "pause ss_bgm_0"])
        s.cmds.clear()
        p.resume("bgm")
        self.assertEqual(s.cmds, ["resume ss_bgm_0"])

    def test_music_volume_change_while_stopped_only_reopens(self):
        src = self.write("bgm.wav", [1000] * 10)
        s, p = self.player({"status ss_bgm_0 position": "0"})
        p.open("bgm", src, loop=True)
        p.loop("bgm", 0.5)
        p.stop("bgm")
        s.cmds.clear()
        p.volume("bgm", 0.3)
        self.assertFalse(any(c.startswith(("play", "status")) for c in s.cmds))
        s.cmds.clear()
        p.loop("bgm", 0.3)                                          # 그 크기로 이미 열려 있으면 다시 열지 않음
        self.assertEqual(s.cmds, ["play ss_bgm_0 from 0 repeat"])

    def test_music_volume_before_loop_is_remembered(self):
        src = self.write("bgm.wav", [1000] * 10)
        s, p = self.player()
        p.open("bgm", src, loop=True)
        p.volume("bgm", 0.4)                                        # 아직 틀지 않음: 열지도 않음
        self.assertEqual(s.cmds, [])
        p.close()
        self.assertEqual(s.cmds, [])

    def test_music_copies_keep_one_per_song(self):
        """배경음악 사본은 곡마다 하나만 남김 (곡이 커서 크기마다 쌓이면 임시 폴더가 큼)"""
        import os
        src = self.write("bgm.wav", [1000] * 10)
        out = os.path.join(self.tmp.name, "cache")
        a = P.scaled_wav(src, 0.5, out, keep_one=True)
        b = P.scaled_wav(src, 0.3, out, keep_one=True)
        self.assertFalse(os.path.exists(a))
        self.assertTrue(os.path.exists(b))
        other = self.write("bgm2.wav", [1000] * 10)
        c = P.scaled_wav(other, 0.5, out, keep_one=True)            # 이름이 비슷한 다른 곡은 지우지 않음
        self.assertTrue(os.path.exists(b) and os.path.exists(c))

    def test_small_gains_get_their_own_copy(self):
        """dB 곡선의 아래쪽(-36 dB = 0.0158)도 칸마다 다른 사본 (0.01 단위로 뭉개지 않음)"""
        import os
        src = self.write("a.wav", [10000] * 4)
        out = os.path.join(self.tmp.name, "cache")
        lo, hi = P.scaled_wav(src, 0.0158, out), P.scaled_wav(src, 0.0251, out)
        self.assertNotEqual(lo, hi)
        self.assertEqual(self.read(lo), [158] * 4)

    def test_threaded_volume_keeps_only_the_latest(self):
        """슬라이더를 끄는 동안 쌓인 크기 바꾸기는 마지막 것만 (사본을 만드는 데 시간이 걸림)"""
        rec = Recorder()
        gate = __import__("threading").Event()
        p = P.ThreadedPlayer(lambda: (gate.wait(2), rec)[1])
        for v in (0.1, 0.2, 0.3):
            p.volume("bgm", v)
        p.volume("other", 0.5)
        gate.set()
        self.assertTrue(p.wait())
        self.assertEqual(rec.calls, [("volume", "bgm", 0.3), ("volume", "other", 0.5)])
        p.volume("bgm", 0.4)
        self.assertTrue(p.wait())
        self.assertEqual(rec.calls[-1], ("volume", "bgm", 0.4))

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
