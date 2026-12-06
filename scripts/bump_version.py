"""버전 올리기: src/ssalmeok/update/version.py, pyproject.toml, uv.lock, 웹 데이터(web/src/data/game-data.json)를 새 버전으로 맞추고, releases/<버전>.md 가 없으면 틀을 만듭니다.
사용법 (프로젝트 폴더에서):  uv run python scripts/bump_version.py 2.5.0   (늘 세 자리: 주.부.수)
그다음 releases/<버전>.md 에 바뀐 점을 쓰고 커밋한 뒤 태그를 올립니다 (docs/release.md)."""
import pathlib
import re
import subprocess
import sys

from ssalmeok.update.version import VERSION, parse_version

ROOT = pathlib.Path(__file__).resolve().parent.parent


def replace_once(path, pattern, repl):
    text = path.read_text(encoding="utf-8")
    new, n = re.subn(pattern, repl, text, count=1, flags=re.M)
    if n != 1:
        raise SystemExit(f"{path.name} 에서 버전 줄을 찾지 못했어요: {pattern}")
    path.write_text(new, encoding="utf-8", newline="\n")


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    new = sys.argv[1].lstrip("vV")
    if not re.fullmatch(r"\d+\.\d+\.\d+", new):          # 2.4.1 부터는 늘 주.부.수 세 자리
        raise SystemExit(f"버전은 세 자리(주.부.수)로 써 주세요: {new} (예: 2.5.0, 2.5.1)")
    if parse_version(new) <= parse_version(VERSION):
        raise SystemExit(f"지금 버전 {VERSION} 보다 높아야 해요: {new}")
    replace_once(ROOT / "src" / "ssalmeok" / "update" / "version.py", r'^VERSION = "[^"]*"', f'VERSION = "{new}"')
    replace_once(ROOT / "pyproject.toml", r'^version = "[^"]*"', f'version = "{new}"')
    subprocess.run(["uv", "lock"], cwd=ROOT, check=True)          # uv.lock 의 프로젝트 버전도 맞춤
    subprocess.run(["uv", "run", "python", "scripts/export_web_data.py"], cwd=ROOT, check=True)   # 웹 데이터의 버전도 맞춤
    note = ROOT / "releases" / f"{new}.md"
    if not note.exists():
        note.write_text("- (바뀐 점을 적어 주세요)\n", encoding="utf-8", newline="\n")
        print(f"만들었어요: releases/{new}.md  <- 바뀐 점을 적어 주세요")
    print(f"버전을 {VERSION} -> {new} 로 바꿨어요. 다음: 노트 작성 -> 커밋 -> git tag v{new} -> git push origin master v{new}")


if __name__ == "__main__":
    main()
