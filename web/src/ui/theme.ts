// 고른 스킨·글꼴을 화면에 입히기 (파이썬 ui/theme/style.py, skinart.py, ui/main/backdrop.py 의 웹판).
//  - 스킨 색: 스킨의 colors(BG, PANEL, LINE, TEXT, SUB, GOLD, HOT, HOT_HOVER, ON_HOT)를 CSS 변수 --BG 등으로.
//  - 배경: 고른 스킨의 미니 시트(216x216 배수, 프레임을 가로로 이어 붙이고 길면 여러 줄)를 터치 영역에 4프레임/초로 (1008x400 기본 화면 시트는 폰 세로에
//    맞지 않아 쓰지 않음). 프레임 자리는 시트 크기로 셈(sheet_grid), 칸에 맞출 때는 가운데 기준으로 자름(cover_rect). 없으면 단색.
//  - 글꼴: 글꼴 파일이 있으면 FontFace 로 등록해 씀. 파일이 없는 시스템 글꼴(기본 '맑은 고딕' 등)은 폰에 없을 수 있어 기본 글꼴 순서로.
//    불러오지 못한 글꼴은 tables.setFontOk(id, false) (상점에서 팔지 않음).
import type { ContentTables, FontData, SkinData } from '../core/content'
import { DEFAULTS } from '../core/data'
import { roundHalfEven } from '../core/fmt'

/** 배경 애니메이션 초당 프레임 수 (파이썬 ui/theme/consts.py BG_FPS) */
export const BG_FPS = 4
/** 미니 시트 한 프레임의 한 변 (파이썬 core/content.py MINI_W = MINI_H) */
export const MINI_SIZE = 216
/** 기본 글꼴 순서 (파이썬 기본 '맑은 고딕' 이 없는 폰을 위해 뒤에 더 둠) */
export const BASE_FONTS = '"Malgun Gothic", "Apple SD Gothic Neo", "Noto Sans KR", system-ui, sans-serif'

// ---------- 스킨 색 ----------
/** 쓸 스킨 (표에 없으면 기본 스킨: 가진 것이어도 서버 콘텐츠를 아직 못 받았으면 화면만 기본 모양, 파이썬 fix_looks 와 같음) */
export function skinOf(tables: ContentTables, id: string): { id: string; data: SkinData } {
  const s = tables.get('skin', id) ?? tables.get('skin', DEFAULTS.DEFAULT_SKIN) ?? tables.items('skin')[0]
  return { id: s.id, data: s.data }
}

/** 스킨 색을 CSS 변수로 (--BG, --PANEL, ...) */
export function applySkinColors(el: HTMLElement, tables: ContentTables, id: string): void {
  const { data } = skinOf(tables, id)
  for (const [k, v] of Object.entries(data.colors)) el.style.setProperty(`--${k}`, v)
}

// ---------- 배경 시트 ----------
/** 미니 시트(w x h)의 [한 줄 프레임 수, 줄 수] (파이썬 core/content.py sheet_grid, 반올림은 짝수 쪽).
 *  가로·세로가 모두 프레임 크기의 배수면 여러 줄, 그 밖에는 한 줄로 보고 비율로 셈 */
export function sheetGrid(w: number, h: number, size: number = MINI_SIZE): [number, number] {
  if (w <= 0 || h <= 0) return [1, 1]
  if (h > size && w % size === 0 && h % size === 0) return [w / size, h / size]
  return [Math.max(1, roundHalfEven(w / h)), 1]
}

/** 프레임(fw x fh)에서 목표(tw x th) 비율이 되도록 가운데 기준으로 잘라 낸 영역 [x, y, 너비, 높이] (파이썬 skinart.cover_rect) */
export function coverRect(fw: number, fh: number, tw: number, th: number): [number, number, number, number] {
  if (fw <= 0 || fh <= 0 || tw <= 0 || th <= 0) return [0, 0, Math.max(fw, 0), Math.max(fh, 0)]
  if (fw * th >= fh * tw) {
    const w = Math.max(1, Math.min(fw, roundHalfEven((fh * tw) / th)))
    return [Math.floor((fw - w) / 2), 0, w, fh]
  }
  const h = Math.max(1, Math.min(fh, roundHalfEven((fw * th) / tw)))
  return [0, Math.floor((fh - h) / 2), fw, h]
}

/** 터치 영역 배경: 캔버스에 미니 시트를 한 프레임씩 그림. 화면이 숨겨지면 멈춤 */
export class Backdrop {
  private img: HTMLImageElement | null = null
  private url: string | null = null
  private grid: [number, number] = [1, 1]
  private frames = 1
  private index = 0
  private timer: ReturnType<typeof setInterval> | null = null

  constructor(readonly canvas: HTMLCanvasElement) {}

  /** 시트 주소를 바꿈 (null 이면 단색) */
  setSheet(url: string | null): void {
    if (url === this.url) return
    this.url = url
    this.img = null
    this.index = 0
    this.draw()
    this.sync()
    if (url === null) return
    const img = new Image()
    img.crossOrigin = 'anonymous'
    img.decoding = 'async'
    img.onload = () => {
      if (this.url !== url) return
      this.img = img
      this.grid = sheetGrid(img.naturalWidth, img.naturalHeight)
      this.frames = this.grid[0] * this.grid[1]
      this.draw()
      this.sync()
    }
    img.onerror = () => {
      if (this.url === url) this.img = null
    }
    img.src = url
  }

