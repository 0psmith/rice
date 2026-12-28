"""오락실 소리 흐름 (설계 docs/plans/2026-12-21-오락실-소리.md)

ArcadeSound 하나가 ctl 에 붙어(ensure) 설정 arcade_sound 를 따릅니다. 꺼져 있거나 재생기가 없으면 아무것도 하지 않고,
끄면 곡을 멈추고 열어 둔 장치를 모두 닫습니다. 소리 목록·쿨다운·화면별 곡은 view/sound.py, 재생은 platform/sound.py.

- sfx(id): 효과음 (쿨다운 안이거나 멈춘 동안(hold)은 내지 않음, 처음 낼 때 염)
- music(id 또는 None): 지금 화면의 곡. 같은 곡이면 그대로 둠
- hold(True/False, 까닭): 판을 멈춤("game")·창이 숨음("window") -> 곡을 잠시 멈추고 효과음을 내지 않음. 까닭이 모두 풀려야 다시 냄
- prepare(게임 id): 판을 시작할 때 그 게임 효과음을 미리 열어 둠 (판 중에 여는 시간이 없게)
- 크기: 설정 arcade_sfx_volume·arcade_music_volume(%)을 따름. %는 dB 곡선 gain_of 로 진폭 배수가 됨.
  효과음 0%면 내지 않음, 배경음악은 곡마다 크기(MUSIC) × gain_of(설정).
  sample(): 설정 창에서 효과음 크기를 바꾸면 한 번 들려 줌, preview_music(%): 슬라이더를 끄는 동안 곡 크기만 바꿔 봄
- close(): 오락실 창을 닫음 -> 곡을 잊고 장치를 닫음"""
import time

from PySide6.QtCore import QObject
from PySide6.QtGui import QGuiApplication

from ssalmeok.paths import resource_path
from ssalmeok.platform.sound import make_player
from ssalmeok.view.sound import KEY, MUSIC, MUSIC_VOL_KEY, SFX, SFX_VOL_KEY, Gate, event_sounds, gain_of, volume_of

COMMON = ("ui_pick", "ui_start", "pause", "over", "best")
PREFIX = {"word_rain": "wr_", "whack": "wh_", "night_farm": "nf_", "day_field": "df_", "garden": "gd_", "crate": "ct_"}


def sfx(view, sid):
    """게임 화면이 효과음을 냄 (창이 view.sound 를 넣어 주지 않았으면(시험 등) 아무것도 안 함)"""
    snd = getattr(view, "sound", None)
    if snd is not None:
        snd.sfx(sid)


def events(view, game, evs):
    """게임 규칙이 돌려준 일 목록의 효과음 (view/sound.py 의 event_sounds)"""
    snd = getattr(view, "sound", None)
    if snd is not None and evs:
        for sid in event_sounds(game, evs):
            snd.sfx(sid)


def hold(view, on):
    """판을 멈춤 / 이어 함·그만둠"""
    snd = getattr(view, "sound", None)
    if snd is not None:
        snd.hold(on, "game")


def ensure(ctl):
    """ctl 에 붙은 ArcadeSound (없으면 만듦)"""
    snd = ctl.findChild(ArcadeSound)
    if snd is None:
        snd = ArcadeSound(ctl)
    return snd


class ArcadeSound(QObject):
    def __init__(self, ctl, player=None, clock=time.monotonic):
        super().__init__(ctl)
        self.ctl = ctl
        self._player = player
        self.gate = Gate(clock)
        self.track = None               # 지금 화면의 곡
        self.playing = None             # 재생기에 틀어 둔 곡 (멈춰 있을 수 있음)
        self.paused = False
        self.holds = set()             # 멈춘 까닭 ("game", "window")
        self.sfx_gain = 1.0             # 재생기에 알린 효과음 크기 (재생기 처음 값 1)
        self.music_gain = None          # 지금 곡에 쓴 배경음악 크기 (설정 %, 끄는 동안 미리 보기 값)
        ctl.changed.connect(self.on_changed)

    @property
    def player(self):
        if self._player is None:
            self._player = make_player(QGuiApplication.platformName())
        return self._player

    def available(self):
        """이 컴퓨터에서 소리를 낼 수 있는지 (화면 없는 실행이나 장치가 없으면 False)"""
        return bool(self.player.ok)

    def enabled(self):
        return self.ctl.switch(KEY) and self.available()

    def _open(self, sid):
        if not self.player.opened(sid):
            loop = sid in MUSIC
            self.player.open(sid, resource_path(f"sounds/{sid}.wav"), 1 if loop else SFX[sid][1], loop)

    def _volume(self, key):
        return volume_of(self.ctl.settings, key)

    def _sfx_target(self):
        return gain_of(self._volume(SFX_VOL_KEY))

    def _apply_sfx_gain(self):
        gain = self._sfx_target()
        if gain != self.sfx_gain:
            self.sfx_gain = gain
            self.player.sfx_volume(gain)

    def _music_level(self, sid, pct):
        return MUSIC[sid] * gain_of(pct)

    def prepare(self, game):
        if not self.enabled():
            return
        self._apply_sfx_gain()
        pre = PREFIX.get(game)
        for sid in SFX:
            if sid in COMMON or (pre and sid.startswith(pre)):
                self._open(sid)

    def sfx(self, sid):
        if sid not in SFX or self.holds:
            return
        self._play(sid)

    def _play(self, sid):
        if not self.enabled() or self._volume(SFX_VOL_KEY) <= 0 or not self.gate.allow(sid):
            return
        self._apply_sfx_gain()
        self._open(sid)
        self.player.play(sid)

    def sample(self):
        """효과음 크기를 들려 줌 (오락실 창이 숨어 있어도, 음소거면 없음)"""
        self._play("ui_start")

    def preview_music(self, pct):
        """배경음악 크기 슬라이더를 끄는 중: 곡 크기만 바꿔 봄 (저장 안 함). None 이면 저장한 값으로"""
        if self.playing is None or not self.enabled():
            return
        pct = self._volume(MUSIC_VOL_KEY) if pct is None else pct
        if pct != self.music_gain:
            self.music_gain = pct
            self.player.volume(self.playing, self._music_level(self.playing, pct))

    def music(self, sid):
        self.track = sid if sid in MUSIC else None
        self._sync()

    def hold(self, on, why=""):
        if on:
            self.holds.add(why)
        else:
            self.holds.discard(why)
        self._sync()

    def _stop(self):
        if self.playing is not None:
            self.player.stop(self.playing)
        self.playing, self.paused = None, False

    def _sync(self):
        if not self.enabled():
            self._stop()
            return
        if self.playing is not None and self.playing != self.track:
            self._stop()
        if self.track is None:
            return
        if self.holds:
            if self.playing is not None and not self.paused:
                self.player.pause(self.playing)
                self.paused = True
            return
        if self.playing is None:
            self._open(self.track)
            self.music_gain = self._volume(MUSIC_VOL_KEY)
            self.player.loop(self.track, self._music_level(self.track, self.music_gain))
            self.playing = self.track
        elif self.paused:
            self.player.resume(self.playing)
            self.paused = False

    def on_changed(self, kinds):
        if "settings" not in kinds and "all" not in kinds:
            return
        if self.enabled():
            self._sync()
            if self.sfx_gain != self._sfx_target():
                self._apply_sfx_gain()
            self.preview_music(None)
        elif self._player is not None:
            self._stop()
            self.player.close()

    def close(self):
        self.track = None
        self._stop()
        self.holds = set()
        if self._player is not None:
            self.player.close()
