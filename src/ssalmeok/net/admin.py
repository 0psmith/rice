"""쌀먹 - 관리자 기능 (화면과 무관). 관리 창(ui/windows/admin.py)이 씁니다.
서버 약속 (supabase/migrations/20261211000000_admin.sql, 계획 docs/plans/2026-12-04-관리자-기능.md):
- game_rates() -> {"exp", "grow", "coin", "gem"} (누구나). admin_set_rates(p_rates) -> 바꾼 뒤의 배율 (관리자·주인만).
  배율은 0.1 ~ 10, 서버가 소수 둘째 자리로 반올림. 보내지 않은 항목은 그대로.
- current_season() -> (id, name, started_at) (누구나, net/social.py 의 clean_season 으로 정리).
- admin_start_season(p_name, p_confirm, p_min_version) -> {season, name, archived}. 이름을 두 번 같게 보내야 함.
  p_min_version 보다 낮은 앱은 그 뒤로 기록을 올리지 못함 (서버 min_app_version, 낮추지는 않음).
- admin_flagged() -> 매크로 의심 표시된 사람 [{user_id, nickname, level, total, flag_reason, updated_at}].
  admin_clear_flag(target) 로 풉니다.
관리 동작은 모두 서버가 권한을 다시 확인합니다 (아니면 not_admin). 서버 오류 이름은 ADMIN_MESSAGES 의 한국어로 바꿔
AdminApiError 로 올리고 (err.matches("not_admin") 로 고름), 앱에서 먼저 걸러낸 잘못된 값은 AdminError 입니다.
로그인이 풀린 것(AuthError)은 그대로 올립니다 (OnlineService 가 로그아웃 처리)."""
import math

from ssalmeok.net.client import ApiError, AuthError, OnlineError
from ssalmeok.net.social import clean_season

RATE_KEYS = ("exp", "grow", "coin", "gem")      # 경험치 / 작물 자라는 속도 / 수확 코인 / 클릭 보석 확률
RATE_MIN, RATE_MAX = 0.1, 10.0
RATE_DEFAULT = 1.0
SEASON_NAME_MAX = 40
FLAG_REASONS = ("speed", "day", "first", "level", "debug", "edited")     # stats.flag_reason (없으면 예전 표시)

ADMIN_MESSAGES = {
    "not_admin": "관리자만 쓸 수 있어요.",
    "rates_invalid": "배율은 0.1부터 10까지 정할 수 있어요.",
    "season_name_invalid": f"시즌 이름은 1~{SEASON_NAME_MAX}자로 정해 주세요.",
    "season_confirm_mismatch": "확인으로 입력한 시즌 이름이 처음 이름과 달라요.",
    "version_invalid": "앱 버전을 읽지 못했어요.",
}


class AdminError(OnlineError):
    """보내기 전에 앱이 걸러낸 잘못된 값. code 는 서버 오류 이름과 같음 (rates_invalid 등)"""

    def __init__(self, code):
        self.code = code
        super().__init__(ADMIN_MESSAGES.get(code, "올바르지 않은 값이에요."))

    def matches(self, *names):
        return self.code in names


class AdminApiError(ApiError):
    """서버가 관리 동작을 거절함 (ApiError 그대로, 화면 글만 관리용 한국어)"""

    def __init__(self, err, text):
        super().__init__(err.status, err.code, err.message, err.details, err.hint, err.body)
        self.args = (text,)


def admin_message(err):
    """ApiError 중 관리 기능의 오류면 그 한국어, 아니면 None"""
    for name in (err.message, err.code):
        if name in ADMIN_MESSAGES:
            return ADMIN_MESSAGES[name]
    return None


def _number(v):
    """bool 이 아닌 유한한 수만 float 로 (아니면 None)"""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    v = float(v)
    return v if math.isfinite(v) else None


def clean_rates(d):
    """game_rates / admin_set_rates 결과 -> {키: float} (순수 함수). 없거나 범위 밖인 값은 1 (서버 game_rates 와 같은 규칙).
    서버가 numeric 을 글자로 보내도 받음"""
    d = d[0] if isinstance(d, list) and d else d
    d = d if isinstance(d, dict) else {}
    out = {}
    for k in RATE_KEYS:
        v = d.get(k)
        if isinstance(v, str):
            try:
                v = float(v)
            except ValueError:
                v = None
        v = _number(v)
        out[k] = v if v is not None and RATE_MIN <= v <= RATE_MAX else RATE_DEFAULT
    return out


