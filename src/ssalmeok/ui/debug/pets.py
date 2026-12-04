"""쌀먹 디버그 - 펫 탭: 등록된 펫 목록(움직이는 미리보기)과 추가·수정 편집기(끌어다 놓기).
파일과 animals.json 을 고치는 일은 devtools/pets.py 가 하고, 여기서는 화면과 확인 상자만 맡습니다.
고친 뒤에는 DebugWindow.animals_changed 가 동물 목록을 다시 읽고 그림 캐시를 비운 뒤 모든 화면을 다시 그리게 합니다.

편집기:
- 대기열: GIF와 zip을 (여러 개도) 끌어다 놓거나 [파일 고르기]로 넣습니다. zip 은 임시 폴더에 풀고 편집기를 닫을 때 지웁니다.
- 모션 칸(걷기·멈춤·쉬기): 대기열 항목을 끌어다 넣고, 칸끼리 바꾸거나 대기열로 되돌립니다.
  파일 이름에 walk / idle / rest 같은 낱말이 있으면 처음부터 그 칸에 들어갑니다 (devtools.pets.guess_motion).
- 수정할 때는 칸에 '지금 파일'이 보이고, 새 GIF를 넣은 칸만 바뀝니다."""
import os
import shutil
import tempfile

from PySide6.QtCore import QFile, QMimeData, Qt, QTimer
from PySide6.QtGui import QDrag
from PySide6.QtWidgets import (QApplication, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLineEdit, QMessageBox,
                               QScrollArea, QStackedWidget, QVBoxLayout, QWidget)

from ssalmeok.core.animals import ANIMAL_DIR
from ssalmeok.devtools import pets
from ssalmeok.devtools.pets import MOTION_NAMES, MOTIONS, PetError
from ssalmeok.paths import resource_path
from ssalmeok.ui.debug.frames import Anim, gif_frames
from ssalmeok.ui.widgets.common import button, clear, label, set_tip
from ssalmeok.ui.widgets.popup import PopupWindow, modal
from ssalmeok.view.sprites import DEFAULT_PERIOD

ITEM_MIME = "application/x-ssalmeok-pet-item"      # 편집기 안에서 끄는 항목 (내용: 항목 키)
TAB_W = 620                     # 펫 탭 너비
LIST_H = 430                    # 목록 높이
PREVIEW = 56                    # 목록 미리보기 칸
TILE_PREVIEW = 48               # 대기열 항목 미리보기 칸
SLOT_PREVIEW = 64               # 모션 칸 미리보기
QUEUE_COLS = 6
QUEUE_H = 150


def animals_root():
    """펫 폴더. 소스로 실행할 때는 프로젝트의 resources/animals (테스트는 이 함수를 바꿔 임시 폴더로)."""
    return resource_path(ANIMAL_DIR)


def trash(path):
    """폴더를 휴지통으로 (성공하면 True)"""
    return bool(QFile.moveToTrash(path))


def _elide(text, n):
    return text if len(text) <= n else text[:n - 1] + "…"


def _gif_text(info):
    return f"{info['width']}×{info['height']} · {info['frames']}프레임"


def _polish(w):
    w.style().unpolish(w)
    w.style().polish(w)


