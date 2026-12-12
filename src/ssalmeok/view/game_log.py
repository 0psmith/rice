"""쌀먹 - 관리 창 '기록' 탭(ui/windows/admin.py)에 보일 글자와 줄 계산 (Qt 없음, 이슈 #71).
자료 모양은 net/game_log.py 의 clean_log (admin_game_log 를 정리한 것)이고, 시각은 epoch 초입니다.
한 줄은 (제목, 내용, 꼬리) 세 줄: 제목은 일의 종류와 핵심 값, 내용은 자세한 값(뽑은 결과, 우편 물건별 결과, 바뀌기 전후), 꼬리는 일어난 때·기기·앱 버전."""
from ssalmeok.view.gacha import animal_name
from ssalmeok.view.online import when_text
from ssalmeok.view.wrap import break_long

LOG_HEAD = "플레이 기록"
LOG_DESC = ("닉네임으로 그 사람의 최근 기록(뽑기·구매·판매·우편·오락실 보석·기록이 통째로 바뀐 일)을 서버에서 봐요. 로그인해서 한 일만 남고, "
            "오프라인에서 한 일은 다시 연결된 뒤에 보이고, 이 기능이 들어간 앱 버전부터 남아요. 기록은 앱이 알려 준 것이라 서버가 농장을 "
            "확인한 값은 아니에요.")
LOG_NICK = "닉네임"
LOG_NICK_HINT = "예: 쌀먹이"
LOG_KIND = "종류"
LOG_ALL = "모두"
LOG_VIEW = "보기"
LOG_LOADING = "불러오는 중..."
LOG_START = "닉네임을 쓰고 [보기]를 눌러 주세요."
LOG_EMPTY = "남은 기록이 없어요."
LOG_FAILED = "기록을 불러오지 못했어요."
LATE_SECONDS = 5 * 60           # 한 때와 서버에 닿은 때가 이만큼 넘게 다르면 '늦게 도착'으로 보임 (오프라인 뒤 보낸 줄)

# 종류 이름 (net/game_log.py 의 ALL_KINDS 순서). 관리 창 종류 고르기가 이 순서로 보임
KIND_NAMES = {
    "gacha": "뽑기", "buy": "구매", "sell": "판매", "exchange": "중복 교환", "mail": "우편 받기", "arcade": "오락실 보석",
    "sync": "서버 기록 받음", "season": "전체 초기화", "import": "불러오기", "reset": "기록 초기화", "revert": "저장 파일 되돌림",
    "debug": "디버그", "quest": "퀘스트 보상",
}
KIND_CHOICES = [("", LOG_ALL)] + list(KIND_NAMES.items())     # [(종류 코드, 이름)] 맨 앞은 모든 종류

ITEM_NAMES = {
    "crop": "작물", "level": "레벨업", "auto": "자동 수확", "basket": "바구니 칸", "skin": "스킨", "effect": "효과", "font": "글꼴",
    "boost": "작물 부스트", "lboost": "레벨 부스터", "slot": "동물 칸", "walk_slot": "걷는 동물 칸", "nickname": "닉네임 바꾸기",
}
WHY_NAMES = {"owned": "이미 가짐", "max": "최대", "unknown": "모르는 물건", "retired": "받을 수 없음"}


def device_text(r):
    """기기 이름 (모르면 기기 번호 앞 8글자, 그것도 없으면 '기기 모름') + 앱 버전"""
    name = r.get("device_name") or (r.get("device_id") or "")[:8] or "기기 모름"
    v = r.get("app_version")
    return f"{name} (v{v})" if v else name


def _n(v):
    return f"{v:,}" if isinstance(v, int) and not isinstance(v, bool) else str(v)


def results_text(results):
    """뽑은 결과 한 줄: 동물은 뽑은 순서대로 '고양이 (새)' / '고양이 (중복, 3마리째)', 코인·보석은 합쳐 '코인 7번 합계 35,000' / '보석 1개'"""
    parts = []
    coins = gems = n_coin = n_gem = 0
    for e in results or []:
        if not isinstance(e, dict):
            continue
        if e.get("kind") == "animal":
            parts.append(f"{animal_name(e.get('id', ''))} ({'중복, ' + str(e.get('n')) + '마리째' if e.get('dup') or (e.get('n') or 0) > 1 else '새'})")
        elif e.get("kind") == "coin":
            coins += e.get("n") or 0
            n_coin += 1
        elif e.get("kind") == "gem":
            gems += e.get("n") or 0
            n_gem += 1
    if n_coin:
        parts.append(f"코인 {n_coin}번 합계 {coins:,}")
    if n_gem:
        parts.append(f"보석 {n_gem}번 합계 {gems:,}")
    return " · ".join(parts) or "결과 없음"


