# ADR 0003: macOS 지원

- 상태: 채택 (2026-12-04)
- 관련: [ADR 0001 자동 업데이트](0001-자동-업데이트.md), [ADR 0002 인스톨러](0002-인스톨러.md), 계획 [2026-12-04-macOS-지원](../plans/2026-12-04-macOS-지원.md), 사용자 안내 [mac.md](../mac.md)

## 맥락

쌀먹은 Windows 전용이었다. Mac 사용자 한 명이 쓸 수 있게 한다. Windows판의 동작·빌드·설치판·릴리스 자산·업데이트 경로는 바뀌면 안 된다. Apple 유료 개발자 계정은 쓰지 않는다. 개발 PC는 Windows라서 Mac 동작은 GitHub의 macOS 러너와 사용자의 실제 Mac에서만 확인할 수 있다.

## 결정

1. **운영체제는 `sys.platform == "darwin"`으로 고른다.** Windows 코드는 그대로 두고, Mac 구현은 `platform/mac/` 아래에 둔다. 공용 입구가 운영체제를 고른다.
   - `platform/keys.make_poller`: Windows `KeyPoller` / Mac `MacKeyPoller`
   - `app.single_module`: Windows `platform/single_instance` / Mac `platform/mac/single`
   - `platform/autostart.state`, `set_enabled`: Mac이면 `platform/mac/launch_agent`로 넘긴다.
   - `ui/main/walkers.py`: Win32 직접 호출은 `os.name != "nt"`면 아무것도 하지 않는다.
2. **pyobjc는 macOS에서만 설치하고, 함수 안에서만 import한다.** `pyproject.toml`의 `pyobjc-framework-Quartz; sys_platform == 'darwin'`(Cocoa는 그 의존성). `uv.lock`은 두 운영체제를 함께 맞춘다. Windows `.venv`에는 아무것도 더해지지 않는다. `scripts/check.py`가 어느 파일이든 `Quartz`, `AppKit`, `Foundation`, `CoreFoundation`, `objc`, `PyObjCTools`를 모듈 맨 위에서 import하면 실패시킨다. 그래서 Windows에서도 모든 모듈을 import할 수 있고(import 확인 그대로), Windows 빌드(`1_build.bat`)는 `ssalmeok.platform.mac`과 `ssalmeok.ui.windows.permission`을 `--exclude-module`로 빼서 묶음 내용이 전과 같다.
3. **키 세기: Quartz 이벤트 탭, 듣기만.** `CGEventTapCreate(kCGSessionEventTap, kCGHeadInsertEventTap, kCGEventTapOptionListenOnly, ...)`
   - 받는 이벤트는 키 누름과 마우스 버튼 누름뿐이다(`events.event_mask`).
   - 키 코드는 읽지 않는다. 키 이벤트에서 읽는 값은 반복 여부 `kCGKeyboardEventAutorepeat` 하나다. 반복은 세지 않는다(Windows의 "새로 눌린 키만"과 같은 규칙).
   - 마우스 버튼 누름은 Windows처럼 `on_click`(보석 확률)으로 넘긴다.
   - 탭은 따로 만든 스레드의 CFRunLoop에서 돈다. 콜백은 잠금이 있는 카운터에 횟수만 더한다.
   - 화면 스레드의 `timer`(20ms)가 모인 횟수를 가져가 `on_press(n)` / `on_click()`을 부른다. 이벤트마다 스레드를 넘는 시그널을 보내지 않고 모아서 넘긴다. 게임 상태는 화면 스레드에서만 바뀐다(Windows와 같음).
   - 시스템이 탭을 끄면(`TapDisabledByTimeout/UserInput`) 콜백에서 다시 켠다.
   - 판단 규칙(`platform/mac/events.py`)은 Qt·pyobjc 없이 테스트한다.
4. **입력 모니터링 권한.**
   - 켤 때 `CGPreflightListenEventAccess()`가 거짓이면 `CGRequestListenEventAccess()`로 시스템에 요청한다. 이렇게 하면 목록에 앱이 올라가고, 처음 한 번은 macOS 안내가 뜬다.
   - 이어서 쉬운 말 안내 창(`ui/windows/permission.py`)을 띄운다. [시스템 설정 열기]는 `x-apple.systempreferences:com.apple.preference.security?Privacy_ListenEvent`를 연다. 허용한 뒤 다시 켜라고 알린다.
   - 권한이 없는 동안 `MacKeyPoller`는 3초마다 권한을 다시 확인하고, 생기면 그때 탭을 만든다.
