"""쌀먹 - 실시간 알림 (Supabase Realtime 웹소켓, Qt 없음). 결정과 프로토콜: docs/adr/0006-실시간-연결.md
- 실시간 연결은 '바뀌었다는 알림(초인종)'만 받습니다. 받는 것은 지금처럼 REST 로 다시 읽습니다. 그래서 알림을 놓쳐도
  기록이 틀어지지 않고, 연결이 끊기거나 서버가 받아 주지 않으면(too_many_connections 등) 화면이 예전 주기 조회로 돌아갑니다.
- 프로토콜: Phoenix 채널 (vsn 1.0.0, 글자 프레임 하나에 JSON {topic, event, payload, ref, join_ref}).
  주소 wss://<프로젝트>.supabase.co/realtime/v1/websocket?apikey=<공개 키>&vsn=1.0.0
  - 채널 들어가기: topic "realtime:<이름>", event phx_join, payload {config: {broadcast, presence, postgres_changes, private},
    access_token}. 답은 phx_reply {status: ok|error, response: {postgres_changes: [{id, event, schema, table, filter}]}}
    또는 {status: error, response: {reason: "<오류 코드>: <글>"}}.
  - 하트비트: topic "phoenix", event heartbeat, payload {} 를 HEARTBEAT_S(25초)마다. 다음 차례까지 답이 없으면 끊긴 것으로 봄.
  - 토큰 갱신: 들어간 채널마다 event access_token, payload {access_token}. 답은 없음 (틀리면 system 오류와 phx_close).
  - 표 바뀜: event postgres_changes, payload {ids: [구독 id], data: {schema, table, type, record, old_record,
    commit_timestamp, columns, errors}}. RLS 가 그대로 걸려 본인 줄만 옵니다.
  - Broadcast/Presence: event broadcast {type, event, payload}, presence_state / presence_diff. 대전 같은 기능이 나중에 씀.
- 이 모듈은 스레드 하나(RealtimeClient)에서 연결·하트비트·다시 연결(지수 대기 + 흔들기, 최대 BACKOFF_CAP_S)을 하고,
  알림은 그 스레드에서 콜백으로 부릅니다. 화면 스레드로 넘기는 것은 ui/realtime.py 의 몫입니다.
- 토큰(access token)과 공개 키는 어디에도 적지 않습니다 (로그에는 상태·이유·채널 이름만).
- 웹소켓은 websockets 라이브러리(sync 클라이언트)를 씁니다. net/ 의 표준 라이브러리 원칙에서 이것만 예외입니다 (ADR 0006)."""
import json
import queue
import random
import threading
import time
import urllib.parse
from dataclasses import dataclass, field

from websockets.exceptions import ConnectionClosed, InvalidStatus, InvalidURI
from websockets.sync.client import connect as ws_connect

from ssalmeok.net import config, tls
from ssalmeok.update.version import VERSION

VSN = "1.0.0"
PATH = "/realtime/v1/websocket"
USER_AGENT = f"ssalmeok/{VERSION}"
HEARTBEAT_S = 25.0              # 하트비트 간격 (서버는 늦어도 25~30초마다 바람)
JOIN_TIMEOUT_S = 10.0           # 채널 들어가기 답을 기다리는 시간. 넘으면 다시 들어감
OPEN_TIMEOUT_S = 10.0           # 웹소켓 연결(TLS·업그레이드 포함)을 기다리는 시간
BACKOFF_BASE_S = 1.0            # 다시 연결 대기: 1, 2, 4, ... 초 (흔들기로 절반~전부)
BACKOFF_CAP_S = 60.0            # 다시 연결 대기 상한
FULL_WAIT_S = 300.0             # 접속 상한(too_many_connections)이면 적어도 이만큼 쉼 (서버에 몰려들지 않게)
STABLE_S = 30.0                 # 채널이 이만큼 멀쩡히 붙어 있었을 때만 다시 들어가기 대기를 처음부터 셈
AUTH_STRIKES = 3                # 권한(auth)으로 이만큼 이어 거절되면 접속 상한처럼 FULL_WAIT_S 쉼
POLL_S = 0.25                   # 받기를 기다리는 한 번의 시간 (보낼 일·멈춤을 이 간격으로 봄)
MAX_SIZE = 2 * 1024 * 1024      # 받는 한 메시지 상한 (postgres_changes 는 서버에서 1MB 까지)

