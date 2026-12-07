"""오락실 창·우편함 창에 보일 글자 계산 (Qt 없음, 순수 함수)."""
import datetime

from ssalmeok.core.arcade import KST
from ssalmeok.core.balance.arcade import BONUS_KEYS, DEFAULT_CONFIG
from ssalmeok.view.mail import granted_text, items_text
from ssalmeok.view.wrap import break_long

PODIUM = 3                  # 명예의 전당에 보이는 등수 (주간 보상을 받는 등수)
_MODE_MESSAGES = {
    "local": "로그인하면 주간 순위와 일일 퀘스트에 들어가요",
    "offline": "서버에 연결되지 않아 이번 판은 기록되지 않았어요",
    "rejected": "이번 판은 기록으로 인정되지 않았어요",
}
QUEST_TYPE = "arcade"       # 일일 퀘스트 '오락실 3회 완료'의 종류 (core/balance/quests.py)


def _n(v):
    """전체 숫자를 쉼표와 함께 (줄여 쓰지 않음)."""
    return f"{int(v):,}"


def _score(n):
    return f"{_n(n)}점"


def card_lines(game, best):
    """게임 카드 글자: (이름, 설명, 이번 주 최고)."""
    best_text = f"이번 주 최고 {_score(best)}" if best else "이번 주 기록 없음"
    return game["name"], game["desc"], best_text


def result_lines(res):
    """판이 끝난 뒤 결과 글자 목록: 점수, 그다음 순위·안내 줄 (판 보석은 없음, 이슈 #162)."""
    lines = [_score(res["score"])]
    mode = res.get("mode")
    if mode in ("server", "short"):
        best = _score(res.get("best") or res["score"])
        if res.get("rank"):
            lines.append(f"이번 주 {_n(res['rank'])}등 · 내 최고 {best}")
        else:                               # 순위 공개를 껐거나 순위에서 빠진 사람: 서버가 등수를 주지 않음
            lines.append(f"이번 주 내 최고 {best}")
        if mode == "short":
            lines.append(f"{int(res.get('min_seconds', 10))}초보다 짧은 판은 일일 퀘스트에 들어가지 않아요")
    elif mode in _MODE_MESSAGES:
        lines.append(_MODE_MESSAGES[mode])
    return lines


def quest_target(cfg):
    """일일 퀘스트 설정(core.quest.clean_config 모양)에서 '오락실 n회 완료'의 목표 판 수 (숨겼거나 없으면 0)"""
    for line in (cfg or {}).get("daily") or []:
        if line.get("type") == QUEST_TYPE and not line.get("hidden"):
            return int(line.get("target") or 0)
    return 0


def quest_text(runs, target):
    """결과 화면의 일일 퀘스트 한 줄: '오늘 오락실 2 / 3판 (일일 퀘스트)'. 서버가 판 수를 주지 않았거나(None) 퀘스트가 없으면 ''"""
    if runs is None or target <= 0:
        return ""
    return f"오늘 오락실 {_n(min(int(runs), target))} / {_n(target)}판 (일일 퀘스트)"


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


def bonus_text(game_name, gems, rank=1):
    """주간 보상을 받았을 때 안내."""
    return f"지난 주 '{game_name}' {rank}등! 보석 {_n(gems)}개를 받았어요"


# ----- 우편함 -----
def mail_text(game_name, n):
    """받을 우편이 새로 왔을 때 안내 (상단 우편함 버튼 말풍선의 첫 줄, 오락실 창 안내 카드).
    하나면 게임 이름으로, 여럿이면 개수로 (game_name 은 None 이어도 됨)"""
    if n == 1 and game_name:
        return f"'{game_name}' 주간 보상이 왔어요"
    return f"주간 보상 우편이 {_n(n)}개 왔어요"


MAIL_BUBBLE_HINT = "눌러서 우편함 열기"      # 상단 우편함 버튼 말풍선 둘째 줄 (이슈 #101)
MAIL_BUBBLE_MS = 5000                         # 말풍선이 떠 있는 시간 (마우스를 올려 두면 그동안은 그대로)


def mail_bubble(text):
    """새 우편 말풍선 (첫 줄, 둘째 줄). text: ArcadeService.mail_arrived 의 안내 글 (mail_text / post_text)"""
    return text, MAIL_BUBBLE_HINT


def mail_badge(n):
    """우클릭 메뉴 글자: 받을 우편이 있으면 개수"""
    return f"우편함 ({_n(n)})" if n > 0 else "우편함"


def mail_button(logged_in, n):
    """기본 화면 상단 우편함 버튼 (이슈 #100): (보일지, 빨간 점을 붙일지, 말풍선).
    우편함은 로그인해야 쓰므로 로그인했을 때만 보이고(우클릭 메뉴 '우편함'과 같음), 받을 우편(n)이 있으면 점."""
    if not logged_in:
        return False, False, "우편함"
    return True, n > 0, mail_badge(n)


def _md(d):
    return f"{d.month}월 {d.day}일"


def mail_row(row, game_name, claimed):
    """우편 한 줄 (제목, 설명, 상태). row 는 net.arcade.clean_inbox 모양, claimed 는 받았는지 (서버 또는 이 농장 기준).
    상태는 받지 않았으면 "", 받았으면 "받음 · 12월 7일" (받은 때를 모르면 "받음")."""
    title = f"'{game_name}' {row.get('rank') or 1}등"
    gems = f"보석 {_n(row.get('gems') or 0)}개"
    try:
        start = datetime.date.fromisoformat(row.get("week") or "")
        desc = f"{_md(start)} ~ {_md(start + datetime.timedelta(days=6))} · {gems}"
    except (TypeError, ValueError):
        desc = gems
    return title, desc, _claimed_state(row) if claimed else ""


