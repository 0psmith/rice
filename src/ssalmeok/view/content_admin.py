"""쌀먹 - 콘텐츠 관리 창(ui/windows/content/)에 보일 글자와 규칙 (Qt 없음). 설계: docs/plans/2026-12-04-서버-콘텐츠.md
탭: 스킨 / 효과 / 글꼴 / 작물 / 테두리(이슈 #222, 팔지 않아 가격 칸 없음), 그리고 펫·도전과제 (펫 탭 화면은 ui/windows/pets, 도전과제 탭은 content/sets.py 이고 여기는 탭 이름과 안내 글만).
목록(내장 + 서버, 숨긴 것 포함) 한 줄의 글자와 표시(내장 / 서버 / 숨김),
편집기 입력 칸 <-> 종류별 정보(data) 바꾸기, 저장 전 검사(core.content.validate·check_file·missing_slots),
서버에 보낼 파일 고르기, [저장]·[숨기기] 버튼을 켤지와 그 까닭, 오류를 화면 글로 바꾸기.
콘텐츠 규칙 자체는 core/content.py 한 곳에 있고, 서버 일은 net/content.py 의 ServerContentStore 가 합니다.
예약 적용(docs/plans/2026-12-04-정책-예약-적용.md): 저장·숨기기는 정한 시각(비우면 2분 뒤)에 모든 앱에서 같이 바뀝니다.
아직 적용되지 않은 서버 행은 '예약' 표시와 바뀌는 시각을 보여 줍니다 (시각 비교는 서버 시각 추정값, net/policy.py)."""
import re

from ssalmeok.core import content as C
from ssalmeok.core.balance.cosmetics import DEFAULT_SKIN, RENT_DAYS, RENT_KINDS, RENT_PRICE
from ssalmeok.net import policy
from ssalmeok.net.client import OnlineError
from ssalmeok.net.content import NOT_ADMIN as SERVER_NOT_ADMIN
from ssalmeok.net.content import ContentInvalidError, ContentPermissionError
from ssalmeok.view.admin import at_text as admin_at_text
from ssalmeok.view.sets_admin import HINT as SET_HINT

TABS = C.KINDS                                          # 콘텐츠 탭 순서 (skin, effect, font, crop, frame)
TAB_NAMES = [C.KIND_NAMES[k] for k in TABS]
PET_TAB = "pet"                                         # 마지막 탭: 펫 (서버 pets 표·버킷, net/pet_store.py. 화면은 ui/windows/pets)
SET_TAB = "set"                                         # 세트 도전과제 (서버 quest_sets 표, 화면은 ui/windows/content/sets.py, 글자는 view/sets_admin.py)
WINDOW_TABS = tuple(TABS) + (PET_TAB, SET_TAB)          # 창의 탭 순서 (콘텐츠 다섯 + 펫 + 도전과제)
WINDOW_TAB_NAMES = TAB_NAMES + ["펫", "도전과제"]
BUNDLED, SERVER, HIDDEN, PENDING = "내장", "서버", "숨김", "예약"

NOT_ADMIN = "관리자만 쓸 수 있어요."
NOT_ADMIN_DESC = "콘텐츠 관리 창은 관리자나 주인 계정으로 로그인했을 때만 쓸 수 있어요."
PERMISSION = SERVER_NOT_ADMIN                           # "관리자만 고칠 수 있어요."
HINT = ("저장하면 서버에 올라가고, 정한 시각(비우면 2분 뒤)에 켜 있는 모든 쌀먹에서 같이 바뀌어요. "
        "내장 항목은 고쳐서 저장할 때 그림과 함께 서버에 올라가요. 지울 수는 없고 숨길 수 있어요 (이미 가진 사람은 계속 써요).")
PET_HINT = ("저장하면 서버에 올라가요. 이 컴퓨터에는 바로, 켜 있는 다른 쌀먹에는 1분 안에 나타나요. "
            "펫은 지울 수 없고 숨길 수 있어요 (이미 가진 사람에게는 계속 보여요).")
