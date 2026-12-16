# 밤의 농장 지키기 — 무기·소품 그림 제작 기록

내장 이미지 생성 도구로 원화를 생성하고 Pillow·NumPy로 후처리했다. 원화와 중간 확대 그림은 `.ai/night-art/B/`에만 두며 커밋하지 않는다. 코드로 대상 그림을 그리지 않았다.

## 재현

```powershell
uv run --no-project --with pillow --with numpy python -I scripts/art/night_farm/props.py .ai/night-art/B
uv run --no-project --with pillow --with numpy python -I scripts/art/night_farm/props.py .ai/night-art/B --check
```

출력은 `resources/arcade/night_farm/guns/`의 무기 3장(각 1280×220, 320×220 네 프레임), `props/`의 소품 16장, `cabinet.png`(64×80), `icon.png`(기존 두더지 아이콘과 동일 규격)이다. 검사 출력은 `.ai/night-art/B/validation.txt`, 확인용 모음은 `.ai/night-art/preview-B.png`, 방 배치는 `.ai/night-art/B/cabinet-in-room.png`에 남긴다.

## 후처리

- 견본 `.ai/fps-spike/codex/work/process.py`의 투명 추출, 최근접 축소, 팔레트 축소와 1px 남색 외곽선 방식을 사용했다.
- 실제 알파를 보존하고 알파 128을 기준으로 0/255로 정리했다. 마젠타 근접색을 제거하고 원화 해상도에서 1px 경계를 걷었다. 무기 절단면의 순수 빨강·파랑 찌꺼기도 제거한다.
- 무기 첫 시도는 4장 가로 원화의 각 칸이 세로로 길어 목표 비율에서 눌렸다. 최종 원화는 2×2 격자로 재생성했으며 같은 칸 배율로 줄인 뒤 최종 가로 시트로 합쳤다. 총구를 위쪽 가운데로 맞추고 바닥까지 손과 몸통이 이어지게 했다.
- 움직이지 않는 영역은 최종 팔레트 적용 후 첫 프레임 픽셀로 덮어 쓴다. 옥수수는 회전부만 열고 나머지를 고정한다. 산탄총과 수박 대포는 몸통·오른손·오른소매를 고정하며, 펌프·장전 때문에 움직이는 왼손과 연결된 왼소매는 동작을 보존한다. 고정 영역은 `fixed_mask()`에 명시했으며 전체 픽셀 비교로 검사한다.
- 소품은 비율을 유지해 가로 가운데에 두며 외곽선까지 포함한 마지막 불투명 줄을 `높이-3`으로 맞춘다. B 전체가 95색 공통 팔레트와 외곽선 `(13,10,22)` 한 색, 최대 96색을 공유한다. 디더링은 쓰지 않는다.
- 캐비닛은 `word_rain/cabinet.png`, `whack/cabinet.png`, `soon.png`, `room.png`를 직접 열어 확인했다. FPS 소품 화풍 대신 기존 오락실의 굵은 도트·단순한 명암을 기준으로 생성했다. 방 합성은 그림의 불투명 바닥을 원본 y=204, 불투명 가로 중심을 x=200에 놓는다.

## 생성 횟수

산탄총 3회(첫 요청은 이미지 도구의 안전 검사에서 거부, 다음 원화 생성 후 비율 수정으로 한 번 재생성), 옥수수 기관총 2회, 수박 대포 2회. 소품 16종과 캐비닛·아이콘은 각각 1회다. 총 25회 요청, 성공 원화 24장 중 무기 첫 원화 3장은 사용하지 않았다.

## 확인과 한계

무기와 소품의 4배 최근접 확대, 게임기를 놓은 방, 최종 2배 모음을 직접 열어 확인했다. 최종 21개 PNG는 총 632,714바이트이고 공통 95색이다. 크기·빈 그림·알파 0/255·소품 바닥 줄·가로 가운데·키 색 잔여 0·무기의 고정부 차이 0·네 프레임 중복 없음 검사를 통과했다. 공통 팔레트로 줄이면서 주먹밥·눈의 차가운 흰색, 나무·놋쇠의 세부 색이 합쳐지는 절충이 있다. 옥수수 회전은 알갱이 면의 변화가 중심이며 앞쪽 구멍의 회전감은 작다. 무기 오른손·몸통은 지정한 고정 영역에서 픽셀 단위로 고정하지만 장전하는 왼팔 전체를 고정하지는 않는다.

## 최종 프롬프트 전문

프롬프트의 영문은 생성 도구에 전달한 그대로다. 무기와 일반 소품은 채택된 견본 원화를 참조 이미지로 전달했고, 캐비닛은 기존 캐비닛 두 장, 아이콘은 호박 보스 원화와 기존 두더지 아이콘을 전달했다.

### guns/shotgun.png — 볍씨 산탄총

생성 요청: 3회. 최종 원화에서 규격 축소·투명 정리·공통 팔레트 적용을 거쳤다.

