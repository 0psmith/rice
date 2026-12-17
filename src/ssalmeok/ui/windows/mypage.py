"""쌀먹 Qt - 마이페이지 창 (대메뉴 > 마이페이지, 이슈 #156). 틀은 ui.widgets.popup.PopupWindow.
탭: 내 농장 / 내동물 / 효과 / 도감 / 친구 (MYPAGE_TABS). 탭마다 스크롤 목록이 따로 있고(QStackedWidget), 처음 보일 때 만들고
바뀜(changed)이 그 탭에 상관있을 때만 다시 만듭니다 (안 보이는 탭은 표시만 해 두었다가 열 때).
- 내동물: 예전 뽑기 창 '내 동물' 탭 (ui/windows/mypage_animals.py, 이슈 #158)
- 효과: 가진 효과 켜고 끄기. 예전 설정 창 '효과' 탭 (ui/windows/mypage_effects.py, 이슈 #263)
- 도감: 작물 / 배경 / 동물 / 효과 칸 (ui/windows/mypage_dex.py, 이슈 #157)
- 친구: 예전 친구·순위 창 '친구' 탭 (ui/windows/friends.py, 이슈 #158)
계정 창은 설정 > 일반의 '계정' 구역에서 엽니다(이슈 #208). MainWindow.open_mypage(tab) 로 탭을 골라 엽니다.

내 농장 탭 (기획 시안 배치):
- 위 카드(ui/windows/farm_card.py 의 FarmCard): 지금 스킨의 배경 그림 첫 프레임 위에
  첫 줄 '<닉네임>님의 농장'(로그인 전이면 '내 농장') 옆에 'Lv.17', 그 아래 통계 두 열
  (총 타자수 | 총 마우스 입력, 작물 | 동물, 보유 스킨 | 보유 효과, 글자는 view.mypage.my_stats. 총 코인·보석은 없앰, 이슈 #220),
  아래 왼쪽 대표 동물 5칸(고르게 나눈 고정 칸), 아래 오른쪽 대표 작물 칸. 두 구역은 바탕 없이 투명(이슈 #208).
  키를 칠 때(money)는 통계·레벨 글자만 고칩니다. (예전 회차·다음 시즌 보상 미리보기는 없앰, 이슈 #219)
- 대표선택: 작은 탭 작물 / 동물 / 테두리 아래 고를 수 있는 것(그림 + 이름) 격자. 작물은 최고 레벨인 것 중 1개, 동물은 가진 것 중
  5마리까지, 테두리(이슈 #222)는 가진 것 중 1개 (칸을 눌러 켜고 끔) -> [저장]. 고르는 동안 위 카드가 고른 대로 바뀝니다.
  서버에만 저장합니다 (net/showcase.py, 농장 기록을 바꾸지 않으므로 같이 치는 기기에서도 고름).
  로그인 전·온라인 꺼짐·예전 서버면 안내만. 테두리 전 서버면 테두리 탭만 빠집니다.
통신은 ctl.online(OnlineService)의 call 로 스레드에서 합니다."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QStackedWidget, QVBoxLayout, QWidget

from ssalmeok.net.showcase import Showcase
from ssalmeok.ui.quest import poke as poke_quest
from ssalmeok.ui.theme.consts import (MYPAGE_LIST_H, MYPAGE_TABS, PICK_COLS, PICK_FRAME_H, PICK_FRAME_W, PICK_H, PICK_IMG,
                                      PICK_TABS, PICK_W)
from ssalmeok.ui.theme.images import crop_pixmap, frame_pixmap
from ssalmeok.ui.widgets.common import ClickCard, button, clear, label, set_tip
from ssalmeok.ui.widgets.dialog import confirm
from ssalmeok.ui.widgets.popup import PopupWindow, modal_active
from ssalmeok.ui.widgets.rows import RowsMixin
from ssalmeok.ui.windows.farm_card import FarmCard, animal_still
from ssalmeok.ui.windows.friends import FriendsTab
from ssalmeok.ui.windows.mypage_animals import MyAnimalsTab
from ssalmeok.ui.windows.mypage_dex import CollectionTab
from ssalmeok.ui.windows.mypage_effects import EffectsTab
from ssalmeok.view.mypage import (ANIMAL_NONE, CROP_NONE, FRAME_HEAD, FRAME_NONE, LOAD_FAIL_NOTE, LOGIN_NOTE,
                                  NEED_PROFILE_NOTE, OFFLINE_NOTE, OLD_SERVER_NOTE, SAVED_NOTE, ZONE_EMPTY, animal_head,
                                  crop_label, crop_tip, empty_pick, farm_title, fit_pick, frame_name, level_text, max_crops,
                                  my_stats, owned_animals, owned_frames, same_pick, toggle_animal, toggle_crop, toggle_frame)
from ssalmeok.view.online import animal_name

FARM_TAB, ANIMALS_TAB, EFFECTS_TAB, DEX_TAB, FRIENDS_TAB = (
    MYPAGE_TABS.index(n) for n in ("내 농장", "내동물", "효과", "도감", "친구"))
FARM_KINDS = frozenset({"online", "money", "crops", "animals", "cosmetics"})     # 내 농장 탭을 다시 그릴 바뀜


class PickBox(ClickCard):
    """대표 고르기 칸 하나: 그림 + 이름 (도감 칸 모양 dexbox, 고르면 on)"""

    def __init__(self, callback, on, pm, name):
        super().__init__("dexbox", callback)
        self.setProperty("on", "true" if on else "false")
        self.setFixedSize(PICK_W, PICK_H)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 6, 4, 4)
        lay.setSpacing(2)
        pic = clear(QLabel())
        pic.setFixedHeight(PICK_IMG + 4)
        pic.setAlignment(Qt.AlignCenter)
        if pm is not None:
            pic.setPixmap(pm)
        pic.setAttribute(Qt.WA_TransparentForMouseEvents)
        lay.addWidget(pic)
        name_lbl = label(name, "ltext", Qt.AlignCenter)
        name_lbl.setMinimumWidth(1)                 # 긴 이름(서버 작물 40자까지)도 칸을 넘지 않게 (넘치면 잘림, 말풍선에 전체)
        name_lbl.setAttribute(Qt.WA_TransparentForMouseEvents)
        lay.addWidget(name_lbl)
        self.name_lbl = name_lbl


class MyPageWindow(RowsMixin, PopupWindow):
    KINDS = FARM_KINDS                      # 내동물·효과·도감·친구 탭이 보는 바뀜도 이 안에 있음

    def __init__(self, win):
        super().__init__(win, "마이페이지", "mypagewin")
        self.svc = self.ctl.online
        self.tab = FARM_TAB
        self.pick_tab = PICK_TABS[0][0]  # 대표선택 작은 탭: 'crop' / 'animal' (창이 켜 있는 동안만)
        self.user = None                # 대표를 받은 사용자 (로그인이 바뀌면 다 버림)
        self.saved = None               # 서버에 저장된 대표 {"crop", "animals", "frame"}. None = 아직 못 받음
        self.unsupported = False        # 서버에 대표 기능이 없음 (예전 서버)
        self.frames_ok = False          # 서버가 테두리를 앎 (테두리 전 서버면 테두리 탭을 뺌)
        self.load_failed = False
        self.loading = False
        self.saving = False
        self.draft = None               # 고르는 중인 대표 (저장 전)
        self.msg = ""                   # 고르기·저장 안내 (가득 참, 저장함, 오류)
        self.stat_lbls = {}             # 통계 이름 -> 글자 (키를 칠 때 글자만 고침)
        self.lv_lbl = None
        self.save_btn = None
        self.tab_btns = self.make_tabs(MYPAGE_TABS, self.select_tab)
        self.stack = QStackedWidget()               # 탭마다 목록 하나 (다른 탭을 다녀와도 다시 만들지 않음)
        self.scrolls = []
        for _ in MYPAGE_TABS:
            sc = self.make_scroll(MYPAGE_LIST_H)
            self.scrolls.append(sc)
            self.stack.addWidget(sc)
        self.scroll = self.scrolls[self.tab]
        self.outer.addWidget(self.stack)
        self.pages = {ANIMALS_TAB: MyAnimalsTab(self, ANIMALS_TAB), EFFECTS_TAB: EffectsTab(self, EFFECTS_TAB),
                      DEX_TAB: CollectionTab(self, DEX_TAB), FRIENDS_TAB: FriendsTab(self, FRIENDS_TAB)}
        self.animals_tab, self.dex_tab, self.friends_tab = (self.pages[t] for t in (ANIMALS_TAB, DEX_TAB, FRIENDS_TAB))
        self.stale = set(range(len(MYPAGE_TABS)))  # 다음에 보일 때 다시 만들 탭 (아직 안 만든 탭 포함)
        self.style_tabs()

    def drag_bottom(self):
        return self.stack.y()                       # 목록 위쪽(제목줄·탭)에서 끌어 옮김

    def confirm(self, title, text, yes, no="취소", danger=False):
        """확인 상자 (테스트가 바꿔 끼우는 자리)"""
        return confirm(self, title, text, yes, no, danger=danger)

    # ----- 탭 -----
    def style_tabs(self):
        for i, b in enumerate(self.tab_btns):
            b.setChecked(i == self.tab)

    def show_tab(self, i):
        """탭 번호만 바꾸고 그 목록을 앞에 둠 (그리기는 부른 쪽)"""
        if i != self.tab and self.tab in self.pages:
            self.pages[self.tab].left()
        self.tab = i
        self.scroll = self.scrolls[i]
        self.stack.setCurrentIndex(i)
        self.style_tabs()

    def select_tab(self, i):
        self.show_tab(i)
        if i == FRIENDS_TAB:
            self.friends_tab.reload()               # 친구 탭을 열 때마다 목록을 새로 받음
        if i == FARM_TAB or i in self.stale:
            self.refresh()

    def refresh_tab(self, i, top=False):
        """탭 i 를 다시 그림: 보이는 탭이면 바로, 아니면 다음에 열 때. top 이면 맨 위로"""
        if i == self.tab and self.isVisible():
            self.refresh(top=top)
        else:
            self.stale.add(i)

    def select_pick_tab(self, kind):
        self.pick_tab = kind
        self.refresh_tab(FARM_TAB)

    # ----- 서버 -----
    def online_state(self):
        """'off'(온라인 기능 없음) / 'login'(로그인 전) / 'profile'(닉네임 아직) / 'ready'"""
        svc = self.svc
        if svc is None or not svc.enabled:
            return "off"
        if not svc.logged_in:
            return "login"
        if svc.profile is None:
            return "profile"
        return "ready"

    def nickname(self):
        prof = self.svc.profile if self.svc is not None and self.svc.logged_in else None
        return (prof or {}).get("nickname") or ""

    def _check_user(self):
        uid = self.svc.auth.user_id if self.svc is not None and self.svc.logged_in else None
        if uid != self.user:
            self.user = uid
            self.saved, self.draft, self.msg = None, None, ""
            self.unsupported = self.load_failed = self.loading = self.saving = self.frames_ok = False
            return True
        return False

    def reload(self, tab=None):
        """창을 열 때: 대표·친구 목록을 서버에서 다시 받고 그립니다 (로그인했을 때만). tab 을 주면 그 탭으로.
        닫혀 있는 동안 무엇이 바뀌었는지 모르므로 모든 탭을 다시 만들 표시를 합니다 (지금 탭만 바로 그림)."""
        self._check_user()
        self.msg = ""
        if tab is not None:
            self.show_tab(tab)
        self.load()
        self.friends_tab.check_user()
        if self.tab == FRIENDS_TAB:
            self.friends_tab.reload()
        self.stale = set(range(len(MYPAGE_TABS)))
        self.refresh(top=tab is not None)

    def load(self):
        if self.online_state() != "ready" or self.loading:
            return
        self.loading = True
        self.load_failed = False
        user = self.user
        sc = Showcase(self.svc.client, self.svc.auth)

        def done(res, err):
            if user != self.user:
                return                              # 그새 로그인이 바뀜
            self.loading = False
            if err:
                self.load_failed = self.saved is None
            elif res is None:
                self.unsupported = True
            else:
                self.unsupported = False
                self.frames_ok = bool(res.get("frames_ok"))
                self.saved = {"crop": res["crop"], "animals": list(res["animals"]), "frame": res.get("frame")}
                self.draft = fit_pick(self.saved, self.game.farm)
            self.refresh_tab(FARM_TAB)
        self.svc.call(sc.mine, done)

    def save(self):
        if self.online_state() != "ready" or self.saving or self.draft is None:
            return
        pick = fit_pick(self.draft, self.game.farm)
        self.saving = True
        self.msg = ""
        user = self.user
        sc = Showcase(self.svc.client, self.svc.auth)

        def done(res, err):
            if user != self.user:
                return
            self.saving = False
            if err:
                self.msg = err
            else:
                self.saved = {"crop": res["crop"], "animals": list(res["animals"]), "frame": res.get("frame")}
                self.draft = fit_pick(self.saved, self.game.farm)
                self.msg = SAVED_NOTE
                poke_quest(self.ctl)                # 1회성 도전과제 '대표동물·대표작물 등록, 테두리 적용' (서버가 셈)
            self.refresh_tab(FARM_TAB)
        frames_ok = self.frames_ok
        self.svc.call(lambda: sc.save(pick["crop"], pick["animals"], pick["frame"], frames_ok), done)
        self.refresh_tab(FARM_TAB)

    # ----- 고르기 -----
    def pick(self):
        """지금 고른 대표 (농장에 맞춤)"""
        return fit_pick(self.draft if self.draft is not None else empty_pick(), self.game.farm)

    def can_pick(self):
        return self.online_state() == "ready" and self.saved is not None and not self.unsupported

    def click_crop(self, name):
        if not self.can_pick():
            return
        self.draft = toggle_crop(self.pick(), name)
        self.msg = ""
        self.refresh_tab(FARM_TAB)

    def click_frame(self, fid):
        if not self.can_pick() or not self.frames_ok:
            return
        self.draft = toggle_frame(self.pick(), fid)
        self.msg = ""
        self.refresh_tab(FARM_TAB)

    def click_animal(self, aid):
        if not self.can_pick():
            return
        self.draft, self.msg = toggle_animal(self.pick(), aid)
        self.refresh_tab(FARM_TAB)

    def dirty(self):
        """서버에 저장된 것과 다르게 골랐는지 ([저장]을 켬). 저장된 대표가 이 농장에 없으면 그것을 뺀 선택도 다른 것으로 봄.
        테두리 전 서버면 테두리는 보내지 않으므로 비교하지 않음"""
        if not self.can_pick():
            return False
        pick, saved = self.pick(), dict(self.saved)
        if not self.frames_ok:
            pick["frame"] = saved["frame"] = None
        return not same_pick(pick, saved)

    # ----- 그리기 -----
    def wants(self, i, kinds):
        """탭 i 가 이 바뀜에 다시 그려야 하는지"""
        if i == FARM_TAB:
            return "all" in kinds or bool(FARM_KINDS & kinds)
        return self.pages[i].wants(kinds)

    def on_changed(self, kinds):
        if self._check_user() or ({"online", "all"} & kinds and self.saved is None and not self.unsupported):
            self.load()                             # 로그인이 바뀌었거나, 닉네임을 정해 이제 받을 수 있음
        for page in self.pages.values():
            page.changed(kinds)
        for i in range(len(MYPAGE_TABS)):
            if i != self.tab and self.wants(i, kinds):
                self.stale.add(i)                   # 안 보이는 탭은 열 때 다시 만듦
        if not self.wants(self.tab, kinds):
            return
        if self.tab == FARM_TAB and kinds == {"money"} and self.stat_lbls:
            self.update_stats()                     # 키 입력: 통계 글자만
            return
        if self.tab == DEX_TAB and not self.dex_tab.update(kinds):
            return                                  # 도감 칸 모양이 그대로: 구석의 수만 고침
        self.refresh()

    def update_stats(self):
        """키 입력·코인 등 숫자만 바뀜: 통계 글자와 레벨만 고침"""
        for name, value, tip in my_stats(self.game):
            lb = self.stat_lbls.get(name)
            if lb is None:
                continue
            text = FarmCard.stat_text(name, value)
            if lb.text() != text:
                lb.setText(text)
            set_tip(lb, tip)
        if self.lv_lbl is not None:
            text = level_text(self.game.exp)
            if self.lv_lbl.text() != text:
                self.lv_lbl.setText(text)

    def refresh(self, top=False):
        """지금 탭을 다시 만듭니다 (확인 상자가 떠 있으면 닫힌 뒤에). 적어 둔 바뀜은 다른 탭에 표시만 남김"""
        if modal_active():
            self.defer({"all"})
            return
        pending = frozenset(self._pending)
        self.take_pending()
        for i in range(len(MYPAGE_TABS)):
            if i != self.tab and pending and self.wants(i, pending):
                self.stale.add(i)
        self.stale.discard(self.tab)
        page = self.pages.get(self.tab)
        if page is not None:
            self.swap(self.scroll, page.build(), 0 if top else None)
            if hasattr(page, "after_swap"):
                page.after_swap()
            return
        self.stat_lbls, self.lv_lbl, self.save_btn = {}, None, None
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(12, 4, 12, 12)
        lay.setSpacing(8)
        self.fill_farm(lay)
        lay.addStretch(1)
        self.swap(self.scroll, content, 0 if top else None)

    def fill_farm(self, lay):
        pick = self.pick() if self.can_pick() else None
        lay.addWidget(self.hero(pick))
        self.fill_pick(lay, pick)

    def hero(self, pick):
        """위 카드 (ui/windows/farm_card.py): 제목 + Lv, 통계 두 열, 아래 왼쪽 대표 동물 5칸 / 오른쪽 대표 작물"""
        crop = (pick or {}).get("crop")
        card = FarmCard(self.win, self.ctl.look_ids()[0], farm_title(self.nickname()), level_text(self.game.exp),
                        my_stats(self.game), (pick or {}).get("animals") or [], crop,
                        f"대표 작물: {crop}" if crop else "", ZONE_EMPTY if pick is not None else "",
                        frame=(pick or {}).get("frame") if self.frames_ok else None)
        self.stat_lbls, self.lv_lbl = card.stat_lbls, card.lv_lbl
        return card

    def note(self, lay, text):
        lb = label(text, "lsub")
        lb.setWordWrap(True)
        lay.addWidget(lb)

    def fill_pick(self, lay, pick):
        """대표선택: 작은 탭 작물 / 동물 + 그림·이름 격자 (로그인 전·온라인 꺼짐·예전 서버면 안내만)"""
        state = self.online_state()
        self.section(lay, "대표선택")
        if state != "ready":
            ml, rl = self.card(lay)
            if state == "off":
                self.text_block(ml, OFFLINE_NOTE, "")
                return
            self.text_block(ml, LOGIN_NOTE if state == "login" else NEED_PROFILE_NOTE, "")
            rl.addWidget(button("계정 창 열기", "buy", lambda _=False: self.win.open_account()), 0, Qt.AlignRight)
            return
        if self.unsupported:
            self.note(lay, OLD_SERVER_NOTE)
            return
        if pick is None:
            self.note(lay, "불러오는 중..." if self.loading or not self.load_failed else LOAD_FAIL_NOTE)
            if self.load_failed and not self.loading:
                lay.addWidget(button("다시 불러오기", "ghost", lambda _=False: self.reload()), 0, Qt.AlignLeft)
            return
        tabs = clear(QWidget())
        tb = QHBoxLayout(tabs)
        tb.setContentsMargins(0, 0, 0, 0)
        tb.setSpacing(4)
        self.pick_btns = {}
        shown = [(k, n) for k, n in PICK_TABS if k != "frame" or self.frames_ok]     # 테두리 전 서버면 테두리 탭을 뺌
        if self.pick_tab not in {k for k, _ in shown}:
            self.pick_tab = shown[0][0]
        for kind, name in shown:
            b = button(name, "tab", lambda _=False, k=kind: self.select_pick_tab(k))
            b.setCheckable(True)
            b.setChecked(kind == self.pick_tab)
            tb.addWidget(b)
            self.pick_btns[kind] = b
        tb.addStretch(1)
        lay.addWidget(tabs)
        farm = self.game.farm
        if self.pick_tab == "crop":
            lay.addWidget(label("만렙 작물 중 1개를 고를 수 있어요", "lsub"))
            crops = max_crops(farm)
            if not crops:
                self.note(lay, CROP_NONE)
            else:
                self.grid(lay, [(crop_pixmap(name, 3, PICK_IMG), name, f"{crop_tip(name)} · {crop_label(name, lv)}",
                                 name == pick["crop"], lambda n=name: self.click_crop(n)) for name, lv in crops])
        elif self.pick_tab == "frame":
            lay.addWidget(label(FRAME_HEAD, "lsub"))
            frames = owned_frames(farm)
            if not frames:
                self.note(lay, FRAME_NONE)
            else:
                self.grid(lay, [(frame_pixmap(fid, PICK_FRAME_W, PICK_FRAME_H, keep=True), frame_name(fid), frame_name(fid),
                                 fid == pick["frame"], lambda f=fid: self.click_frame(f)) for fid in frames])
        else:
            lay.addWidget(label(animal_head(pick), "lsub"))
            animals = owned_animals(farm)
            if not animals:
                self.note(lay, ANIMAL_NONE)
            else:
                self.grid(lay, [(animal_still(self.win, aid, PICK_IMG), animal_name(aid), animal_name(aid),
                                 aid in pick["animals"], lambda a=aid: self.click_animal(a)) for aid in animals])
        bar = clear(QWidget())
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(0, 4, 0, 0)
        bl.setSpacing(8)
        msg = label(self.msg or ("저장하는 중..." if self.saving else ""), "lsub")
        msg.setWordWrap(True)
        bl.addWidget(msg, 1)
        self.save_btn = button("저장", "buy", lambda _=False: self.save())
        self.save_btn.setEnabled(self.dirty() and not self.saving)
        bl.addWidget(self.save_btn, 0, Qt.AlignRight | Qt.AlignVCenter)
        lay.addWidget(bar)

    @staticmethod
    def grid(lay, cells):
        """그림 + 이름 칸 줄들: cells = [(그림 또는 None, 이름, 말풍선, 골랐는지, 누르면)]"""
        box = clear(QWidget())
        gl = QGridLayout(box)
        gl.setContentsMargins(0, 0, 0, 0)
        gl.setSpacing(6)
        for i, (pm, name, tip, on, cb) in enumerate(cells):
            cell = PickBox(cb, on, pm, name)
            set_tip(cell, tip + (" (대표)" if on else ""))
            gl.addWidget(cell, i // PICK_COLS, i % PICK_COLS)
        gl.setColumnStretch(PICK_COLS, 1)
        lay.addWidget(box)
