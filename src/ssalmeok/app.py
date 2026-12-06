"""쌀먹 Qt 버전 - 시작 (main). 실행: 2_run.bat 또는 uv run python -m ssalmeok  (프로젝트 폴더에서) / exe: 1_build.bat
python -m ssalmeok 과 exe 는 __main__.py 를 거쳐 여기 main() 을 부릅니다.
업데이트로 다시 켜질 때는 --after-update <이전 pid> 를 받아 (포터블은 이전 프로그램이, 설치판은 설치 파일이 넘겨 줌), 이전 프로그램이 끝나기를 기다린 뒤 지난 exe를 지우고 공지(패치노트)를 엽니다.
이때 이전 프로그램이 carry.json 에 적어 둔 부스트 남은 시간도 이어 받습니다 (storage/save.py).
이미 켜져 있으면 새로 켜지 않고 켜진 창을 앞으로 가져옵니다 (Windows: platform/single_instance.py, macOS: platform/mac/single.py).
macOS 에서는 입력 모니터링 권한이 없으면 안내 창(ui/windows/permission.py)을 띄웁니다. 설계는 docs/adr/0003-macOS.md.
소스로 실행하면(2_run.bat) 늘 디버그 모드입니다: 우클릭 메뉴의 '디버그'와 F12 로 디버그 창(ui/debug/)을 엽니다.
사용자 화면 그대로 보려면 --no-debug 를 줍니다. exe 는 늘 디버그 모드가 아닙니다 (디버그 모듈은 빌드에서 빠져 있음).
화면 크기(설정 > 일반, view/scale.py)는 QApplication 을 만들기 전에 저장 파일의 설정만 읽어 QT_SCALE_FACTOR 로 정합니다.
설정에서 [지금 다시 켜기]로 켜지면 --restart <이전 pid> 를 받아 업데이트 때처럼 기다리고 부스트를 이어 받습니다 (공지는 열지 않음)."""
import ctypes
import os
import sys

from PySide6.QtCore import QEvent, QTimer, qInstallMessageHandler
from PySide6.QtWidgets import QApplication

from ssalmeok.platform import log, single_instance
from ssalmeok.storage.save import SAVE_DIR, read_settings
from ssalmeok.ui import gc_guard
from ssalmeok.ui.main_window import MainWindow
from ssalmeok.ui.theme.style import register_fonts
from ssalmeok.ui.widgets.tips import install as install_tips
from ssalmeok.update import updater
from ssalmeok.view.scale import apply_env

SINGLE_WAIT_AFTER_UPDATE = 8.0      # 업데이트로 다시 켜질 때 이전 프로그램이 뮤텍스를 놓기를 기다리는 시간(초)
MAC = sys.platform == "darwin"
PERMISSION_DELAY_MS = 800           # macOS: 창이 뜬 뒤 권한 안내를 띄우기까지


class App(QApplication):
    """QApplication + 끝내기 요청(QEvent.Quit: macOS Dock·Cmd+Q 의 종료, 로그오프, QApplication.quit)을 기억합니다.
    Qt 6 은 끝내기 전에 창을 모두 닫아 보고 하나라도 닫기를 무시하면 끝내기를 취소하므로, 이때는 기본 창이
    트레이로 가지 않고 꺼지게 합니다 (MainWindow.quit_requested). 이 객체에 오는 이벤트만 보므로 가볍습니다."""
    quit_asked = False

    def event(self, e):
        if e.type() == QEvent.Type.Quit:
            self.quit_asked = True
        return super().event(e)


def debug_requested(argv, frozen=None):
    """소스로 실행 중이면 True (--no-debug 를 주면 False). exe(sys.frozen)에서는 늘 False."""
    if frozen is None:
        frozen = getattr(sys, "frozen", False)
    return not frozen and "--no-debug" not in argv[1:]


def single_module():
    """한 번만 실행을 맡는 모듈 (acquire(wait=...) / activate_existing() 이 같은 모양)"""
    if MAC:
        from ssalmeok.platform.mac import single
        return single
    return single_instance

