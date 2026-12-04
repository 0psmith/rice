"""쌀먹 - 로그인 유지용 비밀 값(refresh token) 보관. 운영체제 보안 저장소만 씁니다.
- Windows: DPAPI(CryptProtectData, 지금 사용자만 풀 수 있음)로 암호화해 저장 폴더의 session.bin 에 둡니다.
- macOS: 키체인 (security add-generic-password / find-generic-password / delete-generic-password, 서비스 이름 ssalmeok).
  pyobjc 는 쓰지 않고 security 명령을 부릅니다.
- 그 밖의 운영체제: 평문으로 두지 않고 저장하지 않습니다 (save 가 False, load 가 None). 그러면 켤 때마다 다시 로그인합니다.
net.auth.Auth 의 store 로는 SecretStore(save_dir) 를 넘깁니다."""
import os
import subprocess
import sys

SERVICE = "ssalmeok"
ACCOUNT = "session"
FILE_NAME = "session.bin"
ENTROPY = b"ssalmeok-session-v1"        # DPAPI 추가 값 (같은 사용자의 다른 프로그램이 우연히 풀지 않게)
SECURITY = "/usr/bin/security"
NOT_FOUND = 44                          # security 가 항목을 못 찾았을 때 끝 코드
CRYPTPROTECT_UI_FORBIDDEN = 0x1


def _platform(platform):
    return sys.platform if platform is None else platform


def available(platform=None):
    p = _platform(platform)
    return p == "win32" or p == "darwin"


def _default_dir():
    from ssalmeok.storage.save import SAVE_DIR
    return SAVE_DIR


# ---------- Windows (DPAPI) ----------
def _blob_type():
    import ctypes
    from ctypes import wintypes

    class DataBlob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]
    return DataBlob


def _dpapi(data, protect):
    """DPAPI 로 암호화(protect=True)하거나 풉니다. 실패하면 OSError"""
    import ctypes
    from ctypes import wintypes

    DataBlob = _blob_type()
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    fn = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    fn.argtypes = [ctypes.POINTER(DataBlob), ctypes.c_void_p, ctypes.POINTER(DataBlob), ctypes.c_void_p,
                   ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(DataBlob)]
    fn.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p

    def blob(b):
        buf = ctypes.create_string_buffer(b, len(b))
        return DataBlob(len(b), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf

    src, keep1 = blob(data)
    ent, keep2 = blob(ENTROPY)
    out = DataBlob()
    if not fn(ctypes.byref(src), None, ctypes.byref(ent), None, None, CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(out)):
        raise OSError(ctypes.get_last_error(), "DPAPI 실패")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        kernel32.LocalFree(ctypes.cast(out.pbData, ctypes.c_void_p))


def _file(save_dir, account=ACCOUNT):
    """Windows 의 암호화 파일 (기본 계정 이름이면 session.bin, 아니면 session-<이름>.bin)"""
    name = FILE_NAME if account == ACCOUNT else f"session-{account}.bin"
    return os.path.join(save_dir or _default_dir(), name)


def _win_save(secret, save_dir, account):
    path = _file(save_dir, account)
    data = _dpapi(secret.encode("utf-8"), True)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def _win_load(save_dir, account):
    try:
        with open(_file(save_dir, account), "rb") as f:
            data = f.read()
    except OSError:
        return None
    try:
        return _dpapi(data, False).decode("utf-8") or None
    except (OSError, UnicodeDecodeError):
        return None                         # 다른 사용자·다른 컴퓨터에서 옮겨 온 파일이거나 깨짐


def _win_delete(save_dir, account):
    try:
        os.remove(_file(save_dir, account))
    except OSError:
        pass


# ---------- macOS (키체인) ----------
def _security(args, run):
    return run([SECURITY] + args, capture_output=True, text=True, timeout=10)


def _mac_save(secret, account, run):
    r = _security(["add-generic-password", "-U", "-s", SERVICE, "-a", account, "-w", secret], run)
    if r.returncode != 0:
        raise OSError(r.returncode, "키체인에 저장하지 못함")


def _mac_load(account, run):
    r = _security(["find-generic-password", "-s", SERVICE, "-a", account, "-w"], run)
    if r.returncode != 0:
        return None
    return (r.stdout or "").rstrip("\n") or None


def _mac_delete(account, run):
    _security(["delete-generic-password", "-s", SERVICE, "-a", account], run)


# ---------- 공용 ----------
def save(secret, save_dir=None, account=ACCOUNT, platform=None, run=subprocess.run):
    """비밀 값을 보안 저장소에 둡니다. 성공하면 True (지원하지 않는 운영체제이거나 실패하면 False).
    save_dir: Windows 에서 session.bin 을 둘 폴더 (생략하면 저장 폴더). run: Mac 의 명령 실행 (테스트용)"""
    if not secret:
        return False
    p = _platform(platform)
    try:
        if p == "win32":
            _win_save(secret, save_dir, account)
            return True
        if p == "darwin":
            _mac_save(secret, account, run)
            return True
    except (OSError, subprocess.SubprocessError):
        return False
    return False


def load(save_dir=None, account=ACCOUNT, platform=None, run=subprocess.run):
    """저장해 둔 비밀 값 (없거나 풀지 못하면 None)"""
    p = _platform(platform)
    try:
        if p == "win32":
            return _win_load(save_dir, account)
        if p == "darwin":
            return _mac_load(account, run)
    except (OSError, subprocess.SubprocessError):
        return None
    return None


def delete(save_dir=None, account=ACCOUNT, platform=None, run=subprocess.run):
    """저장해 둔 비밀 값을 지웁니다 (없어도 괜찮음)"""
    p = _platform(platform)
    try:
        if p == "win32":
            _win_delete(save_dir, account)
        elif p == "darwin":
            _mac_delete(account, run)
    except (OSError, subprocess.SubprocessError):
        pass


class SecretStore:
    """net.auth.Auth 의 store 모양 (load / save / delete)"""

    def __init__(self, save_dir=None, account=ACCOUNT, platform=None, run=subprocess.run):
        self.save_dir = save_dir
        self.account = account
        self.platform = platform
        self.run = run

    def load(self):
        return load(self.save_dir, self.account, self.platform, self.run)

    def save(self, secret):
        return save(secret, self.save_dir, self.account, self.platform, self.run)

    def delete(self):
        delete(self.save_dir, self.account, self.platform, self.run)