# 연결 상태 (on_state(state, reason))
CONNECTING = "connecting"
CONNECTED = "connected"
DISCONNECTED = "disconnected"   # 붙어 있다가 끊김: 곧 다시 연결
FAILED = "failed"               # 연결하지 못함·서버가 받아 주지 않음: 대기 뒤 다시 해 봄
CLOSED = "closed"               # close() 로 멈춤

# 채널 상태 (on_status(status, reason))
JOINING = "joining"
JOINED = "joined"               # 들어감. 그 사이 놓친 알림이 있을 수 있으니 받는 쪽은 한 번 REST 로 다시 읽음
CHANNEL_ERROR = "error"         # 거절·끊김·postgres_changes 오류: 대기 뒤 다시 들어감 (그동안 주기 조회)
LEFT = "left"

# 이유
TOO_MANY = "too_many_connections"   # 프로젝트 동시 접속 상한
RATE_LIMITED = "rate_limited"       # 들어가기·메시지 초당 상한
AUTH = "auth"                       # 토큰 만료·잘못된 토큰·권한 없음
NETWORK = "network"                 # 연결 실패·끊김
TIMEOUT = "timeout"                 # 하트비트·들어가기 답 없음
SERVER = "server"                   # 그 밖의 서버 오류


# ---------- 순수 함수 (테스트 가능) ----------
@dataclass
class Message:
    topic: str
    event: str
    payload: object
    ref: str | None = None
    join_ref: str | None = None


@dataclass
class Change:
    """postgres_changes 한 건. type 은 INSERT/UPDATE/DELETE, record 는 새 값, old_record 는 예전 값(기본 replica identity 면 키만)"""
    schema: str
    table: str
    type: str
    record: dict
    old_record: dict
    commit_timestamp: str | None = None
    errors: object = None
    ids: list = field(default_factory=list)


def socket_url(base=None, key=None, vsn=VSN):
    """Realtime 웹소켓 주소. base 는 https://<프로젝트>.supabase.co (생략하면 config), http -> ws, https -> wss"""
    base = (base if base is not None else config.url()).rstrip("/")
    key = key if key is not None else config.key()
    parts = urllib.parse.urlsplit(base)
    scheme = {"https": "wss", "http": "ws", "wss": "wss", "ws": "ws"}.get(parts.scheme.lower())
    if not scheme or not parts.netloc:
        raise ValueError("Realtime 주소가 올바르지 않아요")
    query = urllib.parse.urlencode({"apikey": key, "vsn": vsn})
    return urllib.parse.urlunsplit((scheme, parts.netloc, parts.path.rstrip("/") + PATH, query, ""))


def full_topic(name):
    """채널 이름 -> Phoenix topic ("realtime:<이름>")"""
    return name if name.startswith("realtime:") else f"realtime:{name}"


def encode(topic, event, payload, ref=None, join_ref=None):
    """보낼 글자 프레임 (vsn 1.0.0 의 JSON 객체)"""
    return json.dumps({"topic": topic, "event": event, "payload": payload, "ref": ref, "join_ref": join_ref},
                      ensure_ascii=False, separators=(",", ":"))


def decode(text):
    """받은 글자 프레임 -> Message. 모양이 틀리면 None (이진 프레임 포함)"""
    if isinstance(text, (bytes, bytearray)):
        return None
    try:
        d = json.loads(text)
    except (TypeError, ValueError):
        return None
    if not isinstance(d, dict) or not isinstance(d.get("topic"), str) or not isinstance(d.get("event"), str):
        return None
    ref, join_ref = d.get("ref"), d.get("join_ref")
    return Message(d["topic"], d["event"], d.get("payload"),
                   None if ref is None else str(ref), None if join_ref is None else str(join_ref))


def change_binding(table, filter=None, event="*", schema="public", select=None):
    """postgres_changes 구독 하나. filter 는 PostgREST 모양 한 개 ("user_id=eq.<id>"), select 는 받을 칸 목록(서버가 지원하면)"""
    b = {"event": event, "schema": schema, "table": table}
    if filter:
        b["filter"] = filter
    if select:
        b["select"] = list(select)
    return b


