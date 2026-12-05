"""공지·패치노트(releases/*.md) 읽기 테스트. 실행:  uv run python -m unittest discover tests
서버 공지와 버전 고르기는 test_notice.py."""
import pathlib
import tempfile
import unittest

from ssalmeok.update.version import VERSION
from ssalmeok.view.info import NO_NOTICE, default_note, notes_markdown, notice_markdown, release_notes

ROOT = pathlib.Path(__file__).resolve().parent.parent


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
            self.assertEqual(notice_markdown(None, d), "- 공지")

    def test_empty(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(release_notes(d), [])
            self.assertEqual(notice_markdown(None, d), NO_NOTICE)

    def test_markdown(self):
        """업데이트 창이 쓰는 여러 버전 노트"""
        self.assertEqual(notes_markdown([("v2.4", "- a"), ("2.3", "- b\n")]), "## v2.4\n\n- a\n\n## v2.3\n\n- b")

    def test_repo_release_folder(self):
        """저장소의 releases/ 에 지금 버전 노트가 있고 공지 창이 처음에 그것을 고름. 기본 공지도 있음"""
        notes = release_notes(str(ROOT / "releases"))
        self.assertEqual(notes[0][0], VERSION)
        self.assertEqual(default_note(notes), 0)
        self.assertNotEqual(notice_markdown(None, str(ROOT / "releases")), NO_NOTICE)


if __name__ == "__main__":
    unittest.main()
