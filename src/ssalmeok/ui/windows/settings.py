"""쌀먹 Qt - 설정 창. 탭(일반 / 색상 / 배경 / 글꼴 / 동물 / 기록)마다 한 줄로 이어진 목록(구역별 카드)으로 보여 줍니다.
테두리 없는 별도 창(ui.widgets.popup.PopupWindow)이고, 바꾼 값은 MainWindow의 함수(set_topmost, set_mode, set_strip, set_walk,
set_skin, set_font, do_reset)가 화면에 반영하고 저장합니다."""
import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (QFileDialog, QFrame, QHBoxLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout,
                               QWidget)

from ssalmeok.core.balance.cosmetics import EFFECTS, FONTS, SKINS
from ssalmeok.core.balance.levels import level_of
from ssalmeok.ui.theme.consts import SETTINGS_LIST_H, SETTINGS_TABS, SWITCH_H, SWITCH_W
from ssalmeok.ui.widgets.popup import PopupWindow
from ssalmeok.ui.theme.skinart import ART
from ssalmeok.ui.theme.style import font_css, font_spec, skin_colors
from ssalmeok.ui.main.walkers import monitor_label
from ssalmeok.storage.save import export_name, read_import
from ssalmeok.update.version import VERSION


def _clear(w):
    w.setObjectName("clear")
    return w


def _label(text, obj, align=None):
    lb = QLabel(text)
    lb.setObjectName(obj)
    if align is not None:
        lb.setAlignment(align)
    return lb


def _button(text, obj, callback):
    b = QPushButton(text)
    b.setObjectName(obj)
    b.setCursor(Qt.PointingHandCursor)
    b.setFocusPolicy(Qt.NoFocus)
    b.clicked.connect(callback)
    return b


