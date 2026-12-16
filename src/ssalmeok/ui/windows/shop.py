"""쌀먹 Qt - 상점 창. 별도 창의 공통 틀(ui.widgets.popup.PopupWindow)을 씁니다.
탭(새 작물 / 레벨업 / 기능 / 색상 / 배경 / 효과 / 글꼴) 아래에 줄이 카드 모양으로 늘어서고 마우스 휠로 스크롤합니다.
무엇을 보여 줄지는 view.shop(계산만), 사고 파는 일은 controller(buy / preview / set_skin / set_font,
기능 탭의 보석 줄은 buy_slot)가 맡고,
이 창은 controller.changed 를 받아 다시 그립니다.
배경 탭의 스킨 썸네일은 백그라운드에서 만들고(ui/theme/thumbs.py), 처음 만드는 동안은 그 자리에 스피너를 보입니다 (이슈 #198).
스킨·효과 줄의 [구매]는 기간제로도 살 수 있으면(줄의 rent) 기간제(7일)/영구 고르기 상자(ask_term)를 먼저 띄웁니다 (이슈 #159).
미리보기는 15초 뒤 controller 가 저절로 끝내고, 위 알림 줄에 남은 초를 보입니다 (이슈 #264)."""
from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ssalmeok.ui.theme.consts import (PREVIEW_TICK_MS, SHOP_FLASH_MS, SHOP_IMG, SHOP_LIST_H, SHOP_TABS, SKIN_THUMB_H,
                                      SKIN_THUMB_W)
from ssalmeok.ui.theme.images import crop_pixmap
from ssalmeok.ui.theme.skinart import ART
from ssalmeok.ui.theme.style import font_css, font_spec, skin_colors
from ssalmeok.core.balance.cosmetics import EFFECT_BY_ID, SKIN_BY_ID
from ssalmeok.ui.widgets.common import MoneyBox, button, clear, label, swatch_row
from ssalmeok.ui.widgets.dialog import choose
from ssalmeok.ui.widgets.popup import PopupWindow
from ssalmeok.ui.widgets.spinner import ThumbSlot
from ssalmeok.view.cosmetics import can_preview, preview_note, rent_choice
from ssalmeok.view.shop import item_key, tab_items, tab_sig


