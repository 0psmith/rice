"""쌀먹 - 플레이 기록 통신 (화면과 무관, Qt 없음, 표준 라이브러리만). 로그인해서 한 중요한 일(뽑기·구매·판매·우편·오락실 보석·기록이
통째로 바뀐 일)을 서버에 한 줄씩 남깁니다 (이슈 #71): '뽑았던 펫이 없어졌다', '산 것이 사라졌다', '보석이 어디로 갔나' 같은 문의를
서버 기록으로 확인하려고요. 화면 쪽 서비스는 ui/game_log.py, 관리 창 '기록' 탭은 ui/windows/admin.py, 설계는 docs/plans/2026-12-06-플레이-기록.md.
서버 약속 (supabase/migrations/20261223000000_game_log.sql):
- log_events(p_rows) -> 이번에 새로 저장한 줄 수. 줄: {"cid": 앱이 만든 uuid, "device_id", "app_version", "at": ISO 시각, "kind": KINDS 중
  하나, "data": 객체 (글자로 2048자 이하)}. gacha 의 data 는 {"batch": 1 또는 10, "cost": 쓴 보석, "results": 길이 = batch 의 배열}이고
  결과 한 칸은 {"kind": "animal", "id", "n": 뽑은 뒤 가진 수, "dup": 이미 가졌던 동물이면 true} / {"kind": "coin", "n"} / {"kind": "gem", "n"}.
  한 번에 1~20줄, 같은 cid 는 한 번만 저장(그래서 다시 보내도 늘지 않음), 사람당 24시간에 3000줄까지.
  오류: game_log_invalid (모양이 틀림, 통째로 거절), game_log_limit (하루 상한).
- admin_game_log(p_nickname, p_kinds, p_limit) -> {"nickname", "rows": [{id, at, created_at, device_id, device_name, app_version, kind,
  data}]} (관리자·주인, 최근 것이 위, 종류를 비우면 모두).
보내기 전에 모은 줄은 저장 폴더의 game_log.json 에 둡니다: 오프라인·서버 오류면 남겨 두었다가 다음에 보내고, 게임은 막지 않습니다.
줄은 로그인한 사용자(uid)마다 따로 보냅니다 (다른 계정으로 로그인해도 남의 줄을 내 것으로 올리지 않음). 줄은 QUEUE_MAX 개까지이고
넘으면 가장 오래된 것부터 버립니다. 이 기능이 없는 예전 서버(404 / PGRST202)면 줄은 그대로 두고 이번 실행에서는 더 보내지 않습니다.
data 에는 결과·값(개수, 가격, 바뀌기 전후 요약)만 적고, 어떤 키를 눌렀는지 같은 것은 어디에도 없습니다 (저장하는 것은 횟수뿐이라는 원칙)."""
import json
import os
import re
import threading
import uuid

from ssalmeok.net import policy as P
from ssalmeok.net.admin import AdminApiError, AdminError, admin_message
from ssalmeok.net.arcade import _first, _whole
from ssalmeok.net.client import ApiError, AuthError, OnlineError

QUEUE_FILE = "game_log.json"
QUEUE_VERSION = 1
QUEUE_MAX = 1000                # 모아 둘 줄 수 (넘으면 오래된 것부터 버림)
SEND_MAX = 20                   # 한 번에 보내는 줄 수 (서버와 같음)
FLUSH_ROUNDS = 50               # 한 번의 flush 에서 보내는 묶음 수 (1000줄 / 20줄)
BATCHES = (1, 10)               # 한 동작의 뽑기 수 (서버와 같음)
LIST_MAX = 200                  # 관리 창에서 한 번에 받는 줄 수 (서버와 같음)
LIST_DEFAULT = 100
COIN_MAX = 10 ** 12             # 결과 한 칸 n 의 가장 큰 값 (서버는 12자리까지)
ANIMAL_N_MAX = 100_000
GEM_N_MAX = 1000
COST_MAX = 1_000_000
ID_RE = re.compile(r"^[a-z0-9_]{1,32}$")
CID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
RESULT_KINDS = ("animal", "coin", "gem")        # gacha 결과 칸의 종류
# 기록 종류: gacha 뽑기, buy 구매, sell 바구니 판매, exchange 중복 동물 교환, mail 운영 우편 받기, arcade 오락실 보석(판·주간 보상),
# sync 서버 기록으로 바뀜, season 시즌 초기화, import 불러오기, reset 기록 초기화, revert 앱 밖에서 바뀐 저장 파일 되돌림, debug 디버그 조작
KINDS = ("gacha", "buy", "sell", "exchange", "mail", "arcade", "sync", "season", "import", "reset", "revert", "debug")
DATA_MAX = 1500                 # data 를 JSON 으로 쓴 글자 수 (서버는 jsonb 글자로 2048자까지, 띄어쓰기가 더 들어가므로 여유를 둠)
# 보내는 때 (ui/game_log.py 와 웹 web/src/app/gameLog.ts 가 같이 씀: 웹은 game-data.json 으로 읽음)
FIRST_MS = 60 * 1000            # 켠 지 이만큼 뒤 한 번 (지난 실행에서 못 보낸 줄, 켤 때 일어난 일)
EVERY_MS = 5 * 60 * 1000        # 그 뒤 이만큼마다 (보낼 줄이 있을 때만 서버를 부름)


