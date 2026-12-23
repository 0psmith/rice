"""낮의 들판 생성 원화를 정리하고 최종 그림의 규격을 검사한다."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[3]
OUTPUT = ROOT / "resources/arcade/day_field"
WORK = ROOT / ".ai/day-field-art"
NAVY = (25, 28, 44)
# 전체 파일이 함께 쓰는 낮 팔레트. 디더링 없이 가장 가까운 색으로 정리한다.
COLORS = """
191c2c 283044 3b4055 53566b 727889 9ba0ad c9cfda e9edf3 fffff4
251c25 402b32 624039 86513b a76b45 c68b52 e6ae68 f5d48c ffe9b5
493321 66502e 89703e a88b46 c7ab5a e1c879 f3de9e fff1ce
233b2d 315539 477347 5b9451 78ad5b 99c86c bfdf8d e1f0b0
294b4b 35676a 448789 5ba6a4 7cc5bc a7e0d0 d5f3df
233954 315675 407997 5a9fb8 7fc4d5 a9e4ec d7f6f7
3c2b58 5a3e7a 795799 9c78b8 c2a4d5 e7d2eb
632e44 91445b b75c71 da8090 efa8b0 f8ccd0
6c302c 974437 bd5c42 df7b4f f39f68 f8c38c
77531c a57522 cb9b2e e7be3c f8da59 f9e88b fff4bb
""".split()
PALETTE = Image.new("P", (1, 1))
_palette = [v for color in COLORS for v in bytes.fromhex(color)]
PALETTE.putpalette(_palette + list(NAVY) * (256 - len(COLORS)))
CREATURES = {**{f"enemy_{name}": (32, 32, 5) for name in (
    "aphid", "hopper", "caterpillar", "mouse", "crow", "boar")},
    **{f"boss_{name}": (96, 96, 5) for name in ("crow_king", "toad", "beetle")}}


def components(mask: np.ndarray) -> list[np.ndarray]:
    """불투명 픽셀의 8방향 연결 성분을 면적 내림차순으로 돌려준다."""
    unseen = mask.copy()
    components = []
    for y, x in zip(*np.where(mask)):
        if not unseen[y, x]:
            continue
        unseen[y, x] = False
        todo = [(int(y), int(x))]
        points = []
        while todo:
            cy, cx = todo.pop()
            points.append((cy, cx))
            for ny in range(max(0, cy - 1), min(mask.shape[0], cy + 2)):
                for nx in range(max(0, cx - 1), min(mask.shape[1], cx + 2)):
                    if unseen[ny, nx]:
                        unseen[ny, nx] = False
                        todo.append((ny, nx))
        components.append(np.array(points))
    return sorted(components, key=len, reverse=True)


def bounds(points: np.ndarray) -> tuple[int, int, int, int]:
    """연결 성분을 감싸는 반열린 사각형을 돌려준다."""
    y0, x0 = points.min(axis=0)
    y1, x1 = points.max(axis=0) + 1
    return int(x0), int(y0), int(x1), int(y1)


def creature_frames(raw: Image.Image, name: str, count: int) -> tuple[list[Image.Image], list[dict]]:
    """균등 칸 대신 온전한 본체 다섯 개로 원화를 나누고 모든 이펙트를 배정한다."""
    a = np.array(raw.convert("RGBA"))
    parts = components(a[:, :, 3] >= 160)
    assert len(parts) >= count, (name, "본체 수 부족")
    bodies = sorted(parts[:count], key=lambda points: bounds(points)[0])
    assert not parts[count:] or len(parts[count]) < min(map(len, bodies)) * 0.25, (name, "본체 구분 불확실")
    boxes = [bounds(points) for points in bodies]
    for box in boxes:
        assert box[0] > 0 and box[1] > 0 and box[2] < raw.width and box[3] < raw.height, (name, "원화 본체 잘림")
    groups = [[body] for body in bodies]
    for points in parts[count:]:
        x0, y0, x1, y1 = bounds(points)
        distances = [max(bx0 - x1, x0 - bx1, 0) ** 2 + max(by0 - y1, y0 - by1, 0) ** 2
                     for bx0, by0, bx1, by1 in boxes]
        groups[min(range(count), key=lambda i: distances[i])].append(points)
    assert sum(len(part) for group in groups for part in group) == int((a[:, :, 3] >= 160).sum()), (name, "원화 픽셀 누락")
    frames = []
    audit = []
    for index, group in enumerate(groups):
        points = np.concatenate(group)
        x0, y0, x1, y1 = bounds(points)
        frame = np.zeros((y1 - y0, x1 - x0, 4), dtype=np.uint8)
        frame[points[:, 0] - y0, points[:, 1] - x0] = a[points[:, 0], points[:, 1]]
        frames.append(extract(Image.fromarray(frame)))
        audit.append({"frame": index + 1, "source_box": [x0, y0, x1, y1],
                      "source_pixels": len(points), "effects": len(group) - 1})
    return frames, audit


def extract(cell: Image.Image) -> Image.Image:
    """원화의 실제 알파를 이진화하고 투명 여백을 걷어낸다."""
    a = np.array(cell.convert("RGBA"))
    a[:, :, 3] = np.where(a[:, :, 3] >= 160, 255, 0)
    a[a[:, :, 3] == 0, :3] = 0
    frame = Image.fromarray(a)
    box = frame.getbbox()
    if box is None:
        raise ValueError("원화의 빈 프레임")
    return frame.crop(box)


def finish(frame: Image.Image) -> Image.Image:
    """공통 팔레트와 최종 해상도 1px 외곽선을 적용한다."""
    alpha = frame.getchannel("A")
    result = frame.convert("RGB").quantize(palette=PALETTE, dither=Image.Dither.NONE).convert("RGBA")
    result.putalpha(alpha)
    ring = np.array(alpha.filter(ImageFilter.MaxFilter(3))) > np.array(alpha)
    border = Image.new("RGBA", frame.size, (*NAVY, 255))
    border.putalpha(Image.fromarray(np.where(ring, 255, 0).astype(np.uint8)))
    border.alpha_composite(result)
    return border


def build(name: str, width: int, height: int, count: int, source: str | None = None,
          bottom: bool = False) -> None:
    """가로 원화 시트에 공통 배율을 적용하고 목표 크기의 시트로 저장한다."""
    with Image.open(WORK / f"{source or name}-source.png") as raw:
        audit = []
        if name in CREATURES:
            frames, audit = creature_frames(raw, name, count)
        else:
            frames = [extract(raw.crop((round(i * raw.width / count), 0,
                                       round((i + 1) * raw.width / count), raw.height)))
                      for i in range(count)]
    inset = 6 if name in CREATURES else 4
    scale = min((width - inset) / max(f.width for f in frames),
                (height - inset) / max(f.height for f in frames))
    sheet = Image.new("RGBA", (width * count, height))
    for i, frame in enumerate(frames):
        frame = frame.resize((max(1, round(frame.width * scale)),
                              max(1, round(frame.height * scale))), Image.Resampling.NEAREST)
        frame = extract(frame)
        canvas = Image.new("RGBA", (width, height))
        x = (width - frame.width) // 2
        if name in CREATURES:
            y = height - frame.height - 3
            audit[i].update({"scale": scale, "placed_box": [x, y, x + frame.width, y + frame.height]})
        else:
            y = height - frame.height - 2 if bottom or name.startswith("chest_") or name == "weapon_ducks" else (height - frame.height) // 2
        canvas.alpha_composite(frame, (x, y))
        canvas = finish(canvas)
        # 게임기는 실제 불투명 바닥이 마지막 줄에 닿는다.
        if bottom:
            box = canvas.getbbox()
            shifted = Image.new("RGBA", canvas.size)
            shifted.alpha_composite(canvas, (0, height - box[3]))
            canvas = shifted
        sheet.alpha_composite(canvas, (i * width, 0))
    OUTPUT.mkdir(parents=True, exist_ok=True)
    sheet.save(OUTPUT / f"{name}.png", optimize=True)
    if audit:
        (WORK / f"{name}-layout.json").write_text(
            json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def specs() -> dict[str, tuple[int, int, int]]:
    """납품할 모든 파일의 프레임 규격을 돌려준다."""
    result = dict(CREATURES)
    result.update({f"weapon_{name}": (32, 32, 1) for name in
                   ("seed", "sickle", "can", "popcorn", "bees", "scarecrow", "pumpkin")})
    result["weapon_ducks"] = (32, 32, 2)
    result.update({f"card_{name}": (32, 32, 1) for name in (
        "seed", "sickle", "can", "popcorn", "bees", "scarecrow", "rice", "feet",
        "magnet", "compost", "busy", "wide", "riceball", "ducks", "pumpkin",
        "pepper", "spark", "hat", "clover")})
    result.update({"chest_small": (32, 32, 2), "chest_big": (48, 48, 2),
                   "gem": (12, 12, 3), "riceball": (24, 24, 1), "magnet": (24, 24, 1),
                   "icon": (32, 32, 1), "cabinet": (64, 80, 1)})
    for map_id in ("paddy", "orchard", "greenhouse", "creek", "sunflower"):
        result[f"ground_{map_id}"] = (32, 32, 4)
        result[f"decor_{map_id}_1"] = (64, 64, 1)
        result[f"decor_{map_id}_2"] = (64, 64, 1)
    return result


def validate(names: dict | None = None) -> list[str]:
    """크기, 프레임 수, 이진 알파, 빈 프레임, 공통 팔레트와 합계를 검사한다."""
    names = specs() if names is None else names
    lines = []
    allowed = {tuple(bytes.fromhex(c)) for c in COLORS}
    total = 0
    for name, (width, height, count) in names.items():
        path = OUTPUT / f"{name}.png"
        with Image.open(path) as raw:
            assert raw.size == (width * count, height), (name, raw.size)
            im = raw.convert("RGBA")
        a = np.array(im)
        assert set(np.unique(a[:, :, 3])).issubset({0, 255}), (name, "이진 알파")
        for i in range(count):
            frame = im.crop((i * width, 0, (i + 1) * width, height))
            assert frame.getbbox(), (name, i, "빈 프레임")
            if name in CREATURES:
                alpha = np.array(frame)[:, :, 3]
                assert not (alpha[0].any() or alpha[-1].any() or alpha[:, 0].any()
                            or alpha[:, -1].any()), (name, i, "프레임 가장자리 1px 띠")
                body_box = bounds(components(alpha == 255)[0])
                assert body_box[0] >= 2 and body_box[1] >= 2 and body_box[2] <= width - 2 and body_box[3] <= height - 2, (name, i, "본체 가장자리 2px 여백", body_box)
        if count > 1:
            frames = [im.crop((i * width, 0, (i + 1) * width, height)).tobytes()
                      for i in range(count)]
            assert len(set(frames)) == count, (name, "같은 프레임 반복")
        if name in CREATURES:
            walk_count = 2 if name.startswith("boss_") else 4
            baselines = [im.crop((i * width, 0, (i + 1) * width, height)).getbbox()[3]
                         for i in range(walk_count)]
            assert len(set(baselines)) == 1, (name, "걷기 바닥 정렬")
        colors = {tuple(c) for c in np.unique(a[a[:, :, 3] == 255, :3], axis=0)}
        assert colors <= allowed, (name, "팔레트 외 색")
        if not name.startswith("ground_"):
            assert 0 in a[:, :, 3], (name, "투명 배경 없음")
            mask = a[:, :, 3] == 255
            padded = np.pad(mask, 1, constant_values=False)
            inside = np.ones_like(mask)
            for dy in range(3):
                for dx in range(3):
                    inside &= padded[dy:dy + mask.shape[0], dx:dx + mask.shape[1]]
            edge = mask & ~inside
            assert np.all(a[edge, :3] == NAVY), (name, "1px 외곽선")
        if name == "cabinet":
            assert im.getbbox()[3] == height, (name, "바닥 정렬")
        if name.startswith("chest_") or name == "weapon_ducks":
            baselines = [im.crop((i * width, 0, (i + 1) * width, height)).getbbox()[3]
                         for i in range(count)]
            assert len(set(baselines)) == 1, (name, "상자·오리 바닥 정렬")
        size = path.stat().st_size
        total += size
        border_check = " edge1px=empty body_inset2px=PASS" if name in CREATURES else ""
        lines.append(f"PASS {path.name} {width * count}x{height} frames={count} alpha=0/255{border_check} bytes={size}")
    all_total = sum(p.stat().st_size for p in OUTPUT.glob("*.png"))
    assert all_total <= 2 * 1024 * 1024, ("용량 초과", all_total)
    if len(names) == len(specs()):
        assert {p.stem for p in OUTPUT.glob("*.png")} == set(specs()), "예상 밖 파일"
    creature_frames = sum(dims[2] for name, dims in names.items() if name in CREATURES)
    if creature_frames:
        lines.append(f"PASS creature borders: {creature_frames} frames; opaque_edge_pixels=0; body_inset2px=PASS; walking_baseline=PASS")
    lines.append(f"PASS {len(names)} files; checked={total} bytes; directory={all_total} bytes / 2097152")
    WORK.mkdir(parents=True, exist_ok=True)
    (WORK / "validation.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return lines


def preview() -> None:
    """모든 파일을 실제 크기의 두 배로 늘려 확인용 모음을 만든다."""
    items = [name for name in specs() if not name.startswith("boss_")]
    regular_height = 190 * ((len(items) + 2) // 3)
    canvas = Image.new("RGB", (1100, regular_height + 3 * 212), "#4c5862")
    draw = ImageDraw.Draw(canvas)
    for i, name in enumerate(items):
        x, y = (i % 3) * 366 + 8, (i // 3) * 190 + 8
        draw.text((x, y), name, fill="white")
        with Image.open(OUTPUT / f"{name}.png") as im:
            thumb = im.resize((im.width * 2, im.height * 2), Image.Resampling.NEAREST)
            canvas.paste(thumb, (x, y + 20), thumb.convert("RGBA"))
    bosses = Image.new("RGB", (960, 3 * 212), "#4c5862")
    draw = ImageDraw.Draw(bosses)
    for i, name in enumerate(n for n in CREATURES if n.startswith("boss_")):
        draw.text((0, i * 212), name, fill="white")
        with Image.open(OUTPUT / f"{name}.png") as im:
            im = im.resize((960, 192), Image.Resampling.NEAREST)
            bosses.paste(im, (0, i * 212 + 20), im)
    canvas.paste(bosses, (0, regular_height))
    canvas.save(WORK / "preview.png")
    bosses.save(WORK / "preview-bosses.png")
    fields = Image.new("RGBA", (640, 3 * 256), (*NAVY, 255))
    draw = ImageDraw.Draw(fields)
    for i, map_id in enumerate(("paddy", "orchard", "greenhouse", "creek", "sunflower")):
        panel = Image.new("RGBA", (320, 232))
        with Image.open(OUTPUT / f"ground_{map_id}.png") as ground:
            for ty in range(8):
                for tx in range(10):
                    variant = (tx + ty * 3) % (2 if map_id == "creek" else 4)
                    if map_id == "creek" and ty == 3:
                        variant = 2 + tx % 2
                    panel.alpha_composite(ground.crop((variant * 32, 0, variant * 32 + 32, 32)),
                                          (tx * 32, ty * 32))
        for name, x, y in ((f"decor_{map_id}_1", 64, 32),
                           (f"decor_{map_id}_2", 208, 128),
                           ("enemy_hopper", 32, 160), ("enemy_boar", 208, 64)):
            if name == "decor_creek_2":
                y = 80
            with Image.open(OUTPUT / f"{name}.png") as im:
                im = im.convert("RGBA")
                if name.startswith("enemy_"):
                    im = im.crop((0, 0, 32, 32))
                panel.alpha_composite(im, (x, y))
        x, y = i % 2 * 320, i // 2 * 256
        draw.text((x, y), map_id, fill="white")
        fields.alpha_composite(panel, (x, y + 20))
    fields.resize((1280, 1536), Image.Resampling.NEAREST).save(WORK / "preview-fields.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-only", action="store_true")
    parser.add_argument("--all", action="store_true", help="전체 납품 파일 검사와 모음 생성")
    args = parser.parse_args()
    if not args.check_only:
        for name, dims in CREATURES.items():
            build(name, *dims)
    validate(None if args.all else CREATURES)
    if args.all:
        preview()
