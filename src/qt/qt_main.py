"""쌀먹 Qt 버전 - 실행 파일. 실행: 2_run.bat 또는 uv run python src\\qt\\qt_main.py  (프로젝트 폴더에서) / exe: 1_build.bat
data.py / game.py / store.py / version.py / updater.py 는 이 폴더의 바로 위 폴더(src)에 있는 것을 씁니다.
업데이트로 다시 켜질 때는 --after-update <이전 pid> 를 받아, 이전 프로그램이 끝나기를 기다린 뒤 지난 exe를 지우고 공지(패치노트)를 엽니다."""
import ctypes
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))                      # qt 폴더
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))      # src 폴더 (data, game, store, version, updater)

from PySide6.QtCore import QTimer, qInstallMessageHandler
from PySide6.QtWidgets import QApplication

import qt_log
import updater
from qt_style import register_fonts
from qt_tips import install as install_tips
from qt_window import MainWindow
from store import SAVE_DIR


def main():
    if os.name != "nt":
        raise SystemExit("이 프로그램은 Windows에서만 실행됩니다.")
    try:        # 작업표시줄이 python.exe 가 아닌 이 프로그램 고유의 아이콘을 쓰게 함
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("쌀먹.Qt")
    except Exception:
        pass
    prev_pid = updater.after_update_pid(sys.argv)
    if prev_pid:
        updater.wait_for_exit(prev_pid)    # 업데이트 전 프로그램이 저장을 마치고 끝날 때까지 (같은 저장 파일을 동시에 쓰지 않게)
    qt_log.setup(SAVE_DIR)                # 오류를 %APPDATA%\쌀먹\qt_log.txt, crash.log 에 남김 (콘솔을 숨긴 exe에서도 원인을 볼 수 있게)
    qInstallMessageHandler(qt_log.qt_message)
    app = QApplication(sys.argv)
    install_tips(app)           # 말풍선을 바로 띄움 (qt_tips.py)
    register_fonts()            # QApplication을 만든 뒤, 창을 만들기 전에
    win = MainWindow()
    win.show()
    if updater.can_self_update():           # 지난 업데이트에서 남은 exe 정리 (이전 프로그램이 아직 파일을 잡고 있으면 조금 뒤 다시)
        updater.cleanup_old(sys.executable)
        QTimer.singleShot(10000, lambda: updater.cleanup_old(sys.executable, new=False))
    if prev_pid:
        QTimer.singleShot(500, win.open_notice)     # 업데이트 뒤 처음 켜질 때 새 패치노트를 보여 줌
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