class Switch(QWidget):
    """켜고 끄는 스위치. 누르고 그 안에서 떼면 callback(새 값)을 부릅니다 (값을 실제로 바꾸고 다시 그리는 건 부른 쪽)."""

    def __init__(self, win, on, callback, enabled=True):
        super().__init__()
        self.win = win
        self.on = bool(on)
        self.cb = callback
        self.enabled = bool(enabled)             # 꺼져 있으면(회색) 눌러도 아무 일도 없음
        self.setObjectName("clear")
        self.setFixedSize(SWITCH_W, SWITCH_H)
        self.setCursor(Qt.PointingHandCursor if self.enabled else Qt.ArrowCursor)

    def paintEvent(self, e):
        c = skin_colors(self.win.look_ids()[0])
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
    def __init__(self, win):
        super().__init__(win, "설정", "settingswin")
        self.tab = 0
        self.msg = ""                              # 기록 탭의 내보내기·불러오기 결과 안내
        self._to_top = False
        tabs = _clear(QWidget())
        tl = QHBoxLayout(tabs)
        tl.setContentsMargins(10, 0, 10, 4)
        tl.setSpacing(2)
        self.tab_btns = []
        for i, name in enumerate(SETTINGS_TABS):
            b = _button(name, "tab", lambda _=False, i=i: self.select_tab(i))
            b.setCheckable(True)
            tl.addWidget(b)
            self.tab_btns.append(b)
        tl.addStretch(1)
        self.outer.addWidget(tabs)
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
    def refresh(self):
        """지금 고른 탭을 지금 설정과 가진 것에 맞게 다시 만듭니다 (같은 탭이면 보던 스크롤 위치 유지)."""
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
        win = self.win
        st = win.settings
        self.section(lay, "창")
        self.toggle(lay, "항상 위에 표시", "다른 창 위에 항상 떠 있어요", bool(st.get("topmost", False)),
                    lambda on: win.set_topmost(on))
        self.toggle(lay, "미니 버전", "작은 창으로 바꿔요 (우클릭 메뉴에서도 바꿀 수 있어요)", bool(win.mini),
                    lambda on: win.set_mode(on))
        can = win.mini_crops_can_hide()
        self.toggle(lay, "미니에서 작물 칸 보이기",
                    "끄면 미니 화면에서 작물 칸이 사라져요 (수확은 자동으로 계속 · 창 크기는 그대로)" if can
                    else "자동 수확을 사면 쓸 수 있어요",
                    win.mini_crops_shown(), lambda on: win.set_mini_crops(on), can)
        self.section(lay, "작업표시줄 동물이 걷는 모니터")
        self.fill_monitors(lay)
        self.fill_update(lay)

    def skin_rows(self, lay, with_art):
        """스킨 목록 (with_art: 배경 그림이 있는 스킨만 / 없는 스킨만). 그림이 있는지는 skins 폴더의 파일로 정함."""
        win = self.win
        farm = self.game.farm
        for s in SKINS:
            sid = s["id"]
            if bool(ART.has_art(sid)) != with_art:
                continue
            c = s["colors"]
            swatch = [c["BG"], c["PANEL"], c["HOT"], c["TEXT"]]
            if sid not in farm["skins"]:
                self.pick_row(lay, s["name"], None, swatch, "상점에서 살 수 있어요", None, None)
            elif sid == farm["skin"]:
                self.pick_row(lay, s["name"], None, swatch, "사용 중", None, None)
            else:
                self.pick_row(lay, s["name"], None, swatch, "", "적용", lambda _=False, i=sid: win.set_skin(i))

    def fill_colors(self, lay):
        """색상: 배경 그림이 없는 스킨"""
        self.section(lay, "색상 스킨")
        self.skin_rows(lay, False)

    def fill_backgrounds(self, lay):
        """배경: 배경 애니메이션 스위치, 배경 그림이 있는 스킨, 효과"""
        win = self.win
        farm = self.game.farm
        st = win.settings
        self.section(lay, "배경 스킨")
        self.toggle(lay, "배경 애니메이션", "배경 그림이 움직여요 (끄면 첫 장으로 멈춰요)",
                    bool(st.get("bg_anim", True)), lambda on: win.set_bg_anim(on))
        self.skin_rows(lay, True)
        self.section(lay, "효과")
        for e in EFFECTS:
            eid = e["id"]
            if eid in farm.get("effects", []):
                self.toggle(lay, e["name"], "화면 위에 움직이는 효과가 겹쳐요 (기본·미니 화면 모두) · 효과는 하나만 켜져요",
                            win.effect_on(eid), lambda on, i=eid: win.set_effect_on(i, on))
            else:
                self.pick_row(lay, e["name"], None, None, "상점에서 살 수 있어요", None, None)

    def fill_fonts(self, lay):
        """글꼴"""
        win = self.win
        farm = self.game.farm
        self.section(lay, "글꼴")
        for f in FONTS:
            fid = f["id"]
            if fid in farm["fonts"]:
                if not f["ok"]:
                    self.pick_row(lay, f["name"], fid, None, "글꼴 파일이 없어요", None, None)
                elif fid == farm["font"]:
                    self.pick_row(lay, f["name"], fid, None, "사용 중", None, None)
                else:
                    self.pick_row(lay, f["name"], fid, None, "", "적용", lambda _=False, i=fid: win.set_font(i))
            else:
                self.pick_row(lay, f["name"], fid, None, "사용 불가" if not f["ok"] else "상점에서 살 수 있어요", None, None)

    def fill_animals(self, lay):
        """동물: 화면 안 동물, 작업표시줄 동물"""
        win = self.win
        farm = self.game.farm
        st = win.settings
        self.section(lay, "동물")
        self.toggle(lay, "화면 안 동물 (기본 화면)",
                    f"기본 화면 아래에 동물이 걸어요 · 켜 둔 동물 {len(farm['animal_on'])}/{farm['animal_slots']}마리",
                    bool(st.get("show_strip", True)), lambda on: win.set_strip(on))
        self.toggle(lay, "작업표시줄 동물 (기본 화면)",
                    f"기본 화면일 때 작업표시줄 위를 걸어요 · 켜 둔 동물 {len(farm['walk_on'])}/{farm['walk_slots']}마리",
                    bool(st.get("walk_normal", True)), lambda on: win.set_walk("walk_normal", on))
        self.toggle(lay, "작업표시줄 동물 (미니 버전)", "미니 버전일 때 작업표시줄 위를 걸어요",
                    bool(st.get("walk_mini", True)), lambda on: win.set_walk("walk_mini", on))
        self.action(lay, "동물 고르기", "어떤 동물을 나오게 할지는 뽑기 창의 '내 동물' 탭에서 골라요", "뽑기 창 열기",
                    lambda _=False: win.open_gacha())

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
        self.toggle(lay, "자동으로 확인", "켤 때와 6시간마다 새 버전을 확인해요", mgr.auto_on(), self.set_auto_update)

    def set_auto_update(self, on):
        self.win.settings["auto_update"] = bool(on)
        self.win.save_now()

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
        lay.addWidget(_label(text, "hdr"))

    def card(self, lay):
        """카드 한 장: (틀, 왼쪽 세로 배치, 오른쪽 세로 배치)"""
        fr = QFrame()
        fr.setObjectName("shoprow")
        hl = QHBoxLayout(fr)
        hl.setContentsMargins(12, 10, 12, 10)
        hl.setSpacing(10)
        mid = _clear(QWidget())
        ml = QVBoxLayout(mid)
        ml.setContentsMargins(0, 0, 0, 0)
        ml.setSpacing(2)
        hl.addWidget(mid, 1)
        right = _clear(QWidget())
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(4)
        hl.addWidget(right, 0, Qt.AlignVCenter)
        lay.addWidget(fr)
        return ml, rl

    def text_block(self, ml, name, desc, name_font=None):
        nm = _label(name, "rname")
        if name_font:
            nm.setStyleSheet(font_css(font_spec(name_font, 12, "bold")))
        ml.addWidget(nm)
        if desc:
            d = _label(desc, "rdesc")
            d.setWordWrap(True)
            ml.addWidget(d)

    def toggle(self, lay, name, desc, on, callback, enabled=True):
        ml, rl = self.card(lay)
        self.text_block(ml, name, desc)
        sw = Switch(self.win, on, callback) if enabled else Switch(self.win, on, callback, False)
        rl.addWidget(sw, 0, Qt.AlignRight)

    def action(self, lay, name, desc, button, callback):
        ml, rl = self.card(lay)
        self.text_block(ml, name, desc)
        rl.addWidget(_button(button, "ghost", callback), 0, Qt.AlignRight)

    def pick_row(self, lay, name, font_id, swatch, note, button, callback):
        """스킨 / 글꼴 한 줄: 이름(글꼴이면 그 글꼴로), 스킨이면 색 견본, 오른쪽에 '사용 중' 같은 안내 또는 '적용' 버튼"""
        ml, rl = self.card(lay)
        if swatch:
            sw = _clear(QWidget())
            sl = QHBoxLayout(sw)
            sl.setContentsMargins(0, 0, 0, 2)
            sl.setSpacing(2)
            line = skin_colors(self.win.look_ids()[0])["LINE"]
            for color in swatch:
                box = QFrame()
                box.setFixedSize(20, 12)
                box.setStyleSheet(f"background: {color}; border: 1px solid {line};")
                sl.addWidget(box)
            sl.addStretch(1)
            ml.addWidget(sw)
        self.text_block(ml, name, "", font_id)
        if button:
            rl.addWidget(_button(button, "buy", callback), 0, Qt.AlignRight)
        else:
            rl.addWidget(_label(note, "hot9" if note == "사용 중" else "lack"), 0, Qt.AlignRight)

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
                rl.addWidget(_label("사용 중", "hot9"), 0, Qt.AlignRight)
            elif len(mons) > 1:
                rl.addWidget(_button("선택", "buy", lambda _=False, dev=m["dev"]: self.pick_monitor(dev)), 0, Qt.AlignRight)

    def pick_monitor(self, dev):
        self.win.walkers.change_monitor(dev)
        self.refresh()

    # ----- 내보내기 / 불러오기 -----
    def msg_line(self, lay):
        """내보내기·불러오기 결과 안내 (이 탭을 다시 만들 때까지 보임)"""
        if self.msg:
            ml, rl = self.card(lay)
            self.text_block(ml, "결과", self.msg)            # 줄이 바뀌는 글자 칸(desc)에 넣어 창 너비를 넘지 않게

    def pick_save_path(self, name):
        path, _ = QFileDialog.getSaveFileName(self, "기록 내보내기", name, "쌀먹 기록 (*.json)")
        return path

    def pick_open_path(self):
        path, _ = QFileDialog.getOpenFileName(self, "기록 불러오기", "", "쌀먹 기록 (*.json);;모든 파일 (*)")
        return path

    def info(self, title, text):
        box = QMessageBox(self)
        box.setWindowTitle(title)
        box.setText(text)
        box.setIcon(QMessageBox.Information)
        box.exec()

    def request_export(self):
        path = self.pick_save_path(export_name())
        if not path:
            return
        if not path.lower().endswith(".json"):
            path += ".json"
        err = self.win.export_data(path)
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
        self.win.import_data(total, imported, farm)
        self.msg = "불러왔어요."
        self.refresh()

    # ----- 기록 초기화 -----
    def confirm(self, title, text, yes, no, icon=QMessageBox.Warning):
        box = QMessageBox(self)
        box.setWindowTitle(title)
        box.setText(text)
        box.setIcon(icon)
        yb = box.addButton(yes, QMessageBox.YesRole)
        nb = box.addButton(no, QMessageBox.NoRole)
        box.setDefaultButton(nb)                        # 기본은 '취소'
        box.exec()
        return box.clickedButton() is yb

    def request_reset(self):
        if self.confirm("기록 초기화", "정말 초기화할까요?\n레벨, 코인, 작물, 스킨이 모두 처음으로 돌아가며 되돌릴 수 없어요.",
                        "초기화", "취소"):
            self.win.do_reset()
