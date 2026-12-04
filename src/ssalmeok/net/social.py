"""쌀먹 - 친구와 순위 (화면과 무관). 서버 약속: friendships 표와 RPC find_profiles / send_friend_request /
respond_friend_request / remove_friend / leaderboard / friend_farm / set_role.
서버가 보낸 오류(not_friend, not_owner 등)는 client.ApiError 그대로 올라가고, err.matches("not_friend") 로 고릅니다."""
from ssalmeok.net.client import AuthError, eq, in_

SCOPES = ("all", "friends")                 # 순위표: 전체 / 친구
ROLES = ("user", "pet_admin", "owner")
LEADERBOARD_LIMIT = 50
PENDING, ACCEPTED = "pending", "accepted"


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


class Social:
    """auth: user_id 와 access_token() 을 가진 로그인 상태 (net.auth.Auth)"""

    def __init__(self, client, auth):
        self.client = client
        self.auth = auth

    def _need_login(self):
        if not self.auth.user_id or self.auth.access_token() is None:
            raise AuthError(401, "not_authenticated", "not_authenticated")

    def leaderboard(self, scope="all", limit=LEADERBOARD_LIMIT):
        """순위표 [{rank, user_id, nickname, level, total, animal_count, skin}]"""
        if scope not in SCOPES:
            raise ValueError(f"scope 는 {SCOPES} 중 하나예요")
        self._need_login()
        # 서버(leaderboard RPC)는 전체 순위를 'global' 로 받음
        rows = self.client.rpc("leaderboard", {"scope": "global" if scope == "all" else scope, "lim": int(limit)})
        return [r for r in rows or [] if isinstance(r, dict)]

    def find_profiles(self, query):
        """닉네임으로 사람 찾기 [{user_id, nickname, role}]. 빈 글이면 []"""
        q = str(query or "").strip()
        if not q:
            return []
        self._need_login()
        rows = self.client.rpc("find_profiles", {"query": q})
        return [r for r in rows or [] if isinstance(r, dict) and r.get("user_id") != self.auth.user_id]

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
        """친구의 농장 요약 (서버가 정한 모양 그대로, 친구가 아니면 ApiError not_friend)"""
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
