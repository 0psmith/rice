"""macOS 창 손보기 (pyobjc 는 함수 안에서만 import). Qt 가 진짜 Mac 화면(cocoa)으로 그릴 때만 동작하고,
화면 없는 테스트(offscreen) 등에서는 아무것도 하지 않습니다 (winId 가 Mac 창이 아니라서 건드리면 안 됨)."""
import sys

# NSWindowCollectionBehavior: 모든 데스크톱(Spaces)에 보임 | 데스크톱을 옮겨도 제자리 | 창 순환(Cmd+`)에서 빠짐
CAN_JOIN_ALL_SPACES = 1 << 0
STATIONARY = 1 << 4
IGNORES_CYCLE = 1 << 6


def _is_cocoa():
    try:
        from PySide6.QtGui import QGuiApplication
        return sys.platform == "darwin" and QGuiApplication.platformName() == "cocoa"
    except Exception:
        return False


def float_on_all_spaces(widget):
    """widget 의 창을 모든 데스크톱에 보이게 합니다 (Dock 위 동물 창). 전체 화면 앱의 데스크톱에는 나오지 않습니다
    (전체 화면 위에서 숨기기를 따로 하지 않는 이유). 성공하면 True."""
    if not _is_cocoa():
        return False
    try:
        import objc
        view = objc.objc_object(c_void_p=int(widget.winId()))
        win = view.window()
        if win is None:
            return False
        win.setCollectionBehavior_(win.collectionBehavior() | CAN_JOIN_ALL_SPACES | STATIONARY | IGNORES_CYCLE)
        return True
    except Exception as e:
        print(f"[동물 창] 모든 데스크톱에 보이게 하지 못함: {e!r}", file=sys.stderr)
        return False
