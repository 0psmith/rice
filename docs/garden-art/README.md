# 또르르 텃밭 — 그림 제작 기록

이슈 #309. 원화 14장은 Codex 의 내장 `image_gen` 으로 만들고, `scripts/art/garden/sprites.py`(Pillow·NumPy)가 게임 크기로 다듬는다. 돌(`stone.png`)은 같은 스크립트가 코드로 굽는다. 원화는 `.ai/garden-art/raw/` 에만 두고 커밋하지 않는다(생성은 비결정적이라 같은 그림을 다시 얻으려면 원화를 보관해야 함).

```powershell
uv run --no-project --with pillow --with numpy python -I scripts/art/garden/sprites.py          # 굽기 + 검사 + .ai/garden-art/lineup.png
uv run --no-project --with pillow --with numpy python -I scripts/art/garden/sprites.py --check  # 검사만 (원화 없이)
```

| 그림 | 크기 | 쓰임 |
|---|---|---|
| 작물 11종 `<이름>.png` | 판정 지름의 두 배(36~312px) | 무늬만 있는 원. 빛과 외곽선은 게임이 얹음 |
| `scene.png` | 480×400 | 배경. 앞의 작물보다 튀지 않게 조금 옅게 |
| `stone.png` | 60×60 | 돌멩이 밭의 돌 |
| `cabinet.png`·`icon.png` | 64×80·32×32 | 오락실 맵의 게임기, 목록 아이콘. 1px 남색 외곽선 |

## 도는 그림

작물은 굴러가면 그림도 돈다(주인 결정 2026-12-23). 작은 도트 그림을 그대로 돌리면 도트가 깨지므로 두 배 크기 원본을 `ui/windows/arcade/garden.py` 의 `baked` 가 32 각도로 돌려 줄인다. 빛까지 돌면 이상해서 **무늬만 돌고 빛은 늘 왼쪽 위**에 있다. 그래서 원화에는 방향 있는 빛을 넣지 않는다. 텃밭 틀·짚 바닥·안내판은 파일 없이 화면 코드가 그린다.

작물 크기(`core/balance/garden.py` 의 `RADII`)를 바꾸면 `sprites.py` 의 `CROPS` 도 바꾸고 다시 굽는다(`tests/test_garden_ui.py` 의 `ArtTest` 가 확인).

# 원화 생성 기록 (Codex 작성)

내장 `image_gen`만 사용했다. API 키·외부 서비스·저장소 코드 수정·커밋·push는 하지 않았다. 원화는 생성 결과를 그대로 복사했으며, 축소·팔레트·외곽선·광원 후처리는 하지 않았다. `raw/lineup.png`만 요청에 따라 Pillow로 실제 지름 비교용으로 만들었다.

첫 생성 도중 코디네이터의 방향 보정이 도착하여 진행 중이던 호출이 중단됐다. 생성 요청 횟수는 완료 여부와 관계없이 도구에 제출한 횟수 기준이다. 작물은 배·호박 각 3회, 나머지 각 2회, 게임기·아이콘·배경도 중단된 첫 요청을 포함해 각 2회다. 배·호박은 세 번째 요청, 복숭아는 첫 번째 요청, 나머지는 두 번째 요청 결과를 채택했다.

작물 수정 방향: 5~8단계의 실제 작물 색과 결, 무의미한 큰 얼룩 제거, 사방 가장자리 대칭 명암 허용, 한쪽 광원 금지. 큰 다섯 작물은 한 변 약 150칸의 도트 밀도를 요청했다. 실제 원화의 색 수와 도트 크기는 생성 특성상 엄격히 고정되지 않는다.

게임기 참고 이미지: `resources/arcade/day_field/cabinet.png`, `night_farm/cabinet.png`, `whack/cabinet.png`, `word_rain/cabinet.png` 네 장을 직접 열고 `referenced_image_paths`로 전달했다.

## 파일 목록

| 파일 | 원화 크기 | 바이트 | 알파 최솟값/최댓값 |
|---|---:|---:|---:|
| raw/blueberry.png | 1254×1254 | 1246108 | 0/255 |
| raw/chestnut.png | 1254×1254 | 1058708 | 0/255 |
| raw/strawberry.png | 1254×1254 | 1170130 | 0/255 |
| raw/tangerine.png | 1254×1254 | 1226609 | 0/255 |
| raw/persimmon.png | 1254×1254 | 1249558 | 0/255 |
| raw/apple.png | 1254×1254 | 1349366 | 0/255 |
| raw/pear.png | 1254×1254 | 1285790 | 0/255 |
| raw/oriental_melon.png | 1254×1254 | 1299971 | 0/255 |
| raw/peach.png | 1254×1254 | 1302326 | 0/255 |
| raw/watermelon.png | 1254×1254 | 1686531 | 0/255 |
| raw/pumpkin.png | 1254×1254 | 1494675 | 0/255 |
| raw/cabinet.png | 1122×1402 | 1026583 | 0/255 |
| raw/icon.png | 1254×1254 | 413507 | 0/255 |
| raw/scene.png | 1374×1145 | 1762763 | 255/255 |
| raw/lineup.png | 952×180 | 173905 | 255/255 |

모든 채택 원화를 `view_image`로 직접 열어 확인했다. 작물 11종은 요청된 지름 18·26·34·42·52·64·78·94·112·132·156px로 한 줄에 배열하여 구별 여부를 확인했다. 비교 그림에서는 알파 128 이상 본체 영역을 잘라 각 지름에 맞춰 최근접 축소했다. 따라서 캔버스 여백 차이가 작물 지름 비교에 영향을 주지 않는다.

