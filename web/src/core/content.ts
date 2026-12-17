// 서버 콘텐츠(스킨·효과·글꼴·작물) 규칙: 정보 검사, 내장 + 서버 합치기, 예약 적용(prev), 지금 쓰는 표(ContentTables).
// 파이썬 core/content.py 와 net/content.py(행 읽기, ContentCache.items(now) / next_change(now))를 옮긴 것이라
// 같은 입력은 같은 결과가 나와야 합니다. 숫자·규칙(범위, 칸, 정규식)은 파이썬에서 뽑은 game-data.json 에서만 읽습니다 (data.ts).
// 화면(DOM)도 서버 통신도 모릅니다: 서버에서 받은 행을 넣으면 쓸 표를 돌려줍니다.
//
// 파이썬과 다른 점:
//  - 전역 표 대신 ContentTables 객체를 앱이 하나 들고 있습니다 (Game 이 생성자로 받음). 표를 '그 자리에서' 바꿔 끼우지 않고
//    표 안의 항목을 새로 만듭니다 (generation 이 오르면 그림 캐시 같은 것이 다시 읽음).
//  - 그림·글꼴 파일은 파일 경로가 아니라 주소입니다. 내장은 res/<resources/ 기준 상대 경로>,
//    서버 것은 ${서버 주소}/storage/v1/object/public/content/<경로>?v=<지문 앞 8자(없으면 rev)>. 파일이 정말 있는지는 보지 않습니다.
//  - 글꼴: 파이썬은 파일이 있는 글꼴을 화면(Qt)이 등록해 봐야 쓸 수 있다고(ok) 봅니다. 웹은 파일이 있든 없든(시스템 글꼴)
//    쓸 수 있다고 보고, 글꼴 파일을 불러오지 못했을 때만 setFontOk(id, false) 로 끕니다 (fontOk).
//  - merge 의 '숨길 수 있는지'는 지금 표를 보지 않고 내장 + 들어온 값만 봅니다 (파이썬은 바꿔 끼우기 전 표도 봐서
//    같은 입력으로 두 번 합치면 결과가 달라질 수 있었음). 표를 아는 판단은 ContentTables.hideError.
//  - 서버 캐시 색인(index.json)이 없습니다: 서버 목록에서 사라진 항목을 숨김으로 남기는 'gone' 이 없고(서버는 지우지 않고 숨기기만 함),
//    '받다가 실패한 항목은 예전 것 그대로' 대신 규칙에 맞지 않는 항목은 그냥 없는 것으로 칩니다.
//  - 관리 창용 규칙(id 를 주고 하는 validate 의 이름 겹침 검사, 파일 머리 검사 check_file/sniff)은 웹에 편집기가 없어 옮기지 않았습니다.
import { BUNDLED, CONTENT, CROPS, DATA, DEFAULTS, SERVER } from './data'
import { type Dict, ID_RE, dget, isDict, pyInt, pyRegex, pyStrip, pyTruthy } from './farm'
import { parseTime } from './time'

export type Kind = 'skin' | 'effect' | 'font' | 'crop'

export interface SkinData {
  name: string
  price: number
  /** 기간제(RENT_DAYS 일) 값 (이슈 #159). 0 이면 기간제로 팔지 않음, 없으면 RENT_PRICE (validate 를 거친 값에는 늘 있음) */
  rent_price?: number
  colors: Record<string, string>
}
export interface EffectData {
  name: string
  price: number
  /** 기간제(RENT_DAYS 일) 값 (이슈 #159). 0 이면 기간제로 팔지 않음, 없으면 RENT_PRICE (validate 를 거친 값에는 늘 있음) */
  rent_price?: number
  fps: number
  group: string
}
export interface FontData {
  name: string
  price: number
  family: string
  pixel: number | null
  scale: number
  bold: boolean
}
export interface CropData {
  name: string
  unlock: number
  price: number
  steps: number[]
  levels: number[][]
}
export interface DataOf {
  skin: SkinData
  effect: EffectData
  font: FontData
  crop: CropData
}
export type ContentData = DataOf[Kind]

/** 지금 쓰는 표의 항목 하나 (내장·서버 공통). files: 그림 칸 -> 주소(없으면 null) */
export interface ContentItem<D = ContentData> {
  id: string
  data: D
  hidden: boolean
  server: boolean
  rev: number
  files: Record<string, string | null>
}
export type ItemOf<K extends Kind> = ContentItem<DataOf[K]>

/** 작물 항목을 이름·가격·해금·레벨표가 맨 위에 있는 모양으로 편 것 (farm.ts 의 CropLike, 파이썬 CROPS 의 항목과 같은 모양) */
export interface CropEntry extends CropData {
  id: string
  hidden: boolean
  server: boolean
  rev: number
  files: Record<string, string | null>
}

/** 서버 항목: 한 시점에 쓸 모습 하나 (파이썬 apply_server 의 인자). files: 그림 칸 -> 주소 */
export interface ServerItem {
  kind: Kind
  id: string
  data: Dict
  files: Record<string, string>
  status: string
  sort: number
  rev: number
}

