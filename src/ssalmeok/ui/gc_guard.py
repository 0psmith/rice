"""쌀먹 Qt - 파이썬 순환 GC 를 화면 스레드에서만 돌립니다 (이슈 #120).

파이썬의 순환 GC 는 메모리를 많이 잡은 스레드에서 그때그때 돕니다. 그래서 실시간 연결·서버 통신 스레드가 GC 를 돌리면,
순환 참조에 묶여 있던 파이썬 소유 QObject(부모 없는 객체, 테스트의 Controller 등)가 그 스레드에서 지워집니다.
QObject 는 자기 스레드에서만 지워야 합니다. 다른 스레드에서 지우면 화면 스레드가 그 객체로 가는 일(줄에 넣은 시그널·타이머)을
처리하다 지워진 메모리를 읽어 프로그램이 죽습니다 (Windows fatal exception: access violation).
그래서 자동 GC 를 끄고, 화면 스레드의 타이머가 파이썬 자동 GC 와 같은 기준(세대별 문턱)으로 모읍니다.
(같은 방법: calibre 의 GarbageCollector. 참조 카운트로 바로 지워지는 것은 그대로이고, 순환 참조만 화면 스레드에서 치움)"""
import gc

from PySide6.QtCore import QObject, QTimer

GC_CHECK_MS = 1000              # 문턱을 넘었는지 보는 간격


def collect_if_due():
    """세대별 문턱을 넘었으면 그 세대까지 모읍니다 (자동 GC 와 같은 기준). 모은 세대, 안 모았으면 None"""
    t0, t1, t2 = gc.get_threshold()
    c0, c1, c2 = gc.get_count()
    if t0 <= 0 or c0 <= t0:
        return None
    gen = 0
    if c1 > t1:
        gen = 1
        if c2 > t2:
            gen = 2
    gc.collect(gen)
    return gen


class GuiGc(QObject):
    """자동 GC 를 끄고 화면 스레드에서 GC_CHECK_MS 마다 collect_if_due() 를 부름. 화면 스레드에서 만듭니다"""

    def __init__(self, parent=None, interval_ms=GC_CHECK_MS):
        super().__init__(parent)
        gc.disable()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.check)
        self.timer.start(interval_ms)

    def check(self):
        return collect_if_due()


def install(app):
    """앱(QApplication)에 하나 붙임. 이미 있으면 그것을 돌려줌"""
    guard = getattr(app, "_ssalmeok_gc", None)
    if guard is None:
        guard = GuiGc(app)
        app._ssalmeok_gc = guard
    return guard
