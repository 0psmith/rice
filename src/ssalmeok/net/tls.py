"""쌀먹 - 인터넷 연결(TLS)에 쓸 인증서 설정 (Qt 없음, 표준 라이브러리만).

윈도우는 기본 루트 인증서 몇 개만 갖고 있다가, 처음 보는 루트는 필요할 때 내려받아 저장소에 넣습니다. 브라우저는
그 내려받기를 거치지만 파이썬(OpenSSL)은 저장소에 이미 있는 것만 봅니다. 그래서 어떤 컴퓨터에서는 브라우저로는 열리는
GitHub(USERTrust, ISRG Root X1)이 앱에서는 인증서 오류로 막힙니다 (업데이트 확인·받기 실패).
그래서 공개 루트 인증서 몇 개(resources/certs/roots.pem)를 앱에 같이 넣고 시스템 저장소에 **더하기만** 합니다.
묶음 파일이 없거나 읽을 수 없으면 기본 설정 그대로 씁니다 (연결이 더 나빠지지는 않음)."""
import re
import ssl
import threading

from ssalmeok.paths import resource_path

BUNDLE = "certs/roots.pem"              # resources/ 기준
_PEM = re.compile(r"-----BEGIN CERTIFICATE-----.*?-----END CERTIFICATE-----", re.S)
_lock = threading.Lock()
_cached = None


def bundled_pem():
    """묶음 파일에서 인증서(PEM) 부분만 골라 한 글자열로 (주석 제외). 없거나 읽을 수 없거나 비었으면 ''"""
    try:
        with open(resource_path(BUNDLE), encoding="utf-8") as f:
            return "\n".join(_PEM.findall(f.read()))
    except (OSError, ValueError):
        return ""


def build(pem=None):
    """기본 설정(시스템 저장소 포함)에 묶음 인증서를 더한 SSLContext. pem 은 테스트용 (생략하면 묶음 파일).
    묶음이 없거나 올바르지 않으면 기본 설정만 돌려줍니다."""
    ctx = ssl.create_default_context()
    pem = bundled_pem() if pem is None else pem
    if pem:
        try:
            ctx.load_verify_locations(cadata=pem)
        except (ssl.SSLError, ValueError):
            ctx = ssl.create_default_context()      # 일부만 올라갔을 수 있으니 깨끗한 것으로
    return ctx


def context():
    """GitHub·서버 연결에 쓸 SSLContext (한 번만 만들어 여러 스레드가 같이 씀)"""
    global _cached
    with _lock:
        if _cached is None:
            _cached = build()
        return _cached


def reset():
    """만들어 둔 것을 버림 (테스트용)"""
    global _cached
    with _lock:
        _cached = None
