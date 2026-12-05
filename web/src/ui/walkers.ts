// 터치 영역 아래쪽을 걸어 다니는 동물 (켜 둔 동물 animal_on). 파이썬 ui/main/animals.py 의 AnimalAssets / AnimalStrip 웹판:
// 움직임은 ui/sprites.ts(파이썬 view/sprites.py 그대로), 그림은 여기서 읽어 div 의 배경으로 그립니다.
//  - 그림 찾기 (파이썬 sheet_path / gif_path 와 같은 순서): 서버 펫이면 서버 그림(시트, 없으면 GIF), 아니면 내장 <id>_sheet.png,
//    없으면 <id>_<상태>_32px.gif, 그것도 없으면 다른 크기 GIF. 내장 폴더의 파일 목록은 빌드가 알려 줌(virtual:ssalmeok-animal-files).
//  - 시트는 cutPlan 으로 자르고(빈 칸은 투명한지 캔버스로 봄), 크기는 fitPlan (도트가 흐려지지 않게 정수 배).
//  - GIF 는 브라우저가 알아서 움직이므로 프레임 하나로 봄 (프레임 간격은 기본값, 위치만 바뀜).
import animalFiles from 'virtual:ssalmeok-animal-files'
import type { Animal } from '../core/animals'
import { ANIMAL_DISPLAY, type Motion, SHEET_FPS, SHEET_ROWS, type Sprite, cutPlan, fitPlan, newSprite, stepSprites } from './sprites'

/** 그릴 프레임 하나 (같은 프레임은 늘 같은 객체라 바뀌었는지 === 로 봄) */
export interface Frame {
  url: string
  /** 시트 안의 자리와 크기 (원본 픽셀) */
  sx: number
  sy: number
  sw: number
  sh: number
  /** 시트 전체 크기 (원본 픽셀) */
  sheetW: number
  sheetH: number
  /** 화면 크기 */
  w: number
  h: number
  flip: boolean
}

interface Loaded {
  frames: Record<Motion, Frame[]>
  flipped: Record<Motion, Frame[]>
  /** 시트면 상태별 프레임 간격(초), GIF 면 null (기본 간격) */
  period: Record<Motion, number> | null
}

/** 내장 그림 주소 (res/ 는 vite.config.ts 가 resources/ 를 보여 주는 곳) */
function builtinUrl(id: string, file: string): string {
  return `res/animals/${encodeURIComponent(id)}/${encodeURIComponent(file)}`
}

function loadImage(url: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const img = new Image()
    img.crossOrigin = 'anonymous'
    img.decoding = 'async'
    img.onload = () => resolve(img)
    img.onerror = () => reject(new Error(`그림을 못 읽음: ${url}`))
    img.src = url
  })
}

function fit(sw: number, sh: number): [number, number] {
  const p = fitPlan(sw, sh, ANIMAL_DISPLAY)
  return p[0] === 'zoom' ? [sw * p[1], sh * p[1]] : [p[1], p[2]]
}

/** 동물 그림 저장소. 한 번 읽은 것은 다시 읽지 않고, 다 읽으면 onLoad 로 알림 */
export class AnimalArt {
  private readonly loaded = new Map<string, Loaded | null>()
  private readonly loading = new Set<string>()
  onLoad: () => void = () => {}

  constructor(private readonly animals: () => readonly Animal[]) {}

  private info(id: string): Animal | undefined {
    return this.animals().find((a) => a.id === id)
  }

  /** 동물 목록이 바뀌었으면(서버 펫) 읽어 둔 것을 잊음 */
  clear(): void {
    this.loaded.clear()
  }

  /** 그림이 있는 동물인지 (아직 읽는 중이면 false, 다 읽으면 onLoad) */
  available(id: string): boolean {
    const l = this.get(id)
    return l !== null && (l.frames.walk.length > 0 || l.frames.idle.length > 0)
  }

