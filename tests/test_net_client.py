"""온라인 통신(net/client.py, net/config.py) 테스트: 헤더, REST·저장소·함수 주소, 오류 읽기, 다시 시도.
가짜 Supabase 서버(net_fake.py)만 씁니다. 실행:  uv run python -m unittest discover tests"""
import os
import unittest
from unittest import mock

from net_fake import FakeSupabase, closed_url

from ssalmeok.net import config
from ssalmeok.net.client import ApiError, AuthError, Client, NetError, eq, in_, parse_error

KEY = "sb_publishable_test"


class Base(unittest.TestCase):
    def setUp(self):
        self.srv = FakeSupabase()
        self.sleeps = []
        self.c = Client(self.srv.url, KEY, sleep=self.sleeps.append)

    def tearDown(self):
        self.srv.close()


class ConfigTest(unittest.TestCase):
    def test_defaults_and_env(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop(config.URL_ENV, None)
            os.environ.pop(config.KEY_ENV, None)
            self.assertEqual(config.url(), config.SUPABASE_URL)
            self.assertTrue(config.key().startswith("sb_publishable_"))
            self.assertTrue(config.enabled())
        with mock.patch.dict(os.environ, {config.URL_ENV: "http://x.test/", config.KEY_ENV: "k"}):
            self.assertEqual(config.url(), "http://x.test")
            self.assertEqual(config.key(), "k")
        self.assertEqual(config.PROVIDERS, ("google", "kakao", "discord"))
        self.assertEqual(config.redirect_url(53682), "http://localhost:53682/callback")


class HeaderTest(Base):
    def test_anon_has_apikey_but_no_bearer(self):
        self.srv.on("GET", "/rest/v1/pets", (200, []))
        self.assertEqual(self.c.select("pets"), [])
        h = self.srv.requests[0].headers
        self.assertEqual(h["apikey"], KEY)
        self.assertNotIn("authorization", h)       # 공개용 키는 Bearer 로 보내지 않음
        self.assertTrue(h["user-agent"].startswith("ssalmeok/"))

    def test_user_token_as_bearer(self):
        self.c.token = lambda force=False: "user-jwt"
        self.srv.on("GET", "/rest/v1/saves", (200, []))
        self.c.select("saves")
        h = self.srv.requests[0].headers
        self.assertEqual(h["authorization"], "Bearer user-jwt")
        self.assertEqual(h["apikey"], KEY)

    def test_token_provider_none_means_anon(self):
        self.c.token = lambda force=False: None
        self.srv.on("GET", "/rest/v1/pets", (200, []))
        self.c.select("pets")
        self.assertNotIn("authorization", self.srv.requests[0].headers)


class RestTest(Base):
    def test_select_query(self):
        self.srv.on("GET", "/rest/v1/saves", (200, [{"a": 1}]))
        rows = self.c.select("saves", "a,b", {"user_id": eq("u-1")}, order="a.desc", limit=3)
        self.assertEqual(rows, [{"a": 1}])
        q = self.srv.requests[0].query
        self.assertEqual(q, {"select": "a,b", "user_id": "eq.u-1", "order": "a.desc", "limit": "3"})

    def test_upsert_prefer_and_conflict(self):
        self.srv.on("POST", "/rest/v1/saves", (201, [{"user_id": "u"}]))
        self.assertEqual(self.c.upsert("saves", {"user_id": "u"}, on_conflict="user_id"), [{"user_id": "u"}])
        r = self.srv.requests[0]
        self.assertEqual(r.headers["prefer"], "resolution=merge-duplicates,return=representation")
        self.assertEqual(r.query, {"on_conflict": "user_id"})
        self.assertEqual(r.json(), {"user_id": "u"})
        self.assertEqual(r.headers["content-type"], "application/json")

    def test_insert_update_delete(self):
        self.srv.on("POST", "/rest/v1/t", (201, [{"x": 1}]))
        self.srv.on("PATCH", "/rest/v1/t", (200, [{"x": 2}]))
        self.srv.on("DELETE", "/rest/v1/t", (200, []))
        self.assertEqual(self.c.insert("t", {"x": 1}), [{"x": 1}])
        self.assertEqual(self.c.update("t", {"x": 2}, {"id": eq(1)}), [{"x": 2}])
        self.assertEqual(self.c.delete("t", {"id": eq(1)}), [])
        self.assertEqual(self.srv.requests[1].query, {"id": "eq.1"})
        with self.assertRaises(ValueError):
            self.c.update("t", {"x": 1}, {})
        with self.assertRaises(ValueError):
            self.c.delete("t", None)

    def test_rpc_and_empty_body(self):
        self.srv.on("POST", "/rest/v1/rpc/my_profile", (200, {"nickname": "쌀"}))
        self.srv.on("POST", "/rest/v1/rpc/remove_friend", (204, None))
        self.assertEqual(self.c.rpc("my_profile"), {"nickname": "쌀"})
        self.assertIsNone(self.c.rpc("remove_friend", {"other": "x"}))
        self.assertEqual(self.srv.requests[0].json(), {})
        self.assertEqual(self.srv.requests[1].json(), {"other": "x"})

    def test_in_filter_quotes(self):
        self.assertEqual(in_(["a", "b"]), "in.(a,b)")
        self.assertEqual(in_(["a,b"]), 'in.("a,b")')


class StorageFunctionTest(Base):
    def test_public_url_and_download(self):
        self.assertEqual(self.c.public_url("pets", "cat/cat_walk_32px.gif"),
                         f"{self.srv.url}/storage/v1/object/public/pets/cat/cat_walk_32px.gif")
        self.c.token = lambda force=False: "jwt"
        self.srv.on("GET", "/storage/v1/object/public/pets/cat/a.gif", (200, b"GIF89a"))
        self.assertEqual(self.c.download("pets", "cat/a.gif"), b"GIF89a")
        self.assertNotIn("authorization", self.srv.requests[0].headers)   # 공개 파일은 토큰 없이

    def test_upload(self):
        self.c.token = lambda force=False: "jwt"
        self.srv.on("POST", "/storage/v1/object/pets/cat/a.gif", (200, {"Key": "pets/cat/a.gif"}))
        self.assertEqual(self.c.upload("pets", "cat/a.gif", b"GIF", "image/gif"), {"Key": "pets/cat/a.gif"})
        r = self.srv.requests[0]
        self.assertEqual(r.body, b"GIF")
        self.assertEqual(r.headers["x-upsert"], "true")
        self.assertEqual(r.headers["content-type"], "image/gif")
        self.assertEqual(r.headers["authorization"], "Bearer jwt")

    def test_invoke(self):
        self.c.token = lambda force=False: "jwt"
        self.srv.on("POST", "/functions/v1/account-delete", (200, {"ok": True}))
        self.assertEqual(self.c.invoke("account-delete"), {"ok": True})
        self.assertEqual(self.srv.requests[0].headers["authorization"], "Bearer jwt")
        self.srv.on("POST", "/functions/v1/x", (200, {}))
        self.c.invoke("x", token="other")
        self.assertEqual(self.srv.requests[1].headers["authorization"], "Bearer other")


class ErrorTest(Base):
    def test_postgrest_error(self):
        self.srv.on("POST", "/rest/v1/rpc/create_profile",
                    (400, {"code": "P0001", "message": "nickname_taken", "details": None, "hint": None}))
        with self.assertRaises(ApiError) as cm:
            self.c.rpc("create_profile", {"nickname": "a"})
        e = cm.exception
        self.assertEqual((e.status, e.code, e.message), (400, "P0001", "nickname_taken"))
        self.assertTrue(e.matches("nickname_taken"))
        self.assertFalse(e.matches("not_owner"))
        self.assertIn("닉네임", str(e))

    def test_401_is_auth_error(self):
        self.srv.on("GET", "/rest/v1/saves", (401, {"code": "PGRST301", "message": "JWT expired"}))
        with self.assertRaises(AuthError):
            self.c.select("saves")

    def test_auth_and_function_shapes(self):
        e = parse_error(422, b'{"code":422,"error_code":"identity_already_exists","msg":"Identity is already linked"}')
        self.assertEqual(e.code, "identity_already_exists")
        self.assertEqual(e.message, "Identity is already linked")
        e = parse_error(400, b'{"error":"invalid_grant","error_description":"Invalid Refresh Token"}')
        self.assertEqual((e.code, e.message), ("invalid_grant", "Invalid Refresh Token"))
        e = parse_error(400, b'{"error":"not_new"}')
        self.assertTrue(e.matches("not_new"))
        e = parse_error(500, b"<html>oops")
        self.assertEqual((e.status, e.code), (500, ""))
        self.assertIn("서버", str(e))


class RetryTest(Base):
    def test_retries_5xx_then_ok(self):
        self.srv.on("GET", "/rest/v1/pets", (503, {}), (502, {}), (200, [1]))
        self.assertEqual(self.c.select("pets"), [1])
        self.assertEqual(len(self.srv.requests), 3)
        self.assertEqual(self.sleeps, [0.5, 1.0])

    def test_gives_up_after_retries(self):
        self.srv.on("GET", "/rest/v1/pets", (503, {}))
        with self.assertRaises(ApiError) as cm:
            self.c.select("pets")
        self.assertEqual(cm.exception.status, 503)
        self.assertEqual(len(self.srv.requests), 3)

    def test_no_retry_on_4xx_or_500(self):
        self.srv.on("GET", "/rest/v1/a", (400, {}))
        self.srv.on("GET", "/rest/v1/b", (500, {}))
        for t in ("a", "b"):
            with self.assertRaises(ApiError):
                self.c.select(t)
        self.assertEqual(len(self.srv.requests), 2)
        self.assertEqual(self.sleeps, [])

    def test_offline_is_net_error(self):
        c = Client(closed_url(), KEY, retries=0, timeout=2)     # 진짜로 연결이 거부되는 주소 (한 번만)
        with self.assertRaises(NetError) as cm:
            c.select("pets")
        self.assertIn("연결", str(cm.exception))

    def test_network_error_retried(self):
        import urllib.error
        errs = [urllib.error.URLError("down"), ConnectionResetError("reset")]

        def once(*a):
            if errs:
                raise errs.pop(0)
            return 200, {}, b"[7]"
        with mock.patch.object(self.c, "_once", side_effect=once):
            self.assertEqual(self.c.select("pets"), [7])
        self.assertEqual(self.sleeps, [0.5, 1.0])
        with mock.patch.object(self.c, "_once", side_effect=ConnectionResetError()):
            with self.assertRaises(NetError):
                self.c.select("pets")

    def test_401_refreshes_once(self):
        calls = []

        def token(force=False):
            calls.append(force)
            return "new" if force else "old"
        self.c.token = token
        self.srv.on("GET", "/rest/v1/saves", lambda r: (200, ["ok"]) if r.headers["authorization"] == "Bearer new"
                    else (401, {"message": "JWT expired"}))
        self.assertEqual(self.c.select("saves"), ["ok"])
        self.assertEqual(calls, [False, True])

    def test_401_again_raises(self):
        self.c.token = lambda force=False: "t"
        self.srv.on("GET", "/rest/v1/saves", (401, {}))
        with self.assertRaises(AuthError):
            self.c.select("saves")
        self.assertEqual(len(self.srv.requests), 2)

    def test_401_and_session_gone_does_not_go_anon(self):
        self.c.token = lambda force=False: None if force else "t"
        self.srv.on("GET", "/rest/v1/saves", (401, {}))
        with self.assertRaises(AuthError):
            self.c.select("saves")
        self.assertEqual(len(self.srv.requests), 1)


if __name__ == "__main__":
    unittest.main()
