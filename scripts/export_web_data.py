"""웹 버전이 읽는 숫자 파일 web/src/data/game-data.json 을 파이썬 원본에서 뽑습니다 (docs/plans/2026-12-05-웹-버전.md).
웹은 이 파일만 읽고 손으로 고치지 않습니다. 숫자나 표를 바꾸면 이 스크립트를 다시 돌려 파일을 새로 만듭니다.
scripts/check.py 가 파일이 최신인지 확인합니다 (다르면 이 스크립트를 돌리라고 알려 줌).
컴퓨터마다 다른 값(절대 경로, 환경 변수로 바꾼 서버 주소)은 넣지 않아서 어디서 돌려도 같은 글자가 나옵니다.
사용법:  uv run python scripts/export_web_data.py"""
import json
import pathlib

from ssalmeok.core import animals, content, farm
from ssalmeok.core.balance import arcade as arcade_balance
from ssalmeok.core.balance import (basket, boosts, cosmetics, crops, gacha, legacy_v1, levels, macro, prestige, quests, rates,
                                   shake)
from ssalmeok.core.game import (BATCH_SPREAD_MAX, CARRY_LEVEL_MAX_SECS, REMOTE_MAX_CLICKS, REMOTE_MAX_GEMS,
                                REMOTE_MAX_PRESSES)
from ssalmeok.net import config
from ssalmeok.net import game_log as net_game_log
from ssalmeok.net import pets as net_pets
from ssalmeok.net import sync as net_sync
# 화면 라이브러리(PySide6)를 불러오지 않는 파일입니다 (ui/__init__, ui/theme/__init__ 은 설명 글뿐, consts 는 core 만 import)
from ssalmeok.ui.theme.consts import (DUE_MAX_MS, PET_SYNC_EVERY_MS, POLICY_BELL_SPREAD_MS, POLICY_CHECK_MS,
                                      POLICY_LIVE_MS, POLICY_SEEN_MS)
from ssalmeok.update.version import VERSION

ROOT = pathlib.Path(__file__).resolve().parent.parent
RESOURCES = ROOT / "resources"
OUT = ROOT / "web" / "src" / "data" / "game-data.json"
HOW = "uv run python scripts/export_web_data.py"


def _consts(module, names):
    """모듈의 상수들을 {이름: 값} 으로 (순서는 names 그대로)"""
    return {n: plain(getattr(module, n)) for n in names}


