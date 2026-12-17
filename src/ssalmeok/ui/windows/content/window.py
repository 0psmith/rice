"""쌀먹 Qt - 콘텐츠 관리 창 (관리자·주인만 엶, 우클릭 → "콘텐츠 관리"). 설계: docs/plans/2026-12-04-서버-콘텐츠.md
탭 일곱 개: 스킨 / 효과 / 글꼴 / 작물 / 테두리 / 펫 / 도전과제. 앞의 다섯은 탭마다 목록(내장 + 서버, 숨긴 것 포함: 작은 미리보기, 이름, 가격,
내장 / 서버 / 숨김 표시)과 [새로 만들기] / [고치기] → 편집기(editor.py).
펫 탭은 예전 '펫 관리' 창의 화면(ui/windows/pets 의 PetTab: 목록(숨긴 펫 포함), 끌어다 놓는 편집기, 숨기기 / 다시 보이기)을
서버 저장할 곳(net/pet_store.py 의 ServerPetStore)으로 그대로 넣었습니다. 처음 펫 탭을 열 때 만들고, 목록은 창을 열 때마다 새로 받습니다.
도전과제 탭(sets.py 의 SetTab, 이슈 #262)은 정한 아이템을 모으면 보상을 주는 세트 도전과제입니다. 펫 탭처럼 처음 열 때 만듭니다.

- 서버 목록은 창을 열 때, [새로 고침], 저장·숨기기 뒤에 ServerContentStore.list 로 한 번에 받습니다 (모든 종류, 미리보기 파일은
  자동 확인과 같은 content/ 캐시에). 받기 전이나 못 받았을 때는 지금 쓰는 표(내장 + 마지막으로 받은 것)를 보여 줍니다.
- 서버 일(목록, 저장, 숨기기)은 ctl.online(OnlineService).run 으로 스레드에서 하고, 그동안 버튼을 막고 진행 글을 보여 줍니다.
  오류는 상자 없이 창 안에 (목록은 안내 카드, 편집기는 아래 문제 글).
- 저장·숨기기를 하면 서버 확인(ui/pet_sync.PetSync.check_now)을 바로 돌려 이 컴퓨터에도 바로 반영합니다 (펫 탭도 같음).
글자와 규칙은 view/content_admin.py, 서버 일은 net/content.py, 콘텐츠 규칙은 core/content.py."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QScrollArea, QStackedWidget, QVBoxLayout, QWidget

from ssalmeok.core import content as C
from ssalmeok.net.content import ServerContentStore
from ssalmeok.net.pet_store import ServerPetStore
from ssalmeok.ui import pet_sync
from ssalmeok.ui.theme.consts import CONTENT_LIST_H, CONTENT_W
from ssalmeok.ui.theme.style import FAMILY, font_css, register_font_file, skin_colors
from ssalmeok.ui.widgets.common import button, clear, label, swatch_row
from ssalmeok.ui.widgets.popup import PopupWindow, modal_active
from ssalmeok.ui.widgets.rows import RowsMixin
from ssalmeok.ui.widgets.dialog import confirm
from ssalmeok.ui.windows.content.editor import ContentEditor
from ssalmeok.ui.windows.content.previews import frame_fit, image_fit, sheet_thumb, skin_thumb
from ssalmeok.ui.windows.content.sets import BUSY_KEYS as SET_BUSY, SetTab
from ssalmeok.ui.windows.pets.editor import PetTab
from ssalmeok.ui.windows.pets.window import pets_css
from ssalmeok.view import content_admin as A
from ssalmeok.view.online import can_admin

LIST_HEAD_H = 34                    # 목록 위 줄 (개수, 새로 고침, 새로 만들기)
HINT_H = 36                         # 맨 위 안내 글 (두 줄)
THUMB = (72, 40)                    # 목록 미리보기
CROP_THUMB = 40
PET_LIST_H = CONTENT_LIST_H - LIST_HEAD_H - 6     # 펫 탭 목록 높이 (위 줄: 개수, 새로 고침, 추가)
PET_QUEUE_H = 96                                  # 펫 편집기 대기열 높이 (한 줄, 넘치면 스크롤)


class ContentAdminWindow(RowsMixin, PopupWindow):
    KINDS = frozenset({"online", "animals"})    # 로그인·권한이 바뀌면 다시 그림 ('all': 콘텐츠를 반영한 뒤에도). animals: 펫 보유 수

    def __init__(self, win):
        super().__init__(win, "콘텐츠 관리", "contentwin")
        self.svc = self.ctl.online
        self.tab = 0
        self.user = None                # 이 목록을 받은 사용자 (로그인이 바뀌면 다 버림)
        self.server = None              # 서버 행 목록 (ServerContentStore.list, 모든 종류) 또는 None (아직 못 받음)
        self.list_error = ""            # 목록을 못 받은 까닭
        self.msg = ""                   # 마지막 결과 안내 (저장했어요 등)
        self.loading = set()            # 'list' / 'save' / 'status'
        self._allowed = None
        self.row_widgets = {}           # 지금 탭의 id -> 줄 위젯 (테스트용)
        self.pets = None                # 펫 탭 (PetTab, 처음 펫 탭을 열 때 만듦)
        self.sets = None                # 도전과제 탭 (SetTab, 처음 열 때 만듦)
        self.tab_btns = self.make_tabs(A.WINDOW_TAB_NAMES, self.select_tab, CONTENT_W)
        body = clear(QWidget())
        bl = QVBoxLayout(body)
        bl.setContentsMargins(12, 4, 12, 12)
        bl.setSpacing(6)
        self.hint = label(A.HINT, "tiny")
        self.hint.setWordWrap(True)
        self.hint.setFixedSize(CONTENT_W, HINT_H)
        self.hint.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        bl.addWidget(self.hint)
        self.stack = QStackedWidget()
        self.stack.setObjectName("clear")
        self.list_page = self._list_page()
        self.editor = ContentEditor(self)
        self.stack.addWidget(self.list_page)
        self.stack.addWidget(self.editor)
        bl.addWidget(self.stack)
        self.outer.addWidget(body)
        self.style_tabs()
        self.apply_css()
        self.refresh()

    def _list_page(self):
        page = clear(QWidget())
        vl = QVBoxLayout(page)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(4)
        head = clear(QWidget())
        head.setFixedHeight(LIST_HEAD_H)
        hl = QHBoxLayout(head)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(6)
        self.count = label("", "tbold")
        hl.addWidget(self.count)
        hl.addStretch(1)
        self.reload_btn = button("새로 고침", "ghost", lambda _=False: self.reload())
        hl.addWidget(self.reload_btn)
        self.new_btn = button(A.NEW_TEXT, "buy", lambda _=False: self.new_item())
        hl.addWidget(self.new_btn)
        vl.addWidget(head)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setFixedSize(CONTENT_W, CONTENT_LIST_H - LIST_HEAD_H - 4)
        self.scroll.verticalScrollBar().setSingleStep(10)
        vl.addWidget(self.scroll)
        return page

    # ----- 모양 -----
    def colors(self):
        try:
            return skin_colors(self.ctl.look_ids()[0])
        except Exception:
            return skin_colors(None)

    def apply_css(self):
        try:
            c = self.colors()
            self.setStyleSheet(pets_css(c) +                # 입력 칸, 파일 칸(dslot) 모양은 펫 탭과 같게
                               f"QPushButton#buy:disabled {{ background: {c['LINE']}; color: {c['SUB']}; }}")
        except Exception:
            pass

    def style_tabs(self):
        for i, b in enumerate(self.tab_btns):
            b.setChecked(i == self.tab)

    @property
    def kind(self):
        return A.WINDOW_TABS[self.tab]

    def on_pet_tab(self):
        return self.kind == A.PET_TAB

    # ----- 펫 탭 -----
    def pet_store(self):
        """펫 저장할 곳 (서버, 지금 로그인으로)"""
        return ServerPetStore(self.svc.client, self.svc.auth)

    def pet_tab(self):
        """펫 탭 화면 (없으면 만듦). 크기는 다른 탭과 같게 (창 너비, 목록 높이)"""
        if self.pets is None:
            self.pets = PetTab(self, self.pet_store(), width=CONTENT_W, list_h=PET_LIST_H, queue_h=PET_QUEUE_H)
            self.stack.addWidget(self.pets)
        return self.pets

    def on_set_tab(self):
        return self.kind == A.SET_TAB

    def set_tab(self):
        """도전과제 탭 화면 (없으면 만듦)"""
        if self.sets is None:
            self.sets = SetTab(self)
            self.stack.addWidget(self.sets)
        return self.sets

    def pets_busy(self):
        return self.pets is not None and bool(self.pets.busy)

    def animals_changed(self):
        """펫 탭에서 저장·숨기기를 한 뒤 (PetTab 이 부름): 서버 펫 확인을 바로 돌려 이 컴퓨터의 동물 목록에 반영"""
        self.apply_live()

    def leave_pet_editor(self):
        """펫 편집기를 닫고 펫 목록으로 (zip 을 푼 임시 폴더를 지움). 서버 일을 하는 중이면 그대로.
        기본 화면에서 걸어 보던 펫(걷기 미리보기)도 끕니다 (창을 닫음, 권한이 빠짐)."""
        if self.pets is not None:
            self.pets.end_preview()
        if self.pets is not None and self.pets.editing() and not self.pets.busy:
            self.pets.editor.reset()
            self.pets.setCurrentWidget(self.pets.list)

    # ----- 권한·사용자 -----
    def allowed(self):
        svc = self.svc
        return svc is not None and svc.enabled and svc.logged_in and can_admin(svc.role)

    def _check_user(self):
        uid = self.svc.auth.user_id if self.svc is not None else None
        if uid != self.user:
            self.user = uid
            self.server, self.list_error, self.msg = None, "", ""
            self.loading.clear()
            if self.editing():
                self.stack.setCurrentWidget(self.list_page)
            if self.pets is not None:
                self.pets.set_store(self.pet_store())       # 고치던 펫은 버리고, 목록은 다음에 새로 받음
            if self.sets is not None:
                self.sets.reset()

    def store(self):
        """서버 저장소 (그때그때 지금 로그인으로 만듦)"""
        return ServerContentStore(self.svc.client, self.svc.auth)

    def busy(self):
        """서버에 저장·숨기기를 하는 중 (펫 탭 포함): 그동안 탭을 바꾸지 않음"""
        return bool(self.loading & ({"save", "status"} | SET_BUSY)) or self.pets_busy()

    def editing(self):
        return self.stack.currentWidget() is self.editor

    # ----- 서버 일 -----
    def run(self, key, work, done):
        """work 를 스레드에서. 같은 일이 돌고 있으면 또 하지 않음. done(결과, 오류 또는 None) 은 화면 스레드에서"""
        if key in self.loading:
            return False
        self.loading.add(key)
        user = self.user
        self.sync_busy()

        def after(res, err):
            self.loading.discard(key)
            if user != self.user:
                self.sync_busy()
                return                              # 그새 로그인이 바뀜
            done(res, err)
            self.sync_busy()
        self.svc.run(work, after, name="content")
        return True

    def sync_busy(self):
        busy = self.busy()
        self.new_btn.setEnabled(not busy and self.allowed())
        self.reload_btn.setEnabled(not busy and "list" not in self.loading and self.allowed())
        if self.sets is not None and self.stack.currentWidget() is self.sets:
            self.sets.sync()
        elif self.editing():
            self.editor.recheck()
        elif self.stack.currentWidget() is self.list_page and not modal_active():
            self.render_list()

    def reload(self):
        """서버 목록을 다시 받습니다 (창을 열 때, [새로 고침]). 펫 목록은 펫 탭이 보일 때 받음"""
        self._check_user()
        if self.allowed():
            self.load()
        if self.pets is not None:
            self.pets.mark_stale()
        if self.sets is not None:
            self.sets.mark_stale()
        self.refresh()

    def load(self):
        store = self.store()

        def done(rows, err):
            if err is not None:
                self.list_error = A.error_lines(err)[0]
            else:
                self.server, self.list_error = rows or [], ""
        self.run("list", lambda: store.list(None, fetch_files=True), done)

    def rows_of(self, kind):
        """그 종류의 목록 줄 (서버 목록을 받았으면 내장 + 서버, 아니면 지금 쓰는 표)"""
        if self.server is not None:
            return A.rows_from_server(kind, self.server)
        return A.rows_from_live(kind)

    def apply_live(self):
        """저장·숨기기 뒤: 서버 확인을 바로 돌려 이 컴퓨터에 반영 (바뀐 파일만 받음)"""
        try:
            pet_sync.ensure(self.ctl).check_now()
        except Exception:
            pass

    def save_item(self, kind, iid, data, files, at=None):
        """편집기의 [저장]: 서버에 저장하고 목록으로. at: 적용 시각 (epoch 초, None 이면 서버가 정함). 시작했으면 True"""
        store = self.store()
        name = data.get("name") or iid

        def done(row, err):
            if err is not None:
                self.editor.show_server_errors(A.error_lines(err))
                return
            self.msg = A.done_text(A.SAVE_DONE, name, (row or {}).get("at"))
            self.after_change()
        return self.run("save", lambda: store.save(kind, iid, data, files, at=at), done)

    def set_hidden(self, kind, row, hidden, at=None):
        """편집기의 [숨기기] / [다시 보이기]. at: 적용 시각 (epoch 초, None 이면 서버가 정함). 시작했으면 True"""
        store = self.store()
        status = C.HIDDEN if hidden else C.ACTIVE
        name = A.row_title(row)

        def done(got, err):
            if err is not None:
                self.editor.show_server_errors(A.error_lines(err))
                return
            self.msg = A.done_text(A.HIDE_DONE if hidden else A.SHOW_DONE, name, (got or {}).get("at"))
            self.after_change()
        return self.run("status", lambda: store.set_status(kind, row["id"], status, at=at), done)

    def after_change(self):
        self.editor.set_status("")
        self.stack.setCurrentWidget(self.list_page)
        self.apply_live()
        self.load()
        self.render_list()

    def confirm(self, title, text, yes, danger=False):
        """확인 상자: [yes] 를 누르면 True (테스트는 이것을 바꿔 끼움)"""
        return confirm(self, title, text, yes, danger=danger)

    # ----- 화면 바꾸기 -----
    def select_tab(self, i):
        """탭을 바꾸면 고치던 것은 버리고 그 탭의 목록으로"""
        if self.busy():
            self.style_tabs()
            return
        self.tab = i
        self.style_tabs()
        self.hint.setText(A.hint_text(self.kind))
        if self.pets is not None and not self.on_pet_tab():
            self.pets.end_preview()                         # 펫 탭을 떠남: 걷기 미리보기 끄기
        if self.on_pet_tab() and self.allowed():
            pets = self.pet_tab()
            self.stack.setCurrentWidget(pets)
            pets.refresh()                                  # 목록이 오래됐으면 (창을 연 뒤 처음) 서버에서 받음
            return
        if self.on_set_tab() and self.allowed():
            sets = self.set_tab()
            self.stack.setCurrentWidget(sets)
            sets.show_list()
            return
        self.stack.setCurrentWidget(self.list_page)
        self.render_list(keep=0)

    def show_list(self):
        self.stack.setCurrentWidget(self.list_page)
        self.render_list()

    def new_item(self):
        if self.busy() or not self.allowed():
            return
        self.msg = ""
        self.editor.open(self.kind, None)
        self.stack.setCurrentWidget(self.editor)

    def edit_item(self, iid):
        if self.busy() or not self.allowed():
            return
        row = next((r for r in self.rows_of(self.kind) if r["id"] == iid), None)
        if row is None:
            return
        self.msg = ""
        self.editor.open(self.kind, row)
        self.stack.setCurrentWidget(self.editor)

    # ----- 그리기 -----
    def on_changed(self, kinds):
        if self.pets is not None and ("animals" in kinds or "all" in kinds):
            self.pets.mark_stale()          # 보유 수가 바뀜: 다음에 펫 목록을 그릴 때 (뽑기마다 서버에 묻지 않게 바로 받지는 않음)
        before = self.user
        self._check_user()
        if self.user != before and self.isVisible():
            self.reload()
            return
        allowed = self.allowed()
        if "all" in kinds or allowed != self._allowed:
            self.refresh()

    def refresh(self):
        if modal_active():
            self.defer({"all"})
            return
        self.take_pending()
        self.apply_css()
        self.hint.setText(A.hint_text(self.kind))
        if self.on_pet_tab():
            if self.allowed():
                self._allowed = True
                pets = self.pet_tab()
                self.stack.setCurrentWidget(pets)
                pets.refresh()
                return
            self.leave_pet_editor()                         # 권한이 빠짐: 안내만
            self.stack.setCurrentWidget(self.list_page)
        if self.on_set_tab():
            if self.allowed():
                self._allowed = True
                sets = self.set_tab()
                self.stack.setCurrentWidget(sets)
                sets.refresh()
                return
            self.stack.setCurrentWidget(self.list_page)
        if self.editing():
            if self.allowed():
                self.editor.recheck()
                return
            self.stack.setCurrentWidget(self.list_page)
        self.render_list()

    def render_list(self, keep=None):
        allowed = self._allowed = self.allowed()
        kind = self.kind
        content = clear(QWidget())
        lay = QVBoxLayout(content)
        lay.setContentsMargins(0, 0, 10, 8)
        lay.setSpacing(6)
        self.row_widgets = {}
        self.new_btn.setEnabled(allowed and not self.busy())
        self.reload_btn.setEnabled(allowed and not self.busy() and "list" not in self.loading)
        if not allowed:
            self.count.setText("")
            ml, _ = self.card(lay)
            self.text_block(ml, A.NOT_ADMIN, A.NOT_ADMIN_DESC)
        elif kind in (A.PET_TAB, A.SET_TAB):
            self.count.setText("")                          # 목록은 그 탭의 화면(PetTab·SetTab)이 그림
        else:
            rows = self.rows_of(kind)
            self.count.setText(A.count_text(kind, rows))
            if self.msg:
                ml, rl = self.card(lay)
                self.text_block(ml, "안내", self.msg)
                rl.addWidget(button("닫기", "ghost", lambda _=False: self.clear_msg()), 0, Qt.AlignRight)
            if "list" in self.loading:
                self.note(lay, A.LOADING)
            elif self.list_error:
                self.note(lay, f"{A.LIST_FAILED}\n{self.list_error}", "lgold")
            for r in rows:
                w = self.make_row(r)
                self.row_widgets[r["id"]] = w
                lay.addWidget(w)
        lay.addStretch(1)
        self.swap(self.scroll, content, keep)

    def clear_msg(self):
        self.msg = ""
        self.render_list()

    @staticmethod
    def note(lay, text, obj="lsub"):
        lb = label(text, obj)
        lb.setWordWrap(True)
        lay.addWidget(lb)

    def make_row(self, r):
        kind = r["kind"]
        fr = QFrame()
        fr.setObjectName("shoprow")
        hl = QHBoxLayout(fr)
        hl.setContentsMargins(8, 6, 10, 6)
        hl.setSpacing(10)
        hl.addWidget(self.thumb(r), 0, Qt.AlignVCenter)
        mid = clear(QWidget())
        ml = QVBoxLayout(mid)
        ml.setContentsMargins(0, 0, 0, 0)
        ml.setSpacing(2)
        top = QHBoxLayout()
        top.setSpacing(6)
        top.addWidget(label(A.row_title(r), "rname"))
        for b in A.badges(r):
            top.addWidget(label(b, {A.SERVER: "hot9", A.HIDDEN: "gold9", A.PENDING: "hot9"}.get(b, "tiny")))
        top.addStretch(1)
        ml.addLayout(top)
        d = label(A.row_desc(r), "rdesc")
        d.setWordWrap(True)
        ml.addWidget(d)
        if kind == "skin":
            colors = r["data"].get("colors") or {}
            ml.addWidget(swatch_row([colors.get(k, "#000000") for k in C.COLOR_KEYS], self.colors()["LINE"]))
        for text in (A.pending_note(r), r.get("note")):
            if text:
                n = label(text, "gold9")
                n.setWordWrap(True)
                ml.addWidget(n)
        hl.addWidget(mid, 1)
        b = button(A.EDIT_TEXT, "ghost", lambda _=False, i=r["id"]: self.edit_item(i))
        b.setEnabled(not self.busy())
        hl.addWidget(b, 0, Qt.AlignVCenter)
        return fr

    def thumb(self, r):
        """목록 줄의 작은 미리보기"""
        kind, files, d = r["kind"], r["files"], r["data"]
        lb = QLabel()
        lb.setObjectName("clear")
        lb.setFixedSize(*THUMB)
        lb.setAlignment(Qt.AlignCenter)
        if kind == "skin":
            lb.setPixmap(skin_thumb(d.get("colors"), files.get("normal"), *THUMB, frame=d.get("thumb_frame", 1)))
        elif kind == "effect":
            lb.setPixmap(sheet_thumb(files.get("normal") or files.get("mini"),
                                     "normal" if files.get("normal") else "mini", *THUMB, self.win.bg,
                                     d.get("thumb_frame", 1)))
        elif kind in ("crop", "frame"):
            pm = image_fit(files.get("harvest"), CROP_THUMB) if kind == "crop" else frame_fit(files.get("frame"), *THUMB)
            if pm is not None:
                lb.setPixmap(pm)
            else:
                lb.setText("그림 없음")
        else:
            family = FAMILY.get(r["id"]) if not r.get("server") else None
            path = files.get("font")
            if not family and path:
                family = register_font_file(path)
            family = family or d.get("family") or ""
            spec = A.font_preview_spec(family, d.get("pixel"), d.get("scale", 1.0), d.get("bold"), 14)
            lb.setText("가Aa")
            lb.setObjectName("fontthumb")
            lb.setStyleSheet(f"QLabel#fontthumb {{ color: {self.colors()['TEXT']}; {font_css(spec)} }}")
        return lb

    def closeEvent(self, e):
        if self.editing() and not self.busy():
            self.stack.setCurrentWidget(self.list_page)       # 고치던 것은 버림 (다시 열면 목록부터)
        self.leave_pet_editor()
        if self.sets is not None and not self.busy():
            self.sets.setCurrentWidget(self.sets.page)
        super().closeEvent(e)
