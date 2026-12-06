"""쌀먹 - 자동 업데이트 (화면과 무관). GitHub 릴리스에서 새 버전을 찾고, 받고, exe를 바꾸고, 다시 켭니다.
설계와 이유는 docs/adr/0001-자동-업데이트.md (업데이트), docs/adr/0002-인스톨러.md (설치판) 에 있습니다.

판(edition)마다 받는 파일과 바꾸는 방법이 다릅니다 (edition()):
- 포터블(exe 하나): fetch_releases -> pick_update -> download(sha256 확인) -> install(이름 바꾸기) -> restart(--after-update <pid>)
  새로 켜진 exe는 wait_for_exit 로 이전 프로그램이 끝나기를 기다리고, cleanup_old 로 지난 exe를 지웁니다.
- 설치판(인스톨러로 설치, exe 옆에 INSTALLED_MARKER): pick_update 가 설치 파일 자산을 고름 -> download(임시 폴더, sha256 확인)
  -> run_setup(/VERYSILENT ... /oldpid=<pid>) 로 띄우고 이 프로그램은 끝남. 설치 파일이 이 프로그램이 끝나기를 기다려 설치하고
  --after-update <pid> 로 다시 켭니다 (installer/ssalmeok.iss).
- Mac 앱(<이름>.app, edition() == MAC): pick_update 가 zip 자산을 고름 -> download(임시 폴더, sha256 확인)
  -> install_mac(.app 옆 임시 폴더에 ditto 로 풀고, 지금 .app 을 <이름>.app.old 로 비킨 뒤 새 .app 을 그 자리로. 실패하면 되돌림)
  -> restart(open -n <앱> --args --after-update <pid>). 새 앱은 wait_for_exit(os.kill 로 확인)로 기다리고 cleanup_old 로 .app.old 를 지웁니다.
  설계는 docs/adr/0003-macOS.md 에 있습니다."""
import hashlib
import http.client
import json
import os
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

from ssalmeok.net import tls
from ssalmeok.update.version import VERSION, is_newer, parse_version
from ssalmeok.view.scale import strip_env as strip_scale_env

REPO = "0psmith/rice"
API_URL = f"https://api.github.com/repos/{REPO}/releases?per_page=30"
RELEASES_PAGE = f"https://github.com/{REPO}/releases"
ASSET_NAME = "ssalmeok_qt.exe"          # 포터블 릴리스 자산 이름 (한글 이름은 GitHub이 바꿔 버릴 수 있어 ASCII로). 예전 포터블이 이 이름을 찾으므로 바꾸지 않음
SHA_NAME = ASSET_NAME + ".sha256"
SETUP_ASSET_NAME = "ssalmeok_setup.exe"  # 설치판 릴리스 자산 이름 (Inno Setup 설치 파일)
SETUP_SHA_NAME = SETUP_ASSET_NAME + ".sha256"
MAC_ASSET_NAME = "ssalmeok_mac.zip"     # Mac 앱 릴리스 자산 이름 (.app 을 ditto 로 묶은 zip, build.yml 의 MAC_ASSET)
MAC_SHA_NAME = MAC_ASSET_NAME + ".sha256"
INSTALLED_MARKER = "installed.txt"      # 인스톨러가 exe 옆에 두는 설치판 표시 (installer/installed.txt, 제거할 때 같이 지워짐)
PORTABLE, INSTALLED, SOURCE, MAC = "portable", "installed", "source", "mac"
SETUP_ARGS = ("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART")     # 앱이 띄우는 조용한 설치 (설치 파일이 끝나면 앱을 다시 켬)
SETUP_PID_ARG = "/oldpid="              # 설치 파일이 기다릴 이 프로그램의 pid. 설치 뒤 --after-update <pid> 로 넘김
UPDATE_DIR_NAME = "ssalmeok_update"     # 설치 파일을 받아 둘 임시 폴더 (%TEMP% 아래)
USER_AGENT = "ssalmeok-updater"
AFTER_UPDATE_ARG = "--after-update"
RESTART_ARG = "--restart"               # 설정에서 [지금 다시 켜기]로 다시 켰을 때 이전 pid (업데이트가 아니라 공지는 열지 않음)
NEW_SUFFIX = ".new"                     # 받는 중 / 받은 새 exe
OLD_SUFFIX = ".old"                     # 바꾸기 전 exe (새로 켜진 프로그램이 지움). Mac 은 <이름>.app.old 폴더
MAC_STAGE_NAME = ".ssalmeok_update"     # Mac: 받은 zip 을 푸는 임시 폴더 (.app 옆, 같은 디스크라야 이름 바꾸기로 옮길 수 있음)
MAC_OPEN = "/usr/bin/open"
MAC_DITTO = "/usr/bin/ditto"
WAIT_STEP = 0.1                         # Mac: 이전 프로그램이 끝났는지 확인하는 간격(초)
# 시간 제한 (연결과 읽기에 각각 걸림. 확인·받기는 모두 스레드에서 함). 인터넷이 없는 망에서는 확인이 이 안에 조용히 실패함
CHECK_TIMEOUT = 5                       # 새 버전 확인(GitHub API, 응답이 작음)을 기다리는 시간(초)
DOWNLOAD_TIMEOUT = 30                   # 받기에서 한 번 읽기를 기다리는 시간(초). 느린 망에서도 받다가 끊기지 않게 넉넉히
OFFLINE_TEXT = "인터넷에 연결되지 않아 확인하지 못했어요."


