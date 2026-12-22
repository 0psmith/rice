# 단어 소나기 — 게임기·아이콘·풍경·모·개구리 제작 기록

내장 `image_gen`으로 원화 5종을 만들고 Pillow·NumPy로 후처리했다. 각 종류 1회씩 총 5회 생성 요청했으며 모두 첫 원화를 채택했다. 거부 0회, 재생성 0회, 쓰지 않은 원화 0장이다. 별도 API나 API 키를 쓰지 않았다. 이슈 #302의 `feat/word-rain-art` 작업이며 이 작업자는 커밋·push를 하지 않았다.

저장소 안의 원화는 `.ai/wr-art/sprites/{cabinet,icon,scene,seedling,frog}-source.png`에만 둔다. 최종 PNG는 `resources/arcade/word_rain/`에 저장한다. 원화와 검사·확인용 그림은 커밋하지 않는다.

## 재현

```powershell
uv run --no-project --with pillow --with numpy python -I scripts/art/word_rain/sprites.py
uv run --no-project --with pillow --with numpy python -I scripts/art/word_rain/sprites.py --check
```

일반 실행은 같은 원화에서 5개 최종 PNG와 2배 최근접 모음·방 합성을 다시 만든 뒤 검사한다. `--check`는 원화 없이 최종 PNG만 검사하고 `.ai/wr-art/sprites/validation.txt`를 남기며 최종 PNG나 확인용 그림을 바꾸지 않는다. 새 환경에서는 아래 프롬프트로 내장 도구를 호출해 원화를 지정된 이름으로 복사해야 한다. 생성은 비결정적이므로 같은 최종 PNG를 얻으려면 채택한 원화를 보관해야 한다. `palette.py`는 `importlib.util.spec_from_file_location`으로 읽고 고치지 않았다.

## 후처리

- 게임기·아이콘·모·개구리는 실제 알파 128 이상인 픽셀을 8방향 연결 성분으로 나눈다. 가장 큰 본체를 프레임 수만큼 왼쪽부터 정렬하고 나머지 모든 성분을 사각형 거리가 가장 가까운 본체에 배정한다. 물 튐·땀방울·떨림 선을 균등 분할로 자르거나 임의로 버리지 않는다. 본체가 원화 가장자리에 닿거나 이펙트와 본체 구분이 불확실하면 실패한다. 알파 기준을 통과한 원화 픽셀이 정확히 한 프레임에 배정되는지도 검사한다.
- 프레임 전체의 최대 폭·높이로 종류별 공통 배율 하나를 정한다. `프레임 크기 - 4px` 안으로 최근접 축소하고, 투명 여백을 걷어 가로 가운데·공통 바닥선에 둔다. `palette.quantize()`로 디더링 없이 색과 알파를 정리한 뒤 `palette.outline()`으로 최종 해상도 1px 상하좌우 남색 외곽선을 추가한다. 프레임 전체 가장자리 1px은 비운다.
- 게임기의 마지막 불투명 줄은 y=78이다. 요청의 바닥 y=79 근처를 지키면서 공통 1px 빈 가장자리도 유지했다. 아이콘·모는 y=30, 개구리는 y=46이고 시트의 모든 자세가 같은 바닥선이다. 모 0·1은 흔들림, 2는 휘청, 3은 쓰러짐이다. 개구리 0·1은 멈춤·깜빡임, 2는 기쁨, 3은 놀람, 4는 추위다.
- 풍경은 원화 전체를 480×370으로 최근접 축소하고 `palette.quantize()`로 정리한다. 산 능선과 실제 알파를 보존하며 하늘을 새로 그리거나 땅의 구멍을 채우지 않는다. 배경의 다섯 녹색 명암만 같은 공통 팔레트의 청록 명암으로 대응시켜 전경의 모와 구분했다. `1f3a26→1f3a40`, `2b5131→2a4f55`, `3b6b3a→37676b`, `4f8744→4a8282`, `67a24f→63a09b`이다. 풍경에는 외곽선을 추가하지 않는다.
- 모든 최종 픽셀은 공통 팔레트와 외곽선 색만 쓰고 알파는 0/255다. 공간 필터·흐림·디더링은 쓰지 않는다. `.ai/wr-art/sprites/<이름>-layout.json`에 원화 영역·공통 배율·최종 자리·바닥선을 남기고 풍경은 능선 범위와 아래 불투명 여부를 남긴다.

## 검사와 직접 확인

아래는 최종 `--check` 출력 전문이다. 합계 36,336바이트다.

```text
PASS cabinet.png 64x80 frames=1 colors=40 alpha=0/255 bytes=3102 edge1px=empty outline=PASS unique=PASS baseline=[78]
PASS icon.png 32x32 frames=1 colors=14 alpha=0/255 bytes=809 edge1px=empty outline=PASS unique=PASS baseline=[30]
PASS scene.png 480x370 frames=1 colors=24 alpha=0/255 bytes=26004 skyline=134..162 lower_opaque=PASS
PASS seedling.png 128x32 frames=4 colors=15 alpha=0/255 bytes=1388 edge1px=empty outline=PASS unique=PASS baseline=[30, 30, 30, 30]
PASS frog.png 240x48 frames=5 colors=40 alpha=0/255 bytes=5033 edge1px=empty outline=PASS unique=PASS baseline=[46, 46, 46, 46, 46]
PASS 5 files; total=36336 bytes
```

