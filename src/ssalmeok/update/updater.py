"""쌀먹 - 자동 업데이트 (화면과 무관). GitHub 릴리스에서 새 버전을 찾고, 받고, exe를 바꾸고, 다시 켭니다.
설계와 이유는 docs/adr/0001-자동-업데이트.md 에 있습니다.

흐름: fetch_releases -> pick_update -> download(sha256 확인) -> install(이름 바꾸기) -> restart(--after-update <pid>)
새로 켜진 exe는 wait_for_exit 로 이전 프로그램이 끝나기를 기다리고, cleanup_old 로 지난 exe를 지웁니다."""
import hashlib
import json
import os
import subprocess
import sys
import urllib.request

from ssalmeok.update.version import VERSION, is_newer, parse_version

REPO = "0psmith/rice"
API_URL = f"https://api.github.com/repos/{REPO}/releases?per_page=30"
RELEASES_PAGE = f"https://github.com/{REPO}/releases"
ASSET_NAME = "ssalmeok_qt.exe"          # 릴리스 자산 이름 (한글 이름은 GitHub이 바꿔 버릴 수 있어 ASCII로)
SHA_NAME = ASSET_NAME + ".sha256"
USER_AGENT = "ssalmeok-updater"
AFTER_UPDATE_ARG = "--after-update"
NEW_SUFFIX = ".new"                     # 받는 중 / 받은 새 exe
OLD_SUFFIX = ".old"                     # 바꾸기 전 exe (새로 켜진 프로그램이 지움)


class UpdateError(Exception):
    """사용자에게 그대로 보여 줄 수 있는 한국어 오류"""


def can_self_update():
    """exe(PyInstaller)로 실행 중일 때만 파일을 바꿀 수 있습니다. py로 실행 중이면 확인과 노트 보기만."""
    return bool(getattr(sys, "frozen", False))


def api_url():
    """조회 주소. 테스트할 때는 환경 변수 SSALMEOK_UPDATE_API 로 바꿀 수 있습니다.
    소스(py)로 실행 중이거나 SSALMEOK_UPDATE_TEST=1 을 함께 준 때만 따르고, 그 밖의 exe 는 환경 변수가 있어도 무시합니다
    (남은 환경 변수 하나로 사용자의 exe 가 엉뚱한 주소를 보게 되지 않도록)."""
    override = os.environ.get("SSALMEOK_UPDATE_API")
    if override and (not can_self_update() or os.environ.get("SSALMEOK_UPDATE_TEST") == "1"):
        return override
    return API_URL


# ---------- 확인 ----------

def _open(url, timeout):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"})
    return urllib.request.urlopen(req, timeout=timeout)


def fetch_releases(timeout=10):
    """릴리스 목록 (GitHub API 그대로). 실패하면 UpdateError"""
    try:
        with _open(api_url(), timeout) as r:
            data = json.loads(r.read().decode("utf-8"))
    except Exception as e:
        raise UpdateError(f"업데이트 정보를 받지 못했어요 ({e.__class__.__name__})") from e
    if not isinstance(data, list):
        raise UpdateError("업데이트 정보 모양이 이상해요")
    return data


def _asset(rel, name):
    for a in rel.get("assets") or []:
        if a.get("name") == name and a.get("browser_download_url"):
            return a
    return None


def pick_update(releases, current=VERSION):
    """지금 버전보다 새 릴리스 중 가장 새것을 고릅니다. 없으면 None.
    돌려주는 값: {"version", "tag", "url", "size", "sha_url", "page", "notes": [(버전, 본문)] (새 버전부터, 건너뛴 버전 포함)}"""
    newer = []
    for rel in releases:
        if not isinstance(rel, dict) or rel.get("draft") or rel.get("prerelease"):
            continue
        tag = str(rel.get("tag_name", ""))
        ver = parse_version(tag)
        if ver is None or not is_newer(tag, current):
            continue
        newer.append((ver, tag.lstrip("vV"), rel))
    newer.sort(key=lambda t: t[0], reverse=True)
    for _, ver, rel in newer:                       # 파일이 붙은 가장 새 릴리스
        exe, sha = _asset(rel, ASSET_NAME), _asset(rel, SHA_NAME)
        if exe and sha:
            notes = [(v, (r.get("body") or "").strip()) for vt, v, r in newer if vt <= parse_version(ver)]
            return {"version": ver, "tag": rel.get("tag_name"), "url": exe["browser_download_url"],
                    "size": int(exe.get("size") or 0), "sha_url": sha["browser_download_url"],
                    "page": rel.get("html_url") or RELEASES_PAGE, "notes": notes}
    return None


def check(current=VERSION, timeout=10):
    """새 버전 정보 또는 None. 실패하면 UpdateError"""
    return pick_update(fetch_releases(timeout), current)


# ---------- 받기 ----------

def _read_sha(url, timeout):
    try:
        with _open(url, timeout) as r:
            text = r.read().decode("utf-8", errors="replace")
    except Exception as e:
        raise UpdateError(f"확인용 값(sha256)을 받지 못했어요 ({e.__class__.__name__})") from e
    word = text.strip().split()[0].lower() if text.strip() else ""
    if len(word) != 64 or any(c not in "0123456789abcdef" for c in word):
        raise UpdateError("확인용 값(sha256) 모양이 이상해요")
    return word


