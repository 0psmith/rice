// 새 시즌 안내의 프레스티지 줄(view/prestigeText.ts)이 파이썬 view/online.py 의 prestige_line 과 같은지 (이슈 #191).
// 정답은 파이썬 scripts/web_view_golden.py 가 만든 golden_view/prestige.json.
import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { prestigeLine } from '../src/view/prestigeText'

const g: { cases: { farm: unknown; season: number | null; text: string }[] } = JSON.parse(
  readFileSync(new URL('./golden_view/prestige.json', import.meta.url), 'utf-8'),
)

describe('프레스티지 안내 줄 (prestige.json)', () => {
  it('정답이 있다', () => {
    expect(g.cases.length).toBeGreaterThan(10)
  })
  for (const c of g.cases) {
    it(`${JSON.stringify(c.farm)} / ${c.season}`, () => {
      expect(prestigeLine(c.farm, c.season)).toBe(c.text)
    })
  }
})
