// 뽑기 탭: 1회·10연속 뽑기, 결과, 도감(화면 안 / 작업표시줄 동물 켜기), 중복 일괄 교환 (파이썬 ui/windows/gacha.py 의 폰판).
// 글자는 view/gachaText.ts (파이썬 view/gacha.py). 뽑기·켜기·교환은 모두 app.act (같이 치는 기기면 묻고 막음).
// 웹 화면에는 '화면 안' 동물만 걷지만, 같은 농장이라 '작업표시줄' 칸을 고르면 PC 에서 바뀝니다.
import type { Refresh } from '../app/session'
import { fmt } from '../core/fmt'
import type { PullResult } from '../core/game'
import type { App, TabDef } from './app'
import { h } from './app'
import { AnimalArt, paintFrame } from './walkers'
import { Segments, money, setText } from './widgets'
import {
  type DexCell,
  dexCells,
  dexHint,
  dexModes,
  exchangeButton,
  exchangeQuestion,
  multiCells,
  multiSummary,
  multiTip,
  pullInfo,
  resultLines,
  toggleMessage,
} from '../view/gachaText'

/** 도감·결과 칸의 동물 그림 크기 (px) */
const THUMB = 44

type Mode = 'in' | 'walk'

export class GachaTab implements TabDef {
  readonly id = 'gacha'
  readonly label = '뽑기'
  readonly icon = '🎁'
  private readonly art: AnimalArt
  private readonly odds = h('p', { class: 'gacha-odds' })
  private readonly got = h('span', { class: 'muted small' })
  private readonly gems = money('gem', '')
  private readonly one = h('button', { class: 'btn primary', type: 'button' })
  private readonly many = h('button', { class: 'btn primary', type: 'button' })
  private readonly tip = h('p', { class: 'muted small center' })
  private readonly result = h('div', { class: 'gacha-result' })
  private readonly modes: Segments<Mode>
  private readonly hint = h('p', { class: 'muted small' })
  private readonly exchange = h('button', { class: 'btn small', type: 'button' })
  private readonly exchangeWhy = h('p', { class: 'muted small' })
  private readonly dex = h('div', { class: 'dex' })
  private mode: Mode = 'in'
  private last: PullResult[] | null = null
  private dexSig = ''

  constructor(private readonly app: App) {
    this.art = new AnimalArt(() => app.game.animals)
    this.art.onLoad = () => this.paintThumbs()
    this.modes = new Segments<Mode>(
      [
        ['in', '화면 안'],
        ['walk', '작업표시줄'],
      ],
      'in',
      (m) => {
        this.mode = m
        this.renderDex(true)
      },
    )
    this.one.addEventListener('click', () => this.pull(1))
    this.many.addEventListener('click', () => this.pull(pullInfo(app.game).multi))
    this.exchange.addEventListener('click', () => void this.doExchange())
  }

  build(): HTMLElement {
    return h(
      'div',
      { class: 'page gacha scroll' },
      h(
        'section',
        { class: 'card gacha-card' },
        h('div', { class: 'gacha-top' }, h('strong', { text: '동물 뽑기' }), this.gems),
        this.odds,
        h('div', { class: 'gacha-buttons' }, this.one, this.many),
        this.tip,
        this.result,
      ),
      h(
        'section',
        { class: 'card' },
        h('div', { class: 'gacha-top' }, h('strong', { text: '도감' }), this.got),
        this.modes.el,
        this.hint,
        h('div', { class: 'dex-tools' }, this.exchange),
        this.exchangeWhy,
        this.dex,
      ),
    )
  }

  update(kinds: ReadonlySet<Refresh>): void {
    if (kinds.has('animals')) this.art.clear()
    if (!(kinds.has('all') || kinds.has('money') || kinds.has('animals') || kinds.has('rates'))) return
    const g = this.app.game
    const info = pullInfo(g)
    setText(this.gems.lastElementChild as HTMLElement, fmt(g.gems))
    setText(this.odds, info.odds)
    setText(this.got, `모은 동물 ${info.got} / ${info.total}`)
    setText(this.one, `1회 뽑기 · 보석 ${info.cost}`)
    this.one.disabled = !info.can
    setText(this.many, `${info.multi}연속 · 보석 ${info.multi_cost}`)
    this.many.disabled = !info.multi_can
    setText(this.tip, info.can ? multiTip(info) : `보석이 모자라요 (1회에 보석 ${info.cost}개가 있어야 해요)`)
    const ex = exchangeButton(g)
    setText(this.exchange, ex.text)
    this.exchange.disabled = !ex.enabled
    setText(this.exchangeWhy, ex.tip)
    this.exchangeWhy.hidden = !ex.tip
    this.renderDex(kinds.has('all') || kinds.has('animals'))
  }

  // ---------- 뽑기 ----------
  private pull(n: number): void {
    const g = this.app.game
    const got: { res: PullResult[] | null } = { res: null }
    this.app.act(n > 1 ? 'pull_many' : 'pull', () => {
      got.res = g.doPulls(n)
      return got.res !== null
    })
    if (got.res === null) return
    this.last = got.res
    this.renderResult()
  }

