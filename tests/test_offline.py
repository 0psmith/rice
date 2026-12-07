"""인터넷이 없는 망(폐쇄망)·막힌 망에서의 동작 테스트. 진짜 인터넷과 진짜 저장 폴더는 쓰지 않습니다.
흉내 내는 경우:
(a) 주소를 못 찾음(DNS 실패): socket.getaddrinfo 를 바꿔 끼움
(b) 연결 거부: 아무도 듣지 않는 로컬 포트 (net_fake.closed_url)
(c) 붙잡힘: 연결은 받고 답하지 않는 로컬 서버 / 연결 시간 초과(socket.create_connection 을 바꿔 끼움)
(d) 회사·학교 프록시나 로그인 페이지가 HTML 쪽(403·407·200)을 대신 돌려줌: 정해 둔 답만 하는 로컬 서버
시간 제한은 아주 짧게 넣어서 테스트가 몇 초씩 기다리지 않게 합니다.
실행:  uv run python -m unittest discover tests"""
import http.server
import inspect
import json
import os
import socket
import tempfile
import threading
import time
import unittest
from unittest import mock

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로, 서버 주소를 닫힌 주소로 바꾸고 QApplication 을 만듦)
import test_online_service as tos
from net_fake import FakeSupabase, closed_url, free_ports
from test_window import APP, WindowCase

from PySide6.QtCore import QObject, Signal  # noqa: E402
from ssalmeok.ui.widgets.dialog import AppDialog  # noqa: E402

from ssalmeok.core import animals  # noqa: E402
from ssalmeok.net import auth as A  # noqa: E402
from ssalmeok.net import client as C  # noqa: E402
from ssalmeok.net import pets as P  # noqa: E402
from ssalmeok.net.client import Client, NetError  # noqa: E402
from ssalmeok.paths import resource_path  # noqa: E402
from ssalmeok.ui import pet_sync  # noqa: E402
from ssalmeok.ui.theme import consts  # noqa: E402
from ssalmeok.update import updater  # noqa: E402

KEY = "sb_publishable_test"
REAL_CHECK = updater.check          # WindowCase 가 setUp 에서 바꿔 끼우기 전의 진짜 확인
_REAL_GETADDRINFO = socket.getaddrinfo


def wait_until(cond, timeout=8.0):
    end = time.time() + timeout
    while time.time() < end:
        APP.processEvents()
        if cond():
            return True
        time.sleep(0.01)
    APP.processEvents()
    return cond()


def dns_fails(*a, **kw):
    """주소 찾기 실패 (인터넷이 없는 망에서 Windows 가 내는 것과 같은 오류)"""
    raise socket.gaierror(11001, "getaddrinfo failed")


def refused(*a, **kw):
    """연결 거부 (Windows 는 진짜로 닫힌 포트에 붙으면 한 번에 약 2초가 걸려서, 테스트는 바로 거부되게 바꿔 끼움.
    진짜 닫힌 포트는 test_net_client.test_offline_is_net_error 와 ProbeTest.test_probe_refused_real 이 봄)"""
    raise ConnectionRefusedError(10061, "actively refused")


def patch_refused(case):
    p = mock.patch("socket.create_connection", refused)
    p.start()
    case.addCleanup(p.stop)


class MemStore:
    def __init__(self, token=None):
        self.token = token

    def load(self):
        return self.token

    def save(self, t):
        self.token = t
        return True

    def delete(self):
        self.token = None


