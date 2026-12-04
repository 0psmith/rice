// 난수 (Game 이 뽑기·클릭 보석에 씀). 테스트 때는 정해 둔 숫자를 내놓는 난수를 넣을 수 있습니다.

/** 난수. random(): [0, 1) 의 수. choices(pool, weights): 가중치대로 하나 고름 (파이썬 random.choices(pool, weights)[0]) */
export interface Rng {
  random(): number
  choices<T>(pool: readonly T[], weights: readonly number[]): T
}

/** 파이썬 3.11 random.choices(pool, weights, k=1)[0] 과 같은 방법으로 고릅니다: 가중치를 앞에서부터 더한 누적 합에서
 * r * 합 보다 큰 첫 칸 (bisect_right, 맨 끝 칸을 넘지 않음). r 은 [0, 1) 의 난수 하나. */
export function pickWeighted<T>(pool: readonly T[], weights: readonly number[], r: number): T {
  const cum: number[] = []
  let acc = 0
  weights.forEach((w, i) => {
    acc = i === 0 ? w : acc + w
    cum.push(acc)
  })
  const x = r * (cum[cum.length - 1] + 0.0)
  let lo = 0
  let hi = pool.length - 1
  while (lo < hi) {
    const mid = (lo + hi) >> 1
    if (x < cum[mid]) hi = mid
    else lo = mid + 1
  }
  return pool[lo]
}

/** Math.random 을 쓰는 기본 난수 */
export const defaultRng: Rng = {
  random: () => Math.random(),
  choices: (pool, weights) => pickWeighted(pool, weights, Math.random()),
}
