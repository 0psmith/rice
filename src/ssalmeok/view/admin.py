"""쌀먹 - 관리 창(ui/windows/admin.py)에 보일 글자와 줄 계산 (Qt 없음).
탭: 배율 / 초기화 / 매크로 의심 / 적용 현황 / 오락실 / 공지 / 우편 / 기록 / 퀘스트. 서버 일은 net/admin.py (오락실 net/arcade.py, 우편 net/mail.py), 설계는 docs/plans/2026-12-04-관리자-기능.md,
docs/plans/2026-12-04-정책-예약-적용.md. 시각은 모두 epoch 초이고, 남은 시간은 서버 시각 추정값(net/policy.py)으로 셉니다.
매크로 기준 숫자(초당·하루 몇 번)는 여기에도 쓰지 않습니다 (표시된 까닭의 이름만)."""
import datetime
import math

from ssalmeok.core.arcade import GAME_BY_ID
from ssalmeok.core.balance.arcade import BONUS_KEYS, CONFIG_RANGES, GAME_RANGES
from ssalmeok.core.balance.gacha import GACHA_COIN_RATIO
from ssalmeok.core.balance.quests import ACH_STEPS, DAILY_TARGETS, GEMS_RANGE as QUEST_GEMS, LINES_MAX
from ssalmeok.core.balance.quests import MAX_RANGE as QUEST_MAX, NAME_MAX as QUEST_NAME_MAX
from ssalmeok.core.balance.quests import ONE_TIME_KINDS, QUEST_ITEM_KINDS, QUEST_ITEMS_MAX
from ssalmeok.core.balance.rates import DEFAULT_RATES, RATE_RANGES
from ssalmeok.core.content import KIND_NAMES
from ssalmeok.core.quest import config_problems
from ssalmeok.net.admin import (ADMIN_MESSAGES, LATE_SECONDS, RATE_DEFAULT, RATE_KEYS, RATE_MAX, RATE_MIN, RESET_PHRASE,
                                SOON_SECONDS)
from ssalmeok.net.mail import send_problems
from ssalmeok.view.online import TAMPER_REASONS, day_text, when_text
from ssalmeok.view import mail as M
from ssalmeok.view.mail import items_text
from ssalmeok.view.wrap import break_long

NOT_ADMIN = "관리자만 쓸 수 있어요."
NOT_ADMIN_DESC = "관리 창은 관리자나 주인 계정으로 로그인했을 때만 쓸 수 있어요."

# ----- 배율 -----
RATE_ROWS = (("exp", "경험치", "레벨이 오르는 속도"),
             ("grow", "작물 자라는 속도", "다 자라는 데 드는 키 입력"),
             ("coin", "수확 코인", "수확할 때 바구니에 담기는 값 (판매할 때가 아니라 수확할 때 곱함)"),
             ("gem", "클릭 보석 확률", "클릭할 때 보석이 나올 확률"),
             ("gacha_animal", "뽑기 동물 확률", "뽑기에서 동물이 나올 확률 (배수가 아니라 확률 그대로). 나머지는 코인 7 : 보석 1"),
             ("gacha_coin", "뽑기 코인", "뽑기에서 코인이 나왔을 때 받는 코인 = 1,000타 동안 버는 코인 × 1/3 × 이 배수"),
             ("gacha_cost", "뽑기 가격", "뽑기 1번에 드는 보석 (반올림, 1개보다 적어지지 않음)"))
PERCENT_KEYS = ("gacha_animal",)        # 입력 칸을 %로 보여 주는 칸 (서버에는 0.01 ~ 1 로 보냄)
RATE_STEP = 0.1
PERCENT_STEP = 1                        # % 칸은 1%씩
RATE_DECIMALS = 2                       # 입력 칸의 소수 자리 (서버와 같이 둘째 자리까지)
BIG_RATE = 3                            # 이보다 큰 배수가 있으면 적용 전에 한 번 더 물음
RATES_HEAD = "배율"
RATES_DESC = ("1이 기본이에요(뽑기 동물 확률은 20%). 배수는 0.1부터 10까지 정할 수 있어요. "
              "총 타자 수(순위·매크로 기준)는 배율과 상관없어요. [적용]하면 정한 시각에 켜 있는 모든 앱이 같이 바뀌어요.")
RATES_SAME = "바뀐 값이 없어요."
BIG_CONFIRM = "정말 적용할까요? 모든 사람의 게임에 큰 영향을 줘요."
RESET_TEXT = "기본값"
APPLY_TEXT = "적용"
NEXT_HEAD = "예약된 배율"
NEXT_NONE = "예약된 배율이 없어요. 지금 값을 고쳐 [적용]하면 예약돼요."
EDIT_FROM_NEXT = "칸에는 예약된 값이 들어 있어요. 다시 [적용]하면 이 예약 대신 새 예약 하나로 바뀌어요."

# ----- 적용 시각 (배율 탭과 콘텐츠 편집기가 같이 씀) -----
AT_HEAD = "적용 시각"
AT_SWITCH = "시각 직접 정하기"
AT_DEFAULT = "정하지 않으면 2분 뒤(분 단위로 올림)에 바뀌어요."
AT_DESC = "켜 있는 모든 앱이 이 시각에 같이 바뀌어요. 지금부터 2분 뒤부터 30일 안까지 정할 수 있어요."
AT_FORMAT = "yyyy-MM-dd HH:mm"          # 시각 입력 칸 모양 (Qt 글자)
AT_STEPS = ((-10 * 60, "-10분"), (10 * 60, "+10분"), (60 * 60, "+1시간"))
AT_START_MINUTES = 10                   # 시각을 처음 켤 때 넣어 두는 값: 지금부터 이만큼 뒤를 5분 단위로 올린 때