export interface ServerFile {
  path: string
  sha: string | null
  w: number
  h: number
  bytes: number
}
/** 서버 행의 '보이는 칸 묶음' (지금 모습과 prev 가 같은 모양) */
export interface Look {
  data: Dict
  files: Record<string, ServerFile>
  status: string
  sort: number
}
/** 서버 content 행 하나를 정리한 것 (파이썬 net/content.py parse_row). at: 적용 시각(없으면 예전 서버), prev: 그 전까지 쓸 모습 */
export interface ParsedRow extends Look {
  kind: Kind
  id: string
  rev: number
  updatedAt: unknown
  at: Date | null
  prev: Look | null
}

// ---------- 규칙 (game-data.json 에서) ----------

// 웹이 쓰는 종류만 (파이썬의 테두리 'frame' 은 웹이 그리지 않으므로 서버 행을 읽지 않고 건너뜀, 이슈 #222)
const KINDS: Kind[] = ['skin', 'effect', 'font', 'crop']
const KIND_NAMES: Record<Kind, string> = { skin: '스킨', effect: '효과', font: '글꼴', crop: '작물' }
const SLOTS = CONTENT.SLOTS as Record<Kind, readonly string[]>
const REQUIRED = CONTENT.REQUIRED as Record<Kind, readonly string[]>
export const ACTIVE = CONTENT.ACTIVE
export const HIDDEN = CONTENT.HIDDEN
const FILE_RE = pyRegex(CONTENT.FILE_RE)
const COLOR_RE = pyRegex(CONTENT.COLOR_RE)
const LEVEL_COUNT = DATA.levels.length // 작물 해금 레벨의 위쪽 끝
const STAGE_SLOTS = CONTENT.STAGE_SLOTS
const RES = 'res/' // 빌드한 사이트에서 resources/ 가 놓이는 자리 (vite.config.ts 가 dist/res/ 로 복사)
const SPROUT_URL = RES + CONTENT.SPROUT_FILE
/** 숨길 수 없고 가격이 0 인 기본 스킨·글꼴 */
const PROTECTED: readonly (readonly [Kind, string])[] = [
  ['skin', DEFAULTS.DEFAULT_SKIN],
  ['font', DEFAULTS.DEFAULT_FONT],
]

function isKind(v: unknown): v is Kind {
  return typeof v === 'string' && (KINDS as string[]).includes(v)
}
function isProtected(kind: Kind, id: string): boolean {
  return PROTECTED.some(([k, i]) => k === kind && i === id)
}

// ---------- 작은 도우미 ----------

/** 파이썬 _int: 정수 (정수 값인 실수도). 참/거짓·NaN·무한대·글자는 null */
function intOf(v: unknown): number | null {
  return typeof v === 'number' && Number.isInteger(v) ? v + 0 : null
}
/** 파이썬 _num: 유한한 숫자 (참/거짓·글자는 null) */
function numOf(v: unknown): number | null {
  return typeof v === 'number' && Number.isFinite(v) ? v : null
}
/** 파이썬 len(str): 글자(코드 포인트) 수 */
function len(s: string): number {
  return [...s].length
}
/** 파이썬 int(v or 0): 안 되면 null */
function pyIntOrZero(v: unknown): number | null {
  return pyInt(pyTruthy(v) ? v : 0)
}

// ---------- 정보 검사 ----------

function checkName(v: unknown, limit: number, errors: string[], what = '이름'): string {
  const s = typeof v === 'string' ? pyStrip(v) : ''
  if (!s) errors.push(`${what}을 적어 주세요`)
  else if (len(s) > limit) errors.push(`${what}은 ${limit}자까지 쓸 수 있어요`)
  return s
}

function checkPrice(v: unknown, errors: string[]): number {
  const n = intOf(v)
  if (n === null || n < 0) {
    errors.push('가격은 0 이상의 정수로 적어 주세요')
    return 0
  }
  if (n > CONTENT.MAX_PRICE) errors.push('가격이 너무 커요')
  return n
}

function checkRentPrice(v: unknown, errors: string[]): number {
  const n = intOf(v)
  if (n === null || n < 0) {
    errors.push('기간제 가격은 0 이상의 정수로 적어 주세요 (0 이면 기간제로 팔지 않아요)')
    return 0
  }
  if (n > CONTENT.MAX_PRICE) errors.push('기간제 가격이 너무 커요')
  return n
}

function checkColors(v: unknown, errors: string[]): Record<string, string> {
  const out: Record<string, string> = {}
  const d: Dict = isDict(v) ? v : {}
  for (const k of CONTENT.COLOR_KEYS) {
    const c = dget(d, k)
    if (typeof c === 'string' && COLOR_RE.test(pyStrip(c))) out[k] = pyStrip(c).toLowerCase()
    else {
      errors.push(`색 ${k} 는 #rrggbb 모양으로 적어 주세요`)
      out[k] = '#000000'
    }
  }
  return out
}

