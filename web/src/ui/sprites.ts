// 동물 그림 자르기·크기 맞춤 계획과 움직임 규칙 (화면 없이 계산만). 파이썬 view/sprites.py 의 cut_plan / fit_plan / new_sprite /
// step_sprites 를 그대로 옮긴 것이라 같은 입력(같은 난수)은 같은 결과가 나와야 합니다 (파이썬 scripts/web_view_golden.py 가 만든
// 정답 파일 test/golden_view/sprites.json, walk_*.json 으로 점검: test/sprites.test.ts).
// 그림을 읽고 그리는 일은 ui/walkers.ts 가 합니다.
//
// 파이썬과 다른 점:
//  - 그림이 바뀌었는지는 파이썬 id(img) 대신 같은 객체인지(===)로 봅니다 (frames_of 가 늘 같은 객체 목록을 돌려줌).
//  - 난수는 SpriteRng 하나만 받습니다: uniform(a, b) = a + (b - a) * random() (CPython 과 같은 식),
//    choice(seq) = seq[floor(random() * 길이)] (CPython 의 choice 는 random() 을 쓰지 않아 정답 파일도 이 정의로 맞춤).

// ---------- 숫자 (파이썬 view/sprites.py 와 같음. 정답 파일의 consts 와 비교해 점검) ----------
/** 시트의 줄 순서 (파이썬 core/animals.py SHEET_ROWS) */
export const SHEET_ROWS = ['walk', 'idle', 'rest'] as const
export type Motion = (typeof SHEET_ROWS)[number]
/** 시트 프레임 속도 기본값 (animals.json 의 fps 로 동물마다 바꿀 수 있음) */
export const SHEET_FPS: Record<Motion, number> = { walk: 6, idle: 6, rest: 4 }
/** 동물 그림 원본 크기 (px) */
export const ANIMAL_BASE = 32
/** 화면에 걸어 다니는 동물 그림 배율 */
export const ANIMAL_ZOOM = 2
/** 화면에 보이는 동물 높이 */
export const ANIMAL_DISPLAY = ANIMAL_BASE * ANIMAL_ZOOM
/** 동물 그림 원본이 오른쪽을 보고 있음 */
export const ANIMAL_FACE_RIGHT = true
/** 걷는 속도 (px/초): 천천히 칠 때 */
export const ANIMAL_SPEED_MIN = 20
/** 걷는 속도: 아주 빠르게 칠 때 */
export const ANIMAL_SPEED_MAX = 150
/** 초당 입력 1회당 늘어나는 속도 */
export const ANIMAL_SPEED_PER_CPS = 12
/** 빨라질 때 가속 (px/초²) */
export const ANIMAL_ACCEL = 400
/** 멈췄을 때 서서히 줄어드는 감속 (px/초²) */
export const ANIMAL_DECEL = 70
/** 이만큼 안 누르면 쉬는(앉는) 동작 */
export const ANIMAL_REST_SEC = 30
/** GIF 동물의 프레임 간격(초) */
export const DEFAULT_PERIOD: Record<Motion, number> = { walk: 0.13, idle: 0.32, rest: 0.44 }

// ---------- 시트 자르기 / 크기 맞춤 계획 ----------
export type CutPlan = [number, Record<Motion, [number, number][]>]

/** 파이썬 int(v) (글자 숫자도). 못 바꾸면 0 */
function toInt(v: unknown): number {
  const n = typeof v === 'string' ? Number(v.trim()) : typeof v === 'number' ? v : NaN
  return Number.isFinite(n) ? Math.trunc(n) : 0
}

/** 시트(가로 sw, 세로 sh)를 상태별 프레임 칸 좌표로 나눕니다. 프레임 한 변 = 시트 높이 / 3.
 * want: animals.json 의 {walk: 4, ...} (프레임 수, 안 적었으면 첫 빈 칸에서 끝) / isEmpty(x0, y0, fs): 칸이 비었는지.
 * [프레임 한 변, {walk: [[x0, y0], ...], idle: [...], rest: [...]}] 또는 null */
export function cutPlan(
  sw: number,
  sh: number,
  want: Readonly<Record<string, unknown>>,
  isEmpty: (x0: number, y0: number, fs: number) => boolean,
): CutPlan | null {
  const fs = Math.floor(sh / SHEET_ROWS.length)
  if (fs < 1 || sw < fs) return null
  const cols = Math.floor(sw / fs)
  const plan = {} as Record<Motion, [number, number][]>
  SHEET_ROWS.forEach((state, r) => {
    const asked = Object.hasOwn(want, state) ? want[state] : 0
    const n = Math.min(toInt(asked) || cols, cols)
    const row: [number, number][] = []
    for (let c = 0; c < n; c++) {
      const x0 = c * fs
      const y0 = r * fs
      if (!asked && isEmpty(x0, y0, fs)) break
      row.push([x0, y0])
    }
    plan[state] = row
  })
  if (!plan.idle.length && !plan.walk.length) return null
  return [fs, plan]
}

export type FitPlan = ['zoom', number] | ['shrink', number, number]

/** 파이썬 round(): 정확히 .5 면 짝수 쪽으로 */
function roundHalfEven(x: number): number {
  const f = Math.floor(x)
  const d = x - f
  if (d < 0.5) return f
  if (d > 0.5) return f + 1
  return f % 2 === 0 ? f : f + 1
}

/** 원본 프레임(w x h)을 화면에 보일 크기(높이 target 안)로 맞추는 방법.
 * target 이하: 넘지 않는 정수 배로 키움 ['zoom', 배율]. target 보다 큼: 높이 target 에 맞게 줄임 ['shrink', 새 너비, target] */
