"""쌀먹 Qt - 펫 화면: 등록된 펫 목록(움직이는 미리보기)과 추가·수정 편집기(끌어다 놓기).
디버그 창의 펫 탭(resources/animals 에 저장)과 콘텐츠 관리 창의 펫 탭(서버에 저장)이 같은 화면을 씁니다.
저장할 곳은 store(core.petfiles.PetStore 모양: devtools.pets.LocalPetStore / net.pet_store.ServerPetStore)가 맡고,
여기서는 화면과 확인 상자만 맡습니다. store.remote 면 저장할 곳 일은 스레드에서 하고 그동안 버튼을 막습니다.
고친 뒤에는 host.animals_changed() 가 게임 쪽 동물 목록을 다시 맞춥니다 (디버그: animals.json 다시 읽기, 서버: 서버 펫 확인).

편집기:
- 대기열: GIF와 zip을 (여러 개도) 끌어다 놓거나 [파일 고르기]로 넣습니다. zip 은 임시 폴더에 풀고 편집기를 닫을 때 지웁니다.
- 모션 칸(걷기·멈춤·쉬기): 대기열 항목을 끌어다 넣고, 칸끼리 바꾸거나 대기열로 되돌립니다.
  파일 이름에 walk / idle / rest 같은 낱말이 있으면 처음부터 그 칸에 들어갑니다 (core.petfiles.guess_motion).
- 수정할 때는 칸에 '지금 파일'이 보이고, 새 GIF를 넣은 칸만 바뀝니다.
- 서버에 저장할 때는 코드값(id)을 만든 뒤 바꿀 수 없고, 삭제 대신 숨기기/다시 보이기가 있습니다.
- 출력 크기(64 / 96 / 128px, 기본 64): 기본 화면 동물 줄과 작업표시줄에서 걷는 그림의 높이 (이슈 #287). 다른 곳 그림은 그대로."""
import os
import shutil
import tempfile
import threading

from PySide6.QtCore import QMimeData, QObject, Qt, QTimer, Signal, Slot
from PySide6.QtGui import QDrag, QFont, QFontMetrics
from PySide6.QtWidgets import (QApplication, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLineEdit, QScrollArea, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget)

from ssalmeok.core import petfiles as pets
from ssalmeok.core.animals import ANIMAL_BY_ID, DEFAULT_PET_SIZE, PET_SIZES, clean_size
from ssalmeok.core.petfiles import MOTION_NAMES, MOTIONS, PetError
from ssalmeok.ui.widgets.common import button, clear, label, set_tip
from ssalmeok.ui.widgets.popup import PopupWindow, modal
from ssalmeok.ui.theme.consts import TELL_MS
from ssalmeok.ui.widgets.dialog import confirm
from ssalmeok.ui.widgets.tips import show_note
from ssalmeok.ui.windows.pets.frames import Anim, gif_frames, sheet_frames
from ssalmeok.view import pet_preview

ITEM_MIME = "application/x-ssalmeok-pet-item"      # 편집기 안에서 끄는 항목 (내용: 항목 키)
TAB_W = 620                     # 펫 화면 너비 (디버그 창. 콘텐츠 관리 창의 펫 탭은 PetTab(width=...) 로 그 창 너비)
LIST_H = 430                    # 목록 높이
PREVIEW = 56                    # 목록 미리보기 칸
TILE_PREVIEW = 48               # 대기열 항목 미리보기 칸
SLOT_PREVIEW = 64               # 모션 칸 미리보기
QUEUE_COLS = 6                  # 대기열 한 줄 항목 수 (가장 많을 때. 좁은 화면이면 queue_cols 가 줄임)
QUEUE_H = 150
TILE_W = 92                     # 대기열 항목 너비
SLOT_W = 196                    # 모션 칸 너비 (가장 넓을 때)
SLOT_GAP = 8                    # 모션 칸 사이
BUSY_TEXT = "서버와 주고받는 중이에요…"
SIZE_BTN_PAD = 30               # 출력 크기 버튼 글자 양옆 여유 (스타일 #tab 의 padding 12px x 2 + 조금)
SIZE_DESC = "기본 화면 동물 줄과 작업표시줄에서 걷는 크기예요 (도감·뽑기 그림은 그대로)"


def size_text(n):
    """출력 크기 버튼 글자: '64px (기본)', '96px'"""
    return f"{n}px" + (" (기본)" if n == DEFAULT_PET_SIZE else "")


def _elide(text, n):
    return text if len(text) <= n else text[:n - 1] + "…"


def _gif_text(info):
    return f"{info['width']}×{info['height']} · {info['frames']}프레임"


def _polish(w):
    w.style().unpolish(w)
    w.style().polish(w)


