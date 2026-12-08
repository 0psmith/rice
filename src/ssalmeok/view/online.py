"""쌀먹 - 온라인 화면(계정, 친구·순위, 권한, 동기화 표시)에 보일 글자 계산 (Qt 없음).
상태 값은 ui/online.py 의 OnlineService.view_state() 가 만드는 dict 입니다:
{enabled, logged_in, nickname, role, need_profile, status, other_name, server_version, login_kind, helping, helpers,
flagged, flag_reason}.
helping: 이 컴퓨터가 같이 치는 기기 (주 기기 이름은 other_name), helpers: 주 기기일 때 같이 치는 다른 기기 이름들.
flagged: 서버가 '매크로 의심' 표시를 함 (전체 순위에서 빠짐). 화면 글에는 기준 숫자(초당·하루 몇 번)를 쓰지 않습니다
(숫자를 알려 주면 그 바로 아래로 맞춰 칠 수 있어서).
flag_reason: 서버가 표시한 까닭 (stats.flag_reason). "debug" / "edited" 면 디버그 기능·저장 파일 변경 안내, 그 밖(없음 포함)은 매크로 안내."""
import datetime

from ssalmeok.core import animals as animal_list
from ssalmeok.core.balance.account import NICK_GEMS
from ssalmeok.core.balance.cosmetics import SKIN_BY_ID
from ssalmeok.core.fmt import fmt
from ssalmeok.net import config
from ssalmeok.net.account import NICK_MAX, NICK_MIN, clean_nickname, nickname_problem
from ssalmeok.net.social import prestige_count
from ssalmeok.net.sync import parse_time
from ssalmeok.update.version import VERSION

# 동기화 상태 (화면 구석 표시)
OFF, SYNCED, SYNCING, OFFLINE, CONFLICT, OTHER_DEVICE = "off", "synced", "syncing", "offline", "conflict", "other_device"
OUTDATED = "outdated"           # 서버 기록을 더 새 버전이 썼음: 이 컴퓨터는 올리지도 받지도 않음 (업데이트하면 다시 이어짐)
HELPER = "helper"               # 같이 치는 중: 다른 기기(주 기기)의 농장에 키 입력 횟수만 보냄
STATUSES = (OFF, SYNCED, SYNCING, OFFLINE, CONFLICT, OTHER_DEVICE, OUTDATED, HELPER)
ROLE_NAMES = {"user": "일반", "admin": "관리자", "owner": "주인"}    # 이 밖의 권한(예전 'pet_admin' 등)은 '일반'으로 봄
ADMIN_ROLES = ("admin", "owner")                # 관리 창(배율·시즌·매크로 의심 풀기)과 콘텐츠 관리 창(펫 포함)을 열 수 있는 권한

# 매크로 의심 표시 (계정 창 맨 위 / 순위 창 순위표 위)
FLAG_TITLE = "🚨 전체 순위에서 빠졌어요"
FLAG_DESC = ("사람이 치기 어려운 속도의 기록이 있어서 '매크로 의심'으로 표시됐어요. 친구 순위에는 그대로 나오고, "
             "게임은 평소처럼 할 수 있어요. 잘못된 것 같으면 쌀먹 주인에게 말해 주세요.")
FLAG_RANK_NOTE = "🚨 매크로 의심으로 전체 순위에서 빠져 있어요 (친구 순위에는 나와요)"
# 디버그 기능이나 저장 파일 변경 흔적으로 표시됨 (flag_reason 이 "debug" / "edited", core/farm.py 의 'dev' 표시)
TAMPER_REASONS = ("debug", "edited")
TAMPER_NOTE = "디버그 기능이나 저장 파일을 바꾼 흔적이 있어 전체 순위에서 빠졌어요."
TAMPER_DESC = (TAMPER_NOTE + " 친구 순위에는 그대로 나오고, 게임은 평소처럼 할 수 있어요. "
               "잘못된 것 같으면 쌀먹 주인에게 말해 주세요.")
TAMPER_RANK_NOTE = "🚨 " + TAMPER_NOTE + " (친구 순위에는 나와요)"

