"""쌀먹 Qt - 콘텐츠 관리 창의 편집기 (스킨·효과·글꼴·작물·테두리 하나를 새로 만들거나 고침). 테두리는 팔지 않아 가격 칸이 없음.
글자와 규칙(입력 칸 <-> 정보, 검사, 보낼 파일, 버튼을 켤지)은 view/content_admin.py 에 있고, 여기는 화면만 맡습니다.
서버 일(저장, 숨기기)은 창(host, window.py)이 스레드에서 하고 끝나면 목록으로 돌아갑니다.

- 칸을 고칠 때마다 바로 검사해서 문제 글을 아래에 보여 주고, 문제가 있으면 [저장]을 끕니다.
- 그림·글꼴 칸: 파일을 끌어다 놓거나 [파일 고르기]. 넣자마자 크기·모양을 검사해 칸 아래에 문제 글을 보여 주고 미리보기를 그립니다
  (시트는 첫 프레임, 작은 작물 그림은 정수 배로 또렷하게). 글꼴 파일은 이 프로그램에 등록해 보고 글꼴 이름(family)을 읽어 채웁니다.
- 작물 이름은 한 번 정하면 바꿀 수 없어서 있던 작물이면 이름 칸을 잠급니다. 코드값(id)도 만든 뒤에는 바꿀 수 없습니다.
- 있던 항목의 가격을 바꾸면 저장 전에 한 번 묻습니다. [숨기기]를 누를 때도 한 번 묻습니다.
- 맨 아래 '적용 시각'에서 저장·숨기기가 모든 앱에 적용될 시각을 고릅니다 (끄면 2분 뒤, 이미 예약 중이면 그 시각 그대로).
  예약 중인 항목은 제목 옆 표시와 이 칸에 바뀌는 시각을 보여 줍니다."""
import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractSpinBox, QColorDialog, QDoubleSpinBox, QFileDialog, QFrame, QGridLayout,
                               QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea, QSpinBox, QVBoxLayout,
                               QWidget)

from ssalmeok.core import content as C
from ssalmeok.core.balance.levels import LEVELS
from ssalmeok.ui.theme.consts import CONTENT_LIST_H, CONTENT_W
from ssalmeok.ui.theme.style import font_css, register_font_file
from ssalmeok.ui.widgets.common import button, clear, label, set_tip
from ssalmeok.ui.widgets.popup import PopupWindow, modal
from ssalmeok.net import policy as net_policy
from ssalmeok.ui.widgets.rows import Switch
from ssalmeok.ui.widgets.when import WhenPicker
from ssalmeok.ui.windows.content.previews import frame_fit, image_fit, sheet_thumb, skin_thumb
from ssalmeok.view import admin as AD
from ssalmeok.view import content_admin as A

EDITOR_HEAD_H = 28              # 편집기 제목 줄
EDITOR_ERR_H = 54               # 문제 글 칸 (세 줄 + 나머지 수)
EDITOR_BAR_H = 34               # 아래 버튼 줄
EDITOR_H = CONTENT_LIST_H - EDITOR_HEAD_H - EDITOR_ERR_H - EDITOR_BAR_H     # 입력 칸 스크롤 높이
NORMAL_PREVIEW = (252, 100)     # 기본 화면 그림 미리보기 (1008x400 의 1/4)
MINI_PREVIEW = (100, 100)
CROP_PREVIEW = 64
FRAME_PREVIEW = (231, 120)      # 테두리 그림 미리보기 (462x240 의 1/2)
FRAME_THUMB_PREVIEW = C.FRAME_THUMB     # 테두리 도감 그림 미리보기 (도감에 보이는 크기 그대로)
FIELD_W = 220                   # 글자 입력 칸 너비
NUM_W = 110                     # 숫자 입력 칸 너비
COLOR_BTN = (96, 24)
COLOR_COL_W = 180               # 색 칸 한 열 너비
STEP_NAMES = ("씨앗 → 새싹", "새싹 → 자라는 중", "자라는 중 → 수확")
FILE_FILTERS = {"font": "글꼴 파일 (*.ttf *.otf);;모든 파일 (*)"}
PNG_FILTER = "PNG 그림 (*.png);;모든 파일 (*)"


