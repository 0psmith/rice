"""쌀먹 Qt - 계정 창. 로그인(Google·카카오·디스코드), 처음 로그인의 닉네임 정하기, 닉네임·순위 공개, 기록 동기화 상태,
로그인 방법 연결·끊기, 계정 합치기, 로그아웃, 계정 삭제를 한 목록(구역별 카드)으로 보여 줍니다.
일은 모두 ctl.online(ui/online.py 의 OnlineService)이 하고, 이 창은 changed 'online' 을 받아 다시 그립니다.
서버가 '매크로 의심' 표시를 했으면(svc.flagged) 맨 위에 빨간 테두리 안내 줄을 보여 줍니다 (warn_row, 순위 창도 같이 씀).
닉네임: 처음 정하기는 무료(svc.create_profile), 바꾸기는 보석 NICK_GEMS 개(ctl.change_nickname: 서버에서 바뀐 뒤에만 뺌).
입력 칸 옆 글자 수와 칸 아래 안내는 칠 때마다 고치고(창 전체를 다시 그리지 않음), 보석이 바뀌면(money) 버튼만 다시 켜고 끕니다."""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLineEdit, QMessageBox, QVBoxLayout, QWidget

from ssalmeok.core.balance.account import NICK_GEMS
from ssalmeok.net import config
from ssalmeok.net.account import NICK_MAX
from ssalmeok.ui.online import LINK, LOGIN, MERGE
from ssalmeok.ui.theme.consts import ACCOUNT_LIST_H
from ssalmeok.ui.theme.style import skin_colors
from ssalmeok.ui.widgets.common import button, clear, label, set_tip
from ssalmeok.ui.widgets.popup import PopupWindow, modal, modal_active
from ssalmeok.ui.widgets.rows import RowsMixin
from ssalmeok.ui.windows.sync_choice import summary_card
from ssalmeok.view.online import (CONFLICT, NICK_FREE_NOTE, NICK_PLACEHOLDER, NICK_SAME, OFFLINE, OTHER_DEVICE, OUTDATED,
                                  PRIVACY_NOTE, SYNCED, SYNCING, flag_texts, names_text, nick_confirm_text, nick_cost_text,
                                  nick_count_text, nick_gems_short, nick_problem, outdated_text, provider_name, role_name,
                                  status_text)

STATUS_DESC = {SYNCED: "다른 컴퓨터에서 로그인해도 같은 기록으로 이어 할 수 있어요. 바뀐 것은 1분마다 올려요.",
               SYNCING: "서버와 기록을 맞추고 있어요.",
               OFFLINE: "서버에 연결하지 못했어요. 게임은 그대로 이 컴퓨터에 저장되고, 연결되면 다시 올려요.",
               CONFLICT: "이 컴퓨터와 서버의 기록이 서로 달라요. 남길 기록을 골라 주세요.",
               OTHER_DEVICE: "다른 기기에서 하고 있어서 이 컴퓨터 기록은 올리지 않고 있어요."}
HELPER_DESC = ("같은 계정으로 켜 둔 다른 기기의 농장에 여기서 친 횟수를 더하고 있어요. 화면은 20초마다 주 기기의 농장으로 맞춰요. "
               "사기·수확·뽑기·꾸미기는 주 기기에서만 할 수 있어요.")
HELPER_OFFLINE_DESC = "서버에 연결하지 못했어요. 친 횟수는 이 컴퓨터에 모아 두었다가 연결되면 보내요."
MAIN_DESC = "다른 기기에서 친 횟수도 이 컴퓨터의 농장에 더해져요. 바뀐 것은 바로 서버에 올려요."
WARN_RED = "#e5534b"            # 경고 줄 테두리 (스킨 색에 빨강이 없어 여기서 정함)


def _mix(a, b, t):
    """색 a 에 색 b 를 t 만큼 섞은 '#rrggbb'"""
    ca, cb = QColor(a), QColor(b)
    return QColor(round(ca.red() + (cb.red() - ca.red()) * t), round(ca.green() + (cb.green() - ca.green()) * t),
                  round(ca.blue() + (cb.blue() - ca.blue()) * t)).name()