원화의 바깥 윤곽은 거의 원이지만 수학적으로 완전한 원은 아니다. 모든 작물의 가로·세로 본체 크기는 2% 안팎 차이이며, 최종 물리 원에 맞추는 작업은 코디네이터가 한다. 투명 PNG에는 생성 도구가 남긴 반투명 가장자리와 미세한 잔점이 있을 수 있다. 5~8단계 색은 프롬프트 지침이며 실제 원화의 색 수는 훨씬 많다.

## blueberry.png

생성 요청 2회, 2차 채택.

채택 이유: 남보라 바탕·하늘빛 분가루·큰 별 자국으로 첫 장의 어두운 위장 무늬를 개선했다. 원형 윤곽과 원 안의 자국이 유지된다.

남은 문제: 분가루가 왼쪽에 조금 더 모여 있으며, 18px에서는 세밀한 분가루가 작은 색 덩어리로 합쳐진다. 엄격한 5~8색 양자화는 하지 않았다.

### 1차 실제 프롬프트 전문

```text
Use case: stylized-concept. Create ONE original blueberry sprite for a Korean rolling fruit-merging puzzle. Square canvas, genuine transparent background. A single perfectly round plump blueberry, exact circular silhouette centered and filling 89% of canvas width and height. Its dark blue and indigo skin has a large simple five-point blossom scar offset toward upper left, contained completely INSIDE the circle. Crisp premium pixel-art aesthetic with large clean discrete color clusters, sparse simple readable pattern for final 18-pixel diameter. FLAT ALBEDO TEXTURE ONLY: uniformly lit local colors, no directional illumination, no highlight, no shine, no reflected light, no bright side or dark side, no shading gradient, no cast or contact shadow. Pattern colors evenly distributed over the whole disk. Keep the complete circle uncut, no appendage outside circle. No face, text, ground, border, extra objects, blur, glossy render or imitation of existing game characters.
```

### 2차 실제 프롬프트 전문

`transparent_background=true`

```text
Use case: stylized-concept. Create ONE original crop sprite for a Korean rolling fruit-merging puzzle. Square canvas, genuine transparent background. A single plump ball with a nearly PERFECT CIRCULAR SILHOUETTE centered, filling 88% of BOTH canvas dimensions. All stems and leaves drawn ON the ball completely inside its circle, no protrusions, indentation or clipping. Premium refined pixel art with crisp discrete color clusters. Use a rich balanced palette of 5-8 LOCAL COLOR VALUES and realistic recognizable crop-specific texture, no meaningless large camouflage patches. Subtle symmetrical darkening equally around ALL edges is allowed for round volume. Absolutely NO directional lighting, unilateral shadow, bright highlight, gloss, reflected light, ground or cast shadow. No faces, letters, blur, extra objects or existing game characters. Moderate simple pixel density for final 18px. A brighter INDIGO-PURPLE blueberry with pale SKY BLUE natural powder bloom on its skin, and ONE large clearly readable star-shaped blossom scar offset upper-left, fully contained inside circle. Powder bloom is delicate natural fine mottling, never big camouflage blobs. Rich midtones, not dark navy overall.
```

## chestnut.png

생성 요청 2회, 2차 채택.

채택 이유: 둥근 갈색 껍질과 한쪽의 황갈색 밑면, 껍질 결로 밤이 읽힌다. 뾰족한 끝이나 바닥 그림자가 없다.

남은 문제: 결이 26px에서는 많이 합쳐진다. 원형 윤곽은 픽셀 계단으로 약간 불규칙하다.

### 1차 실제 프롬프트 전문

```text
Use case: stylized-concept. Create ONE original crop sprite for a Korean rolling fruit-merging puzzle. Square canvas with genuine transparent background. A single plump ball with a nearly PERFECT CIRCULAR SILHOUETTE centered, filling 89% of both canvas dimensions. All leaves and stems drawn ON the ball, completely contained inside its circular perimeter; no protrusions or indentation. Premium crisp pixel-art aesthetic, clean hard-edged color clusters and organized rich surface patterns. FLAT ALBEDO TEXTURE ONLY, uniform omnidirectional illumination: no highlights, shine, reflected light, side shadows, directional shading, gradient, cast shadow or contact shadow. No bright-side/dark-side division; surface texture and local colors only. Surface markings offset upper-left help show rotation. Full object uncut. No face, text, ground, extra objects, blur, gloss, existing game characters. Subject: a round chestnut, warm deep reddish brown shell with a broad simple tan rough basal patch offset lower-right and a few bold curved grain strokes. NO pointed tip: circular chestnut ball. Few large simple clusters so it reads at final 26px diameter.
```

### 2차 실제 프롬프트 전문

`transparent_background=true`

```text
Use case: stylized-concept. Create ONE original crop sprite for a Korean rolling fruit-merging puzzle. Square canvas, genuine transparent background. A single plump ball with a nearly PERFECT CIRCULAR SILHOUETTE centered, filling 88% of BOTH canvas dimensions. All stems and leaves drawn ON the ball completely inside its circle, no protrusions, indentation or clipping. Premium refined pixel art with crisp discrete color clusters. Use a rich balanced palette of 5-8 LOCAL COLOR VALUES and realistic recognizable crop-specific texture, no meaningless large camouflage patches. Subtle symmetrical darkening equally around ALL edges is allowed for round volume. Absolutely NO directional lighting, unilateral shadow, bright highlight, gloss, reflected light, ground or cast shadow. No faces, letters, blur, extra objects or existing game characters. Moderate simple pixel density for final 26px. Perfectly round CHESTNUT, warm reddish-brown shell with fine natural curved grain, one broad tan rough basal patch toward lower-right. No pointed tip. Use 5-8 warm browns without highlight streaks.
```

