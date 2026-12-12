"""쌀먹 - 일일 퀘스트·도전과제 서버 (화면과 무관, 표준 라이브러리만). 설계 docs/plans/2026-12-08-일일-퀘스트와-도전과제.md,
서버 supabase/migrations/20261231000000_quests.sql (이슈 #160·#161).
- fetch_config(client): 지금 설정 (quest_config, 로그인 없이 됨). core.quest.clean_config 로 정리. 모양이 이상하면 QuestError.
  받은 설정은 저장 폴더의 quests.json 에 둡니다 (load_cache / save_cache, 공지 notice.json 과 같은 방식). 받은 적이 없으면 앱 기본값.
- Quests(client, auth) (로그인한 사람만):
  - state(): {"now", "day", "daily": {퀘스트 id: 받은 때 글자}, "ach": {과제 id: 받은 데까지의 진행도}, "arcade_today": 오늘 판 수,
    "pending": [{"id", "gems"[, "items"]}] (보석·물건을 아직 농장에 넣었다고 알리지 않은 grant),
    "progress": {대표·친구 과제 종류: 0 또는 1} (서버가 센 진행도, 이슈 #224. 예전 서버면 빈 dict)}. 서버 시각도 맞춥니다.
    서버에 퀘스트 기능이 없으면(예전 서버) None (조용히 없음).
  - claim(daily, ach, progress, whole): 받기 -> {"grant": {"id", "gems"[, "items"]} 또는 None, "done": [id], "refused": [{"id", "why"}]}.
    items 는 받은 단계의 보상 물건 [{"kind", "id", "n"}] (없으면 칸이 없음, supabase/migrations/20270101000040_quest_items.sql).
    보석 수는 서버가 서버 설정으로 정합니다. progress 는 {과제 id: 앱이 센 진행도} (배경 모음·만렙 찍은 작물 개수만 서버가 씀).
    도전과제는 과제마다 한 단계만 받고, whole 이면([모두 받기]) 쌓인 단계를 모두 받습니다 (p_all, 이슈 #207,
    supabase/migrations/20261231000010_quest_stage.sql).
  - ack(ids): grant 의 보석을 농장에 넣고 그 기록을 올렸음 -> 고친 줄 수.
- 받은 보석은 농장 arcade.claimed 에 QUEST_KEY_BASE + grant id 로 적어 두 번 넣지 않습니다 (ui/quest.py 의 QuestService)."""
import json
import os
import time

from ssalmeok.core.balance.arcade import MAIL_ITEM_KINDS, MAIL_ITEM_N_MAX, MAIL_ITEM_ONE
from ssalmeok.core.balance.quests import QUEST_KEY_BASE, SERVER_KINDS
from ssalmeok.core.quest import clean_config
from ssalmeok.net import policy as P
from ssalmeok.net.client import ApiError, AuthError, OnlineError

CACHE_NAME = "quests.json"
REFUSED = ("unknown", "hidden", "claimed", "not_done")     # quest_claim 의 refused.why
IDS_MAX = 64                                               # 한 번에 받을 id 수 (서버와 같음)
ITEMS_KEEP = 1000                                          # grant 한 줄의 물건 줄 수 상한 (넘는 것은 이상한 답)


class QuestError(OnlineError):
    """서버 답의 모양이 이상함 (프록시 페이지 등): 받아 둔 값을 그대로 씁니다."""

    def __init__(self):
        super().__init__("서버 퀘스트 답의 모양이 이상해요")


def _one(d):
    return d[0] if isinstance(d, list) and len(d) == 1 else d


def _whole(v, lo=0):
    """lo 이상 정수 (글자로 온 bigint 도) 또는 None"""
    if isinstance(v, bool):
        return None
    if isinstance(v, str):
        try:
            v = int(v)
        except ValueError:
            return None
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return v if isinstance(v, int) and v >= lo else None


def clean_grant_items(v):
    """grant 의 물건 목록 정리: 규칙에 맞는 줄만 [{"kind", "id", "n"}] (모르는 종류·이상한 줄은 뺌, 받기는 Game.grant).
    서버가 같은 물건을 합치고 동물은 한 줄에 100마리까지 나누므로 줄 수는 우편보다 많을 수 있음"""
    out = []
    for it in v if isinstance(v, list) else []:
        if not isinstance(it, dict):
            continue
        kind, iid, n = it.get("kind"), it.get("id"), _whole(it.get("n"), 1)
        if kind not in MAIL_ITEM_KINDS or not isinstance(iid, str) or not iid or n is None or n > MAIL_ITEM_N_MAX:
            continue
        out.append({"kind": kind, "id": iid, "n": 1 if kind in MAIL_ITEM_ONE else n})
    return out[:ITEMS_KEEP]


def _with_items(grant, raw):
    """grant dict 에 물건이 있으면 "items" 칸을 붙임 (없으면 예전 모양 그대로 {"id", "gems"})"""
    items = clean_grant_items(raw)
    if items:
        grant["items"] = items
    return grant


def key_of(grant_id):
    """grant 번호 -> 농장 arcade.claimed 에 적는 번호"""
    return QUEST_KEY_BASE + grant_id


def fetch_config(client):
    """지금 퀘스트 설정 (로그인 없이). 서버 오류는 그대로 OnlineError, 모양이 이상하면 QuestError"""
    raw = _one(client.rpc("quest_config"))
    if not isinstance(raw, dict):
        raise QuestError()
    return clean_config(raw)


# ---------- 캐시 (quests.json) ----------
def _path(save_dir):
    return os.path.join(save_dir, CACHE_NAME)


