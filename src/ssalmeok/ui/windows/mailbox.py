"""쌀먹 Qt - 우편함 창 (MailboxWindow, 우클릭 "우편함"). 오락실 주간 보상(1~3등) 우편을 보여 주고 받습니다.
- 줄마다 게임·등수, 그 주(월~일)·보석, 받지 않았으면 [받기], 받았으면 "받음 · 12월 7일". 최근 것이 위. 받은 우편도 남습니다.
- 받을 것이 있으면 맨 위에 [모두 받기]. 받은 결과(ctl.arcade.bonus)는 맨 위 안내 줄에.
- 로그인하지 않았으면 안내와 [계정 창 열기], 같이 치는 기기면 버튼을 끄고 까닭을 보입니다.
우편 읽기·받기는 모두 ctl.arcade (ui/arcade.py 의 ArcadeService)가 맡고, 이 창은 mail 을 그리고 claim 을 부르기만 합니다.
창을 열 때마다 우편함을 다시 읽습니다(refresh). 글자는 view/arcade.py 의 mail_row."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QVBoxLayout, QWidget

from ssalmeok.core.arcade import GAME_BY_ID
from ssalmeok.ui.widgets.common import button, label
from ssalmeok.ui.widgets.popup import PopupWindow, modal_active
from ssalmeok.ui.widgets.rows import RowsMixin
from ssalmeok.view.arcade import mail_row

LIST_H = 420                    # 목록 높이
LOGIN_HINT = "로그인하면 우편함을 볼 수 있어요"
EMPTY = "아직 받은 우편이 없어요. 오락실 주간 순위 1~3등이면 월요일에 보상이 와요."
HELPER = "같이 치는 기기에서는 받을 수 없어요. 주 기기에서 받아 주세요."
LOADING = "불러오는 중…"


class MailboxWindow(RowsMixin, PopupWindow):
    KINDS = frozenset({"money", "online"})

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

    def refresh_list(self):
        if modal_active():
            self.defer({"all"})
            return
        self.take_pending()
        if self.arcade.mail_user is not None:
            self.loaded = True
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(12, 4, 12, 12)
        lay.setSpacing(8)

        def note(text, obj="lsub"):
            lb = label(text, obj)
            lb.setWordWrap(True)
            lay.addWidget(lb)

        on = getattr(self.ctl, "online", None)
        if on is None or not on.enabled or not on.logged_in:
            note(LOGIN_HINT)
            if on is not None and on.enabled:
                lay.addWidget(button("계정 창 열기", "ghost", lambda _=False: self.win.open_account()), 0, Qt.AlignLeft)
        else:
            self.fill(lay, note, can_claim=self.arcade.server_ready())
        lay.addStretch(1)
        self.swap(self.scroll, content)

    def fill(self, lay, note, can_claim):
        if self.notice:
            note(self.notice, "lhot")
        mail = self.arcade.mail
        if not mail:
            note(EMPTY if self.loaded else LOADING)
            return
        if not can_claim:
            note(HELPER)
        waiting = self.arcade.unclaimed()
        if waiting and can_claim:
            lay.addWidget(button("모두 받기", "buy", lambda _=False: self.arcade.claim()), 0, Qt.AlignRight)
        for m in mail:
            game = GAME_BY_ID.get(m["game"])
            claimed = self.arcade.claimed(m)
            title, desc, state = mail_row(m, game["name"] if game else m["game"], claimed)
            ml, rl = self.card(lay)
            self.text_block(ml, title, desc)
            if claimed:
                rl.addWidget(label(state, "lsub"), 0, Qt.AlignRight)
            else:
                b = button("받기", "buy", lambda _=False, i=m["id"]: self.arcade.claim([i]))
                b.setEnabled(can_claim)
                rl.addWidget(b, 0, Qt.AlignRight)
