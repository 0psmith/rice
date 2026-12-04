"""쌀먹 Qt - 관리 창 (관리자·주인만 엶). 탭 세 개:
- 배율: 경험치 / 작물 자라는 속도 / 수확 코인 / 클릭 보석 확률을 0.1 ~ 10 으로 정하고 [적용]. 창을 열 때 서버 값을 칸에 넣고,
  [적용]은 바꾼 칸만 보냅니다. 3보다 큰 값이 있으면 한 번 더 묻습니다.
- 시즌: 지금 시즌 이름과 시작일, [새 시즌 시작] -> 이름을 두 번 같게 입력해야 켜지는 상자. 이 앱 버전(VERSION)을 최소 버전으로 보냄.
- 매크로 의심: 표시된 사람 목록 (닉네임, 레벨, 총 입력, 까닭, 마지막으로 올린 때)과 [풀기].
글자와 줄 계산은 view/admin.py, 통신은 net/admin.py (Admin). 통신은 ctl.online(OnlineService).call 로 스레드에서 하고,
결과가 오면 다시 그립니다. 오류는 상자 없이 창 안의 안내 카드로 보여 줍니다. 모든 관리 동작은 서버가 권한을 다시 확인합니다."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QAbstractSpinBox, QDoubleSpinBox, QHBoxLayout, QLineEdit, QMessageBox, QVBoxLayout, QWidget

from ssalmeok.net.admin import RATE_KEYS, RATE_MAX, RATE_MIN, Admin
from ssalmeok.ui.theme.consts import ADMIN_LIST_H, ADMIN_TABS
from ssalmeok.ui.widgets.common import button, clear, label
from ssalmeok.ui.widgets.popup import PopupWindow, modal, modal_active
from ssalmeok.ui.widgets.rows import RowsMixin
from ssalmeok.ui.windows.sync_choice import ChoiceDialog
from ssalmeok.update.version import VERSION
from ssalmeok.view import admin as A
from ssalmeok.view.online import can_admin

RATES, SEASON, FLAGS = 0, 1, 2          # 탭 번호 (ADMIN_TABS 순서)
SPIN_W = 74                             # 배율 입력 칸 너비


class RateBox(QDoubleSpinBox):
    """배율 입력 칸 (0.1 ~ 10, 0.1씩). 휠은 목록 스크롤로 넘김 (지나가다 값이 바뀌지 않게)"""

    def __init__(self, value):
        super().__init__()
        self.setRange(RATE_MIN, RATE_MAX)
        self.setDecimals(A.RATE_DECIMALS)
        self.setSingleStep(A.RATE_STEP)
        self.setButtonSymbols(QAbstractSpinBox.NoButtons)      # 위아래 화살표 대신 [−] [+] 버튼
        self.setAlignment(Qt.AlignRight)
        self.setFixedWidth(SPIN_W)
        self.setKeyboardTracking(False)
        self.setValue(value)

    def wheelEvent(self, e):
        e.ignore()


class SeasonDialog(ChoiceDialog):
    """새 시즌 이름을 두 번 입력받는 상자. 두 칸이 같고 비어 있지 않을 때만 [새 시즌 시작]이 켜짐.
    ask() 는 (이름, 확인 글) 또는 None(취소)"""

    def __init__(self, win, version):
        super().__init__(win, A.SEASON_DIALOG_TITLE, A.SEASON_WARN)
        ver = label(A.version_line(version), "gold9")
        ver.setWordWrap(True)
        self.body_lay.addWidget(ver)
        self.body_lay.addWidget(label(A.SEASON_NAME_LABEL, "tbold"))
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText(A.SEASON_NAME_HINT)
        self.body_lay.addWidget(self.name_edit)
        self.body_lay.addWidget(label(A.SEASON_CONFIRM_LABEL, "tbold"))
        self.confirm_edit = QLineEdit()
        self.body_lay.addWidget(self.confirm_edit)
        self.add_button("취소", None)
        self.start_btn = self.add_button(A.SEASON_START, "start", "buy")
        for ed in (self.name_edit, self.confirm_edit):
            ed.textChanged.connect(self.check)
        self.check()

    def ready(self):
        return A.season_ready(self.name_edit.text(), self.confirm_edit.text())

    def check(self, *_):
        self.start_btn.setEnabled(self.ready())

    def pick(self, value):
        if value == "start" and not self.ready():
            return
        super().pick(value)

    def ask(self):
        if super().ask() != "start":
            return None
        return self.name_edit.text(), self.confirm_edit.text()


class AdminWindow(RowsMixin, PopupWindow):
    KINDS = frozenset({"online"})

    def __init__(self, win):
        super().__init__(win, "관리", "adminwin")
        self.svc = self.ctl.online
        self.tab = RATES
        self.user = None                # 이 자료를 받은 사용자 (로그인이 바뀌면 다 버림)
        self.rates = None               # 서버 배율 {exp, grow, coin, gem} (못 받았으면 None)
        self.base = {}                  # 서버 값을 입력 칸에 넣은 값 (바뀐 칸만 보내려고)
        self.values = {}                # 입력 칸의 지금 값
        self.season = None              # 지금 시즌 (net.social.clean_season 모양)
        self.flagged = None             # 매크로 의심 목록 (net.admin.clean_flagged 모양)
        self.msg = ""                   # 마지막 결과·오류 안내
        self.loading = set()            # 받는 중·보내는 중: 'rates' / 'season' / 'flagged' / 'apply' / 'start' / 'clear'
        self.spins = {}                 # 그려 둔 배율 입력 칸 (키 -> RateBox)
        self.tab_btns = self.make_tabs(ADMIN_TABS, self.select_tab)
        self.scroll = self.make_scroll(ADMIN_LIST_H)
        self.outer.addWidget(self.scroll)
        self.style_tabs()
        self.refresh()

    # ----- 받기 -----
    def allowed(self):
        svc = self.svc
        return svc is not None and svc.enabled and svc.logged_in and can_admin(svc.role)

    @property
    def admin(self):
        return Admin(self.svc.client, self.svc.auth)

    def _check_user(self):
        uid = self.svc.auth.user_id if self.svc is not None else None
        if uid != self.user:
            self.user = uid
            self.rates, self.base, self.values, self.season, self.flagged = None, {}, {}, None, None
            self.msg = ""
            self.loading.clear()

    def style_tabs(self):
        for i, b in enumerate(self.tab_btns):
            b.setChecked(i == self.tab)

    def select_tab(self, i):
        self.tab = i
        self.msg = ""
        self.style_tabs()
        self.reload()

    def reload(self):
        """지금 탭의 자료를 서버에서 다시 받습니다 (창을 열 때, 탭을 바꿀 때, [새로 고침])"""
        self._check_user()
        if self.allowed():
            (self.load_rates, self.load_season, self.load_flagged)[self.tab]()
        self.refresh()

    def _run(self, key, work, done):
        """work 를 스레드에서. 같은 일이 돌고 있으면 또 하지 않음. 실패하면 안내 카드에 오류 글"""
        if key in self.loading:
            return
        self.loading.add(key)
        user = self.user

        def after(res, err):
            self.loading.discard(key)
            if user != self.user:
                return                              # 그새 로그인이 바뀜
            if err:
                self.msg = err
            done(res, err)
            self.refresh()
        self.svc.call(work, after)

    def load_rates(self):
        admin = self.admin

        def done(rates, err):
            if not err:
                self.set_rates(rates)
        self._run("rates", admin.rates, done)

    def set_rates(self, rates):
        """서버 배율을 받아 입력 칸 값으로 (칸에 보이는 소수 자리로)"""
        self.rates = dict(rates)
        self.base = {k: round(float(rates.get(k, A.RATE_DEFAULT)), A.RATE_DECIMALS) for k in RATE_KEYS}
        self.values = dict(self.base)

    def load_season(self):
        admin = self.admin

        def done(season, err):
            if not err:
                self.season = season
        self._run("season", admin.current_season, done)

    def load_flagged(self):
        admin = self.admin

        def done(rows, err):
            if not err:
                self.flagged = rows or []
        self._run("flagged", admin.flagged, done)

    # ----- 동작 -----
    def confirm(self, title, text, yes):
        """확인 상자: [yes] 를 누르면 True"""
        box = QMessageBox(self)
        box.setWindowTitle(title)
        box.setText(text)
        box.setIcon(QMessageBox.Question)
        yb = box.addButton(yes, QMessageBox.YesRole)
        nb = box.addButton("취소", QMessageBox.NoRole)
        box.setDefaultButton(nb)
        with modal():
            box.exec()
        return box.clickedButton() is yb

    def set_value(self, key, value):
        self.values[key] = A.clamp_rate(value)

    def step(self, key, n):
        spin = self.spins.get(key)
        if spin is not None:
            spin.stepBy(n)

    def reset_rate(self, key):
        spin = self.spins.get(key)
        if spin is not None:
            spin.setValue(A.RATE_DEFAULT)
        self.set_value(key, A.RATE_DEFAULT)

    def apply_rates(self):
        if self.rates is None or "apply" in self.loading:
            return
        for spin in self.spins.values():            # 칸에 쓰는 중인 글도 값으로 (Enter 를 누르지 않았어도)
            spin.interpretText()
        send = A.changed_rates(self.values, self.base)
        if not send:
            self.msg = A.RATES_SAME
            self.refresh()
            return
        if A.needs_confirm(self.values) and not self.confirm("배율 적용", A.BIG_CONFIRM, A.APPLY_TEXT):
            return
        self.msg = ""
        admin = self.admin

        def done(rates, err):
            if not err:
                self.set_rates(rates)
                self.msg = A.RATES_DONE
        self._run("apply", lambda: admin.set_rates(send), done)
        self.refresh()

    def start_season(self):
        if "start" in self.loading:
            return
        got = self.ask_season()
        if not got:
            return
        name, confirm = got
        self.msg = ""
        admin = self.admin

        def done(res, err):
            if not err:
                self.msg = A.season_done(res)
                self.load_season()
        self._run("start", lambda: admin.start_season(name, confirm, VERSION), done)
        self.refresh()

    def ask_season(self):
        """새 시즌 이름 상자. (이름, 확인 글) 또는 None"""
        return SeasonDialog(self.win, VERSION).ask()

    def clear_flag(self, row):
        if "clear" in self.loading:
            return
        if not self.confirm("매크로 의심 풀기", A.clear_confirm(row), A.CLEAR_TEXT):
            return
        self.msg = ""
        admin = self.admin
        uid, nick = row.get("user_id"), row.get("nickname")

        def done(_, err):
            if not err:
                self.msg = A.cleared_text(nick)
                self.load_flagged()
        self._run("clear", lambda: admin.clear_flag(uid), done)
        self.refresh()

    # ----- 그리기 -----
    def on_changed(self, kinds):
        before = self.user
        self._check_user()
        if self.user != before and self.isVisible():
            self.reload()
            return
        self.refresh()

    def refresh(self):
        if modal_active():
            self.defer({"all"})
            return
        self.take_pending()
        self.spins = {}
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(12, 4, 12, 12)
        lay.setSpacing(8)
        if not self.allowed():
            ml, _ = self.card(lay)
            self.text_block(ml, A.NOT_ADMIN, A.NOT_ADMIN_DESC)
        else:
            if self.msg:
                ml, rl = self.card(lay)
                self.text_block(ml, "안내", self.msg)
                rl.addWidget(button("닫기", "ghost", lambda _=False: self.clear_msg()), 0, Qt.AlignRight)
            (self.fill_rates, self.fill_season, self.fill_flags)[self.tab](lay)
        lay.addStretch(1)
        self.swap(self.scroll, content)

    def clear_msg(self):
        self.msg = ""
        self.refresh()

    def note(self, lay, text):
        lb = label(text, "lsub")
        lb.setWordWrap(True)
        lay.addWidget(lb)

    def busy_note(self, lay, key, failed):
        self.note(lay, "불러오는 중..." if key in self.loading else failed)

    def fill_rates(self, lay):
        ml, _ = self.card(lay)
        self.text_block(ml, A.RATES_HEAD, A.RATES_DESC)
        if self.rates is None:
            self.busy_note(lay, "rates", "배율을 불러오지 못했어요.")
            return
        for key, name, _ in A.RATE_ROWS:
            ml, rl = self.card(lay)
            self.text_block(ml, name, A.rate_desc(key))
            ml.addWidget(label(A.server_rate_text(self.rates.get(key)), "gold9"))
            box = clear(QWidget())
            hl = QHBoxLayout(box)
            hl.setContentsMargins(0, 0, 0, 0)
            hl.setSpacing(4)
            spin = RateBox(self.values.get(key, A.RATE_DEFAULT))
            spin.valueChanged.connect(lambda v, k=key: self.set_value(k, v))
            hl.addWidget(button("-", "ghost", lambda _=False, k=key: self.step(k, -1)))
            hl.addWidget(spin)
            hl.addWidget(button("+", "ghost", lambda _=False, k=key: self.step(k, 1)))
            hl.addSpacing(4)
            hl.addWidget(button(A.RESET_TEXT, "ghost", lambda _=False, k=key: self.reset_rate(k)))
            rl.addWidget(box, 0, Qt.AlignRight)
            self.spins[key] = spin
        bar = clear(QWidget())
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(0, 4, 0, 0)
        bl.setSpacing(6)
        if "apply" in self.loading:
            bl.addWidget(label("적용하는 중...", "lsub"))
        bl.addStretch(1)
        bl.addWidget(button("새로 고침", "ghost", lambda _=False: self.reload()))
        ap = button(A.APPLY_TEXT, "buy", lambda _=False: self.apply_rates())
        ap.setEnabled("apply" not in self.loading)
        bl.addWidget(ap)
        lay.addWidget(bar)

    def fill_season(self, lay):
        self.section(lay, A.SEASON_HEAD)
        if self.season is None:
            self.busy_note(lay, "season", A.SEASON_UNKNOWN)
        else:
            ml, _ = self.card(lay)
            self.text_block(ml, *A.season_lines(self.season))
        self.section(lay, A.SEASON_NEW)
        ml, rl = self.card(lay)
        self.text_block(ml, A.SEASON_NEW_TITLE, A.SEASON_DESC)
        b = button(A.SEASON_START, "buy", lambda _=False: self.start_season())
        b.setEnabled("start" not in self.loading)
        rl.addWidget(b, 0, Qt.AlignRight)
        if "start" in self.loading:
            self.note(lay, "새 시즌을 시작하는 중...")

    def fill_flags(self, lay):
        head = clear(QWidget())
        hl = QHBoxLayout(head)
        hl.setContentsMargins(0, 0, 0, 0)
        info = clear(QWidget())
        il = QVBoxLayout(info)
        il.setContentsMargins(0, 0, 0, 0)
        il.setSpacing(2)
        il.addWidget(label(A.FLAG_HEAD, "hdr"))
        d = label(A.FLAG_DESC, "lsub")
        d.setWordWrap(True)
        il.addWidget(d)
        hl.addWidget(info, 1)
        hl.addWidget(button("새로 고침", "ghost", lambda _=False: self.reload()), 0, Qt.AlignTop)
        lay.addSpacing(6)
        lay.addWidget(head)
        if self.flagged is None:
            self.busy_note(lay, "flagged", A.FLAG_FAILED)
            return
        if not self.flagged:
            self.note(lay, A.FLAG_EMPTY)
            return
        for r in self.flagged:
            nick, line, when, extra = A.flag_row(r)
            ml, rl = self.card(lay)
            self.text_block(ml, nick, line)
            ml.addWidget(label(when, "rdesc"))
            if extra:
                ex = label(extra, "gold9")
                ex.setWordWrap(True)
                ml.addWidget(ex)
            b = button(A.CLEAR_TEXT, "buy", lambda _=False, row=r: self.clear_flag(row))
            b.setEnabled("clear" not in self.loading)
            rl.addWidget(b, 0, Qt.AlignRight)