5. **한 번만 실행:** 저장 폴더의 `ssalmeok.lock`을 `QLockFile`로 잡는다.
   - `setStaleLockTime(0)`: 기본값(30초)이면 오래 켜 둔 앱의 잠금을 다음 실행이 "오래됨"으로 보고 빼앗는다. 0이면 시간 기준은 끄고, 잡은 pid가 죽었을 때만 넘겨받는다.
   - 이미 켜진 창 부르기는 `QLocalServer("ssalmeok-activate")`로 한다. Mac에서 Finder로 같은 앱을 다시 열면 macOS가 원래 켜진 앱을 앞으로 가져오므로, 이 서버는 주로 소스 실행과 `open -n`용이다.
6. **저장 폴더:** `~/Library/Application Support/쌀먹` (`storage/save.default_save_dir`). Windows는 지금 그대로 `%APPDATA%\쌀먹`이다.
7. **자동 실행:** `~/Library/LaunchAgents/com.ssalmeok.app.plist`
   - 내용은 `ProgramArguments = [/usr/bin/open, -a, <앱 경로>]`, `RunAtLoad`, `LimitLoadToSessionType = Aqua`다.
   - 로그인할 때 launchd가 읽으므로 `launchctl`을 부르지 않는다.
   - 설정 창 스위치("로그인 시 자동 실행")는 Windows처럼 파일을 그대로 읽는다. 다른 위치의 쌀먹을 가리키면 OTHER로 본다. 끄면 이 앱을 가리키는 파일만 지운다.
   - 경로 비교는 NFC로 맞춘다. macOS가 한글 이름을 자모로 나눠(NFD) 돌려줄 수 있기 때문이다.
8. **Dock 위 동물:** Qt의 `availableGeometry`는 Mac에서 메뉴 막대와 Dock을 뺀 영역이다. 그래서 기존 `walker_geo(work)`가 그대로 Dock 바로 위가 된다. Dock이 옆에 있으면 화면 아래를 걷는다.
   - 클릭 통과·맨 위·포커스 안 받음은 이미 쓰던 Qt 창 속성(`WindowTransparentForInput`, `WindowStaysOnTopHint`, `WindowDoesNotAcceptFocus`)으로 된다.
   - Mac만 다음 두 가지를 더한다.
     - `WA_MacAlwaysShowToolWindow`: Mac의 도구 창은 다른 앱을 쓰는 동안 숨는데, 그러지 않게 한다.
     - 모든 데스크톱(Spaces)에 보이게 한다(`NSWindowCollectionBehavior`, `platform/mac/windows.py`). Qt가 진짜 Mac 화면(`cocoa`)일 때만 하고, 오프스크린 테스트에서는 하지 않는다.
   - 전체 화면 앱 위에서 숨기기는 Mac에서 하지 않는다. 전체 화면 앱은 자기 데스크톱을 쓰고, `FullScreenAuxiliary`를 주지 않은 창은 그곳에 나오지 않는다.
9. **빌드(`1_build_mac.command`):** PyInstaller `--windowed --onedir`로 `dist/쌀먹.app`을 만든다.
   - 번들 id는 `com.ssalmeok.app`이고, arm64만 만든다(`--target-architecture arm64`).
   - 아이콘은 `resources/icon.ico`를 PyInstaller가 Pillow로 `.icns`로 바꾼다. Pillow는 `build` 그룹에 macOS에서만 넣는다.
   - 디버그 모듈은 뺀다.
   - `Info.plist`에 버전(`CFBundleShortVersionString`/`CFBundleVersion` = `VERSION`)을 적고, App Nap을 끈다(`NSAppSleepDisabled`). 앱이 뒤에 있는 동안에도 타이머가 느려지지 않게 하려는 것이다.
