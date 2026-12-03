"""쌀먹 Qt - 뽑기 창 (6-2단계). 테두리 없는 별도 창: 제목줄을 끌어 옮기고 ✕ 또는 Esc로 닫습니다.
탭: 기능(보석으로 사는 것) / 뽑기 / 내 동물(도감). 사고 뽑는 규칙은 game.Game, 줄 계산은 view.gacha이고,
이 창은 모양과 누른 뒤의 화면 반영(기본 화면 갱신, 동물 켜고 끄기, 저장)을 맡습니다."""
from PySide6.QtCore import QEasingCurve, QTimer, QVariantAnimation, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel, QLayout, QMessageBox, QPushButton,
                               QScrollArea, QVBoxLayout, QWidget)

from ssalmeok.core.animals import ANIMALS, ANIMAL_BY_ID
from ssalmeok.core.balance.gacha import ANIMAL_CHANCE, DUP_GEMS, GACHA_COST
from ssalmeok.ui.main.animals import _zoom
from ssalmeok.ui.theme.consts import (BANNER_H, BANNER_W, DEX_BOX, DEX_COLS, GACHA_H, GACHA_TABS, GACHA_W, POP_MS,
                       PULL_BTN_W)
from ssalmeok.view.gacha import dex_cells, feature_rows, feature_sig, toggle_on
from ssalmeok.ui.theme.images import get_pixmap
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


def _label(text, obj, align=None):
    lb = QLabel(text)
    lb.setObjectName(obj)
    if align is not None:
        lb.setAlignment(align)
    return lb


class PullButton(QLabel):
    """뽑기 그림 버튼. 누르면 눌린 그림, 버튼 위에서 뗐을 때만 뽑습니다 (밖에서 떼면 취소). can=False면 눌린 모양으로 두고 못 누름."""

    def __init__(self, normal, pressed, can, callback):
        super().__init__()
        self.normal, self.pressed, self.can, self.cb = normal, pressed, can, callback
        self.setObjectName("clear")
        self.setPixmap(pressed if not can and pressed is not None else normal)
        if can:
            self.setCursor(Qt.PointingHandCursor)

    def mousePressEvent(self, e):
        if self.can and e.button() == Qt.LeftButton:
            self.setPixmap(self.pressed or self.normal)
            e.accept()

    def mouseReleaseEvent(self, e):
        if self.can and e.button() == Qt.LeftButton:
            self.setPixmap(self.normal)
            if self.rect().contains(e.position().toPoint()):
                self.cb()