크기·프레임 수·빈 프레임 없음·프레임 중복 없음·이진 알파·공통 팔레트·가장자리 1px·외곽선·바닥선·게임기와 아이콘의 가로 중앙 정렬을 검사했다. 풍경은 모든 세로줄의 첫 불투명 칸이 y=134~162이고 그 위는 전부 투명, 아래는 전부 불투명이다. 특히 y=200~369 전체가 불투명이다.

- `.ai/wr-art/sprites/preview.png`를 직접 열었다. 5종 모두 실제 크기의 2배 최근접 모음이다. 모의 좌우 흔들림·피격·누움과 개구리의 깜빡임·기쁨·놀람·청회색 추위가 구분된다. 풍경은 초가집·계단 논·감나무·허수아비·논둑길이 읽히고 아래쪽 열린 논물은 낮은 대비다. 확인용 회청 하늘은 모음에만 합성하며 납품 `scene.png`의 하늘은 투명하다.
- `.ai/wr-art/sprites/cabinet-in-room.png`를 직접 열었다. `room.png`의 슬롯 2에 불투명 가로 중심 x=40, 마지막 불투명 줄 y=204로 두고 2배 최근접 확대했다. 게임기가 바닥에 닿고 윗벽·다른 슬롯을 침범하지 않으며 물방울 간판·논 화면·모 장식이 오락실의 굵은 도트와 어울린다.
- 원화 생성 전에 `resources/arcade/room.png`, `soon.png`, `night_farm/cabinet.png`, `day_field/cabinet.png`, `whack/cabinet.png`를 각각 직접 열어 확인했다. 게임기 생성에는 기존 게임기 3장을 화풍 참조로 전달했다. 개구리 시트에는 이번에 생성한 아이콘을 디자인 참조로 전달해 얼굴과 잎 우산을 맞췄다.

## 남는 한계

- 자세별 원화가 독립된 픽셀 덩어리여서 공통 배율·바닥선을 적용해도 우산 폭과 몸통이 픽셀 단위로 완전히 고정되지는 않는다. 모는 쓰러진 자세의 최대 폭에 맞춰 함께 축소하므로 서 있는 모에 상단 여백이 조금 더 남는다.
- 32×32 아이콘과 모에서는 잎맥·눈·물 튐 조각 일부가 작은 색 덩어리로 합쳐진다. 48×48 개구리의 놀람·추위는 표정과 몸 색으로 읽히며 작은 땀방울·떨림 선의 가독성은 제한된다.
- 원화의 세부 색 변화가 팔레트 축소 뒤 일부 점무늬로 남는다. 특히 풍경의 먼 나무와 논둑에 보이지만 앞쪽 y≈300~370의 물은 차분하게 유지한다. 게임 안에서 단어 상자·비·날씨 덧칠·애니메이션과 합친 화면은 코디네이터의 통합 확인 대상이다.

## 최종 프롬프트 전문

영문은 실제 도구에 전달한 그대로다. 모든 요청은 `transparent_background=true`였고, 첫 원화를 채택했다.

### `cabinet.png`

생성 요청 1회. 참조 이미지: `resources/arcade/night_farm/cabinet.png`, `resources/arcade/day_field/cabinet.png`, `resources/arcade/whack/cabinet.png` (화풍 참조).

```text
Use case: stylized-concept. Create a single original rainy rice-paddy themed arcade cabinet sprite for a Korean pixel-art arcade room. Use the attached existing arcade cabinets only as references for chunky low-resolution density, simple 2-3 tone shading, three-quarter front view and dark navy silhouette outline. Original, no reference to existing game characters, no text. One complete cabinet alone centered on a truly transparent background, generous empty margins, full base and feet visible. Designed to reduce cleanly to 64x80 pixels: tall classic cabinet with dark navy and muted aqua body, small rice seedling and raindrop decorations. Its screen shows tiny rainy terraced rice fields and a few small white pellet-like falling marks, no actual letters. Wide navy marquee with a large simple aqua raindrop symbol, no lettering. Two small buttons and joystick, understated teal lower panel with a rice sprout emblem. Crisp chunky pixel clusters, hard edges, no blur, no gradients, no glow, no cast shadow, no floor, no additional objects. Keep pixel detail sparse enough to read at 64x80.
```

### `icon.png`

생성 요청 1회. 참조 이미지 없음.

