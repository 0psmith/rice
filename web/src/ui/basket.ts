// 바구니 (이슈 #31·#166): 농장 탭 작물 목록 위의 바구니 막대([그림] 바구니 30/100 · 판매 시 합)와, 누르면 농장 위로 덮이는 바구니 판.
// 파이썬 ui/windows/basket.py 의 자리입니다. 줄 글자·규칙은 view/basketText.ts(= 파이썬 view/basket.py), 판매는 session.sellAll
// (같이 치는 기기면 app.act 처럼 막고 묻습니다).
//  - 판 맨 위: 바구니 자루 그림(3단계)·저장량·안내 한 줄(꽉 참 / 마지막으로 판 글 / 팔기 안내 / 비어 있음), [모두 팔기]
//  - 줄: 작물 그림, 위 줄 '딸기  Lv5  915코인', 아래 줄 'Lv5 1개, Lv4 4개 소지중'(수확했을 때의 레벨별 개수), 오른쪽 '판매 시 5,989'.
//    담긴 것이 없는 줄은 위 줄만 보입니다. 줄 구성(작물·잠김)이 같으면 줄을 다시 만들지 않고 글자만 고칩니다.
//  - 판매는 PC 처럼 늘 일괄입니다 (작물별 판매 없음). [모두 팔기]는 작물마다 Game.sell 을 차례로 부릅니다.
//  - 밭 고르기 (이슈 #217, PC 와 같은 규칙): 머리 아래 '수확할 작물을 골라주세요 (n/6)', 목록 맨 위 '밭' 구역(밭 순서), 그 아래 '전체 작물'.
//    가진 작물 줄마다 왼쪽 체크 칸으로 밭에 넣고 뺍니다 (session.toggleField, 같이 치는 기기면 막고 묻기).
import type { Refresh } from '../app/session'
import { type App, h } from './app'
import { commas } from './view'
import {
  type BasketRow,
  FIELD_EMPTY,
  basketHeader,
  basketImage,
  basketRows,
  basketStage,
  checkState,
  fieldHead,
  fieldRows,
  rowsSig,
} from '../view/basketText'

/** 판 머리 안내 (파이썬 view/basket.py 의 FULL_HEAD · SELL_HINT · EMPTY_HEAD 와 같은 뜻) */
const FULL_HEAD = '바구니가 꽉 찼어요. 팔아야 다시 수확할 수 있어요'
const SELL_HINT = '[모두 팔기]를 누르면 담긴 작물을 모두 팔아요'
const EMPTY_HEAD = '바구니가 비어 있어요. 작물을 수확하면 여기에 담겨요'
const NOTHING = '지금은 보여 줄 작물이 없어요'

function setText(el: HTMLElement, text: string): void {
  if (el.textContent !== text) el.textContent = text
}

function imgOf(stage: string): string {
  return `res/images/${basketImage(stage)}.png`
}

class RowView {
  readonly el: HTMLElement
  /** 밭 체크 칸 (가진 작물 줄에만, 이슈 #217) */
  readonly check: HTMLInputElement | null = null
  private readonly top = h('strong', { class: 'basket-top' })
  private readonly sell = h('span', { class: 'basket-sell' })
  private readonly detail = h('span', { class: 'basket-detail' })

  constructor(r: BasketRow, img: string | null, onCheck: (name: string) => void) {
    const pic = img ? h('img', { class: 'basket-pic', src: img, alt: '' }) : h('span', { class: 'basket-pic' })
    const parts: HTMLElement[] = []
    if (r.field !== null) {
      const check = h('input', { class: 'field-check', type: 'checkbox', 'aria-label': `${r.name} 밭에 심기` }) as HTMLInputElement
      check.addEventListener('change', () => onCheck(r.name))
      this.check = check
      parts.push(check)
    }
    this.el = h(
      'div',
      { class: `basket-row${r.locked ? ' locked' : ''}` },
      ...parts,
      pic,
      h('div', { class: 'basket-mid' }, this.top, this.detail),
      this.sell,
    )
    this.update(r)
  }