PRIVACY_NOTE = ("서버에는 농장 기록(키를 누른 횟수 포함)과 닉네임이 올라가요. 어떤 키를 눌렀는지는 어디에도 저장하지 않아요. "
                "로그인한 이메일은 다른 사람에게 보이지 않아요. 여러 컴퓨터에서 이어 할 때 구분하려고 컴퓨터 이름도 함께 저장해요(나만 볼 수 있음). "
                "로그인한 컴퓨터의 쌀먹 버전과 운영체제(Windows·Mac)도 문제를 고칠 때 보려고 저장해요(다른 사람에게는 보이지 않음). "
                "여러 컴퓨터에서 같이 칠 때도 보내는 것은 누른 횟수뿐이에요.")


def flag_texts(reason):
    """의심 표시 안내 글 (제목, 계정 창 설명, 순위 창 한 줄). reason 은 서버의 flag_reason (없으면 None)."""
    if reason in TAMPER_REASONS:
        return FLAG_TITLE, TAMPER_DESC, TAMPER_RANK_NOTE
    return FLAG_TITLE, FLAG_DESC, FLAG_RANK_NOTE


# 기록 불러오기(가져오기) 확인 상자의 경고: 가져오면 농장에 'dev' 표시가 붙어 온라인 순위에서 빠질 때.
# 쌀먹 밖에서 바뀌었거나 봉인이 없는 파일은 경고가 아니라 아예 가져오지 않습니다 (storage/save.py 의 parse_import).
IMPORT_DEBUG = "이 파일은 개발용으로 켠 쌀먹(디버그 모드)에서 내보낸 파일이라, 가져오면 온라인 순위에서 빠져요."
IMPORT_MARKED = "이 기록에는 디버그 기능이나 저장 파일을 바꾼 흔적이 남아 있어서, 가져오면 온라인 순위에서 빠져요."


def import_warning(mark, farm):
    """불러오기 확인 상자에 덧붙일 경고 글 (없으면 ""). mark: 이번에 새로 남긴 표시 (storage.save.parse_import report=True,
    "debug" 또는 None), farm: 가져올 농장 (원래 'dev' 표시가 있던 기록인지 봄)."""
    if mark == "debug":
        return IMPORT_DEBUG
    if isinstance(farm, dict) and farm.get("dev") in TAMPER_REASONS:
        return IMPORT_MARKED
    return ""


def provider_name(provider):
    return config.PROVIDER_NAMES.get(provider, provider)


def known_role(role):
    """서버가 준 권한을 앱이 아는 권한으로: 모르는 것(예전 펫 담당 'pet_admin' 등)과 없음은 'user'"""
    return role if role in ROLE_NAMES else "user"


def role_name(role):
    return ROLE_NAMES[known_role(role)]


def can_admin(role):
    return role in ADMIN_ROLES


# ----- 닉네임 (계정 창) -----
# 처음 정하는 닉네임은 무료, 바꿀 때는 보석 NICK_GEMS 개 (core/balance/account.py). 글자 수 규칙은 net/account.py.
NICK_PLACEHOLDER = f"닉네임 ({NICK_MIN}~{NICK_MAX}자)"
NICK_FREE_NOTE = "처음 정하는 닉네임은 무료예요. 나중에 바꿀 때는 보석이 들어요."
NICK_SAME = "지금 닉네임과 같아요."


def nick_count_text(text):
    """입력 칸 옆 글자 수: '3/12자' (앞뒤 공백은 세지 않음)"""
    return f"{len(clean_nickname(text))}/{NICK_MAX}자"


def nick_cost_text(gems):
    """닉네임 바꾸기 편집기의 값 안내: '보석 10개가 들어요 · 가진 보석 25개'"""
    return f"보석 {NICK_GEMS}개가 들어요 · 가진 보석 {fmt(gems)}개"


def nick_gems_short(gems):
    """보석이 모자라 바꾸지 못할 때 글 (모자라지 않으면 "")"""
    if gems >= NICK_GEMS:
        return ""
    return f"보석이 {NICK_GEMS}개 있어야 닉네임을 바꿀 수 있어요 (지금 {fmt(gems)}개)."


