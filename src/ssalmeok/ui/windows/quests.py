"""쌀먹 Qt - 퀘스트 창 (QuestWindow, 대메뉴 '도전과제'). 일일 퀘스트·도전과제의 진행도와 [수령] (이슈 #160·#161).
- 탭: 일일 / 주간(준비 중) / 도전과제 (ui/theme/consts.py 의 QUEST_TABS, 번호는 QUEST_TABS.index(...)).
  지금 받을 수 있는 줄 수가 탭 안에 숫자 뱃지로 보임 (이슈 #324, 0이면 없음. 로그인 전·같이 치는 기기에서는 없음).
- 줄: '로그인하기 (0/1)'  [수령] 보석 1개 / '동물 모으기(2) (10/20)' [수령] 보석 5개. 받았으면 '받음', 도전과제를 끝까지 받았으면 '완료'.
  다 하지 않은 줄의 [수령]은 흐리게 막힘. 맨 위 고정 줄에 상태 글('받는 중…'·받은 결과)과 [모두 받기](그 탭의 것만,
  받을 것이 없거나 받는 중이면 흐리게)가 늘 같은 자리에 있어 받는 동안 줄이 흔들리지 않음 (이슈 #200).
- 로그인하지 않았으면 진행도는 그대로 보이고 [수령] 대신 [로그인] (계정 창). 받은 결과·받지 못한 까닭은 맨 위 고정 줄(줄이 없는 탭은 맨 위 안내 줄).
- 같이 치는 기기에서도 [수령]은 눌리고, 누르면 Controller.blocked_now 가 [여기를 주 기기로] 상자를 띄웁니다 (우편함과 같음).
- 세트 도전과제(이슈 #262, 도전과제 탭 맨 위): '무릉도원 모으기 (6/9)', 아래에 모을 것 요약과 [아이템 보기]. 누르면 줄 아래에 아이템 칸이
  펼쳐짐 (가진 것은 강조 테두리, 없는 것은 흐린 그림, 말풍선에 얻는 곳). 펼친 것은 창이 켜 있는 동안 기억합니다.
받은 기록 읽기·받기는 모두 ctl.quest (ui/quest.py 의 QuestService), 글자는 view/quests.py. 창을 열 때마다 받은 기록을 다시 읽습니다."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QGraphicsOpacityEffect, QGridLayout, QHBoxLayout, QVBoxLayout, QWidget

from ssalmeok.core.balance.cosmetics import SKIN_BY_ID
from ssalmeok.ui.main.animals import AnimalStills
from ssalmeok.ui.theme.consts import COLL_BOX, COLL_COLS, COLL_IMG, QUEST_LIST_H, QUEST_TABS
from ssalmeok.ui.theme.style import skin_colors
from ssalmeok.ui.widgets.common import ClickCard, MoneyBox, button, clear, label, set_tip
from ssalmeok.ui.widgets.count_badge import CountBadge
from ssalmeok.ui.widgets.popup import PopupWindow, modal_active
from ssalmeok.ui.widgets.rows import RowsMixin
from ssalmeok.ui.widgets.spinner import ThumbSlot
from ssalmeok.ui.windows.content.previews import skin_thumb
from ssalmeok.ui.windows.mypage_dex import item_picture
from ssalmeok.view import quests as V

DAILY_TAB = QUEST_TABS.index("일일")
WEEKLY_TAB = QUEST_TABS.index("주간")
ACH_TAB = QUEST_TABS.index("도전과제")
SET_REWARD_W = 150                                  # 세트 줄의 보상 글 최대 폭


class QuestWindow(RowsMixin, PopupWindow):
    KINDS = frozenset({"money", "online", "animals", "cosmetics", "crops"})    # 진행도는 농장 값에서 셈

    def __init__(self, win):
        super().__init__(win, "도전과제", "questwin")
        self.quest = self.ctl.start_quest()
        self.quest.changed.connect(self.refresh_list)
        self.tab = DAILY_TAB
        self.opened = set()                         # 아이템을 펼친 세트 도전과제 id (창이 켜 있는 동안만)
        self.stills = AnimalStills(win.assets)
        self.head_lay.setContentsMargins(14, 12, 10, 8)
        self.gem_box = MoneyBox("gem", "gem")
        self.add_head_widget(self.gem_box)
        self.tab_btns = self.make_tabs(QUEST_TABS, self.select_tab)
        self.badges = [CountBadge(b) for b in self.tab_btns]
        self.counts = None                          # 탭마다 받을 수 있는 수 (view 가 채움)
        self.scroll = self.make_scroll(QUEST_LIST_H)
        self.outer.addWidget(self.scroll)
        self.style_tabs()
        self.refresh_list()

    def drag_bottom(self):
        return self.scroll.y()

    def reload(self):
        """창을 열 때: 날짜가 지났으면 일일 카운터를 새로 세고 받은 기록을 다시 읽음"""
        self.quest.open()
        self.refresh_list()

    # ----- 탭 -----
    def style_tabs(self):
        for i, b in enumerate(self.tab_btns):
            b.setChecked(i == self.tab)
        self._badged = None                         # 고른 탭은 굵은 글씨라 뱃지 폭을 다시 잼

    def sync_badges(self):
        if self.counts != self._badged:
            self._badged = self.counts
            for badge, n in zip(self.badges, self.counts):
                badge.set_count(n)

    def select_tab(self, i):
        if i != self.tab:
            self.tab = i
            self.scroll.verticalScrollBar().setValue(0)
        self.style_tabs()
        self.refresh_list()

    def on_changed(self, kinds):
        if "all" in kinds:                          # 콘텐츠·동물 표가 바뀜: 이름·그림을 다시
            self.stills.clear()
            self._shown = None
        self.refresh_list()

    def toggle_set(self, sid):
        """세트 줄의 [아이템 보기] / [접기]"""
        self.opened ^= {sid}
        self.refresh_list()

    # ----- 그리기 -----
    def view(self):
        """지금 보일 내용 (같으면 다시 만들지 않음): (탭, 위 안내, 받은 결과 안내, 받는 중, 로그인 버튼을 보일지, 줄들, 보석,
        세트 {id: (모을 것 요약, 펼쳤으면 ((종류, id, 가졌는지), ...) 아니면 None)})"""
        q = self.quest
        if not q.logged_in():
            note = V.LOGIN_HINT
        elif q.helping():
            note = V.HELPER
        elif q.missing:
            note = V.MISSING
        elif not q.loaded():
            note = V.LOADING
        else:
            note = ""
        daily, ach = q.lines()
        self.counts = V.tab_counts(daily, ach, q.helping())
        rows = () if self.tab == WEEKLY_TAB else tuple(daily if self.tab == DAILY_TAB else ach)
        sets = {}
        for line in q.cfg.get("sets", []) if self.tab == ACH_TAB else []:
            cells = None
            if line["id"] in self.opened:
                cells = tuple((it["kind"], it["id"], it["owned"]) for it in q.set_need(line["id"]))
            sets[line["id"]] = (V.need_text(line["need"], line["count"]), cells)
        return (self.tab, note, q.notice, q.busy, q.can_login() and not q.logged_in(), rows, self.game.gems, sets)

    def refresh_list(self):
        """보일 내용이 바뀌었을 때만 목록을 다시 만듦 (키를 칠 때마다 오는 money 바뀜에 버튼을 새로 만들면 [수령]이 눌리지 않음, 이슈 #98)"""
        if modal_active():
            self.defer({"all"})
            return
        self.take_pending()
        view = self.view()
        self.sync_badges()
        self.gem_box.set_amount(self.game.gems)
        if view == getattr(self, "_shown", None):
            return
        self._shown = view
        tab, note, notice, busy, login, rows, _gems, sets = view
        self._heights = self.heights()
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(12, 4, 12, 12)
        lay.setSpacing(8)

        def text(t, obj="lsub"):
            lb = label(t, obj)
            lb.setWordWrap(True)
            lay.addWidget(lb)

        has_rows = tab != WEEKLY_TAB and bool(rows)
        if notice and not has_rows:                 # 줄이 있는 탭은 아래 고정 줄(action_bar)에 보임
            text(notice, "lhot")
        if note:
            text(note)
        if login:
            lay.addWidget(button("계정 창 열기", "ghost", lambda _=False: self.win.open_account()), 0, Qt.AlignLeft)
        if tab == WEEKLY_TAB:
            text(V.WEEKLY_SOON)
        elif not rows:
            text(V.EMPTY)
        else:
            self.action_bar(lay, notice, busy, V.total_ready(rows) > 0)
            for row in rows:
                desc, cells = sets.get(row[0], (None, None)) if tab == ACH_TAB else (None, None)
                self.add_row(lay, row, busy, desc, cells is not None)
                if cells:
                    self.add_cells(lay, cells)
            text(V.DAILY_HINT if tab == DAILY_TAB else V.ACH_HINT, "tiny")
        lay.addStretch(1)
        self.swap(self.scroll, content)

    def action_bar(self, lay, notice, busy, ready):
        """목록 맨 위 고정 줄: 왼쪽 상태 글('받는 중…' / 받은 결과·받지 못한 까닭), 오른쪽 [모두 받기].
        받는 중·받은 뒤에도 위젯이 들고 나지 않고 높이가 그대로라 아래 줄과 버튼이 흔들리지 않습니다 (이슈 #200).
        [모두 받기]는 늘 같은 자리에 있고, 받을 것이 없거나 받는 중이면 흐리게 막힘."""
        bar = clear(QWidget())
        bar.setObjectName("questbar")
        hl = QHBoxLayout(bar)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(8)
        status = label(V.BUSY if busy else notice, "lhot" if notice and not busy else "lsub")
        status.setWordWrap(True)
        status.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        hl.addWidget(status, 1)
        b = button(V.CLAIM_ALL, "buy", lambda _=False: self.claim_all())
        b.setEnabled(ready and not busy)
        hl.addWidget(b, 0, Qt.AlignVCenter)
        bar.setMinimumHeight(self._heights[0])
        lay.addWidget(bar)

    def heights(self):
        """(고정 줄 높이, 버튼 높이). 고정 줄은 상태 글 두 줄과 [모두 받기] 중 큰 쪽 (스킨·글꼴 스타일시트를 물려받은 크기로 잼)"""
        def measure(w, size):
            w.hide()                                # 재기만 하고 보이지 않음
            w.setParent(self)                       # 스타일시트를 물려받아 크기를 재려고 (make_tabs 와 같음)
            w.ensurePolished()
            h = size(w)
            w.deleteLater()
            return h

        def two_lines(w):
            return w.fontMetrics().lineSpacing() * 2 + 4

        btn = measure(button(V.CLAIM, "buy", lambda _=False: None), lambda w: w.sizeHint().height())
        lines = [measure(label("가", obj), two_lines) for obj in ("lsub", "lhot")]
        return max(lines + [btn]), btn

    def add_cells(self, lay, cells):
        """펼친 세트의 아이템 칸들 (도감 칸과 같은 모양). 없는 것도 무엇인지 보이게 그림을 흐리게만 함"""
        fr = QFrame()
        fr.setObjectName("shoprow")
        grid = QGridLayout(fr)
        grid.setContentsMargins(8, 10, 8, 10)
        grid.setHorizontalSpacing(4)
        grid.setVerticalSpacing(8)
        for i, (kind, iid, owned) in enumerate(cells):
            grid.addWidget(self.need_cell(kind, iid, owned), i // COLL_COLS, i % COLL_COLS, Qt.AlignTop | Qt.AlignHCenter)
        for col in range(COLL_COLS):
            grid.setColumnStretch(col, 1)
        lay.addWidget(fr)

    def need_cell(self, kind, iid, owned):
        name, tip = V.need_cell({"kind": kind, "id": iid, "owned": owned})
        holder = clear(QWidget())
        vl = QVBoxLayout(holder)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(2)
        box = ClickCard("dexbox", None, clickable=False)
        box.setProperty("on", "true" if owned else "false")
        box.setFixedSize(COLL_BOX, COLL_BOX)
        bl = QVBoxLayout(box)
        bl.setContentsMargins(0, 0, 0, 0)
        pic = clear(ThumbSlot(COLL_IMG, COLL_IMG))
        pm = item_picture(self.stills, kind, iid, pic.done)
        if pm is None and kind == "skin" and iid in SKIN_BY_ID:     # 배경 그림이 없는 색상 스킨: 색으로 그린 작은 화면
            pm = skin_thumb(skin_colors(iid), None, COLL_IMG, COLL_IMG)
        if kind == "frame" and pm is not None and pm.height() > COLL_IMG:      # 테두리 도감 그림(64px): 도감 칸과 같이 크기 그대로
            pic.setFixedSize(pm.size())
        pic.fill(pm)
        if not owned:
            dim = QGraphicsOpacityEffect(pic)
            dim.setOpacity(0.35)
            pic.setGraphicsEffect(dim)
        bl.addWidget(pic, 0, Qt.AlignCenter)
        set_tip(box, tip)
        vl.addWidget(box, 0, Qt.AlignHCenter)
        text = label(name, "dexname" if owned else "rdesc", Qt.AlignCenter)
        text.setFixedWidth(COLL_BOX)                # 긴 이름도 칸 폭을 넘지 않게 (말풍선에 전체)
        vl.addWidget(text, 0, Qt.AlignHCenter)
        return holder

    def add_row(self, lay, row, busy, desc=None, opened=False):
        """한 줄. desc 를 주면 세트 줄: 제목 아래에 모을 것 요약과 [아이템 보기]/[접기]"""
        qid, title, reward, state = row
        ml, rl = self.card(lay)
        self.text_block(ml, title, desc)
        if desc is not None:
            b = button(V.SET_CLOSE if opened else V.SET_OPEN, "ghost", lambda _=False, i=qid: self.toggle_set(i))
            b.setProperty("set_id", qid)
            ml.addWidget(b, 0, Qt.AlignLeft)
        box = clear(QWidget())
        hl = QHBoxLayout(box)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(8)
        box.setMinimumHeight(self._heights[1])      # '받음'·'완료' 글로 바뀌어도 [수령] 버튼 높이 그대로 (이슈 #200)
        if state == V.CLAIMED:
            hl.addWidget(label(V.CLAIMED_TEXT, "lsub"))
        elif state == V.DONE:
            hl.addWidget(label(V.DONE_TEXT, "lsub"))
        elif state == V.LOGIN:
            hl.addWidget(button(V.LOGIN_BUTTON, "ghost", lambda _=False: self.win.open_account()))
        else:
            b = button(V.CLAIM, "buy", lambda _=False, i=qid: self.claim_one(i))
            b.setEnabled(state == V.READY and not busy)
            b.setProperty("quest_id", qid)
            hl.addWidget(b)
        pay = label(reward, "lsub")
        if desc is not None:                        # 세트는 보상 물건이 여럿일 수 있어 줄을 바꿈 (왼쪽 글이 눌리지 않게)
            pay.setWordWrap(True)
            pay.setFixedWidth(min(SET_REWARD_W, pay.sizeHint().width()))
        hl.addWidget(pay)
        rl.addWidget(box, 0, Qt.AlignRight)

    # ----- 받기 -----
    def claim_one(self, qid):
        if self.tab == ACH_TAB:
            return self.quest.claim(daily=[], ach=[qid])
        return self.quest.claim(daily=[qid], ach=[])

    def claim_all(self):
        """[모두 받기]: 보고 있는 탭의 받을 것 전부 (한 번의 quest_claim). 도전과제는 과제마다 쌓인 단계를 모두 (이슈 #207)"""
        d, a = self.quest.ready()
        if self.tab == ACH_TAB:
            return self.quest.claim(daily=[], ach=a, whole=True)
        return self.quest.claim(daily=d, ach=[])
