"""쌀먹 Qt - 설정 창. 탭(일반 / 색상 / 배경 / 글꼴 / 동물 / 기록)마다 한 줄로 이어진 목록(구역별 카드)으로 보여 줍니다.
테두리 없는 별도 창(ui.widgets.popup.PopupWindow)이고, 바꾼 값은 controller(set_switch, set_skin, set_font, set_effect_on,
reset, import_data ...)가 저장하고 알립니다. 이 창은 controller.changed 를 받아 다시 그립니다."""
import os
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QVBoxLayout, QWidget

from ssalmeok.core.balance.levels import level_of
from ssalmeok.platform import autostart, elevation
from ssalmeok.storage.save import export_name, read_import
from ssalmeok.ui import sound as arcade_sound
from ssalmeok.ui.theme.consts import MYPAGE_TABS, NORMAL_W, SETTINGS_LIST_H, SETTINGS_TABS
from ssalmeok.ui.theme.skinart import ART
from ssalmeok.ui.theme.style import has_art, skin_colors
from ssalmeok.ui.widgets.common import button, clear, label, set_tip, swatch_row
from ssalmeok.ui.widgets.popup import PopupWindow, modal, modal_active
from ssalmeok.ui.widgets.rows import RowsMixin, Switch  # noqa: F401  (Switch: 예전 자리에서 import 하는 곳이 있어 남겨 둠)
from ssalmeok.ui.widgets.dialog import confirm
from ssalmeok.update.version import VERSION
from ssalmeok.view.cards import CLEAR_MAX, CLEAR_STEP, clear_text
from ssalmeok.view.cosmetics import (OWNED_EMPTY, font_state, owned_fonts, owned_skins, rent_desc, skin_state,
                                     skin_swatch)
from ssalmeok.view.monitors import monitor_label
from ssalmeok.view.online import account_line, import_warning
from ssalmeok.view import elevation as elevation_text
from ssalmeok.view import hide, scale, tray
from ssalmeok.view import sound as sound_text
from ssalmeok.view.hide import crops_can_hide
from ssalmeok.view.record import LIFETIME_DESC, LIFETIME_TITLE, lifetime_text

MY_ANIMALS_TAB = MYPAGE_TABS.index("내동물")    # 마이페이지 '내동물' 탭 번호 (동물 고르기, 이슈 #158)
RECORD_TAB = SETTINGS_TABS.index("기록")     # 기록 탭 번호


