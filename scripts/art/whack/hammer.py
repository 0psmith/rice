"""두더지 잡기 망치 원화를 정리하고 망치·구멍·잔디 규격을 검사한다."""

from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[3]
OUTPUT = ROOT / "resources/arcade/whack"
WORK = ROOT / ".ai/whack-art"
_spec = importlib.util.spec_from_file_location("day_field_creatures", ROOT / "scripts/art/day_field/creatures.py")
DAY = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(DAY)
PALETTE, COLORS, NAVY = DAY.PALETTE, DAY.COLORS, DAY.NAVY
HAMMER = {"hammer": (32, 32, 2)}
PROPS = {"hole": (72, 36, 2), "grass": (48, 48, 4)}
HAMMER_HOT = (10, 28)


def split_frames(raw: Image.Image, count: int) -> tuple[list[Image.Image], list[dict]]:
    """망치 두 자세를 가로로 정렬하고 떨어진 성분을 가까운 자세에 배정한다."""
    a = np.array(raw.convert("RGBA"))
    parts = DAY.components(a[:, :, 3] >= 160)
    assert len(parts) >= count, "본체 수 부족"
    bodies = sorted(parts[:count], key=lambda p: DAY.bounds(p)[0])
    assert not parts[count:] or len(parts[count]) < min(map(len, bodies)) * 0.7, "본체 구분 불확실"
    boxes = [DAY.bounds(p) for p in bodies]
    assert all(0 < b[0] < b[2] < raw.width and 0 < b[1] < b[3] < raw.height for b in boxes), "원화 본체 잘림"
    assert all(boxes[i][2] < boxes[i + 1][0] for i in range(count - 1)), "가로 자세가 겹침"
    groups = [[body] for body in bodies]
    for points in parts[count:]:
        x0, y0, x1, y1 = DAY.bounds(points)
        distances = [max(bx0 - x1, x0 - bx1, 0) ** 2 + max(by0 - y1, y0 - by1, 0) ** 2
                     for bx0, by0, bx1, by1 in boxes]
        groups[min(range(count), key=lambda i: distances[i])].append(points)
    assert sum(len(p) for group in groups for p in group) == int((a[:, :, 3] >= 160).sum()), "원화 픽셀 누락"
    frames, audit = [], []
    for i, group in enumerate(groups):
        points = np.concatenate(group)
        x0, y0, x1, y1 = DAY.bounds(points)
        f = np.zeros((y1 - y0, x1 - x0, 4), dtype=np.uint8)
        f[points[:, 0] - y0, points[:, 1] - x0] = a[points[:, 0], points[:, 1]]
        frames.append(DAY.extract(Image.fromarray(f)))
        audit.append({"frame": i, "source_box": [x0, y0, x1, y1], "source_pixels": len(points), "effects": len(group) - 1})
    return frames, audit


def finish(frame: Image.Image) -> Image.Image:
    """낮 팔레트로 줄이고 최종 해상도의 불투명 가장자리를 남색으로 통일한다."""
    result = DAY.finish(frame)
    a = np.array(result)
    mask = a[:, :, 3] == 255
    padded = np.pad(mask, 1, constant_values=False)
    inside = np.ones_like(mask)
    for dy in range(3):
        for dx in range(3):
            inside &= padded[dy:dy + mask.shape[0], dx:dx + mask.shape[1]]
    a[mask & ~inside, :3] = NAVY
    a[~mask, :3] = 0
    return Image.fromarray(a)


