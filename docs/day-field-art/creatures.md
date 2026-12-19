# 낮의 들판 — 적·보스 그림 제작 기록

내장 `image_gen`으로 원화를 생성하고 Pillow·NumPy로 후처리했다. 생성은 적 6종과 보스 3종 각각 1회, 총 9회이며 모두 첫 원화를 채택했다. 원화는 `.ai/day-field-art/<이름>-source.png`에만 두고 커밋하지 않는다.

## 재현

```powershell
uv run --no-project --with pillow --with numpy python -I scripts/art/day_field/creatures.py
uv run --no-project --with pillow --with numpy python -I scripts/art/day_field/creatures.py --check-only
# 소품과 바닥도 만든 뒤 전체 검사 및 2배 확인용 모음
uv run --no-project --with pillow --with numpy python -I scripts/art/day_field/creatures.py --check-only --all
```

새 환경에서 다시 만들려면 아래 프롬프트로 내장 도구를 호출하고, 생성된 PNG를 대응하는 `.ai/day-field-art/<이름>-source.png`에 복사한다. 생성 모델 출력은 비결정적이므로 같은 원화를 보관해야 같은 최종 PNG가 재현된다. 별도 API 호출이나 API 키는 쓰지 않았다.

## 후처리

- 원화의 가로 5칸을 읽고 실제 알파 160 이상만 남긴다. 배경색 키를 사용하지 않는다.
- 각 칸의 투명 여백을 걷고 캐릭터별 모든 프레임에 같은 배율을 적용한다. 종횡비를 유지하고 최근접으로 축소해 중앙에 놓는다.
- 전체 납품 파일이 `creatures.py`의 공통 73색 팔레트를 쓴다. 디더링 없이 색을 줄이고 최종 크기에서 `(25,28,44)`의 1px 짙은 외곽선을 추가한다.
- 적은 32×32 다섯 장, 보스는 96×96 다섯 장을 가로로 붙인다. 피격은 각각 마지막 프레임이다. 보스 0·1번은 걷기, 2·3번은 공격이다.
- 피격 자세의 느낌표·작은 충격 조각은 원화에 포함된 장식으로 남겼다. 별도 전투 이펙트는 화면에서 그린다.

## 검사와 직접 확인

적·보스 9개 PNG는 합계 75,149바이트다. 크기·프레임 수·빈 프레임 없음·알파 0/255·공통 팔레트·5프레임 중복 없음 검사를 통과했다. `.ai/day-field-art/preview-creatures.png`의 2배 최근접 모음을 직접 열어 각 종의 실루엣, 오른쪽 방향, 걷기와 공격·피격 구분을 확인했다. 전체 납품 검사 기록은 `.ai/day-field-art/validation.txt`, 전체 모음은 `preview.png`, 보스 전체 2배 모음은 `preview-bosses.png`로 만든다.

## 보스 분할선 조각 정리

원화를 다시 생성하지 않고 기존 원화를 후처리했다. 알파 160 이상인 픽셀을 8방향 연결 성분으로 나눈 뒤, 원화 칸의 가장자리에 닿고 가장 큰 본체 성분의 12%보다 작은 조각을 제거한다. 본체와 연결된 부분이나 칸 안쪽의 떨어진 이펙트는 남긴다. 네 번째 공격 자세의 까마귀 깃털·장수풍뎅이 금빛 공격선은 직접 확인한 예외로, 오른쪽 경계에 닿으며 가로가 세로의 1.5배보다 긴 성분을 보존한다.

까마귀 대장 10개, 왕두꺼비 4개, 장수풍뎅이 5개, 합계 19개의 작은 경계 조각을 제거했고, 위 예외로 이펙트 3개를 보존했다. 프레임별 제거 면적·위치와 보존 이펙트는 `.ai/day-field-art/<이름>-cleanup.json`에 남긴다. 적 6종은 같은 기준으로 검사해 제거할 조각이 없었고 재생성 전후 파일이 바이트 단위로 동일했다.