class NumBox(QSpinBox):
    """정수 칸 (위아래 화살표 없이 숫자를 적음). 휠은 스크롤로 넘김 (지나가다 값이 바뀌지 않게)"""

    def __init__(self, lo, hi, value):
        super().__init__()
        self.setRange(lo, hi)
        self.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.setAlignment(Qt.AlignRight)
        self.setFixedWidth(NUM_W)
        self.setValue(value)

    def wheelEvent(self, e):
        e.ignore()


class ScaleBox(QDoubleSpinBox):
    """글꼴 크기 배율 칸 (0.5 ~ 2, 0.05씩)"""

    def __init__(self, value):
        super().__init__()
        self.setRange(*C.SCALE_RANGE)
        self.setDecimals(2)
        self.setSingleStep(0.05)
        self.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.setAlignment(Qt.AlignRight)
        self.setFixedWidth(NUM_W)
        self.setValue(value)

    def wheelEvent(self, e):
        e.ignore()


def _contrast(hex_color):
    c = QColor(hex_color)
    if not c.isValid():
        return "#000000"
    return "#000000" if (c.red() * 299 + c.green() * 587 + c.blue() * 114) / 1000 > 140 else "#ffffff"


class ColorButton(QPushButton):
    """색 하나: 견본과 #rrggbb 글자. 누르면 색 고르기 상자"""

    def __init__(self, key, value, on_pick):
        super().__init__()
        self.key = key
        self.on_pick = on_pick
        self.value = value
        self.setObjectName("colorbtn")
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setFixedSize(*COLOR_BTN)
        self.clicked.connect(lambda _=False: self.pick())
        self.set_color(value)

    def set_color(self, value):
        self.value = value
        self.setText(value)
        ok = QColor(value).isValid()
        bg = value if ok else "#000000"
        self.setStyleSheet(f"QPushButton#colorbtn {{ background: {bg}; color: {_contrast(bg)}; "
                           f"border: 1px solid #808080; border-radius: 4px; padding: 0; }}"
                           f"QPushButton#colorbtn:hover {{ border: 2px solid {_contrast(bg)}; }}")

    def pick(self):
        with modal():
            c = QColorDialog.getColor(QColor(self.value), self.window(), f"{A.COLOR_NAMES[self.key]} 색 고르기")
        if c.isValid():
            self.on_pick(self.key, c.name())