def build() -> None:
    """연결 성분으로 분리한 모든 자세에 같은 축소 배율을 적용한다."""
    name, width, height, count = "hammer", 32, 32, 2
    with Image.open(WORK / f"{name}-source.png") as raw:
        frames, audit = split_frames(raw, count)
    scale = min((width - 6) / max(f.width for f in frames),
                (height - 4) / max(f.height for f in frames))
    resized = [DAY.extract(f.resize((max(1, round(f.width * scale)),
                                    max(1, round(f.height * scale))), Image.Resampling.NEAREST))
               for f in frames]
    sheet = Image.new("RGBA", (width * count, height))
    canvases = []
    for i, frame in enumerate(resized):
        body = DAY.bounds(DAY.components(np.array(frame)[:, :, 3] == 255)[0])
        x = round(width / 2 - (body[0] + body[2]) / 2)
        y = (height - frame.height) // 2
        canvas = Image.new("RGBA", (width, height))
        canvas.alpha_composite(frame, (x, y))
        canvases.append(canvas)
        audit[i].update({"scale": scale, "placed_box": [x, y, x + frame.width, y + frame.height]})
    for i, canvas in enumerate(canvases):
        sheet.alpha_composite(finish(canvas), (i * width, 0))
    OUTPUT.mkdir(parents=True, exist_ok=True)
    sheet.save(OUTPUT / "hammer.png", optimize=True)
    (WORK / f"{name}-layout.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def validate(names: dict | None = None) -> list[str]:
    """망치·구멍·잔디의 크기·팔레트·알파·외곽선·가림·이음매를 확인한다."""
    names = {**HAMMER, **PROPS} if names is None else names
    assert set(names) <= set(HAMMER) | set(PROPS), "검사 대상은 망치·구멍·잔디뿐"
    allowed = {tuple(bytes.fromhex(c)) for c in COLORS}
    lines = []
    for name, (w, h, count) in names.items():
        path = OUTPUT / f"{name}.png"
        with Image.open(path) as raw:
            assert raw.size == (w * count, h), (name, raw.size)
            im = raw.convert("RGBA")
        a = np.array(im)
        assert set(np.unique(a[:, :, 3])) <= {0, 255}, (name, "이진 알파")
        assert {tuple(c) for c in np.unique(a[a[:, :, 3] == 255, :3], axis=0)} <= allowed, (name, "팔레트")
        frames = [im.crop((i * w, 0, (i + 1) * w, h)) for i in range(count)]
        assert len({f.tobytes() for f in frames}) == count, (name, "중복 프레임")
        for i, frame in enumerate(frames):
            assert frame.getbbox(), (name, i, "빈 프레임")
            f = np.array(frame)
            mask = f[:, :, 3] == 255
            if name != "grass":
                assert not np.all(mask), (name, "투명 배경 없음")
                padded = np.pad(mask, 1, constant_values=False)
                inside = np.ones_like(mask)
                for dy in range(3):
                    for dx in range(3):
                        inside &= padded[dy:dy + h, dx:dx + w]
                assert np.all(f[mask & ~inside, :3] == NAVY), (name, i, "외곽선")
        if name == "hammer":
            x, y = HAMMER_HOT
            strike = np.array(frames[1])
            assert strike[y, x, 3] == 0 and strike[y - 1, x, 3] == 255, "핫스팟은 내려친 머리 바로 아래"
        if name == "hole":
            front = np.array(frames[1])[:, :, 3]
            assert not front[:27].any(), "앞 테두리는 구멍 입구 위를 가리지 않음"
            assert np.all(front[27, 12:60] == 255), "대상 폭 전체를 y=27에서 가림"
        if name == "grass":
            for frame in frames:
                f = np.array(frame)
                assert np.all(f[:, :, 3] == 255), "잔디 불투명"
                assert np.all(f[0, :, :3] == (91, 148, 81)) and np.all(f[-1, :, :3] == (91, 148, 81)), "잔디 위·아래 이음매"
                assert np.all(f[:, 0, :3] == (91, 148, 81)) and np.all(f[:, -1, :3] == (91, 148, 81)), "잔디 좌·우 이음매"
        lines.append(f"PASS {path.name} {w * count}x{h} frames={count} alpha=0/255 palette=PASS outline=PASS" +
                     f" bytes={path.stat().st_size}")
    lines.append(f"PASS {len(names)} files")
    WORK.mkdir(parents=True, exist_ok=True)
    (WORK / ("validation.txt" if len(names) == 3 else "validation-hammer.txt" if "hammer" in names else "validation-props.txt")).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return lines


def preview() -> None:
    """남기는 세 시트와 실제 화면 배율의 구멍 합성·망치 핫스팟을 저장한다."""
    canvas = Image.new("RGB", (420, 3 * 122), "#53566b")
    draw = ImageDraw.Draw(canvas)
    for i, name in enumerate({**HAMMER, **PROPS}):
        with Image.open(OUTPUT / f"{name}.png") as raw:
            im = raw.convert("RGBA").resize((raw.width * 2, raw.height * 2), Image.Resampling.NEAREST)
        draw.text((10, i * 122 + 3), name, fill="white")
        canvas.paste(im, (10, i * 122 + 21), im)
    canvas.save(WORK / "preview.png")
    with Image.open(OUTPUT / "grass.png") as raw:
        grass = raw.convert("RGBA")
    panel = Image.new("RGBA", (288, 240))
    for cy, y in enumerate(range(0, panel.height, 96)):
        for cx, x in enumerate(range(0, panel.width, 96)):
            n = (cx + cy * 3) % 4
            tile = grass.crop((n * 48, 0, n * 48 + 48, 48)).resize((96, 96), Image.Resampling.NEAREST)
            panel.alpha_composite(tile, (x, y))
    with Image.open(OUTPUT / "hole.png") as raw:
        hole = raw.convert("RGBA")
    # 예전 32px 대상은 읽기만 하며 새 그림의 팔레트·외곽선 검사를 적용하지 않는다.
    with Image.open(OUTPUT / "mole.png") as raw:
        target = raw.convert("RGBA").crop((0, 0, 32, 32)).resize((96, 96), Image.Resampling.NEAREST)
    hx, hy = 72, 140
    lip_y = hy + 27 * 2
    back = hole.crop((0, 0, 72, 36)).resize((144, 72), Image.Resampling.NEAREST)
    front = hole.crop((72, 0, 144, 36)).resize((144, 72), Image.Resampling.NEAREST)
    panel.alpha_composite(back, (hx, hy))
    targets = Image.new("RGBA", panel.size)
    targets.alpha_composite(target, (hx + (144 - 96) // 2, lip_y - 96))
    # 화면 코드와 같이 구멍 위에서 54px 아래 줄을 기준으로 대상의 아래를 자른다.
    alpha = np.array(targets.getchannel("A"))
    alpha[lip_y:] = 0
    targets.putalpha(Image.fromarray(alpha))
    panel.alpha_composite(targets)
    panel.alpha_composite(front, (hx, hy))
    panel.save(WORK / "hole-check.png")
    cursor = Image.new("RGB", (144, 80), "#78ad5b")
    d = ImageDraw.Draw(cursor)
    with Image.open(OUTPUT / "hammer.png") as raw:
        for i in range(2):
            frame = raw.convert("RGBA").crop((i * 32, 0, i * 32 + 32, 32)).resize((64, 64), Image.Resampling.NEAREST)
            cursor.paste(frame, (i * 72, 0), frame)
            x, y = i * 72 + HAMMER_HOT[0] * 2, HAMMER_HOT[1] * 2
            d.line((x - 3, y, x + 3, y), fill="#efa8b0")
            d.line((x, y - 3, x, y + 3), fill="#efa8b0")
    cursor.save(WORK / "hammer-check.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-only", action="store_true")
    parser.add_argument("--all", action="store_true", help="구멍·잔디도 검사하고 확인용 그림을 만든다")
    args = parser.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    if not args.check_only:
        build()
    validate(None if args.all else HAMMER)
    if args.all:
        preview()
