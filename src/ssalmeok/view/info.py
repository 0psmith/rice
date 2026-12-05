"""쌀먹 Qt - 레벨 표 / 작물 정보 / 공지의 내용 계산 (화면 없이 계산만). 레벨 표·작물 정보는 Tk 버전 TA.py 의 refresh_levels / refresh_cropwin 과 같은 글자이고, 공지는 서버 공지(받아 둔 notice.json, 없으면 releases/공지.md), 패치노트는 releases/<버전>.md 를 버전마다 하나씩 보여 줍니다."""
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


LEVELUP_SHORT = "코인이 부족합니다"          # 코인이 모자란 채 [레벨업]을 눌렀을 때 안내
LEVELUP_MAX = "최고 레벨이에요"


def crop_levelup(game, crop_name):
    """작물 레벨 표 창의 [레벨업] 버튼 규칙 (읽기만. 값은 상점 > 레벨업 줄과 같은 game.price_for('level')).
    돌려주는 값: state('none' 안 가진 작물 / 'max' 최고 레벨 / 'short' 코인 부족 / 'ok' 올릴 수 있음),
    price(올리는 값, 없으면 None), show(버튼을 보일지), active(누를 수 있는지: ok·short. 코인이 모자란 것도 눌러야 안내가 뜸),
    can(코인까지 충분해 올릴 수 있는지: ok), tip(말풍선),
    ask(확인 글. ok 일 때), message(눌렀을 때 안내 글. short 일 때, 코인이 모자라면 확인 상자를 띄우지 않음)"""
    st = game.crop_state(crop_name)
    price = None if st is None else game.price_for("level", crop_name)
    if st is None:
        state = "none"
    elif price is None:
        state = "max"
    elif game.farm["coins"] < price:
        state = "short"
    else:
        state = "ok"
    tip = {"none": "", "max": LEVELUP_MAX, "short": f"{price:,}코인으로 작물 레벨을 올려요 (코인이 부족해요)" if price else "",
           "ok": f"{price:,}코인으로 작물 레벨을 올려요" if price else ""}[state]
    return {"state": state, "price": price, "show": state != "none", "active": state in ("ok", "short"), "can": state == "ok", "tip": tip,
            "ask": f"{price:,}코인이 들어요. 레벨을 올릴까요?" if state == "ok" else "",
            "message": LEVELUP_SHORT if state == "short" else ""}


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


NO_NOTICE = "등록된 공지가 없어요."
NO_NOTES = "패치노트가 없어요."


def notice_markdown(server=None, folder=None):
    """공지 창 위쪽 공지 (마크다운). server: 받아 둔 서버 공지 {"text", ...} 또는 None(받은 적 없음).
    받은 적이 없으면 앱에 들어 있는 releases/공지.md. 서버 공지가 빈 글이면 (또는 둘 다 없으면) 안내 글자."""
    if server is not None:
        text = str(server.get("text") or "").strip()
    else:
        text = read_text(os.path.join(folder or release_path(), NOTICE_NAME))
    return text or NO_NOTICE


def note_choices(notes, current=VERSION):
    """버전 고르기 목록 [(버전 글자, 보일 글자)] (notes 순서 그대로, 새 버전부터). 지금 버전에는 '(지금 버전)'"""
    cur = parse_version(current)
    return [(ver, f"v{ver.lstrip('vV')}" + (" (지금 버전)" if cur is not None and parse_version(ver) == cur else ""))
            for ver, _ in notes]


def default_note(notes, current=VERSION):
    """처음 고를 칸 번호: 지금 버전의 노트, 없으면 가장 새 버전 (0). 노트가 없으면 -1"""
    if not notes:
        return -1
    cur = parse_version(current)
    for i, (ver, _) in enumerate(notes):
        if cur is not None and parse_version(ver) == cur:
            return i
    return 0


def note_markdown(notes, index):
    """고른 버전 하나의 노트 (마크다운). 범위 밖이면 안내 글자"""
    if not 0 <= index < len(notes):
        return NO_NOTES
    return notes[index][1].strip() or NO_NOTES
