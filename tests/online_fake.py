"""온라인 화면 테스트용 가짜 Supabase (계정·기록·친구를 기억하는 서버). net_fake.FakeSupabase 위에 길을 정해 둡니다.
토큰은 'acc-<사용자>' / 'ref-<사용자>', 로그인 코드는 'code-<사용자>' 모양입니다. 진짜 네트워크와 진짜 저장 폴더는 쓰지 않습니다."""
import datetime
import time
import urllib.error
import urllib.request

from net_fake import FakeSupabase, token_response

from ssalmeok.net.client import Client

KEY = "sb_publishable_test"


def iso(t=None):
    return datetime.datetime.fromtimestamp(time.time() if t is None else t, datetime.timezone.utc).isoformat()


class MemStore:
    """로그인 기억 저장소 흉내 (운영체제 보안 저장소 대신)"""

    def __init__(self, token=None):
        self.token = token

    def load(self):
        return self.token

    def save(self, t):
        self.token = t
        return True

    def delete(self):
        self.token = None


def err(code, status=400):
    return status, {"code": "P0001", "message": code}


class FakeCloud:
    def __init__(self):
        self.srv = FakeSupabase()
        self.users = {}             # uid -> {"profile": dict|None, "save": dict|None, "providers": [..]}
        self.taken = set()          # 이미 쓰는 닉네임 (소문자)
        self.refresh_ok = True
        self.slow_save = 0.0        # 기록 올리기를 이만큼 늦게 답함 (끌 때 시간 제한 확인)
        self.leaders = []
        self.friend_rows = []
        self.farms = {}
        self.merged = []
        s = self.srv
        s.on("POST", "/auth/v1/token", self._token)
        s.on("GET", "/auth/v1/user", self._user)
        s.on("POST", "/auth/v1/logout", (204, None))
        s.on("GET", "/auth/v1/user/identities/authorize", (200, {"url": "https://example.invalid/link"}))
        s.on("POST", "/rest/v1/rpc/my_profile", self._my_profile)
        s.on("POST", "/rest/v1/rpc/create_profile", self._create_profile)
        s.on("PATCH", "/rest/v1/profiles", self._patch_profile)
        s.on("GET", "/rest/v1/saves", self._get_save)
        s.on("POST", "/rest/v1/saves", self._put_save)
        s.on("POST", "/functions/v1/account-merge", self._merge)
        s.on("POST", "/functions/v1/account-cleanup-new", self._cleanup)
        s.on("POST", "/functions/v1/account-delete", self._delete)
        s.on("POST", "/rest/v1/rpc/leaderboard", lambda r: (200, self.leaders))
        s.on("POST", "/rest/v1/rpc/my_friends", lambda r: (200, self.friend_rows))
        s.on("POST", "/rest/v1/rpc/friend_farm", self._friend_farm)
        s.on("POST", "/rest/v1/rpc/find_profiles", self._find)
        s.on("POST", "/rest/v1/rpc/set_role", self._set_role)
        s.on("POST", "/rest/v1/rpc/send_friend_request", (200, {"id": 9, "status": "pending"}))
        s.on("GET", "/rest/v1/pets", (200, []))                 # 서버 펫 (창이 만드는 PetSync 가 읽음): 없음

    @property
    def url(self):
        return self.srv.url

    def client(self):
        return Client(self.srv.url, KEY, sleep=lambda s: None)

    def close(self):
        self.srv.close()

    # ----- 사용자 -----
    def add_user(self, uid, nickname=None, role="user", providers=("google",), save=None):
        prof = None if nickname is None else {"user_id": uid, "nickname": nickname, "role": role, "public_rank": True}
        self.users[uid] = {"profile": prof, "save": save, "providers": list(providers)}
        if nickname:
            self.taken.add(nickname.lower())
        return self.users[uid]

    def identities(self, uid):
        return [{"identity_id": f"id-{p}-{uid}", "id": f"{p}-sub-{uid}", "provider": p, "identity_data": {}}
                for p in self.users[uid]["providers"]]

    def uid_of(self, req):
        a = req.headers.get("authorization", "")
        return a[len("Bearer acc-"):] if a.startswith("Bearer acc-") else None

    def _session(self, uid):
        return token_response(user_id=uid, access=f"acc-{uid}", refresh=f"ref-{uid}", identities=self.identities(uid))

    def _token(self, req):
        body = req.json() or {}
        if req.query.get("grant_type") == "pkce":
            uid = str(body.get("auth_code", ""))[len("code-"):]
        else:
            if not self.refresh_ok:
                return 400, {"error_code": "refresh_token_not_found", "msg": "bad"}
            uid = str(body.get("refresh_token", ""))[len("ref-"):]
        if uid not in self.users:
            self.add_user(uid)
        return 200, self._session(uid)

    def _user(self, req):
        uid = self.uid_of(req)
        if uid not in self.users:
            return 401, {"error_code": "bad_jwt", "msg": "no"}
        return 200, {"id": uid, "email": "", "identities": self.identities(uid)}

    def _my_profile(self, req):
        u = self.users.get(self.uid_of(req))
        return 200, (u or {}).get("profile")

    def _create_profile(self, req):
        uid = self.uid_of(req)
        nick = (req.json() or {}).get("nickname", "")
        if nick.lower() in self.taken:
            return err("nickname_taken")
        self.taken.add(nick.lower())
        self.users[uid]["profile"] = {"user_id": uid, "nickname": nick, "role": "user", "public_rank": True}
        return 200, self.users[uid]["profile"]

    def _patch_profile(self, req):
        uid = self.uid_of(req)
        prof = self.users[uid]["profile"]
        prof.update(req.json() or {})
        return 200, [prof]

    def _get_save(self, req):
        uid = req.query.get("user_id", "")[3:]
        if uid != self.uid_of(req):
            return 200, []
        row = self.users.get(uid, {}).get("save")
        return 200, [dict(row)] if row else []

    def _put_save(self, req):
        if self.slow_save:
            time.sleep(self.slow_save)
        uid = self.uid_of(req)
        row = dict(req.json(), updated_at=iso())
        self.users[uid]["save"] = row
        return 201, [row]

    def _merge(self, req):
        uid = self.uid_of(req)
        body = req.json() or {}
        other = str(body.get("secondary_access_token", ""))[len("acc-"):]
        if other == uid:
            return 400, {"error": "same_user"}
        sec = self.users.pop(other)
        if body.get("keep_save") == "secondary" and sec["save"]:
            self.users[uid]["save"] = dict(sec["save"], user_id=uid, updated_at=iso())
        self.merged.append((uid, other, body.get("keep_save")))
        return 200, {"ok": True, "freed_providers": sec["providers"], "role": "user", "kept_save": body.get("keep_save")}

    def _cleanup(self, req):
        self.users.pop(self.uid_of(req), None)
        return 200, {"ok": True}

    def _delete(self, req):
        self.users.pop(self.uid_of(req), None)
        return 200, {"ok": True}

    def _friend_farm(self, req):
        other = (req.json() or {}).get("other")
        if other not in self.farms:
            return err("not_friend")
        return 200, self.farms[other]

    def _find(self, req):
        q = (req.json() or {}).get("query", "").lower()
        me = self.uid_of(req)
        return 200, [{"user_id": uid, "nickname": u["profile"]["nickname"], "role": u["profile"]["role"]}
                     for uid, u in self.users.items()
                     if uid != me and u["profile"] and u["profile"]["nickname"].lower().startswith(q)]

    def _set_role(self, req):
        b = req.json() or {}
        if self.users.get(self.uid_of(req), {}).get("profile", {}).get("role") != "owner":
            return err("not_owner")
        prof = self.users[b["target"]]["profile"]
        prof["role"] = b["new_role"]
        return 200, prof


def browser_return(pending_or_port, code):
    """브라우저 대신 로그인 콜백 주소를 엽니다"""
    port = getattr(pending_or_port, "port", pending_or_port)
    url = f"http://127.0.0.1:{port}/callback?{code}"
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
