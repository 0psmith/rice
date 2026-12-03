"""쌀먹 - 화면 효과(비, 눈 등) 고르기 규칙 (화면 없이 계산만). 그리기는 ui/theme/fx.py 의 EffectOverlay 가 합니다.
한 묶음(예: 날씨) 안에서는 효과가 하나만 켜집니다. 어떤 효과를 보일지(pick_map, active_effects), 켜고 끈 뒤의 선택(store_pick),
지금 몇 번째 프레임인지(frame_index), 갱신 간격(timer_ms)을 계산합니다."""


def pick_map(effects, owned, picks, on_map=None):
    """묶음(group)마다 켜진 효과 하나: {group: 효과 id 또는 None}. 한 묶음 안에서는 하나만 켜집니다.
    picks: 저장된 선택 {group: id 또는 None} (산 효과만 인정). 저장된 선택이 없는 묶음은 예전 방식(on_map: 효과별 켜짐)에서
    목록 순서로 가장 앞선 '켜진 산 효과'를 고르고, 없으면 None."""
    picks = picks if isinstance(picks, dict) else {}
    on_map = on_map if isinstance(on_map, dict) else {}
    out = {}
    for e in effects:
        g = e["group"]
        if g in out:
            continue
        if g in picks:
            v = picks[g]
            ok = v is not None and any(x["id"] == v and x["group"] == g and v in owned for x in effects)
            out[g] = v if ok else None
        else:
            out[g] = next((x["id"] for x in effects
                           if x["group"] == g and x["id"] in owned and bool(on_map.get(x["id"], True))), None)
    return out


def active_effects(effects, owned, picks, on_map=None, preview=None):
    """지금 화면에 보일 효과 id 목록(목록 순서). 묶음마다 켜 둔 것 하나 + 미리보기 중인 효과
    (미리보기는 같은 묶음에서 지금 켜진 효과를 잠깐 대신합니다. 산 것이 아니어도 됨)."""
    chosen = pick_map(effects, owned, picks, on_map)
    if preview:
        for e in effects:
            if e["id"] == preview:
                chosen[e["group"]] = preview
    shown = {v for v in chosen.values() if v}
    return [e["id"] for e in effects if e["id"] in shown]


def store_pick(effects, owned, picks, on_map, eid, on):
    """eid를 켜거나 끈 뒤의 새 선택 {group: id 또는 None}. 켜면 같은 묶음의 다른 효과는 꺼집니다 (둘 중 하나만).
    모르는 효과면 지금 선택을 그대로 돌려줍니다."""
    chosen = pick_map(effects, owned, picks, on_map)
    e = next((x for x in effects if x["id"] == eid), None)
    if e is None:
        return chosen
    group = e["group"]
    if on:
        chosen[group] = eid
    elif chosen.get(group) == eid:
        chosen[group] = None
    return chosen


def effect_is_on(effects, owned, picks, on_map, eid):
    """eid가 지금 켜져 있는지 (묶음에서 골라 둔 효과인지)"""
    e = next((x for x in effects if x["id"] == eid), None)
    return e is not None and pick_map(effects, owned, picks, on_map).get(e["group"]) == eid


def frame_index(elapsed, fps, n):
    """시작한 지 elapsed초 뒤의 프레임 번호 (n장을 초당 fps장으로 반복)"""
    if n <= 1 or fps <= 0:
        return 0
    return int(max(0.0, elapsed) * fps) % n


def timer_ms(fps_list, low=33, high=500):
    """갱신 간격(밀리초): 가장 빠른 효과에 맞춤 (효과가 없으면 high)"""
    top = max((f for f in fps_list if f > 0), default=0)
    if top <= 0:
        return high
    return max(low, min(high, round(1000 / top)))