LOADING = "서버 목록을 불러오는 중이에요…"
LIST_FAILED = "서버 목록을 불러오지 못했어요. 이 컴퓨터에 받아 둔 내용을 보여 줘요."
SAVING = "서버에 저장하는 중이에요…"
HIDING = "서버에 알리는 중이에요…"
SAVE_DONE = "'{name}'{eul} 저장했어요. 정한 시각에 켜 있는 모든 쌀먹에서 같이 바뀌어요."
HIDE_DONE = "'{name}'{eul} 숨겼어요. 정한 시각에 상점에서 빠지고, 이미 가진 사람은 계속 써요."
SHOW_DONE = "'{name}'{eul} 다시 보이게 했어요."
NEW_TEXT = "새로 만들기"
EDIT_TEXT = "고치기"
SAVE_TEXT = "저장"
HIDE_TEXT, SHOW_TEXT = "숨기기", "다시 보이기"
HIDE_AFTER_SAVE = "저장한 뒤에 숨길 수 있어요"
NAME_LOCKED = "작물 이름은 저장 기록의 열쇠라서 한 번 정하면 바꿀 수 없어요."
ID_FIXED = "코드값(id)은 만든 뒤 바꿀 수 없어요."
ID_HINT = "영문 소문자·숫자·밑줄 (예: neon_night)"
ID_TAKEN = "이미 있는 코드값이에요. 다른 코드값을 적어 주세요"
DROP_HINT = "파일을 여기에 끌어다 놓거나 [파일 고르기]"
FONT_UNREADABLE = "글꼴 파일: 글꼴 이름을 읽지 못했어요. 다른 파일을 골라 주세요"
FONT_SAMPLE = "쌀먹 키보드 농장 ABC 123"
MAX_SHOWN_ERRORS = 3                                    # 편집기 아래에 한 번에 보여 줄 문제 글 수

COLOR_NAMES = {"BG": "바탕", "PANEL": "카드 바탕", "LINE": "테두리", "TEXT": "글자", "SUB": "흐린 글자",
               "GOLD": "코인 글자", "HOT": "강조", "HOT_HOVER": "강조 (마우스 올림)", "ON_HOT": "강조 위 글자"}
DEFAULTS = {                                            # 새로 만들 때 처음 칸에 넣어 두는 값
    "effect": {"fps": 6},
    "font": {"scale": 1.0, "bold": False, "pixel": None},
    "crop": {"unlock": 1, "price": 100, "steps": [50, 100, 150], "levels": [[10, 0], [15, 100]]},
}
_INT_RE = re.compile(r"^[+-]?\d+$")


# ---------- 작은 글자 도우미 ----------
def josa(word, with_final, without_final):
    """받침 따라 조사: josa('스킨', '을', '를') -> '을'. 한글이 아니면 '(을)를' 모양"""
    ch = (word or "").strip()[-1:] or " "
    if "가" <= ch <= "힣":
        return with_final if (ord(ch) - 0xAC00) % 28 else without_final
    return f"{with_final}({without_final})" if with_final != without_final else with_final


def done_text(template, name, at=None, now=None):
    """SAVE_DONE / HIDE_DONE / SHOW_DONE 에 이름과 조사를 넣음 ('네온'을 저장했어요. …).
    at(적용 시각)을 주면 '바뀌는 때: 12월 4일 14:06 (3분 남음)' 을 덧붙임"""
    text = template.format(name=name, eul=josa(name, "을", "를"))
    if at is not None:
        text += f"\n바뀌는 때: {at_text(at, now)}"
    return text


def at_text(at, now=None):
    """'12월 4일 14:06 (3분 남음)' (now 는 서버 시각, 생략하면 추정값)"""
    return admin_at_text(at, policy.server_now() if now is None else now)