  private renderResult(): void {
    const res = this.last
    const box = this.result
    box.textContent = ''
    if (!res?.length) return
    const animals = this.app.game.animals
    if (res.length === 1) {
      const r = res[0]
      const lines = resultLines(animals, r)
      box.append(
        h(
          'div',
          { class: `pull-one${lines.new ? ' new' : ''}` },
          this.picture(r.kind, r.kind === 'animal' ? r.id : null, 64),
          h('div', {}, h('strong', { text: lines.title }), lines.sub ? h('p', { class: 'muted small', text: lines.sub }) : null),
        ),
      )
      return
    }
    const sum = multiSummary(animals, res)
    box.append(
      h('div', { class: 'pull-sum' }, h('strong', { text: sum.title }), h('p', { class: 'small', text: sum.line }), sum.total ? h('p', { class: 'muted small', text: sum.total }) : null),
      h(
        'div',
        { class: 'pull-grid' },
        ...multiCells(animals, res).map((c) =>
          h('div', { class: `pull-cell ${c.kind}${c.new ? ' new' : ''}` }, this.picture(c.kind, c.id, THUMB), h('span', { class: 'pull-name', text: c.name }), h('span', { class: 'pull-sub', text: c.sub })),
        ),
      ),
    )
    this.paintThumbs()
  }

  /** 결과·도감 칸의 그림: 동물은 그림(읽는 대로), 코인·보석은 그림 하나 */
  private picture(kind: string, id: string | null, size: number): HTMLElement {
    if (kind === 'coin') return h('img', { class: 'pull-icon', src: 'res/images/coin_16px.png', alt: '코인', style: `width:${size / 2}px;height:${size / 2}px` })
    if (kind === 'gem') return h('img', { class: 'pull-icon', src: 'res/images/gem_16px.png', alt: '보석', style: `width:${size / 2}px;height:${size / 2}px` })
    const box = h('span', { class: 'thumb', style: `width:${size}px;height:${size}px` }, h('span', { class: 'thumb-art' }))
    box.dataset.animal = id ?? ''
    box.dataset.size = String(size)
    return box
  }

  /** 아직 안 그린 동물 그림을 그림 (그림을 다 읽으면 다시 불림) */
  private paintThumbs(): void {
    for (const box of [...this.result.querySelectorAll<HTMLElement>('.thumb'), ...this.dex.querySelectorAll<HTMLElement>('.thumb')]) {
      if (box.dataset.painted) continue
      const id = box.dataset.animal ?? ''
      if (!id || !this.art.available(id)) continue
      const f = this.art.frames(id, 'idle', false)[0] ?? this.art.frames(id, 'walk', false)[0]
      if (!f) continue
      const size = Number(box.dataset.size) || THUMB
      const k = Math.min(1, size / Math.max(f.w, f.h))
      paintFrame(box.firstElementChild as HTMLElement, { ...f, w: f.w * k, h: f.h * k })
      box.dataset.painted = '1'
    }
  }

  // ---------- 도감 ----------
  private renderDex(force: boolean): void {
    const g = this.app.game
    const walk = this.mode === 'walk'
    const modes = dexModes(g.farm, g.animals)
    this.modes.label('in', `${modes[0][0]} ${modes[0][1]}/${modes[0][2]}`)
    this.modes.label('walk', `${modes[1][0]} ${modes[1][1]}/${modes[1][2]}`)
    setText(this.hint, dexHint(walk))
    const cells = dexCells(g.farm, g.animals, walk)
    const sig = JSON.stringify([walk, cells])
    if (!force && sig === this.dexSig) return
    this.dexSig = sig
    this.dex.textContent = ''
    for (const c of cells) this.dex.append(this.cell(c, walk))
    this.paintThumbs()
  }

  private cell(c: DexCell, walk: boolean): HTMLElement {
    const owned = c.n > 0
    const el = h(
      'button',
      { class: `dex-cell${owned ? '' : ' none'}${c.on ? ' on' : ''}`, type: 'button', 'aria-pressed': String(c.on), title: c.name },
      owned ? this.picture('animal', c.id, THUMB) : h('span', { class: 'thumb unknown', text: '?' }),
      h('span', { class: 'dex-name', text: owned ? c.name : '???' }),
      h('span', { class: 'dex-n', text: owned ? `x${c.n}` : '' }),
    )
    el.addEventListener('click', () => {
      if (!owned) {
        this.app.toast('아직 뽑지 못한 동물이에요')
        return
      }
      const got: { status: string | null } = { status: null }
      this.app.act('toggle_animal', () => {
        got.status = this.app.game.toggleAnimal(walk, c.id)
        return got.status === 'on' || got.status === 'off'
      })
      const msg = toggleMessage(got.status, walk)
      if (msg) this.app.toast(msg)
    })
    return el
  }

  private async doExchange(): Promise<void> {
    const q = exchangeQuestion(this.app.game)
    if (q === null) return
    const v = await this.app.modal({
      title: '중복 교환',
      text: q,
      buttons: [
        { label: '취소', value: null },
        { label: '바꾸기', value: 'ok', kind: 'primary' },
      ],
    })
    if (v !== 'ok') return
    const before = this.app.game.gems
    if (this.app.act('exchange', () => this.app.game.exchangeDups() > 0)) this.app.toast(`보석 ${this.app.game.gems - before}개를 받았어요`)
  }
}
