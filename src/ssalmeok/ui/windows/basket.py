"""쌀먹 Qt - 바구니 창 (대메뉴 > 바구니, 이슈 #31·#166, docs/plans/2026-12-06-바구니.md). 틀은 ui.widgets.popup.PopupWindow.
맨 위에 바구니 자루 그림(3단계)·저장량(담긴 수/칸)·안내 한 줄과 [판매] 그림 버튼(담긴 작물을 모두 팜, 비었으면 흐리게 눌리지 않음),
아래에 작물 줄이 늘어서고 마우스 휠로 스크롤합니다. 판매는 늘 일괄이고 작물별 판매는 없습니다.
줄마다 작물 그림, 위 줄 '딸기  Lv5  915코인'(지금 레벨과 지금 수확하면 담기는 값), 아래 줄 'Lv5 1개, Lv4 4개 소지중'
(수확했을 때의 레벨별 개수), 오른쪽 '판매 시 5,989 (코인)'(담긴 값의 합). 담긴 것이 없는 줄은 위 줄만 보입니다.
줄 글자·규칙은 view.basket, 판매는 controller.sell_all 이 맡습니다.
키를 칠 때마다(money) 다시 그리지 않고, 줄 구성(작물·잠김)이 같으면 글자만 고칩니다."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ssalmeok.ui.theme.consts import (BASKET_IMG, BASKET_LIST_H, DIM_OPACITY, MONEY_IMG, SELL_BTN_W, SELL_SRC_W,
                                      SHOP_IMG)
from ssalmeok.ui.theme.images import crop_pixmap, get_pixmap
from ssalmeok.ui.widgets.common import ClickCard, MoneyBox, button, clear, label, set_tip
from ssalmeok.ui.widgets.pixel_button import PixelButton
from ssalmeok.ui.widgets.popup import PopupWindow
from ssalmeok.view.basket import (basket_header, basket_image, basket_rows, basket_stage, head_note, rows_sig,
                                  sell_all_tip, sold_all_text)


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


class BasketRow(ClickCard):
    """바구니 줄 하나 (누를 수 없는 카드): [그림] [위 줄 / 레벨별 개수] [판매 시 1,430 (코인)].
    담긴 것이 없는 줄은 위 줄만 보이고 테두리가 옅습니다 (has 속성)."""

    def __init__(self, r):
        super().__init__("basketrow", clickable=False)
        self.name = r["name"]
        hl = QHBoxLayout(self)
        hl.setContentsMargins(12, 8, 12, 8)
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
        self.top_lbl.setMinimumWidth(1)             # 표에 없는 작물의 긴 이름(40자까지)도 줄을 넘지 않게 (넘치면 잘림, 말풍선에 전체)
        self.detail = label("", "rdesc")
        self.detail.setWordWrap(True)
        ml.addWidget(self.top_lbl)
        ml.addWidget(self.detail)
        hl.addWidget(mid, 1)
        self.sell_box = clear(QWidget())            # 오른쪽 '판매 시 1,430 (코인 그림)'
        sl = QHBoxLayout(self.sell_box)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.setSpacing(4)
        self.sell_lbl = label("", "price")
        sl.addWidget(self.sell_lbl)
        coin = get_pixmap("coin_16px", MONEY_IMG)
        if coin is not None:
            pic = clear(QLabel())
            pic.setPixmap(coin)
            sl.addWidget(pic)
        hl.addWidget(self.sell_box, 0, Qt.AlignVCenter)
        self.has = None
        self.update_row(r)

    def update_row(self, r):
        """글자만 지금 값으로 (바뀐 것만). 담긴 것이 없으면 레벨별 개수·판매 값은 숨김"""
        for lb, text in ((self.top_lbl, r["top"]), (self.sell_lbl, r["sell"]), (self.detail, r["detail"])):
            if lb.text() != text:
                lb.setText(text)
        set_tip(self.top_lbl, r["top"] if r["unknown"] else "")
        has = r["count"] > 0
        if has != self.has:
            self.has = has
            self.detail.setVisible(has)
            self.sell_box.setVisible(has)
            self.setProperty("has", "true" if has else "false")
            self.style().unpolish(self)             # 속성 선택자([has="true"])를 다시 읽게
            self.style().polish(self)
        if has:
            set_tip(self.sell_box, f"{r['name']} {r['count']:,}개를 다 팔면 받는 코인")


class BasketWindow(PopupWindow):
    KINDS = frozenset({"money", "crops"})

    def __init__(self, win):
        super().__init__(win, "바구니", "basketwin")
        self._sig = None                # 지금 보이는 줄 구성 (같으면 줄을 다시 만들지 않고 글자만 고침)
        self._rows = {}                 # 작물 이름 -> BasketRow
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
        self.sell_btn = make_sell_button(self.sell_all)     # 일괄 판매 (담긴 것이 없으면 흐리게, 눌러도 아무 일 없음)
        hl.addWidget(self.sell_btn, 0, Qt.AlignVCenter)
        self.outer.addWidget(head)
        self._stage = None
        self._sold = ""                 # 마지막으로 판 글 (머리 아래 줄)
        self.can_sell = False           # 담긴 것이 있음 ([판매]를 누를 수 있음)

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
        note = head_note(used, cap, self._sold)
        if self.note_lbl.text() != note:
            self.note_lbl.setText(note)
        self.can_sell = used > 0
        if isinstance(self.sell_btn, PixelButton):
            self.sell_btn.set_dimmed(not self.can_sell)
        else:
            self.sell_btn.setEnabled(self.can_sell)
        set_tip(self.sell_btn, sell_all_tip(used, g.basket_value()))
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
            row = BasketRow(r)
            self._rows[r["name"]] = row
            lay.addWidget(row)
        if not rows:
            lay.addSpacing(40)
            lay.addWidget(label("지금은 보여 줄 작물이 없어요", "sub", Qt.AlignCenter))
        lay.addStretch(1)
        self.swap(self.scroll, content)

    # ----- 동작 -----
    def sell_all(self):
        """[판매]: 담긴 작물을 모두 팝니다 (같이 치는 기기면 controller 가 막고 안내). 담긴 것이 없으면 아무 일 없음."""
        if not self.can_sell:
            return None
        coins = self.ctl.sell_all()
        if coins is not None:
            self._sold = sold_all_text(coins)
            self.refresh()
        return coins
