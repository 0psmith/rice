"""쌀먹 디버그 - 디버그 창 (디버그 모드에서만: 우클릭 메뉴 '디버그' 또는 F12). 탭 세 개.
- 펫: 등록된 펫 목록과 추가·수정·삭제 (화면은 콘텐츠 관리 창의 펫 탭과 같은 ui/windows/pets/, 저장은 resources/animals 를 직접 고침)
- 게임: 시험할 때 쓰는 조작. 모두 controller 의 debug_* 를 거쳐서 열린 창들이 바로 다시 그려집니다
- 정보: 버전, 판, 저장 폴더, resources 경로
모양은 다른 별도 창처럼 MainWindow 의 스타일시트(스킨·글꼴)를 물려받고, 입력 칸·끌어다 놓는 곳 모양만 debug_css 로 더합니다."""
import os
import sys

import PySide6
from PySide6.QtCore import QUrl, Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QStackedWidget, QVBoxLayout, QWidget

import ssalmeok.storage.save as store
from ssalmeok.core import animals
from ssalmeok.core.balance.boosts import BOOSTS
from ssalmeok.core.balance.crate import RULES as CRATE
from ssalmeok.core.balance.garden import NEW_IDS as GARDEN_NEW, RULES as GARDEN
from ssalmeok.core.balance.levels import level_of
from ssalmeok.core.fmt import fmt
from ssalmeok.devtools.pets import json_path
from ssalmeok.paths import resource_path
from ssalmeok.ui.debug import pets as pet_ui
from ssalmeok.ui.debug.pets import TAB_W, PetTab
from ssalmeok.ui.theme.style import skin_colors
from ssalmeok.ui.widgets.common import button, clear, label
from ssalmeok.ui.widgets.popup import PopupWindow
from ssalmeok.ui.windows.pets.window import pets_css
from ssalmeok.update import updater
from ssalmeok.update.version import VERSION
from ssalmeok.view.info import release_notes

TABS = ["펫", "게임", "정보"]
EDITION_NAMES = {updater.SOURCE: "소스 (python)", updater.PORTABLE: "포터블 exe", updater.INSTALLED: "설치판 exe",
                 updater.MAC: "Mac 앱"}


def debug_css(c):
    """디버그 창에만 더하는 모양 (입력 칸, 끌어다 놓는 곳, 모션 칸, 대기열 항목: 콘텐츠 관리 창의 펫 탭과 같음). c: 스킨 색"""
    return pets_css(c)