## strawberry.png

생성 요청 2회, 2차 채택.

채택 이유: 분홍 빨강·크림 씨·큰 잎 왕관을 갖추고 원 안에 모든 잎이 들어간다. 진홍 세로 결 사과와 구별된다.

남은 문제: 34px에서는 일부 씨와 잎맥이 합쳐지므로 최종 축소 때 큰 씨를 남기는 편이 좋다.

### 1차 실제 프롬프트 전문

```text
Use case: stylized-concept. Create ONE original crop sprite for a Korean rolling fruit-merging puzzle. Square canvas with genuine transparent background. A single plump ball with a nearly PERFECT CIRCULAR SILHOUETTE centered, filling 89% of both canvas dimensions. All leaves and stems drawn ON the ball, completely contained inside its circular perimeter; no protrusions or indentation. Premium crisp pixel-art aesthetic, clean hard-edged color clusters and organized rich surface patterns. FLAT ALBEDO TEXTURE ONLY, uniform omnidirectional illumination: no highlights, shine, reflected light, side shadows, directional shading, gradient, cast shadow or contact shadow. No bright-side/dark-side division; surface texture and local colors only. Surface markings offset upper-left help show rotation. Full object uncut. No face, text, ground, extra objects, blur, gloss, existing game characters. Subject: an unusually round spherical STRAWBERRY, pinkish red body with bold sparse cream-colored seeds, a large green leafy crown drawn flat ON its upper-left surface, INSIDE the circular contour. No tapered bottom. Very distinct from an apple: bright pink-red, cream seeds everywhere, broad leaf crown. Simple large markings for final 34px diameter.
```

### 2차 실제 프롬프트 전문

`transparent_background=true`

```text
Use case: stylized-concept. Create ONE original crop sprite for a Korean rolling fruit-merging puzzle. Square canvas, genuine transparent background. A single plump ball with a nearly PERFECT CIRCULAR SILHOUETTE centered, filling 88% of BOTH canvas dimensions. All stems and leaves drawn ON the ball completely inside its circle, no protrusions, indentation or clipping. Premium refined pixel art with crisp discrete color clusters. Use a rich balanced palette of 5-8 LOCAL COLOR VALUES and realistic recognizable crop-specific texture, no meaningless large camouflage patches. Subtle symmetrical darkening equally around ALL edges is allowed for round volume. Absolutely NO directional lighting, unilateral shadow, bright highlight, gloss, reflected light, ground or cast shadow. No faces, letters, blur, extra objects or existing game characters. Simple bold texture for final 34px. Perfectly ROUND strawberry ball, bright pink-red skin with evenly spaced cream-colored seeds and a large leafy green crown fully contained ON the upper-left face. No tapered bottom. Five to eight rich colors; no white glossy shine. Obviously strawberry, not apple.
```

## tangerine.png

생성 요청 2회, 2차 채택.

채택 이유: 밝은 노란 주황, 작은 초록 꼭지와 고르게 퍼진 껍질 구멍이 감과 뚜렷이 구별된다.

남은 문제: 피부 결에 미세한 밝기 변화와 반투명 가장자리 잔점이 남는다. 강한 반사광은 없지만 완전히 수학적인 무방향 색은 아니다.

### 1차 실제 프롬프트 전문

```text
Use case: stylized-concept. Create ONE original crop sprite for a Korean rolling fruit-merging puzzle. Square canvas with genuine transparent background. A single plump ball with a nearly PERFECT CIRCULAR SILHOUETTE centered, filling 89% of both canvas dimensions. All leaves and stems drawn ON the ball, completely contained inside its circular perimeter; no protrusions or indentation. Premium crisp pixel-art aesthetic, clean hard-edged color clusters and organized rich surface patterns. FLAT ALBEDO TEXTURE ONLY, uniform omnidirectional illumination: no highlights, shine, reflected light, side shadows, directional shading, gradient, cast shadow or contact shadow. No bright-side/dark-side division; surface texture and local colors only. Surface markings offset upper-left help show rotation. Full object uncut. No face, text, ground, extra objects, blur, gloss, existing game characters. Subject: a perfectly round TANGERINE, bright yellow-orange peel with simple coarse dimple marks evenly spread across surface and a tiny green stem button offset upper-left completely inside circle. Clearly yellow-orange NOT dark red-orange persimmon. Few large marks, no large leaf calyx, final 42px diameter.
```

### 2차 실제 프롬프트 전문

`transparent_background=true`

```text
Use case: stylized-concept. Create ONE original crop sprite for a Korean rolling fruit-merging puzzle. Square canvas, genuine transparent background. A single plump ball with a nearly PERFECT CIRCULAR SILHOUETTE centered, filling 88% of BOTH canvas dimensions. All stems and leaves drawn ON the ball completely inside its circle, no protrusions, indentation or clipping. Premium refined pixel art with crisp discrete color clusters. Use a rich balanced palette of 5-8 LOCAL COLOR VALUES and realistic recognizable crop-specific texture, no meaningless large camouflage patches. Subtle symmetrical darkening equally around ALL edges is allowed for round volume. Absolutely NO directional lighting, unilateral shadow, bright highlight, gloss, reflected light, ground or cast shadow. No faces, letters, blur, extra objects or existing game characters. Simple bold texture for final 42px. Perfectly round TANGERINE, bright yellow-orange peel with realistic evenly spread coarse small dimples and a tiny green stem button offset upper-left inside circle. Clearly lighter and yellower than a persimmon, no large leafy calyx. Five to eight local colors, subtle radial volume only.
```

