# 릴리스 절차

버전은 `src/ssalmeok/update/version.py`의 `VERSION` 한 곳에서 정합니다. 형식은 늘 세 자리 `주.부.수`입니다(2.4.1부터, 예: `2.5.0`, `2.5.1`). 새 기능은 가운데 숫자, 고친 것만이면 끝 숫자, 큰 변화는 첫 숫자를 올립니다. 태그는 앞에 `v`를 붙입니다(`v2.5.0`). 예전 태그(`v2.3`, `v2.4`)는 그대로 두고, 앱의 버전 비교는 `2.4`와 `2.4.0`을 같게 봅니다. 비교는 숫자로 하므로 `2.10`이 `2.9`보다 높습니다.

## 순서

1. 버전 올리기
   ```powershell
   uv run python scripts/bump_version.py 2.5.0
   ```
   `src/ssalmeok/update/version.py`, `pyproject.toml`, `uv.lock`을 맞추고, `releases/2.4.md`가 없으면 틀을 만듭니다.
2. `releases/2.4.md`에 바뀐 점을 씁니다. 이 파일이 세 군데에 그대로 쓰입니다.
   - 공지 창의 패치노트
   - GitHub 릴리스 본문
   - 앱 업데이트 창의 노트
   제목은 쓰지 않습니다(`## v2.5.0`는 앱과 릴리스가 붙입니다). 목록(`- `)으로 쓰고, 하위 항목은 두 칸 들여 씁니다.
3. 로컬에서 확인합니다.
   ```powershell
   uv run python scripts/check.py v2.4
   ```
4. 서버 마이그레이션을 확인합니다(아래 "서버 마이그레이션 확인"). 아직 실제 서버에 올리지 않은 것이 있으면 **태그를 올리기 전에** 올립니다.
5. 커밋해 PR로 올리고, 승인을 받아 합친 뒤 master에서 태그를 올립니다(2026-12-05부터 master에는 PR로만 합침, `AGENTS.md` 2절).
   ```powershell
   git switch -c release/v2.5.0
   git commit -am "v2.5.0"
   git push -u origin release/v2.5.0
   gh pr create --fill
   # 승인을 받은 뒤
   gh pr merge --merge --delete-branch
   git switch master
   git pull --ff-only
   git tag v2.5.0
   git push origin v2.5.0
   ```