class GameTab(QWidget):
    """시험용 조작. 누르면 controller 의 debug_* 를 부릅니다."""

    def __init__(self, dw):
        super().__init__()
        self.dw = dw
        ctl = dw.ctl
        self.setObjectName("clear")
        self.setFixedWidth(TAB_W)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.status = label("", "tbold")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)

        def row(title, items):
            lay.addSpacing(4)
            lay.addWidget(label(title, "hdr"))
            hl = QHBoxLayout()
            hl.setSpacing(6)
            for text, fn in items:
                hl.addWidget(button(text, "ghost", lambda _=False, f=fn: self.run(f)))
            hl.addStretch(1)
            lay.addLayout(hl)

        row("코인", [(f"+{fmt(n)}", lambda n=n: ctl.debug_add(coins=n)) for n in (1_000, 100_000, 10_000_000, 10**9)])
        row("보석", [(f"+{n:,}", lambda n=n: ctl.debug_add(gems=n)) for n in (10, 100, 1_000)])
        row("키 입력 (경험치·작물 성장)", [(f"+{fmt(n)}", lambda n=n: ctl.debug_add(presses=n))
                                     for n in (100, 1_000, 10_000, 100_000)])
        row("작물", [("모두 다 자라게", lambda: ctl.debug_grow_all())])
        row("바구니", [("바구니 채우기", lambda: f"바구니에 {ctl.debug_fill_basket():,}개를 담았어요"),
                     ("바구니 비우기", lambda: ctl.debug_empty_basket() or "바구니를 비웠어요")])
        row("부스트 (값 없이 켬)", [(f"작물 {b['name']}", lambda b=b: ctl.debug_boost("crop", b["id"])) for b in BOOSTS])
        row("동물", [("모든 동물 주기", self.grant_animals)])
        row("매크로", [("매크로 경고 보기", self.toggle_macro)])
        row("창", [("가짜 업데이트 창", self.fake_update), ("지금 저장", self.save_now)])
        row("오락실", [("낮의 들판 시험", self.day_field)])
        row("또르르 텃밭 새 밭 (순위에 안 들어감)", [(GARDEN[rid]["name"], lambda rid=rid: self.garden(rid)) for rid in GARDEN_NEW])
        ids = list(CRATE)
        for title, part in (("딱 열 상자 규칙 (순위에 안 들어감)", ids[:4]), ("", ids[4:])):
            row(title, [(CRATE[rid]["name"], lambda rid=rid: self.crate(rid)) for rid in part])
        lay.addSpacing(4)
        self.msg = label("", "lgold")
        lay.addWidget(self.msg)
        lay.addStretch(1)

    def run(self, fn):
        res = fn()
        if isinstance(res, str):
            self.msg.setText(res)

    def refresh(self):
        g = self.dw.game
        self.status.setText(f"코인 {fmt(g.farm['coins'])} · 보석 {g.gems:,} · 타자 {g.total:,} · "
                            f"레벨 {level_of(g.exp)} · 작물 {len(g.farm['crops'])}개 · 동물 {len(g.farm['animals'])}종 · "
                            f"바구니 {g.basket_used():,}/{g.basket_cap():,}")

    def grant_animals(self):
        n = self.dw.ctl.debug_grant_animals()
        return f"동물 {n}종을 새로 줬어요" if n else "이미 모든 동물이 있어요"

    def toggle_macro(self):
        """매크로 의심 경고를 켜고 끕니다 (켜면 다시 누를 때까지 그대로. 켜진 동안은 키 입력이 세지지 않음)."""
        on = self.dw.ctl.debug_toggle_suspect()
        return "매크로 경고를 켰어요 (한 번 더 누르면 꺼져요)" if on else "매크로 경고를 껐어요"

    def fake_update(self):
        """가짜 새 버전 정보로 업데이트 창을 띄웁니다. 소스 실행에서는 [업데이트] 가 눌리지 않아 받기는 일어나지 않습니다."""
        notes = [("9.9.9", "- 디버그 창에서 띄운 가짜 업데이트예요.\n- 소스로 실행 중이라 [업데이트] 는 눌리지 않아요.")]
        notes += release_notes()[:1]
        info = {"version": "9.9.9", "tag": "v9.9.9", "url": "", "size": 0, "sha_url": "",
                "page": updater.RELEASES_PAGE, "edition": updater.edition(), "notes": notes}
        self.dw.win.updates.show_window(info)
        return "가짜 업데이트 창을 띄웠어요"

    def save_now(self):
        return "저장했어요" if self.dw.ctl.save_now() else "저장하지 못했어요"

    def day_field(self):
        """'낮의 들판 지키기'를 오락실 창에서 바로 엶 (디버그 모드라서 F5 시간 +1분, F6 레벨업, F7 큰 상자도 됨)"""
        win = self.dw.win
        win.open_arcade()
        win.arcade_win.play("day_field")
        return "오락실 창에서 낮의 들판을 열었어요 (F5 +1분 · F6 레벨업 · F7 큰 상자)"

    def garden(self, rule_id):
        """'또르르 텃밭'을 고른 밭으로 오락실 창에서 바로 엶 (서버 판을 열지 않아 점수·순위에 안 들어감)"""
        win = self.dw.win
        win.open_arcade()
        win.arcade_win.play_trial(rule_id)
        return f"오락실 창에서 {GARDEN[rule_id]['name']}을 열었어요"

    def crate(self, rule_id):
        """'딱 열 상자'를 고른 규칙으로 오락실 창에서 바로 엶 (서버 판을 열지 않아 점수·순위에 안 들어감)"""
        win = self.dw.win
        win.open_arcade()
        win.arcade_win.play_trial(rule_id, "crate")
        return f"오락실 창에서 딱 열 상자 '{CRATE[rule_id]['name']}' 규칙을 열었어요"


