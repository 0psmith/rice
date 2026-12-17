"""쌀먹 - 일일 퀘스트·도전과제 규칙 (Qt 없음). 설계 docs/plans/2026-12-08-일일-퀘스트와-도전과제.md (이슈 #160·#161).

- 설정(서버 app_config 'quests', quest_config())은 clean_config 로 정리합니다. 서버 private.quest_clean 과 같은 규칙입니다:
  객체가 아니면 기본값(DEFAULT_QUESTS), 칸(daily·weekly·achievements)이 목록이 아니면 그 칸만 기본값,
  줄은 모든 칸이 범위 안일 때만 남기고(이상한 줄은 그 줄만 뺌) 같은 id 는 처음 것만, 도전과제는 종류마다 첫 줄만, 일일·주간은 LINES_MAX 줄까지.
- 진행도는 농장 값에서 셉니다. 일일 카운터(뽑기·수확·판매, 하루 시작 때의 counts.keys)는 농장 'quest' 칸(core/farm.py)에 있고
  Game 이 셉니다(core/game.py 의 quest_roll). 오락실 판 수는 서버(arcade_runs)가 진실이라 부르는 쪽이 넘깁니다.
- 받은 기록(오늘 받은 일일 id, 도전과제마다 받은 데까지의 진행도 upto)과 보석 수는 서버가 정합니다(quest_state·quest_claim).
  여기서는 화면에 보일 진행도·받을 단계와 빨간 점만 계산합니다. 서버 확인은 같은 규칙을 SQL 로 합니다(private.ach_progress).
- 도전과제 [수령]은 한 번에 한 단계, [모두 받기]는 과제마다 쌓인 단계를 모두 한 번에 받습니다(이슈 #207). ach_steps 의 gems·upto 가
  한 단계, gems_all·upto_all 이 쌓인 단계 전부이고, 서버 quest_claim 의 p_all 이 같은 차이입니다.
- 도전과제 줄의 보상 물건 items (이슈 #224, 운영 우편 물건과 같은 모양)는 단계마다 보석과 같이 받습니다(받기는 Game.grant).
  1회성 과제(ONE_TIME_KINDS)는 최대 1단계이고 ach_rows 가 맨 위에 둡니다. 대표·친구 과제(SERVER_KINDS)의 진행도는
  서버가 세어 quest_state 의 progress 로 알려 주므로 부르는 쪽이 server 로 넘깁니다.
- 세트 도전과제(이슈 #262): 설정의 "sets" 칸 (있을 때만). 정한 아이템(need) 중 count 개를 가지면 한 번 받습니다. ach_rows 가 도전과제 줄과
  같은 모양(type 'set', 단계 1·최대 1, 진행도는 채웠는지 0/1)으로 맨 위에 두므로 빨간 점·[모두 받기]·받기 흐름이 그대로 씁니다."""
import copy
import re

from ssalmeok.core.balance.basket import BASKET_START, BASKET_STEP
from ssalmeok.core.balance.cosmetics import DEFAULT_SKIN
from ssalmeok.core.balance.crops import CROPS, CROP_BY_NAME
from ssalmeok.core.balance.levels import level_of
from ssalmeok.core.balance.arcade import MAIL_ITEM_N_MAX, MAIL_ITEM_ONE
from ssalmeok.core.balance.quests import (ACH_STEPS, DAILY_TARGETS, DEFAULT_QUESTS, GEMS_RANGE, ID_PATTERN, LINES_MAX,
                                          MAX_RANGE, NAME_MAX, ONE_TIME_KINDS, QUEST_ITEM_KINDS, QUEST_ITEMS_MAX,
                                          SERVER_KINDS, SET_ID_PATTERN, SET_NEED_KINDS, SET_NEED_MAX, SETS_MAX)

ID_RE = re.compile(ID_PATTERN)
SET_ID_RE = re.compile(SET_ID_PATTERN)
ITEM_ID_RE = re.compile(r"[a-z0-9_]{1,32}")         # 보상 물건 id (운영 우편 물건 id 와 같은 모양, 빈 글자는 안 됨)
SECTIONS = ("daily", "weekly", "achievements")      # 설정의 칸. weekly 는 아직 쓰지 않음(창에 '준비 중'), 일일과 같은 규칙으로 정리


