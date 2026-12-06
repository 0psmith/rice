// 순위 글자(view/rankText.ts)와 순위 정리(net/social.ts)가 파이썬 view/online.py·net/social.py 와 같은지 (정답: golden_view/ranking.json),
// 그리고 서버에 보내는 인자가 파이썬 Social 과 같은지 (가짜 서버 test/fakeServer.ts).
import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { AuthError } from '../src/net/api'
import { Social, cleanMyPeriods, cleanPeriodRow, cleanSeason, kstDay, kstToday } from '../src/net/social'
import * as R from '../src/view/rankText'
import { FakeServer } from './fakeServer'

const g = JSON.parse(readFileSync(new URL('./golden_view/ranking.json', import.meta.url), 'utf-8'))

describe('순위 글자 (ranking.json)', () => {
  it('탭 이름·빈 글', () => {
    expect(R.PERIOD_TABS).toEqual(g.PERIOD_TABS)
    expect(R.PERIOD_EMPTY).toBe(g.PERIOD_EMPTY)
  })
  it('rankCells / periodCells / pressesText', () => {
    for (const c of g.rank_cells) expect(R.rankCells(c.row), JSON.stringify(c.row)).toEqual(c.cells)
    for (const c of g.period_cells) expect(R.periodCells(c.row), JSON.stringify(c.row)).toEqual(c.cells)
    for (const [n, text] of g.presses_text) expect(R.pressesText(n), JSON.stringify(n)).toBe(text)
  })
  it('기간 글 rangeText / periodHead', () => {
    for (const c of g.range_text) {
      const what = JSON.stringify(c)
      expect(R.rangeText(c.period, c.from, c.to), what).toBe(c.text)
      expect(R.periodHead(c.period, 0, c.from, c.to), what).toBe(c.head0)
      expect(R.periodHead(c.period, 1, c.from, c.to), what).toBe(c.head1)
    }
  })
  it('periodRange (주는 월요일 시작, 달은 해를 넘김)', () => {
    for (const c of g.period_range) expect(R.periodRange(c.period, c.today, c.back), JSON.stringify(c)).toEqual(c.out)
  })
  it('내 기록 줄·시즌 머리·지난번 버튼', () => {
    for (const c of g.my_periods_text) expect(R.myPeriodsText(c.mine)).toBe(c.text)
    for (const c of g.season_head) expect(R.seasonHead(c.season, c.from), JSON.stringify(c)).toBe(c.text)
    for (const c of g.back) {
      expect(R.hasBack(c.period)).toBe(c.has)
      expect(R.backButtonText(c.period, c.back)).toBe(c.text)
    }
  })
  it('정리 함수 cleanMyPeriods / cleanPeriodRow / cleanSeason', () => {
    for (const c of g.clean_my_periods) expect(cleanMyPeriods(c.rows), JSON.stringify(c.rows)).toEqual(c.out)
    for (const c of g.clean_period_row) expect(cleanPeriodRow(c.row), JSON.stringify(c.row)).toEqual(c.out)
    for (const c of g.clean_season) expect(cleanSeason(c.rows), JSON.stringify(c.rows)).toEqual(c.out)
  })
  it('한국 시각 날짜', () => {
    expect(kstToday(Date.UTC(2026, 11, 4, 14, 59))).toBe('2026-12-04')
    expect(kstToday(Date.UTC(2026, 11, 4, 15, 0))).toBe('2026-12-05')
    expect(kstDay('2026-12-04T15:00:00Z')).toBe('2026-12-05')
    expect(kstDay('2026-12-04T15:00:00')).toBe('2026-12-04')
  })
})

describe('순위 서버 (가짜 서버)', () => {
  function setup() {
    const srv = new FakeServer({ now: () => Date.UTC(2026, 11, 4, 3, 0) })
    srv.addUser('u1', '쌀먹왕')
    srv.addUser('u2', '톡톡이')
    srv.leaders = [
      { rank: 1, user_id: 'u2', nickname: '톡톡이', level: 40, total: 999999, animal_count: 9, skin: 'green' },
      { rank: 2, user_id: 'u1', nickname: '쌀먹왕', level: 12, total: 5000, animal_count: 2, skin: 'blue' },
      'not a row',
    ]
    srv.periodRows.set('global|week|0', [{ rank: 1, user_id: 'u1', nickname: '쌀먹왕', level: 12, presses: '321' }])
    srv.myPresses = { day: 10, week: 321, month: 4000 }
    return { srv, social: new Social(srv.api('u1'), () => 'u1') }
  }

  it('leaderboard: 전체는 global 로 보내고 객체 줄만', async () => {
    const { srv, social } = setup()
    const rows = await social.leaderboard('all')
    expect(rows.map((r) => r.user_id)).toEqual(['u2', 'u1'])
    expect(srv.requests.at(-1)?.args).toEqual({ scope: 'global', lim: 50 })
    await social.leaderboard('friends', 10)
    expect(srv.requests.at(-1)?.args).toEqual({ scope: 'friends', lim: 10 })
  })

  it('period_leaderboard: 인자와 정리 (날짜는 서버가 붙임)', async () => {
    const { srv, social } = setup()
    const rows = await social.periodLeaderboard('all', 'week', 0)
    expect(srv.requests.at(-1)?.args).toEqual({ scope: 'global', period: 'week', back: 0, lim: 50 })
    expect(rows).toEqual([{ rank: 1, user_id: 'u1', nickname: '쌀먹왕', level: 12, presses: 321, d_from: '2026-11-30', d_to: '2026-12-07' }])
    expect(await social.periodLeaderboard('friends', 'day', 1)).toEqual([])
    const season = await social.periodLeaderboard('all', 'season', 0)
    expect(season).toEqual([])
    await expect(social.periodLeaderboard('all', 'season', 1)).rejects.toThrow('이번 시즌')
    await expect(social.periodLeaderboard('all', 'day', -1)).rejects.toThrow('back')
    await expect(social.periodLeaderboard('all', 'year' as never, 0)).rejects.toThrow('period')
  })

  it('my_periods / current_season', async () => {
    const { social } = setup()
    expect(await social.myPeriods()).toEqual({
      day: { presses: 10, d_from: '2026-12-04', d_to: '2026-12-05' },
      week: { presses: 321, d_from: '2026-11-30', d_to: '2026-12-07' },
      month: { presses: 4000, d_from: '2026-12-01', d_to: '2027-01-01' },
    })
    expect(await social.currentSeason()).toEqual({ id: 1, name: '시즌 1', started_at: '2026-10-31T15:00:00+00:00', start_day: '2026-11-01' })
  })

  it('로그인하지 않았으면 서버에 묻지 않고 AuthError', async () => {
    const { srv } = setup()
    const anon = new Social(srv.api(null), () => null)
    const before = srv.requests.length
    await expect(anon.leaderboard()).rejects.toBeInstanceOf(AuthError)
    await expect(anon.myPeriods()).rejects.toBeInstanceOf(AuthError)
    expect(srv.requests.length).toBe(before)
  })

  it('가짜 서버도 로그인 없이는 거절 (not_logged_in)', async () => {
    const { srv } = setup()
    await expect(srv.api(null).rpc('period_leaderboard', { scope: 'global', period: 'day', back: 0 })).rejects.toMatchObject({ message: 'not_logged_in' })
  })
})