  /** 체크 칸 상태 (checkState 의 [켜짐, 누를 수 있음, 말풍선]) */
  setCheck(state: [boolean, boolean, string] | null): void {
    if (this.check === null || state === null) return
    const [on, ok, tip] = state
    this.check.checked = on
    this.check.disabled = !ok
    this.check.title = tip
  }

  update(r: BasketRow): void {
    setText(this.top, r.top)
    this.top.title = r.unknown ? r.top : ''
    setText(this.sell, r.sell)
    setText(this.detail, r.detail)
    const has = r.count > 0 // 담긴 것이 없으면 위 줄만
    this.detail.hidden = !has
    this.sell.hidden = !has
    this.el.classList.toggle('has', has)
  }
}

/** 농장 탭 작물 목록 위의 바구니 막대 + 누르면 열리는 바구니 판 */
export class BasketPanel {
  /** 작물 목록 위 막대 */
  readonly bar: HTMLButtonElement
  /** 농장 위로 덮이는 판 (농장 탭 안에 넣음) */
  readonly sheet: HTMLElement
  private readonly barImg = h('img', { class: 'basket-bar-img', alt: '' })
  private readonly barCount = h('strong', { class: 'basket-bar-count' })
  private readonly barValue = h('span', { class: 'basket-bar-value' })
  private readonly pic = h('img', { class: 'basket-big', alt: '' })
  private readonly count = h('strong', { class: 'basket-count' })
  private readonly note = h('p', { class: 'basket-note' })
  private readonly sellAllBtn = h('button', { class: 'btn primary small sell-all', type: 'button', text: '모두 팔기' })
  private readonly fieldHead = h('p', { class: 'basket-field-head' })
  private readonly list = h('div', { class: 'basket-list' })
  private readonly rows = new Map<string, RowView>()
  private readonly fieldViews = new Map<string, RowView>()
  private sig = ''
  private stage = ''
  private barStage = ''
  private sold = ''
  private isOpen = false

  constructor(private readonly app: App) {
    this.bar = h(
      'button',
      { class: 'basket-bar', type: 'button', 'aria-label': '바구니 열기' },
      this.barImg,
      h('span', { class: 'basket-bar-label', text: '바구니' }),
      this.barCount,
      this.barValue,
    )
    this.bar.addEventListener('click', () => this.open())
    this.sellAllBtn.addEventListener('click', () => this.sellAll())
    this.sheet = h(
      'div',
      { class: 'basket-sheet', role: 'dialog', 'aria-label': '바구니' },
      h(
        'div',
        { class: 'basket-head' },
        this.pic,
        h('div', { class: 'basket-info' }, this.count, this.note),
        h('button', { class: 'basket-close', type: 'button', 'aria-label': '닫기', text: '✕', onclick: () => this.close() }),
      ),
      h('div', { class: 'basket-actions' }, this.fieldHead, this.sellAllBtn),
      this.list,
    )
    this.sheet.hidden = true
  }

  open(): void {
    this.isOpen = true
    this.sold = ''
    this.sheet.hidden = false
    this.refresh(true)
  }

  close(): void {
    this.isOpen = false
    this.sheet.hidden = true
  }

  get shown(): boolean {
    return this.isOpen
  }

  update(kinds: ReadonlySet<Refresh>): void {
    if (!(kinds.has('all') || kinds.has('money') || kinds.has('rates'))) return
    this.refreshBar()
    if (this.isOpen) this.refresh(kinds.has('all'))
  }

