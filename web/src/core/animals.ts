// 뽑기 동물(펫) 목록: 내장 펫과 서버 펫 합치기, 뽑기에 나올 펫, 도감에 보일 펫.
// 파이썬 core/animals.py(_clean_entry, set_animals, merge, gacha_pool, visible_animals)와 net/pets.py(parse_row, to_animal)를
// 옮긴 것이라 같은 입력은 같은 결과가 나와야 합니다. 내장 목록은 파이썬에서 뽑은 game-data.json 에서만 읽습니다 (data.ts).
// 파이썬 전역 목록(ANIMALS) 대신 배열을 돌려주고, Game 이 생성자로 받아 씁니다.
//
// 파이썬과 다른 점:
//  - 서버 그림은 파일 경로가 아니라 주소입니다: ${서버 주소}/storage/v1/object/public/pets/<경로>?v=<지문 앞 8자(없으면 rev)>.
//  - 파이썬은 내려받은 GIF 파일 머리에서 프레임 수를 읽어 두지만, 웹은 내려받지 않으므로 서버 행에 적힌 frames 를 씁니다 (0 이하면 모름).
//  - 서버 캐시 색인이 없어서 서버 목록에서 사라진 펫을 숨김('gone')으로 남기지 않습니다 (서버는 지우지 않고 숨기기만 함).
//  - 가중치가 0 이하이거나 숫자가 아닌 펫은 (파이썬처럼) 빠지지 않고 가중치 1 이 됩니다.
import { ANIMALS as BUNDLED_ROWS, PETS } from './data'
import { serverFileUrl } from './content'
import { type Dict, dget, isDict, pyFloat, pyInt, pyRegex, pyTruthy } from './farm'

/** 펫 하나. 모르는 키도 그대로 둡니다 */
export interface Animal {
  id: string
  name: string
  weight: number
  hidden?: boolean
  /** 모션(walk/idle/rest)마다 프레임 속도 / 칸 수 (시트용 선택 항목) */
  fps?: Record<string, number>
  frames?: Record<string, number>
  /** 서버 펫이면 그림 칸(walk/idle/rest/sheet) -> 주소 */
  files?: Record<string, string>
  server?: boolean
  rev?: number
  [extra: string]: unknown
}

const MOTIONS = PETS.MOTIONS
const SHEET = PETS.SHEET
const ID_RE = pyRegex(PETS.ID_RE)
const FILE_RE = pyRegex(PETS.FILE_RE)
const SHEET_RE = pyRegex(PETS.SHEET_RE)
const BUCKET = 'pets'

/** 파이썬 str(v) (목록 id·이름을 글자로) */
function pyStr(v: unknown): string {
  if (v === true) return 'True'
  if (v === false) return 'False'
  return String(v)
}

/** 항목 하나를 정리합니다 (id 는 글자, 이름이 없으면 id, 가중치는 0보다 큰 수). 다른 키는 그대로. 쓸 수 없으면 null */
export function cleanAnimal(a: unknown): Animal | null {
  if (!isDict(a) || !pyTruthy(dget(a, 'id'))) return null
  const id = pyStr(dget(a, 'id'))
  const name = dget(a, 'name')
  const w = pyFloat(dget(a, 'weight', 1)) ?? 1.0
  return { ...a, id, name: pyStr(pyTruthy(name) ? name : id), weight: w > 0 && w !== Infinity ? w : 1.0 } as Animal
}

/** 목록을 정리합니다 (쓸 수 없는 항목은 빼고, 같은 id 는 처음 것만) */
export function setAnimals(entries: readonly unknown[]): Animal[] {
  const out: Animal[] = []
  const seen = new Set<string>()
  for (const e of entries) {
    const a = cleanAnimal(e)
    if (a !== null && !seen.has(a.id)) {
      seen.add(a.id)
      out.push(a)
    }
  }
  return out
}

/** 앱에 들어 있는 펫 (resources/animals/animals.json, 내장 순서). 부를 때마다 새 복사본 */
export function builtinAnimals(): Animal[] {
  return setAnimals(structuredClone(BUNDLED_ROWS))
}

