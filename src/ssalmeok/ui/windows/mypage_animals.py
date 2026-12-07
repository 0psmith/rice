"""쌀먹 Qt - 마이페이지 '내동물' 탭 (이슈 #158). 예전 뽑기 창 '내 동물' 탭을 그대로 옮겼습니다.
위: 화면 안 / 작업표시줄 고르기(켜 둔 수/칸 수)와 [중복 일괄 교환](중복이 없으면 꺼 두고 까닭을 말풍선으로),
아래: 동물 칸 격자 (가진 동물은 그림, 없는 동물은 '?', 2마리 이상이면 x3, 켜 둔 동물은 ✔). 칸을 누르면 그 모드에서 켜고 끔.
상태를 바꾸는 규칙은 core.game.Game(toggle_animal, exchange_dups), 저장·알림은 controller, 글자는 view.gacha 입니다.
창(ui/windows/mypage.py)이 build() 로 내용을 받아 목록에 넣고, 동물이 바뀌면(changed: animals / all) 다시 그립니다."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ssalmeok.ui.main.animals import AnimalStills
from ssalmeok.ui.theme.consts import DEX_BOX, DEX_COLS
from ssalmeok.ui.widgets.common import ClickCard, button, clear, label, set_tip
from ssalmeok.view.gacha import dex_cells, dex_hint, dex_modes, exchange_button, exchange_question, toggle_message


class DexBox(ClickCard):
    """내동물 칸 하나(그림 상자). 눌렀다 그 안에서 떼면 callback (None 이면 누를 수 없는 칸)."""

    def __init__(self, callback, on, size=DEX_BOX):
        super().__init__("dexbox", callback, clickable=callback is not None)
        self.setProperty("on", "true" if on else "false")
        self.setFixedSize(size, size)


class MyAnimalsTab:
    """마이페이지 '내동물' 탭. page: MyPageWindow (win·ctl·game, confirm, refresh_tab)"""
    KINDS = frozenset({"animals"})              # 이 탭을 다시 그릴 바뀜 ('all' 은 늘)

    def __init__(self, page, index):
        self.page = page
        self.index = index                      # MYPAGE_TABS 의 번호
        self.dex_mode = 0                       # 0 = 화면 안 동물 칸, 1 = 작업표시줄 동물 칸
        self.msg = ""                           # 칸이 가득 참·교환 결과 안내
        self.stills = AnimalStills(page.win.assets)
        self.exchange_btn = None

    @property
    def ctl(self):
        return self.page.ctl

    @property
    def game(self):
        return self.page.game

    def wants(self, kinds):
        return "all" in kinds or bool(self.KINDS & kinds)

    def changed(self, kinds):
        """다시 그리기 전에: 초기화·불러오기면 예전 안내와 그림을 지움"""
        if "all" in kinds:
            self.msg = ""
            self.stills.clear()

    def left(self):
        """다른 탭으로 갔을 때: 안내는 지움"""
        self.msg = ""

    def redraw(self):
        self.page.refresh_tab(self.index, top=False)

    # ----- 그리기 -----
    def build(self):
        farm = self.game.farm
        walk = self.dex_mode == 1
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(14, 8, 14, 12)
        lay.setSpacing(6)
        top = clear(QWidget())
        tl = QHBoxLayout(top)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(4)
        for i, (nm, n_on, n_all) in enumerate(dex_modes(farm)):
            b = button(f"{nm} {n_on}/{n_all}", "tab", lambda _=False, i=i: self.select_dex_mode(i))
            b.setCheckable(True)
            b.setChecked(i == self.dex_mode)
            tl.addWidget(b)
        tl.addStretch(1)
        ex = exchange_button(self.game)             # 버튼은 늘 같은 자리에, 중복이 없으면 꺼 두고 까닭을 말풍선으로
        self.exchange_btn = button(ex["text"], "buy", self.exchange_dups)
        self.exchange_btn.setEnabled(ex["enabled"])
        set_tip(self.exchange_btn, ex["tip"])
        tl.addWidget(self.exchange_btn)
        lay.addWidget(top)
        lay.addWidget(label(self.msg or dex_hint(walk), "gold9" if self.msg else "sub"))
        grid_box = clear(QWidget())
        grid = QGridLayout(grid_box)
        grid.setContentsMargins(0, 4, 0, 0)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(10)
        for i, cell in enumerate(dex_cells(farm, walk)):
            grid.addWidget(self.dex_cell(cell), i // DEX_COLS, i % DEX_COLS, Qt.AlignTop)
        lay.addWidget(grid_box, 0, Qt.AlignHCenter)
        lay.addStretch(1)
        return content

    def dex_cell(self, cell):
        aid, n = cell["id"], cell["n"]
        holder = clear(QWidget())
        vl = QVBoxLayout(holder)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(2)
        box = DexBox((lambda a=aid: self.toggle_animal(a)) if n else None, cell["on"])
        gl = QGridLayout(box)
        gl.setContentsMargins(2, 2, 2, 2)
        if n:
            pm = self.stills.get(aid, 2)
            if pm is not None:
                pic = clear(QLabel())
                pic.setPixmap(pm)
                pic.setAttribute(Qt.WA_TransparentForMouseEvents, True)
                gl.addWidget(pic, 0, 0, Qt.AlignCenter)
            else:
                gl.addWidget(label(cell["name"], "dexname", Qt.AlignCenter), 0, 0, Qt.AlignCenter)
        else:
            gl.addWidget(label("?", "qmark", Qt.AlignCenter), 0, 0, Qt.AlignCenter)
        if n >= 2:
            cnt = label(f"x{n}", "cnt")
            cnt.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            gl.addWidget(cnt, 0, 0, Qt.AlignBottom | Qt.AlignRight)
        if cell["on"]:
            chk = label("✔", "hdr")
            chk.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            gl.addWidget(chk, 0, 0, Qt.AlignTop | Qt.AlignLeft)
        vl.addWidget(box, 0, Qt.AlignHCenter)
        vl.addWidget(label(cell["name"] if n else "???", "dexname" if n else "rdesc", Qt.AlignCenter))
        return holder

    # ----- 동작 (상태 변경과 저장은 controller, 다시 그리기는 changed 를 받아서) -----
    def select_dex_mode(self, mode):
        if mode == self.dex_mode:
            return
        self.dex_mode = mode
        self.msg = ""
        self.page.refresh_tab(self.index, top=True)

    def toggle_animal(self, aid):
        walk = self.dex_mode == 1
        with self.ctl.hold():
            res = self.ctl.toggle_animal(walk, aid)
            self.msg = toggle_message(res, walk)
        if res not in ("on", "off"):                 # 바뀐 게 없으면 알림이 없으니 안내만 다시 그림
            self.redraw()

    def exchange_dups(self):
        text = exchange_question(self.game)
        if text is None or not self.page.confirm("중복 교환", text, "교환", "취소"):
            return
        with self.ctl.hold():
            gained = self.ctl.exchange_dups()
            if gained:
                self.msg = f"보석 {gained}개를 받았어요"
