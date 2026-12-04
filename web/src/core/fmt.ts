// 숫자 표시(fmt)와 읽기 쉬운 가격으로 반올림(roundPrice). 파이썬 core/fmt.py 와 같은 글자·같은 값이 나와야 합니다.

const UNITS = ['K', 'M', 'B', 'T']
const UNIT_FROM = 10_000 // 이 숫자부터 단위를 붙임 (그 아래는 전체 숫자)

/** 파이썬 int(x): 0 쪽으로 버림. 숫자가 아니거나(NaN) 끝없이 크면(무한대) 파이썬처럼 오류. -0 은 0 으로 */
function pyInt(x: number): number {
  if (!Number.isFinite(x)) throw new RangeError(`정수로 바꿀 수 없는 값: ${x}`)
  return Math.trunc(x) + 0 // + 0 은 -0 을 0 으로 만듦
}

/** 파이썬 round(): 정확히 .5 면 짝수 쪽으로 (2.5 -> 2, 3.5 -> 4). 음수도 같은 규칙 */
export function roundHalfEven(x: number): number {
  const floor = Math.floor(x)
  const diff = x - floor
  if (diff < 0.5) return floor + 0
  if (diff > 0.5) return floor + 1
  return floor % 2 === 0 ? floor + 0 : floor + 1
}

/** 읽기 쉬운 값으로: 위 두 자리만 남기고 반올림 (최소 10) */
export function roundPrice(x: number): number {
  if (x < 10) return 10
  const n = pyInt(x)
  const digits = BigInt(n).toString().length // 1e21 이상도 글자 수가 맞게 BigInt 로
  const step = digits > 2 ? 10 ** (digits - 2) : 1
  return Math.max(10, roundHalfEven(x / step) * step)
}

/** 세 자리마다 쉼표 (음수 가능). 글자로 받은 정수 */
function group(digits: string): string {
  const neg = digits.startsWith('-')
  const body = neg ? digits.slice(1) : digits
  return (neg ? '-' : '') + body.replace(/\B(?=(\d{3})+(?!\d))/g, ',')
}

/** 큰 숫자를 K, M, B, T로 줄입니다 (소수점은 최대 두 자리, 끝의 0은 뗌). 예: 12345 -> 12.35K
 * 큰 수는 부동소수점 오차가 끼지 않게 BigInt 로 셈합니다 (파이썬 정수와 같은 값). */
export function fmt(n: number): string {
  const v = pyInt(n)
  if (v < UNIT_FROM) return group(String(v))
  const big = BigInt(v)
  const unit = (k: number): bigint => 1000n ** BigInt(k)
  let k = 1
  while (k < UNITS.length && big >= unit(k + 1)) k += 1
  let div = unit(k)
  let hundredths = (big * 100n + div / 2n) / div // 소수 둘째 자리까지 반올림
  if (hundredths >= 100_000n && k < UNITS.length) {
    // 999,999 -> 1000K 가 아니라 1M
    k += 1
    div = unit(k)
    hundredths = (big * 100n + div / 2n) / div
  }
  const whole = hundredths / 100n
  const frac = Number(hundredths % 100n)
  const fracText = frac ? '.' + String(frac).padStart(2, '0').replace(/0+$/, '') : ''
  return group(whole.toString()) + fracText + UNITS[k - 1]
}