// ---------- 서버 행 ----------

export interface PetMotion {
  path: string
  size: number
  frames: number
  sha: string | null
  fps: number
}
export interface PetSheet {
  path: string
  sha: string | null
  frames: Record<string, number>
  fps: Record<string, number>
}
/** 서버 pets 행 하나를 정리한 것 (파이썬 net/pets.py parse_row). motions: walk/idle/rest 는 GIF, sheet 는 시트 PNG */
export interface PetRow {
  id: string
  name: string
  weight: number
  status: string
  fps: number
  rev: number
  updatedAt: unknown
  motions: { walk?: PetMotion; idle?: PetMotion; rest?: PetMotion; sheet?: PetSheet }
}

function posInt(v: unknown, dflt: number): number {
  const n = pyInt(v)
  return n !== null && n > 0 ? n : dflt
}

function isSha(v: unknown): v is string {
  return typeof v === 'string' && /^[0-9a-f]{8,64}$/.test(v)
}

/** 서버가 준 파일 경로가 <id>/<파일>.gif (시트는 <id>/<id>_….png) 모양이면 그 경로, 아니면 null */
function safePath(aid: string, path: unknown, sheet = false): string | null {
  if (typeof path !== 'string') return null
  const parts = path.split('/')
  if (parts.length !== 2 || parts[0] !== aid || parts[1].startsWith('.')) return null
  const ok = sheet ? SHEET_RE.test(parts[1]) && parts[1].startsWith(aid + '_') : FILE_RE.test(parts[1])
  return ok ? path : null
}

/** {모션: 양의 정수} 만 남김 (시트의 frames / fps) */
function counts(d: unknown): Record<string, number> {
  const out: Record<string, number> = {}
  if (!isDict(d)) return out
  for (const [k, v] of Object.entries(d)) {
    if (MOTIONS.includes(k) && typeof v === 'number' && v > 0 && v <= 1000) out[k] = Math.trunc(v)
  }
  return out
}

/** pets 행 하나를 정리합니다. 쓸 수 없는 행(id 모양이 이상함, 쓸 그림이 없음)이면 null. 이상한 그림 경로는 그 그림만 뺍니다. */
export function parsePetRow(row: unknown): PetRow | null {
  if (!isDict(row)) return null
  const aid = dget(row, 'id')
  if (typeof aid !== 'string' || !ID_RE.test(aid)) return null
  const motions: PetRow['motions'] = {}
  const raw = dget(row, 'motions')
  const rawMotions: Dict = isDict(raw) ? raw : {}
  for (const m of MOTIONS) {
    const it = dget(rawMotions, m)
    if (!isDict(it)) continue
    const path = safePath(aid, dget(it, 'path'))
    if (path !== null) {
      const sha = dget(it, 'sha')
      motions[m as 'walk'] = {
        path,
        size: posInt(dget(it, 'size'), 32),
        frames: posInt(dget(it, 'frames'), 0),
        sha: isSha(sha) ? sha : null,
        fps: posInt(dget(it, 'fps'), 0),
      }
    }
  }
  const sheet = dget(rawMotions, SHEET)
  if (isDict(sheet)) {
    const path = safePath(aid, dget(sheet, 'path'), true)
    if (path !== null) {
      const sha = dget(sheet, 'sha')
      motions.sheet = {
        path,
        sha: isSha(sha) ? sha : null,
        frames: counts(dget(sheet, 'frames')),
        fps: counts(dget(sheet, 'fps')),
      }
    }
  }
  if (Object.keys(motions).length === 0) return null
  const weight = pyFloat(dget(row, 'weight', 1)) ?? 1.0
  const name = dget(row, 'name')
  return {
    id: aid,
    name: pyStr(pyTruthy(name) ? name : aid),
    weight: weight > 0 ? weight : 1.0,
    status: dget(row, 'status') === PETS.HIDDEN ? PETS.HIDDEN : PETS.ACTIVE,
    fps: posInt(dget(row, 'fps'), 0),
    rev: posInt(dget(row, 'rev'), 0),
    updatedAt: dget(row, 'updated_at'),
    motions,
  }
}

