"""쌀먹 Qt - 관리 창 (관리자·주인만 엶). 탭 넷:
- 배율: 경험치 / 작물 자라는 속도 / 수확 코인 / 클릭 보석 확률 / 뽑기 코인 / 뽑기 가격을 0.1 ~ 10, 뽑기 동물 확률을 1% ~ 100% 로
  정하고 [적용]. 바로 바뀌지 않고 예약됩니다 (적용 시각: 비우면 2분 뒤, 켜 있는 모든 앱이 같은 서버 시각에 바뀜).
  창을 열 때 서버의 지금 값과 예약(game_policy)을 받아, 예약이 있으면 예약 값을 칸에 넣습니다 (다음에 바뀔 값에서 고치게).
  [적용]은 바꾼 칸만 보냅니다. 3보다 큰 배수가 있으면 한 번 더 묻습니다.
- 시즌: 지금 시즌 이름과 시작일, [새 시즌 시작] -> 이름을 두 번 같게 입력해야 켜지는 상자. 이 앱 버전(VERSION)을 최소 버전으로 보냄.
- 매크로 의심: 표시된 사람 목록 (닉네임, 레벨, 총 입력, 까닭, 마지막으로 올린 때)과 [풀기].
- 적용 현황: "켜 있는 N명 중 M명이 최신 정책을 받았어요", 다음 배율 예약, 예약 중인 콘텐츠, 켜 있는 사람 목록
  (admin_policy_status). 이 탭이 보이는 동안 STATUS_EVERY_MS 마다 다시 받습니다.
글자와 줄 계산은 view/admin.py, 통신은 net/admin.py (Admin). 통신은 ctl.online(OnlineService).call 로 스레드에서 하고,
결과가 오면 다시 그립니다. 오류는 상자 없이 창 안의 안내 카드로 보여 줍니다. 모든 관리 동작은 서버가 권한을 다시 확인합니다."""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QAbstractSpinBox, QDoubleSpinBox, QHBoxLayout, QLineEdit, QMessageBox, QVBoxLayout, QWidget

from ssalmeok.net import policy as net_policy
from ssalmeok.net.admin import RATE_KEYS, Admin
from ssalmeok.ui.theme.consts import ADMIN_LIST_H, ADMIN_TABS
from ssalmeok.ui.widgets.common import button, clear, label
from ssalmeok.ui.widgets.popup import PopupWindow, modal, modal_active
from ssalmeok.ui.widgets.rows import RowsMixin
from ssalmeok.ui.widgets.when import WhenPicker
from ssalmeok.ui.windows.sync_choice import ChoiceDialog
from ssalmeok.update.version import VERSION
from ssalmeok.view import admin as A
from ssalmeok.view.online import can_admin

RATES, SEASON, FLAGS, STATUS = 0, 1, 2, 3   # 탭 번호 (ADMIN_TABS 순서)
SPIN_W = 74                             # 배율 입력 칸 너비
STATUS_EVERY_MS = 30 * 1000             # 적용 현황 탭이 보이는 동안 다시 받는 간격


