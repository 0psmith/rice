"""쌀먹 - 관리 창(ui/windows/admin.py)에 보일 글자와 줄 계산 (Qt 없음).
탭 세 개: 배율 / 시즌 / 매크로 의심. 서버 일은 net/admin.py, 설계는 docs/plans/2026-12-04-관리자-기능.md.
매크로 기준 숫자(초당·하루 몇 번)는 여기에도 쓰지 않습니다 (표시된 까닭의 이름만)."""
from ssalmeok.net.admin import RATE_DEFAULT, RATE_KEYS, RATE_MAX, RATE_MIN, SEASON_NAME_MAX
from ssalmeok.view.online import TAMPER_REASONS, day_text, when_text

NOT_ADMIN = "관리자만 쓸 수 있어요."
NOT_ADMIN_DESC = "관리 창은 관리자나 주인 계정으로 로그인했을 때만 쓸 수 있어요."

# ----- 배율 -----
RATE_ROWS = (("exp", "경험치", "레벨이 오르는 속도"),
             ("grow", "작물 자라는 속도", "다 자라는 데 드는 키 입력"),
             ("coin", "수확 코인", "수확할 때 받는 코인"),
             ("gem", "클릭 보석 확률", "클릭할 때 보석이 나올 확률"))
RATE_STEP = 0.1
RATE_DECIMALS = 2                       # 입력 칸의 소수 자리 (서버와 같이 둘째 자리까지)
BIG_RATE = 3                            # 이보다 큰 배율이 있으면 적용 전에 한 번 더 물음
RATES_HEAD = "배율"
RATES_DESC = "1이 기본이에요. 0.1부터 10까지 정할 수 있어요. 총 타자 수(순위·매크로 기준)는 배율과 상관없어요."
RATES_DONE = "적용했어요. 켜 있는 앱에는 최대 30분 안에, 새로 켜는 앱에는 바로 적용돼요."
RATES_SAME = "바뀐 값이 없어요."
BIG_CONFIRM = "정말 적용할까요? 모든 사람의 게임에 바로 영향을 줘요."
RESET_TEXT = "기본값(1)"
APPLY_TEXT = "적용"


def rate_text(v):
    """배율 글자: 1 -> '×1', 1.5 -> '×1.5', 1.25 -> '×1.25'"""
    try:
        v = round(float(v), 2)
    except (TypeError, ValueError):
        return "×?"
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return f"×{s}"


def rate_desc(key):
    """배율 줄의 설명: '레벨이 오르는 속도'"""
    return next((d for k, _, d in RATE_ROWS if k == key), "")


def server_rate_text(server):
    """배율 줄의 서버 값: '지금 서버 ×1' (모르면 '')"""
    return "" if server is None else f"지금 서버 {rate_text(server)}"


def clamp_rate(v):
    """입력 칸 값을 0.1 ~ 10 안으로 (모르는 값이면 1)"""
    try:
        v = float(v)
    except (TypeError, ValueError):
        return RATE_DEFAULT
    if v != v:                          # NaN
        return RATE_DEFAULT
    return min(max(v, RATE_MIN), RATE_MAX)


def changed_rates(values, base):
    """보낼 배율: values(입력 칸) 중 base(창을 열 때 받은 값을 칸에 넣은 값)와 다른 것만 {키: 소수 둘째 자리}.
    base 를 모르는 키는 보냄"""
    out = {}
    for k in RATE_KEYS:
        if k not in values:
            continue
        v = round(clamp_rate(values[k]), 2)
        b = (base or {}).get(k)
        if b is None or abs(round(float(b), 2) - v) > 1e-9:
            out[k] = v
    return out


def needs_confirm(rates):
    """보낼 배율 중 BIG_RATE 보다 큰 것이 있으면 True (한 번 더 물음)"""
    return any(float(v) > BIG_RATE for v in (rates or {}).values())


def rates_summary(rates):
    """'경험치 ×2 · 작물 자라는 속도 ×1 · 수확 코인 ×1 · 클릭 보석 확률 ×1'"""
    rates = rates or {}
    return " · ".join(f"{name} {rate_text(rates.get(k, RATE_DEFAULT))}" for k, name, _ in RATE_ROWS)


