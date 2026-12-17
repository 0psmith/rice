"""밤의 농장 무기·소품 원화를 정리하고 납품 규격을 검사한다.

uv run --no-project --with pillow --with numpy python -I scripts/art/night_farm/props.py .ai/night-art/B
uv run --no-project --with pillow --with numpy python -I scripts/art/night_farm/props.py .ai/night-art/B --check
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[3]
DEST = ROOT / "resources/arcade/night_farm"
NAVY = (13, 10, 22, 255)
BG = (42, 42, 80, 255)
PROPS = {
    "barrel": (96, 96), "lantern": (64, 128),
    "riceball": (64, 64), "corn": (64, 64), "melon": (64, 64),
    "crate": (96, 96), "paddy1": (96, 96), "paddy2": (128, 128),
    "orchard1": (96, 96), "orchard2": (96, 96),
    "green1": (128, 128), "green2": (96, 96),
    "barn1": (128, 128), "barn2": (96, 96),
    "snow1": (128, 128), "snow2": (96, 96),
}
GUNS = ("shotgun", "corn", "melon")


def key_pixels(a):
    """마젠타 키와 그에 가까운 밝은 분홍 테두리를 찾는다."""
    rgb = a[..., :3].astype(np.int16)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    return (r > 205) & (b > 205) & (g < 65) & (np.abs(r - b) < 55)


def extract(im, weapon=False):
    """원화의 투명을 유지하며 반투명 경계·키 색·고립된 점을 걷어 낸다."""
    a = np.array(im.convert("RGBA"))
    mask = (a[..., 3] >= 128) & ~key_pixels(a)
    if weapon:
        r, g, b = a[..., 0], a[..., 1], a[..., 2]
        # 생성 원화의 투명 절단면에 붙은 순수 빨강·파랑 찌꺼기.
        mask &= ~((r > 225) & (g < 25) & (b < 25))
        mask &= ~((b > 230) & (r < 25) & (g < 25))
    mask = np.array(Image.fromarray(np.uint8(mask) * 255).filter(ImageFilter.MinFilter(3))) > 0
    a[..., 3] = np.uint8(mask) * 255
    a[~mask, :3] = 0
    return Image.fromarray(a)


def outline(im):
    """최종 해상도에서 남색 외곽선 1픽셀을 더한다."""
    alpha = np.array(im.getchannel("A"))
    expanded = np.array(im.getchannel("A").filter(ImageFilter.MaxFilter(3)))
    ring = expanded > alpha
    a = np.array(im)
    a[ring] = NAVY
    a[a[..., 3] == 0, :3] = 0
    return Image.fromarray(a)


def prop(source, size):
    im = extract(Image.open(source))
    box = im.getbbox()
    if box is None:
        raise ValueError(f"빈 원화: {source}")
    im = im.crop(box)
    w, h = size
    scale = min((w - 8) / im.width, (h - 8) / im.height)
    im = im.resize((max(1, round(im.width * scale)), max(1, round(im.height * scale))), Image.Resampling.NEAREST)
    out = Image.new("RGBA", size)
    # 외곽선까지 포함한 마지막 줄이 h-3이 되게 한다.
    out.alpha_composite(im, ((w - im.width) // 2, h - 3 - im.height))
    return outline(out)


def fixed_mask(name):
    """움직이지 않는 실제 몸통·오른손·소매 영역. 빈 배경도 같이 고정한다."""
    mask = np.zeros((220, 320), dtype=bool)
    if name == "corn":
        # 회전하는 알갱이와 총구만 열고 껍질·양손·몸통을 고정한다.
        mask[:] = True
        mask[10:75, 140:183] = False
    elif name == "shotgun":
        # 펌프를 잡은 왼손과 연결된 왼소매는 움직일 수 있다.
        mask[208:, 140:] = True
        mask[120:, 194:] = True
        mask[143:, 141:193] = True
    else:
        # 장전하는 왼팔을 사각형 하단 복사로 잘라 버리지 않는다.
        mask[200:, 113:] = True
        mask[117:, 193:] = True
        mask[118:, 130:193] = True
    return mask


def guns(source, name):
    im = Image.open(source).convert("RGBA")
    frames = []
    for i in range(4):
        col, row = i % 2, i // 2
        box = (round(col * im.width / 2), round(row * im.height / 2),
               round((col + 1) * im.width / 2), round((row + 1) * im.height / 2))
        f = extract(im.crop(box), weapon=True)
        f = f.resize((320, 210), Image.Resampling.NEAREST)
        canvas = Image.new("RGBA", (320, 220))
        canvas.alpha_composite(f, (0, 10))
        frames.append(outline(canvas))
    # 첫 총구를 가운데에 놓고 나머지는 움직이지 않는 오른손으로 정렬한다.
    # 장전 중인 왼손이 총구 위에 걸쳐도 그 손을 총구로 오인하지 않는다.
    aligned = []
    for i, f in enumerate(frames):
        a = np.array(f)
        if i == 0:
            _, xx = np.where(a[10:23, :, 3] > 0)
            shift = 160 - round((int(xx.min()) + int(xx.max())) / 2)
        else:
            reference = np.array(aligned[0])[145:210, 145:280].astype(np.int16)
            scores = []
            for dx in range(-24, 25):
                test = Image.new("RGBA", f.size)
                test.alpha_composite(f, (dx, 0))
                candidate = np.array(test)[145:210, 145:280].astype(np.int16)
                scores.append((float(np.abs(candidate - reference).mean()), dx))
            shift = min(scores)[1]
        if shift:
            canvas = Image.new("RGBA", f.size)
            canvas.alpha_composite(f, (shift, 0))
            f = canvas
        aligned.append(f)
    return aligned


def shared_palette(images, colors=95):
    """B 전체에서 같은 95색과 별도 남색 외곽선 한 색을 쓴다."""
    pixels = np.concatenate([np.array(f)[np.array(f)[..., 3] > 0, :3] for f in images])
    palette = Image.fromarray(pixels.reshape(1, -1, 3)).quantize(colors=colors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    result = []
    for f in images:
        original = np.array(f)
        q = np.array(f.convert("RGB").quantize(palette=palette, dither=Image.Dither.NONE).convert("RGBA"))
        q[..., 3] = original[..., 3]
        q[np.all(original == NAVY, axis=2)] = NAVY
        q[q[..., 3] == 0, :3] = 0
        result.append(Image.fromarray(q))
    return result


def build(source):
    items = []
    for name, size in PROPS.items():
        items.append((f"props/{name}.png", [prop(source / f"{name}-source.png", size)]))
    for name in GUNS:
        filename = "shotgun-source.png" if name == "shotgun" else f"{name}-gun-source.png"
        items.append((f"guns/{name}.png", guns(source / filename, name)))
    items.append(("cabinet.png", [prop(source / "cabinet-source.png", (64, 80))]))
    with Image.open(ROOT / "resources/arcade/whack/icon.png") as existing:
        icon_size = existing.size
    items.append(("icon.png", [prop(source / "icon-source.png", icon_size)]))
    reduced = iter(shared_palette([im for _, frames in items for im in frames]))
    for filename, frames in items:
        frames = [next(reduced) for _ in frames]
        if filename.startswith("guns/"):
            mask = fixed_mask(Path(filename).stem)
            base = np.array(frames[0])
            for i in range(1, 4):
                a = np.array(frames[i])
                a[mask] = base[mask]
                frames[i] = Image.fromarray(a)
        sheet = Image.new("RGBA", (sum(f.width for f in frames), frames[0].height))
        for i, frame in enumerate(frames):
            sheet.alpha_composite(frame, (i * frame.width, 0))
            frame.resize((frame.width * 4, frame.height * 4), Image.Resampling.NEAREST).save(source / f"{Path(filename).parent.name}-{Path(filename).stem}-{i + 1}-4x.png")
        target = DEST / filename
        target.parent.mkdir(parents=True, exist_ok=True)
        sheet.save(target, optimize=True)


def preview(source):
    canvas = Image.new("RGBA", (2624, 2240), BG)
    draw = ImageDraw.Draw(canvas)
    for i, name in enumerate(GUNS):
        draw.text((24, i * 480 + 12), f"{name}: aim / fire / reload 1 / reload 2", fill="white")
        im = Image.open(DEST / f"guns/{name}.png").convert("RGBA")
        canvas.alpha_composite(im.resize((2560, 440), Image.Resampling.NEAREST), (24, i * 480 + 36))
    for i, (name, (w, h)) in enumerate(PROPS.items()):
        x, y = 24 + (i % 8) * 300, 1460 + (i // 8) * 300
        draw.text((x, y), name, fill="white")
        im = Image.open(DEST / f"props/{name}.png").convert("RGBA")
        canvas.alpha_composite(im.resize((w * 2, h * 2), Image.Resampling.NEAREST), (x + (256 - w * 2) // 2, y + 24 + 256 - h * 2))
    room = Image.open(ROOT / "resources/arcade/room.png").convert("RGBA")
    cabinet = Image.open(DEST / "cabinet.png").convert("RGBA")
    # 앞줄 오른쪽 원본 좌표: 중심 x=200, 마지막 불투명 줄 y=204.
    box = cabinet.getbbox()
    room.alpha_composite(cabinet, (200 - (box[0] + box[2]) // 2, 205 - box[3]))
    room.save(source / "cabinet-in-room.png")
    # 방 배치도와 소품 줄이 겹치지 않도록 하단 별도 판에 둔다.
    bottom = Image.new("RGBA", (2624, 520), BG)
    ImageDraw.Draw(bottom).text((24, 8), "CABINET IN ROOM: center x=200 / floor y=204", fill="white")
    bottom.alpha_composite(room.resize((room.width * 2, room.height * 2), Image.Resampling.NEAREST), (24, 36))
    icon = Image.open(DEST / "icon.png").convert("RGBA")
    bottom.alpha_composite(icon.resize((icon.width * 2, icon.height * 2), Image.Resampling.NEAREST), (560, 60))
    combined = Image.new("RGBA", (canvas.width, 2580), BG)
    combined.alpha_composite(canvas.crop((0, 0, canvas.width, 2060)))
    combined.alpha_composite(bottom, (0, 2060))
    combined.save(source.parent / "preview-B.png")


def validate(source):
    sizes = {f"props/{k}.png": v for k, v in PROPS.items()}
    sizes.update({f"guns/{name}.png": (1280, 220) for name in GUNS})
    sizes["cabinet.png"] = (64, 80)
    sizes["icon.png"] = Image.open(ROOT / "resources/arcade/whack/icon.png").size
    lines = []
    all_colors = set()
    total = 0
    for filename, size in sizes.items():
        path = DEST / filename
        im = Image.open(path).convert("RGBA")
        a = np.array(im)
        assert im.size == size, (filename, im.size, size)
        assert set(np.unique(a[..., 3])) <= {0, 255}, (filename, "반투명")
        assert im.getbbox(), (filename, "빈 그림")
        key_count = int((key_pixels(a) & (a[..., 3] > 0)).sum())
        assert key_count == 0, (filename, "키 색", key_count)
        colors = np.unique(a[a[..., 3] > 0, :3], axis=0)
        assert len(colors) <= 96, (filename, len(colors))
        all_colors.update(map(tuple, colors.tolist()))
        if filename.startswith("guns/"):
            name = Path(filename).stem
            frames = [a[:, i * 320:(i + 1) * 320] for i in range(4)]
            mask = fixed_mask(name)
            assert len({frame.tobytes() for frame in frames}) == 4, (filename, "중복 프레임")
            for frame in frames:
                assert frame[..., 3].any(), (filename, "빈 프레임")
                assert frame[-1, :, 3].any(), (filename, "바닥 잘림 없음")
                assert np.array_equal(frame[mask], frames[0][mask]), (filename, "고정부 흔들림")
            fixed_opaque = int((mask & (frames[0][..., 3] > 0)).sum())
            line = f"PASS {filename}: {size[0]}x{size[1]}, frames=4, unique_frames=4, alpha=0/255, colors={len(colors)}, key=0, fixed_pixels={int(mask.sum())}, fixed_opaque={fixed_opaque}, fixed_diff=0, bottom=219"
        else:
            box = im.getbbox()
            assert box[3] - 1 == size[1] - 3, (filename, "바닥 줄", box)
            assert abs((box[0] + box[2] - 1) / 2 - (size[0] - 1) / 2) <= 1, (filename, "가로 가운데", box)
            line = f"PASS {filename}: {size[0]}x{size[1]}, alpha=0/255, colors={len(colors)}, key=0, bottom={box[3]-1}, bbox={box}"
        total += path.stat().st_size
        lines.append(line)
    assert len(all_colors) <= 96, len(all_colors)
    lines.append(f"PASS B total: {len(sizes)} PNG, shared_colors={len(all_colors)}, bytes={total}")
    print("\n".join(lines))
    (source / "validation.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="원화 폴더")
    parser.add_argument("--check", action="store_true", help="기존 납품 파일만 검사")
    args = parser.parse_args()
    source = args.source.resolve()
    if not args.check:
        build(source)
        preview(source)
    validate(source)


if __name__ == "__main__":
    main()
