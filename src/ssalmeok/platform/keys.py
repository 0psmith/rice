"""쌀먹 Qt - 키·마우스 클릭 감지. Tk 버전의 App.poll 과 같은 규칙입니다. (다른 창을 보고 있어도 동작)
GetAsyncKeyState 를 10ms 마다 읽어 '새로 눌린 키'만 셉니다.
macOS 는 같은 모양의 platform/mac/keys.py MacKeyPoller 를 씁니다 (make_poller 가 고름)."""
import ctypes
import sys

from PySide6.QtCore import QObject, QTimer, Qt

POLL_MS = 10


def _windows_get_key():
    fn = ctypes.windll.user32.GetAsyncKeyState
    try:        # 호출 준비를 한 번만 해 두면 키 검사가 빨라집니다
        fn.argtypes = [ctypes.c_int]
        fn.restype = ctypes.c_short
    except Exception:
        pass
    return fn


class KeyPoller(QObject):
    """on_press(n): 이번 검사에서 새로 눌린 키 n개 / on_click(): 마우스 왼쪽·오른쪽·휠 클릭 1번"""

    def __init__(self, on_press, on_click, get_key=None, parent=None):
        super().__init__(parent)
        self.on_press = on_press
        self.on_click = on_click
        self.get_key = get_key or _windows_get_key()
        # 감시할 가상키 (마우스 버튼 제외, Shift/Ctrl/Alt 공용 코드는 좌우 키로 대신 감지). 총 횟수만 셉니다.
        skip = {0x10, 0x11, 0x12}
        self.vks = [vk for vk in range(8, 255) if vk not in skip]
        self.down = [False] * 256
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)      # 10ms 간격이 어긋나지 않게
        self.timer.setInterval(POLL_MS)
        self.timer.timeout.connect(self.scan)

    def start(self):
        self.timer.start()

    def stop(self):
        self.timer.stop()

    def scan(self):
        get = self.get_key
        down = self.down
        presses = 0
        for vk in self.vks:
            if get(vk) & 0x8000:
                if not down[vk]:                # 새로 눌린 키
                    down[vk] = True
                    presses += 1
            elif down[vk]:
                down[vk] = False
        for vk in (1, 2, 4):                     # 마우스 왼쪽/오른쪽/휠 클릭: 총 횟수엔 안 세고 보석만 확률로 얻음
            if get(vk) & 0x8000:
                if not down[vk]:
                    down[vk] = True
                    self.on_click()
            elif down[vk]:
                down[vk] = False
        if presses:
            self.on_press(presses)


def make_poller(on_press, on_click, parent=None):
    """운영체제에 맞는 키 세기: Windows 는 KeyPoller, macOS 는 MacKeyPoller (Quartz 이벤트 탭). 둘 다 start / stop / timer 가 있음."""
    if sys.platform == "darwin":
        from ssalmeok.platform.mac.keys import MacKeyPoller
        return MacKeyPoller(on_press, on_click, parent=parent)
    return KeyPoller(on_press, on_click, parent=parent)