def left_text(secs):
    """남은 시간 글: '곧' / '3분 남음' / '1시간 5분 남음' / '2일 3시간 남음' (지났으면 '바뀌었어요')"""
    if secs is None:
        return ""
    if secs <= 0:
        return "바뀌었어요"
    mins = int(math.ceil(secs / 60.0))
    if secs < 60:
        return "곧"
    if mins < 60:
        return f"{mins}분 남음"
    hours, m = divmod(mins, 60)
    if hours < 24:
        return f"{hours}시간 {m}분 남음" if m else f"{hours}시간 남음"
    days, h = divmod(hours, 24)
    return f"{days}일 {h}시간 남음" if h else f"{days}일 남음"


def at_text(at, now):
    """예약 시각 글: '12월 4일 14:06 (3분 남음)'. 시각을 모르면 '모름'"""
    if at is None:
        return "모름"
    left = left_text(at - now) if now is not None else ""
    return f"{when_text(at)} ({left})" if left else when_text(at)


def at_problem(at, now):
    """고른 적용 시각의 문제 글 (없으면 None). 서버와 같은 규칙: 지금(서버 시각)부터 90초 뒤 ~ 30일 안"""
    if at is None or now is None:
        return None
    if at < now + SOON_SECONDS:
        return ADMIN_MESSAGES["policy_too_soon"]
    if at > now + LATE_SECONDS:
        return ADMIN_MESSAGES["policy_too_late"]
    return None


def start_at(now):
    """시각을 처음 켤 때 넣어 둘 값: 지금(이 컴퓨터 시계)부터 10분 뒤를 5분 단위로 올린 때 (초 단위 epoch)"""
    t = now + AT_START_MINUTES * 60
    step = 5 * 60
    return float(math.ceil(t / step) * step)


def rate_text(v, key=None):
    """배율 글자: 1 -> '×1', 1.5 -> '×1.5', 1.25 -> '×1.25'. 뽑기 동물 확률은 0.2 -> '20%'"""
    try:
        v = round(float(v), 2)
    except (TypeError, ValueError):
        return "?" if key in PERCENT_KEYS else "×?"
    if key in PERCENT_KEYS:
        return f"{round(v * 100, 2):g}%"
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return f"×{s}"


def rate_desc(key):
    """배율 줄의 설명: '레벨이 오르는 속도'"""
    return next((d for k, _, d in RATE_ROWS if k == key), "")


def gacha_coin_example(rate, coins):
    """뽑기 코인 칸 아래 미리보기: '내 농장이면 ×1 → 400코인 (333타 수입만큼)'. coins 는 Game.gacha_coins(rate)"""
    return f"내 농장이면 {rate_text(rate)} → {coins:,}코인 ({rate_keys_text(rate)})"


def rate_keys_text(rate):
    """배수를 '몇 타 동안 버는 코인'으로 (뽑기 코인 = 1,000타당 수입 x GACHA_COIN_RATIO x 배수, 레벨디자인 v3 에서 1/3):
    ×1 -> '333타 수입만큼', ×2.5 -> '833타 수입만큼', ×3 -> '1,000타 수입 그대로'"""
    keys = int(round(float(rate) * GACHA_COIN_RATIO * 1000))
    return "1,000타 수입 그대로" if keys == 1000 else f"{keys:,}타 수입만큼"


def rate_name(key):
    return next((n for k, n, _ in RATE_ROWS if k == key), key)


def default_of(key):
    return DEFAULT_RATES.get(key, RATE_DEFAULT)


def reset_text(key):
    """[기본값(1)] / [기본값(20%)]"""
    return f"{RESET_TEXT}({rate_text(default_of(key), key).lstrip('×')})"


def server_rate_text(server, key=None, nxt=None):
    """배율 줄의 서버 값: '지금 서버 ×1' / 예약이 있고 다르면 '지금 서버 ×1 → 예약 ×2' (모르면 '')"""
    if server is None:
        return ""
    text = f"지금 서버 {rate_text(server, key)}"
    if nxt is not None and abs(float(nxt) - float(server)) > 1e-9:
        text += f" → 예약 {rate_text(nxt, key)}"
    return text


def rate_range(key):
    return RATE_RANGES.get(key, (RATE_MIN, RATE_MAX))


def clamp_rate(v, key="exp"):
    """입력 칸 값을 그 칸의 범위 안으로 (배수 0.1 ~ 10, 뽑기 동물 확률 0.01 ~ 1, 모르는 값이면 기본값)"""
    try:
        v = float(v)
    except (TypeError, ValueError):
        return default_of(key)
    if v != v:                          # NaN
        return default_of(key)
    lo, hi = rate_range(key)
    return min(max(v, lo), hi)


def changed_rates(values, base):
    """보낼 배율: values(입력 칸) 중 base(창을 열 때 받은 값을 칸에 넣은 값)와 다른 것만 {키: 소수 둘째 자리}.
    base 를 모르는 키는 보냄"""
    out = {}
    for k in RATE_KEYS:
        if k not in values:
            continue
        v = round(clamp_rate(values[k], k), 2)
        b = (base or {}).get(k)
        if b is None or abs(round(float(b), 2) - v) > 1e-9:
            out[k] = v
    return out


def needs_confirm(rates):
    """보낼 배율 중 BIG_RATE 보다 큰 배수가 있으면 True (한 번 더 물음, 뽑기 동물 확률은 빼고)"""
    return any(float(v) > BIG_RATE for k, v in (rates or {}).items() if k not in PERCENT_KEYS)


def rates_summary(rates, keys=None):
    """'경험치 ×2 · 작물 자라는 속도 ×1 · ...' (keys 를 주면 그 칸만)"""
    rates = rates or {}
    return " · ".join(f"{name} {rate_text(rates.get(k, default_of(k)), k)}" for k, name, _ in RATE_ROWS
                      if keys is None or k in keys)


