"""쌀먹 Qt - 마이페이지 '도감' 탭 (이슈 #157). 작은 탭 작물 / 배경 / 동물 / 효과 / 테두리(COLLECTION_TABS)마다
맨 위 '동물 12 / 75'(모은 수 / 전체) 한 줄과 칸 격자(COLL_COLS 열, 칸 너비를 고르게 나눠 창 너비를 채움, 이슈 #208): 가진 것은 그림, 없는 것은 '?'. 작물 칸 구석에 평생 수확 수,
동물 칸 구석에 평생 얻은 수 (농장 life, 이슈 #152). 칸 목록·글자는 view/collection.py (Qt 없음).
그림: 작물은 수확 그림(images.crop_pixmap), 동물은 멈춤 첫 장(AnimalStills), 배경(배경 그림이 있는 스킨)·효과는
미니 화면 시트의 첫 프레임(skinart.ART.mini_thumb_async: 백그라운드로 만들고 그동안 스피너, 이슈 #198),
테두리는 등록한 도감 그림, 없으면 테두리 그림을 칸에 맞춰 줄인 것(images.frame_thumb, 이슈 #222·#266). 모두 기존 캐시를 쓰고 파일 경로를 직접 만들지 않습니다.
칸이 많아도(작물 100종 넘게) 가볍게: 이 탭을 처음 열 때 칸을 만들고, 칸 모양(무엇이 있고 가졌는지)이 그대로면 다시 만들지 않고
구석의 수와 맨 위 한 줄만 고칩니다. 콘텐츠·동물 표가 바뀌면(changed: all) 다시 만듭니다."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QVBoxLayout, QWidget

from ssalmeok.core import content
from ssalmeok.ui.main.animals import AnimalStills
from ssalmeok.ui.theme.consts import COLL_BOX, COLL_COLS, COLL_IMG, COLLECTION_TABS
from ssalmeok.ui.theme.images import crop_pixmap, frame_thumb
from ssalmeok.ui.theme.skinart import ART, effect_folder
from ssalmeok.ui.widgets.common import ClickCard, button, clear, label, set_tip
from ssalmeok.ui.widgets.spinner import ThumbSlot
from ssalmeok.view.collection import (COLLECTION_KINDS, EMPTY_NOTE, UNKNOWN, badge_text, cell_name, cell_tip,
                                      collection_cells, count_text, shape)


def item_picture(stills, kind, cid, callback=None):
    """동물·배경(스킨)·효과·테두리의 칸 그림 (COLL_IMG 크기, 등록한 테두리 도감 그림만 64px): QPixmap / None(그림 없음) / thumbs.LOADING (백그라운드로 만드는 중,
    다 되면 callback(그림), 이슈 #198). stills: AnimalStills. 도감 칸과 도전과제 창의 세트 아이템 칸이 같이 씀"""
    if kind == "animal":
        pm = stills.get(cid, 2)
        if pm is not None and (pm.width() > COLL_IMG or pm.height() > COLL_IMG):
            pm = pm.scaled(COLL_IMG, COLL_IMG, Qt.KeepAspectRatio, Qt.FastTransformation)
        return pm
    if kind == "skin":
        return ART.mini_thumb_async(cid, COLL_IMG, callback)
    if kind == "frame":
        return frame_thumb(cid, COLL_IMG)
    e = content.get("effect", cid)
    return ART.mini_thumb_async(cid, COLL_IMG, callback, effect_folder(e)) if e is not None else None


class CollectionTab:
    """마이페이지 '도감' 탭. page: MyPageWindow (win·game, refresh_tab)"""
    KINDS = frozenset({"crops", "animals", "cosmetics", "money"})     # money: 수확하면 구석의 수확 수가 바뀜

    def __init__(self, page, index):
        self.page = page
        self.index = index                      # MYPAGE_TABS 의 번호
        self.sub = 0                            # COLLECTION_TABS 의 번호 (창이 켜 있는 동안만 기억)
        self.stills = AnimalStills(page.win.assets)
        self.sig = None                         # 지금 그린 칸 모양 (view.collection.shape)
        self.head_lbl = None
        self.badges = {}                        # 칸 id -> (구석 수 글자, 칸) : 모양이 그대로면 수만 고침
        self.sub_btns = []

    @property
    def kind(self):
        return COLLECTION_KINDS[self.sub]

    def wants(self, kinds):
        return "all" in kinds or bool(self.KINDS & kinds)

    def changed(self, kinds):
        if "all" in kinds:
            self.stills.clear()
            self.sig = None

    def left(self):
        pass

    def cells(self):
        return collection_cells(self.kind, self.page.game.farm, ART.has_art)

    def update(self, kinds):
        """보이는 동안 바뀜이 옴: 칸 모양이 달라졌으면 True(다시 만들어야 함), 같으면 수·한 줄만 고치고 False"""
        if "all" in kinds or self.head_lbl is None:
            return True
        cells = self.cells()
        if shape(self.kind, cells) != self.sig:
            return True
        self.fill_counts(cells)
        return False

    def fill_counts(self, cells):
        try:
            text = count_text(self.kind, cells)
            if self.head_lbl.text() != text:
                self.head_lbl.setText(text)
            for c in cells:
                got = self.badges.get(c["id"])
                if got is None:
                    continue
                badge, box = got
                t = badge_text(self.kind, c)
                if badge.text() != t:
                    badge.setText(t)
                    badge.setVisible(bool(t))
                set_tip(box, cell_tip(self.kind, c))
        except RuntimeError:                    # 그새 지워진 위젯 (다음에 다시 만듦)
            self.sig = None

    def select_sub(self, i):
        if i == self.sub:
            return
        self.sub = i
        self.sig = None
        self.page.refresh_tab(self.index, top=True)

    # ----- 그리기 -----
    def picture(self, cell, callback=None):
        """칸 그림 (item_picture, 작물은 수확 그림)"""
        if self.kind == "crop":
            return crop_pixmap(cell["id"], 3, COLL_IMG)
        return item_picture(self.stills, self.kind, cell["id"], callback)

    def build(self):
        cells = self.cells()
        self.sig = shape(self.kind, cells)
        self.badges = {}
        content_w = QWidget()
        lay = QVBoxLayout(content_w)
        lay.setContentsMargins(14, 8, 14, 12)
        lay.setSpacing(6)
        tabs = clear(QWidget())
        tb = QHBoxLayout(tabs)
        tb.setContentsMargins(0, 0, 0, 0)
        tb.setSpacing(4)
        self.sub_btns = []
        for i, name in enumerate(COLLECTION_TABS):
            b = button(name, "tab", lambda _=False, i=i: self.select_sub(i))
            b.setCheckable(True)
            b.setChecked(i == self.sub)
            tb.addWidget(b)
            self.sub_btns.append(b)
        tb.addStretch(1)
        lay.addWidget(tabs)
        self.head_lbl = label(count_text(self.kind, cells), "tbold")
        lay.addWidget(self.head_lbl)
        if not cells:
            lay.addWidget(label(EMPTY_NOTE, "sub"))
            lay.addStretch(1)
            return content_w
        grid_box = clear(QWidget())
        grid = QGridLayout(grid_box)
        grid.setContentsMargins(0, 4, 0, 0)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)
        for i, cell in enumerate(cells):
            grid.addWidget(self.cell(cell), i // COLL_COLS, i % COLL_COLS, Qt.AlignTop | Qt.AlignHCenter)
        for col in range(COLL_COLS):                        # 칸 너비를 고르게 나눠 창 너비를 꽉 채움 (네 탭 같은 격자, 이슈 #208)
            grid.setColumnStretch(col, 1)
        lay.addWidget(grid_box)
        lay.addStretch(1)
        return content_w

    def cell(self, cell):
        holder = clear(QWidget())
        vl = QVBoxLayout(holder)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(2)
        box = ClickCard("dexbox", None, clickable=False)
        box.setProperty("on", "false")
        box.setFixedSize(COLL_BOX, COLL_BOX)
        gl = QGridLayout(box)
        gl.setContentsMargins(2, 2, 4, 2)
        pic = clear(ThumbSlot(COLL_IMG, COLL_IMG))
        pm = self.picture(cell, pic.done) if cell["owned"] else None
        if self.kind == "frame" and pm is not None and pm.height() > COLL_IMG:      # 도감 그림(64px): 칸을 꽉 채움 (줄이면 도트가 깨짐)
            gl.setContentsMargins(2, 2, 2, 2)
            pic.setFixedSize(pm.size())
        if pm is not None:
            pic.fill(pm)
            gl.addWidget(pic, 0, 0, Qt.AlignCenter)
        elif cell["owned"]:                                 # 가졌는데 그림이 없음 (못 받은 서버 그림): 이름
            name = label(cell["name"], "dexname", Qt.AlignCenter)
            name.setWordWrap(True)
            gl.addWidget(name, 0, 0, Qt.AlignCenter)
        else:
            gl.addWidget(label(UNKNOWN, "qmark", Qt.AlignCenter), 0, 0, Qt.AlignCenter)
        if pm is None:
            pic.deleteLater()
        t = badge_text(self.kind, cell)
        badge = label(t, "cnt")
        gl.addWidget(badge, 0, 0, Qt.AlignBottom | Qt.AlignRight)
        badge.setVisible(bool(t))                           # 붙인 뒤에 (부모 없을 때 보이면 잠깐 따로 창이 뜸, 이슈 #202)
        set_tip(box, cell_tip(self.kind, cell))
        self.badges[cell["id"]] = (badge, box)
        vl.addWidget(box, 0, Qt.AlignHCenter)
        name = label(cell_name(cell), "dexname" if cell["owned"] else "rdesc", Qt.AlignCenter)
        name.setFixedWidth(COLL_BOX)                        # 긴 이름도 칸 폭을 넘지 않게 (넘치면 잘림, 말풍선에 전체)
        vl.addWidget(name, 0, Qt.AlignHCenter)
        return holder