class UpdateError(Exception):
    """사용자에게 그대로 보여 줄 수 있는 한국어 오류. detail: 로그에만 남길 진짜 까닭 (예: 'SSLCertVerificationError: ...', 없으면 '')"""

    def __init__(self, message, detail=""):
        super().__init__(message)
        self.detail = detail


def describe(e):
    """오류를 로그 한 줄로: '클래스 이름: 내용'. URLError 는 안에 든 진짜 까닭(인증서·연결 거부 등)을 보여 줍니다 (길이 제한, 줄바꿈 없음)"""
    inner = e.reason if isinstance(e, urllib.error.URLError) and isinstance(e.reason, BaseException) else e
    text = f"{inner.__class__.__name__}: {inner}" if str(inner) else inner.__class__.__name__
    return " ".join(text.split())[:300]


def _net_reason(e, what):
    """네트워크 실패를 화면에 보여 줄 짧은 한국어로 (네트워크 실패가 아니면 None). what: '확인하지' / '받지'
    - 서버가 거절함(HTTP 오류, 프록시 차단 포함): 응답 번호와 함께
    - 연결 실패(주소 못 찾음, 연결 거부·끊김, 시간 초과, 인증서): 인터넷 연결 안 됨
    파일 쓰기 실패(권한, 디스크 가득) 같은 다른 OSError 는 None 이라 부르는 쪽이 따로 알림."""
    if isinstance(e, urllib.error.HTTPError):
        return f"업데이트를 {what} 못했어요 (서버 응답 {e.code}). 회사·학교 네트워크라면 막혀 있을 수 있어요."
    if isinstance(e, (urllib.error.URLError, http.client.HTTPException, TimeoutError, ConnectionError,
                      socket.gaierror, ssl.SSLError)):
        return f"인터넷에 연결되지 않아 {what} 못했어요."
    return None


def can_self_update():
    """exe(PyInstaller)로 실행 중일 때만 업데이트할 수 있습니다 (포터블·설치판 모두). py로 실행 중이면 확인과 노트 보기만."""
    return bool(getattr(sys, "frozen", False))


def edition(exe_path=None, frozen=None, platform=None):
    """지금 실행 중인 판: SOURCE(py), MAC(macOS 의 .app), INSTALLED(exe 옆에 INSTALLED_MARKER 가 있음), PORTABLE(그 밖의 exe).
    설치판 표시는 인스톨러만 놓는 파일 하나로 정합니다 (폴더 위치로 추측하지 않음, docs/adr/0002-인스톨러.md).
    platform 은 테스트용 (생략하면 sys.platform)."""
    if frozen is None:
        frozen = can_self_update()
    if not frozen:
        return SOURCE
    if (sys.platform if platform is None else platform) == "darwin":
        return MAC
    exe_path = exe_path or sys.executable
    if os.path.isfile(os.path.join(os.path.dirname(os.path.abspath(exe_path)), INSTALLED_MARKER)):
        return INSTALLED
    return PORTABLE