```text
Use case: stylized-concept. A single original tiny pixel art game icon: cute green tree frog sheltering under a broad taro leaf held like an umbrella, facing front, squat pear-shaped body, ivory chin, tiny peach cheeks, two large curious eyes. Original, no reference to existing game characters, no text. Chunky low resolution pixel art designed for final 32x32 pixels, very sparse large readable clusters, simple 2-3 shade green and aqua palette, one-pixel dark navy contour at final resolution. Leaf canopy above frog, both complete and centered with generous transparent padding. True transparent background. No scenery, no ground shadow, no border, no lettering, no blur, no gradients, no extra characters.
```

### `scene.png`

생성 요청 1회. 참조 이미지 없음.

```text
Use case: stylized-concept. Create an original 2D rainy-day Korean countryside rice-paddy game background, wide 480:370 aspect ratio, viewed straight ahead with low scenic horizon, no perspective camera tilt. Original, no reference to existing game characters, no text. TRUE TRANSPARENT SKY: the upper roughly 30 percent is completely transparent, with the distant mountain ridge beginning between 27 and 45 percent down the canvas across the whole width. From the mountain ridge down to the bottom this is a continuous fully opaque landscape, touching both side edges and the bottom edge, no transparency holes in the land. Muted gray blue distant mountains, small terraced rice fields, tiny thatched Korean cottage on the middle-left, modest persimmon tree with a few subdued orange fruits on the right, small wooden straw scarecrow by a rice levee path near mid-right. No people. Lower 20 percent of the picture is quiet open nearby rice-paddy water, very low contrast desaturated teal and blue gray, only subtle short horizontal ripples, no prominent objects there, because falling words will pass over this area. Rainy overcast subdued atmosphere. Crisp chunky retro pixel-art background, clusters like a 480x370 game, limited palette and flat simple shade planes, no outlines anywhere, no blur, no gradients, no glossy highlights. No visible sky, no clouds, no rain strokes, no lettering, no symbols, no frame, no vignette. The tiny cottage tree and scarecrow should be small background details rather than focal illustrations; readability of foreground text comes first.
```

### `seedling.png`

생성 요청 1회. 참조 이미지 없음.

```text
Use case: stylized-concept. Create one original rice seedling animation sprite sheet for a rainy Korean rice-paddy typing game. Original, no reference to existing game characters, no text. Exactly FOUR separate square cells arranged left to right in ONE horizontal row, true transparent background, ample transparent space between each sprite, no grid or labels. Same rice seedling clump of 5-6 slender green leaves in each cell, short pale rooted base, final target 32x32 per cell. Crisp very chunky pixel art, green and muted teal palette, dark navy outline, flat 2-3 shade clusters, no blur or gradients. Frames in order: 0 upright rice seedling with gently left-curving leaves; 1 upright same plant with gently right-curving leaves, visibly different swaying pose; 2 same plant recoiling bent sharply to the right after a falling drop, a FEW tiny detached aqua splash flecks nearby; 3 same plant fallen flat horizontally to the right on the water, leaves folded, base still at the ground. All four rooted bases must lie on exactly the same low horizontal ground line, matching scale, no dirt mound, no big water pool, no scene, no icons, no other objects. Keep whole plant and small splash flecks entirely within each generously padded cell. No characters, no lettering, no cast shadows.
```

### `frog.png`

생성 요청 1회. 참조 이미지: `.ai/wr-art/sprites/icon-source.png` (이번 작업에서 만든 개구리 디자인 참조).

```text
Use case: stylized-concept. Create one original green tree frog animation sprite sheet for a rainy Korean rice-paddy typing game. The attached frog icon is a design reference: keep its squat pear body, ivory throat, peach cheeks and broad taro-leaf umbrella, but use simple chunky pixel clusters suited to 48x48 per pose. Original, no reference to existing game characters, no text. Exactly FIVE complete separate frog poses arranged left to right in ONE horizontal row on a true transparent background. Each pose occupies its own equal square area with generous empty space on all sides and between poses, same body size, same leaf canopy size, same ground baseline. Front facing or very slight three-quarter front. In EVERY pose the frog has a broad taro or lotus leaf umbrella overhead, with curved green stem. Frames left to right: 0 calm idle, round open eyes, holds umbrella; 1 alternate idle with eyes gently CLOSED in a blink and canopy tilting a little, body stable; 2 happy cheering with both small arms raised beside the leaf stem, joyful closed crescent eyes and open smiling mouth; 3 startled, round wide eyes and small O-shaped mouth, one small aqua sweat droplet beside head; 4 shivering cold, desaturated BLUE GREEN skin and violet cheek shade, tightly huddled arms, worried eyebrows, two small trembling motion dashes beside body. Do NOT add writing or punctuation to express emotions. No hats, clothing, props besides the leaf umbrella. Crisp chunky retro pixel art, hard pixel edges, dark navy contour, simple 2-3 tone shading, limited green aqua cream blue gray palette. No blur, no gradients, no glow, no scenery, no floor, no cast shadows, no cell borders, no extra frogs. Keep feet on exactly the same low baseline in all five poses and all umbrella tips fully visible.
```