def snap_text(s):
    """기록 요약 (core 의 Controller._snap): 'Lv 12 · 보석 30 · 코인 1,200 · 동물 5종 7마리 · 바구니 40'"""
    if not isinstance(s, dict):
        return "모름"
    bits = []
    for key, fmt in (("lv", "Lv {}"), ("gems", "보석 {}"), ("coins", "코인 {}"), ("animals", "동물 {}종"), ("pets", "{}마리"),
                     ("basket", "바구니 {}"), ("season", "초기화 번호 {}")):
        if key in s and isinstance(s[key], (int, float)):
            bits.append(fmt.format(_n(s[key])))
    return " · ".join(bits) or "모름"


def _pair(v):
    """[이전, 이후] -> '30 -> 20' (모양이 다르면 '')"""
    if isinstance(v, list) and len(v) == 2:
        return f"{_n(v[0])} -> {_n(v[1])}"
    return ""


def _names(ids):
    return ", ".join(animal_name(i) if isinstance(i, str) else str(i) for i in ids or [])


def _gacha(d):
    batch = int(d.get("batch") or 0)
    head = f"뽑기 {batch}연속" if batch > 1 else "뽑기 1회"
    return f"{head} · 보석 {int(d.get('cost') or 0):,} 씀", break_long(results_text(d.get("results")))


def _buy(d):
    item = d.get("item")
    name = ITEM_NAMES.get(item, str(item or "물건"))
    if d.get("id"):
        name = f"{name} {d['id']}"
    if d.get("term") == "rent":                 # 스킨·효과 기간제/영구 (이슈 #159, 이 칸이 없으면 예전 기록: 영구)
        name = f"{name} (기간제 {int(d.get('days') or 0)}일)" if d.get("days") else f"{name} (기간제)"
    elif d.get("term") == "perm":
        name = f"{name} (영구)"
    cur = "보석" if d.get("cur") == "gem" else "코인"
    return f"구매 · {name} · {cur} {_n(d.get('price', 0))} 씀", f"코인 {_pair(d.get('coins'))} · 보석 {_pair(d.get('gems'))}"


def _sell(d):
    return (f"판매 · {d.get('crop', '작물')} {_n(d.get('count', 0))}개 · 코인 +{_n(d.get('coins', 0))}",
            f"코인 {_pair(d.get('bal'))}")


def _exchange(d):
    return (f"중복 동물 교환 · {_n(d.get('dups', 0))}마리 · 보석 +{_n(d.get('gems', 0))}",
            f"보석 {_pair(d.get('gems_bal'))} · 동물 수 {_pair(d.get('pets'))}")


def _items_text(items):
    out = []
    for it in items or []:
        if not isinstance(it, dict):
            continue
        name = animal_name(it["id"]) if it.get("kind") == "animal" and isinstance(it.get("id"), str) else f"{it.get('kind', '?')} {it.get('id', '')}".strip()
        got, n = it.get("got"), it.get("n")
        out.append(f"{name} {n}개 중 {got}개 받음" + (f" ({WHY_NAMES.get(it.get('why'), it.get('why'))})" if it.get("why") else ""))
    return " · ".join(out)


def _mail(d):
    bits = [f"보석 {_n(d.get('gems', 0))}" if d.get("gems") else "", f"코인 {_n(d.get('coins', 0))}" if d.get("coins") else ""]
    head = f"우편 받기 #{d.get('id', '?')} · " + (" · ".join(b for b in bits if b) or "물건만")
    detail = " · ".join(x for x in (_items_text(d.get("items")), f"보석 {_pair(d.get('gems_bal'))}", f"코인 {_pair(d.get('coins_bal'))}") if x)
    return head, break_long(detail)


def _arcade(d):
    if "run" in d:
        return f"오락실 판 보석 · {d.get('run')} · +{_n(d.get('gems', 0))}", f"보석 {_pair(d.get('gems_bal'))}"
    return f"오락실 주간 보상 #{d.get('id', '?')} · 보석 +{_n(d.get('gems', 0))}", f"보석 {_pair(d.get('gems_bal'))}"


