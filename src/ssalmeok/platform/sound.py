"""오락실 소리 재생기 (새 의존성 없음, 설계 docs/plans/2026-12-21-오락실-소리.md)

- Windows: winmm.dll 의 MCI(mciSendStringW, ctypes). 효과음은 waveaudio(가벼움, 크기 조절 없음), 배경음악은 mpegvideo(반복·크기).
  효과음 크기는 waveaudio 가 못 바꾸므로 크기를 곱한 사본(scaled_wav, 임시 폴더 ssalmeok-sound)을 열어서 맞춤.
- macOS: NSSound (pyobjc, 함수 안에서만 import).
- 그 밖(화면 없는 실행 offscreen·minimal, 다른 운영체제, 장치를 열 수 없음): NullPlayer — 아무 소리도 내지 않음.

MCI 명령 하나가 수 ms~10ms 걸려 화면 스레드에서 부르면 게임 프레임이 끊기므로, Windows 는 ThreadedPlayer 가 소리 전용 스레드 하나에서만
MCI 를 부릅니다(MCI 는 연 스레드에서 계속 부름). 그 스레드에는 Qt 객체를 넘기지 않습니다(이슈 #120).
오류는 로그(qt_log.txt)에 남기고 그 소리만 뺍니다."""
import array
import os
import queue
import sys
import tempfile
import threading
import time
import wave

HEADLESS = ("offscreen", "minimal")
CACHE = os.path.join(tempfile.gettempdir(), "ssalmeok-sound")     # 크기를 곱한 효과음 사본 (지워져도 다시 만듦)


def _gain(v):
    """0~1, 0.01 단위 (사본 파일 이름이 늘지 않게)"""
    return round(max(0.0, min(1.0, float(v))), 2)


def scaled_wav(path, gain, cache_dir=CACHE):
    """16비트 WAV 의 크기를 gain 배로 곱한 사본 경로 (1 이면 원본, 이미 있으면 그대로). 만들 수 없으면 원본"""
    gain = _gain(gain)
    if gain >= 1.0:
        return path
    base = os.path.splitext(os.path.basename(path))[0]
    out = os.path.join(cache_dir, f"{base}_{int(round(gain * 100))}.wav")
    if os.path.exists(out):
        return out
    try:
        with wave.open(path, "rb") as r:
            params = r.getparams()
            data = array.array("h", r.readframes(r.getnframes()))
        if params.sampwidth != 2:
            return path
        if sys.byteorder != "little":
            data.byteswap()
        data = array.array("h", (max(-32768, min(32767, int(round(x * gain)))) for x in data))
        if sys.byteorder != "little":
            data.byteswap()
        os.makedirs(cache_dir, exist_ok=True)
        tmp = f"{out}.{os.getpid()}.tmp"
        with wave.open(tmp, "wb") as w:
            w.setparams(params)
            w.writeframes(data.tobytes())
        os.replace(tmp, out)
        return out
    except (OSError, EOFError, wave.Error) as e:
        _log(f"크기를 바꾼 사본을 만들 수 없음: {e!r}")
        return path


def _log(msg):
    print(f"[소리 {time.strftime('%H:%M:%S')}] {msg}", file=sys.stderr)


class NullPlayer:
    """소리를 내지 않는 재생기 (인터페이스만)"""
    ok = False

    def open(self, sid, path, voices=1, loop=False):
        pass

    def play(self, sid):
        pass

    def loop(self, sid, volume=1.0):
        pass

    def pause(self, sid):
        pass

    def resume(self, sid):
        pass

    def stop(self, sid):
        pass

    def close(self):
        pass

    def opened(self, sid):
        return False

    def sfx_volume(self, gain):
        pass

    def volume(self, sid, volume):
        pass


def _mci_send():
    """mciSendStringW 를 부르는 함수 (명령 -> 오류 코드, 0 이면 성공)"""
    import ctypes
    from ctypes import wintypes
    winmm = ctypes.WinDLL("winmm")
    send = winmm.mciSendStringW
    send.argtypes = (wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.UINT, wintypes.HANDLE)
    send.restype = wintypes.DWORD

    def call(cmd):
        return send(cmd, None, 0, None)
    return call


