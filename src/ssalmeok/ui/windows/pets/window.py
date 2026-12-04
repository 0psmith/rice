"""쌀먹 Qt - 펫 관리 창 (배포 앱, 펫 관리 권한이 있는 계정). 디버그 창의 펫 탭과 같은 목록·편집기(editor.py)를 쓰고,
저장할 곳만 서버(net.pet_store.ServerPetStore)로 바꿉니다. 저장하면 서버 펫 확인(ui/pet_sync.PetSync)을 바로 돌려
이 컴퓨터에도 바로 보이고, 다른 사람의 쌀먹에는 켤 때나 30분 안에 나타납니다.
여는 곳: open_pet_manager(main_window, ctl, store). 메뉴 항목과 권한 확인은 계정 쪽(ui/online.py 등)이 맡습니다."""
from PySide6.QtWidgets import QVBoxLayout, QWidget

from ssalmeok.ui import pet_sync
from ssalmeok.ui.theme.style import skin_colors
from ssalmeok.ui.widgets.common import clear, label
from ssalmeok.ui.widgets.popup import PopupWindow
from ssalmeok.ui.windows.pets.editor import TAB_W, PetTab


def pets_css(c):
    """펫 화면에만 더하는 모양 (입력 칸, 끌어다 놓는 곳, 모션 칸, 대기열 항목). c: 스킨 색. 디버그 창도 씀"""
    return f"""
QLineEdit {{ background: {c['PANEL']}; color: {c['TEXT']}; border: 1px solid {c['LINE']}; border-radius: 4px; padding: 3px 6px; }}
QLineEdit:focus {{ border-color: {c['HOT']}; }}
QLineEdit[readOnly="true"] {{ color: {c['SUB']}; }}
QFrame#dropzone {{ background: {c['PANEL']}; border: 1px dashed {c['LINE']}; border-radius: 8px; }}
QFrame#dslot {{ background: {c['PANEL']}; border: 1px solid {c['LINE']}; border-radius: 8px; }}
QFrame#dropzone[hot="true"], QFrame#dslot[hot="true"] {{ border: 1px dashed {c['HOT']}; }}
QFrame#dtile {{ background: {c['BG']}; border: 1px solid {c['LINE']}; border-radius: 6px; }}
QFrame#dtile:hover {{ border-color: {c['HOT']}; }}
QFrame#dtile QLabel, QFrame#dslot QLabel, QFrame#dropzone QLabel {{ background: transparent; border: none; }}
"""


class PetManagerWindow(PopupWindow):
    """펫 관리 창. 목록(숨긴 펫 포함)과 추가·수정, 숨기기/다시 보이기."""
    KINDS = frozenset({"cosmetics", "animals"})

    def __init__(self, win, ctl, store):
        super().__init__(win, "펫 관리", "petwin")
        if ctl is not None and self.ctl is None:
            self.ctl = ctl
            self.ctl.changed.connect(self._on_changed)
        self.store = store
        body = clear(QWidget())
        bl = QVBoxLayout(body)
        bl.setContentsMargins(12, 4, 12, 12)
        bl.setSpacing(6)
        self.hint = label("", "lsub")
        self.hint.setWordWrap(True)
        self.hint.setFixedWidth(TAB_W)
        bl.addWidget(self.hint)
        self.pets = PetTab(self, store)
        bl.addWidget(self.pets)
        self.body = body
        self.outer.addWidget(body)
        self.sync_hint()
        self.apply_css()

    def drag_bottom(self):
        return self.body.y()                          # 제목줄에서 끌어 옮김

    def apply_css(self):
        try:
            skin = self.ctl.look_ids()[0]
        except Exception:
            skin = None
        try:
            self.setStyleSheet(pets_css(skin_colors(skin)))
        except Exception:
            pass

    def sync_hint(self):
        if self.store.remote:
            self.hint.setText("저장하면 서버에 올라가요. 이 컴퓨터에는 바로, 다른 사람의 쌀먹에는 켤 때나 30분 안에 나타나요. "
                              "펫은 지울 수 없고 숨길 수 있어요 (이미 가진 사람에게는 계속 보여요).")
        else:
            self.hint.setText(f"저장할 곳: {self.store.title}")

    def set_store(self, store):
        self.store = store
        self.pets.set_store(store)
        self.sync_hint()

    def refresh(self):
        """창을 열 때: 목록을 새로 받습니다 (편집 중이면 그대로)."""
        self.take_pending()
        self.pets.mark_stale()
        self.pets.refresh()

    def on_changed(self, kinds):
        full = "all" in kinds
        if full or "cosmetics" in kinds:
            self.apply_css()
        if full or "animals" in kinds:
            # 서버 목록을 다시 받는 것은 창을 열 때와 저장한 뒤만 (뽑기 때마다 서버에 묻지 않게). 보유 수는 다음에 그릴 때
            self.pets.mark_stale()
            if not self.store.remote:
                self.pets.refresh()

    def animals_changed(self):
        """저장한 뒤: 서버 펫 확인을 바로 돌려 이 컴퓨터의 동물 목록에 반영합니다."""
        if self.ctl is None:
            return
        try:
            pet_sync.ensure(self.ctl).check_now()
        except Exception:
            pass

    def closeEvent(self, e):
        if self.pets.editing() and not self.pets.busy:
            self.pets.editor.reset()            # zip 을 푼 임시 폴더를 지움
            self.pets.setCurrentWidget(self.pets.list)
        super().closeEvent(e)


def open_pet_manager(parent, ctl, store):
    """펫 관리 창을 엽니다 (이미 있으면 앞으로, 저장할 곳은 새 것으로). parent: MainWindow, ctl: Controller,
    store: 저장할 곳 (보통 net.pet_store.ServerPetStore(ctl.online.client, ctl.online.auth)). 연 창을 돌려줌."""
    w = None
    for child in parent.findChildren(PetManagerWindow):
        if child.parent() is parent:
            w = child
            break
    if w is None:
        w = PetManagerWindow(parent, ctl, store)
    else:
        w.set_store(store)
    w.refresh()
    if not w.isVisible():
        w.show_near(parent, 60)
    w.raise_()
    w.activateWindow()
    return w
