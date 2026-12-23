"""쌀먹 - 로그인 (Supabase Auth, 데스크톱 OAuth + PKCE). 화면과 무관.
순서 (docs/plans/2026-12-04-온라인-계정-동기화-친구-펫서버.md "로그인"):
1. start_login(provider): code_verifier 를 만들고, 127.0.0.1 의 첫 빈 포트(config.CALLBACK_PORTS)에 한 번 쓰는 로컬 서버를 엽니다.
   돌려받은 PendingLogin.url 을 브라우저로 엽니다 (GET /auth/v1/authorize?provider=..&redirect_to=..&code_challenge=..
   &code_challenge_method=s256).
2. 브라우저가 http://localhost:<포트>/callback?code=... 로 돌아오면 로컬 서버가 "로그인됐어요" 쪽을 보여 주고,
   PendingLogin.wait() 가 POST /auth/v1/token?grant_type=pkce {auth_code, code_verifier} 로 세션을 받습니다.
3. refresh token 은 store(운영체제 보안 저장소, platform/secret_store.py 를 화면이 넘겨 줌)에만 두고
   access token 은 메모리에만 둡니다. 만료 1분 전이면 access_token() 이 알아서 새로 받습니다.
직접 연결(한 사람 = 한 계정): start_link(provider) 가 로그인한 사용자 토큰으로 GET /auth/v1/user/identities/authorize
(skip_http_redirect=true 면 JSON {url})를 받아 같은 콜백·PKCE 교환을 합니다. 다른 계정에 이미 붙은 로그인 방법이면
IdentityTakenError. 연결 끊기(unlink)는 로그인 방법이 하나만 남으면 막습니다 (서버도 막음).
확인한 문서: https://github.com/supabase/auth (internal/api/token.go, identity.go, external.go, models/flow_state.go)"""
import base64
import hashlib
import html
import http.server
import os
import secrets
import socket
import socketserver
import threading
import time
import urllib.parse
from dataclasses import dataclass, field

from ssalmeok.net import config
from ssalmeok.net.client import ApiError, AuthError, Client, NetError, OnlineError

LOGIN_TIMEOUT = 300             # 브라우저에서 로그인을 기다리는 최대 시간(초)
REFRESH_MARGIN = 60             # 만료까지 이보다 적게 남으면 새로 받음(초)
HANDLER_TIMEOUT = 5             # 브라우저 연결 하나를 기다리는 시간(초). 미리 열어 둔 빈 연결이 서버를 붙잡지 않게
LOGIN, LINK = "login", "link"
OFFLINE_LOGIN_TEXT = "인터넷에 연결되지 않아 로그인할 수 없어요. 연결을 확인한 뒤 다시 해 주세요."
# 제공자(디스코드 등)의 이메일 때문에 로그인하지 못함 (이슈 #312). 웹 web/src/net/auth.ts 도 같은 글·같은 규칙
EMAIL_UNVERIFIED_TEXT = "그 계정의 이메일이 아직 인증되지 않았어요. 로그인한 서비스(디스코드 등)에서 이메일 인증을 마친 뒤 다시 해 주세요."
EMAIL_MISSING_TEXT = "그 계정의 이메일을 받지 못했어요. 로그인한 서비스(디스코드 등)에 이메일을 등록하고 인증한 뒤 다시 해 주세요."
CANCELLED_TEXT = "로그인을 취소했어요."
# 이메일 미인증이면 Supabase 가 확인 메일을 보내려 하고, 그 결과에 따라 아래 중 하나로 돌아옴
EMAIL_UNVERIFIED_CODES = ("provider_email_needs_verification", "email_address_not_authorized",
                          "over_email_send_rate_limit", "email_not_confirmed")
EMAIL_UNVERIFIED_DESC = "Error sending confirmation email"                  # 코드가 unexpected_failure 라 글로 봄
EMAIL_MISSING_DESC = "Error getting user email from external provider"      # 위와 같음