class InfoTab(QWidget):
    """버전, 판, 경로. 경로 옆 [열기]는 탐색기로 엽니다."""

    def __init__(self, dw):
        super().__init__()
        self.dw = dw
        self.setObjectName("clear")
        self.setFixedWidth(TAB_W)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.grid = QGridLayout()
        self.grid.setHorizontalSpacing(10)
        self.grid.setVerticalSpacing(6)
        lay.addLayout(self.grid)
        lay.addStretch(1)
        self.values = {}

    def rows(self):
        root = pet_ui.animals_root()
        return [
            ("버전", f"v{VERSION}", None),
            ("판", EDITION_NAMES.get(updater.edition(), updater.edition()), None),
            ("실행 파일", sys.executable, None),
            ("저장 폴더", store.SAVE_DIR, store.SAVE_DIR),
            ("resources", resource_path(""), resource_path("")),
            ("펫 폴더", root, root),
            ("animals.json", json_path(root), None),
            ("동물 수", f"{len(animals.ANIMALS)}마리", None),
            ("Python / PySide6", f"{sys.version.split()[0]} / {PySide6.__version__}", None),
        ]

    def refresh(self):
        while self.grid.count():
            w = self.grid.takeAt(0).widget()
            if w is not None:
                w.deleteLater()
        self.values = {}
        for i, (name, value, folder) in enumerate(self.rows()):
            self.grid.addWidget(label(name, "lsub"), i, 0, Qt.AlignTop)
            v = label(str(value), "ltext")
            v.setWordWrap(True)
            v.setTextInteractionFlags(Qt.TextSelectableByMouse)
            v.setFixedWidth(TAB_W - 170)
            self.values[name] = v
            self.grid.addWidget(v, i, 1)
            if folder:
                self.grid.addWidget(button("열기", "ghost", lambda _=False, p=folder: open_folder(p)), i, 2, Qt.AlignTop)


def open_folder(path):
    if os.path.isdir(path):
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))


class DebugWindow(PopupWindow):
    KINDS = frozenset({"money", "animals", "cosmetics"})

    def __init__(self, win):
        super().__init__(win, "디버그", "debugwin")
        self.tab = 0
        self.tab_btns = self.make_tabs(TABS, self.select_tab)
        body = clear(QWidget())
        bl = QVBoxLayout(body)
        bl.setContentsMargins(12, 4, 12, 12)
        self.stack = QStackedWidget()
        self.stack.setObjectName("clear")
        self.pets = PetTab(self)
        self.game_tab = GameTab(self)
        self.info = InfoTab(self)
        for w in (self.pets, self.game_tab, self.info):
            self.stack.addWidget(w)
        bl.addWidget(self.stack)
        self.outer.addWidget(body)
        self.apply_css()
        self.style_tabs()

    def drag_bottom(self):
        return self.stack.parentWidget().y()           # 제목줄·탭에서 끌어 옮김

    def apply_css(self):
        self.setStyleSheet(debug_css(skin_colors(self.ctl.look_ids()[0])))

    def style_tabs(self):
        for i, b in enumerate(self.tab_btns):
            b.setChecked(i == self.tab)

    def select_tab(self, i):
        self.tab = i
        if i != 0:
            self.pets.end_preview()             # 펫 탭을 떠남
        self.stack.setCurrentIndex(i)
        self.style_tabs()
        self.refresh()

    def refresh(self):
        """지금 탭을 지금 상태로 그립니다."""
        self.take_pending()
        if self.tab == 0:
            self.pets.refresh()
        elif self.tab == 1:
            self.game_tab.refresh()
        else:
            self.info.refresh()

    def on_changed(self, kinds):
        full = "all" in kinds
        if full or "cosmetics" in kinds:
            self.apply_css()
        if full or "animals" in kinds:
            self.pets.mark_stale()
            if self.tab == 0:
                self.pets.refresh()
        if self.tab == 1:
            self.game_tab.refresh()
        elif self.tab == 2 and full:
            self.info.refresh()

    def animals_changed(self):
        """펫을 추가·수정·삭제한 뒤: 동물 목록을 그 자리에서 다시 읽고, 그림 캐시를 비우고, 모든 화면을 다시 그리게 합니다."""
        animals.reload(json_path(pet_ui.animals_root()))
        self.win.assets.clear()
        self.ctl.debug_animals_reloaded()

    def closeEvent(self, e):
        self.pets.end_preview()                 # 기본 화면에서 걸어 보던 펫(걷기 미리보기) 끄기
        if self.pets.editing():
            self.pets.editor.reset()            # zip 을 푼 임시 폴더를 지움
            self.pets.setCurrentWidget(self.pets.list)
        super().closeEvent(e)
