# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 프로그램 소개

쌀먹(키보드 농장)은 **Windows 전용** 데스크톱 방치형 게임입니다. 어느 창을 쓰고 있든 키를 누른 횟수를 세고, 그 횟수로 작물을 키워 코인·보석을 얻고, 레벨을 올리고, 동물 뽑기를 합니다. 저장하는 건 키를 누른 *횟수*뿐이고, 어떤 키를 어떤 순서로 눌렀는지는 저장하지 않습니다. 이 원칙은 앞으로도 지켜야 합니다.

코드 주석, docstring, 화면에 나오는 글은 모두 한국어입니다. 고칠 때도 같은 말투로 맞춥니다.

## 구조: 핵심 코드 + Qt 화면

- **공용 핵심 코드 (프로젝트 폴더, 화면 관련 import 없음):**
  - `data.py`: 바꿀 수 있는 숫자와 표 전부(레벨, 작물, 부스트, 뽑기 확률, 칸 가격, 스킨, 글꼴, 효과), 농장 데이터 만들기·정리(`new_farm`, `clean_farm`), 숫자 표시(`fmt`), `resource_path`. 밸런스 조정은 여기서 합니다.
  - `game.py`: 게임 상태와 규칙을 가진 `Game` 클래스. 시계(`clock`)와 난수(`rng`)를 바꿔 넣을 수 있어서 화면 없이 돌릴 수 있습니다. 구매·뽑기 함수는 상태만 바꾸고 결과를 돌려줍니다. 화면 갱신과 저장은 화면 쪽이 하고, 끝난 부스트는 `pop_expired()`로 꺼내 확인합니다.
  - `store.py`: `%APPDATA%\쌀먹\data.json` 저장·불러오기와 내보내기·가져오기. `NOT_EXPORTED` / `KEEP_ON_IMPORT`에 컴퓨터마다 다른 창 설정 목록이 있습니다.
- **`qt/`**: PySide6 화면입니다. 처음 만든 tkinter 버전(`TA.py`)은 저장소에서 지웠고 첫 커밋에만 남아 있습니다(`git show b4467b5:TA.py`). 각 모듈 docstring의 "Tk 버전의 … 자리"는 그 파일의 어느 부분을 대신하는지 적은 것이니, 기능이 원래 어떻게 동작해야 하는지 확인할 때 위 명령으로 꺼내 봅니다.

### Qt 버전 구조

- `qt_main.py`: 실행 파일입니다. `qt/` 폴더와 프로젝트 폴더를 모두 `sys.path`에 넣어 `data`, `game`, `store`를 바로 import할 수 있게 하고, 오류 기록을 켜고, 글꼴을 등록한 뒤 `MainWindow`를 엽니다.
- `qt_window.py`: 중심이 되는 `MainWindow`입니다. `Game`을 가지고 있고, 기본 화면(상단 바 + 작물 카드 + 아래 막대)과 미니 화면을 한 창에서 바꿔 보여 줍니다. 바뀐 내용을 화면에 반영하고 저장하는 함수(`buy`, `set_skin`, `set_font`, `set_mode`, `set_walk`, `do_reset` 등)도 여기 있고, 다른 창들은 이 함수를 불러 씁니다.
- 계산과 화면을 나눈 모듈: `qt_shoplogic`, `qt_gachalogic`, `qt_infologic`은 위젯 없이 줄 목록과 글만 계산합니다(`game`은 읽기만 함). 짝이 되는 화면 모듈은 `qt_shop`, `qt_gacha`, `qt_infowins`입니다. 새 규칙은 `*logic` 모듈이나 `game.py`/`data.py`에 넣어야 Qt 없이 확인할 수 있습니다.
- `qt_popup.PopupWindow`: 별도 창의 공통 틀입니다(제목줄을 끌어 옮기고 ✕/Esc로 닫음). 부모가 `MainWindow`라서 스킨 스타일시트를 그대로 물려받습니다.
- `qt_keys.py`: `GetAsyncKeyState`를 10ms마다 읽어 전체 키 입력을 감지합니다. 새로 눌린 키만 셉니다.
- `qt_animals.py`: 동물 그림과 기본 화면 아래 동물 줄입니다. 움직임 규칙(`step_sprites`)은 `qt_walkers.py`가 그대로 가져다 쓰고, `qt_walkers.py`는 작업표시줄 위를 걷는 동물을 투명하고 클릭이 통과하는 창에 그립니다.
- `qt_style.py`는 `SKINS`/`FONTS`로 스타일시트를 만들고, `qt_skinart.py`는 스킨 배경 시트를, `qt_fx.py`는 화면 위에 겹치는 효과(날씨, 빛)를 그립니다. `qt_consts.py`에는 창·카드 크기가 있습니다(기본 화면은 너비 1008px 고정으로 작물 카드가 정확히 6장 보이고, 미니 화면은 216×216).
- `qt_tips.py`: QToolTip 대신 직접 만든 말풍선입니다. 말풍선 글은 위젯의 tooltip(`set_tip`)으로 정합니다.
- `qt_log.py`: 파이썬 오류는 `%APPDATA%\쌀먹\qt_log.txt`, 프로그램이 갑자기 꺼지는 오류는 `crash.log`에 남깁니다. exe에는 콘솔이 없으니 빌드한 exe를 디버깅할 때는 이 두 파일부터 봅니다.

