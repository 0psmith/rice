// 레벨디자인 v2 로 옮긴 뒤 안내 글(view/levelDesignText.ts)이 파이썬 view/level_design.py 와 같은지.
// 정답은 파이썬 scripts/web_view_golden.py 가 만든 golden_view/level_design.json.
import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { movedNote } from '../src/view/levelDesignText'

const g: { cases: { moved: never; text: string | null }[] } = JSON.parse(
  readFileSync(new URL('./golden_view/level_design.json', import.meta.url), 'utf-8'),
)

describe('레벨디자인 v2 안내 (level_design.json)', () => {
  it('정답이 있다', () => {
    expect(g.cases.length).toBeGreaterThan(5)
  })
  for (const c of g.cases) {
    it(JSON.stringify(c.moved), () => {
      expect(movedNote(c.moved)).toBe(c.text)
    })
  }
})
