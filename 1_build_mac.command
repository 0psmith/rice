#!/bin/bash
# 쌀먹 Mac 앱(.app) 만들기. 결과: dist/쌀먹.app 과 그것을 묶은 dist/ssalmeok_mac.zip (릴리스 자산)
# Finder 에서 두 번 클릭하거나 터미널에서 ./1_build_mac.command (CI 는 bash 1_build_mac.command)
# - PyInstaller 폴더 방식(onedir) + --windowed 로 .app 을 만듦. Apple Silicon(arm64)만. 번들 id com.ssalmeok.app
# - 아이콘은 resources/icon.ico 를 PyInstaller 가 .icns 로 바꿔 씀 (Pillow, build 그룹에 macOS 에서만 설치됨)
# - 서명 (docs/adr/0003-macOS.md, docs/mac.md):
#     MAC_SIGN_IDENTITY  가 있으면 키체인에 이미 있는 그 인증서(이름 또는 SHA-1)로 서명
#     MAC_CERT_P12(base64) + MAC_CERT_PASSWORD 가 있으면 임시 키체인에 넣고 그 인증서로 서명 (GitHub secret)
#     둘 다 없으면 ad-hoc 서명 (codesign -s -). 빌드마다 서명이 달라져 업데이트 뒤 입력 모니터링 권한을 다시 줘야 할 수 있음
#   hardened runtime(--options runtime)은 쓰지 않음: 공증(notarization)을 하지 않으면 얻는 것이 없고,
#   PyInstaller 앱은 entitlements 없이는 hardened runtime 에서 파이썬 라이브러리를 불러오지 못할 수 있음
# CI(환경 변수 CI 가 있음)에서는 끝에 엔터를 기다리지 않음
cd "$(dirname "$0")" || exit 1

NAME="쌀먹"          # 사용자에게 보이는 앱 이름 (.app 폴더, Finder·Dock 이름)
BIN="ssalmeok"       # .app 안의 실행 파일 이름. 한글 이름은 codesign 이 서명 확인에서 깨짐(sealed resource) 이라 영어로 둠
BUNDLE_ID="com.ssalmeok.app"
ZIP="dist/ssalmeok_mac.zip"

finish() {
  local code=$1
  if [ -z "$CI" ]; then
    read -r -p "엔터를 누르면 닫아요..." _
  fi
  exit "$code"
}

fail() {
  echo
  echo "$1"
  finish 1
}

if [ "$(uname)" != "Darwin" ]; then
  fail "Mac 에서만 만들 수 있어요."
fi
if [ "$(uname -m)" != "arm64" ]; then
  fail "Apple Silicon(arm64) Mac 에서만 만들어요. 지금: $(uname -m)"
fi
for f in src/ssalmeok/__main__.py src/ssalmeok/app.py src/ssalmeok/update/version.py resources releases; do
  if [ ! -e "$f" ]; then
    fail "필요한 파일이 없어요: $f  (프로젝트 폴더에서 실행했는지 확인해 주세요. 현재 폴더: $PWD)"
  fi
done

export PATH="$HOME/.local/bin:$HOME/.cargo/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
command -v uv >/dev/null 2>&1 || fail "uv 가 없어요. https://docs.astral.sh/uv/ 에서 설치한 뒤 다시 실행해 주세요."
uv sync --frozen || fail "가상환경을 맞추지 못했어요. 위의 오류 메시지를 확인해 주세요."
PY=".venv/bin/python"

# ---------- 빌드 ----------
OPTS=(--noconfirm --clean --windowed --onedir --name "$BIN" --paths "$PWD/src"
      --osx-bundle-identifier "$BUNDLE_ID" --target-architecture arm64)
# 디버그 모드 모듈(디버그 창, 펫 관리 도구)은 소스 실행 전용이라 뺌. Windows 전용 모듈과 쓰지 않는 큰 모듈도 뺌
OPTS+=(--exclude-module ssalmeok.ui.debug --exclude-module ssalmeok.devtools)
for m in tkinter PySide6.QtWebEngineCore PySide6.QtWebEngineWidgets PySide6.QtQml PySide6.QtQuick PySide6.Qt3DCore \
         PySide6.QtMultimedia PySide6.QtPdf PySide6.QtDesigner PySide6.QtSql; do
  OPTS+=(--exclude-module "$m")
done
# macOS 부분은 함수 안에서 import 하므로 PyInstaller 가 놓치지 않게 알려 줌
for m in ssalmeok.platform.mac.keys ssalmeok.platform.mac.single ssalmeok.platform.mac.launch_agent \
         ssalmeok.platform.mac.windows ssalmeok.ui.windows.permission Quartz objc PySide6.QtNetwork; do
  OPTS+=(--hidden-import "$m")
