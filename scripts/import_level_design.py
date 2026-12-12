"""레벨디자인 xlsx(docs/design/level-design-v3.xlsx)를 앱이 읽는 표로 옮깁니다 (v3 이슈 #216, docs/plans/2026-12-12-레벨디자인-v3.md.
처음 만든 것은 v2 이슈 #153, docs/plans/2026-12-08-레벨디자인-v2.md). v2 엑셀(level-design-v2.xlsx)은 기록으로만 남깁니다.
표를 손으로 옮기지 않습니다. 기획이 xlsx 를 고치면 이 스크립트를 다시 돌려 아래 파일을 새로 만들고 커밋합니다.

만드는 것
- src/ssalmeok/core/balance/level_design.py : 플레이어 레벨표(LEVELS), 작물 표(CROPS: 이름·그림 id·해금 레벨·구입가·단계 타자·작물 레벨표),
  자동 수확 가격(AUTO_PRICE), 바구니 확장 가격(BASKET_PRICES). core/balance 의 levels.py·crops.py·basket.py 가 이 파일을 읽습니다.
- supabase/migrations/20270101000010_level_design_v3.sql : 서버 레벨 표 private.level_table() 을 같은 표로, 작물 만렙 private.crop_level_max() 를
  작물 레벨표 길이로 바꾸는 마이그레이션 (v2 때 만든 20261229000000_level_design_v2.sql 은 이미 올린 기록이라 그대로 둠)
- --images <zip> 을 주면 작물 그림 묶음의 crops/16px/<id>_{1_seed,3_growing,4_harvest}.png 중 resources/images/ 에 없는 것을 넣습니다
  (16x16 PNG 만, 이미 있는 그림은 덮어쓰지 않음)

xlsx 안의 합계 칸(누적 비용, 1·20레벨 수확 코인, 20레벨까지 총비용, 수확 1회 타자, 바구니 누적 가격)이 표와 맞는지도 확인하고,
맞지 않으면 아무것도 쓰지 않고 멈춥니다.
v3 엑셀의 소수 값은 이렇게 맞춥니다: 수확 코인(예: 보리 2레벨 33.99)은 정수로 반올림(0.5 는 올림, 게임의 코인은 정수),
구입가(예: 코스모스 81,368.68)는 core/fmt.py 의 round_price 로 읽기 쉬운 값(위 두 자리)으로. 0 인 구입가(처음 작물)는 0 그대로.

앱·테스트·scripts/check.py 는 openpyxl 없이 돕니다 (만든 파일을 커밋하므로). 이 스크립트만 openpyxl 이 필요합니다:
  uv run --no-project --with openpyxl python scripts/import_level_design.py              # 파일 새로 만들기
  uv run --no-project --with openpyxl python scripts/import_level_design.py --check      # 커밋한 파일이 xlsx 와 같은지 (다르면 1)
  uv run --no-project --with openpyxl python scripts/import_level_design.py --images crops_v2.zip
"""
import argparse
import decimal
import importlib.util
import pathlib
import re
import struct
import sys
import zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
XLSX = ROOT / "docs" / "design" / "level-design-v3.xlsx"
OUT_PY = ROOT / "src" / "ssalmeok" / "core" / "balance" / "level_design.py"
OUT_SQL = ROOT / "supabase" / "migrations" / "20270101000010_level_design_v3.sql"
V2_SQL = ROOT / "supabase" / "migrations" / "20261229000000_level_design_v2.sql"    # v2 서버 레벨 표 (게시 전 앱 기록을 잘못 표시하지 않게 같이 둠)
FMT_PY = ROOT / "src" / "ssalmeok" / "core" / "fmt.py"
IMAGES = ROOT / "resources" / "images"
HOW = "uv run --no-project --with openpyxl python scripts/import_level_design.py"