def pending_note(row, now=None):
    """예약 중인 줄의 덧붙임: '예약: 12월 4일 14:06에 바뀌어요 (3분 남음)' (예약이 아니면 '')"""
    if not is_pending(row, now):
        return ""
    return f"예약: {at_text(row['at'], now)}에 바뀌어요"


def is_pending(row, now=None):
    """아직 적용되지 않은 서버 행인지 (서버 시각 기준)"""
    at = (row or {}).get("at")
    if at is None:
        return False
    return (policy.server_now() if now is None else now) < at


def price_text(price):
    """'무료' / '1,000코인' (숫자가 아니면 글자 그대로)"""
    if isinstance(price, bool) or not isinstance(price, int):
        return str(price)
    return "무료" if price == 0 else f"{price:,}코인"


THUMB_HINT = f"1~{C.THUMB_FRAME_MAX} · 목록·도감 작은 그림에 쓸 시트의 몇 번째 프레임 (시트보다 크면 마지막)"   # 편집기 '썸네일 프레임' 칸 옆 글
RENT_HINT = f"코인 · {RENT_DAYS}일 동안 쓰는 값 (0 이면 기간제로 팔지 않아요)"   # 편집기 '기간제 가격' 칸 옆 글
FRAME_HOW = "상점에서 팔지 않음 (운영 우편·도전과제 보상으로만)"                  # 테두리 줄 설명


def rent_price_text(data):
    """목록 줄의 기간제 값 (이슈 #159): '기간제 7일 10,000코인' / 영구 값이 0 이거나 기간제 값이 0 이면 '기간제 없음'"""
    rp, price = data.get("rent_price", RENT_PRICE), data.get("price", 0)
    if isinstance(rp, bool) or not isinstance(rp, int):
        return f"기간제 {rp}"
    if not rp or not price:
        return "기간제 없음"
    return f"기간제 {RENT_DAYS}일 {rp:,}코인"


def size_text(n):
    n = int(n or 0)
    if n >= 1024 * 1024:
        return f"{n / (1024 * 1024):.1f}MB"
    if n >= 1024:
        return f"{max(1, round(n / 1024))}KB"
    return f"{n}B"


def hint_text(tab):
    """창 맨 위 안내 글 (tab: WINDOW_TABS 의 하나)"""
    return {PET_TAB: PET_HINT, SET_TAB: SET_HINT}.get(tab, HINT)


def kind_name(kind):
    return C.KIND_NAMES.get(kind, kind)


# ---------- 목록 ----------
def entry_data(kind, e):
    """지금 쓰는 표의 항목(core.content.items) -> 종류별 정보 (서버 data 모양)"""
    if kind == "crop":
        return {"name": e.get("name", ""), "unlock": e.get("unlock", 1), "price": e.get("price", 0),
                "steps": list(e.get("steps") or []), "levels": [list(x) for x in e.get("levels") or []]}
    if kind in C.UNSOLD:                            # 테두리: 이름만
        return {"name": e.get("name", "")}
    out = {"name": e.get("name", ""), "price": e.get("price", 0)}
    if kind in RENT_KINDS:                          # 기간제 값 (이슈 #159)
        out["rent_price"] = e.get("rent_price", RENT_PRICE)
    if kind in C.THUMB_KINDS:                       # 썸네일 프레임 (이슈 #209)
        out["thumb_frame"] = e.get("thumb_frame", C.THUMB_FRAME_DEFAULT)
    if kind == "skin":
        out["colors"] = dict(e.get("colors") or {})
    elif kind == "effect":
        out.update(fps=e.get("fps", 1), group=e.get("group", C.EFFECT_GROUPS[0]))
    elif kind == "font":
        out.update(family=e.get("family", ""), pixel=e.get("pixel"), scale=e.get("scale", 1.0),
                   bold=bool(e.get("bold")))
    return out