done
# 그림·글꼴·아이콘(resources)과 공지·패치노트(releases)는 폴더째로 묶음 (ssalmeok.paths 의 resource_path / release_path)
OPTS+=(--add-data "resources:resources" --add-data "releases:releases")
if [ -f resources/icon.ico ]; then
  OPTS+=(--icon resources/icon.ico)
else
  echo "resources/icon.ico 가 없어서 아이콘 없이 만듭니다."
fi

echo ".app 만드는 중... 몇 분 걸릴 수 있어요."
rm -rf "dist/$NAME.app" "dist/$BIN.app" "dist/$BIN" "$ZIP"
"$PY" -m PyInstaller "${OPTS[@]}" src/ssalmeok/__main__.py || fail "만들기에 실패했어요. 위의 마지막 오류 줄을 알려 주세요."
APP="dist/$BIN.app"
[ -d "$APP" ] || fail "$APP 이 만들어지지 않았어요."
# onedir 의 중간 폴더(dist/쌀먹)는 .app 안에 그대로 들어 있으므로 지움
rm -rf "dist/$BIN"
# 앱 정보(Finder 의 '정보 가져오기'에 보이는 버전, 이름). 서명 전에 고쳐야 서명이 깨지지 않음
VER="$("$PY" -c 'from ssalmeok.update.version import VERSION; print(VERSION)')" || fail "버전을 읽지 못했어요: src/ssalmeok/update/version.py"
PLIST="$APP/Contents/Info.plist"
plist_set() {      # 키가 있으면 바꾸고 없으면 더함
  /usr/libexec/PlistBuddy -c "Set :$1 $2" "$PLIST" 2>/dev/null || /usr/libexec/PlistBuddy -c "Add :$1 string $2" "$PLIST"
}
plist_set CFBundleShortVersionString "$VER" || fail "Info.plist 에 버전을 적지 못했어요."
plist_set CFBundleVersion "$VER" || fail "Info.plist 에 버전을 적지 못했어요."
plist_set CFBundleDisplayName "$NAME" || fail "Info.plist 에 이름을 적지 못했어요."
plist_set CFBundleName "$NAME" || fail "Info.plist 에 이름을 적지 못했어요."
# 다른 앱을 쓰는 동안(쌀먹이 뒤에 있을 때)에도 타이머가 느려지지 않게 App Nap 을 끔
/usr/libexec/PlistBuddy -c "Delete :NSAppSleepDisabled" "$PLIST" 2>/dev/null
/usr/libexec/PlistBuddy -c "Add :NSAppSleepDisabled bool true" "$PLIST" || fail "Info.plist 를 고치지 못했어요."
echo "버전 v$VER"

# ---------- 서명 ----------
KEYCHAIN=""
OLD_KEYCHAINS=""
cleanup_keychain() {
  if [ -n "$KEYCHAIN" ]; then
    if [ -n "$OLD_KEYCHAINS" ]; then
      eval "security list-keychains -d user -s $OLD_KEYCHAINS"
    fi
    security delete-keychain "$KEYCHAIN" >/dev/null 2>&1 || true
    rm -f "$KEYCHAIN_DIR/cert.p12"
    rm -rf "$KEYCHAIN_DIR"
    KEYCHAIN=""
  fi
}
trap cleanup_keychain EXIT

IDENTITY="-"
if [ -n "$MAC_SIGN_IDENTITY" ]; then
  IDENTITY="$MAC_SIGN_IDENTITY"
  echo "키체인의 인증서로 서명합니다: $IDENTITY"
elif [ -n "$MAC_CERT_P12" ]; then
  echo "주어진 인증서(MAC_CERT_P12)를 임시 키체인에 넣고 서명합니다."
  KEYCHAIN_DIR="$(mktemp -d)"
  KEYCHAIN="$KEYCHAIN_DIR/ssalmeok-sign.keychain-db"
  KC_PASS="$(uuidgen)"
  OLD_KEYCHAINS="$(security list-keychains -d user | tr -d '\n')"
  printf '%s' "$MAC_CERT_P12" | base64 --decode > "$KEYCHAIN_DIR/cert.p12" || fail "MAC_CERT_P12 를 base64 로 풀지 못했어요."
  security create-keychain -p "$KC_PASS" "$KEYCHAIN" || fail "임시 키체인을 만들지 못했어요."
  security set-keychain-settings -lut 21600 "$KEYCHAIN"
  security unlock-keychain -p "$KC_PASS" "$KEYCHAIN"
  security import "$KEYCHAIN_DIR/cert.p12" -k "$KEYCHAIN" -P "$MAC_CERT_PASSWORD" -T /usr/bin/codesign \
    || fail "인증서를 키체인에 넣지 못했어요. MAC_CERT_PASSWORD 가 맞는지 확인해 주세요."
  security set-key-partition-list -S apple-tool:,apple:,codesign: -s -k "$KC_PASS" "$KEYCHAIN" >/dev/null \
    || fail "키체인 접근 설정을 하지 못했어요."
  eval "security list-keychains -d user -s \"$KEYCHAIN\" $OLD_KEYCHAINS"
  # 셀프 서명 인증서는 '신뢰됨'이 아니라서 -v(유효한 것만) 없이 찾고, 이름 대신 SHA-1 로 고름
  IDENTITY="$(security find-identity -p codesigning "$KEYCHAIN" | awk '/^ *[0-9]+\)/ {print $2; exit}')"
  [ -n "$IDENTITY" ] || fail "인증서에서 코드 서명용 항목을 찾지 못했어요. 키체인 접근에서 '코드 서명' 용도로 만들었는지 확인해 주세요."
  echo "인증서 SHA-1: $IDENTITY"