## persimmon.png

생성 요청 2회, 2차 채택.

채택 이유: 짙은 붉은 주황의 매끈한 껍질과 큰 네 갈래 꼭지잎을 갖춰 귤과 구별된다.

남은 문제: 윤곽 크기는 상한에 가깝고 가장자리 명암이 완벽한 방사 대칭은 아니다.

### 1차 실제 프롬프트 전문

```text
Use case: stylized-concept. Create ONE original crop sprite for a Korean rolling fruit-merging puzzle. Square canvas with genuine transparent background. A single plump ball with a nearly PERFECT CIRCULAR SILHOUETTE centered, filling 89% of both canvas dimensions. All leaves and stems drawn ON the ball, completely contained inside its circular perimeter; no protrusions or indentation. Premium crisp pixel-art aesthetic, clean hard-edged color clusters and organized rich surface patterns. FLAT ALBEDO TEXTURE ONLY, uniform omnidirectional illumination: no highlights, shine, reflected light, side shadows, directional shading, gradient, cast shadow or contact shadow. No bright-side/dark-side division; surface texture and local colors only. Surface markings offset upper-left help show rotation. Full object uncut. No face, text, ground, extra objects, blur, gloss, existing game characters. Subject: perfectly round sweet PERSIMMON, deep saturated reddish-orange smooth skin with subtle broad organic surface markings evenly distributed, a LARGE FOUR-LOBED dark green leafy calyx offset upper-left entirely INSIDE the disk. Very clearly different from yellow-orange tangerine: deeper red orange, smooth skin, large four-leaf calyx. Final 52px diameter.
```

### 2차 실제 프롬프트 전문

`transparent_background=true`

```text
Use case: stylized-concept. Create ONE original crop sprite for a Korean rolling fruit-merging puzzle. Square canvas, genuine transparent background. A single plump ball with a nearly PERFECT CIRCULAR SILHOUETTE centered, filling 88% of BOTH canvas dimensions. All stems and leaves drawn ON the ball completely inside its circle, no protrusions, indentation or clipping. Premium refined pixel art with crisp discrete color clusters. Use a rich balanced palette of 5-8 LOCAL COLOR VALUES and realistic recognizable crop-specific texture, no meaningless large camouflage patches. Subtle symmetrical darkening equally around ALL edges is allowed for round volume. Absolutely NO directional lighting, unilateral shadow, bright highlight, gloss, reflected light, ground or cast shadow. No faces, letters, blur, extra objects or existing game characters. Final 52px. Perfectly round sweet PERSIMMON, deep REDDISH ORANGE smooth peel, subtle natural delicate skin grain, a LARGE FOUR-LOBED dark-green calyx offset upper-left fully inside circle. Smooth red-orange body, not mottled, no large blotches. Visibly different from bright yellow-orange dimpled tangerine.
```

## apple.png

생성 요청 2회, 2차 채택.

채택 이유: 진홍색 세로 결, 갈색 꼭지와 한 장의 잎을 갖춰 딸기와 구별되며 외곽에 사과의 움푹한 홈을 만들지 않았다.

남은 문제: 중간 결이 조금 밝게 보이며 작은 점이 남는다. 색 수와 명암은 후처리에서 정리할 수 있다.

### 1차 실제 프롬프트 전문

```text
Use case: stylized-concept. Create ONE original crop sprite for a Korean rolling fruit-merging puzzle. Square canvas with genuine transparent background. A single plump ball with a nearly PERFECT CIRCULAR SILHOUETTE centered, filling 89% of both canvas dimensions. All leaves and stems drawn ON the ball, completely contained inside its circular perimeter; no protrusions or indentation. Premium crisp pixel-art aesthetic, clean hard-edged color clusters and organized rich surface patterns. FLAT ALBEDO TEXTURE ONLY, uniform omnidirectional illumination: no highlights, shine, reflected light, side shadows, directional shading, gradient, cast shadow or contact shadow. No bright-side/dark-side division; surface texture and local colors only. Surface markings offset upper-left help show rotation. Full object uncut. No face, text, ground, extra objects, blur, gloss, existing game characters. Subject: perfectly circular RED APPLE, rich dark crimson skin with organized subtle vertical red grain lines, one short brown stalk and ONE dark green leaf painted on upper-left face INSIDE perimeter. No top cleft, round ball outline. Distinct from strawberry: dark crimson, fine vertical grain, no cream seeds and no leaf crown. Final 64px diameter.
```

### 2차 실제 프롬프트 전문

`transparent_background=true`

```text
Use case: stylized-concept. Create ONE original crop sprite for a Korean rolling fruit-merging puzzle. Square canvas, genuine transparent background. A single plump ball with a nearly PERFECT CIRCULAR SILHOUETTE centered, filling 88% of BOTH canvas dimensions. All stems and leaves drawn ON the ball completely inside its circle, no protrusions, indentation or clipping. Premium refined pixel art with crisp discrete color clusters. Use a rich balanced palette of 5-8 LOCAL COLOR VALUES and realistic recognizable crop-specific texture, no meaningless large camouflage patches. Subtle symmetrical darkening equally around ALL edges is allowed for round volume. Absolutely NO directional lighting, unilateral shadow, bright highlight, gloss, reflected light, ground or cast shadow. No faces, letters, blur, extra objects or existing game characters. Final 64px. Perfectly round RED APPLE, rich dark CRIMSON skin with natural fine vertical red grain and tiny lenticel freckles, short brown stalk and ONE green leaf offset upper-left fully inside circle. No top cleft, no cream strawberry seeds. Five to eight local colors, recognizable rich apple skin.
```