def asset_names(ed):
    """그 판이 받을 (파일 자산 이름, sha256 자산 이름). 소스 실행은 확인·노트만 하므로 포터블 자산을 기준으로 봄"""
    if ed == INSTALLED:
        return SETUP_ASSET_NAME, SETUP_SHA_NAME
    if ed == MAC:
        return MAC_ASSET_NAME, MAC_SHA_NAME
    return ASSET_NAME, SHA_NAME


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
    return urllib.request.urlopen(req, timeout=timeout, context=tls.context())


def fetch_releases(timeout=CHECK_TIMEOUT):
    """릴리스 목록 (GitHub API 그대로). 실패하면 UpdateError (인터넷이 없으면 OFFLINE_TEXT)"""
    try:
        with _open(api_url(), timeout) as r:
            raw = r.read()
    except Exception as e:
        raise UpdateError(_net_reason(e, "확인하지") or f"업데이트 정보를 받지 못했어요 ({e.__class__.__name__})", describe(e)) from e
    try:
        data = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as e:   # 프록시·로그인 페이지(HTML)가 대신 답함
        raise UpdateError("업데이트 정보 대신 다른 페이지가 왔어요. 인터넷이 막힌 네트워크일 수 있어요.") from e
    if not isinstance(data, list):
        raise UpdateError("업데이트 정보 모양이 이상해요")
    return data


def _asset(rel, name):
    for a in rel.get("assets") or []:
        if a.get("name") == name and a.get("browser_download_url"):
            return a
    return None


def pick_update(releases, current=VERSION, ed=None):
    """지금 버전보다 새 릴리스 중, 이 판(ed, 생략하면 edition())이 받을 파일이 붙은 가장 새것을 고릅니다. 없으면 None.
    돌려주는 값: {"version", "tag", "url", "size", "sha_url", "page", "edition",
                 "notes": [(버전, 본문)] (새 버전부터, 건너뛴 버전 포함)}"""
    ed = ed or edition()
    name, sha_name = asset_names(ed)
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
        exe, sha = _asset(rel, name), _asset(rel, sha_name)
        if exe and sha:
            notes = [(v, (r.get("body") or "").strip()) for vt, v, r in newer if vt <= parse_version(ver)]
            return {"version": ver, "tag": rel.get("tag_name"), "url": exe["browser_download_url"],
                    "size": int(exe.get("size") or 0), "sha_url": sha["browser_download_url"],
                    "page": rel.get("html_url") or RELEASES_PAGE, "edition": ed, "notes": notes}
    return None


def check(current=VERSION, timeout=CHECK_TIMEOUT):
    """새 버전 정보 또는 None (이 판이 받을 파일이 있는 릴리스만). 실패하면 UpdateError"""
    return pick_update(fetch_releases(timeout), current)


def download_path(info, exe_path=None):
    """받은 파일을 둘 곳. 포터블은 exe 옆 <exe>.new (이름 바꾸기로 교체), 설치판은 %TEMP%\\ssalmeok_update\\ssalmeok_setup.exe
    (설치 폴더는 설치 파일이 바꾸므로 그 안에 두지 않음), Mac 은 임시 폴더의 ssalmeok_update/ssalmeok_mac.zip
    (install_mac 이 .app 옆에 풀어서 옮김). 폴더가 없으면 만듭니다."""
    exe_path = exe_path or sys.executable
    ed = info.get("edition")
    if ed in (INSTALLED, MAC):
        d = os.path.join(tempfile.gettempdir(), UPDATE_DIR_NAME)
        os.makedirs(d, exist_ok=True)
        return os.path.join(d, SETUP_ASSET_NAME if ed == INSTALLED else MAC_ASSET_NAME)
    return exe_path + NEW_SUFFIX


# ---------- 받기 ----------

def _read_sha(url, timeout):
    try:
        with _open(url, timeout) as r:
            text = r.read().decode("utf-8", errors="replace")
    except Exception as e:
        raise UpdateError(_net_reason(e, "받지") or f"확인용 값(sha256)을 받지 못했어요 ({e.__class__.__name__})", describe(e)) from e
    word = text.strip().split()[0].lower() if text.strip() else ""
    if len(word) != 64 or any(c not in "0123456789abcdef" for c in word):
        raise UpdateError("확인용 값(sha256) 모양이 이상해요")
    return word


