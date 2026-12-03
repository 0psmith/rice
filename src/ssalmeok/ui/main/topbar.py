"""쌀먹 Qt - 기본 화면 상단 바: 총 타자 수, 레벨, 부스트 표시, 재화, 초당 횟수, 버튼.
Tk 버전의 build_ui 윗부분 + update_total / update_top / update_boost_ui 자리입니다. 게임 상태는 읽기만 합니다."""
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout, QWidget

from ssalmeok.core.balance.levels import level_of, next_level_info
from ssalmeok.core.fmt import fmt
from ssalmeok.ui.theme.consts import BOOST_ROWS, BOOST_SLOT_H, BTN_IMG, LV_BAR_W, MONEY_IMG, MONEY_NAME
from ssalmeok.ui.theme.images import get_movie, get_pixmap
from ssalmeok.ui.widgets.tips import hide_all
from ssalmeok.ui.widgets.common import boost_text, full_text, make_clickable, set_tip

# 상단 버튼: (키, 글자, 동작 이름, 강조 여부). 그림은 images/btn_<키>.png 가 있으면 그림으로, 없으면 글자 버튼
BUTTONS = [("shop", "상점", True), ("gacha", "뽑기", False), ("notice", "공지", False),
           ("settings", "설정", False), ("minimize", "최소화", False), ("close", "닫기", False)]


def pad(widget, left=0, top=0, right=0, bottom=0):
    """위젯 둘레에 여백을 줍니다 (여백 위젯으로 감쌈)."""
    box = QWidget()
    lay = QHBoxLayout(box)
    lay.setContentsMargins(left, top, right, bottom)
    lay.setSpacing(0)
    lay.addWidget(widget)
    return box


def exp_tip_text(game):
    """레벨 반영 타자 수 말풍선 글자 (이미 전부 다 보이면 빈 글자)"""
    exp, total = game.exp, game.total
    if fmt(exp) == f"{exp:,}" and fmt(exp - total) == f"{exp - total:,}":
        return ""
    lines = [f"레벨 반영 {exp:,}"]
    if exp > total:
        lines.append(f"(+부스터 {exp - total:,})")
    return "\n".join(lines)