function checkFont(data: Dict, errors: string[]): Pick<FontData, 'family' | 'pixel' | 'scale' | 'bold'> {
  const rawFamily = dget(data, 'family')
  const family = typeof rawFamily === 'string' ? pyStrip(rawFamily) : ''
  if (!family) errors.push('글꼴 이름(family)이 비어 있어요')
  else if (len(family) > 100) errors.push('글꼴 이름(family)이 너무 길어요')
  const [pixLo, pixHi] = CONTENT.PIXEL_RANGE
  let pixel: number | null = null
  const rawPixel = dget(data, 'pixel')
  if (rawPixel !== null && rawPixel !== undefined) {
    pixel = intOf(rawPixel)
    if (pixel === null || pixel < pixLo || pixel > pixHi) {
      errors.push(`도트 크기(pixel)는 비워 두거나 ${pixLo}~${pixHi} 사이로 적어 주세요`)
      pixel = null
    }
  }
  const [scLo, scHi] = CONTENT.SCALE_RANGE
  let scale = numOf(dget(data, 'scale', 1.0))
  if (scale === null || scale < scLo || scale > scHi) {
    errors.push(`크기 배율(scale)은 ${scLo}~${scHi} 사이로 적어 주세요`)
    scale = 1.0
  }
  const rawBold = dget(data, 'bold', false)
  let bold = false
  if (typeof rawBold === 'boolean') bold = rawBold
  else errors.push('굵게(bold)는 켜기/끄기로 정해 주세요')
  return { family, pixel, scale, bold }
}

function checkCrop(data: Dict, errors: string[]): CropData {
  const rawName = dget(data, 'name')
  const name = typeof rawName === 'string' ? pyStrip(rawName) : ''
  if (!(len(name) >= 1 && len(name) <= CONTENT.MAX_CROP_NAME)) {
    errors.push(`작물 이름은 1~${CONTENT.MAX_CROP_NAME}자로 적어 주세요`)
  }
  let unlock = intOf(dget(data, 'unlock'))
  if (unlock === null || unlock < 1 || unlock > LEVEL_COUNT) {
    errors.push(`해금 레벨은 1~${LEVEL_COUNT} 사이로 적어 주세요`)
    unlock = 1
  }
  const price = checkPrice(dget(data, 'price'), errors)
  const steps = dget(data, 'steps')
  let cleanSteps: (number | null)[] = []
  if (Array.isArray(steps) && steps.length === 3) cleanSteps = steps.map(intOf)
  if (cleanSteps.length !== 3 || cleanSteps.some((s) => s === null || !(s > 0 && s <= CONTENT.MAX_STEP))) {
    errors.push('자라는 데 필요한 타자 수(steps)는 양의 정수 3개로 적어 주세요')
    cleanSteps = [1, 1, 1]
  }
  const levels = dget(data, 'levels')
  let cleanLevels: number[][] = []
  if (!Array.isArray(levels) || levels.length < 1 || levels.length > CONTENT.MAX_LEVELS) {
    errors.push(`작물 레벨표(levels)는 1~${CONTENT.MAX_LEVELS}줄로 적어 주세요`)
  } else {
    for (const [i, row] of levels.entries()) {
      // 처음 틀린 줄 하나만 알려 줌
      const [coin, cost] = Array.isArray(row) && row.length === 2 ? row.map(intOf) : [null, null]
      let bad: string | null = null
      if (coin === null || coin <= 0 || coin > CONTENT.MAX_PRICE) {
        bad = `레벨 ${i + 1}: 수확 코인은 1 이상의 정수로 적어 주세요`
      } else if (cost === null || cost < 0 || cost > CONTENT.MAX_PRICE) {
        bad = `레벨 ${i + 1}: 올리는 비용은 0 이상의 정수로 적어 주세요`
      } else if (i === 0 && cost !== 0) {
        bad = '레벨 1 의 올리는 비용은 0 이어야 해요'
      }
      if (bad !== null) {
        errors.push(bad)
        break
      }
      cleanLevels.push([coin as number, cost as number])
    }
  }
  if (cleanLevels.length === 0) cleanLevels = [[1, 0]]
  return { name, unlock, price, steps: cleanSteps as number[], levels: cleanLevels }
}

/** 종류별 정보(data)를 검사하고 정리합니다. 문제가 없으면 errors 가 비어 있습니다. 문제 글은 화면에 그대로 보여 줄 수 있는 한국어.
 * (파이썬 validate(kind, data) 와 같음. id 를 주고 하는 규칙은 옮기지 않음: 위 머리말) */