## pear.png

생성 요청 3회, 3차 채택. 2차 대안은 `raw/pear-round2.png`에 보존했다.

채택 이유: 목이 없는 원형 한국 배이며 황갈색 껍질과 조밀한 점, 잎맥이 상세하다.

남은 문제: 여백 보정을 위해 3차 생성했다. 3차의 알파 128 이상 본체는 약 82.3%로 요청한 85~92%보다 작다. 최대 3회에 도달하여 이를 남은 한계로 기록한다. 2차 대안은 약 94%이며 별도 보존했다.

### 1차 실제 프롬프트 전문

```text
Use case: stylized-concept. Create ONE original crop sprite for a Korean rolling fruit-merging puzzle. Square canvas with genuine transparent background. A single plump ball with a nearly PERFECT CIRCULAR SILHOUETTE centered, filling 89% of both canvas dimensions. All leaves and stems drawn ON the ball, completely contained inside its circular perimeter; no protrusions or indentation. Premium crisp pixel-art aesthetic, clean hard-edged color clusters and organized rich surface patterns. FLAT ALBEDO TEXTURE ONLY, uniform omnidirectional illumination: no highlights, shine, reflected light, side shadows, directional shading, gradient, cast shadow or contact shadow. No bright-side/dark-side division; surface texture and local colors only. Surface markings offset upper-left help show rotation. Full object uncut. No face, text, ground, extra objects, blur, gloss, existing game characters. Subject: perfectly spherical KOREAN ASIAN PEAR (not European pear), golden tan ochre brown skin with organized tiny russet freckles evenly spread, a short brown stalk and one small olive-green leaf on upper-left surface INSIDE circular perimeter. Round squat Asian pear ball, no neck or tapered top. Final 78px diameter.
```

### 2차 실제 프롬프트 전문

`transparent_background=true`

```text
Use case: stylized-concept. Create ONE original crop sprite for a Korean rolling fruit-merging puzzle. Square canvas, genuine transparent background. A single plump ball with a nearly PERFECT CIRCULAR SILHOUETTE centered, filling 88% of BOTH canvas dimensions. All stems and leaves drawn ON the ball completely inside its circle, no protrusions, indentation or clipping. Premium refined pixel art with crisp discrete color clusters. Use a rich balanced palette of 5-8 LOCAL COLOR VALUES and realistic recognizable crop-specific texture, no meaningless large camouflage patches. Subtle symmetrical darkening equally around ALL edges is allowed for round volume. Absolutely NO directional lighting, unilateral shadow, bright highlight, gloss, reflected light, ground or cast shadow. No faces, letters, blur, extra objects or existing game characters. FINE pixel density, approximately 150 PIXEL CELLS across canvas width. Final 78px. Perfectly round KOREAN ASIAN PEAR, golden tan ochre brown skin with realistic densely scattered fine russet freckles, a short brown stalk and one small olive-green leaf offset upper-left fully inside circle. No European pear neck. Five to eight rich colors and detailed realistic skin.
```

### 3차 실제 프롬프트 전문

`transparent_background=true`

```text
Use case: stylized-concept. ONE perfectly circular Korean Asian pear game sprite on a SQUARE genuinely transparent canvas. Composition is critical: the pear circle has EXACTLY 86% canvas diameter, leaving a clearly visible 7% empty transparent margin on ALL FOUR sides; do NOT fill more than 90% of the canvas. Center circle precisely. Golden tan ochre-brown skin densely scattered with fine natural russet freckles, one short brown stalk and one small olive-green leaf painted on its upper-left face completely INSIDE circle, no appendage beyond the circular outline. Fine crisp premium pixel art, approximately 150 pixel cells across canvas, 5-8 harmonious rich local colors. Symmetrical gentle round volume with equally darkened rim in every direction. NO directional light, one-sided shading, highlights, glossy shine, reflected light, cast shadow, floor, face, letters, other objects, blur. Round Korean pear, never European pear shape, no neck. Complete object uncut, clean transparent padding, no stray pixels outside circle.
```

## oriental_melon.png

생성 요청 2회, 2차 채택.

채택 이유: 둥근 노란 참외와 굵은 흰 줄이 바로 읽히고, 껍질의 미세한 결이 큰 크기에 맞는다.

남은 문제: 흰 줄의 밝은 색이 반사광처럼 읽힐 수 있으나 실제 줄무늬다. 반투명 가장자리 잔점은 후처리 대상이다.

### 1차 실제 프롬프트 전문

```text
Use case: stylized-concept. Create ONE original crop sprite for a Korean rolling fruit-merging puzzle. Square canvas with genuine transparent background. A single plump ball with a nearly PERFECT CIRCULAR SILHOUETTE centered, filling 89% of both canvas dimensions. All leaves and stems drawn ON the ball, completely contained inside its circular perimeter; no protrusions or indentation. Premium crisp pixel-art aesthetic, clean hard-edged color clusters and organized rich surface patterns. FLAT ALBEDO TEXTURE ONLY, uniform omnidirectional illumination: no highlights, shine, reflected light, side shadows, directional shading, gradient, cast shadow or contact shadow. No bright-side/dark-side division; surface texture and local colors only. Surface markings offset upper-left help show rotation. Full object uncut. No face, text, ground, extra objects, blur, gloss, existing game characters. Subject: perfectly ROUND Korean CHAMOE / oriental melon ball, vivid lemon-yellow peel with broad clean ivory-white longitudinal stripes wrapping from an offset upper-left small stem scar. Clearly a yellow striped Korean melon, no green rind, no elongated shape. Organized patterned peel, final 94px diameter.
```