class LoginError(OnlineError):
    """로그인·연결이 끝나지 못함. code: 'cancelled' / 'timeout' / 'no_port' / 서버가 보낸 error_code 등"""

    def __init__(self, message, code=""):
        super().__init__(message)
        self.code = code


class IdentityTakenError(LoginError):
    """연결하려는 로그인 방법(Google·카카오 계정)이 이미 다른 사용자에게 붙어 있음 (identity_already_exists).
    그 계정으로 로그인해 계정 합치기를 하거나, 그 계정을 지운 뒤 연결해야 합니다."""

    def __init__(self, message="그 로그인 방법은 이미 다른 계정에 연결돼 있어요. 계정 합치기를 써 주세요."):
        super().__init__(message, "identity_already_exists")


class LastIdentityError(LoginError):
    """로그인 방법이 하나뿐이라 연결을 끊을 수 없음"""

    def __init__(self):
        super().__init__("로그인 방법이 하나뿐이라 연결을 끊을 수 없어요.", "single_identity_not_deletable")


# ---------- PKCE ----------
def make_verifier():
    """code_verifier: URL 에 안전한 글자 43~128자 (RFC 7636). 여기서는 86자"""
    return secrets.token_urlsafe(64)


def challenge_of(verifier):
    """S256 code_challenge = base64url(sha256(verifier)), 끝의 = 없이"""
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


# ---------- 세션 ----------
@dataclass
class Session:
    access_token: str
    refresh_token: str
    expires_at: float                       # 벽시계 초 (time.time() 기준)
    user_id: str
    email: str = ""
    identities: list = field(default_factory=list)   # [{"identity_id", "provider", "email"}]

    @classmethod
    def from_response(cls, d, now=None):
        """/auth/v1/token 응답으로 세션을 만듭니다. 모양이 이상하면 ApiError"""
        now = time.time() if now is None else now
        if not isinstance(d, dict) or not d.get("access_token") or not d.get("refresh_token"):
            raise ApiError(200, "bad_session", "로그인 응답 모양이 이상해요")
        user = d.get("user") if isinstance(d.get("user"), dict) else {}
        try:
            expires_at = float(d["expires_at"]) if d.get("expires_at") else now + float(d.get("expires_in") or 3600)
        except (TypeError, ValueError):
            expires_at = now + 3600
        s = cls(str(d["access_token"]), str(d["refresh_token"]), expires_at, str(user.get("id") or ""))
        s.apply_user(user)
        return s

    def apply_user(self, user):
        """GET /auth/v1/user 결과(사용자)로 이메일과 연결된 로그인 방법을 고칩니다"""
        if not isinstance(user, dict):
            return
        self.user_id = str(user.get("id") or self.user_id)
        self.email = str(user.get("email") or "")
        self.identities = parse_identities(user.get("identities"))

    def expires_in(self, now=None):
        return self.expires_at - (time.time() if now is None else now)

    def providers(self):
        return [i["provider"] for i in self.identities]


def parse_identities(raw):
    """사용자의 identities 목록을 [{"identity_id", "provider", "email"}] 로.
    연결 끊기(DELETE /user/identities/<id>)에는 identity_id(uuid)를 씁니다 (id 는 제공자 쪽 번호)."""
    out = []
    for it in raw if isinstance(raw, list) else []:
        if not isinstance(it, dict) or not it.get("provider"):
            continue
        data = it.get("identity_data") if isinstance(it.get("identity_data"), dict) else {}
        out.append({"identity_id": str(it.get("identity_id") or it.get("id") or ""),
                    "provider": str(it["provider"]),
                    "email": str(data.get("email") or it.get("email") or "")})
    return out


