"""쌀먹 Qt - 실시간 알림을 화면 스레드로 넘기는 얇은 층 (docs/adr/0006-실시간-연결.md).
net/realtime.py 의 RealtimeClient 하나를 갖고, 클라이언트 스레드에서 불린 콜백을 Qt 시그널로 다시 보냅니다.
이 객체는 화면 스레드에 있으므로, 다른 스레드에서 emit 한 시그널은 Qt 가 받는 쪽(화면 스레드)에서 차례로 부릅니다 (queued).
- state_changed(state, reason): 연결 상태 (connected / disconnected / failed / closed ...). connected 가 아니면 주기 조회로.
- channel_status(이름, status, reason): 채널마다 joined / error / left. joined 가 되면 받는 쪽은 한 번 REST 로 다시 읽음.
- change(이름, Change): postgres_changes 알림 (바뀌었다는 것만 믿고, 내용은 REST 로 다시 읽음).
- broadcast(이름, event, payload), presence(이름, "state"|"diff", payload): 나중 기능(대전 등)용.
앱에서는 ui/live.py 의 LiveLink(OnlineService.live)가 하나 만들어 채널을 열고 닫습니다 (2단계)."""
import sys
import threading
import time
import weakref

from PySide6.QtCore import QObject, Signal

from ssalmeok.net.realtime import CONNECTED, RealtimeClient


def _log(msg):
    """조용한 기록: exe 에서는 qt_log.txt 로 갑니다 (platform/log.py 가 stderr 를 돌려 둠). 토큰·키는 오지 않음"""
    try:
        print(f"[실시간 {time.strftime('%H:%M:%S')}] {msg}", file=sys.stderr)
    except Exception:
        pass


class _Relay:
    """클라이언트 스레드가 부르는 콜백이 닿는 곳 (이슈 #120). 다리(QObject)는 약한 참조로만 가리킵니다.
    클라이언트(스레드)가 다리를 강하게 붙잡으면 다리 ↔ 클라이언트가 순환 참조가 되어, 파이썬 GC 가 그 고리를 아무 스레드
    (연결 시도 중인 다른 클라이언트 스레드 등)에서나 치우면서 다리를 화면 스레드가 아닌 곳에서 지웁니다. QObject 를 다른
    스레드에서 지우면 화면 스레드가 그 객체로 가는 일(줄에 넣은 시그널)을 처리하다 지워진 메모리를 읽어 프로그램이 죽습니다
    (access violation). 그래서 클라이언트에는 이 작은 객체만 주고, 이 객체에서는 어떤 QObject 에도 강하게 닿지 않습니다."""

    def __init__(self, bridge):
        self._ref = weakref.ref(bridge)
        self._lock = threading.Lock()   # emit(클라이언트 스레드)과 cut(화면 스레드)이 겹치지 않게 (겹치면 드물게 죽음, 이슈 #96)

    def cut(self):
        """화면 스레드에서: 이제부터 아무 시그널도 보내지 않음. 돌아오면 클라이언트 스레드는 다리를 붙잡고 있지 않음"""
        with self._lock:
            self._ref = None

    @property
    def cut_off(self):
        return self._ref is None

    def emit(self, name, *args):
        """시그널 name 을 보냄 (클라이언트 스레드). 잠깐 얻은 다리 참조는 잠금 안에서 놓습니다:
        cut 뒤 화면 스레드가 다리를 놓을 때, 마지막 참조가 이 스레드에 남아 여기서 지워지는 일이 없게"""
        with self._lock:
            bridge = self._ref() if self._ref is not None else None
            if bridge is None:          # 닫는 중이거나 이미 지워짐
                return
            try:
                getattr(bridge, name).emit(*args)   # 다른 스레드로 가는 시그널: 일을 줄에 넣기만 해서 금방 끝남
            except RuntimeError:        # 프로그램이 끝나며 이 객체가 먼저 사라짐
                pass
            finally:
                bridge = None

    # 클라이언트에 넘기는 콜백들 (다리가 아니라 이 객체를 붙잡음)
    def on_state(self, state, reason):
        self.emit("state_changed", state or "", reason or "")

    def channel(self, name):
        """채널 콜백들 (채널을 만들 때 넘겨 들어가기 전에 붙음)"""
        return {"on_status": lambda status, reason: self.emit("channel_status", name, status or "", reason or ""),
                "on_broadcast": lambda event, payload: self.emit("broadcast", name, event or "", payload),
                "on_presence": lambda kind, payload: self.emit("presence", name, kind, payload)}

    def change(self, name):
        return lambda c: self.emit("change", name, c)


