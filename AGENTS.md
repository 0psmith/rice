# AGENTS.md

이 저장소에서 일하는 AI 코딩 에이전트(Claude Code, Codex 등)를 위한 지침입니다. Claude Code는 `CLAUDE.md`를 거쳐 이 파일을 읽습니다. 지침은 이 파일 한 곳에서만 고칩니다.

## 함께 일하는 사람

- 이 프로젝트의 개발은 주인(10년차 개발자)이 직접 합니다(2026-12-05부터). 처음 만든 사람은 개발자가 아니어서 예전 지침은 쉬운 말로 풀어 쓰게 했지만, 이제 그럴 필요가 없습니다.
- 설명과 질문은 한국어로, 개발자에게 말하듯 합니다. 커밋·브랜치·PR·머지·빌드·CI 같은 용어는 그대로 쓰고, 명령어·파일 경로·로그도 필요하면 그대로 보여 줍니다.
- 패치노트와 공지(`releases/`)는 게임을 쓰는 사람이 읽는 글이므로 지금처럼 화면에서 달라지는 것만 쉬운 말로 씁니다.

## 작업 방식 (꼭 지킵니다)

### 1. 작업을 시작하기 전: 최신 내용인지 확인

다른 컴퓨터나 다른 사람이 GitHub에 먼저 올린 내용이 있을 수 있습니다. 어떤 작업이든 시작하기 전에 다음을 확인합니다.

1. `git status`로 아직 기록하지 않은 변경이 있는지 봅니다.
2. `git fetch`로 GitHub의 최신 상태를 받아 오고, `git status -sb`로 뒤처졌는지 봅니다.
3. 결과에 따라 이렇게 합니다.
   - **뒤처졌고 이 컴퓨터에 변경이 없음:** `git pull --ff-only`로 받아 오고 "GitHub에 있는 최신 내용을 받아 왔어요"라고 알립니다.
   - **이 컴퓨터에 기록하지 않은 변경이 있음:** 무엇이 바뀌어 있는지 알리고, 어떻게 할지(기록해 두기 / 그대로 두고 진행) 물어본 뒤 진행합니다.
   - **양쪽이 다르게 바뀜:** 함부로 합치지 않습니다. 상황을 설명하고 물어봅니다.
   - **인터넷 연결이나 GitHub 로그인 문제로 확인 못 함:** 그렇다고 알리고, 그대로 진행할지 묻습니다.

### 2. 작업은 PR 단위로: 합치기(머지)는 승인을 받고

작업은 하나씩 **PR(변경 묶음 제안)** 으로 올리고, master에 합치는 것은 주인이 승인한 뒤에만 합니다(주인 결정, 2026-12-05). master에 직접 기록하거나 올리지 않습니다.

0. **이슈부터 씁니다**(주인 결정, 2026-12-05). 작업마다 GitHub 이슈가 있어야 합니다. 없으면 코드를 고치기 전에 `gh issue create`로 먼저 씁니다(묻지 않음).
   - 이슈 본문은 한국어로 배경(왜), 할 일, 완료 기준을 씁니다. 주인이 연 이슈가 있으면 그것을 씁니다.
   - 진행하며 범위가 바뀌면 이슈 본문이나 댓글에 남깁니다.
1. 작업을 시작할 때 master 최신 내용에서 새 갈래(브랜치)를 만듭니다. 이름은 `fix/…`(고침), `feat/…`(새 기능), `docs/…`(문서)처럼 짧은 영어로 씁니다.
2. 바꾼 내용을 확인합니다(아래 "명령어"의 `scripts/check.py`). 실패하면 고친 뒤에 넘어갑니다.
3. **기록(커밋)은 묻지 않고 바로 합니다.** 커밋 메시지는 한국어로, 무엇을 왜 바꿨는지 짧게 씁니다.
4. 한 작업이 끝나면 그 갈래를 GitHub에 저장하고(`git push -u origin <브랜치>`) PR을 엽니다(`gh pr create`). 여기까지는 묻지 않습니다.
   - PR 제목과 본문은 한국어로, 무엇이 왜 바뀌었는지와 어떻게 확인했는지를 씁니다.
   - PR 본문에 `Closes #<이슈 번호>`를 넣어 이슈와 연결합니다(머지하면 이슈가 닫힘). 이슈 일부만 하는 PR이면 `Refs #<번호>`로 씁니다.
   - 저장할 때마다 GitHub 비용이 들므로, 작은 기록을 여러 번 따로 올리지 말고 한 작업이 끝났을 때 모아서 올립니다(주인 결정, 2026-12-05: 빌드 비용 초과).
5. PR의 자동 점검이 성공했는지 확인합니다(`gh pr checks --watch`). 실패하면 원인을 설명하고 고칩니다.
6. **합치기(머지)는 묻고 합니다.** 바뀐 점을 몇 줄 요약하고 PR 주소와 함께 "master에 합쳐도 될까요?"라고 묻습니다. 주인이 승인하면(예: "머지해", "합쳐") `gh pr merge --merge --delete-branch`로 합치고, master를 최신으로 받아 옵니다(`git switch master`, `git pull --ff-only`).
   - 승인 없이 합치지 않습니다. 자동 점검이 실패한 PR은 승인을 받았어도 고친 뒤에 합칩니다.
   - 새 버전 게시(태그)는 3절을 따릅니다.

### 3. 큰 작업이 끝나면: 새 버전 게시를 제안

1. 새 기능을 넣었거나, 여러 문제를 고쳤거나, 게임을 쓰는 사람이 알아챌 만한 변화가 쌓였으면 **"새 버전을 게시할까요?"** 라고 묻습니다.
   - 물을 때는 이번 버전에 들어갈 내용을 몇 줄 요약해서 같이 보여 줍니다.
2. 사용자가 "올려줘", "배포해줘", "새 버전 내줘", "게시해줘"처럼 말하면 따로 묻지 않고 아래 순서를 끝까지 진행합니다.
   1. 1절처럼 최신 상태인지 확인하고, 기록하지 않은 변경이 있으면 먼저 기록합니다. 아직 합치지 않은 PR이 있으면 이번 게시에 넣을지 묻습니다(넣으려면 2절처럼 승인 받고 합침).
   2. **버전 번호를 정합니다.** 마지막으로 게시한 버전 태그는 `git tag --sort=-v:refname`로 봅니다.
      - 지금 `version.py`의 버전으로 아직 게시한 적이 없으면(그 버전의 태그가 없으면) 그 버전 그대로 게시합니다.
      - 버전은 늘 세 자리 `주.부.수`로 씁니다(2.4.1부터. 예전 태그 `v2.3` 등은 그대로 둠).
      - 새 기능이 있으면 가운데 숫자를 올리고 끝은 0으로 합니다(`2.4.1` → `2.5.0`).
      - 고친 것만 있으면 끝 숫자를 올립니다(`2.5.0` → `2.5.1`).
      - 게임이 크게 바뀌면 첫 숫자를 올립니다(`2.5.1` → `3.0.0`). 애매하면 사용자에게 묻습니다.
      - 정한 번호는 사용자에게 알려 줍니다.
   3. `uv run python scripts/bump_version.py <새 버전>`
   4. **패치노트를 씁니다.** `releases/<새 버전>.md`에 마지막 게시 이후 바뀐 점(`git log v<이전 버전>..HEAD`)을 씁니다.
      - 게임을 쓰는 사람이 읽을 글이므로, 내부 구조나 코드 이야기는 빼고 화면에서 달라지는 것만 씁니다.
      - 형식은 아래 "공지와 패치노트"를 따릅니다.
   5. `uv run python scripts/check.py v<새 버전>`이 통과해야 합니다.
   6. 버전 올리기와 패치노트는 `release/v<새 버전>` 갈래에 기록하고 2절처럼 PR을 엽니다. 패치노트를 보여 주며 합쳐도 되는지 묻고, 승인을 받으면 합칩니다.
   7. **서버 마이그레이션을 확인합니다.** 태그를 올리기 전에 `npx supabase migration list`로 실제 서버에 아직 올리지 않은 마이그레이션(Local에만 있고 Remote가 빈 줄)이 있는지 봅니다. 자세한 기준은 `docs/release.md`의 "서버 마이그레이션 확인"입니다.
      - 없으면 넘어갑니다.
      - 있으면 파일 목록과 각 파일이 하는 일을 보여 주고 올릴지 묻습니다. 승인을 받으면 태그 전에 `npx supabase db push`로 올립니다(새 앱이 쓰는 서버 기능이 먼저 있어야 함). 올린 뒤 `migration list`로 다시 확인하고 `docs/online-setup.md`의 적용 기록을 고칩니다.
      - 예전 앱을 깨는 변경(함수·칸을 지우거나 이름을 바꿈, 예전 앱이 보내지 않는 필수 칸 등)이 섞여 있으면 바로 올리지 않고 순서를 먼저 정합니다.
      - Supabase 로그인이나 프로젝트 연결이 안 돼 확인하지 못하면 그렇다고 알리고, 그대로 게시할지 묻습니다.
   8. 합친 master를 받아 온 뒤 `git tag v<새 버전>`을 만들고 `git push origin v<새 버전>`를 합니다(태그만 올림).
   9. GitHub의 자동 빌드가 끝날 때까지 지켜봅니다(`gh run watch`). 보통 몇 분 걸립니다.
   10. 끝나면 이렇게 알립니다.
      - 게시된 버전 번호와 릴리스 페이지 주소(`gh release view v<새 버전> --json url`)
      - 이미 쌀먹을 쓰고 있는 사람은 켤 때나 30분 안에 업데이트 안내가 뜬다는 것 (2.8.0 전 버전은 1시간, 2.4.1 이하는 6시간)
3. **게시가 실패하면:** 원인을 설명하고 고칩니다.
   - 이미 올린 태그는 지우거나 옮기지 않습니다. 고친 내용은 다음 번호(`2.5.1` 등)로 다시 게시합니다.
   - 자세한 절차와 주의는 `docs/release.md`에 있습니다.

### 4. 애매하면 꼭 한 번 더 묻기

- 요청이 여러 가지로 읽히거나, 무엇을 원하는지 확실하지 않으면 **추측해서 진행하지 않습니다.** 이해한 내용을 한두 줄로 다시 말하고, 고를 수 있는 선택지를 보여 주면서 묻습니다.
  - 예: "동물을 더 빨리 걷게"
    - "작업표시줄 위의 동물인가요, 아래 줄의 동물인가요?"
    - "얼마나 빠르게요? (지금보다 1.5배 / 2배)"
- 큰 변경을 하기 전(여러 파일을 고치거나, 게임 밸런스·저장 방식을 바꾸는 경우)에는 무엇을 어떻게 바꿀지 먼저 짧게 설명하고 진행할지 묻습니다.
- 작업이 끝나면 무엇이 달라졌는지, 어떻게 확인하면 되는지(예: "Claude Code 프롬프트에서 `! ./2_run.bat`으로 켜 보세요")를 알려 줍니다.

### 하지 않는 것

- 기록을 지우거나 덮어쓰는 git 명령은 쓰지 않습니다: `push --force`, `reset --hard`, `rebase`, 태그·릴리스 삭제. 꼭 필요해 보이면 이유를 설명하고 먼저 묻습니다.
- 실제 게임 저장 파일 `%APPDATA%\쌀먹`은 건드리지 않습니다(사용자의 진짜 게임 기록입니다).
  - 시험할 때는 `APPDATA`를 임시 폴더로 바꿔서 켭니다.
  - 이때 `uv run` 대신 `.venv\Scripts\python.exe`를 직접 씁니다. `APPDATA`를 바꾼 채 `uv run`을 하면 uv가 Python을 그 임시 폴더에 새로 받아 `.venv`가 망가집니다.
- 지침에 없는 큰 결정(새 프로그램 설치, 저장 형식 변경, 업데이트 방식 변경)은 혼자 정하지 않고 묻습니다.

### 처음 쓰는 컴퓨터라면

다음이 필요합니다. 없으면 무엇을 왜 설치하는지 설명하고, 허락을 받은 뒤 `winget`으로 설치를 돕습니다.

| 프로그램 | 쓰임 | 설치 |
|---|---|---|
| git | 기록 | — |
| uv | 파이썬 환경 | https://docs.astral.sh/uv/ |
| GitHub CLI(`gh`) | GitHub 저장, 자동 빌드 확인 | 설치 뒤 `gh auth login` |
| Inno Setup 6 | 설치판 만들기 | 선택. 로컬에서 설치판을 만들 때만 필요: `winget install --id JRSoftware.InnoSetup -e --scope user` |

- GitHub 저장소: `git@github.com:0psmith/rice.git`, 기본 브랜치 `master`.
- GitHub에 저장할 권한이 없다는 오류가 나면, 저장소 주인에게 권한을 받아야 한다고 알립니다.

## 프로그램 소개

쌀먹(키보드 농장)은 **Windows와 macOS(Apple Silicon)** 데스크톱 방치형 게임입니다(Mac은 아래 "macOS"). 어느 창을 쓰고 있든 키를 누른 횟수를 세고, 그 횟수로 작물을 키워 코인·보석을 얻고, 레벨을 올리고, 동물 뽑기를 합니다. 저장하는 건 키를 누른 *횟수*뿐이고, 어떤 키를 어떤 순서로 눌렀는지는 저장하지 않습니다. 이 원칙은 앞으로도 지켜야 합니다.

코드 주석, docstring, 화면에 나오는 글은 모두 한국어입니다. 고칠 때도 같은 말투로 맞춥니다.

## 파일 두는 곳

- **`docs/`**: 남겨 둘 문서는 모두 여기에 둡니다. 커밋합니다.
  - `docs/plans/`: 계획. 파일 이름은 `YYYY-MM-DD-주제.md`
  - `docs/adr/`: 결정 기록. 파일 이름은 `NNNN-주제.md`이고, 결정·기각한 대안·결과를 적음
  - `docs/release.md`: 릴리스 절차
  - 설계, 수정 이력, 조사 결과도 `docs/` 아래에 둡니다.
- **`.ai/`**: 에이전트가 만드는 임시 산출물은 모두 여기에 둡니다(스크래치 스크립트, 스크린샷, 로그, 중간 분석, 테스트용 빌드). `.gitignore`에 들어 있어 커밋되지 않습니다. 오래 남길 내용은 정리해서 `docs/`로 옮깁니다.
- **`releases/`**: 공지와 패치노트입니다. 문서지만 앱이 읽는 데이터이기도 해서 따로 둡니다(아래 "공지와 패치노트").
- 루트에는 실행 파일(`1_build.bat`, `2_run.bat`, Mac용 `1_build_mac.command`, `2_run_mac.command`)과 설정·문서만 둡니다.

## 폴더 구조

```
1_build.bat  2_run.bat           exe 빌드 / 소스로 실행
1_build_mac.command              Mac .app 빌드·서명·zip (bash, 줄바꿈 LF, 실행 권한 필요)
2_run_mac.command                Mac 소스로 실행
src/ssalmeok/                    프로그램 (패키지 ssalmeok, 아래 "패키지 구조")
web/                             폰 웹 버전 (Vite + TypeScript, 아래 "웹 버전")
resources/                       그림·글꼴·아이콘 (images, fonts, animals, effects, skins, icon.ico)
releases/                        공지.md, <버전>.md (패치노트)
installer/                       ssalmeok.iss (Inno Setup 설치판), installed.txt (설치판 표시)
scripts/                         bump_version.py (버전 올리기), check.py (CI 확인), write_seal_key.py (빌드 때 봉인 키 파일),
                                 export_web_data.py·web_golden.py·web_view_golden.py (웹이 읽는 숫자·정답 파일 뽑기),
                                 import_level_design.py (기획 엑셀 docs/design/level-design-v3.xlsx -> 레벨·작물·바구니 표와 서버 레벨 표·작물 만렙),
                                 night_farm_balance.py (오락실 밤의 농장: 봇으로 날짜별 점수 재기), art/night_farm/ (그 게임의 그림 굽기·후처리),
                                 day_field_balance.py (오락실 낮의 들판: 봇으로 날짜별 점수·10분 레벨 재기), art/day_field/ (그 게임의 그림 굽기)
tests/                           단위 테스트 (unittest)
docs/                            계획, ADR, 릴리스 절차, mac.md (Mac 사용자 안내), web.md (웹 버전 안내)
.github/workflows/build.yml      빌드·릴리스 CI
```

`pyproject.toml`이 `ssalmeok`을 패키지로 설치합니다(`uv_build`, `uv sync`가 편집 가능 설치). 그래서 프로그램, 테스트, 스크립트 모두 `from ssalmeok.core.game import Game`처럼 패키지 경로로 import하고, `sys.path`는 고치지 않습니다.

## 패키지 구조 (`src/ssalmeok/`)

