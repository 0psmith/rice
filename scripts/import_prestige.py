"""프레스티지(시즌 초기화 보상) 기획 표 docs/design/prestige.xlsx 를 앱이 읽는 표로 옮깁니다 (이슈 #191, docs/plans/2026-12-08-프레스티지.md).
표를 손으로 옮기지 않습니다. 기획이 xlsx 를 고치면 이 스크립트를 다시 돌려 아래 파일을 새로 만들고 커밋합니다.

만드는 것
- src/ssalmeok/core/balance/prestige.py : (도달 레벨, 누적 보상 코인) 표 PRESTIGE_COINS 와 100레벨마다 보석 PRESTIGE_GEMS_PER_100.
  규칙(core/prestige.py)과 웹(game-data.json)이 이 파일을 읽습니다.

xlsx 시트 '프레스티지': A 도달 레벨(10, 20, ..., 1000), B 이 구간 보상, C 누적 보상(수식 =C(n-1)+B(n)).
누적 보상은 B 를 더해 이 스크립트가 직접 세고, xlsx 에 저장된 C 값(엑셀이 계산해 둔 값)이 있으면 같은지 확인합니다.
맞지 않으면 아무것도 쓰지 않고 멈춥니다.

보석(PRESTIGE_GEMS_PER_100)은 xlsx 에 없습니다. 기획 답이 오면 아래 GEMS_PER_100 을 고치고 스크립트를 다시 돌립니다.

앱·테스트·scripts/check.py 는 openpyxl 없이 돕니다 (만든 파일을 커밋하므로). 이 스크립트만 openpyxl 이 필요합니다:
  uv run --no-project --with openpyxl python -I scripts/import_prestige.py            # 파일 새로 만들기
  uv run --no-project --with openpyxl python -I scripts/import_prestige.py --check    # 커밋한 파일이 xlsx 와 같은지 (다르면 1)
"""
import argparse
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
XLSX = ROOT / "docs" / "design" / "prestige.xlsx"
OUT_PY = ROOT / "src" / "ssalmeok" / "core" / "balance" / "prestige.py"
HOW = "uv run --no-project --with openpyxl python -I scripts/import_prestige.py"

SHEET = "프레스티지"
STEP = 10                   # 도달 레벨 간격 (10레벨마다 보상)
TOP = 1000                  # 마지막 도달 레벨 (플레이어 최고 레벨, core/balance/level_design.py 의 LEVELS 길이)
GEMS_PER_100 = 0            # 100레벨마다 보석 수 (기획 답 전까지 0, docs/plans/2026-12-08-프레스티지.md '남은 질문')
COIN_LIMIT = 10 ** 15       # core/farm.py 의 COIN_MAX 와 같음 (보상 코인은 이보다 작아야 함)


class DesignError(Exception):
    pass


def _int(v, where):
    """xlsx 칸 하나를 정수로 (정수 값인 실수도). 아니면 DesignError"""
    if isinstance(v, bool) or v is None:
        raise DesignError(f"{where}: 정수가 아니에요 ({v!r})")
    if isinstance(v, float):
        if not v.is_integer():
            raise DesignError(f"{where}: 정수가 아니에요 ({v!r})")
        return int(v)
    if isinstance(v, int):
        return v
    raise DesignError(f"{where}: 정수가 아니에요 ({v!r})")


def read_rows(path):
    """xlsx 의 '프레스티지' 시트 줄들 (값만, 수식 칸은 엑셀이 계산해 둔 값 또는 None)"""
    import openpyxl     # 이 스크립트만 씀 (앱 의존성 아님)
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    if SHEET not in wb.sheetnames:
        raise DesignError(f"시트 '{SHEET}' 이 없어요")
    return [r for r in wb[SHEET].iter_rows(values_only=True)]


def read_table(rows):
    """시트 줄들 -> [(도달 레벨, 누적 보상 코인)] (10, 20, ..., 1000 차례, 누적은 B 를 더해 셈, 저장된 C 와 같은지 확인)"""
    out, total = [], 0
    for i, r in enumerate(rows[1:], start=2):
        if not r or r[0] is None:
            continue
        lv = _int(r[0], f"{SHEET} {i}행 도달 레벨")
        gain = _int(r[1] if len(r) > 1 else None, f"{SHEET} {i}행 이 구간 보상")
        if lv != (len(out) + 1) * STEP:
            raise DesignError(f"{SHEET} {i}행: 도달 레벨 {lv} 이 차례({(len(out) + 1) * STEP})가 아니에요")
        if gain < 0:
            raise DesignError(f"{SHEET} {i}행: 이 구간 보상이 음수예요")
        total += gain
        cached = r[2] if len(r) > 2 else None
        if cached is not None and not isinstance(cached, str) and _int(cached, f"{SHEET} {i}행 누적 보상") != total:
            raise DesignError(f"{SHEET} {i}행: 누적 보상 {cached} 이 이 구간 보상의 합 {total} 과 달라요")
        out.append((lv, total))
    if not out or out[-1][0] != TOP:
        raise DesignError(f"{SHEET}: 도달 레벨이 {STEP}부터 {TOP}까지 다 있지 않아요")
    if total >= COIN_LIMIT:
        raise DesignError(f"{SHEET}: 누적 보상 {total} 이 코인 상한(10^15)을 넘어요")
    return out


def python_text(table):
    rows = []
    for k in range(0, len(table), 5):
        chunk = table[k:k + 5]
        rows.append("    " + " ".join(f"({lv}, {coins})," for lv, coins in chunk))
    body = "\n".join(rows)
    return f'''"""쌀먹 - 프레스티지(시즌 초기화 보상) 표 (이슈 #191). 이 파일은 scripts/import_prestige.py 가 docs/design/prestige.xlsx 에서
만듭니다. 손으로 고치지 않습니다 (xlsx 를 고치고 스크립트를 다시 돌림). 쓰는 곳: core/prestige.py, 웹 game-data.json

PRESTIGE_COINS: (도달 레벨, 누적 보상 코인) 10레벨마다. 시즌 초기화 직전 레벨을 10 단위로 내린 줄의 코인을 받음 (10레벨 미만은 0)
PRESTIGE_GEMS_PER_100: 100레벨마다 받는 보석 수 (기획 답 전까지 0, 스크립트의 GEMS_PER_100)"""

# fmt: off
PRESTIGE_COINS = (
{body}
)
# fmt: on

PRESTIGE_STEP = {STEP}
PRESTIGE_GEMS_PER_100 = {GEMS_PER_100}
'''


def main(argv=None):
    ap = argparse.ArgumentParser(description="프레스티지 xlsx -> 앱 표")
    ap.add_argument("--xlsx", default=str(XLSX))
    ap.add_argument("--check", action="store_true", help="커밋한 파일이 xlsx 와 같은지만 확인 (다르면 1)")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        table = read_table(read_rows(args.xlsx))
    except DesignError as e:
        print(f"멈춤: {e}")
        return 1
    text = python_text(table)
    if args.check:
        if not OUT_PY.is_file() or OUT_PY.read_text(encoding="utf-8").replace("\r\n", "\n") != text:
            print(f"다름: {OUT_PY.relative_to(ROOT).as_posix()} (`{HOW}` 로 다시 만들어 주세요)")
            return 1
        print(f"같아요: 도달 레벨 {len(table)}줄, {TOP}레벨 누적 {table[-1][1]:,} 코인")
        return 0
    with open(OUT_PY, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print(f"썼어요: {OUT_PY.relative_to(ROOT).as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
