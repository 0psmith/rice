"""쌀먹 - 정책 번호와 예약 적용 (화면과 무관, 표준 라이브러리만). 설계: docs/plans/2026-12-04-정책-예약-적용.md,
서버: supabase/migrations/20261214000000_policy.sql.
- head(client): policy_head() -> {"version", "now"}. 앱은 1분마다 이것만 묻고, 번호가 바뀌었을 때만 나머지를 받습니다.
- game_policy(client): {"version", "now", "rates": 지금 배율, "next": {"rates", "at"} 또는 None}.
- policy_seen(client, 번호, 앱 버전): 로그인한 앱이 "이 번호까지 받았어요"를 알림. 답은 head 와 같은 모양.
- 시각: 서버가 주는 ISO 글자는 parse_time 으로 epoch 초(float)로 바꿔 씁니다.
- 서버 시각 맞추기 (ServerClock, 모듈 하나에 CLOCK 하나): 서버 답의 now 와 이 컴퓨터 시계의 차이(offset)를 기억해 두고,
  예약 시각 비교는 늘 server_now() (= 이 컴퓨터 시계 + offset) 로 합니다. 컴퓨터 시계가 틀려도 모든 앱이 같은 서버 시각에 바뀝니다.
  차이는 요청을 보낸 때와 답을 받은 때의 가운데를 서버의 now 로 봅니다 (왕복 시간의 반만큼 틀릴 수 있음).
- 예전 서버(이 함수들이 없음, 404 / PGRST202)는 missing_function(err) 가 True 입니다. 그때는 예전처럼 game_rates 를 씁니다."""
import datetime
import math
import threading
import time

from ssalmeok.core.balance.rates import clean_rates
from ssalmeok.net.client import ApiError, OnlineError


class PolicyError(OnlineError):
    """정책 답의 모양이 이상함 (프록시 페이지 등): 받아 둔 값을 그대로 씁니다."""

    def __init__(self):
        super().__init__("서버 정책 답의 모양이 이상해요")


def missing_function(err):
    """서버에 그 RPC 가 없음 (이 기능을 올리지 않은 예전 서버): PostgREST 404 / PGRST202"""
    return isinstance(err, ApiError) and (err.status == 404 or err.code == "PGRST202")


# ---------- 시각 ----------
def parse_time(v):
    """서버 시각 글자('2026-12-04T05:07:00+00:00', 'Z' 도 됨) -> epoch 초 (float). 숫자는 그대로. 읽지 못하면 None"""
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v) if math.isfinite(v) else None
    if not isinstance(v, str) or not v.strip():
        return None
    s = v.strip()
    if s.endswith("Z") or s.endswith("z"):
        s = s[:-1] + "+00:00"
    try:
        d = datetime.datetime.fromisoformat(s)
    except ValueError:
        return None
    if d.tzinfo is None:                        # 서버는 늘 시간대를 붙임. 없으면 UTC 로 봄
        d = d.replace(tzinfo=datetime.timezone.utc)
    return d.timestamp()


def iso_time(t):
    """epoch 초 -> 서버에 보낼 ISO 글자 (UTC, 초 단위)"""
    return datetime.datetime.fromtimestamp(int(round(t)), datetime.timezone.utc).isoformat()


class ServerClock:
    """서버 시각 추정. offset = 서버 시각 - 이 컴퓨터 시계 (초). 아직 모르면 0 (이 컴퓨터 시계 그대로)"""

    def __init__(self, local=time.time):
        self.local = local
        self.offset = 0.0
        self.known = False              # 이번에 켠 뒤 서버 답으로 맞춘 적이 있음 (아니면 받아 둔 값이나 0)
        self._lock = threading.Lock()

    def now(self):
        return self.local() + self.offset

    def observe(self, server_now, sent=None, got=None):
        """서버 답의 now(epoch 초)를 봄. sent/got: 요청을 보낸 / 답을 받은 이 컴퓨터 시각 (없으면 지금). 새 offset"""
        if server_now is None:
            return self.offset
        got = self.local() if got is None else got
        sent = got if sent is None else sent
        with self._lock:
            self.offset = float(server_now) - (sent + got) / 2.0
            self.known = True
        return self.offset

    def restore(self, offset):
        """받아 둔 offset 을 씀 (켤 때, 아직 서버 답을 받기 전에만)"""
        if self.known or isinstance(offset, bool) or not isinstance(offset, (int, float)) or not math.isfinite(offset):
            return False
        with self._lock:
            self.offset = float(offset)
        return True