def warn_row(ctl, title, desc=""):
    """빨간 테두리 안내 줄 (매크로 의심 표시). 바탕은 지금 스킨의 판 색에 빨강을 조금 섞고, 제목은 빨강
    (밝은 스킨이면 진하게, 어두운 스킨이면 연하게). 계정 창 맨 위와 순위 창 순위표 위에 씁니다."""
    c = skin_colors(ctl.look_ids()[0])
    light = QColor(c["PANEL"]).lightness() > 128
    fr = QFrame()
    fr.setObjectName("warnrow")
    fr.setStyleSheet(f"QFrame#warnrow {{ background: {_mix(c['PANEL'], WARN_RED, 0.10 if light else 0.14)}; "
                     f"border: 1px solid {WARN_RED}; border-radius: 8px; }}")
    vl = QVBoxLayout(fr)
    pad = 10 if desc else 6
    vl.setContentsMargins(12, pad, 12, pad)
    vl.setSpacing(2)
    t = label(title, "rname" if desc else "rdesc")
    t.setWordWrap(True)
    t.setStyleSheet(f"color: {'#c0392b' if light else '#ff8a80'};")
    vl.addWidget(t)
    if desc:
        d = label(desc, "rdesc")
        d.setWordWrap(True)
        vl.addWidget(d)
    return fr


