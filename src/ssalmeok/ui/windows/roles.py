"""쌀먹 Qt - 권한 창 (주인(owner)만 엶). 닉네임으로 사람을 찾아 지금 권한을 보고, 관리자(admin)를 주거나 뺍니다
(주인 > 관리자 > 일반). 주인 권한은 이 창에서 주거나 빼지 않습니다. 서버가 앱이 모르는 권한(예전 펫 담당 'pet_admin' 등)을
주면 일반으로 보입니다 (view.online.known_role).
닉네임 칸은 치는 동안 맞는 닉네임을 골라 넣을 수 있고(ui/widgets/nickname.py), 고르면 바로 그 사람을 찾습니다.
권한 바꾸기는 서버의 set_role 이 다시 확인합니다 (주인이 아니면 not_owner, 마지막 주인을 내리면 last_owner)."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ssalmeok.ui.theme.consts import ROLES_LIST_H
from ssalmeok.ui.widgets.common import button, clear, label
from ssalmeok.ui.widgets.nickname import NicknameEdit
from ssalmeok.ui.widgets.popup import PopupWindow, modal_active
from ssalmeok.ui.widgets.rows import RowsMixin
from ssalmeok.view.online import known_role, role_name

ADMIN_NOTE = "관리자: 콘텐츠 관리(스킨·효과·글꼴·작물·펫)와 배율·전체 초기화·매크로 의심 풀기를 할 수 있어요."
# 지금 권한 -> 보여 줄 버튼 [(글, 바꿀 권한, 모양)]. 주인은 버튼 없이 '주인'
ROLE_BUTTONS = {"user": (("관리자로", "admin", "buy"),),
                "admin": (("일반으로", "user", "ghost"),)}


class RolesWindow(RowsMixin, PopupWindow):
    KINDS = frozenset({"online"})

    def __init__(self, win):
        super().__init__(win, "권한", "roleswin")
        self.svc = self.ctl.online
        self.query = ""
        self.results = None             # 찾은 사람 [{user_id, nickname, role}]
        self.msg = ""
        self.busy = False
        self.edit = None
        self.scroll = self.make_scroll(ROLES_LIST_H)
        self.outer.addWidget(self.scroll)
        self.refresh()

    def allowed(self):
        svc = self.svc
        return svc is not None and svc.logged_in and svc.is_owner()

    def on_changed(self, kinds):
        if not self.allowed():
            self.results = None
        self.refresh()

    def refresh(self):
        if modal_active():
            self.defer({"all"})
            return
        self.take_pending()
        focus = self.edit is not None and self.edit.hasFocus()
        self.edit = None
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(12, 4, 12, 12)
        lay.setSpacing(8)
        self.fill(lay)
        lay.addStretch(1)
        self.swap(self.scroll, content)
        if focus and self.edit is not None:
            self.edit.setFocus()
            self.edit.setCursorPosition(len(self.query))

    def fill(self, lay):
        if not self.allowed():
            ml, _ = self.card(lay)
            self.text_block(ml, "주인만 쓸 수 있어요", "권한은 앱 주인 계정으로 로그인했을 때만 바꿀 수 있어요.")
            return
        ml, _ = self.card(lay)
        self.text_block(ml, "권한 정하기", "닉네임으로 찾아 관리자로 정하거나 일반으로 되돌려요.")
        note = label(ADMIN_NOTE, "rdesc")
        note.setWordWrap(True)
        ml.addWidget(note)
        box = clear(QWidget())
        hl = QHBoxLayout(box)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(6)
        ed = NicknameEdit(self.svc, self.query, "닉네임 앞부분")     # 치면 맞는 닉네임을 보여 주고, 고르면 바로 찾음
        ed.textChanged.connect(self._typed)
        ed.picked.connect(self._picked)
        ed.returnPressed.connect(self.search)
        hl.addWidget(ed, 1)
        hl.addWidget(button("찾기", "buy", lambda _=False: self.search()))
        lay.addWidget(box)
        self.edit = ed
        if self.msg:
            m = label(self.msg, "gold9")
            m.setWordWrap(True)
            lay.addWidget(m)
        if self.busy:
            lay.addWidget(label("기다리는 중...", "lsub"))
        if self.results is None:
            return
        if not self.results:
            lay.addWidget(label("그 닉네임으로 시작하는 사람이 없어요.", "lsub"))
        for p in self.results:
            role = known_role(p.get("role"))
            ml, rl = self.card(lay)
            self.text_block(ml, p.get("nickname") or "?", f"지금 권한: {role_name(role)}")
            uid = p.get("user_id")
            btns = ROLE_BUTTONS.get(role)
            if not btns:
                rl.addWidget(label(role_name(role), "hot9"), 0, Qt.AlignRight)
                continue
            box = clear(QWidget())
            bl = QHBoxLayout(box)
            bl.setContentsMargins(0, 0, 0, 0)
            bl.setSpacing(4)
            for text, new_role, obj in btns:
                bl.addWidget(button(text, obj, lambda _=False, u=uid, r=new_role: self.set_role(u, r)))
            rl.addWidget(box, 0, Qt.AlignRight)

    def _typed(self, text):
        self.query = text

    def _picked(self, name):
        self.query = name
        self.search()

    def search(self):
        q = self.query.strip()
        if not q or self.busy:
            return
        self.busy = True
        self.msg = ""
        social = self.svc.social

        def work():
            rows = social.find_profiles(q)
            me = self.svc.profile or {}
            if me.get("nickname", "").lower().startswith(q.lower()):      # 서버 찾기는 나를 빼므로 직접 넣음
                rows = [{"user_id": me.get("user_id"), "nickname": me.get("nickname"), "role": me.get("role")}] + rows
            return rows

        def done(rows, err):
            self.busy = False
            self.msg = err
            self.results = None if err else rows
            self.refresh()
        self.svc.call(work, done)
        self.refresh()

    def set_role(self, user_id, role):
        if self.busy:
            return
        self.busy = True
        self.msg = ""
        social = self.svc.social

        def done(row, err):
            self.busy = False
            if err:
                self.msg = err
            else:
                self.msg = f"{(row or {}).get('nickname') or '그 사람'}의 권한을 '{role_name(role)}'(으)로 바꿨어요."
                for p in self.results or []:
                    if p.get("user_id") == user_id:
                        p["role"] = (row or {}).get("role", role)
            self.refresh()
        self.svc.call(lambda: social.set_role(user_id, role), done)
        self.refresh()
