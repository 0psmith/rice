"""오락실 소리: 소리 목록, 게임 일 -> 소리, 화면 -> 배경음악, 같은 소리 쿨다운 (Qt 없음, 설계 docs/plans/2026-12-21-오락실-소리.md)

소리 파일은 resources/sounds/<id>.wav (scripts/sound/make_sounds.py 가 합성). 재생은 platform/sound.py, 켜고 끄기와 흐름은 ui/sound.py.
설정(모두 컴퓨터마다): arcade_sound(소리 켜짐, 기본 꺼짐 = 음소거), arcade_sfx_volume·arcade_music_volume(0~100 %, 기본 50).
크기 %는 dB 로 고르게 나눕니다(gain_of: 100% = 파일 그대로, 50% = -20 dB, 10% = -36 dB, 0% = 무음). 합성한 파일이 최대치 가까이라
그대로는 너무 커서(효과음 400ms RMS 약 -9 dBFS, 게임 믹스 권고 -24 LUFS 보다 10~15 dB 큼) 기본은 50% 입니다(주인 확인 2026-12-21).
설정 창 '소리' 탭의 음소거 스위치는 arcade_sound 를 뒤집어 보이고, 오락실 맵의 스피커 버튼도 같은 값을 바꿈."""

KEY = "arcade_sound"
SFX_VOL_KEY = "arcade_sfx_volume"
MUSIC_VOL_KEY = "arcade_music_volume"
VOLUME_KEYS = (SFX_VOL_KEY, MUSIC_VOL_KEY)
VOL_DEFAULT = 50
VOL_MAX = 100
VOL_STEP = 10
VOL_RANGE_DB = 40       # 1% ~ 100% 가 덮는 dB 범위 (100% = 0 dB, 0% 는 무음)

TAB_SECTION = "오락실"
MUTE_NAME = "음소거"
MUTE_DESC = "켜면 오락실 효과음과 배경음악이 모두 꺼져요 · 오락실 맵 오른쪽 위 스피커 버튼과 같아요 · 이 컴퓨터에서만"
SFX_VOL_NAME = "효과음 크기"
SFX_VOL_DESC = "게임기 고르기·맞히기·쓰러짐 같은 짧은 소리 · 바꾸면 한 번 들려 줘요"
MUSIC_VOL_NAME = "배경음악 크기"
MUSIC_VOL_DESC = "오락실 맵과 게임마다 반복해서 나오는 음악"
SWITCH_NO = "이 컴퓨터에서는 소리를 낼 수 없어요"
TIP_ON = "소리 끄기"          # 켜져 있을 때 맵 버튼 말풍선 (누르면 끔)
TIP_OFF = "소리 켜기"

def clean_volume(value):
    """0~100 정수로 맞춤"""
    return max(0, min(VOL_MAX, int(round(value))))


def volume_of(settings, key):
    """설정의 크기(%). 숫자가 아니면(bool 포함) 기본값"""
    v = settings.get(key)
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return VOL_DEFAULT
    return clean_volume(v)


def volume_text(v):
    return f"{int(v)}%"


def gain_of(pct):
    """크기 % -> 파일에 곱할 진폭 배수. 사람 귀는 dB 로 느끼므로 칸마다 같은 dB 만큼 (100 -> 1, 50 -> 0.1, 0 -> 0)"""
    pct = max(0.0, min(float(VOL_MAX), float(pct)))
    if pct <= 0:
        return 0.0
    return 10 ** ((pct - VOL_MAX) / VOL_MAX * VOL_RANGE_DB / 20)


# 효과음 id -> (쿨다운 초, 동시에 낼 수). 쿨다운 안에 같은 소리를 또 부르면 내지 않음 (한 프레임에 적 50마리가 맞아도 한 번)
SFX = {
    # 맵·공통
    "ui_pick": (0.05, 1), "ui_start": (0.2, 1), "pause": (0.2, 1), "over": (0.5, 1), "best": (0.5, 1),
    # 단어 소나기
    "wr_ok": (0.03, 2), "wr_miss": (0.08, 1), "wr_land": (0.1, 2), "wr_stage": (0.3, 1),
    # 두더지 잡기
    "wh_hit": (0.03, 3), "wh_helmet": (0.03, 2), "wh_chick": (0.1, 1), "wh_combo": (0.2, 1),
    # 밤의 농장 지키기
    "nf_shot": (0.05, 3), "nf_hit": (0.05, 2), "nf_kill": (0.05, 3), "nf_boom": (0.08, 2), "nf_hurt": (0.3, 1),
    "nf_pickup": (0.05, 2), "nf_wave": (0.5, 1), "nf_boss": (0.5, 1), "nf_pick": (0.1, 1), "nf_dawn": (0.5, 1),
    # 낮의 들판 지키기
    "df_hit": (0.06, 2), "df_kill": (0.05, 3), "df_boss_down": (0.3, 1), "df_gem": (0.04, 3), "df_item": (0.1, 1),
    "df_level": (0.3, 1), "df_card": (0.1, 1), "df_chest": (0.3, 1), "df_hurt": (0.3, 1), "df_boss": (0.5, 1),
    "df_stage": (0.5, 1), "df_surge": (0.5, 1), "df_dusk": (0.5, 1),
    # 또르르 텃밭 (merge1~3: 합쳐서 생긴 작물이 클수록 낮고 묵직하게)
    "gd_drop": (0.1, 2), "gd_merge1": (0.05, 3), "gd_merge2": (0.05, 2), "gd_merge3": (0.1, 2), "gd_chain": (0.1, 2),
    "gd_danger": (1.5, 1), "gd_mole": (0.5, 1), "gd_wind": (0.5, 1),
    # 딱 열 상자
    "ct_ok": (0.05, 2), "ct_no": (0.1, 1), "ct_crate": (0.05, 3), "ct_mix": (0.5, 1), "ct_clock": (0.1, 1), "ct_tick": (0.3, 1),
}

