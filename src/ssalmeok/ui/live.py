"""쌀먹 Qt - 실시간 초인종 (ADR 0006 2단계, docs/adr/0006-실시간-연결.md 의 "목록").
OnlineService 가 LiveLink 하나를 갖고(online.live), PetSync·ArcadeService 는 그것의 시그널만 받습니다.
실시간 연결은 '바뀌었다'는 알림만 줍니다. 받는 쪽은 지금처럼 REST 로 다시 읽고, 알림 내용은 믿지 않습니다
(정책 번호가 이미 아는 번호와 같으면 묻지 않는 것만 씀: 틀린 알림이어도 생기는 일은 1분이 아니라 10분 뒤 확인뿐).

채널 (supabase/migrations/20261224000000_realtime.sql):
- 'policy' (비공개, 로그인 없이 받기만): 정책 번호가 바뀌면 event 'policy' {version} → rang("policy", 번호)
- 'user:<내 id>' (비공개, 로그인한 본인만): 프로필을 받은 뒤 엶. 역할마다 받는 표 바뀜이 다릅니다 (요금: ADR "요금제 상한").
  - 같이 치는 기기(HELPER): saves (주 기기가 올림·켜 있음) → rang("saves")
  - 주 기기(MAIN): press_inbox (같이 치는 기기가 보냄) → rang("inbox"). 주 기기는 saves 를 듣지 않습니다 (자기 touch 가 30초마다 옴)
  - 그 밖(WATCH: 충돌 고르기·더 새 버전 등): 표 바뀜 없이 우편·Presence 만
  - 어느 역할이든 event 'mail' {kind} → rang("mail", kind), Presence(키 = 기기 id)로 이 기기를 알림 {device, name, role, app}
  역할이 바뀌면(같이 치기 ↔ 주 기기) 채널에서 나와 새 구독으로 다시 들어갑니다. 로그아웃·다른 계정이면 나옵니다.
- Presence 는 빨리 알아채는 데만 씁니다 (진실은 REST 의 touch_save 와 updated_at 120초 규칙, ADR "기각한 대안"):
  - 같이 치는 기기: 주 기기(role main)가 Presence 에서 빠지면 rang("presence", "main_gone"): 바로 saves 를 한 번 읽고,
    그 뒤 주 기기가 돌아올 때까지는 알림 중에도 원래 간격(20초)으로 읽어 이어 받기가 늦어지지 않게 함 (main_gone).
  - 주 기기: 다른 기기가 주 기기로 나타나면 rang("presence", "other_main"): 바로 touch 로 이어 받겼는지 확인.
- live_changed(종류, 살아 있는지): 종류 "policy" / "user". 살아나면 받는 쪽이 한 번 REST 로 읽어 끊긴 사이 놓친 것을 메우고,
  알림 중 조회 간격(10분·2분)으로 늘립니다. 끊기면 원래 간격으로 돌아갑니다.
연결이 안 되면(오프라인, 닫힌 주소, 서버 상한) 아무 알림도 없고 모든 것이 예전 주기 조회 그대로입니다.
끌 때 close() 는 연결 닫기를 다른 스레드에 맡기고 길어도 CLOSE_WAIT_S 만 기다립니다."""
import random
import threading

from PySide6.QtCore import QObject, QTimer, Signal

from ssalmeok.net.realtime import CONNECTED, JOINED, presence_apply, socket_url
from ssalmeok.update.version import VERSION
from ssalmeok.view.online import CONFLICT, OTHER_DEVICE, OUTDATED

POLICY_CHANNEL = "policy"
USER_PREFIX = "user:"
MAIN, HELPER, WATCH = "main", "helper", "watch"     # 사용자 채널의 역할 (Presence 의 role 과 같음)
POLICY, USER = "policy", "user"                     # live_changed 의 종류
KEEP = object()
BELL_MS = 300                   # 내 기록 알림(saves·press_inbox·Presence)을 모으는 시간
RETRY_MS = 1000                 # 할 일이 바빠(동기화 중) 못 했으면 다시 해 볼 간격
BELL_TRIES = 30                 # 그렇게 다시 해 보는 횟수 (넘으면 다음 주기 조회에 맡김)
CLOSE_WAIT_S = 0.5              # 끌 때 연결 닫기를 기다리는 최대 시간 (앱 끄기를 늦추지 않게)


