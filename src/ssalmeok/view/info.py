"""쌀먹 Qt - 레벨 표 / 작물 정보 / 공지의 내용 계산 (화면 없이 계산만). 레벨 표·작물 정보는 Tk 버전 TA.py 의 refresh_levels / refresh_cropwin 과 같은 글자이고, 공지는 releases/ 의 마크다운 파일을 읽습니다."""
import os

from ssalmeok.core.balance.crops import CROPS, CROP_BY_NAME
from ssalmeok.core.balance.levels import LEVELS, level_of
from ssalmeok.paths import release_path
from ssalmeok.update.version import VERSION, parse_version

NOTICE_NAME = "공지.md"             # releases/ 안의 공지 파일 (패치노트는 releases/<버전>.md, exe에는 releases 폴더째 묶음)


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
                    "unlock": [c["name"] for c in CROPS if c["unlock"] == lv and lv > 1 and not c.get("hidden")],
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


def read_text(path):
    """글 파일 내용. 메모장 저장 방식(UTF-8 / CP949)에 상관없이 한글이 안 깨지게. 못 읽으면 빈 글자."""
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except OSError:
        return ""
    for enc in ("utf-8-sig", "cp949"):
        try:
            return raw.decode(enc).strip()
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace").strip()


def release_notes(folder=None):
    """releases/<버전>.md 들을 새 버전부터: [(버전 글자, 내용)]. 이름이 버전 모양이 아닌 파일(공지.md 등)은 뺍니다."""
    folder = folder or release_path()
    try:
        names = os.listdir(folder)
    except OSError:
        return []
    out = []
    for name in names:
        stem, ext = os.path.splitext(name)
        if ext.lower() == ".md" and parse_version(stem) is not None:
            text = read_text(os.path.join(folder, name))
            if text:
                out.append((stem, text))
    out.sort(key=lambda vt: parse_version(vt[0]), reverse=True)
    return out


def notes_markdown(notes):
    """[(버전, 내용)] -> 버전마다 '## v버전' 제목을 단 마크다운 (공지 창과 업데이트 창이 같이 씀)"""
    return "\n\n".join(f"## v{ver.lstrip('vV')}\n\n{text.strip()}" for ver, text in notes)


def read_notice(folder=None):
    """공지 창 내용 (마크다운): releases/공지.md, 그 아래 패치노트를 새 버전부터. 아무것도 없으면 안내 글자."""
    folder = folder or release_path()
    parts = []
    general = read_text(os.path.join(folder, NOTICE_NAME))
    if general:
        parts.append("# 공지\n\n" + general)
    notes = release_notes(folder)
    if notes:
        parts.append(f"# 패치노트\n\n지금 버전: v{VERSION}\n\n" + notes_markdown(notes))
    return "\n\n".join(parts) or "등록된 공지가 없어요."