def make_row(kind, iid, data, files, bundled=False, server=False, hidden=False, rev=0, sort=0, note="", at=None):
    """목록 한 줄. files: {칸: 파일 절대 경로 또는 None} (미리보기·편집기의 '지금 파일').
    at: 서버 행의 적용 시각 (epoch 초). 서버 행은 늘 마지막으로 저장한 모습(예약 중이면 바뀔 모습)입니다"""
    return {"kind": kind, "id": iid, "data": data, "files": {s: (files or {}).get(s) for s in C.SLOTS[kind]},
            "bundled": bool(bundled), "server": bool(server), "hidden": bool(hidden), "rev": rev, "sort": sort,
            "note": note, "at": at}


def bundled_ids(kind):
    return [b["id"] for b in C.bundled(kind)]


def rows_from_live(kind):
    """지금 쓰는 표(내장 + 마지막으로 받은 서버 콘텐츠)로 만든 목록. 서버 목록을 받기 전·못 받았을 때 씀"""
    inside = set(bundled_ids(kind))
    return [make_row(kind, e["id"], entry_data(kind, e), e.get("files"), bundled=e["id"] in inside,
                     server=e.get("server"), hidden=e.get("hidden"), rev=e.get("rev", 0))
            for e in C.items(kind)]


def _server_files(row, base):
    """서버 행의 칸별 파일: 받아 둔 파일, 아직 못 받았으면 내장 파일(그 칸이 서버에 있을 때만 미리보기용)"""
    local = row.get("local") or {}
    base = base or {}
    return {s: (local.get(s) or base.get(s)) if s in (row.get("files") or {}) else None for s in C.SLOTS[row["kind"]]}


def rows_from_server(kind, server_rows):
    """내장 항목 + 서버 행(ServerContentStore.list 모양, 숨긴 것 포함)을 합친 목록 (core.content.merge 와 같은 순서:
    내장 순서, 같은 id 는 그 자리에서 서버 것, 서버에만 있는 것은 뒤에 (sort, id) 순서)."""
    srv = {r["id"]: r for r in server_rows or [] if r.get("kind") == kind}
    out, seen = [], set()
    for b in C.bundled(kind):
        iid = b["id"]
        seen.add(iid)
        s = srv.get(iid)
        if s is None:
            out.append(make_row(kind, iid, b["data"], b["files"], bundled=True))
            continue
        out.append(_from_server(kind, s, b))
    rest = sorted((s for i, s in srv.items() if i not in seen), key=lambda s: (s.get("sort", 0), s["id"]))
    out.extend(_from_server(kind, s, None) for s in rest)
    return out


def _from_server(kind, s, b):
    data, errors = C.validate(kind, s.get("data"))
    if b is not None and kind == "crop":
        data["name"] = b["data"]["name"]                # 작물 이름은 저장 키라서 내장 이름 그대로 (merge 와 같음)
    note = f"이 앱의 규칙에 맞지 않는 정보예요: {errors[0]}" if errors else ""
    return make_row(kind, s["id"], data, _server_files(s, b["files"] if b else None), bundled=b is not None,
                    server=True, hidden=s.get("hidden") or s.get("status") == C.HIDDEN, rev=s.get("rev", 0),
                    sort=s.get("sort", 0), note=note, at=s.get("at"))


def badges(row, now=None):
    """줄 표시: ['내장'] / ['서버'] / ['서버', '숨김'] / ['서버', '예약'] (아직 적용되지 않은 저장)"""
    out = [SERVER if row.get("server") else BUNDLED]
    if row.get("hidden"):
        out.append(HIDDEN)
    if is_pending(row, now):
        out.append(PENDING)
    return out


def row_title(row):
    return str(row["data"].get("name") or row["id"])


