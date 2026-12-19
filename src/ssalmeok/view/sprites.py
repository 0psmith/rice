"""쌀먹 - 동물 그림 자르기·크기 맞춤 계획과 움직임 규칙 (화면 없이 계산만).
Tk 버전의 cut_sheet / animal_step 규칙입니다. 그림을 읽고 그리는 일은 ui/main/animals.py 가 하고,
기본 화면 아래 동물 줄과 작업표시줄 동물(ui/main/walkers.py)이 같은 규칙(step_sprites)을 씁니다.
걷는 그림의 크기는 펫마다의 출력 크기(core.animals 의 "size", 64/96/128)를 따릅니다 (walk_plan, 이슈 #287).
64(기본)는 예전과 똑같이 fit_plan 이고, 다른 곳(도감·뽑기 결과 등)의 그림은 늘 fit_plan(64) 그대로입니다."""
import random

from ssalmeok.core.animals import SHEET_ROWS

# ---------- 동물 움직임과 표시 ----------
SHEET_FPS = {"walk": 6, "idle": 6, "rest": 4}      # 시트 프레임 속도 기본값 (animals.json의 "fps"로 동물마다 바꿀 수 있음)
ANIMAL_BASE = 32                # 동물 그림 원본 크기 (px)
ANIMAL_ZOOM = 2                 # 화면에 걸어 다니는 동물 그림 배율 (32px x 배율)
ANIMAL_DISPLAY = ANIMAL_BASE * ANIMAL_ZOOM     # 화면에 보이는 동물 높이 (원본이 이보다 크면 줄여서, 작으면 정수 배로 키워서 이 안에 맞춤)
ANIMAL_FACE_RIGHT = True        # 동물 그림 원본이 오른쪽을 보고 있으면 True, 왼쪽이면 False
ANIMAL_SPEED_MIN = 20           # 걷는 속도 (px/초): 천천히 칠 때
ANIMAL_SPEED_MAX = 150          # 걷는 속도: 아주 빠르게 칠 때
ANIMAL_SPEED_PER_CPS = 12       # 초당 타자 1회당 늘어나는 속도
ANIMAL_ACCEL = 400              # 빨라질 때 가속 (px/초²)
ANIMAL_DECEL = 70               # 타자를 멈췄을 때 서서히 줄어드는 감속 (px/초²)
ANIMAL_REST_SEC = 30            # 키보드를 이만큼 안 치면 쉬는(앉는) 동작
DEFAULT_PERIOD = {"walk": 0.13, "idle": 0.32, "rest": 0.44}      # GIF 동물의 프레임 간격(초)


# ---------- 시트 자르기 / 크기 맞춤 계획 ----------
def cut_plan(sw, sh, want, is_empty):
    """시트(가로 sw, 세로 sh)를 상태별 프레임 칸 좌표로 나눕니다. 프레임 한 변 = 시트 높이 / 3.
    want: animals.json의 {"walk": 4, ...} (프레임 수, 안 적었으면 첫 빈 칸에서 끝) / is_empty(x0, y0, fs): 칸이 비었는지.
    돌려주는 값: (프레임 한 변, {"walk": [(x0, y0), ...], "idle": [...], "rest": [...]}) 또는 None"""
    fs = sh // len(SHEET_ROWS)
    if fs < 1 or sw < fs:
        return None
    cols = sw // fs
    plan = {}
    for r, state in enumerate(SHEET_ROWS):
        n = int(want.get(state, 0)) or cols
        n = min(n, cols)
        row = []
        for c in range(n):
            x0, y0 = c * fs, r * fs
            if not want.get(state) and is_empty(x0, y0, fs):
                break
            row.append((x0, y0))
        plan[state] = row
    if not plan.get("idle") and not plan.get("walk"):
        return None
    return fs, plan