# ----- 시즌 -----
SEASON_HEAD = "지금 시즌"
SEASON_UNKNOWN = "지금 시즌을 불러오지 못했어요."
SEASON_START = "새 시즌 시작"
SEASON_NEW = "새 시즌"
SEASON_NEW_TITLE = "순위를 처음부터 다시"
SEASON_DIALOG_TITLE = "새 시즌 시작"
SEASON_NAME_LABEL = "새 시즌 이름"
SEASON_NAME_HINT = "예: 겨울 시즌"
SEASON_CONFIRM_LABEL = "확인을 위해 시즌 이름을 한 번 더 입력해 주세요"
SEASON_WARN = ("모든 사람의 레벨·코인·작물·총 타자 수가 처음으로 돌아가요. 동물·스킨·글꼴·효과·보석은 그대로예요. "
               "지난 시즌 기록은 서버에 보관돼요. 되돌릴 수 없어요.")
SEASON_DESC = "새 시즌을 시작하면 순위가 처음부터 다시 시작돼요. 로그인하지 않은 사람과 인터넷이 없는 곳의 앱은 바뀌지 않아요."


def version_line(version):
    """'이 버전보다 낮은 앱은 기록을 올리지 못하게 돼요: v2.8.0'"""
    return f"이 버전보다 낮은 앱은 기록을 올리지 못하게 돼요: v{version}"


def season_ready(name, confirm):
    """[새 시즌 시작] 버튼을 켤지: 이름이 비어 있지 않고 40자 이하이며 두 칸이 같음 (앞뒤 빈칸은 뺌)"""
    nm = (name or "").strip()
    return 1 <= len(nm) <= SEASON_NAME_MAX and (confirm or "").strip() == nm


def season_lines(season):
    """지금 시즌 카드 (제목, 설명): ('시즌 1', '11월 1일 시작 · 시즌 번호 1'). 모르면 (SEASON_UNKNOWN, '')"""
    if not season:
        return SEASON_UNKNOWN, ""
    start = season.get("start_day")
    when = f"{day_text(start)} 시작 · " if start else ""
    return season.get("name") or f"시즌 {season.get('id')}", f"{when}시즌 번호 {season.get('id')}"


def season_done(result):
    """새 시즌 시작 결과 글"""
    result = result or {}
    return (f"'{result.get('name') or ''}' 시즌을 시작했어요. "
            f"지난 시즌 기록 {int(result.get('archived') or 0):,}개를 서버에 보관했어요.")


# ----- 매크로 의심 -----
REASON_NAMES = {"speed": "너무 빠름", "day": "하루에 너무 많음", "first": "처음부터 큰 기록", "level": "레벨이 맞지 않음",
                "debug": "디버그 기능 사용", "edited": "저장 파일 변경"}
OLD_REASON = "예전 표시"
FLAG_HEAD = "매크로 의심으로 표시된 사람"
FLAG_DESC = "풀면 전체 순위에 다시 나오고, 오늘 하루 기록도 새로 세요."
FLAG_EMPTY = "매크로 의심으로 표시된 사람이 없어요."
FLAG_FAILED = "목록을 불러오지 못했어요."
FLAG_AGAIN_NOTE = "이 사람이 표시를 남긴 농장을 그대로 쓰면 다음에 올릴 때 다시 표시돼요."
CLEAR_TEXT = "풀기"


def reason_name(reason):
    """서버 flag_reason -> 한국어 (없으면 '예전 표시', 모르는 값은 그대로)"""
    if not reason:
        return OLD_REASON
    return REASON_NAMES.get(reason, str(reason))


def flag_row(r):
    """의심 목록 한 줄의 글: (닉네임, 'Lv. 12 · 총 12,345회 · 너무 빠름', '마지막으로 올린 때: 12월 4일 13:05', 덧붙임 안내)"""
    reason = r.get("flag_reason")
    return (r.get("nickname") or "?",
            f"Lv. {int(r.get('level') or 1)} · 총 {int(r.get('total') or 0):,}회 · {reason_name(reason)}",
            f"마지막으로 올린 때: {when_text(r.get('updated_at'))}",
            FLAG_AGAIN_NOTE if reason in TAMPER_REASONS else "")


def clear_confirm(r):
    """[풀기] 확인 상자 글"""
    text = f"{r.get('nickname') or '이 사람'}님의 매크로 의심 표시를 풀까요? ({reason_name(r.get('flag_reason'))})"
    if r.get("flag_reason") in TAMPER_REASONS:
        text += "\n" + FLAG_AGAIN_NOTE
    return text


def cleared_text(nickname):
    return f"{nickname or '그 사람'}님의 표시를 풀었어요."
