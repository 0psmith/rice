"""실시간 연결 스레드와 Qt 객체 수명 (이슈 #120).
QObject 는 자기 스레드(화면 스레드)에서만 지워야 합니다. 다른 스레드에서 지우면, 화면 스레드가 그 객체로 가는 일(줄에 넣은 시그널)을
처리하다 지워진 메모리를 읽어 프로그램이 죽습니다 (Windows fatal exception: access violation).
예전에는 실시간 클라이언트(스레드)가 콜백·토큰 함수로 RealtimeBridge·LiveLink 를 붙잡아 순환 참조가 생겼고, 그 고리를
파이썬 GC 가 아무 스레드(연결 시도 중인 다른 클라이언트 스레드 등)에서나 치우면서 이 객체들(테스트에서는 Controller 까지)이
화면 스레드가 아닌 곳에서 지워졌습니다. 여기서는 (1) 클라이언트에서 닿는 곳에 QObject 가 없는지, (2) 닫은 뒤 다른 스레드에서
GC 가 돌아도 객체들이 화면 스레드에서만 지워지는지 봅니다. 진짜 서버에는 닿지 않습니다 (connect 를 바꿔 끼움).
실행:  uv run python -m unittest discover -s tests -p test_realtime_lifetime.py"""
import gc
import sys
import threading
import time
import types
import unittest

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from test_window import APP

from PySide6.QtCore import QObject, Qt  # noqa: E402

from ssalmeok.ui import gc_guard, live as L  # noqa: E402
from ssalmeok.ui.realtime import RealtimeBridge  # noqa: E402

URL = "ws://127.0.0.1:9/realtime/v1/websocket?apikey=anon&vsn=1.0.0"   # 쓰지 않음 (connect 를 바꿔 끼움)
MAIN = threading.main_thread()


class Session:
    access_token = "acc"


class Auth:
    session = Session()
    user_id = None


class FakeOnline(QObject):
    """LiveLink 가 읽는 OnlineService 흉내. 부모 없는(파이썬이 가진) 뿌리 객체: 테스트의 Controller 처럼"""

    def __init__(self):
        super().__init__()
        self.auth = Auth()
        self.logged_in = False
        self.profile = None
        self._sync = None


class Gate:
    """닫힌 주소에 연결하는 중인 것처럼 open 이 될 때까지 connect 에서 멈춰 있다가 실패"""

    def __init__(self):
        self.entered = threading.Event()
        self.open = threading.Event()

    def connect(self, *a, **k):
        self.entered.set()
        self.open.wait(5)
        raise ConnectionRefusedError()

    def factory(self, token):
        return RealtimeBridge(token=token, url=URL, connect=self.connect, backoff_base=0.01, backoff_cap=0.02,
                              log=lambda m: None)


def qobjects_reachable(root, limit=20000):
    """root 에서 (강한 참조로) 닿는 QObject 들. 모듈·클래스·모듈 전역 dict 는 건너뜀 (거기서는 무엇이든 닿음)"""
    module_dicts = {id(m.__dict__) for m in list(sys.modules.values()) if m is not None}
    seen, found, todo = set(), [], [root]
    while todo and len(seen) < limit:
        o = todo.pop()
        if id(o) in seen or isinstance(o, (type, types.ModuleType)) or id(o) in module_dicts:
            continue
        seen.add(id(o))
        if isinstance(o, QObject):
            found.append(type(o).__name__)
            continue
        todo.extend(gc.get_referents(o))
    return found


def join_threads(prefix, timeout=5.0):
    end = time.monotonic() + timeout
    for t in list(threading.enumerate()):
        if t.name.startswith(prefix):
            t.join(max(0.0, end - time.monotonic()))


class RealtimeLifetimeTest(unittest.TestCase):
    def setUp(self):
        self.gate = Gate()
        self.addCleanup(self.gate.open.set)       # 실패해도 스레드가 남지 않게

    def start(self):
        online = FakeOnline()
        live = L.LiveLink(online, self.gate.factory)
        live.start()
        self.assertTrue(live.enabled)
        self.assertTrue(self.gate.entered.wait(5))      # 클라이언트 스레드가 연결 시도 중
        return online, live

    def test_client_holds_no_qobject(self):
        """클라이언트 스레드가 쓰는 것(콜백·토큰 함수·채널)에서 QObject 에 닿지 않음: 마지막 참조를 다른 스레드가 놓지 않게"""
        online, live = self.start()
        client = live.bridge.client
        self.assertEqual(qobjects_reachable(client), [])
        live.close(wait=0)
        self.assertEqual(qobjects_reachable(client), [])

    def test_objects_die_on_gui_thread(self):
        """닫고 화면 스레드가 놓은 뒤, 연결 시도가 끝나고 다른 스레드에서 GC 가 돌아도 Qt 객체는 화면 스레드에서만 지워짐"""
        online, live = self.start()
        died = []

        def watch(obj, name):
            obj.destroyed.connect(lambda *_: died.append((name, threading.current_thread().name)),
                                  Qt.DirectConnection)
        watch(online, "online")
        watch(live, "live")
        watch(live.bridge, "bridge")
        live.close(wait=0)                      # 창 닫기: 클라이언트는 아직 연결 시도 중 (닫힌 주소)
        del live
        del online                              # 화면 스레드는 더 붙잡지 않음
        gc.collect()
        APP.processEvents()
        self.gate.open.set()                    # 연결 시도가 끝나고 클라이언트 스레드가 끝남
        join_threads("ssalmeok-realtime")
        other = threading.Thread(target=gc.collect, name="other-gc")    # 다른 스레드에서 GC (다른 연결 스레드 등)
        other.start()
        other.join(5)
        gc.collect()
        APP.processEvents()
        names = {n for n, _ in died}
        self.assertEqual(names, {"online", "live", "bridge"}, died)
        self.assertEqual({t for _, t in died}, {MAIN.name}, died)


class Holder(QObject):
    """부모 없는 QObject 를 순환 참조에 묶음 (참조 카운트로는 지워지지 않고 GC 로만)"""

    def __init__(self):
        super().__init__()
        self.me = self


class GcGuardTest(unittest.TestCase):
    """ui/gc_guard.py: 자동 GC 는 꺼져 있고(test_window 가 앱처럼 켬), 순환 참조의 Qt 객체는 화면 스레드에서만 지워짐"""

    def test_other_thread_allocations_do_not_collect_qobjects(self):
        self.assertFalse(gc.isenabled())
        died = []
        h = Holder()
        h.destroyed.connect(lambda *_: died.append(threading.current_thread().name), Qt.DirectConnection)
        del h

        def churn():                            # 문턱을 여러 번 넘게 메모리를 잡음 (자동 GC 가 켜져 있으면 여기서 돎)
            junk = []
            for i in range(50000):
                junk.append([i])
                if len(junk) > 1000:
                    junk = []
        t = threading.Thread(target=churn, name="churn")
        t.start()
        t.join(10)
        self.assertEqual(died, [])              # 다른 스레드에서는 지워지지 않음
        for _ in range(3):
            gc_guard.collect_if_due()
        gc.collect()
        self.assertEqual(died, [MAIN.name])

    def test_collect_if_due_follows_thresholds(self):
        gc.collect()
        self.assertIsNone(gc_guard.collect_if_due())     # 방금 모아 문턱 아래
        junk = [[i] for i in range(gc.get_threshold()[0] * 3)]
        self.assertIsNotNone(gc_guard.collect_if_due())
        del junk


if __name__ == "__main__":
    unittest.main()
