// 숫자 표시(fmt)와 읽기 쉬운 가격 반올림(roundPrice) 테스트.
// 기대값은 파이썬 core/fmt.py 를 그대로 돌려서 얻은 값입니다 (tests/test_farm.py 의 FmtTest 포함).
import { describe, expect, it } from 'vitest'
import { fmt, roundHalfEven, roundPrice } from '../src/core/fmt'

describe('fmt', () => {
  it('파이썬 tests/test_farm.py 의 표본과 같다', () => {
    const cases: [number, string][] = [
      [0, '0'],
      [999, '999'],
      [9999, '9,999'],
      [10000, '10K'],
      [12345, '12.35K'],
      [99999, '100K'],
      [999_999, '1M'],
      [1_234_567, '1.23M'],
      [999_999_999, '1B'],
      [1e12, '1T'],
      [1e15, '1,000T'],
    ]
    for (const [n, text] of cases) expect(fmt(n), String(n)).toBe(text)
  })

  it('소수 둘째 자리에서 반올림하고 끝의 0은 뗀다', () => {
    expect(fmt(10049)).toBe('10.05K')
    expect(fmt(10050)).toBe('10.05K')
    expect(fmt(99994)).toBe('99.99K')
    expect(fmt(99995)).toBe('100K')
    expect(fmt(999499)).toBe('999.5K')
    expect(fmt(999500)).toBe('999.5K')
  })

  it('소수는 버리고(int) 셈한다', () => {
    expect(fmt(12345.9)).toBe('12.35K')
    expect(fmt(9999.99)).toBe('9,999')
  })

  it('음수는 단위 없이 쉼표만 붙는다 (파이썬과 같음)', () => {
    expect(fmt(-5)).toBe('-5')
    expect(fmt(-12345)).toBe('-12,345')
    expect(fmt(-0)).toBe('0')
  })

  it('9e13 을 넘는 아주 큰 수도 정확하다 (BigInt)', () => {
    expect(fmt(5e13)).toBe('50T')
    expect(fmt(9e13)).toBe('90T')
    expect(fmt(9.1e13)).toBe('91T')
    expect(fmt(1e18)).toBe('1,000,000T')
    expect(fmt(1e20)).toBe('100,000,000T')
    expect(fmt(1e21)).toBe('1,000,000,000T')
    expect(fmt(2 ** 53)).toBe('9,007.2T')
  })

  it('숫자가 아니면 오류를 낸다 (파이썬 int(nan) 처럼)', () => {
    expect(() => fmt(Number.NaN)).toThrow()
    expect(() => fmt(Number.POSITIVE_INFINITY)).toThrow()
  })
})

describe('roundHalfEven', () => {
  it('파이썬 round() 처럼 정확히 .5 는 짝수 쪽으로', () => {
    expect(roundHalfEven(2.5)).toBe(2)
    expect(roundHalfEven(3.5)).toBe(4)
    expect(roundHalfEven(0.5)).toBe(0)
    expect(roundHalfEven(1.5)).toBe(2)
    expect(roundHalfEven(12.5)).toBe(12)
    expect(roundHalfEven(2.4)).toBe(2)
    expect(roundHalfEven(2.6)).toBe(3)
    expect(roundHalfEven(1e20)).toBe(1e20)
  })
})

describe('roundPrice', () => {
  it('0.5 는 짝수 쪽으로 (파이썬 round 처럼)', () => {
    expect(roundPrice(1250)).toBe(1200) // 12.5 -> 12
    expect(roundPrice(1350)).toBe(1400) // 13.5 -> 14
    expect(roundPrice(25.5)).toBe(26)
    expect(roundPrice(149)).toBe(150)
    expect(roundPrice(12350)).toBe(12000)
    expect(roundPrice(12450)).toBe(12000)
  })

  it('10보다 작으면 10', () => {
    for (const x of [0, 5, 9.99]) expect(roundPrice(x)).toBe(10)
    expect(roundPrice(10)).toBe(10)
    expect(roundPrice(11)).toBe(11)
  })

  it('위 두 자리만 남긴다', () => {
    expect(roundPrice(99)).toBe(99)
    expect(roundPrice(100)).toBe(100)
    expect(roundPrice(150)).toBe(150)
    expect(roundPrice(151)).toBe(150)
    expect(roundPrice(1234)).toBe(1200)
    expect(roundPrice(12345)).toBe(12000)
    expect(roundPrice(99999)).toBe(100000)
    expect(roundPrice(995)).toBe(1000)
    expect(roundPrice(1005)).toBe(1000)
    expect(roundPrice(123456789)).toBe(120000000)
    expect(roundPrice(1e15)).toBe(1e15)
  })

  it('숫자가 아니면 오류를 낸다', () => {
    expect(() => roundPrice(Number.NaN)).toThrow()
    expect(() => roundPrice(Number.POSITIVE_INFINITY)).toThrow()
  })
})
