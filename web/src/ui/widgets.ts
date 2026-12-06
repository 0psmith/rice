// 여러 탭이 같이 쓰는 작은 화면 조각 (상점·뽑기·순위·설정): 고르기 줄, 코인·보석 숫자, 글자 바꾸기.
import { h } from './app'

export const COIN_IMG = 'res/images/coin_16px.png'
export const GEM_IMG = 'res/images/gem_16px.png'

/** 글자가 바뀐 때만 고침 */
export function setText(el: HTMLElement, text: string): void {
  if (el.textContent !== text) el.textContent = text
}

/** 코인·보석 그림 + 숫자 */
export function money(cur: 'coin' | 'gem', text: string, cls = ''): HTMLElement {
  return h(
    'span',
    { class: `money ${cls}`.trim() },
    h('img', { src: cur === 'coin' ? COIN_IMG : GEM_IMG, alt: cur === 'coin' ? '코인' : '보석', class: 'icon' }),
    h('span', { text }),
  )
}

/** 가로로 고르는 줄 (탭 안의 작은 탭). 고른 것은 .on */
export class Segments<T extends string> {
  readonly el: HTMLElement
  private readonly buttons = new Map<T, HTMLButtonElement>()

  constructor(
    items: readonly (readonly [T, string])[],
    private current: T,
    onPick: (id: T) => void,
    cls = '',
  ) {
    this.el = h('div', { class: `segs ${cls}`.trim(), role: 'tablist' })
    for (const [id, label] of items) {
      const b = h('button', { class: 'seg', type: 'button', role: 'tab', text: label })
      b.addEventListener('click', () => {
        if (id === this.current) return
        this.set(id)
        onPick(id)
      })
      this.buttons.set(id, b)
      this.el.append(b)
    }
    this.set(current)
  }

  get value(): T {
    return this.current
  }

  set(id: T): void {
    this.current = id
    for (const [k, b] of this.buttons) {
      b.classList.toggle('on', k === id)
      b.setAttribute('aria-selected', String(k === id))
    }
  }

  /** 버튼 글자 바꾸기 (켜 둔 수 같은 숫자) */
  label(id: T, text: string): void {
    const b = this.buttons.get(id)
    if (b) setText(b, text)
  }
}