export function validate<K extends Kind>(kind: K, data: unknown): { clean: DataOf[K]; errors: string[] } {
  const errors: string[] = []
  if (!isKind(kind)) return { clean: {} as DataOf[K], errors: ['모르는 종류예요'] }
  if (!isDict(data)) return { clean: {} as DataOf[K], errors: ['정보가 비어 있어요'] }
  let clean: Dict
  if (kind === 'crop') clean = checkCrop(data, errors) as unknown as Dict
  else {
    clean = { name: checkName(dget(data, 'name'), CONTENT.MAX_NAME, errors), price: checkPrice(dget(data, 'price'), errors) }
    if (kind === 'skin' || kind === 'effect') {
      // 기간제 값 (이슈 #159): 없으면 기본값, 0 이면 기간제로 팔지 않음
      clean.rent_price = checkRentPrice(dget(data, 'rent_price', DEFAULTS.RENT_PRICE), errors)
    }
    if (kind === 'skin') clean.colors = checkColors(dget(data, 'colors'), errors)
    else if (kind === 'effect') {
      const fps = intOf(dget(data, 'fps'))
      const [lo, hi] = CONTENT.FPS_RANGE
      if (fps === null || fps < lo || fps > hi) {
        errors.push(`초당 프레임 수(fps)는 ${lo}~${hi} 사이의 정수로 적어 주세요`)
      }
      clean.fps = fps !== null ? fps : 1
      const group = dget(data, 'group', CONTENT.EFFECT_GROUPS[0])
      if (typeof group !== 'string' || !CONTENT.EFFECT_GROUPS.includes(group)) {
        errors.push('효과 묶음은 지금은 weather 만 쓸 수 있어요')
      }
      clean.group = CONTENT.EFFECT_GROUPS[0]
    } else Object.assign(clean, checkFont(data, errors))
  }
  return { clean: clean as unknown as DataOf[K], errors }
}

// ---------- 지킬 것 ----------

/** 처음부터 가지고 시작하는 작물인지 (가격 0, 해금 1) */
function isStarter(data: unknown): boolean {
  return isDict(data) && dget(data, 'price') === 0 && dget(data, 'unlock') === 1
}

/** 숨길 수 없으면 그 이유 글, 숨길 수 있으면 null. data·current: 숨길 때의 정보와 지금 표의 정보 (없으면 내장만 봄) */
export function hideError(kind: Kind, id: string, data?: unknown, current?: unknown): string | null {
  if (isProtected(kind, id)) return `기본 ${KIND_NAMES[kind]}은 숨길 수 없어요`
  if (kind === 'crop') {
    const builtin = BUILT.crop.find((c) => c.id === id)?.data
    if ([data, current, builtin].some((d) => d !== undefined && d !== null && isStarter(d))) {
      return '처음부터 가지고 시작하는 작물은 숨길 수 없어요'
    }
  }
  return null
}

export function canHide(kind: Kind, id: string, data?: unknown): boolean {
  return hideError(kind, id, data) === null
}

/** 한 번 정해서 못 바꾸는 이름: 내장 작물의 이름, 없으면 null (지금 표·서버에 있는 작물까지 보려면 ContentTables.lockedName) */
export function lockedName(kind: Kind, id: string): string | null {
  if (kind !== 'crop') return null
  return BUILT.crop.find((c) => c.id === id)?.data.name ?? null
}

/** 꼭 있어야 하는데 없는 그림 칸 목록. present: 있는 칸들 (기본 글꼴은 파일 없이 시스템 글꼴을 씀) */
export function missingSlots(kind: Kind, id: string, present: Iterable<string>): string[] {
  if (kind === 'font' && id === DEFAULTS.DEFAULT_FONT) return []
  const have = new Set(present)
  return (REQUIRED[kind] ?? []).filter((s) => !have.has(s))
}

// ---------- 서버 파일 주소 ----------

/** 서버 공개 버킷(content 또는 pets)의 파일 주소. 같은 이름으로 다시 올린 파일을 예전 캐시 대신 받도록 ?v= 를 붙입니다:
 * 지문(sha)이면 앞 8자, 숫자(rev)면 그대로 */
export function serverFileUrl(bucket: string, path: string, version: string | number): string {
  const v = typeof version === 'string' ? version.slice(0, 8) : String(version)
  return `${SERVER.url}/storage/v1/object/public/${bucket}/${path}?v=${encodeURIComponent(v)}`
}

// ---------- 내장 콘텐츠 ----------

const res = (rel: string | null | undefined): string | null => (rel ? RES + rel : null)

function resFiles(kind: Kind, files: Record<string, string | null>): Record<string, string | null> {
  return Object.fromEntries(SLOTS[kind].map((s) => [s, res(Object.hasOwn(files, s) ? files[s] : null)]))
}

function builtItems(): { [K in Kind]: ItemOf<K>[] } {
  const make = <K extends Kind>(kind: K, rows: { id: string; data: unknown; files: Record<string, string | null> }[]) =>
    rows.map((r) => ({
      id: r.id,
      data: structuredClone(r.data) as DataOf[K],
      hidden: false,
      server: false,
      rev: 0,
      files: resFiles(kind, r.files),
    }))
  return {
    skin: make('skin', BUNDLED.skin),
    effect: make('effect', BUNDLED.effect),
    font: make('font', BUNDLED.font),
    crop: make(
      'crop',
      CROPS.map((c) => ({
        id: c.id,
        data: { name: c.name, unlock: c.unlock, price: c.price, steps: c.steps, levels: c.levels },
        files: c.files,
      })),
    ),
  }
}
const BUILT = builtItems()