def next_lines(nxt, current, now):
    """예약 카드 (제목, 설명): ('12월 4일 14:06에 바뀌어요 (3분 남음)', '경험치 ×1 → ×2 · ...'). 예약이 없으면 (NEXT_NONE, '')"""
    if not nxt:
        return NEXT_NONE, ""
    cur = current or {}
    diff = [k for k in RATE_KEYS if abs(float(nxt["rates"].get(k, default_of(k))) -
                                       float(cur.get(k, default_of(k)))) > 1e-9]
    if diff:
        desc = " · ".join(f"{rate_name(k)} {rate_text(cur.get(k, default_of(k)), k)} → {rate_text(nxt['rates'][k], k)}"
                          for k in diff)
    else:
        desc = "지금과 같은 값이에요."
    return f"{when_text(nxt['at'])}에 바뀌어요 ({left_text(nxt['at'] - now)})", desc


def rates_done(at, now):
    """[적용] 결과 글"""
    if at is None:
        return "예약했어요. 2분 안에 켜 있는 모든 앱에서 같이 바뀌어요."
    return f"예약했어요. {at_text(at, now)}에 켜 있는 모든 앱에서 같이 바뀌어요."


# ----- 적용 현황 -----
STATUS_HEAD = "적용 현황"
STATUS_DESC = ("켜 있는 사람 = 15분 안에 알려 온 앱 (로그인한 앱만 알려요). 앱은 1분마다 정책 번호를 확인하고, "
               "바뀌었으면 새 정책을 받아요.")
STATUS_FAILED = "적용 현황을 불러오지 못했어요."
CONTENT_NEXT_HEAD = "예약 중인 콘텐츠"
CONTENT_NEXT_NONE = "예약 중인 콘텐츠가 없어요."
USERS_HEAD = "켜 있는 사람"
USERS_NONE = "지금 켜 있는 사람이 없어요."
NO_NICK = "(닉네임 없음)"


def status_lines(st):
    """적용 현황 맨 위 (제목, 설명): ('켜 있는 15명 중 12명이 최신 정책을 받았어요', '정책 번호 42')"""
    st = st or {}
    online, seen = int(st.get("online") or 0), int(st.get("seen") or 0)
    head = (f"켜 있는 {online:,}명 중 {seen:,}명이 최신 정책을 받았어요" if online
            else "지금 켜 있는 사람이 없어요")
    return head, f"정책 번호 {int(st.get('version') or 0):,}"


def content_next_line(c, now):
    """예약 중인 콘텐츠 한 줄: '스킨 aurora · 12월 4일 14:06 (3분 남음)'"""
    return f"{KIND_NAMES.get(c.get('kind'), c.get('kind'))} {c.get('id')} · {at_text(c.get('at'), now)}"


def user_row(u, version):
    """사람 한 줄 (이름, '앱 v2.9.0 · 정책 42 (최신)', '마지막으로 알린 때: 12월 4일 14:03')"""
    v = int(u.get("version") or 0)
    app = u.get("app_version")
    state = "최신" if v >= int(version or 0) else "예전"
    return (u.get("nickname") or NO_NICK,
            f"앱 {('v' + app) if app else '버전 모름'} · 정책 {v:,} ({state})",
            f"마지막으로 알린 때: {when_text(u.get('seen_at'))}")


# ----- 전체 초기화 (이슈 #219, docs/adr/0007-전체-초기화.md) -----
RESET_HEAD = "지금 초기화 번호"
RESET_UNKNOWN = "지금 초기화 번호를 불러오지 못했어요."
RESET_START = "전체 초기화"
RESET_NEW = "전체 초기화"
RESET_NEW_TITLE = "모든 사람의 기록을 새 계정처럼"
RESET_DIALOG_TITLE = "전체 초기화"
RESET_PHRASE_LABEL = f"확인을 위해 '{RESET_PHRASE}'를 그대로 입력해 주세요"
RESET_WARN = ("모든 사람의 농장이 새 농장으로 돌아가요: 레벨·코인·작물·보석·동물·스킨·효과·글꼴·평생 기록까지 모두 사라져요. "
              "순위·오락실 기록·퀘스트 받은 기록·대표·우편도 모두 지워지고, 환영 우편만 다시 보내요. "
              "계정·닉네임·권한·친구와 플레이 기록(관리용)은 남아요. 되돌릴 수 없어요.")
RESET_DESC = ("정식 출시처럼 모두가 처음부터 시작할 때 한 번 쓰는 기능이에요. 로그인한 앱은 다음 동기화 때 새 농장이 되고 "
              "안내를 한 번 보여 줘요. 로그인하지 않은 앱의 기록은 바뀌지 않아요.")


def version_line(version):
    """'이 버전보다 낮은 앱은 기록을 올리지 못하게 돼요: v2.8.0'"""
    return f"이 버전보다 낮은 앱은 기록을 올리지 못하게 돼요: v{version}"


def reset_ready(confirm):
    """[전체 초기화] 버튼을 켤지: 확인 문구를 그대로 입력함 (앞뒤 빈칸은 뺌)"""
    return (confirm or "").strip() == RESET_PHRASE


def reset_lines(season):
    """지금 초기화 번호 카드 (제목, 설명): ('초기화 번호 1', '11월 1일부터'). 모르면 (RESET_UNKNOWN, '')"""
    if not season:
        return RESET_UNKNOWN, ""
    start = season.get("start_day")
    return f"초기화 번호 {season.get('id')}", (f"{day_text(start)}부터" if start else "")


def reset_done(result):
    """전체 초기화 결과 글"""
    result = result or {}
    return (f"전체 초기화를 했어요 (초기화 번호 {result.get('season') or '?'}). "
            f"서버 기록 {int(result.get('saves') or 0):,}개를 새 농장으로 바꾸고, "
            f"초기화 전 기록 {int(result.get('archived') or 0):,}개를 서버에 보관했어요. "
            f"환영 우편을 {int(result.get('welcome') or 0):,}명에게 다시 보냈어요.")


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


