"""쌀먹 Qt - 관리 창 (관리자·주인만 엶). 탭 여덟:
- 배율: 경험치 / 작물 자라는 속도 / 수확 코인 / 클릭 보석 확률 / 뽑기 코인 / 뽑기 가격을 0.1 ~ 10, 뽑기 동물 확률을 1% ~ 100% 로
  정하고 [적용]. 바로 바뀌지 않고 예약됩니다 (적용 시각: 비우면 2분 뒤, 켜 있는 모든 앱이 같은 서버 시각에 바뀜).
  창을 열 때 서버의 지금 값과 예약(game_policy)을 받아, 예약이 있으면 예약 값을 칸에 넣습니다 (다음에 바뀔 값에서 고치게).
  [적용]은 바꾼 칸만 보냅니다. 3보다 큰 배수가 있으면 한 번 더 묻습니다.
- 초기화: 지금 초기화 번호, [전체 초기화] -> 확인 문구('전체 초기화')를 그대로 입력해야 켜지는 상자 (이슈 #219).
  이 앱 버전(VERSION)을 최소 버전으로 보냄 (admin_full_reset).
- 매크로 의심: 표시된 사람 목록 (닉네임, 레벨, 총 입력, 까닭, 마지막으로 올린 때)과 [풀기].
- 적용 현황: "켜 있는 N명 중 M명이 최신 정책을 받았어요", 다음 배율 예약, 예약 중인 콘텐츠, 켜 있는 사람 목록
  (admin_policy_status). 이 탭이 보이는 동안 STATUS_EVERY_MS 마다 다시 받습니다.
- 오락실: 점수당 보석·하루 상한·1등 보상·최소 판 시간 (고급: 게임별 초당 최대 글자·단계당 단어)을 정하고 [적용]
  (바꾼 칸만 admin_arcade_config 로. 서버가 준 칸만 바꾸고 나머지는 그대로 둠), 게임을 골라 이번 주 상위 10판
  (admin_arcade_top)을 보고 [무효] (확인 뒤 admin_arcade_void). 상위 판은 사람마다 최고 판만 보이고, '모든 판 보기' 스위치를
  켜면 같은 사람의 판도 모두 보임 (창이 열려 있는 동안 기억). 범위 밖 값이면 문제 글이 보이고 [적용]이 꺼짐.
- 공지: 공지 창 맨 위 글(마크다운)을 고치는 칸, 글자 수, 미리보기, [되돌리기]/[적용] (확인 뒤 admin_set_notice, 바로 바뀜).
  적용하면 이 컴퓨터도 서버 확인(PetSync.check_now)을 바로 돌려 공지 창에 반영합니다.
- 우편: 운영 우편 보내기 (이슈 #69). 받는 사람(닉네임을 쉼표·줄바꿈으로, 또는 '전체에게 보내기' 스위치), 제목(1~40자),
  내용(500자까지), 보석(0~1,000)·코인(0~10,000,000, 둘 다 0 이면 글만), 기한(스위치를 켜면 시각, 끄면 없음), 미리보기 한 줄.
  [보내기] -> 받는 사람 확인(admin_mail_recipients: 모르는 닉네임이 있으면 알리고 보내지 않음) -> 받는 사람 수를 적은 확인 상자
  -> admin_send_mail -> 결과 카드. 아래에 최근 보낸 우편(제목, 받는 사람 수, 받은 수, 보낸 때, 기한, admin_mail_list).
- 기록: 닉네임을 쓰고 종류(모두/뽑기/구매/판매/우편 받기/기록이 바뀐 일 …)를 골라 [보기] -> 그 사람의 최근 플레이 기록(admin_game_log,
  이슈 #71): 일어난 때·기기·앱 버전과 종류별 값(뽑기 결과, 산 것과 값, 판 것, 우편 물건별로 실제로 받은 수와 못 받은 까닭, 서버 기록으로
  바뀌기 전후 요약 등). 서버에 닿은 때가 많이 늦으면(오프라인 뒤 보낸 줄) 알려 줌. 글자는 view/game_log.py.
- 퀘스트: 일일 퀘스트·도전과제 설정(quest_config)의 이름·목표(도전과제는 단계 간격·최대 단계)·보석·숨김을 고치고 [적용]
  (확인 뒤 admin_set_quests, 예약 없이 바로, 이슈 #160·#161 설계 8.9). 일일은 정해진 종류로 [줄 더하기] (12줄까지, 적용 전의 새 줄만
  [빼기]), 있던 줄은 지울 수 없고 숨김만. 도전과제는 종류 고정. 주간은 '준비 중'. 문제가 있으면 문제 글과 함께 [적용]이 꺼짐.
글자와 줄 계산은 view/admin.py, 통신은 net/admin.py (Admin). 통신은 ctl.online(OnlineService).call 로 스레드에서 하고,
결과가 오면 다시 그립니다. 오류는 상자 없이 창 안의 안내 카드로 보여 줍니다. 모든 관리 동작은 서버가 권한을 다시 확인합니다."""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QAbstractSpinBox, QComboBox, QDoubleSpinBox, QHBoxLayout, QLineEdit, QPlainTextEdit, QSpinBox, QVBoxLayout, QWidget)

from ssalmeok.core.arcade import GAMES
from ssalmeok.net import policy as net_policy
from ssalmeok.net.admin import RATE_KEYS, Admin
from ssalmeok.net.arcade import Arcade
from ssalmeok.core.balance.arcade import MAIL_ITEM_N_MAX, MAIL_ITEMS_MAX
from ssalmeok.net.game_log import GameLog
from ssalmeok.net.mail import BODY_MAX, COINS_MAX, GEMS_MAX, TITLE_MAX, Mailbox, parse_names
from ssalmeok.net.notice import NOTICE_MAX
from ssalmeok.ui import pet_sync
from ssalmeok.ui.theme.consts import ADMIN_LIST_H, ADMIN_TABS
from ssalmeok.ui.widgets.common import button, clear, label, set_tip, text_box
from ssalmeok.ui.widgets.nickname import NicknameEdit, attach_names
from ssalmeok.ui.widgets.popup import PopupWindow, modal_active
from ssalmeok.ui.widgets.rows import RowsMixin, Switch
from ssalmeok.ui.widgets.when import WhenPicker
from ssalmeok.ui.widgets.dialog import AppDialog, confirm
from ssalmeok.update.version import VERSION
from ssalmeok.view import admin as A, game_log as G, mail as M
from ssalmeok.view.online import can_admin

RATES, RESET, FLAGS, STATUS, ARCADE, NOTICE, MAIL, GLOG, QUEST = 0, 1, 2, 3, 4, 5, 6, 7, 8   # 탭 번호 (ADMIN_TABS 순서)
QUEST_NAME_W = 150                      # 퀘스트 이름 칸 너비
NOTICE_EDIT_H = 180                     # 공지 입력 칸 높이
NOTICE_PREVIEW_H = 150                  # 공지 미리보기 높이
SPIN_W = 74                             # 배율 입력 칸 너비
ARCADE_SPIN_W = 92                      # 오락실 숫자 칸 너비 (여섯 자리까지)
ARCADE_SPIN_MAX = 10_000_000            # 오락실 숫자 칸이 받는 가장 큰 값 (범위 검사는 view.admin.arcade_problems 가 해서 문제 글을 보임)
STATUS_EVERY_MS = 30 * 1000             # 적용 현황 탭이 보이는 동안 다시 받는 간격
MAIL_TO_H = 64                          # 우편 받는 사람 입력 칸 높이
MAIL_BODY_H = 110                       # 우편 내용 입력 칸 높이
MAIL_COIN_W = 110                       # 코인 칸 너비 (천만까지)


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