class RealtimeBridge(QObject):
    state_changed = Signal(str, str)
    channel_status = Signal(str, str, str)
    change = Signal(str, object)
    broadcast = Signal(str, str, object)
    presence = Signal(str, str, object)

    def __init__(self, parent=None, client=None, token=None, **kwargs):
        """client: 테스트용 RealtimeClient (생략하면 새로 만듦). token: 글자나 함수(클라이언트 스레드에서 부름: QObject 의 메서드를
        넘기지 않습니다, 이슈 #120). kwargs 는 RealtimeClient 로.
        parent 를 주면 다리는 그 부모와 함께 화면 스레드에서 지워집니다 (LiveLink 는 자기를 부모로 둠)."""
        super().__init__(parent)
        kwargs.setdefault("log", _log)
        self._relay = _Relay(self)
        self.client = client or RealtimeClient(token=token, **kwargs)
        self.client.on_state = self._relay.on_state
        # 닫지 않고 다리가 사라지면(부모와 함께 지워짐) 받을 곳이 없으니 연결도 멈춤 (스레드가 계속 다시 연결하며 남지 않게)
        weakref.finalize(self, self.client.close, 0)
        self.state = None
        self.reason = None
        self.state_changed.connect(self._remember)

    @property
    def silent(self):
        """silence() 뒤로는 클라이언트 스레드가 아무 시그널도 보내지 않음"""
        return self._relay.cut_off

    # ----- 화면 스레드에서 부름 -----
    @property
    def connected(self):
        return self.client.state == CONNECTED

    def start(self):
        self.client.start()
        return self

    def _remember(self, state, reason):
        self.state, self.reason = state, reason

    def watch(self, name, table, filter=None, event="*", select=None, private=False, broadcast=None, presence=None):
        """표 바뀜 알림을 채널 name 에 더함. 알림은 change(name, Change) 시그널로 옴.
        broadcast / presence 는 새 채널일 때 같이 켬 (같은 채널에서 Broadcast·Presence 도 받음)"""
        return self.client.subscribe_changes(name, table, filter, self._relay.change(name),
                                             event=event, select=select, private=private, broadcast=broadcast,
                                             presence=presence, **self._relay.channel(name))

    def open_channel(self, name, broadcast=None, presence=None, private=False):
        """Broadcast/Presence 채널 (나중 기능용). 알림은 broadcast / presence 시그널로 옴"""
        return self.client.channel(name, broadcast=broadcast, presence=presence, private=private,
                                   **self._relay.channel(name))

    def set_token(self, token):
        self.client.set_token(token)

    def silence(self):
        """화면 스레드에서: 이제부터 시그널을 보내지 않고, 이 객체 시그널에 붙은 받는 쪽을 모두 뗍니다.
        닫기(close)는 다른 스레드에서 오래 걸릴 수 있어(닿지 않는 주소에 연결 중), 그 사이 받는 쪽(LiveLink 등)이
        지워져도 클라이언트 스레드가 그쪽으로 시그널을 보내지 않게 먼저 부릅니다."""
        self._relay.cut()
        for sig in (self.state_changed, self.channel_status, self.change, self.broadcast, self.presence):
            try:
                sig.disconnect()
            except (RuntimeError, TypeError):
                pass

    def close(self, timeout=2.0):
        self.client.close(timeout)
