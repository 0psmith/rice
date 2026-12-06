"""쌀먹 Qt - 한 번만 실행되게 합니다 (Windows 이름 있는 뮤텍스 Local\\ssalmeok).
두 프로그램이 같은 data.json 을 번갈아 덮어쓰면 구매 기록이 사라지므로, 이미 켜져 있으면 그 창을 앞으로 가져오고 끝냅니다.
뮤텍스는 프로세스가 끝나면 Windows가 알아서 풀어 줍니다 (업데이트로 다시 켜질 때는 잠깐 기다렸다 다시 잡음)."""
import ctypes
import os
import sys
import time

MUTEX_NAME = "Local\\ssalmeok"
WINDOW_TITLE = "쌀먹"               # MainWindow 의 창 제목
ERROR_ALREADY_EXISTS = 183
ERROR_ACCESS_DENIED = 5             # 관리자 권한으로 켠 쌀먹이 만든 뮤텍스는 일반 권한 프로세스가 열지 못함
SW_RESTORE, SW_SHOW = 9, 5

_held = {}                          # 잡고 있는 뮤텍스 {이름: 핸들} (프로세스가 끝날 때까지 쥐고 있음)


def _k32():
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    k32.CreateMutexW.restype = wintypes.HANDLE
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    return k32


def _try(name):
    """뮤텍스를 새로 만들었으면 True, 이미 누가 가지고 있으면 False"""
    k32 = _k32()
    h = k32.CreateMutexW(None, False, name)
    err = ctypes.get_last_error()
    if not h and err == ERROR_ACCESS_DENIED:       # 이미 있는데 권한이 달라 못 엶 (관리자 권한으로 켠 쌀먹, 이슈 #108): 켜져 있는 것
        return False
    if not h:                       # 만들지도 못함: 실행을 막지는 않음 (기록만)
        print(f"[한 번만 실행] 뮤텍스를 만들지 못함 (오류 {err})", file=sys.stderr)
        return True
    if err == ERROR_ALREADY_EXISTS:
        k32.CloseHandle(h)
        return False
    _held[name] = h
    return True


def acquire(name=MUTEX_NAME, wait=0.0, step=0.2):
    """이 프로그램이 첫 번째인지 봅니다. 첫 번째면 True. wait 초 동안은 앞 프로그램이 끝나기를 기다리며 다시 해 봅니다.
    Windows가 아니면 늘 True. 같은 프로세스에서 두 번 부르면 두 번째는 False (이미 누가 가진 것과 같음)."""
    if os.name != "nt":
        return True
    end = time.monotonic() + wait
    while True:
        if _try(name):
            return True
        if time.monotonic() >= end:
            return False
        time.sleep(step)


def release(name=MUTEX_NAME):
    """잡고 있던 뮤텍스를 놓습니다 (테스트용. 보통은 프로세스가 끝날 때 저절로 풀림)."""
    h = _held.pop(name, None)
    if h:
        _k32().CloseHandle(h)


def find_window(title=WINDOW_TITLE):
    """다른 프로세스가 띄운, 제목이 title 인 Qt 창의 핸들 (없으면 None). 탐색기 폴더 창(같은 이름)은 거릅니다."""
    from ctypes import wintypes
    u32 = ctypes.WinDLL("user32", use_last_error=True)
    me = os.getpid()
    found = []
    proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def check(hwnd, _):
        buf = ctypes.create_unicode_buffer(256)
        u32.GetWindowTextW(hwnd, buf, 256)
        if buf.value != title:
            return True
        u32.GetClassNameW(hwnd, buf, 256)
        pid = wintypes.DWORD()
        u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if buf.value.startswith("Qt") and pid.value != me:
            found.append(hwnd)
            return False
        return True

    u32.EnumWindows(proc(check), 0)
    return found[0] if found else None


def activate_existing(title=WINDOW_TITLE):
    """이미 켜진 쌀먹 창을 앞으로 가져옵니다 (최소화돼 있으면 되돌림). 찾았으면 True."""
    if os.name != "nt":
        return False
    try:
        hwnd = find_window(title)
        if not hwnd:
            return False
        from ctypes import wintypes
        u32 = ctypes.WinDLL("user32")
        for fn in (u32.ShowWindow, u32.IsIconic, u32.SetForegroundWindow):
            fn.restype = wintypes.BOOL
        u32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
        u32.IsIconic.argtypes = [wintypes.HWND]
        u32.SetForegroundWindow.argtypes = [wintypes.HWND]
        u32.ShowWindow(hwnd, SW_RESTORE if u32.IsIconic(hwnd) else SW_SHOW)
        u32.SetForegroundWindow(hwnd)
        return True
    except Exception:
        return False