### 2차 실제 프롬프트 전문

`transparent_background=true`

```text
Use case: stylized-concept. Create ONE original crop sprite for a Korean rolling fruit-merging puzzle. Square canvas, genuine transparent background. A single plump ball with a nearly PERFECT CIRCULAR SILHOUETTE centered, filling 88% of BOTH canvas dimensions. All stems and leaves drawn ON the ball completely inside its circle, no protrusions, indentation or clipping. Premium refined pixel art with crisp discrete color clusters. Use a rich balanced palette of 5-8 LOCAL COLOR VALUES and realistic recognizable crop-specific texture, no meaningless large camouflage patches. Subtle symmetrical darkening equally around ALL edges is allowed for round volume. Absolutely NO directional lighting, unilateral shadow, bright highlight, gloss, reflected light, ground or cast shadow. No faces, letters, blur, extra objects or existing game characters. FINE pixel density, approximately 150 PIXEL CELLS across canvas width. Final 94px. Perfectly round Korean CHAMOE / oriental melon ball, vivid lemon-yellow peel with clean ivory-white longitudinal stripes wrapping from offset upper-left little stem scar. Fine natural peel grain. Five to eight rich yellow and ivory values. No elongated shape or green rind.
```

## peach.png

처음에는 이 자리가 배추였다. 배추만 잎맥이 사진처럼 세밀해 혼자 튀어서(주인 지적 2026-12-23) 멜론으로 바꿨다가, 멜론도 어색하다고 해서 세트에 없던 연분홍인 복숭아로 정했다(주인 결정 2026-12-23). 멜론은 단순하게 하라고 하면 덜 그린 그림처럼 납작했고, 참외 수준으로 세밀하게 하면 촘촘한 그물이 됐다.

생성 요청 2회, 1차 채택(2차보다 도트가 또렷함). 배(`pear.png`)를 세밀함의 기준으로, 감·참외를 보조로 `referenced_image_paths`에 넘겼다. **작물을 더하거나 바꿀 때는 이웃 작물의 원화를 참조로 넘기고, 게임 화면(크게)에서 나란히 본다.**

남은 문제: 원화가 세로로 약 1.5% 길다. `sprites.py`가 원에 맞춘다.

### 1차 실제 프롬프트 전문

`transparent_background=true`

```text
Use case: stylized-concept. Generate ONE original whole PEACH fruit sprite for a Korean rolling fruit-merging pixel-art game. Input images are STYLE REFERENCES ONLY: reference 1 pear.png is the PRIMARY STANDARD for fine pixel grain size, restrained small color clusters, detail density, round silhouette, and pixel-crafted stem and leaf. Reference 2 persimmon.png and reference 3 oriental_melon.png support the exact same refined pixel-art crop-set style. Match the fine pixel craftsmanship of pear and persimmon, NOT photographic texture and NOT giant coarse stair steps or flat vector art. Square truly transparent canvas. A single nearly PERFECT CIRCLE centered with equal margins, occupying 88 percent of BOTH canvas dimensions. This is a circular rolling game piece: the outer contour must have NO peach notch, NO heart shape, NO butt-like split, NO protruding leaf or stem. The peach skin is overall BRIGHT VERY PALE BLUSH PINK, softly mingled with cream and pale apricot as restrained ORGANIC SMALL PIXEL COLOR CLUSTERS. Several faint pink, cream and apricot patches distributed over ALL quadrants as intrinsic skin pigment, not a bright side and dark side. Keep the whole fruit distinctly light and pastel, clearly separate from saturated pink-red strawberry, dark crimson apple and orange persimmon. Peach recognition: ONE soft subtly curved DARKER ROSE-PINK SEAM beginning at a small stem depression in the upper-left face, curving down slightly left of the center and fading out WELL BEFORE the bottom contour. This narrow gentle groove is offset from the circle center and never reaches or dents the outer edge. A short woody brown stem and ONE or TWO small green leaves on the upper-left face, ALL fully inside the circle, detailed pixel clusters like the pear reference. Fine crisp organized pixels, about 150-200 logical pixel cells across the canvas; softly transitioning local hues through SMALL discrete pixel clusters, no fuzz, no hairs, no noisy stippling, no realistic peach skin. Uniform flat illumination. Absolutely NO directional lighting, NO bright side, NO dark side, NO highlight, glint, reflection, gloss, rim light, ground shadow or contact shadow. Only subtle symmetrical edge darkening equal around the entire circumference is allowed. No outline, text, face, ground, background objects or extra fruit. Intended visible game diameter is 224px, between oriental melon at 188px and watermelon at 264px. Candidate A: softly mottled cream-pink body, delicate pale apricot patches, one small left-leaning green leaf and one tiny secondary leaf; compact short stem and understated offset rose seam.
```

## watermelon.png

생성 요청 2회, 2차 채택.

채택 이유: 초록 바탕과 불규칙한 짙은 줄무늬, 촘촘한 껍질 결로 수박이 명확하며 원형 윤곽과 안쪽 꼭지 자국을 갖췄다.