class ShopWindow(PopupWindow):
    KINDS = frozenset({"money", "crops", "cosmetics"})

    def __init__(self, win):
        """win: MainWindow (부모로 두면 같은 스타일시트(스킨·글꼴)를 그대로 물려받아 스킨을 바꾸면 같이 바뀜)"""
        super().__init__(win, "상점", "shopwin")
        self.tab = 0
        self._sig = None                # 지금 보이는 줄의 '모양' (같으면 줄을 다시 만들지 않음)
        self._lacks = []                # [(MoneyBox, 가격)] 코인·보석 부족 숫자 (재화는 MoneyBox.kind)
        self._rows = {}                 # {item_key: 줄 틀} 산 줄을 반짝이게 찾는 용도
        self._flash = None
        self._flash_token = 0
        self._to_top = False
        self.head_lay.setContentsMargins(14, 12, 10, 8)
        self.gem_box = MoneyBox("gem", "gem")       # 기능 탭의 동물 칸은 보석으로 삼
        self.add_head_widget(self.gem_box)
        self.coin_box = MoneyBox("coin", "coin")
        self.add_head_widget(self.coin_box)
        self.tab_btns = self.make_tabs(SHOP_TABS, self.select_tab)

        self.banner = QFrame()                       # 미리보기 알림 줄 (미리보기 중일 때만 보임)
        self.banner.setObjectName("banner")
        bl = QHBoxLayout(self.banner)
        bl.setContentsMargins(10, 4, 6, 4)
        self.banner_lbl = QLabel("")
        self.banner_lbl.setWordWrap(True)            # 세 종류를 같이 보면 글이 길어 창이 넓어지지 않게
        bl.addWidget(self.banner_lbl, 1)
        bl.addWidget(button("미리보기 끝내기", "ghost", lambda _=False: self.ctl.end_preview()))
        self.outer.addWidget(self.banner)
        self.banner.setVisible(False)
        self.banner_tick = QTimer(self)              # 남은 초 글자 고치기 (미리보기 중일 때만 돎)
        self.banner_tick.setInterval(PREVIEW_TICK_MS)
        self.banner_tick.timeout.connect(self.update_banner)

        self.scroll = self.make_scroll(SHOP_LIST_H)
        self.outer.addWidget(self.scroll)
        self.style_tabs()

    def drag_bottom(self):
        return self.scroll.y()                      # 목록 위쪽(제목줄·탭)에서 끌어 옮김

    def closeEvent(self, e):
        self.ctl.end_preview()                      # 미리보기 중이면 원래 스킨·글꼴로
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
    def on_changed(self, kinds):
        self.refresh(force=bool(kinds & {"all", "cosmetics"}))

    def refresh(self, force=False):
        """코인·보석 숫자는 항상 고치고, 줄 구성이 바뀌었을 때만 줄을 다시 만듭니다 (모자란 숫자만 바뀌면 그 숫자만 고침)."""
        self.take_pending()
        have = self.have()
        self.coin_box.set_amount(have["coin"])
        self.gem_box.set_amount(have["gem"])
        self.update_banner()
        sig = tab_sig(self.game, self.tab, ART.has_art, self.ctl.pv)
        if sig == self._sig and not self._to_top and not force:
            for box, price in self._lacks:
                box.set_amount(max(0, price - have[box.kind]), " 부족")
            return
        self._sig = sig
        self.rebuild()

    def update_banner(self):
        """미리보기 알림 줄: 보는 것의 이름과 남은 초. 미리보기가 끝났으면 숨기고 시계도 멈춤"""
        text = preview_note(self.ctl.pv, self.ctl.preview_left())
        if self.banner_lbl.text() != text:
            self.banner_lbl.setText(text)
        self.banner.setVisible(bool(text))
        if not text:
            self.banner_tick.stop()
        elif not self.banner_tick.isActive():
            self.banner_tick.start()

    def bought(self, act, arg):
        """산 줄을 잠깐 반짝이게 표시 (다음에 줄이 새로 만들어질 때 적용). 사고 나서 '적용'·'구매 완료'로 바뀐 줄도 같은 줄."""
        self._flash = item_key(act, arg)

    def rebuild(self):
        keep = 0 if self._to_top else None
        self._to_top = False
        c = skin_colors(self.ctl.look_ids()[0])
        have = self.have()
        self._lacks = []
        self._rows = {}
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(12, 4, 12, 12)
        lay.setSpacing(8)
        shown = 0
        for kind, r in tab_items(self.game, self.tab, ART.has_art, self.ctl.pv):
            if kind == "sub":                        # 탭 안의 작은 제목 (기능 탭의 묶음)
                lay.addSpacing(6)
                lay.addWidget(label(r, "hdr"))
                continue
            shown += 1
            lay.addWidget(self.make_row(r, have, c))
        if shown == 0:
            lay.addSpacing(40)
            lay.addWidget(label("지금은 보여 줄 항목이 없어요", "sub", Qt.AlignCenter))
        lay.addStretch(1)
        self.swap(self.scroll, content, keep)
        self.start_flash()

    def have(self):
        """지금 가진 재화 {'coin': 코인, 'gem': 보석} (줄의 cur 로 찾음)"""
        return {"coin": self.game.farm["coins"], "gem": self.game.gems}

    def make_row(self, r, have, colors):
        """줄 하나: [작물 그림] [이름 / 설명] [가격·버튼 또는 알림]"""
        frame = QFrame()
        frame.setObjectName("shoprow")
        self._rows[r["key"]] = frame
        hl = QHBoxLayout(frame)
        hl.setContentsMargins(12, 10, 12, 10)
        hl.setSpacing(10)
        if r["crop"]:                                # 수확 단계 그림 (없으면 빈 자리)
            pic = clear(QLabel())
            pic.setFixedSize(SHOP_IMG, SHOP_IMG)
            pm = crop_pixmap(r["crop"], 3, SHOP_IMG)
            if pm is not None:
                pic.setPixmap(pm)
            hl.addWidget(pic)
        if r["swatch"]:                              # 배경 그림이 있는 스킨: 그림 썸네일 (첫 장, 처음 만들 때는 스피너, 이슈 #198)
            pic = ThumbSlot(SKIN_THUMB_W + 2, SKIN_THUMB_H + 2)
            art = ART.thumb_async(r["arg"], SKIN_THUMB_W, SKIN_THUMB_H, pic.done)
            if art is not None:
                pic.setStyleSheet(f"border: 1px solid {colors['LINE']};")
                pic.fill(art)
                hl.addWidget(pic)
            else:
                pic.deleteLater()
        mid = clear(QWidget())
        ml = QVBoxLayout(mid)
        ml.setContentsMargins(0, 0, 0, 0)
        ml.setSpacing(2)
        if r["swatch"]:                              # 스킨 색 견본
            ml.addWidget(swatch_row(r["swatch"], colors["LINE"]))
        name = label(r["name"], "rname")
        if r["sample"]:                              # 글꼴 견본: 그 글꼴로 쓴 이름
            name.setStyleSheet(font_css(font_spec(r["sample"], 12, "bold")))
        ml.addWidget(name)
        desc = label(r["desc"], "rdesc")
        desc.setWordWrap(True)
        ml.addWidget(desc)
        hl.addWidget(mid, 1)

        right = clear(QWidget())
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(4)
        price = r["price"]
        act, arg = r["act"], r["arg"]
        if r["note"]:
            rl.addWidget(label(r["note"], "sub"), 0, Qt.AlignRight)
        elif r["btn"]:
            ctl = self.ctl
            cb = (lambda _=False, a=arg: ctl.set_font(a)) if act == "equip_font" \
                else (lambda _=False, a=arg: ctl.set_skin(a))
            rl.addWidget(button(r["btn"], "buy", cb), 0, Qt.AlignRight)
        elif price is not None:
            money = r["cur"]                         # 'coin' / 'gem' (기능 탭에는 둘이 섞여 있음)
            if r["tag"]:                             # 살 수 있을 때 붙는 작은 글자 (사용 중 (사면 5분 추가))
                rl.addWidget(label(r["tag"], "sub"), 0, Qt.AlignRight)
            pbox = MoneyBox(money, "price" if money == "coin" else "gemprice")
            pbox.set_amount(price)
            rl.addWidget(pbox, 0, Qt.AlignRight)
            brow = clear(QWidget())
            bl = QHBoxLayout(brow)
            bl.setContentsMargins(0, 0, 0, 0)
            bl.setSpacing(6)
            if act in ("skin", "font", "effect"):    # 미리보기 (스킨·글꼴·효과)
                if r["previewing"]:
                    bl.addWidget(label("미리보기 중", "hot9"))
                elif can_preview(self.game.farm, act, arg, self.game.wall()):   # 기간제로 쓰는 중이면 미리보기 없음
                    bl.addWidget(button("미리보기", "ghost", lambda _=False, a=act, g=arg: self.ctl.preview(a, g)))
            if r["can_buy"]:
                bl.addWidget(button("구매", "buy", lambda _=False, a=act, g=arg: self.press_buy(a, g)))
            else:
                need = price if r["rent"] is None else min(price, r["rent"])     # 기간제가 더 싸면 그만큼만 모자람
                lack = MoneyBox(money, "lack")
                lack.set_amount(max(0, need - have[money]), " 부족")
                self._lacks.append((lack, need))
                bl.addWidget(lack)
            rl.addWidget(brow, 0, Qt.AlignRight)
        hl.addWidget(right, 0, Qt.AlignVCenter)
        return frame

    def press_buy(self, act, arg):
        """구매 버튼: 반짝일 줄을 먼저 적어 두고 삽니다 (산 뒤 한 번 다시 그릴 때 반짝임)."""
        self.bought(act, arg)
        if act in ("slot", "walk_slot"):
            ok = self.ctl.buy_slot(act == "walk_slot")
        elif act in ("skin", "effect") and self.game.rent_price(act, arg) is not None:
            term = self.ask_term(act, arg)           # 기간제(7일) / 영구 고르기 (이슈 #159)
            if term is None:
                self._flash = None
                return
            ok = self.ctl.rent(act, arg) if term == "rent" else self.ctl.buy(act, arg)
        else:
            ok = self.ctl.buy(act, arg)
        if not ok:
            self._flash = None
            self.refresh()                           # 못 샀으면(그 사이 가격이 바뀜 등) 지금 상태로

    def ask_term(self, act, arg):
        """기간제/영구 고르기 상자 (view/cosmetics.py 의 rent_choice 글자, 코인이 모자란 쪽 버튼은 막음). 'rent' / 'perm' / None(취소)"""
        g = self.game
        table = SKIN_BY_ID if act == "skin" else EFFECT_BY_ID
        name = table[arg]["name"] if arg in table else arg
        left = g.rent_left(act, arg) if g.rented(act, arg) else 0
        title, text, buttons = rent_choice(name, g.price_for(act, arg) or 0, g.rent_price(act, arg), left, g.farm["coins"])
        return choose(self, title, text, buttons)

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
