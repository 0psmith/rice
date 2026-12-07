"""설정 창의 '이 컴퓨터에서 동물 걷기' 스위치 (이슈 #133). 창 테스트라 test_walk_taskbar 와 따로 둠."""
import os

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from test_window import APP, WindowCase

from PySide6.QtWidgets import QFrame, QLabel  # noqa: E402

from ssalmeok.ui.theme.consts import SETTINGS_TABS  # noqa: E402
from ssalmeok.ui.widgets.rows import Switch  # noqa: E402

TITLE = "이 컴퓨터에서 동물 걷기"
OFF_NOTE = "작업표시줄 동물은 꺼져 있어요"


class WalkTaskbarSettingsTest(WindowCase):
    def labels(self, w):
        return [lb.text().replace("​", "") for lb in w.findChildren(QLabel) if lb.isVisibleTo(w)]

    def switch_of(self, w, title):
        for lb in w.findChildren(QLabel):
            if lb.text().replace("​", "") == title and lb.isVisibleTo(w):
                card = lb.parentWidget()
                while card is not None and not (isinstance(card, QFrame) and card.objectName() == "shoprow"):
                    card = card.parentWidget()
                return card.findChild(Switch)
        self.fail(f"{title} 줄이 없음")

    def test_switch_turns_walkers_off(self):
        win = self.make_window()
        win.open_settings(SETTINGS_TABS.index("일반"))
        w = win.settings_win
        APP.processEvents()
        sw = self.switch_of(w, TITLE)
        self.assertTrue(sw.on)                                      # 기본은 켬
        self.assertTrue(win.walkers.enabled())
        sw.cb(False)
        APP.processEvents()
        self.assertFalse(win.ctl.settings["walk_taskbar"])
        self.assertFalse(self.read_save()["settings"]["walk_taskbar"])     # 바로 저장
        self.assertFalse(win.walkers.enabled())
        self.assertIsNone(win.walkers.win)
        self.assertFalse(self.switch_of(w, TITLE).on)
        win.open_settings(SETTINGS_TABS.index("동물"))                # 동물 탭에 꺼져 있다는 안내
        APP.processEvents()
        self.assertIn(OFF_NOTE, self.labels(win.settings_win))
        if os.environ.get("SSALMEOK_SHOTS"):
            win.settings_win.grab().save(os.path.join(os.environ["SSALMEOK_SHOTS"], "settings_walk_off_animals.png"))
            win.open_settings(SETTINGS_TABS.index("일반"))
            APP.processEvents()
            win.settings_win.grab().save(os.path.join(os.environ["SSALMEOK_SHOTS"], "settings_walk_off_general.png"))
