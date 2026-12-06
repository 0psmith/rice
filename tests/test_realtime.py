"""실시간 알림(net/realtime.py)과 화면 스레드로 넘기는 층(ui/realtime.py) 단위 테스트.
진짜 Supabase 에는 닿지 않고, 127.0.0.1 의 가짜 Realtime 서버(websockets.sync.server, 평문 ws)로 Phoenix 채널을 흉내 냅니다.
실행:  uv run python -m unittest tests.test_realtime"""
import http
import json
import os
import threading
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402
from websockets.sync.server import serve  # noqa: E402

from ssalmeok.net import realtime as rt  # noqa: E402
from ssalmeok.ui.realtime import RealtimeBridge  # noqa: E402

APP = QApplication.instance() or QApplication([])
TOKEN1 = "tok-first-SECRET"
TOKEN2 = "tok-second-SECRET"


def wait_until(cond, timeout=5.0, qt=False):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if qt:
            APP.processEvents()
        if cond():
            return True
        time.sleep(0.01)
    return bool(cond())


class FakeRealtime:
    """Phoenix 채널을 흉내 내는 가짜 Realtime 서버.
    join_error: phx_join 에 돌려줄 거절 이유 (None 이면 ok), reply_heartbeat: 하트비트에 답할지,
    reject: 웹소켓 연결 자체를 이 글과 429 로 거절 (접속 상한 흉내)"""

    def __init__(self, join_error=None, reply_heartbeat=True, reject=None):
        self.join_error = join_error
        self.reply_heartbeat = reply_heartbeat
        self.reject = reject
        self.received = []          # (연결 번호, dict)
        self.conns = []             # (연결, 보내기 잠금)
        self.lock = threading.Lock()
        self.server = serve(self._handler, "127.0.0.1", 0, process_request=self._process)
        self.port = self.server.socket.getsockname()[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    @property
    def url(self):
        return f"ws://127.0.0.1:{self.port}/realtime/v1/websocket?apikey=anon&vsn=1.0.0"

    def _process(self, connection, request):
        if self.reject:
            return connection.respond(http.HTTPStatus.TOO_MANY_REQUESTS, self.reject)
        return None

    def _send(self, i, d):
        ws, lock = self.conns[i]
        with lock:
            ws.send(json.dumps(d))

    def _handler(self, ws):
        with self.lock:
            self.conns.append((ws, threading.Lock()))
            i = len(self.conns) - 1
        try:
            for text in ws:
                d = json.loads(text)
                with self.lock:
                    self.received.append((i, d))
                ev, topic, ref = d["event"], d["topic"], d["ref"]
                if ev == "heartbeat" and topic == "phoenix":
                    if self.reply_heartbeat:
                        self._send(i, {"topic": "phoenix", "event": "phx_reply", "ref": ref, "join_ref": None,
                                       "payload": {"status": "ok", "response": {}}})
                elif ev == "phx_join":
                    if self.join_error:
                        payload = {"status": "error", "response": {"reason": self.join_error}}
                    else:
                        changes = d["payload"]["config"]["postgres_changes"]
                        payload = {"status": "ok", "response": {"postgres_changes": [
                            {"id": 1000 + n, **c} for n, c in enumerate(changes)]}}
                    self._send(i, {"topic": topic, "event": "phx_reply", "ref": ref, "join_ref": ref,
                                   "payload": payload})
                elif ev == "phx_leave":
                    self._send(i, {"topic": topic, "event": "phx_reply", "ref": ref, "join_ref": d["join_ref"],
                                   "payload": {"status": "ok", "response": {}}})
        except Exception:
            pass

    def events(self, event, topic=None):
        with self.lock:
            return [d for _, d in self.received if d["event"] == event and (topic is None or d["topic"] == topic)]

    def last_join_ref(self, topic):
        joins = self.events("phx_join", topic)
        return joins[-1]["ref"] if joins else None

    def push(self, topic, event, payload):
        """가장 최근 연결로 서버 메시지를 보냄"""
        self._send(len(self.conns) - 1, {"topic": topic, "event": event, "ref": None,
                                         "join_ref": self.last_join_ref(topic), "payload": payload})

    def drop(self):
        """가장 최근 연결을 서버 쪽에서 끊음"""
        ws, _ = self.conns[-1]
        ws.close()

    def close(self):
        self.server.shutdown()


def change_payload(ids, table="saves", record=None):
    return {"ids": ids, "data": {"schema": "public", "table": table, "type": "UPDATE",
                                 "commit_timestamp": "2026-12-06T00:00:00Z", "columns": [],
                                 "record": record or {"device_id": "pc"}, "old_record": {"user_id": "u1"},
                                 "errors": None}}


class PureTest(unittest.TestCase):
    def test_socket_url(self):
        u = rt.socket_url("https://abc.supabase.co/", "sb_publishable_x")
        self.assertEqual(u, "wss://abc.supabase.co/realtime/v1/websocket?apikey=sb_publishable_x&vsn=1.0.0")
        self.assertTrue(rt.socket_url("http://127.0.0.1:54321", "k").startswith("ws://127.0.0.1:54321/realtime/"))
        with self.assertRaises(ValueError):
            rt.socket_url("ftp://x", "k")

    def test_encode_decode(self):
        text = rt.encode("realtime:a", "phx_join", {"x": "한"}, "1", None)
        self.assertEqual(json.loads(text), {"topic": "realtime:a", "event": "phx_join", "payload": {"x": "한"},
                                            "ref": "1", "join_ref": None})
        m = rt.decode(json.dumps({"topic": "t", "event": "e", "payload": {}, "ref": 5, "join_ref": 3}))
        self.assertEqual((m.topic, m.event, m.ref, m.join_ref), ("t", "e", "5", "3"))
        for bad in ("{", "[]", '{"topic": 1, "event": "e"}', b"\x00", None):
            self.assertIsNone(rt.decode(bad))

    def test_join_payload(self):
        b = rt.change_binding("saves", "user_id=eq.u1", select=("device_id", "updated_at"))
        p = rt.join_payload([b], presence="dev1", private=True, access_token="t")
        self.assertEqual(p["access_token"], "t")
        cfg = p["config"]
        self.assertEqual(cfg["postgres_changes"], [{"event": "*", "schema": "public", "table": "saves",
                                                    "filter": "user_id=eq.u1", "select": ["device_id", "updated_at"]}])
        self.assertEqual(cfg["presence"], {"enabled": True, "key": "dev1"})
        self.assertEqual(cfg["broadcast"], {"ack": False, "self": False})
        self.assertTrue(cfg["private"])
        self.assertNotIn("access_token", rt.join_payload([]))
        self.assertEqual(rt.join_payload([])["config"]["presence"], {"enabled": False, "key": ""})

    def test_reply_ids(self):
        bs = [rt.change_binding("saves", "user_id=eq.u"), rt.change_binding("press_inbox")]
        resp = {"postgres_changes": [{"id": 7, "event": "*", "schema": "public", "table": "saves",
                                      "filter": "user_id=eq.u"},
                                     {"id": 8, "event": "*", "schema": "public", "table": "press_inbox"}]}
        self.assertEqual(rt.reply_ids(resp, bs), [7, 8])
        resp["postgres_changes"][0]["filter"] = "user_id=eq.other"
        self.assertEqual(rt.reply_ids(resp, bs), [None, 8])
        self.assertEqual(rt.reply_ids({}, bs), [None, None])

    def test_parse_change(self):
        c = rt.parse_change(change_payload([1], record={"a": 1}))
        self.assertEqual((c.table, c.type, c.record, c.ids), ("saves", "UPDATE", {"a": 1}, [1]))
        self.assertIsNone(rt.parse_change({"data": "x"}))
        self.assertIsNone(rt.parse_change(None))

    def test_classify(self):
        self.assertEqual(rt.classify("too_many_connections"), rt.TOO_MANY)
        self.assertEqual(rt.classify("Too many connected users"), rt.TOO_MANY)
        self.assertEqual(rt.classify("ConnectionRateLimitReached: Too many connected users"), rt.TOO_MANY)
        self.assertEqual(rt.classify("ChannelRateLimitReached: Too many channels"), rt.RATE_LIMITED)
        self.assertEqual(rt.classify("Too many messages per second"), rt.RATE_LIMITED)
        self.assertEqual(rt.classify("Token has expired 30 seconds ago"), rt.AUTH)
        self.assertEqual(rt.classify("Unauthorized: You do not have permissions"), rt.AUTH)
        self.assertEqual(rt.classify("", 429), rt.RATE_LIMITED)
        self.assertEqual(rt.classify("boom"), rt.SERVER)

    def test_backoff(self):
        self.assertEqual(rt.backoff(0, rng=lambda: 0.0), 0.5)
        self.assertEqual(rt.backoff(0, rng=lambda: 1.0), 1.0)
        self.assertEqual(rt.backoff(3, rng=lambda: 1.0), 8.0)
        self.assertEqual(rt.backoff(50, rng=lambda: 1.0), rt.BACKOFF_CAP_S)
        self.assertGreaterEqual(rt.backoff(50, rng=lambda: 0.0), rt.BACKOFF_CAP_S / 2)
        self.assertGreaterEqual(rt.wait_for(rt.TOO_MANY, 0, rng=lambda: 0.0), rt.FULL_WAIT_S)
        self.assertLess(rt.wait_for(rt.AUTH, rt.AUTH_STRIKES - 2, rng=lambda: 1.0), rt.FULL_WAIT_S)
        self.assertGreaterEqual(rt.wait_for(rt.AUTH, rt.AUTH_STRIKES - 1, rng=lambda: 0.0), rt.FULL_WAIT_S)


class ClientTest(unittest.TestCase):
    def setUp(self):
        self.servers = []
        self.clients = []
        self.logs = []
        self.states = []

    def tearDown(self):
        for c in self.clients:
            c.close(1.0)
        for s in self.servers:
            s.close()
        joined = "\n".join(self.logs)
        self.assertNotIn("SECRET", joined, "토큰이 로그에 남으면 안 됨")

    def server(self, **kw):
        s = FakeRealtime(**kw)
        self.servers.append(s)
        return s

    def client(self, server, **kw):
        kw.setdefault("heartbeat_s", 5.0)
        kw.setdefault("backoff_base", 0.05)
        kw.setdefault("backoff_cap", 0.2)
        c = rt.RealtimeClient(url=server.url, log=self.logs.append,
                              on_state=lambda s, r: self.states.append((s, r)), **kw)
        self.clients.append(c)
        return c

    def test_join_reply_and_change_delivery(self):
        s = self.server()
        got = []
        c = self.client(s, token=TOKEN1)
        ch = c.subscribe_changes("user:u1", "saves", "user_id=eq.u1", got.append, private=True)
        c.subscribe_changes("user:u1", "press_inbox", None, lambda ch_: got.append(("inbox", ch_)))
        c.start()
        self.assertTrue(wait_until(lambda: ch.joined and len(ch.bindings) == 2 and ch.ids == [1000, 1001]))
        join = s.events("phx_join", "realtime:user:u1")[-1]["payload"]
        self.assertEqual(join["access_token"], TOKEN1)
        self.assertTrue(join["config"]["private"])
        self.assertEqual([b["table"] for b in join["config"]["postgres_changes"]], ["saves", "press_inbox"])
        s.push("realtime:user:u1", "postgres_changes", change_payload([1000], record={"device_id": "mac"}))
        self.assertTrue(wait_until(lambda: len(got) == 1))
        self.assertIsInstance(got[0], rt.Change)
        self.assertEqual((got[0].table, got[0].record), ("saves", {"device_id": "mac"}))
        s.push("realtime:user:u1", "postgres_changes", change_payload([1001], table="press_inbox"))
        self.assertTrue(wait_until(lambda: len(got) == 2))
        self.assertEqual(got[1][0], "inbox")
        s.push("realtime:user:u1", "postgres_changes", change_payload([999]))     # 아무 구독과도 맞지 않음
        time.sleep(0.2)
        self.assertEqual(len(got), 2)
        self.assertIn((rt.CONNECTED, None), self.states)

    def test_heartbeat(self):
        s = self.server()
        c = self.client(s, heartbeat_s=0.2).start()
        self.assertTrue(wait_until(lambda: len(s.events("heartbeat", "phoenix")) >= 3))
        self.assertTrue(c.connected)
        self.assertEqual(len(s.conns), 1)

    def test_heartbeat_timeout_reconnects(self):
        s = self.server(reply_heartbeat=False)
        self.client(s, heartbeat_s=0.2).start()
        self.assertTrue(wait_until(lambda: (rt.DISCONNECTED, rt.TIMEOUT) in self.states))
        self.assertTrue(wait_until(lambda: len(s.conns) >= 2))

    def test_reconnect_after_drop(self):
        s = self.server()
        c = self.client(s)
        ch = c.subscribe_changes("user:u1", "saves", None, lambda _: None)
        statuses = []
        ch.on_status = lambda st, r: statuses.append(st)
        c.start()
        self.assertTrue(wait_until(lambda: ch.joined))
        s.drop()
        self.assertTrue(wait_until(lambda: any(st == rt.DISCONNECTED for st, _ in self.states)))
        self.assertTrue(wait_until(lambda: len(s.conns) == 2 and ch.joined))
        self.assertEqual(len(s.events("phx_join", "realtime:user:u1")), 2)
        self.assertIn(rt.CHANNEL_ERROR, statuses)
        self.assertEqual(statuses[-1], rt.JOINED)
        self.assertEqual(self.states[-1], (rt.CONNECTED, None))

    def test_token_refresh_message(self):
        s = self.server()
        c = self.client(s, token=TOKEN1)
        ch = c.subscribe_changes("user:u1", "saves", None, lambda _: None, private=True)
        c.start()
        self.assertTrue(wait_until(lambda: ch.joined))
        c.set_token(TOKEN2)
        self.assertTrue(wait_until(lambda: s.events("access_token", "realtime:user:u1")))
        msg = s.events("access_token", "realtime:user:u1")[-1]
        self.assertEqual(msg["payload"], {"access_token": TOKEN2})
        self.assertEqual(msg["join_ref"], s.last_join_ref("realtime:user:u1"))
        c.set_token(TOKEN2)                     # 같은 토큰은 다시 보내지 않음
        time.sleep(0.3)
        self.assertEqual(len(s.events("access_token")), 1)

    def test_token_function_checked_on_heartbeat(self):
        s = self.server()
        box = [TOKEN1]
        c = self.client(s, token=lambda: box[0], heartbeat_s=0.2)
        ch = c.subscribe_changes("user:u1", "saves", None, lambda _: None)
        c.start()
        self.assertTrue(wait_until(lambda: ch.joined))
        box[0] = TOKEN2
        self.assertTrue(wait_until(lambda: s.events("access_token")))
        self.assertEqual(s.events("access_token")[-1]["payload"]["access_token"], TOKEN2)

    def test_too_many_connections_on_connect(self):
        s = self.server(reject="Too many connected users\n")
        c = self.client(s).start()
        self.assertTrue(wait_until(lambda: (rt.FAILED, rt.TOO_MANY) in self.states))
        t0 = time.monotonic()
        c.close(2.0)                            # FULL_WAIT_S 를 기다리는 중이어도 바로 끝남
        self.assertLess(time.monotonic() - t0, 1.0)
        self.assertEqual(c.state, rt.CLOSED)

    def test_too_many_connections_on_join(self):
        s = self.server(join_error="ConnectionRateLimitReached: Too many connected users")
        c = self.client(s)
        ch = c.subscribe_changes("user:u1", "saves", None, lambda _: None)
        c.start()
        self.assertTrue(wait_until(lambda: (rt.FAILED, rt.TOO_MANY) in self.states))
        self.assertEqual(ch.status, rt.CHANNEL_ERROR)

    def test_join_rejected_retries_channel(self):
        s = self.server(join_error="Unauthorized: You do not have permissions to read from this Channel topic")
        c = self.client(s)
        ch = c.subscribe_changes("user:u2", "saves", None, lambda _: None, private=True)
        c.start()
        self.assertTrue(wait_until(lambda: ch.status == rt.CHANNEL_ERROR and ch.reason == rt.AUTH))
        self.assertTrue(wait_until(lambda: len(s.events("phx_join")) >= 2))
        self.assertTrue(c.connected)            # 채널만 거절: 연결은 그대로
        self.assertFalse(s.events("phx_leave"))     # 들어가지 못한 채널은 나오기를 보내지 않음

    def test_system_close_rejoins(self):
        s = self.server()
        c = self.client(s)
        ch = c.subscribe_changes("user:u1", "saves", None, lambda _: None)
        c.start()
        self.assertTrue(wait_until(lambda: ch.joined))
        s.push("realtime:user:u1", "system", {"status": "error", "message": "Token has expired 1 seconds ago",
                                               "extension": "system", "channel": "user:u1"})
        s.push("realtime:user:u1", "phx_close", {})
        self.assertTrue(wait_until(lambda: len(s.events("phx_join")) >= 2 and ch.joined))

    def test_closed_right_after_join_backs_off(self):
        """들어가기는 받아 준 뒤 곧바로 권한 오류로 닫히는 채널: 대기를 늘 처음부터 세지 않고 늘리다가 길게 쉼 (이슈 #80)"""
        s = self.server()
        c = self.client(s)
        ch = c.subscribe_changes("policy", "saves", None, lambda _: None)
        c.start()
        for n in range(1, rt.AUTH_STRIKES + 1):
            self.assertTrue(wait_until(lambda: ch.joined))
            s.push("realtime:policy", "system", {"status": "error", "extension": "system",
                                                 "message": "Unauthorized: You do not have permissions to read from this Channel topic"})
            s.push("realtime:policy", "phx_close", {})
            self.assertTrue(wait_until(lambda: ch.status == rt.CHANNEL_ERROR and ch.attempts == n))
        self.assertEqual(ch.reason, rt.AUTH)
        self.assertGreaterEqual(ch.retry_at - c.clock(), rt.FULL_WAIT_S - 5)   # 세 번째 거절 뒤에는 5분 쉼

    def test_stable_channel_resets_attempts(self):
        s = self.server()
        now = [1000.0]
        c = self.client(s, clock=lambda: now[0])
        ch = c.subscribe_changes("user:u1", "saves", None, lambda _: None)
        ch.attempts = 2
        ch.joined_at = now[0] - rt.STABLE_S - 1           # 오래 멀쩡히 붙어 있었음
        c._schedule_retry(ch, rt.SERVER)
        self.assertEqual(ch.attempts, 1)
        ch.joined_at = now[0] - 1                         # 들어가자마자 닫힘
        c._schedule_retry(ch, rt.SERVER)
        self.assertEqual(ch.attempts, 2)

    def test_close_is_quick(self):
        s = self.server()
        c = self.client(s)
        ch = c.subscribe_changes("user:u1", "saves", None, lambda _: None)
        c.start()
        self.assertTrue(wait_until(lambda: ch.joined))
        t0 = time.monotonic()
        c.close(2.0)
        self.assertLess(time.monotonic() - t0, 1.0)
        self.assertFalse(c._thread.is_alive())
        self.assertEqual(self.states[-1], (rt.CLOSED, None))

    def test_callback_error_keeps_running(self):
        s = self.server()
        got = []

        def bad(change):
            got.append(change)
            raise RuntimeError("boom")
        c = self.client(s)
        ch = c.subscribe_changes("user:u1", "saves", None, bad)
        c.start()
        self.assertTrue(wait_until(lambda: ch.joined))
        s.push("realtime:user:u1", "postgres_changes", change_payload([1000]))
        s.push("realtime:user:u1", "postgres_changes", change_payload([1000]))
        self.assertTrue(wait_until(lambda: len(got) == 2))
        self.assertTrue(c.connected)

    def test_subscribe_after_join_rejoins(self):
        s = self.server()
        c = self.client(s)
        ch = c.subscribe_changes("user:u1", "saves", None, lambda _: None)
        c.start()
        self.assertTrue(wait_until(lambda: ch.joined))
        c.subscribe_changes("user:u1", "press_inbox", None, lambda _: None)
        self.assertTrue(wait_until(lambda: len(s.events("phx_join")) == 2 and ch.joined and ch.ids == [1000, 1001]))
        self.assertEqual(len(s.events("phx_leave")), 1)

    def test_broadcast_presence_channel(self):
        s = self.server()
        c = self.client(s)
        got = []
        ch = c.channel("match:1", broadcast={"self": True}, presence="dev1", private=True,
                       on_broadcast=lambda ev, p: got.append((ev, p)),
                       on_presence=lambda kind, p: got.append((kind, p)))
        self.assertFalse(ch.send_broadcast("move", {"x": 1}))       # 아직 들어가지 않음
        c.start()
        self.assertTrue(wait_until(lambda: ch.joined))
        cfg = s.events("phx_join", "realtime:match:1")[-1]["payload"]["config"]
        self.assertEqual(cfg["presence"], {"enabled": True, "key": "dev1"})
        self.assertTrue(cfg["broadcast"]["self"])
        self.assertTrue(ch.send_broadcast("move", {"x": 1}))
        self.assertTrue(ch.track({"role": "main"}))
        self.assertTrue(wait_until(lambda: s.events("broadcast") and s.events("presence")))
        self.assertEqual(s.events("broadcast")[-1]["payload"],
                         {"type": "broadcast", "event": "move", "payload": {"x": 1}})
        self.assertEqual(s.events("presence")[-1]["payload"]["event"], "track")
        s.push("realtime:match:1", "broadcast", {"type": "broadcast", "event": "hit", "payload": {"n": 2}})
        s.push("realtime:match:1", "presence_state", {"dev1": {"metas": [{"role": "main"}]}})
        self.assertTrue(wait_until(lambda: len(got) == 2))
        self.assertEqual(got[0], ("hit", {"n": 2}))
        self.assertEqual(got[1][0], "state")
        ch.leave()
        self.assertTrue(wait_until(lambda: ch.status == rt.LEFT and s.events("phx_leave")))
        self.assertNotIn("realtime:match:1", c.channels)


class BridgeTest(unittest.TestCase):
    def test_signals_arrive_on_gui_thread(self):
        s = FakeRealtime()
        self.addCleanup(s.close)
        bridge = RealtimeBridge(url=s.url, heartbeat_s=5.0, backoff_base=0.05, backoff_cap=0.2, log=lambda m: None)
        self.addCleanup(bridge.close, 1.0)
        main = threading.current_thread()
        seen = {"state": [], "status": [], "change": [], "threads": set()}

        def on_state(state, reason):
            seen["state"].append(state)
            seen["threads"].add(threading.current_thread())

        def on_status(name, status, reason):
            seen["status"].append((name, status))
            seen["threads"].add(threading.current_thread())

        def on_change(name, change):
            seen["change"].append((name, change.table))
            seen["threads"].add(threading.current_thread())
        bridge.state_changed.connect(on_state)
        bridge.channel_status.connect(on_status)
        bridge.change.connect(on_change)
        bridge.watch("user:u1", "saves", "user_id=eq.u1")
        bridge.start()
        self.assertTrue(wait_until(lambda: ("user:u1", rt.JOINED) in seen["status"], qt=True))
        self.assertTrue(bridge.connected)
        self.assertEqual(bridge.state, rt.CONNECTED)
        s.push("realtime:user:u1", "postgres_changes", change_payload([1000]))
        self.assertTrue(wait_until(lambda: seen["change"], qt=True))
        self.assertEqual(seen["change"], [("user:u1", "saves")])
        self.assertEqual(seen["threads"], {main})
        bridge.close(1.0)
        self.assertTrue(wait_until(lambda: seen["state"][-1] == rt.CLOSED, qt=True))


if __name__ == "__main__":
    unittest.main()
