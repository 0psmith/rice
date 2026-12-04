@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem 쌀먹 Qt 버전을 소스 그대로 실행 (exe 를 만들지 않고 확인할 때). 가상환경은 uv 가 맞춤
rem 사용법:  2_run.bat          보통 실행
rem          2_run.bat debug    디버그 모드 (우클릭 메뉴 '디버그', F12: 펫 관리, 시험용 조작). 그 밖의 인자는 그대로 넘김
set ARGS=
:args
if "%~1"=="" goto :run
if /i "%~1"=="debug" (
  set "ARGS=%ARGS% --debug"
) else (
  set "ARGS=%ARGS% %1"
)
shift
goto :args
:run
where uv >nul 2>&1
if errorlevel 1 (
  echo uv 가 없어요. https://docs.astral.sh/uv/ 에서 설치한 뒤 다시 실행해 주세요.
  pause
  exit /b 1
)
uv run --frozen python -m ssalmeok%ARGS%
if errorlevel 1 (
  echo.
  echo 실행 중 오류로 꺼졌어요. 위의 메시지와 %%APPDATA%%\쌀먹\qt_log.txt, crash.log 를 확인하세요.
  pause
)