def row_desc(row):
    """줄 설명: 'neon · 500코인 · 배경 그림' / 'blueberry · 100코인 · Lv.1 해금 · 레벨 2단계'"""
    kind, d = row["kind"], row["data"]
    if kind in C.UNSOLD:                            # 테두리: 'gold_rainbow · 우편·도전과제 보상으로만'
        return " · ".join([row["id"], FRAME_HOW])
    parts = [row["id"], price_text(d.get("price", 0))]
    if kind in RENT_KINDS:
        parts.append(rent_price_text(d))
    if kind in C.THUMB_KINDS and d.get("thumb_frame", C.THUMB_FRAME_DEFAULT) != C.THUMB_FRAME_DEFAULT:
        parts.append(f"썸네일 {d.get('thumb_frame')}번째 프레임")
    if kind == "skin":
        if any(row["files"].values()):
            parts.append("배경 그림")
    elif kind == "effect":
        parts.append(f"초당 {d.get('fps')}프레임")
    elif kind == "font":
        if d.get("family"):
            parts.append(str(d["family"]))
        if d.get("pixel"):
            parts.append(f"도트 {d['pixel']}px")
    elif kind == "crop":
        parts.append(f"Lv.{d.get('unlock')} 해금")
        parts.append(f"레벨 {len(d.get('levels') or [])}단계")
    return " · ".join(parts)


def count_text(kind, rows):
    """목록 위 글: '스킨 18개 (서버 2 · 숨김 1 · 예약 1)'"""
    srv = sum(1 for r in rows if r.get("server"))
    hid = sum(1 for r in rows if r.get("hidden"))
    pend = sum(1 for r in rows if is_pending(r))
    extra = [f"서버 {srv}"] if srv else []
    if hid:
        extra.append(f"숨김 {hid}")
    if pend:
        extra.append(f"예약 {pend}")
    return f"{kind_name(kind)} {len(rows)}개" + (f" ({' · '.join(extra)})" if extra else "")


# ---------- 편집기 입력 칸 <-> 정보 ----------
def new_data(kind):
    """새 항목의 처음 값. 스킨 색은 기본 스킨 색"""
    if kind in C.UNSOLD:
        return {"name": ""}
    d = {"name": "", "price": 0}
    if kind in RENT_KINDS:
        d["rent_price"] = RENT_PRICE
    if kind in C.THUMB_KINDS:
        d["thumb_frame"] = C.THUMB_FRAME_DEFAULT
    if kind == "skin":
        base = C.bundled_item("skin", DEFAULT_SKIN) or {"data": {"colors": {}}}
        d["colors"] = dict(base["data"].get("colors") or {})
        d["price"] = 1000
    elif kind == "effect":
        d.update(price=1000, group=C.EFFECT_GROUPS[0], **DEFAULTS["effect"])
    elif kind == "font":
        d.update(price=1000, family="", **DEFAULTS["font"])
    elif kind == "crop":
        d.update({k: (list(map(list, v)) if k == "levels" else (list(v) if isinstance(v, list) else v))
                  for k, v in DEFAULTS["crop"].items()})
    return d


def _s(v):
    return "" if v is None else str(v)


def form_from_data(kind, data):
    """정보 -> 편집기 칸 값 (글자 칸은 str, fps·해금 레벨은 int, 배율은 float, 굵게는 bool)"""
    data = data or {}
    if kind in C.UNSOLD:                            # 테두리: 이름 칸만
        return {"name": _s(data.get("name"))}
    f = {"name": _s(data.get("name")), "price": _s(data.get("price", 0))}
    if kind in RENT_KINDS:
        f["rent_price"] = _s(data.get("rent_price", RENT_PRICE))
    if kind in C.THUMB_KINDS:
        tf = C._int(data.get("thumb_frame"))
        f["thumb_frame"] = tf if tf is not None and 1 <= tf <= C.THUMB_FRAME_MAX else C.THUMB_FRAME_DEFAULT
    if kind == "skin":
        colors = data.get("colors") or {}
        f["colors"] = {k: _s(colors.get(k) or "#000000").lower() for k in C.COLOR_KEYS}
    elif kind == "effect":
        fps = C._int(data.get("fps"))
        f["fps"] = fps if fps is not None else DEFAULTS["effect"]["fps"]
    elif kind == "font":
        f["family"] = _s(data.get("family"))
        f["pixel"] = _s(data.get("pixel"))
        scale = C._num(data.get("scale", 1.0))
        f["scale"] = scale if scale is not None else 1.0
        f["bold"] = bool(data.get("bold"))
    elif kind == "crop":
        unlock = C._int(data.get("unlock"))
        f["unlock"] = unlock if unlock is not None else 1
        steps = list(data.get("steps") or [])[:3]
        f["steps"] = [_s(x) for x in steps] + [""] * (3 - len(steps))
        f["levels"] = [[_s(a), _s(b)] for a, b in (x for x in data.get("levels") or [] if len(x) == 2)] or [["", "0"]]
    return f


