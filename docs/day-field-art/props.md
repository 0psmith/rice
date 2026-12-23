# 낮의 들판 — 무기·카드·소품·장식·게임기 제작 기록

내장 `image_gen`으로 서로 다른 원화 30장을 생성했다. 무기·보조·아이템·상자·장식·아이콘·게임기 29장과 별도 물줄기 1장이며, 각각 1회 생성 후 채택했다. 적·보스 9회를 합친 이번 작업 전체 생성 횟수는 39회다. 원화와 중간 그림은 `.ai/day-field-art/`에만 두고 커밋하지 않는다.

## 재현

```powershell
uv run --no-project --with pillow --with numpy python -I scripts/art/day_field/props.py
uv run --no-project --with pillow --with numpy python -I scripts/art/day_field/props.py --check-only
# 적·보스와 바닥까지 준비된 뒤 전체 검증 및 모음 생성
uv run --no-project --with pillow --with numpy python -I scripts/art/day_field/creatures.py --check-only --all
```

새 환경에서는 아래 전문으로 원화를 생성하고 `.ai/day-field-art/<이름>-source.png`로 복사한다. 생성 도구 원본은 비결정적이며, 동일한 원화를 보관한 경우 후처리는 재현된다. 별도 API나 API 키는 사용하지 않았다. 기본 출력 경로는 `resources/arcade/day_field/`다.

## 파일 규격과 재사용

| 파일 | 최종 규격 |
|---|---|
| `weapon_<id>.png` 6종 | 32×32, 각 1프레임 |
| `card_<id>.png` 13종 | 32×32 |
| `chest_small.png` | 32×32 두 장 가로, 닫힘·열림 |
| `chest_big.png` | 48×48 두 장 가로, 닫힘·열림 |
| `gem.png` | 12×12 세 장 가로, 파랑·초록·보라 |
| `riceball.png`, `magnet.png` | 24×24 |
| `decor_<map>_<n>.png` | 각 64×64, 맵마다 2종 |
| `icon.png` | 기존 밤의 농장과 같은 32×32 |
| `cabinet.png` | 64×80, 마지막 불투명 줄이 그림 아래 끝 |

무기 카드 6종은 대응하는 무기 원화를 재사용한다. 단 물뿌리개 카드에는 물뿌리개가 있는 `weapon_can-source.png`, 공격 그림에는 물방울만 있는 `projectile_can-source.png`를 쓴다. 주먹밥 카드와 바닥 주먹밥도 같은 원화를 각 크기에 맞춰 굽는다. 프롬프트 제목은 원화 이름 기준이다.

| 맵 | `_1` | `_2` |
|---|---|---|
| paddy | 볏짚 더미 | 볏모와 물이 있는 낮은 울타리 |
| orchard | 사과나무 | 사과 상자 |
| greenhouse | 비닐하우스 | 화분·호스 |
| creek | 바위 무리 | 돌다리 |
| sunflower | 해바라기 무리 | 해바라기 옆 벌통 |

장식의 번호는 1부터 시작한다. 충돌 영역과 맵 배치 의미는 화면·게임 규칙 쪽에서 정한다.

## 후처리

`creatures.py`의 공통 처리 함수를 `props.py`가 읽는다. 실제 알파 160 이상만 남겨 0/255로 만들고 투명 여백을 잘라낸다. 종횡비를 유지하며 최근접으로 축소한 뒤, 공통 73색으로 디더링 없이 줄이고 최종 해상도에서 짙은 남색 `(25,28,44)` 1px 외곽선을 추가한다. 여러 프레임은 같은 배율을 쓴다. 상자는 닫힘·열림의 바닥 줄을 맞춘다. 게임기는 마지막 불투명 픽셀이 y=79에 닿도록 옮긴다.

기존 `word_rain/cabinet.png`, `whack/cabinet.png`, `night_farm/cabinet.png`, `room.png`를 직접 열어 보았다. 새 게임기는 초록·크림·해바라기 색을 쓰며 기존 오락실의 짙은 외곽선과 도트 명암을 따른다. 별도의 문구나 글자는 넣지 않았다. 방 합성은 계획된 뒷줄 왼쪽 slot 0(원본 중심 x=80, 바닥 y=150)에 새 게임기를 놓고 앞줄의 기존 게임기 3대도 함께 그린다.