남은 문제: 132px에서는 작은 얼룩 결 일부가 합쳐진다. 여러 녹색 값은 최종 팔레트 정리가 필요하다.

### 1차 실제 프롬프트 전문

```text
Use case: stylized-concept. Create ONE original crop sprite for a Korean rolling fruit-merging puzzle. Square canvas with genuine transparent background. A single plump ball with a nearly PERFECT CIRCULAR SILHOUETTE centered, filling 89% of both canvas dimensions. All leaves and stems drawn ON the ball, completely contained inside its circular perimeter; no protrusions or indentation. Premium crisp pixel-art aesthetic, clean hard-edged color clusters and organized rich surface patterns. FLAT ALBEDO TEXTURE ONLY, uniform omnidirectional illumination: no highlights, shine, reflected light, side shadows, directional shading, gradient, cast shadow or contact shadow. No bright-side/dark-side division; surface texture and local colors only. Surface markings offset upper-left help show rotation. Full object uncut. No face, text, ground, extra objects, blur, gloss, existing game characters. Subject: perfectly round whole WATERMELON ball, rich green rind with irregular bold dark forest-green longitudinal stripes that converge toward an offset upper-left small curled stem marking. Whole uncut rind, no red flesh or slice. Crisp elaborate organized stripe shapes, uniform local color no highlights. Final 132px diameter.
```

### 2차 실제 프롬프트 전문

`transparent_background=true`

```text
Use case: stylized-concept. Create ONE original crop sprite for a Korean rolling fruit-merging puzzle. Square canvas, genuine transparent background. A single plump ball with a nearly PERFECT CIRCULAR SILHOUETTE centered, filling 88% of BOTH canvas dimensions. All stems and leaves drawn ON the ball completely inside its circle, no protrusions, indentation or clipping. Premium refined pixel art with crisp discrete color clusters. Use a rich balanced palette of 5-8 LOCAL COLOR VALUES and realistic recognizable crop-specific texture, no meaningless large camouflage patches. Subtle symmetrical darkening equally around ALL edges is allowed for round volume. Absolutely NO directional lighting, unilateral shadow, bright highlight, gloss, reflected light, ground or cast shadow. No faces, letters, blur, extra objects or existing game characters. FINE pixel density, approximately 150 PIXEL CELLS across canvas width. Final 132px. Perfectly round whole WATERMELON, rich midgreen rind with natural irregular dark forest-green longitudinal stripes converging to offset upper-left small stem scar. Detailed fine rind grain and intricate realistic stripe edges. Five to eight rich greens. Whole uncut fruit, no red slice.
```

## pumpkin.png

생성 요청 3회, 3차 채택. 2차 대안은 `raw/pumpkin-round2.png`에 보존했다.

채택 이유: 원형 늙은 호박의 깊은 골과 황갈 주황 껍질, 안쪽 나무 꼭지가 읽힌다.

남은 문제: 2차 본체가 약 95%여서 3차에서 여백과 밝은 결을 보정했다. 3차는 원 안의 짙은 골과 마른 껍질 결이 남으며 완전히 균일한 도트 격자·5~8색은 아니다.

### 1차 실제 프롬프트 전문

```text
Use case: stylized-concept. Create ONE original crop sprite for a Korean rolling fruit-merging puzzle. Square canvas with genuine transparent background. A single plump ball with a nearly PERFECT CIRCULAR SILHOUETTE centered, filling 89% of both canvas dimensions. All leaves and stems drawn ON the ball, completely contained inside its circular perimeter; no protrusions or indentation. Premium crisp pixel-art aesthetic, clean hard-edged color clusters and organized rich surface patterns. FLAT ALBEDO TEXTURE ONLY, uniform omnidirectional illumination: no highlights, shine, reflected light, side shadows, directional shading, gradient, cast shadow or contact shadow. No bright-side/dark-side division; surface texture and local colors only. Surface markings offset upper-left help show rotation. Full object uncut. No face, text, ground, extra objects, blur, gloss, existing game characters. Subject: perfectly round OLD RIPE PUMPKIN ball, golden brown-orange ochre rind divided by deep clearly drawn curved grooves into rounded lobes. Grooves are dark local-color graphic lines, NOT directional shadows. Short thick brown woody stem laid on the upper-left face inside the circle. Outline remains almost circular, not scalloped strongly. Rich organized rind texture, final 156px diameter.
```

### 2차 실제 프롬프트 전문

`transparent_background=true`

```text
Use case: stylized-concept. Create ONE original crop sprite for a Korean rolling fruit-merging puzzle. Square canvas, genuine transparent background. A single plump ball with a nearly PERFECT CIRCULAR SILHOUETTE centered, filling 88% of BOTH canvas dimensions. All stems and leaves drawn ON the ball completely inside its circle, no protrusions, indentation or clipping. Premium refined pixel art with crisp discrete color clusters. Use a rich balanced palette of 5-8 LOCAL COLOR VALUES and realistic recognizable crop-specific texture, no meaningless large camouflage patches. Subtle symmetrical darkening equally around ALL edges is allowed for round volume. Absolutely NO directional lighting, unilateral shadow, bright highlight, gloss, reflected light, ground or cast shadow. No faces, letters, blur, extra objects or existing game characters. FINE pixel density, approximately 150 PIXEL CELLS across canvas width. Final 156px. Perfectly round old ripe PUMPKIN, golden brown-orange ochre skin with deep well-defined curved grooves and subtle natural fine rind grain. Short thick brown woody stem offset upper-left inside circle. Five to eight rich warm tones. Grooves are structural symmetric local markings, no one-sided shadows. Almost circular outline, no strongly scalloped silhouette.
```

