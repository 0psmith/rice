"""작업표시줄 동물 창을 이 컴퓨터에서 끄는 스위치 walk_taskbar (이슈 #133)."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from ssalmeok.ui.main.walkers import WalkerManager


class FakeAssets:
    def available(self, aid):
        return True

    def walk_size(self, aid):           # 걷는 출력 크기 (이슈 #287): 모두 기본 64
        return 64


class FakeGame:
    def __init__(self):
        self.farm = {"walk_on": ["cat"]}


class WalkTaskbarTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def make(self, settings, mini=False):
        m = WalkerManager(FakeGame(), FakeAssets(), settings, lambda: mini)
        self.addCleanup(m.shutdown)
        return m

    def test_default_on(self):
        self.assertTrue(self.make({}).enabled())
        self.assertTrue(self.make({}, mini=True).enabled())

    def test_off_wins_over_screen_switches(self):
        for mini in (False, True):
            m = self.make({"walk_taskbar": False, "walk_normal": True, "walk_mini": True}, mini)
            self.assertFalse(m.enabled())

    def test_screen_switches_still_apply(self):
        self.assertFalse(self.make({"walk_taskbar": True, "walk_normal": False}).enabled())
        self.assertTrue(self.make({"walk_taskbar": True, "walk_normal": False}, mini=True).enabled())

    def test_turning_off_removes_window(self):
        settings = {}
        m = self.make(settings)
        m.sync()
        self.assertIsNotNone(m.win)
        settings["walk_taskbar"] = False
        m.sync()
        self.assertIsNone(m.win)
        settings["walk_taskbar"] = True
        m.sync()
        self.assertIsNotNone(m.win)


if __name__ == "__main__":
    unittest.main()