def download(info, dest, progress=None, cancelled=None, timeout=30):
    """새 exe를 dest 로 받고 sha256을 확인합니다. progress(받은 바이트, 전체 바이트), cancelled() -> True면 멈춤.
    실패하거나 멈추면 받던 파일을 지우고 UpdateError"""
    want = _read_sha(info["sha_url"], timeout)
    h = hashlib.sha256()
    got = 0
    try:
        with _open(info["url"], timeout) as r, open(dest, "wb") as f:
            total = int(r.headers.get("Content-Length") or info.get("size") or 0)
            while True:
                if cancelled and cancelled():
                    raise UpdateError("받기를 멈췄어요")
                chunk = r.read(64 * 1024)
                if not chunk:
                    break
                f.write(chunk)
                h.update(chunk)
                got += len(chunk)
                if progress:
                    progress(got, total)
        if total and got != total:
            raise UpdateError("파일을 끝까지 받지 못했어요")
        if h.hexdigest() != want:
            raise UpdateError("받은 파일이 올라온 파일과 달라요 (sha256 불일치)")
    except UpdateError:
        _remove(dest)
        raise
    except Exception as e:
        _remove(dest)
        raise UpdateError(f"새 파일을 받지 못했어요 ({e.__class__.__name__})") from e
    return dest


def _remove(path):
    try:
        os.remove(path)
    except OSError:
        pass


remove_file = _remove                                # 화면 쪽에서도 쓰는 이름 (받아 둔 파일을 쓰지 않기로 했을 때)


# ---------- 바꾸기 / 다시 켜기 ----------

def install(new_path, exe_path):
    """실행 중인 exe를 <exe>.old 로 비키고 새 파일을 그 자리로 옮깁니다 (Windows는 실행 중인 exe를 덮어쓸 수 없지만 이름은 바꿀 수 있음).
    중간에 실패하면 원래대로 되돌리고 UpdateError"""
    old = exe_path + OLD_SUFFIX
    _remove(old)                                     # 지난번에 남은 것 (못 지우면 아래 rename 이 알려 줌)
    try:
        os.replace(exe_path, old)
    except OSError as e:
        raise UpdateError(f"지금 파일을 비키지 못했어요. 쓰기 권한이 있는 폴더인지 확인해 주세요 ({e.strerror})") from e
    try:
        os.replace(new_path, exe_path)
    except OSError as e:
        try:
            os.replace(old, exe_path)                # 되돌림
        except OSError:
            pass
        raise UpdateError(f"새 파일로 바꾸지 못했어요 ({e.strerror})") from e


def clean_env(env=None):
    """새로 켤 프로그램에 넘길 환경 변수. PyInstaller가 지금 프로그램용으로 넣은 값을 빼고,
    새 프로그램이 스스로 다시 풀리게 PYINSTALLER_RESET_ENVIRONMENT=1 을 넣습니다 (onefile 재시작 규칙)."""
    env = dict(os.environ if env is None else env)
    mei = getattr(sys, "_MEIPASS", None)
    for k in list(env):
        if k.startswith("_PYI") or k.startswith("_MEIPASS") or k in ("QT_PLUGIN_PATH", "QML2_IMPORT_PATH"):
            env.pop(k)
    if mei and "PATH" in env:
        env["PATH"] = os.pathsep.join(p for p in env["PATH"].split(os.pathsep)
                                      if p and not os.path.normcase(p).startswith(os.path.normcase(mei)))
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    return env


def restart(exe_path):
    """새 exe를 띄웁니다. 새 프로그램은 이 프로세스가 끝나기를 기다렸다가 저장 파일을 읽습니다 (호출한 쪽은 바로 끝나야 함)."""
    flags = 0
    if os.name == "nt":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    subprocess.Popen([exe_path, AFTER_UPDATE_ARG, str(os.getpid())], env=clean_env(),
                     cwd=os.path.dirname(exe_path) or None, close_fds=True, creationflags=flags)


def after_update_pid(argv):
    """명령줄에서 --after-update <pid> 를 찾습니다. 없으면 None"""
    try:
        i = argv.index(AFTER_UPDATE_ARG)
        return int(argv[i + 1])
    except (ValueError, IndexError):
        return None


def wait_for_exit(pid, timeout_ms=20000):
    """그 프로세스가 끝날 때까지 기다립니다 (Windows). 이미 끝났거나 못 찾으면 바로 돌아옴"""
    if os.name != "nt" or not pid:
        return
    import ctypes
    SYNCHRONIZE = 0x00100000
    k32 = ctypes.windll.kernel32
    h = k32.OpenProcess(SYNCHRONIZE, False, int(pid))
    if not h:
        return
    try:
        k32.WaitForSingleObject(h, int(timeout_ms))
    finally:
        k32.CloseHandle(h)


def cleanup_old(exe_path, new=True):
    """지난 업데이트에서 남은 <exe>.old 와 (new 면) 받다 만 <exe>.new 를 지웁니다 (아직 잠겨 있으면 다음에).
    켜진 뒤 받기를 시작했을 수 있는 때에는 new=False 로 .old 만 지웁니다."""
    for suffix in (OLD_SUFFIX, NEW_SUFFIX) if new else (OLD_SUFFIX,):
        _remove(exe_path + suffix)