# ---------- 줄 만들기 (순수) ----------
def fit_data(data):
    """기록에 적을 data 를 서버 규칙에 맞춤: JSON 으로 쓸 수 없는 값이면 {"error": "data"}, DATA_MAX 글자를 넘으면 덜 중요한 칸
    (pets_new, pets_lost, items)부터 빼고, 그래도 넘으면 {"truncated": true}"""
    if not isinstance(data, dict):
        data = {}
    for drop in ((), ("pets_new",), ("pets_lost",), ("items",)):
        data = {k: v for k, v in data.items() if k not in drop}
        try:
            text = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        except (TypeError, ValueError):
            return {"error": "data"}
        if len(text) <= DATA_MAX:
            return json.loads(text)             # JSON 으로 한 바퀴 돌려 튜플 같은 것을 서버가 읽는 모양으로
    return {"truncated": True}


def make_event(kind, data, device_id, app_version, now, uid, new_cid=None):
    """기록 한 줄 (uid 는 이 줄을 올릴 사용자: 보낼 때 거르고 서버에는 보내지 않음). kind 가 KINDS 에 없으면 None"""
    if kind not in KINDS:
        return None
    return {"uid": uid, "cid": (new_cid or (lambda: str(uuid.uuid4())))(),
            "device_id": device_id if isinstance(device_id, str) and device_id else None,
            "app_version": app_version, "at": P.iso_time(now), "kind": kind, "data": fit_data(data)}


def result_entry(res):
    """Game.do_pulls 결과 한 칸 -> 서버 결과 칸 (모르는 모양이면 None).
    {"kind": "animal", "id", "count"} -> {"kind", "id", "n": count, "dup": count > 1}, {"kind": "coin"/"gem", "amount"} -> {"kind", "n"}"""
    if not isinstance(res, dict):
        return None
    kind = res.get("kind")
    if kind == "animal":
        aid, count = res.get("id"), res.get("count")
        if not isinstance(aid, str) or not ID_RE.match(aid) or isinstance(count, bool) or not isinstance(count, int):
            return None
        count = min(max(count, 1), ANIMAL_N_MAX)
        return {"kind": "animal", "id": aid, "n": count, "dup": count > 1}
    if kind in ("coin", "gem"):
        amount = res.get("amount")
        if isinstance(amount, bool) or not isinstance(amount, (int, float)) or amount != amount:
            return None
        return {"kind": kind, "n": min(max(int(amount), 1), GEM_N_MAX if kind == "gem" else COIN_MAX)}
    return None


def gacha_data(results, cost_each):
    """Game.do_pulls 결과 목록 -> gacha 기록의 data 목록 (뽑은 순서). 10개씩 묶어 batch 10, 남는 것은 batch 1 한 칸씩
    (버튼은 1회와 10연속뿐이라 보통 하나). cost_each: 한 번에 쓴 보석. 모르는 모양의 결과는 뺍니다 (서버가 거절해 다른 줄까지 막히지 않게)."""
    entries = [e for e in (result_entry(r) for r in results or []) if e is not None]
    cost_each = min(max(int(cost_each or 0), 0), COST_MAX)
    out = []
    i = 0
    while i < len(entries):
        n = 10 if len(entries) - i >= 10 else 1
        out.append({"batch": n, "cost": min(cost_each * n, COST_MAX), "results": entries[i:i + n]})
        i += n
    return out


def gacha_problem(d):
    """gacha 의 data 가 서버 규칙(private.gacha_data_ok)에 맞는지: 맞으면 None, 아니면 까닭 글자"""
    if not isinstance(d, dict) or set(d) != {"batch", "cost", "results"}:
        return "shape"
    batch, cost, results = d["batch"], d["cost"], d["results"]
    if isinstance(batch, bool) or batch not in BATCHES:
        return "batch"
    if isinstance(cost, bool) or not isinstance(cost, int) or not 0 <= cost <= COST_MAX:
        return "cost"
    if not isinstance(results, list) or len(results) != batch:
        return "results"
    for e in results:
        if not isinstance(e, dict) or set(e) - {"kind", "id", "n", "dup"}:
            return "results"
        n = e.get("n")
        if e.get("kind") not in RESULT_KINDS or isinstance(n, bool) or not isinstance(n, int) or n < 1:
            return "results"
        if e["kind"] == "animal":
            if not isinstance(e.get("id"), str) or not ID_RE.match(e["id"]) or n > ANIMAL_N_MAX \
                    or ("dup" in e and not isinstance(e["dup"], bool)):
                return "results"
        elif "id" in e or "dup" in e or n > (GEM_N_MAX if e["kind"] == "gem" else COIN_MAX):
            return "results"
    return None


