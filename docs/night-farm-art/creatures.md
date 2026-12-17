# 밤의 농장 지키기: 적·보스 그림

내장 image_gen 도구로 원화를 생성하고 `scripts/art/night_farm/creatures.py`로 후처리했다. 큰 원화는 `.ai/night-art/A/`에만 보관한다. 이 문서의 프롬프트는 실제 최종 생성 요청 전문이다.
+
## 후처리와 검수 결과

- 원화의 알파 224 이상만 살리고 키 색을 제거한 뒤, 원화 해상도에서 가장자리를 1픽셀 깎았다. 마젠타 검사는 전 파일, 초록 키 색 검사는 그 키를 사용한 보스 3종에 적용한다. 메뚜기의 정상 초록 몸색은 키 색으로 취급하지 않는다.
- 캐릭터마다 모든 프레임에 공통 축소 배율을 사용한다. 최근접 축소 뒤 알파 경계를 잘라 중심을 맞추고, 95색 이하 공통 팔레트에 남색 `(13, 10, 22)` 1px 외곽선을 더한다.
- 지상 프레임의 마지막 불투명 줄은 적 `y=125`, 보스 `y=253`이다. 말벌과 여왕의 살아 있는 프레임은 전체 실루엣 중심을 고정하고, 쓰러짐만 바닥에 맞춘다. 흙더미 높이는 40px이다.
- 새 그림은 0번 인덱스만 투명한 팔레트 PNG이며, 메뚜기는 원본 RGBA를 보존했다. 최종 알파 값은 전부 0 또는 255다.
- `creatures.py` 검사: 10개 파일의 크기, 비어 있지 않은 모든 프레임, 이진 알파, 가로 중심, 바닥/비행 중심, 64~96색, 마젠타 잔여 0, 사용한 초록 키 색 잔여 0 모두 PASS. 전체 용량은 **592,449바이트(0.565MiB)**다.
- `.ai/night-art/preview-A.png`를 직접 열어 모든 동작을 검수했다. 허수아비·말벌·폭탄먼지벌레·멧돼지·두더지·흙더미·호박·여왕·콤바인의 4배 최근접 확대본도 열어 경계와 읽힘을 확인했다.
- 호박은 세 번째 편집으로 공격·피격 머리를 걷기와 맞췄다. 메뚜기 최종 파일은 채택 견본과 SHA256이 같다.

### 남는 한계

생성 원화의 특성상 걷기 사이의 천 조각·털 결·더듬이 선이 완전히 같은 픽셀로 이어지지는 않는다. 멧돼지와 두더지의 걷기 2·4는 정지에 가까운 중간 자세여서 빠르게 재생하면 발동작이 약하게 느껴질 수 있다. 정적 모음과 확대본으로 검수했으며, 실제 게임의 조명과 애니메이션 속도에서의 최종 인상은 통합 후 확인해야 한다. 비행 정렬 검사는 해부학적 무게중심이 아니라 알파 실루엣의 중심을 기준으로 한다.

## hopper

추가 생성과 새 프롬프트 없이 채택된 `.ai/fps-spike/codex/hopper.png`를 그대로 복사했다. 제공된 파일이 이미 1024×128, 8프레임, 바닥 y=125, 알파 0/255 규격을 만족하므로 팔레트나 픽셀을 바꾸지 않았다.


## 기준과 재생성

- 화풍 참조: `.ai/fps-spike/codex/work/hopper-source.png`, 호박은 `boss-source.png`도 캐릭터 참조로 사용했다.
- 메뚜기: 채택 견본 `hopper.png`를 바이트 그대로 복사했다. 추가 생성 0회.
- 생성 횟수: 허수아비·말벌·폭탄먼지벌레·멧돼지·두더지·흙더미·콤바인 각 1회, 호박 3회(생성 2회 + 머리 크기 편집 1회), 여왕 2회.
- 호박 1차에는 회색 배경, 여왕 1차에는 흰 배경과 그림자가 들어가 제외했다. 두 보스와 콤바인의 최종 원화는 보라색을 보호하는 초록 키 배경이다. 나머지는 도구의 투명 출력을 사용한다.

