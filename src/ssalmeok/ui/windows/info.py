"""쌀먹 Qt - 레벨 표 / 작물 정보 / 공지 창(공지 + 버전별 패치노트). 내용 계산은 view.info, 틀은 ui.widgets.popup.PopupWindow.
레벨 표는 경험치가 바뀔 때(money), 작물 정보는 작물이 바뀔 때(crops) controller.changed 를 받아 다시 그립니다."""
from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QMenu, QVBoxLayout, QWidget

import ssalmeok.storage.save as store

from ssalmeok.core.balance.crops import CROP_BY_NAME, STAGE_NAMES
from ssalmeok.core.balance.levels import level_of
from ssalmeok.net import notice as net_notice
from ssalmeok.ui import pet_sync
from ssalmeok.ui.theme.consts import (CROP_LIST_H, INFO_IMG, LEVELUP_BTN_W, LEVELUP_SRC_W, LV_LIST_H, NOTICE_H, NOTICE_TOP_H,
                                      POPUP_W, ROW_H, TABLE_IMG)
from ssalmeok.ui.theme.images import crop_pixmap, get_pixmap
from ssalmeok.view.info import (crop_head, crop_levelup, crop_rows, default_note, level_rows, levels_head, note_choices, note_markdown,
                                notice_markdown, release_notes)
from ssalmeok.ui.widgets.common import button, clear, label, set_tip, text_box
from ssalmeok.ui.widgets.pixel_button import PixelButton
from ssalmeok.ui.widgets.popup import PopupWindow
from ssalmeok.ui.widgets.dialog import confirm
from ssalmeok.ui.widgets.tips import show_note

STATE_OBJ = {"cur": "lhot", "past": "ltext", "future": "lsub"}      # 현재 레벨 강조 / 지나온 레벨 / 앞으로 레벨


def _cell(text, obj, width=None, align=None):
    """표 칸 글자 (세로 가운데 맞춤)"""
    return label(text, obj, None if align is None else align | Qt.AlignVCenter, width)


def column_header(columns, left_pad):
    """표 맨 위 제목줄: columns = [(글자, 너비, 'l'/'r')]. 너비 None이면 남는 칸."""
    box = clear(QWidget())
    hl = QHBoxLayout(box)
    hl.setContentsMargins(left_pad, 0, left_pad, 0)
    hl.setSpacing(0)
    for text, width, side in columns:
        lb = _cell(text, "sub", width, Qt.AlignLeft if side == "l" else Qt.AlignRight)
        hl.addWidget(lb, 1 if width is None else 0)
    return box


def table_row(state):
    """표 한 줄의 틀 (현재 레벨 줄은 받침색 바탕). (틀, 가로 배치)를 돌려줍니다."""
    fr = QFrame()
    fr.setObjectName("lvcur" if state == "cur" else "lvrow")
    fr.setFixedHeight(ROW_H)
    hl = QHBoxLayout(fr)
    hl.setContentsMargins(8, 0, 8, 0)
    hl.setSpacing(0)
    return fr, hl