/** 앱에 들어 있는 그 종류의 항목 목록 (내장 순서). 부를 때마다 새 복사본 */
export function bundled<K extends Kind>(kind: K): ItemOf<K>[] {
  return structuredClone(BUILT[kind]) as ItemOf<K>[]
}

// ---------- 합치기 ----------

interface Accepted {
  kind: Kind
  id: string
  data: Dict
  files: Record<string, string>
  hidden: boolean
  rev: number
  sort: number
}

/** 서버 항목이 쓸 만한지: 종류·id 모양, 정보 검사, 꼭 있어야 할 그림. 아니면 null (파이썬 _server_ok) */
function serverOk(it: unknown): Accepted | null {
  if (!isDict(it)) return null
  const kind = dget(it, 'kind')
  const iid = dget(it, 'id')
  if (!isKind(kind) || typeof iid !== 'string' || !ID_RE.test(iid)) return null
  const { clean, errors } = validate(kind, dget(it, 'data'))
  if (errors.length) return null
  const rawFiles = dget(it, 'files')
  const files: Record<string, string> = {}
  if (isDict(rawFiles)) {
    for (const [s, p] of Object.entries(rawFiles)) if (SLOTS[kind].includes(s) && typeof p === 'string' && p) files[s] = p
  }
  if (missingSlots(kind, iid, Object.keys(files)).length) return null
  const data = clean as unknown as Dict
  if (isProtected(kind, iid)) data.price = 0
  let rev = 0
  let sort = 0
  const r = pyIntOrZero(dget(it, 'rev'))
  const s = pyIntOrZero(dget(it, 'sort'))
  if (r !== null && s !== null) {
    rev = r
    sort = s
  }
  return { kind, id: iid, data, files, hidden: dget(it, 'status') === HIDDEN, rev, sort }
}

/** 그 종류의 내장 항목과 서버 항목(ServerItem 모양, 이상한 것은 건너뜀)을 합친 표 (새 목록, 내장 원본은 그대로).
 * 내장 순서를 두고 같은 id 는 그 자리에서 서버 것으로(서버가 이김), 서버에만 있는 것은 뒤에 (sort, id) 순서로 붙입니다.
 * 지킬 것: 기본 스킨·글꼴은 숨기지 않고 가격 0, 처음부터 가진 작물은 숨기지 않음, 작물 이름은 내장 이름 그대로,
 * 다른 작물과 이름이 겹치는 서버 작물은 뺍니다. */
export function merge<K extends Kind>(kind: K, server: readonly unknown[]): ItemOf<K>[] {
  const srv = new Map<string, Accepted>()
  for (const it of server) {
    const ok = serverOk(it)
    if (ok !== null && ok.kind === kind) srv.set(ok.id, ok)
  }
  const live = (id: string, data: Dict, files: Record<string, string | null>, hidden: boolean, isServer: boolean, rev: number) =>
    ({ id, data: structuredClone(data), hidden, server: isServer, rev, files: resFilesAsIs(kind, files) }) as unknown as ItemOf<K>
  const out: ItemOf<K>[] = []
  const seen = new Set<string>()
  const names = new Set<string>()
  for (const e of BUILT[kind]) {
    if (seen.has(e.id)) continue
    seen.add(e.id)
    const s = srv.get(e.id)
    if (s === undefined) {
      const item = structuredClone(e) as ItemOf<K>
      out.push(item)
    } else {
      const data = { ...s.data }
      if (kind === 'crop') data.name = (e.data as CropData).name // 작물 이름은 저장 키라서 내장 이름 그대로
      out.push(live(e.id, data, s.files, s.hidden, true, s.rev))
    }
    if (kind === 'crop') names.add((e.data as CropData).name)
  }
  const extra = [...srv.values()].filter((s) => !seen.has(s.id))
  extra.sort((a, b) => a.sort - b.sort || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0))
  for (const s of extra) {
    if (kind === 'crop') {
      const name = s.data.name as string
      if (names.has(name)) continue
      names.add(name)
    }
    out.push(live(s.id, s.data, s.files, s.hidden, true, s.rev))
  }
  for (const e of out) {
    // 지킬 것: 숨기지 못하는 항목
    if (e.hidden && !canHide(kind, e.id, e.data)) e.hidden = false
  }
  return out
}

/** 서버가 준 칸 -> 주소 (없는 칸은 null) */
function resFilesAsIs(kind: Kind, files: Record<string, string | null>): Record<string, string | null> {
  return Object.fromEntries(SLOTS[kind].map((s) => [s, Object.hasOwn(files, s) ? (files[s] ?? null) : null]))
}

// ---------- 서버 행 읽기 ----------

function isShaText(v: unknown): v is string {
  return typeof v === 'string' && v.length >= 8 && v.length <= 64 && /^[0-9a-f]+$/.test(v)
}

