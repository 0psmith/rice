"""오락실 창에 보일 글자 계산 (Qt 없음, 순수 함수)."""
from ssalmeok.core.fmt import fmt

_MODE_MESSAGES = {
    "local": "로그인하면 주간 순위에 올라가요",
    "offline": "서버에 연결되지 않아 이번 판은 순위에 올라가지 않아요",
    "helper": "주 기기에서 하면 보석을 받아요",
    "rejected": "이번 판은 기록으로 인정되지 않았어요",
}


def _score(n):
    return f"{fmt(n)}점"


def today_text(given, cap):
    """오늘 받은 보석 / 하루 상한."""
    return f"오늘 받은 보석 {fmt(given)} / {fmt(cap)}"


def card_lines(game, best):
    """게임 카드 글자: (이름, 설명, 이번 주 최고)."""
    best_text = f"이번 주 최고 {_score(best)}" if best else "이번 주 기록 없음"
    return game["name"], game["desc"], best_text


def result_lines(res):
    """판이 끝난 뒤 결과 글자 목록."""
    gems = int(res.get("gems") or 0)
    lines = [_score(res["score"]),
             f"보석 {fmt(gems)}개를 받았어요" if gems > 0 else "받은 보석이 없어요"]
    mode = res.get("mode")
    if mode == "server":
        lines.append(f"이번 주 {fmt(res['rank'])}등 · 내 최고 {_score(res['best'])}")
    elif mode == "short":
        lines.append(f"{int(res.get('min_seconds', 10))}초보다 짧은 판은 보석이 없어요")
    elif mode in _MODE_MESSAGES:
        lines.append(_MODE_MESSAGES[mode])
    if res.get("capped"):
        lines.append("오늘 받을 수 있는 보석을 다 받았어요")
    return lines


def board_rows(board):
    """순위표 줄: (등수, 닉네임, 점수 글자, 나인지)."""
    return [(r["rank"], r["nickname"], _score(r["score"]), bool(r.get("me")))
            for r in board.get("top") or []]


def last_text(board):
    """지난 주 1등 한 줄."""
    last = board.get("last")
    if not last:
        return "지난 주 기록이 없어요"
    return f"지난 주 1등: {last['nickname']} · {_score(last['score'])}"


def bonus_text(game_name, gems):
    """지난 주 1등 보너스 안내."""
    return f"지난 주 '{game_name}' 1등! 보석 {fmt(gems)}개를 받았어요"