def row_problem(row):
    """줄이 서버 규칙에 맞는지: 맞으면 None, 아니면 까닭 글자 (앞쪽 uid 는 보지 않음). 저장 파일을 읽을 때 거르는 데 씀"""
    if not isinstance(row, dict):
        return "shape"
    if not isinstance(row.get("cid"), str) or not CID_RE.match(row["cid"]):
        return "cid"
    for key, limit in (("device_id", 100), ("app_version", 32)):
        v = row.get(key)
        if v is not None and (not isinstance(v, str) or len(v) > limit):
            return key
    if not isinstance(row.get("at"), str) or P.parse_time(row["at"]) is None:
        return "at"
    kind, data = row.get("kind"), row.get("data")
    if kind not in KINDS:
        return "kind"
    if not isinstance(data, dict):
        return "data"
    try:
        if len(json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)) > DATA_MAX:
            return "data"
    except (TypeError, ValueError):
        return "data"
    if kind == "gacha":
        return gacha_problem(data)
    return None


def wire_row(row):
    """서버에 보낼 줄 (앞쪽 uid 를 뺌)"""
    return {k: v for k, v in row.items() if k != "uid"}


# ---------- 모아 두는 줄 ----------
class GameLogQueue:
    """저장 폴더의 game_log.json: {"version": 1, "rows": [uid 가 붙은 줄]}. 화면 스레드(줄 더하기)와 보내는 스레드가 같이 쓰므로
    자물쇠로 감쌉니다. 파일은 임시 파일에 쓴 뒤 바꿔 끼워, 쓰다 꺼져도 깨지지 않습니다. 읽지 못하는 파일은 빈 목록으로 시작"""

    def __init__(self, path):
        self.path = path
        self.lock = threading.RLock()
        self.rows = self._load()

    def _load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            return []
        rows = d.get("rows") if isinstance(d, dict) else None
        out, seen = [], set()
        for r in rows if isinstance(rows, list) else []:
            if isinstance(r, dict) and isinstance(r.get("uid"), str) and r["uid"] and row_problem(r) is None \
                    and r["cid"] not in seen:
                seen.add(r["cid"])
                out.append(r)
        return out[-QUEUE_MAX:]

    def _save(self):
        tmp = f"{self.path}.tmp"
        try:
            os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"version": QUEUE_VERSION, "rows": self.rows}, f, ensure_ascii=False)
            os.replace(tmp, self.path)
        except OSError:
            pass                                    # 저장하지 못해도 이번 실행에서는 메모리에 남아 있음 (게임을 막지 않음)

    def __len__(self):
        with self.lock:
            return len(self.rows)

    def add(self, rows):
        """줄을 더함 (QUEUE_MAX 를 넘으면 오래된 것부터 버림). 더한 줄 수"""
        with self.lock:
            good = [r for r in rows if row_problem(r) is None and isinstance(r.get("uid"), str) and r["uid"]]
            self.rows.extend(good)
            del self.rows[:-QUEUE_MAX]
            if good:
                self._save()
            return len(good)

    def pending(self, uid, n=SEND_MAX):
        """uid 의 보낼 줄 (오래된 것부터 n 줄)"""
        with self.lock:
            return [r for r in self.rows if r["uid"] == uid][:n]

    def count_for(self, uid):
        with self.lock:
            return sum(1 for r in self.rows if r["uid"] == uid)

    def drop(self, rows):
        """보냈거나 버릴 줄을 지움 (cid 로 찾음)"""
        gone = {r["cid"] for r in rows}
        with self.lock:
            before = len(self.rows)
            self.rows = [r for r in self.rows if r["cid"] not in gone]
            if len(self.rows) != before:
                self._save()


# ---------- 서버 ----------
def clean_result(e):
    """서버가 준 결과 한 칸 -> {"kind", "n", "id"(동물만), "dup"(동물만)} 또는 None"""
    if not isinstance(e, dict) or e.get("kind") not in RESULT_KINDS:
        return None
    n = _whole(e.get("n"), 0, 0)
    if e["kind"] == "animal":
        aid = e.get("id")
        if not isinstance(aid, str) or not aid:
            return None
        return {"kind": "animal", "id": aid, "n": n, "dup": e.get("dup") is True}
    return {"kind": e["kind"], "n": n}