class Stub:
    """정해 둔 답 하나만 하는 로컬 HTTP 서버 (프록시 차단 페이지, 로그인 페이지 흉내). 받은 요청 수는 hits"""

    def __init__(self, status=403, ctype="text/html; charset=utf-8",
                 body=b"<html><body><h1>Access Denied</h1>blocked by proxy</body></html>"):
        self.hits = 0
        owner = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def _do(self):
                owner.hits += 1
                n = int(self.headers.get("Content-Length") or 0)
                if n:
                    self.rfile.read(n)
                self.send_response(status)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            do_GET = do_POST = do_PATCH = do_DELETE = _do

            def log_message(self, *a):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()

    @property
    def url(self):
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class Silent:
    """연결은 받고 아무 답도 하지 않는 서버 (붙잡힘). reply 를 주면 HTTP 가 아닌 그 글자를 보내고 끊음"""

    def __init__(self, reply=None):
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(16)
        self.conns = []
        self.reply = reply
        self.closed = False
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        while not self.closed:
            try:
                c, _ = self.sock.accept()
            except OSError:
                return
            self.conns.append(c)
            if self.reply is not None:
                try:
                    c.recv(65536)
                    c.sendall(self.reply)
                    c.close()
                except OSError:
                    pass

    @property
    def url(self):
        return f"http://127.0.0.1:{self.sock.getsockname()[1]}"

    def close(self):
        self.closed = True
        for c in self.conns:
            try:
                c.close()
            except OSError:
                pass
        self.sock.close()


# ---------- 통신 바탕 (net/client.py) ----------
class ClientOfflineTest(unittest.TestCase):
    def setUp(self):
        self.sleeps = []

    def client(self, url, **kw):
        kw.setdefault("sleep", self.sleeps.append)
        return Client(url, KEY, **kw)

    def test_timeouts_are_set_and_small(self):
        self.assertLessEqual(C.TIMEOUT, 10)
        self.assertLessEqual(C.PROBE_TIMEOUT, 5)
        self.assertEqual(Client("http://x.test", KEY).timeout, C.TIMEOUT)     # 기본값 None(무한)이 아님

    def test_dns_failure_is_quick_and_not_retried(self):
        c = self.client("https://nowhere.supabase.co", retries=2)
        t = time.monotonic()
        with mock.patch("socket.getaddrinfo", dns_fails):
            with self.assertRaises(NetError) as cm:
                c.select("pets")
        self.assertLess(time.monotonic() - t, 1.0)
        self.assertEqual(self.sleeps, [])                       # 다시 해도 같으므로 바로 오프라인
        self.assertEqual(str(cm.exception), C.OFFLINE_TEXT)

    def test_refused_is_net_error_after_short_retries(self):
        patch_refused(self)
        c = self.client(closed_url(), retries=2)
        with self.assertRaises(NetError):
            c.select("pets")
        self.assertEqual(self.sleeps, [0.5, 1.0])               # 연결 거부는 잠깐 뒤 다시 (서버 재시작일 수 있음)

    def test_hang_after_accept_times_out_once(self):
        srv = Silent()
        self.addCleanup(srv.close)
        c = self.client(srv.url, retries=2, timeout=0.3)
        t = time.monotonic()
        with self.assertRaises(NetError):
            c.select("pets")
        self.assertLess(time.monotonic() - t, 2.0)              # 0.3초 한 번 (다시 하지 않음)
        self.assertEqual(self.sleeps, [])

    def test_connect_timeout_not_retried(self):
        c = self.client("http://10.255.255.1:9", retries=2, timeout=0.2)

        def blackhole(*a, **kw):
            raise TimeoutError("timed out")
        with mock.patch("socket.create_connection", blackhole):
            with self.assertRaises(NetError):
                c.select("pets")
        self.assertEqual(self.sleeps, [])

    def test_proxy_html_403_is_offline_not_api_error(self):
        srv = Stub(403)
        self.addCleanup(srv.close)
        with self.assertRaises(NetError) as cm:
            self.client(srv.url, retries=2).select("pets")
        self.assertEqual(str(cm.exception), C.BLOCKED_TEXT)
        self.assertEqual(srv.hits, 1)

    def test_proxy_auth_407_and_captive_portal_200_are_offline(self):
        for status in (407, 200, 502):
            srv = Stub(status)
            self.addCleanup(srv.close)
            with self.subTest(status=status), self.assertRaises(NetError):
                self.client(srv.url, retries=0).call("POST", "/rest/v1/rpc/x", body={})

    def test_not_http_at_all_is_offline(self):
        srv = Silent(reply=b"SSH-2.0-OpenSSH\r\n\r\n")           # HTTP 가 아닌 답 (http.client.BadStatusLine)
        self.addCleanup(srv.close)
        with self.assertRaises(NetError):
            self.client(srv.url, retries=0, timeout=1).select("pets")

    def test_json_errors_still_api_errors(self):
        srv = Stub(400, "application/json", b'{"code":"P0001","message":"nickname_taken"}')
        self.addCleanup(srv.close)
        with self.assertRaises(C.ApiError) as cm:
            self.client(srv.url).rpc("create_profile", {})
        self.assertTrue(cm.exception.matches("nickname_taken"))


