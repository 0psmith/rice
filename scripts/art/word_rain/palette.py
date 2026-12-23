"""단어 소나기 그림이 같이 쓰는 팔레트와 도우미 (비 오는 논).

생성 원화를 다듬는 스크립트(sprites.py)와 코드로 굽는 스크립트(scenery.py)가 이 파일을 같이 씁니다.
`python -I`로 돌리므로 import 대신 `importlib`로 이 파일을 읽습니다(sprites.py·scenery.py 의 `shared()`).
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
OUTPUT = ROOT / "resources/arcade/word_rain"
WORK = ROOT / ".ai/wr-art"
OUTLINE = (25, 28, 44)          # 1px 짙은 외곽선 (낮의 들판과 같은 남색)

# 비 오는 논 팔레트. 디더링 없이 가장 가까운 색으로 줄인다. 줄마다 한 계열.
COLORS = """
191c2c 262b3d 343a50 464d63 5c6479 77809a 949db4 b4bccf d3d9e6 eef1f7 ffffff
2a3448 3a4760 4c5c78 607392 7a8eac 97aac4 b6c6da d4e0ec
2b2840 3d3858 524b70 6a628a 8a82a8
1f3a40 2a4f55 37676b 4a8282 63a09b 85bdb4 aedbd0 d6f0e8
1f3a26 2b5131 3b6b3a 4f8744 67a24f 84bc5c a6d273 c9e696 e6f5bc
2e231f 43322a 5b4434 765a41 93734f b08f62 cbad7c e3cd9f
7a5b22 a07a2c c49d3a e2c050 f4dc6e fbef9f fff7c8
6e2c2a 9a3f33 c4573d e47a4a f4a066 f8c79a
3c6fa0 5a92c4 80b6e0 a9d6f2 d4eefc
8a3a52 c86478 e8909e f6c1c8
5a3e7a 7d5aa0 a383c4
""".split()
RGB = [tuple(bytes.fromhex(c)) for c in COLORS]
ALL = set(RGB) | {OUTLINE}
_PAL = Image.new("P", (1, 1))
_PAL.putpalette([v for c in RGB for v in c] + list(OUTLINE) * (256 - len(RGB)))


def hexrgb(c: str) -> tuple[int, int, int]:
    """'4a8282' 또는 '#4a8282' -> (74, 130, 130). 팔레트에 없는 색이면 오류."""
    rgb = tuple(bytes.fromhex(c.lstrip("#")))
    if rgb not in ALL:
        raise ValueError(f"팔레트에 없는 색 {c}")
    return rgb


def quantize(img: Image.Image, alpha_cut: int = 128) -> Image.Image:
    """RGBA 그림을 팔레트 색으로 줄이고 알파를 0/255로 정리한다 (디더링 없음)."""
    img = img.convert("RGBA")
    a = np.array(img.getchannel("A"))
    q = img.convert("RGB").quantize(palette=_PAL, dither=Image.Dither.NONE).convert("RGB")
    out = np.dstack([np.array(q), np.where(a >= alpha_cut, 255, 0).astype(np.uint8)])
    return Image.fromarray(out, "RGBA")


def outline(img: Image.Image, color=OUTLINE) -> Image.Image:
    """투명한 칸 중 불투명 칸과 상하좌우로 닿은 칸을 외곽선 색으로 칠한다."""
    arr = np.array(img.convert("RGBA"))
    solid = arr[..., 3] > 0
    near = np.zeros_like(solid)
    near[1:] |= solid[:-1]
    near[:-1] |= solid[1:]
    near[:, 1:] |= solid[:, :-1]
    near[:, :-1] |= solid[:, 1:]
    ring = near & ~solid
    arr[ring] = (*color, 255)
    return Image.fromarray(arr, "RGBA")


def problems(img: Image.Image, opaque: bool = False) -> list[str]:
    """규격 문제 목록: 알파가 0/255가 아님, 팔레트 밖 색, (opaque 이면) 투명 칸."""
    arr = np.array(img.convert("RGBA"))
    out = []
    alpha = set(np.unique(arr[..., 3]).tolist())
    if not alpha <= {0, 255}:
        out.append(f"알파 값 {sorted(alpha)}")
    if opaque and 0 in alpha:
        out.append("투명 칸이 있음")
    seen = {tuple(p) for p in arr[arr[..., 3] > 0][:, :3].tolist()}
    extra = seen - ALL
    if extra:
        out.append(f"팔레트 밖 색 {len(extra)}개")
    if not seen:
        out.append("빈 그림")
    return out
