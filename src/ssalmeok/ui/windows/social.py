"""쌀먹 Qt - 친구·순위 창. 탭 두 개:
- 순위: 위에서 기간(누적 / 이번 시즌 / 오늘 / 이번 주 / 이번 달)과 전체 / 친구를 고름. 내 줄은 강조. 줄을 누르면 그 사람의 농장 요약
  - 누적: 순위, 닉네임, 레벨, 총 입력, 동물 수 (서버 leaderboard)
  - 오늘·이번 주·이번 달: 순위, 닉네임, 레벨(작게), 그 기간에 친 수 (서버 period_leaderboard). 위에 기간 날짜와
    내 오늘·이번 주·이번 달 친 수(my_periods), [◀ 지난주]로 바로 전 기간을 봄. 고른 기간은 앱이 켜 있는 동안만 기억합니다.
  - 이번 시즌: 지금 시즌 시작일부터 친 수 (period_leaderboard 'season'). 위에 '<시즌 이름> · 12월 1일부터'(current_season).
    지난 시즌 보기와 내 기록 줄은 없습니다.
- 친구: 닉네임으로 찾아 친구 요청, 받은 요청 수락·거절, 보낸 요청 취소, 친구 목록(농장 보기, 끊기)
농장 요약은 레벨·총 입력·스킨과, 그 사람이 마이페이지에서 정한 대표 작물·대표 동물(최대 5, 이슈 #156) 그림입니다.
대표를 정하지 않았으면 가진 동물 앞 5마리 (view.mypage.other_farm). 로그인하지 않았으면 계정 창을 여는 버튼만 보입니다.
서버가 '의심' 표시를 했으면(svc.flagged) 순위 탭의 순위표 위에 빨간 안내 한 줄을 보여 줍니다 (까닭 svc.flag_reason 에 맞는 글, view.online.flag_texts).
통신은 ctl.online(OnlineService)이 스레드에서 하고, 결과가 오면 이 창이 다시 그립니다."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ssalmeok.ui.theme.consts import FARM_ANIMAL, SOCIAL_LIST_H, SOCIAL_TABS
from ssalmeok.ui.theme.images import crop_pixmap
from ssalmeok.ui.widgets.common import ClickCard, button, clear, label, set_tip
from ssalmeok.ui.widgets.nickname import NicknameEdit
from ssalmeok.ui.widgets.popup import PopupWindow, modal_active
from ssalmeok.ui.widgets.rows import RowsMixin
from ssalmeok.ui.widgets.dialog import confirm
from ssalmeok.ui.windows.account import warn_row
from ssalmeok.view.online import (PERIOD_EMPTY, PERIOD_TABS, SEASON, TOTAL, animal_name, back_button_text,
                                  farm_lines, flag_texts, has_back, kst_today, my_periods_text, period_cells, period_head,
                                  period_range, rank_cells, season_head)
from ssalmeok.view.mypage import crop_label, other_animal_head, other_farm

SCOPES = (("all", "전체"), ("friends", "친구"))


class SocialWindow(RowsMixin, PopupWindow):
    KINDS = frozenset({"online"})

    def __init__(self, win):
        super().__init__(win, "친구·순위", "socialwin")
        self.svc = self.ctl.online
        self.tab = 0
        self.scope = "all"
        self.period = TOTAL             # 순위 기간: 'total'(누적) / 'season' / 'day' / 'week' / 'month' (저장하지 않음)
        self.back = 0                   # 기간 순위: 0 = 이번, 1 = 지난번
        self.user = None                # 이 자료를 받은 사용자 (로그인이 바뀌면 다 버림)
        self.ranks = {}                 # scope -> 순위 줄 목록 (누적)
        self.periods = {}               # (scope, period, back) -> 기간 순위 줄 목록
        self.mine = None                # 내 오늘·이번 주·이번 달 친 수 (Social.my_periods), 못 받았으면 None
        self.season = None              # 지금 시즌 (Social.current_season), 못 받았으면 None
        self.friends = None             # {"friends", "incoming", "outgoing"}
        self.results = None             # 찾기 결과
        self.search_text = ""
        self.farm = None                # 보고 있는 농장: {"user_id", "nickname", "data"}
        self.msg = ""                   # 마지막 결과·오류 안내
        self.loading = set()            # 받는 중인 것: 'all' / 'friends' / 'list' / 'search' / 'farm' / 'mine' / 기간 순위 키
        self.search_edit = None
        self.tab_btns = self.make_tabs(SOCIAL_TABS, self.select_tab)
        self.scroll = self.make_scroll(SOCIAL_LIST_H)
        self.outer.addWidget(self.scroll)
        self.style_tabs()
        self.refresh()

    # ----- 탭 -----
    def style_tabs(self):
        for i, b in enumerate(self.tab_btns):
            b.setChecked(i == self.tab)

    def select_tab(self, i):
        self.tab = i
        self.msg = ""
        self.style_tabs()
        self.reload()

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
            self.ranks, self.friends, self.results, self.farm = {}, None, None, None
            self.periods, self.mine, self.season = {}, None, None
            self.loading.clear()

    def reload(self):
        """지금 탭의 자료를 서버에서 다시 받습니다 (창을 열 때, 탭을 바꿀 때). 매크로 의심 표시도 이때 다시 읽습니다."""
        self._check_user()
        if self.ready():
            self.svc.refresh_flag()
            if self.tab == 0:
                self.load_list(mine=True)
            self.load_friends()
        self.refresh()

    def load_list(self, mine=False):
        """순위 탭에서 지금 고른 기간·범위의 순위를 받습니다. 기간 순위면 내 기록 줄도 (mine 이거나 아직 없을 때)"""
        if self.period == TOTAL:
            self.load_ranks(self.scope)
            return
        if self.period == SEASON:                   # 이번 시즌: 시즌 이름·시작일 (창을 열 때 또는 아직 없을 때)
            self.back = 0
            self.load_period(self.scope, SEASON, 0)
            if mine or self.season is None:
                self.load_season()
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

    def load_season(self):
        social = self.svc.social

        def done(season, err):
            if not err:
                self.season = season
        self._get("season", social.current_season, done, quiet=True)

    def load_friends(self):
        social = self.svc.social

        def done(lists, err):
            if not err:
                self.friends = lists
        self._get("list", social.my_friends, done)

    def search(self):
        q = self.search_text.strip()
        if not q:
            self.results = None
            self.refresh()
            return
        social = self.svc.social

        def done(rows, err):
            self.results = None if err else (rows or [])
        self._get("search", lambda: social.find_profiles(q), done)

    def show_farm(self, user_id, nickname):
        social = self.svc.social
        self.msg = ""

        def done(data, err):
            if err:
                self.farm = None
                return
            self.farm = {"user_id": user_id, "nickname": nickname, "data": data}
        self._get("farm", lambda: social.friend_farm(user_id), done)

    def close_farm(self):
        self.farm = None
        self.refresh()

    def _act(self, work, ok_msg):
        """친구 요청·수락·거절·취소·끊기: 한 뒤 목록을 다시 받음"""
        def done(res, err):
            if not err:
                self.msg = ok_msg(res) if callable(ok_msg) else ok_msg
                self.load_friends()
                if self.tab == 0:
                    self.load_list()
        self._get(f"act-{id(work)}", work, done)

    def send_request(self, user_id):
        social = self.svc.social
        self._act(lambda: social.send_friend_request(user_id),
                  lambda row: "친구가 됐어요." if isinstance(row, dict) and row.get("status") == "accepted"
                  else "친구 요청을 보냈어요.")

    def respond(self, request_id, accept):
        social = self.svc.social
        self._act(lambda: social.respond_friend_request(request_id, accept), "친구가 됐어요." if accept else "요청을 거절했어요.")

    def cancel_request(self, user_id):
        social = self.svc.social
        self._act(lambda: social.remove_friend(user_id), "보낸 요청을 취소했어요.")

    def remove_friend(self, user_id, nickname):
        if not confirm(self, "친구 끊기", f"{nickname}님과 친구를 끊을까요?", "끊기", danger=True):
            return
        social = self.svc.social
        if self.farm and self.farm["user_id"] == user_id:
            self.farm = None
        self._act(lambda: social.remove_friend(user_id), "친구를 끊었어요.")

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
        focus = self.search_edit is not None and self.search_edit.hasFocus()
        self.search_edit = None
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
            (self.fill_ranks if self.tab == 0 else self.fill_friends)(lay)
        lay.addStretch(1)
        self.swap(self.scroll, content)
        if focus and self.search_edit is not None:
            self.search_edit.setFocus()
            self.search_edit.setCursorPosition(len(self.search_text))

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
            self.text_block(ml, "닉네임을 먼저 정해 주세요", "계정 창에서 닉네임을 정하면 친구와 순위를 볼 수 있어요.")
        else:
            self.text_block(ml, "로그인이 필요해요", "로그인하면 친구를 맺고, 순위표에서 다른 사람과 비교할 수 있어요.")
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
        """위 두 줄: 기간 (누적 / 이번 시즌 / 오늘 / 이번 주 / 이번 달), 그 아래 전체 / 친구와 [새로 고침]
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
                      else "아직 친구가 없어요. 친구 탭에서 닉네임으로 찾아 친구 요청을 보내 보세요.")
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
        """이번 시즌·오늘·이번 주·이번 달 순위 (그 기간에 친 수)"""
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
        if self.period == SEASON:
            d_from = next((r.get("d_from") for r in rows or [] if r.get("d_from")), None)
            il.addWidget(label(season_head(self.season, d_from), "tbold"))
        else:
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
        gl.addWidget(label(nick + (" (나)" if mine else ""), "tbold"), 0, 1)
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
        gl.addWidget(label(nick + (" (나)" if mine else ""), "tbold"), 0, 1)
        gl.addWidget(label(lv, "lsub", Qt.AlignRight | Qt.AlignVCenter, 56), 0, 2)
        gl.addWidget(label(presses, "lgold", Qt.AlignRight | Qt.AlignVCenter, 110), 0, 3)
        gl.setColumnStretch(1, 1)
        lay.addWidget(row)

    def row_frame(self, r, mine, friend):
        """순위 한 줄의 틀 (내 줄 강조, 나·친구면 눌러서 농장 보기)"""
        row = ClickCard(clickable=mine or friend)
        if mine:
            row.setProperty("me", "true")
        gl = QGridLayout(row)
        gl.setContentsMargins(12, 6, 12, 6)
        gl.setHorizontalSpacing(10)
        uid, name = r.get("user_id"), r.get("nickname") or ""
        if mine or friend:
            set_tip(row, "눌러서 농장 보기")
            row.clicked.connect(lambda: self.show_farm(uid, name))
        else:
            set_tip(row, "친구가 되면 농장을 볼 수 있어요")
            row.setCursor(Qt.ArrowCursor)
        return row, gl

    def note(self, lay, text):
        lb = label(text, "lsub")
        lb.setWordWrap(True)
        lay.addWidget(lb)

    def fill_friends(self, lay):
        # 찾기
        self.section(lay, "친구 찾기")
        box = clear(QWidget())
        hl = QHBoxLayout(box)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(6)
        # 치면 맞는 닉네임을 보여 주고(나는 뺌, 이미 친구면 '친구'), 고르면 바로 찾음
        ed = NicknameEdit(self.svc, self.search_text, "닉네임 앞부분", context=self.friend_state, include_self=False)
        ed.textChanged.connect(self._typed)
        ed.picked.connect(self._picked)
        ed.returnPressed.connect(self.search)
        hl.addWidget(ed, 1)
        hl.addWidget(button("찾기", "buy", lambda _=False: self.search()))
        lay.addWidget(box)
        self.search_edit = ed
        if "search" in self.loading:
            self.note(lay, "찾는 중...")
        elif self.results is not None:
            if not self.results:
                self.note(lay, "그 닉네임으로 시작하는 사람이 없어요.")
            lists = self.friends or {}
            known = {f["user_id"]: k for k in ("friends", "incoming", "outgoing") for f in lists.get(k, [])}
            for p in self.results:
                uid = p.get("user_id")
                state = known.get(uid)
                ml, rl = self.card(lay)
                self.text_block(ml, p.get("nickname") or "?", "")
                if state == "friends":
                    rl.addWidget(label("친구", "hot9"), 0, Qt.AlignRight)
                elif state == "outgoing":
                    rl.addWidget(label("요청 보냄", "lack"), 0, Qt.AlignRight)
                elif state == "incoming":
                    rl.addWidget(button("수락", "buy", lambda _=False, u=uid: self.send_request(u)), 0, Qt.AlignRight)
                else:
                    rl.addWidget(button("친구 요청", "buy", lambda _=False, u=uid: self.send_request(u)), 0, Qt.AlignRight)
        lists = self.friends
        if lists is None:
            self.note(lay, "불러오는 중..." if "list" in self.loading else "친구 목록을 불러오지 못했어요.")
            return
        if lists["incoming"]:
            self.section(lay, f"받은 요청 {len(lists['incoming'])}")
            for f in lists["incoming"]:
                ml, rl = self.card(lay)
                self.text_block(ml, f["nickname"] or "?", "친구가 되고 싶어 해요")
                btns = clear(QWidget())
                bl = QHBoxLayout(btns)
                bl.setContentsMargins(0, 0, 0, 0)
                bl.setSpacing(4)
                bl.addWidget(button("수락", "buy", lambda _=False, i=f["id"]: self.respond(i, True)))
                bl.addWidget(button("거절", "ghost", lambda _=False, i=f["id"]: self.respond(i, False)))
                rl.addWidget(btns, 0, Qt.AlignRight)
        if lists["outgoing"]:
            self.section(lay, f"보낸 요청 {len(lists['outgoing'])}")
            for f in lists["outgoing"]:
                ml, rl = self.card(lay)
                self.text_block(ml, f["nickname"] or "?", "상대가 수락하면 친구가 돼요")
                rl.addWidget(button("취소", "ghost", lambda _=False, u=f["user_id"]: self.cancel_request(u)),
                             0, Qt.AlignRight)
        self.section(lay, f"친구 {len(lists['friends'])}")
        if not lists["friends"]:
            self.note(lay, "아직 친구가 없어요. 위에서 닉네임으로 찾아 친구 요청을 보내 보세요.")
        for f in lists["friends"]:
            ml, rl = self.card(lay)
            self.text_block(ml, f["nickname"] or "?", "")
            btns = clear(QWidget())
            bl = QHBoxLayout(btns)
            bl.setContentsMargins(0, 0, 0, 0)
            bl.setSpacing(4)
            bl.addWidget(button("농장 보기", "buy", lambda _=False, u=f["user_id"], n=f["nickname"]: self.show_farm(u, n)))
            bl.addWidget(button("끊기", "ghost", lambda _=False, u=f["user_id"], n=f["nickname"]: self.remove_friend(u, n)))
            rl.addWidget(btns, 0, Qt.AlignRight)

    def _typed(self, text):
        self.search_text = text

    def _picked(self, name):
        self.search_text = name
        self.search()

    def friend_state(self, row):
        """자동완성 줄 옆에 붙일 글: 이미 친구 / 요청을 보냄 / 받은 요청이면 그것, 아니면 '' (권한이 보임)"""
        lists = self.friends or {}
        for key, text in (("friends", "친구"), ("outgoing", "요청 보냄"), ("incoming", "받은 요청")):
            if any(f.get("user_id") == row.get("user_id") for f in lists.get(key, [])):
                return text
        return ""

    # ----- 농장 요약 -----
    def animal_picture(self, aid):
        """동물 그림 한 장 (서 있는 첫 장, FARM_ANIMAL 크기). 없으면 None"""
        try:
            assets = self.win.assets
            frames = assets.frames(aid, "idle", False) or assets.frames(aid, "walk", False)
        except Exception:
            frames = None
        if not frames:
            return None
        return frames[0].scaled(FARM_ANIMAL, FARM_ANIMAL, Qt.KeepAspectRatio, Qt.FastTransformation)

    def fill_farm(self, lay):
        if "farm" in self.loading:
            self.note(lay, "농장을 불러오는 중...")
            return
        f = self.farm
        if f is None:
            return
        fr = QFrame()
        fr.setObjectName("infobox")
        vl = QVBoxLayout(fr)
        vl.setContentsMargins(12, 10, 12, 10)
        vl.setSpacing(4)
        head = clear(QWidget())
        hl = QHBoxLayout(head)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.addWidget(label(f"{f['nickname'] or '?'}님의 농장", "rname"))
        hl.addStretch(1)
        hl.addWidget(button("닫기", "ghost", lambda _=False: self.close_farm()))
        vl.addWidget(head)
        data = f["data"]
        if not data:
            vl.addWidget(label("아직 서버에 올린 기록이 없어요.", "lsub"))
            lay.addWidget(fr)
            return
        info = clear(QWidget())
        gl = QGridLayout(info)
        gl.setContentsMargins(0, 0, 0, 0)
        gl.setHorizontalSpacing(12)
        for i, (name, value) in enumerate(farm_lines(data)):
            gl.addWidget(label(name, "lsub"), i // 2, (i % 2) * 2)
            gl.addWidget(label(value, "ltext"), i // 2, (i % 2) * 2 + 1)
        vl.addWidget(info)
        show = other_farm(data)             # 대표 작물·동물 (대표를 정하지 않았으면 동물 앞 5마리, 이슈 #156)
        if show["crop"]:
            row = clear(QWidget())
            rl = QHBoxLayout(row)
            rl.setContentsMargins(0, 4, 0, 0)
            rl.setSpacing(6)
            rl.addWidget(label("대표 작물", "lsub"))
            pm = crop_pixmap(show["crop"], 3, FARM_ANIMAL)
            if pm is not None:
                pic = clear(QLabel())
                pic.setPixmap(pm)
                pic.setFixedSize(FARM_ANIMAL + 4, FARM_ANIMAL + 4)
                pic.setAlignment(Qt.AlignCenter)
                rl.addWidget(pic)
            rl.addWidget(label(crop_label(show["crop"], show["crop_level"]), "ltext"))
            rl.addStretch(1)
            vl.addWidget(row)
        animals = show["animals"]
        if animals:
            grid = clear(QWidget())
            ag = QHBoxLayout(grid)
            ag.setContentsMargins(0, 4, 0, 0)
            ag.setSpacing(4)
            ag.addWidget(label(other_animal_head(show), "lsub"))
            for aid in animals:
                pm = self.animal_picture(aid)
                if pm is not None:
                    pic = QLabel()
                    pic.setObjectName("clear")
                    pic.setPixmap(pm)
                    pic.setFixedSize(FARM_ANIMAL + 4, FARM_ANIMAL + 4)
                    pic.setAlignment(Qt.AlignCenter)
                else:
                    pic = label(animal_name(aid), "tiny")
                set_tip(pic, animal_name(aid))
                ag.addWidget(pic)
            ag.addStretch(1)
            vl.addWidget(grid)
        lay.addWidget(fr)
