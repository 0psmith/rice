"""다섯 맵의 32px 바닥 타일을 고정 난수와 공통 팔레트로 굽는다."""

from __future__ import annotations

import argparse
import importlib.util
import random
from pathlib import Path

from PIL import Image, ImageDraw


def shared():
    """공통 팔레트와 규격 검사기를 읽는다."""
    spec = importlib.util.spec_from_file_location("day_field_creatures", Path(__file__).with_name("creatures.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


MAP_COLORS = {
    "paddy": ("#5b9451", "#78ad5b", "#99c86c"),
    "orchard": ("#78ad5b", "#99c86c", "#5b9451"),
    "greenhouse": ("#c7ab5a", "#e1c879", "#a88b46"),
    "creek": ("#78ad5b", "#99c86c", "#5b9451"),
    "sunflower": ("#99c86c", "#bfdf8d", "#78ad5b"),
}


def tile(map_id: str, index: int) -> Image.Image:
    """타일 가장자리에 튀는 무늬가 없는 잔디·흙·물 변형을 만든다."""
    rng = random.Random(f"day-field-ground-v1-{map_id}-{index}")
    base, light, dark = MAP_COLORS[map_id]
    water = map_id == "creek" and index >= 2
    if water:
        base, light, dark = "#5a9fb8", "#7fc4d5", "#407997"
    im = Image.new("RGBA", (32, 32), base)
    draw = ImageDraw.Draw(im)
    for _ in range(18 if water else 25):
        x, y = rng.randrange(2, 28), rng.randrange(2, 29)
        color = light if rng.randrange(2) else dark
        if water:
            draw.line((x, y, min(29, x + rng.randrange(2, 6)), y), fill=color)
        elif map_id == "greenhouse":
            draw.rectangle((x, y, x + 1, y), fill=color)
        else:
            draw.line((x, y + 1, x + 1, y - 1), fill=color)
            if rng.randrange(3) == 0:
                draw.point((x + 2, y), fill=color)
    if map_id == "sunflower":
        for _ in range(3):
            x, y = rng.randrange(3, 29), rng.randrange(3, 29)
            draw.point((x, y), fill="#f8da59")
    if map_id == "paddy":
        # 논 표면에 스친 물빛은 채도가 낮은 작은 점으로만 둔다.
        for _ in range(3):
            x, y = rng.randrange(3, 27), rng.randrange(3, 29)
            draw.line((x, y, x + 2, y), fill="#7cc5bc")
    return im


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()
    art = shared()
    names = {f"ground_{name}": (32, 32, 4) for name in MAP_COLORS}
    if not args.check_only:
        art.OUTPUT.mkdir(parents=True, exist_ok=True)
        for name in MAP_COLORS:
            sheet = Image.new("RGBA", (128, 32))
            for index in range(4):
                sheet.alpha_composite(tile(name, index), (32 * index, 0))
            sheet.save(art.OUTPUT / f"ground_{name}.png", optimize=True)
    art.validate(names)