class PopPicture(QWidget):
    """그림을 작게 시작해 살짝 튀어나오며(0.35초) 제 크기가 되는 표시. 도트가 흐려지지 않게 확대합니다."""

    def __init__(self, pm, pop):
        super().__init__()
        self.setObjectName("clear")
        self.pm = pm
        self.s = 1.0
        self.setFixedSize(pm.width(), pm.height())
        self.anim = None
        if pop:
            self.s = 0.3
            self.anim = QVariantAnimation(self)
            self.anim.setStartValue(0.3)
            self.anim.setEndValue(1.0)
            self.anim.setDuration(POP_MS)
            self.anim.setEasingCurve(QEasingCurve.OutBack)
            self.anim.valueChanged.connect(self.set_scale)
            QTimer.singleShot(0, self.anim.start)

    def set_scale(self, v):
        self.s = float(v)
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        try:
            w, h = self.pm.width(), self.pm.height()
            p.translate(w / 2, h / 2)
            p.scale(self.s, self.s)
            p.drawPixmap(-w // 2, -h // 2, self.pm)
        finally:
            p.end()


class DexBox(QFrame):
    """도감 칸 하나(그림 상자). 눌렀다 그 안에서 떼면 callback."""

    def __init__(self, callback, on):
        super().__init__()
        self.setObjectName("dexbox")
        self.setProperty("on", "true" if on else "false")
        self.setFixedSize(DEX_BOX, DEX_BOX)
        self.cb = callback
        if callback is not None:
            self.setCursor(Qt.PointingHandCursor)

    def mousePressEvent(self, e):
        if self.cb is not None and e.button() == Qt.LeftButton:
            e.accept()
        else:
            super().mousePressEvent(e)

    def mouseReleaseEvent(self, e):
        if self.cb is not None and e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.cb()


class GachaWindow(QWidget):
    def __init__(self, win):
        """win: MainWindow (부모로 두면 같은 스타일시트(스킨·글꼴)를 물려받아 스킨을 바꾸면 같이 바뀜)"""
        super().__init__(win, Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.win = win
        self.game = win.game
        self.tab = 0                    # 0 기능 / 1 뽑기 / 2 내 동물
        self.dex_mode = 0               # 도감 선택 대상: 0 = 화면 안 동물 칸, 1 = 작업표시줄 동물 칸
        self.result = None              # 가장 최근 뽑기 결과 (저장 안 함)
        self.dex_msg = ""
        self._pop = False               # 방금 뽑았으면 결과 그림을 튀어나오게
        self._sig = None
        self._to_top = False
        self._stills = {}
        self._press = None
        self._dragging = False
        self.setObjectName("gachawin")
        self.setWindowTitle("뽑기")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(1, 1, 1, 1)
        outer.setSpacing(0)
        outer.setSizeConstraint(QLayout.SetFixedSize)

        head = _clear(QWidget())
        hl = QHBoxLayout(head)
        hl.setContentsMargins(14, 12, 10, 8)
        hl.addWidget(_label("뽑기", "stitle"))
        hl.addStretch(1)
        self.gem_box = MoneyBox("gem", "gem")
        hl.addWidget(self.gem_box)
        hl.addSpacing(10)
        hl.addWidget(_button("✕", "xbtn", self.close))
        outer.addWidget(head)

        tabs = _clear(QWidget())
        tl = QHBoxLayout(tabs)
        tl.setContentsMargins(10, 0, 10, 4)
        tl.setSpacing(2)
        self.tab_btns = []
        for i, name in enumerate(GACHA_TABS):
            b = _button(name, "tab", lambda _=False, i=i: self.select_tab(i))
            b.setCheckable(True)
            tl.addWidget(b)
            self.tab_btns.append(b)
        tl.addStretch(1)
        outer.addWidget(tabs)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setFixedSize(GACHA_W, GACHA_H)
        self.scroll.verticalScrollBar().setSingleStep(10)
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
        self.result = None              # 닫으면 결과 그림은 다음에 홍보 그림으로 돌아감
        self.dex_msg = ""
        super().closeEvent(e)

    # ----- 탭 -----
    def style_tabs(self):
        for i, b in enumerate(self.tab_btns):
            b.setChecked(i == self.tab)

    def select_tab(self, i):
        if i != self.tab:
            self.tab = i
            if i != 1:
                self.result = None      # 뽑기 탭을 나가면 결과 그림은 홍보 그림으로 돌아감
            self.dex_msg = ""
            self._to_top = True
        self.style_tabs()
        self.refresh(True)

    def select_dex_mode(self, mode):
        if mode == self.dex_mode:
            return
        self.dex_mode = mode
        self.dex_msg = ""
        self._to_top = True
        self.refresh(True)

    # ----- 갱신 -----
    def refresh(self, force=False):
        """위쪽 보석 숫자는 항상 고치고, 탭 안은 force이거나 도감이 아닐 때 모양이 바뀐 경우만 다시 만듭니다
        (보석이 늘 때마다 도감의 스크롤 위치가 튀지 않게)."""
        game = self.game
        self.gem_box.set_amount(game.gems)
        if self.tab == 2 and not force:
            return
        if self.tab == 1:                          # 뽑기 탭: 버튼을 누를 수 있는지만 영향
            sig = (1, game.gems >= GACHA_COST)
        else:                                      # 기능 탭: 상품을 살 수 있는지, 부스터 사용 중인지
            sig = feature_sig(game)
        if not force and sig == self._sig:
            return
        self._sig = sig
        self.rebuild()

    def rebuild(self):
        hide_all()
        bar = self.scroll.verticalScrollBar()
        keep = 0 if self._to_top else bar.value()
        self._to_top = False
        if self.tab == 0:
            content = self.build_features()
        elif self.tab == 1:
            content = self.build_pull()
        else:
            content = self.build_dex()
        old = self.scroll.takeWidget()             # 누른 버튼이 이 안에 있을 수 있어 바로 지우지 않고 나중에 지움
        self.scroll.setWidget(content)
        if old is not None:
            old.hide()
            old.deleteLater()
        bar.setValue(keep)
        QTimer.singleShot(0, lambda: bar.setValue(keep))

    # ----- 기능 탭 -----
    def build_features(self):
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(12, 4, 12, 12)
        lay.setSpacing(8)
        gems = self.game.gems
        for r in feature_rows(self.game):
            lay.addWidget(self.feature_row(r, gems))
        lay.addStretch(1)
        return content

    def feature_row(self, r, gems):
        frame = QFrame()
        frame.setObjectName("shoprow")
        hl = QHBoxLayout(frame)
        hl.setContentsMargins(12, 10, 12, 10)
        hl.setSpacing(10)
        mid = _clear(QWidget())
        ml = QVBoxLayout(mid)
        ml.setContentsMargins(0, 0, 0, 0)
        ml.setSpacing(2)
        ml.addWidget(_label(r["name"], "rname"))
        desc = _label(r["desc"], "rdesc")
        desc.setWordWrap(True)
        ml.addWidget(desc)
        hl.addWidget(mid, 1)
        right = _clear(QWidget())
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(4)
        if r["note"]:
            rl.addWidget(_label(r["note"], "sub"), 0, Qt.AlignRight)
        price = r["price"]
        if price is not None:
            pbox = MoneyBox("gem", "gemprice")
            pbox.set_amount(price)
            rl.addWidget(pbox, 0, Qt.AlignRight)
            if r["blocked"]:                      # 지금은 못 사는 이유 (다른 부스터가 켜져 있음 등)
                rl.addWidget(_label(r["blocked"], "lack"), 0, Qt.AlignRight)
            elif gems >= price:
                rl.addWidget(_button("구매", "buy", self.buy_callback(r)), 0, Qt.AlignRight)
            else:
                rl.addWidget(_label("보석 부족", "lack"), 0, Qt.AlignRight)
        hl.addWidget(right, 0, Qt.AlignVCenter)
        return frame

    def buy_callback(self, r):
        if r["act"] == "lboost":
            return lambda _=False, m=r["arg"]: self.buy_level_boost(m)
        if r["act"] == "slot":
            return lambda _=False: self.buy_slot()
        return lambda _=False: self.buy_walk_slot()

    # ----- 뽑기 탭 -----
    def still(self, aid, zoom):
        """동물 그림(서 있는 첫 장)을 zoom배로 (2배가 기본 크기). 없으면 None."""
        key = (aid, zoom)
        if key not in self._stills:
            frames = self.win.assets.frames(aid, "idle", False) or self.win.assets.frames(aid, "walk", False)
            pm = frames[0] if frames else None
            if pm is not None and zoom > 2:
                pm = _zoom(pm, zoom // 2)
            self._stills[key] = pm
        return self._stills[key]

    def build_pull(self):
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(12, 10, 12, 12)
        lay.setSpacing(8)
        pop, self._pop = self._pop, False
        ban = QFrame()
        ban.setObjectName("gbanner")
        ban.setFixedSize(BANNER_W, BANNER_H)
        bl = QVBoxLayout(ban)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setAlignment(Qt.AlignCenter)
        res = self.result
        if res is None:
            pm = get_pixmap("gacha_banner_384x204", BANNER_W)
            if pm is not None:
                pic = _clear(QLabel())
                pic.setPixmap(pm)
                bl.addWidget(pic, 0, Qt.AlignCenter)
            else:
                bl.addWidget(_label("뽑기", "stitle"), 0, Qt.AlignCenter)
        elif res["kind"] == "animal":
            pm = self.still(res["id"], 4)
            if pm is not None:
                bl.addWidget(PopPicture(pm, pop), 0, Qt.AlignHCenter)
            info = ANIMAL_BY_ID.get(res["id"])
            name = info["name"] if info else res["id"]
            bl.addWidget(_label(f"{name}를 뽑았어요!", "ghead", Qt.AlignCenter))
            new = res["count"] == 1
            bl.addWidget(_label("새로운 동물이에요!" if new else f"이미 있는 동물이에요 (지금 {res['count']}마리)",
                                "hdr" if new else "sub", Qt.AlignCenter))
        else:
            pm = get_pixmap("coin_16px", 64)
            if pm is not None:
                bl.addWidget(PopPicture(pm, pop), 0, Qt.AlignHCenter)
            bl.addWidget(_label(f"코인 {res['amount']:,}을 받았어요!", "gcoin", Qt.AlignCenter))
        lay.addWidget(ban, 0, Qt.AlignHCenter)

        brow = _clear(QWidget())
        row = QHBoxLayout(brow)
        row.setContentsMargins(2, 0, 2, 0)
        can = self.game.gems >= GACHA_COST
        info = _clear(QWidget())                   # 왼쪽: 모은 동물 수 / 확률
        il = QVBoxLayout(info)
        il.setContentsMargins(0, 0, 0, 0)
        il.setSpacing(2)
        got = sum(1 for a in ANIMALS if self.game.farm["animals"].get(a["id"], 0) > 0)
        pa = ANIMAL_CHANCE * 100
        il.addWidget(_label(f"모은 동물 {got}/{len(ANIMALS)}마리", "tbold"))
        il.addWidget(_label(f"동물 {pa:g}% · 코인 {100 - pa:g}%", "sub"))
        il.addStretch(1)
        row.addWidget(info, 1, Qt.AlignTop)
        right = _clear(QWidget())                  # 오른쪽: 버튼 + 그 아래 소모 재화
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(4)
        normal = get_pixmap("gacha_button_normal_60x24", PULL_BTN_W)
        pressed = get_pixmap("gacha_button_pressed_60x24", PULL_BTN_W)
        if normal is not None:
            rl.addWidget(PullButton(normal, pressed, can, self.do_pull), 0, Qt.AlignRight)
        else:
            b = _button("뽑기", "buy", self.do_pull)
            b.setEnabled(can)
            rl.addWidget(b, 0, Qt.AlignRight)
        crow = _clear(QWidget())
        cl = QHBoxLayout(crow)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(6)
        cost = MoneyBox("gem", "gemprice")
        cost.set_amount(GACHA_COST)
        cl.addWidget(cost)
        cl.addWidget(_label("1회" if can else "1회 · 보석 부족", "sub"))
        rl.addWidget(crow, 0, Qt.AlignRight)
        row.addWidget(right, 0, Qt.AlignTop)
        lay.addWidget(brow)
        lay.addStretch(1)
        return content

    # ----- 내 동물 탭 (도감) -----
    def build_dex(self):
        farm = self.game.farm
        walk = self.dex_mode == 1
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(14, 8, 14, 12)
        lay.setSpacing(6)
        top = _clear(QWidget())
        tl = QHBoxLayout(top)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(4)
        for i, (nm, n_on, n_all) in enumerate((("화면 안", len(farm["animal_on"]), farm["animal_slots"]),
                                              ("작업표시줄", len(farm["walk_on"]), farm["walk_slots"]))):
            b = _button(f"{nm} {n_on}/{n_all}", "tab", lambda _=False, i=i: self.select_dex_mode(i))
            b.setCheckable(True)
            b.setChecked(i == self.dex_mode)
            tl.addWidget(b)
        tl.addStretch(1)
        dup = self.game.dup_count()
        if dup:
            tl.addWidget(_button(f"중복 일괄 교환 (+{dup * DUP_GEMS})", "buy", self.exchange_dups))
        else:
            tl.addWidget(_label("중복 없음", "sub"))
        lay.addWidget(top)
        hint = ("칸을 눌러 작업표시줄 위를 걸을 동물을 고르세요" if walk
                else "칸을 눌러 화면 안에 나올 동물을 고르세요")
        lay.addWidget(_label(self.dex_msg or hint, "gold9" if self.dex_msg else "sub"))
        grid_box = _clear(QWidget())
        grid = QGridLayout(grid_box)
        grid.setContentsMargins(0, 4, 0, 0)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(10)
        for i, cell in enumerate(dex_cells(farm, walk)):
            grid.addWidget(self.dex_cell(cell), i // DEX_COLS, i % DEX_COLS, Qt.AlignTop)
        lay.addWidget(grid_box, 0, Qt.AlignHCenter)
        lay.addStretch(1)
        return content

    def dex_cell(self, cell):
        aid, n = cell["id"], cell["n"]
        holder = _clear(QWidget())
        vl = QVBoxLayout(holder)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(2)
        box = DexBox((lambda a=aid: self.toggle_animal(a)) if n else None, cell["on"])
        gl = QGridLayout(box)
        gl.setContentsMargins(2, 2, 2, 2)
        if n:
            pm = self.still(aid, 2)
            if pm is not None:
                pic = _clear(QLabel())
                pic.setPixmap(pm)
                pic.setAttribute(Qt.WA_TransparentForMouseEvents, True)
                gl.addWidget(pic, 0, 0, Qt.AlignCenter)
            else:
                gl.addWidget(_label(cell["name"], "dexname", Qt.AlignCenter), 0, 0, Qt.AlignCenter)
        else:
            gl.addWidget(_label("?", "qmark", Qt.AlignCenter), 0, 0, Qt.AlignCenter)
        if n >= 2:
            cnt = _label(f"x{n}", "cnt")
            cnt.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            gl.addWidget(cnt, 0, 0, Qt.AlignBottom | Qt.AlignRight)
        if cell["on"]:
            chk = _label("✔", "hdr")
            chk.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            gl.addWidget(chk, 0, 0, Qt.AlignTop | Qt.AlignLeft)
        vl.addWidget(box, 0, Qt.AlignHCenter)
        vl.addWidget(_label(cell["name"] if n else "???", "dexname" if n else "rdesc", Qt.AlignCenter))
        return holder

    # ----- 동작 (누른 뒤 화면 반영과 저장은 MainWindow의 함수를 씀) -----
    def buy_level_boost(self, mult):
        res = self.game.buy_level_boost(mult)
        self.win.handle_expired()
        if res == "blocked":                       # 다른 배수가 켜져 있으면 못 삼
            self.refresh(True)
            return
        if res != "ok":
            return
        self.win.update_boosts()
        self.win.refresh_farm()
        self.refresh(True)
        self.win.save_now()

    def buy_slot(self):
        if not self.game.buy_slot():
            return
        self.dex_msg = ""
        self.win.refresh_farm()
        self.refresh(True)
        self.win.save_now()

    def buy_walk_slot(self):
        if not self.game.buy_walk_slot():
            return
        self.dex_msg = ""
        self.win.refresh_farm()
        self.refresh(True)
        self.win.save_now()

    def do_pull(self):
        res = self.game.do_pull()
        if res is None:
            return
        self.result = res
        self._pop = True
        self.win._unsaved = True
        self.win.refresh_farm()
        self.refresh(True)
        self.win.save_now()

    def toggle_animal(self, aid):
        walk = self.dex_mode == 1
        self.dex_msg = toggle_on(self.game.farm, walk, aid)
        self.win._unsaved = True
        if walk:
            self.win.sync_walkers()
        else:
            self.win.sync_animals()
        self.refresh(True)
        self.win.save_now()

    def confirm(self, title, text, yes, no):
        box = QMessageBox(self)
        box.setWindowTitle(title)
        box.setText(text)
        box.setIcon(QMessageBox.Question)
        yb = box.addButton(yes, QMessageBox.YesRole)
        box.addButton(no, QMessageBox.NoRole)
        box.exec()
        return box.clickedButton() is yb

    def exchange_dups(self):
        dup = self.game.dup_count()
        if not dup:
            return
        if not self.confirm("중복 교환", f"중복 {dup}마리를 보석 {dup * DUP_GEMS}개로 바꿀까요?\n"
                                         "(동물은 종류마다 한 마리씩 남아요)", "교환", "취소"):
            return
        self.game.exchange_dups()
        self.dex_msg = f"보석 {dup * DUP_GEMS}개를 받았어요"
        self.win.refresh_farm()
        self.refresh(True)
        self.win.save_now()
