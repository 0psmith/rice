@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem 쌀먹 Qt 버전 exe 만들기.  사용법:  1_build.bat        (exe 하나, 기본. 결과: dist\쌀먹_qt.exe)
rem                                   1_build.bat dir    (폴더 방식: 시작이 빠르고 파일이 여러 개)
rem CI(GitHub Actions, 환경 변수 CI 가 있음)에서는 pause 로 멈추지 않음
set PAUSE=pause
if defined CI set PAUSE=rem
set MISSING=
for %%F in (src\data.py src\game.py src\store.py src\version.py src\updater.py src\qt\qt_main.py resources releases) do (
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
set OPTS=--noconfirm --clean --noconsole --name 쌀먹_qt --paths "%CD%\src" --paths "%CD%\src\qt"
rem src 폴더의 핵심 모듈은 못 찾는 경우가 있어 직접 지정하고, 파일째로도 한 벌 더 묶어 둠
set OPTS=%OPTS% --hidden-import data --hidden-import game --hidden-import store --hidden-import version --hidden-import updater
set OPTS=%OPTS% --add-data "src\data.py;." --add-data "src\game.py;." --add-data "src\store.py;." --add-data "src\version.py;." --add-data "src\updater.py;."
if /i "%1"=="dir" (
  set OPTS=%OPTS% --onedir
  echo 폴더 방식으로 만듭니다.
) else (
  set OPTS=%OPTS% --onefile
)
rem 쓰지 않는 큰 모듈은 빼서 용량을 줄임
set OPTS=%OPTS% --exclude-module tkinter --exclude-module PySide6.QtWebEngineCore --exclude-module PySide6.QtWebEngineWidgets --exclude-module PySide6.QtQml --exclude-module PySide6.QtQuick --exclude-module PySide6.Qt3DCore --exclude-module PySide6.QtMultimedia --exclude-module PySide6.QtPdf --exclude-module PySide6.QtDesigner --exclude-module PySide6.QtSql
rem 그림·글꼴·아이콘(resources)과 공지·패치노트(release)는 폴더째로 묶음. exe 안에서도 같은 모양 (data.resource_path / release_path)
set OPTS=%OPTS% --add-data "resources;resources" --add-data "releases;releases"
if exist resources\icon.ico (
  set OPTS=%OPTS% --icon resources\icon.ico
) else (
  echo resources\icon.ico 가 없어서 아이콘 없이 만듭니다.
)
echo exe 만드는 중... 몇 분 걸릴 수 있어요.
"%PY%" -m PyInstaller %OPTS% src\qt\qt_main.py
if errorlevel 1 (
  echo.
  echo 만들기에 실패했어요. 위의 마지막 오류 줄을 알려 주세요.
  %PAUSE%
  exit /b 1
)
echo.
if /i "%1"=="dir" (
  echo 완료! dist\쌀먹_qt 폴더 안의 쌀먹_qt.exe 를 실행하세요.
) else (
  echo 완료! dist 폴더의 쌀먹_qt.exe 를 실행하세요.
)
echo 오류가 나면 %%APPDATA%%\쌀먹\qt_log.txt 와 crash.log 를 확인하세요.
%PAUSE%