# 배경음악 id -> 크기(0~1, 파일에 곱함, gain_of(설정 %)를 또 곱함). 반복해서 냄.
# 곡 파일(400ms RMS 약 -17 dBFS)이 효과음(약 -9)보다 작게 합성돼 있어 1 이면 기본 50%에서 효과음보다 10 dB 쯤 아래
MUSIC = {"bgm_map": 1.0, "bgm_word_rain": 0.86, "bgm_whack": 0.86, "bgm_night_farm": 0.86, "bgm_day_field": 0.86,
         "bgm_garden": 0.86, "bgm_crate": 0.86}

ALL = tuple(SFX) + tuple(MUSIC)

# 일어난 일 이름 -> 효과음 (규칙이 일 목록을 돌려주는 게임만. 단어 소나기·두더지는 화면이 그 자리에서 부름)
_EVENTS = {
    "night_farm": {"shot": "nf_shot", "dmg": "nf_hit", "kill": "nf_kill", "explode": "nf_boom", "hurt": "nf_hurt",
                   "pickup": "nf_pickup", "clear": "nf_wave", "dawn": "nf_dawn", "over": "over"},
    "day_field": {"hit": "df_hit", "kill": "df_kill", "boss_kill": "df_boss_down", "level": "df_level", "chest": "df_chest",
                  "hurt": "df_hurt", "boss_in": "df_boss", "stage": "df_stage", "surge": "df_surge", "dusk": "df_dusk",
                  "over": "over"},
    "garden": {"drop": "gd_drop", "danger": "gd_danger", "mole": "gd_mole", "wind": "gd_wind", "over": "over", "limit": "over"},
    "crate": {"crate": "ct_crate", "mix": "ct_mix", "clock": "ct_clock", "tick": "ct_tick", "over": "over"},
}


def merge_sounds(kind, chain):
    """또르르 텃밭의 합치기: 새 작물 종류(None 이면 호박 둘이 사라짐)와 이어서 합쳐진 수 -> 효과음 id 들"""
    size = "gd_merge3" if kind is None or kind >= 8 else "gd_merge2" if kind >= 5 else "gd_merge1"
    return [size, "gd_chain"] if chain >= 2 else [size]


def event_sound(game, ev):
    """그 게임의 일어난 일 하나(튜플) -> 낼 효과음 id 또는 None"""
    name = ev[0]
    if game == "day_field" and name == "pickup":
        return "df_gem" if len(ev) > 1 and ev[1] == "gem" else "df_item"
    if game == "night_farm" and name == "wave":
        return "nf_boss" if len(ev) > 2 and ev[2] == "boss" else None
    return _EVENTS.get(game, {}).get(name)


def event_sounds(game, events):
    """일 목록 -> 낼 효과음 id 들 (같은 소리는 한 번, 처음 나온 차례)"""
    out = []
    for ev in events:
        sids = merge_sounds(ev[1], ev[5]) if game == "garden" and ev[0] == "merge" else [event_sound(game, ev)]
        out += [sid for sid in sids if sid is not None and sid not in out]
    return out


def music_for(page, game):
    """오락실 창의 화면('list' 목록·맵 / 'game' 게임 / 'result' 결과) -> 배경음악 id 또는 None"""
    if page == "list":
        return "bgm_map"
    if page == "game" and f"bgm_{game}" in MUSIC:
        return f"bgm_{game}"
    return None


def new_best(res, before):
    """판 결과(서버 답)가 이번 주 내 최고를 새로 썼는지: 'best' 효과음. before 는 판 전에 알던 최고 (모르면 None)"""
    score, best = res.get("score"), res.get("best")
    if not isinstance(score, int) or score <= 0 or best != score:
        return False
    return before is None or score > before


class Gate:
    """같은 소리를 쿨다운 안에 또 내지 않게 거름. clock 은 초를 돌려주는 함수 (시험은 가짜 시계)"""

    def __init__(self, clock):
        self.clock = clock
        self.last = {}

    def allow(self, sid):
        now = self.clock()
        cool = SFX.get(sid, (0.0, 1))[0]
        last = self.last.get(sid)
        if last is not None and now - last < cool:
            return False
        self.last[sid] = now
        return True
