"""쌀먹 Qt - macOS 입력 모니터링 권한 안내 창. 켤 때 권한이 없으면 app.py 가 띄웁니다 (Windows 에서는 쓰지 않음).
권한 확인·요청은 platform/mac/permission.py 가 하고, 여기서는 쉬운 말 안내와 [시스템 설정 열기] 버튼만 맡습니다."""
import sys

from PySide6.QtCore import QUrl, Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QMessageBox

from ssalmeok.platform.mac import permission

TITLE = "입력 모니터링 권한이 필요해요"


def guide_text(frozen=None):
    """안내 글. 소스로 켰으면 권한을 받을 앱이 쌀먹이 아니라 터미널이라서 그것도 알려 줌."""
    if frozen is None:
        frozen = bool(getattr(sys, "frozen", False))
    who = "쌀먹" if frozen else "쌀먹을 켠 프로그램(터미널)"
    return ("다른 창을 쓰는 동안에도 키 누른 횟수를 세려면 macOS의 '입력 모니터링' 권한이 필요해요.\n\n"
            "1. 아래 [시스템 설정 열기]를 눌러요.\n"
            f"2. 목록에서 {who}을(를) 켜요. 목록에 없으면 + 버튼으로 추가해요.\n"
            "3. 쌀먹을 끄고 다시 켜요.\n\n"
            "어떤 키를 눌렀는지는 읽지도 저장하지도 않아요. 누른 횟수만 세요.")


def open_settings():
    """시스템 설정의 입력 모니터링 화면을 엽니다."""
    QDesktopServices.openUrl(QUrl(permission.SETTINGS_URL))


def ask_if_needed(parent):
    """권한이 없으면 시스템에 요청하고(목록에 쌀먹을 올려 둠) 안내 창을 띄웁니다. 띄운 창(기다리지 않는 상자) 또는 None."""
    if permission.has_access():
        return None
    permission.request_access()
    box = QMessageBox(QMessageBox.Information, TITLE, guide_text(), QMessageBox.NoButton, parent)
    box.setAttribute(Qt.WA_DeleteOnClose, True)
    go = box.addButton("시스템 설정 열기", QMessageBox.AcceptRole)
    box.addButton("나중에", QMessageBox.RejectRole)
    go.clicked.connect(lambda _=False: open_settings())
    box.open()
    return box