## 그림 파일과 규칙

- 모든 파일은 `data.resource_path()`로 불러옵니다. 그래야 py로 실행할 때와 PyInstaller exe(`_MEIPASS`) 안에서 모두 동작합니다.
- `animals/animals.json`에 뽑기 동물 목록이 있습니다(`id` = 폴더 이름, 선택 항목 `weight`, `fps`, `frames`). 파일이 없으면 `DEFAULT_ANIMALS`의 기본 20마리를 씁니다. 동물 폴더마다 `<id>_sheet.png`(줄 순서: walk/idle/rest) 또는 `<id>_{idle,walk,rest}_32px.gif`가 있습니다(일부는 `_64px`).
- `skins/<스킨id>_normal_sheet.png`(프레임 비율 1008×400)와 `<스킨id>_mini_sheet.png`(216×216)는 프레임을 가로로 이어 붙인 그림입니다. 프레임 수는 가로세로 비율로 자동 계산하고, 파일이 없으면 단색 배경이 됩니다.
- `effects/<묶음>/<id>_{normal,mini}_sheet.png`도 같은 방식입니다.
- `공지.txt`는 [공지] 버튼으로 보여 주는 공지와 패치노트입니다.
- 농장 저장 데이터에 항목을 추가하면 `data.py`의 `new_farm()`과 `clean_farm()`도 같이 고쳐야 예전 저장 파일이 깨지지 않습니다.

## 명령어 (PowerShell, 프로젝트 폴더에서)

가상환경은 uv로 관리합니다(`pyproject.toml`, `uv.lock`, `.python-version`). 의존성은 `pyside6-essentials`(QtCore/QtGui/QtWidgets만 씀)와 빌드용 `pyinstaller`(`build` 그룹, 기본 설치)뿐입니다. MS Store Python은 `%APPDATA%` 쓰기를 다른 폴더로 돌려 저장 위치가 exe와 달라지므로, `python-preference = "only-managed"`로 uv가 받은 Python만 씁니다.

```powershell
uv sync                          # .venv 만들기/맞추기
uv run python qt\qt_main.py      # 소스로 실행 (더블클릭용: run_qt.bat)
```

Qt exe 빌드(파일 하나, 결과는 `dist\쌀먹_qt.exe`). 폴더 방식으로 만들려면 `dir`을 붙입니다:
```powershell
.\build_qt.bat
```

빌드 설정의 기준은 `build_qt.bat`입니다. `images`, `fonts`, `animals`, `effects`, `skins`, `공지.txt`, `icon.ico`를 묶고, 쓰지 않는 PySide6 모듈은 뺍니다. 이 파일은 먼저 `uv sync --frozen`으로 `.venv`를 맞춘 뒤 PyInstaller를 돌립니다. `쌀먹_qt.spec`, `build\`, `dist\`는 빌드 결과물이라 커밋하지 않습니다. 그림 폴더를 새로 추가하면 `build_qt.bat`에도 넣어야 합니다.

저장소에는 테스트나 린터가 없습니다. 핵심 코드(`Game`, `*logic` 모듈, `qt_skinart`/`qt_fx`의 순수 함수)는 화면 없이 확인할 수 있게 만들어져 있습니다. 예를 들어 임시 스크립트에서 `Game(new_farm(), clock=가짜_시계, rng=가짜_난수)`를 만들어 확인합니다.