## 검사 결과와 직접 확인

소품 계열 36개 PNG는 65,970바이트다. 바닥과 적·보스까지 전체 **50개 PNG, 합계 134,244바이트**이며 모두 PASS했다. 크기·프레임 수·빈 프레임 없음·알파 0/255·공통 팔레트·짙은 1px 외곽선·여러 프레임 중복 없음·게임기 바닥 정렬·예상 파일 목록·폴더 합계 2MB 이하를 검사한다.

```text
PASS 50 files; checked=134244 bytes; directory=134244 bytes / 2097152
```

전체 출력은 `.ai/day-field-art/validation.txt`에 남긴다. `preview.png`(전체 2배 최근접), `preview-bosses.png`(보스 시트 2배), `preview-fields.png`(맵 바닥·장식·적 색 비교 2배), `cabinet-in-room.png`(실제 오락실 배경 합성 2배)를 직접 열어 확인했다. 작은 보석 세 색과 주먹밥·자석, 닫힌 상자와 열린 상자가 구분되고, 밝은 맵에서도 적의 외곽선이 보인다. 새 게임기는 기존 게임기 옆에서도 색과 테두리가 어울린다. `preview-fields.png`는 그림 조합 확인용이며 실제 맵 배치나 충돌 영역을 나타내지 않는다.

## 한계

무기·장식은 정지 프레임이다. 무기 회전·물줄기 확대·폭발·빛은 게임 화면에서 처리한다. 작은 카드에서는 물뿌리개와 자석 바구니의 세부 장식이 줄어든다. 생성 원화의 픽셀 밀도가 제각각이어서 크기가 큰 장식은 적보다 세부 묘사가 많다. 바닥의 반복 무늬가 넓은 평지에서 보이며 물 경계 자동 연결 타일은 없다. 적 애니메이션의 몸통 크기 변화는 `creatures.md`에 적었다. 실제 플레이 화면의 성능·입력·충돌 검증은 이 그림 작업 범위 밖이다.

## 최종 프롬프트 전문

### `projectile_can-source.png`

생성 요청 1회, 참조 이미지 없음. 물뿌리개 도구 그림과 별도로 요청한 공격용 물줄기다.

```text
Use case: stylized-concept. One game projectile sprite: a short crescent fan of bright turquoise blue WATER DROPLETS spraying toward the RIGHT from a single narrow point on the left. Only water, NO watering can, no container, no hands. Original bright daytime Korean farm game, cute cheerful crisp chunky retro pixel art, deep navy outline, limited palette blue cyan cream. Slight three quarter top-down view. Entire spray fully visible, compact broad fan silhouette readable at 32x32, ample transparent margin. True transparent background, no text, no grid, no cast shadow, no gradients, no blur.
```

### `weapon_seed-source.png`

생성 요청 1회, 참조 이미지 없음.

```text
Use case: stylized-concept. Game sprite asset for an original bright daytime cute Korean farm game. one golden pointed rice seed projectile, single clear grain with pale highlight. Crisp chunky retro pixel art, simple readable silhouette at 16-64 pixels, warm sunny greens golds creams browns, dark navy outline. Entire object fully visible with generous transparent margins. True transparent background. No text, no labels, no cell borders, no blur, no gradients, no floor, no cast shadow, no blood, no extra objects except listed. Keep objects distinct and cheerful. Slight three-quarter top-down view.
```

### `weapon_sickle-source.png`

생성 요청 1회, 참조 이미지 없음.

```text
Use case: stylized-concept. Game sprite asset for an original bright daytime cute Korean farm game. one small curved silver farming sickle with short wooden handle, angled diagonally. Crisp chunky retro pixel art, simple readable silhouette at 16-64 pixels, warm sunny greens golds creams browns, dark navy outline. Entire object fully visible with generous transparent margins. True transparent background. No text, no labels, no cell borders, no blur, no gradients, no floor, no cast shadow, no blood, no extra objects except listed. Keep objects distinct and cheerful. Slight three-quarter top-down view.
```

### `weapon_can-source.png`

생성 요청 1회, 참조 이미지 없음.