  frames(id: string, state: Motion, flip: boolean): readonly Frame[] {
    const l = this.get(id)
    if (!l) return []
    return flip ? l.flipped[state] : l.frames[state]
  }

  period(id: string, state: Motion): number | null {
    const l = this.get(id)
    return l?.period ? l.period[state] : null
  }

  private get(id: string): Loaded | null {
    if (this.loaded.has(id)) return this.loaded.get(id) ?? null
    if (!this.loading.has(id)) {
      this.loading.add(id)
      this.load(id).then(
        (l) => {
          this.loading.delete(id)
          this.loaded.set(id, l)
          this.onLoad()
        },
        () => {
          this.loading.delete(id)
          this.loaded.set(id, null)
        },
      )
    }
    return null
  }

  private async load(id: string): Promise<Loaded | null> {
    const a = this.info(id)
    const server = a?.files && typeof a.files === 'object' ? a.files : null
    let sheet: string | null = null
    const gifs: Partial<Record<Motion, string>> = {}
    if (server) {
      sheet = server.sheet ?? null
      for (const m of SHEET_ROWS) if (server[m]) gifs[m] = server[m]
    } else {
      const files = animalFiles[id] ?? []
      if (files.includes(`${id}_sheet.png`)) sheet = builtinUrl(id, `${id}_sheet.png`)
      for (const m of SHEET_ROWS) {
        const exact = `${id}_${m}_32px.gif`
        const any = files.filter((f) => f.startsWith(`${id}_${m}_`) && /_\d+px\.gif$/i.test(f)).sort()[0]
        const pick = files.includes(exact) ? exact : any
        if (pick) gifs[m] = builtinUrl(id, pick)
      }
    }
    if (sheet) {
      try {
        const got = await this.cutSheet(id, sheet, a)
        if (got) return got
      } catch {
        // 시트를 못 읽으면 GIF 로
      }
    }
    return this.loadGifs(gifs)
  }

  private async cutSheet(id: string, url: string, a: Animal | undefined): Promise<Loaded | null> {
    const img = await loadImage(url)
    const W = img.naturalWidth
    const H = img.naturalHeight
    let data: Uint8ClampedArray | null = null
    const pixels = () => {
      if (data === null) {
        const c = document.createElement('canvas')
        c.width = W
        c.height = H
        const g = c.getContext('2d', { willReadFrequently: true })
        if (!g) return null
        g.drawImage(img, 0, 0)
        data = g.getImageData(0, 0, W, H).data
      }
      return data
    }
    // 칸의 모든 점이 투명하면 빈 칸 (파이썬 cut_sheet 의 is_empty)
    const isEmpty = (x0: number, y0: number, fs: number) => {
      const d = pixels()
      if (d === null) return false
      for (let y = y0; y < y0 + fs; y++) for (let x = x0; x < x0 + fs; x++) if (d[(y * W + x) * 4 + 3]) return false
      return true
    }
    const want = (a?.frames ?? {}) as Record<string, unknown>
    const plan = cutPlan(W, H, want, isEmpty)
    if (plan === null) return null
    const [fs, cells] = plan
    const [w, h] = fit(fs, fs)
    const make = (flip: boolean) =>
      Object.fromEntries(
        SHEET_ROWS.map((m) => [m, cells[m].map(([sx, sy]) => ({ url, sx, sy, sw: fs, sh: fs, sheetW: W, sheetH: H, w, h, flip }))]),
      ) as Record<Motion, Frame[]>
    const fps: Record<Motion, number> = { ...SHEET_FPS }
    for (const [k, v] of Object.entries(a?.fps ?? {})) if ((SHEET_ROWS as readonly string[]).includes(k)) fps[k as Motion] = Number(v)
    const period = Object.fromEntries(SHEET_ROWS.map((m) => [m, 1.0 / Math.max(fps[m] || 8, 0.5)])) as Record<Motion, number>
    return { frames: make(false), flipped: make(true), period }
  }