SHEET_LEVELS, SHEET_CROPS, SHEET_CROP_LEVELS, SHEET_SHOP = "플레이어 레벨", "작물", "작물 레벨표", "상점 가격"
ID_RE = re.compile(r"^[a-z0-9_]{1,32}$")       # core/content.py 의 ID_RE 와 같음
CROP_NAME_MAX = 20                             # core/content.py 의 MAX_CROP_NAME 과 같음
CROP_LEVELS = 20                               # 작물 레벨 1~20 (v3, core/content.py 의 MAX_LEVELS 가 이 값을 따름)
IMG_SIZE = 16                                  # 지금 작물 그림 크기 (16x16)
IMG_SLOTS = ("1_seed", "3_growing", "4_harvest")
BASKET_START, BASKET_STEP, BASKET_MAX = 100, 100, 2000     # core/balance/basket.py 와 같음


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


def _num(v, where):
    """xlsx 칸 하나를 수로 (정수·실수). 아니면 DesignError"""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise DesignError(f"{where}: 수가 아니에요 ({v!r})")
    return v


def _coin(v, where):
    """수확 코인: 정수로 반올림 (0.5 는 올림). 엑셀의 소수 값(예: 33.99)을 게임의 정수 코인으로"""
    v = _num(v, where)
    return int(decimal.Decimal(repr(v)).quantize(decimal.Decimal(1), rounding=decimal.ROUND_HALF_UP))


def _round_price():
    """core/fmt.py 의 round_price (앱과 같은 함수를 씀. 이 스크립트는 --no-project 로 돌아 ssalmeok 을 import 할 수 없어 파일에서 읽음)"""
    spec = importlib.util.spec_from_file_location("_ssalmeok_fmt", FMT_PY)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.round_price


def _price(v, where):
    """구입가: 0 은 0 (처음 작물), 그 밖에는 round_price 로 읽기 쉬운 값"""
    v = _num(v, where)
    if v < 0:
        raise DesignError(f"{where}: 구입가가 0 보다 작아요 ({v!r})")
    return 0 if v == 0 else _round_price()(v)


def _rows(wb, name):
    if name not in wb.sheetnames:
        raise DesignError(f"시트 '{name}' 이 없어요")
    return [r for r in wb[name].iter_rows(values_only=True)]


def read_design(path):
    """xlsx -> {"levels", "crops", "auto_price", "basket_prices"} (모두 확인한 값)"""
    import openpyxl     # 이 스크립트만 씀 (앱 의존성 아님)
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    return {"levels": _read_levels(_rows(wb, SHEET_LEVELS)),
            "crops": _read_crops(_rows(wb, SHEET_CROPS), _rows(wb, SHEET_CROP_LEVELS)),
            **_read_shop(_rows(wb, SHEET_SHOP))}


def _read_levels(rows):
    """플레이어 레벨: 레벨 1부터 차례로, 누적 필요 타자는 0부터 늘어나기만 함"""
    out = []
    for i, r in enumerate(rows[1:], start=2):
        if r[0] is None:
            continue
        lv, need = _int(r[0], f"{SHEET_LEVELS} {i}행 레벨"), _int(r[1], f"{SHEET_LEVELS} {i}행 누적 필요 타자")
        if lv != len(out) + 1:
            raise DesignError(f"{SHEET_LEVELS} {i}행: 레벨 {lv} 이 차례가 아니에요")
        if out and need <= out[-1]:
            raise DesignError(f"{SHEET_LEVELS} {i}행: 누적 필요 타자가 늘어나지 않아요")
        if r[2] is not None and out and _int(r[2], f"{SHEET_LEVELS} {i}행") != need - out[-1]:
            raise DesignError(f"{SHEET_LEVELS} {i}행: '이전 레벨에서 더' 칸이 누적 값의 차이와 달라요")
        out.append(need)
    if not out or out[0] != 0:
        raise DesignError(f"{SHEET_LEVELS}: 레벨 1 은 0 이어야 해요")
    return out