```text
Use case: stylized-concept. Game sprite asset for an original bright daytime cute Korean farm game. one turquoise watering can pouring a short arc of blue water droplets to the right. Crisp chunky retro pixel art, simple readable silhouette at 16-64 pixels, warm sunny greens golds creams browns, dark navy outline. Entire object fully visible with generous transparent margins. True transparent background. No text, no labels, no cell borders, no blur, no gradients, no floor, no cast shadow, no blood, no extra objects except listed. Keep objects distinct and cheerful. Slight three-quarter top-down view.
```

### `weapon_popcorn-source.png`

생성 요청 1회, 참조 이미지 없음.

```text
Use case: stylized-concept. Game sprite asset for an original bright daytime cute Korean farm game. one golden corn cob firecracker bursting into three large white popcorn kernels, cheerful star sparks. Crisp chunky retro pixel art, simple readable silhouette at 16-64 pixels, warm sunny greens golds creams browns, dark navy outline. Entire object fully visible with generous transparent margins. True transparent background. No text, no labels, no cell borders, no blur, no gradients, no floor, no cast shadow, no blood, no extra objects except listed. Keep objects distinct and cheerful. Slight three-quarter top-down view.
```

### `weapon_bees-source.png`

생성 요청 1회, 참조 이미지 없음.

```text
Use case: stylized-concept. Game sprite asset for an original bright daytime cute Korean farm game. one plump striped golden honeybee with two cream wings, flying right. Crisp chunky retro pixel art, simple readable silhouette at 16-64 pixels, warm sunny greens golds creams browns, dark navy outline. Entire object fully visible with generous transparent margins. True transparent background. No text, no labels, no cell borders, no blur, no gradients, no floor, no cast shadow, no blood, no extra objects except listed. Keep objects distinct and cheerful. Slight three-quarter top-down view.
```

### `weapon_scarecrow-source.png`

생성 요청 1회, 참조 이미지 없음.

```text
Use case: stylized-concept. Game sprite asset for an original bright daytime cute Korean farm game. one tiny smiling straw scarecrow wearing a straw hat, red scarf, blue overalls, wooden cross arms. Crisp chunky retro pixel art, simple readable silhouette at 16-64 pixels, warm sunny greens golds creams browns, dark navy outline. Entire object fully visible with generous transparent margins. True transparent background. No text, no labels, no cell borders, no blur, no gradients, no floor, no cast shadow, no blood, no extra objects except listed. Keep objects distinct and cheerful. Slight three-quarter top-down view.
```

### `card_rice-source.png`

생성 요청 1회, 참조 이미지 없음.

```text
Use case: stylized-concept. Game sprite asset for an original bright daytime cute Korean farm game. one white rice bowl heaped with cooked rice, red warm vitality heart on bowl. Crisp chunky retro pixel art, simple readable silhouette at 16-64 pixels, warm sunny greens golds creams browns, dark navy outline. Entire object fully visible with generous transparent margins. True transparent background. No text, no labels, no cell borders, no blur, no gradients, no floor, no cast shadow, no blood, no extra objects except listed. Keep objects distinct and cheerful. Slight three-quarter top-down view.
```

### `card_feet-source.png`

생성 요청 1회, 참조 이미지 없음.

```text
Use case: stylized-concept. Game sprite asset for an original bright daytime cute Korean farm game. one pair of green farm rubber boots with small motion marks. Crisp chunky retro pixel art, simple readable silhouette at 16-64 pixels, warm sunny greens golds creams browns, dark navy outline. Entire object fully visible with generous transparent margins. True transparent background. No text, no labels, no cell borders, no blur, no gradients, no floor, no cast shadow, no blood, no extra objects except listed. Keep objects distinct and cheerful. Slight three-quarter top-down view.
```

### `card_magnet-source.png`

생성 요청 1회, 참조 이미지 없음.

```text
Use case: stylized-concept. Game sprite asset for an original bright daytime cute Korean farm game. one woven wicker farm basket with a red and blue horseshoe magnet attached. Crisp chunky retro pixel art, simple readable silhouette at 16-64 pixels, warm sunny greens golds creams browns, dark navy outline. Entire object fully visible with generous transparent margins. True transparent background. No text, no labels, no cell borders, no blur, no gradients, no floor, no cast shadow, no blood, no extra objects except listed. Keep objects distinct and cheerful. Slight three-quarter top-down view.
```

### `card_compost-source.png`