/** 서버가 준 파일 경로가 <kind>/<id>/<파일> 모양이면 그 경로, 아니면 null (남의 폴더를 가리키지 못하게) */
function safePath(kind: Kind, iid: string, path: unknown): string | null {
  if (typeof path !== 'string') return null
  const parts = path.split('/')
  if (parts.length !== 3 || parts[0] !== kind || parts[1] !== iid || parts[2].startsWith('.') || !FILE_RE.test(parts[2])) return null
  return path
}

/** files 칸 -> {칸: {path, sha, w, h, bytes}}. 경로가 이상하면 null. 모르는 칸(더 새 앱이 더한 칸)은 그 칸만 건너뜀 (이슈 #266) */
function parseFiles(kind: Kind, iid: string, raw: unknown): Record<string, ServerFile> | null {
  const files: Record<string, ServerFile> = {}
  const d: Dict = isDict(raw) ? raw : {}
  for (const [slot, it] of Object.entries(d)) {
    if (!SLOTS[kind].includes(slot)) continue
    if (!isDict(it)) return null
    const path = safePath(kind, iid, dget(it, 'path'))
    if (path === null) return null
    const sha = dget(it, 'sha')
    files[slot] = {
      path,
      sha: isShaText(sha) ? sha : null,
      w: intOf(dget(it, 'w')) || 0,
      h: intOf(dget(it, 'h')) || 0,
      bytes: intOf(dget(it, 'bytes')) || 0,
    }
  }
  return files
}

function parseLook(kind: Kind, iid: string, d: Dict): Look | null {
  const files = parseFiles(kind, iid, dget(d, 'files'))
  if (files === null) return null
  const data = dget(d, 'data')
  return {
    data: isDict(data) ? data : {},
    files,
    status: dget(d, 'status') === HIDDEN ? HIDDEN : ACTIVE,
    sort: pyIntOrZero(dget(d, 'sort')) ?? 0,
  }
}

/** content 행 하나를 정리합니다. 쓸 수 없는 행(종류·id 모양이 이상함, 파일 경로가 이상함)이면 null.
 * 정보(data)는 그대로 두고(검사는 합칠 때 validate 로) 파일 칸만 확인합니다. */
export function parseRow(row: unknown): ParsedRow | null {
  if (!isDict(row)) return null
  const kind = dget(row, 'kind')
  const iid = dget(row, 'id')
  if (!isKind(kind) || typeof iid !== 'string' || !ID_RE.test(iid)) return null
  const look = parseLook(kind, iid, row)
  if (look === null) return null
  let prev: Look | null = null
  const rawPrev = dget(row, 'prev')
  if (isDict(rawPrev)) {
    prev = parseLook(kind, iid, rawPrev)
    if (prev === null) return null
  }
  return {
    ...look,
    kind,
    id: iid,
    rev: Math.max(0, pyIntOrZero(dget(row, 'rev')) ?? 0),
    updatedAt: dget(row, 'updated_at'),
    at: parseTime(dget(row, 'effective_at')),
    prev,
  }
}

/** 열쇠(kind/id) 순서로 정리한 행들 (같은 항목이 두 번이면 뒤의 것) */
function parsedRows(rows: readonly unknown[]): ParsedRow[] {
  const byKey = new Map<string, ParsedRow>()
  for (const raw of rows) {
    const r = parseRow(raw)
    if (r !== null) byKey.set(`${r.kind}/${r.id}`, r)
  }
  return [...byKey.entries()].sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0)).map(([, r]) => r)
}

/** 이 모습이 이 앱 규칙에 맞는지 (정보 검사 + 꼭 있어야 할 그림). 맞지 않는 행은 받아 두지 않던 것과 같게 칩니다 */
function lookUsable(kind: Kind, id: string, look: Look): boolean {
  return validate(kind, look.data).errors.length === 0 && missingSlots(kind, id, Object.keys(look.files)).length === 0
}

/** 아직 적용되지 않은 예약인지 (파이썬 pending) */
function isPending(r: ParsedRow, now: number): boolean {
  return r.at !== null && now < r.at.getTime()
}

/** 행 하나가 이 앱 규칙에 맞는지 (파이썬 ContentCache._sync): 지금 모습이 맞아야 하고, 아직 적용 전인 예약이면 prev 도 맞아야 합니다.
 * 하나라도 안 맞으면 행째로 빼서 반쪽만 쓰지 않습니다 (파이썬은 이때 받아 둔 예전 것을 그대로 두지만, 웹은 받아 둔 것이 없어 그 항목이 없는 것으로 칩니다).
 * 이미 적용된 행의 prev 는 파이썬이 받지도 않으므로 보지 않습니다. */
function rowUsable(r: ParsedRow, now: number): boolean {
  if (!lookUsable(r.kind, r.id, r)) return false
  return r.prev === null || !isPending(r, now) || lookUsable(r.kind, r.id, r.prev)
}

