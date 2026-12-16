"""생성 원화를 48픽셀 강화 아이콘 시트로 정리하고 규격을 검사한다."""

from pathlib import Path
import argparse

import numpy as np
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parents[3]
WORK = ROOT / ".ai/night-art/C"
OUTPUT = ROOT / "resources/arcade/night_farm/upgrades.png"
NAMES = ("pellets", "pump", "pierce", "bigmelon", "burn", "wisp",
         "pouch", "swift", "bash", "hearty", "groove", "tough")
NAVY = (13, 10, 22)


def key_pixels(a):
    """실제 키 색인 선명한 마젠타 조각만 센다."""
    rgb = a[:, :, :3].astype(np.int16)
    r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    return ((a[:, :, 3] > 0) & (r > 210) & (b > 210) & (g < 55)
            & (np.abs(r - b) < 45))


def clean_mask(mask):
    """격자 경계에 걸친 이웃 그림의 작은 조각과 원화 잡점을 없앤다."""
    seen = np.zeros(mask.shape, dtype=bool)
    components = []
    for y, x in zip(*np.where(mask)):
        if seen[y, x]:
            continue
        pending = [(int(y), int(x))]
        seen[y, x] = True
        points = []
        while pending:
            yy, xx = pending.pop()
            points.append((yy, xx))
            for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                ny, nx = yy + dy, xx + dx
                if (0 <= ny < mask.shape[0] and 0 <= nx < mask.shape[1]
                        and mask[ny, nx] and not seen[ny, nx]):
                    seen[ny, nx] = True
                    pending.append((ny, nx))
        components.append(points)
    cleaned = np.zeros(mask.shape, dtype=bool)
    minimum = max(len(points) for points in components) * 0.01
    for points in components:
        if len(points) >= minimum:
            yy, xx = zip(*points)
            cleaned[yy, xx] = True
    return cleaned


def build():
    """원화의 도트와 이진 알파를 유지하고 공통 팔레트를 적용한다."""
    source = Image.open(WORK / "upgrades-source.png").convert("RGBA")
    frames = []
    for i, name in enumerate(NAMES):
        col, row = i % 4, i // 4
        box = (round(col * source.width / 4), round(row * source.height / 3),
               round((col + 1) * source.width / 4), round((row + 1) * source.height / 3))
        a = np.array(source.crop(box))
        opaque = clean_mask((a[:, :, 3] >= 128) & ~key_pixels(a))
        a[:, :, 3] = np.where(opaque, 255, 0)
        a[~opaque, :3] = 0
        icon = Image.fromarray(a)
        bounds = icon.getbbox()
        if not bounds:
            raise ValueError(f"빈 원화: {name}")
        icon = icon.crop(bounds)
        scale = min(40 / icon.width, 40 / icon.height)
        icon = icon.resize((max(1, round(icon.width * scale)),
                            max(1, round(icon.height * scale))), Image.Resampling.NEAREST)
        # 축소할 때 사라진 가장자리 점 때문에 실제 윤곽이 치우치지 않게 한다.
        icon = icon.crop(icon.getbbox())
        frame = Image.new("RGBA", (48, 48))
        frame.alpha_composite(icon, ((48 - icon.width) // 2, (48 - icon.height) // 2))
        frames.append(frame)

    pixels = np.concatenate([np.array(f)[:, :, :3][np.array(f)[:, :, 3] == 255]
                             for f in frames])
    palette = Image.fromarray(pixels.reshape(1, -1, 3)).quantize(
        colors=79, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    sheet = Image.new("RGBA", (576, 48))
    for i, frame in enumerate(frames):
        alpha = frame.getchannel("A")
        quantized = frame.convert("RGB").quantize(palette=palette,
            dither=Image.Dither.NONE).convert("RGBA")
        quantized.putalpha(alpha)
        # 바깥 한 겹을 같은 짙은 남색으로 확실히 두른다.
        border = Image.new("RGBA", (48, 48), NAVY + (255,))
        border.putalpha(alpha.filter(ImageFilter.MaxFilter(3)))
        border.alpha_composite(quantized)
        a = np.array(border)
        a[a[:, :, 3] == 0, :3] = 0
        sheet.alpha_composite(Image.fromarray(a), (48 * i, 0))
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(OUTPUT, optimize=True)
    # 카드와 같은 남색에서 실제 표시 배율과 더 큰 검토 배율을 모두 남긴다.
    for factor, path in [(2, ROOT / ".ai/night-art/preview-C.png"),
                         (4, WORK / "preview-4x.png")]:
        preview = Image.new("RGBA", (4 * 48 * factor, 3 * 48 * factor), (42, 42, 80, 255))
        for i in range(12):
            icon = sheet.crop((48 * i, 0, 48 * (i + 1), 48))
            icon = icon.resize((48 * factor, 48 * factor), Image.Resampling.NEAREST)
            preview.alpha_composite(icon, ((i % 4) * 48 * factor, (i // 4) * 48 * factor))
        preview.save(path)


def check():
    """크기·알파·빈 칸·여백·중앙 정렬·키 색·공통 팔레트를 검사한다."""
    im = Image.open(OUTPUT)
    assert im.size == (576, 48), im.size
    a = np.array(im.convert("RGBA"))
    alphas = np.unique(a[:, :, 3]).tolist()
    assert set(alphas) == {0, 255}, alphas
    keys = int(key_pixels(a).sum())
    assert keys == 0, f"키 색 잔여: {keys}"
    colors = len(np.unique(a[a[:, :, 3] == 255, :3], axis=0))
    assert 64 <= colors <= 96, colors
    lines = [f"PASS upgrades.png: {im.mode} 576x48, alpha={alphas}, colors={colors}, key=0, bytes={OUTPUT.stat().st_size}"]
    for i, name in enumerate(NAMES):
        frame = im.convert("RGBA").crop((48 * i, 0, 48 * (i + 1), 48))
        bounds = frame.getbbox()
        assert bounds is not None, f"빈 칸: {name}"
        left, top, right, bottom = bounds
        margins = (left, top, 48 - right, 48 - bottom)
        assert min(margins) >= 3, (name, margins)
        assert abs(left - (48 - right)) <= 1, (name, "가로 중앙", margins)
        assert abs(top - (48 - bottom)) <= 1, (name, "세로 중앙", margins)
        fa = np.array(frame)
        alpha = frame.getchannel("A")
        interior = np.array(alpha.filter(ImageFilter.MinFilter(3))) == 255
        edge = (fa[:, :, 3] == 255) & ~interior
        assert np.all(fa[edge, :3] == NAVY), (name, "외곽선 색")
        lines.append(f"PASS {i + 1:02d} {name}: bbox={bounds}, margins={margins}, outline=#0d0a16")
    result = "\n".join(lines) + "\n"
    print(result, end="")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="원화 없이 최종 시트만 검사")
    args = parser.parse_args()
    if not args.check:
        build()
    result = check()
    if not args.check:
        (WORK / "validation.txt").write_text(result, encoding="utf-8")
