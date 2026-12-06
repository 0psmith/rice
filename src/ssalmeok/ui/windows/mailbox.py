"""쌀먹 Qt - 우편함 창 (MailboxWindow, 우클릭 "우편함"). 오락실 주간 보상(1~3등)과 운영 우편(관리자가 보낸 보석·코인·글,
이슈 #69)을 한 목록으로 보여 주고 받습니다. 최근 것이 위이고, 받은 우편도 남습니다.
- 오락실 줄: 게임·등수, 그 주(월~일)·보석. 운영 우편 줄: 제목, 내용, 보상·기한('보석 30 · 코인 1,000 · 12월 13일 23:59까지').
- 받지 않았으면 [받기](글만 있는 우편은 [확인]), 받았으면 "받음 · 12월 7일", 받지 않은 채 기한이 지났으면 "기한 지남".
- 받을 것이 있으면 맨 위에 [모두 받기]. 받은 결과(ctl.arcade.bonus)는 맨 위 안내 줄에.
- 로그인하지 않았으면 안내와 [계정 창 열기]. 같이 치는 기기에서도 버튼은 눌리고, 누르면 Controller.blocked_now 가
  [여기를 주 기기로] 상자를 띄웁니다 (예전에는 버튼을 껐는데 '눌러도 안 된다'고 느껴서 바꿈).
우편 읽기·받기는 모두 ctl.arcade (ui/arcade.py 의 ArcadeService)가 맡고, 이 창은 mail 을 그리고 claim 을 부르기만 합니다.
창을 열 때마다 우편함을 다시 읽습니다(refresh). 글자는 view/arcade.py 의 mail_row / ops_mail_row."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QVBoxLayout, QWidget

from ssalmeok.core.arcade import GAME_BY_ID
from ssalmeok.ui.widgets.common import button, label
from ssalmeok.ui.widgets.popup import PopupWindow, modal_active
from ssalmeok.ui.widgets.rows import RowsMixin
from ssalmeok.net.mail import ARCADE
from ssalmeok.view.arcade import claim_label, mail_row, ops_mail_row

LIST_H = 420                    # 목록 높이
LOGIN_HINT = "로그인하면 우편함을 볼 수 있어요"
EMPTY = "아직 받은 우편이 없어요. 오락실 주간 순위 1~3등이면 월요일에 보상이 와요."
LOADING = "불러오는 중…"


class MailboxWindow(RowsMixin, PopupWindow):
    KINDS = frozenset({"money", "online", "animals", "cosmetics", "crops"})   # 물건이 이미 있는지도 보임

    def __init__(self, win):
        super().__init__(win, "우편함", "mailwin")
        self.arcade = self.ctl.start_arcade()
        self.arcade.mail_changed.connect(self.refresh_list)
        self.arcade.bonus.connect(self.on_bonus)
        self.notice = ""                # 받은 결과 안내 (맨 위)
        self.loaded = False             # 이 창을 연 뒤 우편함을 한 번이라도 받았는지
        self.scroll = self.make_scroll(LIST_H)
        self.outer.addWidget(self.scroll)
        self.refresh_list()

    def reload(self):
        """창을 열 때: 우편함 다시 읽기"""
        self.notice = ""
        self.loaded = bool(self.arcade.mail)
        self.arcade.refresh()
        self.refresh_list()

    def on_bonus(self, text):
        self.notice = f"{self.notice}\n{text}" if self.notice else text
        self.refresh_list()

    def on_changed(self, kinds):
        self.refresh_list()

    def view(self):
        """지금 보일 내용: (로그인했는지, 안내, 불러왔는지, 줄들). 줄은 (key, 제목, 설명, 상태 글 또는 None(버튼), 버튼 글)"""
        on = getattr(self.ctl, "online", None)
        if on is None or not on.enabled or not on.logged_in:
            return (False, bool(on is not None and on.enabled), self.loaded, ())
        rows = []
        for m in self.arcade.mail:
            claimed = self.arcade.claimed(m)
            if m["kind"] == ARCADE:
                game = GAME_BY_ID.get(m["game"])
                title, desc, state = mail_row(m, game["name"] if game else m["game"], claimed)
            else:
                title, desc, state = ops_mail_row(m, claimed, self.arcade.expired(m), self.ctl.game)
            rows.append((m["key"], title, desc, state or None, None if state else claim_label(m)))
        return (True, self.notice, self.loaded, tuple(rows), bool(self.arcade.unclaimed()))

    def refresh_list(self):
        """보일 내용이 바뀌었을 때만 목록을 다시 만듦: 코인 같은 바뀜은 자주(클릭을 셀 때마다) 오는데, 그때마다 버튼을 새로 만들면
        누른 버튼과 뗀 버튼이 달라 [받기]가 눌리지 않음 (이슈 #98)"""
        if modal_active():
            self.defer({"all"})
            return
        self.take_pending()
        if self.arcade.mail_user is not None:
            self.loaded = True
        view = self.view()
        if view == getattr(self, "_shown", None):
            return
        self._shown = view
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(12, 4, 12, 12)
        lay.setSpacing(8)

        def note(text, obj="lsub"):
            lb = label(text, obj)
            lb.setWordWrap(True)
            lay.addWidget(lb)

        if not view[0]:
            note(LOGIN_HINT)
            if view[1]:
                lay.addWidget(button("계정 창 열기", "ghost", lambda _=False: self.win.open_account()), 0, Qt.AlignLeft)
        else:
            self.fill(lay, note, view)
        lay.addStretch(1)
        self.swap(self.scroll, content)

    def fill(self, lay, note, view):
        _, notice, loaded, rows, any_left = view
        if notice:
            note(notice, "lhot")
        if not rows:
            note(EMPTY if loaded else LOADING)
            return
        if any_left:
            lay.addWidget(button("모두 받기", "buy", lambda _=False: self.arcade.claim()), 0, Qt.AlignRight)
        for key, title, desc, state, btn in rows:
            ml, rl = self.card(lay)
            self.text_block(ml, title, desc)
            if state:
                rl.addWidget(label(state, "lsub"), 0, Qt.AlignRight)
            else:
                rl.addWidget(button(btn, "buy", lambda _=False, k=key: self.arcade.claim([k])), 0, Qt.AlignRight)
