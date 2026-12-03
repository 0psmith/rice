"""쌀먹 Qt - 레벨 표 / 작물 정보 / 공지의 내용 계산 (화면 없이 계산만). Tk 버전 TA.py 의 refresh_levels / refresh_cropwin / read_notice 와 같은 글자입니다."""
from data import CROP_BY_NAME, CROPS, LEVELS, level_of, resource_path
from qt_consts import NOTICE_NAME


def levels_head(exp):
    return f"총 {len(LEVELS)}레벨까지 있어요 · 지금 Lv. {level_of(exp)} · 레벨 반영 {exp:,}"


def level_rows(exp):
    """레벨 표 줄: {lv, text(Lv. N ◀/✓), need, gap, unlock(해금되는 작물 이름들), state('cur' / 'past' / 'future')}"""
    cur = level_of(exp)
    out = []
    for i, need in enumerate(LEVELS):
        lv = i + 1
        mark = " ◀" if lv == cur else (" ✓" if lv < cur else "")
        out.append({"lv": lv, "text": f"Lv. {lv}{mark}", "need": f"{need:,}",
                    "gap": f"+{LEVELS[i] - LEVELS[i - 1]:,}" if i > 0 else "-",
                    "unlock": [c["name"] for c in CROPS if c["unlock"] == lv and lv > 1],
                    "state": "cur" if lv == cur else ("past" if lv < cur else "future")})
    return out


def crop_head(crop_name, cur):
    return f"총 {len(CROP_BY_NAME[crop_name]['levels'])}레벨까지 있어요 · 지금 작물 Lv. {cur}"


def crop_rows(crop_name, cur):
    """작물 레벨 표 줄: {lv, text, coins, cost, state}"""
    out = []
    for i, (coins, cost) in enumerate(CROP_BY_NAME[crop_name]["levels"]):
        lv = i + 1
        mark = " ◀" if lv == cur else (" ✓" if lv < cur else "")
        out.append({"lv": lv, "text": f"Lv. {lv}{mark}", "coins": f"{coins:,}",
                    "cost": f"{cost:,}" if i > 0 else "-",
                    "state": "cur" if lv == cur else ("past" if lv < cur else "future")})
    return out


def read_notice():
    """공지.txt 내용. 메모장 저장 방식(UTF-8 / CP949)에 상관없이 한글이 안 깨지게. 없거나 비었으면 안내 글자."""
    try:
        with open(resource_path(NOTICE_NAME), "rb") as f:
            raw = f.read()
    except Exception:
        return "등록된 공지가 없어요."
    for enc in ("utf-8-sig", "cp949"):
        try:
            text = raw.decode(enc).strip()
            break
        except UnicodeDecodeError:
            continue
    else:
        text = raw.decode("utf-8", errors="replace").strip()
    return text or "등록된 공지가 없어요."