적·보스 45프레임 모두 최종 프레임 가장자리 1px 띠의 불투명 픽셀이 0개인지 검사하며 출력에 `edge1px=empty`를 남긴다. 일부러 가장자리 픽셀을 넣은 별도 임시 그림이 이 검사에서 거부되는 것도 확인했다. 새 `preview-bosses.png`를 직접 열어 보라색 세로 조각·두꺼비 왼쪽 줄·장수풍뎅이 아래 점이 사라지고 공격선·깃털·피격 표시가 남은 것을 확인했다. 전체 최종 PNG는 50개, 144,952바이트이고 모두 PASS다.

## 남는 한계

원화의 다섯 자세는 독립 생성되어 몸통 픽셀이 완전히 고정되지 않는다. 공통 배율과 중앙 정렬을 적용했지만 걷는 동안 약간의 크기 변화가 남는다. 32px 적에서는 다리와 더듬이가 작은 색 덩어리로 합쳐진다. 보스는 96px라 공격 자세와 표정이 더 선명하다. 짙은 외곽선과 밝은 색으로 바닥과 구분되도록 했고 피·잔혹한 표현은 없다.

## 최종 프롬프트 전문

### `enemy_aphid.png`

생성 요청 1회, 참조 이미지 없음.

```text
Use case: stylized-concept. Create one original cute farm pest APHID sprite sheet for a bright daytime Korean farm top-down survivor game. Slight three-quarter overhead view, facing RIGHT in every pose. Exactly FIVE separate equal square cells in ONE horizontal row, same creature size and baseline, generous transparent margins. Frames 1-4 walking loop with visibly changing six legs and bobbing antennae; frame 5 recoiling hit pose, no blood. Round lime green pear-shaped tiny aphid, cream belly, big playful black eyes, tiny antennae and feet. Crisp chunky retro pixel art, limited warm sunny palette, dark navy outline, no gradients or blur. True transparent background. No labels, text, grids, shadows, scenery, extra characters. Designed to reduce to 32x32 per frame. No reference to existing game characters.
```

### `enemy_hopper.png`

생성 요청 1회, 참조 이미지 없음.

```text
Use case: stylized-concept. Original cute daytime Korean farm game retro pixel art. Bright warm sunny palette, chunky readable pixels, dark navy outlines. Slight three-quarter TOP DOWN view, facing RIGHT. Exactly FIVE equal square cells in ONE HORIZONTAL ROW, consistent body size and center, ample margins, true transparent background. No text, no cell borders, no scenery, no shadow, no blood. Subject: lime green grasshopper with springy large hind legs, orange cheek, big playful eyes. Frames left to right: 1-4 distinct walking or flying loop with changing limbs, 5 recoiling hit pose. Designed to reduce to 32x32 per cell.
```

### `enemy_caterpillar.png`

생성 요청 1회, 참조 이미지 없음.

```text
Use case: stylized-concept. Original cute daytime Korean farm game retro pixel art. Bright warm sunny palette, chunky readable pixels, dark navy outlines. Slight three-quarter TOP DOWN view, facing RIGHT. Exactly FIVE equal square cells in ONE HORIZONTAL ROW, consistent body size and center, ample margins, true transparent background. No text, no cell borders, no scenery, no shadow, no blood. Subject: fuzzy brown and orange caterpillar with round body segments, tiny many feet, comical eyebrows. Frames left to right: 1-4 distinct walking or flying loop with changing limbs, 5 recoiling hit pose. Designed to reduce to 32x32 per cell.
```

### `enemy_mouse.png`

생성 요청 1회, 참조 이미지 없음.

```text
Use case: stylized-concept. Original cute daytime Korean farm game retro pixel art. Bright warm sunny palette, chunky readable pixels, dark navy outlines. Slight three-quarter TOP DOWN view, facing RIGHT. Exactly FIVE equal square cells in ONE HORIZONTAL ROW, consistent body size and center, ample margins, true transparent background. No text, no cell borders, no scenery, no shadow, no blood. Subject: small warm gray field mouse, round pink ears, curved thin tail, cream belly, cheerful eyes. Frames left to right: 1-4 distinct walking or flying loop with changing limbs, 5 recoiling hit pose. Designed to reduce to 32x32 per cell.
```

