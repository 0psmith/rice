@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem 쌀먹 Qt 버전 exe 만들기.  사용법:  1_build.bat        (포터블 exe 하나, 기본. 결과: dist\쌀먹_qt.exe)
rem                                   1_build.bat dir    (폴더 방식: 시작이 빠르고 파일이 여러 개. 결과: dist\쌀먹_qt\)
rem                                   1_build.bat setup  (폴더 방식으로 만든 뒤 설치 파일까지. 결과: dist\ssalmeok_setup.exe)
rem 설치 파일은 Inno Setup 6 으로 만듦 (설정: installer\ssalmeok.iss, 설계: docs\adr\0002-인스톨러.md)
rem CI(GitHub Actions, 환경 변수 CI 가 있음)에서는 pause 로 멈추지 않음
set PAUSE=pause
if defined CI set PAUSE=rem
set MODE=%~1
set ONEDIR=
if /i "%MODE%"=="dir" set ONEDIR=1
if /i "%MODE%"=="setup" set ONEDIR=1
if not "%MODE%"=="" if not defined ONEDIR (
  echo 모르는 방식이에요: %MODE%   쓸 수 있는 것: 없음, dir, setup
  %PAUSE%
  exit /b 1
)
set MISSING=
for %%F in (src\ssalmeok\__main__.py src\ssalmeok\app.py src\ssalmeok\update\version.py resources releases installer\ssalmeok.iss installer\installed.txt) do (
  if not exist "%%F" (
    echo 필요한 파일이 없어요: %%F
    set MISSING=1
  )
)
if defined MISSING (
  echo 프로젝트 폴더에서 이 파일을 실행했는지, 위 파일들이 있는지 확인해 주세요. 현재 폴더: %CD%
  %PAUSE%
  exit /b 1
)
rem 설치 파일을 만들 때는 Inno Setup 컴파일러(ISCC)가 필요함. 오래 걸리는 빌드 전에 먼저 찾음
if /i not "%MODE%"=="setup" goto :venv
call :find_iscc
if not defined ISCC (
  echo Inno Setup 6 의 ISCC.exe 를 찾지 못했어요. 설치한 뒤 다시 실행해 주세요:
  echo   winget install --id JRSoftware.InnoSetup -e --scope user
  %PAUSE%
  exit /b 1
)
echo ISCC: "%ISCC%"
:venv
rem 가상환경은 uv 로 관리함 (pyproject.toml / uv.lock). uv sync 가 .venv 를 만들고 PySide6, PyInstaller 를 맞춰 설치함
where uv >nul 2>&1
if errorlevel 1 (
  echo uv 가 없어요. https://docs.astral.sh/uv/ 에서 설치한 뒤 다시 실행해 주세요.
  %PAUSE%
  exit /b 1
)
uv sync --frozen
if errorlevel 1 (
  echo 가상환경을 맞추지 못했어요. 위의 오류 메시지를 확인해 주세요.
  %PAUSE%
  exit /b 1
)
set PY=.venv\Scripts\python.exe
rem 프로그램은 src\ssalmeok 패키지. 진입점 __main__.py 가 절대 경로(ssalmeok.xxx)로 import 하므로 src 만 찾을 곳에 넣으면
rem PyInstaller 가 패키지 전체를 따라가 묶음
set OPTS=--noconfirm --clean --noconsole --name 쌀먹_qt --paths "%CD%\src"
if defined ONEDIR (
  set OPTS=%OPTS% --onedir
  echo 폴더 방식으로 만듭니다.
) else (
  set OPTS=%OPTS% --onefile
)
rem 쓰지 않는 큰 모듈은 빼서 용량을 줄임
rem 디버그 모드 모듈(디버그 창, 펫 관리 도구)은 소스 실행 전용이라 뺌 (exe 는 --debug 도 무시함)
set OPTS=%OPTS% --exclude-module ssalmeok.ui.debug --exclude-module ssalmeok.devtools
rem macOS 전용 모듈(platform\mac, 권한 안내 창)은 Mac 에서만 함수 안에서 import 하므로 뺌 (QtNetwork 도 따라 들어오지 않게)
set OPTS=%OPTS% --exclude-module ssalmeok.platform.mac --exclude-module ssalmeok.ui.windows.permission
set OPTS=%OPTS% --exclude-module tkinter --exclude-module PySide6.QtWebEngineCore --exclude-module PySide6.QtWebEngineWidgets --exclude-module PySide6.QtQml --exclude-module PySide6.QtQuick --exclude-module PySide6.Qt3DCore --exclude-module PySide6.QtMultimedia --exclude-module PySide6.QtPdf --exclude-module PySide6.QtDesigner --exclude-module PySide6.QtSql
rem 그림·글꼴·아이콘(resources)과 공지·패치노트(release)는 폴더째로 묶음. exe 안에서도 같은 모양 (ssalmeok.paths 의 resource_path / release_path)
set OPTS=%OPTS% --add-data "resources;resources" --add-data "releases;releases"
if exist resources\icon.ico (
  set OPTS=%OPTS% --icon resources\icon.ico
) else (
  echo resources\icon.ico 가 없어서 아이콘 없이 만듭니다.
)
echo exe 만드는 중... 몇 분 걸릴 수 있어요.
"%PY%" -m PyInstaller %OPTS% src\ssalmeok\__main__.py
if errorlevel 1 (
  echo.
  echo 만들기에 실패했어요. 위의 마지막 오류 줄을 알려 주세요.
  %PAUSE%
  exit /b 1
)
echo.
if /i "%MODE%"=="setup" goto :installer
if defined ONEDIR (
  echo 완료! dist\쌀먹_qt 폴더 안의 쌀먹_qt.exe 를 실행하세요.
) else (
  echo 완료! dist 폴더의 쌀먹_qt.exe 를 실행하세요.
)
echo 오류가 나면 %%APPDATA%%\쌀먹\qt_log.txt 와 crash.log 를 확인하세요.
%PAUSE%
exit /b 0

:installer
rem 버전은 src\ssalmeok\update\version.py 의 VERSION 한 곳에서 가져옴 (uv sync 가 ssalmeok 패키지를 .venv 에 설치해 둠)
set VER=
for /f "delims=" %%V in ('.venv\Scripts\python.exe -c "from ssalmeok.update.version import VERSION; print(VERSION)"') do set VER=%%V
if not defined VER (
  echo 버전을 읽지 못했어요: src\ssalmeok\update\version.py
  %PAUSE%
  exit /b 1
)
echo 설치 파일 만드는 중... v%VER%
if exist dist\ssalmeok_setup.exe del /q dist\ssalmeok_setup.exe
"%ISCC%" /Qp "/DAppVersion=%VER%" installer\ssalmeok.iss
if errorlevel 1 (
  echo.
  echo 설치 파일 만들기에 실패했어요. 위의 오류 줄을 알려 주세요.
  %PAUSE%
  exit /b 1
)
echo.
echo 완료! dist\ssalmeok_setup.exe 가 설치 파일이에요. 폴더 방식 결과는 dist\쌀먹_qt 에 있어요.
%PAUSE%
exit /b 0

:find_iscc
rem 찾는 순서: PATH, %%ProgramFiles(x86)%%, %%ProgramFiles%%, %%LOCALAPPDATA%%\Programs (winget --scope user)
set ISCC=
for /f "delims=" %%I in ('where ISCC.exe 2^>nul') do if not defined ISCC set "ISCC=%%I"
if not defined ISCC if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not defined ISCC if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not defined ISCC if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
exit /b 0
