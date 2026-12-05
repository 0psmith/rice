"""쌀먹 - 내 계정 (프로필, 계정 지우기, 새 계정 정리, 계정 합치기). 화면과 무관.
서버 약속: profiles 표, stats 표(본인 줄의 flagged, flag_reason 읽기)와 RPC my_profile / create_profile / report_device, Edge Function account-delete / account-cleanup-new / account-merge.
실패는 AccountError(code) 로 바꿔 화면이 code 로 고르고 str(err) 를 그대로 보여 줄 수 있게 합니다."""
import sys
import unicodedata

from ssalmeok.net.client import ApiError, AuthError, OnlineError, eq, friendly
from ssalmeok.update import updater
from ssalmeok.update.version import VERSION

NICK_MIN, NICK_MAX = 2, 12
KEEP_SAVES = ("primary", "secondary")       # 계정 합치기에서 남길 기록: 지금 로그인한 쪽 / 합쳐질 쪽
# PostgREST 가 보내는 SQLSTATE 중 닉네임에 해당하는 것 (겹침 / 검사 조건 위반)
_SQLSTATE = {"23505": "nickname_taken", "23514": "nickname_invalid"}


class AccountError(OnlineError):
    """계정 일 실패. code: nickname_taken / nickname_invalid / not_new / not_authenticated / bad_reply 등"""

    def __init__(self, code, message=None):
        self.code = code
        super().__init__(message or friendly(ApiError(400, code, code)))


def clean_nickname(nickname):
    """보낼 모양의 닉네임: NFC 로 맞추고 앞뒤 공백을 뺌 (검사는 하지 않음)"""
    return unicodedata.normalize("NFC", str(nickname or "")).strip()


def nickname_problem(nick):
    """clean_nickname 한 닉네임의 문제 글 (없으면 ""). 길이는 글자 수(한글·영문 모두 1자)로 셉니다.
    서버(profiles 트리거 profiles_check_nickname, char_length 2~12)와 같은 규칙이고, 겹치는지는 서버가 봅니다."""
    if len(nick) < NICK_MIN:
        return f"닉네임은 {NICK_MIN}자 이상으로 정해 주세요."
    if len(nick) > NICK_MAX:
        return f"닉네임은 {NICK_MAX}자까지예요 (지금 {len(nick)}자)."
    if any(unicodedata.category(c).startswith("C") for c in nick):
        return "닉네임에 쓸 수 없는 글자가 있어요."
    return ""


def check_nickname(nickname):
    """앞뒤 공백을 뺀 닉네임. 2~12자가 아니거나 보이지 않는 글자(제어 문자)가 있으면 AccountError('nickname_invalid').
    겹치는지는 서버가 봅니다."""
    nick = clean_nickname(nickname)
    problem = nickname_problem(nick)
    if problem:
        raise AccountError("nickname_invalid", problem)
    return nick


def os_name(platform=None):
    """서버에 알릴 운영체제 이름: 'windows' / 'mac' / 그 밖은 sys.platform (16자까지)"""
    p = sys.platform if platform is None else platform
    return {"win32": "windows", "darwin": "mac"}.get(p, str(p)[:16])


def _map(e):
    """ApiError -> AccountError (알려진 이름이면 그 code, 아니면 원래 오류 그대로)"""
    if isinstance(e, AuthError):
        return e
    for name in ("nickname_taken", "nickname_invalid", "not_new", "not_authenticated", "not_owner", "last_owner"):
        if e.matches(name):
            return AccountError(name)
    if e.code in _SQLSTATE:
        return AccountError(_SQLSTATE[e.code])
    return e


def _one(rows):
    """RPC 가 행 하나를 돌려주는 모양 (dict, [dict], [], None) 을 dict 또는 None 으로"""
    if isinstance(rows, list):
        rows = rows[0] if rows else None
    return rows if isinstance(rows, dict) and rows else None


