"""쌀먹 - Supabase 통신 (REST, 저장소, Edge Function). 표준 라이브러리(urllib)만 씁니다.
- 헤더: apikey(공개용 키)는 늘 보내고, Authorization: Bearer 는 로그인해서 사용자 토큰이 있을 때만 보냅니다.
  새 공개용 키(sb_publishable_…)는 JWT 가 아니라서 Bearer 로 보내면 안 됩니다
  (https://supabase.com/docs/guides/api/api-keys).
- 네트워크 오류(연결 거부·끊김)와 502/503/504 는 몇 번 다시 시도합니다. 그래도 안 되면 NetError(오프라인).
  주소를 못 찾음(DNS 실패, 인터넷이 없는 망), 시간 초과, 인증서 오류는 다시 해도 같으므로 바로 NetError 입니다
  (다음 주기에 다시 함). 그래서 막힌 망에서도 요청 하나가 TIMEOUT 초를 넘겨 붙잡지 않습니다 (DNS 대기 시간은 운영체제 몫).
- 회사·학교 프록시나 로그인 페이지가 서버 대신 HTML 쪽(차단 안내 등)을 돌려주면, 상태 번호와 상관없이 NetError 로 봅니다
  (Supabase 는 HTML 을 돌려주지 않음). 앱은 오류 상자 없이 오프라인처럼 계속합니다.
- probe(): HTTP 요청 없이 서버(프록시를 쓰면 프록시)까지 연결만 PROBE_TIMEOUT 초 안에 되는지 봅니다 (로그인 시작 전에 씀).
- 401 은 토큰을 한 번 새로 받아 다시 시도하고, 그래도 401 이면 AuthError.
- 그 밖의 실패는 ApiError(status, code, message). PostgREST 의 {code, message, details, hint},
  Auth 의 {error_code, msg} / {error, error_description}, Edge Function 의 {error} 를 모두 같은 모양으로 읽습니다.
  서버가 raise exception 'nickname_taken' 으로 낸 오류는 err.matches("nickname_taken") 로 고릅니다."""
import http.client
import json
import socket
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from ssalmeok.net import config, tls
from ssalmeok.update.version import VERSION

USER_AGENT = f"ssalmeok/{VERSION}"
# 시간 제한은 이 세 값이 전부입니다 (인터넷이 없는 망·막힌 망에서도 오래 붙잡지 않게, docs/offline.md).
TIMEOUT = 10                    # 한 번 요청을 기다리는 시간(초). 연결과 읽기에 각각 걸림. 모든 요청은 스레드에서 함
PROBE_TIMEOUT = 3               # probe(): 서버까지 연결이 되는지만 보는 시간(초). 주소 찾기(DNS)까지 포함
RETRIES = 2                     # 네트워크 오류·일시적 서버 오류에서 더 시도하는 횟수
BACKOFF = 0.5                   # 다시 시도 전 기다림(초). 시도할 때마다 두 배
RETRY_STATUS = (502, 503, 504)  # 잠깐 뒤 다시 하면 될 수 있는 서버 오류


class OnlineError(Exception):
    """온라인 기능의 모든 실패. str(err) 는 화면에 보여 줄 수 있는 한국어"""


OFFLINE_TEXT = "서버에 연결하지 못했어요. 인터넷 연결을 확인해 주세요."
BLOCKED_TEXT = "서버 대신 다른 곳(회사·학교 네트워크의 차단 안내 등)이 응답했어요. 인터넷 연결을 확인해 주세요."


class NetError(OnlineError):
    """서버에 닿지 않음 (인터넷 끊김, 서버 일시 정지, 시간 초과, 프록시가 막음). 게임은 오프라인처럼 계속합니다."""

    def __init__(self, message=OFFLINE_TEXT, cause=None):
        super().__init__(message)
        self.cause = cause


