"""쌀먹 Qt - 상점 창 (6-1단계). 테두리 없는 별도 창: 위쪽 제목줄을 끌어 옮기고, ✕ 또는 Esc로 닫습니다.
탭(신규 작물 / 작물 레벨업 / 기능 / 스킨) 아래에 줄이 카드 모양으로 늘어서고 마우스 휠로 스크롤합니다.
무엇을 보여 줄지는 view.shop(계산만), 사고 파는 규칙은 game.Game, 화면 반영은 MainWindow(buy / preview / set_skin / set_font)가 맡습니다."""
from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QLayout, QPushButton, QScrollArea,
                               QVBoxLayout, QWidget)

from ssalmeok.core.balance.cosmetics import EFFECT_BY_ID, FONT_BY_ID, SKIN_BY_ID
from ssalmeok.ui.theme.consts import SHOP_FLASH_MS, SHOP_IMG, SHOP_LIST_H, SHOP_TABS, SHOP_W, SKIN_THUMB_H, SKIN_THUMB_W
from ssalmeok.ui.theme.images import crop_pixmap
from ssalmeok.view.shop import tab_items, tab_sig
from ssalmeok.ui.theme.skinart import ART
from ssalmeok.ui.theme.style import font_css, font_spec, skin_colors
from ssalmeok.ui.widgets.tips import hide_all
from ssalmeok.ui.widgets.common import MoneyBox

DRAG_START = 4


def _clear(widget):
    widget.setObjectName("clear")
    return widget


def _button(text, obj, callback):
    b = QPushButton(text)
    b.setObjectName(obj)
    b.setCursor(Qt.PointingHandCursor)
    b.setFocusPolicy(Qt.NoFocus)
    b.clicked.connect(callback)
    return b