def plain(v):
    """JSON 으로 그대로 쓸 수 있는 값으로: 튜플 -> 배열, 경로 -> 글자"""
    if isinstance(v, dict):
        return {str(k): plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [plain(x) for x in v]
    if isinstance(v, pathlib.PurePath):
        return v.as_posix()
    return v


def _rel(path):
    """resources/ 기준 상대 경로 (늘 / 로). 파일이 없는 칸은 None"""
    if not path:
        return None
    return pathlib.Path(path).resolve().relative_to(RESOURCES.resolve()).as_posix()


def bundled(kind):
    """앱에 들어 있는 항목들: {"id", "data", "files"}. 그림 파일은 resources/ 기준 상대 경로 (실행 중에만 있는 칸은 뺌)"""
    return [{"id": b["id"], "data": plain(b["data"]), "files": {s: _rel(p) for s, p in b["files"].items()}}
            for b in content.bundled(kind)]


def content_consts():
    """서버 콘텐츠 검사·합치기에 쓰는 숫자와 규칙 (core/content.py). 웹의 content.ts 가 읽음.
    정규식(*_RE)은 파이썬 모양 그대로(웹이 같은 뜻으로 바꿔 씀), 새싹 그림은 resources/ 기준 상대 경로"""
    out = _consts(content, ("ACTIVE", "HIDDEN", "SLOTS", "REQUIRED", "COLOR_KEYS", "MAX_PRICE", "MAX_NAME",
                            "MAX_CROP_NAME", "MAX_LEVELS", "MAX_STEP", "FPS_RANGE", "SCALE_RANGE", "PIXEL_RANGE",
                            "EFFECT_GROUPS", "STAGE_SLOTS"))
    out.update(ID_RE=content.ID_RE.pattern, FILE_RE=content.FILE_RE.pattern, COLOR_RE=content.COLOR_RE.pattern,
               SPROUT_FILE=_rel(content.crop_file("쌀", 1)))
    return out


def pets_consts():
    """서버 펫 행 읽기 규칙 (net/pets.py). 웹의 animals.ts 가 읽음. 정규식은 파이썬 모양 그대로"""
    out = _consts(net_pets, ("MOTIONS", "SHEET", "ACTIVE", "HIDDEN"))
    out.update(ID_RE=net_pets.ID_RE.pattern, FILE_RE=net_pets.FILE_RE.pattern, SHEET_RE=net_pets.SHEET_RE.pattern)
    return out


def build():
    """웹이 읽을 숫자 전부 (dict). 같은 입력이면 같은 값"""
    crop_items = [{"id": b["id"], **{k: b["data"][k] for k in ("name", "unlock", "price", "steps", "levels")},
                   "files": {s: _rel(p) for s, p in b["files"].items()}}
                  for b in content.bundled("crop")]
    return {
        "version": VERSION,
        "levels": list(levels.LEVELS),
        "crops": plain(crop_items),
        "crop_img": plain(content.CROP_IMG),
        "stage_names": list(crops.STAGE_NAMES),
        "auto_price": crops.AUTO_PRICE,
        "boosts": plain(boosts.BOOSTS),
        "level_boosts": plain(boosts.LEVEL_BOOSTS),
        # 농장 'boosts' 칸에서 이어 켤 때 확인하는 표: 없앤 부스트도 남은 시간까지 (Game._load_boosts, 이슈 #179)
        "retired_boosts": plain(boosts.RETIRED_BOOSTS),
        "retired_level_boosts": plain(boosts.RETIRED_LEVEL_BOOSTS),
        "carry_level_max_secs": CARRY_LEVEL_MAX_SECS,
        "gem_chance": boosts.GEM_CHANCE,
        "click_cap": boosts.CLICK_CAP,
        # 뽑기: 동물이 안 나온 나머지를 코인 : 보석 = COIN_GEM_SPLIT 로 나눔, 보석이 나오면 GACHA_GEMS 개, 연속 뽑기 MULTI_PULL 회
        "gacha": _consts(gacha, ("GACHA_COST", "ANIMAL_CHANCE", "COIN_GEM_SPLIT", "GACHA_GEMS", "MULTI_PULL",
                                 "GACHA_COIN_RATIO", "DUP_GEMS", "SLOT_START", "SLOT_MAX",
                                 "SLOT_PRICES", "WALK_SLOT_START", "WALK_SLOT_MAX", "WALK_SLOT_PRICES")),
        "macro": _consts(macro, ("PRESS_CAP", "FAST_RATE", "SUSPECT_WINDOW", "SUSPECT_SECONDS", "CLEAR_SECONDS")),
        "rates": _consts(rates, ("RATE_KEYS", "MULT_KEYS", "GACHA_KEYS", "RATE_RANGES", "DEFAULT_RATES")),
        "skins": bundled("skin"),
        "effects": bundled("effect"),
        "fonts": bundled("font"),
        "defaults": {**_consts(cosmetics, ("DEFAULT_SKIN", "DEFAULT_FONT", "RENT_PRICE", "RENT_DAYS", "RENT_SECS")),
                     "RENT_KINDS": list(cosmetics.RENT_KINDS)},     # 기간제 스킨·효과 (이슈 #159)
        "content": content_consts(),
        "pets": pets_consts(),
        "farm": {"COUNT_MAX": farm.COUNT_MAX, "UNKNOWN_CROP_NAME": farm.UNKNOWN_CROP_NAME,
                 "SEASON_KEEP": list(farm.SEASON_KEEP), "ID_RE": content.ID_RE.pattern,
                 "DEV_MARKS": list(farm.DEV_MARKS), "COUNT_KEYS": list(farm.COUNT_KEYS),
                 "ARCADE_DAY_RE": farm.ARCADE_DAY_RE.pattern, "ARCADE_GAME_RE": farm.ARCADE_GAME_RE.pattern,
                 "LEGACY_ARCADE_GAME": farm.LEGACY_ARCADE_GAME,
                 "BASKET_LEVEL_RE": farm.BASKET_LEVEL_RE.pattern,
                 "LIFE_MAPS": list(farm.LIFE_MAPS), "LIFE_SUMS": list(farm.LIFE_SUMS),
                 "BOOST_KINDS": list(farm.BOOST_KINDS), "BOOST_UNTIL_MAX": farm.BOOST_UNTIL_MAX,
                 "BOOST_MULT_MAX": farm.BOOST_MULT_MAX,
                 "RENT_KINDS": list(farm.RENT_KINDS), "RENT_UNTIL_MAX": farm.RENT_UNTIL_MAX,
                 "COIN_MAX": farm.COIN_MAX, "TABLE_VERSION": farm.TABLE_VERSION, "TABLE_MAX": farm.TABLE_MAX,
                 # 퀘스트 진행도 'quest' (이슈 #160·#161): n 의 칸·seen 의 값 모양, seen 수 한도, 앱이 세는 카운터·평생 표시 이름
                 "QUEST_NAME_RE": farm.QUEST_NAME_RE.pattern, "SEEN_MAX": quests.SEEN_MAX,
                 "QUEST_COUNTERS": list(quests.QUEST_COUNTERS), "SEEN_KEYS": list(quests.SEEN_KEYS),
                 # 프레스티지 'prestige' (이슈 #191): 회차 상한, last 의 칸과 칸마다 상한
                 "PRESTIGE_N_MAX": farm.PRESTIGE_N_MAX, "PRESTIGE_SEASON_MAX": farm.PRESTIGE_SEASON_MAX,
                 "PRESTIGE_LEVEL_MAX": farm.PRESTIGE_LEVEL_MAX, "PRESTIGE_LAST_KEYS": list(farm.PRESTIGE_LAST_KEYS)},
        # 프레스티지 보상 표 (core/balance/prestige.py, scripts/import_prestige.py 가 xlsx 에서 만듦): [도달 레벨, 누적 보상 코인]
        "prestige": _consts(prestige, ("PRESTIGE_COINS", "PRESTIGE_STEP", "PRESTIGE_GEMS_PER_100")),
        # 레벨디자인 v1 작물 표 (core/balance/legacy_v1.py, 이슈 #153): v1 기록을 v2 로 옮길 때 환불 코인 셈에만 씀
        "legacy_crops": plain(legacy_v1.CROPS_V1),
        # 농장 arcade 항목을 정리할 때 쓰는 숫자 (웹은 오락실을 열지 않지만 기록은 파이썬과 똑같이 정리해 남김).
        "arcade": _consts(arcade_balance, ("ARCADE_GEMS_MAX", "CLAIMED_KEEP")),
        # 바구니 (core/balance/basket.py): 칸 수·확장 가격·그림 단계, 농장 basket 정리에 쓰는 상한
        "basket": _consts(basket, ("BASKET_START", "BASKET_STEP", "BASKET_MAX", "BASKET_CURRENCY", "BASKET_PRICES",
                                   "BASKET_STAGES", "BASKET_FULL", "BASKET_EMPTY", "BASKET_LEVEL_MAX", "BASKET_SANE_MAX")),
        "animals": plain([animals._clean_entry(a) for a in animals.BUILTIN]),
        # Game 규칙 안의 숫자 (core/game.py 맨 위): 시각 없이 몰려 온 키 입력을 나눠 놓는 가장 긴 시간(초)
        "game": {"BATCH_SPREAD_MAX": BATCH_SPREAD_MAX},
        "shake": _consts(shake, ("SHAKE_FIRST_MIN", "SHAKE_FIRST_MAX", "SHAKE_GAP_MIN", "SHAKE_GAP_MAX",
                                 "SHAKE_AWAY_RATE", "SHAKE_WINDOW", "SHAKE_NEED", "SHAKE_GEMS_MIN",
                                 "SHAKE_GEMS_MAX", "SHAKE_PERIOD_MAX", "SHAKE_TAP_NEED", "TAP_GEM_MIN", "TAP_GEM_MAX",
                                 "TAP_GEM_PERIOD_MAX", "GEM_PERIOD_HOURS")),
        "sync": dict(_consts(net_sync, ("LEASE_SECS", "UPLOAD_EVERY", "PUSH_EVERY", "PRESENCE_EVERY", "MIRROR_EVERY",
                                        "ABSORB_EVERY", "ABSORB_IDLE_EVERY", "TOUCH_EVERY", "MIRROR_LIVE_EVERY",
                                        "ABSORB_LIVE_EVERY", "PUSH_MAX_PRESSES",
                                        "PUSH_MAX_CLICKS", "PUSH_MAX_GEMS", "ABSORBED_MAX")),
                     REMOTE_MAX_PRESSES=REMOTE_MAX_PRESSES, REMOTE_MAX_CLICKS=REMOTE_MAX_CLICKS,
                     REMOTE_MAX_GEMS=REMOTE_MAX_GEMS),
        "policy": {"POLICY_CHECK_MS": POLICY_CHECK_MS, "POLICY_SEEN_MS": POLICY_SEEN_MS, "DUE_MAX_MS": DUE_MAX_MS,
                   "PET_SYNC_EVERY_MS": PET_SYNC_EVERY_MS, "POLICY_LIVE_MS": POLICY_LIVE_MS,
                   "POLICY_BELL_SPREAD_MS": POLICY_BELL_SPREAD_MS},
        # 플레이 기록 (net/game_log.py, 이슈 #75): 줄 모양 검사 숫자·종류, 모아 둘 줄 수, 보내는 때. 정규식은 파이썬 모양 그대로
        "game_log": dict(_consts(net_game_log, ("KINDS", "RESULT_KINDS", "BATCHES", "QUEUE_VERSION", "QUEUE_MAX", "SEND_MAX",
                                                "FLUSH_ROUNDS", "COIN_MAX", "ANIMAL_N_MAX", "GEM_N_MAX", "COST_MAX",
                                                "DATA_MAX", "FIRST_MS", "EVERY_MS")),
                         ID_RE=net_game_log.ID_RE.pattern, CID_RE=net_game_log.CID_RE.pattern),
        # 서버 주소와 공개용 키 (누구에게 보여도 되는 값). 환경 변수로 바꾼 값이 아니라 config 의 기본 상수
        "server": {"url": config.SUPABASE_URL, "key": config.SUPABASE_KEY, "providers": list(config.PROVIDERS)},
    }


def dump(data):
    """파일에 쓸 글자 (한글 그대로, 들여쓰기 1칸, 키 순서 그대로, 끝에 줄바꿈 하나)"""
    return json.dumps(data, ensure_ascii=False, indent=1, sort_keys=False) + "\n"


def stale_message():
    """커밋된 파일이 지금 파이썬 숫자와 같으면 None, 다르거나 없으면 한국어 안내 글 (줄바꿈 모양 CRLF/LF 는 무시)"""
    want = dump(build())
    try:
        have = OUT.read_text(encoding="utf-8").replace("\r\n", "\n")
    except OSError:
        return f"{OUT.relative_to(ROOT).as_posix()} 가 없어요. `{HOW}` 를 돌려 주세요"
    if have != want:
        return f"{OUT.relative_to(ROOT).as_posix()} 가 파이썬 숫자와 달라요. `{HOW}` 를 돌려 주세요"
    return None


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:     # 어느 운영체제에서 돌려도 줄바꿈은 LF
        f.write(dump(build()))
    print(f"썼어요: {OUT.relative_to(ROOT).as_posix()}")


if __name__ == "__main__":
    main()