def load_cache(save_dir):
    """받아 둔 설정 (clean_config 모양). 받은 적이 없거나 파일이 깨졌으면 None"""
    try:
        with open(_path(save_dir), "r", encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(d, dict) or not isinstance(d.get("config"), dict):
        return None
    return clean_config(d["config"])


def save_cache(save_dir, cfg, now=None):
    """받은 설정을 quests.json 에 씁니다 (원자적으로). 썼으면 True"""
    d = {"config": clean_config(cfg), "fetched_at": time.time() if now is None else now}
    path = _path(save_dir)
    tmp = path + ".tmp"
    try:
        os.makedirs(save_dir, exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(tmp, path)
        return True
    except OSError:
        return False


# ---------- 답 정리 ----------
def clean_state(d):
    """quest_state 답 정리. 모양이 이상하면 QuestError"""
    d = _one(d)
    if not isinstance(d, dict):
        raise QuestError()
    daily = d.get("daily") if isinstance(d.get("daily"), dict) else {}
    ach = {}
    for k, v in (d.get("ach") if isinstance(d.get("ach"), dict) else {}).items():
        n = _whole(v)
        if isinstance(k, str) and n is not None:
            ach[k] = n
    pending = []
    for g in d.get("pending") if isinstance(d.get("pending"), list) else []:
        if isinstance(g, dict):
            gid, gems = _whole(g.get("id"), 1), _whole(g.get("gems"))
            if gid is not None and gems is not None:
                pending.append(_with_items({"id": gid, "gems": gems}, g.get("items")))
    progress = {}
    for k, v in (d.get("progress") if isinstance(d.get("progress"), dict) else {}).items():
        n = _whole(v)
        if k in SERVER_KINDS and n is not None:
            progress[k] = n
    day = d.get("day")
    return {"now": P.parse_time(d.get("now")), "day": day if isinstance(day, str) else "",
            "daily": {k: v for k, v in daily.items() if isinstance(k, str)},
            "ach": ach, "arcade_today": _whole(d.get("arcade_today")) or 0, "pending": pending, "progress": progress}


def clean_claim(d):
    """quest_claim 답 정리. 모양이 이상하면 QuestError"""
    d = _one(d)
    if not isinstance(d, dict):
        raise QuestError()
    g = d.get("grant")
    grant = None
    if isinstance(g, dict):
        gid, gems = _whole(g.get("id"), 1), _whole(g.get("gems"))
        if gid is None or gems is None:
            raise QuestError()
        grant = _with_items({"id": gid, "gems": gems}, g.get("items"))
    done = [x for x in d.get("done") or [] if isinstance(x, str)]
    refused = []
    for r in d.get("refused") or []:
        if isinstance(r, dict) and isinstance(r.get("id"), str):
            why = r.get("why")
            refused.append({"id": r["id"], "why": why if why in REFUSED else "unknown"})
    return {"grant": grant, "done": done, "refused": refused}


def _ids(v):
    """id 목록 정리 (글자만, 같은 것은 한 번, 차례 그대로)"""
    out = []
    for x in v or ():
        if isinstance(x, str) and x and x not in out:
            out.append(x)
    return out


class Quests:
    """client: net.client.Client, auth: user_id 와 access_token() 을 가진 로그인 상태 (net.auth.Auth)"""

    def __init__(self, client, auth):
        self.client = client
        self.auth = auth

    def _need_login(self):
        if not self.auth.user_id or self.auth.access_token() is None:
            raise AuthError(401, "not_authenticated", "not_authenticated")

    def state(self):
        """받은 기록·오늘 오락실 판 수·알리지 않은 grant (clean_state 모양). 예전 서버면 None"""
        self._need_login()
        try:
            got = clean_state(self.client.rpc("quest_state"))
        except AuthError:
            raise
        except ApiError as e:
            if P.missing_function(e):
                return None
            raise
        if got["now"] is not None:
            P.CLOCK.observe(got["now"])
        return got

    def claim(self, daily=(), ach=(), progress=None, whole=False):
        """받기 (clean_claim 모양). id 가 하나도 없으면 서버에 묻지 않고 빈 결과.
        whole: 도전과제의 쌓인 단계를 모두 받음 ([모두 받기]). 아니면 과제마다 한 단계.
        p_all 을 모르는 예전 서버(20261231000010 전)는 늘 쌓인 단계를 모두 주므로, 그 서버면 p_all 없이 다시 보냅니다."""
        self._need_login()
        daily, ach = _ids(daily), _ids(ach)
        if not daily and not ach:
            return {"grant": None, "done": [], "refused": []}
        if len(daily) + len(ach) > IDS_MAX:
            raise ValueError("한 번에 받을 퀘스트가 너무 많아요")
        args = {"p_daily": daily, "p_ach": ach}
        if progress:
            args["p_progress"] = {k: int(v) for k, v in progress.items() if isinstance(k, str) and _whole(v) is not None}
        if not whole:
            return clean_claim(self.client.rpc("quest_claim", args))
        try:
            return clean_claim(self.client.rpc("quest_claim", dict(args, p_all=True)))
        except AuthError:
            raise
        except ApiError as e:
            if not P.missing_function(e):
                raise
        return clean_claim(self.client.rpc("quest_claim", args))

    def ack(self, ids):
        """보석을 넣었다고 알림 -> 고친 줄 수. 번호가 없으면 서버에 묻지 않고 0"""
        self._need_login()
        want = sorted({n for n in (_whole(i, 1) for i in ids or ()) if n is not None})
        if not want:
            return 0
        return _whole(self.client.rpc("quest_ack", {"p_ids": want})) or 0