생성 요청 1회, 참조 이미지 없음.

```text
Use case: stylized-concept. Game sprite asset for an original bright daytime cute Korean farm game. one tied tan sack of rich brown compost with a small green sprout emblem. Crisp chunky retro pixel art, simple readable silhouette at 16-64 pixels, warm sunny greens golds creams browns, dark navy outline. Entire object fully visible with generous transparent margins. True transparent background. No text, no labels, no cell borders, no blur, no gradients, no floor, no cast shadow, no blood, no extra objects except listed. Keep objects distinct and cheerful. Slight three-quarter top-down view.
```

### `card_busy-source.png`

생성 요청 1회, 참조 이미지 없음.

```text
Use case: stylized-concept. Game sprite asset for an original bright daytime cute Korean farm game. one brass pocket stopwatch with a tiny energetic sunflower motif. Crisp chunky retro pixel art, simple readable silhouette at 16-64 pixels, warm sunny greens golds creams browns, dark navy outline. Entire object fully visible with generous transparent margins. True transparent background. No text, no labels, no cell borders, no blur, no gradients, no floor, no cast shadow, no blood, no extra objects except listed. Keep objects distinct and cheerful. Slight three-quarter top-down view.
```

### `card_wide-source.png`

생성 요청 1회, 참조 이미지 없음.

```text
Use case: stylized-concept. Game sprite asset for an original bright daytime cute Korean farm game. one small diamond patch of green farmland with two short crop rows and outward corner arrows. Crisp chunky retro pixel art, simple readable silhouette at 16-64 pixels, warm sunny greens golds creams browns, dark navy outline. Entire object fully visible with generous transparent margins. True transparent background. No text, no labels, no cell borders, no blur, no gradients, no floor, no cast shadow, no blood, no extra objects except listed. Keep objects distinct and cheerful. Slight three-quarter top-down view.
```

### `riceball-source.png`

생성 요청 1회, 참조 이미지 없음.

```text
Use case: stylized-concept. Game sprite asset for an original bright daytime cute Korean farm game. one triangular white riceball with a dark navy nori seaweed wrap and tiny sesame details. Crisp chunky retro pixel art, simple readable silhouette at 16-64 pixels, warm sunny greens golds creams browns, dark navy outline. Entire object fully visible with generous transparent margins. True transparent background. No text, no labels, no cell borders, no blur, no gradients, no floor, no cast shadow, no blood, no extra objects except listed. Keep objects distinct and cheerful. Slight three-quarter top-down view.
```

### `magnet-source.png`

생성 요청 1회, 참조 이미지 없음.

```text
Use case: stylized-concept. Game sprite asset for an original bright daytime cute Korean farm game. one red and blue horseshoe magnet, white metal tips. Crisp chunky retro pixel art, simple readable silhouette at 16-64 pixels, warm sunny greens golds creams browns, dark navy outline. Entire object fully visible with generous transparent margins. True transparent background. No text, no labels, no cell borders, no blur, no gradients, no floor, no cast shadow, no blood, no extra objects except listed. Keep objects distinct and cheerful. Slight three-quarter top-down view.
```

### `gem-source.png`

생성 요청 1회, 참조 이미지 없음.

```text
Use case: stylized-concept. Game sprite asset for an original bright daytime cute Korean farm game. three small faceted diamond shaped experience gems arranged in ONE HORIZONTAL ROW in equal square cells: left sky blue, center emerald green, right warm violet. All the same shape and size, separate transparent margins. Crisp chunky retro pixel art, simple readable silhouette at 16-64 pixels, warm sunny greens golds creams browns, dark navy outline. Entire object fully visible with generous transparent margins. True transparent background. No text, no labels, no cell borders, no blur, no gradients, no floor, no cast shadow, no blood, no extra objects except listed. Keep objects distinct and cheerful. Slight three-quarter top-down view.
```

### `chest_small-source.png`

생성 요청 1회, 참조 이미지 없음.

```text
Use case: stylized-concept. Game sprite asset for an original bright daytime cute Korean farm game. exactly TWO frames in ONE HORIZONTAL ROW in equal square cells: same small wooden farm treasure chest with iron bands and simple golden clasp, first CLOSED, second OPEN with lid fully raised and warm gold inside. Crisp chunky retro pixel art, simple readable silhouette at 16-64 pixels, warm sunny greens golds creams browns, dark navy outline. Entire object fully visible with generous transparent margins. True transparent background. No text, no labels, no cell borders, no blur, no gradients, no floor, no cast shadow, no blood, no extra objects except listed. Keep objects distinct and cheerful. Slight three-quarter top-down view.
```