def join_payload(changes=(), broadcast=None, presence=None, private=False, access_token=None):
    """phx_join 의 payload. broadcast 는 {"self": bool, "ack": bool}, presence 는 키 글자(None 이면 끔)"""
    cfg = {"broadcast": {"ack": False, "self": False, **(broadcast or {})},
           "presence": {"enabled": presence is not None, "key": "" if presence is None else str(presence)},
           "postgres_changes": [dict(b) for b in changes],
           "private": bool(private)}
    p = {"config": cfg}
    if access_token:
        p["access_token"] = access_token
    return p


def reply_ids(response, bindings):
    """phx_join 답의 response.postgres_changes 에서 구독마다 서버 id 를 고름 (같은 자리, 같은 표·필터일 때만). 없으면 None"""
    got = response.get("postgres_changes") if isinstance(response, dict) else None
    got = got if isinstance(got, list) else []
    out = []
    for i, b in enumerate(bindings):
        s = got[i] if i < len(got) and isinstance(got[i], dict) else {}
        same = (s.get("table") == b.get("table") and s.get("schema", b.get("schema")) == b.get("schema")
                and ("filter" not in s or (s.get("filter") or None) == (b.get("filter") or None)))
        out.append(s.get("id") if same else None)
    return out


def parse_change(payload):
    """postgres_changes payload -> Change. 모양이 틀리면 None"""
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), dict):
        return None
    d = payload["data"]
    if not isinstance(d.get("table"), str):
        return None
    ids = payload.get("ids") if isinstance(payload.get("ids"), list) else []
    rec = d.get("record") if isinstance(d.get("record"), dict) else {}
    old = d.get("old_record") if isinstance(d.get("old_record"), dict) else {}
    return Change(d.get("schema") or "public", d["table"], str(d.get("type") or d.get("eventType") or ""),
                  rec, old, d.get("commit_timestamp"), d.get("errors"), ids)


def classify(text, status=None):
    """서버가 보낸 오류 글(join reason, system message, 연결 거절 본문)과 HTTP 상태 -> 이유"""
    t = str(text or "")
    low = t.lower()
    if ("too_many_connections" in low or "too many total concurrent connections" in low
            or "too many connected users" in low or "connectionratelimitreached" in low):
        return TOO_MANY
    if any(s in low for s in ("ratelimit", "rate limit", "too_many", "too many", "tenant_events")):
        return RATE_LIMITED
    if any(s in low for s in ("token has expired", "jwt", "unauthorized", "invalidjwt", "api key")):
        return AUTH
    if status == 429:
        return RATE_LIMITED
    if status in (401, 403):
        return AUTH
    return SERVER


def backoff(attempt, rng=random.random, base=BACKOFF_BASE_S, cap=BACKOFF_CAP_S):
    """다시 해 보기 전 기다릴 초: min(cap, base·2^attempt) 의 절반 + 나머지 절반은 흔들기 (여러 앱이 한꺼번에 몰리지 않게)"""
    top = min(cap, base * (2 ** max(0, min(int(attempt), 30))))
    return top / 2 + rng() * top / 2


def wait_for(reason, attempt, rng=random.random, base=BACKOFF_BASE_S, cap=BACKOFF_CAP_S):
    """이유에 맞는 대기: 접속 상한이거나 권한으로 AUTH_STRIKES 번 넘게 이어 거절되면 적어도 FULL_WAIT_S (상한도 그만큼 올림).
    권한 거절은 토큰을 새로 받거나 서버 설정이 바뀌기 전에는 다시 해도 같으므로 오래 쉼"""
    if reason == TOO_MANY or (reason == AUTH and attempt + 1 >= AUTH_STRIKES):     # attempt 는 0부터 (세 번째 거절이면 2)
        return max(FULL_WAIT_S, backoff(attempt, rng, base, max(cap, FULL_WAIT_S)))
    return backoff(attempt, rng, base, cap)


