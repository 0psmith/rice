// 농장 화면 글자(ui/view.ts)가 파이썬 view/ 와 같은지: 작물 %·단계 글자, 레벨 진행 글자, 배율 표시, 매크로 경고 글.
// 정답은 파이썬 scripts/web_view_golden.py 가 만든 test/golden_view/*.json (손으로 고치지 않음). 그 밖의 글자(동기화 점 말풍선,
// 부스트 남은 시간, 기록 요약)는 이 파일에서 직접 봅니다.
import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { builtinAnimals } from '../src/core/animals'
import { ContentTables } from '../src/core/content'
import { newFarm } from '../src/core/farm'
import { BOOSTS, Game } from '../src/core/game'
import { cssString, fontLook } from '../src/ui/theme'
import * as V from '../src/ui/view'

const DIR = new URL('./golden_view/', import.meta.url)
const read = (name: string) => JSON.parse(readFileSync(new URL(name, DIR), 'utf-8'))
const tables = new ContentTables()

describe('작물 % 글자 (progress.json crops)', () => {
  const g = read('progress.json')
  it('cropPct / cropStageText 가 파이썬과 같음', () => {
    for (const row of g.crops) {
      expect(V.cropPct(row.st, tables), JSON.stringify(row.st)).toBe(row.pct)
      expect(V.cropStageText(row.st, tables), JSON.stringify(row.st)).toBe(row.stage_text)
    }
  })
})

describe('레벨 진행 글자 (progress.json levels)', () => {
  const g = read('progress.json')
  it('expLines / expTipText / levelProgress 가 파이썬과 같음', () => {
    for (const row of g.levels) {
      const what = `exp=${row.exp} total=${row.total}`
      expect(V.expLines(row.exp, row.total), what).toEqual(row.lines)
      expect(V.expTipText(row.exp, row.total), what).toBe(row.tip)
      expect(V.levelProgress(row.exp), what).toEqual(row.progress)
    }
  })
})

describe('배율 표시 (rates.json)', () => {
  const g = read('rates.json')
  it('이름표가 같음', () => {
    expect(V.RATE_NAMES).toEqual(g.names)
  })
  it('ratesBadge 가 파이썬과 같음 (반올림이 딱 반이면 짝수 쪽)', () => {
    for (const cs of g.cases) expect(V.ratesBadge(cs.rates), JSON.stringify(cs.rates)).toEqual(cs.badge)
  })
  it('rateText 가 파이썬 .2f 와 같음 (1.115 처럼 반에 가깝지만 반이 아닌 값은 그대로, 정확히 반이면 짝수 쪽)', () => {
    for (const [v, text] of g.texts) expect(V.rateText(v), String(v)).toBe(text)
  })
})

describe('매크로 경고 글 (macro.json)', () => {
  it('파이썬 view/macro.py 글 그대로', () => {
    const g = read('macro.json')
    expect({
      BAND_TEXT: V.BAND_TEXT,
      MINI_BAND_TEXT: V.MINI_BAND_TEXT,
      CARD_TEXT: V.CARD_TEXT,
      SURPRISE: V.SURPRISE,
      LOCK: V.LOCK,
    }).toEqual(g)
  })
})