class ProbeTest(unittest.TestCase):
    def test_probe_ok_sends_no_http_request(self):
        srv = FakeSupabase()
        self.addCleanup(srv.close)
        Client(srv.url, KEY).probe(timeout=1)
        time.sleep(0.1)
        self.assertEqual(srv.requests, [])

    def test_probe_refused_real(self):
        t = time.monotonic()
        with self.assertRaises(NetError):
            Client(closed_url(), KEY).probe(timeout=0.5)
        self.assertLess(time.monotonic() - t, 1.5)              # Windows 의 거부 재시도(약 2초)보다 먼저 끝남

    def test_probe_slow_dns_is_bounded(self):
        def slow(*a, **kw):
            time.sleep(1.5)
            return _REAL_GETADDRINFO(*a, **kw)
        t = time.monotonic()
        with mock.patch("socket.getaddrinfo", slow):
            with self.assertRaises(NetError):
                Client("https://slow-dns.supabase.co", KEY).probe(timeout=0.2)
        self.assertLess(time.monotonic() - t, 1.0)

    def test_probe_goes_to_proxy_when_set(self):
        env = {k: v for k, v in os.environ.items() if "proxy" not in k.lower()}
        env["https_proxy"] = "http://proxy.corp.local:3128"
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(C.connect_target("https://abc.supabase.co"), ("proxy.corp.local", 3128))
            env["no_proxy"] = "*"
            with mock.patch.dict(os.environ, env, clear=True):
                self.assertEqual(C.connect_target("https://abc.supabase.co"), ("abc.supabase.co", 443))


# ---------- 로그인 (net/auth.py) ----------
class AuthOfflineTest(unittest.TestCase):
    def test_login_offline_fails_fast_with_plain_text(self):
        patch_refused(self)
        auth = A.Auth(Client(closed_url(), KEY, sleep=lambda s: None), store=MemStore())
        ports = free_ports(3)
        t = time.monotonic()
        with self.assertRaises(NetError) as cm:
            auth.start_login("google", ports)
        self.assertLess(time.monotonic() - t, C.PROBE_TIMEOUT + 1)
        self.assertEqual(str(cm.exception), A.OFFLINE_LOGIN_TEXT)
        s = socket.socket()                                     # 브라우저 콜백 포트를 열어 두지 않음
        s.bind(("127.0.0.1", ports[0]))
        s.close()

    def test_login_dns_failure(self):
        auth = A.Auth(Client("https://nowhere.supabase.co", KEY), store=MemStore())
        with mock.patch("socket.getaddrinfo", dns_fails):
            with self.assertRaises(NetError) as cm:
                auth.start_login("kakao", free_ports(3))
        self.assertIn("인터넷", str(cm.exception))

    def test_login_online_still_starts(self):
        srv = FakeSupabase()
        self.addCleanup(srv.close)
        auth = A.Auth(Client(srv.url, KEY), store=MemStore())
        p = auth.start_login("google", free_ports(3))
        p.close()
        self.assertEqual(srv.requests, [])                      # 연결 확인은 HTTP 요청이 아님

    def test_proxy_page_does_not_forget_saved_login(self):
        """예전에는 프록시의 403 HTML 이 '토큰이 맞지 않음'으로 읽혀 기억한 로그인을 지웠음"""
        srv = Stub(403)
        self.addCleanup(srv.close)
        store = MemStore("ref-saved")
        auth = A.Auth(Client(srv.url, KEY, retries=0), store=store)
        with self.assertRaises(NetError):
            auth.restore()
        self.assertEqual(store.token, "ref-saved")

    def test_restore_offline_keeps_saved_login(self):
        patch_refused(self)
        store = MemStore("ref-saved")
        auth = A.Auth(Client(closed_url(), KEY, retries=0), store=store)
        with self.assertRaises(NetError):
            auth.restore()
        self.assertEqual(store.token, "ref-saved")
        self.assertFalse(auth.logged_in)