def _read_crops(rows, level_rows):
    """작물 시트 + 작물 레벨표 시트 -> [{"name", "id", "unlock", "price", "steps", "levels": [(수확 코인, 올리는 비용)]}]"""
    table = {}
    order = []
    for i, r in enumerate(level_rows[1:], start=2):
        if r[0] is None:
            continue
        name = str(r[0]).strip()
        lv = _int(r[1], f"{SHEET_CROP_LEVELS} {i}행 작물 레벨")
        coin = _coin(r[2], f"{SHEET_CROP_LEVELS} {i}행 수확 코인")
        cost = _int(r[3], f"{SHEET_CROP_LEVELS} {i}행 올리는 비용")
        total = _int(r[4], f"{SHEET_CROP_LEVELS} {i}행 누적 비용")
        if name not in table:
            table[name] = []
            order.append(name)
        lst = table[name]
        if lv != len(lst) + 1:
            raise DesignError(f"{SHEET_CROP_LEVELS} {i}행: {name} 레벨 {lv} 이 차례가 아니에요")
        if coin <= 0 or cost < 0 or (lv == 1 and cost != 0):
            raise DesignError(f"{SHEET_CROP_LEVELS} {i}행: {name} 수확 코인·비용이 이상해요")
        if total != sum(c for _, c in lst) + cost:
            raise DesignError(f"{SHEET_CROP_LEVELS} {i}행: {name} 누적 비용이 합과 달라요")
        lst.append((coin, cost))
    head = [str(x).strip() if x is not None else "" for x in rows[0]] if rows else []
    want = {9: f"{CROP_LEVELS}렙 수확 코인", 10: f"{CROP_LEVELS}렙까지 총비용"}
    for k, title in want.items():
        if len(head) <= k or head[k] != title:
            raise DesignError(f"{SHEET_CROPS}: {k + 1}번째 열 이름이 '{title}' 이 아니에요 ({head[k] if len(head) > k else None!r})")
    out, names, ids = [], set(), set()
    for i, r in enumerate(rows[1:], start=2):
        if r[0] is None:
            continue
        name, cid = str(r[0]).strip(), str(r[1]).strip()
        where = f"{SHEET_CROPS} {i}행 {name}"
        unlock, price = _int(r[2], f"{where} 해금 레벨"), _price(r[3], f"{where} 구입가")
        steps = [_int(r[k], f"{where} 단계 타자") for k in (4, 5, 6)]
        if not 1 <= len(name) <= CROP_NAME_MAX or name in names:
            raise DesignError(f"{where}: 이름이 비었거나 길거나 겹쳐요")
        if not ID_RE.match(cid) or cid in ids:
            raise DesignError(f"{where}: 그림 id '{cid}' 가 영문 소문자·숫자·밑줄이 아니거나 겹쳐요")
        if any(s <= 0 for s in steps) or _int(r[7], f"{where} 수확 1회 타자") != sum(steps):
            raise DesignError(f"{where}: 단계 타자가 이상하거나 합이 '수확 1회 타자'와 달라요")
        levels = table.get(name)
        if not levels or len(levels) != CROP_LEVELS:
            raise DesignError(f"{where}: 작물 레벨표에 1~{CROP_LEVELS}레벨이 다 있지 않아요")
        if (levels[0][0], levels[-1][0]) != (_coin(r[8], where), _coin(r[9], where)):
            raise DesignError(f"{where}: 1·{CROP_LEVELS}레벨 수확 코인이 작물 레벨표와 달라요")
        if sum(c for _, c in levels) != _int(r[10], where):
            raise DesignError(f"{where}: '{CROP_LEVELS}렙까지 총비용'이 작물 레벨표의 비용 합과 달라요")
        names.add(name)
        ids.add(cid)
        out.append({"name": name, "id": cid, "unlock": unlock, "price": price, "steps": steps, "levels": levels})
    if set(order) != names:
        raise DesignError(f"{SHEET_CROP_LEVELS} 와 {SHEET_CROPS} 의 작물이 달라요: {sorted(set(order) ^ names)}")
    return out


