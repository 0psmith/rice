"""쌀먹 Qt - 작물 카드와 카드 영역(휠/아래 가는 막대로 좌우로 넘김). Tk 버전의 build_cards / refresh_cards 자리입니다.
설정 '작물 칸 투명도'(card_clear, view/cards.py)는 카드 줄 안쪽 판에 따로 입힌 스타일시트(ui.theme.style.card_rule)로
배경 그림이 있는 스킨에서 카드 바탕을 그만큼 비치게 합니다. 설정 창 슬라이더를 끄는 동안은 저장하지 않고 미리 보여 줍니다(preview_clear).
매크로 의심 중에는 카드마다 경고 모양(ui/main/macro.py 의 CardOverlay)을 겹치고, 카드 줄의 CardFx 가 흔들림·땀방울을 움직입니다.
바구니 알림(이슈 #56, ui/main/basket_fx.py): 담기면 그 카드에서 '+N 🧺' 이 떠오르고(Game.basket_count 가 늘어난 만큼),
바구니가 꽉 차서 다 자란 채 멈춘 카드에는 '바구니 가득' 을 겹칩니다."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QProgressBar, QPushButton, QScrollArea,
                               QStackedWidget, QVBoxLayout, QWidget)

from ssalmeok.core.balance.crops import CROP_BY_NAME
from ssalmeok.core.fmt import fmt
from ssalmeok.ui.theme.consts import CARD_H, CARD_IMG, CARD_W, WHEEL_STEP
from ssalmeok.ui.theme.images import crop_pixmap
from ssalmeok.ui.theme.style import card_rule
from ssalmeok.ui.main.basket_fx import BasketPop, FullOverlay
from ssalmeok.ui.main.flash import AutoFlash, auto_counts
from ssalmeok.ui.main.macro import CardFx, CardOverlay
from ssalmeok.ui.widgets.tips import hide_if_within
from ssalmeok.ui.widgets.common import make_clickable, set_bar_value, set_tip
from ssalmeok.view.basket import card_blocked, harvest_tip, stored_delta
from ssalmeok.view.progress import crop_pct, crop_stage_text

STRIP_SIDE = 3          # 카드 줄 좌우 둘레 여백 (4면 6장이 2px 넘침)
CARD_GAP = 8            # 카드 사이 간격


def inner_width(n):
    """카드 n장을 늘어놓은 안쪽 판 너비 (카드 수 x 카드 너비 + 간격 + 좌우 둘레 여백)"""
    return 2 * STRIP_SIDE + n * CARD_W + max(0, n - 1) * CARD_GAP


class CropCard(QFrame):
    """작물 카드 한 장: 그림, 이름, 작물 레벨·수확 코인, 단계, 진행 바 또는 수확 버튼"""
    harvest_clicked = Signal(str)

    def __init__(self, crop_id, on_name_click=None, parent=None):
        super().__init__(parent)
        self.crop_id = crop_id
        self.setObjectName("card")
        self.setFixedSize(CARD_W, CARD_H)
        self._img_key = None
        self._mode = None
        self._last = {}
        self._st = None                       # 마지막으로 그린 작물 상태와 코인 (자동 수확 그림이 끝나면 다시 그림)
        self._coins = 0
        self._full = False                    # 바구니가 꽉 찼는지 (말풍선이 안내로 바뀜)
        self.flash = AutoFlash(self)          # 자동 수확하면 수확 그림을 잠깐 보임
        self.flash.ended.connect(self._flash_ended)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 8, 0, 10)
        lay.setSpacing(0)
        self.pic = QLabel()
        self.pic.setObjectName("clear")
        self.pic.setFixedSize(CARD_IMG, CARD_IMG)
        self.pic.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.pic, 0, Qt.AlignHCenter)
        lay.addSpacing(2)
        self.name = self._label("cname", lay)
        self.info = self._label("cinfo", lay)
        lay.addSpacing(4)
        self.stage = self._label("cstage", lay)
        lay.addSpacing(6)

        wrap = QWidget()                      # 진행 바 / 수확 버튼 자리 (높이 30, 좌우 여백 12)
        wrap.setObjectName("clear")
        wl = QHBoxLayout(wrap)
        wl.setContentsMargins(12, 0, 12, 0)
        self.stack = QStackedWidget()
        self.stack.setObjectName("clear")        # 카드(PANEL) 바탕이 비치게 (안 하면 창 바탕색 네모가 위아래로 보임)
        self.stack.setFixedHeight(30)
        page = QWidget()
        page.setObjectName("clear")
        pl = QVBoxLayout(page)
        pl.setContentsMargins(0, 0, 0, 0)
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(6)
        pl.addWidget(self.bar, 0, Qt.AlignVCenter)
        self.btn = QPushButton("수확")
        self.btn.setObjectName("harvest")
        self.btn.setCursor(Qt.PointingHandCursor)
        self.btn.setFocusPolicy(Qt.NoFocus)   # 키보드 포커스를 받지 않음 (받으면 기본 창이 앞일 때 Space로 수확됨)
        self.btn.clicked.connect(lambda: self.harvest_clicked.emit(self.crop_id))
        self.stack.addWidget(page)            # 0: 자라는 중(진행 바)
        self.stack.addWidget(self.btn)        # 1: 다 자람(수확 버튼)
        wl.addWidget(self.stack)
        lay.addStretch(1)                     # 진행 바·수확 버튼은 카드 바닥에 (글꼴마다 글자 높이가 달라도 같은 자리)
        lay.addWidget(wrap)
        if on_name_click is not None:         # 이름을 (드래그 없이) 클릭하면 그 작물의 레벨 표
            make_clickable(self.name, lambda: on_name_click(self.crop_id))
        self.full_overlay = FullOverlay(self)  # 바구니가 꽉 차 멈춤 (평소에는 숨김)
        self.pop = BasketPop(self)            # 담기면 '+N 🧺' 이 떠오름 (움직일 때만 보임)
        self.overlay = CardOverlay(self)      # 매크로 의심 경고 (평소에는 숨김, 바구니 덧칠보다 위)

    @staticmethod
    def _label(object_name, lay):
        lb = QLabel()
        lb.setObjectName(object_name)
        lb.setAlignment(Qt.AlignHCenter)
        lb.setMinimumWidth(1)                 # 글자가 길어도 카드 폭을 넘지 않게 (넘치면 잘림)
        lay.addWidget(lb)
        return lb

    def _text(self, key, widget, text):
        if self._last.get(key) != text:
            self._last[key] = text
            widget.setText(text)

    def _flash_ended(self):
        if self._st is not None:
            self.update_card(self._st, self._coins, full=self._full)

    def update_card(self, st, coins, auto_n=None, full=False):
        """작물 상태(st)와 지금 수확하면 바구니에 담기는 값(coins)에 맞춰 카드를 고칩니다. 바뀐 것만 고칩니다.
        auto_n: 이 작물의 자동 수확 횟수(Game.auto_count). 늘었으면 수확 그림을 잠깐 보입니다 (생략하면 지켜보지 않음).
        full: 바구니가 꽉 참 (버튼은 그대로 두고 말풍선만 안내로: 누르면 controller 가 짧은 안내를 띄움)."""
        crop = CROP_BY_NAME[st["id"]]
        stage = st["stage"]
        top = len(crop["levels"])
        self._st, self._coins, self._full = st, coins, full
        if auto_n is not None:
            self.flash.feed(auto_n)
        self._text("name", self.name, crop["name"])
        shown = 3 if self.flash.active else stage         # 자동 수확은 바로 다시 자라므로 수확 그림을 잠깐 붙들어 둠
        if self._img_key != (st["id"], shown):             # 단계가 바뀔 때만 그림을 바꿈
            pm = crop_pixmap(st["id"], shown, CARD_IMG)
            if pm is not None:
                self.pic.setPixmap(pm)
            else:
                self.pic.clear()
            self._img_key = (st["id"], shown)
        top_lv = st["level"] >= top
        # 카드 폭(156px)에 어느 글꼴로도 들어가게 짧게: 'Lv. 20 ★ · 10.88K코인'. 자세한 글은 말풍선
        self._text("info", self.info, f"Lv. {st['level']}{' ★' if top_lv else ''} · {fmt(coins)}코인")
        set_tip(self.info, harvest_tip(coins, False) + (" · 최고 레벨" if top_lv else ""))
        set_tip(self.btn, harvest_tip(coins, full))
        self._text("stage", self.stage, crop_stage_text(st))
        self.full_overlay.set_on(card_blocked(st, full) and not self.flash.active)
        if stage >= 3:
            if self._mode != "ripe":
                self.stack.setCurrentIndex(1)
                self._mode = "ripe"
                self.overlay.update()
            self._text("btn", self.btn, "수확")         # 값은 말풍선과 위 줄에 (수확하면 코인이 아니라 바구니로)
        else:
            pct = crop_pct(st)
            if self._mode != "grow":
                self.stack.setCurrentIndex(0)
                self._mode = "grow"
                self.overlay.update()             # '멈춤' 글자는 진행 바가 있을 때만
            if self._last.get("bar") != pct:
                self._last["bar"] = pct
                set_bar_value(self.bar, pct)          # 바로 다시 그리지 않고 모아서 (카드 줄 전체가 한 번에 그려짐)


class CardStrip(QScrollArea):
    """작물 카드를 가로로 늘어놓은 영역. 마우스 휠 / 아래 가는 막대로 좌우로 넘깁니다.
    보이는 너비는 NORMAL_W(1008) - 창 테두리 2 - 좌우 여백 24 = 982이고, 카드 6장(6 x 156 + 간격 5 x 8 = 976)에
    좌우 둘레 3씩을 더하면 딱 982라서 6장이 넘치지 않고 정확히 보입니다."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("cardstrip")           # 배경 그림이 비치게 바탕을 투명하게 (ui.theme.style)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setFixedHeight(CARD_H + 8)
        self.setFocusPolicy(Qt.NoFocus)           # 방향키로 넘기지 않음 (휠·막대로만)
        self.inner = QWidget()
        self.inner.setObjectName("clear")
        self.viewport().setAutoFillBackground(False)
        self.row = QHBoxLayout(self.inner)
        self.row.setContentsMargins(STRIP_SIDE, 4, STRIP_SIDE, 4)
        self.row.setSpacing(CARD_GAP)
        self.setWidget(self.inner)
        self.cards = []
        self.clear_rule = ""                      # 안쪽 판에 입힌 작물 칸 투명도 규칙 (bind 한 controller 에서 읽음)
        self._preview = None                      # 설정 창 슬라이더를 끄는 동안 미리 보는 투명도 % (None: 저장한 값)
        self._ctl = None
        self.fx = CardFx(self)                    # 매크로 의심 경고의 흔들림·땀방울 (의심 중이고 보일 때만 돎)
        self.look = ("#1d2618", "default")        # 경고 '멈춤' 글자 받침색(PANEL)과 글꼴 (set_look)
        self.basket_look = (None, "default")      # 바구니 알림 색(스킨 colors)과 글꼴 (set_basket_look)
        self._stored = None                       # 지난번에 본 Game.basket_count (처음 본 값은 알리지 않음)
        self._shake = 0

    # ----- 매크로 의심 경고 -----
    def set_suspect(self, on, animate=True):
        """매크로 의심이 켜지면 모든 카드에 경고를 겹치고 (animate 면 흔들림부터), 풀리면 치웁니다."""
        self.fx.set_on(on, animate)

    def set_look(self, panel, font_id):
        self.look = (panel, font_id)
        for c in self.cards:
            c.overlay.set_look(panel, font_id)

    def set_basket_look(self, colors, font_id):
        """바구니 알림('+N 🧺', '바구니 가득')의 스킨 색과 글꼴"""
        self.basket_look = (colors, font_id)
        for c in self.cards:
            c.pop.set_look(colors, font_id)
            c.full_overlay.set_look(colors, font_id)

    def shake_to(self, dx):
        """카드 줄을 좌우로 dx 픽셀 밉니다 (|dx| <= STRIP_SIDE). 줄 너비는 그대로라 스크롤 범위가 변하지 않음."""
        dx = max(-STRIP_SIDE, min(STRIP_SIDE, int(dx)))
        if dx != self._shake:
            self._shake = dx
            self.row.setContentsMargins(STRIP_SIDE + dx, 4, STRIP_SIDE - dx, 4)

    # ----- 설정 '작물 칸 투명도' -----
    def bind(self, ctl):
        """controller 를 연결해 설정·스킨이 바뀌면 카드 바탕 투명도를 바로 맞춥니다 (한 번만 연결)."""
        if ctl is None or ctl is self._ctl:
            return
        self._ctl = ctl
        ctl.changed.connect(self.on_changed)
        self.sync_clear()

    def _auto_bind(self):
        """아직 연결하지 않았으면 이 영역이 들어 있는 창(MainWindow)의 controller(ctl)에 연결합니다."""
        if self._ctl is None:
            ctl = getattr(self.window(), "ctl", None)
            if ctl is not None and hasattr(ctl, "changed"):
                self.bind(ctl)

    def on_changed(self, kinds):
        if kinds & {"settings", "cosmetics", "all"}:
            self._preview = None                  # 저장했으면(또는 다른 설정이 바뀌면) 저장한 값으로
            self.sync_clear()

    def preview_clear(self, clear):
        """저장하지 않고 투명도를 미리 보여 줍니다 (설정 창 슬라이더를 끄는 동안). None 이면 저장한 값으로."""
        self._auto_bind()
        self._preview = clear
        self.sync_clear()

    def current_clear(self):
        if self._preview is not None:
            return self._preview
        return self._ctl.card_clear() if self._ctl is not None else 0

    def sync_clear(self):
        """지금 스킨과 투명도로 안쪽 판의 규칙을 맞춥니다 (같으면 다시 입히지 않음). 새로 만든 카드도 판의 규칙을 따름."""
        skin = self._ctl.look_ids()[0] if self._ctl is not None else None
        rule = card_rule(skin, self.current_clear()) if skin is not None else ""
        if rule != self.clear_rule:
            self.clear_rule = rule
            self.inner.setStyleSheet(rule)

    def showEvent(self, e):
        self._auto_bind()
        super().showEvent(e)

    def card_ids(self):
        return [c.crop_id for c in self.cards]

    def rebuild(self, crops, on_harvest, on_name_click):
        """작물이 추가되거나 초기화될 때만 호출합니다. 카드를 처음부터 다시 만듭니다."""
        self._auto_bind()
        hide_if_within(self)
        for c in self.cards:
            self.row.removeWidget(c)
            c.setParent(None)
            c.deleteLater()
        self.cards = []
        for st in crops:
            card = CropCard(st["id"], on_name_click)
            card.harvest_clicked.connect(on_harvest)
            card.overlay.set_look(*self.look)
            card.pop.set_look(*self.basket_look)
            card.full_overlay.set_look(*self.basket_look)
            self.row.addWidget(card)
            card.show()                       # 화면에 이미 떠 있는 곳에 새로 넣은 위젯은 직접 보여 줘야 함
            card.overlay.set_on(self.fx.on, self.fx.frame)   # 경고 중에 새로 만든 카드도 같은 모양
            self.cards.append(card)
        self.inner.setFixedSize(inner_width(len(self.cards)), CARD_H + 8)

    def refresh(self, crops, harvest_coins, full=False, stored=None):
        """full: 바구니가 꽉 참 (카드 말풍선이 안내로, 멈춘 카드에 '바구니 가득').
        stored: Game.basket_count. 지난번보다 늘어난 작물 카드에서 '+N 🧺' 을 띄웁니다 (생략하면 지켜보지 않음)."""
        autos = auto_counts(self)
        new = self.note_stored(stored)
        for card, st in zip(self.cards, crops):
            card.update_card(st, harvest_coins(st), autos.get(st["id"], 0), full)
            if new.get(st["id"]):
                card.pop.add(new[st["id"]])

    def note_stored(self, stored):
        """담은 개수(Game.basket_count)를 기억하고 지난번보다 늘어난 수 {작물 이름: 수}를 돌려줍니다.
        기본 화면이 안 보일 때(미니) MainWindow 가 불러 두어, 돌아왔을 때 그동안 담긴 것을 한꺼번에 띄우지 않게 합니다."""
        if stored is None:
            return {}
        new = stored_delta(self._stored, stored)
        self._stored = dict(stored)
        return new

    def scroll_units(self, direction):
        """휠 한 칸: direction -1(왼쪽) / +1(오른쪽)"""
        sb = self.horizontalScrollBar()
        sb.setValue(sb.value() + direction * WHEEL_STEP)

    def wheelEvent(self, e):
        self.scroll_units(-1 if e.angleDelta().y() > 0 else 1)
        e.accept()
