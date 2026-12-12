// 이 브라우저에 남기는 기록 맞추기 상태 (파이썬 sync.json 과 저장 폴더의 백업 파일 자리). localStorage 에 씁니다.
// 저장소(Storage)는 바꿔 넣을 수 있어서 시험은 메모리 저장소(MemoryStorage)를 씁니다. localStorage 를 쓸 수 없는 브라우저
// (사생활 보호 모드 등)에서도 메모리 저장소로 이어 갑니다 (그때는 새로 고치면 상태가 사라짐).
//
// 칸 (모두 prefix 뒤에 붙는 이름):
//   sync        동기화 상태 (SyncState, 파이썬 sync.json 과 같은 칸 + 흔들기 보석 칸)
//   device_id   이 브라우저의 기기 id (처음 한 번 crypto.randomUUID). 상태가 깨지거나 로그아웃해도 그대로
//   record      이 브라우저의 기록 사본 {total, farm, saved_at}
//   backups     고르지 않은 기록·초기화 전 기록 (최근 BACKUP_KEEP 벌, 오래된 것부터 지움)
import type { Farm } from '../core/farm'
import { isDict } from '../core/farm'
import type { Absorbed, AbsorbedGems, Role } from './syncRules'

export const STATE_VERSION = 1
/** 남겨 두는 백업 수 (설계: 최근 5벌) */
export const BACKUP_KEEP = 5
export const DEFAULT_PREFIX = 'ssalmeok:'

/** 밀린 횟수 / 보낸 누적 */
export interface Box {
  presses: number
  clicks: number
  /** 흔들기 보석 (웹이 더한 칸) */
  gems: number
}

/** 보내는 중인 묶음 (응답을 못 받으면 같은 seq 로 다시 보냄) */
export interface Inflight extends Box {
  seq: number
}

/** 동기화 상태 (파이썬 sync.json 의 칸 그대로 + absorbed_gems, outbox.gems, inflight.gems, pushed.gems) */
export interface SyncState {
  version: number
  device_id: string
  user_id?: string | null
  last_synced_server_updated_at?: string | null
  last_synced_local_hash?: string | null
  role?: Role
  /** 같이 치기 정보(밀린 횟수 등)의 주인 계정 */
  multi_user?: string | null
  outbox?: Box
  inflight?: Inflight
  push_seq?: number
  pushed?: Box
  absorbed?: Absorbed
  absorbed_gems?: AbsorbedGems
  /** 서버 기록에 넣었지만 부르는 쪽이 아직 화면 기록에 더하지 않은 흔들기 보석 (syncEngine appliedGems / ackAppliedGems) */
  gems_owed?: number
  /** 예전 서버에서 밀린 보석을 기록에 넣어 올리는 중 (응답을 받기 전 저장): 보석 수, 올린 기록 해시, 확인한 서버 시각,
   * 그 뒤 이 기기의 '켜 있음'(touch_save)이 바꾼 서버 시각 (내용은 그대로라 해시로 정할 수 있음) */
  gem_fold?: { gems: number; hash: string; base: string | null; touched?: string | null }
  /** 초기화 안내를 보여 준 마지막 초기화 번호 */
  season_notice?: number
}

/** 남긴 기록 한 벌 */
export interface Backup {
  /** 이름 (예: 'sync-1767254400000-local', 'season-1') */
  id: string
  /** 'local' / 'server' / 'season-<번호>' */
  label: string
  /** 남긴 때 (이 기기 시계, ms) */
  at: number
  total: number
  farm: unknown
}

/** 이 브라우저의 기록 사본 */
export interface SavedRecord {
  total: number
  /** 저장한 그대로 (쓰는 쪽이 지금 작물 표로 cleanFarm 해서 씀) */
  farm: unknown
  saved_at: number
}

/** localStorage 와 같은 모양 */
export interface StorageLike {
  getItem(key: string): string | null
  setItem(key: string, value: string): void
  removeItem(key: string): void
}

/** 메모리 저장소 (시험용, localStorage 를 쓸 수 없을 때) */
export class MemoryStorage implements StorageLike {
  readonly data = new Map<string, string>()
  getItem(key: string): string | null {
    return this.data.has(key) ? (this.data.get(key) as string) : null
  }
  setItem(key: string, value: string): void {
    this.data.set(key, String(value))
  }
  removeItem(key: string): void {
    this.data.delete(key)
  }
}

/** 브라우저 localStorage (쓸 수 없으면 메모리 저장소) */
export function browserStorage(): StorageLike {
  try {
    const s = globalThis.localStorage
    if (s) {
      const probe = '__ssalmeok_probe__'
      s.setItem(probe, '1')
      s.removeItem(probe)
      return s
    }
  } catch {
    // 사생활 보호 모드 등: 아래로
  }
  return new MemoryStorage()
}

