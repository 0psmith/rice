"""쌀먹 Qt - macOS 에서 한 번만 실행되게 합니다 (Windows 는 platform/single_instance.py 의 이름 있는 뮤텍스).
- 잠금: 저장 폴더의 LOCK_NAME 을 QLockFile 로 잡습니다. 잡은 프로그램이 갑자기 꺼져도 다음 실행이 그 pid 가 없는 것을 보고 가져옵니다.
  오래 켜 둔 프로그램의 잠금을 남이 '오래됐다'며 빼앗지 않도록 setStaleLockTime(0) 으로 시간 기준은 끕니다.
- 이미 켜진 창 부르기: 먼저 켜진 프로그램이 QLocalServer(SERVER_NAME)를 열어 두고, 두 번째 프로그램이 접속하면 창을 앞으로 가져옵니다.
QtCore / QtNetwork 만 쓰므로 Windows 에서도 테스트할 수 있습니다 (앱은 macOS 에서만 이 모듈을 씀)."""
import os
import sys

LOCK_NAME = "ssalmeok.lock"
SERVER_NAME = "ssalmeok-activate"
CONNECT_MS = 1000

_held = {}                  # 잡고 있는 잠금 {경로: QLockFile} (프로세스가 끝날 때까지 쥐고 있음)
_servers = []               # 열어 둔 QLocalServer (사라지지 않게)


def lock_path(save_dir=None):
    if save_dir is None:
        from ssalmeok.storage.save import SAVE_DIR
        save_dir = SAVE_DIR
    return os.path.join(save_dir, LOCK_NAME)


def acquire(wait=0.0, save_dir=None):
    """이 프로그램이 첫 번째인지 봅니다. 첫 번째면 True. wait 초 동안은 앞 프로그램이 끝나기를 기다립니다.
    잠금 파일을 만들 수 없으면(폴더 권한 등) 실행을 막지 않고 True (기록만)."""
    from PySide6.QtCore import QLockFile
    path = lock_path(save_dir)
    if path in _held:                       # 같은 프로세스에서 두 번째 (Windows 와 같이 '이미 누가 가짐')
        return False
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
    except OSError as e:
        print(f"[한 번만 실행] 잠금 폴더를 만들지 못함: {e!r}", file=sys.stderr)
        return True
    lock = QLockFile(path)
    lock.setStaleLockTime(0)
    if lock.tryLock(max(0, int(wait * 1000))):
        _held[path] = lock
        return True
    if lock.error() == QLockFile.LockFailedError:
        return False
    print(f"[한 번만 실행] 잠금 파일을 쓰지 못함 (오류 {lock.error()})", file=sys.stderr)
    return True


def release(save_dir=None):
    """잡고 있던 잠금을 놓습니다 (테스트용. 보통은 프로세스가 끝날 때 풀림)."""
    lock = _held.pop(lock_path(save_dir), None)
    if lock is not None:
        lock.unlock()


def listen(on_activate, name=SERVER_NAME):
    """두 번째 프로그램이 부르면 on_activate() 를 부르는 서버를 엽니다 (QApplication 을 만든 뒤에). 열었으면 서버, 못 열면 None."""
    from PySide6.QtNetwork import QLocalServer
    QLocalServer.removeServer(name)         # 갑자기 꺼진 지난 실행이 남긴 소켓 (잠금을 가졌으니 지금 쓰는 쪽은 없음)
    server = QLocalServer()
    if not server.listen(name):
        print(f"[한 번만 실행] 부르기 서버를 열지 못함: {server.errorString()}", file=sys.stderr)
        return None

    def accept():
        while server.hasPendingConnections():
            sock = server.nextPendingConnection()
            sock.disconnected.connect(sock.deleteLater)
            sock.disconnectFromServer()
            try:
                on_activate()
            except Exception as e:
                print(f"[한 번만 실행] 창을 앞으로 가져오지 못함: {e!r}", file=sys.stderr)

    server.newConnection.connect(accept)
    _servers.append(server)
    return server


def close_servers():
    """열어 둔 서버를 닫습니다 (테스트용)."""
    while _servers:
        _servers.pop().close()


def activate_existing(name=SERVER_NAME):
    """이미 켜진 쌀먹에게 창을 앞으로 가져오라고 알립니다. 알렸으면 True."""
    try:
        from PySide6.QtCore import QCoreApplication
        from PySide6.QtNetwork import QLocalSocket
        if QCoreApplication.instance() is None:     # 소켓은 Qt 앱 객체가 있어야 안전하게 씀 (이 프로그램은 곧 끝남)
            activate_existing._app = QCoreApplication([])
        sock = QLocalSocket()
        sock.connectToServer(name)
        if not sock.waitForConnected(CONNECT_MS):
            return False
        sock.write(b"show\n")
        sock.waitForBytesWritten(CONNECT_MS)
        sock.disconnectFromServer()
        return True
    except Exception:
        return False


def bring_to_front(window):
    """창을 보이고(최소화돼 있으면 되돌림) 앞으로 가져옵니다."""
    if window.isMinimized():
        window.showNormal()
    else:
        window.show()
    window.raise_()
    window.activateWindow()
