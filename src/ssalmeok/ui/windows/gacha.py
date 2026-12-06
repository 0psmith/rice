"""쌀먹 Qt - 뽑기 창. 별도 창의 공통 틀(ui.widgets.popup.PopupWindow)을 씁니다.
탭: 뽑기 / 픽업(준비 중) / 내 동물(도감) / 이력 (보석으로 사는 레벨 부스터·동물 칸은 상점 > 기능 탭). 사고 뽑는 규칙은 core.game.Game, 줄과 글자 계산은 view.gacha,
누른 뒤의 상태 변경과 저장은 controller 가 맡습니다. 이 창은 모양과, controller.changed 를 받아 다시 그리는 일을 합니다.
이력 탭(이슈 #110)은 ctl.game_log(ui/game_log.py)의 load_history 로 서버 이력(로그인했을 때) 또는 이 컴퓨터 이력을 받아 보여 주고,
글자는 view.gacha_history 가 만듭니다. 탭을 열 때·창을 다시 열 때·뽑은 뒤·로그인이 바뀔 때 다시 받습니다."""
from PySide6.QtCore import QEasingCurve, QTimer, QVariantAnimation, Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QMessageBox, QVBoxLayout, QWidget

from ssalmeok.core import animals as core_animals
from ssalmeok.net.game_log import HISTORY_PAGE
from ssalmeok.ui.main.animals import _zoom
from ssalmeok.ui.theme.consts import (BANNER_H, BANNER_W, DEX_BOX, DEX_COLS, GACHA_H, GACHA_TABS, MULTI_COLS, MULTI_PIC,
                                      POP_MS, PULL10_BTN_W, PULL_BTN_W)
from ssalmeok.ui.theme.images import get_pixmap
from ssalmeok.ui.widgets.common import MoneyBox, button, clear, label, set_tip
from ssalmeok.ui.widgets.pixel_button import PixelButton
from ssalmeok.ui.widgets.popup import PopupWindow, modal
from ssalmeok.view.gacha import (PICKUP_SOON, PICKUP_TITLE, dex_cells, dex_hint, dex_modes, exchange_button, exchange_question,
                                 multi_cells, multi_summary, multi_tip, pull_info, pull_shape, result_lines, toggle_message)
from ssalmeok.view.gacha_history import (HIST_EMPTY, HIST_LOADING, HIST_MORE, HIST_MORE_FAILED, HIST_MORE_LOADING, HIST_REFRESH,
                                         entry_lines, more_visible, source_lines)
PULL_TAB, PICKUP_TAB, DEX_TAB, HIST_TAB = (GACHA_TABS.index(n) for n in ("뽑기", "픽업", "내 동물", "이력"))   # 탭 번호는 이름으로 찾음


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