def _int_in(v, lo, hi):
    """lo 이상 hi 이하의 정수면 int, 아니면 None (참/거짓, 소수, 글자는 None. 5.0 은 5)"""
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or v in (float("inf"), float("-inf")):
        return None
    if v != int(v) or not lo <= v <= hi:
        return None
    return int(v)


def clean_items(items):
    """도전과제 보상 물건 목록을 정리한 새 목록 (이상하면 None, 빈 목록이면 []). 서버 private.quest_items_ok 와 같은 규칙:
    목록이고 QUEST_ITEMS_MAX 줄까지, 줄마다 칸이 정확히 kind·id·n, kind 는 QUEST_ITEM_KINDS, id 는 1~32자의 [a-z0-9_],
    n 은 1~MAIL_ITEM_N_MAX 정수이고 한 번만 의미가 있는 종류(스킨·효과·테두리)는 1."""
    if not isinstance(items, list) or len(items) > QUEST_ITEMS_MAX:
        return None
    out = []
    for it in items:
        if not isinstance(it, dict) or set(it) != {"kind", "id", "n"}:
            return None
        kind, iid = it["kind"], it["id"]
        if kind not in QUEST_ITEM_KINDS or not isinstance(iid, str) or not ITEM_ID_RE.fullmatch(iid):
            return None
        n = _int_in(it["n"], 1, 1 if kind in MAIL_ITEM_ONE else MAIL_ITEM_N_MAX)
        if n is None:
            return None
        out.append({"kind": kind, "id": iid, "n": n})
    return out


def clean_line(section, line):
    """설정 한 줄을 정리한 새 dict (이상하면 None). section: 'daily' / 'weekly' / 'achievements'.
    모든 칸이 있어야 하고(id, type, name, 그리고 일일은 target, 도전과제는 step, gems), hidden 은 참/거짓(선택, 참일 때만 남김),
    도전과제의 max 는 선택(MAX_RANGE, 1회성 종류는 늘 1), 도전과제의 items 는 선택(clean_items, 빈 목록이면 뺌).
    모르는 칸은 조용히 뺍니다. 서버 private.quest_line 과 같은 규칙."""
    if not isinstance(line, dict):
        return None
    lid, kind, name = line.get("id"), line.get("type"), line.get("name")
    if not isinstance(lid, str) or not ID_RE.fullmatch(lid) or not isinstance(name, str):
        return None
    if not 1 <= len(name) <= NAME_MAX:
        return None
    ach = section == "achievements"
    ranges = ACH_STEPS if ach else DAILY_TARGETS
    if kind not in ranges:
        return None
    field = "step" if ach else "target"
    num = _int_in(line.get(field), *ranges[kind])
    gems = _int_in(line.get("gems"), *GEMS_RANGE)
    if num is None or gems is None:
        return None
    out = {"id": lid, "type": kind, "name": name, field: num, "gems": gems}
    if ach and "max" in line and line["max"] is not None:
        top = _int_in(line["max"], *MAX_RANGE)
        if top is None:
            return None
        out["max"] = top
    if ach and kind in ONE_TIME_KINDS:
        out["max"] = 1                      # 1회성: 한 번만 받음
    if ach and "items" in line and line["items"] is not None:
        items = clean_items(line["items"])
        if items is None:
            return None
        if items:
            out["items"] = items
    hidden = line.get("hidden", False)
    if not isinstance(hidden, bool):
        return None
    if hidden:
        out["hidden"] = True
    return out


def clean_need(need):
    """세트의 모을 것 목록을 정리한 새 목록 [{"kind", "id"}] (이상하면 None). 서버 private.set_need_ok 와 같은 규칙:
    1~SET_NEED_MAX 줄, 줄마다 칸이 정확히 kind·id, 종류는 SET_NEED_KINDS, 같은 것은 한 번."""
    if not isinstance(need, list) or not 1 <= len(need) <= SET_NEED_MAX:
        return None
    out = []
    for it in need:
        if not isinstance(it, dict) or set(it) != {"kind", "id"}:
            return None
        kind, iid = it["kind"], it["id"]
        if kind not in SET_NEED_KINDS or not isinstance(iid, str) or not ITEM_ID_RE.fullmatch(iid):
            return None
        row = {"kind": kind, "id": iid}
        if row in out:
            return None
        out.append(row)
    return out