```
__main__.py  app.py      python -m ssalmeok / exe 진입점, main()
paths.py                 APP_ROOT, resource_path, release_path
core/                    게임 규칙과 데이터 (Qt 없음)
  balance/               levels, crops, boosts, gacha, cosmetics(스킨·효과·글꼴), account(닉네임 바꾸기 보석), basket(바구니 칸·확장 가격·그림 단계), quests(일일 퀘스트·도전과제 기본 설정·범위) 표 (crops·cosmetics 는 내장 기본값, 서버 콘텐츠와 합쳐 씀)
  content.py             서버 콘텐츠 규칙: 스킨·효과·글꼴·작물 검사, 파일 검사, 내장 목록, 내장 + 서버 합치기, 파일 자리 찾기
  animals.py farm.py game.py fmt.py
  quest.py               일일 퀘스트·도전과제 규칙: 설정 정리(clean_config, 도전과제 보상 물건 clean_items), 일일 진행도, 도전과제 진행도·단계·받을 보석·물건, 1회성 과제(ONE_TIME_KINDS, 맨 위·단계 1), 빨간 점 판단
  arcade/                미니게임 오락실 규칙: __init__(GAMES 게임 목록, clean_config 서버 설정 정리, kst_day, week_end, bonus_for 주간 보상. 판 보석은 없음, 이슈 #162), word_rain(단어 소나기: 단어 뽑기·단계·점수·글자 맞춰 보기), whack(두더지 잡기: 두더지·병아리 나오는 순서, 단계, 콤보·점수), night_farm/(밤의 농장 지키기, 이슈 #274: 날짜로 정하는 오늘의 밤 tonight, 맵 maps, 웨이브 waves, 강화 upgrades, 적 enemies, 한 판 World.step), day_field/(낮의 들판 지키기, 이슈 #291: 날짜로 정하는 오늘의 들판 today(맵·규칙·보스·많이 나오는 적), 맵 maps, 무기 weapons, 무기·보조·레벨업 카드·상자 cards, 적 enemies, 나오는 양 spawn, 한 판 World.step, 점수 확인 check), seed(날짜 섞기, 밤의 농장과 낮의 들판이 같이 씀). 숫자는 balance/arcade.py, 밤의 농장은 balance/night_farm.py, 낮의 들판은 balance/day_field.py
  petfiles.py            펫 파일 규칙: GIF/PNG 머리 읽기, zip 풀기, 모션 짐작, PetStore 인터페이스 (배포 앱도 씀)
storage/save.py seal.py  저장 파일, 저장 파일 봉인 (seal: 앱 밖에서 고친 파일 알아보기)
update/                  version.py, updater.py
net/                     온라인 (Qt 없음, 표준 라이브러리만. realtime 만 websockets 예외): config, client(Supabase REST·Storage·Function),
                         auth(PKCE 로그인·연결), account, social, sync(동기화 판단), pets(서버 펫 캐시), pet_store(서버에 펫 저장),
                         admin(관리자: 배율·전체 초기화·매크로 의심 풀기·세트 도전과제 sets/save_set/delete_set), game(서버 배율·지금 초기화 번호 받기, rates.json),
                         content(서버 콘텐츠 캐시 ContentCache, 서버에 저장 ServerContentStore),
                         arcade(오락실: 설정·판 시작·끝·순위(지난 주 1~3등·주 끝 시각)·우편함(받은 것 포함), 관리 설정·상위 판 무효),
                         mail(우편함: 운영 우편 + 오락실 주간 보상을 한 목록 mail_inbox·받기 mail_claim, 관리 보내기·목록, 물건 검사),
                         game_log(플레이 기록: 뽑기·구매·판매·우편·오락실 보석·기록이 통째로 바뀐 일을 로그인했을 때 서버에 log_events, 못 보내면 game_log.json 에 모아 둠, 관리 창 admin_game_log,
                                   뽑기 이력: 내 기록 my_game_log·이 컴퓨터 이력 GachaHistory(gacha_history.json)·둘 중 고르기 gacha_history),
                         notice(서버 공지 받기·notice.json 캐시, 관리자 쓰기는 admin),
                         policy(정책 번호·예약: policy_head·game_policy·policy_seen, 서버 시각 맞추기 ServerClock/CLOCK),
                         showcase(마이페이지 대표 작물·동물: my_showcase·set_showcase, 보내기 전 검사, 예전 서버면 None),
                         quest(일일 퀘스트·도전과제: 설정 quest_config·quests.json 캐시, 받은 기록 quest_state(서버가 센 1회성 진행도 progress 포함), 받기 quest_claim(grant 의 물건 items), 받았다고 알리기 quest_ack, 예전 서버면 None),
                         filecheck(받아 둔 서버 펫·콘텐츠 파일이 받은 그대로인지: 지문 확인, 크기·시각 기록으로 싸게),
                         tls(윈도우 저장소에 없을 수 있는 루트 인증서 resources/certs/roots.pem 을 시스템 저장소에 더함: 업데이트 확인·받기와 서버 통신),
                         realtime(Supabase Realtime 웹소켓: RealtimeClient 스레드 하나, Phoenix 채널·하트비트·다시 연결·토큰 갱신, 바뀜 알림만)
devtools/pets.py         LocalPetStore: resources/animals 를 직접 고침 (Qt 없음, 디버그 모드 전용). night_farm_bot.py 는 밤의 농장 지키기를, day_field_bot.py 는 낮의 들판 지키기를 자동으로 하는 봇(테스트·scripts/night_farm_balance.py·scripts/day_field_balance.py)
view/                    화면에 보일 줄·글자 계산 (Qt 없음): shop, gacha, info, cosmetics, progress, effects, sprites, monitors, online,
                         admin(관리 창 글자), rates(상단 바 배율 표시 글자), record(설정 창 기록 탭의 평생 기록 한 줄),
                         hide(설정 hide_crops: 기본 화면 작물 숨기기(자동 수확을 산 뒤에만), hide_topbar: 상단 메뉴 숨기기(컴퓨터마다, 이슈 #223)),
                         cards(설정 card_clear: 기본 화면 작물 칸 투명도 %, 예전 스위치 card_translucent 이어 받기),
                         scale(설정 ui_scale: 화면 크기 %, QT_SCALE_FACTOR 넣기·빼기, 큰 모니터 안내 판단),
                         elevation(설정 일반 탭 '관리자 권한으로 다시 켜기' 줄의 글자),
                         content_admin(콘텐츠 관리 창: 목록 글자·표시, 입력 칸 <-> 정보, 저장 전 검사, 보낼 파일, 버튼을 켤지),
                         sets_admin(콘텐츠 관리 창 도전과제 탭: 이름·코드로 아이템 찾기, 초안 고치기·검사, 목록·삭제 확인 글),
                         arcade(오락실·우편함 창 글자: 말풍선·결과·순위 줄, 명예의 전당·남은 시간, 우편 줄·안내),
                         arcade_map(오락실 맵: 5칸 자리 SLOTS, 그리는 순서 layout, 누른 곳 판정 hit, 이름표·말풍선 위치, ←/→ 이동),
                         night_farm(오락실 밤의 농장 지키기 글자: 오늘의 밤 소개·강화 카드·HUD),
                         day_field(오락실 낮의 들판 지키기 글자: 오늘의 들판 소개·카드·HUD·결과),
                         game_log(관리 창 기록 탭 글자: 종류별 줄(뽑기 결과·산 것·우편 물건별 결과·기록이 바뀌기 전후)·기기·늦게 닿음·요약),
                         mail(운영 우편 물건 글자: '스킨: 벚꽃'·'동물: 핫도그 ×2', 받지 못한 까닭, 관리 창 고르기 목록),
                         nickname(닉네임 자동완성 규칙: 찾을 때(0.3초·1자), 여러 이름 칸에서 지금 치는 이름 자리·바꾸기·', ' 붙이기, 목록 글),
                         menu(대메뉴 목록: 상단 대메뉴 판·우클릭 '메뉴 >'가 같이 씀. 우클릭 메뉴는 항목마다 왼쪽에 `icon_<이름>.png` 16px 그림, `images.menu_icon`, 항목마다 ready·online),
                         mypage(마이페이지 글자·규칙: 농장 요약 줄, 만렙 작물, 대표 고르기·5마리 제한, 친구 농장의 대표 줄, 친구 탭 로그인 안내),
                         collection(마이페이지 도감 탭: 작물·배경·동물·효과 칸, 가졌는지·평생 수, '모은 수 / 전체', 숨긴 항목은 가졌을 때만),
                         basket(바구니 창 글자: 저장량·그림 단계·작물 줄·레벨별 개수·머리 안내와 [판매] 말풍선, 카드 수확 말풍선, 상단 바 바구니 표시와 '+N 🧺'·'바구니 가득' 규칙),
                         gacha_history(뽑기 창 이력 탭 글자: 줄마다 때·1회/10연속·쓴 보석·결과·받은 합·다른 기기, 출처 줄),
                         quests(퀘스트 창 줄 글자: '로그인하기 (0/1)'·'동물 모으기(2) (10/20)'·한 번만 받는 과제는 이름만, 보상 '보석 1개', 상태 ready/wait/claimed/done/login, 안내 글),
                         tray(닫기(X)를 누르면 트레이로: 설정 close_to_tray, 닫을 때 할 일 close_action, 묻는 상자·스위치 글자)
platform/                운영체제 API: keys, single_instance, log, autostart, elevation, pointer(오락실 1인칭 게임의 커서 읽기·가두기) (Windows 기준, 아래 "운영체제 API")
  mac/                   macOS 전용: events(순수), keys, permission, single, launch_agent, windows, pointer(오락실 1인칭 게임의 마우스 잡기)
ui/                      Qt 화면
  controller.py          모든 동작의 입구, 바뀜 알림 changed(kinds)
  online.py              OnlineService (ctl.online): 로그인, 기록 동기화, 계정 일. 네트워크는 스레드에서
  pet_sync.py            PetSync: 켤 때 전체, 그 뒤 1분마다 정책 번호만 묻고 바뀌면 펫·콘텐츠·배율·초기화 번호·공지를 다시 받음(실시간 `policy` 알림 중에는 알림이 오면 곧, 서버에는 10분마다). 예약 시각 타이머, 받았다고 알리기
  content_sync.py        서버 콘텐츠 반영: 표 바꿔 끼우기 → 그림 캐시 비우기 → 새 글꼴 등록 → changed(all)
  game_log.py            GameLogService (ctl.game_log): 플레이 기록. Controller 가 일을 마친 뒤 `_log(kind, data)`로 한 줄씩 남김(종류 `net/game_log.KINDS`: gacha 뽑기, buy 구매·부스터·동물 칸·닉네임 바꾸기, sell, exchange 중복 교환, mail 운영 우편, arcade 판·주간 보상 보석, sync·season·import·reset 기록이 통째로 바뀜(앞뒤 요약과 줄거나 새로 생긴 동물), revert 앱 밖에서 바뀐 저장 파일, debug 디버그 조작, 그리고 PC 만 남기는 `PC_KINDS`의 quest 퀘스트 보상(웹으로 뽑는 `KINDS`와 따로, 둘을 합친 것이 `ALL_KINDS`). `apply_mirror`는 너무 잦아 남기지 않음). 로그인했고 주 기기일 때만 모으고(로그인하지 않으면 서버에 아무것도 묻지 않음), 바로·켠 지 1분 뒤·5분마다 스레드에서 보내고, 못 보낸 줄은 저장 폴더 `game_log.json`에 두었다가 다음에 보냄(게임은 막지 않음). 켤 때 일어난 일(저장 파일 되돌림)은 로그인 전이라 `ctl.early_log`에 두었다가 로그인한 뒤 남김. 끌 때 최대 1초.
                         뽑기는 로그인과 상관없이 저장 폴더 `gacha_history.json`(같은 gacha data, 최근 300개, 농장 기록 아님, 쓰지 못해도 게임은 그대로)에도 남기고, 뽑기 창 이력 탭에 `load_history`/`more_history`(로그인했으면 서버 `my_game_log` + 아직 못 보낸 줄, 로그인 전·오프라인·예전 서버면 이 컴퓨터 이력)
  arcade.py              ArcadeService (ctl.arcade): 오락실 판 흐름 시작 → 끝 → 순위·서버가 센 오늘 판 수(`runs_today`, 판 보석은 2.x부터 없음, 이슈 #162: 일일 퀘스트 '오락실 3회 완료'가 대신함. 같이 치는 기기도 판을 서버에 기록) → 우편함(오락실 주간 1~3등 보상 + 운영 우편, 자동으로 받지 않음, `claim`으로 받고 저장 뒤 받음 알림, 1분마다 `mail_inbox` 확인·설정은 30분마다. 실시간 `mail` 알림 중에는 알림이 오면 곧, 조회는 10분마다)
  quest.py               QuestService (ctl.quest, Controller.start_quest): 일일 퀘스트·도전과제 받은 기록 읽기와 [수령](도전과제는 한 번에 한 단계, [모두 받기]는 쌓인 단계 모두 `p_all`, 이슈 #207). 순서는 되살리기(알리지 않은 grant) → quest_roll·저장 →
                         주 기기 올리기(`OnlineService.upload_now`, 실패하면 받지 않음) → quest_claim → `Controller.quest_bonus`(농장 arcade.claimed 에 QUEST_KEY_BASE+번호, 저장, 기록 종류 quest)
                         → 다시 올리기 → 서버 기록에 번호가 들어간 것만 quest_ack(우편 #178 과 같은 까닭으로 '저장 뒤'가 아니라 '올린 뒤'). 같이 치는 기기는 막힘, 로그인 전에는 서버에 묻지 않음.
                         설정은 PetSync 가 정책 번호가 바뀔 때 quests.json 으로 받음. 대메뉴 '도전과제' 빨간 점은 `MainWindow.sync_quests`.
                         도전과제 보상 물건(이슈 #224, 설계 `docs/plans/2026-12-13-도전과제-물건-보상.md`)은 `quest_bonus(…, items)` → `Game.mail_bonus` → `Game.grant`(우편과 같은 길).
                         서버가 세는 1회성 과제(대표 동물·작물, 테두리, 첫 친구, 친구 농장 구경: `SERVER_KINDS`)는 `quest_state.progress`로 받고, 그 일을 한 창이 `poke(ctl)`로 곧 다시 읽게 함
  realtime.py            RealtimeBridge: RealtimeClient 콜백을 화면 스레드 Qt 시그널로 (live.py 의 LiveLink 가 하나 만듦)
  gc_guard.py            GuiGc: 자동 순환 GC 를 끄고 화면 스레드 타이머로 모음 (app.py·tests/test_window.py 가 켬, 이슈 #120)
  live.py                LiveLink (ctl.online.live): 실시간 초인종. 앱에 연결 하나, 'policy'·'user:<id>' 채널, 역할별 구독, Presence, 토큰 갱신, 빨리 닫기. Bell(알림 모으기)
  main_window.py         MainWindow (화면 틀, 기본/미니 전환, 창 열기)
  theme/                 style, skinart, fx, images, consts, thumbs (스킨·효과 썸네일: 저장 폴더 thumbs/ 디스크 캐시, 워커 쓰레드에서 만들고 화면 쓰레드 타이머로 받음, 이슈 #198)
  widgets/               common (button·ClickCard 누르는 카드), spinner (불러오는 중 고리 Spinner, 썸네일 자리 ThumbSlot: 상점 배경 탭·도감), dialog (앱 모양 확인·고르기·안내 상자), tips, popup, rows (카드 줄·스위치), when (적용 시각 고르기: 관리 창 배율 탭·콘텐츠 편집기),
                         pixel_button (도트 그림 버튼: btn_<이름>.png / _pressed, 흐리지 않게 키움, 막힌 항목은 흐리게, 오른쪽 위 빨간 점 set_badge, 그림만 띄우기 set_lift),
                         nickname (닉네임 자동완성: NicknameEdit 한 줄 칸, attach_names 여러 이름 칸, 아래)
  main/                  topbar, cards, mini, animals, walkers, backdrop, flash (자동 수확 그림), basket_fx (바구니 알림), mail_fx (새 우편: 우편함 버튼 튀기·말풍선), menu_panel (대메뉴 펼침 판 3x3), tray (TrayKeeper: 트레이 아이콘·닫기 처리), dock (별도 창 독킹)
  windows/               shop, gacha, settings, info, update, permission (Mac 입력 모니터링 안내),
                         account, mypage(마이페이지: 탭 틀·내 농장 탭·대표 고르기), mypage_animals(내동물 탭), mypage_effects(효과 탭), mypage_dex(도감 탭), friends(친구 탭·다른 사람 농장 카드), social(순위), roles(권한), admin(관리: 배율·초기화·매크로 의심), sync_choice(동기화 고르기 상자),
                         pets/(펫 화면: 목록·편집기·미리보기, 저장할 곳은 PetStore로 받음. 콘텐츠 관리 창의 펫 탭·디버그 창이 씀),
                         content/(콘텐츠 관리: window 탭별 목록(펫 탭은 pets/ 를 넣음), editor 편집기, sets 도전과제 탭(세트 목록·편집기), previews 작은 미리보기),
                         arcade/(오락실: window 탭·결과·창 흐름, map 게임 탭의 도트 오락실 맵·말풍선·순위 판·우편 띠, pause 판 도중 나가기·멈춤 화면 버튼, word_rain 단어 소나기 게임 화면, whack 두더지 잡기 게임 화면, night_farm/ 밤의 농장 지키기 1인칭 화면, day_field/ 낮의 들판 지키기 위에서 내려다보는 화면),
                         basket(바구니: 저장량·그림·[판매](일괄), 작물 줄),
                         quests(퀘스트: 대메뉴 '도전과제', 탭 일일 / 주간(준비 중) / 도전과제, 줄마다 [수령]·[모두 받기], 로그인 전에는 [로그인])
  debug/                 디버그 창 (디버그 모드 전용): window(펫·게임·정보 탭). 펫 탭은 ui/windows/pets 를 LocalPetStore 로 씀
```

**층 규칙:** `core`, `storage`, `update`, `view`, `devtools`, `net`, `paths.py`는 `PySide6`, `ssalmeok.ui`, `ssalmeok.platform`을 import하지 않습니다. `scripts/check.py`가 검사하고, 알고 있는 예외는 그 파일의 `ALLOWED`에 적습니다(지금은 없음).

**macOS 라이브러리 규칙:** pyobjc(`Quartz`, `AppKit`, `Foundation`, `CoreFoundation`, `objc`, `PyObjCTools`)는 어느 파일이든 **함수 안에서만** import합니다. Windows에는 설치되지 않으므로, 모듈 맨 위에서 import하면 Windows에서 그 모듈을 import할 수 없습니다. `scripts/check.py`가 검사합니다.

## 핵심 코드 (Qt 없음)