def _claimed_state(row):
    """'받음 · 12월 7일' (받은 때를 모르면 '받음': 이 컴퓨터가 먼저 받고 서버에 아직 알리지 못함)"""
    at = row.get("claimed_at")
    return f"받음 · {_md(datetime.datetime.fromtimestamp(at, KST))}" if at is not None else "받음"


# ----- 운영 우편 (관리자가 보낸 보석·코인·글, 이슈 #69) -----
EXPIRED = "기한 지남"


def sender_text(sender):
    """보낸 이 글: '보낸 이: SYSTEM' (서버가 보낸 우편). 관리자가 보낸 우편(sender 없음)은 빈 글자"""
    return f"보낸 이: {sender}" if sender else ""


def reward_text(gems, coins):
    """보상 글: '보석 30 · 코인 1,000' (0 인 것은 빼고, 둘 다 0 이면 빈 글자)"""
    parts = [f"보석 {_n(gems)}" if gems else "", f"코인 {_n(coins)}" if coins else ""]
    return " · ".join(p for p in parts if p)


def expiry_text(at):
    """기한 글: '12월 13일 23:59까지' (한국 시각)"""
    d = datetime.datetime.fromtimestamp(at, KST)
    return f"{_md(d)} {d:%H:%M}까지"


def ops_mail_row(row, claimed, expired, game=None):
    """운영 우편 한 줄 (제목, 설명, 상태). 설명은 내용, 그 아래 줄에 보상과 기한 ('보석 30 · 코인 1,000 · 12월 13일 23:59까지'),
    물건이 있으면 그 아래 줄에 물건 ('스킨: 벚꽃 · 동물: 핫도그 ×2', view/mail.py). game 을 주고 아직 받지 않았으면 지금 받을 수
    없는 물건에 까닭 ('(이미 가짐)'). 서버가 보낸 우편(환영 우편 등)이면 맨 아래 줄에 '보낸 이: SYSTEM'.
    상태는 받았으면 '받음 · 12월 7일', 받지 않았는데 기한이 지났으면 '기한 지남', 아니면 ''"""
    tail = " · ".join(t for t in (reward_text(row.get("gems") or 0, row.get("coins") or 0),
                                  expiry_text(row["expires_at"]) if row.get("expires_at") is not None else "") if t)
    things = items_text(row.get("items"), None if claimed or expired else game)
    desc = "\n".join(t for t in ((row.get("body") or "").strip(), tail, things, sender_text(row.get("sender"))) if t)
    state = _claimed_state(row) if claimed else (EXPIRED if expired else "")
    return break_long(row.get("title") or ""), break_long(desc), state       # 띄어쓰기 없는 긴 제목도 줄을 바꿈


def claim_label(row):
    """받기 버튼 글자: 보상(보석·코인·물건)이 있으면 '받기', 글만 있는 우편이면 '확인'"""
    return "받기" if (row.get("gems") or row.get("coins") or row.get("items")) else "확인"


def ops_bonus_text(title, gems, coins, results=()):
    """운영 우편을 받았을 때 안내: "'점검 보상' 우편을 받았어요: 보석 30 · 코인 1,000 · 스킨: 벚꽃 (이미 가짐)"
    results: 물건 받은 결과 (Game.grant, view/mail.py 의 granted_text)"""
    parts = [t for t in (reward_text(gems, coins), granted_text(results)) if t]
    return break_long(f"'{title}' 우편을 받았어요: {' · '.join(parts)}")


def post_text(title, n):
    """운영 우편이 섞인 새 우편이 왔을 때 안내. 운영 우편 하나면 제목으로, 아니면 개수로 (title 은 None 이어도 됨)"""
    if n == 1 and title:
        return break_long(f"'{title}' 우편이 왔어요")
    return f"우편이 {_n(n)}개 왔어요"


# ----- 명예의 전당 -----
def countdown_text(seconds):
    """정산(이번 주가 끝나는 때)까지 남은 시간. 분은 내림, 1분 아래와 지난 뒤는 '곧 정산돼요'"""
    m = int(seconds) // 60
    if m < 1:
        return "곧 정산돼요"
    d, rest = divmod(m, 24 * 60)
    h, m = divmod(rest, 60)
    if d:
        return f"정산까지 {d}일 {h}시간 {m}분"
    if h:
        return f"정산까지 {h}시간 {m}분"
    return f"정산까지 {m}분"


def rules_text(cfg):
    """목록 안내 한 줄: 주간 1~3등 보상은 게임마다 따로 (서버 설정 값), 끝낸 판은 일일 퀘스트 판 수에 들어감
    '주간 1~3등 보상(보석 50·30·15)은 게임마다 따로예요 · 끝낸 판은 일일 퀘스트에 들어가요'"""
    prizes = "·".join(_n(cfg.get(k, DEFAULT_CONFIG[k])) for k in BONUS_KEYS)
    return f"주간 1~3등 보상(보석 {prizes})은 게임마다 따로예요 · 끝낸 판은 일일 퀘스트에 들어가요"


def podium_rows(board, nickname=None):
    """이번 주 1~3등 줄 (board_rows 와 같은 모양): 지금 순위대로면 보상을 받을 사람들"""
    return [r for r in board_rows(board, nickname) if r[0] <= PODIUM]


def last_podium_rows(board):
    """지난 주 정산 때의 1~3등 줄: (등수, 닉네임, 점수 글자, 받은 보석 글자(0이면 ""))"""
    return [(p["rank"], p["nickname"], _score(p["score"]), f"보석 {_n(p['gems'])}" if p.get("gems") else "")
            for p in board.get("last_podium") or []]
