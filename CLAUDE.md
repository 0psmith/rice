# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 프로그램 소개

쌀먹(키보드 농장)은 **Windows 전용** 데스크톱 방치형 게임입니다. 어느 창을 쓰고 있든 키를 누른 횟수를 세고, 그 횟수로 작물을 키워 코인·보석을 얻고, 레벨을 올리고, 동물 뽑기를 합니다. 저장하는 건 키를 누른 *횟수*뿐이고, 어떤 키를 어떤 순서로 눌렀는지는 저장하지 않습니다. 이 원칙은 앞으로도 지켜야 합니다.

코드 주석, docstring, 화면에 나오는 글은 모두 한국어입니다. 고칠 때도 같은 말투로 맞춥니다.

## 파일 두는 곳 (작업 규칙)

- **`docs/`**: 남겨 둘 문서는 모두 여기에 둡니다. 커밋합니다.
  - `docs/plans/`: 계획. 파일 이름은 `YYYY-MM-DD-주제.md`
  - `docs/adr/`: 결정 기록. 파일 이름은 `NNNN-주제.md`이고, 결정·기각한 대안·결과를 적음
  - `docs/release.md`: 릴리스 절차
  - 설계, 수정 이력, 조사 결과도 `docs/` 아래에 둡니다.
- **`.ai/`**: 에이전트가 만드는 임시 산출물은 모두 여기에 둡니다(스크래치 스크립트, 스크린샷, 로그, 중간 분석, 테스트용 빌드). `.gitignore`에 들어 있어 커밋되지 않습니다. 오래 남길 내용은 정리해서 `docs/`로 옮깁니다.
- **`releases/`**: 공지와 패치노트입니다. 문서지만 앱이 읽는 데이터이기도 해서 따로 둡니다(아래 "공지와 패치노트").
- 루트에는 실행 파일(`1_build.bat`, `2_run.bat`)과 설정·문서만 둡니다.

## 폴더 구조

```
1_build.bat  2_run.bat           exe 빌드 / 소스로 실행
src/ssalmeok/                    프로그램 (패키지 ssalmeok, 아래 "패키지 구조")
resources/                       그림·글꼴·아이콘 (images, fonts, animals, effects, skins, icon.ico)
releases/                        공지.md, <버전>.md (패치노트)
installer/                       ssalmeok.iss (Inno Setup 설치판), installed.txt (설치판 표시)
scripts/                         bump_version.py (버전 올리기), check.py (CI 확인)
tests/                           단위 테스트 (unittest)
docs/                            계획, ADR, 릴리스 절차
.github/workflows/build.yml      빌드·릴리스 CI
```

`pyproject.toml`이 `ssalmeok`을 패키지로 설치합니다(`uv_build`, `uv sync`가 편집 가능 설치). 그래서 프로그램, 테스트, 스크립트 모두 `from ssalmeok.core.game import Game`처럼 패키지 경로로 import하고, `sys.path`는 고치지 않습니다.

## 패키지 구조 (`src/ssalmeok/`)

```
__main__.py  app.py      python -m ssalmeok / exe 진입점, main()
paths.py                 APP_ROOT, resource_path, release_path
core/                    게임 규칙과 데이터 (Qt 없음)
  balance/               levels, crops, boosts, gacha, cosmetics(스킨·효과·글꼴) 표
  animals.py farm.py game.py fmt.py
storage/save.py          저장 파일
update/                  version.py, updater.py
devtools/pets.py         펫(동물) 관리 도구 (Qt 없음, 디버그 모드 전용)
view/                    화면에 보일 줄·글자 계산 (Qt 없음): shop, gacha, info, cosmetics, progress, effects, sprites, monitors
platform/                Windows API: keys, single_instance, log, autostart
ui/                      Qt 화면
  controller.py          모든 동작의 입구, 바뀜 알림 changed(kinds)
  main_window.py         MainWindow (화면 틀, 기본/미니 전환, 창 열기)
  theme/                 style, skinart, fx, images, consts
  widgets/               common, tips, popup
  main/                  topbar, cards, mini, animals, walkers, backdrop
  windows/               shop, gacha, settings, info, update
  debug/                 디버그 창 (디버그 모드 전용): window(펫·게임·정보 탭), pets(목록·편집기), frames(미리보기)
```

**층 규칙:** `core`, `storage`, `update`, `view`, `devtools`, `paths.py`는 `PySide6`, `ssalmeok.ui`, `ssalmeok.platform`을 import하지 않습니다. `scripts/check.py`가 검사하고, 알고 있는 예외는 그 파일의 `ALLOWED`에 적습니다(지금은 없음).

