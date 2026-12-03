# 릴리스 절차

버전은 `src/ssalmeok/update/version.py`의 `VERSION` 한 곳에서 정합니다. 형식은 `주.부`나 `주.부.수`이고(예: `2.4`, `2.4.1`), 태그는 앞에 `v`를 붙입니다(`v2.4`). 비교는 숫자로 하므로 `2.10`이 `2.9`보다 높습니다.

## 순서

1. 버전 올리기
   ```powershell
   uv run python scripts/bump_version.py 2.4
   ```
   `src/ssalmeok/update/version.py`, `pyproject.toml`, `uv.lock`을 맞추고, `releases/2.4.md`가 없으면 틀을 만듭니다.
2. `releases/2.4.md`에 바뀐 점을 씁니다. 이 파일이 세 군데에 그대로 쓰입니다.
   - 공지 창의 패치노트
   - GitHub 릴리스 본문
   - 앱 업데이트 창의 노트
   제목은 쓰지 않습니다(`## v2.4`는 앱과 릴리스가 붙입니다). 목록(`- `)으로 쓰고, 하위 항목은 두 칸 들여 씁니다.
3. 로컬에서 확인합니다.
   ```powershell
   uv run python scripts/check.py v2.4
   ```
4. 커밋하고 태그를 올립니다.
   ```powershell
   git commit -am "v2.4"
   git tag v2.4
   git push origin master v2.4
   ```
5. GitHub Actions(`build`)가 다음을 합니다.
   - `build` job: 확인(태그와 버전이 같은지, 노트가 있는지, 자산 이름이 맞는지, import, 단위 테스트), exe 빌드, 결과물을 아티팩트로 올리기. 읽기 권한(`contents: read`)만 가진다.
   - `release` job: `build`가 끝난 뒤 태그(`v*`)일 때만 돈다. 아티팩트를 받아 릴리스 `쌀먹 v2.4`를 만들고 `ssalmeok_qt.exe`와 `ssalmeok_qt.exe.sha256`을 붙인다. 쓰기 권한(`contents: write`)은 이 job에만 있어서, PR 빌드에는 쓰기 토큰이 붙지 않는다.

   실행 중인 앱은 켤 때나 6시간마다 이 릴리스를 찾아 업데이트 창을 띄웁니다.

## 주의

- 태그를 올린 뒤에는 버전을 바꾸지 않습니다. 고칠 것이 있으면 다음 버전(`2.4.1`)으로 냅니다.
- 릴리스 자산 이름(`ssalmeok_qt.exe`)은 `src/ssalmeok/update/updater.py`의 `ASSET_NAME`과 `.github/workflows/build.yml`의 `ASSET`이 같아야 합니다. 어긋나면 `scripts/check.py`가 실패합니다. 이름을 바꾸면 그 전 버전 앱은 새 릴리스를 찾지 못합니다.
- 초안(draft)과 사전 공개(prerelease) 릴리스는 앱이 무시합니다. 미리 시험하려면 prerelease로 올립니다.
- 업데이트 동작은 가짜 서버로 확인할 수 있습니다. 환경 변수 `SSALMEOK_UPDATE_API`에 GitHub API와 같은 모양의 JSON 주소를 넣고 켭니다. 소스(`2_run.bat`)로 켤 때는 이것만 있으면 되고, **exe로 켤 때는 `SSALMEOK_UPDATE_TEST=1`도 함께 넣어야** 따릅니다. 이 값이 없으면 exe는 환경 변수를 무시하고 GitHub 주소를 씁니다(남아 있던 환경 변수 하나로 사용자의 exe가 다른 주소를 보지 않게). 설계는 [ADR 0001](adr/0001-자동-업데이트.md)에 있습니다.