def parse_int(s):
    """칸의 글자 -> 정수. 쉼표·밑줄·빈칸은 무시. 비면 None, 정수가 아니면 글자 그대로 (검사가 문제로 알려 줌)"""
    if isinstance(s, bool):
        return s
    if isinstance(s, int):
        return s
    t = str(s or "").replace(",", "").replace("_", "").strip()
    if not t:
        return None
    return int(t) if _INT_RE.match(t) else t


def data_from_form(kind, f):
    """편집기 칸 값 -> 정보 (검사 전, core.content.validate 에 넘김)"""
    if kind in C.UNSOLD:
        return {"name": (f.get("name") or "").strip()}
    d = {"name": (f.get("name") or "").strip(), "price": parse_int(f.get("price"))}
    if kind in RENT_KINDS:
        d["rent_price"] = parse_int(f.get("rent_price"))
    if kind in C.THUMB_KINDS:
        d["thumb_frame"] = parse_int(f.get("thumb_frame", C.THUMB_FRAME_DEFAULT))
    if kind == "skin":
        d["colors"] = {k: (f.get("colors") or {}).get(k, "").strip() for k in C.COLOR_KEYS}
    elif kind == "effect":
        d["fps"] = parse_int(f.get("fps"))
        d["group"] = C.EFFECT_GROUPS[0]
    elif kind == "font":
        d["family"] = (f.get("family") or "").strip()
        d["pixel"] = parse_int(f.get("pixel"))
        d["scale"] = f.get("scale", 1.0)
        d["bold"] = bool(f.get("bold"))
    elif kind == "crop":
        d["unlock"] = parse_int(f.get("unlock"))
        d["steps"] = [parse_int(x) for x in f.get("steps") or []]
        d["levels"] = [[parse_int(a), parse_int(b)] for a, b in f.get("levels") or []]
    return d


# ---------- 그림·글꼴 칸 ----------
def slot_state(path=None):
    """편집기의 칸 하나: path(지금 파일), new(새로 고른 파일), cleared(비우기), info(머리 정보), error(문제 글)"""
    return {"path": path, "new": None, "cleared": False, "info": None, "error": None}


def slot_file(st):
    """칸에 지금 들어 있는 파일 (새 파일 > 지금 파일, 비웠으면 None)"""
    if st.get("new"):
        return st["new"]
    if st.get("cleared"):
        return None
    return st.get("path")


def check_slot(kind, slot, path):
    """파일 하나를 칸에 넣어 봅니다: (머리 정보, 문제 글 또는 None)"""
    info = C.file_info(path)
    return info, C.check_file(kind, slot, info)


def slot_rule(kind, slot):
    """칸 아래 안내: 크기 규칙"""
    if kind == "font":
        return "TTF 또는 OTF 글꼴 파일"
    if kind == "crop":
        return f"PNG, 정사각형 {C.CROP_IMG_MIN}~{C.CROP_IMG_MAX}px"
    if kind == "frame" and slot == "thumb":
        return (f"PNG, 정사각형 {' 또는 '.join(str(n) for n in C.FRAME_THUMB_SIZES)}px. 도감에서 이 테두리를 보일 그림이에요 "
                f"({C.FRAME_THUMB}px로 보임). 비워 두면 테두리 그림을 줄여서 보여요.")
    if kind == "frame":
        return frame_rule()
    if slot == "normal":
        return sheet_rule(C.NORMAL_W, C.NORMAL_H)
    return sheet_rule(C.MINI_W, C.MINI_H)