def download(info, dest, progress=None, cancelled=None, timeout=DOWNLOAD_TIMEOUT):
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
        raise UpdateError(_net_reason(e, "받지") or f"새 파일을 받지 못했어요 ({e.__class__.__name__})", describe(e)) from e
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
    strip_scale_env(env)                             # 쌀먹이 넣은 화면 크기는 빼서 새 프로그램이 설정을 다시 읽게 (view/scale.py)
    return env


def restart(exe_path):
    """새 exe를 띄웁니다. 새 프로그램은 이 프로세스가 끝나기를 기다렸다가 저장 파일을 읽습니다 (호출한 쪽은 바로 끝나야 함).
    macOS 에서 .app 안의 실행 파일이면 open 으로 그 .app 을 새로 띄웁니다 (mac_restart_command)."""
    if sys.platform == "darwin":
        app = app_bundle(exe_path)
        if app:
            subprocess.Popen(mac_restart_command(app), env=clean_env(), close_fds=True)
            return
    flags = 0
    if os.name == "nt":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    subprocess.Popen([exe_path, AFTER_UPDATE_ARG, str(os.getpid())], env=clean_env(),
                     cwd=os.path.dirname(exe_path) or None, close_fds=True, creationflags=flags)


def relaunch_command(pid=None, argv=None, executable=None, frozen=None, platform=None):
    """설정에서 다시 켤 때의 명령줄 (업데이트 없이 같은 프로그램을 RESTART_ARG <pid> 로).
    - Mac .app: open -n <앱> --args --restart <pid>
    - exe: <exe> --restart <pid>
    - 소스 실행: <python> -m ssalmeok <받은 인자(--no-debug 등)> --restart <pid>
    지난번 --after-update / --restart 인자는 빼고 넘깁니다. 인자는 테스트용 (생략하면 지금 프로그램 값)."""
    pid = os.getpid() if pid is None else int(pid)
    argv = sys.argv if argv is None else argv
    executable = executable or sys.executable
    frozen = can_self_update() if frozen is None else frozen
    platform = sys.platform if platform is None else platform
    args, skip = [], False
    for a in argv[1:]:
        if skip:
            skip = False
            continue
        if a in (AFTER_UPDATE_ARG, RESTART_ARG):
            skip = True
            continue
        args.append(a)
    tail = [RESTART_ARG, str(pid)]
    if frozen and platform == "darwin":
        app = app_bundle(executable)
        if app:
            return [MAC_OPEN, "-n", app, "--args", *tail]
    if frozen:
        return [executable, *args, *tail]
    return [executable, "-m", "ssalmeok", *args, *tail]


def relaunch_cwd(cmd):
    """relaunch_command 로 만든 명령을 띄울 작업 폴더 (exe 는 exe 옆, 소스 실행은 지금 폴더, Mac open 은 지정 안 함)"""
    return None if cmd[0] == MAC_OPEN else (os.path.dirname(cmd[0]) if can_self_update() else os.getcwd())


def relaunch():
    """설정의 [지금 다시 켜기]: 같은 프로그램을 새로 띄웁니다. 새 프로그램은 이 프로세스가 끝나기를 기다렸다가 켜집니다
    (호출한 쪽은 저장하고 바로 끝나야 함). 환경 변수는 clean_env 로 (쌀먹이 넣은 화면 크기도 빼서 새 설정을 읽게). 실패하면 OSError.
    관리자 권한으로 켜는 [관리자 권한으로 다시 켜기]는 같은 명령줄(relaunch_command)을 platform/elevation.py 가 runas 로 띄웁니다."""
    cmd = relaunch_command()
    flags = 0
    if os.name == "nt":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    subprocess.Popen(cmd, env=clean_env(), cwd=relaunch_cwd(cmd) or None, close_fds=True, creationflags=flags)


def setup_command(setup_path, pid=None):
    """설치판 업데이트: 받은 설치 파일을 조용히 돌리는 명령줄. 설치 파일은 pid 가 끝나기를 기다렸다가 설치하고
    끝나면 앱을 --after-update <pid> 로 다시 켭니다 (installer/ssalmeok.iss 의 oldpid)."""
    pid = os.getpid() if pid is None else int(pid)
    return [setup_path, *SETUP_ARGS, f"{SETUP_PID_ARG}{pid}"]