def queue_cols(width):
    """대기열 한 줄에 놓을 항목 수: 화면 너비에서 대기열 여백(16)과 스크롤 막대 자리(14)를 빼고 들어가는 만큼 (QUEUE_COLS 까지)"""
    return max(1, min(QUEUE_COLS, (width - 30 + 6) // (TILE_W + 6)))


def slot_width(width):
    """모션 칸 세 개가 화면 너비 안에 들어가는 칸 너비 (SLOT_W 까지)"""
    return min(SLOT_W, (width - 2 * SLOT_GAP) // 3)


# ---------- 저장할 곳 일 돌리기 ----------
class _Job(QObject):
    """스레드에서 끝난 일의 결과를 화면 스레드로 넘깁니다."""
    done = Signal(object, object)

    def __init__(self, parent, callback):
        super().__init__(parent)
        self.callback = callback
        self.done.connect(self._deliver)

    @Slot(object, object)
    def _deliver(self, result, error):
        cb, self.callback = self.callback, None
        self.deleteLater()
        if cb is not None:
            cb(result, error)


def run_job(owner, remote, fn, callback):
    """fn() 을 부르고 callback(결과, 오류 또는 None) 을 부릅니다. remote 면 스레드에서 (callback 은 화면 스레드에서).
    로컬은 지금 바로 (PetError 만 오류로 넘기고 그 밖의 예외는 그대로 올라감 - 예전 디버그 창과 같게)."""
    if not remote:
        try:
            result = fn()
        except PetError as e:
            callback(None, e)
            return
        callback(result, None)
        return
    job = _Job(owner, callback)

    def work():
        result = error = None
        try:
            result = fn()
        except PetError as e:
            error = e
        except Exception as e:                          # 생각지 못한 실패도 화면에 글로 (창이 멈추지 않게)
            error = PetError(f"하지 못했어요 ({e.__class__.__name__})")
        try:
            job.done.emit(result, error)
        except RuntimeError:                            # 창이 먼저 사라짐
            pass

    threading.Thread(target=work, name="pet-store", daemon=True).start()


# ---------- 목록 ----------
class PetRow(QFrame):
    """목록의 펫 한 줄. 누르면 이 펫을 고릅니다 (걷기 미리보기가 따라감). 고른 줄은 테두리가 진해짐(sel)."""

    def __init__(self, tab, aid):
        super().__init__()
        self.tab = tab
        self.aid = aid
        self.setProperty("sel", "true" if tab.selected == aid else "false")

    def set_selected(self, on):
        self.setProperty("sel", "true" if on else "false")
        _polish(self)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.tab.select(self.aid)
        super().mousePressEvent(e)


class PetList(QWidget):
    """등록된 펫 목록. 펫마다 세 모션의 움직이는 미리보기, 파일 크기, 이름·id·가중치, [수정] [삭제 또는 숨기기]."""

    def __init__(self, tab):
        super().__init__()
        self.tab = tab
        self.setObjectName("clear")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        head = QHBoxLayout()
        self.count = label("", "tbold")
        head.addWidget(self.count)
        head.addStretch(1)
        self.preview_btn = tab.make_preview_button()
        head.addWidget(self.preview_btn)
        self.reload_btn = button("새로 고침", "ghost", lambda _=False: tab.reload())
        head.addWidget(self.reload_btn)
        self.add_btn = button("추가", "buy", lambda _=False: tab.new_pet())
        head.addWidget(self.add_btn)
        lay.addLayout(head)
        self.reload_btn.setVisible(tab.store.remote)    # 붙인 뒤에 (부모 없을 때 보이면 잠깐 따로 창이 뜸, 이슈 #202)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setFixedSize(tab.pane_w, tab.list_h)
        self.scroll.verticalScrollBar().setSingleStep(20)
        lay.addWidget(self.scroll)
        lay.addStretch(1)
        self.rows = {}                  # 펫 id -> 줄 위젯 (테스트·스크롤용)
        self.data = {}                  # 펫 id -> 줄 정보 (store.list 결과)
        self.focus_id = None            # 다 그린 뒤 보이게 할 펫
        self.loading = False

    def mark_selected(self):
        """고른 펫 줄만 테두리를 진하게"""
        for aid, row in self.rows.items():
            row.set_selected(aid == self.tab.selected)

    def refresh(self):
        store = self.tab.store
        if store.remote:
            self.loading = True
            self.count.setText(f"펫 목록을 불러오는 중이에요 · {store.title}")
        self.tab.run(store.list, self._got)

    def _got(self, rows, error):
        self.loading = False
        content = clear(QWidget())
        vl = QVBoxLayout(content)
        vl.setContentsMargins(0, 0, 10, 0)
        vl.setSpacing(6)
        self.rows = {}
        if error is not None:
            rows = []
            msg = label(str(error), "lgold")
            msg.setWordWrap(True)
            vl.addWidget(msg)
        rows = rows or []
        self.data = {r["id"]: r for r in rows}
        owned = self.tab.host.game.farm["animals"]
        for r in rows:
            w = self.make_row(r, owned.get(r["id"], 0))
            self.rows[r["id"]] = w
            vl.addWidget(w)
        vl.addStretch(1)
        store = self.tab.store
        hidden = sum(1 for r in rows if r.get("hidden"))
        self.count.setText(f"펫 {len(rows)}마리 · {store.title}" + (f" (숨김 {hidden})" if hidden else ""))
        PopupWindow.swap(self.scroll, content)
        self.tab.list_loaded([r["id"] for r in rows])
        row = self.rows.get(self.focus_id)
        self.focus_id = None
        if row is not None:
            QTimer.singleShot(0, lambda: self.scroll.ensureWidgetVisible(row))

    def make_row(self, r, owned):
        aid, files = r["id"], r["files"]
        fr = PetRow(self.tab, aid)
        fr.setObjectName("shoprow")
        hl = QHBoxLayout(fr)
        hl.setContentsMargins(8, 6, 8, 6)
        hl.setSpacing(8)
        cut = sheet_frames(aid, files["sheet"]) if files.get("sheet") else {}
        for m in MOTIONS:
            col = QVBoxLayout()
            col.setSpacing(2)
            anim = Anim(PREVIEW)
            path = files.get(m)
            if files.get("sheet"):
                anim.set_frames(*cut.get(m, ([], [])))
                cap = f"{MOTION_NAMES[m]} · 시트"
                set_tip(anim, os.path.basename(files["sheet"]))
            elif path:
                anim.set_gif(path)
                try:
                    info = pets.gif_info(path)
                    cap = f"{MOTION_NAMES[m]} {info['width']}px · {pets.file_size_text(path)}"
                    set_tip(anim, f"{os.path.basename(path)}\n{_gif_text(info)}")
                except PetError as e:
                    cap = f"{MOTION_NAMES[m]} · 깨짐"
                    set_tip(anim, f"{os.path.basename(path)}\n{e}")
            else:
                anim.set_empty("없음")
                cap = f"{MOTION_NAMES[m]} · 없음"
            col.addWidget(anim, 0, Qt.AlignHCenter)
            col.addWidget(label(cap, "tiny", Qt.AlignHCenter, 96))
            hl.addLayout(col)
        info = QVBoxLayout()
        info.setSpacing(2)
        info.addWidget(label(r["name"] + (" (숨김)" if r.get("hidden") else ""), "rname"))
        size = clean_size(r.get("size"))
        info.addWidget(label(f"{aid} · 가중치 {r['weight']}" + (f" · 출력 {size}px" if size != DEFAULT_PET_SIZE else ""),
                             "rdesc"))
        extra = f"보유 {owned}마리" if owned else "보유 없음"
        if files.get("sheet"):
            extra += f" · 시트 그림 {pets.file_size_text(files['sheet'])}"
        if r.get("note"):
            extra += f" · {r['note']}"
        tail = label(extra, "tiny")
        tail.setWordWrap(True)
        info.addWidget(tail)
        info.addStretch(1)
        hl.addLayout(info, 1)
        btns = QVBoxLayout()
        btns.setSpacing(4)
        btns.addWidget(button("수정", "ghost", lambda _=False, a=aid: self.tab.edit_pet(a)))
        if self.tab.store.hide_only:
            hidden = bool(r.get("hidden"))
            btns.addWidget(button("다시 보이기" if hidden else "숨기기", "ghost",
                                  lambda _=False, a=aid, h=not hidden: self.tab.hide_pet(a, h)))
        else:
            btns.addWidget(button("삭제", "ghost", lambda _=False, a=aid: self.tab.delete_pet(a)))
        btns.addStretch(1)
        hl.addLayout(btns)
        return fr


# ---------- 편집기: 끌 수 있는 항목 ----------
class DragSource:
    """누른 채 조금 움직이면 편집기 항목(key)을 끌기 시작합니다 (대기열 항목과 모션 칸이 같이 씀)."""

    def drag_key(self):
        return None

    def mousePressEvent(self, e):
        self._press = e.position().toPoint() if e.button() == Qt.LeftButton else None
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        start = getattr(self, "_press", None)
        key = self.drag_key()
        if (start is not None and key is not None and e.buttons() & Qt.LeftButton
                and (e.position().toPoint() - start).manhattanLength() >= QApplication.startDragDistance()):
            self._press = None
            self.editor.start_drag(self, key)
            return
        super().mouseMoveEvent(e)


class Tile(DragSource, QFrame):
    """대기열 항목: 미리보기, 원래 파일 이름, 가로×세로, 프레임 수"""

    def __init__(self, editor, key):
        super().__init__()
        self.editor = editor
        self.key = key
        it = editor.items[key]
        self.setObjectName("dtile")
        self.setCursor(Qt.OpenHandCursor)
        self.setFixedWidth(TILE_W)
        vl = QVBoxLayout(self)
        vl.setContentsMargins(4, 4, 4, 4)
        vl.setSpacing(1)
        self.anim = Anim(TILE_PREVIEW)
        self.anim.set_frames(*it["frames"])
        vl.addWidget(self.anim, 0, Qt.AlignHCenter)
        vl.addWidget(label(_elide(os.path.basename(it["name"]), 13), "tiny", Qt.AlignHCenter))
        vl.addWidget(label(f"{it['info']['width']}×{it['info']['height']} · {it['info']['frames']}f", "tiny", Qt.AlignHCenter))
        set_tip(self, f"{it['name']}\n{_gif_text(it['info'])}\n끌어서 모션 칸에 넣어요")

    def drag_key(self):
        return self.key


class DropTarget:
    """편집기 항목이나 파일(GIF, zip)을 받는 곳. dest: 'queue' 또는 모션 이름"""
    dest = "queue"

    def _accepts(self, md):
        return md.hasFormat(ITEM_MIME) or md.hasUrls()

    @staticmethod
    def _accept(e):
        """편집기 안의 항목은 옮기기, 바깥 파일은 늘 복사로 받습니다 (탐색기에서 Shift 로 끌어도 원본이 지워지지 않게)."""
        if e.mimeData().hasFormat(ITEM_MIME):
            e.acceptProposedAction()
        else:
            e.setDropAction(Qt.CopyAction)
            e.accept()

    def set_hot(self, on):
        self.setProperty("hot", "true" if on else "false")
        _polish(self)

    def dragEnterEvent(self, e):
        if self._accepts(e.mimeData()):
            self._accept(e)
            self.set_hot(True)
        else:
            e.ignore()

    def dragMoveEvent(self, e):
        if self._accepts(e.mimeData()):
            self._accept(e)

    def dragLeaveEvent(self, e):
        self.set_hot(False)

    def dropEvent(self, e):
        self.set_hot(False)
        md = e.mimeData()
        if md.hasFormat(ITEM_MIME):
            try:
                key = int(bytes(md.data(ITEM_MIME)).decode())
            except ValueError:
                return
            e.acceptProposedAction()
            self.editor.move(key, self.dest)
        elif md.hasUrls():
            paths = [u.toLocalFile() for u in md.urls() if u.isLocalFile()]
            self._accept(e)
            self.editor.add_paths(paths, None if self.dest == "queue" else self.dest)


class QueueArea(DropTarget, QFrame):
    """대기열. 넣은 GIF들이 줄지어 있고, 칸에서 끌어 오면 되돌아옵니다."""

    def __init__(self, editor):
        super().__init__()
        self.editor = editor
        self.setObjectName("dropzone")
        self.setAcceptDrops(True)
        self.cols = queue_cols(editor.tab.pane_w)
        vl = QVBoxLayout(self)
        vl.setContentsMargins(8, 6, 8, 8)
        vl.setSpacing(4)
        head = QHBoxLayout()
        head.addWidget(label("대기열", "hdr"))
        self.hint = label("GIF나 zip을 여기에 끌어다 놓으세요 (여러 개도 돼요)", "lsub")
        head.addWidget(self.hint)
        head.addStretch(1)
        head.addWidget(button("파일 고르기", "ghost", lambda _=False: editor.pick_files()))
        vl.addLayout(head)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setFixedHeight(editor.tab.queue_h)
        self.scroll.setObjectName("clear")
        self.scroll.viewport().setObjectName("clear")
        vl.addWidget(self.scroll)
        self.tiles = {}

    def render(self, keys):
        content = clear(QWidget())
        grid = QGridLayout(content)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(6)
        self.tiles = {}
        for i, k in enumerate(keys):
            t = Tile(self.editor, k)
            self.tiles[k] = t
            grid.addWidget(t, i // self.cols, i % self.cols, Qt.AlignLeft | Qt.AlignTop)
        grid.setColumnStretch(self.cols, 1)
        grid.setRowStretch(len(keys) // self.cols + 1, 1)
        if not keys:
            grid.addWidget(label("비어 있어요", "lsub"), 0, 0)
        PopupWindow.swap(self.scroll, content)


class SlotBox(DragSource, DropTarget, QFrame):
    """모션 칸 하나. 새로 넣은 항목은 끌어서 다른 칸이나 대기열로 옮길 수 있습니다. 수정 중이면 지금 파일이 바탕으로 보입니다."""

    def __init__(self, editor, motion):
        super().__init__()
        self.editor = editor
        self.dest = motion
        self.key = None
        self.setObjectName("dslot")
        self.setAcceptDrops(True)
        self.setFixedWidth(slot_width(editor.tab.pane_w))
        vl = QVBoxLayout(self)
        vl.setContentsMargins(8, 6, 8, 8)
        vl.setSpacing(4)
        head = QHBoxLayout()
        head.addWidget(label(f"{MOTION_NAMES[motion]} ({motion})", "hdr"))
        head.addStretch(1)
        self.clear_btn = button("✕", "xbtn", lambda _=False: self.editor.move(self.key, "queue"))
        set_tip(self.clear_btn, "대기열로 되돌리기")
        head.addWidget(self.clear_btn)
        vl.addLayout(head)
        self.anim = Anim(SLOT_PREVIEW)
        vl.addWidget(self.anim, 0, Qt.AlignHCenter)
        self.info = label("", "tiny")
        self.info.setWordWrap(True)
        self.info.setFixedHeight(42)
        vl.addWidget(self.info)

    def drag_key(self):
        return self.key

    def show_state(self, key, base):
        """key: 칸에 넣은 새 항목(없으면 None) / base: 수정 중인 펫의 지금 파일 {"path", "info"} 또는 {"sheet"} 또는 None"""
        self.key = key
        self.clear_btn.setVisible(key is not None)
        if key is not None:
            it = self.editor.items[key]
            self.anim.set_frames(*it["frames"])
            self.info.setText(f"새 파일: {_elide(os.path.basename(it['name']), 22)}\n{_gif_text(it['info'])}")
            self.setCursor(Qt.OpenHandCursor)
            set_tip(self, f"{it['name']}\n끌어서 다른 칸이나 대기열로 옮겨요")
        elif base and base.get("path"):
            self.anim.set_gif(base["path"])
            self.info.setText(f"지금 파일: {_elide(os.path.basename(base['path']), 22)}\n{_gif_text(base['info'])}")
            self.unsetCursor()
            set_tip(self, "새 GIF를 넣으면 이 파일만 바뀌어요")
        elif base and base.get("sheet"):
            self.anim.set_frames(*(base.get("frames") or ([], [])))
            self.info.setText("지금: 시트 그림(png)\n시트가 있으면 GIF보다 먼저 써요")
            self.unsetCursor()
            set_tip(self, "")
        else:
            self.anim.set_empty("비어 있음")
            self.info.setText("대기열에서 끌어다 넣으세요")
            self.unsetCursor()
            set_tip(self, "")


# ---------- 편집기 ----------
class PetEditor(DropTarget, QWidget):
    """새 펫 추가와 수정. 어디에 놓아도 파일은 대기열로 들어갑니다 (모션 칸에 놓으면 그 칸으로)."""

    def __init__(self, tab):
        super().__init__()
        self.tab = tab
        self.editor = self
        self.setObjectName("clear")
        self.setAcceptDrops(True)
        self.setFixedWidth(tab.pane_w)
        self.items = {}                 # 키 -> {"path", "name", "info", "frames"}
        self.board = pets.Board()
        self.base = dict.fromkeys(MOTIONS)
        self.edit_id = None             # 수정 중인 펫 id (새 펫이면 None)
        self.tmpdirs = []               # zip 을 푼 임시 폴더 (닫을 때 지움)
        self.dragging = False
        self._next = 1
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        top = QHBoxLayout()
        top.setSpacing(6)
        self.title = label("", "ghead")
        top.addWidget(self.title)
        top.addStretch(1)
        self.preview_btn = tab.make_preview_button()        # 고치는 펫(저장한 모습)을 기본 화면에서 걸어 보기. 새 펫이면 숨김
        top.addWidget(self.preview_btn)
        lay.addLayout(top)
        self.queue = QueueArea(self)
        lay.addWidget(self.queue)
        slots = QHBoxLayout()
        slots.setSpacing(SLOT_GAP)
        self.slots = {}
        for m in MOTIONS:
            box = SlotBox(self, m)
            self.slots[m] = box
            slots.addWidget(box)
        slots.addStretch(1)
        lay.addLayout(slots)
        form = QGridLayout()
        form.setHorizontalSpacing(8)
        form.setVerticalSpacing(4)
        self.name_ed = self._field("예: (근)시바")
        self.id_ed = self._field("영문 소문자, 숫자, _ (예: g_shiba)")
        self.weight_ed = self._field("비우면 1 (작을수록 드묾)")
        for row, (text, ed) in enumerate((("이름", self.name_ed), ("코드값", self.id_ed), ("가중치", self.weight_ed))):
            form.addWidget(label(text, "ltext"), row, 0)
            form.addWidget(ed, row, 1, 1, 1 if ed is self.weight_ed else 3)
        self.size = DEFAULT_PET_SIZE    # 고른 출력 크기
        self.size_btns = {}
        sizes = clear(QWidget())
        sl = QHBoxLayout(sizes)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.setSpacing(2)
        for n in PET_SIZES:
            b = button(size_text(n), "tab", lambda _=False, n=n: self.pick_size(n))
            b.setCheckable(True)
            b.setChecked(n == self.size)
            b.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Fixed)     # 글자보다 좁아지지 않게 (가중치 칸이 줄어듦)
            self.size_btns[n] = b
            sl.addWidget(b)
        sizes.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Fixed)
        set_tip(sizes, SIZE_DESC)
        form.addWidget(label("출력 크기", "ltext"), 2, 2)      # 가중치와 같은 줄 (편집기가 창보다 길어지지 않게)
        form.addWidget(sizes, 2, 3)
        form.setColumnStretch(1, 1)
        lay.addLayout(form)
        self.plan = label("", "tiny")
        self.plan.setWordWrap(True)
        self.plan.setTextFormat(Qt.PlainText)        # <id> 를 글자 그대로
        lay.addWidget(self.plan)
        self.msg = label("", "lgold")
        self.msg.setWordWrap(True)
        self.msg.setTextFormat(Qt.PlainText)
        lay.addWidget(self.msg)
        row = QHBoxLayout()
        row.addStretch(1)
        self.cancel_btn = button("취소", "ghost", lambda _=False: self.cancel())
        row.addWidget(self.cancel_btn)
        self.save_btn = button("저장", "buy", lambda _=False: self.save())
        row.addWidget(self.save_btn)
        lay.addLayout(row)
        lay.addStretch(1)

    def _field(self, placeholder):
        ed = QLineEdit()
        ed.setPlaceholderText(placeholder)
        ed.setAcceptDrops(False)        # 파일을 놓으면 글자가 아니라 대기열로
        ed.textChanged.connect(lambda _=None: self.update_plan())
        return ed

    def pick_size(self, n):
        """출력 크기를 고릅니다 (버튼 줄은 하나만 켜짐)"""
        self.size = clean_size(n)
        for k, b in self.size_btns.items():
            b.setChecked(k == self.size)
            b.ensurePolished()                  # 켜진 버튼은 굵은 글자(#tab:checked)라 그만큼 넓혀 둠 (글자가 잘리지 않게)
            bold = QFont(b.font())
            bold.setBold(True)
            b.setMinimumWidth(QFontMetrics(bold).horizontalAdvance(b.text()) + SIZE_BTN_PAD)
        self.update_plan()

    # ----- 열기 / 닫기 -----
    def reset(self):
        for d in self.tmpdirs:
            shutil.rmtree(d, ignore_errors=True)
        self.tmpdirs = []
        self.items = {}
        self.board = pets.Board()
        self.base = dict.fromkeys(MOTIONS)
        self.edit_id = None
        self.msg.setText("")
        self.id_ed.setReadOnly(False)

    def open_new(self):
        self.reset()
        self.title.setText("새 펫")
        for ed in (self.name_ed, self.id_ed, self.weight_ed):
            ed.setText("")
        self.pick_size(DEFAULT_PET_SIZE)
        self.render()

    def open_edit(self, row):
        """row: store 의 줄 {"id", "name", "weight", "files", "size"}"""
        self.reset()
        aid = row["id"]
        self.edit_id = aid
        self.title.setText(f"펫 수정 - {aid}" + (" (숨김)" if row.get("hidden") else ""))
        self.name_ed.setText(str(row.get("name") or aid))
        self.id_ed.setText(aid)
        if not self.tab.store.can_rename:
            self.id_ed.setReadOnly(True)                # 서버 펫의 코드값은 만든 뒤 바꿀 수 없음
        w = row.get("weight", 1)
        self.weight_ed.setText("" if w == 1 else str(w))
        self.pick_size(row.get("size"))
        files = row["files"]
        cut = sheet_frames(aid, files["sheet"]) if files.get("sheet") else {}
        for m in MOTIONS:
            if files.get("sheet"):
                self.base[m] = {"sheet": files["sheet"], "frames": cut.get(m, ([], []))}
            elif files.get(m):
                try:
                    self.base[m] = {"path": files[m], "info": pets.gif_info(files[m])}
                except PetError:
                    self.base[m] = None
        self.render()

    def cancel(self):
        if self.tab.busy:
            return
        self.reset()
        self.tab.show_list()

    # ----- 항목 넣기 / 옮기기 -----
    def pick_files(self):
        """[파일 고르기]: 끌어다 놓기를 못 할 때"""
        with modal():
            paths, _ = QFileDialog.getOpenFileNames(self, "GIF 또는 zip 고르기", "", "GIF, zip (*.gif *.zip);;모든 파일 (*)")
        if paths:
            self.add_paths(paths)

    def add_paths(self, paths, slot=None):
        """파일들(GIF, zip)을 대기열에 넣습니다. slot 을 주고 GIF가 하나뿐이면 그 칸에 바로 넣습니다. 넣은 항목 키 목록."""
        errors, added = [], []
        for p in paths:
            base = os.path.basename(p)
            low = p.lower()
            if low.endswith(".zip"):
                tmp = tempfile.mkdtemp(prefix="ssalmeok_pet_")
                self.tmpdirs.append(tmp)
                try:
                    got = pets.extract_zip(p, tmp)
                except PetError as e:
                    errors.append(f"{base}: {e}")
                    continue
                if not got:
                    errors.append(f"{base}: 안에 GIF가 없어요")
                for g in got:
                    k = self._add_gif(g["path"], f"{base}/{g['name']}", errors)
                    if k is not None:
                        added.append(k)
            elif low.endswith(".gif"):
                k = self._add_gif(p, base, errors)
                if k is not None:
                    added.append(k)
            else:
                errors.append(f"{base}: GIF나 zip 이 아니에요")
        if slot is not None and len(added) == 1:
            self.board.move(added[0], slot)
        self.render()
        if errors:
            self.msg.setText("\n".join(errors[:6]) + (f"\n… 그 밖에 {len(errors) - 6}개" if len(errors) > 6 else ""))
        elif added:
            self.msg.setText(f"{len(added)}개를 넣었어요")
        return added

    def _add_gif(self, path, name, errors):
        try:
            info = pets.gif_info(path)
        except PetError as e:
            errors.append(f"{os.path.basename(name)}: {e}")
            return None
        key = self._next
        self._next += 1
        self.items[key] = {"path": path, "name": name, "info": info, "frames": gif_frames(path)}
        self.board.add(key, os.path.basename(name))
        return key

    def move(self, key, dest):
        if key is None or key not in self.items:
            return
        if self.board.move(key, dest) and not self.dragging:
            self.render()            # 끄는 중이면 끌기가 끝난 뒤에 (끄는 위젯을 끄는 도중에 지우지 않게)

    def start_drag(self, source, key):
        drag = QDrag(source)
        md = QMimeData()
        md.setData(ITEM_MIME, str(key).encode())
        drag.setMimeData(md)
        frames = self.items[key]["frames"][0]
        if frames:
            drag.setPixmap(frames[0])
        self.dragging = True
        try:
            drag.exec(Qt.MoveAction)
        finally:
            self.dragging = False
            QTimer.singleShot(0, self.render)

    # ----- 그리기 -----
    def render(self):
        self.queue.render(list(self.board.queue))
        for m, box in self.slots.items():
            box.show_state(self.board.slots[m], self.base[m])
        self.update_plan()

    def update_plan(self):
        """저장하면 생길 파일 (코드값을 고치는 대로 따라 바뀜)"""
        aid = self.id_ed.text().strip() or "<id>"
        parts = []
        for m in MOTIONS:
            k = self.board.slots[m]
            if k is not None:
                parts.append(pets.target_name(aid, m, self.items[k]["info"]["width"]))
            elif self.base[m]:
                parts.append(f"{MOTION_NAMES[m]} 그대로")
            else:
                parts.append(f"{MOTION_NAMES[m]} 없음")
        self.plan.setText(f"저장할 곳: {self.tab.store.where(aid)}  " + ", ".join(parts) + f" · 출력 {self.size}px")

    # ----- 저장 -----
    def sources(self):
        return {m: self.items[k]["path"] for m, k in self.board.placed().items()}

    def save(self):
        """저장합니다. 로컬은 끝난 결과(True/False), 서버는 시작했으면 True (끝나면 목록으로 돌아감)."""
        tab = self.tab
        if tab.busy:
            return False
        store = tab.store
        aid = self.id_ed.text().strip()
        name = self.name_ed.text().strip()
        weight = self.weight_ed.text().strip()
        size = self.size
        sources = self.sources()
        edit_id = self.edit_id
        if edit_id is None:
            def fn():
                return store.add(aid, name, weight, sources, size=size)
        else:
            if aid != edit_id:
                if not store.can_rename:
                    self.msg.setText("펫 코드(id)는 바꿀 수 없어요.")
                    return False
                if not tab.confirm_rename(edit_id, aid):
                    return False

            def fn():
                return store.update(edit_id, aid, name, weight, sources, size=size)
        outcome = {}

        def done(_result, error):
            if error is not None:
                self.msg.setText(str(error))
                outcome["ok"] = False
                return
            self.reset()
            tab.saved(aid)
            outcome["ok"] = True

        if store.remote:
            self.msg.setText("서버에 저장하는 중이에요…")
        tab.run(fn, done)
        return outcome.get("ok", True)


# ---------- 펫 화면 ----------
class PetTab(QStackedWidget):
    """목록과 편집기를 바꿔 보여 줍니다.
    host: game(농장 읽기)과 animals_changed()(저장한 뒤 게임 쪽 동물 목록 맞추기)를 가진 창.
    store: 저장할 곳 (core.petfiles.PetStore 모양).
    width / list_h / queue_h: 화면 너비, 목록 높이, 편집기 대기열 높이 (디버그 창은 기본값, 콘텐츠 관리 창은 그 창 크기에 맞춤)."""

    def __init__(self, host, store, width=TAB_W, list_h=LIST_H, queue_h=QUEUE_H):
        super().__init__()
        self.host = host
        self.store = store
        self.pane_w, self.list_h, self.queue_h = width, list_h, queue_h
        self.busy = 0                   # 진행 중인 저장할 곳 일 수 (서버)
        self.selected = None            # 목록에서 고른 펫 id (걷기 미리보기 대상. 편집기에서는 고치는 펫)
        self.owns = False               # 이 탭이 켠 걷기 미리보기가 켜져 있음 (다른 창이 켠 것은 건드리지 않음)
        self.preview_btns = []          # 걷기 미리보기 단추 (목록 위 줄, 편집기 위 줄)
        self.setObjectName("clear")
        self.list = PetList(self)
        self.editor = PetEditor(self)
        self.addWidget(self.list)
        self.addWidget(self.editor)
        self._stale = True
        self.currentChanged.connect(lambda _i: self.on_selection_changed())
        ctl = self.ctl
        if ctl is not None:
            ctl.changed.connect(self._ctl_changed)
        self.sync_preview()

    # ----- 기본 화면에서 걸어 보기 (이슈 #34) -----
    @property
    def ctl(self):
        """걷기 미리보기를 맡는 Controller (host 가 없으면 None: 단추를 막음)"""
        return getattr(self.host, "ctl", None)

    def make_preview_button(self):
        btn = button(pet_preview.ON_TEXT, "ghost", lambda _=False: self.toggle_preview())
        self.preview_btns.append(btn)
        return btn

    def current_id(self):
        """미리보기 대상: 편집기면 고치는 펫(새 펫이면 None), 목록이면 고른 펫"""
        return self.editor.edit_id if self.editing() else self.selected

    def select(self, aid):
        """목록의 펫을 고릅니다. 걷기 미리보기가 켜져 있으면 이 펫으로 바꿉니다."""
        if aid == self.selected:
            return
        self.selected = aid
        self.list.mark_selected()
        self.on_selection_changed()

    def list_loaded(self, ids):
        """목록을 새로 그렸을 때: 고른 펫이 사라졌으면 미리보기를 끄고 첫 펫을 고름 (고른 게 없어도 첫 펫)"""
        if self.selected not in ids:
            self.end_preview()
            self.selected = ids[0] if ids else None
        self.list.mark_selected()
        self.sync_preview()

    def toggle_preview(self):
        ctl = self.ctl
        cur = self.current_id()
        if ctl is None or cur is None:
            return
        if self.owns and ctl.pet_pv == cur:
            self.end_preview()
        else:
            self.owns = ctl.preview_pet(cur)
        self.sync_preview()

    def on_selection_changed(self):
        """고른 펫(또는 편집기 열기·닫기)이 바뀜: 미리보기가 켜져 있으면 새로 고른 펫으로 바꾸고, 고른 펫이 없어지면 끔"""
        ctl = self.ctl
        if ctl is not None and self.owns and ctl.pet_pv != self.current_id():
            self.owns = ctl.preview_pet(self.current_id())
        self.sync_preview()

    def end_preview(self):
        """이 탭이 켠 걷기 미리보기를 끕니다 (창을 닫음, 탭을 떠남, 로그아웃·권한이 빠짐, 고른 펫이 사라짐)"""
        ctl = self.ctl
        if ctl is not None and self.owns:
            ctl.end_pet_preview()
        self.owns = False
        self.sync_preview()

    def _ctl_changed(self, kinds):
        if kinds & {"pet_preview", "animals", "all"}:
            if self.owns and self.ctl.pet_pv is None:
                self.owns = False                   # 밖에서 꺼짐 (다른 창이 바꿈, 목록에서 사라짐)
            self.sync_preview()

    def sync_preview(self):
        """단추 글자·켜짐·말풍선을 지금 상태에 맞춥니다 (편집기의 단추는 이미 있는 펫을 고칠 때만 보임)"""
        ctl = self.ctl
        cur = self.current_id()
        preview = ctl.pet_pv if ctl is not None else None
        ok, tip = pet_preview.button_state(cur, ANIMAL_BY_ID)
        text = pet_preview.button_text(preview, cur)
        for b in self.preview_btns:
            b.setText(text)
            b.setEnabled(ok and ctl is not None)
            set_tip(b, tip)
        self.editor.preview_btn.setVisible(self.editor.edit_id is not None)

    # ----- 저장할 곳 일 -----
    def run(self, fn, callback):
        """store 의 일을 돌립니다 (서버면 스레드). 그동안 버튼을 막습니다."""
        self.busy += 1
        self.sync_busy()

        def finish(result, error):
            self.busy = max(0, self.busy - 1)
            self.sync_busy()
            callback(result, error)

        run_job(self, self.store.remote, fn, finish)

    def sync_busy(self):
        on = not self.busy
        for b in (self.list.add_btn, self.list.reload_btn, self.editor.save_btn, self.editor.cancel_btn):
            b.setEnabled(on)
        self.list.scroll.setEnabled(on)

    def set_store(self, store):
        """저장할 곳을 바꿉니다 (다시 로그인한 경우 등). 편집 중이던 것은 버리고 목록으로."""
        if store is self.store:
            return
        self.store = store
        self.list.reload_btn.setVisible(store.remote)
        self.editor.reset()
        self.end_preview()                  # 로그인이 바뀜: 걷기 미리보기와 고른 펫을 버림
        self.selected = None
        self.list.mark_selected()
        self.setCurrentWidget(self.list)
        self.mark_stale()

    def editing(self):
        return self.currentWidget() is self.editor

    def mark_stale(self):
        """펫 목록이나 가진 동물이 바뀜: 다음 refresh 때 목록을 다시 그림"""
        self._stale = True

    def refresh(self):
        """목록이 바뀌었으면 다시 그립니다 (편집 중이면 목록으로 돌아올 때)."""
        if self._stale and not self.editing() and not self.list.loading:
            self._stale = False
            self.list.refresh()

    def reload(self):
        """[새로 고침]: 서버 목록을 다시 받음"""
        if self.busy:
            return
        self.mark_stale()
        self.refresh()

    def show_list(self):
        self.setCurrentWidget(self.list)
        self.refresh()

    def new_pet(self):
        if self.busy:
            return
        self.editor.open_new()
        self.setCurrentWidget(self.editor)

    def edit_pet(self, aid):
        if self.busy:
            return
        try:
            row = self.list.data.get(aid) if self.store.remote else self.store.get(aid)
            if row is None:
                raise PetError(f"'{aid}' 펫을 찾지 못했어요. 새로 고침 해 주세요")
            self.editor.open_edit(row)
        except PetError as e:
            self.tell("펫 수정", str(e))
            return
        self.setCurrentWidget(self.editor)

    def saved(self, aid):
        self.mark_stale()
        self.list.focus_id = aid
        self.setCurrentWidget(self.list)
        self.host.animals_changed()
        self.refresh()

    def delete_pet(self, aid):
        """로컬(디버그) 저장할 곳: 폴더를 휴지통으로 보내고 목록에서 뺌"""
        if self.busy:
            return False
        owned = self.host.game.farm["animals"].get(aid, 0)
        text = (f"'{aid}' 펫을 지울까요?\n폴더 resources/animals/{aid} 는 휴지통으로 가고 animals.json 에서 빠져요.")
        if owned:
            text += f"\n지금 저장 데이터에 이 펫이 {owned}마리 있어요. 목록에서 빠지면 보이지 않아요."
        if not self.ask("펫 삭제", text, danger=True):
            return False
        outcome = {}

        def done(_result, error):
            if error is not None:
                self.tell("펫 삭제", str(error))
                outcome["ok"] = False
                return
            self.mark_stale()
            self.host.animals_changed()
            self.refresh()
            outcome["ok"] = True

        self.run(lambda: self.store.delete(aid), done)
        return outcome.get("ok", True)

    def hide_pet(self, aid, hidden):
        """서버 저장할 곳: 숨기기(뽑기에서 빠지고 이미 가진 사람에게만 보임) / 다시 보이기"""
        if self.busy:
            return False
        if hidden:
            text = (f"'{aid}' 펫을 숨길까요?\n뽑기와 도감 전체 수에서 빠져요. 이미 가진 사람에게는 계속 보이고 걸어 다녀요.\n"
                    "나중에 [다시 보이기]로 되돌릴 수 있어요.")
            if not self.ask("펫 숨기기", text):
                return False
        outcome = {}

        def done(_result, error):
            if error is not None:
                self.tell("펫 숨기기" if hidden else "펫 다시 보이기", str(error))
                outcome["ok"] = False
                return
            self.mark_stale()
            self.list.focus_id = aid
            self.host.animals_changed()
            self.refresh()
            outcome["ok"] = True

        self.run(lambda: self.store.set_hidden(aid, hidden), done)
        return outcome.get("ok", True)

    def confirm_rename(self, old, new):
        owned = self.host.game.farm["animals"].get(old, 0)
        text = (f"코드값을 '{old}' 에서 '{new}' 로 바꿀까요?\n폴더와 파일 이름도 같이 바뀌어요.\n"
                f"저장 데이터에 있는 '{old}' 동물은 사라져요" + (f" (지금 {owned}마리)." if owned else "."))
        return self.ask("코드값 바꾸기", text, danger=True)

    # 확인 상자·안내 (테스트는 이 둘을 바꿔 끼움)
    def ask(self, title, text, danger=False):
        return confirm(self, title, text, title.split()[-1] if title.split() else "확인", danger=danger)

    def tell(self, title, text):
        """서버 오류 등 안내: 상자 없이 펫 탭 위 말풍선 (조금 길게)"""
        show_note(self, f"{title}: {text}", TELL_MS)
