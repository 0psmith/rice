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
# 네 번째 공격 자세 오른쪽의 가로로 긴 깃털·금빛 공격선은 직접 확인한 이펙트다.
EDGE_EFFECT_FRAMES = {("boss_crow_king", 3), ("boss_beetle", 3)}


def clean_creature_cell(cell: Image.Image, name: str, index: int) -> tuple[Image.Image, dict]:
    """원화 분할선에 걸린 작은 분리 조각만 걷고 본체와 의도한 이펙트는 남긴다."""
    a = np.array(cell.convert("RGBA"))
    visible = a[:, :, 3] >= 160
    unseen = visible.copy()
    components = []
    for y, x in zip(*np.where(visible)):
        if not unseen[y, x]:
            continue
        unseen[y, x] = False
        todo = [(int(y), int(x))]
        points = []
        while todo:
            cy, cx = todo.pop()
            points.append((cy, cx))
            for ny in range(max(0, cy - 1), min(cell.height, cy + 2)):
                for nx in range(max(0, cx - 1), min(cell.width, cx + 2)):
                    if unseen[ny, nx]:
                        unseen[ny, nx] = False
                        todo.append((ny, nx))
        components.append(np.array(points))
    if not components:
        raise ValueError((name, index, "원화의 빈 프레임"))
    main_size = max(len(points) for points in components)
    audit = {"frame": index + 1, "removed": [], "preserved_edge_effects": []}
    for points in components:
        y0, x0 = points.min(axis=0)
        y1, x1 = points.max(axis=0) + 1
        touches_edge = x0 == 0 or y0 == 0 or x1 == cell.width or y1 == cell.height
        small = len(points) < main_size * 0.12
        if not (touches_edge and small):
            continue
        effect = ((name, index) in EDGE_EFFECT_FRAMES and x1 == cell.width
                  and x1 - x0 > (y1 - y0) * 1.5)
        detail = {"pixels": len(points), "box": [int(x0), int(y0), int(x1), int(y1)]}
        if effect:
            audit["preserved_edge_effects"].append(detail)
        else:
            a[points[:, 0], points[:, 1]] = 0
            audit["removed"].append(detail)
    return Image.fromarray(a), audit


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
        frames = []
        audit = []
        for i in range(count):
            cell = raw.crop((round(i * raw.width / count), 0,
                             round((i + 1) * raw.width / count), raw.height))
            if name in CREATURES:
                cell, detail = clean_creature_cell(cell, name, i)
                audit.append(detail)
            frames.append(extract(cell))
        if audit:
            (WORK / f"{name}-cleanup.json").write_text(
                json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    scale = min((width - 4) / max(f.width for f in frames),
                (height - 4) / max(f.height for f in frames))
    sheet = Image.new("RGBA", (width * count, height))
    for i, frame in enumerate(frames):
        frame = frame.resize((max(1, round(frame.width * scale)),
                              max(1, round(frame.height * scale))), Image.Resampling.NEAREST)
        frame = extract(frame)
        canvas = Image.new("RGBA", (width, height))
        x = (width - frame.width) // 2
        y = height - frame.height - 2 if bottom or name.startswith("chest_") else (height - frame.height) // 2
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


def specs() -> dict[str, tuple[int, int, int]]:
    """납품할 모든 파일의 프레임 규격을 돌려준다."""
    result = dict(CREATURES)
    result.update({f"weapon_{name}": (32, 32, 1) for name in
                   ("seed", "sickle", "can", "popcorn", "bees", "scarecrow")})
    result.update({f"card_{name}": (32, 32, 1) for name in (
        "seed", "sickle", "can", "popcorn", "bees", "scarecrow", "rice", "feet",
        "magnet", "compost", "busy", "wide", "riceball")})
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
        if count > 1:
            frames = [im.crop((i * width, 0, (i + 1) * width, height)).tobytes()
                      for i in range(count)]
            assert len(set(frames)) == count, (name, "같은 프레임 반복")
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
        if name.startswith("chest_"):
            baselines = [im.crop((i * width, 0, (i + 1) * width, height)).getbbox()[3]
                         for i in range(count)]
            assert len(set(baselines)) == 1, (name, "상자 바닥 정렬")
        size = path.stat().st_size
        total += size
        border_check = " edge1px=empty" if name in CREATURES else ""
        lines.append(f"PASS {path.name} {width * count}x{height} frames={count} alpha=0/255{border_check} bytes={size}")
    all_total = sum(p.stat().st_size for p in OUTPUT.glob("*.png"))
    assert all_total <= 2 * 1024 * 1024, ("용량 초과", all_total)
    if len(names) == len(specs()):
        assert {p.stem for p in OUTPUT.glob("*.png")} == set(specs()), "예상 밖 파일"
    creature_frames = sum(dims[2] for name, dims in names.items() if name in CREATURES)
    if creature_frames:
        lines.append(f"PASS creature borders: {creature_frames} frames; opaque_edge_pixels=0")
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