def nick_problem(text, current=None, gems=None):
    """입력한 닉네임으로 [시작하기]/[바꾸기]를 누를 수 없는 까닭 (누를 수 있으면 "").
    빈 칸이면 아무 글 없이 막도록 None 을 돌려줍니다. current: 지금 닉네임 (바꾸기일 때, 같으면 막음),
    gems: 가진 보석 (바꾸기일 때, NICK_GEMS 보다 적으면 막음). 처음 정하기는 current·gems 를 주지 않음."""
    nick = clean_nickname(text)
    if not nick:
        return None
    problem = nickname_problem(nick)
    if problem:
        return problem
    if current is not None and nick == clean_nickname(current):
        return NICK_SAME
    if gems is not None:
        return nick_gems_short(gems)
    return ""


def nick_confirm_text(text):
    """[바꾸기]를 눌렀을 때 확인 상자 글"""
    return f"보석 {NICK_GEMS}개를 써서 닉네임을 '{clean_nickname(text)}'(으)로 바꿀까요?"


NICK_CHANGED = f"닉네임을 바꿨어요. 보석 {NICK_GEMS}개를 썼어요."


def when_text(t):
    """저장 시각 글자 (벽시계 초 또는 서버 ISO 시각). 모르면 '모름'"""
    if isinstance(t, str):
        t = parse_time(t)
    if not isinstance(t, (int, float)):
        return "모름"
    d = datetime.datetime.fromtimestamp(t)
    return f"{d.month}월 {d.day}일 {d.hour:02d}:{d.minute:02d}"


def summary_rows(s):
    """기록 요약(net.sync.summary)을 [(이름, 값 글자)] 로. 고르기 창에서 두 기록을 나란히 보여 줄 때 씁니다."""
    s = s or {}
    return [("레벨", f"Lv. {s.get('level', 1)}"),
            ("코인", fmt(int(s.get("coins") or 0))),
            ("보석", fmt(int(s.get("gems") or 0))),
            ("바구니", f"{int(s.get('basket') or 0):,}개"),
            ("동물", f"{int(s.get('animals') or 0)}종"),
            ("총 입력", f"{int(s.get('total') or 0):,}회"),
            ("저장 시각", when_text(s.get("time")))]


def version_name(version):
    """'2.5' -> 'v2.5' (모르면 '더 새 버전')"""
    return f"v{version}" if version else "더 새 버전"


def names_text(names):
    """기기 이름 목록 -> '맥북, 회사PC' (없으면 '')"""
    return ", ".join(str(n) or "이름 모름" for n in (names or []))


def helper_block_text(main_name):
    """같이 치는 중에 사기·뽑기 등을 누르면 보여 줄 글"""
    return (f"지금은 주 기기({main_name or '이름 모름'})의 농장에 같이 치는 중이에요. "
            "사기·수확·뽑기·꾸미기는 주 기기에서 하거나, 이 컴퓨터를 주 기기로 바꿔 주세요.")


def role_text(st):
    """계정 창의 역할 한 줄 (같이 치기를 안 하면 '')"""
    if st.get("helping"):
        return f"같이 치기 중 · 주 기기: {st.get('other_name') or '이름 모름'}"
    if st.get("helpers") and st.get("status") in (SYNCED, SYNCING, OFFLINE):
        return f"이 컴퓨터가 주 기기예요 · 같이 치는 기기: {names_text(st.get('helpers'))}"
    return ""


def status_text(status, other_name="", server_version=""):
    """동기화 상태 짧은 글 (계정 창)"""
    return {HELPER: f"같이 치는 중 (주 기기: {other_name or '이름 모름'})",
            OFF: "꺼짐",
            SYNCED: "서버에 저장됨",
            SYNCING: "서버와 맞추는 중...",
            OFFLINE: "오프라인 (연결되면 다시 해요)",
            CONFLICT: "이 컴퓨터와 서버의 기록이 달라요",
            OTHER_DEVICE: f"다른 기기({other_name or '이름 모름'})에서 하고 있어요",
            OUTDATED: f"서버 기록이 더 새 버전({version_name(server_version)})이에요"}.get(status, "")


def outdated_text(server_version):
    """서버 기록을 더 새 버전이 썼을 때 계정 창의 설명"""
    return (f"다른 기기에서 더 새 버전({version_name(server_version)})으로 저장한 기록이 있어요. "
            "기록이 지워지지 않게 이 컴퓨터는 서버에 올리지도, 서버 기록을 받지도 않아요. "
            "게임은 그대로 이 컴퓨터에 저장돼요. "
            f"쌀먹을 업데이트하면 다시 이어져요. (이 컴퓨터: v{VERSION})")


