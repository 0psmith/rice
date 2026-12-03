"""쌀먹 Qt 버전 - 실행 파일. 실행: python qt\\qt_main.py  (프로젝트 폴더에서) / exe: build_qt.bat
data.py / game.py / store.py 는 이 폴더의 바로 위 폴더(프로젝트 폴더)에 있는 것을 씁니다."""
import ctypes
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))                      # qt 폴더
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))      # 프로젝트 폴더 (data, game, store)

from PySide6.QtCore import qInstallMessageHandler
from PySide6.QtWidgets import QApplication

import qt_log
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
    qt_log.setup(SAVE_DIR)                 # 오류를 %APPDATA%\쌀먹\qt_log.txt, crash.log 에 남김 (콘솔을 숨긴 exe에서도 원인을 볼 수 있게)
    qInstallMessageHandler(qt_log.qt_message)
    app = QApplication(sys.argv)
    install_tips(app)           # 말풍선을 바로 띄움 (qt_tips.py)
    register_fonts()            # QApplication을 만든 뒤, 창을 만들기 전에
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
