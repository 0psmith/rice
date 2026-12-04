"""쌀먹 - 서버에서 정하는 게임 값: 배율과 지금 시즌 (화면과 무관, 표준 라이브러리만).
- game_rates(client): 서버 배율 {exp, grow, coin, gem} (RPC game_rates, 로그인 없이도 됨). 이상한 칸은 1.
- current_season(client): 지금 시즌 {id, name, started_at} (RPC current_season, 로그인 없이도 됨). 모양이 이상하면 None.
- 받은 값은 저장 폴더의 rates.json 에 둡니다 (load_cache / save_cache). 인터넷이 없으면 지난번 값, 받은 적이 없으면 기본(1).
서버 규칙: supabase/migrations/20261211000000_admin.sql. 배율 규칙: core/balance/rates.py."""
import json
import os
import time

from ssalmeok.core.balance.rates import DEFAULT_RATES, RATE_KEYS, clean_rates
from ssalmeok.net.client import OnlineError

CACHE_NAME = "rates.json"
CACHE_VERSION = 1


class GameConfigError(OnlineError):
    """서버 답의 모양이 배율·시즌이 아님 (프록시 페이지 등): 받아 둔 값을 그대로 씁니다."""

    def __init__(self):
        super().__init__("서버 배율·시즌 답의 모양이 이상해요")


def game_rates(client):
    """서버 배율. 칸이 하나도 없는 dict 나 dict 가 아닌 답은 GameConfigError (받아 둔 값을 1로 덮지 않게)"""
    raw = client.rpc("game_rates")
    if not isinstance(raw, dict) or not any(k in raw for k in RATE_KEYS):
        raise GameConfigError()
    return clean_rates(raw)


def clean_season(row):
    """시즌 줄 하나 -> {"id": 1 이상의 정수, "name": 글자, "started_at": 글자} 또는 None"""
    if isinstance(row, list):
        row = row[0] if row else None
    if not isinstance(row, dict):
        return None
    sid = row.get("id")
    if isinstance(sid, bool) or not isinstance(sid, int) or sid < 1:
        return None
    name = row.get("name")
    started = row.get("started_at")
    return {"id": sid, "name": name if isinstance(name, str) else "",
            "started_at": started if isinstance(started, str) else ""}


def current_season(client):
    """지금 시즌 {id, name, started_at}. 답의 모양이 이상하면 None (서버 오류는 그대로 OnlineError)"""
    return clean_season(client.rpc("current_season"))


def fetch(client):
    """(배율, 시즌) 을 서버에서. 시즌을 못 읽으면(예전 서버 등) 시즌만 None. 배율을 못 읽으면 OnlineError"""
    rates = game_rates(client)
    try:
        season = current_season(client)
    except OnlineError:
        season = None
    return rates, season


# ---------- 캐시 (rates.json) ----------
def _path(save_dir):
    return os.path.join(save_dir, CACHE_NAME)


def load_cache(save_dir):
    """받아 둔 (배율, 시즌). 파일이 없거나 깨졌으면 (기본 배율, None)"""
    try:
        with open(_path(save_dir), "r", encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return dict(DEFAULT_RATES), None
    if not isinstance(d, dict):
        return dict(DEFAULT_RATES), None
    return clean_rates(d.get("rates")), clean_season(d.get("season"))


def save_cache(save_dir, rates, season=None, now=None):
    """받은 값을 rates.json 에 씁니다 (원자적으로). 썼으면 True"""
    d = {"version": CACHE_VERSION, "rates": clean_rates(rates), "season": clean_season(season),
         "fetched_at": time.time() if now is None else now}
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
