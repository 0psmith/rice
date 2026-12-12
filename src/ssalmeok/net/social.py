"""쌀먹 - 친구와 순위 (화면과 무관). 서버 약속: friendships 표와 RPC find_profiles / send_friend_request /
respond_friend_request / remove_friend / leaderboard / period_leaderboard / my_periods / friend_farm / set_role.
기간 순위(오늘·이번 주·이번 달)는 supabase/migrations/20261208000000_period_stats.sql: 날짜는 한국 시각, 주는 월요일 시작,
기간은 [d_from, d_to) (d_to 는 그 기간 다음 날). 예전 '이번 시즌' 기간과 프레스티지 회차(prestige) 칸은 없앴습니다 (이슈 #219:
서버는 예전 앱을 위해 그 기간·칸을 그대로 두지만 이 앱은 묻지도 읽지도 않음). 지금 초기화 번호(current_season)는 clean_season 으로 정리합니다.
서버가 보낸 오류(not_friend, not_owner 등)는 client.ApiError 그대로 올라가고, err.matches("not_friend") 로 고릅니다.
friend_farm 의 농장 카드 칸(평생 타자·클릭, 작물·동물·스킨·효과 수, 20270101000020_friend_card.sql, 이슈 #210)은
clean_card 로 읽습니다 (그 칸이 없는 예전 서버면 None: 화면은 예전 카드)."""
import datetime

from ssalmeok.core.farm import COUNT_MAX
from ssalmeok.net.client import AuthError, eq, in_

SCOPES = ("all", "friends")                 # 순위표: 전체 / 친구
PERIODS = ("day", "week", "month")          # 기간 순위: 오늘 / 이번 주 / 이번 달 (my_periods 도 이 셋)
RANK_PERIODS = PERIODS                      # 순위 창이 고르는 기간 (예전 '이번 시즌'은 없앰, 이슈 #219)
BACK_MAX = 366                              # 기간 순위 back(몇 번 전 기간)의 서버 한도
ROLES = ("user", "admin", "owner")     # 일반 / 관리자 / 주인 (주는 것은 주인만. 예전 펫 담당 'pet_admin' 은 없앰)
KST = datetime.timezone(datetime.timedelta(hours=9))
LEADERBOARD_LIMIT = 50
PENDING, ACCEPTED = "pending", "accepted"


CARD_KEYS = ("keys_all", "clicks_all", "crop_count", "animal_count", "skin_count", "effect_count")     # 농장 카드 칸
CARD_NEW = ("keys_all", "clicks_all", "crop_count", "skin_count", "effect_count")    # 이것이 다 없으면 예전 서버


def _card_count(v):
    """0~COUNT_MAX 의 정수(참·거짓 아님)면 그 값, 아니면 None"""
    if isinstance(v, bool) or not isinstance(v, int):
        return None
    return v if 0 <= v <= COUNT_MAX else None


def clean_card(data):
    """friend_farm 결과에서 농장 카드 칸 -> {keys_all, clicks_all, crop_count, animal_count, skin_count, effect_count} (정수).
    새 칸(CARD_NEW)이 하나도 없으면 예전 서버라 None (화면은 예전 카드). 칸이 있는데 값이 이상하면(음수·소수·글자·너무 큼)
    그 칸만 0. animal_count 가 이상하면 받은 동물 목록 길이"""
    if not isinstance(data, dict) or not any(k in data for k in CARD_NEW):
        return None
    out = {k: _card_count(data.get(k)) for k in CARD_KEYS}
    if out["animal_count"] is None:
        animals = data.get("animals")
        out["animal_count"] = len(animals) if isinstance(animals, list) else 0
    return {k: (0 if v is None else v) for k, v in out.items()}


def split_friendships(rows, me, nicknames=None):
    """friendships 행을 내 쪽에서 본 목록으로 나눕니다 (순수 함수).
    {"friends": [...], "incoming": [...받은 요청], "outgoing": [...보낸 요청]}, 각 항목 {id, user_id, nickname, since}.
    같은 사람이 두 번 나오지 않게 user_id 로 한 번만 넣습니다 (수락된 것이 먼저)."""
    nicknames = nicknames or {}
    out = {"friends": [], "incoming": [], "outgoing": []}
    seen = set()
    order = sorted((r for r in rows or [] if isinstance(r, dict)), key=lambda r: r.get("status") != ACCEPTED)
    for r in order:
        req, addr = r.get("requester"), r.get("addressee")
        if me not in (req, addr) or req == addr:
            continue
        other = addr if req == me else req
        if other in seen:
            continue
        seen.add(other)
        item = {"id": r.get("id"), "user_id": other, "nickname": nicknames.get(other, ""), "since": r.get("created_at")}
        if r.get("status") == ACCEPTED:
            out["friends"].append(item)
        elif r.get("status") == PENDING:
            out["incoming" if addr == me else "outgoing"].append(item)
    for k in out:
        out[k].sort(key=lambda i: (i["nickname"] or "", i["user_id"] or ""))
    return out


