"""공지·패치노트(releases/*.md) 읽기 테스트. 실행:  uv run python -m unittest discover tests"""
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src" / "qt"), str(ROOT / "src")]

from qt_infologic import notes_markdown, read_notice, release_notes  # noqa: E402
from version import VERSION  # noqa: E402


class NotesTest(unittest.TestCase):
    def test_sorted_newest_first_and_skips_non_versions(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d)
            (p / "2.9.md").write_text("- 아홉", encoding="utf-8")
            (p / "2.10.md").write_text("- 열", encoding="utf-8")
            (p / "공지.md").write_text("- 공지", encoding="utf-8")
            (p / "1.0.md").write_bytes("- 하나".encode("cp949"))          # 메모장 ANSI 저장도 읽힘
            (p / "2.0.md").write_text("   ", encoding="utf-8")            # 빈 노트는 뺌
            self.assertEqual(release_notes(d), [("2.10", "- 열"), ("2.9", "- 아홉"), ("1.0", "- 하나")])
            md = read_notice(d)
            self.assertTrue(md.startswith("# 공지\n\n- 공지"))
            self.assertIn(f"지금 버전: v{VERSION}", md)
            self.assertLess(md.index("## v2.10"), md.index("## v2.9"))

    def test_empty(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(read_notice(d), "등록된 공지가 없어요.")

    def test_markdown(self):
        self.assertEqual(notes_markdown([("v2.4", "- a"), ("2.3", "- b\n")]), "## v2.4\n\n- a\n\n## v2.3\n\n- b")

    def test_repo_release_folder(self):
        """저장소의 releases/ 에 지금 버전 노트가 있고 공지 창에 나옴"""
        vers = [v for v, _ in release_notes(str(ROOT / "releases"))]
        self.assertEqual(vers[0], VERSION)
        self.assertIn("# 공지", read_notice(str(ROOT / "releases")))


if __name__ == "__main__":
    unittest.main()
