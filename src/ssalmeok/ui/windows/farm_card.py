"""쌀먹 Qt - 농장 카드 (마이페이지 '내 농장' 탭의 위 카드, 이슈 #156·#208·#220).
지금 스킨의 배경 그림 첫 프레임만(재생하지 않음, 그림이 없는 스킨이면 스킨 바탕색) 위에
첫 줄 '<닉네임>님의 농장' 옆에 'Lv.17'(오른쪽 끝에 넣을 위젯을 줄 수 있음), 그 아래 통계 두 열
(총 타자수 | 총 마우스 입력, 작물 | 동물, 보유 스킨 | 보유 효과, 글자는 view.mypage.stat_rows),
아래 왼쪽 대표 동물 구역(5칸 고정, 고르게 나눔, 빈 칸은 비움), 아래 오른쪽 대표 작물 칸(그림을 크게).
두 구역은 바탕 없이 투명합니다(배경 그림이 보이게, 이슈 #208). 글자는 테두리 글자(OutlineLabel).
글자·숫자는 부른 쪽이 정해서 넘기고, 이 파일은 그리기만 합니다."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ssalmeok.net.showcase import ANIMALS_MAX
from ssalmeok.ui.theme.consts import HERO_ANIMAL, HERO_BADGE, HERO_H
from ssalmeok.ui.theme.images import crop_pixmap
from ssalmeok.ui.theme.skinart import ART
from ssalmeok.ui.theme.style import skin_colors
from ssalmeok.ui.theme.thumbs import LOADING
from ssalmeok.ui.widgets.common import clear, set_tip
from ssalmeok.ui.widgets.outline import OutlineLabel
from ssalmeok.view.online import animal_name

HERO_RADIUS = 8


def animal_still(win, aid, size):
    """동물 그림 한 장 (서 있는 첫 장, size 안에 맞춤). 없으면 None"""
    try:
        assets = win.assets
        frames = assets.frames(aid, "idle", False) or assets.frames(aid, "walk", False)
    except Exception:
        frames = None
    if not frames:
        return None
    return frames[0].scaled(size, size, Qt.KeepAspectRatio, Qt.FastTransformation)


def picture(pm, size, text=""):
    """그림 칸 (그림이 없으면 작은 테두리 글자)"""
    if pm is None:
        lb = OutlineLabel(text)
        lb.setObjectName("tiny")
        lb.setAlignment(Qt.AlignCenter)
        lb.setFixedWidth(size + 8)
        return lb
    pic = clear(QLabel())
    pic.setPixmap(pm)
    pic.setFixedSize(size + 4, size + 4)
    pic.setAlignment(Qt.AlignCenter)
    return pic


def zone(name):
    """카드 안의 구역 (대표 동물·대표 작물). 바탕 없이 투명 (이슈 #208)"""
    fr = clear(QFrame())                # 이름은 #clear 그대로 (바탕 투명), 구역 이름은 속성으로
    fr.setProperty("zone", name)
    return fr


class FarmHero(QFrame):
    """카드 바탕: 스킨 배경 첫 프레임(없으면 바탕색) + 둥근 테두리. 안의 글자·그림은 layout 으로 얹음"""

    def __init__(self, skin_id):
        super().__init__()
        self.setObjectName("farmhero")
        self.skin = skin_id
        self.setFixedHeight(HERO_H)

    def background(self):
        """지금 크기에 맞춘 배경 그림 (첫 프레임만, ART 가 캐시). 없거나 아직 만드는 중이면 None (바탕색으로 그리고,
        다 되면 다시 그림: 처음 만들 때 화면을 멈추지 않게, 이슈 #198)"""
        if self.width() <= 0:
            return None
        pm = ART.thumb_async(self.skin, self.width(), self.height(), self._ready)
        return None if pm is LOADING else pm

    def _ready(self, _pm):
        try:
            self.update()
        except RuntimeError:            # 그새 지워진 카드
            pass

    def paintEvent(self, e):
        c = skin_colors(self.skin)
        p = QPainter(self)
        try:
            p.setRenderHint(QPainter.Antialiasing)
            rect = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
            path = QPainterPath()
            path.addRoundedRect(rect, HERO_RADIUS, HERO_RADIUS)
            p.setClipPath(path)
            pm = self.background()
            if pm is not None:
                p.drawPixmap(0, 0, pm)
            else:
                p.fillRect(self.rect(), QColor(c["BG"]))
            p.setClipping(False)
            p.setPen(QPen(QColor(c["LINE"]), 1))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
        finally:
            p.end()


class FarmCard(FarmHero):
    """농장 카드 하나. stats: [(이름, 보이는 값, 말풍선)] (두 열로), animals: 대표 동물 id (5마리까지),
    crop: 대표 작물 이름(없으면 None), empty: 동물이 없을 때 구역에 보일 글, head: 첫 줄 오른쪽 끝에 넣을 위젯.
    stat_lbls(이름 -> 글자)·lv_lbl 로 키를 칠 때 글자만 고칠 수 있습니다."""

    def __init__(self, win, skin_id, title, level, stats, animals=(), crop=None, crop_tip="", empty="", head=None):
        super().__init__(skin_id)
        self.stat_lbls = {}
        vl = QVBoxLayout(self)
        vl.setContentsMargins(14, 10, 14, 10)
        vl.setSpacing(6)
        top = clear(QWidget())
        tl = QHBoxLayout(top)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(14)
        self.title_lbl = OutlineLabel(title)
        self.title_lbl.setObjectName("ghead")
        tl.addWidget(self.title_lbl)
        self.lv_lbl = OutlineLabel(level)
        self.lv_lbl.setObjectName("lvl")
        tl.addWidget(self.lv_lbl)
        tl.addStretch(1)
        if head is not None:
            tl.addWidget(head, 0, Qt.AlignRight | Qt.AlignTop)
        vl.addWidget(top)
        box = clear(QWidget())
        gl = QGridLayout(box)
        gl.setContentsMargins(2, 0, 0, 0)
        gl.setHorizontalSpacing(16)
        gl.setVerticalSpacing(1)
        for i, (name, value, tip) in enumerate(stats):
            lb = OutlineLabel(self.stat_text(name, value))
            lb.setObjectName("tbold")
            set_tip(lb, tip)
            gl.addWidget(lb, i // 2, i % 2)
            self.stat_lbls[name] = lb
        gl.setColumnStretch(0, 1)
        gl.setColumnStretch(1, 1)
        vl.addWidget(box)
        vl.addStretch(1)
        bottom = clear(QWidget())
        bl = QHBoxLayout(bottom)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(8)
        bl.addWidget(self.animal_zone(win, list(animals)[:ANIMALS_MAX], empty), 1, Qt.AlignBottom)
        bl.addWidget(self.badge_zone(crop, crop_tip), 0, Qt.AlignBottom)
        vl.addWidget(bottom)

    @staticmethod
    def stat_text(name, value):
        return f"{name} {value}"

    def animal_zone(self, win, animals, empty):
        """대표 동물 구역: 5칸 고정, 칸 너비를 고르게 나눔 (동물 수와 상관없이 칸 자리 그대로, 빈 칸은 비움, 이슈 #220)"""
        fr = zone("animalzone")
        gl = QGridLayout(fr)
        gl.setContentsMargins(0, 2, 0, 2)
        gl.setHorizontalSpacing(4)
        self.slots = []
        for i in range(ANIMALS_MAX):
            slot = clear(QWidget())
            slot.setFixedHeight(HERO_ANIMAL + 4)
            sl = QHBoxLayout(slot)
            sl.setContentsMargins(0, 0, 0, 0)
            if i < len(animals):
                aid = animals[i]
                pic = picture(animal_still(win, aid, HERO_ANIMAL), HERO_ANIMAL, animal_name(aid))
                set_tip(pic, f"대표 동물: {animal_name(aid)}")
                sl.addWidget(pic, 0, Qt.AlignCenter)
            gl.addWidget(slot, 0, i)
            gl.setColumnStretch(i, 1)
            self.slots.append(slot)
        if not animals and empty:
            hint = OutlineLabel(empty)
            hint.setObjectName("sub")
            hint.setAlignment(Qt.AlignCenter)
            gl.addWidget(hint, 0, 0, 1, ANIMALS_MAX)
        fr.setFixedHeight(HERO_ANIMAL + 12)
        return fr

    @staticmethod
    def badge_zone(crop, tip):
        """대표 작물 칸: 그림을 크게 (없으면 빈 칸)"""
        fr = zone("badgezone")
        fr.setFixedSize(HERO_BADGE + 16, HERO_BADGE + 16)
        vl = QVBoxLayout(fr)
        vl.setContentsMargins(4, 4, 4, 4)
        if crop:
            pic = picture(crop_pixmap(crop, 3, HERO_BADGE), HERO_BADGE, crop)
            set_tip(pic, tip or f"대표 작물: {crop}")
            vl.addWidget(pic, 0, Qt.AlignCenter)
        return fr