# ----- 오락실 -----
ARCADE_HEAD = "오락실"
ARCADE_DESC = "미니게임의 주간 보상과 판 기준을 정해요. 바꾼 칸만 서버에 보내요."
ARCADE_NOTE = "서버는 새 숫자를 다음에 끝나는 판부터 적용하고, 켜 있는 앱은 1분 안에 새 숫자를 받아요."
ARCADE_SAME = "바뀐 값이 없어요."
ARCADE_DONE = "적용했어요. 다음에 끝나는 판부터 새 숫자로 계산돼요."
ARCADE_FAILED = "오락실 설정을 불러오지 못했어요."
ARCADE_ADV = "고급"
ARCADE_ADV_DESC = "게임마다 판이 정상인지 가리는 숫자예요. 잘 모르면 그대로 두세요."
ARCADE_TOP_HEAD = "이번 주 상위 10판"
ARCADE_TOP_DESC = ("오락실 순위처럼 사람마다 최고 판만 보여요. 수상한 판은 [무효]로 순위에서 뺄 수 있고, "
                   "그 사람의 다음 최고 판이 올라와요.")
ARCADE_TOP_DESC_ALL = "같은 사람의 판도 모두 점수 순으로 보여요. 수상한 판은 [무효]로 순위에서 뺄 수 있어요."
ARCADE_TOP_ALL = "모든 판 보기"                     # 켜면 같은 사람의 판도 모두 (점수 순 10판)
ARCADE_TOP_EMPTY = "이번 주에 순위에 오른 판이 아직 없어요."
ARCADE_TOP_FAILED = "상위 판을 불러오지 못했어요."
VOID_TEXT = "무효"
# 판마다 주던 보석의 칸(점수당 보석 gem_score·하루 상한 daily_cap)은 없앴습니다(이슈 #162). 서버도 그 칸을 받으면 무시합니다.
ARCADE_CONFIG_KEYS = ("weekly_bonus", "weekly_bonus_2", "weekly_bonus_3", "min_seconds")
ARCADE_ORDER = "보상은 1등 ≥ 2등 ≥ 3등이어야 해요."
ARCADE_RANGES = dict(CONFIG_RANGES)
# (키, 이름, 설명, 단위)
ARCADE_ROWS = (("weekly_bonus", "1등 보상", "매주 게임마다 1등에게 주는 보석이에요.", "개"),
               ("weekly_bonus_2", "2등 보상", "매주 2등에게 주는 보석이에요. 1등보다 많을 수 없어요.", "개"),
               ("weekly_bonus_3", "3등 보상", "매주 3등에게 주는 보석이에요. 2등보다 많을 수 없어요.", "개"),
               ("min_seconds", "최소 판 시간", "이 시간보다 짧게 끝난 판은 일일 퀘스트 '오락실' 판 수에 넣지 않아요.", "초"))
GAME_ROWS = {"word_rain": (("max_lps", "초당 최대 글자", "이보다 빠르게 친 판은 인정하지 않아요.", "글자"),
                           ("stage_words", "단계당 단어", "이만큼 단어를 없앨 때마다 한 단계씩 올라요.", "개")),
             "whack": (("max_cps", "초당 최대 클릭", "이보다 빠르게 누른 판은 인정하지 않아요.", "번"),),
             "night_farm": (("max_kps", "초당 최대 처치", "이보다 빠르게 잡은 판은 인정하지 않아요.", "마리"),),
             "day_field": (("swarm_kps", "초당 최대 처치", "이보다 빠르게 잡은 판은 인정하지 않아요.", "마리"),),
             "garden": (("max_dps", "초당 최대 놓기", "이보다 빠르게 놓은 판은 인정하지 않아요.", "개"),)}


def arcade_range(key):
    """칸의 (작은 값, 큰 값). key 는 'weekly_bonus' 또는 'word_rain.max_lps'"""
    if "." in key:
        return GAME_RANGES[key.split(".", 1)[1]]
    return ARCADE_RANGES[key]


def arcade_name(key):
    """칸 이름: 'weekly_bonus' -> '1등 보상', 'word_rain.max_lps' -> '단어 소나기 초당 최대 글자'"""
    if "." in key:
        gid, field = key.split(".", 1)
        game = (GAME_BY_ID.get(gid) or {}).get("name", gid)
        return f"{game} {next((n for k, n, _, _ in GAME_ROWS.get(gid, ()) if k == field), field)}"
    return next((n for k, n, _, _ in ARCADE_ROWS if k == key), key)


def arcade_unit(key):
    gid, _, field = key.rpartition(".")
    rows = GAME_ROWS.get(gid, ()) if gid else ARCADE_ROWS
    return next((u for k, _, _, u in rows if k == field), "")


def arcade_range_line(key):
    """입력 칸 아래 줄: '정할 수 있는 값: 0 ~ 1,000개'"""
    lo, hi = arcade_range(key)
    return f"정할 수 있는 값: {lo:,} ~ {hi:,}{arcade_unit(key)}"


def arcade_keys(advanced=True):
    """입력 칸 키 차례: 공통 칸, (advanced 면) 게임마다 'id.칸'"""
    keys = list(ARCADE_CONFIG_KEYS)
    if advanced:
        keys += [f"{gid}.{k}" for gid, rows in GAME_ROWS.items() for k, *_ in rows]
    return keys


def arcade_values(cfg):
    """서버 설정(core.arcade.clean_config 모양) -> 입력 칸 값 {키: 정수}"""
    cfg = cfg or {}
    out = {k: cfg[k] for k in ARCADE_CONFIG_KEYS if k in cfg}
    for gid, fields in (cfg.get("games") or {}).items():
        out.update({f"{gid}.{k}": v for k, v in fields.items()})
    return out