class Account:
    """auth: user_id 와 access_token() 을 가진 로그인 상태 (net.auth.Auth)"""

    def __init__(self, client, auth):
        self.client = client
        self.auth = auth

    def _need_login(self):
        if not self.auth.user_id or self.auth.access_token() is None:
            raise AuthError(401, "not_authenticated", "not_authenticated")

    def my_profile(self):
        """내 프로필 {user_id, nickname, role, public_rank, created_at}. 아직 없으면(처음 로그인) None"""
        self._need_login()
        try:
            return _one(self.client.rpc("my_profile"))
        except ApiError as e:
            raise _map(e) from e

    def my_flag(self):
        """서버가 내 기록에 '의심' 표시를 했는지: (표시 여부, 까닭). 표시가 있으면 전체 순위에서 빠짐 (친구 순위에는 나옴).
        순위 요약(stats)의 본인 줄 flagged, flag_reason 을 읽습니다 (RLS 로 본인 줄은 늘 보임). 기록을 올린 적이 없으면 (False, None).
        까닭: 'speed' / 'day' / 'first' / 'level' / 'debug' / 'edited' 또는 None (예전 표시, 표시 없음, 모르는 모양).
        flag_reason 열이 없는 예전 서버(400)면 flagged 만 다시 읽습니다.
        표시는 서버 트리거만 정하고, 앱은 읽기만 합니다 (supabase/migrations/20261207000000_macro_guard.sql,
        20261210000000_tamper_guard.sql)."""
        self._need_login()
        mine = {"user_id": eq(self.auth.user_id)}
        try:
            row = _one(self.client.select("stats", "flagged,flag_reason", mine))
        except AuthError:
            raise
        except ApiError as e:
            if e.status != 400:
                raise
            row = _one(self.client.select("stats", "flagged", mine))
        if not (row and row.get("flagged") is True):
            return False, None
        reason = row.get("flag_reason")
        return True, reason if isinstance(reason, str) and reason else None

    def report_device(self, device_id, device_name, app_version=VERSION, os=None, edition=None):
        """이 기기의 앱 버전·운영체제·판을 서버(devices 표)에 알립니다 (로그인했을 때만 부름, 화면은 없음).
        os / edition 을 주지 않으면 지금 실행 중인 것 (os_name(), updater.edition())."""
        self._need_login()
        self.client.rpc("report_device", {"p_device_id": device_id, "p_device_name": device_name,
                                          "p_app_version": app_version, "p_os": os or os_name(),
                                          "p_edition": edition or updater.edition()})

    def create_profile(self, nickname):
        """처음 로그인한 사람의 프로필을 만듭니다. 만든 프로필"""
        nick = check_nickname(nickname)
        self._need_login()
        try:
            return _one(self.client.rpc("create_profile", {"nickname": nick}))
        except ApiError as e:
            raise _map(e) from e

    def update_profile(self, nickname=None, public_rank=None):
        """닉네임이나 전체 순위 공개 여부를 바꿉니다 (준 것만). 바뀐 프로필"""
        values = {}
        if nickname is not None:
            values["nickname"] = check_nickname(nickname)
        if public_rank is not None:
            values["public_rank"] = bool(public_rank)
        if not values:
            return self.my_profile()
        self._need_login()
        try:
            prof = _one(self.client.update("profiles", values, {"user_id": eq(self.auth.user_id)}))
        except ApiError as e:
            raise _map(e) from e
        if prof is None and "nickname" in values:     # 고친 줄이 없음 (프로필이 없음 등): 바뀐 것이 없으니 실패로
            raise AccountError("no_profile", "닉네임을 바꾸지 못했어요. 계정 창을 다시 열어 주세요.")
        return prof

    def _function(self, name, body=None, token=None):
        self._need_login()
        try:
            d = self.client.invoke(name, body, token=token)
        except ApiError as e:
            raise _map(e) from e
        if isinstance(d, dict) and d.get("error"):
            raise _map(ApiError(400, str(d["error"]), str(d["error"]), body=d))
        if not isinstance(d, dict) or not d.get("ok"):
            raise AccountError("bad_reply", "서버 응답 모양이 이상해요.")
        return d

    def delete_account(self):
        """내 계정과 서버의 모든 기록을 지웁니다. 끝나면 로그아웃합니다 (이 컴퓨터의 기록은 그대로)."""
        self._function("account-delete")
        try:
            self.auth.logout()
        except OnlineError:
            pass
        return True

    def cleanup_new_account(self):
        """방금 만들어진 빈 사용자(프로필 없음)를 지웁니다 ("다른 방법으로 이미 가입했어요"). 끝나면 로그아웃합니다.
        이미 쓰던 계정이면 AccountError('not_new')."""
        self._function("account-cleanup-new")
        try:
            self.auth.logout()
        except OnlineError:
            pass
        return True

    def merge_accounts(self, secondary_access_token, keep_save):
        """지금 로그인한 계정(주 계정)으로 다른 계정을 합칩니다. secondary_access_token 은 합쳐질 계정에 방금 로그인해
        받은 access token, keep_save 는 남길 기록 ('primary' 지금 계정 / 'secondary' 합쳐질 계정).
        서버가 합쳐질 사용자를 지워 풀려난 로그인 방법 목록(freed_providers)을 돌려줍니다.
        그 방법들은 이어서 auth.start_link 로 주 계정에 붙입니다."""
        if keep_save not in KEEP_SAVES:
            raise ValueError(f"keep_save 는 {KEEP_SAVES} 중 하나예요")
        if not secondary_access_token:
            raise AccountError("not_authenticated", "합칠 계정에 먼저 로그인해 주세요.")
        d = self._function("account-merge", {"secondary_access_token": secondary_access_token,
                                             "keep_save": keep_save})
        freed = d.get("freed_providers")
        return [str(p) for p in freed] if isinstance(freed, list) else []
