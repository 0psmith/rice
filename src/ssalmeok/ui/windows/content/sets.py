"""쌀먹 Qt - 콘텐츠 관리 창의 '도전과제' 탭 (이슈 #262): 정한 아이템을 모으면 보상을 주는 세트 도전과제의 목록과 편집기.
설계: docs/plans/2026-12-17-세트-도전과제.md. 글자·규칙은 view/sets_admin.py, 서버 일은 net/admin.py 의 Admin(sets·save_set·delete_set).

- 목록: 이름(숨김 표시), 모을 것 요약, 보상, 받은 사람 수와 [고치기] / [숨기기](다시 보이기) / [삭제](확인 상자).
- 편집기: 이름, 모을 것(이름·코드로 찾아 더하기), 필요 수, 보상(보석, 아이템). 고칠 때마다 검사해 문제 글을 보이고 [저장]을 끕니다.
- 서버 일은 창(host, window.py)의 run 으로 스레드에서 하고, 그동안 창이 탭을 바꾸지 않습니다. 끝나면 목록을 다시 받고
  이 컴퓨터에도 바로 반영합니다(host.apply_live). 예약은 없습니다."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QScrollArea, QSizePolicy,
                               QStackedWidget, QVBoxLayout, QWidget)

from ssalmeok.core.balance.arcade import MAIL_ITEM_N_MAX
from ssalmeok.core.balance.quests import GEMS_RANGE, NAME_MAX, QUEST_ITEMS_MAX, SET_NEED_MAX
from ssalmeok.net.admin import Admin
from ssalmeok.ui.theme.consts import CONTENT_LIST_H, CONTENT_W
from ssalmeok.ui.widgets.common import button, clear, label
from ssalmeok.ui.widgets.popup import PopupWindow, modal_active
from ssalmeok.ui.windows.content.editor import NumBox
from ssalmeok.view import sets_admin as S
from ssalmeok.view.content_admin import error_lines
from ssalmeok.view.mail import has_count

HEAD_H = 34                     # 위 줄 (개수·버튼 / 편집기 제목)
ERR_H = 40                      # 문제 글 칸 (두 줄)
BAR_H = 34                      # 아래 버튼 줄
FIND_LIST_H = 112               # 찾은 아이템 목록 높이
BUSY_KEYS = {"set_save", "set_delete"}      # 이 일을 하는 동안 탭을 바꾸지 않음 (window.busy)


def scroll_area(height):
    sc = QScrollArea()
    sc.setWidgetResizable(True)
    sc.setFrameShape(QFrame.NoFrame)
    sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    sc.setFixedSize(CONTENT_W, height)
    sc.verticalScrollBar().setSingleStep(10)
    return sc


def row_box(spacing=6):
    """가로 한 줄 (위젯, 배치)"""
    w = clear(QWidget())
    hl = QHBoxLayout(w)
    hl.setContentsMargins(0, 0, 0, 0)
    hl.setSpacing(spacing)
    return w, hl


class ItemFinder(QWidget):
    """아이템 찾기: 종류 버튼(전체·배경·효과·동물·테두리), 이름·코드 칸, 찾은 목록, [더하기].
    목록을 두 번 누르거나 Enter 로도 더합니다. on_add(kind, id, 개수). counts 면 동물 개수 칸이 있음"""

    def __init__(self, on_add, counts=False):
        super().__init__()
        clear(self)
        self.on_add = on_add
        self.kind = None
        vl = QVBoxLayout(self)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(4)
        top, tl = row_box(2)
        self.kind_btns = {}
        for kind, name in [(None, S.ALL)] + [(k, S.SET_KINDS[k]) for k in S.KINDS]:
            b = button(name, "tab", lambda _=False, k=kind: self.pick_kind(k))
            b.setCheckable(True)
            b.setFocusPolicy(Qt.NoFocus)
            tl.addWidget(b)
            self.kind_btns[kind] = b
        self.query = QLineEdit()
        self.query.setPlaceholderText(S.FIND_HINT)
        self.query.textChanged.connect(lambda _t: self.render())
        self.query.returnPressed.connect(self.add)
        tl.addWidget(self.query, 1)
        vl.addWidget(top)
        self.list = QListWidget()
        self.list.setObjectName("nickpop")
        self.list.setFixedHeight(FIND_LIST_H)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.itemDoubleClicked.connect(lambda _it: self.add())
        self.list.currentItemChanged.connect(lambda *_a: self.sync())
        vl.addWidget(self.list)
        bottom, bl = row_box()
        self.note = label("", "tiny")
        bl.addWidget(self.note, 1)
        self.count = NumBox(1, MAIL_ITEM_N_MAX, 1) if counts else None
        if counts:
            bl.addWidget(label("개수", "lsub"))
            bl.addWidget(self.count)
        self.add_btn = button(S.ADD, "ghost", lambda _=False: self.add())
        bl.addWidget(self.add_btn)
        vl.addWidget(bottom)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)      # 위의 고른 줄이 늘어도 눌리지 않게

    def pick_kind(self, kind):
        self.kind = kind
        self.render()

    def render(self):
        for k, b in self.kind_btns.items():
            b.setChecked(k == self.kind)
        found = S.find_items(self.query.text(), self.kind)
        self.list.clear()
        for kind, iid, text in found:
            it = QListWidgetItem(text)
            it.setData(Qt.UserRole, (kind, iid))
            self.list.addItem(it)
        if found:
            self.list.setCurrentRow(0)
        self.note.setText(f"{len(found):,}개" if found else S.NO_MATCH)
        self.sync()

    def current(self):
        it = self.list.currentItem()
        return tuple(it.data(Qt.UserRole)) if it is not None else None

    def sync(self):
        cur = self.current()
        self.add_btn.setEnabled(cur is not None)
        if self.count is not None:
            self.count.setEnabled(cur is not None and has_count(cur[0]))

    def add(self):
        cur = self.current()
        if cur is not None:
            self.on_add(cur[0], cur[1], self.count.value() if self.count is not None and has_count(cur[0]) else 1)


class SetEditor(QWidget):
    """세트 하나를 새로 만들거나 고침"""

    def __init__(self, tab):
        super().__init__()
        clear(self)
        self.tab = tab
        self.draft = S.new_draft()
        self.row = None                 # 고치는 서버 줄 (새로 만들면 None)
        self.server_errors = []
        vl = QVBoxLayout(self)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(0)
        head, hl = row_box()
        head.setFixedHeight(HEAD_H)
        self.title = label("", "tbold")
        hl.addWidget(self.title, 1)
        vl.addWidget(head)
        self.scroll = scroll_area(CONTENT_LIST_H - HEAD_H - ERR_H - BAR_H)
        vl.addWidget(self.scroll)
        self.err = label("", "lhot")
        self.err.setWordWrap(True)
        self.err.setFixedHeight(ERR_H)
        vl.addWidget(self.err)
        bar, bl = row_box()
        bar.setFixedHeight(BAR_H)
        bl.addStretch(1)
        self.cancel_btn = button("취소", "ghost", lambda _=False: self.tab.show_list())
        bl.addWidget(self.cancel_btn)
        self.save_btn = button(S.SAVE_TEXT, "buy", lambda _=False: self.save())
        bl.addWidget(self.save_btn)
        vl.addWidget(bar)

    def open(self, row):
        self.row = row
        self.draft = S.draft_of(row) if row else S.new_draft()
        self.server_errors = []
        self.title.setText(S.EDIT_TEXT + f" · {row['id']}" if row else S.NEW_TEXT)
        self.build()
        self.recheck()

    def build(self):
        d = self.draft
        content = clear(QWidget())
        lay = QVBoxLayout(content)
        lay.setContentsMargins(0, 0, 10, 8)
        lay.setSpacing(6)
        lay.addWidget(label(S.NAME_LABEL, "hdr"))
        self.name_ed = QLineEdit(d["name"])
        self.name_ed.setMaxLength(NAME_MAX)
        self.name_ed.setPlaceholderText(f"{NAME_MAX}자까지 (예: 무릉도원 모으기)")
        self.name_ed.textChanged.connect(self.set_name)
        lay.addWidget(self.name_ed)

        self.need_head = label("", "hdr")
        lay.addWidget(self.need_head)
        self.need_box = clear(QWidget())
        self.need_lay = QVBoxLayout(self.need_box)
        self.need_lay.setContentsMargins(0, 0, 0, 0)
        self.need_lay.setSpacing(2)
        lay.addWidget(self.need_box)
        self.need_find = ItemFinder(self.add_need)
        lay.addWidget(self.need_find)
        line, hl = row_box()
        hl.addWidget(label(S.COUNT_LABEL, "lsub"))
        self.count_box = NumBox(1, 1, 1)
        self.count_box.valueChanged.connect(self.set_count)
        hl.addWidget(self.count_box)
        self.count_note = label("", "tiny")
        hl.addWidget(self.count_note, 1)
        lay.addWidget(line)

        lay.addWidget(label(S.REWARD_LABEL, "hdr"))
        line, hl = row_box()
        hl.addWidget(label("보석", "lsub"))
        self.gem_box = NumBox(*GEMS_RANGE, d["gems"])
        self.gem_box.valueChanged.connect(self.set_gems)
        hl.addWidget(self.gem_box)
        hl.addWidget(label(f"아이템은 {QUEST_ITEMS_MAX}줄까지", "tiny"), 1)
        lay.addWidget(line)
        self.item_box = clear(QWidget())
        self.item_lay = QVBoxLayout(self.item_box)
        self.item_lay.setContentsMargins(0, 0, 0, 0)
        self.item_lay.setSpacing(2)
        lay.addWidget(self.item_box)
        self.item_find = ItemFinder(self.add_reward, counts=True)
        lay.addWidget(self.item_find)
        lay.addStretch(1)
        PopupWindow.swap(self.scroll, content, 0)
        self.need_find.render()
        self.item_find.render()
        self.render_need()
        self.render_rewards()

    @staticmethod
    def fill(lay, lines, on_remove):
        """고른 아이템 줄들: 글과 [빼기]"""
        while lay.count():
            w = lay.takeAt(0).widget()
            if w is not None:
                w.hide()
                w.deleteLater()
        for i, text in enumerate(lines):
            line, hl = row_box()
            hl.setContentsMargins(8, 0, 0, 0)
            name = label(text, "ltext")
            name.setWordWrap(True)
            hl.addWidget(name, 1)
            hl.addWidget(button(S.REMOVE, "ghost", lambda _=False, j=i: on_remove(j)))
            lay.addWidget(line)

    def render_need(self):
        d, n = self.draft, len(self.draft["need"])
        self.need_head.setText(f"{S.NEED_LABEL} ({n} / {SET_NEED_MAX})")
        self.fill(self.need_lay, [S.item_label(it["kind"], it["id"]) for it in d["need"]], self.remove_need)
        self.count_box.blockSignals(True)               # 범위를 줄일 때 값이 바뀌며 초안을 덮지 않게
        self.count_box.setRange(1, max(1, n))
        self.count_box.setValue(d["count"])
        self.count_box.blockSignals(False)
        self.sync_count()

    def sync_count(self):
        n = len(self.draft["need"])
        self.count_note.setText("" if not n else "개 모두 모아야 해요" if self.draft["count"] >= n
                                else f"개만 모으면 돼요 ({n}개 중)")

    def render_rewards(self):
        self.fill(self.item_lay, [S.item_label(it["kind"], it["id"], it["n"]) for it in self.draft["items"]], self.remove_reward)

    # ----- 고치기 -----
    def changed(self):
        self.server_errors = []
        self.recheck()

    def set_name(self, text):
        self.draft["name"] = text
        self.changed()

    def set_count(self, n):
        self.draft["count"] = int(n)
        self.sync_count()
        self.changed()

    def set_gems(self, n):
        self.draft["gems"] = int(n)
        self.changed()

    def add_need(self, kind, iid, _n=1):
        if S.add_need(self.draft, kind, iid):
            self.render_need()
            self.changed()

    def remove_need(self, i):
        S.remove_need(self.draft, i)
        self.render_need()
        self.changed()

    def add_reward(self, kind, iid, n=1):
        if S.add_reward(self.draft, kind, iid, n):
            self.render_rewards()
            self.changed()

    def remove_reward(self, i):
        if 0 <= i < len(self.draft["items"]):
            del self.draft["items"][i]
            self.render_rewards()
            self.changed()

    def recheck(self):
        busy = self.tab.host.busy()
        errors = S.problems(self.draft)
        self.err.setText(S.SAVING if busy else "\n".join((self.server_errors or errors)[:2]))
        self.save_btn.setEnabled(not busy and not errors and self.tab.host.allowed())
        self.cancel_btn.setEnabled(not busy)
        self.scroll.setEnabled(not busy)

    def save(self):
        if self.tab.host.busy() or S.problems(self.draft):
            return False
        ask = S.change_text(self.row)
        if ask and not self.tab.host.confirm(S.CHANGE_TITLE, ask, S.CHANGE_YES):
            return False
        return self.tab.save(self.draft["id"], S.payload(self.draft), S.SAVE_DONE)


class SetTab(QStackedWidget):
    """목록과 편집기. host: ContentAdminWindow (run·busy·allowed·confirm·apply_live·card·text_block)"""

    def __init__(self, host):
        super().__init__()
        self.setObjectName("clear")
        self.host = host
        self.rows = None                # 서버 목록 (net.admin.Admin.sets) 또는 None (아직 못 받음)
        self.error = ""
        self.msg = ""
        self.stale = True               # 다음에 보일 때 서버에서 다시 받음
        self.row_widgets = {}           # id -> 줄 위젯 (테스트용)
        self.page = clear(QWidget())
        vl = QVBoxLayout(self.page)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(4)
        head, hl = row_box()
        head.setFixedHeight(HEAD_H)
        self.count = label("", "tbold")
        hl.addWidget(self.count, 1)
        self.reload_btn = button("새로 고침", "ghost", lambda _=False: self.load())
        hl.addWidget(self.reload_btn)
        self.new_btn = button(S.NEW_TEXT, "buy", lambda _=False: self.open_editor(None))
        hl.addWidget(self.new_btn)
        vl.addWidget(head)
        self.scroll = scroll_area(CONTENT_LIST_H - HEAD_H - 4)
        vl.addWidget(self.scroll)
        self.editor = SetEditor(self)
        self.addWidget(self.page)
        self.addWidget(self.editor)

    # ----- 상태 -----
    def editing(self):
        return self.currentWidget() is self.editor

    def reset(self):
        """로그인이 바뀜: 받은 목록과 고치던 것을 버림"""
        self.rows, self.error, self.msg, self.stale = None, "", "", True
        self.setCurrentWidget(self.page)

    def mark_stale(self):
        self.stale = True

    def refresh(self):
        """탭이 보일 때: 목록이 오래됐으면 서버에서 받음"""
        if self.stale and not self.editing():
            self.stale = False
            self.load()
        self.sync()

    def sync(self):
        """바쁜 상태·권한에 맞춰 다시 그림 (host.sync_busy 가 부름)"""
        if self.editing():
            self.editor.recheck()
        elif not modal_active():
            self.render_list()

    def show_list(self):
        self.setCurrentWidget(self.page)
        self.refresh()

    def open_editor(self, sid):
        if self.host.busy() or not self.host.allowed() or self.rows is None:
            return
        row = next((r for r in self.rows if r["id"] == sid), None)
        if sid is not None and row is None:
            return
        self.msg = ""
        self.editor.open(row)
        self.setCurrentWidget(self.editor)

    # ----- 서버 일 -----
    def api(self):
        return Admin(self.host.svc.client, self.host.svc.auth)

    def load(self):
        api = self.api()

        def done(rows, err):
            if err is not None:
                self.error = error_lines(err)[0]
            else:
                self.rows, self.error = rows, ""
        self.host.run("set_list", api.sets, done)

    def save(self, sid, data, done_msg):
        """저장 (편집기의 [저장], 목록의 [숨기기]). done_msg: 끝나면 보일 글. 시작했으면 True"""
        api = self.api()

        def done(_row, err):
            if err is not None:
                self.fail(err)
                return
            self.after_change(S.done_text(done_msg, data["name"]))
        return self.host.run("set_save", lambda: api.save_set(sid, data), done)

    def toggle_hidden(self, row):
        hide = not row.get("hidden")
        draft = S.draft_of(row)
        draft["hidden"] = hide
        return self.save(row["id"], S.payload(draft), S.HIDE_DONE if hide else S.SHOW_DONE)

    def delete(self, row):
        if self.host.busy() or not self.host.confirm(S.DELETE_TITLE, S.delete_text(row), S.DELETE_YES, danger=True):
            return False
        api = self.api()

        def done(_ok, err):
            if err is not None:
                self.fail(err)
                return
            self.after_change(S.done_text(S.DELETE_DONE, row["name"]))
        return self.host.run("set_delete", lambda: api.delete_set(row["id"]), done)

    def fail(self, err):
        lines = error_lines(err)
        if self.editing():
            self.editor.server_errors = lines
        else:
            self.msg = lines[0]

    def after_change(self, msg):
        self.msg = msg
        self.setCurrentWidget(self.page)
        self.host.apply_live()
        self.load()

    # ----- 그리기 -----
    def render_list(self):
        host = self.host
        allowed, busy = host.allowed(), host.busy()
        loading = "set_list" in host.loading
        rows = self.rows or []
        content = clear(QWidget())
        lay = QVBoxLayout(content)
        lay.setContentsMargins(0, 0, 10, 8)
        lay.setSpacing(6)
        self.row_widgets = {}
        self.count.setText(S.count_text(rows) if self.rows is not None else "")
        self.reload_btn.setEnabled(allowed and not busy and not loading)
        self.new_btn.setEnabled(allowed and not busy and self.rows is not None and S.can_add(rows))
        if self.msg:
            host.note(lay, self.msg, "lhot")
        if "set_delete" in host.loading:
            host.note(lay, S.DELETING)
        elif busy:
            host.note(lay, S.SAVING)
        elif loading:
            host.note(lay, S.LOADING)
        elif self.error:
            host.note(lay, f"{S.LIST_FAILED}\n{self.error}", "lgold")
        elif not rows:
            host.note(lay, S.EMPTY)
        for row in rows:
            self.add_row(lay, row, allowed and not busy)
        lay.addStretch(1)
        PopupWindow.swap(self.scroll, content)

    def add_row(self, lay, row, enabled):
        ml, rl = self.host.card(lay)
        self.host.text_block(ml, row["name"] + (f" ({S.HIDDEN_BADGE})" if row.get("hidden") else ""), S.row_desc(row))
        line, hl = row_box(4)
        for text, obj, call in ((S.EDIT_TEXT, "ghost", lambda _=False, i=row["id"]: self.open_editor(i)),
                                (S.SHOW_TEXT if row.get("hidden") else S.HIDE_TEXT, "ghost",
                                 lambda _=False, r=row: self.toggle_hidden(r)),
                                (S.DELETE_TEXT, "ghost", lambda _=False, r=row: self.delete(r))):
            b = button(text, obj, call)
            b.setEnabled(enabled)
            hl.addWidget(b)
        rl.addWidget(line, 0, Qt.AlignRight)
        self.row_widgets[row["id"]] = line