### `chest_big-source.png`

생성 요청 1회, 참조 이미지 없음.

```text
Use case: stylized-concept. Game sprite asset for an original bright daytime cute Korean farm game. exactly TWO frames in ONE HORIZONTAL ROW in equal square cells: same ornate large golden harvest treasure chest, dark wood and sunflower-shaped gold clasp, first CLOSED, second OPEN with lid fully raised and golden treasure inside. Crisp chunky retro pixel art, simple readable silhouette at 16-64 pixels, warm sunny greens golds creams browns, dark navy outline. Entire object fully visible with generous transparent margins. True transparent background. No text, no labels, no cell borders, no blur, no gradients, no floor, no cast shadow, no blood, no extra objects except listed. Keep objects distinct and cheerful. Slight three-quarter top-down view.
```

### `decor_paddy_1-source.png`

생성 요청 1회, 참조 이미지 없음.

```text
Use case: stylized-concept. Game sprite asset for an original bright daytime cute Korean farm game. one round bundled golden rice straw haystack with loose straw, slight overhead view. Crisp chunky retro pixel art, simple readable silhouette at 16-64 pixels, warm sunny greens golds creams browns, dark navy outline. Entire object fully visible with generous transparent margins. True transparent background. No text, no labels, no cell borders, no blur, no gradients, no floor, no cast shadow, no blood, no extra objects except listed. Keep objects distinct and cheerful. Slight three-quarter top-down view.
```

### `decor_paddy_2-source.png`

생성 요청 1회, 참조 이미지 없음.

```text
Use case: stylized-concept. Game sprite asset for an original bright daytime cute Korean farm game. one wooden rice-field fence corner with green rice shoots beside it, slight overhead view. Crisp chunky retro pixel art, simple readable silhouette at 16-64 pixels, warm sunny greens golds creams browns, dark navy outline. Entire object fully visible with generous transparent margins. True transparent background. No text, no labels, no cell borders, no blur, no gradients, no floor, no cast shadow, no blood, no extra objects except listed. Keep objects distinct and cheerful. Slight three-quarter top-down view.
```

### `decor_orchard_1-source.png`

생성 요청 1회, 참조 이미지 없음.

```text
Use case: stylized-concept. Game sprite asset for an original bright daytime cute Korean farm game. one round compact green apple tree with chunky trunk, several red apples, slight overhead view. Crisp chunky retro pixel art, simple readable silhouette at 16-64 pixels, warm sunny greens golds creams browns, dark navy outline. Entire object fully visible with generous transparent margins. True transparent background. No text, no labels, no cell borders, no blur, no gradients, no floor, no cast shadow, no blood, no extra objects except listed. Keep objects distinct and cheerful. Slight three-quarter top-down view.
```

### `decor_orchard_2-source.png`

생성 요청 1회, 참조 이미지 없음.

```text
Use case: stylized-concept. Game sprite asset for an original bright daytime cute Korean farm game. one small wooden harvest crate filled with red apples, slight overhead view. Crisp chunky retro pixel art, simple readable silhouette at 16-64 pixels, warm sunny greens golds creams browns, dark navy outline. Entire object fully visible with generous transparent margins. True transparent background. No text, no labels, no cell borders, no blur, no gradients, no floor, no cast shadow, no blood, no extra objects except listed. Keep objects distinct and cheerful. Slight three-quarter top-down view.
```

### `decor_greenhouse_1-source.png`

생성 요청 1회, 참조 이미지 없음.

```text
Use case: stylized-concept. Game sprite asset for an original bright daytime cute Korean farm game. one compact small translucent blue white plastic hoop greenhouse, rounded roof, green crops visible inside, slight overhead view. Crisp chunky retro pixel art, simple readable silhouette at 16-64 pixels, warm sunny greens golds creams browns, dark navy outline. Entire object fully visible with generous transparent margins. True transparent background. No text, no labels, no cell borders, no blur, no gradients, no floor, no cast shadow, no blood, no extra objects except listed. Keep objects distinct and cheerful. Slight three-quarter top-down view.
```