def clean_set(line):
    """세트 도전과제 한 줄을 정리한 새 dict {"id", "name", "need", "count", "gems", "items"[, "hidden"]} (이상하면 None).
    서버 admin_save_set 이 받는 것과 같은 규칙 (보석이나 물건 중 하나는 있어야 함). 모르는 칸은 조용히 뺍니다."""
    if not isinstance(line, dict):
        return None
    sid, name = line.get("id"), line.get("name")
    if not isinstance(sid, str) or not SET_ID_RE.fullmatch(sid) or not isinstance(name, str) or not 1 <= len(name) <= NAME_MAX:
        return None
    need, items = clean_need(line.get("need")), clean_items(line.get("items"))
    if need is None or items is None:
        return None
    count, gems = _int_in(line.get("count"), 1, len(need)), _int_in(line.get("gems"), *GEMS_RANGE)
    hidden = line.get("hidden", False)
    if count is None or gems is None or not (gems or items) or not isinstance(hidden, bool):
        return None
    out = {"id": sid, "name": name, "need": need, "count": count, "gems": gems, "items": items}
    if hidden:
        out["hidden"] = True
    return out


def clean_sets(lines):
    """세트 목록 정리: 이상한 줄은 그 줄만 빼고 같은 id 는 처음 것만, SETS_MAX 개까지 (목록이 아니면 빈 목록)"""
    out, ids = [], set()
    for line in lines if isinstance(lines, list) else []:
        c = clean_set(line)
        if c is not None and c["id"] not in ids and len(out) < SETS_MAX:
            ids.add(c["id"])
            out.append(c)
    return out


def clean_config(raw):
    """서버 설정 -> 정리한 설정 {"v": 1, "daily": [...], "weekly": [...], "achievements": [...]} (새 dict).
    세트 도전과제가 있으면 "sets": [...] 도 (없으면 칸이 없음: 세트를 모르는 예전 서버와 같은 모양)."""
    if not isinstance(raw, dict):
        return copy.deepcopy(DEFAULT_QUESTS)
    out = {"v": 1}
    for section in SECTIONS:
        lines = raw.get(section)
        if not isinstance(lines, list):
            out[section] = copy.deepcopy(DEFAULT_QUESTS[section])
            continue
        kept, ids, kinds = [], set(), set()
        for line in lines:
            c = clean_line(section, line)
            if c is None or c["id"] in ids:
                continue
            if section == "achievements":
                if c["type"] in kinds:
                    continue
                kinds.add(c["type"])
            elif len(kept) >= LINES_MAX:
                continue
            ids.add(c["id"])
            kept.append(c)
        out[section] = kept
    sets = clean_sets(raw.get("sets"))
    if sets:
        out["sets"] = sets
    return out


def config_problems(raw):
    """관리 창이 보낼 설정의 문제 글 목록 (없으면 빈 목록). 서버 admin_set_quests 가 거절하는 것과 같음:
    객체가 아님, 칸이 목록이 아님, 이상한 줄, 같은 id, 같은 종류의 도전과제, 일일·주간 LINES_MAX 줄 넘음."""
    if not isinstance(raw, dict):
        return ["설정 모양이 이상해요"]
    out = []
    for section in SECTIONS:
        lines = raw.get(section, [])
        if not isinstance(lines, list):
            out.append(f"{section}: 목록이 아니에요")
            continue
        ids, kinds = set(), set()
        if section != "achievements" and len(lines) > LINES_MAX:
            out.append(f"{section}: 줄은 {LINES_MAX}개까지예요")
        for i, line in enumerate(lines):
            c = clean_line(section, line)
            if c is None:
                out.append(f"{section}[{i}]: 값이 범위를 벗어났어요")
                continue
            if c["id"] in ids:
                out.append(f"{section}[{i}]: 같은 id({c['id']})가 있어요")
            ids.add(c["id"])
            if section == "achievements":
                if c["type"] in kinds:
                    out.append(f"{section}[{i}]: 같은 종류({c['type']})가 있어요")
                kinds.add(c["type"])
    return out


# ---------- 일일 진행도 ----------
def quest_of(farm):
    """농장의 'quest' 칸 (없거나 모양이 이상하면 빈 기본값 모양의 새 dict: 읽기만 할 때)"""
    q = farm.get("quest") if isinstance(farm, dict) else None
    if not isinstance(q, dict):
        return {"day": "", "keys0": 0, "n": {}, "seen": []}
    return q