  private refreshBar(): void {
    const g = this.app.game
    const used = g.basketUsed()
    const cap = g.basketCap()
    const stage = basketStage(used, cap)
    if (stage !== this.barStage) {
      this.barStage = stage
      this.barImg.src = imgOf(stage)
    }
    setText(this.barCount, basketHeader(g))
    setText(this.barValue, used ? `판매 시 ${commas(g.basketValue())}` : '비어 있어요')
    this.bar.classList.toggle('full', used >= cap)
    this.bar.title = `담긴 작물 ${commas(used)}개 / 바구니 ${commas(cap)}칸 (상점 > 기능에서 늘릴 수 있어요)`
  }

  /** 머리(저장량·그림·안내)는 늘 고치고, 줄 구성이 바뀌었을 때만 줄을 다시 만듭니다 (아니면 글자만) */
  private refresh(force = false): void {
    const g = this.app.game
    const used = g.basketUsed()
    const cap = g.basketCap()
    setText(this.count, `바구니 ${basketHeader(g)}`)
    this.count.title = `담긴 작물 ${commas(used)}개 / 바구니 ${commas(cap)}칸 (상점 > 기능에서 늘릴 수 있어요)`
    const stage = basketStage(used, cap)
    if (stage !== this.stage) {
      this.stage = stage
      this.pic.src = imgOf(stage)
    }
    setText(this.note, used >= cap ? FULL_HEAD : this.sold || (used > 0 ? SELL_HINT : EMPTY_HEAD))
    this.note.classList.toggle('full', used >= cap)
    this.sellAllBtn.disabled = used <= 0
    setText(this.fieldHead, fieldHead(g))
    const rows = basketRows(g)
    const sig = JSON.stringify([rowsSig(rows), g.farm.field])
    if (sig !== this.sig || force || this.rows.size === 0) {
      this.sig = sig
      this.rebuild(rows)
      return
    }
    for (const r of rows) {
      this.rows.get(r.name)?.update(r)
      this.fieldViews.get(r.name)?.update(r)
    }
    this.syncChecks()
  }

  /** 체크 칸을 지금 밭에 맞춤 (가득 차거나 하나만 남으면 누를 수 없는 칸이 바뀜) */
  private syncChecks(): void {
    const g = this.app.game
    for (const views of [this.rows, this.fieldViews]) for (const [name, v] of views) v.setCheck(checkState(g, name))
  }

  private rebuild(rows: BasketRow[]): void {
    const tables = this.app.tables
    const keep = this.list.scrollTop
    this.list.textContent = ''
    this.rows.clear()
    this.fieldViews.clear()
    const make = (r: BasketRow): RowView => new RowView(r, r.crop !== null ? tables.cropFile(r.crop, 3) : null, (n) => this.toggle(n))
    this.list.append(h('h3', { class: 'basket-section', text: '밭' }))
    const field = fieldRows(this.app.game, rows)
    for (const r of field) {
      const v = make(r)
      this.fieldViews.set(r.name, v)
      this.list.append(v.el)
    }
    if (!field.length) this.list.append(h('p', { class: 'muted', text: FIELD_EMPTY }))
    this.list.append(h('h3', { class: 'basket-section', text: '전체 작물' }))
    for (const r of rows) {
      const v = make(r)
      this.rows.set(r.name, v)
      this.list.append(v.el)
    }
    if (!rows.length) this.list.append(h('p', { class: 'muted center', text: NOTHING }))
    this.syncChecks()
    this.list.scrollTop = keep
  }

  /** 체크 칸: 밭에 넣거나 뺌. 바뀌지 않았으면(막힘·가득 참) 칸을 원래대로 */
  private toggle(name: string): void {
    const res = this.app.session.toggleField(name)
    if (res === 'on' || res === 'off') this.refresh()
    else this.syncChecks()
  }

  /** [모두 팔기]: 담긴 작물을 모두 팝니다 */
  private sellAll(): void {
    const coins = this.app.session.sellAll()
    if (coins !== null) {
      this.sold = `모두 팔아 ${commas(coins)}코인을 받았어요`
      this.refresh()
    }
  }
}
