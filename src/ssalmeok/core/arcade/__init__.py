"""쌀먹 - 미니게임 오락실 (Qt 없음). 게임 목록, 서버 설정 정리, 주간 보상 계산이 여기 있습니다.
게임 하나의 규칙은 같은 폴더의 파일(word_rain.py, whack.py, night_farm/, day_field/, garden/)에 있고, 이 파일은 그 파일들을 import 하지 않습니다.

하루는 한국 시간(KST, UTC+9) 자정에, 주는 한국 시간 월요일 0시에 바뀝니다(kst_day, week_end).
판마다 주던 보석과 하루 상한은 없앴습니다(이슈 #162: 일일 퀘스트 '오락실 3회 완료'가 대신함). 주간 1~3등 보상(우편)만 남았습니다."""
import datetime
import math

from ssalmeok.core.balance.arcade import BONUS_KEYS, CONFIG_RANGES, DEFAULT_CONFIG, GAME_DEFAULTS, GAME_RANGES

GAMES = [
    {"id": "crate", "name": "딱 열 상자",
     "desc": "숫자가 적힌 작물을 네모로 묶어 합이 딱 10이 되면 거둬요. 2분 동안 많이 거두면 돼요. 규칙은 날마다 바뀌어요.",
     "icon": "arcade/crate/icon.png", "slot": 2, "input": "mouse"},
    {"id": "whack", "name": "두더지 잡기",
     "desc": "구멍에서 튀어나오는 두더지를 클릭해서 잡아요. 안전모 두더지는 두 번 때려야 잡혀요. 병아리를 때리면 3초가 줄어요! 60초 동안 점점 빨라져요.",
     "icon": "arcade/whack/icon.png", "slot": 3, "input": "mouse"},
    {"id": "night_farm", "name": "밤의 농장 지키기",
     "desc": "밤마다 몰려오는 해충을 볍씨 산탄총으로 막아요. 맵과 규칙은 날마다 바뀌고, 웨이브가 끝날 때마다 강화를 하나 골라요. 20웨이브를 버티면 새벽이 와요.",
     "icon": "arcade/night_farm/icon.png", "slot": 4, "input": "both"},
    {"id": "day_field", "name": "낮의 들판 지키기",
     "desc": "키보드만으로 움직이며 레벨이 오를 때마다 강화를 골라, 끝없이 몰려오는 해충을 얼마나 오래 버티는지 겨뤄요.",
     "icon": "arcade/day_field/icon.png", "slot": 0, "input": "keyboard"},
    {"id": "garden", "name": "또르르 텃밭",
     "desc": "작물을 텃밭에 떨어뜨려 같은 것끼리 합쳐 키워요. 넘치면 끝! 텃밭은 날마다 바뀌어요.",
     "icon": "arcade/garden/icon.png", "slot": 1, "input": "both"},
]
# slot: 오락실 맵의 게임기 자리 (view/arcade_map.py 의 SLOTS 번호, 겹치지 않음. 게임기 그림은 resources/arcade/<id>/cabinet.png)
# input: 말풍선에 보일 조작 ("keyboard" / "mouse" / "both", 글자는 view/arcade_map.py 의 INPUT_TEXT)
GAME_BY_ID = {g["id"]: g for g in GAMES}
# 오락실에서 뺀 게임 (이슈 #319). 규칙·화면·그림·소리·시험은 저장소에 그대로 있어, 되살리려면 이 항목을 GAMES 로 옮기고
# 숫자(RETIRED_DEFAULTS)·횟수 칸(net/arcade.py)·관리 칸(view/admin.py)도 같이 옮기면 됨. 빼고 나서도 지난 우편이 이름을 찾음(game_name)
RETIRED_GAMES = [
    {"id": "word_rain", "name": "단어 소나기",
     "desc": "위에서 떨어지는 단어를 바닥에 닿기 전에 똑같이 쳐서 없애요. 오래 버틸수록 빨라져요.",
     "icon": "arcade/word_rain/icon.png", "slot": 2, "input": "keyboard"},
]


def game_name(game_id):
    """게임 이름. 뺀 게임도 찾고, 모르는 게임이면 None"""
    return next((g["name"] for g in GAMES + RETIRED_GAMES if g["id"] == game_id), None)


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
    """서버가 준 오락실 설정을 정리한 새 dict: {weekly_bonus, weekly_bonus_2, weekly_bonus_3, min_seconds, games: {게임 id: {...}}}.
    이상한 값(범위 밖, 숫자가 아님)은 그 값만 기본값이 되고, 게임 항목이 없거나 이상하면 그 게임의 기본값을 씁니다.
    모르는 칸(예전 서버의 판 보석 gem_score·daily_cap 등)과 모르는 게임 id 는 뺍니다. d 는 고치지 않습니다."""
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

