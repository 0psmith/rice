"""쌀먹 - 닉네임 자동완성의 규칙 (Qt 없음). 권한 창·친구 찾기·관리 창 운영 우편 받는 사람 칸이 같이 씁니다.
화면(ui/widgets/nickname.py)은 이 모듈이 정한 대로만 움직입니다.
- 언제 찾을지: 잠깐 기다린(DELAY_MS) 뒤, 앞뒤 공백을 뺀 글이 1자 이상일 때 (should_search)
- 여러 이름을 쉼표·줄바꿈으로 적는 칸(운영 우편): 커서가 있는 곳의 이름 하나만 자동완성합니다 (current_token).
  이름 안의 공백은 이름의 일부입니다 ('관리 이자'). 고르면 그 이름만 바꾸고 ', '를 붙입니다 (apply_pick).
- 목록 한 줄의 글: '닉네임 · 관리자' (item_text). 칸에는 닉네임만 넣습니다."""
import re

from ssalmeok.view.online import ROLE_NAMES, known_role, role_name

DELAY_MS = 300                  # 마지막 글자를 친 뒤 찾기까지 기다리는 시간
MIN_CHARS = 1                   # 공백을 뺀 이만큼 쳐야 찾음
MAX_ROWS = 20                   # 서버가 주는 가장 많은 줄 (find_profiles)
SHOWN_ROWS = 6                  # 목록이 한 번에 보이는 줄 (넘으면 스크롤)
SEP = ", "                      # 여러 이름 사이에 붙이는 글
_DELIMS = ",\n\r"               # 이름을 나누는 글자 (net.mail.parse_names 와 같음)
_BLANK = " \t　"


def should_search(text):
    """칸의 글(또는 지금 치는 이름)로 서버에 물어볼지"""
    return len(str(text or "").strip()) >= MIN_CHARS


def query_of(text):
    """서버에 보낼 검색어: 앞뒤 공백을 뺀 글"""
    return str(text or "").strip()


def current_token(text, cursor):
    """커서가 있는 이름의 자리: (시작, 끝, 앞뒤 공백을 뺀 이름). 시작·끝은 text 안의 위치이고 끝은 구분 글자 앞.
    구분 글자는 쉼표·줄바꿈. 커서가 밖이면 글 안으로 맞춥니다."""
    text = str(text or "")
    cursor = max(0, min(int(cursor), len(text)))
    start = 0
    for i in range(cursor - 1, -1, -1):
        if text[i] in _DELIMS:
            start = i + 1
            break
    end = len(text)
    for i in range(cursor, len(text)):
        if text[i] in _DELIMS:
            end = i
            break
    return start, end, text[start:end].strip(_BLANK)


def apply_pick(text, cursor, nickname):
    """고른 닉네임을 커서가 있던 이름 자리에 넣은 (새 글, 새 커서). 앞의 공백은 두고 이름만 바꿉니다.
    그 이름이 글 끝이면 ', '를 붙이고 커서를 그 뒤에 둡니다. 뒤에 이름이 더 있으면(구분 글자가 이미 있음) 붙이지 않습니다.
    쉼표 바로 뒤에 붙여 쳤으면(a,관) 보기 좋게 공백 하나를 넣습니다."""
    text = str(text or "")
    start, end, _ = current_token(text, cursor)
    raw = text[start:end]
    lead = raw[:len(raw) - len(raw.lstrip(_BLANK))]
    if not lead and start > 0 and text[start - 1] == ",":
        lead = " "
    new = lead + nickname
    tail = text[end:]
    if not tail:
        new += SEP
    out = text[:start] + new + tail
    return out, start + len(new)


def taken_names(text, cursor):
    """이미 적어 둔 다른 이름들 (소문자). 지금 치는 이름은 뺍니다. 목록에서 이미 넣은 사람을 빼는 데 씁니다."""
    text = str(text or "")
    start, end, _ = current_token(text, cursor)
    rest = text[:start] + "," + text[end:]
    return {n.strip(_BLANK).lower() for n in re.split(r"[,\n\r]+", rest) if n.strip(_BLANK)}


def visible_rows(rows, query, taken=()):
    """서버가 준 줄에서 보일 줄: 닉네임이 있는 것만, 이미 적은 이름은 빼고, 딱 하나 남았는데 그게 지금 친 글 그대로면
    (다 쳤으니) 보이지 않음. 서버가 준 순서 그대로, 최대 MAX_ROWS."""
    taken = {str(t).lower() for t in taken}
    out = []
    for r in rows or []:
        if not isinstance(r, dict) or not isinstance(r.get("nickname"), str) or not r["nickname"]:
            continue
        if r["nickname"].lower() in taken:
            continue
        out.append(r)
    out = out[:MAX_ROWS]
    if len(out) == 1 and out[0]["nickname"] == query_of(query):
        return []
    return out


def item_text(row, extra=""):
    """목록 한 줄의 글. extra(예: '친구')가 있으면 그것, 없으면 관리자·주인일 때 그 권한을 '닉네임 · 관리자'로 붙입니다."""
    name = row.get("nickname") or ""
    if extra:
        return f"{name} · {extra}"
    role = known_role(row.get("role"))
    if role in ROLE_NAMES and role != "user":
        return f"{name} · {role_name(role)}"
    return name
