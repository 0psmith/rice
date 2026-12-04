#!/bin/bash
# 쌀먹을 소스 그대로 실행 (Mac). Finder 에서 두 번 클릭하면 터미널이 열리며 켜집니다. 가상환경은 uv 가 맞춤
# 소스로 실행하면 늘 디버그 모드입니다 (우클릭 메뉴 '디버그', F12: 펫 관리, 시험용 조작).
# 사용자 화면 그대로 보려면:  ./2_run_mac.command nodebug   그 밖의 인자는 그대로 넘김
# 처음 켤 때 '입력 모니터링' 권한을 묻습니다. 소스로 켜면 권한을 받을 앱은 '터미널'입니다 (docs/mac.md).
cd "$(dirname "$0")" || exit 1

ARGS=()
for a in "$@"; do
  if [ "$a" = "nodebug" ]; then
    ARGS+=("--no-debug")
  else
    ARGS+=("$a")
  fi
done

# Finder 에서 켜면 PATH 에 uv 설치 위치가 없을 수 있어 흔한 위치를 더함
export PATH="$HOME/.local/bin:$HOME/.cargo/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
if ! command -v uv >/dev/null 2>&1; then
  echo "uv 가 없어요. https://docs.astral.sh/uv/ 에서 설치한 뒤 다시 실행해 주세요."
  read -r -p "엔터를 누르면 닫아요..." _
  exit 1
fi

if ! uv run --frozen python -m ssalmeok ${ARGS[@]+"${ARGS[@]}"}; then
  echo
  echo "실행 중 오류로 꺼졌어요. 위의 메시지와 ~/Library/Application Support/쌀먹/qt_log.txt, crash.log 를 확인하세요."
  read -r -p "엔터를 누르면 닫아요..." _
  exit 1
fi