# ---------- 업데이트 확인 (update/updater.py) ----------
class UpdaterOfflineTest(unittest.TestCase):
    def api(self, url):
        p = mock.patch.dict(os.environ, {"SSALMEOK_UPDATE_API": url})
        p.start()
        self.addCleanup(p.stop)

    def test_default_timeouts(self):
        self.assertLessEqual(updater.CHECK_TIMEOUT, 10)
        self.assertEqual(inspect.signature(updater.check).parameters["timeout"].default, updater.CHECK_TIMEOUT)
        self.assertEqual(inspect.signature(updater.fetch_releases).parameters["timeout"].default,
                         updater.CHECK_TIMEOUT)
        self.assertEqual(inspect.signature(updater.download).parameters["timeout"].default, updater.DOWNLOAD_TIMEOUT)

    def test_refused_plain_message(self):
        patch_refused(self)
        self.api(closed_url() + "/releases")
        with self.assertRaises(updater.UpdateError) as cm:
            updater.check()
        self.assertEqual(str(cm.exception), updater.OFFLINE_TEXT)

    def test_dns_failure_plain_message(self):
        with mock.patch("socket.getaddrinfo", dns_fails):
            with self.assertRaises(updater.UpdateError) as cm:
                updater.fetch_releases()
        self.assertEqual(str(cm.exception), updater.OFFLINE_TEXT)

    def test_hang_is_bounded(self):
        srv = Silent()
        self.addCleanup(srv.close)
        self.api(srv.url + "/releases")
        t = time.monotonic()
        with self.assertRaises(updater.UpdateError) as cm:
            updater.fetch_releases(timeout=0.3)
        self.assertLess(time.monotonic() - t, 2.0)
        self.assertEqual(str(cm.exception), updater.OFFLINE_TEXT)

    def test_proxy_403_page(self):
        srv = Stub(403)
        self.addCleanup(srv.close)
        self.api(srv.url + "/releases")
        with self.assertRaises(updater.UpdateError) as cm:
            updater.check()
        self.assertIn("403", str(cm.exception))
        self.assertNotIn("Error", str(cm.exception))            # 파이썬 오류 이름을 보여 주지 않음

    def test_captive_portal_html_200(self):
        srv = Stub(200)
        self.addCleanup(srv.close)
        self.api(srv.url + "/releases")
        with self.assertRaises(updater.UpdateError) as cm:
            updater.check()
        self.assertIn("다른 페이지", str(cm.exception))

    def test_download_offline_plain_message(self):
        patch_refused(self)
        url = closed_url()
        with tempfile.TemporaryDirectory() as d:
            dest = os.path.join(d, "x.new")
            with self.assertRaises(updater.UpdateError) as cm:
                updater.download({"url": url + "/a", "sha_url": url + "/a.sha"}, dest)
            self.assertFalse(os.path.exists(dest))
        self.assertEqual(str(cm.exception), "인터넷에 연결되지 않아 받지 못했어요.")


# ---------- 서버 펫 (net/pets.py, ui/pet_sync.py) ----------
class FakeCtl(QObject):
    changed = Signal(object)

    def __init__(self):
        super().__init__()
        self.got = []
        self.changed.connect(self.got.append)


def restore_animals():
    animals.apply_server([])
    animals.reload()