/** 서버 시각 serverNow 에 쓸 모습으로 정한 서버 항목들 (파이썬 ContentCache.items(now)).
 * 적용 시각(effective_at) 전이면 prev(없으면 그 시각에 처음 나타나는 항목이라 빠짐), 아니면 지금 칸.
 * rows 는 서버에서 받은 행 그대로(이상한 행은 건너뜀). 규칙에 맞지 않는 행은 행째로 뺍니다(rowUsable). 결과는 merge 에 넣습니다. */
export function itemsAt(rows: readonly unknown[], serverNow: Date): ServerItem[] {
  const now = serverNow.getTime()
  const out: ServerItem[] = []
  for (const r of parsedRows(rows)) {
    if (!rowUsable(r, now)) continue
    let look: Look | null = r
    if (isPending(r, now)) {
      look = r.prev
      if (look === null) continue
    }
    out.push({
      kind: r.kind,
      id: r.id,
      data: look.data,
      files: Object.fromEntries(
        Object.entries(look.files).map(([slot, f]) => [slot, serverFileUrl('content', f.path, f.sha ?? r.rev)]),
      ),
      status: look.status,
      sort: look.sort,
      rev: r.rev,
    })
  }
  return out
}

/** serverNow 뒤에 오는 가장 이른 적용 시각 (없으면 null). 그때 다시 itemsAt 으로 합칩니다 (파이썬 next_change) */
export function nextChange(rows: readonly unknown[], serverNow: Date): Date | null {
  const now = serverNow.getTime()
  let best: number | null = null
  for (const r of parsedRows(rows)) {
    const at = r.at === null ? null : r.at.getTime()
    if (at === null || at <= now) continue
    if (!rowUsable(r, now)) continue // at > now 라 늘 적용 전 (prev 도 검사)
    if (best === null || at < best) best = at
  }
  return best === null ? null : new Date(best)
}

// ---------- 지금 쓰는 표 ----------

function signature(items: readonly unknown[]): string {
  return JSON.stringify(items)
}

/** 지금 쓰는 콘텐츠 표 (내장 + 서버, 파이썬의 SKINS / EFFECTS / FONTS / CROPS 와 *_BY_ID). 앱이 하나 들고 있고 Game 이 받아 씁니다. */
export class ContentTables {
  /** 표를 바꿔 끼운 횟수 (그림 캐시·화면이 다시 읽을 때를 알려고 봄) */
  generation = 0
  private readonly tables: Record<Kind, ContentItem[]> = { skin: [], effect: [], font: [], crop: [] }
  private readonly byId: Record<Kind, Map<string, ContentItem>> = {
    skin: new Map(),
    effect: new Map(),
    font: new Map(),
    crop: new Map(),
  }
  private cropByNameMap = new Map<string, ItemOf<'crop'>>()
  private cropList: CropEntry[] = []
  private lastServer: Dict[] = []
  private readonly badFonts = new Map<string, string>() // 불러오지 못한 글꼴 id -> 그때의 파일 주소

  constructor() {
    for (const kind of KINDS) this.store(kind, bundled(kind))
  }

  private store(kind: Kind, items: ContentItem[]): void {
    this.tables[kind] = items
    this.byId[kind] = new Map(items.map((e) => [e.id, e]))
    if (kind === 'crop') {
      const crops = items as ItemOf<'crop'>[]
      this.cropByNameMap = new Map(crops.map((e) => [e.data.name, e]))
      this.cropList = crops.map((e) => ({
        ...e.data,
        id: e.id,
        hidden: e.hidden,
        server: e.server,
        rev: e.rev,
        files: e.files,
      }))
    }
  }

  /** 그 종류의 표를 items 로 바꿔 끼웁니다 */
  set<K extends Kind>(kind: K, items: readonly ItemOf<K>[]): void {
    this.store(kind, [...items])
    this.generation++
  }

  /** 서버 항목(itemsAt 의 결과 모양)을 내장과 합쳐 모든 표를 다시 채웁니다. 표가 바뀌었으면 true (같으면 아무것도 안 함) */
  applyServer(items: readonly unknown[]): boolean {
    this.lastServer = items.filter(isDict)
    let changed = false
    for (const kind of KINDS) {
      const merged = merge(kind, this.lastServer)
      if (signature(this.tables[kind]) !== signature(merged)) {
        this.store(kind, merged)
        changed = true
      }
    }
    if (changed) this.generation++
    return changed
  }

  /** 서버에서 받은 행을 서버 시각 serverNow 에 맞는 모습으로 합칩니다 (itemsAt + applyServer) */
  applyRows(rows: readonly unknown[], serverNow: Date): boolean {
    return this.applyServer(itemsAt(rows, serverNow))
  }

  /** 지금 표 (그 종류의 항목들, 숨긴 것 포함) */
  items<K extends Kind>(kind: K): readonly ItemOf<K>[] {
    return this.tables[kind] as ItemOf<K>[]
  }

  /** 지금 표의 항목 (kind, id). 작물도 id(그림 이름)로 찾습니다 (이름으로는 cropByName) */
  get<K extends Kind>(kind: K, id: string): ItemOf<K> | undefined {
    return this.byId[kind]?.get(id) as ItemOf<K> | undefined
  }

