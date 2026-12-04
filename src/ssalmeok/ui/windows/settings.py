"""쌀먹 Qt - 설정 창. 탭(일반 / 색상 / 배경 / 글꼴 / 동물 / 기록)마다 한 줄로 이어진 목록(구역별 카드)으로 보여 줍니다.
테두리 없는 별도 창(ui.widgets.popup.PopupWindow)이고, 바꾼 값은 controller(set_switch, set_skin, set_font, set_effect_on,
reset, import_data ...)가 저장하고 알립니다. 이 창은 controller.changed 를 받아 다시 그립니다."""
import os
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QFileDialog, QFrame, QHBoxLayout, QMessageBox, QVBoxLayout, QWidget

from ssalmeok.core.balance.cosmetics import EFFECTS, FONTS, SKINS
from ssalmeok.core.balance.levels import level_of
from ssalmeok.platform import autostart
from ssalmeok.storage.save import export_name, read_import
from ssalmeok.ui.theme.consts import SETTINGS_LIST_H, SETTINGS_TABS, SWITCH_H, SWITCH_W
from ssalmeok.ui.theme.skinart import ART
from ssalmeok.ui.theme.style import font_css, font_spec, skin_colors
from ssalmeok.ui.widgets.common import button, clear, label, swatch_row
from ssalmeok.ui.widgets.popup import PopupWindow, modal, modal_active
from ssalmeok.update.version import VERSION
from ssalmeok.view.cosmetics import effect_owned, font_state, skin_state, skin_swatch
from ssalmeok.view.monitors import monitor_label

GACHA_DEX_TAB = 2           # 뽑기 창의 '내 동물' 탭 번호


class Switch(QWidget):
    """켜고 끄는 스위치. 누르고 그 안에서 떼면 callback(새 값)을 부릅니다 (값을 실제로 바꾸고 다시 그리는 건 부른 쪽)."""

    def __init__(self, ctl, on, callback, enabled=True):
        super().__init__()
        self.ctl = ctl
        self.on = bool(on)
        self.cb = callback
        self.enabled = bool(enabled)             # 꺼져 있으면(회색) 눌러도 아무 일도 없음
        self.setObjectName("clear")
        self.setFixedSize(SWITCH_W, SWITCH_H)
        self.setCursor(Qt.PointingHandCursor if self.enabled else Qt.ArrowCursor)

    def paintEvent(self, e):
        c = skin_colors(self.ctl.look_ids()[0])
        p = QPainter(self)
        try:
            p.setRenderHint(QPainter.Antialiasing)
            if not self.enabled:
                p.setOpacity(0.4)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(c["HOT"] if self.on else c["LINE"]))
            p.drawRoundedRect(0, 0, self.width(), self.height(), self.height() / 2, self.height() / 2)
            d = self.height() - 6
            x = self.width() - d - 3 if self.on else 3
            p.setBrush(QColor(c["ON_HOT"] if self.on else c["SUB"]))
            p.drawEllipse(x, 3, d, d)
        finally:
            p.end()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            e.accept()

    def mouseReleaseEvent(self, e):
        if self.enabled and e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.cb(not self.on)


