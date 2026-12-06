"""view/wrap.py: 띄어쓰기 없는 긴 낱말에 줄바꿈 자리 넣기"""
import unittest

from ssalmeok.view.wrap import ZWSP, soft_wrap


class SoftWrapTest(unittest.TestCase):
    def test_long_file_name_gets_breaks(self):
        s = soft_wrap("저장 폴더에 data.json.sync-20261206-131327-local.bak 로 남겨 두었어요.")
        self.assertIn(ZWSP, s)
        self.assertEqual(s.replace(ZWSP, ""), "저장 폴더에 data.json.sync-20261206-131327-local.bak 로 남겨 두었어요.")
        self.assertIn("data." + ZWSP + "json", s)

    def test_short_words_unchanged(self):
        for t in ("설정 > 기록 > 불러오기로 다시 쓸 수 있어요.", "1,234 코인", "Lv.5", "", None):
            self.assertEqual(soft_wrap(t), t)

    def test_no_break_at_end(self):
        path = r"C:\Users\someone\AppData\Roaming\쌀먹."
        s = soft_wrap(path)
        self.assertFalse(s.endswith(ZWSP))
        self.assertIn("\\" + ZWSP, s)                                   # 경로 구분자 뒤에서 줄을 바꿀 수 있음
        self.assertEqual(s.replace(ZWSP, ""), path)


if __name__ == "__main__":
    unittest.main()
