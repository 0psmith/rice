"""쌀먹 Qt - 오류 기록. exe(콘솔 숨김)에서는 오류 메시지가 사라지므로 파일에 남깁니다.
- qt_log.txt : 파이썬 오류(traceback)와 Qt 경고 (실행할 때마다 이어서 적고, 1MB를 넘으면 시작할 때 지움)
- crash.log  : 프로그램이 갑자기 꺼질 때(네이티브 오류) 파이썬 호출 위치
저장 폴더는 data.json 이 있는 %APPDATA%\\쌀먹 입니다."""
import faulthandler
import os
import sys
import threading
import time
import traceback

MAX_BYTES = 1_000_000
_keep = []          # 열어 둔 파일이 닫히지 않게 붙들어 둠 (faulthandler가 계속 씀)


def _stamp():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def setup(save_dir):
    """로그 파일을 열고 오류가 나면 거기에 적게 합니다. 로그 파일 경로를 돌려줍니다 (못 열면 None, 프로그램은 그대로 돌아감)."""
    try:
        os.makedirs(save_dir, exist_ok=True)
        path = os.path.join(save_dir, "qt_log.txt")
        try:
            if os.path.getsize(path) > MAX_BYTES:
                os.remove(path)
        except OSError:
            pass
        log = open(path, "a", encoding="utf-8", buffering=1)
        _keep.append(log)
        log.write(f"\n=== 시작 {_stamp()} ===\n")
        if sys.stderr is None:              # 콘솔을 숨긴 exe: 파이썬과 Qt의 출력이 갈 곳이 없으니 로그로
            sys.stderr = log
        if sys.stdout is None:
            sys.stdout = log
        original = sys.excepthook

        def hook(etype, value, tb):
            try:
                log.write(f"--- 오류 {_stamp()} ---\n" + "".join(traceback.format_exception(etype, value, tb)))
            except Exception:
                pass
            if sys.stderr is log:           # 원래 훅은 traceback 을 stderr 에 쓰는데, 그게 이 로그 파일이면 위에서 이미 적었음 (두 번 안 적음)
                return
            try:
                original(etype, value, tb)
            except Exception:
                pass

        sys.excepthook = hook

        def thread_hook(args):
            hook(args.exc_type, args.exc_value, args.exc_traceback)

        threading.excepthook = thread_hook
        cpath = os.path.join(save_dir, "crash.log")
        try:
            if os.path.getsize(cpath) > MAX_BYTES:
                os.remove(cpath)
        except OSError:
            pass
        crash = open(cpath, "a", encoding="utf-8", buffering=1)
        _keep.append(crash)
        crash.write(f"\n=== 시작 {_stamp()} ===\n")
        faulthandler.enable(file=crash, all_threads=True)
        return path
    except Exception:
        return None


def qt_message(mode, context, message):
    """Qt 경고·오류 메시지를 stderr(콘솔이거나 로그 파일)로 보냅니다."""
    try:
        print(message, file=sys.stderr)
    except Exception:
        pass