def daily_progress(line, farm, today, logged_in=False, arcade_today=0):
    """일일 퀘스트 한 줄의 오늘(today: 'YYYY-MM-DD', 한국 시간) 진행도.
    login: 로그인해 있으면 1. arcade: 서버가 알려 준 오늘 판 수(arcade_today). gacha·harvest·sell: 농장 quest.n 의 수.
    keys: counts.keys - quest.keys0. 농장 quest.day 가 오늘이 아니면 카운터는 0(아직 오늘 센 게 없음, 날짜가 바뀌면 Game.quest_roll 이 새로 셈)."""
    kind = line["type"]
    if kind == "login":
        return 1 if logged_in else 0
    if kind == "arcade":
        return max(0, int(arcade_today or 0))
    q = quest_of(farm)
    if q.get("day") != today:
        return 0
    if kind == "keys":
        keys = farm.get("counts", {}).get("keys", 0) if isinstance(farm.get("counts"), dict) else 0
        return max(0, keys - q.get("keys0", 0))
    n = q.get("n")
    return n.get(kind, 0) if isinstance(n, dict) else 0


def daily_rows(cfg, farm, today, claimed=(), logged_in=False, arcade_today=0):
    """화면에 보일 일일 줄 (숨긴 줄은 뺌): {"id", "type", "name", "target", "gems", "progress", "claimed", "ready"}.
    progress 는 target 을 넘지 않게 자름. claimed: 오늘 받은 퀘스트 id 모음(서버 quest_state 의 daily). ready: 다 했고 아직 안 받음."""
    got = set(claimed or ())
    out = []
    for line in cfg.get("daily", []):
        if line.get("hidden"):
            continue
        p = min(daily_progress(line, farm, today, logged_in, arcade_today), line["target"])
        done = line["id"] in got
        out.append({"id": line["id"], "type": line["type"], "name": line["name"], "target": line["target"],
                    "gems": line["gems"], "progress": p, "claimed": done, "ready": not done and p >= line["target"]})
    return out


# ---------- 도전과제 ----------
def crop_top(name):
    """작물의 만렙 (지금 작물 표의 레벨표 길이, 표에 없으면 None). 작물 표(내장 + 서버 콘텐츠)에서 읽으므로 레벨디자인이 바뀌어도 그대로 맞음"""
    c = CROP_BY_NAME.get(name)
    return len(c["levels"]) if c is not None else None


def maxed_crops(farm):
    """만렙에 닿은 작물 이름 모음 (지금 작물 표에 있는 것만, 같은 이름은 한 번)"""
    out = set()
    for st in farm.get("crops", []):
        if not isinstance(st, dict):
            continue
        top, lvl = crop_top(st.get("id")), st.get("level", 1)
        if top is not None and isinstance(lvl, int) and not isinstance(lvl, bool) and lvl >= top:
            out.add(st["id"])
    return out


def crop_count(farm):
    """만렙 찍은 작물 개수 과제의 최대 단계 (max 를 적지 않았을 때): 지금 작물 표의 작물 수.
    숨긴 작물은 가졌을 때만 셉니다 (마이페이지 도감과 같은 기준: 못 사는 작물로 끝나지 않는 과제가 되지 않게)."""
    owned = {st.get("id") for st in farm.get("crops", []) if isinstance(st, dict)}
    return sum(1 for c in CROPS if not c.get("hidden") or c["name"] in owned)