def arcade_changed(values, base):
    """보낼 설정: values(입력 칸) 중 base 와 다른 것만, 서버 모양으로 {키: 값, "games": {게임: {칸: 값}}}.
    서버는 준 칸만 바꾸고 나머지는 그대로 두므로 바뀌지 않은 칸은 보내지 않습니다. base 를 모르는 키는 보냄"""
    out = {}
    for key in arcade_keys():
        if key not in values:
            continue
        if key in (base or {}) and base[key] == values[key]:
            continue
        if "." in key:
            gid, field = key.split(".", 1)
            out.setdefault("games", {}).setdefault(gid, {})[field] = values[key]
        else:
            out[key] = values[key]
    return out


def _whole_number(v):
    """정수로 읽을 수 있는 숫자인지 (참/거짓, 글자, NaN, 소수는 아님)"""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return False
    return math.isfinite(v) and v == int(v)


def _range_problem(key, v):
    lo, hi = arcade_range(key)
    if not _whole_number(v) or not lo <= v <= hi:
        return f"{arcade_name(key)}: {lo:,}부터 {hi:,}까지 정수로 정해 주세요."
    return None


def arcade_order_problem(values):
    """입력 칸 값 전체(arcade_values 모양)에서 보상 순서(1등 >= 2등 >= 3등) 문제 글. 문제가 없거나 칸이 다 없으면 None
    (서버도 이 순서가 아니면 받지 않음: 예전 앱은 받은 보상을 1등 보상으로 자름)"""
    nums = [values.get(k) for k in BONUS_KEYS]
    if not all(_whole_number(v) for v in nums):
        return None
    return None if nums[0] >= nums[1] >= nums[2] else ARCADE_ORDER


def arcade_problems(cfg):
    """보낼 오락실 설정(바꿀 칸만 담은 dict, 서버 모양)의 문제 글 목록 (없으면 [])"""
    out = []
    for k, v in (cfg or {}).items():
        if k == "games":
            if not isinstance(v, dict):
                out.append("게임 설정 모양이 맞지 않아요.")
                continue
            for gid, fields in v.items():
                if gid not in GAME_ROWS or not isinstance(fields, dict):
                    out.append(f"모르는 게임이에요: {gid}")
                    continue
                for f, fv in fields.items():
                    if f not in [k for k, *_ in GAME_ROWS[gid]]:
                        out.append(f"모르는 항목이에요: {arcade_name(gid)} {f}")
                        continue
                    p = _range_problem(f"{gid}.{f}", fv)
                    if p:
                        out.append(p)
        elif k in ARCADE_RANGES:
            p = _range_problem(k, v)
            if p:
                out.append(p)
        else:
            out.append(f"모르는 항목이에요: {k}")
    return out


def seconds_text(secs):
    """걸린 시간 글: 45초 / 1분 15초 / 1분 / 1시간 2분 (초 단위로 반올림, 음수는 0초)"""
    n = max(0, int(round(secs or 0)))
    if n < 60:
        return f"{n}초"
    mins, sec = divmod(n, 60)
    if mins < 60:
        return f"{mins}분 {sec}초" if sec else f"{mins}분"
    hours, m = divmod(mins, 60)
    return f"{hours}시간 {m}분" if m else f"{hours}시간"


def arcade_top_row(rank, r):
    """상위 판 한 줄 (제목, 설명): ('1등 빠른손', '9,000점 · 걸린 시간 1분 15초 · 12월 4일 14:06')"""
    nick = r.get("nickname") or NO_NICK
    return (f"{rank}등 {nick}",
            f"{int(r.get('score') or 0):,}점 · 걸린 시간 {seconds_text(r.get('seconds'))} · {when_text(r.get('at'))}")


def arcade_void_confirm(r):
    """[무효] 확인 상자 글"""
    return (f"{r.get('nickname') or NO_NICK}님의 {int(r.get('score') or 0):,}점 판을 무효로 할까요?\n"
            "이번 주 순위에서 빠져요. 이미 받은 보석(일일 퀘스트 등)은 그대로예요.")


def arcade_voided_text(nickname):
    return f"{nickname or NO_NICK}님의 판을 무효로 했어요."


# ---------- 공지 탭 ----------
NOTICE_HEAD = "공지"
NOTICE_DESC = ("공지 창 맨 위에 보이는 글이에요. 마크다운을 쓸 수 있어요(- 목록, **굵게**, ## 제목). "
               "[적용]하면 바로 바뀌고, 켜 있는 앱에는 1분 안에 보여요. 비워 두고 적용하면 공지가 없어져요.")
NOTICE_PREVIEW = "미리보기"
NOTICE_UNKNOWN = "공지를 불러오지 못했어요."
NOTICE_SAME = "바뀐 내용이 없어요."
NOTICE_DONE = "공지를 바꿨어요. 켜 있는 앱에는 1분 안에 보여요."
NOTICE_CONFIRM = "모든 사람의 공지 창이 바로 바뀌어요. 적용할까요?"
NOTICE_REVERT = "되돌리기"


def notice_count(text, limit):
    """글자 수 표시: '123 / 4,000자'"""
    return f"{len(text or ''):,} / {limit:,}자"


def notice_problem(text, limit):
    """[적용] 전 검사: 문제 글 또는 None"""
    if len(text or "") > limit:
        return f"공지는 {limit:,}자까지 쓸 수 있어요. {len(text) - limit:,}자를 줄여 주세요."
    return None


def notice_changed(draft, server):
    """서버 공지와 다른지 (끝의 빈 줄·공백, 줄바꿈 모양은 서버가 정리하므로 무시)"""
    def norm(t):
        return (t or "").replace("\r\n", "\n").rstrip(" \t\n")
    return norm(draft) != norm(server)


def notice_updated(n):
    """마지막으로 바꾼 때: '마지막으로 바꾼 때: 12월 5일 14:06' (모르면 빈 글자)"""
    at = (n or {}).get("updated_at")
    return f"마지막으로 바꾼 때: {when_text(at)}" if at else ""



