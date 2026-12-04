"""쌀먹 - macOS 로그인 시 자동 실행 (~/Library/LaunchAgents/com.ssalmeok.app.plist).
이 plist 가 있으면 로그인할 때 macOS(launchd)가 open -a <쌀먹.app> 을 실행합니다. 관리자 권한이 필요 없습니다.
설정 창의 스위치는 저장한 설정이 아니라 이 파일을 그대로 읽어 보여 줍니다 (Windows 의 Run 값과 같은 규칙, platform/autostart.py).
plistlib 만 쓰므로 어느 운영체제에서나 테스트할 수 있습니다 (경로는 인자로 바꿈)."""
import os
import plistlib
import unicodedata

from ssalmeok.platform.autostart import OFF, ON, OTHER
from ssalmeok.update.updater import app_bundle

LABEL = "com.ssalmeok.app"
OPEN = "/usr/bin/open"


def agent_path(home=None):
    return os.path.join(home or os.path.expanduser("~"), "Library", "LaunchAgents", LABEL + ".plist")


def plist_data(app):
    """plist 내용: 로그인하면 한 번 app 을 엽니다 (그래픽 로그인 세션에서만)."""
    return {"Label": LABEL, "ProgramArguments": [OPEN, "-a", app], "RunAtLoad": True,
            "LimitLoadToSessionType": "Aqua"}


def plist_bytes(app):
    return plistlib.dumps(plist_data(app))


def app_of(data):
    """plist 내용에서 여는 앱 경로. 모양이 다르면 빈 글자."""
    if not isinstance(data, dict):
        return ""
    args = data.get("ProgramArguments")
    if isinstance(args, list) and len(args) >= 3 and args[0] == OPEN and args[-2] == "-a" and isinstance(args[-1], str):
        return args[-1]
    return ""


def read(path=None):
    """지금 plist 의 앱 경로. 파일이 없으면 None, 있지만 읽을 수 없거나 모양이 다르면 빈 글자."""
    path = path or agent_path()
    try:
        with open(path, "rb") as f:
            return app_of(plistlib.load(f))
    except FileNotFoundError:
        return None
    except Exception:
        return ""


def _same(a, b):
    def norm(p):        # macOS 는 한글 파일 이름을 자모로 나눠(NFD) 돌려줄 수 있어 모양을 맞춰 비교
        return unicodedata.normalize("NFC", os.path.normcase(os.path.abspath(p)))
    return bool(a) and bool(b) and norm(a) == norm(b)


def state(exe, path=None):
    """ON(이 앱이 자동 실행됨), OFF(plist 없음), OTHER(다른 위치의 쌀먹을 가리키거나 모양이 다름)."""
    value = read(path)
    if value is None:
        return OFF
    return ON if _same(value, app_bundle(exe)) else OTHER


def set_enabled(on, exe, path=None):
    """켜면 이 앱을 여는 plist 를 쓰고(다른 위치를 가리키던 것도 바꿈), 끄면 이 앱을 가리키는 plist 만 지웁니다.
    성공하면 None, 실패하면 사용자에게 보여 줄 이유 글."""
    path = path or agent_path()
    app = app_bundle(exe)
    if not app:
        return "앱(.app)으로 실행할 때만 쓸 수 있어요"
    try:
        if on:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            tmp = path + ".tmp"
            with open(tmp, "wb") as f:
                f.write(plist_bytes(app))
            os.replace(tmp, path)
        elif _same(read(path) or "", app):
            os.remove(path)
    except OSError as e:
        return f"자동 실행 설정을 바꾸지 못했어요 ({e.strerror or e.__class__.__name__})"
    return None