def _read_shop(rows):
    """상점 가격: '자동 수확' 줄의 가격, '100 → 200' 모양 줄들의 바구니 확장 가격 (누적 칸 확인)"""
    auto = None
    prices, cum = [], 0
    for i, r in enumerate(rows, start=1):
        if not r or r[0] is None:
            continue
        head = str(r[0]).strip()
        if head == "자동 수확" and isinstance(r[1], (int, float)) and not isinstance(r[1], bool):
            auto = _int(r[1], f"{SHEET_SHOP} {i}행 자동 수확")
            continue
        m = re.fullmatch(r"(\d+)\s*→\s*(\d+)", head)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            if a != BASKET_START + len(prices) * BASKET_STEP or b != a + BASKET_STEP:
                raise DesignError(f"{SHEET_SHOP} {i}행: 바구니 칸 '{head}' 이 차례가 아니에요")
            price = _int(r[1], f"{SHEET_SHOP} {i}행 가격")
            cum += price
            if r[5] is not None and _int(r[5], f"{SHEET_SHOP} {i}행 누적") != cum:
                raise DesignError(f"{SHEET_SHOP} {i}행: 누적 가격이 합과 달라요")
            prices.append(price)
    if auto is None:
        raise DesignError(f"{SHEET_SHOP}: 자동 수확 가격을 찾지 못했어요")
    if len(prices) != (BASKET_MAX - BASKET_START) // BASKET_STEP:
        raise DesignError(f"{SHEET_SHOP}: 바구니 확장 가격이 {len(prices)}칸이에요 (19칸이어야 함)")
    return {"auto_price": auto, "basket_prices": prices}


# ---------- 파일 글 ----------
def python_text(d):
    """core/balance/level_design.py 의 글"""
    L = ['"""쌀먹 - 레벨디자인 v3 표 (이슈 #216). 이 파일은 scripts/import_level_design.py 가 docs/design/level-design-v3.xlsx 에서',
         '만듭니다. 손으로 고치지 않습니다 (xlsx 를 고치고 스크립트를 다시 돌림). 쓰는 곳: core/balance/levels.py·crops.py·basket.py',
         '',
         f'LEVELS[n-1]: 플레이어 레벨 n 이 되는 데 필요한 레벨 경험치 (1~{len(d["levels"]):,}레벨)',
         f'CROPS: 작물 {len(d["crops"])}종 (xlsx 순서 = 상점 순서). name 이름(농장 저장 키), id 그림 id(resources/images/<id>_*.png),',
         f'       unlock 해금 레벨, price 구입가, steps 단계마다 새로 필요한 타자, levels[i] = (i+1 레벨 수확 코인, i+1 레벨로 올리는 비용), 1~{CROP_LEVELS}레벨',
         'AUTO_PRICE: 자동 수확 가격. BASKET_PRICES[i]: 바구니 (100 + i x 100)칸 -> 다음 칸 가격"""',
         '',
         '# fmt: off',
         'LEVELS = [']
    lv = d["levels"]
    for i in range(0, len(lv), 10):
        chunk = ", ".join(str(x) for x in lv[i:i + 10])
        L.append(f"    {chunk},   # Lv.{i + 1}~{min(i + 10, len(lv))}")
    L.append("]")
    L.append("")
    L.append("CROPS = [")
    for c in d["crops"]:
        L.append(f'    {{"name": "{c["name"]}", "id": "{c["id"]}", "unlock": {c["unlock"]}, "price": {c["price"]}, '
                 f'"steps": [{", ".join(str(s) for s in c["steps"])}],')
        L.append('     "levels": [')
        rows = c["levels"]
        for i in range(0, len(rows), 10):
            L.append("        " + ", ".join(f"({a}, {b})" for a, b in rows[i:i + 10]) + ",")
        L.append("     ]},")
    L.append("]")
    L.append("")
    L.append(f"AUTO_PRICE = {d['auto_price']}")
    L.append("BASKET_PRICES = (" + ", ".join(str(p) for p in d["basket_prices"]) + ")")
    L.append("# fmt: on")
    return "\n".join(L) + "\n"


def _sql_array(nums, indent="    "):
    return ",\n".join(indent + ", ".join(str(x) for x in nums[i:i + 10]) for i in range(0, len(nums), 10))


