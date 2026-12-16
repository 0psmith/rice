"""Windows 커서 읽기·옮기기·가두기 (오락실 '밤의 농장 지키기'의 마우스 잡기). macOS 는 platform/mac/pointer.py.

QCursor 는 화면 배율로 나눠 반올림한 좌표라, 배율이 125~175% 면 천천히 움직일 때 왼쪽과 오른쪽이 다르게 읽힙니다.
그래서 실제 점 좌표를 그대로 읽습니다. 부르는 것이 실패하면(잠금 화면 등) 조용히 움직이지 않은 것으로 칩니다."""
import ctypes


def _user32():
    return ctypes.windll.user32


def place():
    """커서 자리 (x, y). 읽지 못하면 None"""
    from ctypes import wintypes
    p = wintypes.POINT()
    return (p.x, p.y) if _user32().GetCursorPos(ctypes.byref(p)) else None


def put(x, y):
    _user32().SetCursorPos(int(x), int(y))


def fence(box):
    """커서를 (왼쪽, 위, 오른쪽, 아래) 안에 가둠. None 이면 풂"""
    from ctypes import wintypes
    _user32().ClipCursor(None if box is None else ctypes.byref(wintypes.RECT(*[int(v) for v in box])))