class ArcadeBox(QSpinBox):
    """오락실 숫자 칸 (정수). 서버 범위 밖 값도 쓸 수 있게 두고 (문제 글과 [적용] 끄기는 창이 함), 휠은 목록 스크롤로 넘김"""

    def __init__(self, key, value):
        super().__init__()
        self.key = key
        self.setRange(0, ARCADE_SPIN_MAX)
        self.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.setAlignment(Qt.AlignRight)
        self.setFixedWidth(ARCADE_SPIN_W)
        self.setKeyboardTracking(True)
        self.setValue(int(value))

    def wheelEvent(self, e):
        e.ignore()


class PickBox(QComboBox):
    """우편 물건 고르기 칸. 휠은 목록 스크롤로 넘김 (지나가다 값이 바뀌지 않게). 긴 이름이 있어도 칸이 창보다 넓어지지 않게
    폭은 글자 몇 개 기준 (펼친 목록에는 다 보임)"""

    def __init__(self, chars=6):
        super().__init__()
        self.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.setMinimumContentsLength(chars)

    def wheelEvent(self, e):
        e.ignore()


class RewardBox(QSpinBox):
    """우편 보석·코인 칸 (정수, 0 ~ hi, 천 단위 쉼표). 휠은 목록 스크롤로 넘김"""

    def __init__(self, hi, width):
        super().__init__()
        self.setRange(0, hi)
        self.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.setAlignment(Qt.AlignRight)
        self.setGroupSeparatorShown(True)
        self.setFixedWidth(width)
        self.setKeyboardTracking(True)

    def wheelEvent(self, e):
        e.ignore()


class ResetDialog(AppDialog):
    """전체 초기화 확인 상자. 확인 문구를 그대로 입력했을 때만 [전체 초기화]가 켜짐. ask() 는 입력한 글 또는 None(취소)"""

    def __init__(self, win, version):
        super().__init__(win, A.RESET_DIALOG_TITLE, A.RESET_WARN)
        ver = label(A.version_line(version), "gold9")
        ver.setWordWrap(True)
        self.body_lay.addWidget(ver)
        self.body_lay.addWidget(label(A.RESET_PHRASE_LABEL, "tbold"))
        self.confirm_edit = QLineEdit()
        self.body_lay.addWidget(self.confirm_edit)
        self.add_button("취소", None)
        self.start_btn = self.add_button(A.RESET_START, "start", "danger")      # 모든 사람의 기록이 새 농장으로
        self.confirm_edit.textChanged.connect(self.check)
        self.check()

    def ready(self):
        return A.reset_ready(self.confirm_edit.text())

    def check(self, *_):
        self.start_btn.setEnabled(self.ready())

    def pick(self, value):
        if value == "start" and not self.ready():
            return
        super().pick(value)

    def ask(self):
        if super().ask() != "start":
            return None
        return self.confirm_edit.text().strip()


