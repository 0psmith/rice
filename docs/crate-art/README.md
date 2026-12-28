# 딱 열 상자 그림

`resources/arcade/crate/`의 그림은 모두 코드로 굽는다(생성 그림 없음).

```powershell
uv run --no-project --with pillow --with numpy python -I scripts/art/crate/props.py          # 굽기 + 규격 검사
uv run --no-project --with pillow --with numpy python -I scripts/art/crate/props.py --check  # 파일이 코드와 같은지
```

| 파일 | 크기 | 쓰임 |
|---|---|---|
| `box.png`, `lid.png` | 18×12, 20×6 | 거둔 작물을 담는 상자와 뚜껑 |
| `box_gold.png`, `lid_gold.png` | 위와 같음 | 5개 넘게 묶었거나 황금 사과가 들었을 때 |
| `stone.png` | 16×16 | 돌밭의 돌 |
| `clock.png` | 9×9 | 시계 밭의 시계 표시 |
| `icon.png` | 32×32 | 목록·순위의 아이콘 |
| `cabinet.png` | 64×80 | 오락실 맵의 게임기 |

- 게임 안 그림은 농장 작물(16px)과 같은 도트 크기로 그려 화면에서 두 배로 보인다. 작물은 `resources/images/<이름>_4_harvest.png`를 그대로 쓴다.
- 게임기는 단어 소나기 게임기의 몸통을 꿀색 나무로 바꾸고 간판(10)·화면·앞판(상자)을 새로 그렸다. 그래서 굽는 데 `resources/arcade/word_rain/cabinet.png`가 필요하다.
- 탁자·칸·네모·별·잎은 파일 없이 화면(`ui/windows/arcade/crate.py`)이 그린다.