def run_setup(setup_path, pid=None):
    """설치 파일을 이 프로그램과 떨어진 프로세스로 띄웁니다 (호출한 쪽은 저장하고 바로 끝나야 함). 실패하면 UpdateError.
    환경 변수는 restart 와 같이 정리해서 넘깁니다 (설치 파일이 다시 켜는 앱이 PyInstaller 값을 물려받지 않게)."""
    flags = 0
    if os.name == "nt":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    try:
        subprocess.Popen(setup_command(setup_path, pid), env=clean_env(), cwd=os.path.dirname(setup_path) or None,
                         close_fds=True, creationflags=flags)
    except OSError as e:
        raise UpdateError(f"설치 파일을 실행하지 못했어요 ({e.strerror or e.__class__.__name__})") from e


def cleanup_setup():
    """지난 설치판 업데이트에서 받아 둔 설치 파일(Mac 은 받은 zip)을 지웁니다 (아직 실행 중이면 다음에)."""
    d = os.path.join(tempfile.gettempdir(), UPDATE_DIR_NAME)
    _remove(os.path.join(d, SETUP_ASSET_NAME))
    _remove(os.path.join(d, MAC_ASSET_NAME))
    try:
        os.rmdir(d)
    except OSError:
        pass


def after_update_pid(argv, arg=AFTER_UPDATE_ARG):
    """명령줄에서 --after-update <pid> (arg=RESTART_ARG 면 --restart <pid>) 를 찾습니다. 없으면 None"""
    try:
        i = argv.index(arg)
        return int(argv[i + 1])
    except (ValueError, IndexError):
        return None


def restart_pid(argv):
    """설정에서 다시 켜졌으면 이전 프로그램 pid (--restart <pid>), 아니면 None"""
    return after_update_pid(argv, RESTART_ARG)


def pid_alive(pid):
    """macOS: 그 pid 의 프로세스가 아직 있는지 (신호 0 은 확인만 하고 아무것도 보내지 않음).
    Windows 에서는 부르지 않습니다 (Windows 의 os.kill 은 신호 0 이어도 프로세스를 끝내 버림)."""
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return False
    except PermissionError:                         # 있지만 다른 사용자의 프로세스
        return True
    except OSError:
        return False
    return True


def wait_posix(pid, timeout_ms=20000, alive=pid_alive, sleep=time.sleep, clock=time.monotonic):
    """macOS: 그 프로세스가 끝나거나 timeout_ms 가 지날 때까지 WAIT_STEP 마다 확인합니다. 끝났으면 True."""
    end = clock() + timeout_ms / 1000
    while alive(pid):
        if clock() >= end:
            return False
        sleep(WAIT_STEP)
    return True


