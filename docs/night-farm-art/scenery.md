# 밤의 농장 지키기 — 벽·바닥·하늘·이펙트 그림

생성 그림이 아니라 `scripts/art/night_farm/scenery.py`가 무늬를 계산해 굽습니다(numpy + Pillow). 이어 붙는 무늬(벽·바닥·하늘의 좌우)와 애니메이션 이펙트는 장마다 정확히 이어져야 해서 이미지 생성으로는 맞추기 어렵습니다.

```powershell
uv run --no-project --with pillow --with numpy python -I scripts/art/night_farm/scenery.py --preview .ai/scenery.png
```

| 그림 | 크기 | 쓰임 |
|---|---|---|
| `walls/<맵>{1,2}.png` | 128×128 | 벽 두 가지 (좌우로 이어짐) |
| `floors/<맵>.png` | 256×256 | 맵 네 칸짜리 바닥 (사방으로 이어짐) |
| `skies/<맵>.png` | 2284×260 | 한 바퀴 하늘. 너비는 480px 화면의 시야(`render.py`의 `PLANE` 0.66)에 맞춘 값이라 시야를 바꾸면 같이 바꿉니다 |
| `fx/boom`, `fx/melon` | 128px 12장 | 폭발통·수박 폭발 |
| `fx/poof`, `fx/dust` | 64px 8장 | 쓰러질 때 연기, 먼지 |
| `fx/muzzle` | 128px 4장 | 총구 화염 |
| `fx/flame` | 40×52 6장 | 불 |

난수 씨앗을 고정해 두어 다시 돌리면 같은 그림이 나옵니다. 적·보스는 `creatures.md`, 무기·소품·게임기는 `props.md`, 강화 아이콘은 `upgrades.md`입니다.