def presence_apply(state, kind, payload):
    """Presence 알림을 지금 상태에 더한 새 상태 {키: [meta, ...]}. kind 는 "state"(통째로) / "diff"({joins, leaves}).
    meta 는 track 한 dict 에 서버가 phx_ref 를 붙인 것. 모양이 틀린 부분은 건너뜀"""
    def metas(entries):
        out = {}
        if isinstance(entries, dict):
            for key, v in entries.items():
                ms = v.get("metas") if isinstance(v, dict) else None
                if isinstance(ms, list):
                    out[str(key)] = [m for m in ms if isinstance(m, dict)]
        return out

    p = payload if isinstance(payload, dict) else {}
    if kind == "state":
        return {k: v for k, v in metas(p).items() if v}
    new = {k: list(v) for k, v in (state or {}).items()}
    for key, gone in metas(p.get("leaves")).items():
        refs = {m.get("phx_ref") for m in gone}
        left = [m for m in new.get(key, []) if m.get("phx_ref") not in refs]
        if left:
            new[key] = left
        else:
            new.pop(key, None)
    for key, came in metas(p.get("joins")).items():
        have = {m.get("phx_ref") for m in new.get(key, [])}
        new[key] = new.get(key, []) + [m for m in came if m.get("phx_ref") not in have]
    return new


# ---------- 채널 ----------
class Channel:
    """들어간(들어갈) 채널 하나. RealtimeClient.channel / subscribe_changes 가 만듭니다. 콜백은 모두 클라이언트 스레드에서 불립니다.
    - on_status(status, reason): joining / joined / error / left
    - postgres_changes 구독마다 callback(Change)
    - on_broadcast(event, payload), on_presence(kind, payload) (kind = "state" | "diff"): 대전 등 나중 기능용"""

    def __init__(self, client, name, broadcast=None, presence=None, private=False):
        self.client = client
        self.name = name
        self.topic = full_topic(name)
        self.broadcast = broadcast
        self.presence = presence
        self.private = private
        self.bindings = []          # [(binding dict, callback)]
        self.ids = []               # bindings 와 같은 자리의 서버 구독 id
        self.status = JOINING
        self.reason = None
        self.on_status = None
        self.on_broadcast = None
        self.on_presence = None
        self.join_ref = None        # 지금 들어간(들어가는) phx_join 의 ref
        self.join_deadline = None
        self.retry_at = None        # 이 시각에 다시 들어감 (오류 뒤)
        self.attempts = 0
        self.joined_at = None       # 마지막으로 들어간 시각 (STABLE_S 를 넘게 붙어 있었는지 볼 때)
        self.closing = False

    @property
    def joined(self):
        return self.status == JOINED

    def add_changes(self, table, callback, filter=None, event="*", schema="public", select=None):
        """postgres_changes 구독을 더함. 이미 들어가 있으면 다시 들어감 (구독은 들어갈 때 정해짐)"""
        self.client._call(lambda: self.client._add_binding(
            self, change_binding(table, filter, event, schema, select), callback))
        return self

    def send_broadcast(self, event, payload):
        """Broadcast 보내기 (들어가 있을 때만, 아니면 False). 나중 기능용"""
        if not self.joined:
            return False
        self.client._call(lambda: self.client._push_channel(
            self, "broadcast", {"type": "broadcast", "event": event, "payload": payload}))
        return True

    def track(self, meta):
        """Presence 에 나를 알림 (들어가 있고 presence 를 켰을 때만, 아니면 False). 나중 기능용"""
        if not self.joined or self.presence is None:
            return False
        self.client._call(lambda: self.client._push_channel(
            self, "presence", {"type": "presence", "event": "track", "payload": dict(meta or {})}))
        return True

    def untrack(self):
        if not self.joined or self.presence is None:
            return False
        self.client._call(lambda: self.client._push_channel(
            self, "presence", {"type": "presence", "event": "untrack"}))
        return True

    def leave(self):
        """채널에서 나옴 (클라이언트는 그대로). 목록에서는 바로 빼므로, 곧이어 같은 이름으로 새 채널을 만들어도 됩니다
        (나오기를 먼저 보내고 새로 들어감: 구독을 바꿀 때)"""
        self.closing = True
        with self.client._lock:
            if self.client.channels.get(self.topic) is self:
                del self.client.channels[self.topic]
        self.client._call(lambda: self.client._leave(self))