10. **서명:** 우선순위대로 하나를 고른다.
    - `MAC_SIGN_IDENTITY`: 키체인에 있는 인증서
    - `MAC_CERT_P12`(base64) + `MAC_CERT_PASSWORD`: 임시 키체인에 넣고, `find-identity -p codesigning`의 SHA-1로 서명한다. 셀프 서명 인증서는 신뢰되지 않아 `-v` 목록에 없으므로 `-v`를 쓰지 않는다.
    - 둘 다 없으면 ad-hoc(`-s -`)

    서명 뒤 `codesign --verify --deep --strict`로 확인하고, `ditto -c -k --keepParent`로 `dist/ssalmeok_mac.zip`을 만든다.
    - **hardened runtime(`--options runtime`)은 쓰지 않는다.** hardened runtime은 공증(notarization)의 조건이다. 공증은 유료 계정이 있어야 하므로 얻는 것이 없다. 그리고 PyInstaller 앱은 entitlements(`disable-library-validation` 등) 없이는 파이썬 라이브러리를 불러오지 못할 수 있다.
    - `--timestamp=none`: 셀프 서명·ad-hoc에는 Apple 타임스탬프 서버가 필요 없다.
11. **CI:** `build-mac` job(`macos-latest`)이 다음 순서로 돈다. 권한은 기본값인 읽기 전용이다.
    1. `uv sync --frozen`
    2. `check.py`(태그면 태그 인자)
    3. `bash 1_build_mac.command`
    4. 빌드한 앱을 오프스크린·임시 HOME으로 15초 켜 보기. 꺼지거나 로그에 파이썬 오류가 있으면 실패한다.
    5. `shasum -a 256`(Windows와 같은 `"<hash>  <이름>"`, 끝 줄바꿈 없음)
    6. 아티팩트 올리기

    - 인증서 secret은 `pull_request` 빌드에는 넘기지 않는다. PR 코드가 인증서를 읽지 못하게 하려는 것이다.
    - `release` job은 `needs: [build, build-mac]`이고 자산 6개를 붙인다. 쓰기 권한은 여전히 이 job에만 있다.
    - 자산 이름 `ssalmeok_mac.zip`은 `updater.MAC_ASSET_NAME`과 `build.yml`의 `env.MAC_ASSET` 두 곳에 있고, `check.py`가 같은지 본다.
12. **Mac 자동 업데이트:** `edition()`은 `sys.frozen`이면서 darwin이면 `MAC`이다. `can_self_update()`는 그대로 frozen이면 참이다.
    1. `pick_update`가 `ssalmeok_mac.zip`과 `.sha256`이 붙은 가장 새 릴리스를 고른다.
    2. 임시 폴더의 `ssalmeok_update/ssalmeok_mac.zip`으로 받고 sha256을 확인한다.
    3. `install_mac`이 다음을 한다.
       - `.app` 옆 `.ssalmeok_update/`에 `ditto -x -k`로 푼다. 같은 디스크여야 이름 바꾸기로 옮길 수 있다.
       - 풀린 `.app` 하나를 찾는다.
       - 지금 `.app`을 `<이름>.app.old`로 바꾸고, 새 `.app`을 원래 이름으로 옮긴다. 실패하면 되돌린다.
       - 임시 폴더와 zip을 지운다.
       - `/AppTranslocation/` 경로(다운로드 폴더에서 격리된 채 켠 앱)는 바꿀 수 없으므로, 응용 프로그램 폴더로 옮기라고 안내한다.
    4. `carry.json`을 쓰고 저장한 뒤, `open -n <앱> --args --after-update <pid>`로 다시 켠다. `-n`이 없으면 아직 끝나지 않은 지금 앱이 앞으로 나오기만 한다.
    5. 새 앱은 `wait_posix`로 `os.kill(pid, 0)`을 0.1초마다 최대 20초 확인하며 기다린다. 그다음 `cleanup_old`로 `.app.old`와 남은 임시 폴더를 지운다.

    앱이 urllib로 직접 받은 파일에는 격리 표시(quarantine)가 붙지 않으므로, Gatekeeper 경고는 처음 설치 때만 뜬다.

## 기각한 대안