def _quest(d):
    """퀘스트 보상 받기 {"grant", "gems", "daily": [id], "ach": {id: [이전 upto, 새 upto]}, "gems_bal": [이전, 이후]
    [, "items": [{"kind", "id", "n", "got", "why"}]]} (물건은 도전과제 물건 보상, 이슈 #224)"""
    daily = [str(x) for x in d.get("daily") or []]
    ach = d.get("ach") if isinstance(d.get("ach"), dict) else {}
    bits = ([f"일일 {', '.join(daily)}"] if daily else []) +         [f"도전과제 {k} {v[0]:,}→{v[1]:,}" if isinstance(v, list) and len(v) == 2 else f"도전과제 {k}" for k, v in ach.items()]
    items = _items_text(d.get("items"))
    detail = " · ".join(bits + ([items] if items else []) + [f"보석 {_pair(d.get('gems_bal'))}"])
    head = f"퀘스트 보상 #{d.get('grant', '?')} · 보석 +{_n(d.get('gems', 0))}" + (" · 물건" if items else "")
    return head, break_long(detail)


def _change(d, label):
    detail = f"이전 {snap_text(d.get('before'))} -> 이후 {snap_text(d.get('after'))}"
    lost, new = d.get("pets_lost"), d.get("pets_new")
    if lost:
        detail += f" · 줄거나 없어진 동물: {_names(lost)}"
    if new:
        detail += f" · 새로 생긴 동물: {_names(new)}"
    if d.get("truncated"):
        detail += " · (자세한 값은 길어서 줄임)"
    return label, break_long(detail)


def _revert(d):
    why = "바뀐 파일을 쓰는 중" if d.get("why") == "edited_used" else "앱 밖에서 바뀐 파일을 정상 기록으로 되돌림"
    return f"저장 파일 {why}", f"이후 {snap_text(d.get('after'))}"


def _debug(d):
    extra = " · ".join(f"{k} {v}" for k, v in d.items() if k not in ("act", "before"))
    return f"디버그 · {d.get('act', '?')}" + (f" · {extra}" if extra else ""), f"이전 {snap_text(d.get('before'))}"


def row_lines(r):
    """기록 한 줄 -> (제목, 내용, 꼬리). 꼬리는 '12월 6일 14:00 · 사무실 PC (v2.9.1)'. 서버에 닿은 때가 한 때보다 LATE_SECONDS 넘게 늦으면
    '서버에는 12월 6일 14:30에 도착'을 끼워 넣음"""
    d = r.get("data") if isinstance(r.get("data"), dict) else {}
    kind = r.get("kind")
    try:
        if kind == "gacha":
            title, detail = _gacha(d)
        elif kind == "buy":
            title, detail = _buy(d)
        elif kind == "sell":
            title, detail = _sell(d)
        elif kind == "exchange":
            title, detail = _exchange(d)
        elif kind == "mail":
            title, detail = _mail(d)
        elif kind == "arcade":
            title, detail = _arcade(d)
        elif kind in ("sync", "season", "import", "reset"):
            title, detail = _change(d, {"sync": "서버 기록을 받아 이 컴퓨터 기록이 바뀜", "season": "관리자 전체 초기화",
                                       "import": "파일에서 불러옴", "reset": "기록 초기화"}[kind])
        elif kind == "revert":
            title, detail = _revert(d)
        elif kind == "debug":
            title, detail = _debug(d)
        elif kind == "quest":
            title, detail = _quest(d)
        else:
            title, detail = KIND_NAMES.get(kind, str(kind)), ""
    except Exception:
        title, detail = KIND_NAMES.get(kind, str(kind)), "(값을 읽지 못함)"
    tail = [when_text(r.get("at")), device_text(r)]
    at, made = r.get("created_at"), r.get("at")
    if at is not None and made is not None and at - made > LATE_SECONDS:
        tail.insert(1, f"서버에는 {when_text(at)}에 도착")
    return title, detail, " · ".join(tail)


def summary_text(rows):
    """맨 위 한 줄: '30건 · 뽑기 5 · 구매 3 · 판매 2' (종류 순서대로, 줄이 없으면 '')"""
    if not rows:
        return ""
    counts = {}
    for r in rows:
        counts[r["kind"]] = counts.get(r["kind"], 0) + 1
    return f"{len(rows):,}건 · " + " · ".join(f"{KIND_NAMES[k]} {counts[k]:,}" for k in KIND_NAMES if k in counts)
