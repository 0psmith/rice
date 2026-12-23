# 두더지 잡기 — 구멍·풀밭·망치 제작 기록

최종 채택한 새 그림은 `hole.png`, `grass.png`, `hammer.png` 세 파일이다. 대상 4종과 아이콘은 주인이 예전 그림체를 골라 기존 그림을 유지한다. 미채택 대상 시도는 [creatures.md](creatures.md)에 짧게 남겼다.

## 재현

```powershell
# 망치 원화에서 32px 두 자세 굽기
uv run --no-project --with pillow --with numpy python -I scripts/art/whack/hammer.py
# 고정 난수로 구멍·풀밭 굽기
uv run --no-project --with pillow --with numpy python -I scripts/art/whack/props.py
# 채택한 세 파일 전체 검사와 확인용 그림 갱신
uv run --no-project --with pillow --with numpy python -I scripts/art/whack/hammer.py --check-only --all
# 구멍·풀밭만 검사
uv run --no-project --with pillow --with numpy python -I scripts/art/whack/props.py --check-only
```

남은 스크립트는 `hammer.py`와 `props.py` 두 개다. `creatures.py`는 제거했다. PNG 쓰기 대상은 망치·구멍·풀밭으로 고정되어 있다. 대상·아이콘·게임기는 만들거나 저장하지 않으며 실제 게임 저장 폴더도 사용하지 않는다. `--check-only`는 원화가 필요 없다.

망치를 다시 구우려면 아래 최종 프롬프트로 내장 `image_gen`을 `transparent_background=true`로 호출한 뒤 PNG를 `.ai/whack-art/hammer-source.png`에 복사한다. 최초 생성은 1회이며 추가 생성은 없었다. 같은 원화를 보관해야 같은 최종 PNG가 재현된다. 별도 API나 API 키는 사용하지 않았다.

## 굽기와 후처리

- `hammer.png`: 알파 160 이상인 원화를 8방향 연결 성분으로 나누고 가장 큰 망치 두 개를 왼쪽부터 정렬한다. 남는 성분은 가장 가까운 자세에 빠짐없이 배정한다. 두 자세에 공통 배율을 적용해 최대 26×28로 최근접 축소하고 32×32 가운데에 배치한다. 시트는 64×32다. 원화 분리·배율·배치 기록은 `.ai/whack-art/hammer-layout.json`에 남긴다.
- `hole.png`: 72×36 두 장을 가로로 붙인 144×36 시트다. 0은 흙 둔덕과 짙은 타원 입구, 1은 앞 둔덕만 있고 나머지는 투명하다. 외곽선 팽창 전 앞 둔덕 위 끝을 y=28로 두어 최종 위 끝을 정확히 y=27에 맞춘다. 원본 x=12~59의 입구를 y=27에서 가리고 그 위는 투명하다. 고정 난수 문자열은 `whack-hole-v1`이다.
- `grass.png`: 48×48 네 장을 가로로 붙인 192×48 시트다. 낮의 들판 `ground_paddy`의 기본색 `#5b9451`, 밝은 잎 `#78ad5b`·`#99c86c`, 물빛 `#7cc5bc`와 짙은 잎 `#477347`을 쓴다. 고정 난수 문자열은 `whack-grass-v1-<0~3>`이다. 풀잎은 안쪽에만 넣고 가장자리는 같은 기본색으로 남긴다. 타일 전체가 불투명이며 바깥 남색 테두리는 그리지 않는다.
- 두 스크립트는 낮의 들판 `scripts/art/day_field/creatures.py`의 `PALETTE`, `COLORS`, `NAVY`를 그대로 읽어 쓴다. 디더링은 없고 알파는 0/255뿐이다. 구멍·망치는 최종 크기에서 `(25,28,44)`의 1px 외부 경계로 정리한다.

## 망치 핫스팟

원본 32px 좌표는 **`(10, 28)`**, 2배 화면 좌표는 `(20, 56)`이다. 프레임 1 머리 아랫면 외곽선은 해당 x에서 y=27까지 있고 그 바로 아래가 클릭 지점이다. 프레임 0에서는 머리가 위로 들리고 손잡이가 오른쪽 아래로 내려와 같은 핫스팟을 쓴다. `.ai/whack-art/hammer-check.png`는 이 위치를 분홍 십자로 보여 준다.

## 검사 결과

```text
PASS hammer.png 64x32 frames=2 alpha=0/255 palette=PASS outline=PASS bytes=949
PASS hole.png 144x36 frames=2 alpha=0/255 palette=PASS outline=PASS bytes=777
PASS grass.png 192x48 frames=4 alpha=0/255 palette=PASS outline=PASS bytes=1624
PASS 3 files
```

총 3,350바이트다. 크기·빈 프레임·중복 없는 프레임·이진 알파·팔레트·외부 경계 남색을 검사한다. 추가로 망치 핫스팟, 구멍 앞 테두리 y<27 투명과 y=27 가림, 잔디 네 변형의 불투명 및 네 방향 공통 가장자리를 검사한다. 전체 결과는 `.ai/whack-art/validation.txt`다.

정리 전 세 PNG와 정리 후 스크립트로 재생성한 세 PNG의 SHA-256이 모두 같다. 대상·아이콘·게임기는 해시와 수정 시각이 모두 그대로다. `git diff --check -- scripts/art/whack docs/whack-art`도 통과했다.

## 합성 확인과 한계

`.ai/whack-art/preview.png`는 채택한 세 시트만 2배 최근접으로 모은다. `hole-check.png`는 예전 `mole.png`의 32px 첫 자세를 3배(96px), 구멍·풀밭을 2배로 합성해 실제 화면과 같은 배율을 쓴다. 구멍 뒤 → 대상 → 앞 테두리 순서이며, 대상은 구멍 위에서 54px 아래 줄을 기준으로 그 아래를 자른다. 대상 파일은 읽기만 한다.

두 그림을 직접 열어 확인했다. 예전 두더지는 새 구멍보다 단순한 그림체지만 갈색 계열이 맞고 몸이 떠 보이거나 구멍 잘림이 어긋나 보이지 않는다. 팔레트 조정은 하지 않았다. 잔디는 네 변형이 반복되고 구멍 앞 둔덕은 가림을 위해 위 끝이 평평하다. 실제 창에서의 최종 확인은 화면 코드 담당자가 진행한다.

## 망치 최종 프롬프트 전문

생성 요청 1회, 참조 이미지 없음, `transparent_background=true`.

```text
Use case: stylized-concept. Original wooden TOY HAMMER mouse cursor sprite sheet for a bright warm farm whack-a-mole arcade game. Exactly TWO separate equal square cells in ONE HORIZONTAL ROW, true transparent background. Same sturdy short honey-brown wooden handle and large rounded rectangular amber wooden mallet head with cream striking face and dark navy outline in both frames. LEFT frame 0 hammer raised ready to swing: head near upper left, handle slopes down right. RIGHT frame 1 hammer swung downward: broad head near lower LEFT with its striking surface facing DOWN, handle angles up RIGHT. The downward striking head sits at approximately 38 percent from left and 65 percent down its cell, so the cursor hotspot can be placed immediately below that head. No hands, no impact effects, no stars. Entire hammer fully contained with transparent margins. Chunky crisp retro PIXEL ART, stepped edges, warm sunny limited colors, dark NAVY outlines, clear silhouette at 32x32 per frame. No text, labels, grid, shadows, background, gradients, blur, extra objects, existing game references.
```
