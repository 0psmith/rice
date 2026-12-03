"""쌀먹 Qt - 레벨 표 / 작물 정보 / 공지 창 (6-3단계). 내용 계산은 view.info, 틀은 ui.widgets.popup.PopupWindow.
레벨 표는 경험치가 바뀔 때(money), 작물 정보는 작물이 바뀔 때(crops) controller.changed 를 받아 다시 그립니다."""
from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QTextEdit, QVBoxLayout, QWidget

from ssalmeok.core.balance.crops import CROP_BY_NAME, STAGE_NAMES
from ssalmeok.core.balance.levels import level_of
from ssalmeok.ui.theme.consts import CROP_LIST_H, INFO_IMG, LV_LIST_H, NOTICE_H, POPUP_W, ROW_H, TABLE_IMG
from ssalmeok.ui.theme.images import crop_pixmap
from ssalmeok.view.info import crop_head, crop_rows, level_rows, levels_head, read_notice
from ssalmeok.ui.widgets.common import clear, label
from ssalmeok.ui.widgets.popup import PopupWindow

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

    def on_changed(self, kinds):
        self.refresh()

    def refresh(self, first=False):
        """위쪽 글자(레벨 반영 숫자)는 항상 고치고, 표는 현재 레벨이 바뀌었을 때만 다시 만듭니다.
        처음 열 때는 현재 레벨 줄이 보이는 자리로 스크롤합니다."""
        self.take_pending()
        exp = self.game.exp
        self.head_lbl.setText(levels_head(exp))
        cur = level_of(exp)
        if cur == self._level and not first:
            return
        self._level = cur
        self.rebuild(exp, first)

    def rebuild(self, exp, first):
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(12, 4, 12, 8)
        lay.setSpacing(2)
        self.cur_row = None
        for r in level_rows(exp):
            fr, hl = table_row(r["state"])
            obj = STATE_OBJ[r["state"]]
            hl.addWidget(_cell(r["text"], obj, 80, Qt.AlignLeft))
            hl.addWidget(_cell(r["need"], "ltext" if r["state"] != "future" else "lsub", 130, Qt.AlignRight))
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
        hl.addWidget(self.head_lbl)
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
    def __init__(self, win):
        super().__init__(win, "공지", "noticewin")
        self.text = QTextEdit()
        self.text.setReadOnly(True)                      # 읽기 전용 (글자 선택·복사는 됨)
        self.text.setFrameShape(QFrame.NoFrame)
        self.text.setFixedSize(POPUP_W - 24, NOTICE_H)
        holder = clear(QWidget())
        hl = QVBoxLayout(holder)
        hl.setContentsMargins(12, 4, 12, 12)
        hl.addWidget(self.text)
        self.outer.addWidget(holder)

    def refresh(self):
        """releases/ 의 공지·패치노트를 다시 읽어 최신 내용을 보여 줌 (마크다운)"""
        self.text.setMarkdown(read_notice())
        self.text.verticalScrollBar().setValue(0)