# ---------- 우편 탭 (운영 우편, 이슈 #69) ----------
MAIL_HEAD = "운영 우편"
MAIL_DESC = ("보석·코인·물건(또는 글만)을 여러 사람이나 전체에게 보내요. 받는 사람은 우편함에서 [받기]를 눌러 받고, "
             "켜 있는 앱에는 1분 안에 보여요. 보낸 우편은 되돌릴 수 없어요.")
MAIL_TO = "받는 사람"
MAIL_TO_HINT = "닉네임을 쉼표나 줄바꿈으로 나눠 써요 (한 번에 100명까지)"
MAIL_ALL = "전체에게 보내기"
MAIL_ALL_DESC = "보내는 지금 있는 모든 계정이 받아요. 나중에 생긴 계정은 받지 않아요."
MAIL_TITLE = "제목"
MAIL_TITLE_HINT = "예: 점검 보상"
MAIL_BODY = "내용"
MAIL_BODY_HINT = "우편함에 보일 글 (비워도 돼요)"
MAIL_GEMS = "보석"
MAIL_COINS = "코인"
MAIL_REWARD_HEAD = "보상"
MAIL_REWARD_DESC = "보석·코인이 0이고 물건도 없으면 글만 있는 우편이에요."
MAIL_ITEMS_HEAD = "물건"
MAIL_ITEMS_DESC = ("상점에서 파는 것과 동물을 보낼 수 있어요 (20줄까지). 이미 가진 스킨·작물이나 최대인 칸은 받을 때 건너뛰고, "
                   "작물은 레벨 조건 없이 열려요. 부스트는 받는 순간 켜져요 (다른 부스트가 켜져 있으면 못 받음).")
MAIL_ITEMS_EMPTY = "고른 물건이 없어요."
MAIL_ITEM_ADD = "더하기"
MAIL_ITEM_REMOVE = "빼기"
MAIL_EXPIRY = "기한"
MAIL_EXPIRY_SWITCH = "기한 정하기"
MAIL_EXPIRY_NONE = "기한을 정하지 않으면 언제든 받을 수 있어요."
MAIL_EXPIRY_DESC = "기한이 지나면 받지 못하고 우편함에 '기한 지남'으로 보여요. 지금부터 10분 뒤부터 365일 안까지 정할 수 있어요."
MAIL_EXPIRY_STEPS = ((-24 * 3600, "-1일"), (24 * 3600, "+1일"), (7 * 24 * 3600, "+7일"))
MAIL_EXPIRY_DAYS = 7                    # 기한을 처음 켤 때: 지금부터 이만큼 뒤 날의 23:59
MAIL_SEND = "보내기"
MAIL_SENDING = "보내는 중..."
MAIL_CHECKING = "받는 사람을 확인하는 중..."
MAIL_NOBODY = "받을 계정이 없어요."
MAIL_SENT_HEAD = "최근 보낸 우편"
MAIL_SENT_EMPTY = "아직 보낸 우편이 없어요."
MAIL_SENT_FAILED = "보낸 우편을 불러오지 못했어요."


def expiry_start(now):
    """기한을 처음 켤 때 넣어 둘 값: 지금(이 컴퓨터 시계)부터 7일 뒤 날의 23:59 (이 컴퓨터 시간대, epoch 초)"""
    d = datetime.datetime.fromtimestamp(now) + datetime.timedelta(days=MAIL_EXPIRY_DAYS)
    return float(d.replace(hour=23, minute=59, second=0, microsecond=0).timestamp())


def mail_reward(gems, coins, items=()):
    """'보석 30 · 코인 1,000 · 스킨: 벚꽃' (0 인 것은 빼고, 아무것도 없으면 '보상 없음 (글만)'). 물건 글은 view/mail.py"""
    parts = [f"보석 {int(gems):,}" if gems else "", f"코인 {int(coins):,}" if coins else "", items_text(items)]
    return " · ".join(p for p in parts if p) or "보상 없음 (글만)"


def mail_to_text(names, to_all, count=None):
    """받는 사람 글: '전체' / '전체 (123명)' / '닉네임 3명'"""
    if to_all:
        return "전체" if count is None else f"전체 ({int(count):,}명)"
    return f"닉네임 {len(names or []):,}명"


def mail_preview(title, gems, coins, expires_at, names, to_all, items=()):
    """보내기 전 한 줄: "닉네임 2명 · '점검 보상' · 보석 30 · 코인 1,000 · 12월 13일 23:59까지" (기한 없음이면 '기한 없음')"""
    until = f"{when_text(expires_at)}까지" if expires_at is not None else "기한 없음"
    t = (title or "").strip() or "(제목 없음)"
    return f"{mail_to_text(names, to_all)} · '{t}' · {mail_reward(gems, coins, items)} · {until}"


def mail_problems(title, body, gems, coins, names, to_all, expires_at, now, items=()):
    """보내기 전 검사의 문제 글 목록 (net.mail.send_problems 를 한국어로, 없으면 [])"""
    return [ADMIN_MESSAGES[p] for p in send_problems(title, body, gems, coins, names, to_all, expires_at, now, items)]


def mail_confirm(count, to_all, title, gems, coins, items=()):
    """[보내기] 확인 상자 글"""
    who = f"지금 있는 모든 계정 {int(count):,}명" if to_all else f"{int(count):,}명"
    return (f"{who}에게 '{(title or '').strip()}' 우편({mail_reward(gems, coins, items)})을 보낼까요?\n"
            "보낸 우편은 되돌릴 수 없어요.")


def mail_missing(names):
    """모르는 닉네임 안내"""
    return f"{ADMIN_MESSAGES['mail_unknown_nickname']} 확인해 주세요: {', '.join(names)}"


def mail_sent_text(res):
    """[보내기] 결과 글"""
    return f"{int((res or {}).get('recipients') or 0):,}명에게 보냈어요. 켜 있는 앱에는 1분 안에 보여요."


