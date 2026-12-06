"""쌀먹 - 관리자 권한으로 다시 켜기 (Windows 전용, 이슈 #108).
일부 컴퓨터는 일반 권한으로는 키보드·마우스 입력을 셀 수 없어서 관리자 권한으로 켜야 합니다. 설정 > 일반의 [관리자 권한으로 다시 켜기]가
이 모듈로 지금 권한을 확인하고(is_admin), 같은 프로그램을 ShellExecute 의 "runas" 로 띄웁니다(relaunch_as_admin, UAC 확인 창이 뜸).
명령줄(--restart <pid> 포함)은 updater.relaunch_command 가 만들고, 이 모듈은 띄우기만 합니다.

- 버튼은 '일반 권한이면서 UAC 로 올릴 수 있는 관리자 계정'일 때만 보입니다 (offered). 관리자가 아닌 표준 사용자는 UAC 가
  다른 계정의 암호를 물어 그 계정으로 켜지는데, 그러면 저장 폴더(%APPDATA%)가 달라져 기록이 둘로 갈라지므로 권하지 않습니다.
- UAC 에서 [아니요]를 누르면 CANCELLED 입니다. 이 프로그램은 아무것도 바꾸지 않고 계속 실행됩니다.
- 윈도우 시작 시 자동 실행(platform/autostart.py)은 일반 권한 그대로입니다 (관리자 자동 실행은 작업 스케줄러가 필요해 범위 밖)."""
import ctypes
import os
import subprocess
import sys
from contextlib import contextmanager

OK, CANCELLED, FAILED = "ok", "cancelled", "failed"
ERROR_CANCELLED = 1223              # UAC 확인 창에서 [아니요]
SE_ERR_ACCESSDENIED = 5             # ShellExecute 가 그 취소를 돌려주는 값
SHELL_OK_ABOVE = 32                 # ShellExecute 는 32 보다 크면 성공
SW_SHOWNORMAL = 1
TOKEN_QUERY = 0x0008
TOKEN_ELEVATION_TYPE = 18           # TokenElevationType
ELEVATION_DEFAULT, ELEVATION_FULL, ELEVATION_LIMITED = 1, 2, 3     # 올릴 수 없음(표준 사용자·UAC 꺼짐) / 이미 올림 / 올릴 수 있음


def supported(platform=None):
    """이 기능은 Windows 에서만 (macOS 는 노출하지 않음)"""
    return (platform or sys.platform) == "win32"


def is_admin():
    """지금 프로세스가 관리자 권한(올린 상태)인지. 확인하지 못하면 True (권하지 않는 쪽으로)"""
    if os.name != "nt":
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return True


def elevation_type():
    """토큰 올림 종류: ELEVATION_LIMITED(관리자 계정이 일반 권한으로 켬: UAC 로 올릴 수 있음) / FULL / DEFAULT. 못 읽으면 None"""
    if os.name != "nt":
        return None
    try:
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        adv = ctypes.WinDLL("advapi32", use_last_error=True)
        k32.GetCurrentProcess.restype = wintypes.HANDLE
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        adv.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
        adv.GetTokenInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
                                            ctypes.POINTER(wintypes.DWORD)]
        token = wintypes.HANDLE()
        if not adv.OpenProcessToken(k32.GetCurrentProcess(), TOKEN_QUERY, ctypes.byref(token)):
            return None
        try:
            kind, size = wintypes.DWORD(), wintypes.DWORD()
            if not adv.GetTokenInformation(token, TOKEN_ELEVATION_TYPE, ctypes.byref(kind), ctypes.sizeof(kind),
                                           ctypes.byref(size)):
                return None
            return int(kind.value)
        finally:
            k32.CloseHandle(token)
    except Exception:
        return None


def can_offer(platform, admin, etype):
    """버튼을 보일지 (순수 규칙): Windows 이고, 지금 관리자 권한이 아니고, UAC 로 같은 계정을 올릴 수 있을 때만"""
    return supported(platform) and not admin and etype == ELEVATION_LIMITED


def offered():
    """지금 이 프로세스에서 [관리자 권한으로 다시 켜기]를 보일지"""
    if not supported():
        return False
    return can_offer(sys.platform, is_admin(), elevation_type())


def classify(result, last_error=0):
    """ShellExecuteW 의 돌려준 값 -> OK / CANCELLED(UAC 에서 아니요) / FAILED"""
    result = int(result or 0)
    if result > SHELL_OK_ABOVE:
        return OK
    if result == SE_ERR_ACCESSDENIED or last_error == ERROR_CANCELLED:
        return CANCELLED
    return FAILED


def params_of(cmd):
    """실행 파일을 뺀 인자들을 ShellExecute 의 lpParameters 한 줄로"""
    return subprocess.list2cmdline([str(a) for a in cmd[1:]])


@contextmanager
def _environment(env):
    """띄우는 동안만 환경 변수를 env 로 바꿈 (ShellExecute 는 환경을 따로 받지 못해서. 쌀먹이 넣은 값·PyInstaller 값을 정리한 것을 넘기려고)"""
    if env is None:
        yield
        return
    saved = dict(os.environ)
    try:
        os.environ.clear()
        os.environ.update(env)
        yield
    finally:
        os.environ.clear()
        os.environ.update(saved)


def shell_execute(verb, exe, params, cwd):
    """ShellExecuteW 한 번 (테스트에서는 이 함수를 바꿔 끼움). (돌려준 값, 마지막 오류)"""
    from ctypes import wintypes
    fn = ctypes.WinDLL("shell32", use_last_error=True).ShellExecuteW
    fn.argtypes = [wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_int]
    fn.restype = ctypes.c_void_p
    ctypes.set_last_error(0)
    result = fn(None, verb, exe, params or None, cwd or None, SW_SHOWNORMAL)
    return result, ctypes.get_last_error()


def relaunch_as_admin(cmd, cwd=None, env=None):
    """cmd(실행 파일 + 인자) 를 관리자 권한으로 새로 띄웁니다 (UAC 확인 창이 뜨고, 답할 때까지 돌아오지 않음).
    OK(띄움: 호출한 쪽은 저장하고 바로 끝나야 함) / CANCELLED(아니요: 아무 일도 없었음) / FAILED 를 돌려주고, 예외를 내지 않습니다."""
    if not supported() or not cmd:
        return FAILED
    try:
        with _environment(env):
            result, err = shell_execute("runas", str(cmd[0]), params_of(cmd), cwd)
    except Exception:
        return FAILED
    return classify(result, err)