def sheet_rule(w, h):
    """스킨·효과 시트 칸 안내: 프레임 크기와 이어 붙이는 순서 (이슈 #265: 여러 줄)"""
    return f"PNG, 프레임 {w}×{h}px를 가로로 이어 붙임 (길면 여러 줄, 빈칸 없이 왼쪽 위부터)"


def frame_rule():
    """테두리 그림 칸 아래 안내: 크기와 글자 자리 (이슈 #222)"""
    return (f"PNG, {C.FRAME_W}×{C.FRAME_H}px 또는 그 정수 배({C.FRAME_SCALE_MAX}배까지, 가로·세로 같은 배). 내 농장 카드에 맞춰 "
            f"늘여 그려요. 왼쪽 위 장식(왕관·칭호)은 위쪽 {C.FRAME_BAND}px 띠 안에, 테두리는 둘레 {C.FRAME_BORDER}px 안에 그려 주세요 "
            "(카드 글자는 그 아래·안쪽에 놓여요).")


def slot_title(kind, slot):
    need = "꼭 필요" if slot in C.REQUIRED.get(kind, ()) else "없어도 돼요"
    return f"{C.SLOT_NAMES[slot]} ({need})"


def slot_desc(kind, slot, info):
    """파일 정보 글: '2016×400px · 프레임 2개 · 120KB' / 'TTF · 300KB' / '32×32px · 2KB'"""
    if not info or not info.get("format"):
        return ""
    size = size_text(info.get("bytes"))
    if kind == "font":
        return f"{str(info['format']).upper()} · {size}"
    parts = [f"{info.get('w')}×{info.get('h')}px"]
    n = C.frames_of(kind, slot, info)
    if n:
        parts.append(f"프레임 {n}개")
    parts.append(size)
    return " · ".join(parts)


def can_clear(kind, slot):
    """[비우기]를 보일지: 꼭 있어야 하는 칸이 아닐 때만 (스킨 배경 그림)"""
    return slot not in C.REQUIRED.get(kind, ())


def files_to_send(kind, row, slots):
    """ServerContentStore.save 의 files: {칸: 올릴 파일 경로 또는 None(서버의 그 칸 비우기)}.
    - 새로 고른 파일은 올림. 서버에 있는 항목에서 비운 칸은 None.
    - 서버에 아직 없는 내장 항목은 그대로 둔 칸의 내장 파일도 올림 (처음 올릴 때 그림째, 계획 문서와 같음)."""
    on_server = bool(row and row.get("server"))
    out = {}
    for slot in C.SLOTS[kind]:
        st = slots.get(slot) or slot_state()
        if st.get("new"):
            out[slot] = st["new"]
        elif st.get("cleared"):
            if on_server:
                out[slot] = None
        elif not on_server and st.get("path"):
            out[slot] = st["path"]
    return out


