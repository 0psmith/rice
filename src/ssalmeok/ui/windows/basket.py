"""쌀먹 Qt - 바구니 창 (대메뉴 > 바구니, 이슈 #31, docs/plans/2026-12-06-바구니.md). 틀은 ui.widgets.popup.PopupWindow.
맨 위에 저장량(담긴 수/칸)과 바구니 그림(4단계), 아래에 작물 줄이 늘어서고 마우스 휠로 스크롤합니다.
줄마다 작물 그림, 위 줄 '딸기  Lv5  915코인'(지금 레벨과 지금 수확하면 담기는 값), 아래 줄 '판매 시 5,989'(담긴 값의 합),
오른쪽 [판매] 그림 버튼(그 작물을 한꺼번에 팜, 담긴 것이 없으면 흐리게 눌리지 않음). 줄을 누르면 레벨별 개수가 펼쳐집니다
(펼친 줄은 창을 켜 둔 동안 기억). 줄 글자·규칙은 view.basket, 판매는 controller.sell 이 맡습니다.
키를 칠 때마다(money) 다시 그리지 않고, 줄 구성(작물·잠김)이 같으면 글자만 고칩니다."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ssalmeok.ui.theme.consts import BASKET_IMG, BASKET_LIST_H, DIM_OPACITY, SELL_BTN_W, SELL_SRC_W, SHOP_IMG
from ssalmeok.ui.theme.images import crop_pixmap, get_pixmap
from ssalmeok.ui.widgets.common import MoneyBox, button, clear, label, set_tip
from ssalmeok.ui.widgets.pixel_button import PixelButton
from ssalmeok.ui.widgets.popup import PopupWindow
from ssalmeok.view.basket import basket_header, basket_image, basket_rows, basket_stage, rows_sig, sold_text


def make_sell_button(callback):
    """[판매] 그림 버튼: 도트 그림 버튼(PixelButton, 원본 50x24의 2배). 그림이 없으면 글자 버튼"""
    normal = get_pixmap("sell_button_normal_50x24", SELL_SRC_W)
    if normal is None:
        btn = button("판매", "buy", callback)
    else:
        btn = PixelButton(normal, get_pixmap("sell_button_pressed_50x24", SELL_SRC_W),
                          (SELL_BTN_W, SELL_BTN_W * normal.height() // normal.width()))
        btn.clicked.connect(lambda _=False: callback())
    return btn


def dimmed(pm):
    """그림을 흐리게 (아직 사지 않은 작물)"""
    out = QPixmap(pm.size())
    out.fill(Qt.transparent)
    p = QPainter(out)
    try:
        p.setOpacity(DIM_OPACITY)
        p.drawPixmap(0, 0, pm)
    finally:
        p.end()
    return out


class BasketRow(QFrame):
    """바구니 줄 하나: [그림] [위 줄 / 판매 시] [판매], 누르면 아래에 레벨별 개수"""

    def __init__(self, r, open_, on_toggle, on_sell):
        super().__init__()
        self.setObjectName("shoprow")
        self.name = r["name"]
        self.on_toggle = on_toggle
        self.setCursor(Qt.PointingHandCursor)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 8, 12, 8)
        outer.setSpacing(4)
        top = clear(QWidget())
        hl = QHBoxLayout(top)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(10)
        self.pic = clear(QLabel())
        self.pic.setFixedSize(SHOP_IMG, SHOP_IMG)
        pm = crop_pixmap(r["crop"], 3, SHOP_IMG) if r["crop"] else None
        if pm is not None:
            self.pic.setPixmap(dimmed(pm) if r["locked"] else pm)
        hl.addWidget(self.pic)
        mid = clear(QWidget())
        ml = QVBoxLayout(mid)
        ml.setContentsMargins(0, 0, 0, 0)
        ml.setSpacing(2)
        self.top_lbl = label("", "lsub" if r["locked"] else "rname")
        self.sell_lbl = label("", "rdesc")
        self.top_lbl.setMinimumWidth(1)             # 표에 없는 작물의 긴 이름(40자까지)도 줄을 넘지 않게 (넘치면 잘림, 말풍선에 전체)
        ml.addWidget(self.top_lbl)
        ml.addWidget(self.sell_lbl)
        hl.addWidget(mid, 1)
        self.sell_btn = make_sell_button(lambda: on_sell(self.name))
        hl.addWidget(self.sell_btn, 0, Qt.AlignVCenter)
        outer.addWidget(top)
        self.detail = label("", "lgold")
        self.detail.setWordWrap(True)
        self.detail.setContentsMargins(SHOP_IMG + 10, 0, 0, 0)
        outer.addWidget(self.detail)
        self.detail.setVisible(open_)
        self.can_sell = False
        self.update_row(r)

    def update_row(self, r):
        """글자와 [판매] 버튼만 지금 값으로 (바뀐 것만)"""
        for lb, text in ((self.top_lbl, r["top"]), (self.sell_lbl, r["sell"]), (self.detail, r["detail"])):
            if lb.text() != text:
                lb.setText(text)
        set_tip(self.top_lbl, r["top"] if r["unknown"] else "")
        self.can_sell = r["can_sell"]
        if isinstance(self.sell_btn, PixelButton):
            self.sell_btn.set_dimmed(not r["can_sell"])
        else:
            self.sell_btn.setEnabled(r["can_sell"])
        if r["can_sell"]:
            tip = f"{r['name']} {r['count']:,}개를 모두 팔아요 ({r['coins']:,}코인)"
        elif r["locked"]:
            tip = "아직 없는 작물이에요 (상점에서 살 수 있어요)"
        else:
            tip = "바구니에 담긴 것이 없어요"
        set_tip(self.sell_btn, tip)

    def set_open(self, on):
        self.detail.setVisible(on)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.on_toggle(self.name)
            e.accept()
            return
        super().mousePressEvent(e)


class BasketWindow(PopupWindow):
    KINDS = frozenset({"money", "crops"})

    def __init__(self, win):
        super().__init__(win, "바구니", "basketwin")
        self._sig = None                # 지금 보이는 줄 구성 (같으면 줄을 다시 만들지 않고 글자만 고침)
        self._rows = {}                 # 작물 이름 -> BasketRow
        self.opened = set()             # 펼친 줄 (창을 켜 둔 동안 기억)
        self.coin_box = MoneyBox("coin", "coin")
        self.add_head_widget(self.coin_box)

        head = clear(QWidget())         # 바구니 그림 + 저장량
        hl = QHBoxLayout(head)
        hl.setContentsMargins(14, 0, 14, 8)
        hl.setSpacing(12)
        self.pic = clear(QLabel())
        self.pic.setFixedSize(BASKET_IMG, BASKET_IMG)
        hl.addWidget(self.pic)
        info = clear(QWidget())
        il = QVBoxLayout(info)
        il.setContentsMargins(0, 0, 0, 0)
        il.setSpacing(2)
        self.count_lbl = label("", "ghead")
        self.note_lbl = label("", "sub")
        self.note_lbl.setWordWrap(True)
        il.addWidget(self.count_lbl)
        il.addWidget(self.note_lbl)
        hl.addWidget(info, 1)
        self.outer.addWidget(head)
        self._stage = None
        self._sold = ""                 # 마지막으로 판 글 (머리 아래 줄)

        self.scroll = self.make_scroll(BASKET_LIST_H)
        self.outer.addWidget(self.scroll)

    def drag_bottom(self):
        return self.scroll.y()                      # 목록 위쪽(제목줄·머리)에서 끌어 옮김

    # ----- 갱신 -----
    def on_changed(self, kinds):
        self.refresh(force="all" in kinds or "crops" in kinds)

    def refresh(self, force=False):
        """머리(저장량·그림·코인)는 늘 고치고, 줄 구성이 바뀌었을 때만 줄을 다시 만듭니다 (아니면 글자만)."""
        self.take_pending()
        g = self.game
        self.coin_box.set_amount(g.farm["coins"])
        used, cap = g.basket_used(), g.basket_cap()
        text = basket_header(g)
        if self.count_lbl.text() != text:
            self.count_lbl.setText(text)
        set_tip(self.count_lbl, f"담긴 작물 {used:,}개 / 바구니 {cap:,}칸 (상점 > 기능에서 늘릴 수 있어요)")
        stage = basket_stage(used, cap)
        if stage != self._stage:
            self._stage = stage
            pm = get_pixmap(basket_image(stage), BASKET_IMG)
            if pm is not None:
                self.pic.setPixmap(pm)
            else:
                self.pic.clear()
        full = used >= cap
        note = "바구니가 꽉 찼어요. 팔아야 다시 수확할 수 있어요" if full else (self._sold or "줄을 누르면 레벨별 개수가 보여요")
        if self.note_lbl.text() != note:
            self.note_lbl.setText(note)
        rows = basket_rows(g)
        sig = rows_sig(rows)
        if sig != self._sig or force or not self._rows:
            self._sig = sig
            self.rebuild(rows)
            return
        for r in rows:
            self._rows[r["name"]].update_row(r)

    def rebuild(self, rows):
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(12, 4, 12, 12)
        lay.setSpacing(8)
        self._rows = {}
        for r in rows:
            row = BasketRow(r, r["name"] in self.opened, self.toggle, self.sell)
            self._rows[r["name"]] = row
            lay.addWidget(row)
        if not rows:
            lay.addSpacing(40)
            lay.addWidget(label("지금은 보여 줄 작물이 없어요", "sub", Qt.AlignCenter))
        lay.addStretch(1)
        self.swap(self.scroll, content)

    # ----- 동작 -----
    def toggle(self, name):
        """줄을 눌러 레벨별 개수를 펼치거나 접습니다."""
        if name in self.opened:
            self.opened.discard(name)
        else:
            self.opened.add(name)
        row = self._rows.get(name)
        if row is not None:
            row.set_open(name in self.opened)

    def sell(self, name):
        """[판매]: 담긴 것이 있으면 그 작물을 한꺼번에 팝니다 (같이 치는 기기면 controller 가 막고 안내)."""
        row = self._rows.get(name)
        if row is None or not row.can_sell:
            return None
        coins = self.ctl.sell(name)
        if coins is not None:
            self._sold = sold_text(name, coins)
            self.refresh()
        return coins
