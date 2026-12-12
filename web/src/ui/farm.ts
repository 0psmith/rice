// 농장 화면: 상단 바(레벨·진행 막대·코인·보석·배율·동기화 점·부스트), 바구니 막대(누르면 바구니 판, ui/basket.ts),
// 작물 카드(세로 목록, 손으로 수확하면 바구니로), 터치 영역(스킨 미니 시트 배경, 켜 둔 동물이 걸어 다님).
// 파이썬 ui/main/topbar.py, cards.py, mini.py, animals.py 의 자리입니다. 글자는 ui/view.ts 에서.
//  - 바구니가 꽉 차면 카드가 '꽉 참' 모양이 되고, 수확을 누르면 짧은 안내(FULL_NOTE)만 뜹니다 (파이썬 Controller.harvest 의 note).
//  - 터치: pointerdown 하나 = 키 입력 1번 (여러 손가락이면 손가락 수만큼). 두 번 눌러 확대·길게 눌러 메뉴는 막음 (touch-action, contextmenu).
//  - 보석은 늘 online.displayGems() (같이 치는 동안 보낸 흔들기 보석까지 보임). 보석을 누르면 이번 3시간 구간에 터치·흔들기로
//    받은 수 / 한도와 다시 차기까지 남은 시간을 잠깐 보여 줌 (gemLimitText, 이슈 #172).
import type { CropState } from '../core/farm'
import { gemPeriodLeftMs } from '../core/shake'
import { fmt } from '../core/fmt'
import type { Refresh } from '../app/session'
import { FULL_NOTE } from '../view/basketText'
import { type App, type TabDef, h } from './app'
import { BasketPanel } from './basket'
import { grantGems } from './shakeBand'
import { Backdrop } from './theme'
import { CARD_TEXT, LOCK, boostText, commas, cropCard, fullText, gemLimitText, levelProgress, ratesBadge, statusTip, syncDot } from './view'
import { AnimalArt, Walkers } from './walkers'

const COIN_IMG = 'res/images/coin_16px.png'
const GEM_IMG = 'res/images/gem_16px.png'
/** 한 번에 보일 '+1' 최대 수 (빠르게 두드려도 요소가 쌓이지 않게) */
const MAX_POPS = 12

/** 글자가 바뀐 때만 고침 */
function setText(el: HTMLElement, text: string): void {
  if (el.textContent !== text) el.textContent = text
}

// ---------- 상단 바 ----------
export class TopBar {
  readonly el: HTMLElement
  private readonly lvl = h('strong', { class: 'lvl' })
  private readonly bar = h('div', { class: 'lvl-bar-fill' })
  private readonly sub = h('span', { class: 'lvl-sub' })
  private readonly coins = h('span', { class: 'money-num' })
  private readonly gems = h('span', { class: 'money-num' })
  private readonly rates = h('button', { class: 'rates', type: 'button' })
  private readonly boosts = h('span', { class: 'boosts' })
  private readonly dot = h('button', { class: 'sync-dot', type: 'button', 'aria-label': '동기화 상태' })
  /** 보석 (누르면 이번 구간에 받은 보석·남은 시간 안내) */
  private readonly gemBtn = h('button', { class: 'money money-btn', type: 'button', 'aria-label': '보석, 누르면 받은 보석 한도 보기' }, h('img', { src: GEM_IMG, alt: '', class: 'icon' }), this.gems)
  private rateTip = ''

  constructor(private readonly app: App) {
    this.rates.addEventListener('click', () => app.toast(this.rateTip))
    this.dot.addEventListener('click', () => app.toast(this.dotTip()))
    this.gemBtn.addEventListener('click', () => app.toast(this.gemTip()))
    this.el = h(
      'header',
      { class: 'topbar' },
      h(
        'div',
        { class: 'top-row' },
        this.lvl,
        h('div', { class: 'lvl-bar' }, this.bar),
        h('span', { class: 'money' }, h('img', { src: COIN_IMG, alt: '코인', class: 'icon' }), this.coins),
        this.gemBtn,
        this.dot,
      ),
      h('div', { class: 'top-row small' }, this.sub, this.rates, this.boosts),
    )
  }

  private view() {
    const o = this.app.online
    return {
      status: o.status,
      loggedIn: o.user !== null,
      nickname: String(o.profile?.nickname ?? ''),
      needProfile: o.needProfile,
      helping: o.helping,
      otherName: o.otherName,
      helpers: o.helpers,
      serverVersion: o.serverVersion,
    }
  }

  /** 이번 구간에 터치·흔들기로 받은 보석과 한도가 다시 차기까지 남은 시간 (누른 순간의 값) */
  private gemTip(): string {
    return gemLimitText({
      tap: this.app.tapGems.periodClaimed(),
      shake: this.app.shake.ctl.schedule.periodClaimed(),
      leftMs: gemPeriodLeftMs(Date.now()),
    })
  }

