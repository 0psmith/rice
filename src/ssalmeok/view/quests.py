"""쌀먹 - 퀘스트 창 글자 (Qt 없음). 창은 ui/windows/quests.py, 받기는 ui/quest.py, 진행도 규칙은 core/quest.py (이슈 #160·#161).
줄 한 줄은 (id, 제목, 보상 글, 상태): 제목은 '로그인하기 (0/1)'·'동물 모으기(2) (10/20)', 보상 글은 '보석 1개'.
상태: READY(받을 수 있음: [수령]) / WAIT(아직: [수령]을 흐리게) / CLAIMED(오늘 받음) / DONE(도전과제를 끝까지 받음) /
LOGIN(로그인하지 않음: 다 했으면 [로그인]).
도전과제 보상 물건(이슈 #224)은 보상 글에 운영 우편 물건 글자로 붙습니다: '보석 5개 · 동물: 날다람쥐', 보석이 0 이면 '동물: 날다람쥐'.
1회성 과제는 단계 번호 없이 '대표동물 등록해보기 (0/1)'.
세트 도전과제(이슈 #262)는 '무릉도원 모으기 (6/9)', 아래에 모을 것 요약 '배경 2 · 효과 2 · 동물 5', [아이템 보기]를 누르면 아이템마다 그림과 가졌는지."""
from ssalmeok.view.mail import item_name, item_text

READY, WAIT, CLAIMED, DONE, LOGIN = "ready", "wait", "claimed", "done", "login"

CLAIM = "수령"
CLAIM_ALL = "모두 받기"
CLAIMED_TEXT = "받음"
DONE_TEXT = "완료"
LOGIN_BUTTON = "로그인"
BUSY = "받는 중…"

LOGIN_HINT = "로그인하면 보상을 받을 수 있어요. 진행도는 로그인하지 않아도 보여요."
LOADING = "받은 기록을 불러오는 중이에요…"
MISSING = "서버에 아직 퀘스트 기능이 없어요. 진행도만 볼 수 있어요."
HELPER = "같이 치는 기기에서는 받을 수 없어요. 주 기기에서 받아 주세요."
NOT_SYNCED = "기록을 서버와 맞춘 뒤에 받을 수 있어요. 잠시 뒤 다시 눌러 주세요."
UPLOAD_FAILED = "기록을 서버에 올리지 못해서 받지 않았어요. 인터넷 연결을 확인하고 다시 눌러 주세요."
SAVE_FIRST_FAILED = "기록을 저장하지 못해서 받지 않았어요. 잠시 뒤 다시 눌러 주세요."
SAVE_FAILED = "보석을 넣었지만 아직 저장하지 못했어요. 잠시 뒤 저절로 다시 저장해요."
DAY_CHANGED = "날짜가 바뀌었어요. 오늘 퀘스트를 다시 확인해 주세요."
NOTHING = "지금 받을 보상이 없어요."
DONE_NO_GEMS = "받았어요."
RESTORED = "지난번에 받던 보상을 마저 넣었어요."
WEEKLY_SOON = "주간 퀘스트는 준비 중이에요."
EMPTY = "지금은 퀘스트가 없어요."
DAILY_HINT = "일일 퀘스트는 매일 0시(한국 시간)에 새로 시작해요."
ACH_HINT = "도전과제는 [수령]마다 한 단계씩 받고, [모두 받기]는 쌓인 단계를 한꺼번에 받아요."

# 세트 도전과제
SET_OPEN, SET_CLOSE = "아이템 보기", "접기"
SET_KINDS = {"skin": "배경", "effect": "효과", "animal": "동물", "frame": "테두리"}     # 요약에 보일 이름과 차례
SET_WHERE = {"skin": "상점에서 살 수 있어요", "effect": "상점에서 살 수 있어요", "animal": "뽑기에서 나와요",
             "frame": "도전과제·우편 보상이에요"}                                      # 아직 없는 아이템의 말풍선

WHY_TEXT = {"not_done": "아직 다 하지 않음", "claimed": "이미 받음", "hidden": "닫힌 퀘스트", "unknown": "없어진 퀘스트"}


def num(n):
    return f"{int(n):,}"


def gems_text(n):
    return f"보석 {num(n)}개"


def reward_text(gems, items=()):
    """보상 글: '보석 5개', '보석 5개 · 동물: 날다람쥐', 보석이 0 이고 물건이 있으면 '동물: 날다람쥐'"""
    parts = [gems_text(gems)] if gems or not items else []
    return " · ".join(parts + [item_text(it) for it in items or ()])


def bonus_text(gems, items=()):
    """받은 결과 안내 ('보석 5개를 받았어요!', 물건이 있으면 '보상을 받았어요! 보석 5개 · 동물: 날다람쥐')"""
    if not items:
        return f"보석 {num(gems)}개를 받았어요!"
    return f"보상을 받았어요! {reward_text(gems, items)}"