  /** 움직일 때인지 다시 봄 (여러 프레임이고 화면이 보일 때만) */
  sync(): void {
    const run = this.img !== null && this.frames > 1 && document.visibilityState === 'visible' && this.canvas.isConnected
    if (run && this.timer === null) {
      this.timer = setInterval(() => {
        this.index = (this.index + 1) % this.frames
        this.draw()
      }, 1000 / BG_FPS)
    } else if (!run && this.timer !== null) {
      clearInterval(this.timer)
      this.timer = null
    }
  }

  /** 지금 프레임을 칸 크기에 맞춰 그림 (칸 크기가 바뀌어도 이것을 부름) */
  draw(): void {
    const c = this.canvas
    const ratio = Math.min(2, globalThis.devicePixelRatio || 1)
    const w = Math.max(1, Math.round(c.clientWidth * ratio))
    const h = Math.max(1, Math.round(c.clientHeight * ratio))
    if (c.width !== w || c.height !== h) {
      c.width = w
      c.height = h
    }
    const g = c.getContext('2d')
    if (!g) return
    g.clearRect(0, 0, w, h)
    const img = this.img
    if (!img) return
    const [cols, rows] = this.grid
    const fw = Math.floor(img.naturalWidth / cols)
    const fh = Math.floor(img.naturalHeight / rows)
    const fx = (this.index % cols) * fw
    const fy = Math.floor(this.index / cols) * fh
    const [x, y, cw, ch] = coverRect(fw, fh, w, h)
    g.imageSmoothingEnabled = false // 도트 그림이 흐려지지 않게
    g.drawImage(img, fx + x, fy + y, cw, ch, 0, 0, w, h)
  }

  stop(): void {
    if (this.timer !== null) clearInterval(this.timer)
    this.timer = null
  }
}

// ---------- 글꼴 ----------
export interface FontLook {
  /** CSS font-family (등록한 글꼴 + 기본 글꼴 순서) */
  family: string
  /** 글자 크기 배율 (파이썬 font_spec 의 scale) */
  scale: number
  bold: boolean
  /** 도트 글꼴 (또렷하게) */
  pixel: boolean
}

const registered = new Map<string, Promise<boolean>>() // 글꼴 파일 주소 -> 등록했는지

/** CSS 따옴표 글자 안에 넣을 수 있게 \ 와 " 를 이스케이프 (서버 글꼴 이름·주소는 관리자가 정한 글이라 그대로 넣지 않음) */
export function cssString(s: string): string {
  return `"${s.replace(/[\\"]/g, (c) => `\\${c}`).replace(/[\n\r\f]/g, ' ')}"`
}

function cssName(id: string): string {
  return `ssalmeok-font-${id.replace(/[^a-z0-9_]/gi, '_')}`
}

/** 글꼴 모양 (파일이 있는 글꼴은 등록한 이름을 앞에). 표에 없으면 기본 글꼴 */
export function fontLook(tables: ContentTables, id: string): FontLook {
  const f = tables.get('font', id) ?? tables.get('font', DEFAULTS.DEFAULT_FONT)
  const data: FontData | undefined = f?.data
  if (!f || !data) return { family: BASE_FONTS, scale: 1, bold: false, pixel: false }
  const file = f.files.font ?? null
  const head = file ? `${cssString(cssName(f.id))}, ` : data.family ? `${cssString(data.family)}, ` : ''
  return { family: head + BASE_FONTS, scale: data.scale || 1, bold: !!data.bold, pixel: data.pixel !== null }
}

/** 글꼴 파일을 등록합니다 (한 번만). 못 불러오면 그 글꼴을 쓸 수 없다고 표에 적음. 등록했으면 true */
export function loadFont(tables: ContentTables, id: string): Promise<boolean> {
  const f = tables.get('font', id)
  const url = f?.files.font ?? null
  if (!f || !url) return Promise.resolve(false)
  const key = `${id}|${url}`
  let p = registered.get(key)
  if (p === undefined) {
    const fonts = (globalThis.document as Document | undefined)?.fonts
    if (!fonts || typeof FontFace === 'undefined') return Promise.resolve(false)
    const face = new FontFace(cssName(id), `url(${cssString(url)})`)
    p = face.load().then(
      (loaded) => {
        fonts.add(loaded)
        tables.setFontOk(id, true)
        return true
      },
      () => {
        tables.setFontOk(id, false)
        return false
      },
    )
    registered.set(key, p)
  }
  return p
}

/** 고른 글꼴을 입힘 (글꼴 파일은 불러오는 대로 바뀜) */
export function applyFont(el: HTMLElement, tables: ContentTables, id: string): void {
  const look = fontLook(tables, id)
  el.style.setProperty('--font', look.family)
  el.style.setProperty('--font-scale', String(look.scale))
  el.style.setProperty('--font-weight', look.bold ? '700' : '400')
  el.classList.toggle('pixel-font', look.pixel)
  void loadFont(tables, id)
}
