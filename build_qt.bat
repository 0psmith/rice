@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem 쌀먹 Qt 버전 exe 만들기.  사용법:  build_qt.bat        (exe 하나, 기본)
rem                                   build_qt.bat dir    (폴더 방식: 시작이 빠르고 파일이 여러 개)
set MISSING=
for %%F in (data.py game.py store.py qt\qt_main.py) do (
  if not exist "%%F" (
    echo 필요한 파일이 없어요: %%F
    set MISSING=1
  )
)
if defined MISSING (
  echo 프로젝트 폴더에서 이 파일을 실행했는지, 위 파일들이 이 폴더에 있는지 확인해 주세요. 현재 폴더: %CD%
  pause
  exit /b 1
)
set PY=.venv-qt\Scripts\python.exe
if not exist "%PY%" (
  echo .venv-qt 폴더가 없어요. 프로젝트 폴더에서 이 파일을 실행했는지, Qt 가상환경을 만들었는지 확인해 주세요.
  pause
  exit /b 1
)
"%PY%" -m PyInstaller --version >nul 2>&1
if errorlevel 1 (
  echo PyInstaller 설치 중...
  "%PY%" -m pip install pyinstaller
  "%PY%" -m PyInstaller --version >nul 2>&1
  if errorlevel 1 (
    echo PyInstaller 를 설치하지 못했어요. 위의 오류 메시지를 확인해 주세요.
    pause
    exit /b 1
  )
)
set OPTS=--noconfirm --clean --noconsole --name 쌀먹_qt --paths "%CD%" --paths "%CD%\qt"
rem 프로젝트 폴더의 data / game / store 는 못 찾는 경우가 있어 직접 지정하고, 파일째로도 한 벌 더 묶어 둠
set OPTS=%OPTS% --hidden-import data --hidden-import game --hidden-import store
set OPTS=%OPTS% --add-data "data.py;." --add-data "game.py;." --add-data "store.py;."
if /i "%1"=="dir" (
  set OPTS=%OPTS% --onedir
  echo 폴더 방식으로 만듭니다.
) else (
  set OPTS=%OPTS% --onefile
)
rem 쓰지 않는 큰 모듈은 빼서 용량을 줄임
set OPTS=%OPTS% --exclude-module tkinter --exclude-module PySide6.QtWebEngineCore --exclude-module PySide6.QtWebEngineWidgets --exclude-module PySide6.QtQml --exclude-module PySide6.QtQuick --exclude-module PySide6.Qt3DCore --exclude-module PySide6.QtMultimedia --exclude-module PySide6.QtPdf --exclude-module PySide6.QtDesigner --exclude-module PySide6.QtSql
if exist icon.ico (
  set OPTS=%OPTS% --icon icon.ico --add-data "icon.ico;."
) else (
  echo icon.ico 가 없어서 아이콘 없이 만듭니다.
)
if exist images (
  set OPTS=%OPTS% --add-data "images;images"
) else (
  echo images 폴더가 없어서 그림 없이 만듭니다.
)
if exist fonts (
  set OPTS=%OPTS% --add-data "fonts;fonts"
) else (
  echo fonts 폴더가 없어서 글꼴 상품은 쓸 수 없게 만듭니다.
)
if exist animals (
  set OPTS=%OPTS% --add-data "animals;animals"
) else (
  echo animals 폴더가 없어서 동물 그림 없이 만듭니다.
)
if exist effects (
  set OPTS=%OPTS% --add-data "effects;effects"
) else (
  echo effects 폴더가 없어서 효과 그림 없이 만듭니다.
)
if exist skins (
  set OPTS=%OPTS% --add-data "skins;skins"
) else (
  echo skins 폴더가 없어서 배경 그림 없이 만듭니다.
)
if exist 공지.txt (
  set OPTS=%OPTS% --add-data "공지.txt;."
) else (
  echo 공지.txt 가 없어서 공지 없이 만듭니다.
)
echo exe 만드는 중... 몇 분 걸릴 수 있어요.
"%PY%" -m PyInstaller %OPTS% qt\qt_main.py
if errorlevel 1 (
  echo.
  echo 만들기에 실패했어요. 위의 마지막 오류 줄을 알려 주세요.
  pause
  exit /b 1
)
echo.
if /i "%1"=="dir" (
  echo 완료! dist\쌀먹_qt 폴더 안의 쌀먹_qt.exe 를 실행하세요.
) else (
  echo 완료! dist 폴더의 쌀먹_qt.exe 를 실행하세요.
)
echo 오류가 나면 %%APPDATA%%\쌀먹\qt_log.txt 와 crash.log 를 확인하세요.
pause
