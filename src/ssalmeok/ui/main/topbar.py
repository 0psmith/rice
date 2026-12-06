"""쌀먹 Qt - 기본 화면 상단 바: 총 타자 수, 레벨, 부스트 표시, 재화, 초당 횟수, 버튼(대메뉴·설정·최소화·닫기), 온라인 동기화 표시(작은 동그라미).
Tk 버전의 build_ui 윗부분 + update_total / update_top / update_boost_ui 자리입니다. 게임 상태는 읽기만 합니다.
글자는 배경 그림 위에 바로 놓이므로 테두리 글자(OutlineLabel)로 만듭니다 (배경 그림 스킨에서만 테두리가 보임).
매크로 의심 중에는 큰 숫자 옆에 🔒 를 붙입니다 (set_suspect). 서버 배율이 1이 아니면 레벨 반영 수 옆에 작은 표시(update_rates).
대메뉴와 설정 버튼 사이에 우편함 버튼(로그인했을 때만, 받을 우편이 있으면 빨간 도트 점 set_mail, 새 우편이 오면 통통 튐 hop_mail).
코인·보석 왼쪽에 바구니 표시(ui/main/basket_fx.py 의 BasketBadge: 그림 + '36/100', 담기면 튀고 꽉 차면 강조색, 누르면 바구니 창)."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QProgressBar, QSizePolicy, QVBoxLayout, QWidget

from ssalmeok.core.fmt import fmt
from ssalmeok.ui.main.basket_fx import BasketBadge
from ssalmeok.ui.theme.consts import BASKET_FULL_RED, BOOST_ROWS, BOOST_SLOT_H, BTN_GAP, BTN_IMG, LV_BAR_W, MONEY_IMG, MONEY_NAME, MONEY_TIP, SYNC_DOT
from ssalmeok.ui.theme.style import skin_colors
from ssalmeok.ui.theme.images import get_movie, get_pixmap
from ssalmeok.ui.widgets.tips import hide_if_within
from ssalmeok.ui.widgets.common import boost_text, full_text, make_clickable, set_bar_value, set_tip
from ssalmeok.ui.widgets.outline import OutlineLabel
from ssalmeok.ui.widgets.pixel_button import make_pixel_button
from ssalmeok.view.macro import LOCK
from ssalmeok.view.progress import exp_tip_text, level_progress
from ssalmeok.view.arcade import mail_button
from ssalmeok.view.rates import rates_badge

# 상단 버튼: (키, 글자, 말풍선, 강조 여부). 그림은 images/btn_<키>.png(누른 모양 btn_<키>_pressed.png)가 있으면 도트 그림으로,
# 없으면 글자 버튼. 그림 버튼은 글자가 안 보이므로 마우스를 올리면 말풍선으로 이름을 보여 줍니다.
# 상점·뽑기·공지 같은 창 버튼은 대메뉴 하나로 묶었습니다 (누르면 펼침 판, 목록은 view/menu.py)
# 우편함 버튼은 로그인했을 때만 보이고 받을 우편이 있으면 오른쪽 위에 빨간 도트 점 (set_mail, 이슈 #100)
BUTTONS = [("menu", "대메뉴", "대메뉴", True), ("mail", "우편함", "우편함", False), ("settings", "설정", "설정", False), ("minimize", "최소화", "최소화", False),
           ("close", "닫기", "닫기", False)]
BOOST_TIPS = {"crop": "작물 부스트", "level": "레벨 부스터"}      # 부스트 그림 말풍선


def pad(widget, left=0, top=0, right=0, bottom=0):
    """위젯 둘레에 여백을 줍니다 (여백 위젯으로 감쌈)."""
    box = QWidget()
    lay = QHBoxLayout(box)
    lay.setContentsMargins(left, top, right, bottom)
    lay.setSpacing(0)
    lay.addWidget(widget)
    return box


# 동기화 상태 -> 동그라미 색 (스킨 색 이름). 로그인하지 않았으면 동그라미를 숨김
SYNC_COLORS = {"synced": "HOT", "syncing": "GOLD", "offline": "SUB", "conflict": "GOLD", "other_device": "GOLD",
               "outdated": "GOLD", "helper": "HOT", "off": "SUB"}


class SyncDot(QWidget):
    """온라인 동기화 상태를 보여 주는 작은 동그라미 (말풍선에 설명, 누르면 계정 창).
    충돌·다른 기기면 금색, 같이 치는 중이면 평소 색의 테두리 고리 + 가운데 점."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("clear")
        self.setFixedSize(SYNC_DOT + 8, SYNC_DOT + 8)
        self.status = "off"
        self.colors = skin_colors(None)
        self.setVisible(False)

    def set_state(self, status, shown, tip):
        if status != self.status:
            self.status = status
            self.update()
        if shown != self.isVisible():
            if not shown:
                hide_if_within(self)
            self.setVisible(shown)
        set_tip(self, tip)

    def set_colors(self, colors):
        self.colors = colors
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        try:
            p.setRenderHint(QPainter.Antialiasing)
            color = QColor(self.colors[SYNC_COLORS.get(self.status, "SUB")])
            x = y = (self.width() - SYNC_DOT) / 2
            if self.status in ("conflict", "other_device", "helper"):
                p.setPen(color)
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(int(x), int(y), SYNC_DOT - 1, SYNC_DOT - 1)
                p.setBrush(color)
                p.setPen(Qt.NoPen)
                p.drawEllipse(int(x) + 3, int(y) + 3, SYNC_DOT - 6, SYNC_DOT - 6)
            else:
                p.setPen(Qt.NoPen)
                p.setBrush(color)
                if self.status == "syncing":
                    p.setOpacity(0.7)
                p.drawEllipse(int(x), int(y), SYNC_DOT, SYNC_DOT)
        finally:
            p.end()