```text
Create a FOUR FRAME SPRITE SHEET arranged in a TWO COLUMNS by TWO ROWS grid (2x2), landscape image overall, each cell WIDE LANDSCAPE 320:220, never four cells in one row. Original whimsical farm game rice seed planter tool, use reference design and art: two long steel seed tubes, brass bands, wood rice-stalk carving, cream knit gardening gloves, orange jacket sleeves, rich crisp retro pixel art, cool upper-left moonlight, deep navy outline. Transparent background, no text or cell dividers. Farmer-eye view looking along the tubes INTO screen toward top center. Tube tips at each cell's x center and upper 8 percent. Hands spread wide toward bottom corners and arms continue off the bottom of each cell. Natural proportions, broad horizontal field of view. SAME TOOL SIZE AND PIXEL POSITIONS IN EVERY CELL. Reading order: upper left idle aiming; upper right tubes slightly lifted after dispensing seeds, no effects; lower left left glove pulls foregrip down; lower right foregrip halfway forward. Right hand, lower stock and sleeves fixed. Every cell bottom is a hard crop through hands and body. NO light effects or projectiles. Exactly 2x2 grid.
```

### guns/corn.png — 옥수수 기관총

생성 요청: 2회. 최종 원화에서 규격 축소·투명 정리·공통 팔레트 적용을 거쳤다.

```text
FOUR FRAME SPRITE SHEET arranged TWO COLUMNS by TWO ROWS, exactly a 2x2 grid. Overall image landscape 1536x1056, each cell a WIDE LANDSCAPE view 320:220, never four in one row. True transparent background, no cell dividers, text, letters or effects. Original whimsical corn-seed dispenser: giant golden corn cylinder with seven dark circular seed holes at its far tip, green husk shroud, worn brass bands and wooden handle. Same cream knitted work gloves and orange sleeves as reference. Four animation cells show corn cylinder rotation at 0,90,180,270 degrees forming a seamless loop. ONLY corn rotates, husks, brass, wooden body, gloves and sleeves fixed exactly. All four show farmer-eye perspective looking along tool INTO the screen toward TOP CENTER, far tip at cell x midpoint and upper 8 percent. Hands spread broadly toward bottom corners and tool lower end extends past cell bottom in EVERY cell. Same size and identical camera in every frame. Natural proportions. Match the reference high resolution retro pixel art, crisp pixel clusters, cold upper-left moonlight, navy outline. No light effects or flying objects.
```

### guns/melon.png — 수박 대포

생성 요청: 2회. 최종 원화에서 규격 축소·투명 정리·공통 팔레트 적용을 거쳤다.

```text
FOUR FRAME SPRITE SHEET arranged TWO COLUMNS by TWO ROWS, exactly a 2x2 grid. Overall image landscape 1536x1056, each cell a WIDE LANDSCAPE view 320:220, never four in one row. True transparent background, no cell dividers, text, letters or effects. Original whimsical watermelon seed dispensing tool: thick deep green cast iron tube with brass rings and large circular far opening. Same cream knit work gloves and orange sleeves as reference. Four cells reading order: 1 watermelon visible inside far opening; 2 empty dark opening; 3 left glove lifting watermelon over opening; 4 left glove pushes it nearly inside. Right hand, lower tube, lower grip and cuffs fixed exactly. All four show farmer-eye perspective looking along tool INTO the screen toward TOP CENTER, far tip at cell x midpoint and upper 8 percent. Hands spread broadly toward bottom corners and tool lower end extends past cell bottom in EVERY cell. Same size and identical camera in every frame. Natural proportions. Match the reference high resolution retro pixel art, crisp pixel clusters, cold upper-left moonlight, navy outline. No light effects or flying objects.
```

### props/barrel.png

생성 요청: 1회. 최종 원화에서 규격 축소·투명 정리·공통 팔레트 적용을 거쳤다.

```text
Use case: stylized-concept. Single isolated original night farm game prop sprite, centered complete object with small empty margins, front three-quarter view seen slightly from above, resting flat on bottom. Match attached approved reference's rich high resolution retro pixel art, crisp clustered pixels, saturated base colors, cool moonlight from upper left and deep navy RGB 13,10,22 outline. Material texture detailed enough to read at 64 to 128 pixels. True transparent RGBA background. No ground plane, no external cast shadow, no text, labels, letters, logos, watermarks or border. A stout old red metal barrel with two dark metal hoops and a small brass cap. On the front is one simple yellow-orange FLAME PICTOGRAM painted directly on the red barrel; absolutely no text or other symbols. Squat 1:1 square composition, entire barrel visible.
```

### props/lantern.png

생성 요청: 1회. 최종 원화에서 규격 축소·투명 정리·공통 팔레트 적용을 거쳤다.

