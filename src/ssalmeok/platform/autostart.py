"""쌀먹 - 윈도우 시작 시 자동 실행 (Windows 레지스트리 HKCU Run).
HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run 의 값 VALUE_NAME("ssalmeok")에 지금 exe 경로(따옴표로 감쌈)를 적으면
로그인할 때 Windows가 켜 줍니다. 설정 창의 스위치는 저장한 설정이 아니라 이 레지스트리 값을 그대로 읽어 보여 줍니다.
인스톨러(installer/ssalmeok.iss)의 "윈도우 시작 시 자동 실행" 작업도 같은 값 이름을 쓰고, 제거할 때 그 설치 폴더를 가리키는 값을 지웁니다.
관리자 권한이 필요 없고(사용자 단위), 포터블·설치판 모두 씁니다. py로 실행 중이면 쓸 수 없습니다(python.exe 가 켜지므로).
macOS 에서는 같은 함수가 ~/Library/LaunchAgents 의 plist 를 씁니다 (platform/mac/launch_agent.py)."""
import os
import sys

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "ssalmeok"
ON, OFF, OTHER, UNSUPPORTED = "on", "off", "other", "unsupported"     # OTHER: 다른 위치의 쌀먹 exe 를 가리킴


def supported():
    """exe(PyInstaller)로 실행 중인 Windows, 또는 .app 으로 실행 중인 macOS 에서만 켤 수 있습니다."""
    return (os.name == "nt" or sys.platform == "darwin") and bool(getattr(sys, "frozen", False))


def unsupported_text():
    """py 실행 등으로 켤 수 없을 때 보여 줄 글"""
    return "앱으로 실행할 때만 쓸 수 있어요" if sys.platform == "darwin" else "exe로 실행할 때만 쓸 수 있어요"


def command(exe=None):
    """Run 값에 적을 명령: 따옴표로 감싼 exe 전체 경로 (경로에 빈칸·한글이 있어도 되게)"""
    return f'"{os.path.abspath(exe or sys.executable)}"'


def exe_of(cmd):
    """Run 값에서 실행 파일 경로만 꺼냅니다 ('"C:\\a b\\x.exe" --arg' -> 'C:\\a b\\x.exe'). 비었으면 빈 글자."""
    cmd = (cmd or "").strip()
    if cmd.startswith('"'):
        end = cmd.find('"', 1)
        return cmd[1:end] if end > 0 else cmd[1:]
    return cmd.split()[0] if cmd else ""


def _same(a, b):
    return bool(a) and bool(b) and os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def read(key=RUN_KEY, name=VALUE_NAME):
    """지금 Run 값 (없으면 None)"""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key, 0, winreg.KEY_QUERY_VALUE) as k:
            value, _ = winreg.QueryValueEx(k, name)
    except OSError:
        return None
    return value if isinstance(value, str) else None


def state(exe=None, key=RUN_KEY, name=VALUE_NAME):
    """ON(이 exe 가 자동 실행됨), OFF(값 없음), OTHER(다른 위치의 exe 를 가리킴), UNSUPPORTED(py 실행 등).
    exe 를 주면 그 경로를 기준으로 봅니다 (테스트용. 생략하면 지금 실행 중인 exe)."""
    if exe is None:
        if not supported():
            return UNSUPPORTED
        exe = sys.executable
    if sys.platform == "darwin":
        from ssalmeok.platform.mac import launch_agent
        return launch_agent.state(exe)
    value = read(key, name)
    if value is None:
        return OFF
    return ON if _same(exe_of(value), exe) else OTHER


def set_enabled(on, exe=None, key=RUN_KEY, name=VALUE_NAME):
    """켜면 이 exe 를 적고(다른 위치를 가리키던 값도 이 exe 로 바꿈), 끄면 이 exe 를 가리키는 값만 지웁니다.
    성공하면 None, 실패하면 사용자에게 보여 줄 이유 글."""
    if exe is None:
        if not supported():
            return unsupported_text()
        exe = sys.executable
    if sys.platform == "darwin":
        from ssalmeok.platform.mac import launch_agent
        return launch_agent.set_enabled(on, exe)
    import winreg
    try:
        if on:
            with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, key, 0, winreg.KEY_SET_VALUE) as k:
                winreg.SetValueEx(k, name, 0, winreg.REG_SZ, command(exe))
        elif _same(exe_of(read(key, name)), exe):
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key, 0, winreg.KEY_SET_VALUE) as k:
                winreg.DeleteValue(k, name)
    except OSError as e:
        return f"자동 실행 설정을 바꾸지 못했어요 ({e.strerror or e.__class__.__name__})"
    return None