6. GitHub Actions(`build`)가 다음을 합니다. 앱 빌드(`build`, `build-mac`, `release`)는 **태그와 직접 실행(workflow_dispatch)에서만** 돕니다. master 푸시와 PR에서는 `check` job(Windows에서 `check.py`)과 `web` job(ubuntu, 웹 점검·빌드)만 돌아 Actions 비용을 아낍니다(2026-12-05, Mac 러너는 분당 비용이 큼). Mac 쪽을 크게 바꿨으면 태그 전에 GitHub Actions 화면에서 직접 실행으로 한 번 빌드해 봅니다(`gh workflow run build.yml`).
   - `build` job: 읽기 권한(`contents: read`)만 가진다. 다음 순서로 진행한다.
     - 확인: 태그와 버전이 같은지, 노트가 있는지, 자산 이름이 맞는지, import, 단위 테스트
     - 포터블 exe 빌드(`1_build.bat`)
     - 설치 파일 빌드(`1_build.bat setup`). 러너에 Inno Setup이 없거나 `Korean.isl`이 없는 버전이면 `choco upgrade innosetup`으로 먼저 설치한다.
     - 결과물 4개를 아티팩트로 올리기
   - `build-mac` job(`macos-latest`, Apple Silicon): `build`와 함께 돈다. 읽기 권한만 가진다.
     - 확인: `build`와 같은 `check.py`(Mac에서 도는 테스트 포함)
     - `.app` 빌드·서명·zip(`1_build_mac.command`). secret `MAC_CERT_P12`/`MAC_CERT_PASSWORD`가 있으면 그 인증서로, 없으면 ad-hoc 서명. PR 빌드에는 secret을 넘기지 않는다.
     - 빌드한 앱을 화면 없이 15초 켜 보기(꺼지거나 로그에 오류가 있으면 실패)
     - 결과물 2개를 아티팩트로 올리기
   - `web` job(`ubuntu-latest`, 늘 돎): `npm ci` → 타입 점검 → 테스트 → 빌드(`web/dist`). 태그면 `web/dist/version.json`이 태그와 같은지 보고 Pages 아티팩트로 올린다. 읽기 권한만 가진다. `check`·`build`·`build-mac`의 `check.py`는 `SSALMEOK_SKIP_WEB=1`로 npm 점검만 건너뛴다(웹 숫자·정답 파일이 최신인지 보는 파이썬 쪽 점검은 그대로 돎).
   - `release` job: `build`, `build-mac`, `web`이 끝난 뒤 태그(`v*`)일 때만 돈다. 아티팩트를 받아 릴리스 `쌀먹 v2.5.0`를 만들고 다음 6개를 붙인다. 쓰기 권한(`contents: write`)은 이 job에만 있어서, PR 빌드에는 쓰기 토큰이 붙지 않는다.
     - `ssalmeok_qt.exe`, `ssalmeok_qt.exe.sha256`: 포터블
     - `ssalmeok_setup.exe`, `ssalmeok_setup.exe.sha256`: 설치 파일
     - `ssalmeok_mac.zip`, `ssalmeok_mac.zip.sha256`: Mac 앱

   실행 중인 앱은 켤 때나 30분마다(2.8.0 전 버전은 1시간, 2.4.1 이하는 6시간) 이 릴리스를 찾아 업데이트 창을 띄웁니다. 포터블은 exe를 받아 바꾸고, 설치판은 설치 파일을 받아 조용히 설치한 뒤 다시 켜집니다([ADR 0002](adr/0002-인스톨러.md)). Mac 앱은 zip을 받아 `.app`을 바꾼 뒤 다시 켜집니다([ADR 0003](adr/0003-macOS.md)).
   - `deploy-web` job(`ubuntu-latest`): `release`가 성공한 **뒤에** 태그일 때만 돌아 웹을 `https://ssalmeok.ndev.io.kr/`(GitHub Pages 커스텀 도메인)에 올린다. `pages: write`, `id-token: write`는 이 job에만 있다. 웹 버전은 PC 버전과 같아야 해서(서버가 PC보다 높은 버전 기록을 보면 PC가 `outdated`로 멈춤) PC 릴리스가 실패하면 웹도 올라가지 않게 순서를 이렇게 했다([ADR 0005](adr/0005-웹-버전.md)).

   `build-mac`이나 `web`이 실패하면 릴리스가 만들어지지 않습니다(Windows 자산도 함께 멈춤). 릴리스는 됐는데 `deploy-web`만 실패하면 같은 태그를 지우지 않고 Actions 화면에서 그 job만 다시 실행(Re-run)합니다.

### 웹 버전 (처음 한 번)

- GitHub 저장소 Settings → Pages → Source를 **GitHub Actions**로 바꿔 둡니다. 안 하면 `deploy-web`이 실패합니다.
- `github-pages` 환경의 배포 규칙도 한 번 고칩니다. 자동으로 만들어지는 이 환경은 **기본 브랜치(master)에서 도는 배포만** 허용하는데, `deploy-web`은 `v*` 태그에서 돌아서 그대로면 배포가 거절됩니다. Settings → Environments → `github-pages` → Deployment branches and tags에서 **Add deployment branch or tag rule**로 종류 Tag, 이름 `v*`를 추가합니다. (환경은 첫 `deploy-web` 실행 때 만들어지므로 목록에 없으면 먼저 Settings → Environments에서 `github-pages`를 만들어도 됩니다. 규칙이 맞는지는 처음 게시하는 태그에서 `deploy-web`이 통과하는지로 확인합니다. 거절되면 Actions 화면의 오류 글에 이 규칙을 보라고 나옵니다.)
- Supabase Auth Redirect URLs에 `https://ssalmeok.ndev.io.kr/`와 `http://localhost:5173/`를 넣고, 웹용 마이그레이션 `20261220000000_inbox_gems.sql`을 올립니다([online-setup.md](online-setup.md)의 4절, 4-1절).
- 새 버전을 게시하면 PC와 웹이 같은 번호로 함께 나갑니다. 웹만 따로 올리는 길은 없습니다. 올라간 웹이 새 번호인지는 `https://ssalmeok.ndev.io.kr/version.json`으로 볼 수 있습니다.