```text
Use case: stylized-concept. Single isolated original night farm game prop sprite, centered complete object with small empty margins, front three-quarter view seen slightly from above, resting flat on bottom. Match attached approved reference's rich high resolution retro pixel art, crisp clustered pixels, saturated base colors, cool moonlight from upper left and deep navy RGB 13,10,22 outline. Material texture detailed enough to read at 64 to 128 pixels. True transparent RGBA background. No ground plane, no external cast shadow, no text, labels, letters, logos, watermarks or border. A single tall weathered wooden post on a sturdy small square wooden foot, an iron hook near the top suspends a lit old glass lantern with amber light. Small tight pool of warm light inside lantern only, no halo outside silhouette. Vertical 1:2 composition, full post, lantern and base visible.
```

### props/riceball.png

생성 요청: 1회. 최종 원화에서 규격 축소·투명 정리·공통 팔레트 적용을 거쳤다.

```text
Use case: stylized-concept. Single isolated original night farm game prop sprite, centered complete object with small empty margins, front three-quarter view seen slightly from above, resting flat on bottom. Match attached approved reference's rich high resolution retro pixel art, crisp clustered pixels, saturated base colors, cool moonlight from upper left and deep navy RGB 13,10,22 outline. Material texture detailed enough to read at 64 to 128 pixels. True transparent RGBA background. No ground plane, no external cast shadow, no text, labels, letters, logos, watermarks or border. One plump triangular white rice ball with a dark green nori band at bottom. Individual chunky rice grains, pale blue moonlit highlights, a few toasted sesame specks. Appealing pickup item, complete single rice ball, 1:1 composition.
```

### props/paddy2.png

생성 요청: 1회. 최종 원화에서 규격 축소·투명 정리·공통 팔레트 적용을 거쳤다.

```text
Use case: stylized-concept. Single isolated original night farm game prop sprite, centered complete object with small empty margins, front three-quarter view seen slightly from above, resting flat on bottom. Match attached approved reference's rich high resolution retro pixel art, crisp clustered pixels, saturated base colors, cool moonlight from upper left and deep navy RGB 13,10,22 outline. Material texture detailed enough to read at 64 to 128 pixels. True transparent RGBA background. No ground plane, no external cast shadow, no text, labels, letters, logos, watermarks or border. A traditional conical stack of golden rice straw, broad round base, neatly tapered point, thick overlapping straw thatch texture and a rough rope tied around the middle. Complete single conical haystack, no tools, square 1:1 composition.
```

### props/orchard1.png

생성 요청: 1회. 최종 원화에서 규격 축소·투명 정리·공통 팔레트 적용을 거쳤다.

```text
Use case: stylized-concept. Single isolated original night farm game prop sprite, centered complete object with small empty margins, front three-quarter view seen slightly from above, resting flat on bottom. Match attached approved reference's rich high resolution retro pixel art, crisp clustered pixels, saturated base colors, cool moonlight from upper left and deep navy RGB 13,10,22 outline. Material texture detailed enough to read at 64 to 128 pixels. True transparent RGBA background. No ground plane, no external cast shadow, no text, labels, letters, logos, watermarks or border. One low rustic open wooden apple crate filled with several shiny red apples and a few green leaves. Worn dark wood slats, iron corner nails, clearly readable red apples at top. Complete single object, square 1:1 composition.
```

### props/orchard2.png

생성 요청: 1회. 최종 원화에서 규격 축소·투명 정리·공통 팔레트 적용을 거쳤다.

```text
Use case: stylized-concept. Single isolated original night farm game prop sprite, centered complete object with small empty margins, front three-quarter view seen slightly from above, resting flat on bottom. Match attached approved reference's rich high resolution retro pixel art, crisp clustered pixels, saturated base colors, cool moonlight from upper left and deep navy RGB 13,10,22 outline. Material texture detailed enough to read at 64 to 128 pixels. True transparent RGBA background. No ground plane, no external cast shadow, no text, labels, letters, logos, watermarks or border. A small low patch of grass with three fallen red apples, one slightly bruised apple and a few green leaves. Compact ground decoration, no ground tile, no trees or baskets. The short grass and apples form one cohesive isolated clump, square 1:1 composition.
```

### props/green1.png

생성 요청: 1회. 최종 원화에서 규격 축소·투명 정리·공통 팔레트 적용을 거쳤다.

```text
Use case: stylized-concept. Single isolated original night farm game prop sprite, centered complete object with small empty margins, front three-quarter view seen slightly from above, resting flat on bottom. Match attached approved reference's rich high resolution retro pixel art, crisp clustered pixels, saturated base colors, cool moonlight from upper left and deep navy RGB 13,10,22 outline. Material texture detailed enough to read at 64 to 128 pixels. True transparent RGBA background. No ground plane, no external cast shadow, no text, labels, letters, logos, watermarks or border. A single thriving tomato plant trained on a rustic wooden A-frame support with twine ties. Several ripe red tomatoes and one unripe green tomato among dark leaves, roots in a small compact earth mound at bottom. Complete wood support from foot to top, square 1:1 composition.
```

