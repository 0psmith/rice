// 순위 탭 (파이썬 ui/windows/social.py 의 순위 탭 폰판): 위 두 줄로 고르기(기간: 누적·이번 시즌·오늘·이번 주·이번 달 / 범위: 전체·친구).
// 서버 일은 net/social.ts (파이썬 net/social.py 와 같은 인자·정리), 글자는 view/rankText.ts (파이썬 view/online.py).
//  - 받은 순위는 고른 것마다 기억하고, 탭을 다시 열 때 1분이 지났으면 새로 받습니다. [새로 고침]은 바로 받음.
//  - 친구 찾기·요청·농장 보기는 웹에 없습니다 (PC 에서).
import type { Refresh } from '../app/session'
import { message } from '../app/online'
import { type PeriodRow, type Row, SEASON, type Scope, type SeasonInfo, Social, kstToday, type MyPeriod, type Period } from '../net/social'
import type { App, TabDef } from './app'
import { h } from './app'
import { Segments } from './widgets'
import {
  PERIOD_EMPTY,
  PERIOD_TABS,
  type RankTab,
  SCOPE_TABS,
  TOTAL,
  backButtonText,
  hasBack,
  myPeriodsText,
  periodCells,
  periodHead,
  periodRange,
  rankCells,
  seasonHead,
} from '../view/rankText'

/** 이만큼 지난 순위는 탭을 다시 열 때 새로 받음 */
const STALE_MS = 60_000

interface Got<T> {
  rows: T | null
  at: number
  loading: boolean
  error: string
}

export class RankingTab implements TabDef {
  readonly id = 'ranking'
  readonly label = '순위'
  readonly icon = '🏆'
  private readonly social: Social
  private readonly periods: Segments<RankTab>
  private readonly scopes: Segments<Scope>
  private readonly head = h('div', { class: 'rank-head' })
  private readonly list = h('div', { class: 'rank-list' })
  private period: RankTab = TOTAL
  private scope: Scope = 'all'
  private back = 0
  private readonly got = new Map<string, Got<Row[] | PeriodRow[]>>()
  private mine: Partial<Record<Period, MyPeriod>> | null = null
  private season: SeasonInfo | null = null
  private user: string | null = null

  constructor(private readonly app: App) {
    this.social = new Social(app.online.api, () => app.online.user?.id ?? null)
    this.periods = new Segments(
      PERIOD_TABS,
      TOTAL,
      (p) => {
        this.period = p
        this.back = 0
        this.load(false)
      },
      'fit',
    )
    this.scopes = new Segments(SCOPE_TABS, 'all', (s) => {
      this.scope = s
      this.load(false)
    })
  }

  build(): HTMLElement {
    return h(
      'div',
      { class: 'page ranking' },
      h('div', { class: 'page-head' }, this.periods.el, h('div', { class: 'rank-scope' }, this.scopes.el, h('button', { class: 'btn ghost small', type: 'button', text: '새로 고침', onclick: () => this.load(true) }))),
      h('div', { class: 'scroll' }, this.head, this.list),
    )
  }

  show(): void {
    this.checkUser()
    this.load(false)
  }

  update(kinds: ReadonlySet<Refresh>): void {
    // 이 탭이 보일 때만 불림 (app.ts)
    if (kinds.has('all') || kinds.has('online')) {
      if (this.checkUser()) this.load(false)
      else this.render()
    }
  }

  /** 로그인한 사람이 바뀌었으면 (보통은 페이지를 새로 읽지만 혹시 몰라서) 기억한 순위를 버리고 true */
  private checkUser(): boolean {
    const uid = this.app.online.user?.id ?? null
    if (uid === this.user) return false
    this.user = uid
    this.got.clear()
    this.mine = null
    return true
  }

  private key(): string {
    return `${this.scope}|${this.period}|${this.period === TOTAL || this.period === SEASON ? 0 : this.back}`
  }