## 재현 방법

```powershell
uv run --no-project --with pillow --with numpy python -I scripts/art/night_farm/creatures.py .ai/night-art/A
uv run --no-project --with pillow --with numpy python -I scripts/art/night_farm/creatures.py .ai/night-art/A --check-only
```

원화 이름은 `<영문 이름>-source.png`, 메뚜기 복사 원본은 `hopper-approved.png`이다. 결과는 `resources/arcade/night_farm/enemies/`와 `bosses/`에 쓰고 원화 폴더에 배치 정보·검사 로그·4배 프레임을 남긴다. 모음 그림은 `.ai/night-art/preview-A.png`에 2배 최근접으로 저장한다.

## crow

```text
Create a production sprite sheet for the original game Night Farm Defense. References are STYLE ONLY: match their crisp high-resolution 1990s first-person shooter pixel-art density, bold vivid local colors, navy dark outlines RGB(13,10,22), cool upper-left moonlight and comic-menacing expression. Subject: ONE animated living scarecrow with straw hat, burlap sack face with stitched sinister smile and glowing ember eyes, ragged red/blue checked shirt, straw stuffing, dark trousers, boots, ember hands. All eight frames of the SAME character, same head size, hat size, shirt, face and body scale. Strict 4 columns by 2 rows equal square cells, no lines, no labels, no text, generous clear transparent gutters. Every frame faces directly at viewer, entire body visible. Reading order: row1 walk1 left step, walk2 neutral, walk3 right step, walk4 neutral different swinging arms; row2 attack windup raising right hand containing embers, attack release throwing a small cluster of embers toward viewer, hit recoil with head unchanged, death flattened on ground hat and straw slumped. Character's head MUST NOT change size in attack or hit. No extra characters, no ground plane/shadow, no separate floating particles outside cell, no gore or existing-game imitation. Truly transparent RGBA background, clean hard silhouette. Keep all poses entirely inside their own cell, similar standing height.
```

## wasp

```text
Create a production sprite sheet for original game Night Farm Defense. Attached references are STYLE ONLY: crisp high-resolution 1990s first-person shooter pixel art, navy outlines RGB(13,10,22), clear saturated local colors and upper-left cool moonlight. Menacing but humorous, no gore, no text, no watermark or existing-game imitation. Truly transparent background RGBA, NO ground plane, NO shadows. Equal square cells, NO grid lines or labels, generous transparent gutters. Every pose stays fully within its cell, entire character visible. All poses are the SAME individual, IDENTICAL head size, body proportions, palette and scale; DO NOT shrink heads in attacks. All front facing toward viewer. Subject: angry giant wasp, black and amber striped body, large tapered stinger, huge red compound eyes, four pale icy blue wings, six insect legs. Strict 4 columns x 2 rows EIGHT cells. Reading order row1: hover flap1 wings raised, hover flap2 wings halfway, hover flap3 wings extended low, hover flap4 wings halfway returning; these four have IDENTICAL body/head locations, ONLY wings and tiny legs move. Row2: attack1 curls abdomen forward under the head aiming stinger toward viewer, attack2 fires one pointed stinger, hit flinch, dead insect flattened on the ground legs curled wings crumpled. Hover body centers same vertical position, no bobbing, no changes in scale. Extra generous margins around antennas and wings, no clipping.
```

## bomber