  /** 작물을 이름(농장 저장 키)으로 찾습니다 */
  cropByName(name: string): ItemOf<'crop'> | undefined {
    return this.cropByNameMap.get(name)
  }

  /** 작물 표를 이름·가격·해금·레벨표가 맨 위에 있는 모양으로 (farm.ts 의 newFarm / cleanFarm / knownCrops 에 그대로 넘김) */
  cropRows(): readonly CropEntry[] {
    return this.cropList
  }

  /** 상점에서 팔 수 있는지 (표에 있고 숨기지 않음). 작물은 id 가 아니라 이름으로 봅니다 */
  sellable(kind: Kind, id: string): boolean {
    const e = kind === 'crop' ? this.cropByNameMap.get(id) : this.byId[kind]?.get(id)
    return e !== undefined && !e.hidden
  }

  /** 기간제(RENT_DAYS 일) 값 (이슈 #159). 기간제로 팔지 않으면 null: 스킨·효과가 아님, 팔 수 없음(표에 없음·숨김),
   * 값(price)이 0(기본 스킨 등), rent_price 가 0. rent_price 가 없는 항목은 RENT_PRICE (파이썬 rent_price_of) */
  rentPriceOf(kind: Kind, id: string): number | null {
    if ((kind !== 'skin' && kind !== 'effect') || !this.sellable(kind, id)) return null
    const d = this.byId[kind]?.get(id)?.data as Partial<SkinData> | undefined
    const price = intOf(d?.price)
    const rent = intOf(d?.rent_price ?? DEFAULTS.RENT_PRICE)
    if (!price || price < 0 || !rent || rent < 0) return null
    return rent
  }

  /** 목록에 보일 항목 (지금 표 순서): 숨기지 않은 것 + 숨겼어도 이미 가진 것.
   * owned: 가진 것들 (스킨·효과·글꼴은 id, 작물은 이름) */
  listed<K extends Kind>(kind: K, owned?: Iterable<string> | null): ItemOf<K>[] {
    const have = new Set(owned ?? [])
    return this.tables[kind].filter(
      (e) => !e.hidden || have.has(kind === 'crop' ? (e as ItemOf<'crop'>).data.name : e.id),
    ) as ItemOf<K>[]
  }

  /** 그 항목의 그림·글꼴 주소 (없으면 null) */
  fileOf(kind: Kind, id: string, slot: string): string | null {
    const files = this.get(kind, id)?.files
    return files !== undefined && Object.hasOwn(files, slot) ? files[slot] : null
  }

  /** 작물(이름)의 단계(0~3) 그림 주소. 새싹(1)은 모든 작물이 같은 그림. 모르는 작물이면 null */
  cropFile(cropName: string, stage: number): string | null {
    const c = this.cropByNameMap.get(cropName)
    if (c === undefined || !Number.isInteger(stage) || stage < 0 || stage >= STAGE_SLOTS.length) return null
    const slot = STAGE_SLOTS[stage]
    if (slot === null) return SPROUT_URL
    return Object.hasOwn(c.files, slot) ? c.files[slot] : null
  }

  /** 글꼴을 쓸 수 있는지 (표에 있고, setFontOk(id, false) 로 끄지 않았음. 같은 파일이면 표를 바꿔 끼워도 이어 받음) */
  fontOk(id: string): boolean {
    const f = this.byId.font.get(id)
    if (f === undefined) return false
    return this.badFonts.get(id) !== (f.files.font ?? '')
  }

  /** 글꼴 파일을 불러왔는지 알려 줍니다 (못 불러왔으면 false: 상점에서 팔지 않음) */
  setFontOk(id: string, ok: boolean): void {
    const f = this.byId.font.get(id)
    if (f === undefined) return
    if (ok) this.badFonts.delete(id)
    else this.badFonts.set(id, f.files.font ?? '')
  }

  /** 숨길 수 없는 이유 (내장 + 지금 표까지 봄), 숨길 수 있으면 null */
  hideError(kind: Kind, id: string, data?: unknown): string | null {
    return hideError(kind, id, data, this.get(kind, id)?.data)
  }

  canHide(kind: Kind, id: string, data?: unknown): boolean {
    return this.hideError(kind, id, data) === null
  }

  /** 한 번 정해서 못 바꾸는 이름: 내장 작물이거나 지금 표·마지막으로 합친 서버 항목에 있는 작물의 이름 */
  lockedName(kind: Kind, id: string): string | null {
    if (kind !== 'crop') return null
    const builtin = lockedName(kind, id)
    if (builtin !== null) return builtin
    const cur = this.get('crop', id)
    if (cur !== undefined) return cur.data.name
    for (const it of this.lastServer) {
      if (dget(it, 'kind') === 'crop' && dget(it, 'id') === id && isDict(dget(it, 'data'))) {
        const name = dget(dget(it, 'data') as Dict, 'name')
        return typeof name === 'string' ? name : null
      }
    }
    return null
  }
}