# ---------- 검사 ----------
def check(kind, iid, form, slots, new, others=()):
    """저장 전 검사: (정리한 정보, 문제 글 목록). 문제 글이 비면 저장할 수 있음.
    iid: 코드값, new: 새 항목인지 (코드값 모양·겹침 확인), others: 이 항목을 뺀 목록 줄들 (코드값·작물 이름 겹침)"""
    errors = []
    id_ok = True
    others = list(others or ())
    if new:
        bad = C.check_id(iid)
        if bad:
            errors.append(bad)
            id_ok = False
        elif iid in {r["id"] for r in others}:
            errors.append(ID_TAKEN)
            id_ok = False
    clean, errs = C.validate(kind, data_from_form(kind, form), id=iid if id_ok else None)
    errors.extend(errs)
    if kind == "crop" and not errs and clean["name"] in {r["data"].get("name") for r in others}:
        errors.append(f"'{clean['name']}' 은 이미 다른 작물이 쓰는 이름이에요")
    present = []
    for slot in C.SLOTS[kind]:
        st = slots.get(slot) or slot_state()
        if st.get("error"):
            errors.append(st["error"])
        elif slot_file(st):
            present.append(slot)
    if id_ok:
        errors.extend(f"{C.SLOT_NAMES[s]}{josa(C.SLOT_NAMES[s], '을', '를')} 넣어 주세요"
                      for s in C.missing_slots(kind, iid, present) if not (slots.get(s) or {}).get("error"))
    return clean, list(dict.fromkeys(errors))           # 같은 글은 한 번만


def errors_text(errors, limit=MAX_SHOWN_ERRORS):
    """편집기 아래 문제 글 (처음 몇 줄 + 나머지 수)"""
    errors = list(errors or [])
    if not errors:
        return ""
    shown = "\n".join(f"· {e}" for e in errors[:limit])
    return shown + (f"\n· 그 밖에 {len(errors) - limit}개" if len(errors) > limit else "")


def save_state(errors, busy=False):
    """[저장] 버튼: (켤지, 까닭)"""
    if busy:
        return False, "서버와 주고받는 중이에요"
    if errors:
        return False, "고칠 곳이 있어요"
    return True, ""


def hide_state(kind, row):
    """[숨기기] / [다시 보이기] 버튼: (글자, 켤지, 켤 수 없는 까닭). row: 목록 줄 (새 항목이면 None)"""
    if row is None:
        return HIDE_TEXT, False, HIDE_AFTER_SAVE
    if row.get("hidden"):
        return SHOW_TEXT, True, ""
    err = C.hide_error(kind, row["id"], row.get("data"))
    return HIDE_TEXT, err is None, err or ""


def price_confirm(row, clean):
    """있던 항목의 가격을 바꾸면 한 번 묻는 글, 아니면 None"""
    if row is None:
        return None
    old, new = row["data"].get("price"), clean.get("price")
    if old == new:
        return None
    return (f"'{row_title(row)}' 가격을 {price_text(old)}에서 {price_text(new)}(으)로 바꿀까요?\n"
            "이미 산 사람에게는 영향이 없어요.")


def hide_confirm(row):
    name = row_title(row)
    return (f"'{name}'{josa(name, '을', '를')} 숨길까요?\n상점에서 빠져요. 이미 가진 사람은 계속 쓸 수 있고, "
            f"나중에 [{SHOW_TEXT}]로 되돌릴 수 있어요.")


def editor_title(kind, row):
    if row is None:
        return f"새 {kind_name(kind)}"
    return f"{kind_name(kind)} 고치기 · {row['id']}"


def error_lines(err):
    """서버 일 오류 -> 화면에 보일 문제 글 목록"""
    if isinstance(err, ContentInvalidError):
        return list(err.errors)
    if isinstance(err, ContentPermissionError):
        return [PERMISSION]
    if isinstance(err, OnlineError):
        return [str(err) or "하지 못했어요"]
    return [f"알 수 없는 문제가 생겼어요 ({err.__class__.__name__})"]


def font_preview_spec(family, pixel, scale, bold, size=12):
    """미리보기 글꼴 (family, 단위, 크기, 굵게): ui/theme/style.font_spec 과 같은 규칙"""
    px = C._int(parse_int(pixel)) if not isinstance(pixel, int) else pixel
    if px and C.PIXEL_RANGE[0] <= px <= C.PIXEL_RANGE[1]:
        return family, "px", max(px, int(round(size * 4 / 3 / px)) * px), False
    try:
        scale = float(scale)
    except (TypeError, ValueError):
        scale = 1.0
    return family, "pt", max(1, int(round(size * scale))), bool(bold)
