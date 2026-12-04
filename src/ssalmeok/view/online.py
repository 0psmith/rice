"""쌀먹 - 온라인 화면(계정, 친구·순위, 권한, 동기화 표시)에 보일 글자 계산 (Qt 없음).
상태 값은 ui/online.py 의 OnlineService.view_state() 가 만드는 dict 입니다:
{enabled, logged_in, nickname, role, need_profile, status, other_name, server_version, login_kind, helping, helpers,
flagged}.
helping: 이 컴퓨터가 같이 치는 기기 (주 기기 이름은 other_name), helpers: 주 기기일 때 같이 치는 다른 기기 이름들.
flagged: 서버가 '매크로 의심' 표시를 함 (전체 순위에서 빠짐). 화면 글에는 기준 숫자(초당·하루 몇 번)를 쓰지 않습니다
(숫자를 알려 주면 그 바로 아래로 맞춰 칠 수 있어서)."""
import datetime

from ssalmeok.core import animals as animal_list
from ssalmeok.core.balance.cosmetics import SKIN_BY_ID
from ssalmeok.core.fmt import fmt
from ssalmeok.net import config
from ssalmeok.net.sync import parse_time
from ssalmeok.update.version import VERSION

# 동기화 상태 (화면 구석 표시)
OFF, SYNCED, SYNCING, OFFLINE, CONFLICT, OTHER_DEVICE = "off", "synced", "syncing", "offline", "conflict", "other_device"
OUTDATED = "outdated"           # 서버 기록을 더 새 버전이 썼음: 이 컴퓨터는 올리지도 받지도 않음 (업데이트하면 다시 이어짐)
HELPER = "helper"               # 같이 치는 중: 다른 기기(주 기기)의 농장에 키 입력 횟수만 보냄
STATUSES = (OFF, SYNCED, SYNCING, OFFLINE, CONFLICT, OTHER_DEVICE, OUTDATED, HELPER)
ROLE_NAMES = {"user": "일반", "pet_admin": "펫 담당", "owner": "주인"}
PET_ROLES = ("pet_admin", "owner")      # 펫 관리 창을 열 수 있는 권한

# 매크로 의심 표시 (계정 창 맨 위 / 순위 창 순위표 위)
FLAG_TITLE = "🚨 전체 순위에서 빠졌어요"
FLAG_DESC = ("사람이 치기 어려운 속도의 기록이 있어서 '매크로 의심'으로 표시됐어요. 친구 순위에는 그대로 나오고, "
             "게임은 평소처럼 할 수 있어요. 잘못된 것 같으면 쌀먹 주인에게 말해 주세요.")
FLAG_RANK_NOTE = "🚨 매크로 의심으로 전체 순위에서 빠져 있어요 (친구 순위에는 나와요)"

PRIVACY_NOTE = ("서버에는 농장 기록(키를 누른 횟수 포함)과 닉네임이 올라가요. 어떤 키를 눌렀는지는 어디에도 저장하지 않아요. "
                "로그인한 이메일은 다른 사람에게 보이지 않아요. 여러 컴퓨터에서 이어 할 때 구분하려고 컴퓨터 이름도 함께 저장해요(나만 볼 수 있음). "
                "로그인한 컴퓨터의 쌀먹 버전과 운영체제(Windows·Mac)도 문제를 고칠 때 보려고 저장해요(다른 사람에게는 보이지 않음). "
                "여러 컴퓨터에서 같이 칠 때도 보내는 것은 누른 횟수뿐이에요.")


def provider_name(provider):
    return config.PROVIDER_NAMES.get(provider, provider)


def role_name(role):
    return ROLE_NAMES.get(role, role or "일반")


def can_manage_pets(role):
    return role in PET_ROLES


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


def status_tip(st):
    """상단 바의 동기화 표시 말풍선"""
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