def v2_levels():
    """v2 서버 레벨 표 (20261229000000_level_design_v2.sql 의 private.level_table() 배열). 이미 올린 마이그레이션이라 바뀌지 않음"""
    text = V2_SQL.read_text(encoding="utf-8")
    m = re.search(r"function\s+private\.level_table\s*\(\s*\).*?array\s*\[(.*?)\]", text, re.S)
    if not m:
        raise DesignError(f"{V2_SQL.name} 에서 v2 레벨 표를 찾지 못했어요")
    return [int(x) for x in re.findall(r"\d+", re.sub(r"--[^\n]*", "", m.group(1)))]


def sql_text(d):
    """서버 마이그레이션 글"""
    v2 = v2_levels()
    return f"""-- 레벨디자인 v3 (이슈 #216): 플레이어 레벨 1~{len(d["levels"])}, 작물 {len(d["crops"])}종, 작물 만렙 {CROP_LEVELS}.
-- 앱 core/balance/levels.py 의 LEVELS 와 같은 표로 서버 레벨 표를, 앱 내장 작물 레벨표 길이로 서버 작물 만렙을 바꿉니다.
-- 이 파일은 scripts/import_level_design.py 가 docs/design/level-design-v3.xlsx 에서 만듭니다 (손으로 고치지 않음).
-- 설계: docs/plans/2026-12-12-레벨디자인-v3.md (v2: docs/plans/2026-12-08-레벨디자인-v2.md, 20261229000000_level_design_v2.sql)
--
-- 1. private.level_table(): v3 표. 변조 막기(20261210000000_tamper_guard.sql)는 '총 입력으로 갈 수 없는 레벨'
--    (레벨 > level_cap(총 입력))을 표시해 순위에서 빼므로 새 앱을 게시하기 전에 이 마이그레이션을 먼저 올립니다.
-- 2. 게시 전 앱(v2 표, 1~1000레벨)도 한동안 기록을 올립니다. v3 표는 낮은 레벨이 훨씬 비싸서(예: v2 2레벨 = 30, v3 2레벨 = {d["levels"][1]:,})
--    v3 표만 보면 그 앱의 정상 기록이 '레벨 의심'으로 잘못 표시됩니다. 그래서 v2 표를 private.level_table_v2() 로 남기고
--    레벨 한도(level_cap)는 v3·v2·v1 표 중 가장 큰 쪽으로 봅니다 (v1 표는 20261229000000_level_design_v2.sql 의 것 그대로).
--    최소 버전(min_app_version)을 v3 앱으로 올린 뒤에는 예전 표를 빼도 됩니다 (그때 level_cap 을 새 표만 보게 다시 만듦).
-- 3. private.crop_level_max(): 앱 내장 작물 표의 만렙 {CROP_LEVELS} ('만렙 찍은 작물 개수' 도전과제, 20261231000010_quest_stage.sql).
--    tests/test_server_rules.py 가 앱 표와 같은지 확인합니다.

-- ---------------------------------------------------------------------------
-- 새 레벨 표 (앱의 LEVELS 와 같음: LEVELS[n-1] = 레벨 n 에 필요한 경험치)
-- ---------------------------------------------------------------------------
create or replace function private.level_table()
returns bigint[]
language sql immutable set search_path = ''
as $$
  select array[
{_sql_array(d["levels"])}
  ]::bigint[]
$$;

-- ---------------------------------------------------------------------------
-- v2 레벨 표 (1~{len(v2)}레벨): 게시 전 앱이 올리는 레벨을 잘못 표시하지 않게 한동안 같이 봄
-- ---------------------------------------------------------------------------
create function private.level_table_v2()
returns bigint[]
language sql immutable set search_path = ''
as $$
  select array[
{_sql_array(v2)}
  ]::bigint[]
$$;

-- 경험치 exp 로 갈 수 있는 v2 표의 레벨 (private.level_of 와 같은 모양)
create function private.level_of_v2(exp numeric)
returns int
language sql immutable set search_path = ''
as $$
  select greatest(coalesce(max(i), 1), 1)::int
    from unnest(private.level_table_v2()) with ordinality as t(need, i)
   where exp >= t.need
$$;

-- 총 입력 total 로 갈 수 있는 가장 높은 레벨: v3·v2·v1 표 중 큰 쪽
create or replace function private.level_cap(total bigint)
returns int
language plpgsql stable set search_path = ''
as $$
declare
  mult numeric;
  reach numeric;
begin
  select case when c.value ~ '^[0-9]+(\\.[0-9]+)?$' then c.value::numeric end into mult
    from public.app_config c where c.key = 'exp_cap_mult';
  reach := greatest(coalesce(total, 0), 0) * greatest(coalesce(mult, 5), 1);
  return greatest(private.level_of(reach), private.level_of_v2(reach), private.level_of_v1(reach));
end
$$;

-- ---------------------------------------------------------------------------
-- 작물 만렙 (앱 내장 작물 표의 레벨표 길이, core/balance/crops.py)
-- ---------------------------------------------------------------------------
create or replace function private.crop_level_max()
returns bigint
language sql immutable set search_path = ''
as $$
  select {CROP_LEVELS}::bigint
$$;

revoke all on function private.level_table(), private.level_table_v2(), private.level_of_v2(numeric), private.level_cap(bigint),
  private.crop_level_max()
  from public, anon, authenticated;
"""


