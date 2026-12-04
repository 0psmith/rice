"""온라인 테스트용 가짜 Supabase 서버 (127.0.0.1 의 빈 포트, 스레드). 진짜 네트워크는 쓰지 않습니다.
srv.on(방법, 경로, 응답...) 으로 답을 정합니다. 응답은 (상태, 본문) / (상태, 본문, 헤더) / 함수(req) -> 그 모양.
응답을 여러 개 주면 차례로 쓰고 마지막 것을 계속 씁니다. 받은 요청은 srv.requests 에 남습니다."""
import json
import socket
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Req:
    def __init__(self, method, path, query, headers, body):
        self.method = method
        self.path = path
        self.query = query                  # {키: 값} (같은 키가 여럿이면 마지막)
        self.headers = headers              # {소문자 키: 값}
        self.body = body

    def json(self):
        return json.loads(self.body.decode("utf-8")) if self.body else None


class FakeSupabase:
    def __init__(self):
        self.requests = []
        self.routes = {}
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def _do(self):
                url = urllib.parse.urlsplit(self.path)
                n = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(n) if n else b""
                q = dict(urllib.parse.parse_qsl(url.query, keep_blank_values=True))
                req = Req(self.command, url.path, q, {k.lower(): v for k, v in self.headers.items()}, body)
                owner.requests.append(req)
                status, payload, headers = owner._answer(req)
                if isinstance(payload, (bytes, bytearray)):
                    data = bytes(payload)
                    ctype = "application/octet-stream"
                elif payload is None:
                    data, ctype = b"", "application/json"
                else:
                    data, ctype = json.dumps(payload).encode("utf-8"), "application/json"
                self.send_response(status)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(data)))
                for k, v in (headers or {}).items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = do_PATCH = do_DELETE = do_PUT = _do

            def log_message(self, *a):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self.thread.start()

    @property
    def url(self):
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def on(self, method, path, *responses):
        self.routes[(method, path)] = list(responses)

    def _answer(self, req):
        lst = self.routes.get((req.method, req.path))
        if not lst:
            return 404, {"message": "no route"}, None
        r = lst.pop(0) if len(lst) > 1 else lst[0]
        if callable(r):
            r = r(req)
        if len(r) == 2:
            return r[0], r[1], None
        return r

    def find(self, method=None, path=None):
        return [r for r in self.requests if (method is None or r.method == method) and (path is None or r.path == path)]

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def free_ports(n):
    """지금 비어 있는 127.0.0.1 포트 n 개"""
    socks, ports = [], []
    for _ in range(n):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        socks.append(s)
        ports.append(s.getsockname()[1])
    for s in socks:
        s.close()
    return ports


def closed_url():
    """아무도 듣지 않는 주소 (연결 거부)"""
    return f"http://127.0.0.1:{free_ports(1)[0]}"


def token_response(user_id="u1", access="acc1", refresh="ref1", expires_at=None, identities=None, email="a@b.c"):
    d = {"access_token": access, "token_type": "bearer", "expires_in": 3600, "refresh_token": refresh,
         "user": {"id": user_id, "email": email,
                  "identities": identities if identities is not None else
                  [{"identity_id": "id-g", "id": "google-sub", "provider": "google",
                    "identity_data": {"email": email}}]}}
    if expires_at is not None:
        d["expires_at"] = expires_at
    return d