LIVE_TIP = " · 실시간 연결됨"            # 실시간 알림(ADR 0006)이 살아 있을 때 말풍선 끝에 붙임


def status_tip(st):
    """상단 바의 동기화 표시 말풍선. st["live"] 가 참이면(실시간 알림이 살아 있음) 동기화됨·같이 치는 중 말풍선 끝에 LIVE_TIP"""
    tip = _status_tip(st)
    if tip and st.get("live") and st.get("status") in (SYNCED, HELPER):
        tip += LIVE_TIP
    return tip


def _status_tip(st):
    status = st.get("status")
    if not st.get("logged_in"):
        return ""
    if st.get("need_profile"):
        return "닉네임을 정하면 기록이 서버에도 저장돼요 (눌러서 계정 창 열기)"
    if st.get("helping"):
        main = st.get("other_name") or "이름 모름"
        if status == OUTDATED:
            return (f"주 기기({main})가 더 새 버전({version_name(st.get('server_version'))})이라 화면은 이 컴퓨터 것을 그대로 "
                    "보여 줘요. 친 횟수는 계속 주 기기 농장에 더해져요. 쌀먹을 업데이트하면 농장도 같이 보여요")
        if status == OFFLINE:
            return f"서버에 연결하지 못했어요. 친 횟수는 모아 두었다가 연결되면 주 기기({main})에 보내요"
        return f"같이 치는 중 · 주 기기({main})의 농장에 친 횟수가 더해져요 (눌러서 계정 창 열기)"
    helpers = names_text(st.get("helpers"))
    tips = {SYNCED: f"{st.get('nickname') or ''} · 기록이 서버에 저장됐어요" + (
                f" · 같이 치는 기기: {helpers}" if helpers else ""),
            SYNCING: "서버와 기록을 맞추는 중이에요",
            OFFLINE: "서버에 연결하지 못했어요. 게임은 그대로 이 컴퓨터에 저장되고, 연결되면 다시 올려요",
            CONFLICT: "이 컴퓨터와 서버의 기록이 달라요. 눌러서 남길 기록을 골라 주세요",
            OTHER_DEVICE: f"다른 기기({st.get('other_name') or '이름 모름'})에서 하고 있어서 이 컴퓨터 기록은 올리지 않고 있어요",
            OUTDATED: (f"다른 기기에서 더 새 버전({version_name(st.get('server_version'))})으로 저장한 기록이 있어서 "
                       "이 컴퓨터 기록은 올리지 않아요. 쌀먹을 업데이트하면 다시 이어져요 (눌러서 계정 창 열기)")}
    return tips.get(status, "")


def account_line(st):
    """설정 창 '계정' 줄의 설명"""
    if not st.get("enabled"):
        return "온라인 기능을 쓸 수 없어요"
    if not st.get("logged_in"):
        return "로그인하면 다른 컴퓨터와 기록을 같이 쓰고, 친구와 순위를 볼 수 있어요"
    if st.get("need_profile"):
        return "로그인했어요 · 닉네임을 정해 주세요"
    role = role_text(st)
    if role:
        return f"{st.get('nickname') or ''} 로 로그인 중 · {role}"
    return (f"{st.get('nickname') or ''} 로 로그인 중 · "
            f"{status_text(st.get('status'), st.get('other_name'), st.get('server_version'))}")


def skin_name(skin_id):
    s = SKIN_BY_ID.get(skin_id)
    return s["name"] if s else (skin_id or "모름")


def animal_name(aid):
    a = animal_list.ANIMAL_BY_ID.get(aid)
    return a["name"] if a else str(aid)


def rank_cells(row):
    """순위표 한 줄의 칸 글자: (순위, 닉네임, 레벨, 총 입력, 동물)"""
    return (f"{int(row.get('rank') or 0)}",
            str(row.get("nickname") or "?"),
            f"Lv. {int(row.get('level') or 1)}",
            f"{fmt(int(row.get('total') or 0))}회",
            f"동물 {int(row.get('animal_count') or 0)}")


