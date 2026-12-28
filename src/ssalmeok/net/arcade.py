"""쌀먹 - 미니게임 오락실 통신 (화면과 무관, Qt 없음). 오락실 창과 결과 처리(ui/arcade 쪽)가 씁니다.
서버 약속 (supabase/migrations/20261216000000_arcade.sql, 20261218000000_arcade_podium.sql, docs/online-setup.md 의 "오락실"):
- arcade_config() -> 지금 설정 (누구나, 로그인 안 해도). core.arcade.clean_config 로 정리.
- arcade_start(p_game) -> {"run_id", "started_at"}. 시작 시각은 서버 시각.
- arcade_finish(p_run_id, p_score, p_counts) -> {"gems", "score", "best", "rank", "cap_left", "status", "runs_today"}.
  status 는 done / rejected (rejected 는 순위에 안 오름). best·rank 는 이번 주 이 게임의 내 최고와 등수
  gems·cap_left 는 판 보석을 없앤 뒤(20261231000001_arcade_no_gems.sql, 이슈 #162) 늘 0 이라 읽지 않습니다. runs_today 는
  오늘 일일 퀘스트로 센 판 수(그 마이그레이션 전 서버에는 없음)
  (판이 없으면 None, 순위 대상이 아니면 rank 만 None). 점수·횟수는 모두 0~10억 정수로 보냄. p_counts 는 게임마다 칸이 다름 (COUNT_KEYS: 두더지 잡기 hits·taps·stage, 딱 열 상자 crates 등).
- arcade_board(p_game) -> {"week", "top": [{rank, nickname, score, at}] (50), "me": {best, rank} 또는 None,
  "last": {nickname, score} 또는 None, "last_podium": [{rank, nickname, score, gems}] (지난 주 1~3등), "ends_at"(이번 주 끝)}.
  끝난 주를 먼저 정산.
- arcade_inbox() -> [{id, game, week, gems, rank}] 받지 않은 1~3등 보상. arcade_claim(p_ids) -> 이번에 받음으로 바꾼 수.
- arcade_mailbox() -> [{id, game, week, rank, gems, claimed_at}] 받은 것도 포함한 최근 30개 (id 내림차순).
  이 함수가 없는 예전 서버(404 / PGRST202)면 arcade_inbox 로 대신 (받은 내역은 없음).
- admin_arcade_config(p_config) -> 바뀐 설정 전체, admin_arcade_top(p_game, p_per_user) -> [{run_id, nickname, score, seconds, at}] (10).
  p_per_user 가 true 면 사람마다 최고 판 하나만 (20261221000000_arcade_top_per_user.sql). 그 함수가 없는 예전 서버면
  p_game 만 보내 모든 판을 받고, 사람별이면 앱이 닉네임마다 첫 판만 남김 (닉네임은 서버에서 겹치지 않음).
  admin_arcade_void(p_run_id) -> true (모두 관리자·주인만, 아니면 not_admin).
서버 오류 이름은 ARCADE_MESSAGES / ADMIN_MESSAGES 의 한국어로 바꿔 AdminApiError 로 올립니다 (err.matches("arcade_busy") 로 고름).
앱에서 먼저 걸러낸 잘못된 값은 AdminError, 로그인이 풀린 것(AuthError)은 그대로 올립니다.
결과는 모두 정리해서 돌려줍니다: 숫자가 아니면 0 (best·rank 는 None), 없는 칸은 기본값, 시각은 epoch 초 또는 None."""
import math

from ssalmeok.net import policy as P
from ssalmeok.net.admin import ADMIN_MESSAGES, AdminApiError, AdminError, admin_message
from ssalmeok.net.client import ApiError, AuthError

ARCADE_MESSAGES = {k: ADMIN_MESSAGES[k] for k in
                   ("arcade_game_invalid", "arcade_busy", "arcade_run_invalid", "arcade_config_invalid")}
SCORE_MAX = 10 ** 9        # 서버 arcade_int 가 받는 가장 큰 값 (보내는 점수·횟수의 위쪽 한계)
BOARD_MAX = 50              # 순위표에 보이는 줄 수 (서버와 같음)
PODIUM_MAX = 3              # 주간 보상을 받는 등수 (1~3등)
COUNT_KEYS = {"whack": ("hits", "taps", "stage"),
              "night_farm": ("wave", "kills", "elites", "bosses"),
              "day_field": ("alive", "kills", "elites", "bosses"),
              "garden": ("drops", *(f"m{k}" for k in range(1, 12))),
              "crate": ("crates",)}
# 게임마다 보내는 횟수 칸 (뺀 게임 word_rain 은 "words", "letters", "stage" 였음. day_field·garden·crate 는 core.arcade 의 그 게임 COUNT_KEYS 와 같음, 시험이 확인)
STATUSES = ("done", "rejected")


def _whole(v, default=0, low=0):
    """정수로 읽음 (bool 아님, 글자 숫자도 받음). low 보다 작거나 읽지 못하면 default"""
    if isinstance(v, bool):
        return default
    if isinstance(v, str):
        try:
            v = float(v.strip())
        except ValueError:
            return default
    if not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v):
        return default
    n = int(v)
    return n if n >= low else default