class TopBar(QWidget):
    def __init__(self, actions, parent=None):
        """actions: {"shop": 함수, "gacha": 함수, "notice": 함수, "settings": 함수, "minimize": 함수, "close": 함수, "levels": 함수}"""
        super().__init__(parent)
        self._last = {}
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 0)
        lay.setSpacing(0)

        # ----- 왼쪽: 큰 숫자(실제 타자 수) + 아래에 작게 레벨 반영 타자 수 -----
        tbox = QWidget()
        tl = QVBoxLayout(tbox)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(0)
        self.total_lbl = QLabel("0")
        self.total_lbl.setObjectName("total")
        tl.addWidget(self.total_lbl)
        exp_row = QWidget()
        er = QHBoxLayout(exp_row)
        er.setContentsMargins(0, 0, 0, 0)
        er.setSpacing(4)
        self.exp_lbl = QLabel("")
        self.exp_lbl.setObjectName("sub")
        self.bonus_lbl = QLabel("")
        self.bonus_lbl.setObjectName("gold9")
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
        lv_row = QHBoxLayout()
        lv_row.setContentsMargins(0, 0, 0, 0)
        self.lvl_lbl = QLabel("Lv. 1")
        self.lvl_lbl.setObjectName("lvl")
        self.lvl_sub = QLabel("")
        self.lvl_sub.setObjectName("sub")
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
        lay.addWidget(pad(self.lv_box, 28, 0, 16, 8), 0, Qt.AlignBottom)

        lay.addStretch(1)

        # ----- 초당 횟수 -----
        self.cps_lbl = QLabel("")
        self.cps_lbl.setObjectName("cps")
        self.cps_lbl.setAlignment(Qt.AlignRight)
        lay.addWidget(pad(self.cps_lbl, 0, 0, 18, 6), 0, Qt.AlignBottom)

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
                xl.addWidget(gif)
            text = QLabel("")
            text.setObjectName("boost")
            xl.addWidget(text)
            rl.addWidget(box)
            box.setVisible(False)
            bl.addWidget(row)
            self.bw[kind] = {"box": box, "text": text, "movie": movie, "on": False}
        lay.addWidget(pad(boost_col, 0, 0, 10, 8), 0, Qt.AlignBottom)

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
            if pm is not None:
                pic = QLabel()
                pic.setPixmap(pm)
                rl.addWidget(pic)
            lbl = QLabel("0")
            lbl.setObjectName(kind)
            rl.addWidget(lbl)
            rl.addStretch(1)
            ml.addWidget(row)
            self.money[kind] = {"lbl": lbl, "icon": pm is not None}
        lay.addWidget(pad(money_col, 0, 0, 14, 8), 0, Qt.AlignBottom)

        # ----- 버튼 묶음: 버튼 둘레를 받침(PANEL 색)으로 감쌈 -----
        btnbox = QFrame()
        btnbox.setObjectName("btnbox")
        hl = QHBoxLayout(btnbox)
        hl.setContentsMargins(6, 6, 6, 6)
        hl.setSpacing(6)
        self.buttons = {}
        for key, text, primary in BUTTONS:
            hl.addWidget(self.make_btn(key, text, primary, actions[key]))
        lay.addWidget(pad(btnbox, 0, 0, 0, 6), 0, Qt.AlignBottom)

    def make_btn(self, key, text, primary, command):
        """상단 버튼. images/btn_<key>.png 가 있으면 그림(글자 없이)으로, 없으면 글자 버튼으로 만듭니다."""
        pm = get_pixmap(f"btn_{key}", BTN_IMG)
        if pm is not None:
            btn = QPushButton()
            btn.setObjectName("imgbtn")
            btn.setIcon(QIcon(pm))
            btn.setIconSize(QSize(BTN_IMG, BTN_IMG))
            btn.setFixedSize(BTN_IMG + 4, BTN_IMG + 4)
        else:
            btn = QPushButton(text)
            btn.setObjectName("hot" if primary else "plain")
        btn.setCursor(Qt.PointingHandCursor)
        btn.setFocusPolicy(Qt.NoFocus)
        btn.clicked.connect(command)
        self.buttons[key] = btn
        return btn

    def _text(self, key, widget, text):
        if self._last.get(key) != text:
            self._last[key] = text
            widget.setText(text)

    # ----- 갱신 (바뀐 것만 고침) -----
    def update_total(self, game):
        self._text("total", self.total_lbl, fmt(game.total))
        set_tip(self.total_lbl, full_text(game.total, "회"))
        self._text("exp", self.exp_lbl, f"레벨 반영 {fmt(game.exp)}")
        bonus = game.exp - game.total
        self._text("bonus", self.bonus_lbl, f"(+부스터 {fmt(bonus)})" if bonus > 0 else "")
        tip = exp_tip_text(game)
        set_tip(self.exp_lbl, tip)
        set_tip(self.bonus_lbl, tip)

    def update_top(self, game):
        """레벨, 레벨 진행 바, 코인, 보석"""
        exp = game.exp
        self._text("lvl", self.lvl_lbl, f"Lv. {level_of(exp)}")
        info = next_level_info(exp)
        if info is None:
            sub, ratio = "최고 레벨", 1.0
        else:
            floor, nxt = info
            sub = f"다음 레벨까지 {nxt - exp:,}"
            ratio = (exp - floor) / (nxt - floor)
        self._text("lvl_sub", self.lvl_sub, sub)
        val = int(1000 * max(0.0, min(1.0, ratio)))
        if self._last.get("lvl_bar") != val:
            self._last["lvl_bar"] = val
            self.lvl_bar.setValue(val)
        for kind, value in (("coin", game.farm["coins"]), ("gem", game.gems)):
            m = self.money[kind]
            text = fmt(value) if m["icon"] else f"{fmt(value)} {MONEY_NAME[kind]}"
            self._text(kind, m["lbl"], text)
            set_tip(m["lbl"], full_text(value, " " + MONEY_NAME[kind]))

    def update_cps(self, game):
        self._text("cps", self.cps_lbl, f"초당 {game.cur_cps}회\n최고 {game.best}회")

    def update_boosts(self, game):
        """부스트 표시를 현재 상태에 맞춥니다 (남은 시간 글자, 보이기/숨기기, GIF 움직임)."""
        for kind in BOOST_ROWS:
            w = self.bw[kind]
            info = game.boost_info(kind)
            on = info is not None
            if on:
                self._text("boost_" + kind, w["text"], boost_text(game, kind))
            if on != w["on"]:
                w["on"] = on
                w["box"].setVisible(on)
                if not on:
                    hide_all()
                mv = w["movie"]
                if mv is not None:
                    if on:
                        mv.start()
                    else:
                        mv.stop()