def clean_log(d):
    """admin_game_log 결과 -> {"nickname": 글자, "rows": [{"id", "at"·"created_at"(epoch 초 또는 None), "device_id", "device_name",
    "app_version", "kind", "data"(객체)}]} (최근 것이 위, 모양이 틀린 줄은 뺌)"""
    d = _first(d)
    d = d if isinstance(d, dict) else {}
    rows = []
    for r in d.get("rows") if isinstance(d.get("rows"), list) else []:
        rid = _whole(r.get("id"), 0, 1) if isinstance(r, dict) else 0
        if not rid or r.get("kind") not in KINDS:
            continue

        def text(k, limit, r=r):
            return r.get(k)[:limit] if isinstance(r.get(k), str) else ""
        data = r.get("data") if isinstance(r.get("data"), dict) else {}
        rows.append({"id": rid, "at": P.parse_time(r.get("at")), "created_at": P.parse_time(r.get("created_at")),
                     "device_id": text("device_id", 100), "device_name": text("device_name", 100),
                     "app_version": text("app_version", 32), "kind": r["kind"], "data": data})
    nick = d.get("nickname")
    return {"nickname": nick if isinstance(nick, str) else "", "rows": rows}


class GameLog:
    """client: net.client.Client, auth: user_id 와 access_token() 을 가진 로그인 상태 (net.auth.Auth), queue: GameLogQueue.
    flush / admin_log 는 스레드에서 부르는 일 (통신)"""

    def __init__(self, client, auth, queue=None):
        self.client = client
        self.auth = auth
        self.queue = queue
        self.unsupported = False        # 서버에 log_events 가 없음 (이번 실행에서는 더 보내지 않음)

    def _need_login(self):
        if not self.auth.user_id or self.auth.access_token() is None:
            raise AuthError(401, "not_authenticated", "not_authenticated")

    def _send(self, rows):
        """줄을 한 번에 보냄 -> 서버가 새로 저장한 줄 수"""
        return _whole(self.client.rpc("log_events", {"p_rows": [wire_row(r) for r in rows]}))

    def flush(self):
        """모은 줄(지금 로그인한 사용자의 것)을 SEND_MAX 줄씩 모두 보냄 -> 보내서 지운 줄 수. 못 보내면(오프라인·서버 오류·로그인 풀림·
        하루 상한·이 기능이 없는 서버) 남은 줄은 그대로 두고 멈춥니다 (오류를 올리지 않음: 게임에는 영향이 없음).
        모양이 틀려 서버가 거절한 줄은 하나씩 다시 보내 거절된 줄만 버립니다 (한 줄 때문에 막히지 않게)."""
        uid = self.auth.user_id
        if self.unsupported or self.queue is None or not uid or self.auth.access_token() is None:
            return 0
        sent = 0
        for _ in range(FLUSH_ROUNDS):
            rows = self.queue.pending(uid)
            if not rows:
                break
            try:
                self._send(rows)
            except ApiError as e:
                if isinstance(e, AuthError):
                    break
                if P.missing_function(e):
                    self.unsupported = True
                    break
                if e.matches("game_log_invalid") and len(rows) > 1:
                    sent += self._send_each(rows)
                    continue
                if e.matches("game_log_invalid"):
                    self.queue.drop(rows)                      # 이 줄은 서버가 받지 않음 (다시 보내도 같음)
                    continue
                break                                          # game_log_limit 등: 줄은 두고 다음에
            except OnlineError:
                break                                          # 오프라인 등
            self.queue.drop(rows)
            sent += len(rows)
        return sent

    def _send_each(self, rows):
        sent = 0
        for r in rows:
            try:
                self._send([r])
            except ApiError as e:
                if e.matches("game_log_invalid"):
                    self.queue.drop([r])
                    continue
                return sent
            except OnlineError:
                return sent
            self.queue.drop([r])
            sent += 1
        return sent

    # ----- 관리 (관리자·주인) -----
    def admin_log(self, nickname, kinds=None, limit=LIST_DEFAULT):
        """닉네임의 최근 기록 -> clean_log 모양. kinds: 보고 싶은 종류 목록 (비우면 모두). 닉네임이 비면 AdminError(game_log_unknown_nickname)"""
        name = (nickname or "").strip(" \t\r\n　")
        if not name:
            raise AdminError("game_log_unknown_nickname")
        self._need_login()
        limit = min(max(int(limit), 1), LIST_MAX)
        kinds = [k for k in kinds or [] if k in KINDS]
        try:
            return clean_log(self.client.rpc("admin_game_log", {"p_nickname": name, "p_kinds": kinds or None, "p_limit": limit}))
        except AuthError:
            raise
        except ApiError as e:
            text = admin_message(e)
            if text:
                raise AdminApiError(e, text) from e
            raise