export function fitPlan(w: number, h: number, target: number = ANIMAL_DISPLAY): FitPlan {
  if (h <= 0 || w <= 0) return ['zoom', 1]
  if (h <= target) return ['zoom', Math.max(1, Math.floor(target / h))]
  return ['shrink', Math.max(1, roundHalfEven((w * target) / h)), target]
}

// ---------- 움직임 규칙 ----------
export interface SpriteRng {
  random(): number
}

export function uniform(rng: SpriteRng, a: number, b: number): number {
  return a + (b - a) * rng.random()
}

export function choice<T>(rng: SpriteRng, seq: readonly T[]): T {
  return seq[Math.floor(rng.random() * seq.length)]
}

export const mathRng: SpriteRng = { random: () => Math.random() }

/** 동물 하나의 움직임 상태. I 는 그림(frames_of 가 돌려주는 것) */
export interface Sprite<I = unknown> {
  /** 칸 너비가 정해진 뒤 첫 갱신 때 무작위로 정함 */
  x: number | null
  /** 마지막으로 그린 [그림, 정수 x] (바뀌었을 때만 다시 그림) */
  shown: [I, number] | null
  dir: number
  speed: number
  mult: number
  state: Motion
  fi: number
  ft: number
  turn: number
  img: I | null
}

export function newSprite<I = unknown>(rng: SpriteRng = mathRng): Sprite<I> {
  const dir = choice(rng, [-1, 1])
  const mult = uniform(rng, 0.8, 1.2)
  const turn = uniform(rng, 8, 20)
  return { x: null, shown: null, dir, speed: 0.0, mult, state: 'idle', fi: 0, ft: 0.0, turn, img: null }
}

/** 동물들의 위치·동작을 dt 초만큼 진행합니다. 보이는 그림이나 위치가 바뀌었으면 true.
 * W: 칸 너비 / idleFor: 마지막 입력 뒤 지난 초 / cps: 초당 입력 수
 * framesOf(id, 상태, 좌우반전) -> 그림 목록 / periodOf(id, 상태) -> 프레임 간격(초) 또는 null(GIF).
 * sprites 는 순서가 있는 Map (파이썬 dict 순서와 같게 켠 순서) */
export function stepSprites<I>(
  sprites: Map<string, Sprite<I>>,
  W: number,
  dt: number,
  idleFor: number,
  cps: number,
  framesOf: (id: string, state: Motion, flip: boolean) => readonly I[],
  periodOf: (id: string, state: Motion) => number | null | undefined,
  rng: SpriteRng = mathRng,
): boolean {
  if (W < 100) return false // 아직 화면에 배치되기 전
  const size = ANIMAL_BASE * ANIMAL_ZOOM
  let changed = false
  for (const sp of sprites.values()) {
    // 시작 위치: 칸 전체에서 무작위 (서로 너무 붙지 않게)
    if (sp.x === null) {
      const placed = [...sprites.values()].filter((o) => o.x !== null).map((o) => o.x as number)
      let x = uniform(rng, 0, Math.max(1, W - size))
      for (let i = 0; i < 20; i++) {
        if (placed.every((p) => Math.abs(x - p) >= size * 0.9)) break
        x = uniform(rng, 0, Math.max(1, W - size))
      }
      sp.x = x
    }
  }
  let base = 0.0
  if (cps > 0) base = Math.min(ANIMAL_SPEED_MAX, ANIMAL_SPEED_MIN + cps * ANIMAL_SPEED_PER_CPS)
  for (const [aid, sp] of sprites) {
    const target = base * sp.mult
    if (target > sp.speed) sp.speed = Math.min(target, sp.speed + ANIMAL_ACCEL * dt)
    else sp.speed = Math.max(target, sp.speed - ANIMAL_DECEL * dt) // 서서히 줄어듦
    let state: Motion
    if (sp.speed > 3) state = 'walk'
    else {
      sp.speed = 0.0
      state = idleFor >= ANIMAL_REST_SEC ? 'rest' : 'idle'
    }
    if (state !== sp.state) {
      sp.state = state
      sp.fi = 0
      sp.ft = 0.0
    }
    if (state === 'walk') {
      let x = (sp.x as number) + sp.dir * sp.speed * dt
      sp.turn -= dt
      if (x <= 0) {
        x = 0
        sp.dir = 1
      } else if (x >= W - size) {
        x = Math.max(0, W - size)
        sp.dir = -1
      } else if (sp.turn <= 0) {
        sp.dir = -sp.dir
      }
      sp.x = x
      if (sp.turn <= 0) sp.turn = uniform(rng, 8, 20)
    }
    const flip = sp.dir > 0 !== ANIMAL_FACE_RIGHT
    let frames = framesOf(aid, state, flip)
    if (!frames.length) frames = framesOf(aid, 'idle', flip)
    if (!frames.length) continue
    let period = periodOf(aid, state) || DEFAULT_PERIOD[state]
    if (state === 'walk') period *= Math.max(0.5, Math.min(2.5, 60.0 / Math.max(sp.speed, 1.0))) // 빠를수록 발도 빨리
    sp.ft += dt
    while (sp.ft >= period) {
      sp.ft -= period
      sp.fi += 1
    }
    const img = frames[sp.fi % frames.length]
    const ix = Math.trunc(sp.x as number)
    if (sp.shown === null || sp.shown[0] !== img || sp.shown[1] !== ix) {
      // 그림이나 위치가 바뀐 때만 다시 그림
      sp.img = img
      sp.shown = [img, ix]
      changed = true
    }
  }
  return changed
}