```text
Create a production sprite sheet for original game Night Farm Defense. Attached references are STYLE ONLY: crisp high-resolution 1990s first-person shooter pixel art, navy outlines RGB(13,10,22), clear saturated local colors and upper-left cool moonlight. Menacing but humorous, no gore, no text, no watermark or existing-game imitation. Truly transparent background RGBA, NO ground plane, NO shadows. Equal square cells, NO grid lines or labels, generous transparent gutters. Every pose stays fully within its cell, entire character visible. All poses are the SAME individual, IDENTICAL head size, body proportions, palette and scale; DO NOT shrink heads in attacks. All front facing toward viewer. Subject: round short angry bombardier beetle carrying a swollen luminous orange abdomen, six short dark armored legs, small threatening beetle face with red eyes and mandibles, glossy dark navy chitin in front and huge glowing orange rear belly visible above/behind it. Strict 4 columns x 2 rows EIGHT equal cells. Reading order row1 walking left1, walking center2, walking right3, walking center4, alternate six short legs while shell body size stays fixed. Row2 attack1 abdomen swells and glows brighter yellow-orange, attack2 extreme inflation with orange cracks just BEFORE explosion (whole recognizable beetle still present, no explosion cloud), hit recoils, dead beetle flattened belly deflated and shell collapsed on ground. Every pose FRONT facing, not side or profile. No smoke or floor shadow. Keep generous margins and identical head size.
```

## boar

```text
Create a production sprite sheet for original game Night Farm Defense. Attached references are STYLE ONLY: crisp high-resolution 1990s first-person shooter pixel art, navy outlines RGB(13,10,22), clear saturated local colors and upper-left cool moonlight. Menacing but humorous, no gore, no text, no watermark or existing-game imitation. Truly transparent background RGBA, NO ground plane, NO shadows. Equal square cells, NO grid lines or labels, generous transparent gutters. Every pose stays fully within its cell, entire character visible. All poses are the SAME individual, IDENTICAL head size, body proportions, palette and scale; DO NOT shrink heads in attacks. All front facing toward viewer. Subject: enraged stocky wild BOAR, full animal on four legs, front view, broad blunt snout, thick huge ivory tusks curling up on BOTH sides, stiff black bristly mane, angry amber eyes, coarse warm brown fur and cloven hooves. Strict 4 columns x 2 rows EIGHT cells. Reading order row1 walk left1, walk neutral2, walk right3, walk neutral4 different leg cycle. Row2 attack1 lowers head and scrapes dirt with one front hoof preparing charge, attack2 charges forward head down tusks thrust but keeps same head size and no perspective zoom, hit flinch dazed eyes, dead animal collapsed flattened on its side but face still toward viewer. Entire body visible each cell. Keep margins clear. No dirt ground plane, no speech/symbols.
```

## mole

```text
Create a production sprite sheet for original game Night Farm Defense. Attached references are STYLE ONLY: crisp high-resolution 1990s first-person shooter pixel art, navy outlines RGB(13,10,22), clear saturated local colors and upper-left cool moonlight. Menacing but humorous, no gore, no text, no watermark or existing-game imitation. Truly transparent background RGBA, NO ground plane, NO shadows. Equal square cells, NO grid lines or labels, generous transparent gutters. Every pose stays fully within its cell, entire character visible. All poses are the SAME individual, IDENTICAL head size, body proportions, palette and scale; DO NOT shrink heads in attacks. All front facing toward viewer. Subject: nasty full-bodied anthropomorphic MOLE with charcoal velvet fur, big pink nose, cracked brass miner goggles, enormous dirt-caked ivory digging claws on both forepaws, squat torso, short legs and both feet fully visible. NO mining helmet. Strict 4 columns x 2 rows EIGHT cells. Reading order row1 walk left step1, neutral2, right step3, alternate neutral4 with claws swinging; row2 attack1 raises enormous right claw, attack2 sweeps foreclaw toward viewer without perspective enlargement, hit flinches mouth open, death flattened on ground goggles askew. Every walking frame shows WHOLE BODY down to feet, NOT emerging from soil, no soil mound hiding legs. Front facing entire body centered. Generous transparent margin on all sides no clipping.
```

## mound