## 서버 마이그레이션 확인

새 앱이 쓰는 서버 함수·표(`supabase/migrations/`)가 실제 서버에 없으면, 앱은 대개 조용히 예전처럼 동작하지만 새 기능은 동작하지 않습니다(예: 서버 공지, 2026-12-05). 그래서 게시할 때마다 태그 전에 확인합니다(주인 결정 2026-12-05).

```powershell
npx supabase migration list            # Local 에만 있고 Remote 가 빈 줄 = 아직 안 올림
npx supabase db push                   # 승인을 받은 뒤: 안 올린 것을 이름 순서대로 모두 올림
npx supabase migration list            # 다시 확인 (모든 줄에 Remote 가 있어야 함)
```

- 처음 쓰는 컴퓨터면 `npx supabase login`, `npx supabase link --project-ref <프로젝트-id>`가 먼저 필요합니다([online-setup.md](online-setup.md)).
- **Supabase CLI v3부터**는 `migration list`·`db push`가 기본으로 로컬 DB를 봅니다. 운영 서버는 `--remote`로 고르는데, 이 네트워크처럼 IPv6가 안 되면 `DbConfigIpv6Error`가 나므로 IPv4 pooler 주소를 직접 줍니다: `--remote="postgresql://postgres.<프로젝트-id>:<비밀번호(URL 인코딩)>@aws-1-ap-northeast-2.pooler.supabase.com:5432/postgres"`. `.env`의 DB 비밀번호에 역슬래시가 있어서, bash에서 `. ./.env`로 읽으면 값이 바뀌어 인증이 실패합니다(파일 값을 그대로 읽어 URL 인코딩). 에이전트가 실행하면 `db push`가 확인을 요구하므로 주인 승인을 받은 뒤 `--yes`를 붙입니다.
- `db push`는 이번 버전 것만이 아니라 **아직 안 올린 것을 모두** 올립니다. 목록에 이번 버전과 상관없는 파일이 섞여 있으면 각각이 무엇을 바꾸는지 먼저 확인합니다.
- 먼저 올려도 되는 것: 표·함수·칸을 **더하기만** 하는 변경. 예전 앱은 새 함수를 부르지 않으므로 영향이 없습니다.
- 순서를 따로 정해야 하는 것: 함수·칸을 지우거나 이름을 바꿈, 함수가 받는 인자나 돌려주는 모양을 바꿈, 예전 앱이 보내지 않는 칸을 필수로 만듦. 예전 앱이 아직 많으므로, 새 앱과 예전 앱이 함께 돌 수 있는 단계로 나눕니다.
- 올리기 전에 로컬에서 `npx supabase test db`(Docker 필요, `supabase/tests/`의 pgTAP. 웹용 `19_inbox_gems.test.sql` 포함)로 점검해 두면 안전합니다.
- 마이그레이션 번호를 바꾼 적이 있는 파일(`20261220000000_inbox_gems.sql`은 처음에 `20261217000000`, 그다음 `20261219000000`)을 예전 번호로 올린 서버는 `migration repair`가 필요합니다. 순서는 [online-setup.md](online-setup.md)의 4-1절 3번입니다(마지막은 `db push`가 아니라 `db push --include-all`).
- 올린 뒤에는 `docs/online-setup.md`에 어느 파일을 실제 서버에 적용했는지 적습니다.