### `decor_greenhouse_2-source.png`

생성 요청 1회, 참조 이미지 없음.

```text
Use case: stylized-concept. Game sprite asset for an original bright daytime cute Korean farm game. one stack of clay flower pots and a small coiled green watering hose, slight overhead view. Crisp chunky retro pixel art, simple readable silhouette at 16-64 pixels, warm sunny greens golds creams browns, dark navy outline. Entire object fully visible with generous transparent margins. True transparent background. No text, no labels, no cell borders, no blur, no gradients, no floor, no cast shadow, no blood, no extra objects except listed. Keep objects distinct and cheerful. Slight three-quarter top-down view.
```

### `decor_creek_1-source.png`

생성 요청 1회, 참조 이미지 없음.

```text
Use case: stylized-concept. Game sprite asset for an original bright daytime cute Korean farm game. one cluster of rounded pale gray creek boulders with tiny moss patch, slight overhead view. Crisp chunky retro pixel art, simple readable silhouette at 16-64 pixels, warm sunny greens golds creams browns, dark navy outline. Entire object fully visible with generous transparent margins. True transparent background. No text, no labels, no cell borders, no blur, no gradients, no floor, no cast shadow, no blood, no extra objects except listed. Keep objects distinct and cheerful. Slight three-quarter top-down view.
```

### `decor_creek_2-source.png`

생성 요청 1회, 참조 이미지 없음.

```text
Use case: stylized-concept. Game sprite asset for an original bright daytime cute Korean farm game. one short rustic stone bridge made of gray slabs, visible whole bridge, slight overhead view. Crisp chunky retro pixel art, simple readable silhouette at 16-64 pixels, warm sunny greens golds creams browns, dark navy outline. Entire object fully visible with generous transparent margins. True transparent background. No text, no labels, no cell borders, no blur, no gradients, no floor, no cast shadow, no blood, no extra objects except listed. Keep objects distinct and cheerful. Slight three-quarter top-down view.
```

### `decor_sunflower_1-source.png`

생성 요청 1회, 참조 이미지 없음.

```text
Use case: stylized-concept. Game sprite asset for an original bright daytime cute Korean farm game. one compact cluster of three golden sunflowers with dark brown centers, green stalks and broad leaves, slight overhead view. Crisp chunky retro pixel art, simple readable silhouette at 16-64 pixels, warm sunny greens golds creams browns, dark navy outline. Entire object fully visible with generous transparent margins. True transparent background. No text, no labels, no cell borders, no blur, no gradients, no floor, no cast shadow, no blood, no extra objects except listed. Keep objects distinct and cheerful. Slight three-quarter top-down view.
```

### `decor_sunflower_2-source.png`

생성 요청 1회, 참조 이미지 없음.

```text
Use case: stylized-concept. Game sprite asset for an original bright daytime cute Korean farm game. one low wooden beehive box with two sunflowers beside it, slight overhead view. Crisp chunky retro pixel art, simple readable silhouette at 16-64 pixels, warm sunny greens golds creams browns, dark navy outline. Entire object fully visible with generous transparent margins. True transparent background. No text, no labels, no cell borders, no blur, no gradients, no floor, no cast shadow, no blood, no extra objects except listed. Keep objects distinct and cheerful. Slight three-quarter top-down view.
```

### `icon-source.png`

생성 요청 1회, 참조 이미지 없음.

```text
Use case: stylized-concept. Game sprite asset for an original bright daytime cute Korean farm game. one compact game emblem: a smiling cream hamster holding a silver sickle beside one bright golden sunflower and green rice shoots, no frame, readable at 32x32. Crisp chunky retro pixel art, simple readable silhouette at 16-64 pixels, warm sunny greens golds creams browns, dark navy outline. Entire object fully visible with generous transparent margins. True transparent background. No text, no labels, no cell borders, no blur, no gradients, no floor, no cast shadow, no blood, no extra objects except listed. Keep objects distinct and cheerful. Slight three-quarter top-down view.
```

### `cabinet-source.png`

생성 요청 1회, 참조 이미지 없음.