### `enemy_crow.png`

생성 요청 1회, 참조 이미지 없음.

```text
Use case: stylized-concept. Original cute daytime Korean farm game retro pixel art. Bright warm sunny palette, chunky readable pixels, dark navy outlines. Slight three-quarter TOP DOWN view, facing RIGHT. Exactly FIVE equal square cells in ONE HORIZONTAL ROW, consistent body size and center, ample margins, true transparent background. No text, no cell borders, no scenery, no shadow, no blood. Subject: small black purple crow in flight, yellow beak, cheeky eyes, clear wings. Frames left to right: 1-4 distinct walking or flying loop with changing limbs, 5 recoiling hit pose. Designed to reduce to 32x32 per cell.
```

### `enemy_boar.png`

생성 요청 1회, 참조 이미지 없음.

```text
Use case: stylized-concept. Original cute daytime Korean farm game retro pixel art. Bright warm sunny palette, chunky readable pixels, dark navy outlines. Slight three-quarter TOP DOWN view, facing RIGHT. Exactly FIVE equal square cells in ONE HORIZONTAL ROW, consistent body size and center, ample margins, true transparent background. No text, no cell borders, no scenery, no shadow, no blood. Subject: round chestnut brown wild boar, short cream tusks, bristly mohawk, rosy snout, determined cute eyes. Frames left to right: 1-4 distinct walking or flying loop with changing limbs, 5 recoiling hit pose. Designed to reduce to 32x32 per cell.
```

### `boss_crow_king.png`

생성 요청 1회, 참조 이미지 없음.

```text
Use case: stylized-concept. Original cute daytime Korean farm game retro pixel art. Bright warm sunny palette, chunky readable pixels, dark navy outlines. Slight three-quarter TOP DOWN view, facing RIGHT. Exactly FIVE equal square cells in ONE HORIZONTAL ROW, consistent body size and center, ample margins, true transparent background. No text, no cell borders, no scenery, no shadow, no blood. Subject: large majestic funny black purple CROW KING wearing tiny straw crown and red farm scarf, broad expressive feather wings and gold beak. Frames left to right: 1 walking idle, 2 alternate walking pose, 3 attack windup, 4 strong attack release, 5 recoil hit pose. Designed to reduce to 96x96 per cell.
```

### `boss_toad.png`

생성 요청 1회, 참조 이미지 없음.

```text
Use case: stylized-concept. Original cute daytime Korean farm game retro pixel art. Bright warm sunny palette, chunky readable pixels, dark navy outlines. Slight three-quarter TOP DOWN view, facing RIGHT. Exactly FIVE equal square cells in ONE HORIZONTAL ROW, consistent body size and center, ample margins, true transparent background. No text, no cell borders, no scenery, no shadow, no blood. Subject: huge round olive golden TOAD KING with warty back, cream chin, orange eyes and tiny leaf on head, squat and friendly comical. Frames left to right: 1 walking idle, 2 alternate walking pose, 3 attack windup, 4 strong attack release, 5 recoil hit pose. Designed to reduce to 96x96 per cell.
```

### `boss_beetle.png`

생성 요청 1회, 참조 이미지 없음.

```text
Use case: stylized-concept. Original cute daytime Korean farm game retro pixel art. Bright warm sunny palette, chunky readable pixels, dark navy outlines. Slight three-quarter TOP DOWN view, facing RIGHT. Exactly FIVE equal square cells in ONE HORIZONTAL ROW, consistent body size and center, ample margins, true transparent background. No text, no cell borders, no scenery, no shadow, no blood. Subject: huge glossy chestnut RHINOCEROS BEETLE with impressive curved horn, dark blue wing cases and six stubby legs, cute eyes. Frames left to right: 1 walking idle, 2 alternate walking pose, 3 attack windup, 4 strong attack release, 5 recoil hit pose. Designed to reduce to 96x96 per cell.
```
