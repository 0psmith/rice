# 강화 아이콘 제작 기록

- 결과: `resources/arcade/night_farm/upgrades.png`
- 규격: RGBA, 576×48, 48×48 12칸, 공통 79색, 29,095바이트.
- 순서: pellets, pump, pierce, bigmelon, burn, wisp, pouch, swift, bash, hearty, groove, tough.
- 도구: 내장 이미지 생성 도구. 코드로 대상을 그리지 않았으며, 스크립트는 추출·축소·색상 감소·외곽선 정리에만 사용했다.
- 생성 횟수: 전체를 4열×3행 한 장으로 1회 생성했다. 열두 대상 각각 1회, 재생성 0회.
- 참조 이미지: `props/riceball.png`, `props/melon.png`, `guns/shotgun.png`, `.ai/fps-spike/codex/work/gun-source.png`. 기존 소품의 재질·명암·채도와 총의 목재·금속 하이라이트를 참조했다.
- 큰 원화: `.ai/night-art/C/upgrades-source.png` (커밋 제외).

## 후처리와 확인

`scripts/art/night_farm/upgrades.py`는 견본 `process.py`의 이진 알파·최근접 축소·공통 팔레트·바깥 1px 남색 외곽선 방식을 따른다. 원화의 4×3 격자를 나누고, 각 칸의 최대 연결 성분 면적 1%보다 작은 잡점과 이웃 조각을 제거한다. 분리된 볍씨·속도선·음표·김은 그 기준보다 커서 유지된다. 투명도를 128 기준으로 이진화한 뒤 보이는 부분을 최대 40×40으로 축소하고, 실제 축소 윤곽으로 다시 가운데를 맞춘다. 공통 팔레트 79색으로 줄이고 `#0d0a16` 외곽선을 한 겹 더한다. 투명 픽셀 RGB는 0으로 정리한다.

```powershell
uv run --no-project --with pillow --with numpy python -I scripts/art/night_farm/upgrades.py
uv run --no-project --with pillow --with numpy python -I scripts/art/night_farm/upgrades.py --check
```

`--check`는 원화 없이 최종 PNG만 읽고 크기, 알파 0/255, 12칸의 비어 있지 않음, 사방 여백 3px 이상, 중앙 정렬 오차 1px 이하, 선명한 마젠타 잔여 0, 64~96색, 외곽선 색을 검사한다. 제작 원화는 실제 투명이므로 키 색 배경을 사용하지 않았다.

- 실제 카드 크기 확인: `.ai/night-art/preview-C.png`, 배경 `#2a2a50`, 최근접 2배, 순서는 4×3.
- 도트 확인: `.ai/night-art/C/preview-4x.png`, 같은 배경의 최근접 4배.
- 두 모음 그림을 직접 열어 열두 대상의 식별성을 확인했다. 작은 이웃 조각이 보였던 첫 후처리 결과는 연결 성분 정리 후 다시 확인했다.
- 한계: 48px에서 장구의 허리와 끈은 단순해져 작은 북에 가까워 보인다. 볍씨의 품종이나 꿰뚫는 알의 정확한 개수보다는 부채꼴·과녁 두 장이라는 상징이 먼저 보이며, 음표·김·속도선은 1배보다 실제 표시 배율 2배에서 선명하다.

## 최종 생성 프롬프트

아래 프롬프트에 위 참조 이미지 4장을 넣고 `transparent_background=true`로 생성했다.

```text
Create one production sprite atlas for a Korean moonlit farm FPS: EXACTLY twelve distinct isolated upgrade item icons, arranged in a precise 4 columns by 3 rows equal-cell grid, ordered left to right then top to bottom. Transparent background, no panels, no cell borders, no lettering or numbers. Input images are STYLE REFERENCES only: match their rich 1990s FPS pixel-art color, navy shadow and outline, cold upper-left moonlight, saturated warm material colors and hand-pixelled highlights. NOT photorealistic, not vector, no antialiasing, no soft glows. Each object is CENTERED in its own square cell with generous transparent margins. Each icon must read after downscaling to 40x40 pixels, simple bold silhouette, large main feature, very limited secondary details, chunky pixel clusters. The objects in exact order: ROW 1: (1) seven golden rice grains spreading in a broad fan like shotgun pellets, (2) a detached ribbed amber wooden shotgun pump grip oriented diagonally with three cyan speed streaks, (3) one bright yellow corn kernel visibly piercing TWO small round wooden target boards aligned diagonally, (4) one LARGE whole green watermelon wearing a very clear golden three-point crown. ROW 2: (5) a SINGLE large golden rice grain engulfed in orange-red fire, (6) a blue smiling will-o-the-wisp flame with one small pale-blue lightning bolt, (7) a bulging woven straw ammunition pouch with tightly tied neck, (8) a single olive green rubber farming boot with ONE large white feathered wing. ROW 3: (9) a horned farmer straw hat charging diagonally with a small yellow impact star, (10) a dark ceramic bowl with a LARGE mound of white rice, two steam curls and one large RED heart, (11) a traditional Korean janggu hourglass drum, red-brown wood and cream drumheads with two small golden musical notes, (12) a strong clenched tan fist pointing upward, with a bright green two-leaf sprout growing from its knuckles. All twelve should be distinct instantly at tiny size. Consistent visual scale, thick clear silhouette edges in very dark navy #0d0a16; final game will apply a 1px outline at 48px. No blood, no gore, no watermark, no brand or existing game imitation. Render the grid squarely, evenly spaced, each cell contains exactly its one complete icon with no touching neighboring cells.
```
