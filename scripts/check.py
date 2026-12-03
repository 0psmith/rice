"""CI 확인 (빌드 전에): 버전이 한곳으로 맞는지, 노트 파일이 있는지, 모든 모듈이 import 되는지, 단위 테스트.
사용법:  uv run python scripts/check.py [태그]      예: scripts/check.py v2.3  (태그를 주면 태그와 버전이 같은지도 봄)
화면 없이 돌도록 QT_QPA_PLATFORM=offscreen 을 넣습니다."""
import importlib
import os
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src" / "qt"), str(ROOT / "src")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from version import VERSION, parse_version  # noqa: E402

errors = []


def fail(msg):
    errors.append(msg)
    print("  X", msg)


def check_version(tag):
    print(f"버전: {VERSION}")
    if parse_version(VERSION) is None:
        fail(f"src/version.py 의 VERSION 이 버전 모양이 아니에요: {VERSION}")
    m = re.search(r'^version = "([^"]*)"', (ROOT / "pyproject.toml").read_text(encoding="utf-8"), re.M)
    if not m or m.group(1) != VERSION:
        fail(f"pyproject.toml 버전({m.group(1) if m else '없음'})이 src/version.py({VERSION})와 달라요")
    lock = (ROOT / "uv.lock").read_text(encoding="utf-8")
    m = re.search(r'name = "ssalmeok"\nversion = "([^"]*)"', lock)
    if not m or m.group(1) != VERSION:
        fail(f"uv.lock 버전({m.group(1) if m else '없음'})이 {VERSION} 과 달라요 (uv lock 필요)")
    if not (ROOT / "releases" / f"{VERSION}.md").is_file():
        fail(f"releases/{VERSION}.md 가 없어요")
    if tag:
        if parse_version(tag) != parse_version(VERSION) or not tag.startswith("v"):
            fail(f"태그 {tag} 가 버전 v{VERSION} 과 달라요")


def check_imports():
    mods = [p.stem for p in (ROOT / "src").glob("*.py")] + [p.stem for p in (ROOT / "src" / "qt").glob("qt_*.py")]
    print(f"import: {len(mods)}개 모듈")
    for name in sorted(mods):
        try:
            importlib.import_module(name)
        except Exception as e:
            fail(f"{name} import 실패: {e!r}")


def run_tests():
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"))
    res = unittest.TextTestRunner(verbosity=1).run(suite)
    if not res.wasSuccessful():
        fail("단위 테스트 실패")


def main():
    tag = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] else ""
    check_version(tag)
    check_imports()
    run_tests()
    if errors:
        print(f"\n실패 {len(errors)}건")
        sys.exit(1)
    print("\n모두 통과")


if __name__ == "__main__":
    main()