class GachaWindow(PopupWindow):
    KINDS = frozenset({"money", "animals", "online"})

    def __init__(self, win):
        """win: MainWindow (부모로 두면 같은 스타일시트(스킨·글꼴)를 물려받아 스킨을 바꾸면 같이 바뀜)"""
        super().__init__(win, "뽑기", "gachawin")
        self.tab = 0                    # GACHA_TABS 의 번호: 뽑기 / 픽업 / 내 동물 / 이력
        self.dex_mode = 0               # 도감 선택 대상: 0 = 화면 안 동물 칸, 1 = 작업표시줄 동물 칸
        self.result = None              # 가장 최근 뽑기 결과 (저장 안 함): 1회면 dict, 연속 뽑기면 결과 list
        self._pulls = 0                 # 뽑은 횟수 (결과가 바뀌면 다시 그리려는 표시)
        self.dex_msg = ""
        self._pop = False               # 방금 뽑았으면 결과 그림을 튀어나오게
        self._sig = None
        self._to_top = False
        self._stills = {}
        self._stills_gen = core_animals.generation()
        self.hist = None                # 이력 탭 자료 (net.game_log.gacha_history 결과). None 이면 다음에 보일 때 받음
        self.hist_loading = False
        self.hist_gen = 0               # 받기 번호 (늦게 온 답은 버림)
        self.hist_shown = HISTORY_PAGE  # 보이는 줄 수 ([더 보기]로 늘림)
        self.hist_more = None           # 서버 다음 쪽 받기: None / "loading" / "failed"
        self.hist_uid = None            # 이력을 받을 때 로그인한 사용자 (바뀌면 다시 받음)
        self.hist_dev = ""              # 이 기기 번호 (다른 기기에서 뽑은 줄을 알아보려고)
        self.head_lay.setContentsMargins(14, 12, 10, 8)
        self.gem_box = MoneyBox("gem", "gem")
        self.add_head_widget(self.gem_box)
        self.tab_btns = self.make_tabs(GACHA_TABS, self.select_tab)
        self.scroll = self.make_scroll(GACHA_H)
        self.outer.addWidget(self.scroll)
        self.style_tabs()

    def drag_bottom(self):
        return self.scroll.y()                      # 목록 위쪽(제목줄·탭)에서 끌어 옮김

    def closeEvent(self, e):
        self.result = None              # 닫으면 결과 그림은 다음에 홍보 그림으로 돌아감
        self.dex_msg = ""
        self.drop_history()             # 다시 열면 이력을 새로 받음
        super().closeEvent(e)

    # ----- 탭 -----
    def style_tabs(self):
        for i, b in enumerate(self.tab_btns):
            b.setChecked(i == self.tab)

    def select_tab(self, i):
        if i != self.tab:
            self.tab = i
            if i != PULL_TAB:
                self.result = None      # 뽑기 탭을 나가면 결과 그림은 홍보 그림으로 돌아감
            if i == HIST_TAB:
                self.drop_history()     # 이력 탭을 열 때마다 새로 받음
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
    def on_changed(self, kinds):
        if "all" in kinds:                         # 초기화·불러오기: 예전 결과와 안내는 지움
            self.result = None
            self.dex_msg = ""
            self._stills.clear()                   # 동물 그림도 다시 (디버그 창에서 동물 목록을 바꾼 경우)
        login = "online" in kinds and self.tab == HIST_TAB and self.hist is not None and self._uid() != self.hist_uid
        if login:                                  # 로그인·로그아웃·다른 계정: 이력 출처가 바뀌므로 다시 받음
            self.drop_history()
        self.refresh("all" in kinds or login or (self.tab == DEX_TAB and "animals" in kinds))

    def shape(self):
        """지금 탭의 '모양'. 같으면 다시 만들지 않습니다 (보석 숫자만 바뀐 경우)."""
        return (0, pull_shape(self.game), self._pulls)

    def refresh(self, force=False):
        """위쪽 보석 숫자는 항상 고치고, 탭 안은 force이거나 모양이 바뀐 경우만 다시 만듭니다.
        도감은 동물이 바뀔 때만 다시 만듭니다 (보석이 늘 때마다 스크롤 위치가 튀지 않게)."""
        self.take_pending()
        self.gem_box.set_amount(self.game.gems)
        if self.tab != PULL_TAB:                   # 픽업(정적)·내 동물(도감)·이력은 모양 비교 없이 force일 때만
            if force:
                self._sig = None
                self.rebuild()
            return
        sig = self.shape()
        if not force and sig == self._sig:
            return
        self._sig = sig
        self.rebuild()

    def rebuild(self):
        keep = 0 if self._to_top else None
        self._to_top = False
        if self.tab == PULL_TAB:
            content = self.build_pull()
        elif self.tab == PICKUP_TAB:
            content = self.build_pickup()
        elif self.tab == HIST_TAB:
            if self.hist is None and not self.hist_loading:
                self.load_history()
            content = self.build_history()
        else:
            content = self.build_dex()
        self.swap(self.scroll, content, keep)

    # ----- 픽업 탭 -----
    def build_pickup(self):
        """이벤트 픽업 뽑기 자리. 아직 준비 중이라 안내 글만 가운데에 둡니다."""
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(14, 8, 14, 12)
        lay.addStretch(1)
        lay.addWidget(label(PICKUP_TITLE, "gold9"), 0, Qt.AlignHCenter)
        lay.addSpacing(6)
        lay.addWidget(label(PICKUP_SOON, "sub"), 0, Qt.AlignHCenter)
        lay.addStretch(2)
        return content

    # ----- 이력 탭 -----
    def _uid(self):
        on = getattr(self.ctl, "online", None)
        try:
            return on.auth.user_id if on is not None and on.logged_in else None
        except Exception:
            return None

    def drop_history(self):
        """받아 둔 이력을 버림 (다음에 이력 탭을 그릴 때 새로 받음). 받는 중인 답도 버림"""
        self.hist = None
        self.hist_loading = False
        self.hist_more = None
        self.hist_gen += 1

    def load_history(self):
        """이력 첫 쪽을 받습니다 (서버 이력은 스레드에서, 로그인하지 않았으면 이 컴퓨터 이력을 바로). 답이 오면 다시 그림"""
        self.hist_gen += 1
        gen = self.hist_gen
        self.hist_loading = True
        self.hist_more = None
        self.hist_shown = HISTORY_PAGE
        self.hist_uid = self._uid()
        svc = getattr(self.ctl, "game_log", None)
        self.hist_dev = svc.my_device() if svc is not None else ""
        now = [True]                                # 답이 바로 왔는지 (그리는 중이면 다시 그리지 않음)

        def done(res):
            if gen != self.hist_gen:
                return
            self.hist = res
            self.hist_loading = False
            if not now[0] and self.tab == HIST_TAB:
                self.refresh(True)
        if svc is None:
            done({"source": "local", "rows": [], "more": False, "why": "login"})
        else:
            svc.load_history(done)
        now[0] = False

    def reload_history(self):
        self.drop_history()
        self._to_top = True
        self.refresh(True)

    def show_more(self):
        """[더 보기]: 받아 둔 줄을 더 보이고, 다 보였으면 서버에서 다음 쪽을 받음"""
        h = self.hist
        if h is None:
            return
        rows = h["rows"]
        if self.hist_shown < len(rows):
            self.hist_shown += HISTORY_PAGE
            self.refresh(True)
            return
        svc = getattr(self.ctl, "game_log", None)
        ids = [r["id"] for r in rows if r.get("id")]
        if not h.get("more") or not ids or svc is None or self.hist_more == "loading":
            return
        gen = self.hist_gen
        self.hist_more = "loading"

        def done(res):
            if gen != self.hist_gen:
                return
            if res is None:
                self.hist_more = "failed"
            else:
                known = {r["cid"] for r in h["rows"] if r.get("cid")}
                h["rows"] = h["rows"] + [r for r in res["rows"] if not r.get("cid") or r["cid"] not in known]
                h["more"] = res["more"]
                self.hist_more = None
                self.hist_shown += HISTORY_PAGE
            self.refresh(True)
        self.refresh(True)                          # '불러오는 중...' 으로
        svc.more_history(min(ids), done)

    def build_history(self):
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(14, 8, 14, 12)
        lay.setSpacing(6)
        top = clear(QWidget())
        tl = QHBoxLayout(top)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(6)
        texts = clear(QWidget())
        xl = QVBoxLayout(texts)
        xl.setContentsMargins(0, 0, 0, 0)
        xl.setSpacing(0)
        h = self.hist
        if h is not None:
            name, note = source_lines(h)
            xl.addWidget(label(name, "tbold"))
            sub = label(note, "sub")
            sub.setWordWrap(True)
            xl.addWidget(sub)
        tl.addWidget(texts, 1)
        self.hist_refresh_btn = button(HIST_REFRESH, "ghost", lambda _=False: self.reload_history())
        self.hist_refresh_btn.setEnabled(not self.hist_loading)
        tl.addWidget(self.hist_refresh_btn, 0, Qt.AlignTop)
        lay.addWidget(top)
        self.hist_more_btn = None
        if h is None:
            lay.addWidget(label(HIST_LOADING, "sub"))
            lay.addStretch(1)
            return content
        rows = h["rows"]
        if not rows:
            lay.addWidget(label(HIST_EMPTY, "sub"))
            lay.addStretch(1)
            return content
        for r in rows[:self.hist_shown]:
            lay.addWidget(self.history_card(entry_lines(r, self.hist_dev)))
        if self.hist_more == "loading":
            lay.addWidget(label(HIST_MORE_LOADING, "sub"), 0, Qt.AlignHCenter)
        elif more_visible(self.hist_shown, rows, h.get("more")):
            if self.hist_more == "failed":
                fail = label(HIST_MORE_FAILED, "sub")
                fail.setWordWrap(True)
                lay.addWidget(fail)
            self.hist_more_btn = button(HIST_MORE, "ghost", lambda _=False: self.show_more())
            lay.addWidget(self.hist_more_btn, 0, Qt.AlignHCenter)
        lay.addStretch(1)
        return content

    def history_card(self, e):
        """이력 한 줄 카드: 때·회수·쓴 보석 / 결과 요약 / 받은 합 / 뽑은 순서대로 결과 / 다른 기기"""
        fr = QFrame()
        fr.setObjectName("shoprow")
        vl = QVBoxLayout(fr)
        vl.setContentsMargins(12, 8, 12, 8)
        vl.setSpacing(2)
        vl.addWidget(label(e["head"], "rdesc"))
        summary = label(e["summary"], "hdr" if e["new"] and not e["items"] else "rname")
        summary.setWordWrap(True)
        vl.addWidget(summary)
        if e["total"]:
            vl.addWidget(label(e["total"], "gcoin"))
        if e["items"]:
            items = label(" · ".join(t for t, _ in e["items"]), "rdesc")
            items.setWordWrap(True)
            vl.addWidget(items)
        if e["device"]:
            vl.addWidget(label(e["device"], "rdesc"))
        return fr

    # ----- 뽑기 탭 -----
    def still(self, aid, zoom):
        """동물 그림(서 있는 첫 장)을 zoom배로 (2배가 기본 크기). 없으면 None."""
        key = (aid, zoom)
        gen = core_animals.generation()
        if self._stills_gen != gen:                # 동물 목록이 바뀜 (서버 펫을 받음): 그림을 다시 읽음
            self._stills_gen = gen
            self._stills.clear()
        if key not in self._stills:
            assets = self.win.assets
            frames = assets.frames(aid, "idle", False) or assets.frames(aid, "walk", False)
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
        if isinstance(res, list):                  # 연속 뽑기: 배너 자리에 결과를 한꺼번에 (높이는 내용만큼)
            ban.setMinimumHeight(BANNER_H)
            ban.setMaximumHeight(16777215)
            self.fill_multi(bl, res, pop)
        elif res is None:
            pm = get_pixmap("gacha_banner_384x204", BANNER_W)
            if pm is not None:
                pic = clear(QLabel())
                pic.setPixmap(pm)
                bl.addWidget(pic, 0, Qt.AlignCenter)
            else:
                bl.addWidget(label("뽑기", "stitle"), 0, Qt.AlignCenter)
        else:
            pm = self.still(res["id"], 4) if res["kind"] == "animal" else get_pixmap(f"{res['kind']}_16px", 64)
            if pm is not None:
                bl.addWidget(PopPicture(pm, pop), 0, Qt.AlignHCenter)
            text = result_lines(res)
            if res["kind"] == "animal":
                bl.addWidget(label(text["title"], "ghead", Qt.AlignCenter))
                bl.addWidget(label(text["sub"], "hdr" if text["new"] else "sub", Qt.AlignCenter))
            else:
                bl.addWidget(label(text["title"], "gcoin", Qt.AlignCenter))
        lay.addWidget(ban, 0, Qt.AlignHCenter)

        brow = clear(QWidget())
        row = QHBoxLayout(brow)
        row.setContentsMargins(2, 0, 2, 0)
        pi = pull_info(self.game)
        can = pi["can"]
        info = clear(QWidget())                    # 왼쪽: 모은 동물 수 / 확률
        il = QVBoxLayout(info)
        il.setContentsMargins(0, 0, 0, 0)
        il.setSpacing(2)
        il.addWidget(label(f"모은 동물 {pi['got']}/{pi['total']}마리", "tbold"))
        odds = label(pi["odds"], "sub")
        odds.setWordWrap(True)                     # 버튼이 둘이라 자리가 좁음: 글꼴이 넓으면 줄을 바꿈
        il.addWidget(odds)
        il.addStretch(1)
        row.addWidget(info, 1, Qt.AlignTop)
        right = clear(QWidget())                  # 오른쪽: 버튼 + 그 아래 소모 재화
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(4)
        self.pull_btn = self.pull_column(rl, "gacha_button", 60, PULL_BTN_W, "뽑기", can, pi["cost"], "1회", self.do_pull)
        row.addWidget(right, 0, Qt.AlignTop)
        right10 = clear(QWidget())                # 그 오른쪽: 연속 뽑기 버튼 + 가격
        rl10 = QVBoxLayout(right10)
        rl10.setContentsMargins(0, 0, 0, 0)
        rl10.setSpacing(4)
        n = pi["multi"]
        self.multi_btn = self.pull_column(rl10, "gacha10_button", 62, PULL10_BTN_W, f"{n}회 뽑기", pi["multi_can"],
                                          pi["multi_cost"], f"{n}회", self.do_multi_pull)
        set_tip(self.multi_btn, multi_tip(pi))
        row.addWidget(right10, 0, Qt.AlignTop)
        lay.addWidget(brow)
        lay.addStretch(1)
        return content

    def pull_column(self, lay, img, src_w, width, text, can, price, unit, callback):
        """뽑기 버튼(도트 그림 버튼 PixelButton, 그림이 없으면 글자 버튼)과 그 아래 '💎 5 1회' 줄을 lay 에 넣고 버튼을 돌려줍니다.
        그림은 원본(src_w x 24)의 정수배(width)라 도트가 흐려지지 않습니다."""
        normal = get_pixmap(f"{img}_normal_{src_w}x24", width)
        pressed = get_pixmap(f"{img}_pressed_{src_w}x24", width)
        if normal is not None:
            btn = PixelButton(normal, pressed, (width, width * normal.height() // normal.width()))
            btn.set_dimmed(not can)                        # 못 뽑으면 흐리게, 눌러도 아무 일 없음
            btn.clicked.connect(lambda _=False, b=btn: None if b.dimmed else callback())
        else:
            btn = button(text, "buy", callback)
            btn.setEnabled(can)
        lay.addWidget(btn, 0, Qt.AlignRight)
        crow = clear(QWidget())
        cl = QHBoxLayout(crow)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(6)
        cost = MoneyBox("gem", "gemprice")
        cost.set_amount(price)
        cl.addWidget(cost)
        cl.addWidget(label(unit if can else f"{unit} · 보석 부족", "sub"))
        lay.addWidget(crow, 0, Qt.AlignRight)
        return btn

    def fill_multi(self, bl, results, pop):
        """연속 뽑기 결과: 맨 위 요약 두 줄, 아래에 뽑은 순서대로 칸 (그림 + 이름 + 새 동물/중복/받은 수)"""
        bl.setContentsMargins(8, 8, 8, 8)
        bl.setSpacing(2)
        head = multi_summary(results)
        bl.addWidget(label(head["title"], "ghead", Qt.AlignCenter))
        bl.addWidget(label(head["line"], "hdr", Qt.AlignCenter))
        if head["total"]:
            bl.addWidget(label(head["total"], "gcoin", Qt.AlignCenter))
        grid_box = clear(QWidget())
        grid = QGridLayout(grid_box)
        grid.setContentsMargins(0, 6, 0, 0)
        grid.setHorizontalSpacing(4)
        grid.setVerticalSpacing(4)
        for i, cell in enumerate(multi_cells(results)):
            grid.addWidget(self.multi_cell(cell, pop), i // MULTI_COLS, i % MULTI_COLS, Qt.AlignTop)
        bl.addWidget(grid_box, 0, Qt.AlignHCenter)

    def multi_cell(self, cell, pop):
        holder = clear(QWidget())
        holder.setFixedWidth((BANNER_W - 16 - 4 * (MULTI_COLS - 1)) // MULTI_COLS)
        vl = QVBoxLayout(holder)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(0)
        pic_box = clear(QWidget())                 # 그림 자리는 늘 같은 높이 (칸 줄이 맞게)
        pic_box.setFixedHeight(MULTI_PIC)
        pl = QVBoxLayout(pic_box)
        pl.setContentsMargins(0, 0, 0, 0)
        if cell["kind"] == "animal":
            pm = self.still(cell["id"], 2)
        else:
            pm = get_pixmap(f"{cell['kind']}_16px", 32)
        if pm is not None and pm.height() > MULTI_PIC:
            pm = pm.scaledToHeight(MULTI_PIC, Qt.FastTransformation)
        if pm is not None:
            pl.addWidget(PopPicture(pm, pop), 0, Qt.AlignCenter)
        vl.addWidget(pic_box)
        name = label(cell["name"], "dexname", Qt.AlignCenter)
        name.setWordWrap(True)
        vl.addWidget(name)
        obj = "hdr" if cell["new"] else ("sub" if cell["kind"] == "animal" else "cnt")
        vl.addWidget(label(cell["sub"], obj, Qt.AlignCenter))
        return holder

    # ----- 내 동물 탭 (도감) -----
    def build_dex(self):
        farm = self.game.farm
        walk = self.dex_mode == 1
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(14, 8, 14, 12)
        lay.setSpacing(6)
        top = clear(QWidget())
        tl = QHBoxLayout(top)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(4)
        for i, (nm, n_on, n_all) in enumerate(dex_modes(farm)):
            b = button(f"{nm} {n_on}/{n_all}", "tab", lambda _=False, i=i: self.select_dex_mode(i))
            b.setCheckable(True)
            b.setChecked(i == self.dex_mode)
            tl.addWidget(b)
        tl.addStretch(1)
        ex = exchange_button(self.game)             # 버튼은 늘 같은 자리에, 중복이 없으면 꺼 두고 까닭을 말풍선으로
        self.exchange_btn = button(ex["text"], "buy", self.exchange_dups)
        self.exchange_btn.setEnabled(ex["enabled"])
        set_tip(self.exchange_btn, ex["tip"])
        tl.addWidget(self.exchange_btn)
        lay.addWidget(top)
        lay.addWidget(label(self.dex_msg or dex_hint(walk), "gold9" if self.dex_msg else "sub"))
        grid_box = clear(QWidget())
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
        holder = clear(QWidget())
        vl = QVBoxLayout(holder)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(2)
        box = DexBox((lambda a=aid: self.toggle_animal(a)) if n else None, cell["on"])
        gl = QGridLayout(box)
        gl.setContentsMargins(2, 2, 2, 2)
        if n:
            pm = self.still(aid, 2)
            if pm is not None:
                pic = clear(QLabel())
                pic.setPixmap(pm)
                pic.setAttribute(Qt.WA_TransparentForMouseEvents, True)
                gl.addWidget(pic, 0, 0, Qt.AlignCenter)
            else:
                gl.addWidget(label(cell["name"], "dexname", Qt.AlignCenter), 0, 0, Qt.AlignCenter)
        else:
            gl.addWidget(label("?", "qmark", Qt.AlignCenter), 0, 0, Qt.AlignCenter)
        if n >= 2:
            cnt = label(f"x{n}", "cnt")
            cnt.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            gl.addWidget(cnt, 0, 0, Qt.AlignBottom | Qt.AlignRight)
        if cell["on"]:
            chk = label("✔", "hdr")
            chk.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            gl.addWidget(chk, 0, 0, Qt.AlignTop | Qt.AlignLeft)
        vl.addWidget(box, 0, Qt.AlignHCenter)
        vl.addWidget(label(cell["name"] if n else "???", "dexname" if n else "rdesc", Qt.AlignCenter))
        return holder

    # ----- 동작 (상태 변경과 저장은 controller, 다시 그리기는 changed 를 받아서) -----
    def do_pull(self):
        """한 번 뽑기. 결과를 적어 둔 뒤 한 번만 다시 그려서 결과 그림이 튀어나오는 모습이 남게 합니다."""
        with self.ctl.hold():
            res = self.ctl.pull()
            if res is not None:
                self.drop_history()                   # 이력은 다음에 이력 탭을 열 때 새로 받음
                self.result = res
                self._pop = True
                self._pulls += 1

    def do_multi_pull(self):
        """연속 뽑기 (1회 x MULTI_PULL, 할인·보장 없음). 한 동작이라 저장·알림도 한 번이고, 결과는 한꺼번에 보여 줍니다."""
        with self.ctl.hold():
            res = self.ctl.pull_many(pull_info(self.game)["multi"])
            if res is not None:
                self.drop_history()
                self.result = res
                self._pop = True
                self._pulls += 1

    def toggle_animal(self, aid):
        walk = self.dex_mode == 1
        with self.ctl.hold():
            res = self.ctl.toggle_animal(walk, aid)
            self.dex_msg = toggle_message(res, walk)
        if res not in ("on", "off"):                 # 바뀐 게 없으면 알림이 없으니 안내만 다시 그림
            self.refresh(True)

    def confirm(self, title, text, yes, no):
        box = QMessageBox(self)
        box.setWindowTitle(title)
        box.setText(text)
        box.setIcon(QMessageBox.Question)
        yb = box.addButton(yes, QMessageBox.YesRole)
        box.addButton(no, QMessageBox.NoRole)
        with modal():                                 # 떠 있는 동안 이 창을 다시 그리지 않음 (누른 버튼이 지워지지 않게)
            box.exec()
        return box.clickedButton() is yb

    def exchange_dups(self):
        text = exchange_question(self.game)
        if text is None or not self.confirm("중복 교환", text, "교환", "취소"):
            return
        with self.ctl.hold():
            gained = self.ctl.exchange_dups()
            if gained:
                self.dex_msg = f"보석 {gained}개를 받았어요"