  private dotTip(): string {
    return statusTip(this.view()) || '서버와 기록을 맞추지 않고 있어요'
  }

  update(kinds: ReadonlySet<Refresh>): void {
    const g = this.app.game
    const all = kinds.has('all')
    if (all || kinds.has('money') || kinds.has('rates')) {
      const [lv, sub, ratio] = levelProgress(g.exp)
      setText(this.lvl, `Lv. ${lv}`)
      setText(this.sub, sub)
      this.bar.style.width = `${(ratio * 100).toFixed(1)}%`
      setText(this.coins, fmt(g.farm.coins))
      this.coins.title = fullText(g.farm.coins, ' 코인')
      const gems = this.app.online.displayGems()
      setText(this.gems, fmt(gems))
      this.gems.title = fullText(gems, ' 보석')
      setText(this.boosts, [boostText(g, 'crop'), boostText(g, 'level')].filter(Boolean).join(' · '))
    }
    if (all || kinds.has('rates')) {
      const badge = ratesBadge(g.rates)
      this.rates.hidden = badge === null
      if (badge) {
        setText(this.rates, badge[0])
        this.rateTip = badge[1]
      }
    }
    if (all || kinds.has('online')) {
      const o = this.app.online
      const d = syncDot(o.status)
      this.dot.hidden = o.user === null
      this.dot.dataset.color = d.color
      this.dot.classList.toggle('ring', d.ring)
      this.dot.classList.toggle('faint', d.faint)
      this.dot.title = this.dotTip()
    }
  }
}

// ---------- 작물 카드 ----------
class CropCardView {
  readonly el: HTMLElement
  private readonly img = h('img', { class: 'crop-img', alt: '' })
  private readonly name = h('strong', { class: 'crop-name' })
  private readonly stage = h('span', { class: 'crop-stage' })
  private readonly info = h('span', { class: 'crop-info' })
  private readonly fill = h('div', { class: 'crop-bar-fill' })
  private readonly bar = h('div', { class: 'crop-bar' }, this.fill)
  private readonly btn = h('button', { class: 'btn primary harvest', type: 'button' })
  private readonly stop = h('span', { class: 'crop-stop', text: CARD_TEXT })
  private src = ''

  constructor(
    readonly id: string,
    onHarvest: (id: string) => void,
  ) {
    this.btn.addEventListener('click', () => onHarvest(this.id))
    this.el = h(
      'div',
      { class: 'crop-card' },
      this.img,
      h('div', { class: 'crop-main' }, h('div', { class: 'crop-head' }, this.name, this.info), h('div', { class: 'crop-line' }, this.stage, this.stop), this.bar),
      this.btn,
    )
  }

  update(app: App, st: CropState): void {
    const c = cropCard(app.game, st)
    setText(this.name, c.name)
    setText(this.info, c.info)
    this.info.title = c.tip
    setText(this.stage, c.stage)
    const src = c.img ?? ''
    if (src !== this.src) {
      this.src = src
      if (src) this.img.src = src
      else this.img.removeAttribute('src')
    }
    this.fill.style.width = `${c.ripe ? 100 : c.pct}%`
    this.el.classList.toggle('ripe', c.ripe)
    this.btn.hidden = !c.ripe
    this.bar.hidden = c.ripe
    setText(this.btn, c.button)
    this.btn.title = c.buttonTip
    this.el.classList.toggle('full', c.ripe && c.full)
    this.el.classList.toggle('stopped', app.game.suspect)
  }
}

// ---------- 농장 탭 ----------
export class FarmTab implements TabDef {
  readonly id = 'farm'
  readonly label = '농장'
  readonly icon = '🌾'
  private el: HTMLElement | null = null
  private readonly list = h('div', { class: 'crop-list' })
  private readonly cards = new Map<string, CropCardView>()
  private order = ''
  private readonly touch = h('div', { class: 'touch' })
  private readonly canvas = h('canvas', { class: 'backdrop' })
  private readonly total = h('strong', { class: 'touch-total' })
  private readonly lock = h('span', { class: 'touch-lock', text: LOCK })
  private readonly cps = h('span', { class: 'touch-cps' })
  private readonly walkBox = h('div', { class: 'walkers' })
  private readonly pops = h('div', { class: 'pops' })
  private readonly backdrop = new Backdrop(this.canvas)
  private readonly art: AnimalArt
  private readonly walkers: Walkers
  private readonly basket: BasketPanel
  private animals = ''
  private raf = 0
  private last = 0
  private shown = false

