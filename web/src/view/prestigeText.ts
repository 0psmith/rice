// 새 시즌 안내 뒤에 붙는 지난 시즌 프레스티지 보상 한 줄 (이슈 #191). 파이썬 view/online.py 의 prestige_line 을 그대로 옮겼습니다.
// 정답은 파이썬 scripts/web_view_golden.py 가 만든 test/golden_view/prestige.json (test/prestigeText.test.ts 가 비교).

/** 10레벨 미만이라 받은 것이 없을 때의 글 */
export const PRESTIGE_NONE = '보상 없음'

function count(v: unknown): v is number {
  return typeof v === 'number' && Number.isInteger(v) && v >= 0
}

/** 농장 'prestige' 의 last 로 만든 줄: '지난 시즌 Lv 412 → 코인 6,003,240 · 4회차' (보석은 받았을 때만 '· 보석 4',
 * 받은 것이 없으면 '→ 보상 없음'). season 을 주면 last 가 그 시즌의 초기화일 때만. 보여 줄 것이 없으면 '' */
export function prestigeLine(farm: unknown, season: number | null = null): string {
  const p = farm !== null && typeof farm === 'object' ? (farm as Record<string, unknown>).prestige : undefined
  if (p === null || typeof p !== 'object' || Array.isArray(p)) return ''
  const pr = p as Record<string, unknown>
  const last = pr.last
  if (last === null || typeof last !== 'object' || Array.isArray(last)) return ''
  const l = last as Record<string, unknown>
  const vals = [l.season, l.level, l.coins, l.gems, pr.n]
  if (!vals.every(count)) return ''
  const [s, level, coins, gems, n] = vals as number[]
  if (season !== null && s !== season) return ''
  const got: string[] = []
  if (coins) got.push(`코인 ${coins.toLocaleString('en-US')}`)
  if (gems) got.push(`보석 ${gems.toLocaleString('en-US')}`)
  return `지난 시즌 Lv ${level} → ${got.join(' · ') || PRESTIGE_NONE} · ${n}회차`
}