```text
Create a production sprite sheet for original game Night Farm Defense. Attached references are STYLE ONLY: crisp high-resolution 1990s first-person shooter pixel art, navy outlines RGB(13,10,22), clear saturated local colors and upper-left cool moonlight. Menacing but humorous, no gore, no text, no watermark or existing-game imitation. Truly transparent background RGBA, NO ground plane, NO shadows. Equal square cells, NO grid lines or labels, generous transparent gutters. Every pose stays fully within its cell, entire character visible. All poses are the SAME individual, IDENTICAL head size, body proportions, palette and scale; DO NOT shrink heads in attacks. All front facing toward viewer. Create TWO animation frames in ONE horizontal strip, 2 columns x1 row EQUAL SQUARE CELLS. Subject: low wide soil mound pushed up by a mole tunneling underground. ONLY dirt clods, pebbles and a few tiny exposed roots, NO creature, eyes, limbs, grass or shovel. Both mounds wide and low (width about 3 times height), rounded irregular displaced earth, brown ochre front and cool slate highlights upper left. Frame1 dirt clods lifted left-of-center, frame2 shifted right-of-center for a rumbling burrow animation. Same mound size and horizontal baseline in both. Place mound in lower half with large transparent space above. Match reference pixel-art detail and navy outline, no ground plane beyond mound, no shadow. Entire mound and dirt fragments remain inside cell with clear margins.
```

## pumpkin

```text
Create a production sprite sheet for original game Night Farm Defense. Attached references are STYLE ONLY: crisp high-resolution 1990s first-person shooter pixel art, navy outlines RGB(13,10,22), clear saturated local colors and upper-left cool moonlight. Menacing but humorous, no gore, no text, no watermark or existing-game imitation. EXACT flat solid neon green RGB(0,255,0) background behind ALL cells, NO gradients, NO environment, NO shadows. Equal square cells, NO grid lines or labels, generous transparent gutters. Every pose stays fully within its cell, entire character visible. All poses are the SAME individual, IDENTICAL head size, body proportions, palette and scale; DO NOT shrink heads in attacks. All front facing toward viewer. Character identity reference: the PUMPKIN KING in second attached image. Preserve EXACT character: huge orange carved jack-o-lantern head, yellow fire-lit eyes and jagged grin, flaming gold crown, green vine limbs, purple royal cape with gold clasps, ornate wooden-handled silver scythe. Create SIX new full-body poses in strict 3 columns x2 rows equal SQUARE cells. Important correction: SAME LARGE pumpkin head diameter in ALL five upright poses, including attacks; do not make it smaller when arms spread or scythe moves. Purple cape highlights must be deep lavender/blue, NEVER bright hot magenta. Use a flat uniform neon green RGB(0,255,0) chroma key background. Every green vine pixel is olive/dark green, NEVER neon green. Reading order row1 walk1 stepping left holding scythe upright, walk2 stepping right same face and head size, attack1 raises scythe behind shoulder preparing swing. Row2 attack2 scythe sweeps forward with left hand throwing flame, hit startled recoil same size head and crown, death flattened on ground cracked pumpkin intact face dimmer crown fallen cape pooled and scythe lying beside. No gore. NO detached fireballs. Full scythe blade, crown flames, feet and cape all fit within cells. Generous margins, no clipping. Critical: flat single-color neon green background ONLY, absolutely NO gray/brown gradient background or atmosphere. Six separate isolated sprites. No floating comic symbols.
```

### pumpkin 최종 편집 요청

두 번째 원화 `pumpkin-before-head-fix.png`를 편집 대상으로 넣어 공격·피격 프레임의 머리를 키웠다. 몸 전체의 배율은 바꾸지 않았다.

```text
Edit this exact 3-column 2-row green-background sprite sheet. Preserve the composition, frame layout, poses, cape, scythe, pixel art, palette, and flat neon-green key background. Make one precise correction: the orange pumpkin HEAD in frame 3 (top-right attack), frame 4 (bottom-left attack), and frame 5 (bottom-middle hit) MUST BE enlarged to the exact same pumpkin width and height as frame 1 (top-left walk). The top-left orange head is the size standard, about 190 source pixels wide. Those three heads are currently too small, enlarge the orange head alone about 15% while preserving their existing face expressions, crown and vine neck connection. Frame 2 head should also match frame 1. Do NOT enlarge whole bodies or change their positions or cape size. All five upright pumpkin heads must have IDENTICAL dimensions. Keep frame 6 flattened death unchanged. No words, symbols, watermarks, gradients or shadows. Keep solid pure green RGB(0,255,0) background.
```