## 핵심 코드 (Qt 없음)

- `core/balance/`: 바꿀 수 있는 숫자와 표 전부입니다. 밸런스 조정은 여기서 합니다.
  - `levels.py`: 레벨표(`LEVELS`)와 `level_of`, `next_level_info`
  - `crops.py`: 작물 표(`CROPS`, `CROP_BY_NAME`), `STAGE_NAMES`, `AUTO_PRICE`
  - `boosts.py`: 작물 부스트(`BOOSTS`), 레벨 부스터(`LEVEL_BOOSTS`), 보석 확률(`GEM_CHANCE`), `CLICK_CAP`
  - `gacha.py`: 뽑기 가격·확률, 동물 칸 수와 가격
  - `cosmetics.py`: 스킨(`SKINS`), 효과(`EFFECTS`), 글꼴(`FONTS`)과 가격, 기본값(`DEFAULT_SKIN`, `DEFAULT_FONT`)
- `core/animals.py`: 뽑기 동물 목록(`ANIMALS`, `ANIMAL_BY_ID`). `resources/animals/animals.json`을 읽고, 없으면 `DEFAULT_ANIMALS`를 씁니다.
- `core/farm.py`: 농장 저장 형식. 만들기(`new_farm`)와 항목별로 확인하는 정리(`clean_farm`, `clean_farm_report`, 엄격 모드 `strict=True`).
- `core/game.py`: 게임 상태와 규칙을 가진 `Game` 클래스. 시계(`clock`)와 난수(`rng`)를 바꿔 넣을 수 있어서 화면 없이 돌릴 수 있습니다. 구매·뽑기 함수는 상태만 바꾸고 결과를 돌려줍니다. 화면 갱신과 저장은 화면 쪽이 하고, 끝난 부스트는 `pop_expired()`로 꺼내 확인합니다.
- `core/fmt.py`: 숫자 표시(`fmt`)와 읽기 쉬운 가격으로 반올림(`round_price`).
- `paths.py`: `resource_path`(`resources/` 기준)와 `release_path`(`releases/` 기준).
- `storage/save.py`: `%APPDATA%\쌀먹\data.json` 저장·불러오기와 내보내기·가져오기. `NOT_EXPORTED` / `KEEP_ON_IMPORT`에 컴퓨터마다 다른 창 설정 목록이 있습니다.
- `update/version.py`: 지금 버전(`VERSION`)과 버전 비교. **버전은 여기 한 곳에서 정합니다.**
- `update/updater.py`: 자동 업데이트입니다. GitHub 릴리스 조회, 새 버전 고르기, 받기(sha256 확인), exe 교체(이름 바꾸기), 재시작(`--after-update <pid>`), 지난 파일 정리를 맡습니다. 판(설치판/포터블/소스)은 `edition()`이 exe 옆의 `installed.txt`로 구분합니다. 포터블은 exe를 바꾸고, 설치판은 설치 파일을 받아 `/VERYSILENT /oldpid=<pid>`로 띄운 뒤 끝나며 설치 파일이 앱을 다시 켭니다. 업데이트로 다시 켤 때 켜 둔 부스트는 `carry.json`으로 넘깁니다(`storage/save.py`). 설계는 `docs/adr/0001-자동-업데이트.md`, `docs/adr/0002-인스톨러.md`에 있습니다.
- `view/`: 위젯 없이 줄 목록과 글만 계산합니다(`game`은 읽기만 함). `shop.py`(상점 줄), `gacha.py`(뽑기 기능·결과 글자·도감), `info.py`(레벨 표, 작물 정보, 공지·패치노트)는 `ui/windows/`의 같은 이름 창과 짝입니다. `cosmetics.py`(스킨·글꼴·효과를 가졌는지/쓰는지, 미리보기), `progress.py`(작물 %·레벨 진행 글자), `effects.py`(켤 효과·프레임), `sprites.py`(동물 그림 자르기와 움직임), `monitors.py`(작업표시줄 모니터 고르기)는 여러 화면이 같이 씁니다. 새 규칙은 `view/`나 `core/`에 넣어야 Qt 없이 확인할 수 있습니다. 상태를 바꾸는 규칙(동물 켜기, 중복 교환 보상, 초기화·불러오기의 `Game.replace`)은 `core/game.py`에만 있습니다.

처음 만든 tkinter 버전(`TA.py`)은 저장소에서 지웠고 첫 커밋에만 남아 있습니다(`git show b4467b5:TA.py`). 화면 모듈 docstring의 "Tk 버전의 … 자리"는 그 파일의 어느 부분을 대신하는지 적은 것입니다. 기능이 원래 어떻게 동작해야 하는지 확인할 때 위 명령으로 꺼내 봅니다.