def default_factory(client):
    """진짜 연결: client(net.client.Client)의 주소·공개 키로 RealtimeBridge 를 만드는 함수. 주소가 이상하면 None (실시간 끔)"""
    try:
        url = socket_url(client.url, client.key)
    except (ValueError, AttributeError, TypeError):
        return None

    def make(token):
        from ssalmeok.ui.realtime import RealtimeBridge
        return RealtimeBridge(token=token, url=url)
    return make


def token_reader(auth):
    """클라이언트 스레드가 부르는 access token 함수. auth(net.auth.Auth, Qt 없음)만 붙잡습니다 (이슈 #120):
    LiveLink 의 메서드를 넘기면 클라이언트 스레드가 LiveLink → OnlineService → Controller 를 붙잡아, 그 객체들이
    화면 스레드가 아닌 곳에서 지워질 수 있음. 새로 받지는 않음: REST 쪽이 늘 새로 받아 둠"""
    def read():
        s = getattr(auth, "session", None)
        return getattr(s, "access_token", None) or None
    return read


class Bell(QObject):
    """초인종 하나: ring() 이 몰려도 delay(+흔들기) 뒤 한 번 fn() 을 부릅니다. fn 이 False 를 돌려주면(바빠서 못 함)
    RETRY_MS 뒤 다시 (BELL_TRIES 번까지). spread_ms: 모든 앱이 같은 순간 서버를 부르지 않게 0~이만큼 더 기다림"""

    def __init__(self, fn, delay_ms=BELL_MS, spread_ms=0, parent=None, rng=random.random):
        super().__init__(parent)
        self.fn = fn
        self.delay_ms = delay_ms
        self.spread_ms = spread_ms
        self.rng = rng
        self.tries = 0
        self.rings = 0                  # 부른 수 (확인용)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._fire)

    @property
    def pending(self):
        return self.timer.isActive()

    def ring(self):
        if self.timer.isActive():
            return
        self.tries = 0
        self.timer.start(self.delay_ms + int(self.rng() * self.spread_ms))

    def _fire(self):
        self.rings += 1
        try:
            done = self.fn()
        except Exception:
            done = True
        if done is False and self.tries < BELL_TRIES:
            self.tries += 1
            self.timer.start(RETRY_MS)

    def stop(self):
        self.timer.stop()