def farm_lines(farm):
    """친구 농장 요약(friend_farm 결과, stats 한 줄)의 글: [(이름, 값)]"""
    farm = farm or {}
    return [("레벨", f"Lv. {int(farm.get('level') or 1)}"),
            ("총 입력", f"{int(farm.get('total') or 0):,}회"),
            ("스킨", skin_name(farm.get("skin"))),
            ("동물", f"{int(farm.get('animal_count') or len(farm.get('animals') or []))}종")]


# ----- 새 시즌 안내의 프레스티지 줄 (이슈 #191, docs/plans/2026-12-08-프레스티지.md) -----
PRESTIGE_NONE = "보상 없음"     # 10레벨 미만이라 받은 것이 없음


def prestige_line(farm, season=None):
    """새 시즌 안내 뒤에 붙이는 지난 시즌 보상 한 줄 (농장 'prestige' 의 last 로 만듦):
    '지난 시즌 Lv 412 → 코인 6,003,240 · 4회차' (보석은 받았을 때만 '· 보석 4', 받은 것이 없으면 '→ 보상 없음').
    season 을 주면 last 가 그 시즌의 초기화일 때만. 보여 줄 것이 없으면(기록 없음·모양이 이상함) ''."""
    p = farm.get("prestige") if isinstance(farm, dict) else None
    last = p.get("last") if isinstance(p, dict) else None
    if not isinstance(last, dict):
        return ""
    vals = [last.get(k) for k in ("season", "level", "coins", "gems")] + [p.get("n")]
    if any(isinstance(v, bool) or not isinstance(v, int) or v < 0 for v in vals):
        return ""
    s, level, coins, gems, n = vals
    if season is not None and s != season:
        return ""
    got = [f"코인 {coins:,}"] if coins else []
    if gems:
        got.append(f"보석 {gems:,}")
    return f"지난 시즌 Lv {level} → {' · '.join(got) or PRESTIGE_NONE} · {n}회차"


def prestige_text(n):
    """회차 표시 '3회차' (이슈 #192: 마이페이지 제목 옆·친구 농장 카드·순위 줄). 0·없음·이상한 값이면 '' (보이지 않음)"""
    n = prestige_count(n)
    return f"{n:,}회차" if n else ""


def row_prestige(row):
    """순위 줄·friend_farm 결과의 회차 글자 ('prestige' 칸이 없는 예전 서버면 '')"""
    return prestige_text(row.get("prestige")) if isinstance(row, dict) else ""


PRESTIGE_TIP = "새 시즌을 맞아 성장이 처음으로 돌아간 횟수예요"     # 회차 글자 말풍선


# ----- 기간 순위 (이번 시즌·오늘·이번 주·이번 달) -----
# 순위 탭 위의 고르기: 누적(레벨·총 입력 순위, 예전 그대로)과 서버 period_leaderboard 의 네 기간.
# 이번 시즌은 지난번 보기가 없음 (서버 back 0만)
TOTAL = "total"
SEASON = "season"
PERIOD_TABS = ((TOTAL, "누적"), (SEASON, "이번 시즌"), ("day", "오늘"), ("week", "이번 주"), ("month", "이번 달"))
PERIOD_NAMES = {SEASON: "이번 시즌", "day": "오늘", "week": "이번 주", "month": "이번 달"}
PREV_NAMES = {"day": "어제", "week": "지난주", "month": "지난달"}     # back = 1
PERIOD_EMPTY = "아직 이 기간에 친 기록이 없어요."
WEEKDAYS = "월화수목금토일"
KST = datetime.timezone(datetime.timedelta(hours=9))


def kst_today(now=None):
    """지금 한국 시각 날짜 (서버의 기간 계산과 같은 기준). now: 벽시계 초 (테스트용)"""
    t = datetime.datetime.now(KST) if now is None else datetime.datetime.fromtimestamp(now, KST)
    return t.date()


def _as_day(value):
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    if isinstance(value, str) and len(value) >= 10:
        try:
            return datetime.date.fromisoformat(value[:10])
        except ValueError:
            return None
    return None