class ApiError(OnlineError):
    """서버가 요청을 거절함. status = HTTP 상태, code = 오류 코드(PostgREST 의 SQLSTATE, Auth 의 error_code 등),
    message = 서버가 보낸 글 (raise exception 으로 낸 'nickname_taken' 같은 값)"""

    def __init__(self, status, code="", message="", details=None, hint=None, body=None):
        self.status = status
        self.code = str(code or "")
        self.message = str(message or "")
        self.details = details
        self.hint = hint
        self.body = body
        super().__init__(friendly(self))

    def matches(self, *names):
        """오류 이름(nickname_taken 등)이 code 나 message 와 같으면 True"""
        return any(n and (n == self.code or n == self.message) for n in names)

    def __repr__(self):
        return f"{self.__class__.__name__}({self.status}, {self.code!r}, {self.message!r})"


class AuthError(ApiError):
    """로그인이 필요하거나 토큰이 더 이상 맞지 않음 (401). 다시 로그인해야 합니다."""


# 서버가 보내는 오류 이름 -> 화면 글. 모르는 오류는 일반 문장
MESSAGES = {
    "nickname_taken": "이미 다른 사람이 쓰는 닉네임이에요.",
    "nickname_invalid": "닉네임은 2~12자로 정해 주세요.",
    "not_owner": "이 일은 앱 주인만 할 수 있어요.",
    "not_friend": "친구에게만 할 수 있어요.",
    "last_owner": "주인이 한 명은 남아 있어야 해요.",
    "not_authenticated": "로그인이 필요해요.",
    "not_logged_in": "로그인이 필요해요.",
    "profile_exists": "이미 닉네임을 정했어요.",
    "no_profile": "먼저 닉네임을 정해 주세요.",
    "role_invalid": "알 수 없는 권한이에요.",
    "not_found": "찾지 못했어요.",
    "self": "자기 자신에게는 할 수 없어요.",
    "already_friends": "이미 친구예요.",
    "already_requested": "이미 친구 요청을 보냈어요.",
    "too_many_requests": "보낸 친구 요청이 너무 많아요. 조금 기다려 주세요.",
    "pet_invalid": "펫 정보가 올바르지 않아요.",
    "pet_id_immutable": "펫 코드(id)는 바꿀 수 없어요.",
    "save_version_older": "다른 기기에서 더 새 버전으로 저장한 기록이 있어요. 쌀먹을 업데이트해 주세요.",
    "same_user": "같은 계정끼리는 합칠 수 없어요.",
    "secondary_unauthorized": "합칠 계정의 로그인이 풀렸어요. 다시 로그인해 주세요.",
    "not_new": "이미 쓰던 계정이라 지우지 않았어요.",
    "identity_already_exists": "그 로그인 방법은 이미 다른 계정에 연결돼 있어요.",
    "single_identity_not_deletable": "로그인 방법이 하나뿐이라 연결을 끊을 수 없어요.",
    "flow_state_expired": "로그인 시간이 지났어요. 다시 해 주세요.",
    "flow_state_not_found": "로그인 정보를 찾지 못했어요. 다시 해 주세요.",
    "refresh_token_not_found": "로그인이 풀렸어요. 다시 로그인해 주세요.",
    "refresh_token_already_used": "로그인이 풀렸어요. 다시 로그인해 주세요.",
    "session_not_found": "로그인이 풀렸어요. 다시 로그인해 주세요.",
    "showcase_invalid": "대표로 고른 것이 올바르지 않아요.",
    "showcase_not_owned": "서버 기록에 없는 작물·동물은 대표로 고를 수 없어요. 기록이 올라간 뒤 다시 해 주세요.",
    # 퀘스트 받기 (net/quest.py, supabase/migrations/20261231000000_quests.sql)
    "quest_no_save": "아직 서버에 올라간 기록이 없어요. 기록이 올라간 뒤 다시 받아 주세요.",
    "quest_day": "날짜가 바뀌었어요. 오늘 퀘스트를 다시 확인해 주세요.",
    "quest_invalid": "퀘스트 받기 값이 올바르지 않아요.",
}


def friendly(err):
    """ApiError 를 화면에 보여 줄 한국어로"""
    for name in (err.message, err.code):
        if name in MESSAGES:
            return MESSAGES[name]
    if err.status == 401:
        return "로그인이 풀렸어요. 다시 로그인해 주세요."
    if err.status == 403:
        return "이 일을 할 권한이 없어요."
    if err.status == 404:
        return "서버에서 찾지 못했어요."
    if err.status == 429:
        return "요청이 너무 많아요. 잠시 뒤에 다시 해 주세요."
    if err.status >= 500:
        return "서버에 문제가 생겼어요. 잠시 뒤에 다시 해 주세요."
    return "서버가 요청을 받아 주지 않았어요."


