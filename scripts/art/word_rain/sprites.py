"""단어 소나기 생성 원화 5종을 정리하고 납품 PNG의 규격을 검사한다."""

from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw


def shared():
    """격리 실행에서도 같은 폴더의 공통 팔레트를 읽는다."""
    spec = importlib.util.spec_from_file_location("word_rain_palette", Path(__file__).with_name("palette.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ART = shared()
ROOT = ART.ROOT
WORK = ART.WORK / "sprites"
OUTPUT = ART.OUTPUT
SPECS = {
    "cabinet": (64, 80, 1),
    "icon": (32, 32, 1),
    "scene": (480, 370, 1),
    "seedling": (32, 32, 4),
    "frog": (48, 48, 5),
}


def components(mask: np.ndarray) -> list[np.ndarray]:
    """8방향 연결 성분을 큰 순서로 나눠 원화의 본체를 찾는다."""
    unseen = mask.copy()
    result = []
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
        result.append(np.array(points))
    return sorted(result, key=len, reverse=True)


def bounds(points: np.ndarray) -> tuple[int, int, int, int]:
    """좌표들을 감싸는 반열린 사각형을 돌려준다."""
    y0, x0 = points.min(axis=0)
    y1, x1 = points.max(axis=0) + 1
    return int(x0), int(y0), int(x1), int(y1)


def extract(raw: Image.Image) -> Image.Image:
    """실제 알파를 이진화하고 투명 여백만 걷는다."""
    arr = np.array(raw.convert("RGBA"))
    arr[..., 3] = np.where(arr[..., 3] >= 128, 255, 0)
    arr[arr[..., 3] == 0, :3] = 0
    im = Image.fromarray(arr)
    box = im.getbbox()
    if box is None:
        raise ValueError("빈 원화 프레임")
    return im.crop(box)


def split_frames(raw: Image.Image, count: int) -> tuple[list[Image.Image], list[dict]]:
    """본체로 나눈 뒤 떨어진 물방울·떨림 선도 가까운 본체에 배정한다."""
    arr = np.array(raw.convert("RGBA"))
    mask = arr[..., 3] >= 128
    parts = components(mask)
    if len(parts) < count:
        raise ValueError(f"원화 본체 부족: {len(parts)} < {count}")
    bodies = sorted(parts[:count], key=lambda p: bounds(p)[0])
    if parts[count:] and len(parts[count]) >= min(map(len, bodies)) * 0.25:
        raise ValueError("원화 본체와 이펙트 구분 불확실")
    boxes = [bounds(p) for p in bodies]
    for box in boxes:
        if not (0 < box[0] < box[2] < raw.width and 0 < box[1] < box[3] < raw.height):
            raise ValueError(f"원화 본체 잘림: {box}")
    groups = [[body] for body in bodies]
    for part in parts[count:]:
        x0, y0, x1, y1 = bounds(part)
        distances = [max(bx0 - x1, x0 - bx1, 0) ** 2 + max(by0 - y1, y0 - by1, 0) ** 2
                     for bx0, by0, bx1, by1 in boxes]
        groups[min(range(count), key=lambda i: distances[i])].append(part)
    assert sum(len(p) for group in groups for p in group) == int(mask.sum()), "원화 픽셀 누락"
    frames, audit = [], []
    for index, group in enumerate(groups):
        points = np.concatenate(group)
        x0, y0, x1, y1 = bounds(points)
        frame = np.zeros((y1 - y0, x1 - x0, 4), dtype=np.uint8)
        frame[points[:, 0] - y0, points[:, 1] - x0] = arr[points[:, 0], points[:, 1]]
        frames.append(extract(Image.fromarray(frame)))
        audit.append({"frame": index, "source_box": [x0, y0, x1, y1],
                      "source_pixels": len(points), "effects": len(group) - 1})
    return frames, audit


def build_sprite(name: str) -> None:
    """공통 배율로 최근접 축소하고 1px 외곽선·공통 바닥선을 적용한다."""
    width, height, count = SPECS[name]
    with Image.open(WORK / f"{name}-source.png") as raw:
        frames, audit = split_frames(raw, count)
    scale = min((width - 4) / max(f.width for f in frames),
                (height - 4) / max(f.height for f in frames))
    sheet = Image.new("RGBA", (width * count, height))
    for index, source in enumerate(frames):
        frame = extract(source.resize((max(1, round(source.width * scale)),
                                       max(1, round(source.height * scale))), Image.Resampling.NEAREST))
        canvas = Image.new("RGBA", (width, height))
        x = (width - frame.width) // 2
        y = height - 2 - frame.height
        canvas.alpha_composite(frame, (x, y))
        canvas = ART.outline(ART.quantize(canvas))
        # 마지막 불투명 줄을 높이-2로 둬 게임기 바닥과 프레임의 빈 1px 띠를 함께 지킨다.
        box = canvas.getbbox()
        assert box[3] == height - 1
        sheet.alpha_composite(canvas, (index * width, 0))
        audit[index].update({"scale": scale, "placed_box": list(box), "baseline": box[3] - 1})
    sheet.save(OUTPUT / f"{name}.png", optimize=True)
    (WORK / f"{name}-layout.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def build_scene() -> None:
    """생성된 산 능선과 땅의 알파를 보존하고 저대비 배경으로 색을 줄인다."""
    with Image.open(WORK / "scene-source.png") as source:
        raw = source.convert("RGBA").resize((480, 370), Image.Resampling.NEAREST)
    result = ART.quantize(raw)
    # 전경의 모와 구별되도록 배경의 풀빛만 같은 명암 단계의 차분한 청록으로 옮긴다.
    arr = np.array(result)
    before = arr.copy()
    for green, teal in zip(("1f3a26", "2b5131", "3b6b3a", "4f8744", "67a24f"),
                           ("1f3a40", "2a4f55", "37676b", "4a8282", "63a09b")):
        mask = np.all(before[..., :3] == ART.hexrgb(green), axis=2) & (before[..., 3] == 255)
        arr[mask, :3] = ART.hexrgb(teal)
    result = Image.fromarray(arr)
    result.save(OUTPUT / "scene.png", optimize=True)
    skyline = [int(np.flatnonzero(arr[:, x, 3])[0]) for x in range(480)]
    (WORK / "scene-layout.json").write_text(json.dumps({
        "source_size": list(source.size), "target_size": [480, 370],
        "skyline_min": min(skyline), "skyline_max": max(skyline),
        "lower_opaque": bool(np.all(arr[200:, :, 3] == 255)),
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def edge_pixels(mask: np.ndarray) -> np.ndarray:
    """상하좌우 중 투명 칸과 닿는 불투명 테두리 픽셀을 찾는다."""
    padded = np.pad(mask, 1, constant_values=False)
    inside = (padded[:-2, 1:-1] & padded[2:, 1:-1]
              & padded[1:-1, :-2] & padded[1:-1, 2:])
    return mask & ~inside


def validate() -> list[str]:
    """파일별로 크기·팔레트·알파·여백·중복·바닥선·풍경 하늘을 검사한다."""
    lines, failed, total = [], False, 0
    for name, (width, height, count) in SPECS.items():
        path = OUTPUT / f"{name}.png"
        errors, details = [], []
        if not path.exists():
            lines.append(f"FAIL {path.name} missing")
            failed = True
            continue
        with Image.open(path) as raw:
            im = raw.convert("RGBA")
        if im.size != (width * count, height):
            errors.append(f"크기 {im.size}, 예상 {(width * count, height)}")
        errors.extend(ART.problems(im))
        arr = np.array(im)
        colors = len({tuple(p) for p in arr[arr[..., 3] > 0][:, :3].tolist()})
        if im.size == (width * count, height):
            if name == "scene":
                mask = arr[..., 3] == 255
                if not mask.any(axis=0).all():
                    errors.append("빈 세로줄")
                else:
                    skyline = mask.argmax(axis=0)
                    if not np.all((100 <= skyline) & (skyline <= 170)):
                        errors.append("산 능선 y=100~170 밖")
                    if not np.all(mask == (np.arange(height)[:, None] >= skyline)):
                        errors.append("하늘 알파 또는 땅 투명 구멍")
                    details.append(f"skyline={int(skyline.min())}..{int(skyline.max())}")
                if not mask[200:].all():
                    errors.append("y=200 아래 투명 칸")
                details.append("lower_opaque=PASS" if mask[200:].all() else "lower_opaque=FAIL")
            else:
                baselines, frame_bytes = [], []
                for index in range(count):
                    frame = im.crop((index * width, 0, (index + 1) * width, height))
                    a = np.array(frame)
                    mask = a[..., 3] == 255
                    box = frame.getbbox()
                    if not box:
                        errors.append(f"프레임 {index} 빈 그림")
                        continue
                    baselines.append(box[3] - 1)
                    if mask[0].any() or mask[-1].any() or mask[:, 0].any() or mask[:, -1].any():
                        errors.append(f"프레임 {index} 가장자리 1px 침범")
                    if not np.all(a[edge_pixels(mask), :3] == ART.OUTLINE):
                        errors.append(f"프레임 {index} 1px 외곽선 색")
                    frame_bytes.append(frame.tobytes())
                if len(set(frame_bytes)) != count:
                    errors.append("프레임 중복 또는 누락")
                if len(set(baselines)) != 1 or baselines[0] != height - 2:
                    errors.append(f"바닥선 불일치 {baselines}")
                if name in {"cabinet", "icon"}:
                    box = im.getbbox()
                    if box and abs((box[0] + box[2]) / 2 - width / 2) > 1:
                        errors.append("가로 중앙 정렬")
                details.extend(["edge1px=empty", "outline=PASS", "unique=PASS", f"baseline={baselines}"])
        size = path.stat().st_size
        total += size
        status = "FAIL" if errors else "PASS"
        line = f"{status} {path.name} {im.width}x{im.height} frames={count} colors={colors} alpha=0/255 bytes={size}"
        if errors:
            line += " errors=" + "; ".join(errors)
            failed = True
        else:
            line += " " + " ".join(details)
        lines.append(line.rstrip())
    lines.append(f"{'FAIL' if failed else 'PASS'} {len(SPECS)} files; total={total} bytes")
    WORK.mkdir(parents=True, exist_ok=True)
    (WORK / "validation.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    if failed:
        raise SystemExit(1)
    return lines


def preview() -> None:
    """모든 파일의 2배 최근접 모음과 슬롯 2 게임기 배치를 만든다."""
    canvas = Image.new("RGBA", (1000, 1240), "#343a50")
    draw = ImageDraw.Draw(canvas)
    for name, x, y in (("cabinet", 16, 20), ("icon", 200, 20),
                       ("seedling", 16, 225), ("frog", 16, 345), ("scene", 16, 460)):
        draw.text((x, y), name, fill="white")
        with Image.open(OUTPUT / f"{name}.png") as raw:
            im = raw.convert("RGBA").resize((raw.width * 2, raw.height * 2), Image.Resampling.NEAREST)
        if name == "scene":
            # 투명한 하늘은 확인용 회청색으로만 합성한다. 납품 PNG에는 넣지 않는다.
            sky = Image.new("RGBA", im.size, "#607392")
            sky.alpha_composite(im)
            im = sky
        canvas.alpha_composite(im, (x, y + 20))
    canvas.save(WORK / "preview.png")
    with Image.open(ROOT / "resources/arcade/room.png") as raw:
        room = raw.convert("RGBA")
    with Image.open(OUTPUT / "cabinet.png") as raw:
        cabinet = raw.convert("RGBA")
    x0, _, x1, y1 = cabinet.getbbox()
    x = round(40 - (x0 + x1 - 1) / 2)
    y = 204 - (y1 - 1)
    room.alpha_composite(cabinet, (x, y))
    room.resize((room.width * 2, room.height * 2), Image.Resampling.NEAREST).save(WORK / "cabinet-in-room.png")


def main() -> None:
    """일반 실행은 재생성 뒤 검사하고 --check는 최종 PNG만 검사한다."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="원화를 읽거나 최종 PNG를 고치지 않고 검사만")
    args = parser.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    if not args.check:
        OUTPUT.mkdir(parents=True, exist_ok=True)
        for name in SPECS:
            if name == "scene":
                build_scene()
            else:
                build_sprite(name)
    validate()
    if not args.check:
        preview()


if __name__ == "__main__":
    main()