def wait_for_exit(pid, timeout_ms=20000):
    """그 프로세스가 끝날 때까지 기다립니다 (Windows: 프로세스 핸들, macOS: os.kill 로 확인). 이미 끝났거나 못 찾으면 바로 돌아옴"""
    if pid and sys.platform == "darwin":
        wait_posix(pid, timeout_ms)
        return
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
    켜진 뒤 받기를 시작했을 수 있는 때에는 new=False 로 .old 만 지웁니다.
    macOS 의 .app 이면 <이름>.app.old 폴더와 (new 면) 풀다 만 임시 폴더를 지웁니다."""
    if sys.platform == "darwin":
        app = app_bundle(exe_path)
        if app:
            _rmtree(app + OLD_SUFFIX)
            if new:
                _rmtree(os.path.join(os.path.dirname(app), MAC_STAGE_NAME))
            return
    for suffix in (OLD_SUFFIX, NEW_SUFFIX) if new else (OLD_SUFFIX,):
        _remove(exe_path + suffix)


# ---------- macOS (.app) ----------

def app_bundle(exe_path):
    """실행 파일이 <이름>.app/Contents/MacOS/ 안에 있으면 그 .app 폴더 경로, 아니면 None (py 실행 등)."""
    if not exe_path:
        return None
    macos = os.path.dirname(os.path.abspath(exe_path))
    contents = os.path.dirname(macos)
    app = os.path.dirname(contents)
    if (os.path.basename(macos) == "MacOS" and os.path.basename(contents) == "Contents"
            and app.lower().endswith(".app")):
        return app
    return None


def mac_restart_command(app_path, pid=None):
    """Mac: 새 .app 을 띄우는 명령줄. -n 이 없으면 아직 끝나지 않은 이 프로그램이 앞으로 나오기만 하고 새로 켜지지 않습니다."""
    pid = os.getpid() if pid is None else int(pid)
    return [MAC_OPEN, "-n", app_path, "--args", AFTER_UPDATE_ARG, str(pid)]


def _rmtree(path):
    try:
        shutil.rmtree(path)
    except FileNotFoundError:
        pass
    except OSError as e:
        print(f"[업데이트] 지우지 못함 {path}: {e!r}", file=sys.stderr)


def ditto_extract(zip_path, dest):
    """macOS 의 ditto 로 zip 을 dest 에 풉니다 (zipfile 과 달리 .app 안의 링크·실행 권한·서명을 그대로 살림)."""
    r = subprocess.run([MAC_DITTO, "-x", "-k", zip_path, dest], capture_output=True, text=True)
    if r.returncode != 0:
        raise UpdateError(f"받은 파일을 풀지 못했어요 ({(r.stderr or '').strip()[:120] or r.returncode})")


def find_app(folder):
    """풀린 폴더 바로 아래의 .app 하나. 없거나 둘 이상이면 UpdateError."""
    apps = [n for n in sorted(os.listdir(folder))
            if n.lower().endswith(".app") and os.path.isdir(os.path.join(folder, n))]
    if len(apps) != 1:
        raise UpdateError("받은 파일 안에 앱이 없어요" if not apps else "받은 파일 안에 앱이 여러 개예요")
    return os.path.join(folder, apps[0])


def swap_app(new_app, app_path):
    """실행 중인 .app 을 <이름>.app.old 로 비키고 new_app 을 그 자리로 옮깁니다 (macOS 는 실행 중인 앱도 이름을 바꿀 수 있음).
    중간에 실패하면 원래대로 되돌리고 UpdateError."""
    old = app_path + OLD_SUFFIX
    _rmtree(old)                                     # 지난번에 남은 것
    try:
        os.rename(app_path, old)
    except OSError as e:
        raise UpdateError(f"지금 앱을 비키지 못했어요. 앱이 있는 폴더에 쓸 수 있는지 확인해 주세요 ({e.strerror})") from e
    try:
        os.rename(new_app, app_path)
    except OSError as e:
        try:
            os.rename(old, app_path)                 # 되돌림
        except OSError:
            pass
        raise UpdateError(f"새 앱으로 바꾸지 못했어요 ({e.strerror})") from e


def install_mac(zip_path, app_path, extract=ditto_extract):
    """Mac: 받은 zip(sha256 확인을 마친 것)을 .app 옆 임시 폴더(MAC_STAGE_NAME)에 풀고, 지금 .app 과 바꿉니다.
    끝나면(성공이든 실패든) 임시 폴더와 zip 을 지웁니다. 실패하면 지금 앱은 그대로이고 UpdateError.
    extract(zip, 폴더) 는 테스트용 (생략하면 ditto)."""
    try:
        if not app_path or not os.path.isdir(app_path):
            raise UpdateError("지금 앱(.app) 위치를 찾지 못했어요")
        if "/AppTranslocation/" in app_path:
            raise UpdateError("앱을 '응용 프로그램' 폴더로 옮긴 뒤 다시 켜 주세요 (다운로드 폴더에서 바로 켜면 바꿀 수 없어요)")
        stage = os.path.join(os.path.dirname(app_path), MAC_STAGE_NAME)
        _rmtree(stage)
        try:
            os.makedirs(stage)
        except OSError as e:
            raise UpdateError(f"앱이 있는 폴더에 쓰지 못했어요 ({e.strerror})") from e
        try:
            extract(zip_path, stage)
            swap_app(find_app(stage), app_path)
        finally:
            _rmtree(stage)
    finally:
        _remove(zip_path)