def ach_progress(kind, farm, has_art=None, server=None):
    """도전과제 종류의 진행도 (농장 값에서). 서버 private.ach_progress 와 같은 계산이고, 다른 곳은:
    대표·친구 과제(SERVER_KINDS)는 server(서버 quest_state 의 progress: 종류 -> 수, 로그인 전이면 없음)의 값 (없으면 0).
    backgrounds 는 has_art(스킨 id -> 배경 그림이 있는지, 화면이 줌)가 있으면 가진 스킨 중 배경이 있는 것만 셉니다(설정 창 배경 탭과 같은 기준).
    없으면 기본 스킨을 뺀 가진 스킨 수(서버가 보는 상한과 같음).
    crops 는 처음부터 가진 작물을 뺀 가진 작물 종류 수.
    crop_max 는 지금 작물 표의 만렙(레벨표 길이)에 닿은 작물 수 (서버는 앱이 보낸 수와 서버가 센 수 중 작은 쪽). 모르는 종류는 0."""
    if kind == "animals":
        return sum(1 for n in farm.get("animals", {}).values() if isinstance(n, int) and n >= 1)
    if kind == "backgrounds":
        skins = [s for s in dict.fromkeys(farm.get("skins", [])) if isinstance(s, str) and s != DEFAULT_SKIN]
        return sum(1 for s in skins if has_art(s)) if has_art else len(skins)
    if kind == "effects":
        return len(set(farm.get("effects", [])))
    if kind == "crops":                         # 처음부터 가진 작물은 빼고 셈 (이슈 #256)
        return max(0, len({st.get("id") for st in farm.get("crops", []) if isinstance(st, dict)}) - 1)
    if kind == "keys":
        c = farm.get("counts")
        return c.get("keys", 0) if isinstance(c, dict) else 0
    if kind == "level":
        return level_of(farm.get("exp", 0))
    if kind == "basket":
        b = farm.get("basket")
        cap = b.get("cap", BASKET_START) if isinstance(b, dict) else BASKET_START
        return max(0, (cap - BASKET_START) // BASKET_STEP)
    if kind == "crop_levels":
        return sum(max(0, st.get("level", 1) - 1) for st in farm.get("crops", []) if isinstance(st, dict))
    if kind == "crop_max":
        return len(maxed_crops(farm))
    if kind in ("auto", "basket_full"):
        seen = quest_of(farm).get("seen", [])
        return 1 if kind in seen or (kind == "auto" and farm.get("auto")) else 0
    if kind == "keys_reach":
        c = farm.get("counts")
        return c.get("keys", 0) if isinstance(c, dict) else 0
    if kind in ("animal_screen", "animal_taskbar"):     # 켠 적 있음 (Game.toggle_animal 이 남김) 또는 지금 켜 둔 동물이 있음
        seen = quest_of(farm).get("seen", [])
        on = farm.get("animal_on" if kind == "animal_screen" else "walk_on")
        return 1 if kind in seen or (isinstance(on, list) and on) else 0
    if kind in SERVER_KINDS:
        v = (server or {}).get(kind, 0)
        return v if isinstance(v, int) and not isinstance(v, bool) and v > 0 else 0
    return 0


def ach_steps(line, progress, upto=0):
    """도전과제 한 줄의 단계: {"have": 받은 단계 수, "top": 진행도로 닿은 단계 수, "ready": 쌓여서 받을 수 있는 단계 수,
    "stage": 다음 단계 번호, "next": 다음 문턱(진행도 값, 끝났으면 None), "done": 최대 단계까지 받음,
    "gems": [수령] 한 번(한 단계)에 받을 보석, "upto": [수령]하면 새로 적힐 받은 데까지의 값,
    "gems_all"·"upto_all": [모두 받기]처럼 쌓인 단계를 모두 받을 때의 보석·받은 데까지}. 받을 것이 없으면 보석 0, upto 그대로.
    받은 기록은 단계 번호가 아니라 진행도 값(upto)이라 step 을 바꿔도 흔들리지 않습니다 (예: upto 30, step 5 이면 다음 문턱 35).
    시즌 초기화로 진행도가 내려가면 지난 upto 를 넘어야 다음 단계 (ready 는 0 아래로 내려가지 않음)."""
    step, top_max = line["step"], line.get("max")
    have = upto // step
    top = progress // step
    if top_max is not None:
        have, top = min(have, top_max), min(top, top_max)
    ready = max(0, top - have)
    done = top_max is not None and have >= top_max
    one = min(ready, 1)
    return {"have": have, "top": top, "ready": ready, "stage": have + 1, "next": None if done else (have + 1) * step,
            "done": done, "gems": one * line["gems"], "upto": max(upto, (have + one) * step) if ready else upto,
            "gems_all": ready * line["gems"], "upto_all": max(upto, top * step) if ready else upto}


def owns_item(farm, kind, iid):
    """농장이 그 아이템을 가졌는지 (서버 private.set_owned 와 같은 기준): 동물은 1마리 이상, 스킨·효과·테두리는 영구로 가진 것만(기간제 rent 는 아님)"""
    if kind == "animal":
        n = (farm.get("animals") or {}).get(iid, 0)
        return isinstance(n, int) and n >= 1
    return iid in (farm.get({"skin": "skins", "effect": "effects", "frame": "frames"}.get(kind)) or [])


def set_rows(cfg, farm, upto=None):
    """화면에 보일 세트 줄 (숨긴 줄은 뺌): 도전과제 줄과 같은 칸(type 'set', one_time, 진행도는 채웠는지 0/1) +
    "need": [{"kind", "id", "owned"}], "got": 가진 수, "count": 필요 수.
    진행도를 개수로 적지 않으므로 관리자가 필요 수를 바꿔도 이미 받은 세트는 받은 그대로입니다 (서버 quest_claim 과 같음)."""
    out = []
    for line in cfg.get("sets", []):
        if line.get("hidden"):
            continue
        need = [dict(it, owned=owns_item(farm, it["kind"], it["id"])) for it in line["need"]]
        got = sum(1 for it in need if it["owned"])
        p = 1 if got >= line["count"] else 0
        row = {"id": line["id"], "type": "set", "name": line["name"], "step": 1, "gems": line["gems"], "max": 1, "progress": p,
               "items": copy.deepcopy(line["items"]), "one_time": True, "need": need, "got": got, "count": line["count"]}
        row.update(ach_steps(row, p, max(0, int((upto or {}).get(line["id"], 0) or 0))))
        out.append(row)
    return out


def ach_rows(cfg, farm, upto=None, has_art=None, server=None):
    """화면에 보일 도전과제 줄 (숨긴 줄은 뺌): {"id", "type", "name", "step", "gems", "max", "progress", "items", "one_time"}
    + ach_steps 의 값. items 는 한 단계의 보상 물건(없으면 빈 목록), one_time 은 1회성 과제.
    차례: 세트 도전과제(set_rows) → 1회성 과제 → 나머지 (각각은 설정 순서).
    upto: 과제 id -> 받은 데까지의 진행도 (서버 quest_state 의 ach, 없으면 0). server: 서버가 센 진행도 (ach_progress).
    만렙 찍은 작물 개수(crop_max)는 max 를 적지 않았으면 지금 작물 표의 작물 수(crop_count) // step 을 최대 단계로 씁니다."""
    upto = upto or {}
    out = []
    for line in cfg.get("achievements", []):
        if line.get("hidden"):
            continue
        p = ach_progress(line["type"], farm, has_art, server)
        if line["type"] == "crop_max" and line.get("max") is None:
            line = dict(line, max=crop_count(farm) // line["step"])    # 단계 간격이 2 면 작물 수의 절반 단계
            if line["max"] < 1:                 # 작물 수가 단계 간격보다 적음 (있을 수 없지만): 끝없음과 같게
                line.pop("max")
        row = {"id": line["id"], "type": line["type"], "name": line["name"], "step": line["step"], "gems": line["gems"],
               "max": line.get("max"), "progress": p, "items": copy.deepcopy(line.get("items", [])),
               "one_time": line["type"] in ONE_TIME_KINDS}
        row.update(ach_steps(line, p, max(0, int(upto.get(line["id"], 0) or 0))))
        out.append(row)
    out.sort(key=lambda r: not r["one_time"])          # 안정 정렬: 1회성 과제가 먼저, 나머지는 설정 순서
    return set_rows(cfg, farm, upto) + out


def ready_ids(cfg, farm, today, claimed=(), upto=None, logged_in=False, arcade_today=0, has_art=None, server=None):
    """지금 받을 수 있는 (일일 id 목록, 도전과제 id 목록). [모두 받기]와 빨간 점이 씀"""
    daily = [r["id"] for r in daily_rows(cfg, farm, today, claimed, logged_in, arcade_today) if r["ready"]]
    ach = [r["id"] for r in ach_rows(cfg, farm, upto, has_art, server) if r["ready"]]
    return daily, ach


def has_badge(cfg, farm, today, claimed=(), upto=None, logged_in=False, arcade_today=0, has_art=None, server=None):
    """받을 것이 하나라도 있으면 True (대메뉴 도전과제 버튼·펼침 판의 빨간 점). 받기는 로그인해야 하므로 로그인하지 않았으면 False."""
    if not logged_in:
        return False
    daily, ach = ready_ids(cfg, farm, today, claimed, upto, logged_in, arcade_today, has_art, server)
    return bool(daily or ach)