MAIL_EMPTY = {"to": "", "all": False, "title": "", "body": "", "gems": 0, "coins": 0, "items": [],   # 우편 탭 처음 값
              "pick_kind": M.PICK_KINDS[0], "pick_id": None, "pick_n": 1}                       # 물건 고르기 칸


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
        self.season = None              # 지금 초기화 번호 (net.social.clean_season 모양)
        self.flagged = None             # 매크로 의심 목록 (net.admin.clean_flagged 모양)
        self.status = None              # 적용 현황 (net.admin.clean_status 모양)
        self.arc_cfg = None             # 서버 오락실 설정 (core.arcade.clean_config 모양, 못 받았으면 None)
        self.arc_base = {}              # 서버 값을 입력 칸에 넣은 값 {칸 키: 정수} (바뀐 칸만 보내려고)
        self.arc_vals = {}              # 입력 칸의 지금 값
        self.arc_top = None             # 고른 게임의 이번 주 상위 판 (net.arcade.clean_top 모양, 못 받았으면 None)
        self.arc_game = GAMES[0]["id"]  # 상위 판을 보는 게임
        self.arc_all = False            # 상위 판 '모든 판 보기' (끄면 사람마다 최고 판만)
        self.arc_all_switch = None      # 그려 둔 '모든 판 보기' 스위치
        self.arc_adv = False            # '고급' 펼침
        self.arc_spins = {}             # 그려 둔 오락실 숫자 칸 (키 -> ArcadeBox)
        self.arc_problem = None         # 그려 둔 문제 글
        self.arc_apply = None           # 그려 둔 오락실 [적용] 버튼
        self.notice = None              # 서버 공지 {"text", "updated_at"} (못 받았으면 None)
        self.notice_draft = None        # 공지 입력 칸의 글 (None 이면 서버 공지 그대로)
        self.notice_widgets = None      # 그려 둔 (입력 칸, 글자 수, 미리보기, 문제 글, [적용])
        self.mail_draft = dict(MAIL_EMPTY)  # 우편 탭 입력 칸의 값 (다시 그려도 이어 씀)
        self.mail_at_state = (False, None)  # 우편 기한 고르기의 값
        self.mail_sent = None           # 최근 보낸 우편 (net.mail.clean_sent_list 모양, 못 받았으면 None)
        self.mail_widgets = None        # 그려 둔 (미리보기, 문제 글, 글자 수, [보내기], 기한 고르기)
        self.glog_nick = ""             # 기록 탭 닉네임 칸의 글 (다시 그려도 이어 씀)
        self.glog_kind = ""             # 기록 탭에서 고른 종류 ('' = 모두, 다시 그려도 이어 씀)
        self.glog_query = ""            # 마지막으로 본 닉네임 (결과 glog 의 주인)
        self.glog_query_kind = ""       # 마지막으로 본 종류
        self.glog = None                # 플레이 기록 (net.game_log.clean_log 모양, 아직 안 봤거나 못 받았으면 None)
        self.q_base = None              # 서버 퀘스트 설정의 초안 모양 (view.admin.quest_draft, 못 받았으면 None)
        self.q_draft = None             # 고치는 중인 초안 (다시 그려도 이어 씀)
        self.q_add_kind = "keys"        # [줄 더하기]에서 고른 일일 종류
        self.q_problem = None           # 그려 둔 퀘스트 문제 글
        self.q_apply = None             # 그려 둔 퀘스트 [적용] 버튼
        self.q_pick = None              # 보상 물건을 고르는 중인 도전과제 id (한 줄씩, 이슈 #224)
        self.q_item = {"kind": A.QUEST_PICK_KINDS[0], "id": None, "n": 1}     # 그 줄의 물건 고르기 칸 (종류·물건·개수)
        self.msg = ""                   # 마지막 결과·오류 안내
        self.loading = set()            # 받는 중·보내는 중: 'rates' / 'season' / 'flagged' / 'status' / 'apply' / 'start' / 'clear' / 'arcade' / 'arc_top' / 'arc_apply' / 'void' / 'notice' / 'notice_apply' / 'mail' / 'mail_check' / 'mail_send' / 'glog'
        self.spins = {}                 # 그려 둔 배율 입력 칸 (키 -> RateBox)
        self.gacha_eg = None            # 그려 둔 뽑기 코인 미리보기 글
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

    @property
    def arc_api(self):
        return Arcade(self.svc.client, self.svc.auth)

    @property
    def glog_api(self):
        return GameLog(self.svc.client, self.svc.auth)

    @property
    def mail_api(self):
        return Mailbox(self.svc.client, self.svc.auth)

    def _check_user(self):
        uid = self.svc.auth.user_id if self.svc is not None else None
        if uid != self.user:
            self.user = uid
            self.rates, self.base, self.values, self.season, self.flagged = None, {}, {}, None, None
            self.next, self.status, self.at_state = None, None, (False, None)
            self.arc_cfg, self.arc_base, self.arc_vals, self.arc_top = None, {}, {}, None
            self.notice, self.notice_draft = None, None
            self.mail_draft, self.mail_at_state, self.mail_sent = dict(MAIL_EMPTY), (False, None), None
            self.glog_nick, self.glog_kind, self.glog_query, self.glog_query_kind, self.glog = "", "", "", "", None
            self.q_base, self.q_draft = None, None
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
            (self.load_rates, self.load_season, self.load_flagged, self.load_status, self.load_arcade,
             self.load_notice, self.load_mail, self.load_glog, self.load_quests)[self.tab]()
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

    def load_arcade(self):
        """오락실 설정(누구나 읽는 arcade_config)과 고른 게임의 이번 주 상위 판을 받음. 설정을 다시 받으면 칸의 값은 서버 값으로"""
        api = self.arc_api

        def done(cfg, err):
            if not err:
                self.set_arcade(cfg)
        self._run("arcade", api.config, done)
        self.load_arcade_top()

    def set_arcade(self, cfg):
        """서버 설정을 받아 입력 칸 값으로"""
        self.arc_cfg = cfg
        self.arc_base = A.arcade_values(cfg)
        self.arc_vals = dict(self.arc_base)

    def load_arcade_top(self):
        api, game, all_runs = self.arc_api, self.arc_game, self.arc_all

        def done(rows, err):
            if (game, all_runs) != (self.arc_game, self.arc_all):
                self.load_arcade_top()              # 받는 사이에 다른 게임·보기를 골랐음: 이 결과는 버리고 다시 받음
            elif not err:
                self.arc_top = rows
        self._run("arc_top", lambda: api.admin_top(game, per_user=not all_runs), done)

    def load_notice(self):
        """서버 공지를 받음. 고치던 글이 서버 글과 다르면 그대로 둠 (새로 고침으로 쓰던 글을 잃지 않게)"""
        admin = self.admin

        def done(n, err):
            if not err:
                self.notice = n
                if self.notice_draft is not None and not A.notice_changed(self.notice_draft, n["text"]):
                    self.notice_draft = None
        self._run("notice", admin.notice, done)

    # ----- 동작 -----
    def confirm(self, title, text, yes, danger=False):
        """확인 상자: [yes] 를 누르면 True (테스트는 이것을 바꿔 끼움)"""
        return confirm(self, title, text, yes, danger=danger)

    def set_value(self, key, value):
        self.values[key] = A.clamp_rate(value, key)
        if key == "gacha_coin":
            self.show_gacha_example()

    def show_gacha_example(self):
        """뽑기 코인 칸 아래 '내 농장이면 ×1 → 1,200코인' (입력 칸의 지금 값으로)"""
        lb = self.gacha_eg
        if lb is None:
            return
        rate = self.values.get("gacha_coin", A.default_of("gacha_coin"))
        try:
            lb.setText(A.gacha_coin_example(rate, self.ctl.game.gacha_coins(rate)))
        except RuntimeError:                        # 이미 지운 위젯
            self.gacha_eg = None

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

    def full_reset(self):
        if "start" in self.loading:
            return
        confirm = self.ask_reset()
        if not confirm:
            return
        self.msg = ""
        admin = self.admin

        def done(res, err):
            if not err:
                self.msg = A.reset_done(res)
                self.load_season()
                pet_sync.ensure(self.ctl).check_now()       # 이 컴퓨터도 새 번호를 바로 알아 새 농장으로 맞춤
        self._run("start", lambda: admin.full_reset(confirm, VERSION), done)
        self.refresh()

    def ask_reset(self):
        """전체 초기화 확인 상자. 입력한 확인 문구 또는 None"""
        return ResetDialog(self.win, VERSION).ask()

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

    def set_arc_value(self, key, value):
        self.arc_vals[key] = value
        self.update_arc_state()

    def arc_problems(self):
        """오락실 칸의 문제 글: 바꾼 칸의 범위 + 보상 순서(1등 >= 2등 >= 3등, 칸 전체로 봄)"""
        problems = A.arcade_problems(A.arcade_changed(self.arc_vals, self.arc_base))
        order = A.arcade_order_problem(self.arc_vals)
        return problems + [order] if order else problems

    def update_arc_state(self):
        """입력이 바뀔 때마다: 문제 글을 보이고, 문제가 있으면 [적용]을 끔 (다시 그리지 않아 입력 중인 칸이 그대로)"""
        problems = self.arc_problems()
        try:
            if self.arc_problem is not None:
                self.arc_problem.setText("\n".join(problems))
                self.arc_problem.setVisible(bool(problems))
            if self.arc_apply is not None:
                self.arc_apply.setEnabled(not problems and "arc_apply" not in self.loading)
                set_tip(self.arc_apply, "\n".join(problems))     # 꺼진 까닭 (문제가 없으면 말풍선 없음)
        except RuntimeError:                        # 이미 지운 위젯
            pass

    def toggle_arc_adv(self):
        self.take_arc_values()
        self.arc_adv = not self.arc_adv
        self.refresh()

    def take_arc_values(self):
        """칸에 쓰는 중인 글도 값으로 (Enter 를 누르지 않았어도)"""
        for spin in self.arc_spins.values():
            try:
                spin.interpretText()
                self.arc_vals[spin.key] = spin.value()
            except RuntimeError:
                pass

    def apply_arcade(self):
        if self.arc_cfg is None or "arc_apply" in self.loading:
            return
        self.take_arc_values()
        send = A.arcade_changed(self.arc_vals, self.arc_base)
        if not send:
            self.msg = A.ARCADE_SAME
            self.refresh()
            return
        if self.arc_problems():
            self.refresh()
            return
        self.msg = ""
        api = self.arc_api

        def done(cfg, err):
            if not err:
                self.set_arcade(cfg)
                self.msg = A.ARCADE_DONE
        self._run("arc_apply", lambda: api.admin_config(send), done)
        self.refresh()

    def pick_arc_game(self, gid):
        if gid == self.arc_game:
            return
        self.arc_game = gid
        self.arc_top = None
        self.load_arcade_top()
        self.refresh()

    def set_arc_all(self, on):
        """'모든 판 보기' 스위치"""
        if bool(on) == self.arc_all:
            return
        self.arc_all = bool(on)
        self.arc_top = None
        self.load_arcade_top()
        self.refresh()

    def void_run(self, row):
        if "void" in self.loading:
            return
        if not self.confirm("판 무효", A.arcade_void_confirm(row), A.VOID_TEXT, danger=True):
            return
        self.msg = ""
        api = self.arc_api
        rid, nick = row.get("run_id"), row.get("nickname")

        def done(_, err):
            if not err:
                self.msg = A.arcade_voided_text(nick)
                self.load_arcade_top()
        self._run("void", lambda: api.admin_void(rid), done)
        self.refresh()

    # ----- 그리기 -----
    def notice_text(self):
        """입력 칸의 지금 글 (고치지 않았으면 서버 공지)"""
        if self.notice_draft is not None:
            return self.notice_draft
        return (self.notice or {}).get("text", "")

    def set_notice_draft(self, text):
        self.notice_draft = text
        self.update_notice_state()

    def update_notice_state(self):
        """입력이 바뀔 때마다: 글자 수·미리보기·문제 글·[적용] (다시 그리지 않아 쓰는 중인 칸이 그대로)"""
        if self.notice_widgets is None:
            return
        _, count, preview, problem, apply, revert = self.notice_widgets
        text = self.notice_text()
        bad = A.notice_problem(text, NOTICE_MAX)
        try:
            count.setText(A.notice_count(text, NOTICE_MAX))
            preview.setMarkdown(text)
            problem.setText(bad or "")
            problem.setVisible(bool(bad))
            apply.setEnabled(not bad and "notice_apply" not in self.loading)
            set_tip(apply, bad or "")
            revert.setEnabled(self.notice_draft is not None)
        except RuntimeError:                        # 이미 지운 위젯
            pass

    def revert_notice(self):
        self.notice_draft = None
        self.refresh()

    def apply_notice(self):
        if self.notice is None or "notice_apply" in self.loading:
            return
        text = self.notice_text()
        if not A.notice_changed(text, self.notice["text"]):
            self.msg = A.NOTICE_SAME
            self.refresh()
            return
        if A.notice_problem(text, NOTICE_MAX):
            self.refresh()
            return
        if not self.confirm("공지 바꾸기", A.NOTICE_CONFIRM, A.APPLY_TEXT):
            return
        self.msg = ""
        admin = self.admin

        def done(n, err):
            if not err:
                self.notice = n
                self.notice_draft = None
                self.msg = A.NOTICE_DONE
                try:
                    pet_sync.ensure(self.ctl).check_now()       # 이 컴퓨터의 공지 창에도 바로
                except Exception:
                    pass
        self._run("notice_apply", lambda: admin.set_notice(text), done)
        self.refresh()

    # ----- 플레이 기록 -----
    def load_glog(self):
        """탭을 열 때: 전에 본 닉네임이 있으면 다시 받음 (처음에는 닉네임을 쓰고 [보기])"""
        if self.glog_query:
            self.search_glog(self.glog_query, self.glog_query_kind)

    def search_glog(self, name, kind=None):
        """닉네임의 최근 기록을 받음. kind: 종류 코드 ('' 은 모두, 없으면 지금 고른 종류)"""
        name = (name or "").strip()
        kind = self.glog_kind if kind is None else kind
        if not name or "glog" in self.loading:
            return
        api = self.glog_api

        def done(res, err):
            if err:                                 # 못 찾음·서버 오류: 안내 카드에 글이 뜨고, 전에 보던 목록은 치움
                self.glog, self.glog_query, self.glog_query_kind = None, "", ""
            else:
                self.glog, self.glog_query, self.glog_query_kind = res, name, kind
        self._run("glog", lambda: api.admin_log(name, [kind] if kind else None), done)
        self.refresh()

    # ----- 우편 -----
    def load_mail(self):
        api = self.mail_api

        def done(rows, err):
            if not err:
                self.mail_sent = rows
        self._run("mail", api.admin_list, done)

    def keep_mail_expiry(self):
        """다시 그리기 전에 기한 고르기의 값을 받아 둠"""
        picker = (self.mail_widgets or (None,) * 5)[4]
        if picker is not None:
            try:
                self.mail_at_state = picker.state()
            except RuntimeError:                    # 이미 지운 위젯
                pass

    def mail_values(self):
        """지금 입력 값: (받는 닉네임 목록, 전체, 제목, 내용, 보석, 코인, 기한(epoch 초 또는 None), 물건 목록)"""
        d = self.mail_draft
        self.keep_mail_expiry()
        names = [] if d["all"] else parse_names(d["to"])
        return names, d["all"], d["title"], d["body"], d["gems"], d["coins"], self.mail_at_state[1], list(d["items"])

    def pick_kind(self, kind):
        """물건 종류를 고름: 그 종류의 첫 물건으로, 다시 그림"""
        self.mail_draft.update(pick_kind=kind, pick_id=None, pick_n=1)
        self.refresh()

    def add_mail_item(self):
        """[더하기]: 고른 물건을 목록에 (같은 것이면 개수를 더함)"""
        d = self.mail_draft
        choices = M.item_choices(d["pick_kind"])
        ids = [c[0] for c in choices]
        pid = d["pick_id"] if d["pick_id"] in ids else (ids[0] if ids else None)
        if pid is None:
            return
        d["items"] = M.add_item(d["items"], d["pick_kind"], pid, d["pick_n"])
        self.refresh()

    def remove_mail_item(self, i):
        items = list(self.mail_draft["items"])
        if 0 <= i < len(items):
            del items[i]
            self.mail_draft["items"] = items
            self.refresh()

    def set_mail(self, key, value):
        self.mail_draft[key] = value
        self.update_mail_state()

    def set_mail_all(self, on):
        self.mail_draft["all"] = bool(on)
        self.refresh()

    def update_mail_state(self):
        """입력이 바뀔 때마다: 미리보기·문제 글·글자 수·[보내기] (다시 그리지 않아 쓰는 중인 칸이 그대로)"""
        if self.mail_widgets is None:
            return
        preview, problem, count, send, _picker = self.mail_widgets
        names, to_all, title, body, gems, coins, at, items = self.mail_values()
        bad = A.mail_problems(title, body, gems, coins, names, to_all, at, net_policy.server_now(), items)
        busy = bool({"mail_check", "mail_send"} & self.loading)
        try:
            preview.setText(A.mail_preview(title, gems, coins, at, names, to_all, items))
            problem.setText("\n".join(bad))
            problem.setVisible(bool(bad))
            count.setText(A.notice_count(body, BODY_MAX))
            send.setEnabled(not bad and not busy)
            set_tip(send, bad[0] if bad else "")
        except RuntimeError:                        # 이미 지운 위젯
            pass

    def send_mail(self):
        """[보내기]: 받는 사람 확인 -> (모르는 닉네임이 없으면) 확인 상자 -> 보내기"""
        if {"mail_check", "mail_send"} & self.loading:
            return
        names, to_all, title, body, gems, coins, at, items = self.mail_values()
        if A.mail_problems(title, body, gems, coins, names, to_all, at, net_policy.server_now(), items):
            self.refresh()
            return
        self.msg = ""
        api = self.mail_api

        def checked(got, err):
            if err:
                return
            if got["missing"]:
                self.msg = A.mail_missing(got["missing"])
            elif got["count"] <= 0:
                self.msg = A.MAIL_NOBODY
            else:
                QTimer.singleShot(0, lambda: self.confirm_mail(got["count"], names, to_all, title, body, gems, coins, at,
                                                               items))
        self._run("mail_check", lambda: api.admin_recipients(names, to_all), checked)
        self.refresh()

    def confirm_mail(self, count, names, to_all, title, body, gems, coins, at, items=()):
        if not self.confirm("우편 보내기", A.mail_confirm(count, to_all, title, gems, coins, items), A.MAIL_SEND):
            return
        api = self.mail_api

        def done(res, err):
            if err:                                 # 오류 글(모르는 닉네임이면 그 이름도)은 안내 카드에
                return
            self.msg = A.mail_sent_text(res)
            self.mail_draft = dict(MAIL_EMPTY)
            self.mail_at_state = (False, None)
            self.mail_widgets = None
            self.load_mail()
        self._run("mail_send", lambda: api.admin_send(title, body, gems, coins, names, to_all, at, items), done)
        self.refresh()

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
        self.keep_mail_expiry()
        self.mail_widgets = None
        self.spins = {}
        self.gacha_eg = None
        self.arc_spins, self.arc_problem, self.arc_apply = {}, None, None
        self.q_problem, self.q_apply = None, None
        self.notice_widgets = None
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
            (self.fill_rates, self.fill_reset, self.fill_flags, self.fill_status, self.fill_arcade,
             self.fill_notice, self.fill_mail, self.fill_glog, self.fill_quests)[self.tab](lay)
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
            if key == "gacha_coin":
                self.gacha_eg = label("", "lsub")
                self.gacha_eg.setWordWrap(True)          # 길면 줄을 바꿈 (안 바꾸면 카드 전체가 넓어져 오른쪽이 잘림)
                ml.addWidget(self.gacha_eg)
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
        self.show_gacha_example()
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

    def fill_reset(self, lay):
        self.section(lay, A.RESET_HEAD)
        if self.season is None:
            self.busy_note(lay, "season", A.RESET_UNKNOWN)
        else:
            ml, _ = self.card(lay)
            self.text_block(ml, *A.reset_lines(self.season))
        self.section(lay, A.RESET_NEW)
        ml, rl = self.card(lay)
        self.text_block(ml, A.RESET_NEW_TITLE, A.RESET_DESC)
        b = button(A.RESET_START, "danger", lambda _=False: self.full_reset())
        b.setEnabled("start" not in self.loading)
        rl.addWidget(b, 0, Qt.AlignRight)
        if "start" in self.loading:
            self.note(lay, "전체 초기화하는 중...")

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

    def arc_row(self, lay, key, name, desc, unit):
        """숫자 칸 카드 한 장 (이름, 설명과 범위 / 오른쪽 입력 칸과 단위)"""
        ml, rl = self.card(lay)
        self.text_block(ml, name, desc)
        ml.addWidget(label(A.arcade_range_line(key), "gold9"))
        box = clear(QWidget())
        hl = QHBoxLayout(box)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(4)
        spin = ArcadeBox(key, self.arc_vals.get(key, 0))
        spin.valueChanged.connect(lambda v, k=key: self.set_arc_value(k, v))
        hl.addWidget(spin)
        hl.addWidget(label(unit, "lsub"))
        rl.addWidget(box, 0, Qt.AlignRight)
        self.arc_spins[key] = spin

    def fill_arcade(self, lay):
        head = clear(QWidget())
        hl = QHBoxLayout(head)
        hl.setContentsMargins(0, 0, 0, 0)
        info = clear(QWidget())
        il = QVBoxLayout(info)
        il.setContentsMargins(0, 0, 0, 0)
        il.setSpacing(2)
        il.addWidget(label(A.ARCADE_HEAD, "hdr"))
        d = label(A.ARCADE_DESC, "lsub")
        d.setWordWrap(True)
        il.addWidget(d)
        hl.addWidget(info, 1)
        hl.addWidget(button("새로 고침", "ghost", lambda _=False: self.reload()), 0, Qt.AlignTop)
        lay.addSpacing(6)
        lay.addWidget(head)
        if self.arc_cfg is None:
            self.busy_note(lay, "arcade", A.ARCADE_FAILED)
        else:
            for key, name, desc, unit in A.ARCADE_ROWS:
                self.arc_row(lay, key, name, desc, unit)
            ml, rl = self.card(lay)
            self.text_block(ml, A.ARCADE_ADV, A.ARCADE_ADV_DESC)
            rl.addWidget(button("접기" if self.arc_adv else "펼치기", "ghost", lambda _=False: self.toggle_arc_adv()),
                         0, Qt.AlignRight)
            if self.arc_adv:
                for g in GAMES:
                    self.section(lay, g["name"])
                    for field, name, desc, unit in A.GAME_ROWS.get(g["id"], ()):
                        self.arc_row(lay, f"{g['id']}.{field}", name, desc, unit)
            self.note(lay, A.ARCADE_NOTE)
            self.arc_problem = label("", "gold9")
            self.arc_problem.setWordWrap(True)
            lay.addWidget(self.arc_problem)
            bar = clear(QWidget())
            bl = QHBoxLayout(bar)
            bl.setContentsMargins(0, 4, 0, 0)
            bl.setSpacing(6)
            if "arc_apply" in self.loading:
                bl.addWidget(label("적용하는 중...", "lsub"))
            bl.addStretch(1)
            self.arc_apply = button(A.APPLY_TEXT, "buy", lambda _=False: self.apply_arcade())
            bl.addWidget(self.arc_apply)
            lay.addWidget(bar)
            self.update_arc_state()
        self.fill_arcade_top(lay)

    def fill_arcade_top(self, lay):
        self.section(lay, A.ARCADE_TOP_HEAD)
        self.note(lay, A.ARCADE_TOP_DESC_ALL if self.arc_all else A.ARCADE_TOP_DESC)
        if len(GAMES) > 1:
            for at in range(0, len(GAMES), 3):          # 게임이 다섯이라 한 줄에 셋씩 (한 줄이면 창보다 넓음)
                pick = clear(QWidget())
                pl = QHBoxLayout(pick)
                pl.setContentsMargins(0, 0, 0, 0)
                pl.setSpacing(2)
                for g in GAMES[at:at + 3]:
                    b = button(g["name"], "tab", lambda _=False, gid=g["id"]: self.pick_arc_game(gid))
                    b.setCheckable(True)
                    b.setChecked(g["id"] == self.arc_game)
                    pl.addWidget(b)
                pl.addStretch(1)
                lay.addWidget(pick)
        else:
            self.note(lay, GAMES[0]["name"])
        row = clear(QWidget())
        rl = QHBoxLayout(row)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(6)
        self.arc_all_switch = Switch(self.ctl, self.arc_all, self.set_arc_all)
        rl.addWidget(self.arc_all_switch)
        rl.addWidget(label(A.ARCADE_TOP_ALL, "ltext"))
        rl.addStretch(1)
        lay.addWidget(row)
        if self.arc_top is None:
            self.busy_note(lay, "arc_top", A.ARCADE_TOP_FAILED)
            return
        if not self.arc_top:
            self.note(lay, A.ARCADE_TOP_EMPTY)
            return
        for i, r in enumerate(self.arc_top, 1):
            title, line = A.arcade_top_row(i, r)
            ml, rl = self.card(lay)
            self.text_block(ml, title, line)
            b = button(A.VOID_TEXT, "buy", lambda _=False, row=r: self.void_run(row))
            b.setEnabled("void" not in self.loading and "arc_top" not in self.loading)     # 다시 받는 동안은 끔
            rl.addWidget(b, 0, Qt.AlignRight)

    def fill_notice(self, lay):
        ml, _ = self.card(lay)
        self.text_block(ml, A.NOTICE_HEAD, A.NOTICE_DESC)
        if self.notice is None:
            self.busy_note(lay, "notice", A.NOTICE_UNKNOWN)
            lay.addWidget(button("새로 고침", "ghost", lambda _=False: self.reload()), 0, Qt.AlignRight)
            return
        when = A.notice_updated(self.notice)
        if when:
            self.note(lay, when)
        edit = QPlainTextEdit()
        edit.setPlainText(self.notice_text())
        edit.setFixedHeight(NOTICE_EDIT_H)
        edit.setEnabled("notice_apply" not in self.loading)
        edit.textChanged.connect(lambda e=edit: self.set_notice_draft(e.toPlainText()))
        lay.addWidget(edit)
        count = label("", "lsub")
        lay.addWidget(count, 0, Qt.AlignRight)
        problem = label("", "gold9")
        problem.setWordWrap(True)
        lay.addWidget(problem)
        lay.addWidget(label(A.NOTICE_PREVIEW, "hdr"))
        preview = text_box(height=NOTICE_PREVIEW_H)
        lay.addWidget(preview)
        bar = clear(QWidget())
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(0, 4, 0, 0)
        bl.setSpacing(6)
        if "notice_apply" in self.loading:
            bl.addWidget(label("적용하는 중...", "lsub"))
        bl.addStretch(1)
        bl.addWidget(button("새로 고침", "ghost", lambda _=False: self.reload()))
        rv = button(A.NOTICE_REVERT, "ghost", lambda _=False: self.revert_notice())
        rv.setEnabled(self.notice_draft is not None)
        bl.addWidget(rv)
        ap = button(A.APPLY_TEXT, "buy", lambda _=False: self.apply_notice())
        bl.addWidget(ap)
        lay.addWidget(bar)
        self.notice_widgets = (edit, count, preview, problem, ap, rv)
        self.update_notice_state()

    def mail_spin(self, key, hi, width):
        spin = RewardBox(hi, width)
        spin.setValue(int(self.mail_draft[key]))
        spin.valueChanged.connect(lambda v, k=key: self.set_mail(k, int(v)))
        return spin

    def fill_mail(self, lay):
        ml, _ = self.card(lay)
        self.text_block(ml, A.MAIL_HEAD, A.MAIL_DESC)
        d = self.mail_draft
        busy = bool({"mail_check", "mail_send"} & self.loading)
        ml, rl = self.card(lay)
        self.text_block(ml, A.MAIL_ALL, A.MAIL_ALL_DESC)
        rl.addWidget(Switch(self.ctl, d["all"], self.set_mail_all, not busy), 0, Qt.AlignRight)
        if not d["all"]:
            lay.addWidget(label(A.MAIL_TO, "tbold"))
            to = QPlainTextEdit()
            to.setPlaceholderText(A.MAIL_TO_HINT)
            to.setPlainText(d["to"])
            to.setFixedHeight(MAIL_TO_H)
            to.textChanged.connect(lambda e=to: self.set_mail("to", e.toPlainText()))
            attach_names(to, self.svc)              # 치고 있는 이름만 자동완성, 고르면 그 이름을 바꾸고 ', '를 붙임
            lay.addWidget(to)
        lay.addWidget(label(A.MAIL_TITLE, "tbold"))
        title = QLineEdit()
        title.setMaxLength(TITLE_MAX)
        title.setPlaceholderText(A.MAIL_TITLE_HINT)
        title.setText(d["title"])
        title.textChanged.connect(lambda t: self.set_mail("title", t))
        lay.addWidget(title)
        lay.addWidget(label(A.MAIL_BODY, "tbold"))
        body = QPlainTextEdit()
        body.setPlaceholderText(A.MAIL_BODY_HINT)
        body.setPlainText(d["body"])
        body.setFixedHeight(MAIL_BODY_H)
        body.textChanged.connect(lambda e=body: self.set_mail("body", e.toPlainText()))
        lay.addWidget(body)
        count = label("", "lsub")
        lay.addWidget(count, 0, Qt.AlignRight)
        ml, _ = self.card(lay)
        self.text_block(ml, A.MAIL_REWARD_HEAD, A.MAIL_REWARD_DESC)
        box = clear(QWidget())
        hl = QHBoxLayout(box)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(4)
        hl.addWidget(label(A.MAIL_GEMS, "lsub"))
        hl.addWidget(self.mail_spin("gems", GEMS_MAX, ARCADE_SPIN_W))
        hl.addSpacing(8)
        hl.addWidget(label(A.MAIL_COINS, "lsub"))
        hl.addWidget(self.mail_spin("coins", COINS_MAX, MAIL_COIN_W))
        hl.addStretch(1)
        ml.addWidget(box)
        self.fill_mail_items(lay)
        ml, _ = self.card(lay)
        self.text_block(ml, A.MAIL_EXPIRY, A.MAIL_EXPIRY_DESC)
        picker = WhenPicker(self.ctl, text=A.MAIL_EXPIRY_SWITCH, start=A.expiry_start, steps=A.MAIL_EXPIRY_STEPS)
        picker.restore(self.mail_at_state)
        ml.addWidget(picker)
        self.note(ml, A.MAIL_EXPIRY_NONE)
        preview = label("", "ltext")
        preview.setWordWrap(True)
        lay.addWidget(preview)
        problem = label("", "gold9")
        problem.setWordWrap(True)
        lay.addWidget(problem)
        bar = clear(QWidget())
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(0, 4, 0, 0)
        bl.setSpacing(6)
        if "mail_check" in self.loading:
            bl.addWidget(label(A.MAIL_CHECKING, "lsub"))
        elif "mail_send" in self.loading:
            bl.addWidget(label(A.MAIL_SENDING, "lsub"))
        bl.addStretch(1)
        send = button(A.MAIL_SEND, "buy", lambda _=False: self.send_mail())
        bl.addWidget(send)
        lay.addWidget(bar)
        self.mail_widgets = (preview, problem, count, send, picker)
        picker.changed.connect(self.update_mail_state)
        self.update_mail_state()
        self.fill_mail_sent(lay)

    def fill_mail_items(self, lay):
        """물건 카드: 종류·물건·개수 고르기와 [더하기], 고른 물건 줄마다 [빼기]"""
        d = self.mail_draft
        ml, _ = self.card(lay)
        self.text_block(ml, A.MAIL_ITEMS_HEAD, A.MAIL_ITEMS_DESC)
        row = clear(QWidget())
        hl = QHBoxLayout(row)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(4)
        kinds = PickBox()
        for k in M.PICK_KINDS:
            kinds.addItem(M.KIND_NAMES[k], k)
        kinds.setCurrentIndex(M.PICK_KINDS.index(d["pick_kind"]))
        kinds.currentIndexChanged.connect(lambda i, c=kinds: self.pick_kind(c.itemData(i)))
        hl.addWidget(kinds)
        choices = M.item_choices(d["pick_kind"])
        what = PickBox()
        for cid, name in choices:
            what.addItem(name, cid)
        ids = [c[0] for c in choices]
        if d["pick_id"] in ids:
            what.setCurrentIndex(ids.index(d["pick_id"]))
        what.setEnabled(len(choices) > 1)
        what.currentIndexChanged.connect(lambda i, c=what: d.__setitem__("pick_id", c.itemData(i)))
        hl.addWidget(what, 1)
        n = RewardBox(MAIL_ITEM_N_MAX, ARCADE_SPIN_W)
        n.setMinimum(1)
        n.setValue(max(1, int(d["pick_n"])))
        n.setEnabled(M.has_count(d["pick_kind"]))
        n.valueChanged.connect(lambda v: d.__setitem__("pick_n", int(v)))
        hl.addWidget(n)
        full = len(d["items"]) >= MAIL_ITEMS_MAX
        add = button(A.MAIL_ITEM_ADD, "ghost", lambda _=False: self.add_mail_item())
        add.setEnabled(bool(choices) and not full)
        hl.addWidget(add)
        ml.addWidget(row)
        if not d["items"]:
            ml.addWidget(label(A.MAIL_ITEMS_EMPTY, "lsub"))
        for i, it in enumerate(d["items"]):
            line = clear(QWidget())
            ll = QHBoxLayout(line)
            ll.setContentsMargins(0, 0, 0, 0)
            t = label(M.item_text(it), "ltext")
            t.setWordWrap(True)
            ll.addWidget(t, 1)
            ll.addWidget(button(A.MAIL_ITEM_REMOVE, "ghost", lambda _=False, j=i: self.remove_mail_item(j)))
            ml.addWidget(line)

    def fill_mail_sent(self, lay):
        head = clear(QWidget())
        hl = QHBoxLayout(head)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.addWidget(label(A.MAIL_SENT_HEAD, "hdr"), 1)
        hl.addWidget(button("새로 고침", "ghost", lambda _=False: self.reload()), 0, Qt.AlignVCenter)
        lay.addSpacing(6)
        lay.addWidget(head)
        if self.mail_sent is None:
            self.busy_note(lay, "mail", A.MAIL_SENT_FAILED)
            return
        if not self.mail_sent:
            self.note(lay, A.MAIL_SENT_EMPTY)
            return
        for r in self.mail_sent:
            title, line, when = A.sent_row(r)
            ml, _ = self.card(lay)
            self.text_block(ml, title, line)
            w = label(when, "rdesc")
            w.setWordWrap(True)
            ml.addWidget(w)

    def fill_glog(self, lay):
        ml, _ = self.card(lay)
        self.text_block(ml, G.LOG_HEAD, G.LOG_DESC)
        lay.addWidget(label(G.LOG_NICK, "tbold"))
        row = clear(QWidget())
        hl = QHBoxLayout(row)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(6)
        nick = NicknameEdit(self.svc, self.glog_nick, G.LOG_NICK_HINT)     # 치면 맞는 닉네임을 보여 주고, 고르면 바로 봄
        nick.picked.connect(self.search_glog)
        nick.textChanged.connect(lambda t: setattr(self, "glog_nick", t))
        hl.addWidget(nick, 1)
        kinds = PickBox(7)
        for code, name in G.KIND_CHOICES:
            kinds.addItem(name, code)
        kinds.setCurrentIndex(max(0, kinds.findData(self.glog_kind)))
        kinds.currentIndexChanged.connect(lambda _i, box=kinds: setattr(self, "glog_kind", box.currentData() or ""))
        hl.addWidget(label(G.LOG_KIND, "tbold"))
        hl.addWidget(kinds)
        view = button(G.LOG_VIEW, "buy", lambda _=False: self.search_glog(self.glog_nick))
        view.setEnabled("glog" not in self.loading)
        nick.returnPressed.connect(lambda: self.search_glog(self.glog_nick))
        hl.addWidget(view)
        lay.addWidget(row)
        if "glog" in self.loading:
            self.note(lay, G.LOG_LOADING)
            return
        if self.glog is None:
            self.note(lay, G.LOG_FAILED if self.glog_query else G.LOG_START)
            return
        head = clear(QWidget())
        hh = QHBoxLayout(head)
        hh.setContentsMargins(0, 0, 0, 0)
        hh.addWidget(label(f"{self.glog['nickname'] or self.glog_query}", "hdr"), 1)
        hh.addWidget(button("새로 고침", "ghost", lambda _=False: self.search_glog(self.glog_query, self.glog_query_kind)), 0,
                     Qt.AlignVCenter)
        lay.addSpacing(6)
        lay.addWidget(head)
        rows = self.glog["rows"]
        if not rows:
            self.note(lay, G.LOG_EMPTY)
            return
        self.note(lay, G.summary_text(rows))
        for r in rows:
            title, line, tail = G.row_lines(r)
            ml, _ = self.card(lay)
            self.text_block(ml, title, line)
            w = label(tail, "rdesc")
            w.setWordWrap(True)
            ml.addWidget(w)

    # ----- 퀘스트 -----
    def load_quests(self):
        """퀘스트 설정(누구나 읽는 quest_config)을 받음. 고치던 초안이 있으면 그대로 둠 (새로 고침으로 고치던 것을 잃지 않게)"""
        admin = self.admin

        def done(cfg, err):
            if not err:
                self.set_quests(cfg, keep=True)
        self._run("quests", admin.quests, done)

    def set_quests(self, cfg, keep=False):
        """서버 설정을 받아 기준과 초안으로. keep 이면 고치던 초안(기준과 다른 것)은 그대로"""
        old = self.q_base
        self.q_base = A.quest_draft(cfg)
        if not keep or self.q_draft is None or old is None or not A.quest_changed(self.q_draft, old):
            self.q_draft = A.quest_draft(cfg)

    def quest_problems(self):
        return A.quest_problems(self.q_draft) if self.q_draft is not None else []

    def update_quest_state(self):
        """칸이 바뀔 때마다: 문제 글을 보이고, 문제가 있으면 [적용]을 끔 (다시 그리지 않아 입력 중인 칸이 그대로)"""
        problems = self.quest_problems()
        try:
            if self.q_problem is not None:
                self.q_problem.setText("\n".join(problems))
                self.q_problem.setVisible(bool(problems))
            if self.q_apply is not None:
                self.q_apply.setEnabled(not problems and "quest_apply" not in self.loading)
                set_tip(self.q_apply, "\n".join(problems))
        except RuntimeError:                        # 이미 지운 위젯
            pass

    def set_quest_field(self, row, field, value):
        row[field] = value
        self.update_quest_state()

    def set_quest_hidden(self, row, sw, on):
        row["hidden"] = bool(on)
        sw.on = bool(on)
        sw.update()
        self.update_quest_state()

    def add_quest_line(self):
        if self.q_draft is None or not A.quest_can_add(self.q_draft):
            return
        self.q_draft["daily"].append(A.quest_new_line(self.q_add_kind, self.q_draft))
        self.refresh()

    def remove_quest_line(self, row):
        """적용하기 전에 더한 새 줄만 뺄 수 있음 (서버에 있던 줄은 숨김만)"""
        if self.q_draft is None or self.quest_saved(row):
            return
        self.q_draft["daily"] = [r for r in self.q_draft["daily"] if r is not row]
        self.refresh()

    def toggle_quest_items(self, row):
        """도전과제 줄의 [물건 고르기]/[닫기] (한 번에 한 줄만 고르기 칸을 펼침)"""
        self.q_pick = None if self.q_pick == row.get("id") else row.get("id")
        self.refresh()

    def pick_quest_item_kind(self, kind):
        self.q_item.update(kind=kind, id=None, n=1)
        self.refresh()

    def add_quest_item(self, row):
        """[더하기]: 고른 물건을 그 줄의 보상 물건에 (우편 물건 고르기와 같은 규칙: 같은 것이면 개수를 더함)"""
        d = self.q_item
        ids = [c[0] for c in M.item_choices(d["kind"])]
        pid = d["id"] if d["id"] in ids else (ids[0] if ids else None)
        if pid is None:
            return
        A.quest_add_item(row, d["kind"], pid, d["n"])
        self.refresh()

    def remove_quest_item(self, row, i):
        A.quest_remove_item(row, i)
        self.refresh()

    def quest_items(self, ml, row):
        """도전과제 줄 왼쪽 아래: 보상 물건 글과 [물건 고르기]. 고르는 중이면 물건마다 [빼기]와 종류·물건 줄, 개수·[더하기] 줄"""
        open_ = self.q_pick == row.get("id")
        top = clear(QWidget())
        tl = QHBoxLayout(top)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(4)
        t = label(A.quest_item_line(row), "ltext" if row.get("items") else "lsub")
        t.setWordWrap(True)
        tl.addWidget(t, 1)
        tl.addWidget(button(A.QUEST_ITEM_DONE if open_ else A.QUEST_ITEM_PICK, "ghost",
                            lambda _=False, r=row: self.toggle_quest_items(r)), 0, Qt.AlignTop)
        ml.addWidget(top)
        if not open_:
            return
        for i, it in enumerate(row.get("items") or []):
            line = clear(QWidget())
            ll = QHBoxLayout(line)
            ll.setContentsMargins(8, 0, 0, 0)
            name = label(M.item_text(it), "ltext")
            name.setWordWrap(True)
            ll.addWidget(name, 1)
            ll.addWidget(button(A.MAIL_ITEM_REMOVE, "ghost", lambda _=False, r=row, j=i: self.remove_quest_item(r, j)))
            ml.addWidget(line)
        d = self.q_item
        pick = clear(QWidget())
        hl = QHBoxLayout(pick)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(4)
        kinds = PickBox(4)
        for k in A.QUEST_PICK_KINDS:
            kinds.addItem(M.KIND_NAMES[k], k)
        kinds.setCurrentIndex(A.QUEST_PICK_KINDS.index(d["kind"]))
        kinds.currentIndexChanged.connect(lambda i, c=kinds: self.pick_quest_item_kind(c.itemData(i)))
        hl.addWidget(kinds)
        choices = M.item_choices(d["kind"])
        what = PickBox()
        for cid, name in choices:
            what.addItem(name, cid)
        ids = [c[0] for c in choices]
        if d["id"] in ids:
            what.setCurrentIndex(ids.index(d["id"]))
        what.currentIndexChanged.connect(lambda i, c=what: d.__setitem__("id", c.itemData(i)))
        hl.addWidget(what, 1)
        ml.addWidget(pick)
        # 개수·[더하기]는 다음 줄 (한 줄에 다 두면 왼쪽 칸보다 넓어져 줄 전체가 창 밖으로 밀림)
        more = clear(QWidget())
        hl = QHBoxLayout(more)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(4)
        hl.addStretch(1)
        n = RewardBox(MAIL_ITEM_N_MAX, ARCADE_SPIN_W)
        n.setMinimum(1)
        n.setValue(max(1, int(d["n"])))
        n.setEnabled(M.has_count(d["kind"]))
        n.valueChanged.connect(lambda v: d.__setitem__("n", int(v)))
        hl.addWidget(n)
        add = button(A.QUEST_ITEM_ADD, "ghost", lambda _=False, r=row: self.add_quest_item(r))
        add.setEnabled(bool(choices) and A.quest_can_add_item(row))
        hl.addWidget(add)
        ml.addWidget(more)

    def quest_saved(self, row):
        """서버에 이미 있는 줄인지 (id 로)"""
        return any(r.get("id") == row.get("id") for r in (self.q_base or {}).get("daily") or [])

    def revert_quests(self):
        if self.q_base is not None:
            self.q_draft = A.quest_draft(A.quest_payload(self.q_base))
        self.refresh()

    def apply_quests(self):
        if self.q_draft is None or "quest_apply" in self.loading:
            return
        if not A.quest_changed(self.q_draft, self.q_base):
            self.msg = A.QUEST_SAME
            self.refresh()
            return
        if self.quest_problems():
            self.refresh()
            return
        if not self.confirm(A.QUEST_CONFIRM_TITLE, A.QUEST_CONFIRM, A.APPLY_TEXT):
            return
        self.msg = ""
        payload = A.quest_payload(self.q_draft)
        admin = self.admin

        def done(cfg, err):
            if not err:
                self.set_quests(cfg)
                self.msg = A.QUEST_DONE
                try:
                    pet_sync.ensure(self.ctl).check_now()       # 이 컴퓨터의 퀘스트 창에도 바로
                except Exception:
                    pass
        self._run("quest_apply", lambda: admin.set_quests(payload), done)
        self.refresh()

    def quest_spin(self, box_lay, text, row, field):
        """오른쪽 숫자 칸 한 줄 ('목표 [ 10,000 ]')"""
        line = clear(QWidget())
        hl = QHBoxLayout(line)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(4)
        hl.addStretch(1)
        hl.addWidget(label(text, "lsub"))
        spin = ArcadeBox(field, row.get(field) or 0)
        spin.setGroupSeparatorShown(True)
        spin.valueChanged.connect(lambda v, r=row, f=field: self.set_quest_field(r, f, v))
        hl.addWidget(spin)
        box_lay.addWidget(line)
        return spin

    def quest_row(self, lay, sec, row):
        """줄 카드 한 장: 왼쪽 이름 칸과 종류 설명, 오른쪽 숫자 칸·숨김 스위치(·새 줄이면 [빼기])"""
        ml, rl = self.card(lay)
        name = QLineEdit(str(row.get("name") or ""))
        name.setPlaceholderText(A.QUEST_NAME_HINT)
        name.setMaxLength(40)                       # 20자를 넘으면 문제 글로 알림
        name.textChanged.connect(lambda t, r=row: self.set_quest_field(r, "name", t))
        ml.addWidget(name)
        d = label(A.quest_type_line(sec, row), "rdesc")
        d.setWordWrap(True)
        ml.addWidget(d)
        box = clear(QWidget())
        bl = QVBoxLayout(box)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(3)
        ach = sec == "achievements"
        step = self.quest_spin(bl, "단계" if ach else "목표", row, A.quest_field(sec))
        step.setEnabled(not A.quest_fixed_step(sec, row))    # 튜토리얼 1회성 과제는 단계 1 고정
        self.quest_spin(bl, "보석", row, "gems")
        if ach and not A.quest_one_time(row):
            self.quest_spin(bl, "최대", row, "max")
        if ach:
            self.quest_items(ml, row)
        tail = clear(QWidget())
        tl = QHBoxLayout(tail)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(4)
        tl.addStretch(1)
        if not ach and not self.quest_saved(row):
            tl.addWidget(button(A.QUEST_REMOVE, "ghost", lambda _=False, r=row: self.remove_quest_line(r)))
        tl.addWidget(label(A.QUEST_HIDDEN, "lsub"))
        sw = Switch(self.ctl, row.get("hidden"), None)
        sw.cb = lambda on, r=row, s=sw: self.set_quest_hidden(r, s, on)
        tl.addWidget(sw)
        bl.addWidget(tail)
        rl.addWidget(box, 0, Qt.AlignRight)

    def fill_quests(self, lay):
        head = clear(QWidget())
        hl = QHBoxLayout(head)
        hl.setContentsMargins(0, 0, 0, 0)
        info = clear(QWidget())
        il = QVBoxLayout(info)
        il.setContentsMargins(0, 0, 0, 0)
        il.setSpacing(2)
        il.addWidget(label(A.QUEST_HEAD, "hdr"))
        d = label(A.QUEST_DESC, "lsub")
        d.setWordWrap(True)
        il.addWidget(d)
        hl.addWidget(info, 1)
        hl.addWidget(button("새로 고침", "ghost", lambda _=False: self.reload()), 0, Qt.AlignTop)
        lay.addSpacing(6)
        lay.addWidget(head)
        if self.q_draft is None:
            self.busy_note(lay, "quests", A.QUEST_FAILED)
            return
        self.section(lay, A.QUEST_DAILY_HEAD)
        self.note(lay, A.QUEST_DAILY_DESC)
        for row in self.q_draft["daily"]:
            self.quest_row(lay, "daily", row)
        add = clear(QWidget())
        al = QHBoxLayout(add)
        al.setContentsMargins(0, 0, 0, 0)
        al.setSpacing(6)
        al.addStretch(1)
        kinds = PickBox(8)
        for code, name in A.QUEST_TYPE_NAMES.items():
            kinds.addItem(name, code)
        kinds.setCurrentIndex(max(0, kinds.findData(self.q_add_kind)))
        kinds.currentIndexChanged.connect(lambda _i, box=kinds: setattr(self, "q_add_kind", box.currentData() or "keys"))
        al.addWidget(kinds)
        more = button(A.QUEST_ADD, "ghost", lambda _=False: self.add_quest_line())
        more.setEnabled(A.quest_can_add(self.q_draft))
        al.addWidget(more)
        lay.addWidget(add)
        self.section(lay, A.QUEST_WEEKLY_HEAD)
        self.note(lay, A.QUEST_WEEKLY_SOON)
        self.section(lay, A.QUEST_ACH_HEAD)
        self.note(lay, A.QUEST_ACH_DESC)
        for row in self.q_draft["achievements"]:
            self.quest_row(lay, "achievements", row)
        self.q_problem = label("", "gold9")
        self.q_problem.setWordWrap(True)
        lay.addWidget(self.q_problem)
        bar = clear(QWidget())
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(0, 4, 0, 0)
        bl.setSpacing(6)
        if "quest_apply" in self.loading:
            bl.addWidget(label("적용하는 중...", "lsub"))
        bl.addStretch(1)
        bl.addWidget(button(A.QUEST_REVERT, "ghost", lambda _=False: self.revert_quests()))
        self.q_apply = button(A.APPLY_TEXT, "buy", lambda _=False: self.apply_quests())
        bl.addWidget(self.q_apply)
        lay.addWidget(bar)
        self.update_quest_state()
