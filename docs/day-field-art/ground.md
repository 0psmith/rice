# 낮의 들판 — 바닥 타일 제작 기록

## 재현

```powershell
uv run --no-project --with pillow --with numpy python -I scripts/art/day_field/ground.py
uv run --no-project --with pillow --with numpy python -I scripts/art/day_field/ground.py --check-only
```

생성 도구 호출은 0회다. 바닥은 요청대로 Pillow로 직접 굽는다. 각 맵의 고정된 문자열 난수 시드 `day-field-ground-v1-<map>-<index>`를 사용하며, 32×32 네 장을 가로로 붙인다. `creatures.py`의 낮 공통 팔레트 색만 쓴다. 확대나 디더링 없이 원래 해상도에서 그린다.

## 타일 순서

| 파일 | 0번 | 1번 | 2번 | 3번 |
|---|---|---|---|---|
| `ground_paddy.png` | 논둑 잔디 | 변형 | 변형 | 변형 |
| `ground_orchard.png` | 과수원 잔디 | 변형 | 변형 | 변형 |
| `ground_greenhouse.png` | 밝은 흙 | 변형 | 변형 | 변형 |
| `ground_creek.png` | 개울가 잔디 | 잔디 변형 | 물결 | 물결 변형 |
| `ground_sunflower.png` | 노란 꽃잎이 흩어진 잔디 | 변형 | 변형 | 변형 |

개울의 2·3번은 물 전용이며 통행 가능한 잔디와 섞어 쓰지 않는다. 다른 맵은 네 변형 모두 같은 지형이다. 타일은 완전 불투명하고, 캐릭터와 보석을 읽기 쉽도록 무늬 대비를 낮췄다. 물 무늬를 움직이려면 렌더러에서 2·3번을 교대로 보여줄 수 있다.

## 검사와 한계

다섯 PNG의 크기 128×32, 각 4프레임, 프레임별 불투명 픽셀 존재, 알파가 0/255 범위 안에 있는지, 공통 팔레트만 쓰는지 검사했다. 5개 모두 PASS이고 합계 3,833바이트다. 타일 가장자리에는 별도의 테두리가 없다. 장애물과 겹치는 바닥에 테두리를 넣으면 격자가 생기므로 외곽선은 생성 소품에만 적용한다.

땅과 물의 경계 자동 연결 타일은 포함하지 않는다. 물·둑의 배치와 다리 충돌 판정은 게임 화면에서 담당한다. 최종 전체 용량과 눈 검수 결과는 `creatures.md`와 `props.md`에 기록한다.
