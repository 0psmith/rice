"""생성한 무기·카드·소품·장식·게임기 원화를 낮 팔레트로 정리한다."""

from __future__ import annotations

import argparse
import importlib.util
from pathlib import Path

from PIL import Image


def shared():
    """독립 실행에서도 같은 폴더의 그림 처리 함수를 읽는다."""
    spec = importlib.util.spec_from_file_location("day_field_creatures", Path(__file__).with_name("creatures.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()
    art = shared()
    names = {name: dims for name, dims in art.specs().items()
             if name not in art.CREATURES and not name.startswith("ground_")}
    if not args.check_only:
        for name, dims in names.items():
            source = "projectile_can" if name == "weapon_can" else None
            if name.startswith("card_"):
                suffix = name.removeprefix("card_")
                if suffix in {"seed", "sickle", "can", "popcorn", "bees", "scarecrow"}:
                    source = f"weapon_{suffix}"
                elif suffix == "riceball":
                    source = "riceball"
            art.build(name, *dims, source=source, bottom=name == "cabinet")
    art.validate(names)
    room = Image.open(art.ROOT / "resources/arcade/room.png").convert("RGBA")
    for gid, cx, floor in (("day_field", 80, 150), ("word_rain", 40, 204),
                           ("whack", 120, 204), ("night_farm", 200, 204)):
        cabinet = Image.open(art.ROOT / f"resources/arcade/{gid}/cabinet.png").convert("RGBA")
        room.alpha_composite(cabinet, (cx - cabinet.width // 2, floor - cabinet.height))
    room.resize((room.width * 2, room.height * 2), Image.Resampling.NEAREST).save(
        art.WORK / "cabinet-in-room.png")