def period_range(period, today, back=0):
    """기간 [시작, 끝) 을 date 두 개로 (서버 private.period_range 와 같은 규칙: 주는 월요일 시작). 모르는 기간이면 None.
    서버가 날짜를 주지 않았을 때(순위가 비었을 때) 기간 글을 만들려고 씁니다."""
    today = _as_day(today)
    back = int(back or 0)
    if today is None:
        return None
    if period == "day":
        s = today - datetime.timedelta(days=back)
        return s, s + datetime.timedelta(days=1)
    if period == "week":
        s = today - datetime.timedelta(days=today.weekday() + 7 * back)
        return s, s + datetime.timedelta(days=7)
    if period == "month":
        m = today.year * 12 + (today.month - 1) - back
        s = datetime.date(m // 12, m % 12 + 1, 1)
        m += 1
        return s, datetime.date(m // 12, m % 12 + 1, 1)
    return None


def day_text(d, weekday=False):
    """date -> '12월 4일' (weekday 면 '12월 4일(금)')"""
    return f"{d.month}월 {d.day}일" + (f"({WEEKDAYS[d.weekday()]})" if weekday else "")


def range_text(period, d_from, d_to):
    """기간 글: 하루 '12월 4일', 주 '11월 30일(월) ~ 12월 6일(일)', 달 '12월'. d_to 는 그 기간 다음 날(포함 안 함).
    날짜를 모르면 ''"""
    a, b = _as_day(d_from), _as_day(d_to)
    if a is None or b is None or b <= a:
        return ""
    last = b - datetime.timedelta(days=1)
    if period == "month" and a.day == 1 and b.day == 1:
        return f"{a.month}월"
    if a == last:
        return day_text(a)
    if period == "week":
        return f"{day_text(a, True)} ~ {day_text(last, True)}"
    return f"{day_text(a)} ~ {day_text(last)}"


def period_title(period, back=0):
    """'이번 주' / 지난번이면 '지난주'"""
    return (PREV_NAMES if back else PERIOD_NAMES).get(period, "")


def period_head(period, back, d_from, d_to):
    """순위표 위의 기간 한 줄: '이번 주 · 11월 30일(월) ~ 12월 6일(일)' (날짜를 모르면 이름만)"""
    rng = range_text(period, d_from, d_to)
    return f"{period_title(period, back)} · {rng}" if rng else period_title(period, back)


def season_head(season, d_from=None):
    """이번 시즌 순위표 위의 한 줄: '겨울 시즌 · 12월 1일부터'. season: net.social.clean_season 결과 (못 받았으면 None).
    시작일은 시즌 정보 > 순위 줄의 d_from. 이름을 모르면 '이번 시즌', 날짜를 모르면 이름만"""
    season = season or {}
    name = season.get("name") or PERIOD_NAMES[SEASON]
    start = _as_day(season.get("start_day")) or _as_day(d_from)
    return f"{name} · {day_text(start)}부터" if start else name


def has_back(period):
    """지난번 보기 버튼이 있는 기간인지 (오늘·이번 주·이번 달)"""
    return period in PREV_NAMES


def back_button_text(period, back):
    """지난번 / 이번 바꾸기 버튼 글: 이번을 보고 있으면 '◀ 지난주', 지난번을 보고 있으면 '이번 주 ▶'"""
    return f"{PERIOD_NAMES.get(period, '')} ▶" if back else f"◀ {PREV_NAMES.get(period, '')}"


def presses_text(n):
    """기간에 친 수: 1234 -> '1,234번'"""
    try:
        n = max(int(n or 0), 0)
    except (TypeError, ValueError):
        n = 0
    return f"{n:,}번"


def my_periods_text(mine):
    """내 기록 한 줄 (net.social.Social.my_periods 결과): '오늘 1,234번 · 이번 주 5,678번 · 이번 달 9,999번'. 없으면 ''"""
    if not mine:
        return ""
    return " · ".join(f"{PERIOD_NAMES[p]} {presses_text((mine.get(p) or {}).get('presses'))}"
                      for p in ("day", "week", "month"))


def period_cells(row):
    """기간 순위표 한 줄의 칸 글자: (순위, 닉네임, 레벨, 그 기간에 친 수)"""
    return (f"{int(row.get('rank') or 0)}",
            str(row.get("nickname") or "?"),
            f"Lv. {int(row.get('level') or 1)}",
            presses_text(row.get("presses")))
