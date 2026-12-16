"""쌀먹 - 관리자 기능 (화면과 무관). 관리 창(ui/windows/admin.py)이 씁니다.
서버 약속 (supabase/migrations/20261211000000_admin.sql, 20261214000000_policy.sql,
계획 docs/plans/2026-12-04-관리자-기능.md, docs/plans/2026-12-04-정책-예약-적용.md):
- game_policy() -> {"version", "now", "rates": 지금 배율 일곱 칸, "next": {"rates", "at"} 또는 null} (누구나).
  예전 서버면 game_rates() (지금 배율만).
- admin_set_rates(p_rates, p_at) -> {"rates": 예약한 배율, "at": 적용 시각} (관리자·주인만). 바로 바꾸지 않고 예약합니다.
  p_at 을 보내지 않으면 서버가 2분 뒤(분 단위로 올림)로 정함. 90초 안쪽이면 policy_too_soon, 30일 넘으면 policy_too_late.
  배수는 0.1 ~ 10, 뽑기 동물 확률(gacha_animal)은 0.01 ~ 1, 서버가 소수 둘째 자리로 반올림. 보내지 않은 칸은 가장 늦은 예약
  (없으면 지금 값)을 이어 받음. 남은 예약은 새 예약 하나로 바뀜.
- admin_policy_status() -> 받아 간 사람 수 (clean_status 모양, 관리자·주인만).
- current_season() -> (id, name, started_at): 지금 초기화 번호 (누구나, net/social.py 의 clean_season 으로 정리).
- admin_full_reset(p_confirm, p_min_version) -> {season, archived, saves, welcome}: 관리자 전체 초기화 (이슈 #219,
  supabase/migrations/20270101000000_full_reset.sql). p_confirm 은 확인 문구 RESET_PHRASE 그대로여야 함.
  p_min_version 보다 낮은 앱은 그 뒤로 기록을 올리지 못함 (서버 min_app_version, 낮추지는 않음). 예전 새 시즌 시작
  (admin_start_season)은 없앴습니다.
- admin_flagged() -> 매크로 의심 표시된 사람 [{user_id, nickname, level, total, flag_reason, updated_at}].
  admin_clear_flag(target) 로 풉니다.
- game_notice() -> {"text", "updated_at"} (누구나), admin_set_notice(p_text) -> 같은 모양 (관리자·주인만, 바로 바뀜).
  공지는 0 ~ 4000자 (net/notice.py 의 NOTICE_MAX), 넘으면 notice_invalid. 서버는 supabase/migrations/20261217000000_notice.sql.
- admin_sets()·admin_save_set(p_id, p_def)·admin_delete_set(p_id) -> 세트 도전과제 목록·저장·지우기 (관리자·주인만, 이슈 #262).
- quest_config() -> 퀘스트 설정 (누구나), admin_set_quests(p_defs) -> 정리한 설정 전체 (관리자·주인만, 바로 바뀜, 예약 없음).
  보내지 않은 칸은 그대로, 이상한 줄·있던 id 지우기·종류 바꾸기는 거절(quest_config_invalid). 서버는 20261231000000_quests.sql.
관리 동작은 모두 서버가 권한을 다시 확인합니다 (아니면 not_admin). 서버 오류 이름은 ADMIN_MESSAGES 의 한국어로 바꿔
AdminApiError 로 올리고 (err.matches("not_admin") 로 고름), 앱에서 먼저 걸러낸 잘못된 값은 AdminError 입니다.
로그인이 풀린 것(AuthError)은 그대로 올립니다 (OnlineService 가 로그아웃 처리)."""
import math

from ssalmeok.core.balance.quests import SETS_MAX
from ssalmeok.core.balance.rates import DEFAULT_RATES, RATE_KEYS, RATE_MAX, RATE_MIN, RATE_RANGES
from ssalmeok.core.quest import SET_ID_RE, clean_config, config_problems
from ssalmeok.core.quest import clean_set as clean_quest_set
from ssalmeok.net import policy as P
from ssalmeok.net.client import ApiError, AuthError, OnlineError
from ssalmeok.net.notice import NOTICE_MAX, clean_notice
from ssalmeok.net.social import clean_season

