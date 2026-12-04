"""빌드 전에 저장 파일 봉인 키 파일(src/ssalmeok/storage/_seal_key.py)을 만듭니다 (GitHub 의 자동 빌드가 부름).
키는 환경 변수 SAVE_SEAL_KEY (GitHub secret, 16진수 글자) 에서 읽습니다. 키 값은 화면·로그에 쓰지 않습니다.
- 키가 비어 있으면: 새 버전 게시 빌드(태그, GITHUB_REF_TYPE=tag)는 실패, 그 밖의 빌드는 키 없이 빌드합니다
  (키 없는 exe 는 소스 실행처럼 봉인을 확인하지 않음).
- 만든 파일은 .gitignore 에 있어 커밋되지 않습니다 (scripts/check.py 가 확인). 키는 바꾸지 않습니다
  (바꾸면 모든 사람의 저장 파일이 '파일을 바꾼 흔적'으로 표시됨, src/ssalmeok/storage/seal.py).
사용법:  SAVE_SEAL_KEY=<16진수> uv run python scripts/write_seal_key.py"""
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
KEY_FILE = ROOT / "src" / "ssalmeok" / "storage" / "_seal_key.py"
MIN_BYTES = 16


def key_source(hex_text):
    """16진수 글자 -> 파일 내용. 16진수가 아니거나 너무 짧으면 ValueError (키 값은 오류 글에 넣지 않음)"""
    text = (hex_text or "").strip()
    try:
        key = bytes.fromhex(text)
    except ValueError:
        raise ValueError("SAVE_SEAL_KEY 가 16진수 글자가 아니에요") from None
    if len(key) < MIN_BYTES:
        raise ValueError(f"SAVE_SEAL_KEY 가 너무 짧아요 ({MIN_BYTES}바이트 이상)")
    return ('"""저장 파일 봉인 키. 빌드할 때 scripts/write_seal_key.py 가 만든 파일입니다. 커밋하지 않습니다."""\n'
            f'KEY = bytes.fromhex("{key.hex()}")\n')


def main(environ=os.environ):
    if hasattr(sys.stdout, "reconfigure"):          # GitHub 의 Windows 빌드 화면은 cp1252 라 한국어를 쓰면 멈춤
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except (OSError, ValueError):
            pass
    hex_text = environ.get("SAVE_SEAL_KEY", "")
    is_tag = environ.get("GITHUB_REF_TYPE", "") == "tag"
    if not hex_text.strip():
        if is_tag:
            print("새 버전 게시 빌드인데 GitHub secret SAVE_SEAL_KEY 가 비어 있어요. secret 을 넣은 뒤 다시 빌드해 주세요.")
            return 1
        print("SAVE_SEAL_KEY 가 없어 봉인 키 없이 빌드해요 (게시용이 아닌 빌드).")
        return 0
    try:
        src = key_source(hex_text)
    except ValueError as e:
        print(e)
        return 1
    KEY_FILE.write_text(src, encoding="utf-8")
    print(f"봉인 키 파일을 만들었어요: {KEY_FILE.relative_to(ROOT).as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