class ShopWindow(QWidget):
    def __init__(self, win):
        """win: MainWindow (부모로 두면 같은 스타일시트(스킨·글꼴)를 그대로 물려받아 스킨을 바꾸면 같이 바뀜)"""
        super().__init__(win, Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.win = win
        self.game = win.game
        self.tab = 0
        self._sig = None                # 지금 보이는 줄의 '모양' (같으면 줄을 다시 만들지 않음)
        self._lacks = []                # [(MoneyBox, 가격)] 코인 부족 숫자
        self._rows = {}                 # {(act, arg): 줄 틀} 산 줄을 반짝이게 찾는 용도
        self._flash = None
        self._flash_token = 0
        self._press = None
        self._dragging = False
        self._to_top = False
        self.setObjectName("shopwin")
        self.setWindowTitle("상점")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(1, 1, 1, 1)         # 둘레 테두리 1px (paintEvent가 칠함)
        outer.setSpacing(0)
        outer.setSizeConstraint(QLayout.SetFixedSize)   # 미리보기 알림 줄이 생겨도 창이 내용에 맞게 늘고 줆

        head = _clear(QWidget())
        hl = QHBoxLayout(head)
        hl.setContentsMargins(14, 12, 10, 8)
        title = QLabel("상점")
        title.setObjectName("stitle")
        hl.addWidget(title)
        hl.addStretch(1)
        self.coin_box = MoneyBox("coin", "coin")
        hl.addWidget(self.coin_box)
        hl.addSpacing(10)
        hl.addWidget(_button("✕", "xbtn", self.close))
        outer.addWidget(head)

        tabs = _clear(QWidget())
        tl = QHBoxLayout(tabs)
        tl.setContentsMargins(10, 0, 10, 4)
        tl.setSpacing(2)
        self.tab_btns = []
        for i, name in enumerate(SHOP_TABS):
            b = _button(name, "tab", lambda _=False, i=i: self.select_tab(i))
            b.setCheckable(True)
            tl.addWidget(b)
            self.tab_btns.append(b)
        tl.addStretch(1)
        outer.addWidget(tabs)

        self.banner = QFrame()                       # 미리보기 알림 줄 (미리보기 중일 때만 보임)
        self.banner.setObjectName("banner")
        bl = QHBoxLayout(self.banner)
        bl.setContentsMargins(10, 4, 6, 4)
        self.banner_lbl = QLabel("")
        bl.addWidget(self.banner_lbl)
        bl.addStretch(1)
        bl.addWidget(_button("미리보기 끝내기", "ghost", self.win.end_preview))
        outer.addWidget(self.banner)
        self.banner.setVisible(False)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setFixedSize(SHOP_W, SHOP_LIST_H)
        self.scroll.verticalScrollBar().setSingleStep(10)      # 휠 한 칸 = 30px (Tk와 같음)
        outer.addWidget(self.scroll)
        self.style_tabs()

    # ----- 바탕 / 끌기 / 닫기 -----
    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(0, 0, self.width(), self.height(), QColor(self.win.line))
        p.fillRect(1, 1, self.width() - 2, self.height() - 2, QColor(self.win.bg))
        p.end()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and e.position().y() < self.scroll.y():     # 목록 위쪽(제목줄·탭)에서만 끌어 옮김
            self._press = e.globalPosition().toPoint()
            self._dragging = False
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._press is not None and not self._dragging and e.buttons() & Qt.LeftButton:
            if (e.globalPosition().toPoint() - self._press).manhattanLength() > DRAG_START:
                self._dragging = True
                h = self.windowHandle()
                if h is not None:
                    h.startSystemMove()
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        self._press = None
        self._dragging = False
        super().mouseReleaseEvent(e)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.close()
            return
        super().keyPressEvent(e)

    def closeEvent(self, e):
        hide_all()
        self.win.shop_closed()          # 미리보기 중이면 원래 스킨·글꼴로
        super().closeEvent(e)

    # ----- 탭 -----
    def style_tabs(self):
        for i, b in enumerate(self.tab_btns):
            b.setChecked(i == self.tab)

    def select_tab(self, i):
        if i != self.tab:
            self.tab = i
            self._to_top = True         # 탭을 바꾸면 맨 위부터
        self.style_tabs()
        self.refresh()

    # ----- 갱신 -----
    def refresh(self):
        """코인 숫자는 항상 고치고, 줄 구성이 바뀌었을 때만 줄을 다시 만듭니다 (코인이 모자란 숫자만 바뀌면 그 숫자만 고침)."""
        game = self.game
        coins = game.farm["coins"]
        self.coin_box.set_amount(coins)
        names = []
        if self.win.pv_skin:
            names.append(SKIN_BY_ID[self.win.pv_skin]["name"])
        if self.win.pv_font:
            names.append(FONT_BY_ID[self.win.pv_font]["name"])
        if self.win.pv_effect:
            names.append(EFFECT_BY_ID[self.win.pv_effect]["name"])
        self.banner_lbl.setText("미리보기 중: " + " · ".join(names) if names else "")
        self.banner.setVisible(bool(names))
        sig = tab_sig(game, self.tab, self.win.pv_skin, self.win.pv_font, self.win.pv_effect)
        if sig == self._sig and not self._to_top:
            for box, price in self._lacks:
                box.set_amount(max(0, price - coins), " 부족")
            return
        self._sig = sig
        self.rebuild()

    def bought(self, act, arg):
        """산 줄을 잠깐 반짝이게 표시 (다음 refresh에서 줄이 새로 만들어질 때 적용)"""
        self._flash = (act, arg)

    def rebuild(self):
        hide_all()                                   # 줄을 새로 만들기 전에 말풍선 닫기
        bar = self.scroll.verticalScrollBar()
        keep = 0 if self._to_top else bar.value()
        self._to_top = False
        c = skin_colors(self.win.look_ids()[0])
        coins = self.game.farm["coins"]
        self._lacks = []
        self._rows = {}
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(12, 4, 12, 12)
        lay.setSpacing(8)
        shown = 0
        for kind, r in tab_items(self.game, self.tab):
            if kind == "sub":                        # 탭 안의 작은 제목 (배경 탭의 배경 스킨 / 효과)
                lb = QLabel(r)
                lb.setObjectName("hdr")
                lay.addSpacing(6)
                lay.addWidget(lb)
                continue
            shown += 1
            lay.addWidget(self.make_row(r, coins, c))
        if shown == 0:
            lb = QLabel("지금은 보여 줄 항목이 없어요")
            lb.setObjectName("sub")
            lb.setAlignment(Qt.AlignCenter)
            lay.addSpacing(40)
            lay.addWidget(lb)
        lay.addStretch(1)
        old = self.scroll.takeWidget()               # 누른 버튼이 이 줄 안에 있을 수 있어 바로 지우지 않고 나중에 지움
        self.scroll.setWidget(content)
        if old is not None:
            old.hide()
            old.deleteLater()
        bar.setValue(keep)
        QTimer.singleShot(0, lambda: bar.setValue(keep))
        self.start_flash()

    def make_row(self, r, coins, colors):
        """줄 하나: [작물 그림] [이름 / 설명] [가격·버튼 또는 알림]"""
        frame = QFrame()
        frame.setObjectName("shoprow")
        self._rows[(r["act"], r["arg"])] = frame
        hl = QHBoxLayout(frame)
        hl.setContentsMargins(12, 10, 12, 10)
        hl.setSpacing(10)
        if r["crop"]:                                # 수확 단계 그림 (없으면 빈 자리)
            pic = _clear(QLabel())
            pic.setFixedSize(SHOP_IMG, SHOP_IMG)
            pm = crop_pixmap(r["crop"], 3, SHOP_IMG)
            if pm is not None:
                pic.setPixmap(pm)
            hl.addWidget(pic)
        art = ART.thumb(r["arg"], SKIN_THUMB_W, SKIN_THUMB_H) if r["swatch"] else None
        if art is not None:                          # 배경 그림이 있는 스킨: 그림 썸네일 (첫 장)
            pic = QLabel()
            pic.setFixedSize(SKIN_THUMB_W + 2, SKIN_THUMB_H + 2)
            pic.setPixmap(art)
            pic.setAlignment(Qt.AlignCenter)
            pic.setStyleSheet(f"border: 1px solid {colors['LINE']};")
            hl.addWidget(pic)
        mid = _clear(QWidget())
        ml = QVBoxLayout(mid)
        ml.setContentsMargins(0, 0, 0, 0)
        ml.setSpacing(2)
        if r["swatch"]:                              # 스킨 색 견본
            sw = _clear(QWidget())
            sl = QHBoxLayout(sw)
            sl.setContentsMargins(0, 0, 0, 2)
            sl.setSpacing(2)
            for color in r["swatch"]:
                box = QFrame()
                box.setFixedSize(20, 12)
                box.setStyleSheet(f"background: {color}; border: 1px solid {colors['LINE']};")
                sl.addWidget(box)
            sl.addStretch(1)
            ml.addWidget(sw)
        name = QLabel(r["name"])
        name.setObjectName("rname")
        if r["sample"]:                              # 글꼴 견본: 그 글꼴로 쓴 이름
            name.setStyleSheet(font_css(font_spec(r["sample"], 12, "bold")))
        ml.addWidget(name)
        desc_text = "화면 전체 색과 배경 그림이 바뀌어요" if (art is not None and r["act"] == "skin") else r["desc"]
        desc = QLabel(desc_text)
        desc.setObjectName("rdesc")
        desc.setWordWrap(True)
        ml.addWidget(desc)
        hl.addWidget(mid, 1)

        right = _clear(QWidget())
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(4)
        price = r["price"]
        if r["note"]:
            lb = QLabel(r["note"])
            lb.setObjectName("sub")
            rl.addWidget(lb, 0, Qt.AlignRight)
        elif r["btn"]:
            act, arg = r["act"], r["arg"]
            cb = (lambda _=False, a=arg: self.win.set_font(a)) if act == "equip_font" \
                else (lambda _=False, a=arg: self.win.set_skin(a))
            rl.addWidget(_button(r["btn"], "buy", cb), 0, Qt.AlignRight)
        elif price is not None:
            pbox = MoneyBox("coin", "price")
            pbox.set_amount(price)
            rl.addWidget(pbox, 0, Qt.AlignRight)
            brow = _clear(QWidget())
            bl = QHBoxLayout(brow)
            bl.setContentsMargins(0, 0, 0, 0)
            bl.setSpacing(6)
            act, arg = r["act"], r["arg"]
            if act in ("skin", "font", "effect"):    # 미리보기 (스킨·글꼴·효과)
                if {"skin": self.win.pv_skin, "font": self.win.pv_font, "effect": self.win.pv_effect}[act] == arg:
                    lb = QLabel("미리보기 중")
                    lb.setObjectName("hot9")
                    bl.addWidget(lb)
                else:
                    bl.addWidget(_button("미리보기", "ghost", lambda _=False, a=act, g=arg: self.win.preview(a, g)))
            if coins >= price:
                bl.addWidget(_button("구매", "buy", lambda _=False, a=act, g=arg: self.win.buy(a, g)))
            else:
                lack = MoneyBox("coin", "lack")
                lack.set_amount(max(0, price - coins), " 부족")
                self._lacks.append((lack, price))
                bl.addWidget(lack)
            rl.addWidget(brow, 0, Qt.AlignRight)
        hl.addWidget(right, 0, Qt.AlignVCenter)
        return frame

    # ----- 산 줄 반짝임 -----
    def start_flash(self):
        key, self._flash = self._flash, None
        frame = self._rows.get(key) if key else None
        if frame is None:
            return
        self._flash_token += 1
        token = self._flash_token
        self.set_flash(frame, True)
        QTimer.singleShot(SHOP_FLASH_MS, lambda: self.end_flash(frame, token))

    def end_flash(self, frame, token):
        if token == self._flash_token:
            self.set_flash(frame, False)

    @staticmethod
    def set_flash(frame, on):
        try:
            frame.setProperty("flash", "true" if on else "false")
            frame.style().unpolish(frame)
            frame.style().polish(frame)
        except RuntimeError:                         # 그 사이 줄이 새로 만들어져 지워졌으면 그냥 넘어감
            pass