  /** 고른 순위를 받음 (기간 순위면 내 기록 줄·시즌 정보도). force 가 아니면 1분 안에 받은 것은 그대로 */
  private load(force: boolean): void {
    const key = this.key()
    const cur = this.got.get(key)
    const fresh = cur && cur.rows !== null && Date.now() - cur.at < STALE_MS
    if (!cur?.loading && (force || !fresh)) {
      const entry: Got<Row[] | PeriodRow[]> = { rows: cur?.rows ?? null, at: cur?.at ?? 0, loading: true, error: '' }
      this.got.set(key, entry)
      const scope = this.scope
      const period = this.period
      const back = this.back
      const work: Promise<Row[] | PeriodRow[]> =
        period === TOTAL ? this.social.leaderboard(scope) : this.social.periodLeaderboard(scope, period, period === SEASON ? 0 : back)
      work.then(
        (rows) => {
          entry.rows = rows
          entry.at = Date.now()
          entry.loading = false
          this.render()
        },
        (e: unknown) => {
          entry.loading = false
          entry.error = message(e)
          this.render()
        },
      )
    }
    if (this.period === SEASON && (force || this.season === null)) {
      this.social.currentSeason().then(
        (s) => {
          this.season = s
          this.render()
        },
        () => {}, // 시즌 이름을 못 받으면 '이번 시즌'
      )
    } else if (this.period !== TOTAL && this.period !== SEASON && (force || this.mine === null)) {
      this.social.myPeriods().then(
        (m) => {
          this.mine = m
          this.render()
        },
        () => {}, // 내 기록 줄은 없어도 됨
      )
    }
    this.render()
  }

  private render(): void {
    this.periods.set(this.period)
    this.scopes.set(this.scope)
    const got = this.got.get(this.key())
    const rows = got?.rows ?? null
    this.head.textContent = ''
    this.list.textContent = ''
    if (this.period !== TOTAL) this.renderHead(rows as PeriodRow[] | null)
    if (got?.error) this.list.append(h('p', { class: 'error small', text: got.error }))
    if (rows === null) {
      this.list.append(h('p', { class: 'muted center', text: got?.loading ? '불러오는 중...' : '순위를 불러오지 못했어요.' }))
      return
    }
    if (!rows.length) {
      const empty =
        this.period !== TOTAL
          ? PERIOD_EMPTY
          : this.scope === 'all'
            ? '아직 순위에 오른 사람이 없어요.'
            : '아직 친구가 없어요. 친구는 PC 쌀먹의 친구 탭에서 닉네임으로 찾아 친구 요청을 보낼 수 있어요.'
      this.list.append(h('p', { class: 'muted center', text: empty }))
      return
    }
    const me = this.app.online.user?.id ?? null
    for (const r of rows) {
      const mine = r.user_id === me && me !== null
      if (this.period === TOTAL) {
        const [rank, nick, lv, total, animals] = rankCells(r)
        this.list.append(
          h('div', { class: `rank-row${mine ? ' me' : ''}` }, h('span', { class: 'rank-n', text: rank }), h('div', { class: 'rank-mid' }, h('strong', { text: nick }), h('span', { class: 'muted small', text: `${lv} · ${animals}` })), h('span', { class: 'rank-val', text: total })),
        )
      } else {
        const [rank, nick, lv, presses] = periodCells(r)
        this.list.append(
          h('div', { class: `rank-row${mine ? ' me' : ''}` }, h('span', { class: 'rank-n', text: rank }), h('div', { class: 'rank-mid' }, h('strong', { text: nick }), h('span', { class: 'muted small', text: lv })), h('span', { class: 'rank-val', text: presses })),
        )
      }
    }
  }

  /** 기간 순위 위의 줄: 기간 글, 내 기록, 지난번 보기 */
  private renderHead(rows: PeriodRow[] | null): void {
    const info = h('div', { class: 'rank-info' })
    if (this.period === SEASON) {
      const dFrom = rows?.find((r) => r.d_from)?.d_from ?? null
      info.append(h('strong', { text: seasonHead(this.season, dFrom) }))
    } else {
      const [a, b] = this.dates(rows)
      info.append(h('strong', { text: periodHead(this.period, this.back, a, b) }))
      const mine = myPeriodsText(this.mine)
      if (mine) info.append(h('span', { class: 'muted small', text: `내 기록: ${mine}` }))
    }
    this.head.append(info)
    if (hasBack(this.period)) {
      this.head.append(
        h('button', {
          class: 'btn ghost small nowrap',
          type: 'button',
          text: backButtonText(this.period, this.back),
          onclick: () => {
            this.back = this.back ? 0 : 1
            this.load(false)
          },
        }),
      )
    }
  }

  /** 보고 있는 기간의 [시작, 끝): 서버 순위 줄 > 내 기록 줄(이번 기간)에서 옮겨 셈 > 이 기기의 한국 시각 날짜 (파이썬 period_dates) */
  private dates(rows: PeriodRow[] | null): [string | null, string | null] {
    for (const r of rows ?? []) if (r.d_from && r.d_to) return [r.d_from, r.d_to]
    const cur = this.mine?.[this.period as Period]
    const base = cur?.d_from ?? kstToday()
    return periodRange(this.period, base, this.back) ?? [null, null]
  }
}