# 작업 표시줄이 이 프로그램을 알아보는 이름. 설치판 바로가기(installer/ssalmeok.iss 의 AppUserModelID)와 같아야 함.
# 바꾸면 이미 작업 표시줄에 고정한 아이콘과 켜진 창이 따로 보임
APP_USER_MODEL_ID = "쌀먹.Qt"


def main():
    if os.name != "nt" and not MAC:
        raise SystemExit("이 프로그램은 Windows와 macOS에서만 실행됩니다.")
    if os.name == "nt":
        try:        # 작업표시줄이 python.exe 가 아닌 이 프로그램 고유의 아이콘을 쓰게 함
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
        except Exception:
            pass
    updated_from = updater.after_update_pid(sys.argv)
    prev_pid = updated_from or updater.restart_pid(sys.argv)
    if prev_pid:
        updater.wait_for_exit(prev_pid)    # 이전 프로그램이 저장을 마치고 끝날 때까지 (같은 저장 파일을 동시에 쓰지 않게)
    apply_env(os.environ, read_settings(SAVE_DIR))     # 화면 크기: QApplication 을 만들기 전에만 정할 수 있음
    log.setup(SAVE_DIR)                # 오류를 저장 폴더의 qt_log.txt, crash.log 에 남김 (콘솔을 숨긴 exe에서도 원인을 볼 수 있게)
    # 한 번만 실행 (두 프로그램이 같은 저장 파일을 덮어쓰지 않게). 업데이트 뒤라면 이전 프로그램이 뮤텍스를 놓을 때까지 조금 더 기다림
    single = single_module()
    if not single.acquire(wait=SINGLE_WAIT_AFTER_UPDATE if prev_pid else 0):
        print("이미 켜져 있어 그 창을 앞으로 가져오고 끝냅니다.", file=sys.stderr)
        single.activate_existing()
        return
    qInstallMessageHandler(log.qt_message)
    app = App(sys.argv)
    gc_guard.install(app)       # 순환 GC 는 화면 스레드에서만 (다른 스레드가 Qt 객체를 지우면 죽음, 이슈 #120)
    install_tips(app)           # 말풍선을 바로 띄움 (ui/widgets/tips.py)
    register_fonts()            # QApplication을 만든 뒤, 창을 만들기 전에
    win = MainWindow(debug=debug_requested(sys.argv))
    if prev_pid:
        win.ctl.restore_carry(prev_pid)         # 업데이트 때문에 다시 켜진 것이면 이전 프로그램이 넘긴 부스트를 이어 줌
    else:
        win.ctl.discard_carry()                 # 보통 시작: 남은 넘김 파일은 쓸 수 없으니 지움
    win.show()
    if MAC:
        single.listen(win.bring_to_front)      # 두 번째로 켜면 이 창을 앞으로 (메뉴바로 숨겼어도)
        from ssalmeok.ui.windows.permission import ask_if_needed

        def ask():
            win.permission_box = ask_if_needed(win)     # 입력 모니터링 권한이 없으면 안내 (상자를 붙들어 둠)
        QTimer.singleShot(PERMISSION_DELAY_MS, ask)
    if updater.can_self_update():           # 지난 업데이트에서 남은 exe 정리 (이전 프로그램이 아직 파일을 잡고 있으면 조금 뒤 다시)
        updater.cleanup_old(sys.executable)
        updater.cleanup_setup()             # 설치판 업데이트로 받아 둔 설치 파일 (설치 파일이 아직 끝나지 않았으면 조금 뒤 다시)
        QTimer.singleShot(10000, lambda: updater.cleanup_old(sys.executable, new=False))
        if updated_from:
            QTimer.singleShot(10000, updater.cleanup_setup)
    if updated_from:
        QTimer.singleShot(500, win.open_notice)     # 업데이트 뒤 처음 켜질 때 새 패치노트를 보여 줌
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