# ---------- 로컬 콜백 서버 ----------
PAGE = """<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><title>쌀먹</title>
<style>body{{font-family:sans-serif;background:#f6f1e3;color:#4a3b2a;display:flex;align-items:center;justify-content:center;
height:90vh;margin:0}}div{{background:#fffaf0;border:2px solid #d9c9a3;border-radius:16px;padding:32px 40px;text-align:center}}
h1{{font-size:22px;margin:0 0 12px}}p{{margin:0;color:#7a6a55}}</style></head>
<body><div><h1>{title}</h1><p>{body}</p></div></body></html>"""


def page(ok, detail=""):
    """브라우저에 보여 줄 쪽 (UTF-8 바이트)"""
    if ok:
        title, body = "로그인됐어요.", "이 창은 닫아도 돼요. 쌀먹으로 돌아가 주세요."
    else:
        title = "로그인하지 못했어요."
        body = (html.escape(detail) + "<br>" if detail else "") + "이 창을 닫고 쌀먹에서 다시 해 주세요."
    return PAGE.format(title=title, body=body).encode("utf-8")


class _Server(socketserver.ThreadingTCPServer):
    # Windows 의 SO_REUSEADDR 는 이미 쓰는 포트에도 붙어 버리므로 끕니다 (다음 후보 포트로 넘어가야 함)
    allow_reuse_address = os.name != "nt"     # Mac·리눅스: 방금 끝난 로그인 연결(TIME_WAIT)이 남아 있어도 같은 포트를 다시 쓰게 (듣고 있는 포트에는 여전히 못 붙음)
    daemon_threads = True

    def server_bind(self):
        if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


class CallbackServer:
    """로그인 결과를 한 번 받는 로컬 HTTP 서버 (127.0.0.1 만). ports 중 처음 비어 있는 포트를 씁니다.
    /callback 에 code 나 error 가 오면 result 에 담고 done 을 켭니다. 다른 주소(favicon 등)는 404."""

    def __init__(self, ports=None, path=config.CALLBACK_PATH):
        self.path = path
        self.result = None                  # {"code": ...} 또는 {"error", "error_code", "error_description"}
        self.done = threading.Event()
        self._server = None
        self._thread = None
        self.port = None
        last = None
        for port in ports or config.CALLBACK_PORTS:
            try:
                self._server = _Server(("127.0.0.1", port), self._handler())
                self.port = port
                break
            except OSError as e:
                last = e
        if self._server is None:
            raise LoginError("로그인에 쓸 포트를 열지 못했어요. 다른 프로그램을 끄고 다시 해 주세요.", "no_port") from last
        self._thread = threading.Thread(target=self._server.serve_forever, kwargs={"poll_interval": 0.1},
                                        name="ssalmeok-login", daemon=True)
        self._thread.start()

    @property
    def redirect_url(self):
        return config.redirect_url(self.port)

    def _handler(self):
        owner = self

        class Handler(http.server.BaseHTTPRequestHandler):
            timeout = HANDLER_TIMEOUT

            def do_GET(self):
                url = urllib.parse.urlsplit(self.path)
                if url.path != owner.path:
                    self._send(404, b"not found", "text/plain; charset=utf-8")
                    return
                q = urllib.parse.parse_qs(url.query)
                one = {k: v[0] for k, v in q.items() if v}
                if owner.done.is_set():
                    ok = bool(owner.result and owner.result.get("code"))
                    self._send(200, page(ok), "text/html; charset=utf-8")
                    return
                if one.get("code"):
                    owner.result = {"code": one["code"]}
                    body = page(True)
                elif one.get("error") or one.get("error_code"):
                    owner.result = {"error": one.get("error", ""), "error_code": one.get("error_code", ""),
                                    "error_description": one.get("error_description", "")}
                    body = page(False, _callback_message(owner.result))
                else:                           # code 도 error 도 없음 (브라우저가 미리 불러 본 것 등): 기다림
                    self._send(400, page(False, "로그인 정보가 없어요."), "text/html; charset=utf-8")
                    return
                self._send(200, body, "text/html; charset=utf-8")
                owner.done.set()

            def _send(self, status, body, ctype):
                self.send_response(status)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):     # 콘솔·로그에 남기지 않음 (주소에 code 가 있음)
                pass

        return Handler

    def wait(self, timeout=LOGIN_TIMEOUT, cancel=None):
        """결과가 오거나 cancel(threading.Event)이 켜지거나 시간이 지날 때까지 기다립니다. 결과 dict 또는 LoginError"""
        end = time.monotonic() + timeout
        while not self.done.wait(0.1):
            if cancel is not None and cancel.is_set():
                raise LoginError("로그인을 멈췄어요.", "cancelled")
            if time.monotonic() >= end:
                raise LoginError("로그인을 너무 오래 기다렸어요. 다시 해 주세요.", "timeout")
        return self.result

    def close(self):
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None