def fit_plan(w, h, target=ANIMAL_DISPLAY):
    """원본 프레임(w x h)을 화면에 보일 크기(높이 target 안)로 맞추는 방법.
    target 이하: 넘지 않는 정수 배로 키움 ('zoom', 배율) — 32px면 2배, 16px면 4배, 48·64px면 1배. 도트가 흐려지지 않음.
    target보다 큼(96·128px 등): 높이 target에 맞게 줄임 ('shrink', 새 너비, target)."""
    if h <= 0 or w <= 0:
        return ("zoom", 1)
    if h <= target:
        return ("zoom", max(1, target // h))
    return ("shrink", max(1, round(w * target / h)), target)


def walk_plan(w, h, size=ANIMAL_DISPLAY):
    """걷는 그림(동물 줄·작업표시줄)을 펫의 출력 크기 size 로 맞추는 방법.
    64(기본): fit_plan 그대로 (예전과 같음: 64 이하 원본은 넘지 않는 정수 배, 큰 원본은 64로 줄임).
    96·128: 높이가 꼭 size 가 되게. size 가 원본 높이의 정수 배면 'zoom'(32px -> 96은 3배, 64px -> 128은 2배),
    아니면 가까운 픽셀로 키움 ('pixel', 새 너비, size: 64px -> 96 등, 도트가 흐려지지 않게),
    원본이 size 보다 크면 예전처럼 줄임 ('shrink')."""
    if size == ANIMAL_DISPLAY or h <= 0 or w <= 0:
        return fit_plan(w, h, size)
    if h > size:
        return ("shrink", max(1, round(w * size / h)), size)
    if size % h == 0:
        return ("zoom", size // h)
    return ("pixel", max(1, round(w * size / h)), size)


# ---------- 움직임 규칙 ----------
def new_sprite(rng=random):
    return {
        "x": None,           # 칸 너비가 정해진 뒤 첫 갱신 때 무작위로 정함
        "shown": None,
        "dir": rng.choice((-1, 1)), "speed": 0.0,
        "mult": rng.uniform(0.8, 1.2), "state": "idle", "fi": 0, "ft": 0.0,
        "turn": rng.uniform(8, 20),
        "img": None,
    }


def step_sprites(sprites, W, dt, idle_for, cps, frames_of, period_of, rng=random, size_of=None):
    """동물들의 위치·동작을 dt초만큼 진행합니다. 보이는 그림이나 위치가 바뀌었으면 True.
    W: 칸 너비 / idle_for: 마지막 키 입력 뒤 지난 초 / cps: 초당 타자 수
    frames_of(id, 상태, 좌우반전) -> 그림 목록 / period_of(id, 상태) -> 프레임 간격(초) 또는 None(GIF)
    size_of(id) -> 그 펫의 출력 크기(px, 칸 끝에서 돌아서는 자리). 생략하면 모두 64"""
    if W < 100:                      # 아직 화면에 배치되기 전
        return False
    sizes = {aid: (size_of(aid) if size_of else ANIMAL_BASE * ANIMAL_ZOOM) for aid in sprites}
    changed = False
    for aid, sp in sprites.items():  # 시작 위치: 칸 전체에서 무작위 (서로 너무 붙지 않게)
        size = sizes[aid]
        if sp["x"] is None:
            placed = [o["x"] for o in sprites.values() if o["x"] is not None]
            x = rng.uniform(0, max(1, W - size))
            for _ in range(20):
                if all(abs(x - p) >= size * 0.9 for p in placed):
                    break
                x = rng.uniform(0, max(1, W - size))
            sp["x"] = x
    base = 0.0
    if cps > 0:
        base = min(ANIMAL_SPEED_MAX, ANIMAL_SPEED_MIN + cps * ANIMAL_SPEED_PER_CPS)
    for aid, sp in sprites.items():
        size = sizes[aid]
        target = base * sp["mult"]
        if target > sp["speed"]:
            sp["speed"] = min(target, sp["speed"] + ANIMAL_ACCEL * dt)
        else:
            sp["speed"] = max(target, sp["speed"] - ANIMAL_DECEL * dt)   # 서서히 줄어듦
        if sp["speed"] > 3:
            state = "walk"
        else:
            sp["speed"] = 0.0
            state = "rest" if idle_for >= ANIMAL_REST_SEC else "idle"
        if state != sp["state"]:
            sp["state"] = state
            sp["fi"] = 0
            sp["ft"] = 0.0
        if state == "walk":
            sp["x"] += sp["dir"] * sp["speed"] * dt
            sp["turn"] -= dt
            if sp["x"] <= 0:
                sp["x"], sp["dir"] = 0, 1
            elif sp["x"] >= W - size:
                sp["x"], sp["dir"] = max(0, W - size), -1
            elif sp["turn"] <= 0:
                sp["dir"] = -sp["dir"]
            if sp["turn"] <= 0:
                sp["turn"] = rng.uniform(8, 20)
        face_flip = (sp["dir"] > 0) != ANIMAL_FACE_RIGHT
        frames = frames_of(aid, state, face_flip) or frames_of(aid, "idle", face_flip)
        if not frames:
            continue
        period = period_of(aid, state) or DEFAULT_PERIOD[state]
        if state == "walk":
            period *= max(0.5, min(2.5, 60.0 / max(sp["speed"], 1.0)))   # 빠를수록 발도 빨리
        sp["ft"] += dt
        while sp["ft"] >= period:
            sp["ft"] -= period
            sp["fi"] += 1
        img = frames[sp["fi"] % len(frames)]
        shown = (id(img), int(sp["x"]))
        if shown != sp["shown"]:             # 그림이나 위치가 바뀐 때만 다시 그림
            sp["img"] = img
            sp["shown"] = shown
            changed = True
    return changed