  constructor(private readonly app: App) {
    this.basket = new BasketPanel(app)
    this.art = new AnimalArt(() => app.game.animals)
    this.walkers = new Walkers(this.walkBox, this.art)
    this.art.onLoad = () => {
      this.walkers.resync()
      this.loop()
    }
  }

  build(): HTMLElement {
    const t = this.touch
    t.append(
      this.canvas,
      h('div', { class: 'touch-center' }, h('div', { class: 'touch-num' }, this.total, this.lock), h('span', { class: 'touch-hint', text: '여기를 톡톡 눌러요' }), this.cps),
      this.walkBox,
      this.pops,
    )
    t.addEventListener('pointerdown', (e) => this.onPointer(e))
    t.addEventListener('contextmenu', (e) => e.preventDefault())
    new ResizeObserver(() => this.backdrop.draw()).observe(t)
    document.addEventListener('visibilitychange', () => {
      this.backdrop.sync()
      this.loop()
    })
    this.el = h('div', { class: 'farm' }, this.basket.bar, this.list, t, this.basket.sheet)
    return this.el
  }

  show(): void {
    this.shown = true
    this.backdrop.sync()
    this.loop()
  }

  hide(): void {
    this.shown = false
    this.backdrop.stop()
  }

  private onPointer(e: PointerEvent): void {
    if (e.pointerType === 'mouse' && e.button !== 0) return
    const n = this.app.session.press()
    if (n <= 0) return
    // 센 터치만 쌓음 (입력을 못 받거나 매크로 의심이면 press 가 0). 채우면 보석 1개: 흔들어!와 같은 길로 농장에 넣음
    const gems = this.app.tapGems.add(n)
    if (gems > 0) grantGems(this.app, gems)
    this.pop(e, gems > 0 ? `+${gems} 💎` : '+1')
  }

  /** 누른 자리에 잠깐 '+1' (보석을 받으면 '+1 💎') */
  private pop(e: PointerEvent, text = '+1'): void {
    if (this.pops.childElementCount >= MAX_POPS) this.pops.firstElementChild?.remove()
    const r = this.touch.getBoundingClientRect()
    const p = h('span', { class: text === '+1' ? 'pop' : 'pop pop-gem', text })
    p.style.left = `${e.clientX - r.left}px`
    p.style.top = `${e.clientY - r.top}px`
    p.addEventListener('animationend', () => p.remove())
    this.pops.append(p)
  }

  update(kinds: ReadonlySet<Refresh>): void {
    const app = this.app
    const g = app.game
    const all = kinds.has('all')
    if (all || kinds.has('money') || kinds.has('rates') || kinds.has('suspect')) {
      const crops = g.fieldCrops() // 밭 작물만, 밭 순서 (이슈 #217)
      const order = crops.map((c) => c.id).join('|')
      if (order !== this.order) {
        this.order = order
        this.list.textContent = ''
        for (const st of crops) {
          let card = this.cards.get(st.id)
          if (!card) {
            card = new CropCardView(st.id, (id) => {
              if (app.session.harvest(id) === 'full') app.toast(FULL_NOTE)
            })
            this.cards.set(st.id, card)
          }
          this.list.append(card.el)
        }
      }
      for (const st of crops) this.cards.get(st.id)?.update(app, st)
      setText(this.total, commas(g.total)) // 터치 영역은 넓어서 줄이지 않고 다 보임
      this.total.title = fullText(g.total, '회')
      setText(this.cps, `초당 ${g.curCps}회 · 최고 ${g.best}회`)
      this.lock.hidden = !g.suspect
      this.touch.title = `지금까지 ${commas(g.total)}회`
    }
    this.basket.update(kinds)
    if (all || kinds.has('look')) this.backdrop.setSheet(app.tables.fileOf('skin', g.skinId(), 'mini'))
    if (all || kinds.has('animals')) {
      const key = `${g.farm.animal_on.join(',')}|${g.animals.length}`
      if (kinds.has('animals')) this.art.clear()
      if (key !== this.animals || kinds.has('animals')) {
        this.animals = key
        this.walkers.sync(g.farm.animal_on)
      }
    }
    this.loop()
  }

  /** 동물 걷기 (화면이 보이고 걷는 동물이 있을 때만 돌림) */
  private loop(): void {
    const run = this.shown && this.walkers.count > 0 && document.visibilityState === 'visible'
    if (!run || this.raf) return
    this.last = performance.now()
    const step = (now: number) => {
      this.raf = 0
      if (!(this.shown && this.walkers.count > 0 && document.visibilityState === 'visible')) return
      const dt = Math.min(0.2, Math.max(0, (now - this.last) / 1000))
      this.last = now
      const g = this.app.game
      g.updateCps()
      this.walkers.step(dt, g.idleSecs(), g.curCps)
      this.raf = requestAnimationFrame(step)
    }
    this.raf = requestAnimationFrame(step)
  }
}