class SlotBox(QFrame):
    """그림·글꼴 칸 하나. 파일을 끌어다 놓거나 [파일 고르기], 고를 수 있는 칸이면 [비우기]."""

    def __init__(self, editor, slot):
        super().__init__()
        self.editor = editor
        self.slot = slot
        kind = editor.kind
        self.setObjectName("dslot")
        self.setAcceptDrops(True)
        vl = QVBoxLayout(self)
        vl.setContentsMargins(8, 6, 8, 8)
        vl.setSpacing(4)
        head = QHBoxLayout()
        head.addWidget(label(A.slot_title(kind, slot), "hdr"))
        head.addStretch(1)
        self.pick_btn = button("파일 고르기", "ghost", lambda _=False: editor.pick_file(slot))
        head.addWidget(self.pick_btn)
        self.clear_btn = button("비우기", "ghost", lambda _=False: editor.clear_slot(slot))
        head.addWidget(self.clear_btn)
        vl.addLayout(head)
        self.clear_btn.setVisible(A.can_clear(kind, slot))     # 칸에 붙인 뒤에 (부모 없을 때 보이면 잠깐 따로 창이 뜸, 이슈 #202)
        row = QHBoxLayout()
        row.setSpacing(10)
        if kind == "crop":
            size = (CROP_PREVIEW, CROP_PREVIEW)
        elif kind == "frame":
            size = (FRAME_THUMB_PREVIEW, FRAME_THUMB_PREVIEW) if slot == "thumb" else FRAME_PREVIEW
        elif kind == "font":
            size = (0, 0)
        else:
            size = NORMAL_PREVIEW if slot == "normal" else MINI_PREVIEW
        self.preview = QLabel()
        self.preview.setObjectName("clear")
        self.preview.setAlignment(Qt.AlignCenter)
        if size[0]:
            self.preview.setFixedSize(*size)
            row.addWidget(self.preview, 0, Qt.AlignTop)
        else:
            self.preview.hide()
        col = QVBoxLayout()
        col.setSpacing(2)
        self.file_lbl = label("", "ltext")
        self.file_lbl.setWordWrap(True)
        self.file_lbl.setTextFormat(Qt.PlainText)
        col.addWidget(self.file_lbl)
        self.info_lbl = label("", "tiny")
        col.addWidget(self.info_lbl)
        rule = label(A.slot_rule(kind, slot), "tiny")
        rule.setWordWrap(True)
        col.addWidget(rule)
        self.error_lbl = label("", "lgold")
        self.error_lbl.setWordWrap(True)
        self.error_lbl.setTextFormat(Qt.PlainText)
        col.addWidget(self.error_lbl)
        col.addStretch(1)
        row.addLayout(col, 1)
        vl.addLayout(row)
        self.refresh()

    def refresh(self):
        ed = self.editor
        st = ed.slots[self.slot]
        path = A.slot_file(st)
        if st.get("new"):
            self.file_lbl.setText(f"새 파일: {os.path.basename(st['new'])}")
        elif path:
            self.file_lbl.setText(f"지금 파일: {os.path.basename(path)}")
        elif st.get("cleared"):
            self.file_lbl.setText("비웠어요 (저장하면 서버에서도 빠져요)" if ed.row and ed.row.get("server") else "비어 있어요")
        else:
            self.file_lbl.setText("비어 있어요 · " + A.DROP_HINT)
        self.info_lbl.setText(A.slot_desc(ed.kind, self.slot, st.get("info")) if path else "")
        self.error_lbl.setText(st.get("error") or "")
        self.error_lbl.setVisible(bool(st.get("error")))
        self.clear_btn.setEnabled(A.can_clear(ed.kind, self.slot) and bool(path))
        if self.preview.isHidden():
            return
        pm = None
        if path and not st.get("error"):
            if ed.kind == "crop":
                pm = image_fit(path, CROP_PREVIEW)
            elif ed.kind == "frame":
                pm = frame_fit(path, self.preview.width(), self.preview.height())
            else:
                w, h = self.preview.width(), self.preview.height()
                pm = sheet_thumb(path, self.slot, w, h, ed.host.win.bg, ed.form.get("thumb_frame", 1))
        if pm is None:
            self.preview.clear()
            self.preview.setText("그림 없음")
        else:
            self.preview.setPixmap(pm)

    # ----- 끌어다 놓기 -----
    def _paths(self, md):
        return [u.toLocalFile() for u in md.urls() if u.isLocalFile()] if md.hasUrls() else []

    def set_hot(self, on):
        self.setProperty("hot", "true" if on else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def dragEnterEvent(self, e):
        if self._paths(e.mimeData()) and not self.editor.host.busy():
            e.setDropAction(Qt.CopyAction)          # 바깥 파일은 늘 복사로 (원본이 옮겨지지 않게)
            e.accept()
            self.set_hot(True)
        else:
            e.ignore()

    def dragMoveEvent(self, e):
        if self._paths(e.mimeData()):
            e.setDropAction(Qt.CopyAction)
            e.accept()

    def dragLeaveEvent(self, e):
        self.set_hot(False)

    def dropEvent(self, e):
        self.set_hot(False)
        paths = self._paths(e.mimeData())
        if paths:
            e.setDropAction(Qt.CopyAction)
            e.accept()
            self.editor.set_file(self.slot, paths[0])


class LevelsTable(QWidget):
    """작물 레벨표: 줄마다 [수확 코인] [올리는 비용] [✕], 아래 [줄 더하기]. 첫 줄의 올리는 비용은 늘 0"""

    def __init__(self, editor):
        super().__init__()
        self.editor = editor
        self.setObjectName("clear")
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.inner = None
        self.edits = []                 # 줄마다 (코인 칸, 비용 칸)
        self.render()

    @property
    def rows(self):
        return self.editor.form["levels"]

    def render(self):
        if self.inner is not None:
            self.lay.removeWidget(self.inner)
            self.inner.hide()
            self.inner.deleteLater()
        inner = clear(QWidget())
        g = QGridLayout(inner)
        g.setContentsMargins(0, 0, 0, 0)
        g.setHorizontalSpacing(8)
        g.setVerticalSpacing(4)
        for c, text in enumerate(("레벨", "수확 코인", "올리는 비용")):
            g.addWidget(label(text, "tiny"), 0, c)
        self.edits = []
        only = len(self.rows) <= 1
        for i, (coin, cost) in enumerate(self.rows):
            g.addWidget(label(f"Lv.{i + 1}", "ltext"), i + 1, 0)
            ce = self._edit(coin, i, 0)
            ke = self._edit("0" if i == 0 else cost, i, 1)
            if i == 0:
                ke.setReadOnly(True)
                set_tip(ke, "레벨 1 의 올리는 비용은 늘 0 이에요")
                self.rows[0][1] = "0"
            g.addWidget(ce, i + 1, 1)
            g.addWidget(ke, i + 1, 2)
            rm = button("✕", "xbtn", lambda _=False, i=i: self.remove(i))
            rm.setEnabled(not only)
            set_tip(rm, "이 줄 빼기")
            g.addWidget(rm, i + 1, 3)
            self.edits.append((ce, ke))
        add = button("줄 더하기", "ghost", lambda _=False: self.add())
        add.setEnabled(len(self.rows) < C.MAX_LEVELS)
        g.addWidget(add, len(self.rows) + 1, 1)
        g.setColumnStretch(4, 1)
        self.inner = inner
        self.lay.addWidget(inner)

    def _edit(self, text, i, j):
        ed = QLineEdit(text)
        ed.setFixedWidth(NUM_W)
        ed.setAlignment(Qt.AlignRight)
        ed.setAcceptDrops(False)
        ed.textChanged.connect(lambda t, i=i, j=j: self.set_cell(i, j, t))
        return ed

    def set_cell(self, i, j, text):
        if i < len(self.rows):
            self.rows[i][j] = text
            self.editor.changed()

    def add(self):
        if len(self.rows) >= C.MAX_LEVELS:
            return
        last = self.rows[-1] if self.rows else ["", "0"]
        self.rows.append([last[0], ""])
        self.render()
        self.editor.changed()

    def remove(self, i):
        if len(self.rows) <= 1 or not 0 <= i < len(self.rows):
            return
        del self.rows[i]
        if i == 0:
            self.rows[0][1] = "0"
        self.render()
        self.editor.changed()


class ContentEditor(QWidget):
    """편집기 화면. host: 콘텐츠 관리 창 (store·run·busy·confirm·rows_of·save_item·set_hidden·show_list)"""

    def __init__(self, host):
        super().__init__()
        self.host = host
        self.setObjectName("clear")
        self.kind = None
        self.row = None                 # 고치는 목록 줄 (새 항목이면 None)
        self.form = {}                  # 칸 값 (view.content_admin.form_from_data 모양)
        self.slots = {}                 # 칸 이름 -> view.content_admin.slot_state
        self.boxes = {}                 # 칸 이름 -> SlotBox
        self.colors = {}                # 색 키 -> ColorButton
        self.clean, self.problems = {}, []
        self.server_errors = []         # 마지막 저장·숨기기에서 서버가 알려 준 문제 (칸을 고치면 지움)
        self.fields = {}                # 입력 칸 (테스트·다시 그리기용)
        self.picker = None              # 적용 시각 고르기 (WhenPicker, build 가 만듦)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        head = QHBoxLayout()
        self.title = label("", "ghead")
        head.addWidget(self.title)
        head.addStretch(1)
        self.badge = label("", "hot9")
        head.addWidget(self.badge)
        headw = clear(QWidget())
        headw.setLayout(head)
        headw.setFixedHeight(EDITOR_HEAD_H)
        head.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(headw)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setFixedSize(CONTENT_W, EDITOR_H)
        self.scroll.verticalScrollBar().setSingleStep(10)
        lay.addWidget(self.scroll)
        self.errors = label("", "lgold")
        self.errors.setWordWrap(True)
        self.errors.setTextFormat(Qt.PlainText)
        self.errors.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.errors.setFixedSize(CONTENT_W, EDITOR_ERR_H)
        lay.addWidget(self.errors)
        bar = QHBoxLayout()
        bar.setContentsMargins(0, 0, 0, 0)
        bar.setSpacing(6)
        self.hide_btn = button(A.HIDE_TEXT, "ghost", lambda _=False: self.toggle_hidden())
        bar.addWidget(self.hide_btn)
        self.hide_why = label("", "tiny")
        self.hide_why.setWordWrap(True)
        self.hide_why.setMaximumWidth(220)
        bar.addWidget(self.hide_why)
        bar.addStretch(1)
        self.status = label("", "lsub")
        bar.addWidget(self.status)
        self.back_btn = button("목록으로", "ghost", lambda _=False: self.cancel())
        bar.addWidget(self.back_btn)
        self.save_btn = button(A.SAVE_TEXT, "buy", lambda _=False: self.save())
        bar.addWidget(self.save_btn)
        barw = clear(QWidget())
        barw.setLayout(bar)
        barw.setFixedHeight(EDITOR_BAR_H)
        lay.addWidget(barw)

    # ----- 열기 -----
    def open(self, kind, row):
        """row: 목록 줄 (view.content_admin.make_row 모양), 새로 만들면 None"""
        self.kind, self.row = kind, row
        data = row["data"] if row else A.new_data(kind)
        self.form = A.form_from_data(kind, data)
        self.slots = {}
        for s in C.SLOTS[kind]:
            st = A.slot_state(row["files"].get(s) if row else None)
            if st["path"]:
                st["info"], st["error"] = A.check_slot(kind, s, st["path"])
            self.slots[s] = st
        if kind == "font" and row and self.slots["font"]["path"] and not self.slots["font"]["error"]:
            register_font_file(self.slots["font"]["path"])           # 미리보기에 쓰게 (이미 등록했으면 그대로)
        self.server_errors = []
        self.status.setText("")
        self.title.setText(A.editor_title(kind, row))
        self.badge.setText(" · ".join(A.badges(row)) if row else "")
        PopupWindow.swap(self.scroll, self.build(), keep=0)
        self.update_previews()
        self.recheck()

    def build(self):
        kind, row = self.kind, self.row
        self.fields, self.boxes, self.colors = {}, {}, {}
        body = clear(QWidget())
        bl = QVBoxLayout(body)
        bl.setContentsMargins(0, 0, 12, 6)
        bl.setSpacing(8)
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(4)
        grid.setColumnStretch(2, 1)
        self._grid, self._r = grid, 0
        iid = self.line("id", row["id"] if row else "", A.ID_HINT)
        if row:
            iid.setReadOnly(True)
        self.add_field("코드값", iid, A.ID_FIXED if row else A.ID_HINT)
        name = self.line("name", self.form["name"], "화면에 보일 이름")
        if kind == "crop" and row is not None:
            name.setReadOnly(True)                          # 작물 이름은 저장 기록의 열쇠
            self.add_field("이름", name, A.NAME_LOCKED)
        else:
            self.add_field("이름", name)
        if "price" in self.form:                            # 테두리는 팔지 않아 가격 칸이 없음 (이슈 #222)
            price = self.line("price", self.form["price"], "0 이면 무료", NUM_W)
            price.setAlignment(Qt.AlignRight)
            self.add_field("가격", price, "코인", inline=True)
        if "rent_price" in self.form:                       # 스킨·효과: 기간제 값 (이슈 #159)
            rent = self.line("rent_price", self.form["rent_price"], "0 이면 기간제 없음", NUM_W)
            rent.setAlignment(Qt.AlignRight)
            self.add_field("기간제 가격", rent, A.RENT_HINT, inline=True)
        if "thumb_frame" in self.form:                      # 스킨·효과: 목록·도감 썸네일에 쓸 시트 프레임 (이슈 #209)
            thumb = NumBox(1, C.THUMB_FRAME_MAX, self.form["thumb_frame"])
            thumb.valueChanged.connect(lambda v: self.set_form("thumb_frame", v))
            self.fields["thumb_frame"] = thumb
            self.add_field("썸네일 프레임", thumb, A.THUMB_HINT, inline=True)
        if kind == "effect":
            fps = NumBox(*C.FPS_RANGE, self.form["fps"])
            fps.valueChanged.connect(lambda v: self.set_form("fps", v))
            self.fields["fps"] = fps
            self.add_field("초당 프레임", fps, f"{C.FPS_RANGE[0]}~{C.FPS_RANGE[1]} (그림이 바뀌는 빠르기)", inline=True)
        elif kind == "font":
            fam = self.line("family", self.form["family"], "글꼴 파일을 넣으면 채워져요")
            fam.setReadOnly(True)
            self.add_field("글꼴 이름", fam, "파일 안의 이름 (파일에서 읽음)")
            px = self.line("pixel", self.form["pixel"], "(없음)", NUM_W)
            px.setAlignment(Qt.AlignRight)
            self.add_field("도트 크기", px, f"도트 글꼴일 때만 원래 크기 {C.PIXEL_RANGE[0]}~{C.PIXEL_RANGE[1]}px "
                                          "(보통 글꼴은 비워 둬요)", inline=True)
            sc = ScaleBox(self.form["scale"])
            sc.valueChanged.connect(lambda v: self.set_form("scale", round(v, 2)))
            self.fields["scale"] = sc
            self.add_field("크기 배율", sc, f"{C.SCALE_RANGE[0]}~{C.SCALE_RANGE[1]:g} (1이 보통)", inline=True)
            self.bold = Switch(self.host.ctl, self.form["bold"], self.set_bold)
            self.fields["bold"] = self.bold
            self.add_field("굵게", self.bold, "모든 글자를 굵게", inline=True)
        elif kind == "crop":
            unlock = NumBox(1, len(LEVELS), self.form["unlock"])
            unlock.valueChanged.connect(lambda v: self.set_form("unlock", v))
            self.fields["unlock"] = unlock
            self.add_field("해금 레벨", unlock, "이 레벨이 되면 상점에 나와요", inline=True)
        bl.addLayout(grid)
        if kind == "skin":
            self.section(bl, "색", "버튼을 눌러 색을 골라요")
            cg = QGridLayout()
            cg.setHorizontalSpacing(12)
            cg.setVerticalSpacing(2)
            for i, k in enumerate(C.COLOR_KEYS):
                r, c = divmod(i, 3)
                cg.addWidget(label(f"{A.COLOR_NAMES[k]} ({k})", "tiny", None, COLOR_COL_W), r * 2, c)
                b = ColorButton(k, self.form["colors"][k], self.set_color)
                self.colors[k] = b
                cg.addWidget(b, r * 2 + 1, c)
            cg.setColumnStretch(3, 1)
            bl.addLayout(cg)
            self.section(bl, "미리보기", "기본 화면 그림이 있으면 그 첫 프레임, 없으면 색으로 그린 모습")
            self.sample = QLabel()
            self.sample.setObjectName("clear")
            self.sample.setFixedSize(*NORMAL_PREVIEW)
            bl.addWidget(self.sample)
        elif kind == "font":
            self.section(bl, "미리보기")
            self.sample = QLabel(A.FONT_SAMPLE)
            self.sample.setObjectName("fontsample")
            self.sample.setFixedHeight(44)
            bl.addWidget(self.sample)
        elif kind == "crop":
            self.section(bl, "자라는 데 필요한 타자 수", "단계마다 새로 쳐야 하는 수 (양의 정수)")
            sg = QHBoxLayout()
            sg.setSpacing(10)
            for i, name_ in enumerate(STEP_NAMES):
                col = QVBoxLayout()
                col.setSpacing(2)
                col.addWidget(label(name_, "tiny"))
                ed = self.line(f"step{i}", self.form["steps"][i], "", NUM_W,
                               on_change=lambda t, i=i: self.set_step(i, t))
                ed.setAlignment(Qt.AlignRight)
                col.addWidget(ed)
                sg.addLayout(col)
            sg.addStretch(1)
            bl.addLayout(sg)
            self.section(bl, "레벨표", "수확 코인과 다음 레벨로 올리는 비용 (레벨 1 의 비용은 0)")
            self.levels = LevelsTable(self)
            bl.addWidget(self.levels)
        self.section(bl, "글꼴 파일" if kind == "font" else "그림")
        for s in C.SLOTS[kind]:
            box = SlotBox(self, s)
            self.boxes[s] = box
            bl.addWidget(box)
        self.section(bl, AD.AT_HEAD, AD.AT_DESC)
        pending = row is not None and A.is_pending(row)
        if pending:
            pend = label(f"{A.pending_note(row)}. 시각을 정하지 않으면 이 예약 시각을 그대로 써요.", "lgold")
            pend.setWordWrap(True)
            bl.addWidget(pend)
        self.picker = WhenPicker(self.host.ctl)
        self.picker.changed.connect(self.changed)
        bl.addWidget(self.picker)
        if not pending:                                 # 예약 중이면 위 안내가 대신함 ('2분 뒤'가 아님)
            hint = label(AD.AT_DEFAULT, "tiny")
            hint.setWordWrap(True)
            bl.addWidget(hint)
        bl.addStretch(1)
        return body

    def line(self, key, text, placeholder="", width=FIELD_W, on_change=None):
        """글자 입력 칸. 고칠 때마다 form[key] 를 바꾸고 다시 검사 (on_change 를 주면 그것을 부름, 코드값은 form 밖)"""
        ed = QLineEdit(str(text))
        ed.setPlaceholderText(placeholder)
        ed.setFixedWidth(width)
        ed.setAcceptDrops(False)                        # 파일을 놓아도 글자가 들어가지 않게
        if on_change is not None:
            ed.textChanged.connect(on_change)
        elif key == "id":
            ed.textChanged.connect(lambda _t: self.changed())
        else:
            ed.textChanged.connect(lambda t, k=key: self.set_form(k, t))
        self.fields[key] = ed
        return ed

    def add_field(self, text, widget, hint=None, inline=False):
        """이름 | 입력 칸 한 줄. hint: 칸 아래 작은 안내 (inline 이면 칸 바로 오른쪽)"""
        g, r = self._grid, self._r
        g.addWidget(label(text, "ltext"), r, 0, Qt.AlignLeft | Qt.AlignVCenter)
        if hint and inline:
            box = clear(QWidget())
            hl = QHBoxLayout(box)
            hl.setContentsMargins(0, 0, 0, 0)
            hl.setSpacing(8)
            hl.addWidget(widget)
            hl.addWidget(label(hint, "tiny"))
            hl.addStretch(1)
            g.addWidget(box, r, 1, 1, 2)
            self._r += 1
            return
        g.addWidget(widget, r, 1, Qt.AlignLeft)
        if hint:
            h = label(hint, "tiny")
            h.setWordWrap(True)
            g.addWidget(h, r + 1, 1, 1, 2)
            self._r += 1
        self._r += 1

    @staticmethod
    def section(lay, text, desc=None):
        lay.addSpacing(4)
        lay.addWidget(label(text, "hdr"))
        if desc:
            d = label(desc, "tiny")
            d.setWordWrap(True)
            lay.addWidget(d)

    # ----- 칸 값 -----
    def item_id(self):
        ed = self.fields.get("id")
        return ed.text().strip() if ed is not None else ""

    def set_form(self, key, value):
        self.form[key] = value
        if key in ("pixel", "scale"):
            self.update_previews()
        elif key == "thumb_frame":                          # 시트 그림 미리보기와 스킨 견본이 그 프레임으로 바뀜
            for box in self.boxes.values():
                box.refresh()
            self.update_previews()
        self.changed()

    def set_step(self, i, text):
        self.form["steps"][i] = text
        self.changed()

    def set_bold(self, on):
        self.form["bold"] = bool(on)
        self.bold.on = bool(on)
        self.bold.update()
        self.update_previews()
        self.changed()

    def set_color(self, key, value):
        """색 하나를 바꿈 (색 고르기 상자, 테스트)"""
        self.form["colors"][key] = value
        b = self.colors.get(key)
        if b is not None:
            b.set_color(value)
        self.update_previews()
        self.changed()

    def changed(self):
        self.server_errors = []
        self.recheck()

    # ----- 그림·글꼴 칸 -----
    def pick_file(self, slot):
        """[파일 고르기]: 끌어다 놓기를 못 할 때"""
        if self.host.busy():
            return
        with modal():
            path, _ = QFileDialog.getOpenFileName(self, f"{C.SLOT_NAMES[slot]} 고르기", "",
                                                  FILE_FILTERS.get(self.kind, PNG_FILTER))
        if path:
            self.set_file(slot, path)

    def set_file(self, slot, path):
        """칸에 새 파일을 넣고 바로 검사합니다. 글꼴이면 등록해 보고 글꼴 이름을 채웁니다."""
        if slot not in self.slots:
            return
        info, err = A.check_slot(self.kind, slot, path)
        st = self.slots[slot]
        st.update(new=path, cleared=False, info=info, error=err)
        if self.kind == "font" and not err:
            family = register_font_file(path)
            if not family:
                st["error"] = A.FONT_UNREADABLE
            else:
                self.form["family"] = family
                self.fields["family"].setText(family)
        self.boxes[slot].refresh()
        self.update_previews()
        self.changed()

    def clear_slot(self, slot):
        if slot not in self.slots or not A.can_clear(self.kind, slot):
            return
        self.slots[slot].update(new=None, cleared=True, info=None, error=None)
        self.boxes[slot].refresh()
        self.update_previews()
        self.changed()

    def update_previews(self):
        if self.kind == "skin" and hasattr(self, "sample"):
            st = self.slots.get("normal") or {}
            path = None if st.get("error") else A.slot_file(st)
            self.sample.setPixmap(skin_thumb(self.form["colors"], path, *NORMAL_PREVIEW,
                                             frame=self.form.get("thumb_frame", 1)))
        elif self.kind == "font" and hasattr(self, "sample"):
            fam = self.form.get("family") or ""
            spec = A.font_preview_spec(fam, self.form.get("pixel"), self.form.get("scale"), self.form.get("bold"), 16)
            self.sample.setStyleSheet(f"QLabel#fontsample {{ color: {self.host.colors()['TEXT']}; {font_css(spec)} }}"
                                      if fam else "")

    # ----- 검사·버튼 -----
    def recheck(self):
        if self.kind is None:
            return
        rows = [r for r in self.host.rows_of(self.kind) if not self.row or r["id"] != self.row["id"]]
        self.clean, self.problems = A.check(self.kind, self.item_id(), self.form, self.slots, self.row is None, rows)
        when = AD.at_problem(self.at(), net_policy.server_now())
        if when:
            self.problems = list(self.problems) + [when]
        shown = self.server_errors or self.problems
        self.errors.setText(A.errors_text(shown))
        busy = self.host.busy()
        ok, why = A.save_state(self.problems, busy)
        self.save_btn.setEnabled(ok)
        set_tip(self.save_btn, why)
        text, enabled, why = A.hide_state(self.kind, self.row)
        self.hide_btn.setText(text)
        self.hide_btn.setEnabled(enabled and not busy)
        self.hide_why.setText(why)
        self.back_btn.setEnabled(not busy)
        for box in self.boxes.values():
            box.pick_btn.setEnabled(not busy)

    def at(self):
        """고른 적용 시각 (epoch 초) 또는 None (서버가 정함)"""
        return self.picker.value() if self.picker is not None else None

    def show_server_errors(self, lines):
        self.server_errors = list(lines)
        self.status.setText("")
        self.recheck()

    def set_status(self, text):
        self.status.setText(text)

    # ----- 동작 -----
    def save(self):
        """[저장]: 검사 → (있던 항목의 가격을 바꾸면 한 번 묻기) → 서버에 저장 (창이 스레드에서). 시작했으면 True"""
        if self.kind is None or self.host.busy():
            return False
        self.recheck()
        if self.problems:
            return False
        ask = A.price_confirm(self.row, self.clean)
        if ask and not self.host.confirm("가격 바꾸기", ask, "바꾸기"):
            return False
        files = A.files_to_send(self.kind, self.row, self.slots)
        self.server_errors = []
        self.set_status(A.SAVING)
        return self.host.save_item(self.kind, self.item_id(), dict(self.clean), files, at=self.at())

    def toggle_hidden(self):
        """[숨기기] / [다시 보이기]"""
        row = self.row
        if row is None or self.host.busy():
            return False
        hiding = not row.get("hidden")
        _, enabled, _ = A.hide_state(self.kind, row)
        if not enabled:
            return False
        if hiding and not self.host.confirm(A.HIDE_TEXT, A.hide_confirm(row), A.HIDE_TEXT):
            return False
        when = AD.at_problem(self.at(), net_policy.server_now())
        if when:
            self.show_server_errors([when])
            return False
        self.set_status(A.HIDING)
        return self.host.set_hidden(self.kind, row, hiding, at=self.at())

    def cancel(self):
        if self.host.busy():
            return
        self.host.show_list()