class RateBox(QDoubleSpinBox):
    """배율 입력 칸. 배수는 0.1 ~ 10 (0.1씩), 뽑기 동물 확률은 1% ~ 100% (1%씩, 서버에는 0.01 ~ 1).
    rate()/set_rate() 는 늘 서버 단위. 휠은 목록 스크롤로 넘김 (지나가다 값이 바뀌지 않게)"""

    def __init__(self, key, value):
        super().__init__()
        self.key = key
        self.percent = key in A.PERCENT_KEYS
        lo, hi = A.rate_range(key)
        if self.percent:
            self.setRange(lo * 100, hi * 100)
            self.setDecimals(0)
            self.setSingleStep(A.PERCENT_STEP)
            self.setSuffix("%")
        else:
            self.setRange(lo, hi)
            self.setDecimals(A.RATE_DECIMALS)
            self.setSingleStep(A.RATE_STEP)
        self.setButtonSymbols(QAbstractSpinBox.NoButtons)      # 위아래 화살표 대신 [−] [+] 버튼
        self.setAlignment(Qt.AlignRight)
        self.setFixedWidth(SPIN_W)
        self.setKeyboardTracking(False)
        self.set_rate(value)

    def rate(self):
        """서버 단위 값 (뽑기 동물 확률은 0.01 ~ 1)"""
        return round(self.value() / 100, 2) if self.percent else self.value()

    def set_rate(self, v):
        self.setValue(round(float(v) * 100) if self.percent else float(v))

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
        self.rates = None               # 지금 서버 배율 일곱 칸 (못 받았으면 None)
        self.next = None                # 서버 배율 예약 {"rates", "at"} (없으면 None)
        self.base = {}                  # 서버 값(예약이 있으면 예약 값)을 입력 칸에 넣은 값 (바뀐 칸만 보내려고)
        self.values = {}                # 입력 칸의 지금 값
        self.season = None              # 지금 시즌 (net.social.clean_season 모양)
        self.flagged = None             # 매크로 의심 목록 (net.admin.clean_flagged 모양)
        self.status = None              # 적용 현황 (net.admin.clean_status 모양)
        self.msg = ""                   # 마지막 결과·오류 안내
        self.loading = set()            # 받는 중·보내는 중: 'rates' / 'season' / 'flagged' / 'status' / 'apply' / 'start' / 'clear'
        self.spins = {}                 # 그려 둔 배율 입력 칸 (키 -> RateBox)
        self.picker = None              # 그려 둔 적용 시각 고르기 (WhenPicker)
        self.at_state = (False, None)   # 적용 시각 고르기의 값 (다시 그려도 이어 씀)
        self.status_timer = QTimer(self)
        self.status_timer.setInterval(STATUS_EVERY_MS)
        self.status_timer.timeout.connect(self.auto_status)
        self.status_timer.start()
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
            self.next, self.status, self.at_state = None, None, (False, None)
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
            (self.load_rates, self.load_season, self.load_flagged, self.load_status)[self.tab]()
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

        def done(pol, err):
            if not err:
                self.set_policy(pol)
        self._run("rates", admin.policy, done)

    def set_policy(self, pol):
        """서버의 지금 배율과 예약을 받아 입력 칸 값으로 (예약이 있으면 예약 값, 칸에 보이는 소수 자리로)"""
        self.rates = dict(pol["rates"])
        self.next = pol.get("next")
        src = self.next["rates"] if self.next else self.rates
        self.base = {k: round(float(src.get(k, A.default_of(k))), A.RATE_DECIMALS) for k in RATE_KEYS}
        self.values = dict(self.base)

    def set_rates(self, rates):
        """지금 서버 배율만 받음 (예약 없음)"""
        self.set_policy({"rates": rates, "next": None})

    def load_status(self):
        admin = self.admin

        def done(st, err):
            if not err:
                self.status = st
        self._run("status", admin.status, done)

    def auto_status(self):
        """적용 현황 탭이 보이는 동안 주기적으로 다시 받음"""
        if self.tab == STATUS and self.isVisible() and self.allowed() and not modal_active():
            self.load_status()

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
        self.values[key] = A.clamp_rate(value, key)

    def step(self, key, n):
        spin = self.spins.get(key)
        if spin is not None:
            spin.stepBy(n)

    def reset_rate(self, key):
        spin = self.spins.get(key)
        if spin is not None:
            spin.set_rate(A.default_of(key))
        self.set_value(key, A.default_of(key))

    def apply_at(self):
        """적용 시각 고르기의 값 (epoch 초) 또는 None (서버가 2분 뒤로)"""
        if self.picker is not None:
            self.at_state = self.picker.state()
            return self.picker.value()
        on, at = self.at_state
        return at if on else None

    def apply_rates(self):
        if self.rates is None or "apply" in self.loading:
            return
        for spin in self.spins.values():            # 칸에 쓰는 중인 글도 값으로 (Enter 를 누르지 않았어도)
            spin.interpretText()
            self.set_value(spin.key, spin.rate())
        send = A.changed_rates(self.values, self.base)
        if not send:
            self.msg = A.RATES_SAME
            self.refresh()
            return
        at = self.apply_at()
        problem = A.at_problem(at, net_policy.server_now())
        if problem:
            self.msg = problem
            self.refresh()
            return
        if A.needs_confirm(self.values) and not self.confirm("배율 적용", A.BIG_CONFIRM, A.APPLY_TEXT):
            return
        self.msg = ""
        admin = self.admin

        def done(res, err):
            if not err:
                self.msg = A.rates_done(res.get("at"), net_policy.server_now())
                self.at_state = (False, None)       # 다음 예약은 다시 '2분 뒤'부터
                self.picker = None
                self.load_rates()
        self._run("apply", lambda: admin.set_rates(send, at), done)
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
        if self.picker is not None:
            try:
                self.at_state = self.picker.state()
            except RuntimeError:                    # 이미 지운 위젯
                pass
        self.spins = {}
        self.picker = None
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
            (self.fill_rates, self.fill_season, self.fill_flags, self.fill_status)[self.tab](lay)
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
        now = net_policy.server_now()
        ml, _ = self.card(lay)
        title, desc = A.next_lines(self.next, self.rates, now)
        self.text_block(ml, A.NEXT_HEAD, title)
        if desc:
            d = label(desc, "gold9")
            d.setWordWrap(True)
            ml.addWidget(d)
        if self.next:
            self.note(ml, A.EDIT_FROM_NEXT)
        nxt = (self.next or {}).get("rates") or {}
        for key, name, _ in A.RATE_ROWS:
            ml, rl = self.card(lay)
            self.text_block(ml, name, A.rate_desc(key))
            ml.addWidget(label(A.server_rate_text(self.rates.get(key), key, nxt.get(key)), "gold9"))
            box = clear(QWidget())
            hl = QHBoxLayout(box)
            hl.setContentsMargins(0, 0, 0, 0)
            hl.setSpacing(4)
            spin = RateBox(key, self.values.get(key, A.default_of(key)))
            spin.valueChanged.connect(lambda _v, k=key, sp=spin: self.set_value(k, sp.rate()))
            hl.addWidget(button("-", "ghost", lambda _=False, k=key: self.step(k, -1)))
            hl.addWidget(spin)
            hl.addWidget(button("+", "ghost", lambda _=False, k=key: self.step(k, 1)))
            hl.addSpacing(4)
            hl.addWidget(button(A.reset_text(key), "ghost", lambda _=False, k=key: self.reset_rate(k)))
            rl.addWidget(box, 0, Qt.AlignRight)
            self.spins[key] = spin
        ml, _ = self.card(lay)
        self.text_block(ml, A.AT_HEAD, A.AT_DESC)
        self.picker = WhenPicker(self.ctl)
        self.picker.restore(self.at_state)
        ml.addWidget(self.picker)
        self.note(ml, A.AT_DEFAULT)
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

    def fill_status(self, lay):
        head = clear(QWidget())
        hl = QHBoxLayout(head)
        hl.setContentsMargins(0, 0, 0, 0)
        info = clear(QWidget())
        il = QVBoxLayout(info)
        il.setContentsMargins(0, 0, 0, 0)
        il.setSpacing(2)
        il.addWidget(label(A.STATUS_HEAD, "hdr"))
        d = label(A.STATUS_DESC, "lsub")
        d.setWordWrap(True)
        il.addWidget(d)
        hl.addWidget(info, 1)
        hl.addWidget(button("새로 고침", "ghost", lambda _=False: self.reload()), 0, Qt.AlignTop)
        lay.addSpacing(6)
        lay.addWidget(head)
        st = self.status
        if st is None:
            self.busy_note(lay, "status", A.STATUS_FAILED)
            return
        now = net_policy.server_now()
        ml, _ = self.card(lay)
        self.text_block(ml, *A.status_lines(st))
        self.section(lay, A.NEXT_HEAD)
        ml, _ = self.card(lay)
        nxt = st.get("rates_next")
        title, desc = A.next_lines(nxt, self.rates, now) if nxt else (A.NEXT_NONE, "")
        if nxt and self.rates is None:
            desc = A.rates_summary(nxt["rates"])
        self.text_block(ml, title, "")
        if desc:
            dl = label(desc, "gold9")
            dl.setWordWrap(True)
            ml.addWidget(dl)
        self.section(lay, A.CONTENT_NEXT_HEAD)
        if not st.get("content_next"):
            self.note(lay, A.CONTENT_NEXT_NONE)
        for c in st.get("content_next") or []:
            ml, _ = self.card(lay)
            ml.addWidget(label(A.content_next_line(c, now), "rdesc"))
        self.section(lay, A.USERS_HEAD)
        if not st.get("users"):
            self.note(lay, A.USERS_NONE)
        for u in st.get("users") or []:
            name, line, when = A.user_row(u, st.get("version"))
            ml, _ = self.card(lay)
            self.text_block(ml, name, line)
            ml.addWidget(label(when, "rdesc"))
