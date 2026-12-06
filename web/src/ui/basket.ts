// 바구니 (이슈 #31): 농장 탭 작물 목록 위의 바구니 막대([그림] 바구니 30/100 · 판매 시 합)와, 누르면 농장 위로 덮이는 바구니 판.
// 파이썬 ui/windows/basket.py 의 자리입니다. 줄 글자·규칙은 view/basketText.ts(= 파이썬 view/basket.py), 판매는 session.sell / sellAll
// (같이 치는 기기면 app.act 처럼 막고 묻습니다).
//  - 판 맨 위: 바구니 그림(4단계)·저장량·안내 한 줄(꽉 참 / 마지막으로 판 글 / 줄을 누르면 레벨별 개수), [모두 팔기]
//  - 줄: 작물 그림, 위 줄 '딸기  Lv5  915코인', 아래 줄 '판매 시 5,989', 오른쪽 [판매] 그림 버튼. 줄을 누르면 레벨별 개수가 펼쳐짐
//    (펼친 줄은 앱을 켜 둔 동안 기억). 줄 구성(작물·잠김)이 같으면 줄을 다시 만들지 않고 글자만 고칩니다.
//  - PC 에는 [모두 팔기]가 없습니다. 웹은 폰에서 줄마다 누르기 번거로워서 더했고, 작물마다 Game.sell 을 차례로 부릅니다.
import type { Refresh } from '../app/session'
import { type App, h } from './app'
import { commas } from './view'
import { type BasketRow, basketHeader, basketImage, basketRows, basketStage, rowsSig, soldText } from '../view/basketText'

const SELL_IMG = 'res/images/sell_button_normal_50x24.png'
const SELL_IMG_PRESSED = 'res/images/sell_button_pressed_50x24.png'
/** 꽉 찼을 때 판 머리 안내 (파이썬 BasketWindow.refresh 와 같은 글) */
const FULL_HEAD = '바구니가 꽉 찼어요. 팔아야 다시 수확할 수 있어요'
const OPEN_HINT = '줄을 누르면 레벨별 개수가 보여요'
const NOTHING = '지금은 보여 줄 작물이 없어요'

function setText(el: HTMLElement, text: string): void {
  if (el.textContent !== text) el.textContent = text
}

function imgOf(stage: string): string {
  return `res/images/${basketImage(stage)}.png`
}

/** 판매 그림 버튼 (누르는 동안 눌린 그림) */
function sellButton(onSell: () => void): HTMLButtonElement {
  const img = h('img', { src: SELL_IMG, alt: '' })
  const btn = h('button', { class: 'sell-btn', type: 'button', 'aria-label': '판매' }, img)
  img.addEventListener('error', () => {
    img.remove()
    btn.textContent = '판매' // 그림이 없으면 글자
  })
  const press = (on: boolean) => {
    if (img.isConnected) img.src = on ? SELL_IMG_PRESSED : SELL_IMG
  }
  btn.addEventListener('pointerdown', () => press(true))
  for (const ev of ['pointerup', 'pointerleave', 'pointercancel']) btn.addEventListener(ev, () => press(false))
  btn.addEventListener('click', (e) => {
    e.stopPropagation() // 줄 펼치기와 따로
    onSell()
  })
  return btn
}

class RowView {
  readonly el: HTMLElement
  private readonly top = h('strong', { class: 'basket-top' })
  private readonly sell = h('span', { class: 'basket-sell' })
  private readonly detail = h('div', { class: 'basket-detail' })
  private readonly btn: HTMLButtonElement
  canSell = false

  constructor(
    readonly r: BasketRow,
    img: string | null,
    open: boolean,
    onToggle: (name: string) => void,
    onSell: (name: string) => void,
  ) {
    this.btn = sellButton(() => onSell(r.name))
    const pic = img ? h('img', { class: 'basket-pic', src: img, alt: '' }) : h('span', { class: 'basket-pic' })
    this.el = h(
      'div',
      { class: `basket-row${r.locked ? ' locked' : ''}`, role: 'button' },
      h('div', { class: 'basket-line' }, pic, h('div', { class: 'basket-mid' }, this.top, this.sell), this.btn),
      this.detail,
    )
    this.el.addEventListener('click', () => onToggle(r.name))
    this.setOpen(open)
    this.update(r)
  }

  update(r: BasketRow): void {
    setText(this.top, r.top)
    this.top.title = r.unknown ? r.top : ''
    setText(this.sell, r.sell)
    setText(this.detail, r.detail)
    this.canSell = r.can_sell
    this.btn.disabled = !r.can_sell
    this.btn.title = r.can_sell
      ? `${r.name} ${commas(r.count)}개를 모두 팔아요 (${commas(r.coins)}코인)`
      : r.locked
        ? '아직 없는 작물이에요 (상점에서 살 수 있어요)'
        : '바구니에 담긴 것이 없어요'
  }

  setOpen(on: boolean): void {
    this.detail.hidden = !on
    this.el.classList.toggle('open', on)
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
  private readonly list = h('div', { class: 'basket-list' })
  private readonly rows = new Map<string, RowView>()
  /** 펼친 줄 (앱을 켜 둔 동안 기억) */
  private readonly opened = new Set<string>()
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
      h('div', { class: 'basket-actions' }, this.sellAllBtn),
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
    setText(this.note, used >= cap ? FULL_HEAD : this.sold || OPEN_HINT)
    this.note.classList.toggle('full', used >= cap)
    this.sellAllBtn.disabled = used <= 0
    const rows = basketRows(g)
    const sig = JSON.stringify(rowsSig(rows))
    if (sig !== this.sig || force || this.rows.size === 0) {
      this.sig = sig
      this.rebuild(rows)
      return
    }
    for (const r of rows) this.rows.get(r.name)?.update(r)
  }

  private rebuild(rows: BasketRow[]): void {
    const tables = this.app.tables
    this.list.textContent = ''
    this.rows.clear()
    for (const r of rows) {
      const img = r.crop !== null ? tables.cropFile(r.crop, 3) : null
      const v = new RowView(r, img, this.opened.has(r.name), (n) => this.toggle(n), (n) => this.sell(n))
      this.rows.set(r.name, v)
      this.list.append(v.el)
    }
    if (!rows.length) this.list.append(h('p', { class: 'muted center', text: NOTHING }))
  }

  private toggle(name: string): void {
    if (this.opened.has(name)) this.opened.delete(name)
    else this.opened.add(name)
    this.rows.get(name)?.setOpen(this.opened.has(name))
  }

  /** [판매]: 담긴 것이 있으면 그 작물을 한꺼번에 팝니다 (같이 치는 기기면 session 이 막고 묻습니다) */
  private sell(name: string): void {
    const row = this.rows.get(name)
    if (!row || !row.canSell) return
    const coins = this.app.session.sell(name)
    if (coins !== null) {
      this.sold = soldText(name, coins)
      this.refresh()
    }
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