class MciPlayer:
    """Windows MCI. send 는 시험이 바꿔 끼우는 자리 (명령 문자열 -> 오류 코드)"""

    def __init__(self, send=None, cache=CACHE):
        self.send = send or _mci_send()
        self.ok = True
        self.cache = cache
        self.gain = 1.0             # 효과음 크기 (0~1)
        self.aliases = {}           # 소리 id -> [별칭들]
        self.turn = {}              # 소리 id -> 다음에 낼 별칭 번호
        self.loops = set()          # 배경음악(mpegvideo)으로 연 소리
        self.bad = set()            # 열지 못한 소리 (다시 열어 보지 않음)

    def _cmd(self, cmd):
        try:
            err = self.send(cmd)
        except OSError as e:
            err = str(e)
        if err:
            _log(f"MCI 오류 {err}: {cmd}")
            return False
        return True

    def opened(self, sid):
        return sid in self.aliases

    def open(self, sid, path, voices=1, loop=False):
        """파일을 열어 둠. voices 만큼 별칭을 열어 같은 소리를 겹쳐 낼 수 있게 (배경음악은 하나)"""
        if sid in self.aliases or sid in self.bad:
            return
        kind = "mpegvideo" if loop else "waveaudio"
        if not loop:
            path = scaled_wav(path, self.gain, self.cache)
        got = []
        for n in range(1 if loop else max(1, voices)):
            alias = f"ss_{sid}_{n}"
            if not self._cmd(f'open "{path}" type {kind} alias {alias}'):
                break
            got.append(alias)
        if not got:
            self.bad.add(sid)
            return
        self.aliases[sid], self.turn[sid] = got, 0
        if loop:
            self.loops.add(sid)

    def play(self, sid):
        got = self.aliases.get(sid)
        if not got:
            return
        i = self.turn[sid]
        self.turn[sid] = (i + 1) % len(got)
        self._cmd(f"play {got[i]} from 0")

    def loop(self, sid, volume=1.0):
        got = self.aliases.get(sid)
        if not got:
            return
        self.volume(sid, volume)
        self._cmd(f"play {got[0]} from 0 repeat")

    def volume(self, sid, volume):
        """배경음악 크기 (켜 둔 채로)"""
        got = self.aliases.get(sid)
        if got and sid in self.loops:
            self._cmd(f"setaudio {got[0]} volume to {int(round(max(0.0, min(1.0, volume)) * 1000))}")

    def sfx_volume(self, gain):
        """효과음 크기: 연 효과음을 닫아 두고, 다음에 열 때 그 크기의 사본을 엶 (배경음악은 그대로)"""
        gain = _gain(gain)
        if gain == self.gain:
            return
        self.gain = gain
        for sid in [k for k in self.aliases if k not in self.loops]:
            for a in self.aliases.pop(sid):
                self._cmd(f"close {a}")
            self.turn.pop(sid, None)

    def pause(self, sid):
        for a in self.aliases.get(sid, ()):
            self._cmd(f"pause {a}")

    def resume(self, sid):
        for a in self.aliases.get(sid, ()):
            self._cmd(f"resume {a}")

    def stop(self, sid):
        for a in self.aliases.get(sid, ()):
            self._cmd(f"stop {a}")

    def close(self):
        for got in self.aliases.values():
            for a in got:
                self._cmd(f"close {a}")
        self.aliases, self.turn, self.loops = {}, {}, set()


class MacPlayer:
    """macOS NSSound. 소리마다 voices 개의 NSSound 를 만들어 돌려 씀"""

    def __init__(self):
        from AppKit import NSSound      # noqa: F401 (pyobjc 는 함수 안에서만)
        self.ok = True
        self.gain = 1.0
        self.loops = set()
        self.sounds = {}
        self.turn = {}
        self.bad = set()

    def opened(self, sid):
        return sid in self.sounds

    def open(self, sid, path, voices=1, loop=False):
        if sid in self.sounds or sid in self.bad:
            return
        from AppKit import NSSound
        got = []
        for _ in range(1 if loop else max(1, voices)):
            s = NSSound.alloc().initWithContentsOfFile_byReference_(str(path), True)
            if s is None:
                break
            if loop:
                s.setLoops_(True)
            else:
                s.setVolume_(float(self.gain))
            got.append(s)
        if not got:
            _log(f"열 수 없음: {path}")
            self.bad.add(sid)
            return
        self.sounds[sid], self.turn[sid] = got, 0
        if loop:
            self.loops.add(sid)

    def play(self, sid):
        got = self.sounds.get(sid)
        if not got:
            return
        i = self.turn[sid]
        self.turn[sid] = (i + 1) % len(got)
        got[i].stop()
        got[i].play()

    def loop(self, sid, volume=1.0):
        got = self.sounds.get(sid)
        if got:
            got[0].setVolume_(float(max(0.0, min(1.0, volume))))
            got[0].stop()
            got[0].play()

    def volume(self, sid, volume):
        got = self.sounds.get(sid)
        if got and sid in self.loops:
            got[0].setVolume_(float(max(0.0, min(1.0, volume))))

    def sfx_volume(self, gain):
        self.gain = _gain(gain)
        for sid, got in self.sounds.items():
            if sid not in self.loops:
                for s in got:
                    s.setVolume_(float(self.gain))

    def pause(self, sid):
        for s in self.sounds.get(sid, ()):
            s.pause()

    def resume(self, sid):
        for s in self.sounds.get(sid, ()):
            s.resume()

    def stop(self, sid):
        for s in self.sounds.get(sid, ()):
            s.stop()

    def close(self):
        for got in self.sounds.values():
            for s in got:
                s.stop()
        self.sounds, self.turn, self.loops = {}, {}, set()