def check_rates(rates):
    """보낼 배율 확인 (순수 함수): {키: 수}, 키는 RATE_KEYS 중, 값은 0.1 ~ 10, 하나 이상. 소수 둘째 자리로 반올림한 dict.
    아니면 AdminError('rates_invalid')"""
    if not isinstance(rates, dict) or not rates:
        raise AdminError("rates_invalid")
    out = {}
    for k, v in rates.items():
        n = _number(v)
        if k not in RATE_KEYS or n is None:
            raise AdminError("rates_invalid")
        n = round(n, 2)
        if not RATE_MIN <= n <= RATE_MAX:
            raise AdminError("rates_invalid")
        out[k] = n
    return out


def check_season_name(name, confirm):
    """새 시즌 이름 확인 (순수 함수): 앞뒤 빈칸을 뺀 이름이 1~40자이고 확인 글과 같아야 함. 정리한 이름.
    아니면 AdminError('season_name_invalid' / 'season_confirm_mismatch')"""
    nm = name.strip() if isinstance(name, str) else ""
    if not 1 <= len(nm) <= SEASON_NAME_MAX:
        raise AdminError("season_name_invalid")
    if (confirm.strip() if isinstance(confirm, str) else "") != nm:
        raise AdminError("season_confirm_mismatch")
    return nm


def _int(v, default=0):
    if isinstance(v, bool):
        return default
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def clean_flagged(rows):
    """admin_flagged 결과 정리 (순수 함수): [{user_id, nickname, level, total, flag_reason, updated_at}].
    user_id 가 없는 줄은 뺌. level 은 1 이상, total 은 0 이상 정수. flag_reason 은 글자 아니면 None"""
    out = []
    for r in rows or []:
        if not isinstance(r, dict) or not r.get("user_id"):
            continue
        reason = r.get("flag_reason")
        out.append({"user_id": r["user_id"], "nickname": str(r.get("nickname") or ""),
                    "level": max(_int(r.get("level"), 1), 1), "total": max(_int(r.get("total")), 0),
                    "flag_reason": reason if isinstance(reason, str) and reason else None,
                    "updated_at": r.get("updated_at")})
    return out


def clean_start(d, name):
    """admin_start_season 결과 -> {"season": int|None, "name": 글자, "archived": int}"""
    d = d[0] if isinstance(d, list) and d else d
    d = d if isinstance(d, dict) else {}
    sid = _int(d.get("season"), 0)
    return {"season": sid if sid > 0 else None, "name": str(d.get("name") or name),
            "archived": max(_int(d.get("archived")), 0)}


class Admin:
    """client: net.client.Client, auth: user_id 와 access_token() 을 가진 로그인 상태 (net.auth.Auth)"""

    def __init__(self, client, auth):
        self.client = client
        self.auth = auth

    def _need_login(self):
        if not self.auth.user_id or self.auth.access_token() is None:
            raise AuthError(401, "not_authenticated", "not_authenticated")

    def _rpc(self, name, args=None, login=True):
        if login:
            self._need_login()
        try:
            return self.client.rpc(name, args)
        except AuthError:
            raise
        except ApiError as e:
            text = admin_message(e)
            if text:
                raise AdminApiError(e, text) from e
            raise

    def rates(self):
        """지금 서버 배율 {exp, grow, coin, gem} (누구나)"""
        return clean_rates(self._rpc("game_rates", login=False))

    def set_rates(self, rates):
        """배율 바꾸기 (관리자·주인). rates: 바꿀 항목만 {키: 수}. 바꾼 뒤의 서버 배율 전체를 돌려줌"""
        body = check_rates(rates)
        return clean_rates(self._rpc("admin_set_rates", {"p_rates": body}))

    def current_season(self):
        """지금 시즌 (net.social.clean_season 모양, 누구나)"""
        return clean_season(self._rpc("current_season", login=False))

    def start_season(self, name, confirm, min_version):
        """새 시즌 시작 (관리자·주인, 되돌릴 수 없음). {"season", "name", "archived"(보관한 기록 수)}"""
        nm = check_season_name(name, confirm)
        if not isinstance(min_version, str) or not min_version.strip():
            raise AdminError("version_invalid")
        d = self._rpc("admin_start_season", {"p_name": nm, "p_confirm": confirm.strip(),
                                             "p_min_version": min_version.strip()})
        return clean_start(d, nm)

    def flagged(self):
        """매크로 의심 표시된 사람 목록 (clean_flagged 모양, 마지막으로 올린 순)"""
        return clean_flagged(self._rpc("admin_flagged"))

    def clear_flag(self, user_id):
        """의심 표시 풀기 (서버가 하루 칸도 다시 잡음)"""
        if not user_id:
            raise ValueError("user_id 가 필요해요")
        self._rpc("admin_clear_flag", {"target": user_id})
        return True