class PetsOfflineTest(unittest.TestCase):
    def setUp(self):
        self.addCleanup(restore_animals)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = mock.patch.object(pet_sync, "_log")
        self.log = p.start()
        self.addCleanup(p.stop)

    def cached(self, client):
        """그림 한 장이 받아져 있는 캐시 (지난번에 인터넷이 될 때 받아 둔 것 흉내)"""
        cache = P.PetCache(self.tmp.name, client)
        os.makedirs(os.path.join(cache.root, "zz_owl"), exist_ok=True)
        gif = next((os.path.join(r, f) for r, _, fs in os.walk(resource_path("animals")) for f in fs
                    if f.endswith(".gif")), None)
        self.assertIsNotNone(gif)
        with open(gif, "rb") as f, open(os.path.join(cache.root, "zz_owl", "zz_owl_walk_32px.gif"), "wb") as g:
            g.write(f.read())
        cache._save_index({"pets": {"zz_owl": {"id": "zz_owl", "name": "부엉이", "rev": 1, "status": "active",
                                                "files": {"walk": "zz_owl/zz_owl_walk_32px.gif"}}}})
        return cache

    def test_offline_sync_keeps_cache(self):
        patch_refused(self)
        cache = self.cached(Client(closed_url(), KEY, retries=0))
        before = cache.load_index()
        self.assertTrue(cache.sync()["offline"])
        self.assertEqual(cache.load_index(), before)
        self.assertEqual([a["id"] for a in cache.animals()], ["zz_owl"])

    def test_odd_json_does_not_mark_pets_gone(self):
        srv = Stub(200, "application/json", b'{"message":"please log in to the network"}')
        self.addCleanup(srv.close)
        cache = self.cached(Client(srv.url, KEY, retries=0))
        before = cache.load_index()
        with self.assertRaises(P.PetCacheError):
            cache.sync()
        self.assertEqual(cache.load_index(), before)             # '사라짐'으로 적지 않음
        self.assertFalse(cache.animals()[0]["hidden"])

    def run_checks(self, sync, n=3):
        for _ in range(n):
            self.assertTrue(sync.check_now())
            self.assertTrue(wait_until(lambda: not sync.busy))

    def test_pet_sync_offline_logs_once_and_uses_cache(self):
        patch_refused(self)
        ctl = FakeCtl()
        sync = pet_sync.PetSync(ctl, cache=self.cached(Client(closed_url(), KEY, retries=0)))
        sync.apply_cached()
        self.assertIn("zz_owl", animals.ANIMAL_BY_ID)            # 받아 둔 서버 펫은 오프라인이어도 씀
        self.run_checks(sync)
        sync.stop()
        self.assertEqual(sync.last, pet_sync.OFFLINE)
        self.assertEqual(self.log.call_count, 1)
        self.assertIn("zz_owl", animals.ANIMAL_BY_ID)

    def test_pet_sync_proxy_page_logs_once(self):
        for status, ctype, body, last in ((403, "text/html", b"<html>blocked</html>", pet_sync.OFFLINE),
                                          (200, "application/json", b'{"odd": 1}', pet_sync.FAILED)):
            with self.subTest(status=status):
                self.log.reset_mock()
                srv = Stub(status, ctype, body)
                self.addCleanup(srv.close)
                sync = pet_sync.PetSync(FakeCtl(), cache=self.cached(Client(srv.url, KEY, retries=0)))
                self.run_checks(sync)
                sync.stop()
                self.assertEqual(sync.last, last)
                self.assertEqual(self.log.call_count, 1)


# ---------- 온라인 기능 관리 (ui/online.py): 로그인 버튼, 끄기 ----------
class OnlineServiceOfflineTest(tos.OnlineCase):
    def test_login_button_offline_shows_plain_error_without_browser(self):
        patch_refused(self)
        svc = self.make(client=Client(closed_url(), KEY, retries=0, sleep=lambda s: None))
        svc.start()
        svc.login("google")
        self.idle()
        self.assertIsNone(svc.login_kind)                       # '로그인 중' 으로 몇 분씩 남지 않음
        self.assertIsNone(svc._pending)
        self.assertEqual(svc.error, A.OFFLINE_LOGIN_TEXT)       # 계정 창의 '잘 안 됐어요' 칸 (상자가 아님)
        self.assertEqual(self.opened, [])                       # 브라우저를 열지 않음

    def test_close_not_logged_in_is_instant(self):
        svc = self.make()
        svc.start()
        self.idle()
        t = time.monotonic()
        svc.shutdown()
        self.assertLess(time.monotonic() - t, 0.1)
        self.assertEqual(self.cloud.srv.requests, [])


