"""생성한 적·보스 원화를 정리하고 PNG 규격을 검사한다.

uv run --no-project --with pillow --with numpy python -I scripts/art/night_farm/creatures.py .ai/night-art/A
원화 폴더는 필수 인자이며, --check-only는 생성 없이 최종 그림만 검사한다.
"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


ROOT = Path(__file__).resolve().parents[3]
OUTPUT = ROOT / "resources/arcade/night_farm"
NAVY = (13, 10, 22, 255)
BG = (42, 42, 80, 255)
# 이름: (폴더, 프레임 크기, 장수, 원화 가로 칸, 원화 세로 칸, 비행 여부)
SPECS = {
    "hopper": ("enemies", 128, 8, 4, 2, False),
    "crow": ("enemies", 128, 8, 4, 2, False),
    "wasp": ("enemies", 128, 8, 4, 2, True),
    "bomber": ("enemies", 128, 8, 4, 2, False),
    "boar": ("enemies", 128, 8, 4, 2, False),
    "mole": ("enemies", 128, 8, 4, 2, False),
    "mound": ("enemies", 128, 2, 2, 1, False),
    "pumpkin": ("bosses", 256, 6, 3, 2, False),
    "queen": ("bosses", 256, 6, 3, 2, True),
    "combine": ("bosses", 256, 6, 3, 2, False),
}
GREEN_SOURCES = {"pumpkin", "queen", "combine"}


def key_masks(rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """선명한 마젠타와 초록 키 색을 가려낸다. 올리브색 식물은 남긴다."""
    r, g, b = np.moveaxis(rgb.astype(np.int16), -1, 0)
    magenta = (r > 210) & (b > 210) & (g < 65) & (np.abs(r - b) < 45)
    green = (g > 145) & (g > r * 1.7) & (g > b * 1.7)
    return magenta, green


def extract(cell: Image.Image, green: bool) -> Image.Image:
    """키 색과 반투명 가장자리를 버린 뒤 불투명 경계를 한 원화 픽셀 다듬는다."""
    a = np.array(cell.convert("RGBA"))
    magenta, green_mask = key_masks(a[:, :, :3])
    visible = (a[:, :, 3] >= 224) & ~magenta
    if green:
        visible &= ~green_mask
    mask = Image.fromarray(np.where(visible, 255, 0).astype(np.uint8))
    a[:, :, 3] = np.array(mask.filter(ImageFilter.MinFilter(3)))
    a[a[:, :, 3] == 0, :3] = 0
    im = Image.fromarray(a)
    bounds = im.getbbox()
    if not bounds:
        raise ValueError("원화에 빈 프레임이 있습니다")
    return im.crop(bounds)


def raw_frames(source: Path, cols: int, rows: int, green: bool) -> list[Image.Image]:
    with Image.open(source) as im:
        return [
            extract(
                im.crop((round(x * im.width / cols), round(y * im.height / rows),
                         round((x + 1) * im.width / cols), round((y + 1) * im.height / rows))),
                green,
            )
            for y in range(rows) for x in range(cols)
        ]


def reduce_palette(frames: list[Image.Image]) -> list[Image.Image]:
    """같은 캐릭터의 모든 프레임에 95색 팔레트와 정확한 남색 1px 외곽선을 쓴다."""
    pixels = np.concatenate([
        np.array(f)[:, :, :3][np.array(f)[:, :, 3] == 255] for f in frames
    ])
    swatch = Image.fromarray(pixels.reshape(1, -1, 3))
    palette = swatch.quantize(colors=95, method=Image.Quantize.MEDIANCUT,
                             dither=Image.Dither.NONE)
    result = []
    for frame in frames:
        alpha = frame.getchannel("A")
        quantized = frame.convert("RGB").quantize(palette=palette, dither=Image.Dither.NONE).convert("RGBA")
        quantized.putalpha(alpha)
        # 키 색 검사는 원화와 최종 팔레트 양쪽에서 한다.
        ring = np.array(alpha.filter(ImageFilter.MaxFilter(3))).astype(np.int16) - np.array(alpha)
        border = Image.new("RGBA", frame.size, NAVY)
        border.putalpha(Image.fromarray(np.clip(ring, 0, 255).astype(np.uint8)))
        border.alpha_composite(quantized)
        arr = np.array(border)
        arr[arr[:, :, 3] == 0, :3] = 0
        result.append(Image.fromarray(arr))
    return result


def save_indexed(im: Image.Image, destination: Path) -> None:
    """쓸 색만 정확히 옮긴 팔레트 PNG로 저장한다. 0번만 완전 투명이다."""
    arr = np.array(im)
    opaque = arr[:, :, 3] == 255
    colors, inverse = np.unique(arr[opaque, :3], axis=0, return_inverse=True)
    assert len(colors) <= 96
    indices = np.zeros(opaque.shape, dtype=np.uint8)
    indices[opaque] = inverse + 1
    indexed = Image.fromarray(indices).convert("P")
    palette = [0, 0, 0] + colors.reshape(-1).tolist()
    indexed.putpalette(palette + [0] * (768 - len(palette)))
    indexed.save(destination, transparency=0, optimize=True)


def build(name: str, work: Path) -> dict:
    folder, size, count, cols, rows, flying = SPECS[name]
    destination = OUTPUT / folder / f"{name}.png"
    destination.parent.mkdir(parents=True, exist_ok=True)
    if name == "hopper":
        shutil.copyfile(work / "hopper-approved.png", destination)
        return {"copied": "hopper-approved.png", "unchanged": True}
    frames = raw_frames(work / f"{name}-source.png", cols, rows, name in GREEN_SOURCES)
    assert len(frames) == count
    baseline = size - 3
    max_width = max(f.width for f in frames)
    max_height = max(f.height for f in frames)
    # 공통 배율 하나만 쓴다. 자세마다 따로 크기를 맞추지 않는다.
    usable_height = 38 if name == "mound" else size - (22 if flying else 12)
    scale = min((size - 12) / max_width, usable_height / max_height)
    placed = []
    metadata = {"source": f"{name}-source.png", "scale": scale, "placements": []}
    for index, original in enumerate(frames):
        frame = original.resize((max(1, round(original.width * scale)),
                                 max(1, round(original.height * scale))), Image.Resampling.NEAREST)
        # 축소 격자에 따라 생긴 투명 테두리는 잘라 중심과 바닥이 알파에 정확히 맞게 한다.
        frame = frame.crop(frame.getbbox())
        x = size // 2 - frame.width // 2
        if flying and index < count - 1:
            center_y = size // 2 - (8 if size == 256 else 0)
            y = center_y - frame.height // 2
        else:
            # 이 뒤 외곽선이 아래로 1px 더 붙으므로 내용은 기준선 바로 위에 놓는다.
            y = baseline - frame.height
        canvas = Image.new("RGBA", (size, size))
        canvas.alpha_composite(frame, (x, y))
        placed.append(canvas)
        metadata["placements"].append({"x": x, "y": y, "width": frame.width, "height": frame.height})
    placed = reduce_palette(placed)
    sheet = Image.new("RGBA", (size * count, size))
    for index, frame in enumerate(placed):
        sheet.alpha_composite(frame, (size * index, 0))
        frame.resize((size * 4, size * 4), Image.Resampling.NEAREST).save(work / f"{name}-{index + 1:02d}-4x.png")
    save_indexed(sheet, destination)
    return metadata


def validate(work: Path) -> None:
    """크기·프레임·팔레트·이진 알파·중심·바닥·키 색을 검사하고 로그를 남긴다."""
    lines = []
    total = 0
    for name, (folder, size, count, _cols, _rows, flying) in SPECS.items():
        path = OUTPUT / folder / f"{name}.png"
        with Image.open(path) as source:
            assert source.size == (size * count, size), (name, source.size)
            assert source.mode in {"RGBA", "P"}, (name, source.mode)
            im = source.convert("RGBA")
        arr = np.array(im)
        alpha = np.unique(arr[:, :, 3]).tolist()
        assert set(alpha) == {0, 255}, (name, "알파", alpha)
        opaque = arr[:, :, 3] == 255
        color_count = len(np.unique(arr[opaque, :3], axis=0))
        assert 64 <= color_count <= 96, (name, "팔레트", color_count)
        magenta, green = key_masks(arr[:, :, :3])
        assert not np.any(magenta & opaque), (name, "마젠타 잔여")
        if name in GREEN_SOURCES:
            assert not np.any(green & opaque), (name, "초록 키 색 잔여")
        bounds = []
        for index in range(count):
            frame = im.crop((index * size, 0, (index + 1) * size, size))
            box = frame.getbbox()
            assert box, (name, index, "빈 프레임")
            bounds.append(box)
            assert abs((box[0] + box[2] - 1) / 2 - size // 2) <= 0.5, (name, index, "가로 중심", box)
            if flying and index < count - 1:
                center_y = size // 2 - (8 if size == 256 else 0)
                assert abs((box[1] + box[3] - 1) / 2 - center_y) <= 0.5, (name, index, "비행 중심", box)
                assert box[3] - 1 < size - 3, (name, index, "비행 높이", box)
            else:
                assert box[3] - 1 == size - 3, (name, index, "바닥 기준선", box)
            if name == "mound":
                assert 32 <= box[3] - box[1] <= 42, (name, index, "흙더미 높이", box)
        total += path.stat().st_size
        lines.append(f"PASS {folder}/{name}.png: {im.width}x{im.height}, frames={count}, alpha={alpha}, "
                     f"colors={color_count}, baseline={size - 3}{' (fall only; other frames centered)' if flying else ''}, "
                     f"magenta=0, green_key={'0' if name in GREEN_SOURCES else 'not-used'}, bytes={path.stat().st_size}, bbox={bounds}")
    lines.append(f"PASS total: files={len(SPECS)}, bytes={total}, MiB={total / 1048576:.3f}")
    log = "\n".join(lines) + "\n"
    print(log, end="")
    (work / "validation.txt").write_text(log, encoding="utf-8")


def preview(work: Path) -> None:
    """모든 프레임을 지정한 바탕에 2배 최근접으로 놓고 개별 4배 그림도 남긴다."""
    width = 3104
    height = sum(size * 2 + 42 for _folder, size, *_rest in SPECS.values()) + 16
    canvas = Image.new("RGBA", (width, height), BG)
    draw = ImageDraw.Draw(canvas)
    y = 16
    for name, (folder, size, count, *_rest) in SPECS.items():
        draw.text((16, y), name.upper() + "  " + ("W1 W2 A1 A2 HIT FALL" if count == 6 else
                  "W1 W2 W3 W4 A1 A2 HIT FALL" if count == 8 else "BURROW1 BURROW2"), fill="white")
        im = Image.open(OUTPUT / folder / f"{name}.png").convert("RGBA")
        canvas.alpha_composite(im.resize((im.width * 2, im.height * 2), Image.Resampling.NEAREST), (16, y + 22))
        for index in range(count):
            frame = im.crop((index * size, 0, (index + 1) * size, size))
            enlarged = Image.new("RGBA", (size * 4, size * 4), BG)
            enlarged.alpha_composite(frame.resize(enlarged.size, Image.Resampling.NEAREST))
            enlarged.save(work / f"{name}-{index + 1:02d}-4x.png")
        y += size * 2 + 42
    canvas.save(work.parent / "preview-A.png")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_dir", type=Path, help="원화와 중간물을 둘 폴더")
    parser.add_argument("--check-only", action="store_true", help="최종 그림 규격만 검사")
    args = parser.parse_args()
    work = args.source_dir.resolve()
    work.mkdir(parents=True, exist_ok=True)
    if not args.check_only:
        metadata = {name: build(name, work) for name in SPECS}
        (work / "placements.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
        preview(work)
    validate(work)


if __name__ == "__main__":
    main()