### 3차 실제 프롬프트 전문

`transparent_background=true`

```text
Use case: stylized-concept. ONE round old ripe pumpkin game sprite on a SQUARE truly transparent canvas. Precisely centered circular ball filling 89% of canvas width and height, with clearly visible roughly 5.5% transparent empty padding on ALL FOUR sides. Complete circle, no protrusions or clipping. Golden BROWN ORANGE old pumpkin rind, detailed fine natural grain, deep clean curved structural grooves dividing rounded lobes, short brown woody stem drawn ON upper-left face INSIDE the circle. Fine premium crisp pixel-art, about 150 pixel cells across image, rich organized 5-8 warm ochre orange and brown color steps. EVEN OMNIDIRECTIONAL lighting: gentle symmetric darkening equally along entire circular rim only. NO glint, gloss, bright reflection, directional highlight streaks, no one-sided shadow. Groove lines are evenly dark local-color structural lines, not illumination. No floor, cast shadow, faces, text, extra objects, blur, glow or stray pixels. Keep the contour almost perfectly circular rather than scalloped.
```

## cabinet.png

생성 요청 2회, 2차 채택.

채택 이유: 기존 4종과 같은 3/4 시점·남색 외곽선, 초록 몸체와 나무색 테두리, 수박 간판과 작물 상자 화면을 갖췄다.

남은 문제: 64×80로 축소하면 화면 속 세부 작물과 나뭇잎 장식이 합쳐진다. 원화는 세로형 1122×1402이며 최종 프레임 배치는 별도 작업이다.

1차는 아래와 같은 프롬프트로 요청했으나 중단되어 채택하지 않았다.

### 2차 실제 프롬프트 전문

`transparent_background=true`

```text
Use case: stylized-concept. Create ONE original round-crop merging puzzle arcade cabinet sprite. The four input images are STYLE REFERENCES ONLY: match their three-quarter front view, chunky low-resolution pixel density, dark navy outlines, compact cabinet proportions and restrained two-three tone pixel clusters. One complete cabinet alone centered on genuine transparent background with full base visible and empty margins. Designed for final 64x80 pixels. Warm honey-brown WOOD frame and green body, joystick and two buttons. Screen shows a wooden garden crate containing a colorful pile of clearly round fruits including watermelon, orange, strawberry and pumpkin. Marquee has one LARGE ROUND WATERMELON emblem, absolutely no letters. Sparse details readable at 64x80. Crisp hard-edged pixel-art sprite, no blur, gradients, glow, text, characters, logos, floor, ground or cast shadow. Do not copy the reference subjects, only style and camera.
```

## icon.png

생성 요청 2회, 2차 채택.

채택 이유: 수박 아래·귤과 딸기 위의 작은 덩어리가 매우 단순한 색과 남색 외곽선으로 읽힌다.

남은 문제: 투명 여백이 넓으므로 본체 알파 영역을 기준으로 32×32에 배치해야 한다. 딸기 씨는 생략됐다.

1차는 아래와 같은 프롬프트로 요청했으나 중단되어 채택하지 않았다.

### 2차 실제 프롬프트 전문

`transparent_background=true`

```text
Use case: stylized-concept. Create ONE tiny original pixel-art game icon for a Korean fruit-merging puzzle: a compact cluster with a large whole green striped round WATERMELON underneath, a little bright yellow-orange TANGERINE and a pink-red STRAWBERRY nestled together ON TOP. Exactly these three fruits, all fully visible, simple green leaves inside cluster. Genuine transparent background, centered with empty margin. Designed for final 32x32px: very large simple discrete pixel clusters, bold dark NAVY silhouette outlines, sparse pattern, clean readable shapes, no little details. No faces, text, scenery, ground, cast shadow, blur, gradients or glossy highlight. Do not imitate existing game characters.
```

## scene.png

생성 요청 2회, 2차 채택.

채택 이유: 불투명 6:5 화면에 낮은 산·작은 초가집·돌담·이랑이 차분하게 배치되고 큰 시선 집중 물건이 없다.

남은 문제: 아래 이랑과 작물 줄은 상단보다 대비가 조금 높다. 최종 화면 패널과 함께 확인할 필요가 있다.

1차는 아래와 같은 프롬프트로 요청했으나 중단되어 채택하지 않았다.

### 2차 실제 프롬프트 전문

`transparent_background=false`

```text
Use case: stylized-concept. Create an original calm sunny afternoon Korean countryside vegetable-garden pixel-art GAME BACKGROUND. Landscape canvas EXACT aspect ratio 6:5, intended final 480x400. Full opaque image all the way to every edge. Top third quiet pale blue sky, low soft distant mountains, a tiny distant Korean thatched cottage and low stone wall near horizon, below are subdued grass and orderly vegetable garden soil furrows. Very low contrast muted sage green, warm earth tan and pale sky colors, cheerful warm afternoon mood. Both left 57% and right 43% will be covered by large game interface panels: keep ALL areas quiet and unobtrusive, NO large focal objects anywhere, no foreground trees or houses. Sparse distant scenery, tiny cottage only. Crisp refined pixel-art color clusters, organized restrained details, no outlines, no blur, no gradients, no cinematic lighting or intense sunbeams. No people, animals, words, signs, symbols, UI, borders, fruit pile or actual wooden game crate.
```
