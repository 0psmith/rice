"""쌀먹 - 매크로 의심 경고(시안 C-2)의 글자와 움직임 계산 (Qt 없음). 그리는 것은 ui/main/macro.py 와 각 화면이 합니다.
시각 t 는 경고가 시작된 뒤 지난 초입니다. 함수마다 그 순간의 모양(위치, 크기, 밝기)만 돌려주므로 화면 없이 확인할 수 있습니다.
화면에 나오는 글에는 기준 숫자(1초에 몇 번, 몇 초 중 몇 초)를 절대 넣지 않습니다 (기준이 드러나지 않게)."""

BAND_TEXT = "🚨 매크로가 의심돼요! 작물들이 놀랐어요 · 매크로를 끄면 다시 자라요"
MINI_BAND_TEXT = "🚨 매크로 의심!"
CARD_TEXT = "매크로 의심 · 멈춤"     # 앞의 ⏸ 표시는 글꼴에 없을 수 있어 그림으로 그림 (ui/main/macro.py)
SURPRISE = "?!"
LOCK = "🔒"

# ---------- 띠 (기본 화면): 두꺼운 띠로 내려와 두 번 번쩍인 뒤 얇은 띠로 줄어들어 위에 붙어 있음 ----------
BAND_THICK, BAND_THIN = 60, 26          # 띠 높이 (픽셀)
BAND_FONT_THICK, BAND_FONT_THIN = 21, 13    # 띠 글자 크기 (픽셀)
MINI_BAND_H, MINI_BAND_FONT = 22, 11    # 미니 화면의 띠 (처음부터 얇은 띠)
SLIDE_IN = 0.26                         # 위에서 내려오는 시간
FLASH_KEYS = ((0.0, 0.0), (0.26, 1.0), (0.455, 0.0), (0.715, 1.0), (0.975, 0.0))   # (시각, 번쩍임 0~1): 두 번 번쩍
SHRINK_START, SHRINK_END = 0.975, 1.365     # 두꺼운 띠 -> 얇은 띠로 줄어드는 때
MINI_IN = 0.975                         # 미니 띠: 내려와서 두 번 번쩍이면 끝
SLIDE_OUT = 0.39                        # 의심이 풀려 위로 올라가 사라지는 시간
GLOW = 22                               # 번쩍일 때 띠 아래로 번지는 빛의 길이 (픽셀)

# ---------- 작물 카드 ----------
TINT_IN = (0.26, 0.39)                  # 빨간 덧칠·테두리가 나타나는 때
SHAKE_KEYS = ((0.26, 0), (0.325, -3), (0.455, 3), (0.585, -2), (0.715, 2), (0.845, 0))  # (시각, 좌우 흔들림 픽셀)
POP_IN = (0.325, 0.52)                  # '?!' 가 아래(6픽셀)에서 올라오며 나타나는 때
POP_RISE = 6
SWEAT_START = 0.455                     # 땀방울이 처음 맺히는 때
SWEAT_CYCLE = 1.6                       # 땀방울 한 번(맺힘 0.2초 + 떨어짐 1.3초 + 쉼 0.1초)
SWEAT_APPEAR, SWEAT_FALL = 0.2, 1.3
SWEAT_DROP = 14                         # 땀방울이 떨어지는 거리 (픽셀)


def _lerp(a, b, r):
    return a + (b - a) * r


def _ramp(t, start, end):
    """start 전 0, end 뒤 1, 그 사이는 고르게"""
    if t <= start:
        return 0.0
    if t >= end:
        return 1.0
    return (t - start) / (end - start)


def _ease_out(r):
    return 1 - (1 - r) ** 2


def _keys(t, keys):
    """(시각, 값) 목록 사이를 고르게 이음 (앞뒤 밖은 끝 값)"""
    if t <= keys[0][0]:
        return keys[0][1]
    for (t0, v0), (t1, v1) in zip(keys, keys[1:]):
        if t <= t1:
            return _lerp(v0, v1, (t - t0) / (t1 - t0))
    return keys[-1][1]


def band_frame(t, mini=False):
    """띠가 나타날 때 t초의 모양 {"y": 띠 위쪽(0이면 화면 맨 위), "h": 높이, "font": 글자 픽셀, "flash": 0~1, "done": 다 나타남}.
    mini: 미니 화면 (얇은 띠로 내려와 번쩍이기만 함)"""
    h = MINI_BAND_H if mini else int(round(_lerp(BAND_THICK, BAND_THIN, _ramp(t, SHRINK_START, SHRINK_END))))
    font = MINI_BAND_FONT if mini else int(round(_lerp(BAND_FONT_THICK, BAND_FONT_THIN,
                                                       _ramp(t, SHRINK_START, SHRINK_END))))
    start_h = MINI_BAND_H if mini else BAND_THICK
    y = int(round(-(start_h + 4) * (1 - _ease_out(_ramp(t, 0.0, SLIDE_IN)))))
    flash = max(0.0, min(1.0, _keys(t, FLASH_KEYS)))
    return {"y": y, "h": h, "font": font, "flash": flash, "done": t >= (MINI_IN if mini else SHRINK_END)}


def band_in_secs(mini=False):
    """띠가 다 나타나기까지 걸리는 초"""
    return MINI_IN if mini else SHRINK_END


def band_out_y(t, h):
    """의심이 풀려 올라갈 때 t초의 띠 위쪽 위치 (h: 띠 높이). SLIDE_OUT 초 뒤에는 화면 밖"""
    return int(round(-(h + 4) * _ramp(t, 0.0, SLIDE_OUT) ** 2))


def card_frame(t):
    """경고가 시작되고 t초 뒤 작물 카드 위에 겹쳐 그릴 모양.
    {"tint": 0~1 (빨간 덧칠·테두리 세기), "shake": 좌우 흔들림 픽셀, "pop": '?!' 보이는 정도 0~1, "pop_dy": '?!' 아래로 밀린 픽셀,
     "sweat": 땀방울 보이는 정도 0~1, "sweat_dy": 땀방울이 떨어진 픽셀, "settled": 흔들림·튀어나옴이 끝남(땀방울만 움직임)}"""
    pop = _ramp(t, *POP_IN)
    sweat, sweat_dy = 0.0, 0
    if t >= SWEAT_START:
        c = (t - SWEAT_START) % SWEAT_CYCLE
        if c < SWEAT_APPEAR:
            sweat = round(4 * c / SWEAT_APPEAR) / 4     # 네 단계로 (다시 그리는 횟수를 줄임)
        elif c < SWEAT_APPEAR + SWEAT_FALL:
            sweat = 1.0
            sweat_dy = 2 * int(SWEAT_DROP / 2 * (c - SWEAT_APPEAR) / SWEAT_FALL)   # 2픽셀씩
    return {"tint": _ramp(t, *TINT_IN), "shake": int(round(_keys(t, SHAKE_KEYS))), "pop": pop,
            "pop_dy": int(round(POP_RISE * (1 - pop))), "sweat": sweat, "sweat_dy": sweat_dy,
            "settled": t >= max(SHAKE_KEYS[-1][0], POP_IN[1], TINT_IN[1])}


def card_still():
    """움직임 없이 바로 보여 줄 모양 (경고 중에 새로 만든 카드, 창이 숨겨져 있다가 보일 때 등)"""
    return {"tint": 1.0, "shake": 0, "pop": 1.0, "pop_dy": 0, "sweat": 0.0, "sweat_dy": 0, "settled": True}
