"""두더지 잡기 구멍·풀밭을 고정 난수와 낮 팔레트로 굽는다."""

from __future__ import annotations

import argparse
import importlib.util
import random
from pathlib import Path

from PIL import Image, ImageDraw

_spec = importlib.util.spec_from_file_location("whack_hammer", Path(__file__).with_name("hammer.py"))
ART = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ART)


def grass(index: int) -> Image.Image:
    """논 바닥과 같은 색에 작은 풀잎·물빛만 넣고 가장자리는 공통색으로 남긴다."""
    rng = random.Random(f"whack-grass-v1-{index}")
    im = Image.new("RGBA", (48, 48), "#5b9451")
    draw = ImageDraw.Draw(im)
    for _ in range(43):
        x, y = rng.randrange(3, 44), rng.randrange(3, 44)
        color = rng.choice(("#78ad5b", "#99c86c", "#477347"))
        draw.line((x, y + 1, x + 1, y - 1), fill=color)
        if rng.randrange(3) == 0:
            draw.point((x + 2, y), fill=color)
    for _ in range(5):
        x, y = rng.randrange(3, 42), rng.randrange(3, 44)
        draw.line((x, y, x + 2, y), fill="#7cc5bc")
    return im


def hole() -> Image.Image:
    """어두운 입구와 뒤 둔덕, y=27부터 입구 전체를 덮는 앞 둔덕을 분리한다."""
    back = Image.new("RGBA", (72, 36))
    d = ImageDraw.Draw(back)
    # 기하 모양을 최종 픽셀에 직접 그려 안티앨리어싱 없이 굽는다.
    d.polygon(((4, 21), (7, 15), (14, 10), (24, 7), (45, 7), (58, 11), (65, 17), (68, 24), (61, 30), (11, 30)), fill="#86513b")
    d.polygon(((9, 17), (16, 12), (27, 9), (45, 9), (56, 13), (60, 17), (49, 15), (23, 15)), fill="#c68b52")
    d.ellipse((9, 14, 62, 31), fill="#402b32")
    d.ellipse((13, 17, 58, 30), fill="#251c25")
    d.line((15, 16, 25, 14, 45, 14, 55, 17), fill="#624039", width=2)
    rng = random.Random("whack-hole-v1")
    for _ in range(13):
        x, y = rng.randrange(16, 56), rng.randrange(9, 13)
        d.point((x, y), fill=rng.choice(("#a76b45", "#e6ae68")))
    back = ART.finish(back)
    front = Image.new("RGBA", (72, 36))
    d = ImageDraw.Draw(front)
    # 외곽선이 늘어나도 y<27에 선이 생기지 않도록 원래 위 끝은 28에 둔다.
    d.polygon(((5, 28), (65, 28), (62, 31), (54, 33), (19, 33), (10, 31)), fill="#a76b45")
    d.line((11, 29, 60, 29), fill="#e6ae68", width=2)
    d.line((19, 32, 53, 32), fill="#86513b")
    for _ in range(9):
        d.point((rng.randrange(18, 55), rng.randrange(30, 33)), fill=rng.choice(("#c68b52", "#86513b")))
    front = ART.finish(front)
    sheet = Image.new("RGBA", (144, 36))
    sheet.alpha_composite(back)
    sheet.alpha_composite(front, (72, 0))
    return sheet


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()
    if not args.check_only:
        ART.OUTPUT.mkdir(parents=True, exist_ok=True)
        hole().save(ART.OUTPUT / "hole.png", optimize=True)
        sheet = Image.new("RGBA", (192, 48))
        for i in range(4):
            sheet.alpha_composite(grass(i), (i * 48, 0))
        sheet.save(ART.OUTPUT / "grass.png", optimize=True)
    ART.validate(ART.PROPS)