def sent_row(r):
    """보낸 우편 한 줄 (제목, '닉네임 3명 · 받음 1명 · 보석 30', '12월 6일 14:00 보냄 · 12월 13일 23:59까지 · 보낸 사람 관리자')"""
    to = "전체" if r.get("to_all") else "닉네임"
    line = (f"{to} {int(r.get('recipients') or 0):,}명 · 받음 {int(r.get('claimed') or 0):,}명 · "
            f"{mail_reward(r.get('gems') or 0, r.get('coins') or 0, r.get('items'))}")
    tail = [f"{when_text(r.get('created_at'))} 보냄",
            f"{when_text(r['expires_at'])}까지" if r.get("expires_at") is not None else "기한 없음"]
    if r.get("by"):
        tail.append(f"보낸 사람 {r['by']}")
    return break_long(r.get("title") or ""), line, " · ".join(tail)


# ----- 퀘스트 (이슈 #160·#161, 설계 docs/plans/2026-12-08-일일-퀘스트와-도전과제.md 8.9) -----
QUEST_HEAD = "퀘스트"
QUEST_DESC = ("일일 퀘스트와 도전과제의 이름·목표·보석·숨김을 정해요. [적용]하면 예약 없이 바로 바뀌고, 켜 있는 앱은 1분 안에 받아요. "
              "있던 줄은 지울 수 없고 숨길 수만 있어요.")
QUEST_DAILY_HEAD = "일일 퀘스트"
QUEST_DAILY_DESC = "매일 0시(한국 시간)에 새로 시작해요. 정해진 종류로 줄을 더할 수 있어요."
QUEST_WEEKLY_HEAD = "주간 퀘스트"
QUEST_WEEKLY_SOON = "주간 퀘스트는 준비 중이에요."
QUEST_ACH_HEAD = "도전과제"
QUEST_ACH_DESC = ("종류는 정해져 있어요. 단계(간격)마다 보석과 보상 물건을 한 번씩 줘요. 최대 0이면 끝없이 이어져요. "
                  "1회성 과제는 한 번만 받고 도전과제 탭 맨 위에 보여요.")
QUEST_ONE_TIME = "1회성"
QUEST_ITEMS_EMPTY = "보상 물건 없음"
QUEST_ITEM_PICK = "물건 고르기"
QUEST_ITEM_DONE = "닫기"
QUEST_ITEM_ADD = "더하기"
QUEST_ADD = "줄 더하기"
QUEST_REMOVE = "빼기"
QUEST_REVERT = "되돌리기"
QUEST_HIDDEN = "숨김"
QUEST_SAME = "바뀐 값이 없어요."
QUEST_DONE = "적용했어요. 켜 있는 앱은 1분 안에 새 퀘스트를 받아요."
QUEST_FAILED = "퀘스트 설정을 불러오지 못했어요."
QUEST_CONFIRM_TITLE = "퀘스트 적용"
QUEST_CONFIRM = "모든 사람의 퀘스트가 바로 바뀌어요. 예약 없이 적용할까요?"
QUEST_NAME_HINT = "이름"
QUEST_TYPE_NAMES = {        # 일일 종류 (core/balance/quests.py 의 DAILY_TARGETS)
    "login": "로그인", "gacha": "뽑기 횟수", "keys": "오늘 타자 수", "arcade": "오락실 판 수",
    "harvest": "수확한 작물 수", "sell": "바구니 판매 횟수",
}
QUEST_ACH_NAMES = {         # 도전과제 종류 (ACH_STEPS)
    "animals": "가진 동물 종류", "backgrounds": "가진 배경", "effects": "가진 효과", "crops": "가진 작물",
    "keys": "기능을 켠 뒤 타자 수", "level": "레벨", "auto": "자동 수확 가진 작물", "basket": "바구니 확장 횟수",
    "basket_full": "바구니를 꽉 채움", "crop_levels": "작물 레벨업 합", "crop_max": "만렙 작물 수",
    "keys_reach": "평생 타자 수 (목표)", "showcase_animal": "대표 동물을 정함", "showcase_crop": "대표 작물을 정함",
    "frame_set": "테두리를 정함", "animal_screen": "화면 안 동물을 켬", "animal_taskbar": "작업표시줄 동물을 켬",
    "friend_first": "친구가 생김", "friend_visit": "친구 농장을 봄",
}
# 도전과제 보상 물건으로 고를 수 있는 종류 (우편 물건 고르기와 같은 순서)
QUEST_PICK_KINDS = [k for k in M.PICK_KINDS if k in QUEST_ITEM_KINDS]
QUEST_TABLE_MAX = {"crop_max": "최대 0이면 작물 표의 작물 수까지"}    # 최대 0(적지 않음)이 끝없음이 아닌 종류 (core/quest.py 의 ach_rows)
QUEST_SECTION_NAMES = {"daily": "일일", "achievements": "도전과제"}


def quest_type_name(section, kind):
    names = QUEST_ACH_NAMES if section == "achievements" else QUEST_TYPE_NAMES
    return names.get(kind, kind)


def quest_field(section):
    """줄의 숫자 칸: 일일은 목표(target), 도전과제는 단계 간격(step)"""
    return "step" if section == "achievements" else "target"


def quest_range(section, kind):
    return (ACH_STEPS if section == "achievements" else DAILY_TARGETS).get(kind, (0, 0))


def quest_type_line(section, line):
    """줄 카드의 설명: '종류 오늘 타자 수 · id keys1 · 목표 1,000~1,000,000' (만렙 작물 수는 뒤에 '최대 0이면 작물 표의 작물 수까지')"""
    lo, hi = quest_range(section, line.get("type"))
    what = "단계" if section == "achievements" else "목표"
    if section == "achievements" and line.get("type") in ONE_TIME_KINDS:
        out = f"종류 {quest_type_name(section, line.get('type'))} · id {line.get('id')} · {QUEST_ONE_TIME}"
        return out + (f" · 목표 {lo:,}~{hi:,}" if lo != hi else "")
    out = f"종류 {quest_type_name(section, line.get('type'))} · id {line.get('id')} · {what} {lo:,}~{hi:,}"
    note = QUEST_TABLE_MAX.get(line.get("type")) if section == "achievements" else None
    return out + (f" · {note}" if note else "")