# ---------- 앱 전체: 인터넷 없이 켜고, 놀고, 끄기 ----------
class WindowOfflineTest(WindowCase):
    """폐쇄망 흉내: 주소 찾기(DNS)가 모두 실패. 업데이트 확인은 진짜 확인 함수를 씀 (주소는 닫힌 주소)."""

    def setUp(self):
        super().setUp()
        self.addCleanup(restore_animals)
        self.main_thread_net = []
        real_open = __import__("urllib.request", fromlist=["urlopen"]).urlopen

        def spy(*a, **kw):
            if threading.current_thread() is threading.main_thread():
                self.main_thread_net.append(a[0])
            return real_open(*a, **kw)
        self.logs = []
        for p in (mock.patch.object(updater, "check", REAL_CHECK),
                  mock.patch.dict(os.environ, {"SSALMEOK_UPDATE_API": closed_url() + "/releases"}),
                  mock.patch("urllib.request.urlopen", spy),
                  mock.patch("socket.getaddrinfo", dns_fails),
                  mock.patch.object(pet_sync, "_log", lambda m: self.logs.append(m))):
            p.start()
            self.addCleanup(p.stop)

    def boxes(self):
        return [w for w in APP.topLevelWidgets() if isinstance(w, AppDialog) and w.isVisible()]

    def test_start_play_and_close_without_internet(self):
        t = time.monotonic()
        win = self.make_window()
        win.show()
        APP.processEvents()
        self.assertLess(time.monotonic() - t, 15)               # (창 만들기 자체 시간. 네트워크를 기다리지 않음)
        online = win.online
        self.assertFalse(online.logged_in)
        self.assertFalse(online.restore_retry)                  # 기억한 로그인이 없으면 서버에 묻지 않음
        # 업데이트 '지금 확인' -> 짧은 글만
        win.updates.check(True)
        self.assertTrue(wait_until(lambda: not win.updates.busy, 10))
        self.assertEqual(win.updates.status, updater.OFFLINE_TEXT)
        self.assertIsNone(win.update_win)
        # 서버 펫 확인 -> 조용히 오프라인 (두 번 해도 로그는 한 줄)
        self.assertIsNotNone(win.pet_sync)
        for _ in range(2):
            win.pet_sync.check_now()
            self.assertTrue(wait_until(lambda: not win.pet_sync.busy, 15))
        self.assertEqual(win.pet_sync.last, pet_sync.OFFLINE)
        self.assertEqual(len(self.logs), 1)
        self.assertEqual(win.pet_sync.timer.interval(), consts.POLICY_CHECK_MS)       # 실패해도 간격은 그대로 (1분)
        self.assertEqual(win.updates.timer.interval(), consts.UPDATE_EVERY_MS)
        # 키 입력·저장·내보내기
        before = win.game.total
        win.ctl.press(5)
        win.ctl.flush()
        self.assertEqual(win.game.total, before + 5)
        self.assertTrue(win.ctl.save_now())
        self.assertEqual(self.read_save()["total"], before + 5)
        out = os.path.join(self.dir, "export.json")
        self.assertIsNone(win.ctl.export_data(out))
        with open(out, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["total"], before + 5)
        self.assertEqual(self.boxes(), [])                      # 오류 상자 없음
        self.assertEqual(self.main_thread_net, [])              # 화면 스레드에서 네트워크를 쓰지 않음
        # 끄기: 로그인하지 않았으면 바로
        t = time.monotonic()
        online.shutdown()
        self.assertLess(time.monotonic() - t, 0.2)


if __name__ == "__main__":
    unittest.main()
