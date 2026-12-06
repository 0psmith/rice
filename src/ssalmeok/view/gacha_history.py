"""쌀먹 - 뽑기 창 '이력' 탭(ui/windows/gacha.py)에 보일 글자 계산 (Qt 없음, 이슈 #110).
자료는 net/game_log.py 의 gacha_history 결과 {"source", "rows", "more", "why"} 이고, 줄 하나는 {"at"(epoch 초), "device_id",
"device_name", "data": gacha data {"batch", "cost", "results": [{"kind": animal/coin/gem, "id"(동물만), "n", "dup"(동물만)}]}} 입니다.
동물의 n 은 뽑은 뒤 가진 마릿수이고, 코인·보석의 n 은 받은 수입니다. 시각은 이 컴퓨터 시간대로 보입니다."""
from ssalmeok.view.gacha import animal_name
from ssalmeok.view.online import when_text

HIST_LOADING = "이력을 불러오는 중..."
HIST_EMPTY = "아직 뽑은 기록이 없어요."
HIST_MORE = "더 보기"
HIST_MORE_LOADING = "불러오는 중..."
HIST_MORE_FAILED = "더 불러오지 못했어요. 잠시 뒤 다시 눌러 주세요."
HIST_REFRESH = "새로 고침"

SOURCE_SERVER = "서버 기록"
SOURCE_LOCAL = "이 컴퓨터 기록"
# 이 컴퓨터 기록을 쓰는 까닭 (net.game_log.gacha_history 의 why)
WHY_TEXT = {
    "login": "로그인하면 이 계정의 서버 기록을 보여 줘요",
    "offline": "서버에 닿지 않아 이 컴퓨터에 남은 기록을 보여 줘요",
    "old": "이 컴퓨터에서 뽑은 최근 기록이에요",
}
SERVER_NOTE = "로그인해서 뽑은 기록이에요 (다른 기기에서 뽑은 것도 보여요)"


def source_lines(res):
    """맨 위 작은 줄: (출처 이름, 설명). res 는 gacha_history 결과"""
    if (res or {}).get("source") == "server":
        return SOURCE_SERVER, SERVER_NOTE
    return SOURCE_LOCAL, WHY_TEXT.get((res or {}).get("why"), WHY_TEXT["old"])


def batch_text(n):
    """'1회' / '10연속'"""
    return "1회" if n == 1 else f"{n}연속"


def _int(v):
    return v if isinstance(v, int) and not isinstance(v, bool) else 0


def result_text(e):
    """결과 한 칸 글자와 새 동물인지: ('고양이 (새 동물)', True) / ('고양이 (중복, 3마리째)', False) / ('코인 +1,234', False)
    모르는 모양이면 ('', False)"""
    if not isinstance(e, dict):
        return "", False
    kind, n = e.get("kind"), _int(e.get("n"))
    if kind == "animal":
        name = animal_name(e.get("id") or "")
        if e.get("dup") is True or n > 1:
            return f"{name} (중복, {n:,}마리째)" if n > 1 else f"{name} (중복)", False
        return f"{name} (새 동물)", True
    if kind == "coin":
        return f"코인 +{n:,}", False
    if kind == "gem":
        return f"보석 +{n:,}", False
    return "", False


def entry_lines(row, my_device=""):
    """이력 한 줄의 글자: {"head": '12월 6일 14:03 · 10연속 · 보석 50', "summary": 큰 글자 한 줄, "total": 받은 코인·보석 합 또는 '',
    "items": [(결과 글자, 새 동물인지)] 뽑은 순서 (1회면 []: summary 가 그 결과), "new": 새 동물이 있는지,
    "device": 다른 기기에서 뽑았으면 '노트북에서 뽑음' 아니면 ''}.
    my_device: 이 기기 번호 (서버 기록에서 다른 기기 줄을 알아보려고. 비면 기기를 적지 않음)"""
    d = row.get("data") if isinstance(row.get("data"), dict) else {}
    results = [e for e in d.get("results") or [] if isinstance(e, dict)] if isinstance(d.get("results"), list) else []
    batch = _int(d.get("batch")) or len(results) or 1
    head = f"{when_text(row.get('at'))} · {batch_text(batch)} · 보석 {_int(d.get('cost')):,}"
    items = [t for t in (result_text(e) for e in results) if t[0]]
    new = any(is_new for _, is_new in items)
    dev = row.get("device_id") or ""
    device = ""
    if my_device and dev and dev != my_device:
        device = f"{row.get('device_name') or '다른 기기'}에서 뽑음"
    if len(items) <= 1:
        summary = items[0][0] if items else "결과 없음"
        return {"head": head, "summary": summary, "total": "", "items": [], "new": new, "device": device}
    n_new = sum(1 for _, is_new in items if is_new)
    n_dup = sum(1 for e in results if e.get("kind") == "animal") - n_new
    n_coin = sum(1 for e in results if e.get("kind") == "coin")
    n_gem = sum(1 for e in results if e.get("kind") == "gem")
    parts = [f"{t} {n}" for n, t in ((n_new, "새 동물"), (n_dup, "중복"), (n_coin, "코인"), (n_gem, "보석")) if n]
    coins = sum(_int(e.get("n")) for e in results if e.get("kind") == "coin")
    gems = sum(_int(e.get("n")) for e in results if e.get("kind") == "gem")
    total = " · ".join(t for t in ((f"코인 +{coins:,}" if n_coin else ""), (f"보석 +{gems:,}" if n_gem else "")) if t)
    return {"head": head, "summary": " · ".join(parts) or "결과 없음", "total": total, "items": items, "new": new, "device": device}


def more_visible(shown, rows, more):
    """[더 보기] 버튼을 보일지: 아직 안 보인 줄이 있거나 서버에 다음 쪽이 있으면"""
    return shown < len(rows) or bool(more)
