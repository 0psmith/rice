"""쌀먹 Qt - 키·마우스 클릭 감지. Tk 버전의 App.poll 과 같은 규칙입니다. (다른 창을 보고 있어도 동작)
GetAsyncKeyState 를 10ms 마다 읽어 '새로 눌린 키'만 셉니다.
키 250개쯤을 매번 다 읽으면 가만히 있어도 CPU를 조금씩 쓰므로, 먼저 GetLastInputInfo(마지막 입력 시각)를 봅니다.
그 시각이 그대로이고 눌린 채인 키가 없으면 이번 검사는 건너뜁니다. 세는 규칙(새로 눌린 키만, 마우스는 on_click)은 같고,
어떤 키를 눌렀는지는 여기서도 남기지 않습니다 (입력 시각 숫자 하나만 기억).
macOS 는 같은 모양의 platform/mac/keys.py MacKeyPoller 를 씁니다 (make_poller 가 고름)."""
import ctypes
import sys

from PySide6.QtCore import QObject, QTimer, Qt

POLL_MS = 10
# 마지막 입력 시각이 바뀐 뒤에도 이만큼(번)은 계속 전부 검사합니다. 입력 시각은 약 16ms 단위로만 바뀌어서,
# 방금 본 입력과 같은 시각으로 찍힌 다음 입력(바로 이어서 누른 키·클릭)을 놓치지 않게 합니다.
QUIET_SCANS = 5
# 입력 시각이 그대로여도 이만큼(번)마다 한 번은 전부 검사합니다 (입력 시각을 바꾸지 않는 입력이 있어도 눌린 키는 찾게).
CHECK_EVERY = 10


def _windows_get_key():
    fn = ctypes.windll.user32.GetAsyncKeyState
    try:        # 호출 준비를 한 번만 해 두면 키 검사가 빨라집니다
        fn.argtypes = [ctypes.c_int]
        fn.restype = ctypes.c_short
    except Exception:
        pass
    return fn


def _windows_last_input():
    """마지막 입력 시각(GetLastInputInfo 의 dwTime)을 돌려주는 함수. 쓸 수 없으면 None (그러면 늘 전부 검사)."""
    try:
        from ctypes import wintypes

        class LASTINPUTINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]

        fn = ctypes.windll.user32.GetLastInputInfo
        fn.argtypes = [ctypes.POINTER(LASTINPUTINFO)]
        fn.restype = wintypes.BOOL
        info = LASTINPUTINFO()
        info.cbSize = ctypes.sizeof(LASTINPUTINFO)
        ref = ctypes.byref(info)
    except Exception:
        return None

    def last_input():
        return info.dwTime if fn(ref) else None     # 실패하면 None: 이번에는 전부 검사
    return last_input


class KeyPoller(QObject):
    """on_press(n): 이번 검사에서 새로 눌린 키 n개 / on_click(): 마우스 왼쪽·오른쪽·휠 클릭 1번
    get_key(vk), last_input(): 테스트에서 바꿔 넣는 자리. last_input 은 마지막 입력 시각(숫자)이나 None(모름)을 돌려줍니다.
    get_key 만 바꿔 넣으면 진짜 입력 시각과 맞지 않으니 건너뛰기 없이 늘 전부 검사합니다."""

    def __init__(self, on_press, on_click, get_key=None, parent=None, last_input=None):
        super().__init__(parent)
        self.on_press = on_press
        self.on_click = on_click
        if last_input is None and get_key is None:
            last_input = _windows_last_input()
        self.get_key = get_key or _windows_get_key()
        self.last_input = last_input
        # 감시할 가상키 (마우스 버튼 제외, Shift/Ctrl/Alt 공용 코드는 좌우 키로 대신 감지). 총 횟수만 셉니다.
        skip = {0x10, 0x11, 0x12}
        self.vks = [vk for vk in range(8, 255) if vk not in skip]
        self.down = [False] * 256
        self.held = 0                 # 지금 눌린 채로 기록된 키·버튼 수 (0보다 크면 떼는 것을 보려고 매번 검사)
        self.seen = None              # 마지막으로 전부 검사할 때 본 입력 시각
        self.quiet = 0                # 입력 시각이 그대로인 채 지난 검사 수
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)      # 10ms 간격이 어긋나지 않게
        self.timer.setInterval(POLL_MS)
        self.timer.timeout.connect(self.scan)

    def start(self):
        self.timer.start()

    def stop(self):
        self.timer.stop()

    def need_scan(self):
        """이번에 키를 전부 읽어야 하는지. 눌린 채인 키가 있거나, 입력 시각이 바뀌었거나 바뀐 지 얼마 안 됐거나,
        입력 시각을 모르거나, 가끔 하는 확인 차례이면 참."""
        if self.held or self.last_input is None:
            return True
        try:
            t = self.last_input()
        except Exception:                        # 입력 시각을 못 읽으면 앞으로는 늘 전부 검사
            self.last_input = None
            return True
        if t is None:
            return True
        if t != self.seen:                       # 새 입력이 있었음 (입력 시각을 키보다 먼저 읽어서, 그 뒤 입력은 다음에 다시 봄)
            self.seen = t
            self.quiet = 0
            return True
        self.quiet += 1
        return self.quiet <= QUIET_SCANS or self.quiet % CHECK_EVERY == 0

    def scan(self):
        if not self.need_scan():
            return
        get = self.get_key
        down = self.down
        presses = 0
        for vk in self.vks:
            if get(vk) & 0x8000:
                if not down[vk]:                # 새로 눌린 키
                    down[vk] = True
                    self.held += 1
                    presses += 1
            elif down[vk]:
                down[vk] = False
                self.held -= 1
        for vk in (1, 2, 4):                     # 마우스 왼쪽/오른쪽/휠 클릭: 총 횟수엔 안 세고 보석만 확률로 얻음
            if get(vk) & 0x8000:
                if not down[vk]:
                    down[vk] = True
                    self.held += 1
                    self.on_click()
            elif down[vk]:
                down[vk] = False
                self.held -= 1
        if presses:
            self.on_press(presses)


def make_poller(on_press, on_click, parent=None):
    """운영체제에 맞는 키 세기: Windows 는 KeyPoller, macOS 는 MacKeyPoller (Quartz 이벤트 탭). 둘 다 start / stop / timer 가 있음."""
    if sys.platform == "darwin":
        from ssalmeok.platform.mac.keys import MacKeyPoller
        return MacKeyPoller(on_press, on_click, parent=parent)
    return KeyPoller(on_press, on_click, parent=parent)