export interface StoreOptions {
  /** 칸 이름 앞에 붙는 글자 (기본 'ssalmeok:') */
  prefix?: string
  /** 기기 id 만들기 (기본 crypto.randomUUID) */
  uuid?: () => string
  /** 이 기기 시계 (백업·기록 사본의 때, 기본 Date.now) */
  now?: () => number
}

function readJson(storage: StorageLike, key: string): unknown {
  try {
    const text = storage.getItem(key)
    return text === null ? null : JSON.parse(text)
  } catch {
    return null // 깨졌으면 없는 것으로
  }
}

function writeJson(storage: StorageLike, key: string, value: unknown): boolean {
  try {
    storage.setItem(key, JSON.stringify(value))
    return true
  } catch {
    return false // 저장 공간이 모자람 등
  }
}

/** 기록 맞추기 상태 저장소. 쓰기는 모두 여기를 거칩니다 */
export class SyncStore {
  readonly storage: StorageLike
  readonly prefix: string
  private readonly uuid: () => string
  private readonly now: () => number

  constructor(storage?: StorageLike, options: StoreOptions = {}) {
    this.storage = storage ?? browserStorage()
    this.prefix = options.prefix ?? DEFAULT_PREFIX
    this.uuid = options.uuid ?? (() => crypto.randomUUID())
    this.now = options.now ?? Date.now
  }

  private key(name: string): string {
    return this.prefix + name
  }

  /** 이 브라우저의 기기 id. 처음 부를 때 한 번 만들어 저장합니다 (브라우저마다 다름, 다시 쓰지 않음) */
  deviceId(): string {
    const k = this.key('device_id')
    let id: string | null = null
    try {
      id = this.storage.getItem(k)
    } catch {
      id = null
    }
    if (typeof id === 'string' && id.length > 0 && id.length <= 100) return id
    id = this.uuid()
    try {
      this.storage.setItem(k, id)
    } catch {
      // 못 써도 이번 실행은 이 id 로
    }
    return id
  }

  /** 동기화 상태 (없거나 깨졌으면 빈 상태). device_id 는 늘 이 브라우저의 것 */
  load(): SyncState {
    const raw = readJson(this.storage, this.key('sync'))
    const st = (isDict(raw) ? raw : {}) as Partial<SyncState>
    const out = { ...st, version: STATE_VERSION, device_id: this.deviceId() } as SyncState
    return out
  }

  /** 동기화 상태 쓰기. 썼으면 true */
  save(state: SyncState): boolean {
    return writeJson(this.storage, this.key('sync'), { ...state, version: STATE_VERSION })
  }

  /** 이 브라우저의 기록 사본 쓰기 */
  saveRecord(total: number, farm: Farm): boolean {
    return writeJson(this.storage, this.key('record'), { total, farm, saved_at: this.now() })
  }

  /** 이 브라우저의 기록 사본 (없거나 깨졌으면 null) */
  loadRecord(): SavedRecord | null {
    const raw = readJson(this.storage, this.key('record'))
    if (!isDict(raw) || !isDict(raw.farm)) return null
    const total = typeof raw.total === 'number' && Number.isFinite(raw.total) ? Math.max(0, Math.trunc(raw.total)) : 0
    const savedAt = typeof raw.saved_at === 'number' ? raw.saved_at : 0
    return { total, farm: raw.farm, saved_at: savedAt }
  }

  /** 남긴 기록들 (오래된 것부터) */
  backups(): Backup[] {
    const raw = readJson(this.storage, this.key('backups'))
    return Array.isArray(raw) ? raw.filter((b): b is Backup => isDict(b) && typeof b.id === 'string') : []
  }

  /** 기록 한 벌을 남깁니다 (최근 BACKUP_KEEP 벌까지, 넘으면 오래된 것부터 지움). 남긴 이름, 못 남겼으면 null.
   * 저장 공간이 모자라면 오래된 것을 더 지우며 다시 해 봅니다. */
  backup(label: string, total: number, farm: unknown): string | null {
    const at = this.now()
    const list = this.backups()
    const base = label.startsWith('season-') ? label : `sync-${at}-${label}`
    let id = base
    for (let i = 2; list.some((b) => b.id === id); i++) id = `${base}-${i}` // 덮어쓰지 않음
    const entry: Backup = { id, label, at, total, farm: structuredClone(farm) }
    let next = [...list, entry].slice(-BACKUP_KEEP)
    while (next.length > 0) {
      if (writeJson(this.storage, this.key('backups'), next)) return id
      next = next.slice(1)
      if (!next.includes(entry)) break
    }
    return null
  }

  /** 모든 칸을 지움 (시험·초기화용. 기기 id 는 keepDevice 면 남김) */
  clear(keepDevice = true): void {
    for (const name of ['sync', 'record', 'backups', ...(keepDevice ? [] : ['device_id'])]) {
      try {
        this.storage.removeItem(this.key(name))
      } catch {
        // 무시
      }
    }
  }
}