else
  echo "인증서가 없어서 ad-hoc 서명을 합니다 (업데이트 뒤 입력 모니터링 권한을 다시 줘야 할 수 있어요)."
fi

SIGN=(codesign --force --timestamp=none -s "$IDENTITY")
if [ -n "$KEYCHAIN" ]; then
  SIGN+=(--keychain "$KEYCHAIN")
fi
# 안쪽부터 하나씩 서명 (codesign --deep 은 Apple 이 권하지 않고, macOS 러너에서 Bus error 로 죽은 적이 있음)
# 1) .framework 밖의 실행 파일·라이브러리(Mach-O)  2) .framework 묶음 (깊은 것부터)  3) 마지막에 .app
sign_one() { "${SIGN[@]}" "$1" >/dev/null 2>&1 || { echo "서명 실패: $1"; "${SIGN[@]}" "$1"; return 1; }; }
NSIGNED=0
while IFS= read -r f; do
  case "$f" in *.framework/*) continue ;; esac
  if file -b "$f" | grep -q "Mach-O"; then
    sign_one "$f" || fail "서명하지 못했어요: $f"
    NSIGNED=$((NSIGNED + 1))
  fi
done < <(find "$APP/Contents" -type f ! -path "$APP/Contents/MacOS/$BIN" | awk '{ print gsub("/", "/") "\t" $0 }' | sort -rn | cut -f2-)
while IFS= read -r d; do
  sign_one "$d" || fail "서명하지 못했어요: $d"
  NSIGNED=$((NSIGNED + 1))
done < <(find "$APP/Contents" -type d -name "*.framework" | awk '{ print gsub("/", "/") "\t" $0 }' | sort -rn | cut -f2-)
echo "안쪽 $NSIGNED 개 서명"
"${SIGN[@]}" "$APP" || fail "서명하지 못했어요."
VERIFY_LOG="$(mktemp)"
if ! codesign --verify --deep --strict --verbose=2 "$APP" 2>"$VERIFY_LOG"; then
  # 무엇이 문제인지 보이게: 검증 출력 중 문제 줄, 그리고 이름에 영어가 아닌 글자가 있는 파일
  grep -v -E "^--(prepared|validated):" "$VERIFY_LOG"
  codesign --verify --strict --verbose=4 "$APP" 2>&1 | grep -v -E "^--(prepared|validated):" | head -40
  echo "영어가 아닌 이름:"; find "$APP" | LC_ALL=C grep -n "[^ -~]" | head -20
  fail "서명 확인에 실패했어요."
fi
rm -f "$VERIFY_LOG"
codesign -dv "$APP" 2>&1 | grep -E "^(Identifier|Signature|Authority|TeamIdentifier)" || true
cleanup_keychain

# 서명이 끝난 뒤 .app 폴더 이름만 한글로 바꿈 (폴더 이름은 서명에 들어가지 않음)
FINAL="dist/$NAME.app"
if [ "$APP" != "$FINAL" ]; then
  rm -rf "$FINAL"
  mv "$APP" "$FINAL" || fail "$FINAL 로 이름을 바꾸지 못했어요."
  APP="$FINAL"
  codesign --verify --deep --strict "$APP" || fail "이름을 바꾼 뒤 서명 확인에 실패했어요."
fi

# ---------- zip (릴리스 자산) ----------
# ditto 는 .app 안의 링크·실행 권한·서명을 그대로 묶음 (zip 명령은 링크를 풀어 버려 서명이 깨질 수 있음)
ditto -c -k --keepParent "$APP" "$ZIP" || fail "zip 으로 묶지 못했어요."

echo
echo "완료! $APP 를 두 번 눌러 실행하거나 '응용 프로그램' 폴더로 옮기세요. 릴리스용 묶음: $ZIP"
echo "오류가 나면 ~/Library/Application Support/쌀먹/qt_log.txt 와 crash.log 를 확인하세요."
finish 0
