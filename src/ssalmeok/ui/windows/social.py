"""쌀먹 Qt - 친구·순위 창. 탭 두 개:
- 순위: 전체 / 친구 순위표 (순위, 닉네임, 레벨, 총 입력, 동물 수). 내 줄은 강조. 줄을 누르면 그 사람의 농장 요약
- 친구: 닉네임으로 찾아 친구 요청, 받은 요청 수락·거절, 보낸 요청 취소, 친구 목록(농장 보기, 끊기)
농장 요약은 레벨·총 입력·스킨과 가진 동물 그림(그림이 없으면 이름)입니다. 로그인하지 않았으면 계정 창을 여는 버튼만 보입니다.
서버가 '매크로 의심' 표시를 했으면(svc.flagged) 순위 탭의 순위표 위에 빨간 안내 한 줄을 보여 줍니다.
통신은 ctl.online(OnlineService)이 스레드에서 하고, 결과가 오면 이 창이 다시 그립니다."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QVBoxLayout, QWidget

from ssalmeok.ui.theme.consts import FARM_ANIMAL, SOCIAL_LIST_H, SOCIAL_TABS
from ssalmeok.ui.widgets.common import button, clear, label, set_tip
from ssalmeok.ui.widgets.popup import PopupWindow, modal, modal_active
from ssalmeok.ui.widgets.rows import RowsMixin
from ssalmeok.ui.windows.account import warn_row
from ssalmeok.view.online import FLAG_RANK_NOTE, animal_name, farm_lines, rank_cells

SCOPES = (("all", "전체"), ("friends", "친구"))
FARM_ANIMALS_MAX = 40           # 농장 요약에 보여 줄 동물 수


class ClickRow(QFrame):
    """누를 수 있는 카드 줄 (거의 안 움직이고 떼면 clicked)"""
    clicked = Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName("shoprow")
        self.setCursor(Qt.PointingHandCursor)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            e.accept()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()


class SocialWindow(RowsMixin, PopupWindow):
    KINDS = frozenset({"online"})

    def __init__(self, win):
        super().__init__(win, "친구·순위", "socialwin")
        self.svc = self.ctl.online
        self.tab = 0
        self.scope = "all"
        self.user = None                # 이 자료를 받은 사용자 (로그인이 바뀌면 다 버림)
        self.ranks = {}                 # scope -> 순위 줄 목록
        self.friends = None             # {"friends", "incoming", "outgoing"}
        self.results = None             # 찾기 결과
        self.search_text = ""
        self.farm = None                # 보고 있는 농장: {"user_id", "nickname", "data"}
        self.msg = ""                   # 마지막 결과·오류 안내
        self.loading = set()            # 받는 중인 것: 'all' / 'friends' / 'list' / 'search' / 'farm'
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

    # ----- 받기 -----
    def ready(self):
        svc = self.svc
        return svc is not None and svc.enabled and svc.logged_in and svc.profile is not None

    def _check_user(self):
        uid = self.svc.auth.user_id if self.svc is not None else None
        if uid != self.user:
            self.user = uid
            self.ranks, self.friends, self.results, self.farm = {}, None, None, None
            self.loading.clear()

    def reload(self):
        """지금 탭의 자료를 서버에서 다시 받습니다 (창을 열 때, 탭을 바꿀 때). 매크로 의심 표시도 이때 다시 읽습니다."""
        self._check_user()
        if self.ready():
            self.svc.refresh_flag()
            if self.tab == 0:
                self.load_ranks(self.scope)
            self.load_friends()
        self.refresh()

    def _get(self, key, work, done):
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

    def load_ranks(self, scope):
        social = self.svc.social

        def done(rows, err):
            if not err:
                self.ranks[scope] = rows or []
        self._get(scope, lambda: social.leaderboard(scope), done)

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
                    self.load_ranks(self.scope)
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
        box = QMessageBox(self)
        box.setWindowTitle("친구 끊기")
        box.setText(f"{nickname}님과 친구를 끊을까요?")
        box.setIcon(QMessageBox.Question)
        yb = box.addButton("끊기", QMessageBox.YesRole)
        nb = box.addButton("취소", QMessageBox.NoRole)
        box.setDefaultButton(nb)
        with modal():
            box.exec()
        if box.clickedButton() is not yb:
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

    def fill_ranks(self, lay):
        bar = clear(QWidget())
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(4)
        for scope, name in SCOPES:
            b = button(name, "tab", lambda _=False, s=scope: self.set_scope(s))
            b.setCheckable(True)
            b.setChecked(scope == self.scope)
            bl.addWidget(b)
        bl.addStretch(1)
        bl.addWidget(button("새로 고침", "ghost", lambda _=False: self.reload()))
        lay.addWidget(bar)
        if self.svc.flagged:
            lay.addWidget(warn_row(self.ctl, FLAG_RANK_NOTE))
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

    def rank_row(self, lay, r, mine, friend):
        row = ClickRow()
        if mine:
            row.setProperty("me", "true")
        gl = QGridLayout(row)
        gl.setContentsMargins(12, 6, 12, 6)
        gl.setHorizontalSpacing(10)
        rank, nick, lv, total, animals = rank_cells(r)
        gl.addWidget(label(rank, "lhot", Qt.AlignRight | Qt.AlignVCenter, 28), 0, 0)
        gl.addWidget(label(nick + (" (나)" if mine else ""), "tbold"), 0, 1)
        gl.addWidget(label(lv, "ltext", Qt.AlignRight | Qt.AlignVCenter, 56), 0, 2)
        gl.addWidget(label(total, "lgold", Qt.AlignRight | Qt.AlignVCenter, 90), 0, 3)
        gl.addWidget(label(animals, "lsub", Qt.AlignRight | Qt.AlignVCenter, 60), 0, 4)
        gl.setColumnStretch(1, 1)
        uid, name = r.get("user_id"), r.get("nickname") or ""
        if mine or friend:
            set_tip(row, "눌러서 농장 보기")
            row.clicked.connect(lambda: self.show_farm(uid, name))
        else:
            set_tip(row, "친구가 되면 농장을 볼 수 있어요")
            row.setCursor(Qt.ArrowCursor)
        lay.addWidget(row)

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
        ed = QLineEdit(self.search_text)
        ed.setPlaceholderText("닉네임 앞부분")
        ed.textChanged.connect(self._typed)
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
        animals = [a for a in (data.get("animals") or []) if isinstance(a, str)][:FARM_ANIMALS_MAX]
        if animals:
            grid = clear(QWidget())
            ag = QGridLayout(grid)
            ag.setContentsMargins(0, 4, 0, 0)
            ag.setSpacing(4)
            cols = 10
            for i, aid in enumerate(animals):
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
                ag.addWidget(pic, i // cols, i % cols)
            ag.setColumnStretch(cols, 1)
            vl.addWidget(grid)
        lay.addWidget(fr)
