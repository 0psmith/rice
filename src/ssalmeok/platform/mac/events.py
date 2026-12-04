"""macOS 키 세기의 규칙 (화면·pyobjc 없이 계산만, 어느 운영체제에서나 테스트함).
이벤트 탭이 넘겨 주는 이벤트 종류(번호)만 보고 '키 한 번' / '클릭 한 번' / '탭 다시 켜기' / 무시를 고릅니다.
키 코드는 읽지도 저장하지도 않습니다. 키 이벤트에서 읽는 것은 '길게 눌러 생긴 반복인지' 하나뿐입니다.
숫자는 macOS CGEventTypes.h 의 값입니다 (Apple 이 바꾸지 않는 공개 값)."""
import threading
import time

KEY_DOWN = 10                       # kCGEventKeyDown
LEFT_MOUSE_DOWN = 1                 # kCGEventLeftMouseDown
RIGHT_MOUSE_DOWN = 3                # kCGEventRightMouseDown
OTHER_MOUSE_DOWN = 25               # kCGEventOtherMouseDown (휠 버튼 등)
TAP_DISABLED_BY_TIMEOUT = 0xFFFFFFFE        # kCGEventTapDisabledByTimeout: 콜백이 늦어 시스템이 탭을 껐음
TAP_DISABLED_BY_USER_INPUT = 0xFFFFFFFF     # kCGEventTapDisabledByUserInput
AUTOREPEAT_FIELD = 8                # kCGKeyboardEventAutorepeat: 1 이면 길게 눌러 생긴 반복

KEY, CLICK, REENABLE = "key", "click", "reenable"
CLICK_TYPES = (LEFT_MOUSE_DOWN, RIGHT_MOUSE_DOWN, OTHER_MOUSE_DOWN)


def event_mask():
    """이벤트 탭이 받을 종류: 키 누름, 마우스 왼쪽·오른쪽·그 밖의 버튼 누름 (뗌·움직임·키 코드가 필요한 이벤트는 받지 않음)"""
    mask = 0
    for t in (KEY_DOWN,) + CLICK_TYPES:
        mask |= 1 << t
    return mask


def classify(etype, is_repeat=lambda: False):
    """이벤트 하나를 고릅니다. KEY(새로 누른 키), CLICK(마우스 버튼 누름), REENABLE(꺼진 탭을 다시 켜야 함), None(무시).
    is_repeat(): 키 이벤트일 때만 불러 '길게 눌러 생긴 반복'인지 봅니다 (반복은 세지 않음. Windows 의 '새로 눌린 키만' 규칙과 같음)."""
    if etype == KEY_DOWN:
        return None if is_repeat() else KEY
    if etype in CLICK_TYPES:
        return CLICK
    if etype in (TAP_DISABLED_BY_TIMEOUT, TAP_DISABLED_BY_USER_INPUT):
        return REENABLE
    return None


class Counter:
    """탭 스레드가 더하고 화면 스레드가 가져가는 횟수 (키, 클릭). 몇 번 눌렀는지와 언제 눌렀는지만 있고 무엇을 눌렀는지는 없습니다.
    키는 누른 시각(clock, 기본 time.monotonic = Game.mono 와 같은 눈금)도 같이 적어 둡니다. 화면 스레드가 잠깐 멈췄다 풀리면
    여러 초 동안 누른 키가 한 번에 넘어가는데, 시각이 있어야 게임이 그것을 1초에 몰아 친 것(매크로)으로 잘못 보지 않습니다.
    시각은 MAX_TIMES 개까지만 적고, 넘으면 마지막 시각에 개수만 더합니다 (오래 멈춰도 메모리가 끝없이 늘지 않게)."""

    MAX_TIMES = 100_000

    def __init__(self, clock=time.monotonic):
        self._lock = threading.Lock()
        self.clock = clock
        self._times = []                # [시각, 그 시각에 누른 키 수]
        self._clicks = 0

    def add(self, kind):
        if kind not in (KEY, CLICK):
            return
        t = self.clock() if kind == KEY else None
        with self._lock:
            if kind == KEY:
                tm = self._times
                if tm and (tm[-1][0] == t or len(tm) >= self.MAX_TIMES):
                    tm[-1][1] += 1
                else:
                    tm.append([t, 1])
            else:
                self._clicks += 1

    def take(self):
        """(키마다 누른 시각 목록, 클릭 횟수)를 돌려주고 비웁니다. 키 횟수는 목록의 길이입니다."""
        with self._lock:
            tm, clicks = self._times, self._clicks
            self._times, self._clicks = [], 0
        times = []
        for t, n in tm:
            times.extend([t] * n)
        return times, clicks