## 로컬에서 설치 파일 만들기

```powershell
.\1_build.bat setup        # onedir 빌드 -> dist\쌀먹_qt\, 설치 파일 -> dist\ssalmeok_setup.exe
```

Inno Setup 6이 필요합니다. 없으면 관리자 권한 없이 설치할 수 있습니다.

```powershell
winget install --id JRSoftware.InnoSetup -e --scope user
```

설치 파일 설정은 `installer/ssalmeok.iss`에 있습니다. 버전은 `1_build.bat`이 `version.py`에서 읽어 `/DAppVersion=`으로 넘기므로 `.iss`에는 적지 않습니다. `AppId`는 바꾸지 않습니다.

## 로컬에서 Mac 앱 만들기 (Mac에서)

```bash
./1_build_mac.command      # dist/쌀먹.app, dist/ssalmeok_mac.zip (ad-hoc 서명)
MAC_SIGN_IDENTITY="쌀먹 코드 서명" ./1_build_mac.command   # 키체인에 있는 셀프 서명 인증서로
```

Apple Silicon Mac과 uv가 필요합니다. 서명 인증서를 만들고 GitHub secret에 넣는 방법은 [mac.md](mac.md)의 "서명 인증서"에 있습니다.

## 주의

- 태그를 올린 뒤에는 버전을 바꾸지 않습니다. 고칠 것이 있으면 다음 버전(예: `2.5.0` → `2.5.1`)으로 냅니다.
- 릴리스 자산 이름은 두 곳에 따로 적혀 있고, 서로 같아야 합니다. 어긋나면 `scripts/check.py`가 실패합니다.
  - 포터블 `ssalmeok_qt.exe`: `src/ssalmeok/update/updater.py`의 `ASSET_NAME`, `.github/workflows/build.yml`의 `ASSET`
  - 설치 파일 `ssalmeok_setup.exe`: `SETUP_ASSET_NAME`, `SETUP_ASSET`(그리고 `installer/ssalmeok.iss`의 `OutputBaseFilename`)
  - Mac 앱 `ssalmeok_mac.zip`: `MAC_ASSET_NAME`, `MAC_ASSET`

  이름을 바꾸면 그 전 버전 앱은 새 릴리스를 찾지 못합니다. 포터블 자산은 예전 포터블 앱이 찾으므로 설치판이 생긴 뒤에도 계속 올립니다.
- 초안(draft)과 사전 공개(prerelease) 릴리스는 앱이 무시합니다. 미리 시험하려면 prerelease로 올립니다.
- 설치판 업데이트를 확인할 때는 가짜 릴리스 JSON에 `ssalmeok_setup.exe`와 `.sha256` 자산을 넣습니다. 설치판은 설치 파일 자산이 없는 릴리스를 건너뜁니다. 확인 순서는 [ADR 0002](adr/0002-인스톨러.md)의 "결과"에 있습니다.
- Mac 업데이트를 확인할 때는 가짜 릴리스 JSON에 `ssalmeok_mac.zip`과 `.sha256` 자산을 넣습니다. Mac 앱은 Mac 자산이 없는 릴리스를 건너뜁니다. 실제 교체(`ditto`, `open -n`)는 Mac에서만 확인할 수 있습니다.
- 업데이트 동작은 가짜 서버로 확인할 수 있습니다. 환경 변수 `SSALMEOK_UPDATE_API`에 GitHub API와 같은 모양의 JSON 주소를 넣고 켭니다. 소스(`2_run.bat`)로 켤 때는 이것만 있으면 되고, **exe로 켤 때는 `SSALMEOK_UPDATE_TEST=1`도 함께 넣어야** 따릅니다. 이 값이 없으면 exe는 환경 변수를 무시하고 GitHub 주소를 씁니다(남아 있던 환경 변수 하나로 사용자의 exe가 다른 주소를 보지 않게). 설계는 [ADR 0001](adr/0001-자동-업데이트.md)에 있습니다.
