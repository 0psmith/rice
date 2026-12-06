// 상점 탭: 새 작물 / 레벨업 / 기능(자동 수확·바구니 확장·부스트·칸) / 색상 / 배경 / 효과 / 글꼴 (파이썬 ui/windows/shop.py 의 폰판).
// 줄과 글자는 view/shopRows.ts (파이썬 view/shop.py).
//  - 사기·적용은 모두 app.act (같이 치는 기기면 묻고 막음, 하면 저장하고 곧 올림). PC 처럼 스킨·글꼴은 사면 바로 적용.
//  - 미리보기(사기 전에 입혀 보기)는 웹에 아직 없습니다. 효과는 웹 화면에 그리지 않지만, 같은 농장이라 사 두면 PC 에서 씁니다.
import type { Refresh } from '../app/session'
import type { App, TabDef } from './app'
import { h } from './app'
import { fontLook, loadFont } from './theme'
import { commas } from './view'
import { Segments, money } from './widgets'
import { SHOP_TABS, type ShopItem, type TabEntry, shopRows } from '../view/shopRows'

/** 산 줄이 반짝이는 시간 (파이썬 SHOP_FLASH_MS) */
const FLASH_MS = 350

export class ShopTab implements TabDef {
  readonly id = 'shop'
  readonly label = '상점'
  readonly icon = '🛒'
  private readonly list = h('div', { class: 'shop-list' })
  private readonly segs: Segments<string>
  private tab = 0
  private sig = ''
  private flash: string | null = null

  constructor(private readonly app: App) {
    this.segs = new Segments(
      SHOP_TABS.map((name, i) => [String(i), name] as const),
      '0',
      (id) => {
        this.tab = Number(id)
        this.list.scrollTop = 0
        this.render(true)
      },
      'shop-tabs fit',
    )
  }

  build(): HTMLElement {
    return h(
      'div',
      { class: 'page shop' },
      h('div', { class: 'page-head' }, this.segs.el),
      this.list,
    )
  }

  update(kinds: ReadonlySet<Refresh>): void {
    if (kinds.has('all') || kinds.has('money') || kinds.has('look') || kinds.has('animals') || kinds.has('rates')) this.render(false)
  }

  private render(force: boolean): void {
    const g = this.app.game
    const items = shopRows(g, this.app.tables, this.tab)
    const sig = JSON.stringify([this.tab, items, g.farm.coins, g.gems])
    if (!force && sig === this.sig) return
    this.sig = sig
    this.list.textContent = ''
    for (const it of items) this.list.append(this.entry(it))
    if (!items.length) this.list.append(h('p', { class: 'muted center', text: '살 수 있는 것이 없어요.' }))
  }

  private entry(e: TabEntry): HTMLElement {
    if (e[0] === 'sub') return h('h3', { class: 'list-sub', text: e[1] })
    const r = e[1]
    const key = JSON.stringify(r.key)
    const row = h('div', { class: 'shop-row' }, this.pic(r), this.mid(r), this.right(r))
    if (this.flash === key) {
      this.flash = null
      row.classList.add('flash')
      setTimeout(() => row.classList.remove('flash'), FLASH_MS)
    }
    return row
  }

  private pic(r: ShopItem): HTMLElement | null {
    if (r.crop) {
      const src = this.app.tables.cropFile(r.crop, 3)
      return src ? h('img', { class: 'shop-pic', src, alt: '' }) : h('span', { class: 'shop-pic' })
    }
    if (r.swatch) return h('span', { class: 'swatch' }, ...r.swatch.map((c) => h('i', { style: `background:${c}` })))
    return null
  }

  private mid(r: ShopItem): HTMLElement {
    const name = h('strong', { class: 'shop-name', text: r.name })
    if (r.sample) {
      // 글꼴 견본: 그 글꼴로 쓴 이름 (파일은 불러오는 대로)
      const look = fontLook(this.app.tables, r.sample)
      name.style.fontFamily = look.family
      void loadFont(this.app.tables, r.sample)
    }
    return h('div', { class: 'shop-mid' }, name, h('span', { class: 'shop-desc', text: r.desc }))
  }

  private right(r: ShopItem): HTMLElement {
    const box = h('div', { class: 'shop-right' })
    if (r.note) {
      box.append(h('span', { class: 'shop-note', text: r.note }))
    } else if (r.btn) {
      box.append(h('button', { class: 'btn small', type: 'button', text: r.btn, onclick: () => this.equip(r) }))
    } else if (r.price !== null) {
      if (r.tag) box.append(h('span', { class: 'shop-note', text: r.tag }))
      box.append(money(r.cur, commas(r.price), 'price'))
      if (r.can_buy) {
        box.append(h('button', { class: 'btn primary small', type: 'button', text: '구매', onclick: () => this.buy(r) }))
      } else {
        const have = r.cur === 'coin' ? this.app.game.farm.coins : this.app.game.gems
        box.append(money(r.cur, `${commas(Math.max(0, r.price - have))} 부족`, 'lack'))
      }
    }
    return box
  }

  /** 구매 버튼 (파이썬 press_buy + Controller.buy: 스킨·글꼴은 사면 바로 적용) */
  private buy(r: ShopItem): void {
    const g = this.app.game
    const arg = r.arg
    this.flash = JSON.stringify(r.key)
    const ok = this.app.act(`buy_${r.act}`, () => {
      if (r.act === 'lboost') return g.buyLevelBoost(Number(arg)) === 'ok'
      if (r.act === 'slot') return g.buySlot()
      if (r.act === 'walk_slot') return g.buyWalkSlot()
      const id = arg === null ? null : String(arg)
      if (!g.buy(r.act, id)) return false
      if (r.act === 'skin' && id) g.selectSkin(id)
      if (r.act === 'font' && id) g.selectFont(id)
      return true
    })
    if (ok) this.app.toast(`${r.name} 샀어요`)
    else {
      this.flash = null
      this.render(true) // 못 샀으면(그 사이 값이 바뀜, 같이 치는 중) 지금 상태로
    }
  }

  /** 산 스킨·글꼴 적용 */
  private equip(r: ShopItem): void {
    const id = String(r.arg)
    const g = this.app.game
    this.app.act(r.act === 'equip_font' ? 'font' : 'skin', () => (r.act === 'equip_font' ? g.selectFont(id) : g.selectSkin(id)) === true)
  }
}
