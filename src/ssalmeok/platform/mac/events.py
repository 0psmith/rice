"""macOS 키 세기의 규칙 (화면·pyobjc 없이 계산만, 어느 운영체제에서나 테스트함).
이벤트 탭이 넘겨 주는 이벤트 종류(번호)만 보고 '키 한 번' / '클릭 한 번' / '탭 다시 켜기' / 무시를 고릅니다.
키 코드는 읽지도 저장하지도 않습니다. 키 이벤트에서 읽는 것은 '길게 눌러 생긴 반복인지' 하나뿐입니다.
숫자는 macOS CGEventTypes.h 의 값입니다 (Apple 이 바꾸지 않는 공개 값)."""
import threading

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
    """탭 스레드가 더하고 화면 스레드가 가져가는 횟수 (키, 클릭). 몇 번 눌렀는지만 있고 무엇을 눌렀는지는 없습니다."""

    def __init__(self):
        self._lock = threading.Lock()
        self._keys = 0
        self._clicks = 0

    def add(self, kind):
        if kind not in (KEY, CLICK):
            return
        with self._lock:
            if kind == KEY:
                self._keys += 1
            else:
                self._clicks += 1

    def take(self):
        """(키, 클릭) 횟수를 돌려주고 0으로 되돌립니다."""
        with self._lock:
            out = (self._keys, self._clicks)
            self._keys = self._clicks = 0
        return out
