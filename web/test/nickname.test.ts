// 처음 닉네임 정하기의 규칙과 글자가 파이썬과 같은지 (정답: golden_view/nickname.json, scripts/web_view_golden.py 가 만듦).
// 파이썬 net/account.py 의 clean_nickname·nickname_problem·check_nickname 과 view/online.py 의 nick_count_text·nick_problem.
// 닉네임 바꾸기(보석 NICK_GEMS 개)는 PC 에만 있어 여기서 보지 않습니다.
import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { AccountError, NICK_MAX, NICK_MIN, checkNickname, cleanNickname } from '../src/net/auth'
import { FIRST_TEXT, NICK_FREE_NOTE, NICK_PLACEHOLDER, nickCountText, nickProblem } from '../src/ui/view'

interface Case {
  text: string | null
  clean: string
  count: string
  problem: string | null
  check: [string | null, string | null]
}
const g: { consts: Record<string, unknown>; cases: Case[] } = JSON.parse(
  readFileSync(new URL('./golden_view/nickname.json', import.meta.url), 'utf-8'),
)

function check(text: unknown): [string | null, string | null] {
  try {
    return [checkNickname(text), null]
  } catch (e) {
    if (!(e instanceof AccountError)) throw e
    expect(e.code).toBe('nickname_invalid')
    return [null, e.message]
  }
}

describe('닉네임 규칙 (nickname.json)', () => {
  it('상수와 처음 정하기 글', () => {
    expect({ NICK_MIN, NICK_MAX, NICK_PLACEHOLDER, NICK_FREE_NOTE, FIRST_TEXT }).toEqual(g.consts)
  })

  it('정답 파일에 경우가 충분하다', () => {
    expect(g.cases.length).toBeGreaterThanOrEqual(20)
  })

  for (const c of g.cases) {
    it(JSON.stringify(c.text), () => {
      expect(cleanNickname(c.text)).toBe(c.clean)
      expect(nickCountText(c.text)).toBe(c.count)
      expect(nickProblem(c.text)).toBe(c.problem)
      expect(check(c.text)).toEqual(c.check)
    })
  }
})