def parse_day(value):
    """서버 날짜 글자('2026-12-04', 뒤에 시각이 붙어도 됨) -> datetime.date. 모르는 값이면 None"""
    if isinstance(value, datetime.date):
        return value
    if not isinstance(value, str) or len(value) < 10:
        return None
    try:
        return datetime.date.fromisoformat(value[:10])
    except ValueError:
        return None


def kst_day(value):
    """서버 시각 글자('2026-11-30T15:00:00+00:00', 'Z' 도 됨) -> 한국 시각 날짜. 시각대가 없으면 한국 시각으로 봄.
    날짜만 있으면 그 날짜. 모르는 값이면 None"""
    if isinstance(value, datetime.datetime):
        t = value
    elif isinstance(value, datetime.date):
        return value
    elif isinstance(value, str) and len(value) >= 10:
        if len(value) == 10:
            return parse_day(value)
        try:
            t = datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=KST)
    return t.astimezone(KST).date()


def clean_season(rows):
    """current_season 결과(지금 초기화 번호) -> {"id": int, "name": str, "started_at": 글자, "start_day": 한국 시각 date|None} (순수 함수).
    서버는 줄 목록(표)으로 주지만 dict 하나여도 받음. 없거나 이상하면 None"""
    if isinstance(rows, list):
        rows = rows[0] if rows else None
    if not isinstance(rows, dict):
        return None
    try:
        sid = int(rows.get("id"))
    except (TypeError, ValueError):
        return None
    if isinstance(rows.get("id"), bool) or sid < 1:
        return None
    name = rows.get("name")
    name = name.strip() if isinstance(name, str) else ""
    return {"id": sid, "name": name or f"초기화 {sid}", "started_at": rows.get("started_at"),
            "start_day": kst_day(rows.get("started_at"))}


def _count(value):
    """횟수 칸: 0 이상 정수 (모르는 값이면 0). 서버 bigint 가 글자로 올 때도 받음"""
    try:
        n = int(value)
    except (TypeError, ValueError):
        return 0
    return max(n, 0)


def clean_period_row(r):
    """기간 순위 한 줄 정리 (순수 함수): presses 는 0 이상 정수, d_from / d_to 는 date (모르면 None). dict 가 아니면 None"""
    if not isinstance(r, dict):
        return None
    return dict(r, presses=_count(r.get("presses")), d_from=parse_day(r.get("d_from")), d_to=parse_day(r.get("d_to")))


def clean_my_periods(rows):
    """my_periods 결과 -> {"day"|"week"|"month": {"presses", "d_from", "d_to"}} (순수 함수). 모르는 기간·이상한 줄은 뺌"""
    out = {}
    for r in rows or []:
        if not isinstance(r, dict) or r.get("period") not in PERIODS or r["period"] in out:
            continue
        out[r["period"]] = {"presses": _count(r.get("presses")),
                            "d_from": parse_day(r.get("d_from")), "d_to": parse_day(r.get("d_to"))}
    return out