# ---------- 목록 ----------
class PetList(QWidget):
    """등록된 펫 목록. 펫마다 세 모션의 움직이는 미리보기, 파일 크기, 이름·id·가중치, [수정] [삭제]."""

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
        self.add_btn = button("추가", "buy", lambda _=False: tab.new_pet())
        head.addWidget(self.add_btn)
        lay.addLayout(head)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setFixedSize(TAB_W, LIST_H)
        self.scroll.verticalScrollBar().setSingleStep(20)
        lay.addWidget(self.scroll)
        lay.addStretch(1)
        self.rows = {}                  # 펫 id -> 줄 위젯 (테스트·스크롤용)

    def refresh(self):
        content = clear(QWidget())
        vl = QVBoxLayout(content)
        vl.setContentsMargins(0, 0, 10, 0)
        vl.setSpacing(6)
        self.rows = {}
        try:
            rows = pets.pet_rows(animals_root())
        except PetError as e:
            rows = []
            vl.addWidget(label(str(e), "lgold"))
        owned = self.tab.dw.game.farm["animals"]
        for r in rows:
            w = self.make_row(r, owned.get(r["id"], 0))
            self.rows[r["id"]] = w
            vl.addWidget(w)
        vl.addStretch(1)
        self.count.setText(f"펫 {len(rows)}마리 · resources/animals")
        PopupWindow.swap(self.scroll, content)

    def make_row(self, r, owned):
        aid, files = r["id"], r["files"]
        fr = QFrame()
        fr.setObjectName("shoprow")
        hl = QHBoxLayout(fr)
        hl.setContentsMargins(8, 6, 8, 6)
        hl.setSpacing(8)
        assets = self.tab.dw.win.assets
        for m in MOTIONS:
            col = QVBoxLayout()
            col.setSpacing(2)
            anim = Anim(PREVIEW)
            path = files[m]
            if files["sheet"]:
                frames = assets.frames(aid, m, False)
                period = assets.period(aid, m) or DEFAULT_PERIOD[m]
                anim.set_frames(frames, [int(period * 1000)] * len(frames))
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
        info.addWidget(label(r["name"], "rname"))
        w = r["weight"]
        info.addWidget(label(f"{aid} · 가중치 {w}", "rdesc"))
        extra = f"보유 {owned}마리" if owned else "보유 없음"
        if files["sheet"]:
            extra += f" · 시트 그림 {pets.file_size_text(files['sheet'])}"
        info.addWidget(label(extra, "tiny"))
        info.addStretch(1)
        hl.addLayout(info, 1)
        btns = QVBoxLayout()
        btns.setSpacing(4)
        btns.addWidget(button("수정", "ghost", lambda _=False, a=aid: self.tab.edit_pet(a)))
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
        self.setFixedWidth(92)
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
        self.scroll.setFixedHeight(QUEUE_H)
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
            grid.addWidget(t, i // QUEUE_COLS, i % QUEUE_COLS, Qt.AlignLeft | Qt.AlignTop)
        grid.setColumnStretch(QUEUE_COLS, 1)
        grid.setRowStretch(len(keys) // QUEUE_COLS + 1, 1)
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
        self.setFixedWidth(196)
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
            frames = base.get("frames") or []
            self.anim.set_frames(frames, [int(DEFAULT_PERIOD[self.dest] * 1000)] * len(frames))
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
        self.setFixedWidth(TAB_W)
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
        self.title = label("", "ghead")
        lay.addWidget(self.title)
        self.queue = QueueArea(self)
        lay.addWidget(self.queue)
        slots = QHBoxLayout()
        slots.setSpacing(8)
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
            form.addWidget(ed, row, 1)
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
        row.addWidget(button("취소", "ghost", lambda _=False: self.cancel()))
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

    def open_new(self):
        self.reset()
        self.title.setText("새 펫")
        for ed in (self.name_ed, self.id_ed, self.weight_ed):
            ed.setText("")
        self.render()

    def open_edit(self, aid):
        self.reset()
        root = animals_root()
        doc = pets.load_json(root)
        it = doc.find(aid)
        if it is None:
            raise PetError(f"'{aid}' 펫이 animals.json 에 없어요")
        data = it["data"]
        self.edit_id = aid
        self.title.setText(f"펫 수정 - {aid}")
        self.name_ed.setText(str(data.get("name") or aid))
        self.id_ed.setText(aid)
        w = data.get("weight", 1)
        self.weight_ed.setText("" if w == 1 else str(w))
        files = pets.pet_files(root, aid)
        assets = self.tab.dw.win.assets
        for m in MOTIONS:
            if files["sheet"]:
                self.base[m] = {"sheet": files["sheet"], "frames": assets.frames(aid, m, False)}
            elif files[m]:
                try:
                    self.base[m] = {"path": files[m], "info": pets.gif_info(files[m])}
                except PetError:
                    self.base[m] = None
        self.render()

    def cancel(self):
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
        self.plan.setText(f"저장할 곳: resources/animals/{aid}/  " + ", ".join(parts))

    # ----- 저장 -----
    def sources(self):
        return {m: self.items[k]["path"] for m, k in self.board.placed().items()}

    def save(self):
        root = animals_root()
        aid = self.id_ed.text().strip()
        name = self.name_ed.text().strip()
        weight = self.weight_ed.text().strip()
        try:
            if self.edit_id is None:
                pets.add_pet(root, aid, name, weight, self.sources())
            else:
                if aid != self.edit_id and not self.tab.confirm_rename(self.edit_id, aid):
                    return False
                pets.update_pet(root, self.edit_id, aid, name, weight, self.sources())
        except PetError as e:
            self.msg.setText(str(e))
            return False
        self.reset()
        self.tab.saved(aid)
        return True


# ---------- 펫 탭 ----------
class PetTab(QStackedWidget):
    """목록과 편집기를 바꿔 보여 줍니다."""

    def __init__(self, dw):
        super().__init__()
        self.dw = dw                    # DebugWindow
        self.setObjectName("clear")
        self.list = PetList(self)
        self.editor = PetEditor(self)
        self.addWidget(self.list)
        self.addWidget(self.editor)
        self._stale = True

    def editing(self):
        return self.currentWidget() is self.editor

    def mark_stale(self):
        """펫 목록이나 가진 동물이 바뀜: 다음 refresh 때 목록을 다시 그림"""
        self._stale = True

    def refresh(self):
        """목록이 바뀌었으면 다시 그립니다 (편집 중이면 목록으로 돌아올 때)."""
        if self._stale and not self.editing():
            self._stale = False
            self.list.refresh()

    def show_list(self):
        self.setCurrentWidget(self.list)
        self.refresh()

    def new_pet(self):
        self.editor.open_new()
        self.setCurrentWidget(self.editor)

    def edit_pet(self, aid):
        try:
            self.editor.open_edit(aid)
        except PetError as e:
            self.tell("펫 수정", str(e))
            return
        self.setCurrentWidget(self.editor)

    def saved(self, aid):
        self.mark_stale()
        self.setCurrentWidget(self.list)
        self.dw.animals_changed()
        self.refresh()
        row = self.list.rows.get(aid)
        if row is not None:
            QTimer.singleShot(0, lambda: self.list.scroll.ensureWidgetVisible(row))

    def delete_pet(self, aid):
        owned = self.dw.game.farm["animals"].get(aid, 0)
        text = (f"'{aid}' 펫을 지울까요?\n폴더 resources/animals/{aid} 는 휴지통으로 가고 animals.json 에서 빠져요.")
        if owned:
            text += f"\n지금 저장 데이터에 이 펫이 {owned}마리 있어요. 목록에서 빠지면 보이지 않아요."
        if not self.ask("펫 삭제", text):
            return False
        try:
            pets.delete_pet(animals_root(), aid, trash)
        except PetError as e:
            self.tell("펫 삭제", str(e))
            return False
        self.mark_stale()
        self.dw.animals_changed()
        self.refresh()
        return True

    def confirm_rename(self, old, new):
        owned = self.dw.game.farm["animals"].get(old, 0)
        text = (f"코드값을 '{old}' 에서 '{new}' 로 바꿀까요?\n폴더와 파일 이름도 같이 바뀌어요.\n"
                f"저장 데이터에 있는 '{old}' 동물은 사라져요" + (f" (지금 {owned}마리)." if owned else "."))
        return self.ask("코드값 바꾸기", text)

    # 확인 상자 (테스트는 이 둘을 바꿔 끼움)
    def ask(self, title, text):
        with modal():
            return QMessageBox.question(self, title, text) == QMessageBox.Yes

    def tell(self, title, text):
        with modal():
            QMessageBox.warning(self, title, text)