## Windows API (`platform/`)

- `keys.py`: `GetAsyncKeyState`를 10ms마다 읽어 전체 키 입력을 감지합니다. 새로 눌린 키만 셉니다.
- `single_instance.py`: 뮤텍스(`Local\ssalmeok`)로 두 번 실행을 막고, 이미 켜진 창을 앞으로 가져옵니다. 설치 파일(`AppMutex`)도 이 이름으로 앱이 켜져 있는지 봅니다.
- `autostart.py`: `HKCU\...\Run`의 값 `ssalmeok`으로 윈도우 시작 시 자동 실행을 켜고 끕니다. 설정 창 스위치는 저장한 설정이 아니라 이 레지스트리 값을 보여 줍니다.
- `log.py`: 파이썬 오류는 `%APPDATA%\쌀먹\qt_log.txt`, 프로그램이 갑자기 꺼지는 오류는 `crash.log`에 남깁니다. exe에는 콘솔이 없으니 빌드한 exe를 디버깅할 때는 이 두 파일부터 봅니다.

## Qt 화면 (`ui/`)

- `app.py`의 `main()`: 업데이트 직후라면 이전 프로세스가 끝나기를 기다립니다. 그다음 오류 기록을 켜고, 한 번만 실행되게 하고, 글꼴을 등록하고, `MainWindow`를 엽니다. exe로 실행 중이면 지난 업데이트에서 남은 `.old`도 지웁니다.
- `ui/controller.py`의 `Controller`: `Game`, 설정 dict, 저장 상태(`unsaved`)를 가진 모든 동작의 입구입니다(`buy`, `preview`, `set_skin`, `pull`, `toggle_animal`, `set_switch`, `reset`, `import_data`, `save_now` 등). 상태를 바꾸면 `changed(frozenset)`로 바뀐 종류를 알립니다: `money`(코인·보석·경험치·작물 자람·부스트), `crops`(작물 구성·레벨·자동 수확), `animals`, `cosmetics`(스킨·글꼴·효과·미리보기), `settings`, `all`(초기화·불러오기). 여러 동작을 한 번에 알리려면 `with ctl.hold():`로 묶습니다. 창들은 `MainWindow`의 함수가 아니라 `ctl`만 부릅니다.
- `ui/main_window.py`: 중심이 되는 `MainWindow`입니다. 기본 화면(상단 바 + 작물 카드 + 아래 막대)과 미니 화면의 틀, 기본/미니 전환, 별도 창 열기를 맡고 `ctl.changed`를 받아 화면을 고칩니다. 바탕·배경 그림·효과는 `ui/main/backdrop.py`가 그립니다. `restart_for_update(exe)`와 `updates`(업데이트 관리)는 `update.py`가 씁니다.
- `ui/windows/`: 별도 창입니다. `shop.py`, `gacha.py`, `settings.py`, `info.py`(레벨 표·작물 정보·공지), `update.py`.
  - `update.py`: 업데이트 확인 시점(켠 지 5초 뒤, 그 뒤 6시간마다, 설정 `auto_update`)과 업데이트 창(노트, 받기 진행, [업데이트]/[나중에])을 맡습니다. 확인·받기는 스레드에서 `updater`를 부르고, 결과는 시그널로 받습니다. 설정 창 일반 탭의 "업데이트" 구역이 이 모듈의 `status`/`check(True)`를 씁니다.
- `ui/widgets/popup.py`의 `PopupWindow`: 별도 창의 공통 틀입니다(제목줄을 끌어 옮기고 ✕/Esc로 닫음). 부모가 `MainWindow`라서 스킨 스타일시트를 그대로 물려받습니다. 창마다 `KINDS`(관심 있는 바뀜 종류)를 정하고 `on_changed(kinds)`에서 다시 그립니다. 숨겨진 창은 바뀐 종류만 적어 두었다가 보일 때 그리고, 확인 상자·파일 상자가 떠 있으면(`with modal():` 또는 Qt 모달 창) 닫힐 때까지 미룹니다. 확인 상자를 띄울 때는 `modal()`로 감쌉니다.
- `ui/widgets/tips.py`: QToolTip 대신 직접 만든 말풍선입니다. 말풍선 글은 위젯의 tooltip(`set_tip`)으로 정합니다. `ui/widgets/common.py`에는 여러 화면이 같이 쓰는 도우미가 있습니다.
- `ui/main/animals.py`: 동물 그림과 기본 화면 아래 동물 줄입니다. 움직임 규칙(`view/sprites.py`의 `step_sprites`)은 `ui/main/walkers.py`도 같이 쓰고, `walkers.py`는 작업표시줄 위를 걷는 동물을 투명하고 클릭이 통과하는 창에 그립니다. 같은 폴더의 `topbar.py`, `cards.py`, `mini.py`는 상단 바, 작물 카드, 미니 화면입니다.
- `ui/debug/`: 디버그 창. 소스로 실행하면 늘 우클릭 메뉴의 "디버그"와 `F12`로 엽니다(아래 "디버그 모드").
- `ui/theme/style.py`는 `SKINS`/`FONTS`로 스타일시트를 만들고, `skinart.py`는 스킨 배경 시트를, `fx.py`는 화면 위에 겹치는 효과(날씨, 빛)를 그립니다. `images.py`는 그림을 불러 캐시합니다. `consts.py`에는 창·카드 크기와 업데이트 확인 간격이 있습니다(기본 화면은 너비 1008px 고정으로 작물 카드가 정확히 6장 보이고, 미니 화면은 216×216).

