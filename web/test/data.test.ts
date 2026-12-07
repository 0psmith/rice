import { describe, expect, it } from 'vitest'
import data from '../src/data/game-data.json'

describe('game-data.json', () => {
  it('레벨표가 있다', () => {
    expect(data.levels.length).toBeGreaterThan(0)
  })

  it('흔들기 숫자가 파이썬 원본과 같다', () => {
    expect(data.shake.SHAKE_PERIOD_MAX).toBe(10)
    expect(data.shake.SHAKE_NEED).toBe(3)
    expect([data.shake.SHAKE_FIRST_MIN, data.shake.SHAKE_FIRST_MAX]).toEqual([60, 120])
    expect([data.shake.SHAKE_GAP_MIN, data.shake.SHAKE_GAP_MAX]).toEqual([180, 300])
    expect([data.shake.SHAKE_GEMS_MIN, data.shake.SHAKE_GEMS_MAX]).toEqual([1, 2])
    expect(data.shake.SHAKE_AWAY_RATE).toBe(0.5)
  })

  it('버전은 세 자리 숫자다', () => {
    expect(data.version).toMatch(/^\d+\.\d+\.\d+$/)
  })
})