def make_levelup_button(callback):
    """[레벨업] 그림 버튼: 도트 그림 버튼(PixelButton, 원본 62x24의 2배). 그림이 없으면 글자 버튼"""
    normal = get_pixmap("levelup_button_normal_62x24", LEVELUP_SRC_W)
    if normal is None:
        btn = button("레벨업", "buy", callback)
    else:
        btn = PixelButton(normal, get_pixmap("levelup_button_pressed_62x24", LEVELUP_SRC_W),
                          (LEVELUP_BTN_W, LEVELUP_BTN_W * normal.height() // normal.width()))
        btn.clicked.connect(lambda _=False: callback())
    return btn


# ============================================================
#  레벨 표
# ============================================================
class LevelsWindow(PopupWindow):
    COLS = [("레벨", 80, "l"), ("필요 총 타자 수", 130, "r"), ("다음 레벨까지", 110, "r"), ("열리는 것", None, "l")]

    KINDS = frozenset({"money"})

    def __init__(self, win):
        super().__init__(win, "레벨 표", "levelswin")
        self.head_lbl = _cell("", "sub")
        hb = clear(QWidget())
        hl = QHBoxLayout(hb)
        hl.setContentsMargins(14, 0, 14, 8)
        hl.addWidget(self.head_lbl)
        self.outer.addWidget(hb)
        self.outer.addWidget(column_header(self.COLS, 20))
        self.scroll = self.make_scroll(LV_LIST_H)
        self.outer.addWidget(self.scroll)
        self._level = None
        self.cur_row = None
        self._rows = []             # 레벨마다 (줄 틀, 레벨 글자, 필요 타자 글자): 레벨이 오를 때 바뀐 줄만 고침

    def on_changed(self, kinds):
        if "all" in kinds:                  # 표가 바뀌었을 수 있음 (서버 콘텐츠로 해금 작물 등): 처음부터 다시 만듦
            self._level = None
        self.refresh()

    def refresh(self, first=False):
        """위쪽 글자(레벨 반영 숫자)는 항상 고치고, 표는 현재 레벨이 바뀌었을 때만 고칩니다.
        처음 열 때(와 표가 바뀌었을 때)만 줄을 모두 새로 만들고, 레벨이 오르면 상태가 바뀐 줄만 고칩니다
        (레벨이 1000개라 모두 새로 만들면 1초 가까이 걸림, 이슈 #153). 처음 열 때는 현재 레벨 줄이 보이는 자리로 스크롤합니다."""
        self.take_pending()
        exp = self.game.exp
        self.head_lbl.setText(levels_head(exp))
        cur = level_of(exp)
        if cur == self._level and not first:
            return
        old, self._level = self._level, cur
        if first or old is None or not self._rows:
            self.rebuild(exp, first)
        else:
            self.restyle(exp, old, cur)

    @staticmethod
    def _set_obj(w, obj):
        if w.objectName() != obj:
            w.setObjectName(obj)
            w.style().unpolish(w)
            w.style().polish(w)

    def restyle(self, exp, old, cur):
        """old 레벨 ~ cur 레벨 사이 줄만 상태(지나옴 / 지금 / 앞으로)에 맞게 글자와 모양을 고칩니다"""
        rows = level_rows(exp)
        for i in range(min(old, cur) - 1, min(max(old, cur), len(rows))):
            r = rows[i]
            fr, lv, need = self._rows[i]
            lv.setText(r["text"])
            self._set_obj(fr, "lvcur" if r["state"] == "cur" else "lvrow")
            self._set_obj(lv, STATE_OBJ[r["state"]])
            self._set_obj(need, "ltext" if r["state"] != "future" else "lsub")
            if r["state"] == "cur":
                self.cur_row = fr

    def rebuild(self, exp, first):
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(12, 4, 12, 8)
        lay.setSpacing(2)
        self.cur_row = None
        self._rows = []
        for r in level_rows(exp):
            fr, hl = table_row(r["state"])
            obj = STATE_OBJ[r["state"]]
            lv = _cell(r["text"], obj, 80, Qt.AlignLeft)
            need = _cell(r["need"], "ltext" if r["state"] != "future" else "lsub", 130, Qt.AlignRight)
            self._rows.append((fr, lv, need))
            hl.addWidget(lv)
            hl.addWidget(need)
            hl.addWidget(_cell(r["gap"], "lsub", 110, Qt.AlignRight))
            cell = clear(QWidget())
            cl = QHBoxLayout(cell)
            cl.setContentsMargins(12, 0, 0, 0)
            cl.setSpacing(4)
            for name in r["unlock"]:                  # 해금되는 작물: 수확 그림 + 이름
                pm = crop_pixmap(name, 3, TABLE_IMG)
                if pm is not None:
                    pic = clear(QLabel())
                    pic.setPixmap(pm)
                    cl.addWidget(pic)
                cl.addWidget(_cell(name, "gold9"))
            cl.addStretch(1)
            hl.addWidget(cell, 1)
            lay.addWidget(fr)
            if r["state"] == "cur":
                self.cur_row = fr
        lay.addStretch(1)
        self.swap(self.scroll, content, 0 if first else None)
        if first and self.cur_row is not None:
            row = self.cur_row
            QTimer.singleShot(0, lambda: self.scroll.ensureWidgetVisible(row, 0, 150))


# ============================================================
#  작물 정보 (작물 하나의 성장 단계 / 레벨 표). 창 하나를 재사용하고 다른 작물을 누르면 내용만 바뀜
# ============================================================
class CropInfoWindow(PopupWindow):
    COLS = [("작물 레벨", 90, "l"), ("수확 코인", 150, "r"), ("올리는 비용", None, "r")]

    KINDS = frozenset({"crops"})

    def __init__(self, win):
        super().__init__(win, "작물 레벨 표", "cropwin")
        self.crop = None
        self.head_lbl = _cell("", "sub")
        hb = clear(QWidget())
        hl = QHBoxLayout(hb)
        hl.setContentsMargins(14, 0, 14, 8)
        hl.addWidget(self.head_lbl, 1)
        self.up_btn = make_levelup_button(self.level_up)      # 머리 줄 오른쪽: 현재 레벨 글자 옆
        hl.addWidget(self.up_btn, 0, Qt.AlignRight | Qt.AlignVCenter)
        self.outer.addWidget(hb)
        self.box_holder = clear(QWidget())              # 성장 단계 상자 자리 (작물이 바뀌면 새로 채움)
        self.bh_lay = QVBoxLayout(self.box_holder)
        self.bh_lay.setContentsMargins(14, 0, 14, 8)
        self.bh_lay.setSpacing(0)
        self.outer.addWidget(self.box_holder)
        self.outer.addWidget(column_header(self.COLS, 20))
        self.scroll = self.make_scroll(CROP_LIST_H)
        self.outer.addWidget(self.scroll)
        self._level = None

    def on_changed(self, kinds):
        self.refresh()

    def show_crop(self, name):
        """보여 줄 작물을 바꿉니다 (성장 단계 상자와 표를 새로 만듦, 표는 맨 위부터)."""
        if name not in CROP_BY_NAME:
            return
        self.crop = name
        self.set_title(f"{name} 레벨 표")
        while self.bh_lay.count() > 0:
            it = self.bh_lay.takeAt(0)
            w = it.widget()
            if w is not None:
                w.hide()
                w.deleteLater()
        self.bh_lay.addWidget(self.grow_box(name))
        self._level = None
        self.refresh(True)

    def update_up(self):
        """[레벨업] 버튼을 지금 상태에 맞춤 (최고 레벨이면 눌린 모양으로 못 누름, 말풍선은 값 또는 안내)"""
        info = crop_levelup(self.game, self.crop)
        self.up_btn.setVisible(info["show"])
        if isinstance(self.up_btn, PixelButton):
            self.up_btn.set_dimmed(not info["active"])      # 최고 레벨: 흐리게 (level_up 이 아무것도 안 함)
        else:
            self.up_btn.setEnabled(info["active"])
        set_tip(self.up_btn, info["tip"])

    def level_up(self):
        """[레벨업]: 코인이 모자라면 안내만, 넉넉하면 값을 묻고 상점과 같은 길(ctl.buy)로 올립니다."""
        if self.crop is None:
            return
        info = crop_levelup(self.game, self.crop)
        if info["state"] == "short":
            self.notify(info["message"])
        elif info["state"] == "ok" and self.ask(info["ask"]):
            self.ctl.buy("level", self.crop)            # 올리면 changed(money, crops) -> 표가 다시 그려지고 현재 레벨 표시가 옮겨 감
            self.update_up()

    def notify(self, text):
        """안내만 (코인이 모자람 등): 상자 없이 [레벨업] 버튼 위 말풍선"""
        show_note(self.up_btn, text)

    def ask(self, text):
        return confirm(self, "레벨업", text, "올리기", "아니요")

    def grow_box(self, name):
        """성장 단계: 단계 그림 4장, 단계마다 새로 필요한 타자 수, 합계"""
        crop = CROP_BY_NAME[name]
        box = QFrame()
        box.setObjectName("infobox")
        vl = QVBoxLayout(box)
        vl.setContentsMargins(10, 8, 10, 8)
        vl.setSpacing(2)
        vl.addWidget(_cell("성장 단계 (단계마다 새로 필요한 타자 수)", "sub"))
        photos = [crop_pixmap(name, i, INFO_IMG) for i in range(4)]
        if any(p is not None for p in photos):          # 단계별 그림 4장 (하나도 없으면 생략)
            strip = clear(QWidget())
            sl = QHBoxLayout(strip)
            sl.setContentsMargins(0, 4, 0, 4)
            for i, pm in enumerate(photos):
                cell = clear(QWidget())
                cv = QVBoxLayout(cell)
                cv.setContentsMargins(0, 0, 0, 0)
                cv.setSpacing(0)
                pic = clear(QLabel())
                pic.setFixedSize(INFO_IMG, INFO_IMG)
                pic.setAlignment(Qt.AlignCenter)
                if pm is not None:
                    pic.setPixmap(pm)
                cv.addWidget(pic, 0, Qt.AlignHCenter)
                cv.addWidget(_cell(STAGE_NAMES[i], "tiny", None, Qt.AlignHCenter))
                sl.addWidget(cell, 1)
            vl.addWidget(strip)
        steps = crop["steps"]
        for i, n in enumerate(steps):
            line = clear(QWidget())
            ll = QHBoxLayout(line)
            ll.setContentsMargins(0, 1, 0, 1)
            ll.addWidget(_cell(f"{STAGE_NAMES[i]} → {STAGE_NAMES[i + 1]}", "ltext"))
            ll.addStretch(1)
            ll.addWidget(_cell(f"{n:,}회", "ltext"))
            vl.addWidget(line)
        tot = clear(QWidget())
        tl = QHBoxLayout(tot)
        tl.setContentsMargins(0, 4, 0, 0)
        tl.addWidget(_cell("합계 (씨앗 → 수확 가능)", "lhot"))
        tl.addStretch(1)
        tl.addWidget(_cell(f"{sum(steps):,}회", "lhot"))
        vl.addWidget(tot)
        return box

    def refresh(self, first=False):
        """작물 레벨이 바뀌었을 때만 표를 다시 만듭니다. 작물이 없어졌으면(초기화 등) 창을 닫습니다."""
        self.take_pending()
        if self.crop is None:
            return
        st = self.game.crop_state(self.crop)
        if st is None:
            self.close()
            return
        cur = st["level"]
        self.head_lbl.setText(crop_head(self.crop, cur))
        self.update_up()
        if cur == self._level and not first:
            return
        self._level = cur
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(12, 4, 12, 8)
        lay.setSpacing(2)
        for r in crop_rows(self.crop, cur):
            fr, hl = table_row(r["state"])
            hl.addWidget(_cell(r["text"], STATE_OBJ[r["state"]], 90, Qt.AlignLeft))
            hl.addWidget(_cell(r["coins"], "lgold", 150, Qt.AlignRight))
            hl.addWidget(_cell(r["cost"], "ltext" if r["state"] != "future" else "lsub", None, Qt.AlignRight), 1)
            lay.addWidget(fr)
        lay.addStretch(1)
        self.swap(self.scroll, content, 0 if first else None)


# ============================================================
#  공지
# ============================================================
class NoticeWindow(PopupWindow):
    """위: 공지 (서버 공지, 받은 적이 없으면 앱에 든 releases/공지.md). 아래: 패치노트 버전 고르기 [v2.8.0 (지금 버전) ▼] 와 그 버전의
    노트 하나. 서버 공지가 바뀌면 PetSync.notice_changed 로 공지만 다시 그립니다."""

    def __init__(self, win):
        super().__init__(win, "공지", "noticewin")
        self.notes = []                 # [(버전 글자, 내용)] 새 버전부터 (view.info.release_notes)
        self.picked = -1                # 고른 노트 번호
        holder = clear(QWidget())
        hl = QVBoxLayout(holder)
        hl.setContentsMargins(12, 4, 12, 12)
        hl.setSpacing(6)
        hl.addWidget(label("공지", "hdr"))
        self.notice = self._text_box(NOTICE_TOP_H)
        hl.addWidget(self.notice)
        bar = clear(QWidget())
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(0, 6, 0, 0)
        bl.setSpacing(8)
        bl.addWidget(label("패치노트", "hdr"))
        self.pick_btn = button("", "ghost", lambda _=False: self.show_versions())
        bl.addWidget(self.pick_btn)
        bl.addStretch(1)
        hl.addWidget(bar)
        self.note = self._text_box(NOTICE_H - NOTICE_TOP_H)
        hl.addWidget(self.note)
        self.outer.addWidget(holder)
        sync = pet_sync.find(self.ctl)
        if sync is not None:                             # 서버 공지가 바뀌면 열려 있어도 바로 바뀜
            sync.notice_changed.connect(self.show_notice)

    @staticmethod
    def _text_box(h):
        return text_box(POPUP_W - 24, h)

    def save_dir(self):
        sync = pet_sync.find(self.ctl)
        return getattr(sync, "game_dir", None) or store.SAVE_DIR

    def refresh(self):
        """공지와 패치노트를 다시 읽고 지금 버전의 노트를 고릅니다 (창을 열 때마다)"""
        self.show_notice()
        self.notes = release_notes()
        self.pick(default_note(self.notes))

    def show_notice(self):
        """받아 둔 서버 공지(없으면 앱에 든 공지)를 다시 읽어 보여 줌"""
        self.notice.setMarkdown(notice_markdown(net_notice.load_cache(self.save_dir())))
        self.notice.verticalScrollBar().setValue(0)

    def versions(self):
        """버전 고르기 목록의 보일 글자 (새 버전부터)"""
        return [text for _, text in note_choices(self.notes)]

    def pick(self, index):
        """index 번째 버전의 노트를 보여 줌"""
        self.picked = index
        names = self.versions()
        self.pick_btn.setText((names[index] if 0 <= index < len(names) else "없음") + "  ▼")
        self.pick_btn.setEnabled(bool(names))
        self.note.setMarkdown(note_markdown(self.notes, index))
        self.note.verticalScrollBar().setValue(0)

    def show_versions(self):
        """버전 버튼 아래에 버전 목록을 펼침"""
        menu = QMenu(self)
        for i, text in enumerate(self.versions()):
            act = menu.addAction(text)
            act.setCheckable(True)
            act.setChecked(i == self.picked)
            act.triggered.connect(lambda _=False, n=i: self.pick(n))
        menu.exec(self.pick_btn.mapToGlobal(self.pick_btn.rect().bottomLeft()))