class AccountWindow(RowsMixin, PopupWindow):
    KINDS = frozenset({"online", "money"})      # money: 보석 수 (닉네임 바꾸기 버튼만 고침)

    def __init__(self, win):
        super().__init__(win, "계정", "accountwin")
        self.svc = self.ctl.online
        self.nick_edit = None           # 지금 보이는 닉네임 칸 (다시 그려도 쓰던 글과 커서를 이어 감)
        self.nick_text = ""
        self.nick_err = ""              # 보낸 뒤 서버가 돌려준 오류 (다시 치면 지움)
        self.editing_nick = False       # 닉네임 바꾸기 중
        self.nick_busy = False          # 닉네임 바꾸기를 서버에 보내고 기다리는 중
        self.nick_ok = self.nick_count = self.nick_hint = self.nick_cost = None     # 지금 보이는 닉네임 편집기 부품
        self.rename_btn = self.rename_note = None   # [닉네임 바꾸기]와 보석이 모자랄 때 카드에 보이는 글
        self.merge_pick = False         # 계정 합치기: 합칠 계정의 로그인 방법 고르는 중
        self.scroll = self.make_scroll(ACCOUNT_LIST_H)
        self.outer.addWidget(self.scroll)
        mgr = getattr(win, "updates", None)         # 업데이트 확인 결과를 '더 새 버전 기록' 안내에 보여 줌
        if mgr is not None:
            mgr.checked.connect(self._update_checked)
        self.refresh()

    # ----- 갱신 -----
    def on_changed(self, kinds):
        if kinds <= {"money"}:          # 키를 칠 때마다 옴: 다시 그리지 않고 보석에 따라 버튼만
            self.update_nick()
            return
        self.refresh()

    def refresh(self):
        if modal_active():
            self.defer({"all"})
            return
        self.take_pending()
        focus = self.nick_edit is not None and self.nick_edit.hasFocus()
        cursor = self.nick_edit.cursorPosition() if self.nick_edit is not None else 0
        self.nick_edit = self.nick_ok = self.nick_count = self.nick_hint = self.nick_cost = None
        self.rename_btn = self.rename_note = None
        content = QWidget()
        sub, line = (skin_colors(self.ctl.look_ids()[0])[k] for k in ("SUB", "LINE"))
        content.setStyleSheet(f"QPushButton#buy:disabled {{ background: {line}; color: {sub}; }} "     # 꺼진 버튼이 보이게
                              f"QPushButton#ghost:disabled {{ color: {sub}; }}")
        lay = QVBoxLayout(content)
        lay.setContentsMargins(12, 4, 12, 12)
        lay.setSpacing(8)
        self.fill(lay)
        lay.addStretch(1)
        self.swap(self.scroll, content)
        self.update_nick()
        if self.nick_edit is not None and focus:
            self.nick_edit.setFocus()
            self.nick_edit.setCursorPosition(cursor)

    def fill(self, lay):
        svc = self.svc
        if svc is None or not svc.enabled:
            ml, _ = self.card(lay)
            self.text_block(ml, "온라인 기능을 쓸 수 없어요", "이 버전에는 서버 설정이 없어요. 게임은 그대로 할 수 있어요.")
            return
        if svc.flagged and svc.logged_in and svc.profile is not None:
            title, desc, _ = flag_texts(svc.flag_reason)                   # 까닭(매크로 / 디버그·파일 변경)에 맞는 글
            lay.addWidget(warn_row(self.ctl, title, desc))                  # 맨 위에 (스크롤하지 않아도 보이게)
        self.fill_messages(lay)
        if svc.login_kind is not None:
            self.fill_waiting(lay)
            return
        if not svc.logged_in:
            self.fill_login(lay)
        elif svc.need_profile:
            self.fill_first(lay)
        else:
            self.fill_account(lay)

    def fill_messages(self, lay):
        svc = self.svc
        if svc.error:
            ml, rl = self.card(lay)
            self.text_block(ml, "잘 안 됐어요", svc.error)
            rl.addWidget(button("닫기", "ghost", lambda _=False: self.clear_messages()), 0, Qt.AlignRight)
        if svc.notice:
            ml, rl = self.card(lay)
            self.text_block(ml, "안내", svc.notice)
            rl.addWidget(button("닫기", "ghost", lambda _=False: self.clear_messages()), 0, Qt.AlignRight)

    def _update_checked(self, *_):
        """업데이트 확인이 끝남: 더 새 버전 안내에 결과를 보여 줌 (숨겨져 있거나 확인 상자가 떠 있으면 미룸)"""
        if self.svc is not None and self.svc.status == OUTDATED:
            self._on_changed(frozenset({"online"}))

    def clear_messages(self):
        self.svc.error = self.svc.notice = ""
        self.refresh()

    # ----- 로그인 전 -----
    def fill_login(self, lay):
        self.section(lay, "로그인")
        ml, _ = self.card(lay)
        self.text_block(ml, "로그인하면 좋은 점",
                        "다른 컴퓨터(PC·Mac)에서도 같은 기록으로 이어 하고, 친구와 순위를 볼 수 있어요. "
                        "로그인하지 않아도 게임은 지금처럼 다 할 수 있어요.")
        for p in config.PROVIDERS:
            self.action(lay, f"{provider_name(p)}로 로그인", "", "로그인", lambda _=False, p=p: self.svc.login(p), "buy")
        self.section(lay, "무엇이 공유되나요")
        ml, _ = self.card(lay)
        self.text_block(ml, "공유되는 것", PRIVACY_NOTE)

    def fill_waiting(self, lay):
        svc = self.svc
        name = provider_name(svc.login_provider)
        title = {LOGIN: f"브라우저에서 {name} 로그인을 마쳐 주세요",
                 LINK: f"브라우저에서 {name} 연결을 마쳐 주세요",
                 MERGE: f"브라우저에서 합칠 계정({name})으로 로그인해 주세요"}.get(svc.login_kind, "로그인 중")
        self.section(lay, "로그인 중")
        ml, rl = self.card(lay)
        self.text_block(ml, title, "로그인이 끝나면 쌀먹으로 돌아와요. 브라우저가 열리지 않았으면 [브라우저 다시 열기]를 눌러 주세요.")
        b = button("브라우저 다시 열기", "ghost", lambda _=False: svc.reopen_browser())
        b.setEnabled(bool(svc.login_url))
        rl.addWidget(b, 0, Qt.AlignRight)
        rl.addWidget(button("취소", "ghost", lambda _=False: svc.cancel_login()), 0, Qt.AlignRight)

    # ----- 닉네임 칸 (처음 정하기 / 바꾸기) -----
    def nick_box(self, ml, btn_text, on_ok, on_cancel=None, cost=False):
        """닉네임 칸 + 글자 수 + 버튼 + 칸 아래 안내 글. cost: 바꾸기 편집기 (보석 값 줄을 보임).
        칸은 앞뒤 공백 자리로 NICK_MAX 보다 조금 더 받고, 12자를 넘으면 글자 수와 안내 글로 알리고 버튼을 끕니다
        (붙여 넣은 긴 이름이 말없이 잘리지 않게)."""
        row = clear(QWidget())
        hl = QHBoxLayout(row)
        hl.setContentsMargins(0, 4, 0, 0)
        hl.setSpacing(6)
        ed = QLineEdit(self.nick_text)
        ed.setMaxLength(NICK_MAX + 4)
        ed.setPlaceholderText(NICK_PLACEHOLDER)
        ed.textChanged.connect(self._nick_typed)
        ed.returnPressed.connect(on_ok)
        hl.addWidget(ed, 1)
        self.nick_count = label("", "rdesc", align=Qt.AlignRight | Qt.AlignVCenter)
        self.nick_count.setMinimumWidth(48)         # 글자 수가 바뀌어도 칸 너비가 흔들리지 않게
        hl.addWidget(self.nick_count)
        self.nick_ok = button(btn_text, "buy", lambda _=False: on_ok())
        hl.addWidget(self.nick_ok)
        if on_cancel is not None:
            hl.addWidget(button("취소", "ghost", lambda _=False: on_cancel()))
        ml.addWidget(row)
        if cost:
            self.nick_cost = label("", "rdesc")
            ml.addWidget(self.nick_cost)
        self.nick_hint = label("", "gold9")
        self.nick_hint.setWordWrap(True)
        ml.addWidget(self.nick_hint)
        self.nick_edit = ed

    def _nick_typed(self, text):
        self.nick_text = text
        self.nick_err = ""
        self.update_nick()

    def nick_state(self):
        """지금 칸의 글로 누를 수 없는 까닭 (view/online.py 의 nick_problem: "" 누를 수 있음, None 빈 칸)"""
        if self.editing_nick:
            return nick_problem(self.nick_text, self.svc.nickname, self.ctl.game.gems)
        return nick_problem(self.nick_text)

    def update_nick(self):
        """글자 수, 칸 아래 안내, [시작하기]/[바꾸기]·[닉네임 바꾸기]를 켤지를 지금 글과 보석으로 고칩니다 (다시 그리지 않음)."""
        gems = self.ctl.game.gems
        short = nick_gems_short(gems)
        if self.rename_btn is not None:
            self.rename_btn.setEnabled(not short)
            set_tip(self.rename_btn, short or f"보석 {NICK_GEMS}개로 닉네임을 바꿔요")
        if self.rename_note is not None:
            if self.rename_note.text() != short:
                self.rename_note.setText(short)
            self.rename_note.setVisible(bool(short))
        if self.nick_edit is None:
            return
        problem = self.nick_state()
        if self.nick_count is not None:
            self.nick_count.setText(nick_count_text(self.nick_text))
        if self.nick_cost is not None:
            self.nick_cost.setText(nick_cost_text(gems))
        if self.nick_ok is not None:
            self.nick_ok.setEnabled(problem == "" and not self.nick_busy)
            set_tip(self.nick_ok, "보내는 중이에요" if self.nick_busy else (problem or ""))
        if self.nick_hint is not None:
            msg = self.nick_err or ("" if problem == NICK_SAME else problem or "")    # 고치기 전 그대로면 말풍선만
            if self.nick_hint.text() != msg:
                self.nick_hint.setText(msg)
            self.nick_hint.setVisible(bool(msg))

    # ----- 처음 로그인 (프로필 없음) -----
    def fill_first(self, lay):
        self.section(lay, "처음 오셨나요?")
        ml, _ = self.card(lay)
        self.text_block(ml, "처음이에요", "쌀먹에서 쓸 닉네임을 정해 주세요. 친구와 순위표에 이 이름이 보여요. " + NICK_FREE_NOTE)
        self.nick_box(ml, "시작하기", self.submit_new)
        QTimer.singleShot(0, self.nick_edit, self.nick_edit.setFocus)   # 바로 입력할 수 있게 (창이 다시 그려져 없어지면 안 부름)
        ml, rl = self.card(lay)
        self.text_block(ml, "다른 방법으로 이미 가입했어요",
                        "방금 만들어진 빈 계정을 지우고 로그아웃해요. 원래 쓰던 방법으로 로그인한 뒤, "
                        "계정 창에서 이 방법을 '연결하기' 하면 둘 다 같은 계정이 돼요.")
        rl.addWidget(button("빈 계정 지우기", "ghost", lambda _=False: self.svc.cleanup_new()), 0, Qt.AlignRight)
        self.section(lay, "무엇이 공유되나요")
        ml, _ = self.card(lay)
        self.text_block(ml, "공유되는 것", PRIVACY_NOTE)

    def submit_new(self):
        """[시작하기] (처음 닉네임, 무료)"""
        if self.nick_state() != "":
            self.update_nick()
            return
        self.nick_err = ""
        self.svc.create_profile(self.nick_text, self._nick_result)

    def _nick_result(self, err):
        self.nick_busy = False
        self.nick_err = err
        if not err:
            self.nick_text = ""
            self.editing_nick = False
        self.refresh()

    # ----- 로그인한 뒤 -----
    def fill_account(self, lay):
        svc = self.svc
        prof = svc.profile or {}
        merging = svc.merge is not None or self.merge_pick
        if merging:                                 # 합치기 진행 중이면 맨 위에 (스크롤하지 않아도 보이게)
            self.fill_merge(lay)
        self.section(lay, "내 계정")
        ml, rl = self.card(lay)
        self.text_block(ml, svc.nickname or "(닉네임 없음)", f"권한: {role_name(prof.get('role'))}")
        if self.editing_nick:
            self.nick_box(ml, "바꾸기", self.submit_rename, self.stop_rename, cost=True)
        else:
            self.rename_btn = button("닉네임 바꾸기", "ghost", lambda _=False: self.start_rename())
            rl.addWidget(self.rename_btn, 0, Qt.AlignRight)
            self.rename_note = label("", "rdesc")
            self.rename_note.setWordWrap(True)
            ml.addWidget(self.rename_note)
        self.toggle(lay, "전체 순위에 보이기", "끄면 전체 순위표에 나오지 않아요 (친구 순위에는 나와요)",
                    bool(prof.get("public_rank", True)), lambda on: svc.set_public_rank(on))
        self.fill_sync(lay)
        self.fill_identities(lay)
        if not merging:
            self.fill_merge(lay)
        self.section(lay, "그 밖에")
        self.action(lay, "로그아웃", "이 컴퓨터에서 로그아웃해요. 이 컴퓨터의 기록은 그대로예요.", "로그아웃",
                    lambda _=False: svc.logout())
        self.action(lay, "계정 삭제", "서버에 있는 내 기록, 닉네임, 친구, 순위를 모두 지워요. 이 컴퓨터의 기록은 그대로예요.",
                    "계정 삭제...", lambda _=False: self.request_delete())

    def start_rename(self):
        self.editing_nick = True
        self.nick_text = self.svc.nickname
        self.nick_err = ""
        self.refresh()
        if self.nick_edit is not None:
            self.nick_edit.setFocus()
            self.nick_edit.selectAll()

    def stop_rename(self):
        self.editing_nick = False
        self.nick_err = ""
        self.refresh()

    def submit_rename(self):
        """[바꾸기]: 한 번 묻고 ctl.change_nickname (서버에서 바뀐 뒤에만 보석을 뺌). 결과는 _nick_result 로."""
        if self.nick_busy or self.nick_state() != "":
            self.update_nick()
            return
        if not self.confirm("닉네임 바꾸기", nick_confirm_text(self.nick_text), "바꾸기", icon=QMessageBox.Question):
            return
        self.nick_err = ""
        res = self.ctl.change_nickname(self.nick_text, self._nick_result)
        if res == "sent":
            self.nick_busy = True
        elif res == "gems":
            self.nick_err = nick_gems_short(self.ctl.game.gems)
        elif res == "same":
            self.nick_err = NICK_SAME
        elif res == "offline":
            self.nick_err = "로그인이 풀렸어요. 다시 로그인해 주세요."
        self.update_nick()                          # 'blocked' 는 같이 치기 안내 상자가 따로 뜸

    def fill_sync(self, lay):
        svc = self.svc
        self.section(lay, "기록 동기화")
        if svc.helping and svc.status != OUTDATED:
            self.fill_helper(lay)
            return
        if svc.status == OUTDATED:
            self.fill_outdated(lay)
            return
        ml, rl = self.card(lay)
        if svc.helpers and svc.status in (SYNCED, SYNCING, OFFLINE):
            self.text_block(ml, f"이 컴퓨터가 주 기기예요 · 같이 치는 기기: {names_text(svc.helpers)}", MAIN_DESC)
            b = button("지금 동기화", "ghost", lambda _=False: svc.sync_now())
            b.setEnabled(not svc.sync_busy)
            rl.addWidget(b, 0, Qt.AlignRight)
            return
        self.text_block(ml, status_text(svc.status, svc.other_name), STATUS_DESC.get(svc.status, ""))
        if svc.status == CONFLICT:
            b = button("기록 고르기", "buy", lambda _=False: svc.sync_now())
        elif svc.status == OTHER_DEVICE:
            b = button("여기서 이어 하기", "buy", lambda _=False: svc.take_over())
        else:
            b = button("지금 동기화", "ghost", lambda _=False: svc.sync_now())
        b.setEnabled(not svc.sync_busy)
        rl.addWidget(b, 0, Qt.AlignRight)

    def fill_helper(self, lay):
        """같이 치는 중: 주 기기 이름과 [여기를 주 기기로]"""
        svc = self.svc
        ml, rl = self.card(lay)
        desc = HELPER_OFFLINE_DESC if svc.status == OFFLINE else HELPER_DESC
        self.text_block(ml, f"같이 치기 중 · 주 기기: {svc.other_name or '이름 모름'}", desc)
        b = button("여기를 주 기기로", "buy", lambda _=False: svc.take_over())
        b.setEnabled(not svc.sync_busy)
        set_tip(b, "이 컴퓨터가 농장을 맡아요. 지금 주 기기는 같이 치는 기기가 돼요")
        rl.addWidget(b, 0, Qt.AlignRight)

    def fill_outdated(self, lay):
        """서버 기록을 더 새 버전이 썼음: 안내와 [업데이트 확인] (설정 창의 '지금 확인'과 같은 UpdateManager.check)
        같이 치는 중이면 횟수는 계속 보낸다는 것도 알려 줍니다."""
        svc = self.svc
        ml, rl = self.card(lay)
        desc = outdated_text(svc.server_version)
        if svc.helping:
            desc = (f"주 기기({svc.other_name or '이름 모름'})가 더 새 버전이에요. 여기서 친 횟수는 계속 그 농장에 더해지지만, "
                    "화면은 이 컴퓨터 기록 그대로예요. " + desc)
        self.text_block(ml, status_text(svc.status, svc.other_name, svc.server_version), desc)
        mgr = getattr(self.win, "updates", None)
        if mgr is not None:
            if mgr.status:
                note = label(f"업데이트: {mgr.status}", "rdesc")
                note.setWordWrap(True)
                ml.addWidget(note)
            b = button("업데이트 확인", "buy", lambda _=False: mgr.check(True))
            b.setEnabled(not (mgr.busy or mgr.downloading))
            rl.addWidget(b, 0, Qt.AlignRight)
        b = button("다시 확인", "ghost", lambda _=False: svc.sync_now())
        b.setEnabled(not svc.sync_busy)
        set_tip(b, "서버 기록의 버전을 다시 확인해요")
        rl.addWidget(b, 0, Qt.AlignRight)

    def fill_identities(self, lay):
        svc = self.svc
        ids = svc.identities()
        linked = {i["provider"]: i for i in ids}
        self.section(lay, "로그인 방법")
        for p in list(config.PROVIDERS) + [p for p in linked if p not in config.PROVIDERS]:
            name = provider_name(p)
            if p in linked:
                b = self.action(lay, name, "연결됨 · 이 방법으로 로그인할 수 있어요", "연결 끊기",
                                lambda _=False, i=linked[p]["identity_id"], n=name: self.request_unlink(i, n),
                                enabled=len(ids) > 1)
                if len(ids) <= 1:
                    set_tip(b, "로그인 방법이 하나뿐이라 끊을 수 없어요")
            else:
                self.action(lay, name, "연결하면 이 방법으로도 같은 계정에 로그인해요", "연결하기",
                            lambda _=False, p=p: svc.link(p))
        if svc.identity_taken:
            name = provider_name(svc.identity_taken)
            self.action(lay, f"{name}은(는) 다른 계정에 연결돼 있어요",
                        "그 방법으로 따로 만든 계정이 있는 것 같아요. 계정 합치기로 두 계정을 하나로 만들 수 있어요.",
                        "계정 합치기", lambda _=False, p=svc.identity_taken: svc.start_merge(p), "buy")

    def fill_merge(self, lay):
        svc = self.svc
        m = svc.merge
        self.section(lay, "계정 합치기")
        if m is None and not self.merge_pick:
            self.action(lay, "따로 만든 계정 합치기",
                        "다른 로그인 방법으로 따로 만든 계정이 있으면 지금 계정으로 합쳐요. "
                        "친구와 권한은 옮겨지고, 기록은 둘 중 하나를 골라요.",
                        "합치기...", lambda _=False: self.pick_merge(True))
            return
        if m is None:
            ml, rl = self.card(lay)
            self.text_block(ml, "합칠 계정의 로그인 방법을 골라 주세요",
                            "브라우저에서 합칠 계정으로 로그인해요. 지금 로그인은 그대로예요.")
            for p in config.PROVIDERS:
                rl.addWidget(button(provider_name(p), "ghost", lambda _=False, p=p: self.begin_merge(p)), 0, Qt.AlignRight)
            rl.addWidget(button("그만두기", "ghost", lambda _=False: self.pick_merge(False)), 0, Qt.AlignRight)
            return
        step = m.get("step")
        if step == "choose":
            other = m.get("nickname") or "닉네임 없음"
            ml, _ = self.card(lay)
            self.text_block(ml, f"'{other}' 계정을 지금 계정으로 합쳐요",
                            f"합치면 '{other}' 계정은 없어지고 되돌릴 수 없어요. 남길 기록을 골라 주세요. "
                            "남기지 않은 기록은 지워져요.")
            row = clear(QWidget())
            hl = QHBoxLayout(row)
            hl.setContentsMargins(0, 0, 0, 0)
            hl.setSpacing(10)
            hl.addWidget(summary_card(f"이 계정 기록 ({svc.nickname})", m.get("primary")), 1)
            hl.addWidget(summary_card(f"합칠 계정 기록 ({other})", m.get("secondary")), 1)
            lay.addWidget(row)
            btns = clear(QWidget())
            bl = QHBoxLayout(btns)
            bl.setContentsMargins(0, 0, 0, 0)
            bl.setSpacing(6)
            bl.addStretch(1)
            bl.addWidget(button("그만두기", "ghost", lambda _=False: svc.cancel_merge()))
            bl.addWidget(button("이 계정 기록 남기기", "buy", lambda _=False: self.request_merge("primary")))
            bl.addWidget(button("합칠 계정 기록 남기기", "buy", lambda _=False: self.request_merge("secondary")))
            lay.addWidget(btns)
        elif step == "working":
            ml, _ = self.card(lay)
            self.text_block(ml, "합치는 중이에요...", "잠시만 기다려 주세요.")
        elif step == "done":
            freed = m.get("freed") or []
            desc = ("합친 계정에서 쓰던 로그인 방법을 연결하면 그 방법으로도 이 계정에 로그인해요."
                    if freed else "이제 한 계정으로 쓸 수 있어요.")
            ml, rl = self.card(lay)
            self.text_block(ml, "계정을 합쳤어요", desc)
            for p in freed:
                rl.addWidget(button(f"{provider_name(p)} 연결하기", "buy", lambda _=False, p=p: svc.link(p)),
                             0, Qt.AlignRight)
            rl.addWidget(button("닫기", "ghost", lambda _=False: svc.cancel_merge()), 0, Qt.AlignRight)

    def pick_merge(self, on):
        self.merge_pick = bool(on)
        self.refresh()

    def begin_merge(self, provider):
        self.merge_pick = False
        self.svc.start_merge(provider)

    # ----- 확인 상자 -----
    def confirm(self, title, text, yes, no="취소", icon=QMessageBox.Warning):
        box = QMessageBox(self)
        box.setWindowTitle(title)
        box.setText(text)
        box.setIcon(icon)
        yb = box.addButton(yes, QMessageBox.YesRole)
        nb = box.addButton(no, QMessageBox.NoRole)
        box.setDefaultButton(nb)
        with modal():
            box.exec()
        return box.clickedButton() is yb

    def request_unlink(self, identity_id, name):
        if self.confirm("연결 끊기", f"{name} 로그인 연결을 끊을까요?\n끊으면 {name}(으)로는 이 계정에 로그인할 수 없어요.",
                        "연결 끊기"):
            self.svc.unlink(identity_id)

    def request_merge(self, keep):
        which = "이 계정 기록" if keep == "primary" else "합칠 계정 기록"
        if self.confirm("계정 합치기", f"{which}을 남기고 두 계정을 합칠까요?\n합친 뒤에는 되돌릴 수 없어요.", "합치기"):
            self.svc.finish_merge(keep)

    def request_delete(self):
        if not self.confirm("계정 삭제", "계정을 지울까요?\n서버에 있는 내 기록, 닉네임, 친구, 순위가 모두 지워져요. "
                            "이 컴퓨터의 기록은 그대로 남아요.", "다음"):
            return
        if not self.confirm("계정 삭제 (마지막 확인)", "정말 지울까요? 지운 계정은 되돌릴 수 없어요.", "계정 삭제"):
            return
        self.svc.delete_account()
