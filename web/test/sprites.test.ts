// 동물 자르기·크기 맞춤·걷기(ui/sprites.ts)가 파이썬 view/sprites.py 와 같은 결과를 내는지.
// 정답은 파이썬 scripts/web_view_golden.py 가 만든 test/golden_view/sprites.json, walk_*.json (손으로 고치지 않음).
import { readFileSync, readdirSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import * as S from '../src/ui/sprites'

const DIR = new URL('./golden_view/', import.meta.url)
const read = (name: string) => JSON.parse(readFileSync(new URL(name, DIR), 'utf-8'))

/** 정해 둔 숫자를 차례로 내놓는 난수 (정답 파일의 ScriptRng 와 같음) */
class ScriptRng implements S.SpriteRng {
  used = 0
  constructor(private readonly numbers: number[]) {}
  random(): number {
    if (this.used >= this.numbers.length) throw new Error('rng 목록이 모자라요')
    return this.numbers[this.used++]
  }
}

type SpriteJson = Record<string, unknown>
function json(sp: S.Sprite<string>): SpriteJson {
  return {
    x: sp.x,
    dir: sp.dir,
    speed: sp.speed,
    mult: sp.mult,
    state: sp.state,
    fi: sp.fi,
    ft: sp.ft,
    turn: sp.turn,
    img: sp.img,
    shown: sp.shown,
  }
}

describe('숫자와 자르기·크기 맞춤 (sprites.json)', () => {
  const g = read('sprites.json')

  it('숫자가 파이썬과 같음', () => {
    const c = g.consts
    expect([...S.SHEET_ROWS]).toEqual(c.SHEET_ROWS)
    expect(S.SHEET_FPS).toEqual(c.SHEET_FPS)
    expect(S.DEFAULT_PERIOD).toEqual(c.DEFAULT_PERIOD)
    for (const k of [
      'ANIMAL_BASE',
      'ANIMAL_ZOOM',
      'ANIMAL_DISPLAY',
      'ANIMAL_FACE_RIGHT',
      'ANIMAL_SPEED_MIN',
      'ANIMAL_SPEED_MAX',
      'ANIMAL_SPEED_PER_CPS',
      'ANIMAL_ACCEL',
      'ANIMAL_DECEL',
      'ANIMAL_REST_SEC',
    ]) {
      expect((S as Record<string, unknown>)[k], k).toBe(c[k])
    }
  })

  it('cutPlan: 칸 나누기 (빈 칸에서 끝, 적어 둔 칸 수, 너무 작으면 null)', () => {
    for (const cs of g.cut_plan) {
      const holes = new Set((cs.empty as number[][]).map(([x, y]) => `${x},${y}`))
      const out = S.cutPlan(cs.sw, cs.sh, cs.want, (x0, y0, fs) => holes.has(`${x0 / fs},${y0 / fs}`))
      expect(out, JSON.stringify(cs)).toEqual(cs.out)
    }
  })

  it('fitPlan: 정수 배로 키우기 / 높이에 맞춰 줄이기 (반올림은 짝수 쪽)', () => {
    for (const cs of g.fit_plan) expect(S.fitPlan(cs.w, cs.h, cs.target), JSON.stringify(cs)).toEqual(cs.out)
  })
})

describe('걷기 (walk_*.json)', () => {
  const files = readdirSync(DIR).filter((n) => /^walk_\d+\.json$/.test(n))

  it('정답 파일이 있음', () => {
    expect(files.length).toBeGreaterThan(0)
  })

  for (const name of files) {
    it(`${name}: 단계마다 위치·동작·그림이 파이썬과 같음`, () => {
      const g = read(name)
      const rng = new ScriptRng(g.rng)
      const frames: Record<string, string[]> = g.frames
      const framesOf = (aid: string, state: S.Motion, flip: boolean) => frames[`${aid}|${state}|${flip ? 1 : 0}`] ?? []
      const periodOf = (aid: string, state: S.Motion) => g.period[aid]?.[state] ?? null
      const sprites = new Map<string, S.Sprite<string>>()
      for (const id of g.ids as string[]) sprites.set(id, S.newSprite<string>(rng))
      expect(Object.fromEntries([...sprites].map(([k, v]) => [k, json(v)]))).toEqual(g.start)
      g.steps.forEach((s: { W: number; dt: number; idle: number; cps: number }, i: number) => {
        const changed = S.stepSprites(sprites, s.W, s.dt, s.idle, s.cps, framesOf, periodOf, rng)
        const want = g.after[i]
        expect(changed, `${name} 단계 ${i}`).toBe(want.changed)
        expect(Object.fromEntries([...sprites].map(([k, v]) => [k, json(v)])), `${name} 단계 ${i}`).toEqual(want.sprites)
      })
      expect(rng.used).toBe(g.rng.length) // 난수를 파이썬과 같은 수만큼 씀
    })
  }
})