## 디버그 모드

- 켜기: 소스 실행(`.\2_run.bat`, `uv run python -m ssalmeok`)은 늘 디버그 모드입니다(`app.debug_requested`). 사용자 화면 그대로 보려면 `.\2_run.bat nodebug`(`--no-debug`)로 켭니다. exe(`sys.frozen`)는 늘 디버그 모드가 아니고, `ui.debug`와 `devtools`는 `1_build.bat`의 `--exclude-module`로 빌드에서 뺍니다. `MainWindow.open_debug`만 `ui.debug`를 늦게 import하므로 보통 실행에서는 디버그 모듈을 읽지 않습니다.
- 디버그 창 탭: **펫**(목록, 추가·수정·삭제), **게임**(코인·보석·키 입력 더하기, 작물 다 자라게, 부스트, 모든 동물 주기, 가짜 업데이트 창, 지금 저장), **정보**(버전, 판, 저장 폴더, 경로). 게임 조작은 `Controller.debug_*`를 거칩니다.
- 펫 관리는 `resources/animals`를 직접 고칩니다. GIF·zip을 편집기에 끌어다 놓고 걷기·멈춤·쉬기 칸에 넣으면 `<id>/<id>_<모션>_<가로>px.gif`로 복사하고, `animals.json`의 순서와 모양을 그대로 둔 채 항목을 넣거나 고칩니다. 삭제는 폴더를 휴지통으로 보냅니다. 파일·json 규칙은 `devtools/pets.py`에 있습니다.
- 고친 뒤에는 `core/animals.reload()`가 `ANIMALS`/`ANIMAL_BY_ID`를 그 자리에서 다시 채우고, 그림 캐시(`AnimalAssets.clear`)를 비운 뒤 `changed(all)`을 보냅니다. 앱을 다시 켤 필요가 없습니다.
- 계획: `docs/plans/2026-12-04-디버그-모드와-펫-관리.md`

## 그림 파일과 규칙

- 그림·글꼴·아이콘은 모두 `ssalmeok.paths.resource_path("images/…")`로 불러옵니다(`resources/` 기준). 공지·패치노트는 `ssalmeok.paths.release_path()`(`releases/` 기준)로 읽습니다. py로 실행할 때는 프로젝트 폴더 아래, exe일 때는 `_MEIPASS` 아래에 같은 모양으로 있습니다.
- `resources/animals/animals.json`에 뽑기 동물 목록이 있습니다(`id` = 폴더 이름, 선택 항목 `weight`, `fps`, `frames`). 파일이 없으면 `DEFAULT_ANIMALS`의 기본 20마리를 씁니다. 동물 폴더마다 `<id>_sheet.png`(줄 순서: walk/idle/rest) 또는 `<id>_{idle,walk,rest}_32px.gif`가 있습니다(일부는 `_64px`).
- `resources/skins/<스킨id>_normal_sheet.png`(프레임 비율 1008×400)와 `<스킨id>_mini_sheet.png`(216×216)는 프레임을 가로로 이어 붙인 그림입니다. 프레임 수는 가로세로 비율로 자동 계산하고, 파일이 없으면 단색 배경이 됩니다.
- `resources/effects/<묶음>/<id>_{normal,mini}_sheet.png`도 같은 방식입니다.
- 농장 저장 데이터에 항목을 추가하면 `core/farm.py`의 `new_farm()`과 `clean_farm_report()`도 같이 고쳐야 예전 저장 파일이 깨지지 않습니다. 창 설정(`settings`, 예: `auto_update`)은 그냥 dict라서 기본값만 코드에서 정하면 됩니다.

## 공지와 패치노트 (`releases/`)