def _opt(v, low=0):
    """정수 또는 None"""
    return _whole(v, None, low)


def _first(d):
    return d[0] if isinstance(d, list) and d else d


def clean_run_id(d):
    """arcade_start 결과 -> 판 번호 (1 이상 정수, 읽지 못하면 0)"""
    d = _first(d)
    return _whole(d.get("run_id"), 0, 1) if isinstance(d, dict) else 0


def clean_finish(d):
    """arcade_finish 결과 -> {"score": 0 이상 정수, "best", "rank": 정수 또는 None, "status": "done" / "rejected" (모르면 rejected),
    "runs_today": 오늘 일일 퀘스트로 센 판 수 (0 이상 정수, 예전 서버면 None)}. 서버의 gems·cap_left 는 읽지 않음 (판 보석 없음)"""
    d = _first(d)
    d = d if isinstance(d, dict) else {}
    status = d.get("status")
    status = status if status in STATUSES else "rejected"
    return {"score": _whole(d.get("score")), "best": _opt(d.get("best")), "rank": _opt(d.get("rank"), 1),
            "status": status, "runs_today": _opt(d.get("runs_today"))}


def clean_board(d):
    """arcade_board 결과 -> {"week": 글자 또는 None, "top": [{"rank", "nickname", "score", "at"(epoch 초 또는 None)}] (50줄까지, 등수가 1 이상 정수가 아닌 줄은 뺌),
    "me": {"best", "rank"(정수 또는 None)} 또는 None, "last": {"nickname", "score"} 또는 None,
    "last_podium": [{"rank"(1~3), "nickname", "score", "gems"}] (등수·닉네임을 읽지 못한 줄은 뺌), "ends_at": epoch 초 또는 None}"""
    d = _first(d)
    d = d if isinstance(d, dict) else {}
    top = []
    rows = d.get("top") if isinstance(d.get("top"), list) else []
    for r in rows:
        rank = _whole(r.get("rank"), 0, 1) if isinstance(r, dict) else 0
        if not rank:                                    # 등수를 읽지 못한 줄은 만들어 내지 않고 뺌
            continue
        nick = r.get("nickname")
        top.append({"rank": rank, "nickname": nick if isinstance(nick, str) else "",
                    "score": _whole(r.get("score")), "at": P.parse_time(r.get("at"))})
    me = d.get("me")
    me = {"best": _whole(me.get("best")), "rank": _opt(me.get("rank"), 1)} \
        if isinstance(me, dict) and _opt(me.get("best")) is not None else None
    last = d.get("last")
    last = {"nickname": last["nickname"], "score": _whole(last.get("score"))} \
        if isinstance(last, dict) and isinstance(last.get("nickname"), str) and last["nickname"] else None
    podium = []
    for r in d.get("last_podium") if isinstance(d.get("last_podium"), list) else []:
        rank = _whole(r.get("rank"), 0, 1) if isinstance(r, dict) else 0
        if not 1 <= rank <= PODIUM_MAX or not isinstance(r.get("nickname"), str) or not r["nickname"]:
            continue
        podium.append({"rank": rank, "nickname": r["nickname"], "score": _whole(r.get("score")), "gems": _whole(r.get("gems"))})
    week = d.get("week")
    return {"week": week if isinstance(week, str) and week else None, "top": top[:BOARD_MAX], "me": me, "last": last,
            "last_podium": podium, "ends_at": P.parse_time(d.get("ends_at"))}


def clean_inbox(rows):
    """arcade_inbox·arcade_mailbox 결과 -> [{"id": 1 이상 정수, "game": 글자, "week": 글자 또는 None, "gems": 0 이상 정수,
    "rank": 1~3 (없거나 이상하면 1, 예전 서버는 1등만 줌), "claimed_at": 받은 때 epoch 초 또는 None}].
    id 나 game 이 없는 줄은 뺌"""
    out = []
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict) or not isinstance(r.get("game"), str) or not r["game"]:
            continue
        rid = _whole(r.get("id"), 0, 1)
        if rid:
            week = r.get("week")
            rank = _whole(r.get("rank"), 1, 1)
            out.append({"id": rid, "game": r["game"], "week": week if isinstance(week, str) and week else None,
                        "gems": _whole(r.get("gems")), "rank": rank if rank <= PODIUM_MAX else 1,
                        "claimed_at": P.parse_time(r.get("claimed_at"))})
    return out


def per_user_best(rows):
    """점수 순 상위 판 목록에서 사람(닉네임)마다 첫 판만 남김 (p_per_user 를 모르는 예전 서버에서 씀)"""
    seen, out = set(), []
    for r in rows:
        key = (r.get("nickname") or "").lower()
        if key and key in seen:
            continue
        seen.add(key)
        out.append(r)
    return out


