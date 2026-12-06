"""쌀먹 - 미니게임 오락실 (Qt 없음). 게임 목록, 서버 설정 정리, 점수 -> 보석 계산이 여기 있습니다.
게임 하나의 규칙은 같은 폴더의 파일(word_rain.py, whack.py)에 있고, 이 파일은 그 파일들을 import 하지 않습니다.

하루는 한국 시간(KST, UTC+9) 자정에, 주는 한국 시간 월요일 0시에 바뀝니다(kst_day, week_end). 하루 상한과 보너스 받기는 Game.arcade_* 가 맡습니다."""
import datetime
import math

from ssalmeok.core.balance.arcade import BONUS_KEYS, CONFIG_RANGES, DEFAULT_CONFIG, GAME_DEFAULTS, GAME_RANGES

GAMES = [
    {"id": "word_rain", "name": "단어 소나기",
     "desc": "위에서 떨어지는 단어를 바닥에 닿기 전에 똑같이 쳐서 없애요. 오래 버틸수록 빨라져요.",
     "icon": "arcade/word_rain/icon.png"},
    {"id": "whack", "name": "두더지 잡기",
     "desc": "구멍에서 튀어나오는 두더지를 클릭해서 잡아요. 안전모 두더지는 두 번 때려야 잡혀요. 병아리를 때리면 3초가 줄어요! 60초 동안 점점 빨라져요.",
     "icon": "arcade/whack/icon.png"},
]
GAME_BY_ID = {g["id"]: g for g in GAMES}

KST = datetime.timezone(datetime.timedelta(hours=9))


def _read_int(v, lo, hi, default):
    """lo 이상 hi 이하의 정수 하나. 숫자가 아니거나(참/거짓, 글자, NaN·무한대, 소수 포함) 범위 밖이면 default"""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return default
    if isinstance(v, float) and (not math.isfinite(v) or v != int(v)):
        return default
    n = int(v)
    return n if lo <= n <= hi else default


def clean_config(d):
    """서버가 준 오락실 설정을 정리한 새 dict: {gem_score, daily_cap, weekly_bonus, min_seconds, games: {게임 id: {...}}}.
    이상한 값(범위 밖, 숫자가 아님)은 그 값만 기본값이 되고, 게임 항목이 없거나 이상하면 그 게임의 기본값을 씁니다.
    모르는 게임 id 는 뺍니다. d 는 고치지 않습니다."""
    d = d if isinstance(d, dict) else {}
    out = {k: _read_int(d.get(k), *CONFIG_RANGES[k], DEFAULT_CONFIG[k]) for k in DEFAULT_CONFIG}
    raw_games = d.get("games")
    raw_games = raw_games if isinstance(raw_games, dict) else {}
    games = {}
    for gid, defaults in GAME_DEFAULTS.items():
        raw = raw_games.get(gid)
        raw = raw if isinstance(raw, dict) else {}
        games[gid] = {k: _read_int(raw.get(k), *GAME_RANGES[k], v) for k, v in defaults.items()}
    out["games"] = games
    return out


def kst_day(epoch):
    """벽시계 초(epoch) -> 한국 시간 날짜 'YYYY-MM-DD' (하루는 한국 시간 자정에 바뀜)"""
    return datetime.datetime.fromtimestamp(epoch, KST).strftime("%Y-%m-%d")


def week_end(epoch):
    """벽시계 초(epoch)가 든 주가 끝나는 때(다음 월요일 0시 한국 시간)의 epoch 초. 주간 보상 정산 시각"""
    now = datetime.datetime.fromtimestamp(epoch, KST)
    start = (now - datetime.timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    return (start + datetime.timedelta(days=7)).timestamp()


def bonus_for(rank, cfg):
    """주간 순위 rank 등의 보상 보석 (1~3등만, 아니면 0). cfg 는 clean_config 를 거친 설정 (칸이 없으면 기본값)"""
    if isinstance(rank, bool) or not isinstance(rank, int) or not 1 <= rank <= len(BONUS_KEYS):
        return 0
    key = BONUS_KEYS[rank - 1]
    return cfg.get(key, DEFAULT_CONFIG[key])


def gems_for(score, seconds, cfg):
    """한 판의 보석 수: seconds 가 cfg 의 min_seconds 보다 짧으면 0, 아니면 점수 // gem_score (음수 점수는 0).
    cfg 는 clean_config 를 거친 설정. 하루 상한은 여기서 따지지 않습니다(Game.arcade_reward)."""
    if seconds < cfg.get("min_seconds", DEFAULT_CONFIG["min_seconds"]):
        return 0
    per = cfg.get("gem_score", DEFAULT_CONFIG["gem_score"])
    return max(0, int(score)) // per