- `releases/공지.md`: [공지] 창 맨 위에 나오는 안내입니다.
- `releases/<버전>.md`(예: `2.3.md`): 그 버전의 패치노트입니다. 제목 없이 목록으로 씁니다. 공지 창은 이 파일들을 새 버전부터 마크다운으로 보여 줍니다. GitHub 릴리스 본문과 앱의 업데이트 창 노트도 같은 파일에서 나옵니다.
- 이름이 버전 모양이 아닌 `.md`는 패치노트로 치지 않습니다.

## 버전과 릴리스

자세한 절차는 `docs/release.md`에 있습니다. 요약하면 다음 순서입니다.

1. `uv run python scripts/bump_version.py <새 버전>`
2. `releases/<새 버전>.md`를 씁니다.
3. 커밋한 뒤 `git tag v<새 버전>`, `git push origin master v<새 버전>`

GitHub Actions(`.github/workflows/build.yml`)가 확인, 빌드, 릴리스까지 합니다. 릴리스 자산은 포터블 `ssalmeok_qt.exe`와 설치 파일 `ssalmeok_setup.exe`, 각각의 `.sha256`입니다. 자산 이름은 `update/updater.py`의 `ASSET_NAME`/`SETUP_ASSET_NAME`과 `build.yml`의 `env`가 같아야 하고, `check.py`가 확인합니다. 포터블 이름을 바꾸면 이미 깔린 포터블 앱이 업데이트를 찾지 못합니다.

## 명령어 (PowerShell, 프로젝트 폴더에서)

가상환경은 uv로 관리합니다(`pyproject.toml`, `uv.lock`, `.python-version`). 의존성은 `pyside6-essentials`(QtCore/QtGui/QtWidgets만 씀)와 빌드용 `pyinstaller`(`build` 그룹, 기본 설치)뿐입니다. MS Store Python은 `%APPDATA%` 쓰기를 다른 폴더로 돌려 저장 위치가 exe와 달라지므로, `python-preference = "only-managed"`로 uv가 받은 Python만 씁니다.

```powershell
uv sync                                   # .venv 만들기/맞추기
.\2_run.bat                               # 소스로 실행 (= uv run python -m ssalmeok)
.\2_run.bat nodebug                       # 디버그 메뉴 없이 실행 (= uv run python -m ssalmeok --no-debug)
.\1_build.bat                             # exe 빌드 -> dist\쌀먹_qt.exe  (폴더 방식: .\1_build.bat dir)
.\1_build.bat setup                       # 폴더 방식 빌드 + Inno Setup -> dist\ssalmeok_setup.exe (ISCC 필요)
uv run python scripts/check.py            # 버전 일치 + 모든 모듈 import + 층 규칙 + 단위 테스트 (CI와 같음)
uv run python -m unittest discover tests  # 단위 테스트만
```

빌드 설정의 기준은 `1_build.bat`입니다. `resources/`와 `releases/`를 폴더째 묶고, 쓰지 않는 PySide6 모듈은 뺍니다. 먼저 `uv sync --frozen`으로 `.venv`를 맞춘 뒤 PyInstaller를 돌립니다. 환경 변수 `CI`가 있으면 `pause`로 멈추지 않습니다. `쌀먹_qt.spec`, `build\`, `dist\`는 빌드 결과물이라 커밋하지 않습니다. 진입점은 `src\ssalmeok\__main__.py`이고, PyInstaller가 import를 따라가 패키지 전체를 묶으므로 모듈을 추가해도 `1_build.bat`을 고칠 필요가 없습니다(문자열로만 import하는 모듈을 만들면 `--hidden-import`가 필요). 반대로 디버그 전용 패키지(`ssalmeok.ui.debug`, `ssalmeok.devtools`)는 `--exclude-module`로 뺍니다.

단위 테스트는 `tests/`에 있습니다(Game 규칙, 농장 정리, 저장, 상점·뽑기 줄 계산, view 함수, controller 알림과 창 갱신, 업데이터, 설치판, 부스트 넘김, 버전, 공지 읽기, 한 번만 실행, 로그, 화면 결함 회귀, 오프스크린 창, 펫 관리 도구, 디버그 창). 그 밖의 핵심 코드(`core/`, `view/`, `ui/theme/skinart.py`의 순수 함수)도 화면 없이 확인할 수 있게 만들어져 있습니다. 예를 들어 `Game(new_farm(), clock=가짜_시계, rng=가짜_난수)`를 만들어 확인합니다. 화면을 그림으로 확인할 때는 `QT_QPA_PLATFORM=offscreen`에서 창을 만들고 `widget.grab().save(...)`로 `.ai/`에 저장합니다.