def refused_text(refused):
    """quest_claim 의 refused [{id, why}] -> '2개는 받지 못했어요 (이미 받음)' (없으면 '')"""
    if not refused:
        return ""
    whys = []
    for r in refused:
        w = WHY_TEXT.get(r.get("why"), WHY_TEXT["unknown"])
        if w not in whys:
            whys.append(w)
    return f"{len(refused)}개는 받지 못했어요 ({', '.join(whys)})."


def daily_line(row, logged_in=True):
    """일일 한 줄 (core.quest.daily_rows 의 줄) -> (id, 제목, 보상 글, 상태)"""
    title = f"{row['name']} ({num(row['progress'])}/{num(row['target'])})"
    if row["claimed"]:
        state = CLAIMED
    elif not logged_in:
        state = LOGIN if row["progress"] >= row["target"] else WAIT
    else:
        state = READY if row["ready"] else WAIT
    return (row["id"], title, gems_text(row["gems"]), state)


# 한 번만 받아도 진행도를 보이는 종류 (이슈 #256: 목표 타자 수)
PROGRESS_SHOWN = ("keys_reach",)


def ach_line(row, per_gems, logged_in=True):
    """도전과제 한 줄 (core.quest.ach_rows 의 줄, per_gems: 한 단계 보석) -> (id, 제목, 보상 글, 상태).
    제목 '동물 모으기(2) (10/20)': 괄호 안 숫자는 다음에 받을 단계, 뒤는 (진행도/그 단계 문턱). 끝까지 받았으면 '자동 수확을 구매함 (완료)'.
    보상 글은 한 단계 보석([수령]은 한 번에 한 단계, 이슈 #207)과 물건. 받을 단계가 둘 이상 쌓였으면 '보석 10개 · 받을 단계 3'.
    한 번만 받는 과제(최대 단계 1: 1회성 과제와 자동 수확·바구니 꽉 채움)는 숫자 없이 이름만: '대표동물 등록해보기' (이슈 #256).
    목표 타자 수(keys_reach)만 진행도를 목표에서 멈춰 보임"""
    items = row.get("items") or ()
    if row.get("type") == "set" and not row["done"]:        # 세트: 모은 수 / 필요 수 (더 모아도 필요 수에서 멈춤)
        title = f"{row['name']} ({num(min(row['got'], row['count']))}/{num(row['count'])})"
        ready = row["ready"] > 0
        state = (READY if logged_in else LOGIN) if ready else WAIT
        return (row["id"], title, reward_text(per_gems, items), state)
    if row["done"]:
        return (row["id"], f"{row['name']} ({DONE_TEXT})", reward_text(per_gems, items), DONE)
    if row.get("type") in PROGRESS_SHOWN:           # 진행도가 의미 있는 1회성: 목표에서 멈춰 보임 '타자 950,914회 달성 (500,000/950,914)'
        title = f"{row['name']} ({num(min(row['progress'], row['next']))}/{num(row['next'])})"
    elif row.get("one_time") or row.get("max") == 1:
        title = row["name"]
    else:
        title = f"{row['name']}({row['stage']}) ({num(row['progress'])}/{num(row['next'])})"
    ready = row["ready"] > 0
    if not logged_in:
        state = LOGIN if ready else WAIT
    else:
        state = READY if ready else WAIT
    reward = reward_text(per_gems, items)
    if row["ready"] > 1:
        reward += f" · 받을 단계 {num(row['ready'])}"
    return (row["id"], title, reward, state)


def need_text(need, count=None):
    """세트의 모을 것 요약: '배경 2 · 효과 2 · 동물 5', 일부만 모으면 되면 ' 중 7개'"""
    parts = []
    for kind, name in SET_KINDS.items():
        n = sum(1 for it in need if it["kind"] == kind)
        if n:
            parts.append(f"{name} {num(n)}")
    text = " · ".join(parts)
    return text + (f" 중 {num(count)}개" if count is not None and count < len(need) else "")


def need_cell(it):
    """펼친 칸 하나 ({"kind", "id", "owned"}) -> (이름, 말풍선): '배경: 무릉도원(봄) · 가지고 있어요' / '… · 상점에서 살 수 있어요'"""
    name = item_name(it["kind"], it["id"])
    return name, f"{SET_KINDS[it['kind']]}: {name} · {'가지고 있어요' if it['owned'] else SET_WHERE[it['kind']]}"


def tab_counts(daily, ach, helping=False):
    """퀘스트 창 탭의 뱃지 수 (일일, 주간, 도전과제): 지금 [수령]할 수 있는 줄 수. 주간은 준비 중이라 0.
    같이 치는 기기에서는 받을 수 없으므로 모두 0 (대메뉴 빨간 점과 같음)"""
    return (0, 0, 0) if helping else (total_ready(daily), 0, total_ready(ach))


def total_ready(lines):
    """줄들 중 받을 수 있는 수"""
    return sum(1 for ln in lines if ln[3] == READY)
