"""기본 화면 둥근 모서리 (이슈 #135): 모서리 바깥은 투명, 배경 그림 스킨에서도 밖으로 새지 않음."""
import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from test_window import APP, WindowCase

from ssalmeok.ui.theme.consts import MINI_RADIUS, NORMAL_RADIUS, window_radius  # noqa: E402


class RoundCornersTest(WindowCase):
    def corners_clear(self, img):
        w, h = img.width(), img.height()
        return [img.pixelColor(x, y).alpha() for x, y in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1))]

    def test_radius(self):
        self.assertEqual(window_radius(True), MINI_RADIUS)
        self.assertEqual(window_radius(False), NORMAL_RADIUS)
        self.assertLess(NORMAL_RADIUS, MINI_RADIUS)

    def test_normal_corners_transparent(self):
        win = self.make_window()
        win.show()
        for skin in (None, "spring"):                                  # 단색 바탕 / 배경 그림 스킨
            if skin:
                win.ctl.preview("skin", skin)
            APP.processEvents()
            img = win.grab().toImage()
            self.assertEqual(self.corners_clear(img), [0, 0, 0, 0], skin)
            self.assertEqual(img.pixelColor(img.width() // 2, 0).alpha(), 255)          # 위 가운데 테두리는 그대로
            self.assertEqual(img.pixelColor(img.width() // 2, img.height() // 2).alpha(), 255)