CLOCK = ServerClock()


def server_now():
    """서버 시각 추정값 (epoch 초)"""
    return CLOCK.now()


# ---------- 답 정리 ----------
def _version(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, str):
        try:
            v = int(v)
        except ValueError:
            return None
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return v if isinstance(v, int) and v >= 0 else None


def _one(d):
    return d[0] if isinstance(d, list) and len(d) == 1 else d


def clean_head(d):
    """policy_head / policy_seen 답 -> {"version": 0 이상 정수, "now": epoch 초}. 모양이 이상하면 PolicyError"""
    d = _one(d)
    if not isinstance(d, dict):
        raise PolicyError()
    version, now = _version(d.get("version")), parse_time(d.get("now"))
    if version is None or now is None:
        raise PolicyError()
    return {"version": version, "now": now}


def clean_next(d):
    """예약 하나 {"rates", "at"} -> {"rates": 일곱 칸, "at": epoch 초} 또는 None (없거나 모양이 이상함)"""
    if not isinstance(d, dict) or not isinstance(d.get("rates"), dict):
        return None
    at = parse_time(d.get("at"))
    if at is None:
        return None
    return {"rates": clean_rates(d["rates"]), "at": at}


def clean_policy(d):
    """game_policy 답 -> {"version", "now", "rates", "next"}. 모양이 이상하면 PolicyError (받아 둔 값을 덮지 않게)"""
    head = clean_head(d)
    d = _one(d)
    if not isinstance(d.get("rates"), dict):
        raise PolicyError()
    return dict(head, rates=clean_rates(d["rates"]), next=clean_next(d.get("next")))


# ---------- 서버에 묻기 ----------
def _timed(client, name, args=None, clock=None):
    clock = clock or CLOCK
    sent = clock.local()
    raw = client.rpc(name, args)
    got = clock.local()
    return raw, sent, got


def head(client, clock=None):
    """policy_head() (로그인 없이 됨). 서버 시각도 맞춥니다"""
    clock = clock or CLOCK
    raw, sent, got = _timed(client, "policy_head", None, clock)
    out = clean_head(raw)
    clock.observe(out["now"], sent, got)
    return out


def game_policy(client, clock=None):
    """game_policy() (로그인 없이 됨). 서버 시각도 맞춥니다"""
    clock = clock or CLOCK
    raw, sent, got = _timed(client, "game_policy", None, clock)
    out = clean_policy(raw)
    clock.observe(out["now"], sent, got)
    return out


def policy_seen(client, version, app_version, clock=None):
    """policy_seen(번호, 앱 버전) (로그인한 사람만). 서버의 지금 번호 {"version", "now"}"""
    clock = clock or CLOCK
    raw, sent, got = _timed(client, "policy_seen", {"p_version": int(version),
                                                    "p_app_version": str(app_version or "")[:20] or None}, clock)
    out = clean_head(raw)
    clock.observe(out["now"], sent, got)
    return out


# ---------- 예약 판단 (순수) ----------
def rates_at(policy, now):
    """그 서버 시각에 쓸 배율: 예약 시각이 지났으면 예약 배율, 아니면 지금 배율"""
    policy = policy or {}
    nxt = policy.get("next")
    if nxt and now >= nxt["at"]:
        return dict(nxt["rates"])
    return clean_rates(policy.get("rates"))


def next_due(policy, now):
    """아직 오지 않은 배율 예약 시각 (epoch 초) 또는 None"""
    nxt = (policy or {}).get("next")
    if nxt and nxt["at"] > now:
        return nxt["at"]
    return None