# ---------- 그림 ----------
def png_size(data):
    """PNG 머리의 (가로, 세로). PNG 가 아니면 None"""
    if data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        return None
    return struct.unpack(">II", data[16:24])


def missing_images(crops):
    """resources/images/ 에 없는 작물 그림 파일 이름들"""
    return [f"{c['id']}_{s}.png" for c in crops for s in IMG_SLOTS if not (IMAGES / f"{c['id']}_{s}.png").is_file()]


def add_images(zip_path, crops):
    """그림 묶음에서 없는 그림만 넣음 (crops/16px/<파일>). 넣은 수"""
    want = set(missing_images(crops))
    added = 0
    with zipfile.ZipFile(zip_path) as z:
        members = {pathlib.PurePosixPath(n).name: n for n in z.namelist()
                   if pathlib.PurePosixPath(n).parent.name == f"{IMG_SIZE}px"}
        for name in sorted(want):
            if name not in members:
                raise DesignError(f"그림 묶음에 {IMG_SIZE}px/{name} 이 없어요")
            data = z.read(members[name])
            if png_size(data) != (IMG_SIZE, IMG_SIZE):
                raise DesignError(f"{name}: {IMG_SIZE}x{IMG_SIZE} PNG 가 아니에요")
            (IMAGES / name).write_bytes(data)
            added += 1
    return added


def outputs(d):
    return {OUT_PY: python_text(d), OUT_SQL: sql_text(d)}


def main(argv=None):
    ap = argparse.ArgumentParser(description="레벨디자인 xlsx -> 앱 표·서버 마이그레이션")
    ap.add_argument("--xlsx", default=str(XLSX))
    ap.add_argument("--check", action="store_true", help="커밋한 파일이 xlsx 와 같은지만 확인 (다르면 1)")
    ap.add_argument("--images", help="작물 그림 묶음 zip (없는 그림만 넣음)")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        d = read_design(args.xlsx)
        if args.check:
            bad = [p for p, text in outputs(d).items()
                   if not p.is_file() or p.read_text(encoding="utf-8").replace("\r\n", "\n") != text]
            missing = missing_images(d["crops"])
            for p in bad:
                print(f"다름: {p.relative_to(ROOT).as_posix()} (`{HOW}` 로 다시 만들어 주세요)")
            if missing:
                print(f"그림 없음: {', '.join(missing[:6])}{' …' if len(missing) > 6 else ''} (`{HOW} --images <zip>`)")
            if bad or missing:
                return 1
            print(f"같아요: 레벨 {len(d['levels'])}, 작물 {len(d['crops'])}종, 바구니 확장 {len(d['basket_prices'])}칸")
            return 0
        if args.images:
            print(f"그림 {add_images(args.images, d['crops'])}장을 넣었어요")
        for p, text in outputs(d).items():
            with open(p, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
            print(f"썼어요: {p.relative_to(ROOT).as_posix()}")
        missing = missing_images(d["crops"])
        if missing:
            print(f"아직 없는 그림 {len(missing)}장: --images <zip> 으로 넣어 주세요")
    except DesignError as e:
        print(f"멈춤: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
