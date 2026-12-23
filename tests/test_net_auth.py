"""로그인(net/auth.py) 테스트: PKCE 값, 로컬 콜백 서버(포트 고르기, 결과 쪽, 닫기), 코드 교환, 새로 받기,
자동 새로 받기, 되살리기, 로그아웃, 로그인 방법 연결·끊기. 가짜 Supabase 서버만 씁니다."""
import re
import socket
import threading
import unittest
from unittest import mock
import urllib.error
import urllib.parse
import urllib.request

from net_fake import FakeSupabase, free_ports, token_response

from ssalmeok.net import auth as A
from ssalmeok.net.client import ApiError, AuthError, Client, NetError

KEY = "sb_publishable_test"


class MemStore:
    def __init__(self, token=None):
        self.token = token
        self.saved = []
        self.deleted = 0

    def load(self):
        return self.token

    def save(self, t):
        self.token = t
        self.saved.append(t)
        return True

    def delete(self):
        self.token = None
        self.deleted += 1


def get(url):
    """브라우저 대신 콜백 주소를 엽니다: (상태, 본문 글)"""
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return r.status, r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8")


class Clock:
    def __init__(self, t=1_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


class PkceTest(unittest.TestCase):
    def test_rfc7636_vector(self):
        self.assertEqual(A.challenge_of("dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"),
                         "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM")

    def test_verifier_shape(self):
        v = A.make_verifier()
        self.assertTrue(43 <= len(v) <= 128)
        self.assertRegex(v, r"^[A-Za-z0-9_-]+$")
        self.assertNotEqual(v, A.make_verifier())
        self.assertNotIn("=", A.challenge_of(v))


class Base(unittest.TestCase):
    def setUp(self):
        self.srv = FakeSupabase()
        self.clock = Clock()
        self.store = MemStore()
        self.client = Client(self.srv.url, KEY, sleep=lambda s: None)
        self.auth = A.Auth(self.client, self.store, clock=self.clock)
        self.ports = free_ports(3)

    def tearDown(self):
        self.srv.close()

    def login(self, **kw):
        self.srv.on("POST", "/auth/v1/token", (200, token_response(expires_at=self.clock.t + 3600, **kw)))
        p = self.auth.start_login("google", self.ports)
        get(f"http://127.0.0.1:{p.port}/callback?code=c1")
        return p.wait(5)


class CallbackTest(Base):
    def test_login_url_and_exchange(self):
        self.srv.on("POST", "/auth/v1/token", (200, token_response(expires_at=self.clock.t + 3600)))
        p = self.auth.start_login("google", self.ports)
        self.assertEqual(p.port, self.ports[0])
        u = urllib.parse.urlsplit(p.url)
        self.assertEqual(u.path, "/auth/v1/authorize")
        q = dict(urllib.parse.parse_qsl(u.query))
        self.assertEqual(q["provider"], "google")
        self.assertEqual(q["redirect_to"], f"http://localhost:{self.ports[0]}/callback")
        self.assertEqual(q["code_challenge"], A.challenge_of(p.verifier))
        self.assertEqual(q["code_challenge_method"], "s256")
        status, body = get(f"http://127.0.0.1:{p.port}/favicon.ico")
        self.assertEqual(status, 404)                       # 다른 주소는 끝내지 않음
        self.assertFalse(p.server.done.is_set())
        status, body = get(f"http://127.0.0.1:{p.port}/callback?code=abc&state=x")
        self.assertEqual(status, 200)
        self.assertIn("로그인됐어요", body)
        self.assertIn("닫아도 돼요", body)
        s = p.wait(5)
        r = self.srv.find("POST", "/auth/v1/token")[0]
        self.assertEqual(r.query, {"grant_type": "pkce"})
        self.assertEqual(r.json(), {"auth_code": "abc", "code_verifier": p.verifier})
        self.assertNotIn("authorization", r.headers)
        self.assertEqual((s.access_token, s.refresh_token, s.user_id), ("acc1", "ref1", "u1"))
        self.assertEqual(s.providers(), ["google"])
        self.assertEqual(s.identities[0]["identity_id"], "id-g")
        self.assertIs(self.auth.session, s)
        self.assertEqual(self.store.saved, ["ref1"])
        with self.assertRaises(OSError):                     # 끝나면 로컬 서버를 닫음
            socket.create_connection(("127.0.0.1", p.port), timeout=1).close()

    def test_port_fallback(self):
        busy = socket.socket()
        busy.bind(("127.0.0.1", self.ports[0]))
        busy.listen(1)
        try:
            p = self.auth.start_login("kakao", self.ports)
            self.assertEqual(p.port, self.ports[1])
            self.assertIn(f"localhost%3A{self.ports[1]}", p.url)
            p.close()
        finally:
            busy.close()

    def test_no_free_port(self):
        socks = []
        try:
            for port in self.ports:
                s = socket.socket()
                s.bind(("127.0.0.1", port))
                s.listen(1)
                socks.append(s)
            with self.assertRaises(A.LoginError) as cm:
                self.auth.start_login("google", self.ports)
            self.assertEqual(cm.exception.code, "no_port")
        finally:
            for s in socks:
                s.close()

    def test_bad_provider(self):
        with self.assertRaises(A.LoginError):
            self.auth.start_login("github", self.ports)

    def test_access_denied(self):
        p = self.auth.start_login("google", self.ports)
        status, body = get(f"http://127.0.0.1:{p.port}/callback?error=access_denied&error_description=denied")
        self.assertIn("로그인하지 못했어요", body)
        with self.assertRaises(A.LoginError) as cm:
            p.wait(5)
        self.assertEqual(cm.exception.code, "access_denied")
        self.assertEqual(self.srv.requests, [])

    def fail_login(self, query):
        """콜백이 오류로 돌아온 로그인: (브라우저 쪽 글, LoginError)"""
        p = self.auth.start_login("discord", self.ports)
        _, body = get(f"http://127.0.0.1:{p.port}/callback?{query}")
        with self.assertRaises(A.LoginError) as cm:
            p.wait(5)
        return body, cm.exception

    def test_unverified_email_is_not_cancel(self):
        """Supabase 는 이메일 미인증도 error=access_denied 로 보냄: 취소가 아니라 인증하라고 알림"""
        for query in ("error=access_denied&error_code=provider_email_needs_verification"
                      "&error_description=Unverified+email+with+discord",
                      "error=server_error&error_code=email_address_not_authorized&error_description=x",
                      "error=server_error&error_code=over_email_send_rate_limit&error_description=x",
                      "error=server_error&error_code=unexpected_failure"
                      "&error_description=Error+sending+confirmation+email"):
            with self.subTest(query=query):
                body, err = self.fail_login(query)
                self.assertEqual(str(err), A.EMAIL_UNVERIFIED_TEXT)
                self.assertIn(A.EMAIL_UNVERIFIED_TEXT, body)

    def test_no_email(self):
        body, err = self.fail_login("error=server_error&error_code=unexpected_failure"
                                    "&error_description=Error+getting+user+email+from+external+provider")
        self.assertEqual(str(err), A.EMAIL_MISSING_TEXT)
        self.assertIn(A.EMAIL_MISSING_TEXT, body)

    def test_access_denied_with_other_code(self):
        """error_code 가 있는 access_denied(막힌 계정 등)는 취소가 아님"""
        body, err = self.fail_login("error=access_denied&error_code=user_banned&error_description=User+is+banned")
        self.assertIn("User is banned", str(err))
        self.assertEqual(err.code, "user_banned")
        self.assertNotIn("취소", body)

    def test_error_description_escaped(self):
        p = self.auth.start_login("google", self.ports)
        _, body = get(f"http://127.0.0.1:{p.port}/callback?error=server_error&error_description=%3Cb%3Ex")
        self.assertIn("&lt;b&gt;x", body)
        with self.assertRaises(A.LoginError):
            p.wait(5)

    def test_identity_taken_in_callback(self):
        p = self.auth.start_login("google", self.ports)
        _, body = get(f"http://127.0.0.1:{p.port}/callback?error=invalid_request&error_code=identity_already_exists"
                      "&error_description=Identity+is+already+linked+to+another+user")
        self.assertIn("다른 계정", body)
        with self.assertRaises(A.IdentityTakenError):
            p.wait(5)

    def test_callback_without_code_keeps_waiting(self):
        p = self.auth.start_login("google", self.ports)
        status, _ = get(f"http://127.0.0.1:{p.port}/callback")
        self.assertEqual(status, 400)
        self.assertFalse(p.server.done.is_set())
        p.close()

    def test_cancel_and_timeout(self):
        p = self.auth.start_login("google", self.ports)
        threading.Timer(0.2, p.cancel).start()
        with self.assertRaises(A.LoginError) as cm:
            p.wait(5)
        self.assertEqual(cm.exception.code, "cancelled")
        p = self.auth.start_login("google", self.ports)
        self.assertEqual(p.port, self.ports[0])             # 앞의 서버가 닫혀서 같은 포트를 다시 씀
        with self.assertRaises(A.LoginError) as cm:
            p.wait(0.3)
        self.assertEqual(cm.exception.code, "timeout")

    def test_exchange_failure(self):
        self.srv.on("POST", "/auth/v1/token", (400, {"error_code": "bad_code_verifier", "msg": "bad"}))
        p = self.auth.start_login("google", self.ports)
        get(f"http://127.0.0.1:{p.port}/callback?code=x")
        with self.assertRaises(ApiError):
            p.wait(5)
        self.assertIsNone(self.auth.session)


class SessionTest(Base):
    def test_from_response_expires_in(self):
        s = A.Session.from_response(token_response(), now=100.0)
        self.assertEqual(s.expires_at, 3700.0)
        with self.assertRaises(ApiError):
            A.Session.from_response({"access_token": "x"})

    def test_parse_identities(self):
        ids = A.parse_identities([{"identity_id": "uuid-1", "id": "sub", "provider": "kakao",
                                   "identity_data": {"email": "k@k"}}, {"provider": ""}, "x"])
        self.assertEqual(ids, [{"identity_id": "uuid-1", "provider": "kakao", "email": "k@k"}])

    def test_refresh(self):
        self.login()
        self.srv.on("POST", "/auth/v1/token", (200, token_response(access="acc2", refresh="ref2",
                                                                   expires_at=self.clock.t + 3600, identities=[])))
        s = self.auth.refresh()
        r = self.srv.find("POST", "/auth/v1/token")[-1]
        self.assertEqual(r.query, {"grant_type": "refresh_token"})
        self.assertEqual(r.json(), {"refresh_token": "ref1"})
        self.assertEqual(s.access_token, "acc2")
        self.assertEqual(s.providers(), ["google"])          # 응답에 목록이 없으면 앞의 것을 유지
        self.assertEqual(self.store.token, "ref2")

    def test_auto_refresh(self):
        self.login()
        self.assertEqual(self.auth.access_token(), "acc1")
        self.assertEqual(len(self.srv.requests), 1)          # 아직 충분히 남음: 새로 받지 않음
        self.clock.t += 3600 - 59                            # 만료 59초 전
        self.srv.on("POST", "/auth/v1/token", (200, token_response(access="acc2", refresh="ref2",
                                                                   expires_at=self.clock.t + 3600)))
        self.assertEqual(self.auth.access_token(), "acc2")
        self.assertEqual(len(self.srv.requests), 2)

    def test_client_uses_auth_token(self):
        self.login()
        self.srv.on("GET", "/rest/v1/saves", (200, []))
        self.client.select("saves")
        self.assertEqual(self.srv.find("GET")[0].headers["authorization"], "Bearer acc1")

    def test_refresh_rejected_forgets(self):
        self.login()
        self.srv.on("POST", "/auth/v1/token", (400, {"error_code": "refresh_token_not_found", "msg": "x"}))
        with self.assertRaises(AuthError):
            self.auth.refresh()
        self.assertIsNone(self.auth.session)
        self.assertIsNone(self.store.token)

    def test_auto_refresh_offline_keeps_token(self):
        self.login()
        self.clock.t += 4000
        self.client.url = "http://127.0.0.1:1"
        self.client.retries = 0
        with mock.patch.object(self.client, "_once", side_effect=ConnectionRefusedError()):
            self.assertEqual(self.auth.access_token(), "acc1")
        self.assertIsNotNone(self.auth.session)

    def test_restore(self):
        self.store.token = "saved"
        self.srv.on("POST", "/auth/v1/token", (200, token_response(expires_at=self.clock.t + 3600)))
        s = self.auth.restore()
        self.assertEqual(s.user_id, "u1")
        self.assertEqual(self.srv.requests[0].json(), {"refresh_token": "saved"})

    def test_restore_nothing_or_bad(self):
        self.assertIsNone(self.auth.restore())
        self.assertEqual(self.srv.requests, [])
        self.store.token = "old"
        self.srv.on("POST", "/auth/v1/token", (400, {"error_code": "refresh_token_already_used"}))
        self.assertIsNone(self.auth.restore())
        self.assertIsNone(self.store.token)

    def test_restore_offline_keeps_token(self):
        self.store.token = "saved"
        with mock.patch.object(self.client, "_once", side_effect=ConnectionRefusedError()):
            self.client.retries = 0
            with self.assertRaises(NetError):
                self.auth.restore()
        self.assertEqual(self.store.token, "saved")

    def test_logout(self):
        self.login()
        self.srv.on("POST", "/auth/v1/logout", (204, None))
        self.auth.logout()
        r = self.srv.find("POST", "/auth/v1/logout")[0]
        self.assertEqual(r.query, {"scope": "local"})
        self.assertEqual(r.headers["authorization"], "Bearer acc1")
        self.assertIsNone(self.auth.session)
        self.assertIsNone(self.store.token)
        self.assertIsNone(self.auth.access_token())

    def test_logout_offline_still_clears(self):
        self.login()
        self.srv.on("POST", "/auth/v1/logout", (500, {}))
        self.auth.logout()
        self.assertFalse(self.auth.logged_in)

    def test_get_user_updates_identities(self):
        self.login()
        self.srv.on("GET", "/auth/v1/user", (200, {"id": "u1", "email": "n@n", "identities": [
            {"identity_id": "i1", "provider": "google"}, {"identity_id": "i2", "provider": "kakao"}]}))
        self.auth.get_user()
        self.assertEqual(self.auth.session.providers(), ["google", "kakao"])
        self.assertEqual(self.auth.session.email, "n@n")


class LinkTest(Base):
    def test_start_link(self):
        self.login()
        self.srv.on("GET", "/auth/v1/user/identities/authorize", (200, {"url": "https://kauth.example/authorize?x=1"}))
        p = self.auth.start_link("kakao", self.ports)
        self.assertEqual(p.url, "https://kauth.example/authorize?x=1")
        r = self.srv.find("GET", "/auth/v1/user/identities/authorize")[0]
        self.assertEqual(r.headers["authorization"], "Bearer acc1")
        self.assertEqual(r.query["provider"], "kakao")
        self.assertEqual(r.query["skip_http_redirect"], "true")
        self.assertEqual(r.query["code_challenge"], A.challenge_of(p.verifier))
        self.assertEqual(r.query["code_challenge_method"], "s256")
        self.assertEqual(r.query["redirect_to"], f"http://localhost:{p.port}/callback")
        self.srv.on("POST", "/auth/v1/token", (200, token_response(access="acc3", expires_at=self.clock.t + 3600)))
        self.srv.on("GET", "/auth/v1/user", (200, {"id": "u1", "identities": [
            {"identity_id": "id-g", "provider": "google"}, {"identity_id": "id-k", "provider": "kakao"}]}))
        get(f"http://127.0.0.1:{p.port}/callback?code=linkcode")
        s = p.wait(5)
        self.assertEqual(s.user_id, "u1")
        self.assertEqual(self.auth.session.providers(), ["google", "kakao"])

    def test_link_needs_login_and_new_provider(self):
        with self.assertRaises(AuthError):
            self.auth.start_link("kakao", self.ports)
        self.login()
        with self.assertRaises(A.LoginError) as cm:
            self.auth.start_link("google", self.ports)
        self.assertEqual(cm.exception.code, "already_linked")

    def test_link_without_url_closes_server(self):
        self.login()
        self.srv.on("GET", "/auth/v1/user/identities/authorize", (200, {}))
        with self.assertRaises(ApiError):
            self.auth.start_link("kakao", self.ports)
        p = self.auth.start_login("google", self.ports)      # 포트가 풀렸음
        self.assertEqual(p.port, self.ports[0])
        p.close()

    def test_link_identity_taken_on_exchange(self):
        self.login()
        self.srv.on("GET", "/auth/v1/user/identities/authorize", (200, {"url": "https://x"}))
        p = self.auth.start_link("kakao", self.ports)
        self.srv.on("POST", "/auth/v1/token", (422, {"error_code": "identity_already_exists",
                                                     "msg": "Identity is already linked to another user"}))
        get(f"http://127.0.0.1:{p.port}/callback?code=c")
        with self.assertRaises(A.IdentityTakenError):
            p.wait(5)

    def test_unlink_refuses_last(self):
        self.login()
        self.srv.on("GET", "/auth/v1/user", (200, {"id": "u1", "identities": [{"identity_id": "id-g", "provider": "google"}]}))
        with self.assertRaises(A.LastIdentityError):
            self.auth.unlink("id-g")
        self.assertEqual(self.srv.find("DELETE"), [])

    def test_unlink(self):
        self.login()
        two = {"id": "u1", "identities": [{"identity_id": "id-g", "provider": "google"},
                                          {"identity_id": "id-k", "provider": "kakao"}]}
        one = {"id": "u1", "identities": [{"identity_id": "id-g", "provider": "google"}]}
        self.srv.on("GET", "/auth/v1/user", (200, two), (200, one))
        self.srv.on("DELETE", "/auth/v1/user/identities/id-k", (200, {}))
        left = self.auth.unlink("id-k")
        self.assertEqual([i["provider"] for i in left], ["google"])
        self.assertEqual(self.srv.find("DELETE")[0].headers["authorization"], "Bearer acc1")
        with self.assertRaises(A.LoginError):
            self.srv.on("GET", "/auth/v1/user", (200, two))
            self.auth.unlink("nope")

    def test_unlink_server_refuses(self):
        self.login()
        two = {"id": "u1", "identities": [{"identity_id": "a", "provider": "google"},
                                          {"identity_id": "b", "provider": "kakao"}]}
        self.srv.on("GET", "/auth/v1/user", (200, two))
        self.srv.on("DELETE", "/auth/v1/user/identities/b", (422, {"error_code": "single_identity_not_deletable"}))
        with self.assertRaises(A.LastIdentityError):
            self.auth.unlink("b")


if __name__ == "__main__":
    unittest.main()