# ---------- 클라이언트 ----------
class RealtimeClient:
    """Realtime 연결 하나 (스레드 하나). start() 뒤 채널을 언제 더해도 됩니다.
    token: 지금 쓸 access token 글자, 또는 그것을 돌려주는 함수(Auth.access_token 등, 클라이언트 스레드에서 부름). None 이면 공개 키만.
    on_state(state, reason): 연결 상태. log(글): 조용한 기록 (토큰·키는 넘기지 않음).
    url/key/ssl_context/connect/clock/rng/heartbeat_s/backoff_base/backoff_cap: 테스트·개발용."""

    def __init__(self, token=None, on_state=None, log=None, url=None, key=None, ssl_context=None, connect=None,
                 clock=time.monotonic, rng=random.random, heartbeat_s=HEARTBEAT_S, join_timeout_s=JOIN_TIMEOUT_S,
                 backoff_base=BACKOFF_BASE_S, backoff_cap=BACKOFF_CAP_S, open_timeout=OPEN_TIMEOUT_S):
        self._token = token
        self.on_state = on_state
        self._log_fn = log
        self._url = url
        self._key = key
        self._ssl = ssl_context
        self._connect_fn = connect or ws_connect
        self.clock = clock
        self.rng = rng
        self.heartbeat_s = heartbeat_s
        self.join_timeout_s = join_timeout_s
        self.backoff_base = backoff_base
        self.backoff_cap = backoff_cap
        self.open_timeout = open_timeout
        self.state = None
        self.reason = None
        self.channels = {}          # topic -> Channel (넣고 빼는 것은 _lock 안에서)
        self._lock = threading.Lock()
        self._actions = queue.Queue()
        self._stop = threading.Event()
        self._thread = None
        self._ws = None
        self._ref = 0
        self._sent_token = None     # 마지막으로 채널에 보낸 토큰 (같으면 다시 보내지 않음)
        self._send_lock = threading.Lock()

    # ----- 밖에서 부르는 것 (어느 스레드든) -----
    @property
    def connected(self):
        return self.state == CONNECTED

    def start(self):
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name="ssalmeok-realtime", daemon=True)
            self._thread.start()
        return self

    def channel(self, name, broadcast=None, presence=None, private=False, **callbacks):
        """채널 하나 (같은 이름이면 있던 것). broadcast 는 {"self": bool, "ack": bool} 또는 None,
        presence 는 Presence 키(기기 id 등) 또는 None(끔), private 는 비공개 채널(realtime.messages 의 RLS 로 막음).
        callbacks: on_status / on_broadcast / on_presence (새 채널이면 들어가기 전에 붙임)"""
        ch, _ = self._make(name, broadcast, presence, private, None, callbacks)
        return ch

    def subscribe_changes(self, name, table, filter=None, callback=None, event="*", schema="public", select=None,
                          private=False, broadcast=None, presence=None, **callbacks):
        """표 바뀜 알림 구독 (채널 name 에 더함). callback(Change) 는 클라이언트 스레드에서 불림.
        broadcast / presence 는 새 채널일 때만 씀 (channel 과 같음: 같은 채널에서 표 바뀜과 Broadcast·Presence 를 같이 받음)"""
        binding = change_binding(table, filter, event, schema, select)
        ch, new = self._make(name, broadcast, presence, private, (binding, callback), callbacks)
        if not new:
            ch.add_changes(table, callback, filter, event, schema, select)
        return ch

    def _make(self, name, broadcast, presence, private, binding, callbacks):
        """채널을 찾거나 만듦 (새로 만든 채널은 구독·콜백을 다 넣은 뒤에 목록에 올림). (채널, 새로 만들었는지)"""
        topic = full_topic(name)
        with self._lock:
            ch = self.channels.get(topic)
            if ch is not None:
                for k, fn in callbacks.items():
                    if fn is not None:
                        setattr(ch, k, fn)
                return ch, False
            ch = Channel(self, name, broadcast, presence, private)
            for k, fn in callbacks.items():
                if k not in ("on_status", "on_broadcast", "on_presence"):
                    raise TypeError(f"모르는 콜백: {k}")
                setattr(ch, k, fn)
            if binding is not None:
                ch.bindings.append(binding)
                ch.ids.append(None)
            self.channels[topic] = ch
        self._call(lambda: self._ensure_joined(ch))
        return ch, True

    def set_token(self, token):
        """access token(글자나 함수)을 바꾸고, 들어가 있는 채널에 바로 알립니다 (로그인·토큰 갱신 뒤)"""
        self._token = token
        self._call(self._push_token)

    def close(self, timeout=2.0):
        """멈추고 스레드가 끝나기를 기다립니다 (최대 timeout 초). 다시 쓰지 않습니다."""
        self._stop.set()
        ws = self._ws
        if ws is not None:
            try:
                ws.close()
            except Exception:
                pass
        t = self._thread
        if t is not None and t is not threading.current_thread():
            t.join(timeout)
        if t is None:
            self._set_state(CLOSED, None)

    # ----- 클라이언트 스레드 -----
    def _call(self, fn):
        self._actions.put(fn)

    def _log(self, msg):
        if self._log_fn is not None:
            try:
                self._log_fn(msg)
            except Exception:
                pass

    def _safe(self, fn, *args):
        """콜백 부르기: 오류가 나도 스레드는 계속"""
        if fn is None:
            return
        try:
            fn(*args)
        except Exception as e:
            self._log(f"콜백 오류: {type(e).__name__}")

    def _set_state(self, state, reason):
        if state == self.state and reason == self.reason:
            return
        self.state, self.reason = state, reason
        self._log(f"상태 {state}" + (f" ({reason})" if reason else ""))
        self._safe(self.on_state, state, reason)

    def _set_channel(self, ch, status, reason=None):
        if ch.status == status and ch.reason == reason:
            return
        ch.status, ch.reason = status, reason
        self._log(f"채널 {ch.name}: {status}" + (f" ({reason})" if reason else ""))
        self._safe(ch.on_status, status, reason)

    def _current_token(self):
        t = self._token
        if callable(t):
            try:
                t = t()
            except Exception:
                t = None
        return t or None

    def _next_ref(self):
        self._ref += 1
        return str(self._ref)

    def _send(self, topic, event, payload, join_ref=None):
        ws = self._ws
        if ws is None:
            return None
        ref = self._next_ref()
        with self._send_lock:
            ws.send(encode(topic, event, payload, ref, join_ref))
        return ref

    def _push_channel(self, ch, event, payload):
        if ch.joined:
            self._send(ch.topic, event, payload, ch.join_ref)

    def _push_token(self):
        token = self._current_token()
        if not token or token == self._sent_token or self._ws is None:
            return
        for ch in list(self.channels.values()):
            if ch.joined:
                self._send(ch.topic, "access_token", {"access_token": token}, ch.join_ref)
        self._sent_token = token

    def _ensure_joined(self, ch):
        if ch.join_ref is None:
            self._join(ch)

    def _join(self, ch):
        """채널에 들어감. 이미 들어가 있으면(구독이 바뀜, 오류 뒤) 먼저 나옴 (예전 join_ref 의 늦은 메시지는 버림)"""
        if self._ws is None or ch.closing:
            return
        if ch.join_ref is not None:
            self._send(ch.topic, "phx_leave", {}, ch.join_ref)
            ch.join_ref = None
        token = self._current_token()
        payload = join_payload([b for b, _ in ch.bindings], ch.broadcast, ch.presence, ch.private, token)
        self._set_channel(ch, JOINING, None)
        ch.join_ref = self._send(ch.topic, "phx_join", payload, None)
        ch.join_deadline = self.clock() + self.join_timeout_s if ch.join_ref else None
        ch.retry_at = None
        if token:
            self._sent_token = token

    def _rejoin_later(self, ch, reason):
        if ch.closing:
            return
        self._set_channel(ch, CHANNEL_ERROR, reason)
        ch.join_deadline = None
        self._schedule_retry(ch, reason)

    def _schedule_retry(self, ch, reason):
        """다시 들어갈 때를 정함. 들어가기 답은 받았어도 곧바로 닫히는 채널(권한 없음 등)이 대기를 늘 처음부터 세지 않게,
        STABLE_S 넘게 붙어 있었을 때만 시도 수를 0으로 되돌림"""
        now = self.clock()
        if ch.joined_at is not None and now - ch.joined_at >= STABLE_S:
            ch.attempts = 0
        ch.joined_at = None
        ch.retry_at = now + wait_for(reason, ch.attempts, self.rng, self.backoff_base, self.backoff_cap)
        ch.attempts += 1

    def _add_binding(self, ch, binding, callback):
        ch.bindings.append((binding, callback))
        ch.ids.append(None)
        if self._ws is not None and ch.join_ref is not None:
            self._join(ch)

    def _leave(self, ch):
        ch.closing = True
        if self._ws is not None and ch.join_ref and ch.status in (JOINED, JOINING):
            self._send(ch.topic, "phx_leave", {}, ch.join_ref)
        ch.join_ref = None
        with self._lock:
            if self.channels.get(ch.topic) is ch:
                del self.channels[ch.topic]
        self._set_channel(ch, LEFT, None)

    def _drain(self):
        while True:
            try:
                fn = self._actions.get_nowait()
            except queue.Empty:
                return
            try:
                fn()
            except ConnectionClosed:
                raise
            except Exception as e:
                self._log(f"할 일 오류: {type(e).__name__}")

    def _open(self):
        url = self._url or socket_url(key=self._key)
        ctx = None
        if url.startswith("wss:"):
            ctx = self._ssl or tls.context()
        return self._connect_fn(url, ssl=ctx, open_timeout=self.open_timeout, ping_interval=None,
                                close_timeout=1, max_size=MAX_SIZE, user_agent_header=USER_AGENT)

    @staticmethod
    def _failure_reason(err):
        if isinstance(err, InvalidStatus):
            resp = err.response
            body = b""
            try:
                body = resp.body or b""
            except Exception:
                pass
            text = body.decode("utf-8", "replace") if isinstance(body, (bytes, bytearray)) else str(body)
            return classify(text, resp.status_code)
        if isinstance(err, (InvalidURI, ValueError)):
            return SERVER
        if isinstance(err, TimeoutError):
            return TIMEOUT
        return NETWORK

    def _run(self):
        attempt = 0
        while not self._stop.is_set():
            self._set_state(CONNECTING, None)
            result = None
            try:
                with self._open() as ws:        # websockets 는 with 로 열고 닫기를 바람 (나갈 때 닫음)
                    result = self._live(ws)
            except Exception as e:
                if result is None:              # 연결하지 못함 (거절·시간 초과·인증서·주소)
                    if self._stop.is_set():
                        break
                    reason = self._failure_reason(e)
                    self._set_state(FAILED, reason)
                    # 연결 자체가 인증으로 거절됨(키가 틀림, 이 프로젝트의 Realtime 이 꺼짐)도 접속 상한처럼 천천히
                    slow = TOO_MANY if reason == AUTH else reason
                    delay = wait_for(slow, attempt, self.rng, self.backoff_base, self.backoff_cap)
                    attempt += 1
                    if self._stop.wait(delay):
                        break
                    continue
            reason, healthy = result
            if self._stop.is_set():
                break
            if healthy:
                attempt = 0
            self._set_state(FAILED if reason in (TOO_MANY, AUTH) else DISCONNECTED, reason)
            delay = wait_for(reason, attempt, self.rng, self.backoff_base, self.backoff_cap)
            attempt += 1
            if self._stop.wait(delay):
                break
        self._ws = None
        self._set_state(CLOSED, None)

    def _live(self, ws):
        """연결된 동안 (오류를 밖으로 내지 않음). (끝난 이유, 한 번이라도 제대로 돌았는지)"""
        self._ws = ws
        self._sent_token = None
        self._set_state(CONNECTED, None)
        try:
            reason, healthy = self._session(ws)
        except ConnectionClosed:
            reason, healthy = NETWORK, False
        except Exception as e:
            self._log(f"연결 중 오류: {type(e).__name__}")
            reason, healthy = SERVER, False
        self._ws = None
        stopping = self._stop.is_set()
        for ch in list(self.channels.values()):
            if not ch.closing:
                self._set_channel(ch, LEFT if stopping else CHANNEL_ERROR, None if stopping else reason)
                ch.join_ref = ch.join_deadline = ch.retry_at = None
        return reason, healthy

    def _session(self, ws):
        """연결 하나가 살아 있는 동안. (끝난 이유, 한 번이라도 제대로 돌았는지) 를 돌려줌"""
        healthy = False
        hb_ref = None
        next_hb = self.clock() + self.heartbeat_s
        for ch in list(self.channels.values()):
            ch.attempts = 0
            self._join(ch)
        while not self._stop.is_set():
            self._drain()
            now = self.clock()
            if now >= next_hb:
                if hb_ref is not None:
                    return TIMEOUT, healthy
                hb_ref = self._send("phoenix", "heartbeat", {})
                next_hb = now + self.heartbeat_s
                self._push_token()          # 토큰 함수가 새 토큰을 주면 채널에 알림 (supabase-js 와 같음)
            for ch in list(self.channels.values()):
                if ch.status == JOINING and ch.join_deadline is not None and now >= ch.join_deadline:
                    self._rejoin_later(ch, TIMEOUT)
                elif ch.status == CHANNEL_ERROR and ch.retry_at is not None and now >= ch.retry_at:
                    self._join(ch)
            try:
                text = ws.recv(timeout=POLL_S)
            except TimeoutError:
                continue
            except ConnectionClosed as e:
                rcvd = getattr(e, "rcvd", None)
                why = getattr(rcvd, "reason", "") if rcvd is not None else ""
                return (classify(why) if why else NETWORK), healthy
            msg = decode(text)
            if msg is None:
                continue
            if msg.topic == "phoenix":
                if msg.event == "phx_reply" and msg.ref == hb_ref:
                    hb_ref = None
                    healthy = True
                continue
            end = self._handle(msg)
            if end == JOINED:
                healthy = True
            elif end:
                return end, healthy
        return None, healthy

    def _handle(self, msg):
        """채널 메시지 하나. 연결을 끝내야 하면 그 이유, 채널이 들어갔으면 JOINED"""
        ch = self.channels.get(msg.topic)
        if ch is None:
            return None
        p = msg.payload if isinstance(msg.payload, dict) else {}
        ev = msg.event
        if ev == "phx_reply":
            if msg.ref is None or msg.ref != ch.join_ref or ch.status != JOINING:
                return None                 # broadcast ack 등
            resp = p.get("response") if isinstance(p.get("response"), dict) else {}
            if p.get("status") == "ok":
                ch.ids = reply_ids(resp, [b for b, _ in ch.bindings])
                ch.joined_at = self.clock()    # 시도 수는 STABLE_S 넘게 붙어 있은 뒤에야 되돌림 (_schedule_retry)
                ch.join_deadline = None
                self._set_channel(ch, JOINED, None)
                return JOINED
            reason = classify(resp.get("reason") or p.get("response"))
            ch.join_ref = None              # 들어가지 못함: 다시 들어갈 때 나오기를 보내지 않음
            self._rejoin_later(ch, reason)
            return TOO_MANY if reason == TOO_MANY else None
        if msg.join_ref is not None and ch.join_ref is not None and msg.join_ref != ch.join_ref:
            return None                     # 예전에 들어갔던 채널의 늦은 메시지
        if ev == "postgres_changes":
            change = parse_change(p)
            if change is None:
                return None
            for i, (b, cb) in enumerate(ch.bindings):
                sid = ch.ids[i] if i < len(ch.ids) else None
                if (sid is not None and sid in change.ids) or (
                        sid is None and b.get("table") == change.table and b.get("schema") == change.schema):
                    self._safe(cb, change)
        elif ev == "broadcast":
            self._safe(ch.on_broadcast, p.get("event"), p.get("payload"))
        elif ev in ("presence_state", "presence_diff"):
            self._safe(ch.on_presence, "state" if ev == "presence_state" else "diff", msg.payload)
        elif ev == "system":
            if p.get("status") == "error":
                reason = classify(p.get("message"))
                if reason == TOO_MANY:
                    return TOO_MANY
                if p.get("extension") == "postgres_changes":
                    self._set_channel(ch, CHANNEL_ERROR, reason)    # 채널은 열린 채: 다시 들어가 구독을 다시 만듦
                    self._schedule_retry(ch, reason)
                else:
                    ch.reason = reason      # 곧 phx_close 가 옴
        elif ev in ("phx_close", "phx_error"):
            if ch.closing:
                return None
            reason = ch.reason if (ev == "phx_close" and ch.status == JOINED and ch.reason) else SERVER
            ch.join_ref = None              # 서버가 이미 닫음: 나오기 없이 다시 들어감
            self._rejoin_later(ch, reason)
        return None