class TopBar(QWidget):
    def __init__(self, actions, parent=None):
        """actions: {"menu": 함수(대메뉴 판 열기·닫기), "settings": 함수, "minimize": 함수, "close": 함수, "levels": 함수, "account": 함수,
        "basket": 함수(바구니 창), "mail": 함수(우편함 창)}"""
        super().__init__(parent)
        self._last = {}
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 12, 12, 0)
        lay.setSpacing(0)

        # ----- 왼쪽: 큰 숫자(실제 타자 수) + 아래에 작게 레벨 반영 타자 수 -----
        tbox = QWidget()
        tl = QVBoxLayout(tbox)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(0)
        total_row = QHBoxLayout()
        total_row.setContentsMargins(0, 0, 0, 0)
        total_row.setSpacing(2)
        self.total_lbl = OutlineLabel("0")
        self.total_lbl.setObjectName("total")
        total_row.addWidget(self.total_lbl)
        self.lock_lbl = QLabel(LOCK)               # 매크로 의심 중에만 보임 (숫자가 멈췄다는 표시)
        self.lock_lbl.setObjectName("clear")
        self.lock_lbl.setStyleSheet("font-size: 18px;")
        sp = self.lock_lbl.sizePolicy()
        sp.setRetainSizeWhenHidden(True)           # 숨겨도 자리는 그대로 (나타날 때 옆의 레벨 표시가 밀리지 않게)
        self.lock_lbl.setSizePolicy(sp)
        self.lock_lbl.setVisible(False)
        total_row.addWidget(self.lock_lbl, 0, Qt.AlignVCenter)
        total_row.addStretch(1)
        tl.addLayout(total_row)
        exp_row = QWidget()
        er = QHBoxLayout(exp_row)
        er.setContentsMargins(0, 0, 0, 0)
        er.setSpacing(4)
        self.exp_lbl = OutlineLabel("")
        self.exp_lbl.setObjectName("sub")
        self.bonus_lbl = OutlineLabel("")
        self.bonus_lbl.setObjectName("gold9")
        # 폭이 모자랄 때 줄어드는 곳은 여기 하나 (부스터 글자 끝이 잘리고 전체는 말풍선). 버튼·재화·부스트는 줄지 않음
        self.bonus_lbl.setMinimumWidth(1)
        er.addWidget(self.exp_lbl)
        er.addWidget(self.bonus_lbl)
        er.addStretch(1)
        tl.addWidget(exp_row)
        lay.addWidget(tbox, 0, Qt.AlignBottom)

        # ----- 플레이어 레벨: 'Lv. 7' + 다음 레벨까지 진행 바 (클릭하면 레벨 표) -----
        self.lv_box = QWidget()
        vl = QVBoxLayout(self.lv_box)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(3)
        # 서버 배율이 1이 아닐 때만 보임 (예: '🎉 경험치 ×2', 말풍선에 전부). 'Lv.' 위 빈 곳에 둡니다:
        # 왼쪽 숫자 묶음 옆에 두면 상단 바 폭이 모자라 오른쪽 버튼이 눌려 밀림. 숨겨도 자리는 그대로(레벨 글자가 움직이지 않게)
        self.rates_lbl = OutlineLabel("")
        self.rates_lbl.setObjectName("gold9")
        rp = self.rates_lbl.sizePolicy()
        rp.setRetainSizeWhenHidden(True)
        self.rates_lbl.setSizePolicy(rp)
        self.rates_lbl.setVisible(False)
        vl.addWidget(self.rates_lbl, 0, Qt.AlignLeft)
        lv_row = QHBoxLayout()
        lv_row.setContentsMargins(0, 0, 0, 0)
        self.lvl_lbl = OutlineLabel("Lv. 1")
        self.lvl_lbl.setObjectName("lvl")
        self.lvl_sub = OutlineLabel("")
        self.lvl_sub.setObjectName("sub")
        self.lvl_sub.setMinimumWidth(1)            # 폭이 아주 모자라면(넓은 글꼴 + 로그인해 버튼이 늘었을 때) 끝이 잘림. 전체는 말풍선
        lv_row.addWidget(self.lvl_lbl)
        lv_row.addSpacing(12)
        lv_row.addStretch(1)
        lv_row.addWidget(self.lvl_sub)
        vl.addLayout(lv_row)
        self.lvl_bar = QProgressBar()
        self.lvl_bar.setRange(0, 1000)
        self.lvl_bar.setTextVisible(False)
        self.lvl_bar.setFixedSize(LV_BAR_W, 6)
        vl.addWidget(self.lvl_bar, 0, Qt.AlignLeft)
        make_clickable(self.lv_box, actions["levels"])
        lay.addWidget(pad(self.lv_box, 14, 0, 10, 8), 0, Qt.AlignBottom)

        lay.addStretch(1)

        # ----- 온라인 동기화 표시 (로그인했을 때만 보임) -----
        self.sync_dot = SyncDot()
        if actions.get("account"):
            make_clickable(self.sync_dot, actions["account"])
        lay.addWidget(pad(self.sync_dot, 0, 0, 8, 10), 0, Qt.AlignBottom)

        # ----- 초당 횟수 -----
        self.cps_lbl = OutlineLabel("")
        self.cps_lbl.setObjectName("cps")
        self.cps_lbl.setAlignment(Qt.AlignRight)
        lay.addWidget(pad(self.cps_lbl, 0, 0, 10, 6), 0, Qt.AlignBottom)

        # ----- 부스트 표시: 위 줄 작물 부스트, 아래 줄 레벨 부스터. 줄 자리는 고정, 켜진 것만 보임 -----
        boost_col = QWidget()
        bl = QVBoxLayout(boost_col)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(0)
        self.bw = {}
        for kind in BOOST_ROWS:
            row = QWidget()
            row.setFixedHeight(BOOST_SLOT_H)
            rl = QHBoxLayout(row)
            rl.setContentsMargins(0, 0, 0, 0)
            rl.setSpacing(0)
            rl.addStretch(1)
            box = QWidget()
            xl = QHBoxLayout(box)
            xl.setContentsMargins(0, 0, 0, 0)
            xl.setSpacing(4)
            movie = get_movie(kind)
            gif = None
            if movie is not None:
                gif = QLabel()
                gif.setMovie(movie)
                set_tip(gif, BOOST_TIPS[kind])
                xl.addWidget(gif)
            text = OutlineLabel("")
            text.setObjectName("boost")
            set_tip(text, BOOST_TIPS[kind])
            xl.addWidget(text)
            rl.addWidget(box)
            box.setVisible(False)
            bl.addWidget(row)
            self.bw[kind] = {"box": box, "text": text, "movie": movie, "on": False}
        lay.addWidget(pad(boost_col, 0, 0, 10, 8), 0, Qt.AlignBottom)

        # ----- 바구니: 그림 + '36/100' (재화 두 줄 높이의 가운데) -----
        self.basket = BasketBadge(2 * BOOST_SLOT_H)
        if actions.get("basket"):
            make_clickable(self.basket, actions["basket"])
        lay.addWidget(pad(self.basket, 0, 0, 10, 8), 0, Qt.AlignBottom)

        # ----- 재화: 위 코인, 아래 보석 -----
        money_col = QWidget()
        ml = QVBoxLayout(money_col)
        ml.setContentsMargins(0, 0, 0, 0)
        ml.setSpacing(0)
        self.money = {}
        for kind in ("coin", "gem"):
            row = QWidget()
            row.setFixedHeight(BOOST_SLOT_H)
            rl = QHBoxLayout(row)
            rl.setContentsMargins(0, 0, 0, 0)
            rl.setSpacing(4)
            pm = get_pixmap(f"{kind}_16px", MONEY_IMG)
            pic = None
            if pm is not None:
                pic = QLabel()
                pic.setPixmap(pm)
                set_tip(pic, MONEY_TIP[kind])                 # 그림: 무엇인지와 얻는 법
                rl.addWidget(pic)
            lbl = OutlineLabel("0")
            lbl.setObjectName(kind)
            rl.addWidget(lbl)
            rl.addStretch(1)
            ml.addWidget(row)
            self.money[kind] = {"lbl": lbl, "pic": pic, "icon": pm is not None}
        lay.addWidget(pad(money_col, 0, 0, 10, 8), 0, Qt.AlignBottom)

        # ----- 버튼 묶음: 버튼 둘레를 받침(PANEL 색)으로 감쌈 -----
        btnbox = QFrame()
        btnbox.setObjectName("btnbox")
        hl = QHBoxLayout(btnbox)
        hl.setContentsMargins(6, 6, 6, 6)
        hl.setSpacing(BTN_GAP)
        self.buttons = {}
        for key, text, tip, primary in BUTTONS:
            hl.addWidget(self.make_btn(key, text, primary, actions[key], tip))
        self.buttons["mail"].setVisible(False)                         # 로그인하면 보임 (set_mail)
        btnbox.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)     # 폭이 모자라도 버튼 묶음은 눌리지 않음
        lay.addWidget(pad(btnbox, 0, 0, 0, 6), 0, Qt.AlignBottom)

    def make_btn(self, key, text, primary, command, tip=""):
        """상단 버튼. images/btn_<key>.png 가 있으면 도트 그림 버튼(누르면 btn_<key>_pressed.png)으로, 없으면 글자 버튼으로 만듭니다.
        tip: 말풍선 글자 (앱이 직접 그리는 말풍선이라 스킨 색과 글꼴을 따름)"""
        btn = make_pixel_button(key, BTN_IMG, text, command, tip or text, "hot" if primary else "plain")
        self.buttons[key] = btn
        if key == "menu" and hasattr(btn, "set_hold_on_release"):
            btn.set_hold_on_release(True)      # 누르면 판이 열림: 뗄 때 평소 모양이 한 번 그려지지 않게 (이슈 #107)
        return btn

    def _text(self, key, widget, text):
        if self._last.get(key) != text:
            self._last[key] = text
            widget.setText(text)

    def set_mail(self, logged_in, n):
        """우편함 버튼: 로그인했을 때만 보이고, 받을 우편(n)이 있으면 오른쪽 위에 빨간 도트 점 (어느 스킨에서도 같은 색)"""
        shown, dot, tip = mail_button(logged_in, n)
        btn = self.buttons["mail"]
        if shown == btn.isHidden():
            if not shown:
                hide_if_within(btn)
            btn.setVisible(shown)
        if hasattr(btn, "set_badge"):
            btn.set_badge(BASKET_FULL_RED if dot else None)
        set_tip(btn, tip)

    def set_suspect(self, on):
        """매크로 의심 중이면 큰 숫자 옆에 🔒"""
        if bool(on) == self.lock_lbl.isHidden():
            self.lock_lbl.setVisible(bool(on))

    # ----- 갱신 (바뀐 것만 고침) -----
    def update_total(self, game):
        self._text("total", self.total_lbl, fmt(game.total))
        set_tip(self.total_lbl, full_text(game.total, "회"))
        self._text("exp", self.exp_lbl, f"레벨 반영 {fmt(game.exp)}")
        bonus = game.exp - game.total
        self._text("bonus", self.bonus_lbl, f"+{fmt(bonus)}" if bonus > 0 else "")     # 짧게 (말풍선에 '(+부스터 …)')
        tip = exp_tip_text(game)
        set_tip(self.exp_lbl, tip)
        set_tip(self.bonus_lbl, tip)

    def update_rates(self, game):
        """서버 배율 표시 (모두 1이면 숨김)"""
        badge = rates_badge(getattr(game, "rates", None))
        if badge is None:
            if not self.rates_lbl.isHidden():
                self.rates_lbl.setVisible(False)
            return
        text, tip = badge
        self._text("rates", self.rates_lbl, text)
        set_tip(self.rates_lbl, tip)
        if self.rates_lbl.isHidden():
            self.rates_lbl.setVisible(True)

    def update_top(self, game):
        """레벨, 레벨 진행 바, 코인, 보석, 바구니, 배율 표시"""
        self.update_rates(game)
        lv, sub, ratio = level_progress(game.exp)
        self._text("lvl", self.lvl_lbl, f"Lv. {lv}")
        self._text("lvl_sub", self.lvl_sub, sub)
        set_tip(self.lvl_sub, sub)
        val = int(1000 * ratio)
        if self._last.get("lvl_bar") != val:
            self._last["lvl_bar"] = val
            set_bar_value(self.lvl_bar, val)
        for kind, value in (("coin", game.farm["coins"]), ("gem", game.gems)):
            m = self.money[kind]
            text = fmt(value) if m["icon"] else f"{fmt(value)} {MONEY_NAME[kind]}"
            self._text(kind, m["lbl"], text)
            set_tip(m["lbl"], full_text(value, " " + MONEY_NAME[kind]))
        self.basket.set_state(game.basket_used(), game.basket_cap())

    def update_cps(self, game):
        self._text("cps", self.cps_lbl, f"초당 {game.cur_cps}회\n최고 {game.best}회")

    def update_boosts(self, game):
        """부스트 표시를 현재 상태에 맞춥니다 (남은 시간 글자, 보이기/숨기기).
        GIF 재생은 창이 보일 때만 하도록 MainWindow.sync_movies 가 정합니다 (기본·미니가 같은 그림을 같이 씀)."""
        for kind in BOOST_ROWS:
            w = self.bw[kind]
            info = game.boost_info(kind)
            on = info is not None
            if on:
                self._text("boost_" + kind, w["text"], boost_text(game, kind, name=w["movie"] is None))
            if on != w["on"]:
                w["on"] = on
                if not on:
                    hide_if_within(w["box"])
                w["box"].setVisible(on)