def quest_one_time(row):
    """1회성 과제 줄인지 (최대 1 고정: 관리 창은 최대 칸 대신 '1회성')"""
    return row.get("type") in ONE_TIME_KINDS


def quest_fixed_step(sec, row):
    """단계(목표) 칸을 고칠 수 없는 줄 (범위가 한 값: 튜토리얼 1회성 과제)"""
    lo, hi = quest_range(sec, row.get("type"))
    return lo == hi


def quest_item_line(row):
    """도전과제 줄의 보상 물건 글 ('동물: 날다람쥐 · 테두리: 무지개', 없으면 '보상 물건 없음')"""
    return items_text(row.get("items")) or QUEST_ITEMS_EMPTY


def quest_can_add_item(row):
    return len(row.get("items") or []) < QUEST_ITEMS_MAX


def quest_add_item(row, kind, id, n):
    """도전과제 줄에 보상 물건 하나 더함 (같은 것이면 개수를 더함, 우편 물건 고르기와 같은 규칙, QUEST_ITEMS_MAX 줄까지)"""
    if kind not in QUEST_ITEM_KINDS or not id:
        return
    items = M.add_item(row.get("items") or [], kind, id, n)
    if len(items) <= QUEST_ITEMS_MAX:
        row["items"] = items


def quest_remove_item(row, i):
    items = list(row.get("items") or [])
    if 0 <= i < len(items):
        del items[i]
        row["items"] = items


def quest_draft(cfg):
    """서버 설정 -> 관리 창이 고치는 초안 {"daily": [...], "achievements": [...]} (새 dict, 줄마다 hidden 은 늘 참/거짓,
    도전과제 max 는 늘 정수이고 0 이 끝없음)"""
    out = {}
    for sec in ("daily", "achievements"):
        rows = []
        for line in (cfg or {}).get(sec) or []:
            row = dict(line)
            row["hidden"] = bool(row.get("hidden"))
            if sec == "achievements":
                row["max"] = int(row.get("max") or 0)
                row["items"] = [dict(it) for it in row.get("items") or []]
            rows.append(row)
        out[sec] = rows
    return out


def quest_payload(draft):
    """초안 -> admin_set_quests 로 보낼 칸 (이름 앞뒤 공백 뺌, 숨김은 참일 때만, 도전과제 최대 0·빈 보상 물건은 뺌)"""
    out = {}
    for sec in ("daily", "achievements"):
        rows = []
        for row in draft.get(sec) or []:
            line = {k: v for k, v in row.items() if k not in ("hidden", "max", "items")}
            if sec == "achievements" and row.get("items"):
                line["items"] = [dict(it) for it in row["items"]]
            line["name"] = str(row.get("name") or "").strip()
            if sec == "achievements" and int(row.get("max") or 0) > 0:
                line["max"] = int(row["max"])
            if row.get("hidden"):
                line["hidden"] = True
            rows.append(line)
        out[sec] = rows
    return out


def quest_changed(draft, base):
    """초안이 서버 설정(의 초안)과 다른지"""
    return quest_payload(draft) != quest_payload(base)


def quest_new_line(kind, draft):
    """[줄 더하기]: 그 종류의 새 일일 줄 (id 는 종류 이름, 겹치면 뒤에 2·3… 번호, 목표는 범위의 가장 작은 값, 보석 1)"""
    used = {r.get("id") for r in draft.get("daily") or []}
    lid, n = kind, 1
    while lid in used:
        n += 1
        lid = f"{kind}{n}"
    lo, _ = quest_range("daily", kind)
    return {"id": lid, "type": kind, "name": quest_type_name("daily", kind), "target": lo, "gems": 1, "hidden": False}


def quest_can_add(draft):
    """일일 줄을 더 더할 수 있는지 (LINES_MAX 줄까지)"""
    return len(draft.get("daily") or []) < LINES_MAX


def quest_problems(draft):
    """초안의 문제 글 (없으면 빈 목록): 줄마다 이름·숫자 범위, 그다음 서버가 거절하는 나머지(core.quest.config_problems)"""
    out = []
    if len(draft.get("daily") or []) > LINES_MAX:
        out.append(f"일일 퀘스트는 {LINES_MAX}줄까지예요.")
    for sec in ("daily", "achievements"):
        for i, row in enumerate(draft.get(sec) or []):
            name = str(row.get("name") or "").strip()
            where = f"{QUEST_SECTION_NAMES[sec]} {i + 1}번째 줄" + (f"({name})" if name else "")
            if not 1 <= len(name) <= QUEST_NAME_MAX:
                out.append(f"{where}: 이름은 1~{QUEST_NAME_MAX}자예요.")
            field = quest_field(sec)
            lo, hi = quest_range(sec, row.get("type"))
            if not lo <= int(row.get(field) or 0) <= hi:
                out.append(f"{where}: {'단계' if field == 'step' else '목표'}는 {lo:,}~{hi:,}이에요.")
            if not QUEST_GEMS[0] <= int(row.get("gems") or 0) <= QUEST_GEMS[1]:
                out.append(f"{where}: 보석은 {QUEST_GEMS[0]:,}~{QUEST_GEMS[1]:,}이에요.")
            top = int(row.get("max") or 0)
            if sec == "achievements" and top and not QUEST_MAX[0] <= top <= QUEST_MAX[1]:
                out.append(f"{where}: 최대 단계는 0(끝없음) 또는 {QUEST_MAX[0]:,}~{QUEST_MAX[1]:,}이에요.")
            if sec == "achievements" and len(row.get("items") or []) > QUEST_ITEMS_MAX:
                out.append(f"{where}: 보상 물건은 {QUEST_ITEMS_MAX}개까지예요.")
    if not out:
        out = config_problems(quest_payload(draft))
    return out
