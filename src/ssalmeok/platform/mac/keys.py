"""쌀먹 Qt - macOS 키·마우스 클릭 세기. Windows 의 platform/keys.py KeyPoller 와 같은 모양(on_press, on_click, start, stop, timer)입니다.
Quartz 이벤트 탭(듣기만 하는 탭, kCGEventTapOptionListenOnly)을 따로 만든 스레드의 CFRunLoop 에서 돌립니다.
- 탭 스레드: 이벤트가 올 때마다 종류만 보고(events.classify) 횟수를 하나 더합니다 (키는 누른 시각도). 키 코드는 읽지 않고,
  길게 눌러 생긴 반복은 세지 않습니다.
- 화면 스레드: timer 가 DRAIN_MS 마다 모인 것을 가져가 on_press(n, times) / on_click() 을 부릅니다 (Windows 처럼 화면 스레드에서만
  게임을 바꿈). times 는 키마다 누른 시각이라, 화면 스레드가 늦어 한 번에 많이 넘어가도 게임의 매크로 막기가 실제 빠르기로 봅니다.
입력 모니터링 권한이 없으면 탭을 만들지 않고, RETRY_MS 마다 권한이 생겼는지 다시 봅니다 (안내 창은 app.py 가 띄움).
Quartz 는 탭 스레드 안에서만 import 합니다 (Windows 에서도 이 모듈은 import 됨)."""
import sys
import threading

from PySide6.QtCore import QObject, QTimer

from ssalmeok.platform.mac import events, permission

DRAIN_MS = 20               # 모인 횟수를 화면 스레드로 가져오는 간격
RETRY_MS = 3000             # 권한이 없거나 탭을 못 만들었을 때 다시 해 보는 간격
START_WAIT = 2.0            # 탭 스레드가 준비될 때까지 기다리는 시간(초)


def _log(msg):
    try:
        print(f"[키 세기] {msg}", file=sys.stderr)
    except Exception:
        pass


class EventTap:
    """Quartz 이벤트 탭 하나와 그 탭을 돌리는 스레드. add(kind) 는 탭 스레드에서 불립니다."""

    def __init__(self, add):
        self.add = add
        self.thread = None
        self.loop = None
        self.port = None
        self.ok = False
        self._ready = threading.Event()
        self._callback = None               # pyobjc 가 콜백을 놓치지 않게 붙들어 둠

    def start(self):
        """탭을 만들고 스레드를 돌립니다. 탭이 만들어졌으면 True."""
        self.thread = threading.Thread(target=self._run, name="mac-key-tap", daemon=True)
        self.thread.start()
        self._ready.wait(START_WAIT)
        return self.ok

    def alive(self):
        return self.ok and self.thread is not None and self.thread.is_alive()

    def stop(self):
        loop = self.loop
        if loop is None:
            return
        try:
            import Quartz
            Quartz.CFRunLoopStop(loop)
        except Exception:
            pass

    def _create(self, Quartz):
        def callback(proxy, etype, event, refcon):
            try:
                kind = events.classify(etype, lambda: Quartz.CGEventGetIntegerValueField(
                    event, Quartz.kCGKeyboardEventAutorepeat) != 0)
                if kind == events.REENABLE:         # 시스템이 탭을 껐으면 다시 켬
                    if self.port is not None:
                        Quartz.CGEventTapEnable(self.port, True)
                elif kind is not None:
                    self.add(kind)
            except Exception:
                pass
            return event                            # 듣기만 하는 탭이라 돌려준 값은 쓰이지 않음

        self._callback = callback
        port = Quartz.CGEventTapCreate(Quartz.kCGSessionEventTap, Quartz.kCGHeadInsertEventTap,
                                       Quartz.kCGEventTapOptionListenOnly, events.event_mask(), callback, None)
        if port is None:
            return False
        source = Quartz.CFMachPortCreateRunLoopSource(None, port, 0)
        loop = Quartz.CFRunLoopGetCurrent()
        Quartz.CFRunLoopAddSource(loop, source, Quartz.kCFRunLoopCommonModes)
        Quartz.CGEventTapEnable(port, True)
        self.port = port
        self.loop = loop
        return True

    def _run(self):
        try:
            import Quartz
            self.ok = self._create(Quartz)
            if not self.ok:
                _log("이벤트 탭을 만들지 못함 (입력 모니터링 권한 확인)")
        except Exception as e:
            _log(f"이벤트 탭 준비 실패: {e!r}")
            self.ok = False
        finally:
            self._ready.set()
        if not self.ok:
            return
        try:
            Quartz.CFRunLoopRun()                   # stop() 의 CFRunLoopStop 이 부를 때까지
        finally:
            self.ok = False
            try:
                Quartz.CGEventTapEnable(self.port, False)
                Quartz.CFMachPortInvalidate(self.port)
            except Exception:
                pass


class MacKeyPoller(QObject):
    """on_press(n, times): 그동안 새로 누른 키 n개와 키마다 누른 시각 (time.monotonic 눈금) / on_click(): 마우스 버튼 누름 1번.
    has_access / tap_factory 는 테스트용 (생략하면 진짜 권한 확인과 Quartz 탭)."""

    def __init__(self, on_press, on_click, parent=None, has_access=None, tap_factory=None):
        super().__init__(parent)
        self.on_press = on_press
        self.on_click = on_click
        self.has_access = has_access or permission.has_access
        self.tap_factory = tap_factory or EventTap
        self.counter = events.Counter()
        self.tap = None
        self.timer = QTimer(self)                   # 모인 횟수 가져오기 (Windows KeyPoller.timer 자리)
        self.timer.setInterval(DRAIN_MS)
        self.timer.timeout.connect(self.drain)
        self.retry = QTimer(self)                   # 권한이 생겼는지 / 탭을 다시 만들 수 있는지
        self.retry.setInterval(RETRY_MS)
        self.retry.timeout.connect(self.try_tap)

    def start(self):
        self.timer.start()
        if not self.try_tap():
            self.retry.start()

    def stop(self):
        self.timer.stop()
        self.retry.stop()
        if self.tap is not None:
            self.tap.stop()
            self.tap = None

    def running(self):
        return self.tap is not None and self.tap.alive()

    def try_tap(self):
        """권한이 있으면 탭을 만듭니다. 탭이 돌고 있으면 True (다시 해 보기를 멈춤)."""
        if self.running():
            self.retry.stop()
            return True
        if not self.has_access():
            return False
        tap = self.tap_factory(self.counter.add)
        if not tap.start():
            return False
        self.tap = tap
        self.retry.stop()
        return True

    def drain(self):
        times, clicks = self.counter.take()
        if times:
            self.on_press(len(times), times)
        for _ in range(clicks):
            self.on_click()
        if self.tap is not None and not self.tap.alive():   # 탭 스레드가 끝났으면 다시 만들기 시작
            self.tap = None
            if not self.retry.isActive():
                self.retry.start()
