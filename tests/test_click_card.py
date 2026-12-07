"""누르는 카드 공통 틀 ClickCard 와 버튼 모양 공통화 (이슈 #137)."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox, QWidget

from ssalmeok.core.balance.cosmetics import DEFAULT_FONT, DEFAULT_SKIN
from ssalmeok.ui.theme.style import build_stylesheet, skin_colors
from ssalmeok.ui.widgets.common import ClickCard

APP = QApplication.instance() or QApplication([])


class ClickCardTest(unittest.TestCase):
    def make(self, **kw):
        hits = []
        card = ClickCard(callback=lambda: hits.append("cb"), **kw)
        card.clicked.connect(lambda: hits.append("sig"))
        card.resize(200, 60)
        card.show()
        self.addCleanup(card.deleteLater)
        return card, hits

    def test_click_inside(self):
        card, hits = self.make()
        self.assertEqual(card.objectName(), "shoprow")
        self.assertEqual(card.cursor().shape(), Qt.PointingHandCursor)
        QTest.mousePress(card, Qt.LeftButton, pos=QPoint(20, 20))
        self.assertEqual(card.property("pressed"), "true")           # 누르는 동안 눌린 모양
        self.assertEqual(hits, [])                                    # 누를 때가 아니라 뗄 때
        QTest.mouseRelease(card, Qt.LeftButton, pos=QPoint(20, 20))
        self.assertEqual(card.property("pressed"), "false")
        self.assertEqual(hits, ["sig", "cb"])

    def test_release_outside_is_not_click(self):
        card, hits = self.make()
        QTest.mousePress(card, Qt.LeftButton, pos=QPoint(20, 20))
        QTest.mouseMove(card, QPoint(500, 20))
        QTest.mouseRelease(card, Qt.LeftButton, pos=QPoint(500, 20))
        self.assertEqual(hits, [])
        self.assertEqual(card.property("pressed"), "false")

    def test_right_button_and_not_clickable(self):
        card, hits = self.make()
        QTest.mouseClick(card, Qt.RightButton, pos=QPoint(20, 20))
        self.assertEqual(hits, [])
        card, hits = self.make(clickable=False)
        self.assertNotEqual(card.cursor().shape(), Qt.PointingHandCursor)
        QTest.mouseClick(card, Qt.LeftButton, pos=QPoint(20, 20))
        self.assertEqual(hits, [])
        self.assertEqual(card.property("pressed"), "false")


class ButtonStyleTest(unittest.TestCase):
    def test_no_square_buttons(self):
        css = build_stylesheet(DEFAULT_SKIN, DEFAULT_FONT)
        for name in ("hot", "plain", "harvest", "buy", "ghost", "tab", "xbtn"):
            rule = css.split(f"QPushButton#{name} {{", 1)[1].split("}", 1)[0]
            self.assertIn("border-radius: 6px", rule, name)

    def test_message_box_default_button_is_buy(self):
        """확인 상자: 기본 버튼은 buy(HOT 바탕), 나머지는 ghost(LINE 바탕) 모양"""
        c = skin_colors(DEFAULT_SKIN)
        host = QWidget()
        host.setStyleSheet(build_stylesheet(DEFAULT_SKIN, DEFAULT_FONT))
        self.addCleanup(host.deleteLater)
        box = QMessageBox(host)
        box.setText("확인할까요?")
        yes = box.addButton("예", QMessageBox.YesRole)
        no = box.addButton("아니요", QMessageBox.NoRole)
        box.setDefaultButton(yes)
        box.show()
        APP.processEvents()
        self.addCleanup(box.close)

        def middle(b):
            return b.grab().toImage().pixelColor(b.width() // 2, 3).name()
        self.assertEqual(middle(yes), QColor(c["HOT"]).name())
        self.assertEqual(middle(no), QColor(c["LINE"]).name())


if __name__ == "__main__":
    unittest.main()