class SettingsWindow(PopupWindow):
    KINDS = frozenset({"crops", "animals", "cosmetics", "settings"})      # 돈·진행 숫자(money)는 이 창에 없음

    def __init__(self, win):
        super().__init__(win, "설정", "settingswin")
        self.tab = 0
        self.msg = ""                              # 기록 탭의 내보내기·불러오기 결과 안내
        self.autostart_err = ""                    # 자동 실행을 바꾸지 못했을 때 이유 (다음에 바꿀 때까지 보임)
        self._to_top = False
        self.tab_btns = self.make_tabs(SETTINGS_TABS, self.select_tab)
        self.scroll = self.make_scroll(SETTINGS_LIST_H)
        self.outer.addWidget(self.scroll)
        self.style_tabs()

    # ----- 탭 -----
    def style_tabs(self):
        for i, b in enumerate(self.tab_btns):
            b.setChecked(i == self.tab)

    def select_tab(self, i):
        if i != self.tab:
            self.tab = i
            self.msg = ""
            self._to_top = True              # 탭을 바꾸면 맨 위부터
        self.style_tabs()
        self.refresh()

    # ----- 갱신 -----
    def on_changed(self, kinds):
        self.refresh()

    def refresh(self):
        """지금 고른 탭을 지금 설정과 가진 것에 맞게 다시 만듭니다 (같은 탭이면 보던 스크롤 위치 유지).
        확인 상자가 떠 있으면(예: 초기화 확인 중 업데이트 확인 결과가 옴) 닫힌 뒤에 다시 만듭니다."""
        if modal_active():
            self.defer({"all"})
            return
        self.take_pending()
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(12, 4, 12, 12)
        lay.setSpacing(8)
        [self.fill_general, self.fill_colors, self.fill_backgrounds, self.fill_fonts, self.fill_animals, self.fill_record][self.tab](lay)
        lay.addStretch(1)
        keep = 0 if self._to_top else None
        self._to_top = False
        self.swap(self.scroll, content, keep)

    def fill_general(self, lay):
        """일반: 창, 작업표시줄 동물이 걷는 모니터"""
        ctl = self.ctl
        self.section(lay, "창")
        self.switch(lay, "topmost", "항상 위에 표시", "다른 창 위에 항상 떠 있어요")
        self.switch(lay, "mini", "미니 버전", "작은 창으로 바꿔요 (우클릭 메뉴에서도 바꿀 수 있어요)")
        can = ctl.mini_crops_can_hide()
        self.toggle(lay, "미니에서 작물 칸 보이기",
                    "끄면 미니 화면에서 작물 칸이 사라져요 (수확은 자동으로 계속 · 창 크기는 그대로)" if can
                    else "자동 수확을 사면 쓸 수 있어요",
                    ctl.mini_crops_shown(), lambda on: ctl.set_switch("mini_crops", on), can)
        self.fill_autostart(lay)
        self.section(lay, "작업표시줄 동물이 걷는 모니터")
        self.fill_monitors(lay)
        self.fill_update(lay)

    def fill_autostart(self, lay):
        """윈도우 시작 시 자동 실행: 스위치는 레지스트리(HKCU Run) 값을 그대로 보여 줌 (열 때마다 다시 읽음).
        macOS 는 로그인 시 자동 실행이고 스위치는 LaunchAgents 의 plist 를 보여 줌 (platform/mac/launch_agent.py)."""
        st = self.ctl.autostart_state()
        desc = {autostart.ON: "컴퓨터를 켜고 로그인하면 쌀먹이 바로 켜져요",
                autostart.OFF: "컴퓨터를 켜고 로그인하면 쌀먹이 바로 켜져요",
                autostart.OTHER: "다른 위치의 쌀먹이 자동 실행되도록 되어 있어요 · 켜면 지금 이 쌀먹으로 바뀌어요",
                autostart.UNSUPPORTED: autostart.unsupported_text()}[st]
        if self.autostart_err:
            desc = self.autostart_err
        self.section(lay, "시작")
        title = "로그인 시 자동 실행" if sys.platform == "darwin" else "윈도우 시작 시 자동 실행"
        self.toggle(lay, title, desc, st == autostart.ON, self.set_autostart,
                    st != autostart.UNSUPPORTED)

    def set_autostart(self, on):
        self.autostart_err = self.ctl.set_autostart(on) or ""     # 바꾼 뒤 controller 가 settings 를 알려 이 창이 다시 그려짐
        self.refresh()

    def skin_rows(self, lay, with_art):
        """스킨 목록 (with_art: 배경 그림이 있는 스킨만 / 없는 스킨만). 그림이 있는지는 skins 폴더의 파일로 정함."""
        ctl = self.ctl
        farm = self.game.farm
        for s in SKINS:
            sid = s["id"]
            if bool(ART.has_art(sid)) != with_art:
                continue
            swatch = skin_swatch(s)
            state = skin_state(farm, sid)
            if state == "locked":
                self.pick_row(lay, s["name"], None, swatch, "상점에서 살 수 있어요", None, None)
            elif state == "using":
                self.pick_row(lay, s["name"], None, swatch, "사용 중", None, None)
            else:
                self.pick_row(lay, s["name"], None, swatch, "", "적용", lambda _=False, i=sid: ctl.set_skin(i))

    def fill_colors(self, lay):
        """색상: 배경 그림이 없는 스킨"""
        self.section(lay, "색상 스킨")
        self.skin_rows(lay, False)

    def fill_backgrounds(self, lay):
        """배경: 배경 애니메이션 스위치, 배경 그림이 있는 스킨, 효과"""
        ctl = self.ctl
        farm = self.game.farm
        self.section(lay, "배경 스킨")
        self.switch(lay, "bg_anim", "배경 애니메이션", "배경 그림이 움직여요 (끄면 첫 장으로 멈춰요)")
        self.skin_rows(lay, True)
        self.section(lay, "효과")
        for e in EFFECTS:
            eid = e["id"]
            if effect_owned(farm, eid):
                self.toggle(lay, e["name"], "화면 위에 움직이는 효과가 겹쳐요 (기본·미니 화면 모두) · 효과는 하나만 켜져요",
                            ctl.effect_on(eid), lambda on, i=eid: ctl.set_effect_on(i, on))
            else:
                self.pick_row(lay, e["name"], None, None, "상점에서 살 수 있어요", None, None)

    def fill_fonts(self, lay):
        """글꼴"""
        ctl = self.ctl
        farm = self.game.farm
        self.section(lay, "글꼴")
        for f in FONTS:
            fid = f["id"]
            state = font_state(farm, f)
            if state == "missing":
                self.pick_row(lay, f["name"], fid, None, "글꼴 파일이 없어요" if fid in farm["fonts"] else "사용 불가",
                              None, None)
            elif state == "locked":
                self.pick_row(lay, f["name"], fid, None, "상점에서 살 수 있어요", None, None)
            elif state == "using":
                self.pick_row(lay, f["name"], fid, None, "사용 중", None, None)
            else:
                self.pick_row(lay, f["name"], fid, None, "", "적용", lambda _=False, i=fid: ctl.set_font(i))

    def fill_animals(self, lay):
        """동물: 화면 안 동물, 작업표시줄 동물"""
        farm = self.game.farm
        self.section(lay, "동물")
        self.switch(lay, "show_strip", "화면 안 동물 (기본 화면)",
                    f"기본 화면 아래에 동물이 걸어요 · 켜 둔 동물 {len(farm['animal_on'])}/{farm['animal_slots']}마리")
        self.switch(lay, "walk_normal", "작업표시줄 동물 (기본 화면)",
                    f"기본 화면일 때 작업표시줄 위를 걸어요 · 켜 둔 동물 {len(farm['walk_on'])}/{farm['walk_slots']}마리")
        self.switch(lay, "walk_mini", "작업표시줄 동물 (미니 버전)", "미니 버전일 때 작업표시줄 위를 걸어요")
        self.action(lay, "동물 고르기", "어떤 동물을 나오게 할지는 뽑기 창의 '내 동물' 탭에서 골라요", "뽑기 창 열기",
                    lambda _=False: self.win.open_gacha(GACHA_DEX_TAB))

    def fill_update(self, lay):
        """업데이트: 지금 버전과 마지막 확인 결과, 지금 확인, 자동 확인 켜기/끄기 (ui.windows.update.UpdateManager)"""
        win = self.win
        mgr = win.updates
        self.section(lay, "업데이트")
        self.action(lay, f"지금 버전 v{VERSION}", mgr.status or "새 버전이 있는지 GitHub에서 확인해요",
                    "지금 확인", lambda _=False: mgr.check(True))
        if mgr.info is not None:
            self.action(lay, f"새 버전 v{mgr.info['version']}", "업데이트 노트를 보고 업데이트할 수 있어요",
                        "노트 보기", lambda _=False: mgr.show_window(mgr.info))
        self.toggle(lay, "자동으로 확인", "켤 때와 6시간마다 새 버전을 확인해요", mgr.auto_on(),
                    lambda on: self.ctl.set_switch("auto_update", on))

    def fill_record(self, lay):
        """기록: 내보내기 / 불러오기, 초기화"""
        self.section(lay, "저장 데이터")
        self.action(lay, "내보내기", "지금 기록을 파일로 저장해요 (다른 컴퓨터로 옮기거나 백업할 때)", "내보내기...",
                    lambda _=False: self.request_export())
        self.action(lay, "불러오기", "내보낸 파일로 기록을 바꿔요 (지금 기록은 덮어써져요)", "불러오기...",
                    lambda _=False: self.request_import())
        self.msg_line(lay)
        self.section(lay, "기록")
        self.action(lay, "기록 초기화", "레벨, 코인, 작물, 스킨이 모두 처음으로 돌아가며 되돌릴 수 없어요 (창 설정은 그대로)",
                    "초기화...", lambda _=False: self.request_reset())

    # ----- 줄 만들기 -----
    @staticmethod
    def section(lay, text):
        lay.addSpacing(6)
        lay.addWidget(label(text, "hdr"))

    def card(self, lay):
        """카드 한 장: (틀, 왼쪽 세로 배치, 오른쪽 세로 배치)"""
        fr = QFrame()
        fr.setObjectName("shoprow")
        hl = QHBoxLayout(fr)
        hl.setContentsMargins(12, 10, 12, 10)
        hl.setSpacing(10)
        mid = clear(QWidget())
        ml = QVBoxLayout(mid)
        ml.setContentsMargins(0, 0, 0, 0)
        ml.setSpacing(2)
        hl.addWidget(mid, 1)
        right = clear(QWidget())
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(4)
        hl.addWidget(right, 0, Qt.AlignVCenter)
        lay.addWidget(fr)
        return ml, rl

    def text_block(self, ml, name, desc, name_font=None):
        nm = label(name, "rname")
        if name_font:
            nm.setStyleSheet(font_css(font_spec(name_font, 12, "bold")))
        ml.addWidget(nm)
        if desc:
            d = label(desc, "rdesc")
            d.setWordWrap(True)
            ml.addWidget(d)

    def toggle(self, lay, name, desc, on, callback, enabled=True):
        ml, rl = self.card(lay)
        self.text_block(ml, name, desc)
        rl.addWidget(Switch(self.ctl, on, callback, enabled), 0, Qt.AlignRight)

    def switch(self, lay, key, name, desc):
        """창 설정 하나(controller.SWITCHES)를 켜고 끄는 줄"""
        self.toggle(lay, name, desc, self.ctl.switch(key), lambda on, k=key: self.ctl.set_switch(k, on))

    def action(self, lay, name, desc, btn_text, callback):
        ml, rl = self.card(lay)
        self.text_block(ml, name, desc)
        rl.addWidget(button(btn_text, "ghost", callback), 0, Qt.AlignRight)

    def pick_row(self, lay, name, font_id, swatch, note, btn_text, callback):
        """스킨 / 글꼴 한 줄: 이름(글꼴이면 그 글꼴로), 스킨이면 색 견본, 오른쪽에 '사용 중' 같은 안내 또는 '적용' 버튼"""
        ml, rl = self.card(lay)
        if swatch:
            ml.addWidget(swatch_row(swatch, skin_colors(self.ctl.look_ids()[0])["LINE"]))
        self.text_block(ml, name, "", font_id)
        if btn_text:
            rl.addWidget(button(btn_text, "buy", callback), 0, Qt.AlignRight)
        else:
            rl.addWidget(label(note, "hot9" if note == "사용 중" else "lack"), 0, Qt.AlignRight)

    def fill_monitors(self, lay):
        """연결된 모니터 목록 (열 때마다 다시 읽음). 모니터가 하나뿐이면 고를 수 없음."""
        mons = self.win.walkers.monitors()
        if not mons:
            ml, rl = self.card(lay)
            self.text_block(ml, "모니터 정보를 읽지 못했어요", "")
            return
        cur = self.win.walkers.current_monitor()
        for i, m in enumerate(mons):
            ml, rl = self.card(lay)
            self.text_block(ml, monitor_label(i, m, len(mons)), "")
            if cur is not None and m["dev"] == cur["dev"]:
                rl.addWidget(label("사용 중", "hot9"), 0, Qt.AlignRight)
            elif len(mons) > 1:
                rl.addWidget(button("선택", "buy", lambda _=False, dev=m["dev"]: self.pick_monitor(dev)), 0, Qt.AlignRight)

    def pick_monitor(self, dev):
        self.ctl.set_walk_monitor(dev, self.win.walkers.monitors())

    # ----- 내보내기 / 불러오기 -----
    def msg_line(self, lay):
        """내보내기·불러오기 결과 안내 (이 탭을 다시 만들 때까지 보임)"""
        if self.msg:
            ml, rl = self.card(lay)
            self.text_block(ml, "결과", self.msg)            # 줄이 바뀌는 글자 칸(desc)에 넣어 창 너비를 넘지 않게

    def pick_save_path(self, name):
        with modal():
            path, _ = QFileDialog.getSaveFileName(self, "기록 내보내기", name, "쌀먹 기록 (*.json)")
        return path

    def pick_open_path(self):
        with modal():
            path, _ = QFileDialog.getOpenFileName(self, "기록 불러오기", "", "쌀먹 기록 (*.json);;모든 파일 (*)")
        return path

    def request_export(self):
        path = self.pick_save_path(export_name())
        if not path:
            return
        if not path.lower().endswith(".json"):
            path += ".json"
        err = self.ctl.export_data(path)
        self.msg = err or "내보냈어요: " + os.path.basename(path)
        self.refresh()

    def request_import(self):
        path = self.pick_open_path()
        if not path:
            return
        try:
            total, imported, farm = read_import(path)
        except ValueError as e:
            self.msg = "불러오지 못했어요: " + str(e) + " (기록은 그대로예요)"
            self.refresh()
            return
        lv = level_of(farm["exp"])
        text = (f"이 파일로 기록을 바꿀까요?\n\n총 입력 {total:,} · 코인 {farm['coins']:,} · 레벨 {lv}\n\n"
                "지금 기록은 이 파일의 기록으로 덮어써지고 되돌릴 수 없어요 (되돌리려면 먼저 내보내기를 해 두세요). "
                "창 위치와 항상 위 같은 창 설정은 그대로 유지돼요.")
        if not self.confirm("기록 불러오기", text, "바꾸기", "취소", QMessageBox.Question):
            return
        self.msg = "불러왔어요."
        self.ctl.import_data(total, imported, farm)      # 바뀐 기록으로 이 창도 다시 그려짐 (changed 'all')

    # ----- 기록 초기화 -----
    def confirm(self, title, text, yes, no, icon=QMessageBox.Warning):
        box = QMessageBox(self)
        box.setWindowTitle(title)
        box.setText(text)
        box.setIcon(icon)
        yb = box.addButton(yes, QMessageBox.YesRole)
        nb = box.addButton(no, QMessageBox.NoRole)
        box.setDefaultButton(nb)                        # 기본은 '취소'
        with modal():                                   # 떠 있는 동안 이 창을 다시 그리지 않음 (누른 버튼이 지워지지 않게)
            box.exec()
        return box.clickedButton() is yb

    def request_reset(self):
        if self.confirm("기록 초기화", "정말 초기화할까요?\n레벨, 코인, 작물, 스킨이 모두 처음으로 돌아가며 되돌릴 수 없어요.",
                        "초기화", "취소"):
            self.ctl.reset()
