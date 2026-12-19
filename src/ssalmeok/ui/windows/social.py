"""쌀먹 Qt - 순위 창 (대메뉴 > 순위). 친구 관리(찾기·요청·목록)는 마이페이지 '친구' 탭으로 옮겼습니다 (이슈 #158, ui/windows/friends.py).
- 순위: 위에서 기간(누적 / 오늘 / 이번 주 / 이번 달)과 전체 / 친구를 고름. 내 줄은 강조. 나·친구 줄과 전체 순위(이번 기간)의
  1~5위 줄을 누르면 그 사람의 농장 요약 (이슈 #286, 규칙은 view.online.can_view_farm. 예전 서버가 not_friend 로 거절하면 창 안 안내만)
  - 누적: 순위, 닉네임, 레벨, 총 입력, 동물 수 (서버 leaderboard)
  - 오늘·이번 주·이번 달: 순위, 닉네임, 레벨(작게), 그 기간에 친 수 (서버 period_leaderboard). 위에 기간 날짜와
    내 오늘·이번 주·이번 달 친 수(my_periods), [◀ 지난주]로 바로 전 기간을 봄. 고른 기간은 앱이 켜 있는 동안만 기억합니다.
  예전 '이번 시즌' 기간과 닉네임 옆 회차는 없앴습니다 (이슈 #219).
친구 목록(my_friends)은 친구 줄을 알아보려고만 받습니다. 농장 요약은 ui/windows/friends.py 의 farm_card (마이페이지 친구 탭과 같음).
로그인하지 않았으면 계정 창을 여는 버튼만 보입니다.
서버가 '의심' 표시를 했으면(svc.flagged) 순위 탭의 순위표 위에 빨간 안내 한 줄을 보여 줍니다 (까닭 svc.flag_reason 에 맞는 글, view.online.flag_texts).
통신은 ctl.online(OnlineService)이 스레드에서 하고, 결과가 오면 이 창이 다시 그립니다."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QVBoxLayout, QWidget

from ssalmeok.net.client import ApiError
from ssalmeok.ui.quest import poke as poke_quest
from ssalmeok.ui.theme.consts import SOCIAL_LIST_H
from ssalmeok.ui.widgets.common import ClickCard, button, clear, label, set_tip
from ssalmeok.ui.widgets.popup import PopupWindow, modal_active
from ssalmeok.ui.widgets.rows import RowsMixin
from ssalmeok.ui.windows.account import warn_row
from ssalmeok.ui.windows.friends import farm_card
from ssalmeok.view.online import (FARM_TIP, PERIOD_EMPTY, PERIOD_TABS, STRANGER_TIP, TOP_FARM_REFUSED, TOTAL,
                                  back_button_text, can_view_farm, flag_texts, has_back, kst_today, my_periods_text,
                                  period_cells, period_head, period_range, rank_cells)

SCOPES = (("all", "전체"), ("friends", "친구"))
REFUSED = object()      # 친구가 아닌 상위 줄의 농장을 서버가 not_friend 로 거절함 (예전 서버, 그새 5위 밖)


class SocialWindow(RowsMixin, PopupWindow):
    KINDS = frozenset({"online"})

    def __init__(self, win):
        super().__init__(win, "순위", "socialwin")
        self.svc = self.ctl.online
        self.scope = "all"
        self.period = TOTAL             # 순위 기간: 'total'(누적) / 'day' / 'week' / 'month' (저장하지 않음)
        self.back = 0                   # 기간 순위: 0 = 이번, 1 = 지난번
        self.user = None                # 이 자료를 받은 사용자 (로그인이 바뀌면 다 버림)
        self.ranks = {}                 # scope -> 순위 줄 목록 (누적)
        self.periods = {}               # (scope, period, back) -> 기간 순위 줄 목록
        self.mine = None                # 내 오늘·이번 주·이번 달 친 수 (Social.my_periods), 못 받았으면 None
        self.friends = None             # {"friends", "incoming", "outgoing"} (친구 줄 알아보기에만)
        self.farm = None                # 보고 있는 농장: {"user_id", "nickname", "data"}
        self.picked = None              # 눌러서 농장을 보는(불러오는 중 포함) 사람의 user_id: 그 줄을 굵은 테두리로 (이슈 #258)
        self.msg = ""                   # 마지막 결과·오류 안내
        self.loading = set()            # 받는 중인 것: 'all' / 'friends' / 'list' / 'farm' / 'mine' / 기간 순위 키
        self.scroll = self.make_scroll(SOCIAL_LIST_H)
        self.outer.addWidget(self.scroll)
        self.refresh()

    # ----- 고르기 -----
    def set_scope(self, scope):
        self.scope = scope
        self.reload()

    def set_period(self, period):
        """기간 고르기: 그 기간의 이번 순위만 받습니다 (내 기록 줄은 없을 때만)"""
        self.period = period
        self.back = 0
        self.msg = ""
        if self.ready():
            self.load_list()
        self.refresh()

    def toggle_back(self):
        """기간 순위: 이번 <-> 지난번"""
        self.back = 0 if self.back else 1
        self.msg = ""
        if self.ready():
            self.load_list()
        self.refresh()

    # ----- 받기 -----
    def ready(self):
        svc = self.svc
        return svc is not None and svc.enabled and svc.logged_in and svc.profile is not None

    def _check_user(self):
        uid = self.svc.auth.user_id if self.svc is not None else None
        if uid != self.user:
            self.user = uid
            self.ranks, self.friends, self.farm, self.picked = {}, None, None, None
            self.periods, self.mine = {}, None
            self.loading.clear()

    def reload(self):
        """순위를 서버에서 다시 받습니다 (창을 열 때, [새로 고침]). 매크로 의심 표시도 이때 다시 읽습니다."""
        self._check_user()
        if self.ready():
            self.svc.refresh_flag()
            self.load_list(mine=True)
            self.load_friends()
        self.refresh()

    def load_list(self, mine=False):
        """순위 탭에서 지금 고른 기간·범위의 순위를 받습니다. 기간 순위면 내 기록 줄도 (mine 이거나 아직 없을 때)"""
        if self.period == TOTAL:
            self.load_ranks(self.scope)
            return
        self.load_period(self.scope, self.period, self.back)
        if mine or self.mine is None:
            self.load_mine()

    def _get(self, key, work, done, quiet=False):
        """quiet: 실패해도 안내 글을 띄우지 않음 (내 기록 줄처럼 없어도 되는 것)"""
        if key in self.loading:
            return
        self.loading.add(key)
        user = self.user

        def after(res, err):
            self.loading.discard(key)
            if user != self.user:
                return                              # 그새 로그인이 바뀜
            if err and not quiet:
                self.msg = err
            done(res, err)
            self.refresh()
        self.svc.call(work, after)

    def load_ranks(self, scope):
        social = self.svc.social

        def done(rows, err):
            if not err:
                self.ranks[scope] = rows or []
        self._get(scope, lambda: social.leaderboard(scope), done)

    @staticmethod
    def period_key(scope, period, back):
        return f"period-{scope}-{period}-{back}"

    def load_period(self, scope, period, back):
        social = self.svc.social

        def done(rows, err):
            if not err:
                self.periods[(scope, period, back)] = rows or []
        self._get(self.period_key(scope, period, back), lambda: social.period_leaderboard(scope, period, back), done)

    def load_mine(self):
        social = self.svc.social

        def done(mine, err):
            if not err:
                self.mine = mine or {}
        self._get("mine", social.my_periods, done, quiet=True)

    def load_friends(self):
        social = self.svc.social

        def done(lists, err):
            if not err:
                self.friends = lists
        self._get("list", social.my_friends, done)

    def show_farm(self, user_id, nickname, friend=True):
        """friend: 나·친구 줄 (거짓이면 전체 순위 1~5위라 누른 줄: 서버가 거절하면 오류 대신 안내 한 줄)"""
        if "farm" in self.loading:
            return                                  # 다른 농장을 불러오는 중이면 이번 누름은 넘김 (강조도 그대로)
        social = self.svc.social
        self.msg = ""
        self.picked = user_id

        def work():
            try:
                return social.friend_farm(user_id)
            except ApiError as e:
                if not friend and e.matches("not_friend"):
                    return REFUSED
                raise

        def done(data, err):
            if err or data is REFUSED:
                self.farm = self.picked = None
                if data is REFUSED:
                    self.msg = TOP_FARM_REFUSED
                return
            self.farm = {"user_id": user_id, "nickname": nickname, "data": data}
            poke_quest(self.ctl)                    # 1회성 도전과제 '친구농장 구경해보기' (서버가 친구 농장일 때만 셈.
                                                    # 친구 목록을 받기 전에 누른 친구 줄도 있어 늘 다시 읽음)
        self._get("farm", work, done)
        self.refresh()                              # 누른 줄 강조와 '불러오는 중'을 바로 보임

    def close_farm(self):
        self.farm = self.picked = None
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
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(12, 4, 12, 12)
        lay.setSpacing(8)
        if not self.ready():
            self.fill_login(lay)
        else:
            if self.msg:
                ml, rl = self.card(lay)
                self.text_block(ml, "안내", self.msg)
                rl.addWidget(button("닫기", "ghost", lambda _=False: self.clear_msg()), 0, Qt.AlignRight)
            self.fill_farm(lay)
            self.fill_ranks(lay)
        lay.addStretch(1)
        self.swap(self.scroll, content)

    def clear_msg(self):
        self.msg = ""
        self.refresh()

    def fill_login(self, lay):
        svc = self.svc
        ml, rl = self.card(lay)
        if svc is None or not svc.enabled:
            self.text_block(ml, "온라인 기능을 쓸 수 없어요", "")
            return
        if svc.logged_in and svc.need_profile:
            self.text_block(ml, "닉네임을 먼저 정해 주세요", "계정 창에서 닉네임을 정하면 순위를 볼 수 있어요.")
        else:
            self.text_block(ml, "로그인이 필요해요", "로그인하면 순위표에서 다른 사람과 비교할 수 있어요.")
        rl.addWidget(button("계정 창 열기", "buy", lambda _=False: self.win.open_account()), 0, Qt.AlignRight)

    def friend_ids(self):
        return {f["user_id"] for f in (self.friends or {}).get("friends", [])}

    @staticmethod
    def tab_buttons(bl, items, current, on_select):
        """'tab' 모양 고르기 버튼들을 줄에 붙임 (items: (값, 이름))"""
        for value, name in items:
            b = button(name, "tab", lambda _=False, v=value: on_select(v))
            b.setCheckable(True)
            b.setChecked(value == current)
            bl.addWidget(b)

    def fill_ranks(self, lay):
        """위 두 줄: 기간 (누적 / 오늘 / 이번 주 / 이번 달), 그 아래 전체 / 친구와 [새로 고침]
        (기간이 다섯 개라 한 줄에 다 넣으면 창 너비를 넘음)"""
        bar = clear(QWidget())
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(4)
        self.tab_buttons(bl, PERIOD_TABS, self.period, self.set_period)
        bl.addStretch(1)
        lay.addWidget(bar)
        bar = clear(QWidget())
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(4)
        self.tab_buttons(bl, SCOPES, self.scope, self.set_scope)
        bl.addStretch(1)
        bl.addWidget(button("새로 고침", "ghost", lambda _=False: self.reload()))
        lay.addWidget(bar)
        if self.svc.flagged:
            lay.addWidget(warn_row(self.ctl, flag_texts(self.svc.flag_reason)[2]))
        if self.period == TOTAL:
            self.fill_total(lay)
        else:
            self.fill_period(lay)

    def fill_total(self, lay):
        """누적 순위 (레벨·총 입력)"""
        rows = self.ranks.get(self.scope)
        if rows is None:
            self.note(lay, "불러오는 중..." if self.scope in self.loading else "순위를 불러오지 못했어요.")
            return
        if not rows:
            self.note(lay, "아직 순위에 오른 사람이 없어요." if self.scope == "all"
                      else "아직 친구가 없어요. 마이페이지 > 친구 탭에서 닉네임으로 찾아 친구 요청을 보내 보세요.")
            return
        me = self.svc.auth.user_id
        friends = self.friend_ids()
        for r in rows:
            self.rank_row(lay, r, r.get("user_id") == me, r.get("user_id") in friends)

    def period_dates(self, rows):
        """보고 있는 기간의 [시작, 끝): 서버 순위 줄 > 내 기록 줄(이번 기간)에서 옮겨 셈 > 이 컴퓨터의 한국 시각 날짜"""
        for r in rows or []:
            if r.get("d_from") and r.get("d_to"):
                return r["d_from"], r["d_to"]
        cur = (self.mine or {}).get(self.period) or {}
        base = cur.get("d_from") or kst_today()
        return period_range(self.period, base, self.back) or (None, None)

    def fill_period(self, lay):
        """오늘·이번 주·이번 달 순위 (그 기간에 친 수)"""
        key = (self.scope, self.period, self.back)
        rows = self.periods.get(key)
        head = clear(QWidget())
        hl = QHBoxLayout(head)
        hl.setContentsMargins(4, 0, 0, 0)
        hl.setSpacing(8)
        info = clear(QWidget())
        il = QVBoxLayout(info)
        il.setContentsMargins(0, 0, 0, 0)
        il.setSpacing(2)
        il.addWidget(label(period_head(self.period, self.back, *self.period_dates(rows)), "tbold"))
        mine = my_periods_text(self.mine)
        if mine:
            il.addWidget(label(f"내 기록: {mine}", "lsub"))
        hl.addWidget(info, 1)
        if has_back(self.period):
            hl.addWidget(button(back_button_text(self.period, self.back), "ghost", lambda _=False: self.toggle_back()),
                         0, Qt.AlignTop)
        lay.addWidget(head)
        if rows is None:
            loading = self.period_key(*key) in self.loading
            self.note(lay, "불러오는 중..." if loading else "순위를 불러오지 못했어요.")
            return
        if not rows:
            self.note(lay, PERIOD_EMPTY)
            return
        me = self.svc.auth.user_id
        friends = self.friend_ids()
        for r in rows:
            self.period_row(lay, r, r.get("user_id") == me, r.get("user_id") in friends)

    def rank_row(self, lay, r, mine, friend):
        rank, nick, lv, total, animals = rank_cells(r)
        row, gl = self.row_frame(r, mine, friend)
        gl.addWidget(label(rank, "lhot", Qt.AlignRight | Qt.AlignVCenter, 28), 0, 0)
        gl.addWidget(self.name_cell(r, nick, mine), 0, 1)
        gl.addWidget(label(lv, "ltext", Qt.AlignRight | Qt.AlignVCenter, 56), 0, 2)
        gl.addWidget(label(total, "lgold", Qt.AlignRight | Qt.AlignVCenter, 90), 0, 3)
        gl.addWidget(label(animals, "lsub", Qt.AlignRight | Qt.AlignVCenter, 60), 0, 4)
        gl.setColumnStretch(1, 1)
        lay.addWidget(row)

    def period_row(self, lay, r, mine, friend):
        """기간 순위 한 줄: 순위, 닉네임 (레벨은 작게), 그 기간에 친 수"""
        rank, nick, lv, presses = period_cells(r)
        row, gl = self.row_frame(r, mine, friend)
        gl.addWidget(label(rank, "lhot", Qt.AlignRight | Qt.AlignVCenter, 28), 0, 0)
        gl.addWidget(self.name_cell(r, nick, mine), 0, 1)
        gl.addWidget(label(lv, "lsub", Qt.AlignRight | Qt.AlignVCenter, 56), 0, 2)
        gl.addWidget(label(presses, "lgold", Qt.AlignRight | Qt.AlignVCenter, 110), 0, 3)
        gl.setColumnStretch(1, 1)
        lay.addWidget(row)

    @staticmethod
    def name_cell(r, nick, mine):
        """닉네임 칸: 닉네임 (내 줄이면 ' (나)')"""
        return label(nick + (" (나)" if mine else ""), "tbold")

    def row_frame(self, r, mine, friend):
        """순위 한 줄의 틀 (내 줄 강조, 농장을 보고 있는 줄은 굵은 테두리, 나·친구·전체 순위 1~5위면 눌러서 농장 보기)"""
        viewable = can_view_farm(r, mine, friend, self.scope, self.period, self.back)
        row = ClickCard(clickable=viewable)
        if mine:
            row.setProperty("me", "true")
        if self.picked is not None and r.get("user_id") == self.picked:
            row.setProperty("sel", "true")
        gl = QGridLayout(row)
        gl.setContentsMargins(12, 6, 12, 6)
        gl.setHorizontalSpacing(10)
        uid, name = r.get("user_id"), r.get("nickname") or ""
        if viewable:
            set_tip(row, FARM_TIP)
            row.clicked.connect(lambda: self.show_farm(uid, name, mine or friend))
        else:
            set_tip(row, STRANGER_TIP)
            row.setCursor(Qt.ArrowCursor)
        return row, gl

    def note(self, lay, text):
        lb = label(text, "lsub")
        lb.setWordWrap(True)
        lay.addWidget(lb)

    def fill_farm(self, lay):
        if "farm" in self.loading:
            self.note(lay, "농장을 불러오는 중...")
            return
        if self.farm is not None:
            lay.addWidget(farm_card(self.win, self.farm, self.close_farm))