class Social:
    """auth: user_id 와 access_token() 을 가진 로그인 상태 (net.auth.Auth)"""

    def __init__(self, client, auth):
        self.client = client
        self.auth = auth

    def _need_login(self):
        if not self.auth.user_id or self.auth.access_token() is None:
            raise AuthError(401, "not_authenticated", "not_authenticated")

    def leaderboard(self, scope="all", limit=LEADERBOARD_LIMIT):
        """순위표 [{rank, user_id, nickname, level, total, animal_count, skin}] (서버가 더 주는 칸은 그대로)"""
        if scope not in SCOPES:
            raise ValueError(f"scope 는 {SCOPES} 중 하나예요")
        self._need_login()
        # 서버(leaderboard RPC)는 전체 순위를 'global' 로 받음
        rows = self.client.rpc("leaderboard", {"scope": "global" if scope == "all" else scope, "lim": int(limit)})
        return [r for r in rows or [] if isinstance(r, dict)]

    def period_leaderboard(self, scope="all", period="day", back=0, limit=LEADERBOARD_LIMIT):
        """기간 순위표 [{rank, user_id, nickname, presses, level, animal_count, skin, d_from, d_to}] (clean_period_row 모양).
        period: 'day' / 'week' / 'month', back: 0 = 이번, 1 = 지난번.
        그 기간에 친 수(presses) 순이고 0 인 사람은 빠집니다."""
        if scope not in SCOPES:
            raise ValueError(f"scope 는 {SCOPES} 중 하나예요")
        if period not in RANK_PERIODS:
            raise ValueError(f"period 는 {RANK_PERIODS} 중 하나예요")
        if isinstance(back, bool) or not isinstance(back, int) or not 0 <= back <= BACK_MAX:
            raise ValueError(f"back 은 0~{BACK_MAX} 정수예요")
        self._need_login()
        rows = self.client.rpc("period_leaderboard", {"scope": "global" if scope == "all" else scope,
                                                      "period": period, "back": back, "lim": int(limit)})
        return [c for c in (clean_period_row(r) for r in rows or []) if c is not None]

    def my_periods(self):
        """내 오늘·이번 주·이번 달 친 수 {"day"|"week"|"month": {"presses", "d_from", "d_to"}} (clean_my_periods 모양)"""
        self._need_login()
        return clean_my_periods(self.client.rpc("my_periods"))

    def find_profiles(self, query, include_self=False):
        """닉네임으로 사람 찾기 [{user_id, nickname, role}]. 빈 글이면 []. 나는 기본으로 뺍니다
        (include_self: 닉네임 자동완성이 권한·우편 받는 사람 칸에서 나도 보이게)"""
        q = str(query or "").strip()
        if not q:
            return []
        self._need_login()
        rows = self.client.rpc("find_profiles", {"query": q})
        return [r for r in rows or [] if isinstance(r, dict) and (include_self or r.get("user_id") != self.auth.user_id)]

    def send_friend_request(self, user_id):
        self._need_login()
        return self.client.rpc("send_friend_request", {"target": user_id})

    def respond_friend_request(self, request_id, accept):
        """받은 요청 수락(accept=True) / 거절"""
        self._need_login()
        return self.client.rpc("respond_friend_request", {"request_id": int(request_id), "accept": bool(accept)})

    def remove_friend(self, user_id):
        """친구 끊기 (보낸 요청 취소에도 씀)"""
        self._need_login()
        return self.client.rpc("remove_friend", {"other": user_id})

    def friends(self):
        """split_friendships 모양의 친구·요청 목록 (닉네임 포함)"""
        self._need_login()
        me = self.auth.user_id
        rows = self.client.select("friendships", "id,requester,addressee,status,created_at",
                                  {"or": f"(requester.eq.{me},addressee.eq.{me})"}, order="created_at.asc")
        others = sorted({r.get(k) for r in rows for k in ("requester", "addressee")} - {me, None})
        names = {}
        if others:
            for p in self.client.select("profiles", "user_id,nickname", {"user_id": in_(others)}):
                names[p.get("user_id")] = p.get("nickname") or ""
        return split_friendships(rows, me, names)

    def my_friends(self):
        """RPC my_friends 한 번으로 친구·받은 요청·보낸 요청 목록 (friends() 와 같은 모양, 닉네임 포함).
        서버 줄: {id, user_id, nickname, status, direction(friend/incoming/outgoing), created_at}"""
        self._need_login()
        out = {"friends": [], "incoming": [], "outgoing": []}
        where = {"friend": "friends", "incoming": "incoming", "outgoing": "outgoing"}
        seen = set()
        for r in self.client.rpc("my_friends") or []:
            if not isinstance(r, dict) or r.get("direction") not in where or not r.get("user_id"):
                continue
            if r["user_id"] in seen or r["user_id"] == self.auth.user_id:
                continue
            seen.add(r["user_id"])
            out[where[r["direction"]]].append({"id": r.get("id"), "user_id": r["user_id"],
                                               "nickname": r.get("nickname") or "", "since": r.get("created_at")})
        for k in out:
            out[k].sort(key=lambda i: (i["nickname"].lower(), i["user_id"]))
        return out

    def friend_farm(self, user_id):
        """친구의 농장 요약 (서버가 정한 모양 그대로, 친구가 아니면 ApiError not_friend).
        기록을 올린 적이 없으면 None. 농장 카드 칸은 clean_card 로 읽음"""
        self._need_login()
        d = self.client.rpc("friend_farm", {"other": user_id})
        if isinstance(d, list):
            d = d[0] if d else None
        return d

    def set_role(self, user_id, role):
        """권한 바꾸기 (owner 만, 아니면 ApiError not_owner)"""
        if role not in ROLES:
            raise ValueError(f"role 은 {ROLES} 중 하나예요")
        self._need_login()
        return self.client.rpc("set_role", {"target": user_id, "new_role": role})