class SettingsWindow(RowsMixin, PopupWindow):
    # 돈·진행 숫자(money)는 기록 탭의 평생 기록 한 줄만 고칩니다 (창 전체를 다시 만들지 않음, on_changed)
    KINDS = frozenset({"money", "crops", "animals", "cosmetics", "settings", "online"})

    def __init__(self, win):
        super().__init__(win, "설정", "settingswin")
        self.tab = 0
        self.msg = ""                              # 기록 탭의 내보내기·불러오기 결과 안내
        self.autostart_err = ""                    # 자동 실행을 바꾸지 못했을 때 이유 (다음에 바꿀 때까지 보임)
        self._to_top = False
        self.lifetime_lbl = None                   # 기록 탭의 평생 기록 글자 (키 입력·클릭마다 글자만 고침)
        self.scale_btns = {}                       # 일반 탭의 화면 크기 버튼 {배율: 버튼}
        self.restart_btn = None                    # 화면 크기를 바꿨을 때 보이는 [지금 다시 켜기]
        self.volume_sliders = {}                   # 소리 탭의 크기 슬라이더 {설정 키: 슬라이더}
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
        if kinds <= {"money"}:                     # 키 입력·클릭·코인만 바뀜: 평생 기록 글자만
            self.update_lifetime()
            return
        self.refresh()

    def update_lifetime(self):
        if self.lifetime_lbl is not None and self.tab == RECORD_TAB:
            self.lifetime_lbl.setText(lifetime_text(self.game))

    def refresh(self):
        """지금 고른 탭을 지금 설정과 가진 것에 맞게 다시 만듭니다 (같은 탭이면 보던 스크롤 위치 유지).
        확인 상자가 떠 있으면(예: 초기화 확인 중 업데이트 확인 결과가 옴) 닫힌 뒤에 다시 만듭니다."""
        if modal_active():
            self.defer({"all"})
            return
        self.take_pending()
        self.lifetime_lbl = None
        self.scale_btns, self.restart_btn = {}, None
        self.volume_sliders = {}
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(12, 4, 12, 12)
        lay.setSpacing(8)
        [self.fill_general, self.fill_colors, self.fill_backgrounds, self.fill_fonts, self.fill_animals,
         self.fill_sounds, self.fill_record][self.tab](lay)
        lay.addStretch(1)
        keep = 0 if self._to_top else None
        self._to_top = False
        self.swap(self.scroll, content, keep)

    def fill_general(self, lay):
        """일반: 계정(맨 위), 창(작물 칸 투명도·화면 크기 포함), 작업표시줄 동물이 걷는 모니터"""
        ctl = self.ctl
        self.fill_account(lay)
        self.section(lay, "창")
        self.switch(lay, "topmost", "항상 위에 표시", "다른 창 위에 항상 떠 있어요")
        self.switch(lay, "mini", "미니 버전", "작은 창으로 바꿔요 (우클릭 메뉴에서도 바꿀 수 있어요)")
        self.fill_close_to_tray(lay)
        can = ctl.mini_crops_can_hide()
        self.toggle(lay, "미니에서 작물 칸 보이기",
                    "끄면 미니 화면에서 작물 칸이 사라져요 (수확은 자동으로 계속 · 창 크기는 그대로)" if can
                    else "자동 수확을 사면 쓸 수 있어요",
                    ctl.mini_crops_shown(), lambda on: ctl.set_switch("mini_crops", on), can)
        self.fill_hide(lay)
        self.fill_card_clear(lay)
        self.fill_ui_scale(lay)
        self.fill_autostart(lay)
        self.fill_admin(lay)
        self.section(lay, "작업표시줄 동물이 걷는 모니터")
        self.fill_walk_taskbar(lay)
        self.fill_monitors(lay)
        self.fill_update(lay)

    def fill_hide(self, lay):
        """기본 화면 숨기기 (view/hide.py, 이슈 #223): 작물 칸(자동 수확을 산 뒤에만)과 상단 메뉴 줄"""
        ctl = self.ctl
        can = crops_can_hide(ctl.game.farm)
        self.toggle(lay, hide.CROPS_NAME, hide.crops_desc(ctl.game.farm), ctl.crops_hidden(),
                    lambda on: ctl.set_switch(hide.CROPS_KEY, on), can)
        self.toggle(lay, hide.TOPBAR_NAME, hide.TOPBAR_DESC, ctl.topbar_hidden(),
                    lambda on: ctl.set_switch(hide.TOPBAR_KEY, on))

    def fill_sounds(self, lay):
        """소리 탭 (view/sound.py, 이슈 #299): 오락실 음소거(설정 arcade_sound 를 뒤집어 보임, 맵의 스피커 버튼과 같은 값),
        효과음·배경음악 크기. 소리를 낼 수 없는 컴퓨터면 모두 막고 까닭을 적음"""
        ctl, V = self.ctl, sound_text
        snd = arcade_sound.ensure(ctl)
        ok = snd.available()
        self.section(lay, V.TAB_SECTION)
        self.toggle(lay, V.MUTE_NAME, V.MUTE_DESC if ok else V.SWITCH_NO, not (ok and ctl.switch(V.KEY)),
                    lambda on: ctl.set_switch(V.KEY, not on), ok)

        def set_sfx(v):
            ctl.set_sound_volume(V.SFX_VOL_KEY, v)
            snd.sample()

        rows = ((V.SFX_VOL_NAME, V.SFX_VOL_DESC, V.SFX_VOL_KEY, lambda v: None, set_sfx),
                (V.MUSIC_VOL_NAME, V.MUSIC_VOL_DESC, V.MUSIC_VOL_KEY, snd.preview_music,
                 lambda v: ctl.set_sound_volume(V.MUSIC_VOL_KEY, v)))
        self.volume_sliders = {}
        for name, desc, key, on_move, on_set in rows:
            sl = self.slider(lay, name, desc, V.volume_of(ctl.settings, key), V.VOL_MAX, V.VOL_STEP, V.volume_text,
                             on_move, on_set)
            sl.setEnabled(ok)
            self.volume_sliders[key] = sl

    def fill_walk_taskbar(self, lay):
        """작업표시줄(Mac 은 Dock 위) 동물 창을 이 컴퓨터에서 켜고 끄기 (컴퓨터마다 따로, 이슈 #133).
        끄면 기본·미니 화면 모두 동물 창을 띄우지 않음. 마우스 공유 앱(Deskflow 등)이 다른 컴퓨터로 못 넘어갈 때 쓰라고 안내."""
        where = "Dock 위" if sys.platform == "darwin" else "작업표시줄 위"
        self.switch(lay, "walk_taskbar", "이 컴퓨터에서 동물 걷기",
                    f"끄면 이 컴퓨터에서는 {where}에 동물이 나오지 않아요 · "
                    "Deskflow 같은 마우스 공유 앱으로 다른 컴퓨터에 안 넘어가면 꺼 보세요")

    def fill_close_to_tray(self, lay):
        """닫기(X)를 누르면 트레이(macOS 메뉴바)로 보내기 (view/tray.py, ui/main/tray.py). 아직 고르지 않았으면 꺼진 모양"""
        ok = self.win.tray.available()
        mac = sys.platform == "darwin"
        self.toggle(lay, tray.switch_title(mac), tray.switch_desc(mac, ok), ok and tray.close_choice(self.ctl.settings) is True,
                    lambda on: self.ctl.set_switch(tray.CLOSE_KEY, on), ok)

    def fill_card_clear(self, lay):
        """작물 칸 투명도 슬라이더 (view/cards.py). 끄는 동안은 기본 화면 카드에 미리 보이고, 놓으면 저장."""
        ctl = self.ctl
        strip = self.win.strip
        if has_art(ctl.look_ids()[0], "normal"):
            desc = "높일수록 배경 그림이 작물 칸 뒤로 비쳐 보여요 · 0%면 불투명 · 글씨가 잘 안 보이면 낮춰 주세요"
        else:
            desc = "배경 그림이 있는 스킨에서만 비쳐 보여요 (지금 스킨은 바뀌지 않아요)"
        self.slider(lay, "작물 칸 투명도 (기본 화면)", desc, ctl.card_clear(), CLEAR_MAX, CLEAR_STEP, clear_text,
                    strip.preview_clear, ctl.set_card_clear)

    def fill_ui_scale(self, lay):
        """화면 크기 (view/scale.py): 배율 버튼 줄. 저장한 값이 지금 실행과 다르면 안내와 [지금 다시 켜기]."""
        ctl = self.ctl
        ml, rl = self.card(lay)
        self.text_block(ml, scale.TITLE, scale.ENV_DESC if scale.env_override(os.environ) else scale.DESC)
        row = clear(QWidget())
        hl = QHBoxLayout(row)
        hl.setContentsMargins(0, 4, 0, 0)
        hl.setSpacing(2)
        cur = ctl.ui_scale()
        self.scale_btns = {}
        for v, enabled, ok in scale.options(cur, scale.effective_scale(os.environ), self.win_size(), self.screen_avail()):
            b = button(scale.scale_text(v), "tab", lambda _=False, v=v: self.pick_scale(v))
            b.setCheckable(True)
            b.setChecked(v == cur)
            b.setEnabled(enabled)
            holder = b
            if not enabled:                     # 막힌 버튼은 마우스 이벤트를 못 받으므로 감싼 칸에 말풍선
                holder = clear(QWidget())
                bl = QHBoxLayout(holder)
                bl.setContentsMargins(0, 0, 0, 0)
                bl.addWidget(b)
            if not ok:
                set_tip(holder, scale.TOO_BIG_TIP)
            hl.addWidget(holder)
            self.scale_btns[v] = b
        hl.addStretch(1)
        ml.addWidget(row)
        self.restart_btn = None
        if ctl.scale_needs_restart():
            self.restart_btn = self.action(lay, scale.restart_note(cur), "", scale.RESTART_BTN,
                                           lambda _=False: self.win.restart_app(), obj="buy")

    def win_size(self):
        """기본 화면의 바깥 크기 (지금 배율의 논리 px). 미니보다 커서 이것으로 화면에 들어가는지 봄"""
        return NORMAL_W, self.win.normal_h or self.win.height()

    def screen_avail(self):
        """기본 창이 있는 화면의 작업 영역 (지금 배율의 논리 px). 못 읽으면 None (막지 않음)"""
        try:
            scr = self.win.screen() or QGuiApplication.primaryScreen()
            a = scr.availableGeometry()
            return a.width(), a.height()
        except Exception:
            return None

    def pick_scale(self, value):
        """배율 버튼: 저장하고(바뀌면 controller 가 settings 를 알려 다시 그림), 같은 값을 다시 눌러도 표시는 그대로"""
        self.ctl.set_ui_scale(value)
        cur = self.ctl.ui_scale()
        for v, b in self.scale_btns.items():
            b.setChecked(v == cur)

    def fill_account(self, lay):
        """계정 (일반 탭 맨 위, 이슈 #208): 지금 로그인 상태를 한 줄로 보여 주고 [계정]으로 계정 창을 엶
        (ui/online.py, ui/windows/account.py). 예전 마이페이지 머리의 [계정]을 옮김. 온라인 기능이 없으면 구역 없음"""
        svc = self.ctl.online
        if svc is None or not svc.enabled:
            return
        self.section(lay, "계정")
        self.action(lay, "로그인 상태", account_line(svc.view_state()), "계정",
                    lambda _=False: self.win.open_account())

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

    def fill_admin(self, lay):
        """[관리자 권한으로 다시 켜기] (이슈 #108): Windows 에서 지금 관리자 권한이 아닐 때만 보임 (platform/elevation.py). 글자는 view/elevation.py."""
        self.admin_btn = None                   # 일반 권한일 때만 있는 [관리자 권한으로 다시 켜기]
        if not elevation.offered():
            return
        self.admin_btn = self.action(lay, elevation_text.TITLE, elevation_text.DESC, elevation_text.BTN,
                                     lambda _=False: self.win.restart_app(admin=True), obj="buy")

    def set_autostart(self, on):
        self.autostart_err = self.ctl.set_autostart(on) or ""     # 바꾼 뒤 controller 가 settings 를 알려 이 창이 다시 그려짐
        self.refresh()

    def empty_note(self, lay):
        """가진 것이 하나도 없을 때 안내 한 줄 (view/cosmetics.py 의 OWNED_EMPTY)"""
        ml, rl = self.card(lay)
        self.text_block(ml, OWNED_EMPTY, "")

    def skin_rows(self, lay, with_art):
        """스킨 목록: 가진 것만 (with_art: 배경 그림이 있는 스킨만 / 없는 스킨만). 그림이 있는지는 skins 폴더의 파일로 정함.
        가진 것이 없으면 안내 한 줄."""
        ctl = self.ctl
        g = self.game
        farm, now = g.farm, g.wall()
        skins = owned_skins(farm, ART.has_art, with_art, now)          # 기간 중인 기간제도 (이슈 #159)
        for s in skins:
            sid = s["id"]
            swatch = skin_swatch(s)
            desc = rent_desc(g.rent_left("skin", sid)) if g.rented("skin", sid) else ""
            if skin_state(farm, sid, now) == "using":
                self.pick_row(lay, s["name"], None, swatch, "사용 중", None, None, desc)
            else:
                self.pick_row(lay, s["name"], None, swatch, "", "적용", lambda _=False, i=sid: ctl.set_skin(i), desc)
        if not skins:
            self.empty_note(lay)

    def fill_colors(self, lay):
        """색상: 가진 스킨 중 배경 그림이 없는 것"""
        self.section(lay, "색상 스킨")
        self.skin_rows(lay, False)

    def fill_backgrounds(self, lay):
        """배경: 배경 애니메이션 스위치, 가진 스킨 중 배경 그림이 있는 것 (효과는 마이페이지 효과 탭, 작물 칸 투명도는 일반 탭)"""
        self.section(lay, "배경 스킨")
        self.switch(lay, "bg_anim", "배경 애니메이션", "배경 그림이 움직여요 (끄면 첫 장으로 멈춰요)")
        self.skin_rows(lay, True)

    def fill_fonts(self, lay):
        """글꼴: 가진 것만"""
        ctl = self.ctl
        farm = self.game.farm
        self.section(lay, "글꼴")
        for f in owned_fonts(farm):
            fid = f["id"]
            state = font_state(farm, f)
            if state == "missing":
                self.pick_row(lay, f["name"], fid, None, "글꼴 파일이 없어요", None, None)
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
        if not self.ctl.switch("walk_taskbar"):
            self.text_block(self.card(lay)[0], "작업표시줄 동물은 꺼져 있어요",
                            "일반 탭의 '이 컴퓨터에서 동물 걷기'를 켜야 위 두 스위치가 적용돼요")
        self.action(lay, "동물 고르기", "어떤 동물을 나오게 할지는 마이페이지의 '내동물' 탭에서 골라요", "마이페이지 열기",
                    lambda _=False: self.win.open_mypage(MY_ANIMALS_TAB))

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
        self.toggle(lay, "자동으로 확인", "켤 때와 1시간마다 새 버전을 확인해요", mgr.auto_on(),
                    lambda on: self.ctl.set_switch("auto_update", on))

    def fill_record(self, lay):
        """기록: 평생 기록, 내보내기 / 불러오기, 초기화"""
        self.section(lay, LIFETIME_TITLE)
        ml, rl = self.card(lay)
        self.lifetime_lbl = label(lifetime_text(self.game), "rname")
        self.lifetime_lbl.setWordWrap(True)          # 큰 숫자·넓은 글꼴에서도 창 너비를 넘지 않게
        ml.addWidget(self.lifetime_lbl)
        d = label(LIFETIME_DESC, "rdesc")
        d.setWordWrap(True)
        ml.addWidget(d)
        self.section(lay, "저장 데이터")
        self.action(lay, "내보내기", "지금 기록을 파일로 저장해요 (다른 컴퓨터로 옮기거나 백업할 때)", "내보내기...",
                    lambda _=False: self.request_export())
        self.action(lay, "불러오기", "내보낸 파일로 기록을 바꿔요 (지금 기록은 덮어써져요)", "불러오기...",
                    lambda _=False: self.request_import())
        self.msg_line(lay)
        self.section(lay, "기록")
        self.action(lay, "기록 초기화", "레벨, 코인, 작물, 스킨이 모두 처음으로 돌아가며 되돌릴 수 없어요 (창 설정은 그대로)",
                    "초기화...", lambda _=False: self.request_reset())

    # ----- 줄 만들기 (section, card, text_block, toggle, action 은 RowsMixin) -----
    def switch(self, lay, key, name, desc):
        """창 설정 하나(controller.SWITCHES)를 켜고 끄는 줄"""
        self.toggle(lay, name, desc, self.ctl.switch(key), lambda on, k=key: self.ctl.set_switch(k, on))

    def pick_row(self, lay, name, font_id, swatch, note, btn_text, callback, desc=""):
        """스킨 / 글꼴 한 줄: 이름(글꼴이면 그 글꼴로), 스킨이면 색 견본, 오른쪽에 '사용 중' 같은 안내 또는 '적용' 버튼.
        desc: 이름 아래 작은 글 (기간제 스킨의 '기간제 · 3일 남음')"""
        ml, rl = self.card(lay)
        if swatch:
            ml.addWidget(swatch_row(swatch, skin_colors(self.ctl.look_ids()[0])["LINE"]))
        self.text_block(ml, name, desc, font_id)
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
            total, imported, farm, mark = read_import(path, report=True)
        except ValueError as e:
            self.msg = "불러오지 못했어요: " + str(e) + " (기록은 그대로예요)"
            self.refresh()
            return
        lv = level_of(farm["exp"])
        warn = import_warning(mark, farm)         # 봉인이 맞지 않는 파일 등: 가져오면 온라인 순위에서 빠진다고 먼저 알림
        ask = f"{warn}\n\n그래도 이 파일로 기록을 바꿀까요?" if warn else "이 파일로 기록을 바꿀까요?"
        text = (f"{ask}\n\n총 입력 {total:,} · 코인 {farm['coins']:,} · 레벨 {lv}\n\n"
                "지금 기록은 이 파일의 기록으로 덮어써지고 되돌릴 수 없어요 (되돌리려면 먼저 내보내기를 해 두세요). "
                "창 위치와 항상 위 같은 창 설정은 그대로 유지돼요.")
        if not self.confirm("기록 불러오기", text, "바꾸기", "취소", True):     # 지금 기록을 덮어씀 (되돌릴 수 없음)
            return
        self.msg = "불러왔어요."
        if not self.ctl.import_data(total, imported, farm):   # 바뀐 기록으로 이 창도 다시 그려짐 (changed 'all')
            self.msg = ""                                      # 같이 치기 중이라 막힘 (막혔다는 안내는 controller 가 띄움)
            self.refresh()

    # ----- 기록 초기화 -----
    def confirm(self, title, text, yes, no, danger=True):
        """확인 상자 (테스트는 이것을 바꿔 끼움). 이 창에서 묻는 것은 모두 되돌릴 수 없어 기본이 danger"""
        return confirm(self, title, text, yes, no, danger)

    def request_reset(self):
        if self.confirm("기록 초기화", "정말 초기화할까요?\n레벨, 코인, 작물, 스킨이 모두 처음으로 돌아가며 되돌릴 수 없어요.",
                        "초기화", "취소"):
            self.ctl.reset()