- `core/balance/`: 바꿀 수 있는 숫자와 표 전부입니다. 밸런스 조정은 여기서 합니다.
  작물(`crops.py`)과 스킨·효과·글꼴(`cosmetics.py`) 표는 **앱에 들어 있는 기본값**이고, 실제로 쓰는 표는 이것과 서버 콘텐츠를 합친 것입니다(`core/content.py`, 아래). 서버에서 관리자가 고친 값이 이깁니다.
  - `level_design.py`: 레벨디자인 v3(이슈 #216) 숫자 원본. 레벨 500, 작물 51종(데이지~국화, 각 20레벨), `AUTO_PRICE`(77,777), `BASKET_PRICES`. **손으로 고치지 않고** 기획 엑셀 `docs/design/level-design-v3.xlsx`를 `uv run --no-project --with openpyxl python -I scripts/import_level_design.py`로 다시 만듭니다(서버 레벨 표·작물 만렙 마이그레이션 `20270101000010_level_design_v3.sql`도 같이, `--check`로 같은지 확인, `--images <zip>`으로 새 작물 그림). 엑셀의 소수 수확 코인은 정수로 반올림, 소수 구입가는 `round_price`. 앱·테스트·`check.py`는 openpyxl 없이 돕니다. 설계 `docs/plans/2026-12-12-레벨디자인-v3.md`(v2: `2026-12-08-레벨디자인-v2.md`, 엑셀 `level-design-v2.xlsx`는 기록으로만)
  - `legacy_v1.py`: 예전(v1) 작물 12종 표. 게임은 쓰지 않고 v1 기록을 옮길 때 환불(`refund_of`)에만 씁니다(아래 농장 `table`).
  - `levels.py`: 레벨표(`LEVELS`, `level_design`에서)와 `level_of`, `next_level_info`
  - `crops.py`: 작물 표(`CROPS`, `CROP_BY_NAME`, `level_design`에서), `STAGE_NAMES`, `AUTO_PRICE`
  - `boosts.py`: 작물 부스트(`BOOSTS`), 없앤 부스트(`RETIRED_BOOSTS`·`RETIRED_LEVEL_BOOSTS`: 작물 3분 5배, 레벨 부스터 2배·5배. 업데이트로 넘어오거나 농장 `boosts` 칸에 남은 것만 남은 시간까지 이어 켬. 레벨 부스터는 상점·운영 우편에서 모두 없앴고(이슈 #215) `LEVEL_BOOSTS`는 빈 목록, 우편 물건 `lboost`는 받으면 '받을 수 없음'(`grant_block` `retired`), 관리 창 물건 고르기는 `view/mail.py`의 `PICK_KINDS`로 뺌), 보석 확률(`GEM_CHANCE`), `CLICK_CAP`
  - `gacha.py`: 뽑기 가격·확률, 동물 칸 수와 가격
  - `cosmetics.py`: 스킨(`SKINS`), 효과(`EFFECTS`), 글꼴(`FONTS`)과 가격, 기본값(`DEFAULT_SKIN`, `DEFAULT_FONT`), 스킨·효과 기간제(`RENT_KINDS`, 기본 값 `RENT_PRICE` 10,000코인, `RENT_DAYS` 7일. 이슈 #159), 테두리(`FRAMES`, 내장은 없고 서버 콘텐츠만, 이슈 #222)
  - `macro.py`: 매크로 막기 숫자(`PRESS_CAP`, `FAST_RATE`, `SUSPECT_WINDOW`, `SUSPECT_SECONDS`, `CLEAR_SECONDS`). **이 숫자는 화면 글 어디에도 쓰지 않습니다.**
  - `account.py`: 닉네임 바꾸기에 드는 보석(`NICK_GEMS` 10). 처음 정하는 닉네임은 무료입니다(아래 계정 창).
  - `basket.py`: 바구니(이슈 #31) 처음 칸 `BASKET_START` 100, `BASKET_STEP` 100씩 `BASKET_MAX` 2000까지, 확장 가격 `BASKET_PRICES`(코인 19칸, 누적 758,300, `level_design`에서), 그림 단계 경계 `BASKET_STAGES`(50% 미만 empty / 50% 이상 half / 꽉 참 full, 자루 그림 `sack_<단계>_64px.png`, 이슈 #218).
  - `rates.py`: 서버 배율(`RATE_KEYS` = 배수 `MULT_KEYS` exp·grow·coin·gem + 뽑기 `GACHA_KEYS` gacha_animal·gacha_coin·gacha_cost, `clean_rates`). 배수는 기본 1, 0.1~10. `gacha_animal`은 배수가 아니라 동물이 나올 확률 그대로(기본 `ANIMAL_CHANCE` 0.2, 0.01~1). 범위는 `RATE_RANGES`, 이상한 값은 기본값. 관리자가 서버에서 바꿉니다(예약 적용, 아래 `ui/pet_sync.py`).
- `core/content.py`: 서버 콘텐츠(스킨·효과·글꼴·작물, `docs/plans/2026-12-04-서버-콘텐츠.md`) 규칙을 한 곳에 둡니다.
  - 처음 import 할 때 `core/balance` 표를 내장 목록(`bundled(kind)`)으로 복사해 두고, 서버 항목과 합친 결과로 그 표(`SKINS`/`SKIN_BY_ID`, `EFFECTS`/`EFFECT_BY_ID`, `FONTS`/`FONT_BY_ID`, `CROPS`/`CROP_BY_NAME`)를 **그 자리에서** 다시 채웁니다(`apply_server`, `reload`, `core/animals.py`와 같은 방식). 같은 kind·id면 서버가 이기고, 서버에만 있는 것은 내장 뒤에 `sort` 순서로 붙습니다.
  - 표 항목에는 `id`, `hidden`, `server`, `rev`, `files`({칸: 파일 절대 경로 또는 None})가 붙습니다. 작물 id는 그림 이름(`rice` 등, 내장 작물은 `CROP_IMG`), 작물 `name`은 농장 저장 키입니다.
  - **그림·글꼴 파일 경로를 직접 만들지 않습니다.** `file_of(kind, id, 칸)`, `crop_file(작물 이름, 단계)`로 찾습니다(내장 `resources/` 또는 받아 둔 서버 파일). `ui/theme/skinart.py`(스킨·효과 시트), `images.py`(작물 그림), `style.py`(글꼴 등록)가 이것을 씁니다.
  - 숨긴(`hidden`) 항목은 표에 남아 가진 사람은 계속 쓰고, 상점·설정 목록에서는 가진 것만 보입니다(`listed`, 살 수 있는지는 `sellable`, `Game.price_for`).
  - 스킨·효과의 선택 칸 `thumb_frame`(1부터, 없으면 1, `THUMB_FRAME_MAX` 500, 이슈 #209)는 목록·도감 썸네일을 시트의 몇 번째 프레임으로 그릴지입니다(`thumb_frame_of`, 시트보다 크면 마지막 프레임 `clamp_frame`). `ui/theme/skinart.py`의 썸네일 열쇠와 `thumbs.py` 디스크 캐시 이름에 프레임이 들어가고, 콘텐츠 관리 창 편집기에 '썸네일 프레임' 칸이 있습니다. 이 칸을 모르는 예전 앱은 `validate`가 아는 칸만 읽어 무시합니다.
  - 테두리(`frame`, 이슈 #222, 설계 `docs/plans/2026-12-13-테두리.md`): 마이페이지 내 농장 카드에 덮어 그리는 그림. 칸 `frame`과 선택 칸 `thumb`(도감 그림, 정사각형 64·128px, 도감에 64px로 보이고 없으면 테두리 그림을 줄임: `images.frame_thumb`, 이슈 #266), 정보는 이름뿐(`UNSOLD`: 상점에서 팔지 않음, 운영 우편·도전과제 보상으로만), 그림은 PNG `462x240`(`FRAME_W`·`FRAME_H`)의 정수 배 1~4배, 위쪽 `FRAME_BAND`(44px)는 왕관·칭호 같은 장식 자리, 둘레 `FRAME_BORDER`(14px). 카드(`ui/windows/farm_card.py`)는 카드 크기로 늘여(가까운 픽셀) 덮고 글자를 띠 아래·둘레 안쪽으로 옮깁니다. 이 종류를 모르는 예전 앱·웹은 테두리 행을 건너뜁니다.
  - 검사: `validate(kind, data, id)`(한국어 문제 글 목록), `check_file(kind, 칸, info)`(그림 크기·PNG/TTF/OTF), `sniff`/`file_info`. 지킬 것: 기본 스킨 `green`·기본 글꼴 `default`는 숨기지 못하고 가격 0, 처음부터 가진 작물(가격 0, 해금 1)은 숨기지 못함(`hide_error`), 작물 이름은 못 바꿈(`locked_name`). 서버 값이 어겨도 합칠 때 지킵니다.
- `core/animals.py`: 뽑기 동물 목록(`ANIMALS`, `ANIMAL_BY_ID`). `resources/animals/animals.json`을 읽고, 없으면 `DEFAULT_ANIMALS`를 씁니다.
- `core/farm.py`: 농장 저장 형식. 만들기(`new_farm`)와 항목별로 확인하는 정리(`clean_farm`, `clean_farm_report`, 엄격 모드 `strict=True`). 선택 항목 `dev`는 디버그 기능으로 숫자를 바꾼 농장(`"debug"`)이나 저장 파일이 앱 밖에서 바뀐 농장(`"edited"`)의 표시입니다. `mark_dev`가 남기고(`edited`가 `debug`보다 강함, 낮추지 않음), 서버는 이 표시가 있는 기록을 전체 순위에서 뺍니다. 새 농장에는 없고 초기화하면 사라집니다. 다른 값은 `clean_farm`이 조용히 뺍니다.
  지금 표에 없는 작물·스킨·글꼴·효과(서버 콘텐츠를 아직 못 받음, 다른 버전)도 **기록에서 지우지 않습니다**(id 모양인 것만). 작물은 `known_crops`(= `Game.crops()`)로 표에 있는 것만 **작물 표 순서로** 보이고 자라며(얻은 순서인 농장 `crops` 순서는 저장 형식 그대로, 이슈 #212), 표가 바뀌면 `fit_crops`가 레벨을 표 안으로 맞춥니다. 고른 스킨·글꼴이 표에 없으면 기록은 그대로이고 화면만 기본 모양입니다.
  항목 `arcade`(`{"day", "gems", "claimed", "by_game"}`)는 오락실 보석 셈입니다. **판 보석은 없앴습니다(2.x부터, 이슈 #162)**: `day`·`gems`·`by_game`은 예전 앱 호환으로 남겨 정리만 하고 더 세지 않으며(`Game.arcade_left`/`arcade_reward`·`gems_for`는 지움), `claimed`(우편·퀘스트 받은 번호)만 씁니다. 아래는 예전 규칙입니다: `day`(한국 시간 날짜)에 번 보석 수(`gems`, 모든 게임을 합친 그날 합계이고 이 칸만 아는 예전 앱도 읽음)와 이미 받은 주간 보상 번호(최근 20개만). 하루 상한은 게임마다 따로 세므로 `by_game`(`{게임 id: 그날 그 게임으로 번 수}`)도 있습니다(2.9.0, 날짜가 오늘이 아니면 0으로 봄, 어느 칸이든 `gems`를 넘지 않게 정리). `by_game`이 없는 기록(2.9.0 전 저장 파일)은 그때 게임이 단어 소나기뿐이었으므로 `gems` 전부를 `word_rain`으로 번 것으로 읽습니다(`LEGACY_ARCADE_GAME`. 처음에는 모든 게임이 `gems`만큼 쓴 것으로 보수적으로 읽었으나, 업데이트한 날 두더지 보석이 덜 지급되는 문제가 있어 바꿈, 이슈 #68. 서버 `min_app_version` 2.9.0이라 이 칸을 모르는 예전 앱이 지우는 일은 없음). `record_hash`는 `by_game`을 빼고 계산합니다(게임이 늘 때마다 모양이 달라지므로). 전체 초기화에서는 처음으로 돌아가고, 예전 파일에는 없어 기본값으로 읽으며, 비어 있으면 `net/sync.py`의 `record_hash`에서 뺍니다. 규칙은 `core/arcade/`(`clean_config`, `kst_day`, `week_end`, `gems_for`, `bonus_for`)와 `Game.arcade_left(게임 id, cfg)`/`arcade_reward(n, 게임 id, cfg)`(하루 상한 `daily_cap`은 게임마다 따로)/`arcade_bonus`(저장·알림은 부른 쪽이 함), 숫자표는 `core/balance/arcade.py`입니다. `day`가 오늘이거나 미래면 번 수를 그대로 쓰므로(시계를 되돌려도 상한을 피하지 못함) 날짜가 지난 기록만 새로 셉니다. 이 항목을 모르는 예전 앱은 올릴 때 빼 버리지만(`counts`와 같은 알고 있는 빈틈), 진짜 하루 상한과 보너스는 서버가 지킵니다.
  항목 `basket`(`{"cap": 칸, "crops": {작물 이름: {"n": {"레벨": 개수}, "coins": 다 팔면 받는 코인}}}`)은 바구니입니다(이슈 #31, 설계 `docs/plans/2026-12-06-바구니.md`). 수확한 작물은 코인 대신 여기에 쌓이고, 값(`coins`)은 수확할 때의 작물 레벨 값×서버 코인 배율로 정해져 나중에 레벨을 올려도 바뀌지 않습니다. 작물 이름은 `crops[].id`와 같은 저장 키이고 표에 없는 작물도 지우지 않습니다(값이 있어 팔 수 있음). 정리(`_read_basket`): 없으면 빈 바구니(`new_basket`), `cap`은 100~2000의 100 배수만(아니면 아래로 맞춤, 문제 `basket.cap`), 이상한 레벨 칸·값은 그 칸/작물만 빼고 문제 `basket.<이름>`, 담긴 수가 `cap`보다 많아도 지우지 않음(수확만 막힘), 합이 `BASKET_SANE_MAX`를 넘으면 내용을 비움. `Game`·`replace`가 `fit_basket`으로 채웁니다. 전체 초기화에서는 내용·칸 모두 처음으로 돌아갑니다. 빈 기본값이면 `record_hash`에서 빼고, 고르기 상자 요약(`summary`)에 담긴 수가 보입니다. 이 항목을 모르는 예전 앱은 버립니다(예전 exe로 되돌리면 팔지 않은 값이 사라지는 알고 있는 빈틈, 게시 뒤 `min_app_version`을 올리기로 함).
  항목 `table`(정수)은 이 기록이 어느 레벨디자인 표에 맞춰져 있는지입니다(이슈 #153·#216, `TABLE_VERSION` 3). 새 농장·전체 초기화에는 있습니다. v2 기록(2)은 번호만 3으로 바꿉니다(v2 -> v3 회수·환불 없음: v3 게시와 함께 관리자 전체 초기화, 주인 결정 2026-12-12. 작물 레벨은 `clean_farm`이 만렙 20 안으로 맞춤). 없으면(예전 기록, 이 항목을 모르는 예전 앱이 다시 쓴 기록) v1 기록이라 `fit_table`이 한 번 옮깁니다: 새 표로 센 플레이어 레벨이 새 해금 레벨에 못 미치는 작물(예전 표에도 있던 것만, 처음 작물 데이지는 빼고)을 회수하고 예전 구입가 + 예전 레벨업 비용을 코인으로 돌려줍니다(`life.coins`에는 넣지 않음, 바구니·칸·자동 수확은 그대로). `Game` 만들 때·`replace`·동기화 `normalize`에서 부르고(`Game.table_moved`, 켤 때·기록을 받을 때 `view/level_design.py`의 말풍선 한 번), `record_hash`에서는 뺍니다. 웹 `farm.ts`의 `fitTable`도 같은 규칙입니다.
  항목 `field`(작물 이름 목록, 최대 `FIELD_MAX` 6, 순서 = 밭 순서)는 밭입니다(이슈 #217). 키 입력·자동 수확·같이 치는 기기 입력으로는 밭 작물만 자라고(`Game.field_crops()`), 밭 밖 작물은 레벨·자람·바구니가 그대로 멈춥니다. 1,000타당 수입(`income_per_1000`, 부스트 가격·뽑기 코인)도 밭 작물로 셉니다. 기본 화면 카드와 미니 칸은 밭 작물 6칸까지만 보이고 휠·스크롤이 없으며, 미니 화면은 따로 고르지 않고 같은 밭을 보입니다(`mini_crops`는 미니 작물 칸을 켜고 끄는 스위치 그대로). 고르기는 바구니 창 작물 줄의 체크 칸(머리 '수확할 작물을 골라주세요 (n/6)', 위 '밭' 구역은 밭 순서, 아래 '전체 작물')으로 `Controller.toggle_field`(같이 치는 기기는 `guard`로 막힘, 6칸이 차면 더 못 넣고 마지막 1칸은 못 뺌, `Game.toggle_field`). 밭이 6칸 미만이면 새로 산 작물이 밭 끝에 들어갑니다. 정리(`_read_field`·`fit_field`): 없으면(예전 기록) 가진 작물을 작물 표 순서로 앞 6개(`default_field`), 목록이 아니거나 글자가 아닌 칸·6개 초과는 문제 `field`, 가지지 않은 이름·중복은 빼고 비면 기본값. 표에 없는 작물 이름도 가졌으면 남깁니다. `Game` 만들 때·`replace`·동기화 `normalize`에서 맞추고, 기본값과 같으면 `record_hash`에서 뺍니다. 이 항목을 모르는 예전 앱은 버립니다(밭이 기본값으로 돌아가는 알고 있는 빈틈). 웹 `farm.ts`(`fitField`)·`game.ts`(`fieldCrops`·`toggleField`)·바구니 화면 체크 칸도 같은 규칙(골든 `field`, `golden_view/basket.json`).
  코인 값(바구니 작물마다의 `coins`, `life.coins`)의 상한은 `COIN_MAX`(10^15)이고, 그 밖의 횟수는 `COUNT_MAX`(10^12)입니다(레벨디자인 v2 때 별 50레벨 수확 x 2,000칸 x 배율 10이 10^12를 넘어 따로 둠).
  `season`(1부터, 예전 파일은 1)은 이 농장이 몇 번째 **초기화 번호**의 기록인지입니다(예전 이름 '시즌', 이슈 #219, 결정 `docs/adr/0007-전체-초기화.md`). `season_reset(farm, 새 번호)`는 전체 초기화: `new_farm()`에 번호만 넣은 새 농장을 돌려줍니다(보석·동물·스킨·평생 수·퀘스트·기간제·부스트까지 모두 처음으로, 예전 `SEASON_KEEP`은 없앰). 로그인해 동기화할 때만 쓰입니다(아래 `ui/online.py`).
  예전 항목 `prestige`(프레스티지: 시즌 초기화 보상·회차, 이슈 #191)는 없앴습니다(이슈 #219). 예전 기록에 있으면 `clean_farm`이 문제로 세지 않고 조용히 뺍니다.
  항목 `frames`(`[id, ...]`)는 받은 테두리입니다(이슈 #222). 스킨·효과와 같은 규칙(`_read_ids`: 표에 없는 id도 id 모양이면 남김), 우편·도전과제 보상 `Game.grant`의 종류 `frame`으로만 늘고, 빈 목록이면 `record_hash`에서 뺍니다. 고른 테두리는 농장이 아니라 서버 `showcase.frame`(`set_showcase`의 `p_frame`: 보내지 않으면 그대로, `''`는 없음, 서버 기록 `frames`에 있어야 함, `supabase/migrations/20270101000030_frame.sql`)에 두고, `friend_farm`이 `frame`으로 돌려줍니다. 이 칸을 모르는 예전 앱은 버립니다(게시 뒤 `min_app_version`을 올림).
  항목 `rent`(`{"skin": {id: 끝나는 시각}, "effect": {...}}`, 정수 epoch 초)는 기간제로 산 스킨·효과입니다(이슈 #159). 영구 목록(`skins`/`effects`)에는 넣지 않고, 기간 중인지는 늘 지금 시각(PC는 서버 시각 추정값 `Game.wall()`)으로 봅니다(`rent_active`, `owned_looks`, `look_skin`, `Game.owns`/`owned_ids`/`skin_id`). 정리(`_read_rent`)는 모양만 보고 끝난 칸·모르는 id도 남기며, 영구로도 가진 id는 뺍니다. 켤 때·`replace` 때 이미 끝난 칸은 고치지 않고(껐다 켠 것만으로 기록이 바뀌어 동기화 충돌이 나지 않게, 부스트와 같은 까닭) 화면만 기본 모양이고, 켜 있는 동안 끝나는 순간을 본 것만 `Game.pop_ended_rent`가 칸에서 빼고 고른 스킨을 기본으로 돌립니다(`Controller.check_rent`가 켜 둔 효과를 끄고 말풍선 '<이름> 기간이 끝났어요'). `Game.rent`는 기간 중이면 남은 기간에 7일을 더하고, 기간 중에 영구로 사면(영구 값 그대로) 칸에서 빠집니다. 전체 초기화에서는 처음으로, 비어 있으면 `record_hash`에서 뺍니다. 보유 수(도감·마이페이지)는 영구만 셉니다. 이 항목을 모르는 예전 앱은 버립니다(기간 중인 기간제가 사라지는 알고 있는 빈틈).
  항목 `quest`(`{"day": 한국 날짜, "keys0": 그날 처음 본 counts.keys, "n": {"gacha"·"harvest"·"sell": 그날 센 수}, "seen": ["auto", "basket_full", "animal_screen", "animal_taskbar"]}`)은 일일 퀘스트·도전과제 진행도입니다(이슈 #160·#161, 설계 `docs/plans/2026-12-08-일일-퀘스트와-도전과제.md`). `Game`이 카운터를 늘리기 전에 `quest_roll()`로 날짜를 넘기고(한국 시간, `day_clock`은 앱에서 서버 시각 추정값 `server_now`, 시계를 되돌리면 그대로), 뽑기는 뽑은 횟수(10연속 = 10), 수확은 바구니에 담은 수(`_store`, 손·자동·같이 치는 기기), 판매는 판매 동작 수(일괄 판매는 1)를 셉니다. 타자 진행도는 `counts.keys - keys0`이고, `seen`은 평생 표시(`_give("auto")`·꽉 찬 바구니·동물을 화면 안/작업표시줄에 처음 켬(`toggle_animal`, 이슈 #224), `fit_quest`가 지금 농장에서도 채움)입니다. 정리(`_read_quest`)는 이상한 칸만 기본값(문제 `quest`·`quest.<칸>`), 모르는 `n` 칸·`seen` 값은 이름 모양이면 남김. 전체 초기화에서는 처음으로 돌아가고, `fit_quest`가 `keys0`를 `counts.keys` 아래로 맞춥니다(`Game` 만들 때·`replace`, 동기화 `normalize`). 동기화 해시는 `fit_quest`가 새로 만들 값과 같으면 뺍니다. 받은 기록·보석 수는 서버(`supabase/migrations/20261231000000_quests.sql`, 보상 물건·1회성 과제·서버가 센 표시 `quest_marks`는 `20270101000040_quest_items.sql`)에 있고, 보석은 운영 우편처럼 `arcade.claimed`에 `QUEST_KEY_BASE`(2×10^12) + grant 번호로 적습니다(`CLAIMED_KEEP` 50). 이 항목을 모르는 예전 앱은 버립니다(게시 뒤 `min_app_version`을 올림). 웹 `farm.ts`·`game.ts`도 같은 칸을 읽고 셉니다.
  `counts` `{"keys": 정수, "clicks": 정수}`는 평생 센 키 입력·클릭입니다(통계·명예의 전당 준비, 주인 결정 2026-12-04). 기록 초기화·전체 초기화(`new_farm`)에서 0이 됩니다. 정리 규칙: 없으면(예전 파일) 0, dict 가 아니면 0(`counts` 문제), 칸마다 0 이상 `COUNT_MAX`(10^12) 이하의 정수만(아니면 그 칸만 0, `counts.keys`/`counts.clicks` 문제), 모르는 칸은 조용히 뺌. 늘 `keys >= total`이도록 `fit_counts(farm, total)`가 맞춥니다(`Game` 만들 때·`replace`, 동기화 `normalize`). 그래서 이 항목이 생기기 전 기록은 지금 total부터, 클릭은 0부터 셉니다. 이 항목을 모르는 예전 앱은 읽을 때 빼 버립니다(알고 있는 빈틈). 동기화 해시(`net/sync.py`의 `record_hash`)는 counts가 `{keys: total, clicks: 0}`이면 빼고 계산해 예전 앱이 만든 해시와 같게 봅니다.
  `life` `{"harvest": {작물 이름: 정수}, "animals": {동물 id: 정수}, "coins": 정수, "gems": 정수}`는 평생 누적입니다(이슈 #152, 마이페이지 내 농장 통계·도감 탭 구석의 수가 씀, 서버 `stats`는 아직 없음). `harvest`는 작물별로 바구니에 담은 수(손·자동·같이 치는 기기, `Game._store`에서 셈, 꽉 차서 못 담은 것은 빼고), `animals`는 동물별로 얻은 수(뽑기·우편 `grant`·디버그, 중복 포함, 교환해도 줄지 않음), `coins`·`gems`는 얻은 코인·보석 합(판매·뽑기·우편·교환·오락실·클릭·같이 치는 기기의 보석·디버그 더하기, 쓴 것은 빼지 않음)입니다. 코인·보석·동물이 늘어나는 길은 모두 `Game.earn_coins`·`earn_gems`·`gain_animal`을 거칩니다(새 길을 만들면 이것을 씀, 웹은 `earnCoins`·`earnGems`·`gainAnimal`, 흔들기·터치 보석은 `addGems`). 기록 초기화·전체 초기화에서 0. 정리 규칙은 counts와 같은 생각(없으면 0, dict가 아니면 `life` 문제, 값은 0~`COUNT_MAX` 정수만이고 이상한 칸만 빼고 `life.<칸>`·`life.<칸>.<열쇠>` 문제, 0은 조용히 뺌, 표에 없는 작물 이름·동물 id도 남김). 예전 기록은 0부터 세고 동물만 `fit_life`가 지금 가진 수부터 맞춥니다(늘 `life.animals[id] >= 가진 수`, `Game` 만들 때·`replace`, 동기화 `normalize`). `record_hash`는 life가 기본 상태(수확·코인·보석 0, 동물 = 가진 수)면 뺍니다. 이 항목을 모르는 예전 앱은 버립니다(알고 있는 빈틈, 게시 뒤 `min_app_version`을 올려 막음).
  `boosts` `{"crop": {"id", "until"}, "level": {"mult", "until"}}`는 진행 중인 작물 부스트·레벨 부스터입니다(이슈 #179). `until`은 끝나는 시각(서버 시각 추정값 기준 epoch 초, 아래로 내린 정수)이라 시간이 지나도 글자가 바뀌지 않고(동기화가 늘 바뀐 것으로 보지 않게), 기기가 바뀌어도(주 기기 넘김·같이 치는 기기 화면·웹↔PC·다시 켬) 남은 시간만큼 이어 켜집니다. `Game`은 벽시계 `wall`(PC `net/policy.py`의 `server_now`, 웹 `ServerClock`, 테스트는 clock)로 적고 읽으며, 진행 중에는 지금처럼 단조 시계(`until`은 mono)로 잽니다. 사면 칸을 쓰고(`start_boost`·`start_level_boost`·우편 `extend_boost`), 켠 것이 끝나면 `boost_active`·`lboost_active`가 칸에서 뺍니다. 만들 때·`replace` 때 `_load_boosts`가 규칙 표(없앤 5배 포함, 레벨 부스터는 `CARRY_LEVEL_MAX_SECS`까지)로 확인해 켜고, 끝났거나 모르는 칸은 켜지 않되 **칸은 고치지 않습니다**(껐다 켠 것만으로 기록이 바뀌거나 시계가 틀린 기기가 남의 부스트를 지우지 않게, 다음에 사면 덮어씀). 정리 규칙: 없으면 빈 칸, dict가 아니면 `boosts` 문제, 칸마다 id 모양·배수(0 초과 `BOOST_MULT_MAX` 이하)·끝나는 시각(0~`BOOST_UNTIL_MAX` 정수로 내림)이 아니면 그 칸만 빼고 `boosts.crop`/`boosts.level` 문제, 모르는 칸은 조용히 뺌. 전체 초기화에서는 비고, 빈 칸이면 `record_hash`에서 뺍니다. 이 칸을 모르는 예전 앱은 버립니다(알고 있는 빈틈, 게시 뒤 `min_app_version`을 올려 막음). 골든 `farm_boosts`.
- `core/game.py`: 게임 상태와 규칙을 가진 `Game` 클래스. 시계(`clock`)와 난수(`rng`)를 바꿔 넣을 수 있어서 화면 없이 돌릴 수 있습니다. 구매·뽑기 함수는 상태만 바꾸고 결과를 돌려줍니다. 화면 갱신과 저장은 화면 쪽이 하고, 끝난 부스트는 `pop_expired()`로 꺼내 확인합니다. 키 입력은 `press(n, now, times)`가 매크로 막기로 자른 '센 횟수'만 기록에 넣고(최근 1초에 `PRESS_CAP`까지, 빠른 초가 오래 이어지면 `suspect`가 켜져 0), 초당 횟수·최고 기록은 실제 누른 그대로입니다. 막기 없이 세는 것은 `count_presses`(디버그·테스트), 다른 기기 횟수는 `remote_input`(막기 없음). 의심 상태는 `replace`로 지워지지 않습니다.
  바구니: `harvest(name)`은 다 자란 작물을 바구니에 담고(`_store`) 담긴 값을 돌려줍니다(코인은 그대로, 다 자라지 않았으면 None, 꽉 찼으면 `"full"`이고 작물은 다 자란 채 멈춤). 자동 수확(`grow`)과 같이 치는 기기 입력(`_grow_many`, 칸이 모자라면 (입력 번호, 작물 순서)로 앞의 것만 담아 `grow(1)` n번과 같은 결과)도 바구니로 가고 꽉 차면 멈춥니다. `sell(name)`은 그 작물을 한꺼번에 팔아 코인을 더합니다(화면의 판매는 늘 일괄이라 `Controller.sell_all`이 작물마다 부름, 이슈 #166). `basket_used`/`basket_cap`/`basket_free`/`basket_value`, 칸 늘리기는 `price_for("basket")`/`buy("basket")`(코인, 최대면 None). 배율 소수점은 작물마다(`_coin_frac` dict) 모읍니다. 화면은 `Controller.harvest`(꽉 차면 `note` 시그널 → `MainWindow.show_note`가 말풍선 창으로 잠깐 안내, 상자 없음)·`Controller.sell_all`(바구니 창 머리의 [판매]: 담긴 작물을 모두 팔고 저장·알림은 한 번, 플레이 기록은 작물마다 `sell` 한 줄. 작물 줄에는 판매 버튼이 없고 레벨별 개수가 늘 보임. 같이 치는 기기는 `guard`로 막힘. 작물 하나만 파는 `Controller.sell`은 화면에서 쓰지 않음)이고, 창은 `ui/windows/basket.py`의 `BasketWindow`(대메뉴 > 바구니, `MainWindow.open_basket`, `basket_win`, 글자는 `view/basket.py`), 상점 > 기능 탭에 "바구니 확장" 줄, 작물 카드 버튼 글자는 `수확`. 디버그 창 게임 탭에 바구니 채우기(`dev: "debug"`)·비우기.
  자동 수확은 다 자란 순간 바로 수확해 화면이 수확 그림을 못 그리므로, 작물마다 자동 수확한 횟수(`auto_count`, 저장 안 함)를 세고 카드·미니 칸(`ui/main/flash.py`)이 늘어난 것을 보면 수확 그림을 잠깐(0.7초) 보여 줍니다.
  같은 방식으로 바구니에 담은 개수(`basket_count`, 손·자동·같이 치는 기기 모두 `_store`에서 셈, 저장 안 함, 팔아도 줄지 않음)를 세어 화면이 담김을 알립니다(이슈 #56, 아래 `ui/main/basket_fx.py`).
  평생 횟수(`keys`, `clicks`, 농장 `counts`): 센 키 입력은 `count_presses`(`press`가 센 것도 여기로)와 `remote_input`이 `total`과 같이 더하고, 클릭은 `click()`이 초당 `CLICK_CAP` 안에서 센 것(보석이 나왔는지와 상관없음)과 `remote_input`의 클릭을 더합니다. 같이 치는 기기의 클릭은 그 기기에서 세지 않고 주 기기가 `remote_input`으로 셉니다. 설정 창 기록 탭 맨 위에 "평생 타이핑 1,234,567 · 클릭 89,012"(`view/record.py`)로 보이고, 키 입력·클릭(`money`)에는 그 글자만 고칩니다. 서버는 `stats.keys_all`·`clicks_all`, `stats_daily.clicks`에 모읍니다(`supabase/migrations/20261215000000_counts.sql`, 아직 화면·순위 RPC 없음).
  서버 배율은 `set_rates`로 넣습니다(저장 안 함, `replace`해도 그대로). 경험치(`_add_exp`, 레벨 부스터와 곱), 작물 자람(`grow_mult`, 작물 부스트와 곱), 수확 코인(`_coin_value`, 손·자동 수확 때 바구니에 담기는 값), 클릭 보석(`gem_chance`, 1을 넘지 않음)에 쓰고, 총 횟수에는 쓰지 않습니다. 뽑기는 `gacha_cost()`(가격 `GACHA_COST`×`gacha_cost`를 반올림(0.5는 올림), 1보다 작게 하지 않음. 화면 가격 `view/gacha.py`와 실제로 빼는 값이 모두 이것), `animal_chance()`(`gacha_animal` 그대로), `gacha_coins()`(코인 보상 = 지금 1,000타당 수입(`income_per_1000`) × `GACHA_COIN_RATIO` 1/3(레벨디자인 v3, 이슈 #216) × `gacha_coin`, `round_price`로 읽기 쉬운 값·최소 10)를 씁니다. 뽑기 결과는 동물·코인·보석 1개(`GACHA_GEMS`, 배율과 상관없음)이고, 동물이 아닌 나머지 확률을 코인 : 보석 = 7 : 1(`COIN_GEM_SPLIT`)로 나눕니다(기본 20/70/10, `gacha_odds()`). 10연속 뽑기는 `do_pulls(n)`(가격×n을 먼저 다 빼고 1회와 같은 규칙으로 n번, 모자라면 아무것도 안 바뀜)이고 `do_pull()`도 이것을 씁니다. 경험치·코인의 소수점 아래는 모았다가 1이 되면 더합니다(저장 안 함). 가격(`income_per_1000`)은 배율 없는 `base_coins`로, 카드에 보이는 수확 코인(`harvest_coins`)은 배율을 곱해 반올림한 값입니다. 배율이 모두 1이면 계산은 예전과 같습니다.
- `core/fmt.py`: 숫자 표시(`fmt`)와 읽기 쉬운 가격으로 반올림(`round_price`).
- `paths.py`: `resource_path`(`resources/` 기준)와 `release_path`(`releases/` 기준).
- `storage/save.py`: `%APPDATA%\쌀먹\data.json`(Mac: `~/Library/Application Support/쌀먹/data.json`, `default_save_dir`) 저장·불러오기와 내보내기·가져오기. `NOT_EXPORTED` / `KEEP_ON_IMPORT`에 컴퓨터마다 다른 창 설정 목록이 있습니다(창 위치, 모니터, 화면 크기 `ui_scale`·`ui_scale_hint_seen`, 닫으면 트레이로 `close_to_tray`, 오락실 `arcade_big`·`day_field_pet` 등). `read_settings(save_dir)`는 QApplication 전에 창 설정만 읽습니다(파일을 고치지 않고 예외 없음, 앱 밖에서 바뀐 파일은 `load`처럼 건너뜀).
- `storage/seal.py`: 저장 파일 봉인. 저장 파일과 내보낸 파일에 `"seal"`(total·farm의 HMAC-SHA256, 창 설정은 빼고)을 같이 씁니다. 키는 빌드할 때 GitHub secret `SAVE_SEAL_KEY`(16진수)로 `scripts/write_seal_key.py`가 만드는 `storage/_seal_key.py`에 있고, 이 파일은 `.gitignore`에 있어 커밋하지 않습니다(`scripts/check.py`가 확인. 저장소가 공개라 키가 올라가면 누구나 다시 봉인할 수 있음). **키는 바꾸지 않습니다.** 바꾸면 모든 사람의 저장 파일이 `edited`로 표시돼 순위에서 빠집니다. 키가 없는 실행(소스 실행, 이 컴퓨터에서 만든 exe)은 `{"by": "source"}`만 쓰고 확인하지 않습니다.
  - 읽을 때(키가 있는 exe만): 봉인이 틀린 파일(`edited`)은 **쓰지 않습니다**(주인 결정 2026-12-05). 봉인이 없을 때는 저장 폴더의 `.seal` 파일(이 컴퓨터가 봉인한 저장을 쓴 적이 있다는 표시)이 있을 때만 `edited`입니다(예전 버전에서 올린 뒤 처음 켤 때는 받아들임).
    - 봉인이 맞는 `.tmp`/`.bak`이 있으면 그 기록으로 되돌리고 바로 `data.json`에 다시 저장합니다. 바뀐 본 파일은 `data.json.edited-<시각>`으로 옮겨 두고(잠겨 옮기지 못하면 실행마다 한 번만 복사), `dev` 표시는 남기지 않으며(쓰는 기록은 정상), 로그 한 줄과 켠 뒤 한 번 안내 말풍선("저장 파일이 앱 밖에서 바뀌어서 마지막 정상 기록으로 되돌렸어요.", `last_load_kind` `"reverted"`)를 띄웁니다.
    - 정상 기록이 없을 때만 예전처럼 그 파일을 `edited` 표시와 함께 씁니다(상자 없음, `last_load_used_edited`).
    - 어느 쪽이든 `store.last_load_edited` → `Controller.remember_load`가 `prefer_server`와 켤 때 기록의 해시(`load_hash`)를 적습니다. 로그인해 있으면 켤 때 동기화가 서버 기록을 **묻지 않고 받습니다**(`decide_start(prefer_server=True)`, 서버 기록이 없으면 이 기록을 올림). 언제인지는 `prefers_server`: 바뀐 파일의 기록을 그대로 쓰는 중이면 늘, 정상 기록으로 되돌렸으면 기록이 켤 때 그대로일 때만(그 뒤 계속 쳤으면 평소대로 판단, 다르면 고르기 상자). 바뀐 파일의 기록을 그대로 쓰는 중(`edited_in_use`, 농장의 `dev`가 아니라 이번에 읽은 결과)이면 그때 가져올 수 있는 백업으로도 남기지 않습니다. 켤 때 판단을 한 번 마치거나(받기·맞추기·올리기·같이 치기·더 새 버전), 로그아웃·불러오기·초기화를 하면 꺼집니다(`drop_prefer_server`). 앱을 다시 켜면 이 규칙은 사라집니다(되돌린 기록이 이미 정상 파일로 저장됐으므로).
    - 앱 밖에서 바뀐 본 파일은 `.bak`으로 돌리지 않습니다(`_rotate_backup`이 `.edited`로 옮김). 그래서 `.bak`은 늘 마지막 정상 기록입니다.
    - 소스 실행이 쓴 파일(`debug`)은 지금처럼 표시만 남기고 씁니다.
  - 불러오기(가져오기): 봉인이 틀린 파일(`IMPORT_EDITED`)과 봉인이 없는 파일(`IMPORT_NO_SEAL`, 내보낸 파일에 버전이 없어 2.7.0 전 파일인지 봉인을 지운 파일인지 알 수 없음)은 받지 않습니다. 그래서 2.7.0 전에 내보낸 파일과 그때 남은 `.sync-*.bak`·`.season-*.bak`은 더 가져올 수 없습니다. 소스 실행이 내보낸 파일이면 `debug` 표시를 남기고, 설정 창의 확인 상자가 가져오기 전에 "가져오면 온라인 순위에서 빠져요"라고 알립니다(`read_import(path, report=True)`, `view/online.py`의 `import_warning`).
  - 진짜 막는 곳은 서버(`supabase/migrations/20261210000000_tamper_guard.sql`)입니다. 빈틈은 `docs/plans/2026-12-04-온라인-계정-동기화-친구-펫서버.md`의 "변경: 기록 변조 막기".
- `update/version.py`: 지금 버전(`VERSION`)과 버전 비교. **버전은 여기 한 곳에서 정합니다.**
- `update/updater.py`: 자동 업데이트입니다. GitHub 접속은 `net/tls.py`의 `context()`(앱에 넣은 루트 인증서를 더함)로 하고, 확인·받기가 실패하면 화면 글은 그대로 두고 진짜 까닭(`UpdateError.detail`)을 `ui/windows/update.py`가 `qt_log.txt`에 한 줄 남깁니다. GitHub 릴리스 조회, 새 버전 고르기, 받기(sha256 확인), exe 교체(이름 바꾸기), 재시작(`--after-update <pid>`), 지난 파일 정리를 맡습니다. 판(설치판/포터블/소스/Mac)은 `edition()`이 정합니다. Windows는 exe 옆의 `installed.txt`로 설치판과 포터블을 나누고, macOS에서 빌드한 앱이면 `MAC`입니다. 포터블은 exe를 바꾸고, 설치판은 설치 파일을 받아 `/VERYSILENT /oldpid=<pid>`로 띄운 뒤 끝나며 설치 파일이 앱을 다시 켭니다. Mac 앱은 zip을 받아 `.app` 옆에 `ditto`로 풀고 `.app`을 이름 바꾸기로 교체(`install_mac`, 실패하면 되돌림)한 뒤 `open -n`으로 다시 켭니다. 켜 둔 부스트는 농장 `boosts` 칸으로 이어지고, 업데이트로 다시 켤 때는 `carry.json`(`storage/save.py`)으로도 넘겨 그 칸에 없는 것(이 칸을 모르는 예전 버전에서 올라올 때)만 켭니다. 설계는 `docs/adr/0001-자동-업데이트.md`, `docs/adr/0002-인스톨러.md`, `docs/adr/0003-macOS.md`에 있습니다.
- `view/`: 위젯 없이 줄 목록과 글만 계산합니다(`game`은 읽기만 함). `shop.py`(상점 줄. 기능 탭은 코인 줄과 보석 줄(레벨 부스터·동물 칸)이 섞이고 줄마다 `cur`가 재화), `gacha.py`(뽑기 탭·결과 글자·도감 칸. 도감 칸은 마이페이지 내동물 탭과 웹이 씀), `info.py`(레벨 표, 작물 정보, 공지 고르기·버전별 패치노트)는 `ui/windows/`의 같은 이름 창과 짝입니다. `cosmetics.py`(스킨·글꼴·효과를 가졌는지/쓰는지, 미리보기, 설정 창 목록에 보일 가진 것만 고르기 `owned_skins`·`owned_effects`·`owned_fonts`와 빈 목록 안내 `OWNED_EMPTY`), `progress.py`(작물 %·레벨 진행 글자), `effects.py`(켤 효과·프레임), `sprites.py`(동물 그림 자르기와 움직임), `monitors.py`(작업표시줄 모니터 고르기), `macro.py`(매크로 경고 글자와 띠·카드 움직임 시간표)는 여러 화면이 같이 씁니다. 새 규칙은 `view/`나 `core/`에 넣어야 Qt 없이 확인할 수 있습니다. 상태를 바꾸는 규칙(동물 켜기, 중복 교환 보상, 초기화·불러오기의 `Game.replace`)은 `core/game.py`에만 있습니다.

처음 만든 tkinter 버전(`TA.py`)은 저장소에서 지웠고 첫 커밋에만 남아 있습니다(`git show b4467b5:TA.py`). 화면 모듈 docstring의 "Tk 버전의 … 자리"는 그 파일의 어느 부분을 대신하는지 적은 것입니다. 기능이 원래 어떻게 동작해야 하는지 확인할 때 위 명령으로 꺼내 봅니다.

## 운영체제 API (`platform/`)

Windows 구현이 기본이고, macOS 구현은 `platform/mac/`에 있습니다. 운영체제는 `sys.platform == "darwin"`으로 고르며, 공용 입구는 `keys.make_poller`, `app.single_module`, `autostart.state`/`set_enabled`입니다.

- `keys.py`: `GetAsyncKeyState`를 10ms마다 읽어 전체 키 입력을 감지합니다. 새로 눌린 키만 셉니다. CPU를 아끼려고 먼저 `GetLastInputInfo`(마지막 입력 시각)를 보고, 입력이 없고 눌린 키도 없으면 그 검사는 건너뜁니다(입력 뒤 5번과 10번마다 한 번은 늘 전부 검사). `make_poller`가 운영체제에 맞는 폴러를 만듭니다.
- `single_instance.py`: 뮤텍스(`Local\ssalmeok`)로 두 번 실행을 막고, 이미 켜진 창을 앞으로 가져옵니다. 설치 파일(`AppMutex`)도 이 이름으로 앱이 켜져 있는지 봅니다. 켜진 창이 트레이로 숨어 있을 수 있어 등록 창 메시지(`ACTIVATE_NAME`)를 보내고 그 앱이 스스로 보입니다(`MainWindow.nativeEvent` → `is_activate` → `bring_to_front`). 보이는 창은 예전처럼 `ShowWindow`로도 앞으로(메시지를 모르는 예전 버전).
- `autostart.py`: `HKCU\...\Run`의 값 `ssalmeok`으로 윈도우 시작 시 자동 실행을 켜고 끕니다. 설정 창 스위치는 저장한 설정이 아니라 이 레지스트리 값을 보여 줍니다.
- `elevation.py`(이슈 #108): 설정 > 일반의 **[관리자 권한으로 다시 켜기]**(글자 `view/elevation.py`)가 씁니다. 일부 컴퓨터는 일반 권한으로는 키보드·마우스 입력을 셀 수 없어서 관리자 권한이 필요합니다. 줄은 Windows에서 지금 일반 권한이고 UAC로 같은 계정을 올릴 수 있을 때만 보입니다(`offered`: `IsUserAnAdmin` 거짓 + 토큰 올림 종류 `Limited`. macOS·이미 관리자·표준 사용자(다른 계정 암호를 물어 저장 폴더 `%APPDATA%`가 갈라짐)에서는 숨김). 누르면 `MainWindow.restart_app(admin=True)`가 기존 다시 켜기와 같이 부스트 넘김·저장을 한 뒤 같은 명령줄(`updater.relaunch_command`, `--restart <pid>`)을 `ShellExecuteW`의 `runas`로 띄웁니다(`relaunch_as_admin`, 띄우는 동안만 환경 변수를 `clean_env`로 바꿈). 성공(`OK`)이면 이 프로세스가 끝나고 새 프로그램이 `--restart`로 기다렸다가 켜집니다. UAC에서 [아니요](`CANCELLED`, ShellExecute 5 또는 오류 1223)나 실패(`FAILED`)면 넘길 파일만 지우고 그대로 계속 실행하며 말풍선 한 줄만 보입니다. 윈도우 시작 시 자동 실행은 일반 권한 그대로입니다(관리자 자동 실행은 작업 스케줄러가 필요해 범위 밖). 관리자 권한으로 켠 쌀먹의 뮤텍스는 일반 권한 프로세스가 열지 못하므로(접근 거부) `single_instance`는 그것을 '이미 켜져 있음'으로 봅니다. 테스트 `tests/test_elevation.py`(`shell_execute`를 바꿔 끼워 진짜 UAC는 띄우지 않음).
- `log.py`: 파이썬 오류는 `%APPDATA%\쌀먹\qt_log.txt`, 프로그램이 갑자기 꺼지는 오류는 `crash.log`에 남깁니다(Mac은 저장 폴더 `~/Library/Application Support/쌀먹/`). exe에는 콘솔이 없으니 빌드한 exe를 디버깅할 때는 이 두 파일부터 봅니다.
- `mac/` (macOS 전용, pyobjc는 함수 안에서만 import하므로 Windows에서도 import·테스트 가능):
  - `events.py`: 이벤트 종류만 보고 키/클릭/탭 다시 켜기/무시를 고르는 순수 규칙과 횟수 카운터. 키 코드는 읽지 않고, 길게 눌러 생긴 반복(autorepeat)은 세지 않습니다.
  - `keys.py`: `MacKeyPoller`. Quartz 이벤트 탭(듣기만)을 따로 만든 스레드의 CFRunLoop에서 돌리고, 화면 스레드의 `timer`(20ms)가 모인 횟수를 `on_press(n, times)`/`on_click`으로 넘깁니다. `times`는 키마다 누른 시각(`time.monotonic`)이라, 화면 스레드가 늦어 한 번에 많이 넘어가도 매크로 막기가 실제 빠르기로 봅니다. 입력 모니터링 권한이 없으면 3초마다 다시 확인합니다.
  - `permission.py`: 입력 모니터링 권한 확인·요청(`CGPreflightListenEventAccess`/`CGRequestListenEventAccess`)과 시스템 설정 주소. 안내 창은 `ui/windows/permission.py`.
  - `single.py`: 한 번만 실행. 저장 폴더의 `ssalmeok.lock`(`QLockFile`, `setStaleLockTime(0)`)과 이미 켜진 창 부르기(`QLocalServer`).
  - `launch_agent.py`: 로그인 시 자동 실행 `~/Library/LaunchAgents/com.ssalmeok.app.plist`(`open -a <앱>`). 설정 창 스위치는 이 파일을 그대로 보여 줍니다.
  - `windows.py`: Dock 위 동물 창을 모든 데스크톱(Spaces)에 보이게 합니다(진짜 Mac 화면일 때만).

## Qt 화면 (`ui/`)

- `app.py`의 `main()`: 업데이트 직후(`--after-update <pid>`)나 설정에서 다시 켠 뒤(`--restart <pid>`)라면 이전 프로세스가 끝나기를 기다립니다(공지는 업데이트 뒤에만 열고, 부스트는 둘 다 이어 받음). 그다음 저장 파일의 창 설정만 읽어 **화면 크기**를 정합니다(`view/scale.py`의 `apply_env`: `ui_scale`이 100이 아니고 사용자가 `QT_SCALE_FACTOR`를 직접 정하지 않았으면 `QT_SCALE_FACTOR`와 표시 `SSALMEOK_UI_SCALE`을 넣음. QApplication 전에만 정할 수 있고, Windows·Mac 화면 배율 위에 곱해짐. 다시 켤 때 `updater.clean_env`가 우리가 넣은 값만 빼서 새 프로그램이 설정을 다시 읽음). 그다음 오류 기록을 켜고, 한 번만 실행되게 하고, 글꼴을 등록하고, `MainWindow`를 엽니다. exe로 실행 중이면 지난 업데이트에서 남은 `.old`도 지웁니다. Mac에서는 창 부르기 서버를 열고, 입력 모니터링 권한이 없으면 안내 창을 띄웁니다.
- `ui/controller.py`의 `Controller`: `Game`, 설정 dict, 저장 상태(`unsaved`)를 가진 모든 동작의 입구입니다(`buy`, `preview`, `set_skin`, `pull`, `toggle_animal`, `set_switch`, `reset`, `import_data`, `save_now` 등). 상태를 바꾸면 `changed(frozenset)`로 바뀐 종류를 알립니다: `money`(코인·보석·경험치·작물 자람·부스트), `crops`(작물 구성·레벨·자동 수확), `animals`, `cosmetics`(스킨·글꼴·효과·미리보기), `settings`, `online`(로그인·닉네임·권한·동기화 상태, 저장할 것 없음), `pet_preview`(펫 걷기 미리보기를 켜거나 끔, 저장할 것 없음), `all`(초기화·불러오기·서버 기록 받기). 여러 동작을 한 번에 알리려면 `with ctl.hold():`로 묶습니다. 매크로 의심이 켜지고 풀릴 때는 `changed`가 아니라 `suspect_changed(bool)`을 보냅니다(키 입력·`tick`에서 확인, 디버그 창 '매크로 경고 보기'는 `debug_toggle_suspect`). 사용자가 한 동작을 바로 저장할 때(`emit(..., save_now=True)`: 사기·팔기·뽑기·우편 받기·설정 등)는 `acted`도 보내고, 주 기기의 `OnlineService`가 이것으로 3초 뒤(`SOON_MS`) 올립니다(바뀐 종류로 고르지 않음: 판매·우편 코인처럼 `money`만 바뀌는 동작이 빠져 그 사이 주 기기를 넘기면 사라졌음, 이슈 #173). 키 입력으로 바뀌는 것은 1분마다. 창들은 `MainWindow`의 함수가 아니라 `ctl`만 부릅니다.
- `ui/main_window.py`: 중심이 되는 `MainWindow`입니다. 기본 화면(상단 바 + 작물 카드 + 아래 막대)과 미니 화면의 틀, 기본/미니 전환, 별도 창 열기를 맡고 `ctl.changed`를 받아 화면을 고칩니다. 바탕·배경 그림·효과는 `ui/main/backdrop.py`가 그립니다. `restart_for_update(exe)`와 `updates`(업데이트 관리)는 `update.py`가 씁니다.
  - **닫기**(이슈 #109, `ui/main/tray.py`의 `TrayKeeper`, 규칙 `view/tray.py`): 상단 ✕·Alt+F4 등으로 닫으면(`closeEvent`) 설정 `close_to_tray`(컴퓨터마다, True/False/없음)대로 합니다. True면 창과 별도 창만 숨기고 키 세기·게임·자동 저장·온라인·작업표시줄 동물은 그대로(그리기만 쉼), 트레이(macOS 메뉴바, `QSystemTrayIcon`) 아이콘을 누르면 다시 보이고 우클릭 메뉴는 열기 / 종료. 없으면(예전·새 사용자 모두) 처음 닫을 때 [트레이로 보내기] / [완전히 끄기] / [취소] 상자로 묻고 저장(Esc·✕는 닫기 취소). 트레이를 쓸 수 없는 컴퓨터, 화면 없는 실행(offscreen·minimal, 테스트·CI)이면 늘 끄고, 창이 안 보이거나 최소화돼 있으면 묻지 않고 끔(`can_ask`, 코드가 부른 닫기가 상자에 막히지 않게. 테스트는 `available`·`can_ask`를 바꿔 끼우고 아이콘은 가짜 `icon_class`). 진짜 끄는 길(우클릭·트레이 메뉴의 종료, 업데이트·설치판 업데이트·다시 켜기)은 `quit_app()`(`_quitting`), 로그오프·macOS Dock 종료(`quit_requested`: `app.py`의 `App`이 `QEvent.Quit`을 기억, Qt 6은 닫기를 무시하는 창이 있으면 끝내기를 취소하므로)도 끔. 두 번째로 켜면 `bring_to_front`(Windows 등록 메시지, Mac `single.listen`). 테스트 `tests/test_tray.py`.
- `ui/online.py`의 `OnlineService`(`ctl.online`, `Controller.start_online`이 만듦): 온라인 기능(계정, 기록 동기화, 친구·순위, 권한)의 입구입니다. 통신은 `net/`이 하고, 여기서는 스레드에서 부른 결과를 `finished` 시그널로 받아 상태(`status`: `off`/`synced`/`syncing`/`offline`/`conflict`/`outdated`/`helper`, `profile`, `error`, `notice`, 같이 치기 `helping`/`helpers`)를 바꾸고 `changed({"online"})`를 알립니다.
  - 켤 때 기억해 둔 로그인(`platform/secret_store.py`)을 되살리고, 프로필을 받고, 동기화 시작 판단(`SyncEngine.check_start`)을 합니다. 서버에 닿지 않으면 `offline`만 보이고 오류 상자는 띄우지 않습니다. 60초마다 바뀐 기록이 있을 때만 올리고, 창을 닫을 때 최대 약 2.5초 한 번 더 올립니다(`shutdown`).
  - 서버 기록을 받아 쓸 때는 불러오기와 같은 길(`Controller.apply_synced` → `Game.replace`, 저장, `changed(all)`)입니다. 충돌과 같이 치는 중 막힌 동작은 `asker`(`ui/windows/sync_choice.py`의 `DialogAsker`)로 묻고, 고르지 않은 기록은 저장 폴더에 `data.json.sync-<시각>-<local|server>.bak`으로 남습니다.
  - **여러 기기에서 같이 치기(2.5):** 같은 계정의 다른 기기가 주 기기로 켜 있으면 묻지 않고 '같이 치는 기기'(`helping`)가 됩니다. 같이 치는 기기는 키 입력·클릭 **횟수만** 우편함(`press_inbox`)에 보내고(10초마다, 끌 때도), 20초마다 서버 기록으로 화면을 맞추며(`Controller.apply_mirror`), 서버 기록을 올리지 않습니다. 농장을 바꾸는 동작은 `Controller.guard`가 막고 `blocked` 시그널 → 안내 상자([여기를 주 기기로]). 주 기기는 우편함을 읽어 `Controller.remote_input`(→ `Game.remote_input`)으로 반영하고 바로 올리며, 30초마다 '켜 있음'(`touch_save`)을 알립니다. 주 기기가 꺼져 2분이 지나면 같이 치던 기기가 이어 받습니다. 같이 치는 기기(웹 앱의 폰 흔들기)는 보석도 우편함으로 보낼 수 있고, 주 기기는 그 수를 확률 없이 그대로 더합니다(어디까지 더했는지는 `saves.absorbed_gems`, 이 칸이 없는 예전 서버면 빼고 씀. PC는 보석을 보내지 않음). 밀린 횟수는 `sync.json`에 남아 다시 켜도 보냅니다. 정확히 한 번 세기(누적 우편함 + `saves.absorbed` 반영 위치 + 묶음 번호 + 비교해서 고치기)와 알고 있는 빈틈은 `docs/plans/2026-12-04-온라인-계정-동기화-친구-펫서버.md`의 "변경: 여러 기기에서 같이 치기".
  - **전체 초기화**(예전 시즌, 이슈 #219, `docs/adr/0007-전체-초기화.md`): 켤 때 판단(`SyncEngine.check_start`)이 지금 초기화 번호(`current_season`)도 읽어 `net/sync.py`의 `season_plan`으로 맞춥니다. 관리자가 `admin_full_reset`을 하면 서버가 모든 `saves`를 새 농장(`{"season": N}`, 주 기기 없음)으로 바꿔 두므로, 서버 기록이 있고 이 컴퓨터 기록만 지난 번호면 묻지 않고 **받습니다**(`data.json.season-<번호>.bak`(있으면 `-2`, `-3`…, 덮어쓰지 않음)을 남김). 받은 서버 기록에 `device_id`가 없으면 받은 뒤 바로 올려 이 기기가 주 기기가 됩니다. 서버 기록이 지난 번호면(서버 초기화 전 기록) 초기화(`season_reset` = 새 농장)해서 `Controller.apply_season`으로 쓰고 올립니다. 올리기가 `season_changed`로 거절되면(`SeasonChangedError`) 켤 때 판단을 한 번 다시 합니다. 서버 펫 확인이 새 번호를 알려 주면(`Controller.set_server_season` → `OnlineService.season_seen`) 바로 다시 판단합니다. 초기화되면 안내를 번호마다 한 번(`RESET_NOTICE` "관리자가 모든 기록을 초기화했어요. …", `notice`와 묻지 않는 상자 `DialogAsker.season_started`). 새 계정 첫 올리기(서버 기록 없음, 이 기기에서 맞춘 적 없음)는 초기화하지 않고 번호만 바꿉니다. 같이 치는 기기·더 새 버전 기록은 건드리지 않습니다. 번호 함수가 없는 서버면 예전처럼 동작하고 `season` 칸도 보내지 않습니다.
  - 로그인하지 않았으면 서버에 아무것도 묻지 않고 `sync.json`도 만들지 않습니다(초기화도 없음). 토큰·로그인 코드는 어디에도 적지 않습니다.
  - **실시간 초인종**(ADR 0006 2단계, `ui/live.py`의 `LiveLink`, `OnlineService.live`): `OnlineService.start`가 연결 하나를 열어 `policy` 채널(로그인 없이)에 들어가고, 프로필을 받고 역할이 정해지면 비공개 `user:<내 id>`에 들어갑니다. 상태가 바뀔 때마다(`OnlineService.changed` → `live.update()`) 역할에 맞춰 다시 들어가고, 로그아웃·다른 계정이면 나옵니다. 토큰은 함수로 넘겨 들어갈 때마다 그때 토큰을 쓰고, REST가 새로 받으면 5초 안에(`fast_tick` → `refresh_token`) 들어간 채널에 알립니다. 끌 때(`shutdown`) 닫기는 다른 스레드에 맡기고 최대 0.5초만 기다립니다.
    - 같이 치는 기기: `saves` 바뀜(postgres_changes, 본인 줄) → 곧 `mirror`. 알림 중 주기 조회는 20초 → 2분(`net/sync.py`의 `MIRROR_LIVE_EVERY`).
    - 주 기기: `press_inbox` 바뀜 → 곧 `absorb`. 알림 중 10·30초 → 2분(`ABSORB_LIVE_EVERY`). **주 기기는 `saves`를 듣지 않습니다**(자기 `touch_save`가 30초마다 와서 메시지 한도를 씀, ADR "요금제 상한").
    - 그 밖의 상태(충돌 고르기·더 새 버전·다른 기기)는 표 구독 없이 우편·Presence만(`WATCH`).
    - 알림은 `Bell`(`ui/live.py`)로 0.3초 모아 한 번 하고, 동기화 일이 줄에 있으면 1초 뒤 다시(30번까지). 채널에 (다시) 들어가면 한 번 읽어 끊긴 사이를 메우고, 끊기면 원래 간격 그대로입니다. 쓰기(올리기·보내기·`touch_save`)는 모두 REST 그대로입니다.
    - **Presence**(키 = 기기 id, meta `{device, name, role, app}`)는 빨리 알아채는 데만 씁니다: 같이 치는 기기는 주 기기(role `main`)가 빠지면 바로 한 번 읽고 돌아올 때까지 20초 간격으로(이어 받기 기준은 `updated_at` 2분 그대로), 주 기기는 다른 기기가 주 기기로 나타나면 바로 `touch_save`로 이어 받겼는지 확인합니다. 진실은 늘 REST(`touch_save`, `updated_at` 120초 규칙)입니다.
    - 상단 동그라미 말풍선 끝에 " · 실시간 연결됨"(`view/online.py`의 `LIVE_TIP`, 동기화됨·같이 치는 중일 때만).
    - 실시간 서버에 닿지 않으면(오프라인, 닫힌 주소, 접속 상한) 아무 알림도 없고 모든 것이 예전 주기 조회 그대로입니다. `client`를 넣어 만든 `OnlineService`(테스트)는 `realtime=` 을 주지 않으면 연결하지 않습니다. 테스트 `tests/test_live.py`(가짜 Realtime 서버 + `FakeCloud`).
- `ui/pet_sync.py`의 `PetSync`(로그인 없이, 설계 `docs/plans/2026-12-04-정책-예약-적용.md`): 켤 때 받아 둔 펫·콘텐츠·`rates.json`(배율·다음 예약·정책 번호·서버 시각 차이, 없으면 기본값)을 바로 쓰고, 잠시 뒤(`PET_SYNC_FIRST_MS`) 한 번 전체(`game_policy`·펫·콘텐츠·초기화 번호·공지)를 받습니다. 그 뒤 1분마다(`POLICY_CHECK_MS`) `policy_head`로 **정책 번호만** 묻고, 마지막으로 다 받은 번호와 다를 때만 전체를 다시 받습니다(`check_now()`는 늘 전체). 펫·콘텐츠·배율·공지를 모두 잘 받았을 때만 그 번호를 적습니다(공지 함수가 없는 서버면 공지는 건너뜀). 공지 글이 바뀌면 `notice_changed`를 보내 열린 공지 창이 다시 그립니다.
  - **서버 시각**: `net/policy.py`의 `CLOCK`(`ServerClock`)이 서버 답의 `now`와 이 컴퓨터 시계의 차이를 기억하고, 예약 비교는 늘 그 추정값(`server_now()`)으로 합니다(컴퓨터 시계가 틀려도 모든 앱이 같은 때 바뀜).
  - **예약**: 배율 예약(`next.at`)과 콘텐츠의 가장 이른 미래 `effective_at` 중 이른 때에 한 번짜리 타이머 `due`(최대 `DUE_MAX_MS` 1시간마다 다시 계산)를 걸고, 울리면 `apply_schedule()`이 받아 둔 값만 다시 합칩니다(그때 서버를 부르지 않음).
  - **실시간 초인종**: `ctl.online.live`의 `policy` 알림(번호)을 받으면 0~8초(`POLICY_BELL_SPREAD_MS`, 모든 앱이 한꺼번에 묻지 않게) 뒤 정책 번호를 묻습니다. 알림의 번호가 이미 다 받은 번호면 묻지 않고, 채널에 (다시) 들어가면 한 번 묻습니다. 들어가 있는 동안 1분 타이머는 받아 둔 파일 확인만 하고 서버에는 10분(`POLICY_LIVE_MS`)에 한 번 묻습니다(고칠 파일이 있으면 그대로 전체를 받음). 끊기면 1분마다.
  - **받았다고 알리기**: 로그인했으면 새 번호를 적용한 뒤와 5분마다(`POLICY_SEEN_MS`) `OnlineService.report_policy` → `policy_seen(번호, VERSION)`. 서버가 더 큰 번호를 돌려주면 바로 다시 받습니다. 로그인하지 않았으면 아무것도 보내지 않습니다.
  - **바꿔치기 막기**(`net/filecheck.py`): 플레이어가 `<저장 폴더>/pets/`·`content/`의 받아 둔 파일을 다른 그림·글꼴로 바꿔도 쓰지 않습니다. 기대 지문은 서버 지문(펫 `motions[].sha`, 콘텐츠 `files[].sha`), 없으면(예전 행) 받을 때 적은 sha256. 확인한 파일의 (크기, 고친 시각 ns, 파일 번호)를 각 `index.json`의 `"checked"`에 적어 두어 그대로인 파일은 `os.stat`만 합니다. 켤 때 `PetCache.animals`·`ContentCache.items`(화면 스레드, 읽기만)가 다른 파일을 빼고(펫은 그림 없는 펫처럼, 콘텐츠는 내장·기본 모양, 글꼴도 등록 안 함) `_repair`를 적습니다. 확인 스레드에서는 매번(1분 확인 포함) 먼저 `verify()`가 다른 파일을 지우고, 하나라도 있거나 `_repair`가 남았으면 번호만 묻지 않고 전체를 받아 다시 받습니다(모두 멀쩡하면 서버에 더 묻지 않음, 오프라인이면 지운 채로 1분마다 다시). 다시 받으면 목록이 같아도 그림 캐시를 비웁니다(`core.animals.touch`, `content_sync.refresh`). 켤 때마다 확인 스레드의 첫 `verify()`는 기록을 믿지 않고 모든 파일을 한 번 읽습니다(기록을 손으로 고친 경우). 펫·콘텐츠의 고칠 일은 따로 지우고, 고칠 일로 전체를 받았는데 두 번 이어 안 고쳐지면 그 뒤로는 10분(`REPAIR_BACKOFF_S`)에 한 번만 전체를 받습니다. 읽기 전용 파일은 쓰기 권한을 켜고 지우거나 바꿔 넣습니다. 캐시 목록의 id·경로는 `ID_RE`·`safe_path` 모양만 씁니다. 내장 `resources/`는 확인하지 않습니다. 테스트 `tests/test_cache_verify.py`.
  - **예전 서버**: `policy_head`/`game_policy`가 없으면(404·PGRST202) 예전처럼 5분마다(`PET_SYNC_EVERY_MS`) 전체(`game_rates` 포함)를 받습니다. 오프라인이면 조용히 지난 값 그대로입니다. 배율이 1이 아니면 상단 바에 작은 표시(`topbar.update_rates`, 글자는 `view/rates.py`, 말풍선에 전부)가 보입니다.
  - 창: `ui/windows/account.py`(로그인, 첫 닉네임, 닉네임 바꾸기, 로그인 방법 연결·끊기, 계정 합치기, 로그아웃, 계정 삭제), `social.py`(순위 창: 순위·농장 요약. 친구 관리는 마이페이지 친구 탭(이슈 #158). 누적과 오늘·이번 주·이번 달 기간 순위를 고르고(위 두 줄: 기간 / 전체·친구), 기간 순위는 서버 `period_leaderboard`·`my_periods`(`net/social.py`)로 그 기간에 친 수·내 기록·바로 전 기간을 보여 줌. 고른 기간은 앱이 켜 있는 동안만 기억. 예전 '이번 시즌' 기간과 닉네임 옆 회차는 없앰(이슈 #219, 서버는 예전 앱을 위해 그 열을 계속 돌려줌)), `roles.py`(주인만, 관리자 주기·빼기. 권한 이름은 주인 / 관리자 / 일반. 서버가 앱이 모르는 권한(예전 펫 담당 `pet_admin` 등)을 주면 일반으로 보임: `view/online.py`의 `known_role`), `admin.py`(관리자·주인만, 탭 배율·초기화·매크로 의심 등. 아래), `content/`(관리자·주인만, 콘텐츠 관리(펫 포함). 아래). "마이페이지"(아래)·"순위"(순위 창)는 대메뉴(상단 대메뉴 판과 우클릭 "메뉴 >")에, 우클릭 메뉴에는 주인만 "권한", 관리자·주인만 "관리"·"콘텐츠 관리"가 보이고(따로 있던 "펫 관리"는 콘텐츠 관리 창의 펫 탭으로 합침), 상단 바의 작은 동그라미(`topbar.SyncDot`)가 동기화 상태를 보여 줍니다(로그인했을 때만).
  - **닉네임**: 2~12자, 글자 수로 셈(`len`, 한글·영문 모두 1자, 앞뒤 공백 뺌). 규칙은 `net/account.py`의 `check_nickname`·`nickname_problem`이고, 서버도 같은 규칙입니다(`20261204000000_init.sql`의 `profiles_nickname_length` 검사와 트리거 `profiles_check_nickname`, 어기면 `nickname_invalid`). 입력 칸은 공백 자리로 몇 자 더 받고, 글자 수(`3/12자`)와 칸 아래 안내로 알리며 넘으면 버튼을 끕니다(화면 글은 `view/online.py`의 `nick_*`). 처음 정하기(`OnlineService.create_profile`)는 무료, 바꾸기는 보석 `NICK_GEMS`개: 계정 창 [닉네임 바꾸기] → 칸·보석 값 줄 → 확인 상자 → `Controller.change_nickname`(같이 치기 중이면 `guard`로 막음, 보석이 모자라거나 이름이 같으면 보내지 않음) → `OnlineService.set_nickname` → 서버가 바꿨을 때만 `Game.pay_gems`로 빼고 저장·`changed(money)`(평소 동기화로 올라감, `dev` 표시 없음). 실패하면 빼지 않고 칸 아래에 오류. **알고 있는 빈틈:** 보석은 이 컴퓨터 기록에 있어 서버는 보석을 보지 않습니다(앱을 고치면 보석 없이 바꿀 수 있음). 기다리는 동안 보석을 다른 데 썼으면 가진 만큼만 뺍니다. 계획은 `docs/plans/2026-12-06-닉네임-규칙.md`.
  - **닉네임 자동완성**(이슈 #84, `ui/widgets/nickname.py`, 규칙은 `view/nickname.py`, 테스트 `tests/test_nickname_complete.py`): 권한 창 찾기 칸·친구 찾기 칸·관리 창 기록 탭 닉네임 칸(`NicknameEdit`)과 관리 창 우편 '받는 사람' 칸(`attach_names`)이 씁니다. 치다가 0.3초 멈추면(공백 뺀 1자부터) `OnlineService.call`로 서버 `find_profiles`(앞부분·대소문자 무시·최대 20명, 로그인한 사람 누구나)를 스레드에서 부르고, 그새 또 쳤으면 늦은 답은 버립니다(번호). 로그인하지 않았거나 오프라인·오류면 조용히 목록 없음. 목록은 칸 아래 작은 창(`Qt.ToolTip`, 포커스를 가져가지 않아 계속 칠 수 있음, 스타일 `QListWidget#nickpop`)이고 ↑↓·Enter·클릭으로 고르고 Esc·칸 밖 클릭·포커스 잃음으로 닫습니다(고른 줄이 없으면 Enter는 평소대로: 찾기 / 줄바꿈). 줄은 '닉네임 · 관리자'(친구 찾기는 '친구'·'요청 보냄'), 칸에는 닉네임만 들어갑니다. 권한 창·친구 찾기는 고르면 바로 그 닉네임으로 찾아 줄을 보이고, 기록 탭은 바로 그 사람 기록을 봅니다(내 닉네임은 권한 창 목록에만, 친구 찾기에서는 뺌: `Social.find_profiles(include_self)`). 우편 받는 사람 칸은 쉼표·줄바꿈으로 나눈 이름 중 **커서가 있는 이름 하나만** 자동완성하고(이름 안의 공백은 이름의 일부: '관리 이자'), 고르면 그 이름만 바꾸고 ', '를 붙입니다(되돌리기 한 번에). 이미 적은 이름은 목록에서 뺍니다.
  - 관리 창 `ui/windows/admin.py`(글자·규칙은 `view/admin.py`, 통신은 `net/admin.py`의 `Admin`, 창이 `svc.client`·`svc.auth`로 그때그때 만듦): 탭은 배율·초기화·매크로 의심·적용 현황·오락실·공지·우편·기록·퀘스트(`ADMIN_TABS`). **퀘스트** 탭(이슈 #160·#161, 설계 8.9, 글자·검사 `view/admin.py`의 `quest_*`)은 `quest_config`를 받아 일일·도전과제 줄마다 이름·목표(도전과제는 단계 간격·최대 단계, 0 은 끝없음)·보석·숨김을 고치고, 일일은 정해진 종류로 [줄 더하기](12줄까지, 적용 전의 새 줄만 [빼기])를 하며, 확인 뒤 [적용]하면 `admin_set_quests`로 예약 없이 바로 바뀝니다(있던 줄은 지우지 못하고 숨김만, 도전과제 종류 고정, 주간은 '준비 중'). 도전과제 줄마다 [물건 고르기]로 우편 탭과 같은 고르기(동물·스킨·효과·테두리, 5줄까지)를 펼쳐 보상 물건을 정하고, 1회성 줄(이슈 #224)은 최대 단계 칸이 없고 단계 1로 고정입니다(종류에 따라 목표도 고정). **기록** 탭(이슈 #71, 설계 `docs/plans/2026-12-06-플레이-기록.md`)은 닉네임을 쓰고 종류(모두·뽑기·구매·판매·우편 받기·…)를 골라 [보기]하면 `admin_game_log`로 그 사람의 최근 플레이 기록을 보입니다(일어난 때·기기·앱 버전, 종류별 값: 뽑기 결과(동물 이름·새/중복·코인·보석 합계), 산 것과 값·앞뒤 코인·보석, 판 것, 우편 물건별로 실제로 받은 수와 못 받은 까닭(이미 가짐·최대), 서버 기록으로 바뀌기 전후 요약과 줄어든 동물. 서버에 닿은 때가 5분 넘게 늦으면 알림, 글자 `view/game_log.py`, 통신 `net/game_log.py`의 `GameLog.admin_log`). 서버는 농장을 보지 않으므로 '앱이 알려 준 것'의 기록입니다(로그인하지 않고 한 일·이 기능이 들어가기 전·웹 버전의 일은 없음). **우편** 탭(운영 우편, 이슈 #69, 설계 `docs/plans/2026-12-06-운영-우편.md`)은 받는 사람(닉네임을 쉼표·줄바꿈으로, 또는 '전체에게 보내기': 보내는 때 있던 계정), 제목(필수 40자)·내용(500자), 보석 0~1000·코인 0~10,000,000, 물건(종류 → 지금 표(내장 + 서버 콘텐츠·펫)의 이름 → 개수 → [더하기], 줄마다 [빼기], 20줄까지, 글자 `view/mail.py`), 기한(선택, `WhenPicker`), 미리보기 한 줄을 받고, [보내기]는 `admin_mail_recipients`로 확인(모르는 닉네임이 있으면 안내만, 아무에게도 보내지 않음) → 받는 사람 수를 적은 확인 상자 → `admin_send_mail` → 결과 카드입니다. 아래에 최근 보낸 우편(`admin_mail_list`: 제목·받는 사람 수·받은 수·보상·보낸 때·기한). 통신은 `net/mail.py`의 `Mailbox`. **공지** 탭은 서버 공지(`game_notice`)를 입력 칸에 넣고 글자 수·미리보기(마크다운)를 보여 주며, 4000자를 넘으면 [적용]을 끕니다. [적용]은 한 번 묻고 `admin_set_notice`로 바로 바꾸고(예약 없음), 이 컴퓨터도 `pet_sync.ensure(ctl).check_now()`로 바로 받습니다. [되돌리기]는 쓰던 글을 버리고 서버 글로 돌아갑니다. **배율** 탭은 경험치·작물 자라는 속도·수확 코인·클릭 보석 확률·뽑기 코인·뽑기 가격을 0.1~10(0.1씩), 뽑기 동물 확률을 1~100%(서버에는 0.01~1)로 정하고, 맨 아래 '적용 시각'(`ui/widgets/when.py`의 `WhenPicker`: 끄면 서버가 2분 뒤로, 켜면 고른 시각, 90초~30일 밖이면 보내지 않고 `policy_too_soon`/`policy_too_late` 한국어)을 고릅니다. [적용]은 예약된 값(없으면 지금 값)에서 바꾼 칸만 `admin_set_rates(p_rates, p_at)`로 보내고(3보다 큰 배수가 있으면 한 번 더 물음), 돌려받은 `at`을 "언제 바뀜"으로, 예약된 배율 카드와 칸마다 "지금 서버 ×1 → 예약 ×2"를 보여 줍니다. **적용 현황** 탭은 `admin_policy_status`로 "켜 있는 N명 중 M명이 최신 정책을 받았어요", 다음 배율 예약, 예약 중인 콘텐츠, 켜 있는 사람(닉네임·앱 버전·정책 번호·마지막으로 알린 때)을 보여 주고 이 탭이 보이는 동안 30초마다 다시 받습니다. **초기화** 탭(이슈 #219, `docs/adr/0007-전체-초기화.md`, 글자 `view/admin.py`의 `RESET_*`)은 지금 초기화 번호와 경고, [전체 초기화](`ResetDialog`: 확인 문구 '전체 초기화'(`net/admin.py`의 `RESET_PHRASE`)를 그대로 쳐야 버튼이 켜짐 → `Admin.full_reset`이 지금 앱 `VERSION`을 최소 버전으로 보냄 → `admin_full_reset`, 결과 카드에 새 번호·바꾼 기록 수·환영 우편 수). 서버는 모든 `saves`를 새 농장으로 바꾸고 순위 요약·기간 순위·같이 치기 우편함·퀘스트(받은 기록과 서버가 센 1회성 과제 표시 `quest_marks`)·대표·오락실·운영 우편을 지우며 환영 우편(달팽이)을 다시 넣습니다(계정·닉네임·친구·플레이 기록은 남김, `supabase/migrations/20270101000000_full_reset.sql`, `quest_marks` 지우기는 `20270101000040_quest_items.sql`이 다시 만든 함수). **매크로 의심** 탭은 `admin_flagged` 목록(닉네임·레벨·총 입력·까닭·마지막으로 올린 때)과 [풀기](`admin_clear_flag`, 확인 상자. 표시를 끄고 하루 기준을 새로 잡고, 그 사람 `saves.farm`의 `dev` 표시(`debug`·`edited`)도 지움(이슈 #131, `20261228000000_clear_flag_dev.sql`). 안 지우면 다음 올리기에서 같은 까닭으로 다시 표시됨. 알고 있는 빈틈: 그 사람 컴퓨터의 저장 파일에는 `dev`가 그대로라 그 기록을 다시 올리면 다시 표시됨). **오락실** 탭은 1등/2등/3등 보상(0~1000, 1등 ≥ 2등 ≥ 3등이 아니면 `arcade_order_problem` 문제 글)·최소 판 시간(0~600초)을 정하고, '고급'(접혀 있음)에서 게임별 칸(`view/admin.py`의 `GAME_ROWS`)을 정합니다: 단어 소나기는 초당 최대 글자(1~30)·단계당 단어(5~100), 두더지 잡기는 초당 최대 클릭(`max_cps` 1~30, 기본 8), 밤의 농장 지키기는 초당 최대 처치(`max_kps` 1~30, 기본 8), 낮의 들판 지키기는 초당 최대 처치(`swarm_kps` 1~100, 기본 40)(`net/arcade.py`의 `Arcade`, 설정은 로그인 없이 읽는 `arcade_config`로 받음). 범위 밖 값은 `view/admin.py`의 `arcade_problems`가 문제 글로 보이고 [적용]을 끕니다. [적용]은 바꾼 칸만 `admin_arcade_config`로 보내며(서버가 준 칸만 바꾸므로 나머지는 그대로), 돌려받은 설정 전체를 새 기준으로 삼습니다. 서버는 새 숫자를 다음에 끝나는 판부터 적용하고 앱은 1분 안에 받는다는 안내 한 줄이 있습니다. 아래에는 게임을 골라 이번 주 상위 10판(`admin_arcade_top`: 닉네임·점수·걸린 시간·언제)과 [무효](확인 상자 뒤 `admin_arcade_void`, 순위에서만 빠지고 이미 준 보석은 그대로, 뒤에 목록을 다시 받음)가 있습니다. 목록은 기본으로 사람마다 최고 판 하나만 보이고(오락실 순위와 같음, `p_per_user`, 무효로 하면 그 사람의 다음 최고 판이 올라옴), '모든 판 보기' 스위치를 켜면 같은 사람의 판도 모두 보입니다(창이 열려 있는 동안 기억, 이슈 #33). `p_per_user`가 없는 예전 서버면 모든 판을 받아 앱이 닉네임마다 첫 판만 남깁니다. 오류는 상자 없이 창 안 안내 카드로, 서버의 관리 오류 이름(`not_admin` 등)은 `net/admin.py`의 `ADMIN_MESSAGES` 한국어로 보입니다. 서버 약속은 `supabase/migrations/20261211000000_admin.sql`·`20261214000000_policy.sql`, 계획은 `docs/plans/2026-12-04-관리자-기능.md`·`2026-12-04-정책-예약-적용.md`. 테스트 가짜 서버는 `tests/admin_fake.py`(`FakeCloud`에 관리 RPC를 더함).
  - **세트 도전과제**(이슈 #262, 설계 `docs/plans/2026-12-17-세트-도전과제.md`, 테스트 `tests/test_collect_sets.py`): 정한 아이템(동물·스킨·효과·테두리, 30개까지) 중 필요 수만큼 모으면 보석·아이템을 **한 번** 줍니다. 콘텐츠 관리 창 **도전과제** 탭(`A.SET_TAB`, `content/sets.py`의 `SetTab`, 글자 `view/sets_admin.py`)에서 이름·코드로 아이템을 찾아 등록·고치기·숨기기·삭제하고(40개까지, 예약 없이 바로), 서버 표 `quest_sets`(`supabase/migrations/20270101000060_collect_sets.sql`, `admin_sets`·`admin_save_set`·`admin_delete_set`)에만 있습니다(앱 내장 세트 없음). 앱은 `quest_config`의 `sets` 칸으로 받고(`core/quest.py`의 `clean_set`·`set_rows`, 있을 때만 설정에 칸이 생김), `ach_rows`가 도전과제 줄과 같은 모양으로 맨 위에 두어 빨간 점·[모두 받기]·받기 흐름을 그대로 씁니다. 받은 기록은 `quest_ach`의 `set_<번호>` → 1이고 진행도는 개수가 아니라 채웠는지(0/1)라 필요 수를 바꿔도 다시 받지 못합니다. 영구로 가진 것만 세고(기간제 `rent` 빼고, 같은 동물은 1개), 받을 때 서버가 `saves.farm`으로 다시 셉니다(`private.set_owned`). 번호는 다시 쓰지 않고 삭제는 `deleted_at` 표시라 이미 받은 보상·기록은 남습니다. 전체 초기화는 받은 기록만 지우고 세트는 남깁니다. 도전과제 창 줄의 [아이템 보기]를 누르면 아이템마다 그림·이름·가졌는지가 펼쳐집니다.
  - 콘텐츠 관리 창 `ui/windows/content/`(`MainWindow.open_content_admin`, `content_win`. 글자·규칙은 `view/content_admin.py`, 서버 일은 `net/content.py`의 `ServerContentStore`, 콘텐츠 규칙은 `core/content.py`): 탭 스킨·효과·글꼴·작물·테두리·펫·도전과제. 앞의 다섯 탭마다 목록(내장 + 서버, 숨긴 것 포함: 작은 미리보기·이름·가격, 표시 내장 / 서버 / 숨김)과 [새로 만들기]·[고치기] → 편집기. 편집기는 칸을 고칠 때마다 `validate`·`check_file`·`missing_slots`로 검사해 문제 글을 아래에 보이고 [저장]을 끔. 그림·글꼴 칸은 끌어다 놓기·[파일 고르기], 넣자마자 크기 검사와 미리보기(시트는 첫 프레임). 글꼴 이름(family)은 파일을 `register_font_file`로 등록해 읽음. 있던 작물의 이름과 코드값(id)은 잠금. 스킨·효과에는 '기간제 가격' 칸(`rent_price`: 없으면 `RENT_PRICE`, 0이면 기간제로 팔지 않음, 영구 값이 0이면 기간제 없음, `core/content.py`의 `rent_price_of`, 이슈 #159). 있던 항목의 가격을 바꾸면 한 번 묻고, [숨기기]도 묻고(`can_hide`가 아니면 버튼을 끄고 까닭), [다시 보이기]는 묻지 않음. 서버 목록은 창을 열 때·[새로 고침]·저장 뒤에 `list(None)`으로 모든 종류를 한 번에 받음(못 받으면 지금 표를 보여 줌). 서버 일은 `svc.run`으로 스레드에서, 오류는 창 안에(목록은 안내 카드, 편집기는 아래 문제 글). 편집기 맨 아래 '적용 시각'(`WhenPicker`, 끄면 서버가 2분 뒤로, 이미 예약 중인 항목은 그 시각 그대로)으로 저장·숨기기가 모든 앱에 적용될 때를 고르고, 예약 중인 항목은 목록에 '예약' 표시와 바뀌는 때를 보여 줌. 저장·숨기기 뒤에는 `pet_sync.ensure(ctl).check_now()`로 이 컴퓨터에도 받아 두고, 그 시각에 타이머로 반영. **펫 탭**(`view/content_admin.py`의 `PET_TAB`, 탭 순서 `WINDOW_TABS`)은 `ui/windows/pets/`의 `PetTab`(목록·끌어다 놓는 편집기·숨기기/다시 보이기)을 `ServerPetStore`로 그대로 넣은 것(처음 펫 탭을 열 때 만들고, 창 크기에 맞춰 `PetTab(width=CONTENT_W, ...)`. 목록은 창을 열 때마다 새로 받음. 저장·숨기기 뒤 `animals_changed`가 같은 서버 확인을 부름. 권한이 빠지면 안내만, 로그인이 바뀌면 고치던 것을 버림). 테스트는 `tests/test_content_admin.py`(가짜 서버 `FakeCloud`의 content·pets 표와 버킷, 펫 탭은 `PetTabTest`).
  - 테스트는 `tests/online_fake.py`의 가짜 서버(`FakeCloud`, 서버 콘텐츠 표·버킷도 흉내: `put_content`)를 씁니다. `tests/test_window.py`의 창 테스트는 서버 주소를 닫힌 주소로, 로그인 기억 저장소를 빈 것으로 바꿔 진짜 서버·키체인에 닿지 않습니다. `SSALMEOK_SHOTS=<폴더>`로 `test_online_ui`·`test_content_ui`를 돌리면 창 그림을 저장합니다.
- 실시간 알림(이슈 #72, 결정 `docs/adr/0006-실시간-연결.md`): `net/realtime.py`의 `RealtimeClient`가 Supabase Realtime(Phoenix 채널, `vsn=1.0.0`)에 스레드 하나로 붙고, `ui/realtime.py`의 `RealtimeBridge`가 그 콜백을 Qt 시그널(`state_changed`, `channel_status`, `change`, `broadcast`, `presence`)로 화면 스레드에 넘깁니다. **알림은 '바뀌었다'는 초인종일 뿐**이고 내용은 REST로 다시 읽으며, 쓰기는 모두 REST입니다. 연결이 `connected`가 아니거나 채널이 `joined`가 아니면 지금의 주기 조회 그대로이고, 채널이 (다시) `joined`가 되면 한 번 REST로 읽어 놓친 것을 메웁니다. 서버 채널은 비공개 `user:<내 id>`(`saves`·`press_inbox`의 postgres_changes, 우편 Broadcast `mail`, 나중의 Presence)와 `policy`(정책 번호 Broadcast)이고, 권한은 `supabase/migrations/20261224000000_realtime.sql`(publication, `realtime.messages` 정책, `realtime.send` 트리거)입니다. 토큰·키는 로그에 남기지 않습니다. 2단계부터 `ui/live.py`의 `LiveLink`가 연결하고(위 `OnlineService`의 "실시간 초인종"), `PetSync`(`policy` → 정책 번호)와 `ArcadeService`(`mail` → 곧 우편함 읽기, 알림 중 조회 1분 → 10분, `policy` → 오락실 설정도 같이 읽기)가 그 시그널을 받습니다. 무엇을 알림으로 바꾸고 무엇을 REST로 남기는지는 ADR의 "목록"에 있습니다. 테스트 `tests/test_realtime.py`(127.0.0.1의 가짜 Realtime 서버).
- **스레드와 Qt 객체 수명**(이슈 #120): QObject 는 화면 스레드에서만 지워야 합니다. 다른 스레드에서 지우면 화면 스레드가 그 객체로 가는 일(줄에 넣은 시그널·타이머)을 처리하다 access violation 으로 죽습니다. 그래서 (1) 자동 순환 GC 는 끄고 화면 스레드에서만 돌리고(`ui/gc_guard.py`, 파이썬 GC 는 메모리를 잡은 아무 스레드에서나 돌아 순환 참조에 묶인 부모 없는 QObject 를 그 스레드에서 지움), (2) 스레드(실시간 클라이언트·닫는 스레드 등)에 QObject 나 그 메서드를 넘기지 않습니다. `RealtimeBridge` 는 클라이언트에 약한 참조만 가진 `_Relay` 를 주고 `LiveLink` 를 부모로 두며, 토큰 함수는 `live.token_reader(auth)` 입니다. 테스트 `tests/test_realtime_lifetime.py`.
- `ui/windows/`: 별도 창입니다. `shop.py`, `gacha.py`(탭 뽑기 / 픽업(아직 '준비 중' 안내만) / 이력(예전 '내 동물' 탭은 마이페이지 내동물 탭으로 옮겼고 뽑기 탭의 [내 동물]이 그 탭을 엶, 이슈 #158. 이력은 이슈 #110: 최근 뽑기부터 50줄씩 [더 보기], 맨 위에 '서버 기록'/'이 컴퓨터 기록'. 탭을 열 때·창을 다시 열 때·뽑은 뒤·로그인이 바뀔 때 다시 받음. 서버 `supabase/migrations/20261225000000_my_game_log.sql`), 탭 번호는 `GACHA_TABS.index("…")`로 찾음), `settings.py`, `info.py`(레벨 표·작물 정보·공지: 위는 서버 공지, 아래는 버전을 골라 보는 패치노트), `update.py`, 온라인 창(위).
  - 상점·설정 창의 탭 이름은 `ui/theme/consts.py`(`SHOP_TABS`, `SETTINGS_TABS`)에 있습니다. 상점은 새 작물 / 레벨업 / 기능 / 색상 / 배경 / 효과 / 글꼴, 설정은 일반 / 색상 / 배경 / 글꼴 / 동물 / 기록입니다(효과 켜고 끄기는 마이페이지 효과 탭, 이슈 #263). 일반 탭 맨 위 '계정' 구역에 로그인 상태 한 줄과 [계정](계정 창, 이슈 #208)이 있습니다. 일반 탭 '창' 구역에 '기본 화면에서 작물 숨기기'(`hide_crops`, 자동 수확을 산 뒤에만 켤 수 있고 숨겨도 창 크기는 그대로, 미니의 작물 칸 보이기와 같은 규칙)와 '상단 메뉴 숨기기'(`hide_topbar`, 컴퓨터마다라 `NOT_EXPORTED`·`KEEP_ON_IMPORT`, 숨겨도 그 자리는 비워 두어 창 높이는 그대로이고 메뉴는 우클릭 메뉴에서 열며 그때만 우클릭 메뉴에 '레벨 표'·'닫기'가 더해짐, 규칙은 `view/hide.py`)가 있고, 일반 탭 '창' 구역에 "닫기(X)를 누르면 트레이로 보내기"(Mac은 메뉴바, `close_to_tray`, 아직 고르지 않았으면 꺼진 모양, 트레이를 못 쓰면 막힘) 스위치가 있습니다. 일반 탭의 **화면 크기**(이슈 #87)는 100/125/150/175/200% 버튼 줄이고, 기본 화면(너비 `NORMAL_W`×`normal_h`)이 그 배율로 기본 창이 있는 화면의 작업 영역에 안 들어가는 버튼은 흐리게 막고 말풍선 "이 화면에는 너무 커요"를 답니다(`view/scale.py`의 `fits`·`options`. 저장한 값과 100%는 늘 누를 수 있음). 시작할 때 같은 검사로 배율을 낮추지는 않습니다(QApplication 전에는 화면 크기를 싸게 읽을 방법이 없음). 저장한 값이 지금 실행과 다르면 "다시 켜면 N%로 바뀌어요" 줄과 [지금 다시 켜기](`MainWindow.restart_app`: 부스트 넘김 → 저장 → `updater.relaunch()`로 같은 프로그램을 `--restart <pid>`로 띄우고 끝냄. 소스 실행이면 `python -m ssalmeok`과 받은 인자)가 보입니다. 처음 켰을 때 주 모니터가 논리 너비 2560 이상·배율 100%(dpr 1)이고 화면 크기가 100%면 기다리지 않는 안내 상자를 컴퓨터마다 한 번 띄웁니다(`MainWindow.maybe_scale_hint`, [설정 열기]는 일반 탭). 테스트 `tests/test_ui_scale.py`. **배경**은 배경 그림이 있는 스킨만, **효과**는 효과만 보여 줍니다(예전에는 한 탭에 섞여 있었음, 이슈 #25). 상점 탭은 `view/shop.py`의 `SHOP_TAB_SECTIONS`(구역 id)와 같은 순서이므로 탭을 더하거나 옮기면 둘을 함께 고칩니다(번호 대신 `SHOP_TAB_SECTIONS.index(...)`·`SETTINGS_TABS.index(...)`로 찾음). 설정 창의 색상·배경·글꼴 목록과 마이페이지 효과 탭은 **가진 것만** 보이고(안 가진 항목의 "상점에서 살 수 있어요" 줄 없음, 이슈 #27), 가진 것이 하나도 없는 목록은 `OWNED_EMPTY` 안내 한 줄만 보입니다. 기본 스킨·기본 글꼴은 늘 가진 것으로 칩니다. 상점은 그대로 안 가진 것도 보여 주고 삽니다. 스킨·글꼴·효과 [미리보기]는 `PREVIEW_MS`(15초) 뒤 저절로 끝나고(`Controller.pv_timer`, 다른 것을 미리보기하면 다시 셈, 상점이 독킹 탭으로 숨어 있어도 끝남), 상점 위 알림 줄에 남은 초가 보입니다(이슈 #264). 스킨·효과 줄의 [구매]는 기간제로도 팔면(줄의 `rent`) 기간제(7일)/영구 고르기 상자(`ShopWindow.ask_term`, 글자 `view/cosmetics.py`의 `rent_choice`, 코인이 모자란 쪽 버튼은 막음)를 띄우고, 기간 중인 줄과 설정 목록에는 '기간제 · 3일 남음'이 붙습니다(이슈 #159). 테스트 `tests/test_cosmetic_tabs.py`.
  - `arcade/`: 오락실 창(`window.py`의 `ArcadeWindow`, `MainWindow.open_arcade`, `arcade_win`). 대메뉴의 "오락실"(로그인과 상관없이)로 엽니다. 한 창에서 목록(위에 탭 **게임 / 명예의 전당**, 이름은 `ui/theme/consts.py`의 `ARCADE_TABS`, 게임·결과 화면에서는 탭 줄이 안 보이고 [목록으로]로 돌아오면 떠나기 전 탭, 창을 새로 열면 게임 탭. 게임 탭: 도트 오락실 맵(`map.py`의 `ArcadeMap`, 이슈 #195, 설계 `docs/plans/2026-12-08-오락실-맵.md`). 배경 `resources/arcade/room.png` 위 5칸 고정 자리(뒷줄 2 · 앞줄 3, `view/arcade_map.py`의 `SLOTS`)에 게임마다 게임기(`resources/arcade/<id>/cabinet.png`, `GAMES`의 `slot`), 빈 칸은 '준비 중' 게임기(`soon.png`), 게임기 아래 이름표는 늘 보임. 마우스를 올린 게임기는 0.12초 동안 2도트 떠오르고 실루엣 바깥 한 도트 흰 테두리·바닥 그림자(`LIFT`·`LIFT_MS`·`outline`, 누르는 판정 자리는 그대로). 그림은 원본 크기로 두고 2배 최근접으로 그리며, 누른 곳은 보이는 순서(이름표 → 앞줄 → 뒷줄, 게임기는 불투명 픽셀만)로 판정. 게임기를 누르면 도트 말풍선(`Bubble`, 우편 말풍선과 같은 크림색·갈색, 스킨과 상관없고 글꼴만 설정을 따름: 이름·조작 `input`·설명·내 이번 주 최고·[이번 주 순위 ›]·[시작]·개인정보 안내, '준비 중'은 한 줄), '이번 주 순위 ›'를 누르면 맵을 어둡게 덮은 순위 판(`BoardPanel`, `toggle_board`/`expanded`, 10줄·내 줄·지난 주 1등·정산까지, 로그인 전 안내·다시 불러오기, [‹ 뒤로]·[시작]). Enter는 고른 게임 시작, ←/→로 칸 이동, Esc는 순위 판 → 말풍선 → 창 순서로 닫고, 다른 탭으로 가거나 창을 닫으면 말풍선·순위 판도 닫음. 키 입력으로는 말풍선·순위 판을 다시 만들지 않음(`map_shape`)) → 게임 → 결과([다시]/[목록으로])를 바꿔 보이고, 글자는 `view/arcade.py`, 판 흐름·보석·서버는 `ctl.arcade`(`ui/arcade.py`)가 맡습니다. **명예의 전당** 탭은 게임마다 이번 주 1~3등(지금대로면 보상을 받을 사람)과 지난 주 정산 때의 1~3등·받은 보석(서버 `last_podium` 스냅샷), 등수별 보상(아래 안내 한 줄 `rules_text`: "매주 1~3등은 게임마다 보상(보석 50/30/15)을 받아요", 서버 설정 값), 정산까지 남은 시간(서버 `ends_at`, 없으면 `week_end(server_now())`)을 보이고, 남은 시간은 1분마다 고치며(글자는 명예의 전당 탭에만) 0을 지나면 어느 탭에서든 순위를 한 번 다시 받습니다. 창을 열 때마다 `ctl.arcade.refresh()`(설정·우편함)를 부르고, 판 도중에 닫으면 `cancel`(보석 없음). 새 우편(`ctl.arcade.mail_arrived`) 안내는 창이 보이면 맨 위(게임 탭은 맵 위 도트 띠 `MailStrip`, 명예의 전당 탭은 카드)와 [우편함 열기]로, 우편함·오락실 창이 닫혀 있으면 `MainWindow.arcade_mail`이 기본 화면 우편함 버튼 말풍선으로(아래 `mail_fx.py`, 안내 상자는 없앰, 이슈 #101). 게임 화면은 게임마다 한 파일(`word_rain.py`의 `WordRainView`: 점수·단계·체력 줄, 그리는 마당, 입력 칸)이고, 한 프레임 시간은 0.1초까지, 창이 포커스를 잃거나 최소화되면(또는 Esc) 멈춤 화면(단어를 가림). 윗줄 왼쪽 [‹ 나가기]와 멈춤 화면의 [계속하기]/[나가기](`pause.py`, 이슈 #197)는 판을 멈추고 '이번 판을 그만둘까요?'를 묻고(`ArcadeWindow.ask_quit`), [그만두기]면 창을 닫을 때처럼 판을 버리고(`cancel`, 점수·순위·일일 퀘스트에 안 셈) 맵으로, [계속하기]면 이어 합니다. Enter·Space는 한글 조합 중인 글자를 먼저 확정하고(`QInputMethod.commit`, 안 되면 `with_preedit`) 비교하며, 입력 칸 글은 비교한 뒤 바로 지우고 어디에도 적지 않습니다. 두더지 잡기(`whack.py`의 `WhackView`)는 3x3 구멍 마당에서 두더지를 클릭해 잡고(병아리를 누르면 감점, 콤보 글자는 "콤보 7 (×2)"처럼 연속 수와 배수), 60초 동안 점점 빨라지며, 마당 안을 누른 수(`taps`)와 잡은 수(`hits`)를 서버 확인용 횟수로 냅니다. 맞을 수 있는 대상이 있는 구멍은 덜 올라온 동안에도 그 구멍 칸 전체(다 올라온 머리 높이~구멍 바닥, 가로는 그림 너비+`HIT_PAD`, 이웃 칸과 겹치지 않음, `hit_rect`)가 판정 범위입니다(이슈 #68). 안전모 두더지는 두 번, 병아리는 3초 감점이라고 게임 설명에 적습니다. 단어가 논에 닿는 높이는 논 윗줄에서 실제 글꼴의 단어 높이를 뺀 값이고 x도 실제 글꼴 너비로 마당 안에 맞춥니다. **밤의 농장 지키기**(`night_farm/`, 이슈 #274, 설계 `docs/plans/2026-12-17-밤의-농장-지키기.md`)는 QPainter로 그리는 1인칭 웨이브 슈팅입니다. 한국 날짜가 맵·규칙·보스·웨이브·강화 후보를 정해 그날은 모두 같은 밤이고(`tonight(day)`, 게시한 뒤 맵·규칙·보스의 수나 순서를 바꾸면 날짜마다의 밤이 달라짐), 20웨이브를 버티면 새벽입니다. 규칙(`World.step`)은 일어난 일 목록만 돌려주고 화면 쪽 `fx.py`가 이펙트를 만들며, `view.py`의 `NightFarmView`는 계약에 `began`(소개 화면을 넘김: 창이 이때 `ctl.arcade.begin`, 서버의 2시간 제한 때문)과 `resized`([크게] 960x800, 설정 `arcade_big` 컴퓨터마다, 게임 화면에 있는 동안만 창이 커짐: `ArcadeWindow.set_page`·`fit_stack`)를 더합니다. 110분이면 그때까지의 점수로 끝냅니다. 키는 키 자리(`nativeVirtualKey`)로 읽고, 판 중에는 커서를 잡으며(`pointer.py`, 멈춤·강화 고르기·끝에서 놓음), 멈춘 뒤 Esc는 창 닫기가 아니라 이어 하기입니다. 2초 평균이 14ms를 넘는 느린 컴퓨터는 그 판을 절반 해상도로 그리고, 창을 닫으면 그림을 놓아 줍니다(`forget`). 숫자를 바꾸면 `scripts/night_farm_balance.py`로 날짜별 점수를 보고, 점수 확인식은 앱(`core/arcade/night_farm/__init__.py`의 `check`)과 서버(`supabase/migrations/20270101000080_arcade_night_farm.sql`)를 같이 고칩니다(같은 표본 `tests/night_farm_checks.json`). 그림 만든 방법은 `docs/night-farm-art/`, 스크립트는 `scripts/art/night_farm/`. 테스트 `tests/test_night_farm_{tonight,maps,world,render,ui}.py`. **낮의 들판 지키기**(`day_field/`, 이슈 #291, 설계 `docs/plans/2026-12-20-낮의-들판-지키기.md`)는 위에서 내려다보는 2D 서바이버류로, 키보드만 쓰고(방향키로 움직이면 공격은 저절로 나가고 마우스는 카드를 누를 때만) 10분을 버티면 클리어합니다. 밤의 농장보다 쉬운 쪽입니다. 한국 날짜가 맵·규칙·중간 보스·오늘의 보스·많이 나오는 적을 정해 그날은 모두 같은 들판이고(`today(day)`, 맵 5·규칙 6·보스 3종이 돌며 어제와 같은 것이 이어 나오지 않음, 게시한 뒤 수나 순서를 바꾸면 날짜마다의 들판이 달라짐), 레벨이 오를 때마다 카드 하나를 고르며 보물상자에서는 강화가 돌다 멈춥니다. 규칙(`World.step`)은 화면 속도와 상관없이 늘 1/60초 간격으로 돌고(`B.STEP`, 화면이 지난 시간을 모았다가 넘김) 일어난 일 목록만 돌려주며, `view.py`의 `DayFieldView`는 밤의 농장과 같은 계약(`began`: 소개를 넘기면 창이 그때 `ctl.arcade.begin`, `resized`: [크게])을 가지고, 함께 갈 동물은 설정 `day_field_pet`(컴퓨터마다, `NOT_EXPORTED`·`KEEP_ON_IMPORT`)에 둡니다. 디버그 모드(소스 실행)에서만 F5 시간 +1분·F6 레벨업·F7 큰 상자가 되고(디버그 창 오락실 줄의 [낮의 들판 시험]), 이 키를 쓴 판은 서버에 알리지 않습니다. 오락실 창의 `DEBUG_GAMES`는 공개 전 게임을 디버그 모드에서만 여는 장치로 지금은 비어 있습니다. 숫자는 `core/balance/day_field.py`, 서버 설정 칸은 `swarm_kps`(초당 최대 처치, 기본 40, 앱·관리 창은 1~100, 서버는 1~200까지 받음)입니다. 숫자를 바꾸면 `scripts/day_field_balance.py`로 쉬움 기준·날짜별 점수 차이·10분 레벨을 보고, 점수 확인식은 앱(`core/arcade/day_field/__init__.py`의 `check`)과 서버(`supabase/migrations/20270101000090_arcade_day_field.sql`)를 같이 고칩니다(같은 표본 `tests/day_field_checks.json`, 보내는 횟수 칸 `COUNT_KEYS`는 `net/arcade.py`와 같음). 그림 만든 방법은 `docs/day-field-art/`, 스크립트는 `scripts/art/day_field/`. 테스트 `tests/test_day_field_{today,maps,cards,world,bot,render,ui}.py`. 테스트 `tests/test_arcade_ui.py`(offscreen, `QTest.keyClicks`는 한글을 못 쳐서 영어 단어로), 맵 규칙 `tests/test_arcade_map.py`, 맵 위젯 `tests/test_arcade_map_ui.py`, 글꼴 맞춤은 `tests/test_ui_fixes.py`.
  - `mypage.py`: 마이페이지 창(`MyPageWindow`, 이슈 #156, `MainWindow.open_mypage`, `mypage_win`). 대메뉴 "마이페이지"로 열고, 온라인 기능이 없거나 로그인 전에도 열립니다. 계정 창은 설정 > 일반 맨 위 '계정' 구역의 [계정]으로 엽니다(이슈 #208). 탭은 `MYPAGE_TABS`(내 농장 / 내동물 / 효과 / 도감 / 친구)이고 탭마다 목록이 따로 있어(`QStackedWidget`) 처음 열 때 만들고, 바뀜(`changed`)이 그 탭에 상관있을 때만 다시 만듭니다(안 보이는 탭은 표시만 해 두었다가 열 때). `open_mypage(tab)`으로 탭을 골라 엽니다(뽑기 창 [내 동물]·설정 > 동물의 [마이페이지 열기]는 내동물 탭). **내동물**(`mypage_animals.py`, 이슈 #158)은 예전 뽑기 창 '내 동물' 탭 그대로(화면 안 / 작업표시줄 고르기, 칸을 눌러 켜고 끄기, 중복 일괄 교환). **효과**(`mypage_effects.py`, 이슈 #263)는 예전 설정 창 '효과' 탭 그대로(가진 효과만 스위치로 켜고 끄기, 로그인 없이). **도감**(`mypage_dex.py`, 이슈 #157)은 작은 탭 `COLLECTION_TABS`(작물 / 배경 / 동물 / 효과 / 테두리)마다 '동물 12 / 75' 한 줄과 칸 격자(가진 것은 그림, 없는 것은 '?')이고, 작물 칸 구석에 평생 수확 수(`life.harvest`), 동물 칸 구석에 평생 얻은 수(`life.animals`)를 작게 보입니다. 그림은 작물 수확 그림, 동물 멈춤 첫 장(`ui/main/animals.py`의 `AnimalStills`), 배경(배경 그림이 있는 스킨만, 색상 스킨은 뺌)·효과는 미니 시트 첫 프레임(`ART.mini_thumb`). 숨긴 항목은 가졌을 때만 칸이 있고 전체 수에도 셉니다(규칙 `view/collection.py`). 칸 모양이 그대로면 다시 만들지 않고 구석의 수만 고칩니다. **친구**(`friends.py`, 이슈 #158)는 예전 친구·순위 창 '친구' 탭(찾기·자동완성·요청·수락·거절·취소·목록·농장 보기·끊기)이고, 로그인 전·온라인 꺼짐·닉네임 전이면 안내와 [계정 창 열기]만 보입니다. 내 농장은 카드(`ui/windows/farm_card.py`의 `FarmCard`)로, 스킨 배경 첫 프레임 위에 '<닉네임>님의 농장'(로그인 전 '내 농장')·Lv, 두 칸 세 줄 요약(평생 타자·클릭, 작물·동물 종류, 보유 스킨·효과. 총 코인·보석은 없앰, 이슈 #220), 왼쪽 아래 대표 동물 5칸(동물 수와 상관없이 고르게 나눈 고정 칸, 빈 칸은 비움), 오른쪽 아래 대표 작물(뱃지)이고, 두 구역은 바탕 없이 투명합니다(이슈 #208). 도감 칸 격자는 칸 너비를 고르게 나눠 창 너비를 채웁니다. 카드 아래 '대표선택'에서 작물(만렙인 것만)·동물·테두리(가진 것, 하나, 고르면 위 카드에 바로 보임. 테두리 전 서버면 탭이 없음, 이슈 #222) 작은 탭의 그림 칸을 눌러 고른 뒤 [저장]합니다(글자·규칙 `view/mypage.py`). 대표는 농장 기록이 아니라 서버 `showcase` 표에만 두므로(`net/showcase.py`, `supabase/migrations/20261230000000_showcase.sql`) 로그인해야 고르고, 같이 치는 기기에서도 됩니다. 서버는 `saves.farm`에 있는 것만 받으므로 막 얻은 것은 기록이 올라간 뒤 저장됩니다. 다른 사람 농장 카드(`friends.py`의 `farm_card`, 순위 창·친구 탭이 같이 씀)는 그 사람의 내 농장 카드와 같은 `FarmCard`입니다(이슈 #210: 스킨 배경, 두 칸 요약, 대표 작물·대표 동물(정하지 않았으면 앞의 5마리), 오른쪽 위 [닫기]). 요약 숫자는 `friend_farm`의 `keys_all`·`clicks_all`·`crop_count`·`animal_count`·`skin_count`·`effect_count`(`net/social.py`의 `clean_card`, 글자 `view/mypage.py`의 `friend_card`, 서버 `supabase/migrations/20270101000020_friend_card.sql`)이고, 이 칸이 없는 예전 서버면 예전 요약 카드(`legacy_card`: 레벨·총 입력·스킨·동물 줄)를 보입니다. `my_showcase`가 없는 예전 서버면 고르기만 조용히 꺼집니다. 테스트 `tests/test_mypage.py`, `tests/test_mypage_tabs.py`(도감·내동물·친구 탭).
  - `mailbox.py`: 우편함 창(`MailboxWindow`, `MainWindow.open_mailbox`, `mailbox_win`). 우클릭 메뉴 "우편함"(로그인했을 때, 받을 것이 있으면 "우편함 (N)", `view/arcade.py`의 `mail_badge`)이나 기본 화면 상단의 우편함 버튼(이슈 #100, 대메뉴와 설정 사이, `btn_mail.png`. 로그인했을 때만 보이고 받을 우편이 있으면 오른쪽 위에 스킨과 상관없는 빨간 도트 점 `BASKET_FULL_RED`, 말풍선 '우편함 (N)'. 규칙은 `view/arcade.py`의 `mail_button`, `TopBar.set_mail`·`MainWindow.sync_mail`이 `mail_changed`·온라인 바뀜마다 맞춤)으로 엽니다. 오락실 주간 1~3등 보상 우편과 운영 우편(이슈 #69)을 한 목록(`ctl.arcade.mail`, 서버 `mail_inbox`. 이 함수가 없는 예전 서버면 `arcade_mailbox`만, 받은 것도 남음)으로 최근 것부터 보이고, 줄마다 [받기](글만 있는 우편은 [확인]) 또는 "받음 · 날짜"/"기한 지남", 맨 위 [모두 받기]. 운영 우편 줄은 제목, 내용, "보석 30 · 코인 1,000 · 12월 13일 23:59까지", 물건 줄("스킨: 벚꽃 · 동물: 핫도그 ×2", 지금 받을 수 없는 것은 "(이미 가짐)"·"(최대)")입니다. 서버가 보낸 우편(`mail_inbox`의 `sender` 'SYSTEM', 보낸 관리자 없음)은 맨 아래 줄에 "보낸 이: SYSTEM"(`view/arcade.py`의 `sender_text`). **환영 우편**(이슈 #112, `supabase/migrations/20261226000000_welcome_mail.sql`): 기본 동물 달팽이(`snail`, 서버 펫이고 앱 내장에는 없음) 1마리를 주는 전체 운영 우편 한 통을 마이그레이션 때 프로필이 있던 계정에 넣고, 그 뒤 새 프로필이 생기면 트리거가 같은 우편을 넣습니다(`private.mail_welcome`, 한 계정에 한 번. 개인 초기화(`Controller.reset`)로 달팽이가 사라지지 않게 초기화한 농장에는 달팽이 1마리를 직접 넣음(`core/farm.py`의 `give_animal`, 이슈 #213, `new_farm()` 기본값은 그대로)). 아직 받지 못한 서버 펫도 `Game.grant`가 농장에 id로 넣어 두고, 펫을 받으면 보입니다. 줄의 `key`는 농장 `arcade.claimed`에 적는 번호로, 오락실은 우편 번호, 운영 우편은 `MAIL_KEY_BASE`(10^12) + 우편 번호입니다(새 농장 칸 없음: 예전 앱·웹이 0 이상 정수를 그대로 남김). 받기는 `ctl.arcade.claim(keys)`: 보상(오락실 보석은 보상 칸의 가장 큰 값 1000까지, 운영 우편은 보석·코인과 물건) → 농장 `arcade.claimed` → 저장(못 하면 서버에 알리지 않음) → 서버 `arcade_claim`/`mail_claim` → 다시 읽기. 보상이 있는 우편은 그 번호가 든 농장을 서버 기록에 올린 뒤에만 `*_claim`을 보냅니다(이슈 #178, `SyncEngine.server_claimed`: 마지막으로 올리거나 받은 농장의 `arcade.claimed`, `sync.json`의 `server_claimed`). 받은 동작이 곧 올리기를 걸고, 올린 뒤 온라인 바뀜에서 보냄. 먼저 알렸는데 올리기 전에 주 기기가 넘어가면 새 주 기기 농장에는 보상이 없는데 서버는 받았다고 해 영구히 잃었음. 보상은 `Controller.mail_bonus` → `Game.mail_bonus`(번호가 이미 있으면 아무것도 안 함) → `Game.grant(items)`(상점과 같은 `_give` 길을 값 없이: 동물은 뽑기처럼 +1(중복은 뽑기 교환 규칙), 스킨·효과·글꼴은 없으면 넣음(숨긴 것·모르는 id도), 작물은 레벨 조건 없이, 레벨업·바구니·동물 칸은 최대까지, 부스트는 켜거나 같은 것이면 늘림, 다른 부스트가 켜져 있으면 못 받음, 결과 줄마다 `got`·`why`). 글만 있는 우편은 농장에 적지 않고 서버에만 받음 표시를 합니다. 같이 치는 기기에서 보상이 있는 우편의 [받기]·[모두 받기]를 누르면 `Controller.blocked_now` → `blocked` → [여기를 주 기기로] 상자(받지 않음, 글만 있는 우편은 확인 가능). 기한이 지난 우편은 받을 수 없고(서버도 거절, 앱은 서버 시각 추정값으로 판단) 새 우편 안내도 없습니다. 설계 `docs/plans/2026-12-05-오락실-주간-보상-3등-명예의-전당-우편함.md`, `docs/plans/2026-12-06-운영-우편.md`, 서버 `supabase/migrations/20261218000000_arcade_podium.sql`, `20261222000000_mail.sql`(2.9 전 앱은 `arcade_inbox`로 계속 자동으로 받고 운영 우편은 보지 못함).
  - `update.py`: 업데이트 확인 시점(켠 지 5초 뒤, 그 뒤 30분마다, 설정 `auto_update`)과 업데이트 창(노트, 받기 진행, [업데이트]/[나중에])을 맡습니다. 확인·받기는 스레드에서 `updater`를 부르고, 결과는 시그널로 받습니다. 설정 창 일반 탭의 "업데이트" 구역이 이 모듈의 `status`/`check(True)`를 씁니다.
- `ui/widgets/popup.py`의 `PopupWindow`: 별도 창의 공통 틀입니다(제목줄을 끌어 옮기고 ✕/Esc로 닫음). 부모가 `MainWindow`라서 스킨 스타일시트를 그대로 물려받습니다. 창마다 `KINDS`(관심 있는 바뀜 종류)를 정하고 `on_changed(kinds)`에서 다시 그립니다. 숨겨진 창은 바뀐 종류만 적어 두었다가 보일 때 그리고, 확인 상자·파일 상자가 떠 있으면(`with modal():` 또는 Qt 모달 창) 닫힐 때까지 미룹니다. 확인 상자를 띄울 때는 `modal()`로 감쌉니다.
- **독킹**(이슈 #143, `ui/main/dock.py`의 `Dock`, `MainWindow.dock`): 별도 창 제목줄 ✕ 왼쪽 토글(`dock_btn`)을 켜면 설정 `dock_popups`(컴퓨터마다, `NOT_EXPORTED`·`KEEP_ON_IMPORT`)가 켜지고 그 창이 기본 창 오른쪽(안 들어가면 왼쪽) 윗변에 붙습니다(`popup.dock_pos`). 모드가 켜진 동안 `show_popup`으로 여는 창은 그 자리의 **탭**이 됩니다(이슈 #165): `Dock.tabs` 중 하나(`current`)만 보이고 나머지는 숨겨 두며(닫지 않음), 탭이 둘 이상이면 `PopupWindow`가 제목줄 위에 탭 줄(`sync_dock_tabs`, 스타일 `QPushButton#docktab`, 창 폭을 넘으면 다음 줄)을 그리고 누르면 그 창으로 바뀝니다(`Dock.pick`). 창을 닫으면(✕·Esc) 그 탭만 닫히고 이웃 탭이 보이며, 트레이로 숨길 때는 모두 닫습니다(`close_all`). 기본 창 `moveEvent`·`resizeEvent`와 붙은 창 `resizeEvent`가 자리를 다시 맞추고, 붙은 창 제목줄을 끌면 기본 창을 옮깁니다. 토글을 끄면 보이는 창은 그 자리에 남고 숨어 있던 탭은 닫으며 모드도 꺼집니다. 미니 화면에서는 붙이기만 잠시 풉니다(이슈 #149, `is_docked`는 미니에서 늘 거짓): 보이던 탭은 그 자리에 떠 있는 창이 되어 자기만 끌리고 네 모서리가 둥글며, 탭은 그대로라 탭 줄이 보이고 새로 여는 창도 그 떠 있는 창 자리의 탭으로 열립니다(`Dock.float`, 보이는 탭이 없으면 미니 창 옆). 기본 화면으로 돌아오면 보이던 탭을 다시 기본 창 옆에 붙입니다(`set_mini`). 붙을 때는 틈 없이 붙고, 맞닿은 쪽 모서리 중 상대 창 변에 닿는 것은 각지게(`popup.joined_radii`) 그리며 맞닿은 테두리는 기본 창 것 한 줄만 보입니다(이슈 #145). 테스트 `tests/test_dock.py`.
- **자석 모드**(이슈 #171, `ui/main/magnet.py`의 `Magnet`, `MainWindow.magnet`): 별도 창 제목줄의 자석 토글(`magnet_btn`, 독킹 토글 왼쪽)을 켜면 설정 `magnet_popups`(컴퓨터마다, `NOT_EXPORTED`·`KEEP_ON_IMPORT`)가 켜지고 모든 별도 창의 토글이 켜진 모양이 됩니다. **독킹 모드와 같이 켤 수 없어** 하나를 켜면 다른 쪽이 꺼집니다(`Magnet.toggle` → `Dock.toggle(w, False)`, `Dock.toggle` → `Magnet.off`). 자석 모드에서 별도 창은 평소처럼 따로 뜨고, 제목줄 끌기는 `startSystemMove` 대신 직접 옮기며(`_drag_self`) 기본 창 변에서 `MAGNET_SNAP`(14px) 안이면 그 변에 틈 없이 달라붙습니다(`popup.magnet_pos`: 옆변·윗변·아랫변, 붙은 변을 따라 가까운 끝도 맞춤). 붙은 창(`Magnet.attached`, 기본 창에서 떨어진 거리)은 기본 창 `moveEvent`에서 같이 움직이고(`follow`), 끌어 떼거나 닫거나 모드를 끄면 풀립니다. 여러 창이 붙을 수 있고 모서리는 둥근 채입니다. 미니 화면에서는 따라오지도 달라붙지도 않고(끌면 풀림) 기본 화면으로 돌아오면 붙어 있던 창이 다시 제자리로 옵니다. 테스트 `tests/test_magnet.py`.
- **창 모양**(`ui/theme/shape.py`): 기본 창·별도 창·앱 상자는 모두 둥근 모서리(`NORMAL_RADIUS`)입니다. 모서리마다 반지름이 다른 `rounded_path`와 `paint_frame`(테두리+바탕)을 쓰고, 별도 창은 안쪽 위젯(스크롤 목록 바탕 등)이 모서리를 덮지 않게 네 모서리에 `CornerMask`를 얹습니다(투명 창 `WA_TranslucentBackground`).
- `ui/widgets/dialog.py`(이슈 #139): 확인·고르기·안내 상자는 모두 이것을 씁니다(**`QMessageBox`는 쓰지 않음**: 앱이 Qt 번역을 불러오지 않아 표준 버튼이 영어로 나오고 모양도 다름. `tests/test_app_dialog.py`가 확인). `AppDialog`(테두리 없는 창에 기본 창의 바탕·테두리색, 제목·글·`body_lay`·버튼 줄), `confirm(부모, 제목, 글, 하는 쪽, 취소, danger)`(기다림, Esc는 False), `choose(…, [(글자, 값, 모양)], escape)`, `notice(…)`(기다리지 않음). 버튼 모양은 `ghost`(취소 쪽)·`buy`(하는 쪽)·`danger`(되돌릴 수 없는 동작, 스킨과 상관없이 빨강 `DANGER_RED`). 창마다 있는 `confirm`/`ask` 메서드는 테스트가 바꿔 끼우는 자리라 이름을 지킵니다. 안내만 하는 것(코인 부족, 저장 파일 되돌림, 펫 편집기 오류)은 상자 대신 `show_note` 말풍선.
- 누를 수 있는 카드(오락실 게임 카드, 순위 줄, 도감 칸, 바구니 줄)는 `common.ClickCard`(누르고 그 안에서 떼면 클릭, 누르는 동안 `pressed` 속성), 글자 버튼은 `common.button`으로 만들고 모서리는 둥근 6px로 맞춥니다(이슈 #137).
- `ui/widgets/tips.py`: QToolTip 대신 직접 만든 말풍선입니다. 말풍선 글은 꼭 `set_tip`으로 정합니다(그 위젯에만 이벤트 필터를 붙이므로, `setToolTip`만 쓰면 이 말풍선이 안 뜸). 상단 바·미니 화면 글자는 `ui/widgets/outline.py`의 `OutlineLabel`로, 배경 그림 스킨에서 테두리를 그립니다. `ui/widgets/common.py`에는 여러 화면이 같이 쓰는 도우미가 있습니다.
- `ui/main/animals.py`: 동물 그림과 기본 화면 아래 동물 줄입니다. **펫 걷기 미리보기**(이슈 #34): 콘텐츠 관리 창·디버그 창의 펫 탭에 있는 [기본 화면에서 걸어 보기] 단추(목록 위 줄, 고치는 중이면 편집기 위 줄)를 켜면 고른 펫 1마리(`ctl.pet_pv`, `Controller.preview_pet`/`end_pet_preview`, 저장하지 않고 농장은 그대로, 변경 종류 `pet_preview`)가 내 동물에 더해져 동물 줄에서 걷고 머리 위에 작은 '미리보기' 표시가 붙습니다(`MainWindow.sync_animals`의 `view/pet_preview.py strip_ids`, 동물 줄을 꺼도 보임). 목록에서 펫 줄을 누르면 고르고, 켜져 있는 동안 다른 펫을 고르거나 [수정]으로 열면 그 펫으로 바뀝니다. 새 펫 만들기·펫 탭 떠나기·창 닫기·로그인 바뀜·권한 빠짐이면 꺼집니다. **저장한 모습**으로 걷고(이 컴퓨터 동물 목록 `ANIMAL_BY_ID`에 있는 펫만, 아직 못 받은 펫은 단추가 꺼짐), 작업표시줄 동물(`walkers.py`)은 그대로입니다. 움직임 규칙(`view/sprites.py`의 `step_sprites`)은 `ui/main/walkers.py`도 같이 쓰고, `walkers.py`는 작업표시줄 위를 걷는 동물을 투명하고 클릭이 통과하는 창에 그립니다(Mac은 Dock 위. `availableGeometry`가 Dock을 뺀 영역이라 같은 계산이 Dock 바로 위가 되고, Win32 호출과 전체 화면 숨기기는 Windows에서만 함). 같은 폴더의 `topbar.py`, `cards.py`, `mini.py`는 상단 바, 작물 카드, 미니 화면입니다(미니 아래 줄의 레벨 부스터·작물 부스트 그림은 켜져 있을 때만 보이고 배수·남은 시간은 말풍선에만, 이슈 #100). `macro.py`는 매크로 의심 경고(시안 C-2)를 그립니다: 기본 화면 맨 위 빨간 띠(`MacroBand`, 두껍게 내려와 번쩍인 뒤 얇게), 카드 덧칠·?!·땀방울·'멈춤'(`CardOverlay`, `CardFx`), 미니 화면의 작은 띠. 상단 🔒는 `topbar.py`. 띠 애니메이션은 나타나고 사라질 때만, 카드 타이머는 의심 중이고 기본 화면이 보일 때만 돕니다.
  `basket_fx.py`는 바구니 알림(이슈 #56, 글자·규칙은 `view/basket.py`)입니다: 담기면 그 카드에서 `+N`과 바구니 그림이 떠올랐다 사라지고(`BasketPop`, 0.8초, `CardStrip.refresh`가 `Game.basket_count`의 늘어난 만큼, 움직이는 중에 또 담기면 수를 더해 다시 시작), 꽉 차서 다 자란 채 멈춘 카드에는 경고색 띠에 흰 글자 '바구니 가득'(`FullOverlay`). 상단 바 코인·보석 왼쪽의 `BasketBadge`(자루 그림 3단계 + `36/100`, 담기면 살짝 튐, 꽉 차면 글자가 스킨과 상관없는 경고색 `BASKET_FULL_RED`(`ui/theme/consts.py`, `QLabel#basketfull`), 누르면 바구니 창). 미니 화면에는 바구니 표시가 없습니다(이슈 #100). 미니에서 담긴 것은 `CardStrip.note_stored`로 기억만 해 기본 화면으로 돌아와도 띄우지 않습니다. 타이머는 움직이는 동안만 돕니다.
  `mail_fx.py`는 새 우편 알림(이슈 #101, 시안 A, 글자는 `view/arcade.py`의 `mail_bubble`)입니다: 받을 우편이 새로 오면(켤 때 처음 우편함을 읽었을 때 포함) 우편함 버튼이 통통 두 번 튀고(`ButtonHop` → `PixelButton.set_lift`) 버튼 아래로 도트 말풍선(`MailBubble`: 버튼 그림과 같은 크림색 바탕·짙은 갈색 테두리라 스킨과 상관없이 같음, 위로 꼬리, 첫 줄 새 우편 안내·둘째 줄 '눌러서 우편함 열기')이 나옵니다. 누르면 우편함, `MAIL_BUBBLE_MS`(5초) 뒤 흐려지며 사라지고 마우스를 올려 두면 그대로, 그 뒤로는 받을 때까지 빨간 점만. 우편함·오락실 창이 보이거나 미니 화면이거나 로그인 전이면 말풍선 없음(미니에서 돌아오면 점만). 다 받거나 로그아웃하면 말풍선도 치웁니다. 테스트 `tests/test_mail_button.py`.
- `ui/debug/`: 디버그 창. 소스로 실행하면 늘 우클릭 메뉴의 "디버그"와 `F12`로 엽니다(아래 "디버그 모드").
- `ui/content_sync.py`: 서버 콘텐츠 반영. `Controller.from_disk`가 **농장을 읽기 전에** `apply_cached()`로 받아 둔 캐시(`<저장 폴더>/content/`)를 표에 넣습니다(서버 작물로 산 것이 바로 보이게). 서버 확인은 `PetSync`가 펫과 같은 때(켤 때·정책 번호가 바뀔 때·`check_now`) 같이 하고(`net/content.py`의 `ContentCache`, 로그인 없이). 행마다 `effective_at`·`prev`가 있어 서버 시각이 `effective_at` 전이면 `prev` 모습(없으면 아직 없음)을 쓰고(`items(now)`), `prev`의 파일도 받아 둡니다. 다음 바뀔 때는 `next_change(now)`. 관리자가 올리는 파일은 `<칸>_<sha8>.<ext>`처럼 내용마다 새 이름이고 덮어쓰지 않습니다(`file_name`, `x-upsert: false`), 바뀌면 `apply_items` → 그림 캐시 비우기(`ART.clear`, `images.clear`) → `register_fonts()`(새 파일만 등록, 파일 내용으로 등록해 파일을 잡지 않음) → `Controller.content_applied()`(작물 레벨 맞춤, 팔지 않는 미리보기 끄기, `changed(all)`). 관리자가 서버에 저장하는 곳은 `ServerContentStore`(검사 → 바뀐 파일만 올리기 → 행 쓰기, 지우기 없이 숨기기).
- `ui/theme/style.py`는 `SKINS`/`FONTS`로 스타일시트를 만들고, `skinart.py`는 스킨 배경 시트를(목록의 작은 그림은 `thumb_async`/`mini_thumb_async`: `thumbs.py`가 백그라운드로 만들고 그동안 `ThumbSlot`의 스피너, 서버 콘텐츠가 바뀌면 `ART.forget(changed)`로 그 항목만 비움, 받아 둔 파일을 다시 받으면 `ART.clear()`), `fx.py`는 배경 바로 위에 깔리는 효과(날씨, 빛)를 그립니다(그리는 순서 배경 < 효과 < 상단 바·작물·동물, 효과 위젯이 창의 맨 아래 자식, 이슈 #223). `images.py`는 그림을 불러 캐시합니다. `consts.py`에는 창·카드 크기와 업데이트 확인 간격, 서버 확인 간격(`POLICY_CHECK_MS` 1분, `POLICY_SEEN_MS` 5분, 예전 서버 `PET_SYNC_EVERY_MS` 5분, `DUE_MAX_MS`)이 있습니다(기본 화면은 너비 1008px 고정으로 작물 카드가 정확히 6장 보이고, 미니 화면은 216×216).

## 새 게임을 더하는 법 (오락실)

게임 하나를 더할 때 고칠 곳은 다음과 같습니다. 창·서버 표·보석 흐름(`ui/arcade.py`)은 그대로 씁니다.

1. `core/arcade/__init__.py`의 `GAMES`에 항목(`id`, `name`, `desc`, `icon`, 오락실 맵 자리 `slot`(0~4, 다른 게임과 겹치지 않게, 빈 칸이 '준비 중'), 조작 `input`(`keyboard`/`mouse`/`both`))을 더하고, 규칙은 `core/arcade/<id>.py`에 따로 둡니다(Qt 없음). 게임마다의 설정 숫자와 범위는 `core/balance/arcade.py`의 `GAME_DEFAULTS`·`GAME_RANGES`에 더합니다. 서버로 보내는 확인용 횟수 칸은 `net/arcade.py`의 `COUNT_KEYS`(게임마다 다름)에 더합니다.
2. 서버: 새 마이그레이션에서 `private.arcade_check_<id>(p_score, p_counts, p_seconds, p_cfg)`를 만들고(문제가 없으면 null, 있으면 이유), 서버 설정(`arcade_config`)의 `games`에 그 게임 칸을 더합니다. 서버는 이 함수가 있는 게임만 '아는 게임'으로 칩니다. 하루 상한(`arcade_daily`의 키는 사용자·날짜·게임)과 판 시작 제한(1시간에 그 게임으로 60판)은 게임마다 따로 셉니다. 서버로 가는 것은 점수와 확인용 횟수뿐이고 친 글자는 보내지 않습니다.
3. 화면: `ui/windows/arcade/<id>.py`에 게임 화면 클래스를 만들고 창(`window.py`)의 게임 연결에 더합니다. 서버 판을 [시작]보다 늦게 열어야 하면(소개 화면 등) `began` 시그널을 두고 그때 보냅니다. 화면은 `quit_asked` 시그널을 두고 윗줄 왼쪽에 `pause.quit_button`, 마당에 `pause.PauseButtons`(pause 때 보이고 resume·stop 때 숨김)를 답니다. 판이 끝나면 `ctl.arcade.end(게임 id, 점수, 횟수, 걸린 초)`를 부릅니다. 목록·결과·순위 글자는 `view/arcade.py`가 게임 id로 같이 만듭니다.
4. 그림과 단어 같은 파일은 `resources/arcade/<id>/`에 둡니다(`icon.png`, 맵의 게임기 `cabinet.png`: 원본 72×80 이하·투명 배경·그림 아래 끝이 바닥, 도트는 1px 짙은 외곽선으로 `room.png`와 어울리게). 게임을 바꾸면 `slot`과 `cabinet.png`만 바꾸면 되고 배경·화면 코드는 그대로입니다. 5칸을 넘으면 배경과 `SLOTS`를 새로 정합니다.
5. 관리 창 오락실 탭의 '고급'에 게임별 칸을 `view/admin.py`의 `GAME_ROWS`에 더하고, 테스트를 씁니다. `tests/test_arcade_core.py`가 `GAMES`·`COUNT_KEYS`·`GAME_ROWS`·`GAME_DEFAULTS`의 게임이 같은지 확인하므로 하나라도 빠뜨리면 실패합니다(`tests/test_arcade_core.py`, `test_word_rain.py` 같은 규칙 테스트, `test_arcade_service.py`, `test_arcade_ui.py`, `test_net_arcade.py`).

## 웹 버전 (`web/`)

폰 브라우저에서 같은 계정·같은 서버 기록(`saves`)으로 하는 쌀먹입니다(설계 `docs/plans/2026-12-05-웹-버전.md`, 결정 `docs/adr/0005-웹-버전.md`, 사용·개발 안내 `docs/web.md`). 게임 규칙·동기화를 TypeScript로 다시 쓴 것이라 규칙이 파이썬과 웹 두 군데에 있습니다. 아래를 지킵니다.

- **웹 버전 = PC 버전.** 웹은 `update/version.py`의 `VERSION`을 `game-data.json`으로만 읽고, 웹 안에 버전을 따로 적지 않습니다. 서버는 `saves.app_version`이 예전 행보다 낮으면 거절하고 PC는 더 높은 서버 기록을 보면 `outdated`로 멈추므로, 웹은 **새 버전 게시(태그) 때만**, PC 릴리스가 성공한 뒤에 Pages에 올라갑니다(`build.yml`의 `deploy-web`). master·PR에서는 웹 점검·빌드만 합니다. 웹만 따로 게시하지 않습니다.
- **숫자와 표의 원본은 파이썬**(`core/balance/*`, `core/content.py`의 내장 목록, `resources/animals/animals.json`)입니다. 웹은 뽑아 낸 JSON만 읽습니다. 다음 파일은 **손으로 고치지 않고** 스크립트로 다시 만듭니다(`scripts/check.py`가 최신인지 확인하고, 다르면 실패하며 어느 스크립트를 돌릴지 알려 줌).
  - `web/src/data/game-data.json`: `uv run python scripts/export_web_data.py`
  - `web/test/golden/*.json`(`Game` 규칙 정답): `uv run python scripts/web_golden.py`
  - `web/test/golden_view/*.json`(`view/` 계산 정답): `uv run python scripts/web_view_golden.py`
- **새 게임 기능·규칙·숫자를 바꾸면 웹 쪽도 같이 고칩니다.** 파이썬에서 `Game`·`core/`·`view/`·`core/balance/`·농장 기록 형식을 바꾸면 (1) 숫자·표면 `export_web_data.py`를 다시 돌리고, (2) 규칙이면 `web/src/core/`(또는 `net/`)에 같은 변경을 하고, (3) 정답 파일(`web_golden.py`·`web_view_golden.py`)을 다시 만들고 `cd web; npm test`를 통과시킵니다. 웹에 안 넣기로 한 기능(오락실, 관리 창 등)은 `docs/plans/2026-12-05-웹-버전.md`의 "목표 아님"에 적습니다. 농장 기록에 칸을 더하면 웹의 `farm.ts`도 같이 고쳐야 웹이 그 칸을 지우지 않습니다(웹도 파이썬처럼 모르는 최상위 칸은 지우고, 모르는 id(작물·스킨 등)와 `dev`만 그대로 둠. `dev`를 붙이지 않음).
- **흔들기 숫자**(처음 기다림 1~2분, 간격 3~5분, 숨긴 시간은 절반만 셈, 창 30초, 3번 흔들기, 보석 1~2개, 3시간에 10개, 대신 누르기 5번)는 `core/balance/shake.py`에 둡니다. PC 앱은 쓰지 않고 웹이 `game-data.json`으로 읽습니다. 한도는 한국 시간 0시부터 3시간씩 끊은 고정 구간(`GEM_PERIOD_HOURS`, 0·3·6…21시에 바뀜, `web/src/core/shake.ts`의 `gemPeriod`)마다 새로 세고(이슈 #172, 예전에는 하루), 그 구간에 몇 개 받았는지는 브라우저(localStorage)에만 기록합니다(농장 기록에 칸을 넣으면 예전 PC 앱의 `clean_farm`이 지움).
  - **터치 보석**(이슈 #128): 농장 화면의 센 터치(매크로 막기 뒤)가 50~150번(무작위) 쌓일 때마다 보석 1개(배율 없이 늘 1개), 3시간에 30개(흔들기와 같은 구간, 따로 셈). 숫자는 같은 `core/balance/shake.py`(`TAP_GEM_MIN`·`TAP_GEM_MAX`·`TAP_GEM_PERIOD_MAX`), 규칙은 `web/src/core/tapGems.ts`, 쌓은 수와 이번 구간에 받은 수는 localStorage `ssalmeok.tapgems.v1`(흔들기와 같이 농장 기록에 칸을 넣지 않음). 보석은 흔들기와 같은 길(`ui/shakeBand.ts`의 `grantGems`)로 들어갑니다.
  - **보석 한도 안내**(이슈 #172): 농장 화면 상단 바의 보석을 누르면 이번 3시간 구간에 터치·흔들기로 받은 수 / 한도와 다시 차기까지 남은 시간을 잠깐(토스트) 보여 줍니다. 글자는 `web/src/ui/view.ts`의 `gemLimitText`·`resetLeftText`, 값은 `TapGems`·`ShakeSchedule`의 `periodClaimed()`와 `gemPeriodLeftMs()`.
- **우편함 보석 칸:** 같이 치는 웹은 흔들기 보석을 `press_inbox.gems`(누적)로 보내고(`push_presses(p_gems)`), 주 기기는 그 수를 확률 없이 `farm.gems`에 더하며 어디까지 더했는지는 `saves.absorbed_gems`에 둡니다(`saves.absorbed` 안에 넣지 않음: 예전 PC 앱이 모르는 칸을 버려 두 번 들어감). 서버 `supabase/migrations/20261220000000_inbox_gems.sql`, 점검 `supabase/tests/19_inbox_gems.test.sql`. 이 칸을 모르는 예전 PC 앱·서버와도 같이 돌아야 합니다.
- 자동 빌드: `web` job(ubuntu)이 `npm ci`, 타입 점검, 테스트, 빌드를 합니다. 그래서 `check`·`build`·`build-mac`의 `check.py`는 `SSALMEOK_SKIP_WEB=1`로 npm 점검만 건너뜁니다(`check_web_workflow`가 `web` job이 있는지 확인). 파이썬 쪽 웹 점검(숫자·정답 파일 최신인지)은 건너뛰지 않습니다. 로컬에서는 Node 24 이상이 있으면 `check.py`가 npm 점검도 돌리고, 없거나 24 미만이면 건너뜁니다(`CI`가 있으면 실패).
- 시험은 가짜 서버(`web/test/fakeServer.ts`)로 합니다. 실제 서버에 쓰는 시험은 하지 않습니다.
- **실시간 초인종**(ADR 0006): `web/src/net/live.ts`(`LiveTransport`, 진짜는 supabase-js 채널 `supabaseLive`)를 `startApp`이 만들어 `Session` → `Online`·`PolicySync`에 넘깁니다. 규칙은 PC와 같습니다(`policy` → 정책 번호, 같이 치는 기기 `saves` → mirror, 주 기기 `press_inbox` → absorb, Presence, 알림 중 간격 2분·10분은 `game-data.json`의 `sync.MIRROR_LIVE_EVERY`·`ABSORB_LIVE_EVERY`, `policy.POLICY_LIVE_MS`). 웹에는 우편함이 없어 `mail`은 듣지 않습니다. 토큰은 supabase-js가 알아서 넣습니다. 시험은 가짜 통로 `web/test/fakeLive.ts`.
- **플레이 기록**(이슈 #75): PC `ui/game_log.py`와 같은 규칙으로 로그인한 주 기기(맞추는 탭)의 gacha·buy·sell·exchange·sync·season을 `log_events`로 남깁니다. 줄 규칙은 `web/src/net/gameLog.ts`(정답 `web/test/golden_view/game_log.json`, `web_view_golden.py`), 모으기·보내기는 `web/src/app/gameLog.ts`의 `PlayLog`(`Session.buy`·`pull`·`sell`·`sellAll`·`exchange`, `Online.applySynced`가 부름), 못 보낸 줄은 localStorage `ssalmeok:game_log`. PC `net/game_log.py`의 줄 모양·숫자를 바꾸면 `export_web_data.py`·`web_view_golden.py`를 다시 돌립니다.
- **홈 화면 설치 안내**(웹에만 있음): 규칙은 `web/src/app/install.ts`(순수, 테스트 `web/test/install.test.ts`), 화면은 `web/src/ui/install.ts`(첫 수확 뒤 탭 줄 위 띠, [닫기] 7일, 설정 탭 '앱으로 설치'). 서비스 워커는 두지 않습니다(새 버전 확인을 캐시가 막지 않게, 이유는 `docs/web.md`). 아이콘은 `web/scripts/make_icons.py`로 만듭니다.

## 디버그 모드

- 켜기: 소스 실행(`.\2_run.bat`, `uv run python -m ssalmeok`)은 늘 디버그 모드입니다(`app.debug_requested`). 사용자 화면 그대로 보려면 `.\2_run.bat nodebug`(`--no-debug`)로 켭니다. exe(`sys.frozen`)는 늘 디버그 모드가 아니고, `ui.debug`와 `devtools`는 `1_build.bat`의 `--exclude-module`로 빌드에서 뺍니다. `MainWindow.open_debug`만 `ui.debug`를 늦게 import하므로 보통 실행에서는 디버그 모듈을 읽지 않습니다.
- 디버그 창 탭: **펫**(목록, 추가·수정·삭제), **게임**(코인·보석·키 입력 더하기, 작물 다 자라게, 부스트, 모든 동물 주기, 가짜 업데이트 창, 지금 저장), **정보**(버전, 판, 저장 폴더, 경로). 게임 조작은 `Controller.debug_*`를 거칩니다. 숫자를 바꾸는 조작(코인·보석·키 입력 더하기, 작물 다 자라게, 부스트, 모든 동물 주기)은 농장에 `dev: "debug"` 표시를 남겨 그 기록은 전체 순위에서 빠집니다(매크로 경고 보기는 남기지 않음).
- 디버그 창의 펫 탭은 `resources/animals`를 직접 고칩니다(`LocalPetStore`). GIF·zip을 편집기에 끌어다 놓고 걷기·멈춤·쉬기 칸에 넣으면 `<id>/<id>_<모션>_<가로>px.gif`로 복사하고, `animals.json`의 순서와 모양을 그대로 둔 채 항목을 넣거나 고칩니다. 삭제는 폴더를 휴지통으로 보냅니다. 파일 규칙은 `core/petfiles.py`, json 규칙은 `devtools/pets.py`에 있습니다.
- **2.4부터 펫은 서버에서 관리합니다.** 배포 앱에서 관리자·주인 계정은 우클릭 메뉴 "콘텐츠 관리" → **펫** 탭에서 같은 편집기를 쓰고(펫 담당 권한은 없앴고, 따로 있던 "펫 관리" 창은 이 탭으로 합침), 저장하면 서버(`net/pet_store.py`의 `ServerPetStore`: 저장소 버킷 `pets`에 그림, `pets` 표에 정보)에 올라갑니다. 서버에서는 지우지 않고 숨깁니다(뽑기·도감에서 빠지고, 이미 가진 사람에게는 남음). 앱은 켤 때와 정책 번호가 바뀔 때(1분마다 확인) `ui/pet_sync.py`가 서버 펫을 확인해 `<저장 폴더>/pets/`에 받고(시트가 있는 펫은 시트만 받음: `net/pets.py`의 `wanted`, 예전에 받아 둔 GIF는 다시 받지 않고 치움, 이슈 #198), 내장 펫과 합쳐(같은 id면 서버가 이김) 바로 반영합니다. 내장 펫을 서버로 처음 올리는 방법은 `scripts/push_pets.py`(`docs/online-setup.md`).
- 고친 뒤에는 `core/animals.reload()`가 `ANIMALS`/`ANIMAL_BY_ID`를 그 자리에서 다시 채우고, 그림 캐시(`AnimalAssets.clear`)를 비운 뒤 `changed(all)`을 보냅니다. 앱을 다시 켤 필요가 없습니다.
- 계획: `docs/plans/2026-12-04-디버그-모드와-펫-관리.md`

## 그림 파일과 규칙

- 그림·글꼴·아이콘은 모두 `ssalmeok.paths.resource_path("images/…")`로 불러옵니다(`resources/` 기준). 공지·패치노트는 `ssalmeok.paths.release_path()`(`releases/` 기준)로 읽습니다. py로 실행할 때는 프로젝트 폴더 아래, exe일 때는 `_MEIPASS` 아래에 같은 모양으로 있습니다.
- `resources/animals/animals.json`에 뽑기 동물 목록이 있습니다(`id` = 폴더 이름, 선택 항목 `weight`, `fps`, `frames`). 파일이 없으면 `DEFAULT_ANIMALS`의 기본 20마리를 씁니다. 동물 폴더마다 `<id>_sheet.png`(줄 순서: walk/idle/rest) 또는 `<id>_{idle,walk,rest}_32px.gif`가 있습니다(일부는 `_64px`).
- 아래는 **내장** 스킨·효과·글꼴·작물 그림입니다. 서버 콘텐츠 그림은 `<저장 폴더>/content/<kind>/<id>/<파일>`에 받아 두고, 어느 쪽이든 `core/content.py`의 `file_of`/`crop_file`로 찾습니다(서버 그림 크기 규칙은 같음: 기본 화면 1008×400, 미니 216×216 프레임의 배수이고 여러 줄도 됨, 작물 PNG 정사각형 16~128px).
- `resources/skins/<스킨id>_normal_sheet.png`(프레임 비율 1008×400)와 `<스킨id>_mini_sheet.png`(216×216)는 프레임을 가로로 이어 붙인 그림이고, 프레임이 많으면 여러 줄(왼쪽 위부터 오른쪽으로, 줄이 끝나면 다음 줄, 빈칸 없이)로 둘 수 있습니다(이슈 #265). 프레임 자리는 `core/content.py`의 `sheet_grid`·`sheet_cell`이 시트 크기로 계산하고(웹은 `theme.ts`의 `sheetGrid`), 파일이 없으면 단색 배경이 됩니다.
- `resources/effects/<묶음>/<id>_{normal,mini}_sheet.png`도 같은 방식입니다.
- 내장 작물 그림은 `resources/images/<그림 이름>_{1_seed,3_growing,4_harvest}.png`(이름 표는 `core/content.py`의 `CROP_IMG`, `level_design.py`의 작물 id에서 만듦. 레벨디자인 v2로 더한 그림은 16px, v3은 그중 앞 51종을 씀), 새싹은 모든 작물이 `sprout.png`를 같이 씁니다. 내장 글꼴은 `resources/fonts/<file>`.
- 농장 저장 데이터에 항목을 추가하면 `core/farm.py`의 `new_farm()`과 `clean_farm_report()`도 같이 고쳐야 예전 저장 파일이 깨지지 않습니다. 창 설정(`settings`, 예: `auto_update`)은 그냥 dict라서 기본값만 코드에서 정하면 됩니다.

## 공지와 패치노트 (`releases/`)

- 공지 창 맨 위의 공지는 **서버 공지**입니다(주인 결정 2026-12-05, `docs/plans/2026-12-05-서버-공지.md`). 관리자·주인이 관리 창 **공지** 탭에서 고치면 바로 바뀌고, 켜 있는 앱은 1분 안에 받아 저장 폴더의 `notice.json`(`net/notice.py`)에 둡니다. 서버는 `supabase/migrations/20261217000000_notice.sql`(`game_notice`, `admin_set_notice`, 0~4000자, 바뀌면 정책 번호가 오름).
- `releases/공지.md`: 서버 공지를 아직 받은 적이 없을 때(처음 켬, 오프라인, 공지 함수가 없는 서버) 보여 주는 기본 공지입니다. 서버 공지가 빈 글이면 이 파일로 돌아가지 않고 "공지 없음"입니다.
- `releases/<버전>.md`(예: `2.3.md`): 그 버전의 패치노트입니다. 제목 없이 목록으로 씁니다. 공지 창 아래쪽은 버전 버튼(`v2.8.0 (지금 버전) ▼`)으로 고른 **버전 하나**만 보여 주고, 처음에는 지금 버전(없으면 가장 새 버전)을 고릅니다(`view/info.py`의 `note_choices`, `default_note`, `note_markdown`). GitHub 릴리스 본문과 앱의 업데이트 창 노트(여러 버전을 이어 보여 줌)도 같은 파일에서 나옵니다.
- 이름이 버전 모양이 아닌 `.md`는 패치노트로 치지 않습니다.

## 버전과 릴리스

자세한 절차는 `docs/release.md`에 있습니다. 요약하면 다음 순서입니다.

1. `uv run python scripts/bump_version.py <새 버전>`
2. `releases/<새 버전>.md`를 씁니다.
3. `release/v<새 버전>` 갈래에 커밋하고 PR을 열어 승인을 받아 합친 뒤, master에서 `git tag v<새 버전>`, `git push origin v<새 버전>`

GitHub Actions(`.github/workflows/build.yml`)가 확인, 빌드, 릴리스까지 합니다. master 푸시·PR에서는 `check` job(Windows에서 `check.py`)과 `web` job(ubuntu, 웹 타입 점검·테스트·빌드)만 돌고, 앱 빌드는 새 버전 게시(태그)와 직접 실행(workflow_dispatch)에서만 합니다(비용, 주인 결정 2026-12-05). Windows는 `build` job, Mac은 `build-mac` job(`macos-latest`)이 만들고, `release` job이 `build`·`build-mac`·`web`이 모두 성공한 뒤 붙입니다. 태그일 때는 `release` 다음에 `deploy-web` job이 웹을 GitHub Pages에 올립니다(`pages: write`는 이 job에만, 웹 버전 = PC 버전이라 릴리스가 실패하면 웹도 올리지 않음). `check`·`build`·`build-mac`의 `check.py`는 `SSALMEOK_SKIP_WEB=1`로 npm 점검만 건너뜁니다(웹 job이 함). Pages 설정은 `docs/release.md`의 "웹 버전 (처음 한 번)"입니다. 빌드 바로 전에 GitHub secret `SAVE_SEAL_KEY`로 봉인 키 파일을 만들고(`scripts/write_seal_key.py`, PR 빌드에는 넘기지 않음), 새 버전 게시(태그) 빌드에서 이 secret이 비어 있으면 실패합니다. 릴리스 자산은 포터블 `ssalmeok_qt.exe`, 설치 파일 `ssalmeok_setup.exe`, Mac 앱 `ssalmeok_mac.zip`과 각각의 `.sha256`입니다. 자산 이름은 `update/updater.py`의 `ASSET_NAME`/`SETUP_ASSET_NAME`/`MAC_ASSET_NAME`과 `build.yml`의 `env`가 같아야 하고, `check.py`가 확인합니다. 포터블 이름을 바꾸면 이미 깔린 포터블 앱이 업데이트를 찾지 못합니다.

## 명령어 (PowerShell, 프로젝트 폴더에서)

가상환경은 uv로 관리합니다(`pyproject.toml`, `uv.lock`, `.python-version`). 의존성은 `pyside6-essentials`(QtCore/QtGui/QtWidgets만 씀), 실시간 알림 웹소켓 `websockets`(`net/realtime.py`만 씀, `docs/adr/0006-실시간-연결.md`)와 빌드용 `pyinstaller`(`build` 그룹, 기본 설치)뿐입니다. macOS에서만 `pyobjc-framework-Quartz`(키 세기·권한)와 빌드용 `pillow`(아이콘 변환)가 더 설치됩니다(`sys_platform == 'darwin'`). `uv.lock`은 두 운영체제를 함께 맞추므로 의존성을 바꾼 뒤에는 `uv lock`을 합니다. MS Store Python은 `%APPDATA%` 쓰기를 다른 폴더로 돌려 저장 위치가 exe와 달라지므로, `python-preference = "only-managed"`로 uv가 받은 Python만 씁니다.

```powershell
uv sync                                   # .venv 만들기/맞추기
.\2_run.bat                               # 소스로 실행 (= uv run python -m ssalmeok)
.\2_run.bat nodebug                       # 디버그 메뉴 없이 실행 (= uv run python -m ssalmeok --no-debug)
.\1_build.bat                             # exe 빌드 -> dist\쌀먹_qt.exe  (폴더 방식: .\1_build.bat dir)
.\1_build.bat setup                       # 폴더 방식 빌드 + Inno Setup -> dist\ssalmeok_setup.exe (ISCC 필요)
uv run python scripts/check.py            # 버전 일치 + 모든 모듈 import + 층 규칙 + 단위 테스트 (CI와 같음)
uv run python -m unittest discover tests  # 단위 테스트만
```

- **Claude Code의 `!` 명령은 Git Bash로 돕니다.** 거기서 `._run.bat`을 치면 `\`가 사라져 실패하므로 `./2_run.bat`(`./2_run.bat nodebug`)으로 씁니다. PowerShell 창에서는 위 그대로 `._run.bat`입니다. 콘솔 로그 한글은 cp949라 bash에서는 깨져 보입니다.
- **설치한 쌀먹(exe)이 켜 있으면 소스 실행은 '이미 켜져 있어'로 바로 끝납니다**(한 번만 실행, 트레이로 숨어 있을 수도 있음). 트레이 아이콘 우클릭 → 종료로 먼저 끄고 켭니다.

웹 버전(`web/`, Node 24 이상, 자세한 것은 "웹 버전"과 `docs/web.md`):

```powershell
cd web
npm ci                  # 설치
npm test                # 테스트 (파이썬 정답 파일과 같은지 포함)
npm run typecheck       # 타입 점검
npm run build           # web/dist/ 만들기
npm run dev             # 개발 서버 http://localhost:5173/
npm run shots           # 폰 크기 화면 그림을 .ai/ 에 저장 (Playwright, 자동 점검에는 없음)
```

Mac(터미널, 프로젝트 폴더에서):

```bash
./2_run_mac.command                       # 소스로 실행 (= uv run python -m ssalmeok, 디버그 모드). nodebug 인자로 사용자 화면
./1_build_mac.command                     # .app 빌드 -> dist/쌀먹.app, dist/ssalmeok_mac.zip (ad-hoc 서명)
uv run python scripts/check.py            # Windows와 같은 확인
```

빌드 설정의 기준은 `1_build.bat`(Mac은 `1_build_mac.command`)입니다. `resources/`와 `releases/`를 폴더째 묶고, 쓰지 않는 PySide6 모듈은 뺍니다. 먼저 `uv sync --frozen`으로 `.venv`를 맞춘 뒤 PyInstaller를 돌립니다. 환경 변수 `CI`가 있으면 `pause`로 멈추지 않습니다. `쌀먹_qt.spec`, `build\`, `dist\`는 빌드 결과물이라 커밋하지 않습니다. 진입점은 `src\ssalmeok\__main__.py`이고, PyInstaller가 import를 따라가 패키지 전체를 묶으므로 모듈을 추가해도 `1_build.bat`을 고칠 필요가 없습니다(문자열로만 import하는 모듈을 만들면 `--hidden-import`가 필요). 반대로 디버그 전용 패키지(`ssalmeok.ui.debug`, `ssalmeok.devtools`)는 `--exclude-module`로 뺍니다. Windows 빌드는 Mac 전용 모듈(`ssalmeok.platform.mac`, `ssalmeok.ui.windows.permission`)도 뺍니다.

단위 테스트는 `tests/`에 있습니다(Game 규칙, 농장 정리, 저장, 상점·뽑기 줄 계산, view 함수, controller 알림과 창 갱신, 업데이터, 설치판, 부스트 넘김, 버전, 공지 읽기, 한 번만 실행, 로그, 화면 결함 회귀, 오프스크린 창, 펫 관리 도구, 콘텐츠 관리 창(펫 탭 포함), 디버그 창, macOS 지원). Windows 전용 테스트(뮤텍스, 레지스트리, 인스톨러 경로)는 다른 운영체제에서 건너뛰고(`skipUnless(os.name == "nt")`), Mac 순수 로직(`tests/test_mac.py`)은 어느 운영체제에서나 돕니다. 그 밖의 핵심 코드(`core/`, `view/`, `ui/theme/skinart.py`의 순수 함수)도 화면 없이 확인할 수 있게 만들어져 있습니다. 예를 들어 `Game(new_farm(), clock=가짜_시계, rng=가짜_난수)`를 만들어 확인합니다. 화면을 그림으로 확인할 때는 `QT_QPA_PLATFORM=offscreen`에서 창을 만들고 `widget.grab().save(...)`로 `.ai/`에 저장합니다.

## macOS

- 사용자 안내(설치, 우클릭 → 열기, 입력 모니터링 권한, 서명 인증서와 GitHub secret)는 `docs/mac.md`, 설계는 `docs/adr/0003-macOS.md`에 있습니다.
- 이 PC가 Windows여도 Mac 순수 로직 테스트는 돕니다. 실제 Mac 동작(이벤트 탭, 권한, Dock 위치, `ditto`/`open`/`codesign`, 자동 실행)은 GitHub의 `build-mac` job과 사용자의 Mac에서만 확인할 수 있습니다. 이것을 사용자에게 분명히 말합니다.
- Windows 동작·빌드·설치판·자산 이름·업데이트 경로는 Mac 작업으로 바뀌면 안 됩니다. Mac 분기는 `sys.platform == "darwin"`으로만 고릅니다.
- `*.command` 파일은 줄바꿈이 LF여야 하고(`.gitattributes`), 실행 권한이 있어야 Finder에서 두 번 눌러 켜집니다. 새로 만들면 `git update-index --chmod=+x <파일>`로 권한을 기록합니다.
- 서명: secret `MAC_CERT_P12`(base64 p12), `MAC_CERT_PASSWORD`가 있으면 그 셀프 서명 인증서로, 없으면 ad-hoc 서명입니다. 2.5.0 다음 버전부터 셀프 서명 인증서 "Ssalmeok Code Signing"을 씁니다(백업은 `.env`, 바꾸지 않음. 바꾸면 모든 Mac 사용자가 입력 모니터링 권한을 다시 줘야 함). ad-hoc이면 업데이트 뒤 입력 모니터링 권한을 다시 줘야 할 수 있습니다. 유료 Apple 개발자 계정과 공증은 쓰지 않습니다(사용자 결정).
- Mac에서 시험할 때도 진짜 기록(`~/Library/Application Support/쌀먹`)은 건드리지 않습니다. 임시 `HOME`으로 켭니다.