/** 서버 펫 행 -> 목록 항목 (+ hidden, files, server, rev). 시트 펫은 칸 수·속도를 시트 정보에서, GIF 펫은 모션마다 행에서 읽습니다 */
export function toAnimal(row: PetRow): Animal {
  const files: Record<string, string> = {}
  const motions = row.motions as Record<string, PetMotion | PetSheet | undefined>
  for (const [m, it] of Object.entries(motions)) {
    if (it !== undefined) files[m] = serverFileUrl(BUCKET, it.path, it.sha ?? row.rev)
  }
  const out: Animal = {
    id: row.id,
    name: row.name || row.id,
    weight: row.weight || 1.0,
    hidden: row.status === PETS.HIDDEN,
    files,
    server: true,
    rev: row.rev,
  }
  const fps: Record<string, number> = {}
  if (row.fps > 0) for (const m of Object.keys(files)) if (MOTIONS.includes(m)) fps[m] = row.fps
  for (const m of MOTIONS) {
    const it = row.motions[m as 'walk']
    if (it !== undefined && it.fps > 0) fps[m] = it.fps
  }
  let frames: Record<string, number> = {}
  const sheet = row.motions.sheet
  if (sheet !== undefined) {
    Object.assign(fps, counts(sheet.fps)) // 시트: 칸 수·속도는 시트 정보
    frames = counts(sheet.frames)
  } else {
    for (const m of MOTIONS) {
      const it = row.motions[m as 'walk']
      if (it !== undefined && it.frames > 0) frames[m] = it.frames
    }
  }
  if (Object.keys(fps).length) out.fps = fps
  if (Object.keys(frames).length) out.frames = frames
  return out
}

// ---------- 합치기 ----------

/** 내장 펫 목록과 서버 펫 목록을 합칩니다. 내장 순서를 그대로 두고 같은 id 는 그 자리에서 서버 것으로 바꾸며(서버가 이김),
 * 새 서버 펫은 뒤에 붙입니다. 내장 펫에는 hidden: false 를 붙여 모양을 맞춥니다. 원래 목록은 그대로 (새 복사본). */
export function mergeAnimals(builtin: readonly Animal[], server: readonly Animal[]): Animal[] {
  const byId = new Map(server.map((a) => [a.id, a]))
  const out: Animal[] = []
  const seen = new Set<string>()
  for (const a of builtin) {
    if (seen.has(a.id)) continue
    seen.add(a.id)
    const s = byId.get(a.id)
    out.push(s !== undefined ? structuredClone(s) : { ...structuredClone(a), hidden: Boolean(a.hidden) })
  }
  for (const a of server) {
    if (!seen.has(a.id)) {
      seen.add(a.id)
      out.push(structuredClone(a))
    }
  }
  return out
}

/** 내장 펫 + 서버에서 받은 pets 행들 -> 지금 쓸 목록 (행 읽기 -> 합치기 -> 정리). 행은 서버 답 그대로(이상한 행은 건너뜀).
 * 서버에만 있는 펫은 id 순서로 뒤에 붙습니다 */
export function buildAnimals(builtin: readonly Animal[], rows: readonly unknown[]): Animal[] {
  const byId = new Map<string, PetRow>()
  for (const raw of rows) {
    const p = parsePetRow(raw)
    if (p !== null) byId.set(p.id, p)
  }
  const server = [...byId.keys()].sort().map((id) => toAnimal(byId.get(id) as PetRow))
  return setAnimals(mergeAnimals(builtin, server))
}

/** 뽑기에 나올 펫 (숨긴 펫은 뺌) */
export function gachaPool(animals: readonly Animal[]): Animal[] {
  return animals.filter((a) => !a.hidden)
}

/** 도감에 보일 펫: 숨기지 않은 펫 + 숨겼어도 이미 가진 펫. owned: {id: 마릿수} */
export function visibleAnimals(owned: Readonly<Record<string, number>>, animals: readonly Animal[]): Animal[] {
  return animals.filter((a) => !a.hidden || (Object.hasOwn(owned, a.id) ? owned[a.id] : 0) > 0)
}