def parse_error(status, raw):
    """오류 응답 본문을 ApiError(401 이면 AuthError)로. JSON 이 아니어도 됨"""
    body = None
    try:
        body = json.loads(raw.decode("utf-8")) if raw else None
    except (ValueError, UnicodeDecodeError):
        body = None
    code = message = ""
    details = hint = None
    if isinstance(body, dict):
        # PostgREST: {code, message, details, hint}, Auth: {code(숫자), error_code, msg} 또는 {error, error_description},
        # Edge Function: {error} (이 앱의 함수는 {error: 'not_new'} 처럼 이름을 보냄)
        code = body.get("error_code") or (body.get("code") if isinstance(body.get("code"), str) else "") or ""
        message = body.get("message") or body.get("msg") or body.get("error_description") or body.get("error") or ""
        if not code and isinstance(body.get("error"), str):
            code = body["error"]
        details, hint = body.get("details"), body.get("hint")
    cls = AuthError if status == 401 else ApiError
    return cls(status, code, message if isinstance(message, str) else str(message), details, hint, body)


def eq(value):
    """PostgREST 필터: 같음 (예: {"user_id": eq(uid)})"""
    return f"eq.{value}"


def in_(values):
    """PostgREST 필터: 목록 안 (값에 쉼표·괄호가 있으면 따옴표로 묶음)"""
    def q(v):
        s = str(v)
        return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"' if any(c in s for c in ',()" ') else s
    return "in.(" + ",".join(q(v) for v in values) + ")"


def _reason(e):
    """URLError 가 감싼 진짜 원인 (없으면 그대로)"""
    r = getattr(e, "reason", None)
    return r if isinstance(r, BaseException) else e


def no_retry(e):
    """다시 해도 같은 네트워크 오류인지: 주소 못 찾음(DNS), 시간 초과, 인증서 오류"""
    r = _reason(e)
    return isinstance(r, (socket.gaierror, TimeoutError, ssl.SSLCertVerificationError))


def is_html(headers):
    """응답이 HTML 쪽인지 (프록시·로그인 페이지가 대신 답함). headers: dict (키 대소문자 상관없음)"""
    for k, v in (headers or {}).items():
        if str(k).lower() == "content-type":
            return "text/html" in str(v).lower()
    return False


def connect_target(url):
    """url 로 요청할 때 urllib 이 처음 연결하는 (호스트, 포트): 시스템·환경 변수 프록시가 있으면 프록시"""
    parts = urllib.parse.urlsplit(url)
    scheme = parts.scheme or "https"
    host = parts.hostname or ""
    port = parts.port or (443 if scheme == "https" else 80)
    try:
        proxy = urllib.request.getproxies().get(scheme)
        if proxy and not urllib.request.proxy_bypass(host):
            p = urllib.parse.urlsplit(proxy if "://" in proxy else "http://" + proxy)
            if p.hostname:
                return p.hostname, p.port or (443 if p.scheme == "https" else 80)
    except Exception:                   # 프록시 설정을 못 읽으면 바로 연결로 봄
        pass
    return host, port