## queen

```text
Create a production sprite sheet for original game Night Farm Defense. Attached references are STYLE ONLY: crisp high-resolution 1990s first-person shooter pixel art, navy outlines RGB(13,10,22), clear saturated local colors and upper-left cool moonlight. Menacing but humorous, no gore, no text, no watermark or existing-game imitation. EXACT FLAT SOLID NEON GREEN RGB(0,255,0) background behind all six cells. Absolutely NO white or gray background, gradients, atmosphere, ground plane or shadows. Use no neon green in character. Equal square cells, NO grid lines or labels, generous transparent gutters. Every pose stays fully within its cell, entire character visible. All poses are the SAME individual, IDENTICAL head size, body proportions, palette and scale; DO NOT shrink heads in attacks. All front facing toward viewer. Subject: QUEEN WASP boss, royal crown-like gold branching antennae (not human crown), feathery regal purple neck ruff, enormous black/amber striped abdomen and long deadly stinger, angry ruby compound eyes and mandibles, six insect legs and exactly FOUR huge pale icy-blue veined wings. Strict 3 columns x2 rows SIX equal square cells. Reading order row1 hover walk1 wings raised, hover walk2 wings spread lower same body center and head size, attack1 abdomen curls forward stinger aimed and wings high. Row2 attack2 dive attack toward viewer with stinger forward but NO perspective zoom same head size, hit recoils with wings skewed, death flattened on ground wings collapsed and legs curled. Upright queen is FLOATING in all first five frames, body center height constant, no ground contact or shadows. Every head and body same scale. Wing tips and antennae fit fully within cells with generous margins. Front view, no side poses. Entire sheet background MUST BE uniform flat bright green, a chroma-key sprite sheet.
```

## combine

```text
Create a production sprite sheet for original game Night Farm Defense. Attached references are STYLE ONLY: crisp high-resolution 1990s first-person shooter pixel art, navy outlines RGB(13,10,22), clear saturated local colors and upper-left cool moonlight. Menacing but humorous, no gore, no text, no watermark or existing-game imitation. EXACT FLAT SOLID NEON GREEN RGB(0,255,0) chroma key background. No green pixels in machine. NO environment or shadow. Equal square cells, NO grid lines or labels, generous transparent gutters. Every pose stays fully within its cell, entire character visible. All poses are the SAME individual, IDENTICAL head size, body proportions, palette and scale; DO NOT shrink heads in attacks. All front facing toward viewer. Subject: original possessed RUSTED RED COMBINE HARVESTER boss, front view of a squat wide old farm machine. Two huge black tires, battered rusty red engine/cab, angry bright headlight eyes, front horizontal cylindrical rotating reaping cutter with large triangular steel teeth looking like mouth. No brand, letters, logo or driver. Strict 3 columns x2 rows SIX equal square cells. Reading order row1 walk1 normal machine cutter angled teeth1, walk2 identical chassis and cab cutter rotated teeth2, attack1 front cutter assembly raised and small white steam puff above exhaust. Row2 attack2 lunges forward cutter low and teeth thrust without zooming body, HIT/STUNNED after collision: machine halted tires splayed slightly and FRONT ENGINE HOOD OPENS UP exposing a luminous amber engine core weak point clearly visible above cutter (must be distinct from normal), death chassis collapsed low, tires sideways cutter broken into recognizable mechanical parts, no fireball cloud. Match exact same width, cab size, tire size and colors across first five frames. Frame6 collapsed but no detached debris beyond its own cell. Entire machine fully inside cells with generous clear green gutters. Front only, no three-quarter views. Flat green background no gradients.
```


