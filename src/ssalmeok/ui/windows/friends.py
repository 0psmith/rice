"""쌀먹 Qt - 친구 (이슈 #158): 마이페이지 '친구' 탭(FriendsTab)과, 순위 창·친구 탭이 같이 쓰는 다른 사람 농장 요약(farm_card).
친구 탭: 닉네임으로 찾아 친구 요청(자동완성), 받은 요청 수락·거절, 보낸 요청 취소, 친구 목록(농장 보기, 끊기).
예전 친구·순위 창의 '친구' 탭을 옮긴 것이고, 순위 창(ui/windows/social.py)에는 순위만 남았습니다.
농장 보기는 그 사람이 마이페이지 '내 농장'에서 보는 카드 그대로입니다 (ui/windows/farm_card.py 의 FarmCard, 이슈 #210:
스킨 배경, 두 칸 요약, 대표 동물·대표 작물, 고른 테두리(이슈 #222). 글자는 view.mypage.friend_card). 대표 동물을 정하지 않았으면 가진 동물 앞 5마리
(view.mypage.other_farm). 서버에 카드 칸이 없으면(예전 서버) 예전 요약(레벨·총 입력·스킨·동물 줄, legacy_card).
로그인 전·온라인 꺼짐·닉네임 전이면 안내와 [계정 창 열기]만. 통신은 ctl.online(OnlineService)의 call 로 스레드에서 합니다."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ssalmeok.ui.quest import poke as poke_quest
from ssalmeok.ui.theme.consts import FARM_ANIMAL
from ssalmeok.ui.theme.images import crop_pixmap
from ssalmeok.ui.widgets.common import button, clear, label, set_tip
from ssalmeok.ui.widgets.nickname import NicknameEdit
from ssalmeok.ui.windows.farm_card import FarmCard
from ssalmeok.view.mypage import (FRIENDS_LOGIN, FRIENDS_NEED_PROFILE, FRIENDS_OFF, crop_label, friend_card,
                                  other_animal_head, other_farm)
from ssalmeok.view.online import animal_name, farm_lines


# ---------- 다른 사람 농장 요약 (순위 창·친구 탭) ----------
def animal_picture(win, aid, size=FARM_ANIMAL):
    """동물 그림 한 장 (서 있는 첫 장, size 크기). 없으면 None"""
    try:
        assets = win.assets
        frames = assets.frames(aid, "idle", False) or assets.frames(aid, "walk", False)
    except Exception:
        frames = None
    if not frames:
        return None
    return frames[0].scaled(size, size, Qt.KeepAspectRatio, Qt.FastTransformation)


def farm_card(win, farm, on_close):
    """보고 있는 농장 카드. farm: {"user_id", "nickname", "data"(friend_farm 결과, 없으면 None)}.
    서버가 카드 칸을 주면 그 친구의 '내 농장' 카드와 같은 FarmCard (이슈 #210), 아니면(예전 서버·올린 기록 없음) 예전 요약"""
    card = friend_card(farm["data"], farm["nickname"]) if farm["data"] else None
    if card is not None:
        return FarmCard(win, card["skin"], card["title"], card["level"], card["stats"], card["animals"], card["crop"],
                        card["crop_tip"], head=button("닫기", "ghost", lambda _=False: on_close()), frame=card["frame"])
    return legacy_card(win, farm, on_close)


def legacy_card(win, farm, on_close):
    """예전 농장 요약 (카드 칸이 없는 예전 서버, 올린 기록이 없을 때): 레벨·총 입력·스킨·동물 수와 대표 작물·동물 줄"""
    fr = QFrame()
    fr.setObjectName("infobox")
    vl = QVBoxLayout(fr)
    vl.setContentsMargins(12, 10, 12, 10)
    vl.setSpacing(4)
    head = clear(QWidget())
    hl = QHBoxLayout(head)
    hl.setContentsMargins(0, 0, 0, 0)
    hl.setSpacing(8)
    hl.addWidget(label(f"{farm['nickname'] or '?'}님의 농장", "rname"))
    hl.addStretch(1)
    hl.addWidget(button("닫기", "ghost", lambda _=False: on_close()))
    vl.addWidget(head)
    data = farm["data"]
    if not data:
        vl.addWidget(label("아직 서버에 올린 기록이 없어요.", "lsub"))
        return fr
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
            pm = animal_picture(win, aid)
            if pm is not None:
                pic = clear(QLabel())
                pic.setPixmap(pm)
                pic.setFixedSize(FARM_ANIMAL + 4, FARM_ANIMAL + 4)
                pic.setAlignment(Qt.AlignCenter)
            else:
                pic = label(animal_name(aid), "tiny")
            set_tip(pic, animal_name(aid))
            ag.addWidget(pic)
        ag.addStretch(1)
        vl.addWidget(grid)
    return fr


# ---------- 마이페이지 '친구' 탭 ----------
class FriendsTab:
    """마이페이지 '친구' 탭. page: MyPageWindow (win·ctl, RowsMixin 의 card·section·text_block, refresh_tab)"""
    KINDS = frozenset({"online"})               # 로그인·닉네임이 바뀌면 다시 그림

    def __init__(self, page, index):
        self.page = page
        self.index = index                      # MYPAGE_TABS 의 번호
        self.svc = page.ctl.online
        self.user = None                        # 이 자료를 받은 사용자 (로그인이 바뀌면 다 버림)
        self.friends = None                     # {"friends", "incoming", "outgoing"}
        self.results = None                     # 찾기 결과
        self.search_text = ""
        self.farm = None                        # 보고 있는 농장: {"user_id", "nickname", "data"}
        self.msg = ""                           # 마지막 결과·오류 안내
        self.loading = set()                    # 받는 중인 것: 'list' / 'search' / 'farm' / 'act-...'
        self.search_edit = None
        self._refocus = False

    def wants(self, kinds):
        return "all" in kinds or bool(self.KINDS & kinds)

    def changed(self, kinds):
        """로그인이 바뀌었으면 받은 것을 버리고, 이 탭이 보이면 다시 받음"""
        if self.check_user() and self.page.tab == self.index and self.page.isVisible():
            self.reload()

    def left(self):
        self.msg = ""

    def redraw(self):
        self.page.refresh_tab(self.index, top=False)

    # ----- 받기 -----
    def ready(self):
        svc = self.svc
        return svc is not None and svc.enabled and svc.logged_in and svc.profile is not None

    def check_user(self):
        uid = self.svc.auth.user_id if self.svc is not None and self.svc.logged_in else None
        if uid != self.user:
            self.user = uid
            self.friends, self.results, self.farm, self.msg = None, None, None, ""
            self.loading.clear()
            return True
        return False

    def reload(self):
        """탭을 열 때·창을 열 때: 친구 목록을 서버에서 다시 받습니다"""
        self.check_user()
        if self.ready():
            self.load_friends()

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
            self.redraw()
        self.svc.call(work, after)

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
            self.redraw()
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
            poke_quest(self.page.ctl)               # 1회성 도전과제 '친구농장 구경해보기' (서버가 셈)
        self._get("farm", lambda: social.friend_farm(user_id), done)

    def close_farm(self):
        self.farm = None
        self.redraw()

    def _act(self, work, ok_msg):
        """친구 요청·수락·거절·취소·끊기: 한 뒤 목록을 다시 받음"""
        def done(res, err):
            if not err:
                self.msg = ok_msg(res) if callable(ok_msg) else ok_msg
                self.load_friends()
                poke_quest(self.page.ctl)           # 1회성 도전과제 '처음으로 친구 등록해보기' (서버가 셈)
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
        if not self.page.confirm("친구 끊기", f"{nickname}님과 친구를 끊을까요?", "끊기", "취소", danger=True):
            return
        social = self.svc.social
        if self.farm and self.farm["user_id"] == user_id:
            self.farm = None
        self._act(lambda: social.remove_friend(user_id), "친구를 끊었어요.")

    def clear_msg(self):
        self.msg = ""
        self.redraw()

    # ----- 그리기 -----
    def note(self, lay, text):
        lb = label(text, "lsub")
        lb.setWordWrap(True)
        lay.addWidget(lb)

    def build(self):
        page = self.page
        self._refocus = self.search_edit is not None and _alive(self.search_edit) and self.search_edit.hasFocus()
        self.search_edit = None
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(12, 4, 12, 12)
        lay.setSpacing(8)
        if not self.ready():
            self.fill_login(lay)
        else:
            if self.msg:
                ml, rl = page.card(lay)
                page.text_block(ml, "안내", self.msg)
                rl.addWidget(button("닫기", "ghost", lambda _=False: self.clear_msg()), 0, Qt.AlignRight)
            if "farm" in self.loading:
                self.note(lay, "농장을 불러오는 중...")
            elif self.farm is not None:
                lay.addWidget(farm_card(page.win, self.farm, self.close_farm))
            self.fill_friends(lay)
        lay.addStretch(1)
        return content

    def after_swap(self):
        """목록을 갈아 끼운 뒤: 찾기 칸에 치던 중이었으면 포커스를 돌려줌"""
        if self._refocus and self.search_edit is not None:
            self.search_edit.setFocus()
            self.search_edit.setCursorPosition(len(self.search_text))
        self._refocus = False

    def fill_login(self, lay):
        page, svc = self.page, self.svc
        ml, rl = page.card(lay)
        if svc is None or not svc.enabled:
            page.text_block(ml, FRIENDS_OFF, "")
            return
        title, desc = FRIENDS_NEED_PROFILE if svc.logged_in and svc.need_profile else FRIENDS_LOGIN
        page.text_block(ml, title, desc)
        rl.addWidget(button("계정 창 열기", "buy", lambda _=False: page.win.open_account()), 0, Qt.AlignRight)

    def fill_friends(self, lay):
        page = self.page
        page.section(lay, "친구 찾기")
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
                ml, rl = page.card(lay)
                page.text_block(ml, p.get("nickname") or "?", "")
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
            page.section(lay, f"받은 요청 {len(lists['incoming'])}")
            for f in lists["incoming"]:
                ml, rl = page.card(lay)
                page.text_block(ml, f["nickname"] or "?", "친구가 되고 싶어 해요")
                btns = clear(QWidget())
                bl = QHBoxLayout(btns)
                bl.setContentsMargins(0, 0, 0, 0)
                bl.setSpacing(4)
                bl.addWidget(button("수락", "buy", lambda _=False, i=f["id"]: self.respond(i, True)))
                bl.addWidget(button("거절", "ghost", lambda _=False, i=f["id"]: self.respond(i, False)))
                rl.addWidget(btns, 0, Qt.AlignRight)
        if lists["outgoing"]:
            page.section(lay, f"보낸 요청 {len(lists['outgoing'])}")
            for f in lists["outgoing"]:
                ml, rl = page.card(lay)
                page.text_block(ml, f["nickname"] or "?", "상대가 수락하면 친구가 돼요")
                rl.addWidget(button("취소", "ghost", lambda _=False, u=f["user_id"]: self.cancel_request(u)),
                             0, Qt.AlignRight)
        page.section(lay, f"친구 {len(lists['friends'])}")
        if not lists["friends"]:
            self.note(lay, "아직 친구가 없어요. 위에서 닉네임으로 찾아 친구 요청을 보내 보세요.")
        for f in lists["friends"]:
            ml, rl = page.card(lay)
            page.text_block(ml, f["nickname"] or "?", "")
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


def _alive(widget):
    """아직 지워지지 않은 위젯인지 (갈아 끼운 목록의 옛 위젯은 나중에 지워짐)"""
    try:
        widget.objectName()
        return True
    except RuntimeError:
        return False