def _known_problem(result):
    """콜백 오류 중 까닭을 아는 것의 안내 글 (모르면 ''). Supabase 는 이메일 미인증·막힌 계정도 error=access_denied 로
    보내므로 error_code 를 먼저 보고, error_code 가 없는 access_denied 만 사용자가 취소한 것으로 봅니다."""
    code = result.get("error_code") or ""
    desc = result.get("error_description") or ""
    if code == "identity_already_exists":
        return IdentityTakenError().args[0]
    if code in EMAIL_UNVERIFIED_CODES or desc.startswith(EMAIL_UNVERIFIED_DESC):
        return EMAIL_UNVERIFIED_TEXT
    if desc.startswith(EMAIL_MISSING_DESC):
        return EMAIL_MISSING_TEXT
    if result.get("error") == "access_denied" and not code:
        return CANCELLED_TEXT
    return ""


def _callback_message(result):
    return _known_problem(result) or result.get("error_description") or "알 수 없는 이유예요."


class PendingLogin:
    """브라우저 로그인 한 번. url 을 브라우저로 열고 wait() 로 세션을 받습니다. cancel() 은 다른 스레드에서 불러도 됩니다."""

    def __init__(self, auth, kind, provider, server, verifier, url):
        self.auth = auth
        self.kind = kind
        self.provider = provider
        self.server = server
        self.verifier = verifier
        self.url = url
        self.cancelled = threading.Event()

    @property
    def port(self):
        return self.server.port

    def cancel(self):
        self.cancelled.set()

    def wait(self, timeout=LOGIN_TIMEOUT):
        """로그인을 마치고 Session 을 돌려줍니다. 실패하면 LoginError(IdentityTakenError 포함)/NetError/ApiError.
        끝나면 로컬 서버를 닫습니다."""
        try:
            result = self.server.wait(timeout, self.cancelled)
        finally:
            self.server.close()
        if not result.get("code"):
            code = result.get("error_code") or result.get("error") or ""
            if code == "identity_already_exists":
                raise IdentityTakenError()
            raise LoginError(_known_problem(result) or f"로그인하지 못했어요 ({_callback_message(result)})", code)
        try:
            session = self.auth.exchange(result["code"], self.verifier)
        except ApiError as e:
            if e.matches("identity_already_exists"):
                raise IdentityTakenError() from e
            raise
        if self.kind == LINK:
            try:
                self.auth.get_user()            # 새로 붙은 로그인 방법 목록
            except OnlineError:
                pass
        return session

    def close(self):
        self.server.close()