  private async loadGifs(gifs: Partial<Record<Motion, string>>): Promise<Loaded | null> {
    const frames = { walk: [], idle: [], rest: [] } as Record<Motion, Frame[]>
    const flipped = { walk: [], idle: [], rest: [] } as Record<Motion, Frame[]>
    let any = false
    for (const m of SHEET_ROWS) {
      const url = gifs[m]
      if (!url) continue
      try {
        const img = await loadImage(url)
        const [w, h] = fit(img.naturalWidth, img.naturalHeight)
        const base = { url, sx: 0, sy: 0, sw: img.naturalWidth, sh: img.naturalHeight, sheetW: img.naturalWidth, sheetH: img.naturalHeight, w, h }
        frames[m] = [{ ...base, flip: false }]
        flipped[m] = [{ ...base, flip: true }]
        any = true
      } catch {
        // 그 상태만 없음
      }
    }
    return any ? { frames, flipped, period: null } : null
  }
}

/** 프레임 하나를 div 에 그림 (배경 그림의 그 칸만 보이게) */
export function paintFrame(el: HTMLElement, f: Frame): void {
  const kx = f.w / f.sw
  const ky = f.h / f.sh
  el.style.width = `${f.w}px`
  el.style.height = `${f.h}px`
  el.style.backgroundImage = `url("${f.url}")`
  el.style.backgroundSize = `${f.sheetW * kx}px ${f.sheetH * ky}px`
  el.style.backgroundPosition = `${-f.sx * kx}px ${-f.sy * ky}px`
}

/** 켜 둔 동물들이 칸 아래쪽을 걸어 다님 (파이썬 AnimalStrip) */
export class Walkers {
  private readonly sprites = new Map<string, Sprite<Frame>>()
  private readonly els = new Map<string, HTMLElement>()
  private want: string[] = []

  constructor(
    readonly box: HTMLElement,
    readonly art: AnimalArt,
  ) {}

  /** 켜 둔 동물 목록에 맞춥니다 (그림이 없는 동물은 빼고, 그림을 다 읽으면 다시 부름) */
  sync(ids: readonly string[]): void {
    this.want = [...ids]
    const want = ids.filter((id) => this.art.available(id))
    for (const id of [...this.sprites.keys()]) {
      if (!want.includes(id)) {
        this.sprites.delete(id)
        this.els.get(id)?.remove()
        this.els.delete(id)
      }
    }
    for (const id of want) {
      if (!this.sprites.has(id)) {
        this.sprites.set(id, newSprite<Frame>())
        const el = document.createElement('div')
        el.className = 'walker'
        this.box.appendChild(el)
        this.els.set(id, el)
      }
    }
  }

  /** 그림을 새로 읽었을 때 다시 맞춤 */
  resync(): void {
    this.sync(this.want)
  }

  get count(): number {
    return this.sprites.size
  }

  /** dt 초만큼 움직임 (idleFor: 마지막 입력 뒤 지난 초, cps: 초당 입력) */
  step(dt: number, idleFor: number, cps: number): void {
    if (!this.sprites.size) return
    const W = this.box.clientWidth
    const changed = stepSprites(
      this.sprites,
      W,
      dt,
      idleFor,
      cps,
      (id, state, flip) => this.art.frames(id, state, flip),
      (id, state) => this.art.period(id, state),
    )
    if (!changed) return
    for (const [id, sp] of this.sprites) {
      const el = this.els.get(id)
      if (!el || sp.img === null || sp.x === null) continue
      if (el.dataset.frame !== `${sp.img.url}|${sp.img.sx}|${sp.img.sy}`) {
        paintFrame(el, sp.img)
        el.dataset.frame = `${sp.img.url}|${sp.img.sx}|${sp.img.sy}`
      }
      el.style.transform = `translateX(${Math.trunc(sp.x)}px)${sp.img.flip ? ' scaleX(-1)' : ''}`
    }
  }
}
