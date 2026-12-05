"""오락실 창에 보일 글자 계산 (Qt 없음, 순수 함수)."""
_MODE_MESSAGES = {
    "local": "로그인하면 주간 순위에 올라가요",
    "offline": "서버에 연결되지 않아 이번 판은 순위에 올라가지 않아요",
    "helper": "주 기기에서 하면 보석을 받아요",
    "rejected": "이번 판은 기록으로 인정되지 않았어요",
}


def _n(v):
    """전체 숫자를 쉼표와 함께 (줄여 쓰지 않음)."""
    return f"{int(v):,}"


def _score(n):
    return f"{_n(n)}점"


def today_text(given, cap):
    """오늘(그 게임으로) 받은 보석 / 하루 상한."""
    return f"오늘 보석 {_n(given)} / {_n(cap)}"


def card_lines(game, best):
    """게임 카드 글자: (이름, 설명, 이번 주 최고)."""
    best_text = f"이번 주 최고 {_score(best)}" if best else "이번 주 기록 없음"
    return game["name"], game["desc"], best_text


def result_lines(res):
    """판이 끝난 뒤 결과 글자 목록."""
    gems = int(res.get("gems") or 0)
    lines = [_score(res["score"]),
             f"보석 {_n(gems)}개를 받았어요" if gems > 0 else "받은 보석이 없어요"]
    mode = res.get("mode")
    if mode == "server":
        best = _score(res.get("best") or res["score"])
        if res.get("rank"):
            lines.append(f"이번 주 {_n(res['rank'])}등 · 내 최고 {best}")
        else:                               # 순위 공개를 껐거나 순위에서 빠진 사람: 서버가 등수를 주지 않음
            lines.append(f"이번 주 내 최고 {best}")
    elif mode == "short":
        lines.append(f"{int(res.get('min_seconds', 10))}초보다 짧은 판은 보석이 없어요")
    elif mode in _MODE_MESSAGES:
        lines.append(_MODE_MESSAGES[mode])
    if res.get("capped"):
        lines.append("오늘 받을 수 있는 보석을 다 받았어요")
    return lines


def board_rows(board, nickname=None):
    """순위표 줄: (등수, 닉네임, 점수 글자, 나인지).
    net.arcade.clean_board 의 줄에는 '나' 표시가 없으므로, 줄의 등수가 board["me"]["rank"] 와 같고 닉네임이 nickname 과 같으면
    내 줄로 봅니다 (동점이라 등수가 같은 다른 사람 줄은 강조하지 않게). 줄에 "me" 가 참이면 그대로 내 줄."""
    me = board.get("me") or {}
    my_rank = me.get("rank")

    def mine(r):
        return bool(r.get("me")) or (bool(nickname) and my_rank is not None
                                     and r["rank"] == my_rank and r["nickname"] == nickname)
    return [(r["rank"], r["nickname"], _score(r["score"]), mine(r)) for r in board.get("top") or []]


def last_text(board):
    """지난 주 1등 한 줄."""
    last = board.get("last")
    if not last:
        return "지난 주 기록이 없어요"
    return f"지난 주 1등: {last['nickname']} · {_score(last['score'])}"


def bonus_text(game_name, gems):
    """지난 주 1등 보너스 안내."""
    return f"지난 주 '{game_name}' 1등! 보석 {_n(gems)}개를 받았어요"