def clean_top(rows):
    """admin_arcade_top 결과 -> [{"run_id", "nickname", "score", "seconds"(float), "at"(epoch 초 또는 None)}]"""
    out = []
    for r in rows if isinstance(rows, list) else []:
        rid = _whole(r.get("run_id"), 0, 1) if isinstance(r, dict) else 0
        if not rid:
            continue
        nick, secs = r.get("nickname"), r.get("seconds")
        if isinstance(secs, str):
            try:
                secs = float(secs)
            except ValueError:
                secs = None
        secs = float(secs) if isinstance(secs, (int, float)) and not isinstance(secs, bool) and math.isfinite(secs) \
            and secs >= 0 else 0.0
        out.append({"run_id": rid, "nickname": nick if isinstance(nick, str) else "", "score": _whole(r.get("score")),
                    "seconds": secs, "at": P.parse_time(r.get("at"))})
    return out


def clean_counts(counts, game):
    """보낼 횟수 -> 그 게임의 칸(COUNT_KEYS)만 0 이상 정수로 (나머지 칸은 버림, 없거나 이상하면 0). 모르는 게임이면 {}"""
    counts = counts if isinstance(counts, dict) else {}
    return {k: min(_whole(counts.get(k)), SCORE_MAX) for k in COUNT_KEYS.get(game, ())}


class Arcade:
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

    @staticmethod
    def _game(game):
        if not isinstance(game, str) or not game.strip():
            raise AdminError("arcade_game_invalid")
        return game.strip()

    @staticmethod
    def _run_id(run_id, code):
        n = _whole(run_id, 0, 1)
        if not n:
            raise AdminError(code)
        return n

    def config(self):
        """지금 오락실 설정 (core.arcade.clean_config 모양, 누구나)"""
        from ssalmeok.core.arcade import clean_config
        return clean_config(_first(self._rpc("arcade_config", login=False)))

    def start(self, game):
        """판 시작 -> 판 번호 (정수, 읽지 못하면 0). 그 게임으로 1시간에 60번을 넘으면 arcade_busy"""
        return clean_run_id(self._rpc("arcade_start", {"p_game": self._game(game)}))

    def finish(self, run_id, score, counts, game):
        """판 끝 -> clean_finish 모양. score 는 정수로, counts 는 그 게임의 칸(COUNT_KEYS[game])만 정수로 보냄"""
        rid = self._run_id(run_id, "arcade_run_invalid")
        return clean_finish(self._rpc("arcade_finish", {"p_run_id": rid, "p_score": min(_whole(score), SCORE_MAX),
                                                         "p_counts": clean_counts(counts, game)}))

    def board(self, game):
        """이번 주 순위 (clean_board 모양). 끝난 주는 이때 정산됨"""
        return clean_board(self._rpc("arcade_board", {"p_game": self._game(game)}))

    def inbox(self):
        """받지 않은 1~3등 보상 (clean_inbox 모양)"""
        return clean_inbox(self._rpc("arcade_inbox"))

    def mailbox(self):
        """우편함: 받은 것도 포함한 최근 30개 (clean_inbox 모양, 최근 것이 위). 끝난 주는 이때 정산됨.
        서버에 arcade_mailbox 가 없으면(예전 서버) 받지 않은 것만 (arcade_inbox)"""
        try:
            return clean_inbox(self._rpc("arcade_mailbox"))
        except AuthError:
            raise
        except ApiError as e:
            if not P.missing_function(e):
                raise
        return sorted(self.inbox(), key=lambda m: -m["id"])

    def claim(self, ids):
        """받음 표시 -> 이번에 받음으로 바뀐 수. 번호가 없으면 서버에 묻지 않고 0"""
        want = []
        for i in ids if isinstance(ids, (list, tuple, set)) else []:
            n = _whole(i, 0, 1) if not isinstance(i, str) else 0
            if n and n not in want:
                want.append(n)
        if not want:
            return 0
        return _whole(self._rpc("arcade_claim", {"p_ids": want}))

    # ----- 관리 (관리자·주인) -----
    def admin_config(self, cfg):
        """설정 바꾸기: 바꿀 칸만 담은 dict (games 는 게임·칸마다). 바뀐 설정 전체 (clean_config 모양)"""
        if not isinstance(cfg, dict) or not cfg:
            raise AdminError("arcade_config_invalid")
        from ssalmeok.core.arcade import clean_config
        return clean_config(_first(self._rpc("admin_arcade_config", {"p_config": cfg})))

    def admin_top(self, game, per_user=True):
        """이번 주 상위 10판 (clean_top 모양). per_user 면 사람마다 최고 판 하나만 (무효가 아닌 판 중)"""
        game = self._game(game)
        try:
            return clean_top(self._rpc("admin_arcade_top", {"p_game": game, "p_per_user": bool(per_user)}))
        except AuthError:
            raise
        except ApiError as e:
            if not P.missing_function(e):
                raise
        rows = clean_top(self._rpc("admin_arcade_top", {"p_game": game}))     # 예전 서버: 모든 판
        return per_user_best(rows) if per_user else rows

    def admin_void(self, run_id):
        """판 무효 -> True (정산 전이면 순위에서 빠짐)"""
        self._rpc("admin_arcade_void", {"p_run_id": self._run_id(run_id, "arcade_run_invalid")})
        return True