# ---------- 로그인 관리 ----------
class Auth:
    """로그인 상태 하나. client 의 token 으로 access_token 을 넘기면 요청마다 알아서 새 토큰을 씁니다.
    store: refresh token 을 두는 곳 (load() -> str|None, save(str) -> bool, delete()). None 이면 기억하지 않음.
    clock: 벽시계 (테스트용)."""

    def __init__(self, client=None, store=None, clock=time.time):
        self.client = client or Client()
        if self.client.token is None:
            self.client.token = self.access_token
        self.store = store
        self.clock = clock
        self.session = None
        self._lock = threading.RLock()      # refresh token 은 한 번만 쓸 수 있어 새로 받기를 한 줄로 세움

    @property
    def user_id(self):
        s = self.session
        return s.user_id if s else None

    @property
    def logged_in(self):
        return self.session is not None

    # ----- 주소 -----
    def authorize_url(self, provider, redirect_to, challenge):
        """로그인 시작 주소 (브라우저로 엶)"""
        q = urllib.parse.urlencode({"provider": provider, "redirect_to": redirect_to,
                                    "code_challenge": challenge, "code_challenge_method": "s256"})
        return f"{self.client.url}/auth/v1/authorize?{q}"

    @staticmethod
    def _check_provider(provider):
        if provider not in config.PROVIDERS:
            raise LoginError(f"지원하지 않는 로그인 방법이에요: {provider}", "bad_provider")

    # ----- 로그인 -----
    def check_reachable(self):
        """서버까지 연결이 되는지 빨리 봅니다 (Client.probe, 몇 초). 안 되면 NetError(OFFLINE_LOGIN_TEXT).
        인터넷이 없는 망에서 브라우저만 열어 두고 몇 분을 기다리지 않게 로그인 시작 전에 부릅니다."""
        probe = getattr(self.client, "probe", None)
        if probe is None:
            return
        try:
            probe()
        except NetError as e:
            raise NetError(OFFLINE_LOGIN_TEXT, cause=e.cause) from e

    def start_login(self, provider, ports=None):
        """브라우저 로그인을 시작합니다. PendingLogin 의 url 을 브라우저로 열고 wait() 하세요.
        서버에 닿지 않으면 브라우저를 열기 전에 NetError (check_reachable). 스레드에서 부르세요."""
        self._check_provider(provider)
        self.check_reachable()
        verifier = make_verifier()
        server = CallbackServer(ports)
        url = self.authorize_url(provider, server.redirect_url, challenge_of(verifier))
        return PendingLogin(self, LOGIN, provider, server, verifier, url)

    def exchange(self, code, verifier):
        """받은 code 를 세션으로 바꿉니다 (POST /auth/v1/token?grant_type=pkce)"""
        d = self.client.call("POST", "/auth/v1/token", params={"grant_type": "pkce"},
                             body={"auth_code": code, "code_verifier": verifier}, auth=False)
        return self._set(Session.from_response(d, self.clock()))

    def _set(self, session):
        with self._lock:
            self.session = session
            if self.store is not None:
                try:
                    self.store.save(session.refresh_token)
                except Exception:
                    pass                        # 기억하지 못해도 이번 실행에서는 로그인 상태
        return session

    def refresh(self, refresh_token=None):
        """refresh token 으로 새 세션 (POST /auth/v1/token?grant_type=refresh_token).
        토큰이 더 이상 맞지 않으면(400/401) AuthError 로 바꾸고 세션과 저장한 토큰을 지웁니다."""
        with self._lock:
            token = refresh_token or (self.session.refresh_token if self.session else None)
            if not token:
                raise AuthError(401, "not_authenticated", "not_authenticated")
            try:
                d = self.client.call("POST", "/auth/v1/token", params={"grant_type": "refresh_token"},
                                     body={"refresh_token": token}, auth=False)
            except ApiError as e:
                if e.status in (400, 401, 403):
                    self._forget()
                    raise AuthError(401, e.code or "refresh_failed", e.message, body=e.body) from e
                raise
            old = self.session
            s = Session.from_response(d, self.clock())
            if old and not s.identities and old.user_id == s.user_id:
                s.identities, s.email = old.identities, old.email
            return self._set(s)

    def restore(self):
        """저장해 둔 refresh token 으로 로그인을 되살립니다. 없거나 맞지 않으면 None (맞지 않는 토큰은 지움).
        서버에 닿지 않으면 NetError (토큰은 그대로 두고 나중에 다시)."""
        if self.store is None:
            return None
        try:
            token = self.store.load()
        except Exception:
            token = None
        if not token:
            return None
        try:
            return self.refresh(token)
        except AuthError:
            return None

    def access_token(self, force=False):
        """지금 쓸 access token (로그인 안 했으면 None). 만료 1분 전이거나 force 면 새로 받습니다.
        새로 받다가 서버에 닿지 않으면 지금 토큰을 그대로 돌려줍니다 (요청이 NetError 로 끝남)."""
        with self._lock:
            s = self.session
            if s is None:
                return None
            if force or s.expires_in(self.clock()) < REFRESH_MARGIN:
                try:
                    s = self.refresh()
                except NetError:
                    return s.access_token
                except AuthError:
                    return None
            return s.access_token

    def _forget(self):
        self.session = None
        if self.store is not None:
            try:
                self.store.delete()
            except Exception:
                pass

    def logout(self, scope="local"):
        """로그아웃: 서버에 알리고(실패해도 괜찮음) 세션과 저장한 토큰을 지웁니다. scope: local / global / others"""
        with self._lock:
            s = self.session
            if s is not None:
                try:
                    self.client.request("POST", "/auth/v1/logout", params={"scope": scope}, token=s.access_token)
                except OnlineError:
                    pass
            self._forget()

    def get_user(self):
        """서버의 내 사용자 정보 (GET /auth/v1/user). 세션의 이메일·로그인 방법 목록도 고칩니다."""
        if self.session is None:
            raise AuthError(401, "not_authenticated", "not_authenticated")
        user = self.client.call("GET", "/auth/v1/user")
        with self._lock:
            if self.session is not None:
                self.session.apply_user(user)
        return user

    # ----- 로그인 방법 연결 (한 사람 = 한 계정) -----
    def start_link(self, provider, ports=None):
        """로그인한 계정에 다른 로그인 방법을 붙이기 시작합니다 (Auth 설정의 Allow manual linking 이 켜져 있어야 함).
        PendingLogin 의 url 을 브라우저로 열고 wait() 하면 같은 사용자의 새 세션이 됩니다.
        이미 붙어 있는 제공자면 LoginError('already_linked')."""
        self._check_provider(provider)
        if self.session is None:
            raise AuthError(401, "not_authenticated", "not_authenticated")
        if provider in self.session.providers():
            raise LoginError("이미 연결된 로그인 방법이에요.", "already_linked")
        verifier = make_verifier()
        server = CallbackServer(ports)
        try:
            d = self.client.call("GET", "/auth/v1/user/identities/authorize",
                                 params={"provider": provider, "redirect_to": server.redirect_url,
                                         "code_challenge": challenge_of(verifier), "code_challenge_method": "s256",
                                         "skip_http_redirect": "true"})
        except Exception:
            server.close()
            raise
        url = d.get("url") if isinstance(d, dict) else None
        if not url:
            server.close()
            raise ApiError(200, "bad_link", "연결 주소를 받지 못했어요")
        return PendingLogin(self, LINK, provider, server, verifier, url)

    def unlink(self, identity_id):
        """로그인 방법 하나의 연결을 끊습니다 (DELETE /auth/v1/user/identities/<id>). 하나만 남으면 LastIdentityError."""
        if self.session is None:
            raise AuthError(401, "not_authenticated", "not_authenticated")
        self.get_user()                         # 최신 목록으로 확인
        ids = [i["identity_id"] for i in self.session.identities]
        if len(ids) <= 1:
            raise LastIdentityError()
        if identity_id not in ids:
            raise LoginError("연결된 로그인 방법이 아니에요.", "identity_not_found")
        try:
            self.client.request("DELETE", f"/auth/v1/user/identities/{urllib.parse.quote(identity_id, safe='')}")
        except ApiError as e:
            if e.matches("single_identity_not_deletable"):
                raise LastIdentityError() from e
            raise
        try:
            self.get_user()
        except OnlineError:
            self.session.identities = [i for i in self.session.identities if i["identity_id"] != identity_id]
        return self.session.identities