- **Windows 모듈 안에 Mac 코드를 섞기:** 파일마다 분기가 늘고 Windows 코드를 건드리게 된다. 공용 입구 몇 곳에서만 고르고 구현은 `platform/mac/`에 모았다.
- **`pynput` 등 키 입력 라이브러리:** 키 코드를 읽어 콜백에 넘기는 구조라, "키 코드를 읽지도 않는다"는 원칙을 코드로 보장하기 어렵다. 의존성도 커진다. 이벤트 탭을 직접 쓰면 받는 종류(mask)와 읽는 필드를 우리가 정한다.
- **NSEvent 전역 모니터(`addGlobalMonitorForEventsMatchingMask`):** 손쉬운 사용(Accessibility) 권한이 필요하다. 입력 모니터링보다 넓은 권한이다.
- **이벤트마다 Qt 시그널(QueuedConnection):** 빠르게 칠 때 이벤트마다 스레드를 넘는다. Windows 폴러처럼 모아서 넘기는 편이 단순하고 화면 갱신 묶음(33ms)과도 맞다.
- **Python `socket`(AF_UNIX)로 창 부르기:** 스레드가 따로 필요하다. `QLocalServer`는 Qt 이벤트 루프에 그대로 붙고 Windows에서도 테스트할 수 있다.
- **`SMAppService`(macOS 13+) 자동 실행:** 앱 번들 안에 plist를 넣고 서명이 맞아야 한다. ad-hoc 서명에서는 동작이 불확실하다. LaunchAgent plist 한 장은 서명과 상관없이 동작하고 파일만 보면 상태를 알 수 있다.
- **zipfile로 풀기:** 심볼릭 링크와 실행 권한을 잃어 `.app` 서명이 깨질 수 있다. 묶기와 풀기 모두 `ditto`를 쓴다.
- **DMG 배포:** 만들기·서명 단계가 늘고 업데이트에서 마운트가 필요하다. zip 하나로 처음 설치와 자동 업데이트를 같이 한다.
- **universal2(Intel+Apple Silicon):** 사용자 Mac이 Apple Silicon이고 Intel 러너 빌드는 따로 필요하다. arm64만 낸다.
- **hardened runtime + entitlements:** 위 10항. 공증 없이 얻는 것이 없고 실패 가능성만 늘어난다.

## 결과

- 릴리스 자산이 6개가 된다(포터블, 설치 파일, Mac zip과 각각의 sha256). Windows 앱이 찾는 이름은 그대로다.
- Mac판은 서명이 없거나(ad-hoc) 셀프 서명이라서 처음 한 번은 우클릭 → 열기가 필요하다([mac.md](../mac.md)).
- ad-hoc 서명이면 업데이트할 때마다 서명이 달라진다. 그래서 입력 모니터링 권한을 다시 줘야 할 수 있다(추정, 실제 Mac 확인 필요). 셀프 서명 인증서를 secret에 넣으면 유지될 것으로 본다.
- Mac에서 Shift·Command 같은 보조 키만 누른 것은 세지 않는다(`flagsChanged` 이벤트는 받지 않음). Windows는 좌우 보조 키도 센다.
- 화면 글자의 "작업표시줄"(동물, 뽑기 칸 이름)은 Mac에서도 그대로다. 자동 실행 스위치 이름만 "로그인 시 자동 실행"으로 바꾼다.
- **Windows에서 확인한 것:** 모든 단위 테스트를 통과했다(Mac 순수 로직 포함). 다음 동작도 확인했다.
  - `QLockFile`/`QLocalServer` 한 번만 실행
  - plist 쓰기·읽기
  - `.app` 바꾸기·되돌리기(가짜 `ditto`)
  - Mac 업데이트 흐름(가짜 받기·설치)
  - `sys.platform`을 darwin으로 바꾼 채 앱 켜기: Mac 키 세기, 권한 안내 창, 잠금 파일, "로그인 시 자동 실행" 글자
  - Windows exe 빌드 결과에 Mac 모듈이 없는지, exe가 켜지는지
- **Mac에서만 확인할 수 있는 것:** 실제 이벤트 탭과 권한 동작, `ditto`/`open`/`codesign`, Dock 위 위치, Spaces, LaunchAgent 로그인 실행, PyInstaller `.app`. CI(`build-mac`)가 빌드·서명 확인·오프스크린 실행을 보고, 나머지는 사용자가 실제 Mac에서 본다.
