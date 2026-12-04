"""macOS 입력 모니터링 권한. 다른 앱에서 누른 키를 세려면 '시스템 설정 > 개인정보 보호 및 보안 > 입력 모니터링'에서
쌀먹(소스로 켰다면 터미널)을 켜 줘야 합니다. 허용한 뒤에는 앱을 다시 켜야 확실히 적용됩니다.
Quartz(pyobjc)는 함수 안에서만 import 합니다 (Windows 에서도 이 모듈은 import 됨)."""
import sys

SETTINGS_URL = "x-apple.systempreferences:com.apple.preference.security?Privacy_ListenEvent"
_warned = []


def _quartz():
    try:
        import Quartz
        return Quartz
    except Exception as e:                  # pyobjc 가 없음 (uv sync 를 안 했거나 Mac 이 아님)
        if not _warned:
            _warned.append(1)
            print(f"[입력 모니터링] Quartz 를 불러오지 못함: {e!r}", file=sys.stderr)
        return None


def has_access():
    """키 입력을 들을 권한이 있으면 True. 확인 함수가 없는 옛 macOS(10.14 이하)는 권한 단계가 없으므로 True."""
    q = _quartz()
    if q is None:
        return False
    fn = getattr(q, "CGPreflightListenEventAccess", None)
    if fn is None:
        return True
    try:
        return bool(fn())
    except Exception:
        return False


def request_access():
    """시스템에 권한을 요청합니다. 처음 한 번은 macOS 가 안내 상자를 띄우고, 입력 모니터링 목록에 이 앱을 올려 둡니다.
    지금 권한이 있으면 True (보통은 False: 사용자가 설정에서 켠 뒤 앱을 다시 켜야 함)."""
    q = _quartz()
    fn = getattr(q, "CGRequestListenEventAccess", None) if q is not None else None
    if fn is None:
        return has_access()
    try:
        return bool(fn())
    except Exception:
        return False