```text
Use case: stylized-concept. Game sprite asset for an original bright daytime cute Korean farm game. one upright farm themed arcade cabinet for a cozy pixel arcade room, front view with slightly visible right side and top, dark navy outline, green and cream wood panels, golden sunflower marquee with NO LETTERS, screen shows green fields and tiny golden rice seed, simple red joystick and two yellow buttons, compact proportions 64 wide by 80 tall. Base on bottom edge, no shadows, no text. Crisp chunky retro pixel art, simple readable silhouette at 16-64 pixels, warm sunny greens golds creams browns, dark navy outline. Entire object fully visible with generous transparent margins. True transparent background. No text, no labels, no cell borders, no blur, no gradients, no floor, no cast shadow, no blood, no extra objects except listed. Keep objects distinct and cheerful. Match cozy arcade room pixel graphics and clearly show the controls.
```

## 새 무기·보조 그림 추가 (이슈 #306)

내장 `image_gen`으로 최종 원화 6장을 각각 1회 생성하고 모두 첫 원화를 채택했다. 처음 만든 장화는 기존 잰걸음 카드와 헷갈려 밀짚모자로 교체했다. 교체 전 장화 1회를 포함해 추가 생성은 총 7회다. 오리 카드는 걷기 원화의 왼쪽 절반(첫 자세)을 `card_ducks-source.png`로 잘라 재사용하고, 호박 카드는 무기 원화를 그대로 쓴다. 고추·먹구름 번개·밀짚모자·클로버는 각각 카드 전용 원화를 쓴다. 별도 API나 API 키는 사용하지 않았다.

| 파일 | 최종 규격 | 원화 |
|---|---|---|
| `weapon_ducks.png` | 64×32, 32×32 두 장 가로 | `weapon_ducks-source.png` |
| `weapon_pumpkin.png` | 32×32 | `weapon_pumpkin-source.png` |
| `card_ducks.png` | 32×32 | 오리 원화의 첫 자세 |
| `card_pumpkin.png` | 32×32 | 호박 무기 원화 재사용 |
| `card_pepper.png` | 32×32 | `card_pepper-source.png` |
| `card_spark.png` | 32×32 | `card_spark-source.png` |
| `card_hat.png` | 32×32 | `card_hat-source.png` |
| `card_clover.png` | 32×32 | `card_clover-source.png` |

공통 73색·알파 160 기준 이진화·최근접 축소·짙은 남색 `(25,28,44)` 1px 외곽선 처리는 기존과 같다. 오리 두 자세는 공통 배율을 쓰고 바닥선을 맞춘다. 호박은 가운데 정렬한다. 원화가 없는 기존 그림을 덮어쓰지 않도록 `--only`로 새 이름만 굽는다.

```powershell
uv run --no-project --with pillow --with numpy python -I scripts/art/day_field/props.py --only weapon_ducks weapon_pumpkin card_ducks card_pumpkin card_pepper card_spark card_hat card_clover
uv run --no-project --with pillow --with numpy python -I scripts/art/day_field/props.py --check-only
```

새 그림 8개는 합계 5,854바이트다. 소품 전체 검사는 아래와 같이 통과했다. 전체 출력은 `.ai/day-field-art/validation.txt`에 남는다.

```text
PASS 44 files; checked=71824 bytes; directory=140098 bytes / 2097152
```

기존 `card_bees.png`, `card_feet.png`, `weapon_sickle.png`를 직접 열어 보았고, 새 그림 8개와 기존 카드 4개를 나란히 4배 최근접 확대한 `.ai/day-field-art/new-weapons-preview.png`도 직접 열어 확인했다. 흰 오리·호박·고추와 작은 가루 더미·먹구름 번개·빨간 띠의 챙 넓은 밀짚모자·네잎클로버가 32px에서도 구분된다. 오리는 오른쪽을 보고 발 자세가 바뀐다. 기존 카드와 외곽선·색·차지하는 크기가 어울린다. 게임 내 회전·애니메이션과 실제 플레이 확인은 게임 코드 쪽에서 한다.

### `weapon_ducks-source.png` 추가 프롬프트 전문

생성 요청 1회, 참조 이미지 없음.