class Client:
    """Supabase 한 프로젝트와 이야기하는 통로. 스레드 여러 개에서 같이 써도 됩니다 (요청마다 새 연결).
    token: 사용자 access token 을 돌려주는 함수 token(force=False) -> str 또는 None (로그인 안 함).
           auth.Auth.access_token 을 넘기면 만료 1분 전에 알아서 새로 받습니다. 401 이 오면 force=True 로 한 번 더 부릅니다.
    sleep: 다시 시도 전 기다리는 함수 (테스트용)."""

    def __init__(self, url=None, key=None, token=None, timeout=TIMEOUT, retries=RETRIES, backoff=BACKOFF,
                 sleep=time.sleep):
        self.url = (url or config.url()).rstrip("/")
        self.key = key or config.key()
        self.token = token
        self.timeout = timeout
        self.retries = retries
        self.backoff = backoff
        self.sleep = sleep

    # ---------- 바탕 ----------
    def _headers(self, extra, bearer):
        h = {"apikey": self.key, "User-Agent": USER_AGENT, "Accept": "application/json"}
        if bearer:
            h["Authorization"] = f"Bearer {bearer}"
        h.update(extra or {})
        return h

    def _once(self, method, full_url, data, headers, timeout):
        """요청 한 번: (상태, 헤더, 본문). HTTP 오류도 (상태, ...)로 돌려주고, 닿지 않으면 OSError 계열을 그대로 냄"""
        req = urllib.request.Request(full_url, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=tls.context()) as r:
                return r.status, dict(r.headers), r.read()
        except urllib.error.HTTPError as e:
            try:
                raw = e.read()
            except OSError:
                raw = b""
            return e.code, dict(e.headers or {}), raw

    def request(self, method, path, params=None, body=None, data=None, headers=None, auth=True, token=None,
                timeout=None):
        """요청을 보내고 (상태, 헤더, 본문 바이트)를 돌려줍니다. 2xx 가 아니면 ApiError/AuthError, 닿지 않으면 NetError.
        path: "/rest/v1/saves" 처럼 서버 주소 뒤. params: 쿼리 (dict 또는 (키, 값) 목록).
        body: JSON 으로 보낼 값 (data 를 주면 그 바이트를 그대로). auth=False 면 사용자 토큰을 보내지 않음.
        token: 이 요청에만 쓸 사용자 토큰 (예: 계정 합치기 직전의 다른 계정)."""
        full = self.url + path
        if params:
            full += ("&" if "?" in full else "?") + urllib.parse.urlencode(params, doseq=True, safe=",.()*:\"")
        headers = dict(headers or {})
        if body is not None and data is None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers.setdefault("Content-Type", "application/json")
        timeout = timeout or self.timeout
        forced = False
        attempt = 0
        while True:
            bearer = token
            if bearer is None and auth and self.token:
                bearer = self.token(forced)
                if bearer is None and forced:   # 새로 받으려 했는데 로그인이 풀림: 익명으로 다시 보내지 않음
                    raise AuthError(401, "not_authenticated", "not_authenticated")
            try:
                status, rh, raw = self._once(method, full, data, self._headers(headers, bearer), timeout)
            except (urllib.error.URLError, OSError, http.client.HTTPException) as e:
                if attempt < self.retries and not no_retry(e):
                    self.sleep(self.backoff * (2 ** attempt))
                    attempt += 1
                    continue
                raise NetError(cause=e) from e
            if status in RETRY_STATUS and attempt < self.retries:
                self.sleep(self.backoff * (2 ** attempt))
                attempt += 1
                continue
            if is_html(rh):                     # 프록시·로그인 페이지가 대신 답함 (Supabase 는 HTML 을 보내지 않음)
                raise NetError(BLOCKED_TEXT)
            if status == 401 and bearer and token is None and self.token and not forced:
                forced = True                   # 토큰이 막 만료됐을 수 있음: 새로 받아 한 번만 더
                continue
            if 200 <= status < 300:
                return status, rh, raw
            raise parse_error(status, raw)

    def probe(self, timeout=PROBE_TIMEOUT):
        """서버(프록시를 쓰면 프록시)까지 연결이 되는지만 봅니다. HTTP 요청은 보내지 않습니다.
        주소 찾기(DNS)까지 timeout 초 안에 끝나지 않거나 연결이 안 되면 NetError. 스레드에서 부르세요."""
        target = connect_target(self.url)
        out = {}

        def work():
            try:
                socket.create_connection(target, timeout=timeout).close()
                out["ok"] = True
            except OSError as e:
                out["err"] = e

        t = threading.Thread(target=work, name="ssalmeok-probe", daemon=True)   # DNS 는 시간 제한이 없어 스레드로 감쌈
        t.start()
        t.join(timeout)
        if not out.get("ok"):
            raise NetError(cause=out.get("err"))

    def call(self, method, path, **kw):
        """request 와 같지만 본문을 JSON 으로 읽어 돌려줍니다 (본문이 없으면 None)"""
        _, _, raw = self.request(method, path, **kw)
        if not raw:
            return None
        try:
            return json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as e:
            raise ApiError(200, "bad_json", "응답 모양이 이상해요") from e

    # ---------- REST (PostgREST) ----------
    @staticmethod
    def _query(columns=None, filters=None, order=None, limit=None):
        q = []
        if columns:
            q.append(("select", columns))
        for k, v in (filters or {}).items():
            q.append((k, v))
        if order:
            q.append(("order", order))
        if limit is not None:
            q.append(("limit", str(int(limit))))
        return q

    def select(self, table, columns="*", filters=None, order=None, limit=None):
        """행 목록. filters: {"user_id": eq(uid)} 처럼 PostgREST 필터"""
        return self.call("GET", f"/rest/v1/{table}", params=self._query(columns, filters, order, limit)) or []

    def insert(self, table, rows, returning=True):
        prefer = "return=representation" if returning else "return=minimal"
        return self.call("POST", f"/rest/v1/{table}", body=rows, headers={"Prefer": prefer}) or []

    def upsert(self, table, rows, on_conflict=None, returning=True):
        """있으면 고치고 없으면 넣기. on_conflict: 겹침을 볼 열 (기본은 기본 키)"""
        prefer = "resolution=merge-duplicates," + ("return=representation" if returning else "return=minimal")
        params = [("on_conflict", on_conflict)] if on_conflict else None
        return self.call("POST", f"/rest/v1/{table}", params=params, body=rows, headers={"Prefer": prefer}) or []

    def update(self, table, values, filters, returning=True):
        """filters 에 맞는 행을 고침. 필터 없이 모든 행을 고치는 일은 막습니다."""
        if not filters:
            raise ValueError("update 에는 필터가 필요해요")
        prefer = "return=representation" if returning else "return=minimal"
        return self.call("PATCH", f"/rest/v1/{table}", params=self._query(filters=filters), body=values,
                         headers={"Prefer": prefer}) or []

    def delete(self, table, filters):
        if not filters:
            raise ValueError("delete 에는 필터가 필요해요")
        return self.call("DELETE", f"/rest/v1/{table}", params=self._query(filters=filters),
                         headers={"Prefer": "return=representation"}) or []

    def rpc(self, name, args=None):
        """데이터베이스 함수 부르기 (POST /rest/v1/rpc/<name>). 돌려준 값 그대로"""
        return self.call("POST", f"/rest/v1/rpc/{name}", body=args or {})

    # ---------- 저장소 (Storage) ----------
    @staticmethod
    def _object_path(path):
        return urllib.parse.quote(path.lstrip("/"), safe="/")

    def public_url(self, bucket, path):
        """공개 버킷 파일의 주소"""
        return f"{self.url}/storage/v1/object/public/{bucket}/{self._object_path(path)}"

    def upload(self, bucket, path, data, content_type="application/octet-stream", upsert=True, cache_control=None):
        """파일 올리기 (있으면 덮어씀). 권한은 서버의 저장소 정책이 정함.
        cache_control: 공개 주소의 캐시 시간(초). 주지 않으면 서버 기본값(1시간)"""
        headers = {"Content-Type": content_type, "x-upsert": "true" if upsert else "false"}
        if cache_control is not None:
            headers["cache-control"] = f"max-age={int(cache_control)}"
        return self.call("POST", f"/storage/v1/object/{bucket}/{self._object_path(path)}", data=bytes(data),
                         headers=headers)

    def download(self, bucket, path, public=True, params=None):
        """파일 받기 (바이트). public=True 면 공개 주소에서 (로그인 필요 없음).
        params: 주소 뒤에 붙일 값 (예: {"v": 판} - 같은 이름으로 다시 올린 파일을 예전 캐시 대신 받으려고)"""
        kind = "public/" if public else "authenticated/"
        _, _, raw = self.request("GET", f"/storage/v1/object/{kind}{bucket}/{self._object_path(path)}",
                                 params=params, auth=not public, headers={"Accept": "*/*"})
        return raw

    # ---------- Edge Function ----------
    def invoke(self, name, body=None, token=None):
        """Edge Function 부르기 (POST /functions/v1/<name>, 사용자 토큰을 Bearer 로)"""
        return self.call("POST", f"/functions/v1/{name}", body=body if body is not None else {}, token=token)