describe('그 밖의 글자', () => {
  it('commas: 세 자리마다 쉼표 (파이썬 f"{n:,}")', () => {
    expect([V.commas(0), V.commas(999), V.commas(1000), V.commas(1234567), V.commas(10 ** 12)]).toEqual([
      '0',
      '999',
      '1,000',
      '1,234,567',
      '1,000,000,000,000',
    ])
  })

  it('boostText: 부스트 중이면 이름 x배 · 분:초 (파이썬 boost_text)', () => {
    let t = 0
    const game = new Game(newFarm(), { tables, animals: builtinAnimals(), clock: () => t })
    expect(V.boostText(game, 'crop')).toBe('')
    game.farm.coins = 10 ** 9
    expect(game.buy('boost', BOOSTS[0].id)).toBe(true)
    const left = Math.ceil(game.boostLeft('crop'))
    expect(V.boostText(game, 'crop')).toBe(
      `작물 x${game.boost?.mult} · ${String(Math.floor(left / 60)).padStart(2, '0')}:${String(left % 60).padStart(2, '0')}`,
    )
    t += 61.2
    const left2 = Math.ceil(game.boostLeft('crop'))
    expect(V.boostText(game, 'crop', false)).toBe(
      `x${game.boost?.mult} · ${String(Math.floor(left2 / 60)).padStart(2, '0')}:${String(left2 % 60).padStart(2, '0')}`,
    )
  })

  it('cropCard: 카드에 보일 이름·그림·단계·레벨·수확 코인 (파이썬 cards.update_card)', () => {
    const game = new Game(newFarm(), { tables, animals: builtinAnimals() })
    const st = game.crops()[0]
    st.progress = 35
    const card = V.cropCard(game, st)
    expect(card.name).toBe(st.id)
    expect(card.img).toBe(tables.cropFile(st.id, 0))
    expect(card.stage).toBe(V.cropStageText(st, tables))
    expect(card.pct).toBe(V.cropPct(st, tables))
    expect(card.ripe).toBe(false)
    expect(card.info).toBe(`Lv. 1 · ${game.harvestCoins(st)}코인`)
    st.stage = 3
    st.level = tables.cropByName(st.id)!.data.levels.length
    const ripe = V.cropCard(game, st)
    expect(ripe.ripe).toBe(true)
    expect(ripe.info).toBe(`Lv. ${st.level} ★ · ${game.harvestCoins(st)}코인`)
    expect(ripe.button).toBe('수확') // 값은 말풍선과 위 줄에 (수확하면 코인이 아니라 바구니로)
    expect(ripe.tip).toBe(`수확하면 바구니에 1개 (${game.harvestCoins(st)}코인) · 최고 레벨`)
    expect(ripe.buttonTip).toBe(`수확하면 바구니에 1개 (${game.harvestCoins(st)}코인)`)
    expect(ripe.full).toBe(false)
    game.farm.basket.crops['쌀'] = { n: { '1': 100 }, coins: 1000 } // 꽉 참: 버튼 말풍선이 안내로
    const full = V.cropCard(game, st)
    expect(full.full).toBe(true)
    expect(full.buttonTip).toBe('바구니가 꽉 찼어요. 바구니에서 팔아 주세요')
    expect(full.tip).toBe(ripe.tip)
  })

  it('summaryRows: 충돌 고르기 상자의 기록 요약 (파이썬 summary_rows)', () => {
    const rows = V.summaryRows({ level: 7, coins: 12345, gems: 3, animals: 2, basket: 1234, total: 9876, time: null })
    expect(rows).toEqual([
      ['레벨', 'Lv. 7'],
      ['코인', '12.35K'],
      ['보석', '3'],
      ['바구니', '1,234개'],
      ['동물', '2종'],
      ['총 입력', '9,876회'],
      ['저장 시각', '모름'],
    ])
    expect(V.summaryRows(null)[0]).toEqual(['레벨', 'Lv. 1'])
    const at = new Date(2027, 0, 5, 9, 7).getTime()
    expect(V.whenText(at)).toBe('1월 5일 09:07')
    expect(V.whenText(new Date(at).toISOString())).toBe('1월 5일 09:07')
  })

  it('statusTip: 동기화 점 말풍선 (파이썬 status_tip 을 웹 말로)', () => {
    expect(V.statusTip({ status: 'off', loggedIn: false, nickname: '', helping: false, otherName: '', helpers: [], serverVersion: '' })).toBe('')
    const base = { loggedIn: true, nickname: '쌀먹왕', helping: false, otherName: '', helpers: [] as string[], serverVersion: '' }
    expect(V.statusTip({ ...base, status: 'synced' })).toBe('쌀먹왕 · 기록이 서버에 저장됐어요')
    expect(V.statusTip({ ...base, status: 'synced', helpers: ['거실 PC'] })).toBe('쌀먹왕 · 기록이 서버에 저장됐어요 · 같이 치는 기기: 거실 PC')
    expect(V.statusTip({ ...base, status: 'helper', helping: true, otherName: '거실 PC' })).toBe(
      '같이 치는 중 · 주 기기(거실 PC)의 농장에 누른 횟수가 더해져요',
    )
    expect(V.statusTip({ ...base, status: 'syncing' })).toBe('서버와 기록을 맞추는 중이에요')
    expect(V.syncDot('helper')).toEqual({ color: 'HOT', ring: true, faint: false })
    expect(V.syncDot('syncing')).toEqual({ color: 'GOLD', ring: false, faint: true })
  })

  it('닉네임·로그인 글 (파이썬 계정 창 그대로)', () => {
    expect(V.NICK_PLACEHOLDER).toBe('닉네임 (2~12자)')
    expect(V.FIRST_TITLE).toBe('처음이에요')
    expect(V.FIRST_TEXT).toBe('쌀먹에서 쓸 닉네임을 정해 주세요. 친구와 순위표에 이 이름이 보여요. 처음 정하는 닉네임은 무료예요. 나중에 바꿀 때는 보석이 들어요.')
    expect(V.providerName('kakao')).toBe('카카오')
    expect(V.providerName('google')).toBe('Google')
    expect(V.providerName('discord')).toBe('디스코드')
  })
})

describe('글꼴 이름 넣기 (theme.ts)', () => {
  it('cssString: 따옴표·역슬래시를 이스케이프해 CSS 글자 밖으로 나가지 않음', () => {
    expect(cssString('Malgun Gothic')).toBe('"Malgun Gothic"')
    expect(cssString('a"b\\c')).toBe('"a\\"b\\\\c"')
    expect(cssString('x";} body{color:red')).toBe('"x\\";} body{color:red"')
  })
  it('fontLook: 파일 없는 글꼴은 이름을 따옴표 안에 이스케이프해서', () => {
    const t = new ContentTables()
    t.set('font', t.items('font').map((f) => (f.id === 'default' ? { ...f, data: { ...f.data, family: 'Evil"Font\\' } } : f)))
    expect(fontLook(t, 'default').family.startsWith('"Evil\\"Font\\\\", ')).toBe(true)
  })
})

describe('보석 한도 안내 (웹에만 있음, 상단 바 보석을 누르면)', () => {
  it('resetLeftText: 분은 올림, 0분은 없음', () => {
    expect(V.resetLeftText(3 * 3_600_000)).toBe('3시간')
    expect(V.resetLeftText(2 * 3_600_000 + 4 * 60_000 + 1)).toBe('2시간 5분')
    expect(V.resetLeftText(60 * 60_000)).toBe('1시간')
    expect(V.resetLeftText(45 * 60_000)).toBe('45분')
    expect(V.resetLeftText(1)).toBe('1분')
    expect(V.resetLeftText(0)).toBe('1분')
    expect(V.resetLeftText(Number.NaN)).toBe('1분')
  })

  it('gemLimitText: 받은 수 / 한도와 남은 시간', () => {
    expect(V.gemLimitText({ tap: 12, shake: 4, leftMs: 83 * 60_000 })).toBe(
      '3시간마다 받을 수 있는 보석\n터치 12 / 30 · 흔들기 4 / 10\n1시간 23분 뒤에 다시 차요',
    )
    expect(V.gemLimitText({ tap: 30, shake: 10, leftMs: 30_000 })).toContain('터치 30 / 30 · 흔들기 10 / 10\n1분 뒤')
  })
})