class ThreadedPlayer:
    """다른 재생기를 소리 전용 스레드 하나에서 돌림. 부르는 쪽(화면 스레드)은 줄에 넣기만 하고 바로 돌아옴.
    make: 그 스레드에서 안쪽 재생기를 만드는 함수. 줄에서 STALE 초 넘게 기다린 효과음(play)은 늦었으므로 내지 않음."""
    STALE = 0.15

    def __init__(self, make, clock=time.monotonic):
        self.ok = True
        self.clock = clock
        self.jobs = queue.Queue()
        self.asked = {}                 # open 을 부탁한 소리 -> 배경음악인지 (opened 는 바로 답해야 해서 여기서 셈)
        self.inner = None
        self.thread = threading.Thread(target=self._run, args=(make,), name="ssalmeok-sound", daemon=True)
        self.thread.start()

    def _run(self, make):
        try:
            self.inner = make()
        except Exception as e:          # noqa: BLE001 (소리는 없어도 게임은 돌아야 함)
            _log(f"재생기를 만들 수 없음: {e!r}")
            self.inner = NullPlayer()
        while True:
            at, name, args = self.jobs.get()
            if name == "_wait":
                args[0].set()
                continue
            if name == "play" and self.clock() - at > self.STALE:
                continue
            try:
                getattr(self.inner, name)(*args)
            except Exception as e:      # noqa: BLE001
                _log(f"{name}{args!r} 실패: {e!r}")

    def _put(self, name, *args):
        self.jobs.put((self.clock(), name, args))

    def opened(self, sid):
        return sid in self.asked

    def open(self, sid, path, voices=1, loop=False):
        if sid not in self.asked:
            self.asked[sid] = bool(loop)
            self._put("open", sid, path, voices, loop)

    def play(self, sid):
        self._put("play", sid)

    def loop(self, sid, volume=1.0):
        self._put("loop", sid, volume)

    def pause(self, sid):
        self._put("pause", sid)

    def resume(self, sid):
        self._put("resume", sid)

    def stop(self, sid):
        self._put("stop", sid)

    def volume(self, sid, volume):
        self._put("volume", sid, volume)

    def sfx_volume(self, gain):
        """안쪽 재생기가 효과음을 닫으므로 여기서도 잊음 (다음에 낼 때 다시 열게)"""
        self.asked = {k: v for k, v in self.asked.items() if v}
        self._put("sfx_volume", gain)

    def close(self):
        self.asked = {}
        self._put("close")

    def wait(self, timeout=2.0):
        """줄에 넣은 일을 다 할 때까지 기다림 (시험용). 다 했으면 True"""
        done = threading.Event()
        self.jobs.put((self.clock(), "_wait", (done,)))
        return done.wait(timeout)


def make_player(qt_platform=""):
    """운영체제에 맞는 재생기. 화면 없는 Qt 플랫폼이거나 만들 수 없으면 NullPlayer"""
    if qt_platform in HEADLESS:
        return NullPlayer()
    try:
        if sys.platform == "win32":
            return ThreadedPlayer(MciPlayer)
        if sys.platform == "darwin":
            return MacPlayer()
    except Exception as e:      # noqa: BLE001 (소리는 없어도 게임은 돌아야 함)
        _log(f"재생기를 만들 수 없음: {e!r}")
    return NullPlayer()