```text
Use case: stylized-concept. Original cute bright daytime Korean farm game sprite sheet. Exactly TWO walking poses of the same plump WHITE domestic farm DUCK, both facing RIGHT, arranged in ONE horizontal row of equal square cells, fully separate with generous transparent margins. Same body size and baseline. Left pose: left orange webbed foot extended forward and other foot back. Right pose: alternate feet, body slightly tilted in waddling motion. Short orange flat beak, one simple black eye, cream shadows, small folded wing. Crisp chunky retro pixel art, simple bold readable silhouette designed to reduce to 32x32 per cell, dark navy outline, limited sunny cream orange palette, no tiny details. True transparent background, no ground shadow, no scenery, no text, no labels, no grid. Original character, do not resemble any existing game character.
```

### `weapon_pumpkin-source.png` 추가 프롬프트 전문

생성 요청 1회, 참조 이미지 없음.

```text
Use case: stylized-concept. One game sprite asset for an original cheerful daytime Korean farm game: a ROUND ripe orange autumn PUMPKIN, squat spherical silhouette, five broad curved ribs, short green brown stem centered on top, tiny green leaf. Compact centered object designed to rotate around its center in gameplay. Crisp chunky retro pixel art, bold simple shapes readable at 32x32, deep navy outline, warm orange gold highlights and brown shadows, limited palette. Entire pumpkin fully visible, ample transparent margin. True transparent background, no floor, no cast shadow, no face, no text, no grid, no gradients or blur. Do not imitate existing game art.
```

### `card_pepper-source.png` 추가 프롬프트 전문

생성 요청 1회, 참조 이미지 없음.

```text
Use case: stylized-concept. One 32x32 game card icon for an original bright daytime Korean farm game: one vivid RED curved chili PEPPER with short green stem, lying diagonally above a small compact mound of red orange CHILI POWDER beside its tip. Pepper dominates the silhouette, powder visibly a separate little heap. Crisp chunky retro pixel art, very simple bold readable shapes, deep navy outline, limited warm red orange green cream palette. Entire objects fully visible with ample transparent margins. True transparent background, no floor, no cast shadow, no bowl, no text, no grid, no gradients, no blur. Original art, do not resemble any existing game assets.
```

### `card_spark-source.png` 추가 프롬프트 전문

생성 요청 1회, 참조 이미지 없음.

```text
Use case: stylized-concept. One 32x32 game card icon for an original cheerful daytime Korean farm game: a small rounded dark gray blue THUNDERCLOUD with exactly one thick vivid YELLOW zigzag LIGHTNING BOLT falling downward from its center. Cloud occupies upper half, lightning lower half, compact unified silhouette, no face. Crisp chunky retro pixel art, bold simple readable forms at tiny size, deep navy outline, limited gray blue yellow cream palette. Entire object fully visible, ample transparent margin. True transparent background, no rain, no scenery, no text, no grid, no cast shadow, no gradients or blur. Original art, do not imitate existing game assets.
```

### `card_hat-source.png` 추가 프롬프트 전문

생성 요청 1회, 참조 이미지 없음.

```text
Use case: stylized-concept. One 32x32 game card icon for an original cheerful bright daytime Korean farm game: a farmer's golden STRAW HAT with a very WIDE rounded brim, low rounded woven crown, and a clearly visible RED ribbon band around the crown. Slight three-quarter view from above so the broad brim and red band are both visible. Hat alone, compact centered silhouette, no head. Crisp chunky retro pixel art, simple bold shapes readable at tiny size, deep navy outline, limited sunny straw gold cream brown and red palette. Entire hat fully visible, generous transparent margins. True transparent background, no scenery, no text, no grid, no cast shadow, no gradients, no blur. Original design, do not imitate existing game assets.
```

### `card_clover-source.png` 추가 프롬프트 전문

생성 요청 1회, 참조 이미지 없음.

```text
Use case: stylized-concept. One 32x32 game card icon for an original cheerful bright daytime Korean farm game: one fresh green FOUR LEAF CLOVER seen from above, exactly four broad rounded heart-shaped leaflets arranged as a cross around one center, short curved green stem extending down right. Clear gaps between all four leaf lobes, easy to count. Crisp chunky retro pixel art, bold simple silhouette readable at tiny size, deep navy outline, limited sunny greens and pale cream highlights. Entire clover fully visible with ample transparent margins. True transparent background, no pot, no ground, no extra leaves, no text, no grid, no cast shadow, no gradients, no blur. Original art, do not imitate existing game assets.
```