class LiveLink(QObject):
    rang = Signal(str, object)          # (종류, 내용): policy(번호 또는 None) / mail(kind) / saves / inbox / presence(글)
    live_changed = Signal(str, bool)    # (POLICY / USER, 살아 있는지)

    def __init__(self, online, factory=None, parent=None):
        """online: OnlineService (로그인·역할·기기 id 를 읽음). factory(token) -> RealtimeBridge 같은 것, None 이면 실시간을 쓰지 않음"""
        super().__init__(parent if parent is not None else online)
        self.online = online
        self.factory = factory
        self.bridge = None
        self.closed = False
        self.state = None               # 연결 상태 (net.realtime 의 CONNECTED 등)
        self.joined = set()             # 들어가 있는 채널 이름
        self.user_name = None           # 연 사용자 채널 이름 ("user:<id>")
        self.user_role = None           # 그 채널의 역할 (MAIN / HELPER / WATCH)
        self.user_ch = None
        self.devices = {}               # Presence {키: [meta]}
        self._mains = set()             # Presence 에 보이는 다른 주 기기 키
        self.main_gone = False          # 같이 치는 기기: Presence 에서 주 기기가 빠졌고 아직 돌아오지 않음
        self._last_token = None         # 마지막으로 연결에 알린 access token (바뀌면 들어간 채널에 다시 알림)
        self._reader = None             # 연결(클라이언트 스레드)에 넘기는 토큰 함수 (token_reader)

    # ----- 읽기 -----
    @property
    def enabled(self):
        return self.bridge is not None and not self.closed

    def _alive(self, name):
        return self.enabled and self.state == CONNECTED and name is not None and name in self.joined

    @property
    def policy_live(self):
        return self._alive(POLICY_CHANNEL)

    @property
    def user_live(self):
        return self._alive(self.user_name)

    @property
    def saves_live(self):
        """같이 치는 기기의 saves 알림이 살아 있음"""
        return self.user_live and self.user_role == HELPER

    @property
    def inbox_live(self):
        """주 기기의 press_inbox 알림이 살아 있음"""
        return self.user_live and self.user_role == MAIN

    def _token(self):
        """지금 access token (화면 스레드에서 부름). 연결에는 이 메서드가 아니라 token_reader 를 넘깁니다"""
        s = getattr(self.online.auth, "session", None)
        return getattr(s, "access_token", None) or None

    def _device(self):
        engine = getattr(self.online, "_sync", None)
        return engine.device_id if engine is not None else None

    # ----- 켜고 끄기 -----
    def start(self):
        """연결을 시작하고 정책 채널에 들어갑니다 (로그인과 상관없이). 실시간을 쓰지 않으면 아무 일도 없음"""
        if self.closed or self.bridge is not None or self.factory is None:
            return self
        self._reader = token_reader(getattr(self.online, "auth", None))
        try:
            bridge = self.factory(self._reader)
        except Exception:
            bridge = None
        if bridge is None:
            return self
        try:
            if bridge.parent() is None:
                bridge.setParent(self)  # 다리는 이 객체와 함께 화면 스레드에서 지워짐 (파이썬 GC 가 다른 스레드에서 지우지 않게, 이슈 #120)
        except (AttributeError, RuntimeError, TypeError):
            pass
        self.bridge = bridge
        bridge.state_changed.connect(self._on_state)
        bridge.channel_status.connect(self._on_status)
        bridge.broadcast.connect(self._on_broadcast)
        bridge.change.connect(self._on_change)
        bridge.presence.connect(self._on_presence)
        bridge.open_channel(POLICY_CHANNEL, private=True)
        self._last_token = self._token()
        bridge.start()
        self.update()
        return self

    def refresh_token(self):
        """로그인·토큰 새로 받기·로그아웃 뒤: 토큰이 바뀌었으면 들어가 있는 채널에 새 토큰을 알립니다
        (OnlineService 가 상태가 바뀔 때와 5초마다 부름. 같은 토큰이면 아무것도 보내지 않음)"""
        if not self.enabled:
            return
        token = self._token()
        if token == self._last_token:
            return
        self._last_token = token
        try:
            self.bridge.set_token(self._reader)  # 함수로 넘김: 다시 들어갈 때도 그때 토큰을 읽음
        except Exception:
            pass

    def close(self, wait=CLOSE_WAIT_S):
        """끌 때: 연결 닫기를 다른 스레드에 맡기고 길어도 wait 초만 기다립니다 (프로세스가 끝나면 어차피 닫힘)"""
        if self.closed:
            return
        was = (self.policy_live, self.user_live)
        self.closed = True
        bridge, self.bridge = self.bridge, None
        self.joined.clear()
        if bridge is not None:
            try:
                bridge.silence()        # 늦게 끝나는 연결 시도가 지워진 이 객체로 시그널을 보내지 않게 (먼저, 화면 스레드에서)
            except Exception:
                pass
            # 닫는 스레드는 클라이언트만 붙잡음: 다리(QObject)의 마지막 참조를 이 스레드가 놓아 여기서 지워지지 않게 (이슈 #120)
            closer = getattr(bridge, "client", bridge)
            t = threading.Thread(target=closer.close, args=(1.0,), name="ssalmeok-realtime-close", daemon=True)
            t.start()
            t.join(max(0.0, wait))
        if was[0]:
            self.live_changed.emit(POLICY, False)
        if was[1]:
            self.live_changed.emit(USER, False)

    # ----- 사용자 채널 -----
    def _want(self):
        """지금 열어야 할 사용자 채널 (이름, 역할), 닫아야 하면 None, 그대로 두면 KEEP"""
        on = self.online
        if not on.logged_in or on.profile is None or self._device() is None:
            return None
        uid = on.auth.user_id
        if not uid:
            return None
        name = USER_PREFIX + str(uid)
        if on.helping:
            return name, HELPER
        if on.started:
            return name, MAIN
        if name == self.user_name:      # 다시 판단하는 중 (켤 때 판단·동기화): 끝날 때까지 그대로
            return KEEP
        if on.status in (CONFLICT, OUTDATED, OTHER_DEVICE):
            return name, WATCH          # 오래 머무는 상태: 우편·Presence 는 받음
        return KEEP                     # 켤 때 판단 중: 역할이 정해지면 엶 (두 번 들어가지 않게)

    def update(self):
        """OnlineService 의 상태가 바뀔 때마다 부름: 사용자 채널을 열고 닫거나 역할을 바꿉니다"""
        if not self.enabled:
            return
        self.refresh_token()
        want = self._want()
        if want is KEEP:
            return
        if want is None:
            self._leave_user()
            return
        if want == (self.user_name, self.user_role):
            return
        self._leave_user()
        self._open_user(*want)

    def _open_user(self, name, role):
        uid = name[len(USER_PREFIX):]
        filt = f"user_id=eq.{uid}"
        dev = self._device()
        if role == HELPER:
            ch = self.bridge.watch(name, "saves", filt, private=True, presence=dev)
        elif role == MAIN:
            ch = self.bridge.watch(name, "press_inbox", filt, private=True, presence=dev)
        else:
            ch = self.bridge.open_channel(name, private=True, presence=dev)
        self.user_name, self.user_role, self.user_ch = name, role, ch
        self.devices = {}
        self._mains = set()
        self.main_gone = False

    def _leave_user(self):
        if self.user_ch is None and self.user_name is None:
            return
        was = self.user_live
        ch, name = self.user_ch, self.user_name
        self.user_ch = self.user_name = self.user_role = None
        self.devices = {}
        self._mains = set()
        self.main_gone = False
        if name is not None:
            self.joined.discard(name)
        if ch is not None:
            try:
                ch.leave()
            except Exception:
                pass
        if was:
            self.live_changed.emit(USER, False)

    def _track(self):
        ch = self.user_ch
        if ch is None:
            return
        meta = {"device": self._device(), "name": str(getattr(getattr(self.online, "_sync", None), "device_name", "")
                                                      or ""),
                "role": self.user_role, "app": VERSION}
        try:
            ch.track(meta)
        except Exception:
            pass

    # ----- 연결 알림 (화면 스레드) -----
    def _kind(self, name):
        if name == POLICY_CHANNEL:
            return POLICY
        if name is not None and name == self.user_name:
            return USER
        return None

    def _on_state(self, state, reason):
        if self.closed:
            return
        was = (self.policy_live, self.user_live)
        self.state = state
        if state != CONNECTED:
            self.joined.clear()
        self._emit_live(was)

    def _emit_live(self, was):
        now = (self.policy_live, self.user_live)
        if now[0] != was[0]:
            self.live_changed.emit(POLICY, now[0])
        if now[1] != was[1]:
            self.live_changed.emit(USER, now[1])

    def _on_status(self, name, status, reason):
        if self.closed or self._kind(name) is None:
            return                      # 예전 사용자 채널의 늦은 알림
        was = (self.policy_live, self.user_live)
        if status == JOINED:
            self.joined.add(name)
            if name == self.user_name:
                self._track()           # Presence 는 연결마다 다시 알려야 함
        else:
            self.joined.discard(name)
        self._emit_live(was)

    def _on_broadcast(self, name, event, payload):
        if self.closed:
            return
        kind = self._kind(name)
        p = payload if isinstance(payload, dict) else {}
        if kind == POLICY and event == "policy":
            v = p.get("version")
            self.rang.emit("policy", v if isinstance(v, int) and not isinstance(v, bool) else None)
        elif kind == USER and event == "mail":
            self.rang.emit("mail", str(p.get("kind") or ""))

    def _on_change(self, name, change):
        if self.closed or self._kind(name) != USER:
            return
        table = getattr(change, "table", None)
        if table == "saves" and self.user_role == HELPER:
            self.rang.emit("saves", None)
        elif table == "press_inbox" and self.user_role == MAIN:
            self.rang.emit("inbox", None)

    def _on_presence(self, name, kind, payload):
        if self.closed or self._kind(name) != USER:
            return
        self.devices = presence_apply(self.devices, kind, payload)
        me = self._device()
        mains = {k for k, metas in self.devices.items()
                 if k != me and any(m.get("role") == MAIN and m.get("device") != me for m in metas)}
        if self.user_role == HELPER:
            if self._mains and not mains:
                self.main_gone = True
                self.rang.emit("presence", "main_gone")
            elif mains and self.main_gone:
                self.main_gone = False
                self.rang.emit("presence", "main_back")
        elif self.user_role == MAIN and mains - self._mains:
            self.rang.emit("presence", "other_main")
        self._mains = mains