RATE_DEFAULT = 1.0              # 배수의 기본값 (칸마다는 DEFAULT_RATES, 뽑기 동물 확률은 0.2)
SOON_SECONDS = 90               # 예약 시각은 서버 시각으로 지금부터 이만큼 뒤부터 (서버와 같음)
LATE_SECONDS = 30 * 24 * 3600   # 그리고 이만큼 안 (30일)
RESET_PHRASE = "전체 초기화"     # 관리자 전체 초기화 확인 문구 (서버 admin_full_reset 과 같음)
FLAG_REASONS = ("speed", "day", "first", "level", "debug", "edited")     # stats.flag_reason (없으면 예전 표시)

ADMIN_MESSAGES = {
    "not_admin": "관리자만 쓸 수 있어요.",
    "rates_invalid": "배율은 0.1부터 10까지(뽑기 동물 확률은 1%부터 100%까지) 정할 수 있어요.",
    "policy_too_soon": "적용 시각이 너무 가까워요. 지금부터 2분 뒤 이후로 정해 주세요.",
    "policy_too_late": "적용 시각은 30일 안으로 정해 주세요.",
    "reset_confirm_mismatch": f"확인 문구가 달라요. '{RESET_PHRASE}'를 그대로 입력해 주세요.",
    "version_invalid": "앱 버전을 읽지 못했어요.",
    "notice_invalid": f"공지는 {NOTICE_MAX:,}자까지 쓸 수 있어요.",
    "notice_missing": "서버에 아직 공지 기능이 없어요. 서버를 먼저 새로 맞춰야 해요.",
    # 오락실 (net/arcade.py 의 ARCADE_MESSAGES 가 이 글을 그대로 씀)
    "arcade_game_invalid": "아직 없는 게임이에요.",
    "arcade_busy": "게임을 너무 자주 시작했어요. 잠시 뒤에 다시 해 주세요.",
    "arcade_run_invalid": "이 판은 이미 끝났거나 인정되지 않아요.",
    "arcade_config_invalid": "오락실 설정 값이 올바르지 않아요.",
    # 운영 우편 (net/mail.py, supabase/migrations/20261222000000_mail.sql). mail_title·mail_body·mail_reward 는 앱의 검사만 씀
    "mail_invalid": "우편 값이 올바르지 않아요. 제목은 1~40자, 내용은 500자까지, 보석은 0~1,000, 코인은 0~10,000,000, 물건은 20줄까지예요.",
    "mail_title": "제목은 1~40자로 써 주세요.",
    "mail_body": "내용은 500자까지 쓸 수 있어요.",
    "mail_reward": "보석은 0~1,000개, 코인은 0~10,000,000까지 정할 수 있어요.",
    "mail_items": "보낼 물건이 맞지 않아요 (20줄까지, 줄마다 개수 1~100).",
    "mail_to_invalid": "받는 사람을 정해 주세요. 닉네임은 한 번에 100명까지예요.",
    "mail_unknown_nickname": "없는 닉네임이 있어서 보내지 않았어요.",
    "mail_expiry_invalid": "기한은 지금부터 10분 뒤부터 365일 안으로 정해 주세요.",
    # 플레이 기록 (net/game_log.py, supabase/migrations/20261223000000_game_log.sql)
    "game_log_unknown_nickname": "그 닉네임을 찾지 못했어요.",
    "game_log_invalid": "기록 값이 올바르지 않아요.",
    "game_log_limit": "플레이 기록을 하루에 보낼 수 있는 양을 넘었어요.",
    # 퀘스트 설정 (net/quest.py, supabase/migrations/20261231000000_quests.sql)
    "quest_config_invalid": "퀘스트 설정 값이 올바르지 않아요. 범위를 벗어났거나, 있던 줄을 지우거나 종류를 바꿨어요.",
    "quest_missing": "서버에 아직 퀘스트 기능이 없어요. 서버를 먼저 새로 맞춰야 해요.",
    # 세트 도전과제 (콘텐츠 관리 창 '도전과제' 탭, supabase/migrations/20270101000060_collect_sets.sql)
    "set_invalid": "도전과제 값이 올바르지 않아요. 이름, 모을 것, 필요 수, 보상을 확인해 주세요.",
    "set_missing": "이미 삭제된 도전과제예요. 목록을 새로 고쳐 주세요.",
    "set_limit": f"도전과제는 {SETS_MAX}개까지 만들 수 있어요.",
    "set_unsupported": "서버에 아직 아이템 모으기 도전과제 기능이 없어요. 서버를 먼저 새로 맞춰야 해요.",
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
    """game_rates / admin_set_rates 결과 -> {키: float} (순수 함수). 없거나 범위 밖인 값은 그 칸의 기본값
    (서버 game_rates 와 같은 규칙). 서버가 numeric 을 글자로 보내도 받음"""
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
        lo, hi = RATE_RANGES[k]
        out[k] = v if v is not None and lo <= v <= hi else DEFAULT_RATES[k]
    return out


def check_rates(rates):
    """보낼 배율 확인 (순수 함수): {키: 수}, 키는 RATE_KEYS 중, 값은 그 칸의 범위 안 (배수 0.1 ~ 10, 뽑기 동물 확률 0.01 ~ 1),
    하나 이상. 소수 둘째 자리로 반올림한 dict. 아니면 AdminError('rates_invalid')"""
    if not isinstance(rates, dict) or not rates:
        raise AdminError("rates_invalid")
    out = {}
    for k, v in rates.items():
        n = _number(v)
        if k not in RATE_KEYS or n is None:
            raise AdminError("rates_invalid")
        n = round(n, 2)
        lo, hi = RATE_RANGES[k]
        if not lo <= n <= hi:
            raise AdminError("rates_invalid")
        out[k] = n
    return out


def check_at(at, now):
    """보낼 적용 시각 확인 (순수 함수): None(서버가 2분 뒤로 정함) 이거나 서버 시각 now 로 90초 뒤 ~ 30일 안.
    아니면 AdminError('policy_too_soon' / 'policy_too_late')"""
    if at is None:
        return None
    if at < now + SOON_SECONDS:
        raise AdminError("policy_too_soon")
    if at > now + LATE_SECONDS:
        raise AdminError("policy_too_late")
    return at


def clean_set(d):
    """admin_set_rates 결과 -> {"rates": 예약한 배율 일곱 칸, "at": 적용 시각(epoch 초) 또는 None}.
    맨 위에만 배율이 있는 답(예전 모양)도 받음"""
    d = d[0] if isinstance(d, list) and d else d
    d = d if isinstance(d, dict) else {}
    return {"rates": clean_rates(d.get("rates") if isinstance(d.get("rates"), dict) else d), "at": P.parse_time(d.get("at"))}


def clean_status(d):
    """admin_policy_status 결과 정리 (순수 함수):
    {"version", "now", "rates_next": {"rates", "at"} 또는 None, "content_next": [{"kind", "id", "at"}] (이른 순),
     "online", "seen", "users": [{"nickname", "version", "app_version", "seen_at"}] (seen_at 늦은 순)}. 시각은 epoch 초"""
    d = d[0] if isinstance(d, list) and d else d
    d = d if isinstance(d, dict) else {}
    nxt = d.get("rates_next")
    rates_next = None
    if isinstance(nxt, dict) and isinstance(nxt.get("rates"), dict) and P.parse_time(nxt.get("at")) is not None:
        rates_next = {"rates": clean_rates(nxt["rates"]), "at": P.parse_time(nxt.get("at"))}
    content = []
    for c in d.get("content_next") or []:
        if isinstance(c, dict) and isinstance(c.get("kind"), str) and isinstance(c.get("id"), str) \
                and P.parse_time(c.get("at")) is not None:
            content.append({"kind": c["kind"], "id": c["id"], "at": P.parse_time(c["at"])})
    content.sort(key=lambda c: c["at"])
    users = []
    for u in d.get("users") or []:
        if not isinstance(u, dict):
            continue
        nick, app = u.get("nickname"), u.get("app_version")
        users.append({"nickname": nick if isinstance(nick, str) and nick else None,
                      "version": max(_int(u.get("version"), 0), 0),
                      "app_version": app if isinstance(app, str) and app else None,
                      "seen_at": P.parse_time(u.get("seen_at"))})
    users.sort(key=lambda u: -(u["seen_at"] or 0))
    online = max(_int(d.get("online")), 0)
    return {"version": max(_int(d.get("version")), 0), "now": P.parse_time(d.get("now")), "rates_next": rates_next,
            "content_next": content, "online": online, "seen": min(max(_int(d.get("seen")), 0), online),
            "users": users}


def check_reset_phrase(confirm):
    """전체 초기화 확인 문구 (순수 함수): 앞뒤 빈칸을 뺀 글이 RESET_PHRASE 와 같아야 함. 정리한 글.
    아니면 AdminError('reset_confirm_mismatch')"""
    text = confirm.strip() if isinstance(confirm, str) else ""
    if text != RESET_PHRASE:
        raise AdminError("reset_confirm_mismatch")
    return text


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


def clean_reset(d):
    """admin_full_reset 결과 -> {"season": int|None (새 초기화 번호), "archived": int, "saves": int, "welcome": int}"""
    d = d[0] if isinstance(d, list) and d else d
    d = d if isinstance(d, dict) else {}
    sid = _int(d.get("season"), 0)
    return {"season": sid if sid > 0 else None, "archived": max(_int(d.get("archived")), 0),
            "saves": max(_int(d.get("saves")), 0), "welcome": max(_int(d.get("welcome")), 0)}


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
        """지금 서버 배율 일곱 칸 (누구나)"""
        return clean_rates(self._rpc("game_rates", login=False))

    def policy(self):
        """지금 배율과 다음 예약 {"rates", "next": {"rates", "at"} 또는 None, "version", "now"} (누구나).
        예전 서버(game_policy 없음)면 game_rates 로 지금 배율만 (next None). 서버 시각도 맞춥니다"""
        try:
            return P.game_policy(self.client)
        except ApiError as e:
            if not P.missing_function(e):
                raise
        return {"rates": self.rates(), "next": None, "version": None, "now": None}

    def set_rates(self, rates, at=None):
        """배율 예약 (관리자·주인). rates: 바꿀 칸만 {키: 수}. at: 적용 시각 (epoch 초, None 이면 서버가 2분 뒤로 정함).
        {"rates": 예약한 배율 일곱 칸, "at": 적용 시각} 을 돌려줌"""
        body = check_rates(rates)
        args = {"p_rates": body}
        if at is not None:
            check_at(at, P.server_now())
            args["p_at"] = P.iso_time(at)
        return clean_set(self._rpc("admin_set_rates", args))

    def status(self):
        """받아 간 사람 수와 예약 (clean_status 모양, 관리자·주인). 서버 시각도 맞춥니다"""
        got = clean_status(self._rpc("admin_policy_status"))
        if got["now"] is not None:
            P.CLOCK.observe(got["now"])
        return got

    def current_season(self):
        """지금 초기화 번호 (net.social.clean_season 모양, 누구나)"""
        return clean_season(self._rpc("current_season", login=False))

    def full_reset(self, confirm, min_version):
        """관리자 전체 초기화 (관리자·주인, 되돌릴 수 없음). {"season", "archived", "saves", "welcome"} (clean_reset 모양)"""
        text = check_reset_phrase(confirm)
        if not isinstance(min_version, str) or not min_version.strip():
            raise AdminError("version_invalid")
        return clean_reset(self._rpc("admin_full_reset", {"p_confirm": text, "p_min_version": min_version.strip()}))

    def flagged(self):
        """매크로 의심 표시된 사람 목록 (clean_flagged 모양, 마지막으로 올린 순)"""
        return clean_flagged(self._rpc("admin_flagged"))

    def clear_flag(self, user_id):
        """의심 표시 풀기 (서버가 하루 칸도 다시 잡음)"""
        if not user_id:
            raise ValueError("user_id 가 필요해요")
        self._rpc("admin_clear_flag", {"target": user_id})
        return True

    def notice(self):
        """지금 서버 공지 {"text", "updated_at"} (누구나). 서버에 공지 기능이 없으면 AdminError("notice_missing")"""
        try:
            return clean_notice(self._rpc("game_notice", login=False))
        except ApiError as e:
            if P.missing_function(e):
                raise AdminError("notice_missing") from e
            raise

    def set_notice(self, text):
        """공지 바꾸기 (관리자·주인, 바로 바뀜). 서버가 정리한 공지 {"text", "updated_at"} 를 돌려줌"""
        if not isinstance(text, str):
            raise AdminError("notice_invalid")
        text = text.replace("\r\n", "\n").rstrip(" \t\n")
        if len(text) > NOTICE_MAX:
            raise AdminError("notice_invalid")
        try:
            return clean_notice(self._rpc("admin_set_notice", {"p_text": text}))
        except ApiError as e:
            if P.missing_function(e):
                raise AdminError("notice_missing") from e
            raise

    def quests(self):
        """지금 퀘스트 설정 (core.quest.clean_config 모양, 누구나). 서버에 퀘스트 기능이 없으면 AdminError("quest_missing")"""
        try:
            raw = self._rpc("quest_config", login=False)
        except ApiError as e:
            if P.missing_function(e):
                raise AdminError("quest_missing") from e
            raise
        raw = raw[0] if isinstance(raw, list) and len(raw) == 1 else raw
        if not isinstance(raw, dict):
            raise AdminError("quest_config_invalid")
        return clean_config(raw)

    def set_quests(self, defs):
        """퀘스트 설정 바꾸기 (관리자·주인, 바로 바뀜). defs: 바꿀 칸({"daily", "weekly", "achievements"} 중)만.
        앱에서 먼저 config_problems 로 거르고(서버 admin_set_quests 가 거절하는 것), 서버가 정리한 설정 전체를 돌려줌"""
        if not isinstance(defs, dict) or not defs or set(defs) - {"daily", "weekly", "achievements"} or config_problems(defs):
            raise AdminError("quest_config_invalid")
        try:
            got = self._rpc("admin_set_quests", {"p_defs": defs})
        except ApiError as e:
            if P.missing_function(e):
                raise AdminError("quest_missing") from e
            raise
        return clean_config(got[0] if isinstance(got, list) and len(got) == 1 else got)

    # ----- 세트 도전과제 (이슈 #262) -----
    def _set_rpc(self, name, args=None):
        try:
            return self._rpc(name, args)
        except ApiError as e:
            if P.missing_function(e):
                raise AdminError("set_unsupported") from e
            raise

    def sets(self):
        """세트 도전과제 목록 (숨긴 것 포함, 관리자·주인): core.quest.clean_set 모양 + "claimed": 받은 사람 수"""
        got = self._set_rpc("admin_sets")
        out = []
        for raw in got if isinstance(got, list) else []:
            row = clean_quest_set(raw)
            if row is not None:
                row["claimed"] = max(_int(raw.get("claimed")), 0)
                out.append(row)
        return out

    def save_set(self, sid, data):
        """세트 저장 (관리자·주인, 바로 바뀜). sid: 고칠 id, 새로 만들면 None (번호는 서버가 매김).
        data: {"name", "need", "count", "gems", "items"[, "hidden"]}. 저장된 줄(clean_set 모양)을 돌려줌"""
        row = clean_quest_set(dict(data, id=sid or "set_1"))
        if row is None:
            raise AdminError("set_invalid")
        row.pop("id")
        got = self._set_rpc("admin_save_set", {"p_id": sid, "p_def": row})
        return clean_quest_set(got[0] if isinstance(got, list) and len(got) == 1 else got)

    def delete_set(self, sid):
        """세트 지우기 (관리자·주인). 이미 준 보상은 그대로, 아직 안 받은 사람은 더 받을 수 없음"""
        if not isinstance(sid, str) or not SET_ID_RE.fullmatch(sid):
            raise AdminError("set_missing")
        self._set_rpc("admin_delete_set", {"p_id": sid})
        return True
