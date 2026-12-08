"""쌀먹 - 지금 버전과 버전 비교 (화면과 무관).
버전은 여기 VERSION 한 곳에서 정합니다. 올릴 때는 scripts/bump_version.py 를 씁니다 (pyproject.toml, uv.lock, releases/<버전>.md 도 같이 맞춤)."""
import re

VERSION = "2.13.0"

_VER_RE = re.compile(r"^[vV]?(\d+(?:\.\d+){0,2})$")


def parse_version(text):
    """'2.3', 'v2.3.1' -> (2, 3, 0), (2, 3, 1). 버전 모양이 아니면 None"""
    m = _VER_RE.match(str(text).strip())
    if not m:
        return None
    nums = [int(n) for n in m.group(1).split(".")]
    return tuple(nums + [0] * (3 - len(nums)))


def is_newer(candidate, current=VERSION):
    """candidate 가 current 보다 새 버전인지 (둘 중 하나라도 버전 모양이 아니면 False)"""
    a, b = parse_version(candidate), parse_version(current)
    return a is not None and b is not None and a > b
