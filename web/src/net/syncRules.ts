// 기록 맞추기의 판단 규칙 (파이썬 net/sync.py 의 '순수 규칙' 부분과 ui/online.py 의 _plan). 서버에 닿지 않는 함수만 둡니다.
// 서버와 주고받는 일은 syncEngine.ts, 이 브라우저에 남기는 상태는 store.ts 가 합니다.
//
// 규칙 요약 (자세한 것은 파이썬 net/sync.py 맨 위 설명과 docs/plans/2026-12-05-웹-버전.md "기록 맞추기"):
//  - 켤 때(decideStart): 마지막으로 맞춘 뒤 바뀐 쪽을 씀. 둘 다 바뀌면 CONFLICT, 처음 맞추는데 이 기기 기록이 비었으면 DOWNLOAD.
//  - 다른 기기가 120초 안에 썼으면 OTHER_DEVICE, 서버 기록을 더 새 버전이 썼으면 OUTDATED (올리지도 받지도 않음).
//  - 관리자 전체 초기화(seasonPlan, 코드의 season 은 초기화 번호): 지난 번호의 기록이면 새 농장으로 바꿔 판단하고, 그 기록은 남길 것이
//    없으므로 고르기로 묻지 않음 (이 기기 기록이 지난 번호면 받고, 서버 기록이 지난 번호면 올림). 새 계정 첫 올리기는 번호만 바꿈.
//  - 같이 치기 우편함(inboxDelta / inboxGemDelta): 기기마다 누적이므로 반영한 위치와의 차이만 더함.
//
// 파이썬과 다른 점:
//  - 시각은 모두 epoch 밀리초(ms)입니다. 부르는 쪽은 폰 시계가 아니라 CLOCK.now() (서버 시각 추정)를 넘깁니다.
//  - recordHash 는 Web Crypto SHA-256 이라 async 이고, 그래서 해시를 쓰는 판단 함수도 async 입니다.
//    해시 글자는 파이썬과 같지 않아도 됩니다 (이 기기 안에서만 비교함). 같은 기록이면 늘 같은 값입니다.
//  - 기록은 [total, farm] 짝(SyncRecord)으로 주고받습니다 (파이썬의 (total, farm) 튜플).
//  - 작물 표(crops)를 넘길 수 있습니다 (서버 작물과 합친 지금 표. 안 주면 앱에 들어 있는 기본 표). 파이썬은 전역 표를 씁니다.
import { DATA } from '../core/data'
import {
  type CropLike,
  type Dict,
  type Farm,
  cleanFarmReport,
  defaultField,
  fitCounts,
  fitField,
  fitLife,
  fitQuest,
  fitTable,
  isDict,
  newArcade,
  newBasket,
  newLife,
  seasonOf,
  seasonReset,
} from '../core/farm'
import { levelOf } from '../core/levels'
import { ApiError } from './api'
import { toMs } from './clock'
import { VERSION, isNewer } from './version'

const SYNC = DATA.sync

// ---------- 숫자와 이름 (파이썬 net/sync.py 와 같음) ----------
/** 다른 기기가 이 시간(ms) 안에 썼으면 그 기기가 쓰는 중으로 봄 */
export const LEASE_MS = SYNC.LEASE_SECS * 1000
/** 바뀐 것이 있으면 이 간격(ms)으로 올림 */
export const UPLOAD_EVERY_MS = SYNC.UPLOAD_EVERY * 1000
export const PUSH_EVERY_MS = SYNC.PUSH_EVERY * 1000
export const PRESENCE_EVERY_MS = SYNC.PRESENCE_EVERY * 1000
export const MIRROR_EVERY_MS = SYNC.MIRROR_EVERY * 1000
export const ABSORB_EVERY_MS = SYNC.ABSORB_EVERY * 1000
export const ABSORB_IDLE_EVERY_MS = SYNC.ABSORB_IDLE_EVERY * 1000
export const TOUCH_EVERY_MS = SYNC.TOUCH_EVERY * 1000
/** 실시간 알림(ADR 0006)이 살아 있을 때: 같이 치는 기기의 mirror·주 기기의 우편함 읽기 간격 (알림이 오면 바로) */
export const MIRROR_LIVE_EVERY_MS = SYNC.MIRROR_LIVE_EVERY * 1000
export const ABSORB_LIVE_EVERY_MS = SYNC.ABSORB_LIVE_EVERY * 1000
/** 한 번에 보내는 키 입력·클릭 상한 (서버 push_presses 와 같음) */
export const PUSH_MAX_PRESSES = SYNC.PUSH_MAX_PRESSES
export const PUSH_MAX_CLICKS = SYNC.PUSH_MAX_CLICKS
/** 한 번에 보내는 흔들기 보석 상한 (서버 push_presses 의 p_gems 상한과 같음, 파이썬 net/sync.py PUSH_MAX_GEMS) */
export const PUSH_MAX_GEMS = SYNC.PUSH_MAX_GEMS
/** 반영 위치를 기억하는 기기 수 상한 */
export const ABSORBED_MAX = SYNC.ABSORBED_MAX
/** 같이 치는 기기에서 온 것을 한 번에 반영하는 상한 (core/game.ts remoteInput 과 같음) */
export const REMOTE_MAX_PRESSES = SYNC.REMOTE_MAX_PRESSES
export const REMOTE_MAX_CLICKS = SYNC.REMOTE_MAX_CLICKS
export const REMOTE_MAX_GEMS = SYNC.REMOTE_MAX_GEMS

export const TABLE = 'saves'
/** 보석 칸이 없는 예전 서버의 saves 칸 */
export const OLD_COLUMNS = 'user_id,farm,level,total,app_version,device_id,device_name,updated_at,absorbed'
export const COLUMNS = OLD_COLUMNS + ',absorbed_gems'
/** 올리기 전 확인용 가벼운 읽기 */
export const META_COLUMNS = 'device_id,device_name,updated_at,app_version'
export const INBOX = 'press_inbox'
export const INBOX_OLD_COLUMNS = 'device_id,device_name,presses,clicks,updated_at'
export const INBOX_COLUMNS = INBOX_OLD_COLUMNS + ',gems'

/** 이 기기의 역할 */
export const MAIN = 'main'
export const HELPER = 'helper'
export type Role = typeof MAIN | typeof HELPER

/** 판단 결과 (파이썬 Decision.action 과 같은 글자) */
export const UPLOAD = 'upload'
export const DOWNLOAD = 'download'
export const CONFLICT = 'conflict'
export const NOTHING = 'nothing'
export const OTHER_DEVICE = 'other_device'
/** 서버 기록을 더 새 버전이 썼음: 올리지도 받지도 않음 */
export const OUTDATED = 'outdated'
export type Action = typeof UPLOAD | typeof DOWNLOAD | typeof CONFLICT | typeof NOTHING | typeof OTHER_DEVICE | typeof OUTDATED

/** 켤 때 판단의 같이 치기 갈래 (파이썬 ui/online.py): 평소 / 같이 치기로 / 같이 치던 기기가 이어 받기 */
export const NORMAL = 'normal'
export const HELP = 'help'
export const RESUME = 'resume'
export type Plan = typeof NORMAL | typeof HELP | typeof RESUME

/** 충돌에서 고른 쪽 */
export const LOCAL = 'local'
export const SERVER = 'server'
export type Choice = typeof LOCAL | typeof SERVER

/** seasonPlan 이 바꾼 서버 행 표시: 원래 지난 번호(또는 다른 번호) 기록이라 받으면 다시 올림 */
export const STALE = 'season_stale'

// ---------- 모양 ----------
/** 기록 (total, farm) */
export type SyncRecord = [total: number, farm: Farm]
/** 서버 saves 행 (전체든 기기·시각·버전만이든). 서버가 주는 그대로라 칸마다 모양을 믿지 않습니다 */
export type SyncRow = Dict
/** 판단에 쓰는 동기화 상태 칸 (store.ts 의 SyncState 중 일부) */
export interface SyncStateLike {
  user_id?: string | null
  last_synced_local_hash?: string | null
  last_synced_server_updated_at?: unknown
}

/** 고르기 화면에 보여 줄 요약 */
export interface Summary {
  level: number
  coins: number
  gems: number
  /** 가진 종류 수 */
  animals: number
  /** 바구니에 담긴 수 (팔지 않은 값이 클 수 있어 코인만 보고 고르지 않게) */
  basket: number
  total: number
  time: unknown
}

/** 할 일 (파이썬 Decision). record 등 초기화 칸은 seasonPlan 이 채움 */
export interface Decision {
  action: Action
  local: Summary | null
  server: Summary | null
  /** OTHER_DEVICE 일 때 그 기기 이름 */
  deviceName: string
  /** OUTDATED 일 때 서버 기록을 쓴 (더 새) 버전 */
  serverVersion: string
  /** 올리거나 이 기기에 둘 기록 (지금 초기화 번호으로 바꾼 것). null 이면 이 기기 기록 그대로 */
  record: SyncRecord | null
  /** record 가 이 기기 기록과 달라짐 (화면이 이 기기 기록을 record 로 바꿔야 함) */
  moved: boolean
  /** 이 기기 기록이 지난 번호이라 새 농장으로 바꿈 (oldSeason: 그 번호. 화면이 백업을 남김) */
  localReset: boolean
  oldSeason: number
  /** 서버 기록이 지난 번호(다른 번호)이었음 (받은 기록도 초기화된 것, 받으면 다시 올림) */
  stale: boolean
  /** 서버의 지금 초기화 번호 번호 (모르면 0) */
  season: number
  /** 화면이 남긴 초기화 백업 이름 */
  backup: string
  /** tick 이 서버 기록에 넣은 밀린 흔들기 보석. 부르는 쪽은 화면 기록의 gems 에 이만큼 더하기만 함 (기록을 바꿔 끼우지 않음) */
  heldGemsApplied: number
  /** tick 이 밀린 보석을 우편함으로 보내다 난 오류 (보석은 밀린 몫·보내는 중에 그대로, 다음 tick 에 다시). 올리기는 그대로 함 */
  pushError?: unknown
}

export function decision(action: Action, over: Partial<Omit<Decision, 'action'>> = {}): Decision {
  return {
    action,
    local: null,
    server: null,
    deviceName: '',
    serverVersion: '',
    record: null,
    moved: false,
    localReset: false,
    oldSeason: 0,
    stale: false,
    season: 0,
    backup: '',
    heldGemsApplied: 0,
    ...over,
  }
}

// ---------- 해시와 요약 ----------
/** 서버·파일에서 읽은 횟수 (참/거짓·음수·이상한 값은 0. 파이썬 _count) */
export function countOf(v: unknown): number {
  if (typeof v === 'boolean') return 0
  let n: number | null = null
  if (typeof v === 'number') n = Number.isFinite(v) ? Math.trunc(v) : null
  else if (typeof v === 'string' && /^\s*[+-]?\d+\s*$/.test(v)) n = Number(v)
  return n === null || !Number.isFinite(n) ? 0 : Math.max(0, n) + 0
}

/** 비교·해시용으로 정리한 [total, farm]. 서버(jsonb)를 거치며 바뀔 수 있는 모양(키 순서, 숫자 표기)을 맞춥니다.
 * 모르는 작물·스킨 id 와 dev 표시는 cleanFarmReport 가 그대로 남깁니다. farm 은 고치지 않고 새 객체를 돌려줍니다. */
export function normalize(total: unknown, farm: unknown, crops?: readonly CropLike[]): SyncRecord {
  let t = 0
  if (typeof total === 'boolean') t = total ? 1 : 0
  else if (typeof total === 'number' && Number.isFinite(total)) t = Math.max(0, Math.trunc(total)) + 0
  else if (typeof total === 'string' && /^\s*[+-]?\d+\s*$/.test(total)) t = Math.max(0, Number(total)) + 0
  const { farm: f } = cleanFarmReport(isDict(farm) ? farm : {}, crops)
  f.exp = Math.max(f.exp, t)
  fitCounts(f, t) // 평생 횟수: keys 는 total 이상 (Game 과 같은 규칙)
  fitLife(f) // 평생 누적: 동물은 가진 수 이상 (Game 과 같은 규칙)
  fitQuest(f) // 퀘스트 진행도: 평생 표시는 지금 농장에서 (Game 과 같은 규칙)
  fitTable(f) // 레벨디자인 v1 기록이면 v2 로 옮김 (Game 과 같은 규칙, 이슈 #153)
  fitField(f, crops) // 밭: 회수한 작물은 빼고, 없으면 기본값 (Game 과 같은 규칙, 이슈 #217)
  return [t, f]
}

/** 키를 정렬한 JSON (같은 내용이면 키 순서와 상관없이 같은 글자) */
export function canonicalJson(v: unknown): string {
  if (Array.isArray(v)) return `[${v.map(canonicalJson).join(',')}]`
  if (isDict(v)) {
    const keys = Object.keys(v)
      .filter((k) => v[k] !== undefined)
      .sort()
    return `{${keys.map((k) => `${JSON.stringify(k)}:${canonicalJson(v[k])}`).join(',')}}`
  }
  return JSON.stringify(v ?? null)
}

async function sha256Hex(text: string): Promise<string> {
  const bytes = new TextEncoder().encode(text)
  const digest = await crypto.subtle.digest('SHA-256', bytes)
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, '0')).join('')
}

/** 기록(total, farm)의 SHA-256 (16진수). 같은 내용이면 어느 기기·서버를 거쳐도 같은 값.
 * 평생 횟수(counts)가 '항목이 없던 기록을 읽은 값'(keys = total, clicks = 0)이거나 오락실 셈(arcade)이 비었으면 넣지 않습니다
 * (그 항목을 모르는 예전 앱이 쓴 서버 기록과 같게 보이게). 게임별 셈(arcade.by_game)은 게임이 늘 때마다 모양이 달라지고
 * (예전 기록은 word_rain 으로 채움) 하루 안에서만 뜻이 있으므로 해시에서 뺍니다. 바구니(basket)도 빈 기본값(처음 칸, 담긴 것 없음)이면
 * 넣지 않습니다 (업데이트만 한 기록이 예전 해시와 같게). 평생 누적(life)도 '항목이 없던 기록을 읽은 값'(수확·코인·보석 0, 동물은
 * 지금 가진 수 그대로)이면 넣지 않습니다. 진행 중인 부스트(boosts)도 비어 있으면 넣지 않습니다. 레벨디자인 표 판 번호(table)도 넣지 않습니다 (normalize 가 늘 지금 판으로 옮김).
 * 퀘스트 진행도(quest)도 '항목이 없던 기록을 읽은 값'(아직 센 날이 없음, 평생 표시는 지금 농장에서 나온 것뿐)이면 넣지 않습니다.
 * 기간제 스킨·효과(rent, 이슈 #159)도 비어 있으면 넣지 않습니다.
 * 밭(field, 이슈 #217)도 '항목이 없던 기록을 읽은 값'(가진 작물 중 표 순서로 앞의 6개)이면 넣지 않습니다.
 * 받은 테두리(frames, 이슈 #222)도 비어 있으면 넣지 않습니다.
 * 파이썬 record_hash 와 같음. */
export async function recordHash(total: unknown, farm: unknown, crops?: readonly CropLike[]): Promise<string> {
  const [t, f] = normalize(total, farm, crops)
  const out = f as unknown as Dict
  if (canonicalJson(f.counts) === canonicalJson({ keys: t, clicks: 0 })) delete out.counts
  const arcade = withoutByGame(f.arcade)
  if (canonicalJson(arcade) === canonicalJson(withoutByGame(newArcade()))) delete out.arcade
  else out.arcade = arcade
  if (canonicalJson(f.basket) === canonicalJson(newBasket())) delete out.basket // 바구니도 같은 까닭: 빈 기본값이면 (항목을 모르는 예전 앱과) 같게 봄
  if (canonicalJson(f.life) === canonicalJson({ ...newLife(), animals: f.animals })) delete out.life // 평생 누적도 같은 까닭
  if (Object.keys(f.boosts).length === 0) delete out.boosts // 부스트도 같은 까닭: 비어 있으면 (항목을 모르는 예전 앱과) 같게 봄
  if (canonicalJson(f.quest) === canonicalJson(freshQuest(f))) delete out.quest // 퀘스트 진행도도 같은 까닭 (아직 센 날이 없는 값)
  if (Object.values(f.rent).every((m) => Object.keys(m).length === 0)) delete out.rent // 기간제도 같은 까닭: 비어 있으면 (항목을 모르는 예전 앱과) 같게 봄
  if (canonicalJson(f.field) === canonicalJson(defaultField(f, crops))) delete out.field // 밭도 같은 까닭: 기본값이면 (항목을 모르는 예전 앱과) 같게 봄
  if (f.frames.length === 0) delete out.frames // 테두리도 같은 까닭: 비어 있으면 (항목을 모르는 예전 앱과) 같게 봄
  delete out.table // 표 판 번호: normalize 뒤에는 늘 지금 판이라 뜻이 없음 (예전 앱 해시와 같게)
  return sha256Hex(canonicalJson({ total: t, farm: out }))
}

/** quest 항목이 없던 기록을 읽었을 때의 quest (fitQuest 가 지금 농장에서 채운 값, 파이썬 _fresh_quest) */
function freshQuest(farm: Farm): unknown {
  const bare: Dict = { ...(farm as unknown as Dict) }
  delete bare.quest
  return fitQuest(bare)
}

/** arcade 에서 by_game 칸만 뺀 새 객체 */
function withoutByGame(arcade: object): Dict {
  return Object.fromEntries(Object.entries(arcade).filter(([k]) => k !== 'by_game'))
}

/** 고르기 화면에 보여 줄 요약: 바구니에 팔지 않은 값이 클 수 있어 코인만 보고 고르지 않게 담긴 수(basket)도 같이 보여 줍니다 */
export function summary(total: unknown, farm: unknown, when: unknown = null, crops?: readonly CropLike[]): Summary {
  const [t, f] = normalize(total, farm, crops)
  let basket = 0
  for (const e of Object.values(f.basket.crops)) for (const k of Object.values(e.n)) basket += k
  return { level: levelOf(f.exp), coins: f.coins, gems: f.gems, animals: Object.keys(f.animals).length, basket, total: t, time: when }
}

/** 서버 시각 두 개가 같은 때인지 (글자가 같거나 읽어서 같은 시각, 파이썬 same_time). 하나라도 읽지 못하면 false */
export function sameTime(a: unknown, b: unknown): boolean {
  if (typeof a === 'string' && a !== '' && a === b) return true
  const ta = toMs(a)
  const tb = toMs(b)
  return ta !== null && tb !== null && ta === tb
}

// ---------- 판단 ----------
/** 서버 기록을 다른 기기가 lease(ms) 안에 썼으면 true. nowMs: 서버 시각 추정 (CLOCK.now()) */
export function otherDeviceActive(meta: unknown, deviceId: string, nowMs: number, leaseMs: number = LEASE_MS): boolean {
  if (!isDict(meta) || !meta.device_id || meta.device_id === deviceId) return false
  const t = toMs(meta.updated_at)
  return t !== null && nowMs - t < leaseMs
}

/** 서버 행의 app_version 이 appVersion 보다 새 버전이면 그 버전 글자(앞의 v 는 뺌), 아니면 ''.
 * 버전이 없거나 버전 모양이 아니면 새 버전으로 보지 않습니다. */
export function serverNewer(row: unknown, appVersion: string = VERSION): string {
  const v = isDict(row) ? row.app_version : null
  if (typeof v !== 'string') return ''
  const s = v.trim()
  return s && isNewer(s, appVersion) ? s.replace(/^[vV]+/, '') : ''
}

/** 켤 때(또는 로그인 직후) 할 일. state: 동기화 상태, server: saves 행(없으면 null). nowMs: 서버 시각 추정 */
export async function decideStart(
  state: SyncStateLike,
  localTotal: unknown,
  localFarm: unknown,
  server: SyncRow | null,
  deviceId: string,
  userId: string,
  nowMs: number,
  localTime: unknown = null,
  appVersion: string = VERSION,
  crops?: readonly CropLike[],
): Promise<Decision> {
  const localHash = await recordHash(localTotal, localFarm, crops)
  const localSum = summary(localTotal, localFarm, localTime, crops)
  if (!server) return decision(UPLOAD, { local: localSum })
  const serverSum = summary(server.total, server.farm, server.updated_at, crops)
  const newer = serverNewer(server, appVersion)
  if (newer) return decision(OUTDATED, { local: localSum, server: serverSum, serverVersion: newer }) // 정리한 비교라 믿을 수 없음
  if (otherDeviceActive(server, deviceId, nowMs)) {
    return decision(OTHER_DEVICE, { local: localSum, server: serverSum, deviceName: String(server.device_name || '') })
  }
  const serverHash = await recordHash(server.total, server.farm, crops)
  if (serverHash === localHash) return decision(NOTHING, { local: localSum, server: serverSum })
  const known = state.user_id === userId && state.last_synced_local_hash
  if (!known) {
    // 이 기기에서 이 사용자와 처음
    return decision(localSum.total === 0 ? DOWNLOAD : CONFLICT, { local: localSum, server: serverSum })
  }
  const base = state.last_synced_local_hash
  const localChanged = localHash !== base
  const serverChanged = server.updated_at !== state.last_synced_server_updated_at && serverHash !== base
  const both = { local: localSum, server: serverSum }
  if (localChanged && serverChanged) return decision(CONFLICT, both)
  if (serverChanged) return decision(DOWNLOAD, both)
  if (localChanged) return decision(UPLOAD, both)
  return decision(NOTHING, both)
}

/** [total, farm] 을 초기화 번호 season 의 기록으로: [total, farm, 초기화했는지].
 * 지난 번호면 새 농장([0, seasonReset]), 번호가 더 크면(서버 번호가 되돌아감) 번호만 맞추고, 같으면 정리만.
 * 지난 번호여도 초기화해서 잃는 것이 없는 기록(새로 시작한 기록)은 초기화로 치지 않고 번호만 바꿉니다 (백업·안내를 하지 않게, 파이썬 to_season) */
export async function toSeason(
  total: unknown,
  farm: unknown,
  season: number,
  crops?: readonly CropLike[],
): Promise<[number, Farm, boolean]> {
  const [t, f] = normalize(total, farm, crops)
  const cur = seasonOf(f)
  if (cur < season) {
    const moved = { ...f, season }
    const fresh = seasonReset(f, season, crops)
    if ((await recordHash(0, fresh, crops)) === (await recordHash(t, moved, crops))) return [t, moved, false]
    return [0, fresh, true]
  }
  if (cur > season) return [t, { ...f, season }, false]
  return [t, f, false]
}

/** 서버 행을 초기화 번호 season 의 것으로 바꾼 복사본 (번호가 달랐으면 STALE 표시). server 가 없으면 그대로 */
export async function serverInSeason(server: SyncRow | null, season: number, crops?: readonly CropLike[]): Promise<SyncRow | null> {
  if (!server) return server
  const farm = server.farm
  if (seasonOf(isDict(farm) ? farm : {}) === season) return server
  const [total, f] = await toSeason(server.total, farm, season, crops)
  return { ...server, total, farm: f, [STALE]: true }
}

/** 켤 때 판단(decideStart 결과 d, 바꾸기 전 기록으로 낸 것)을 지금 초기화 번호 season 에 맞춥니다: [Decision, 서버 행].
 * - OUTDATED / OTHER_DEVICE 는 그대로 (번호는 주 기기·새 버전이 바꿈). season 을 모르면(null·0) 그대로.
 * - 이 기기 기록과 서버 행을 지금 번호의 것으로 바꾸고, 무엇을 할지는 d 를 따르되 지난 번호의 기록은 새 농장이 되어 남길 것이 없으므로:
 *   서버 행이 지난 번호(STALE)면 NOTHING·CONFLICT 는 UPLOAD, 이 기기 기록만 지난 번호면 CONFLICT·UPLOAD·NOTHING 은 DOWNLOAD.
 * - 새 계정 첫 올리기(이 기기에서 맞춘 적 없음, 서버 기록 없음)면 이 기기 기록은 초기화하지 않고 번호만 바꿉니다.
 * - localReset 은 초기화로 실제로 잃는 것이 있을 때만 true (그때만 화면이 백업을 남기고 안내함). 파이썬 season_plan 과 같음. */
export async function seasonPlan(
  d: Decision,
  state: SyncStateLike,
  localTotal: unknown,
  localFarm: unknown,
  server: SyncRow | null,
  season: number | null | undefined,
  userId: string,
  crops?: readonly CropLike[],
): Promise<[Decision, SyncRow | null]> {
  if (!season || d.action === OUTDATED || d.action === OTHER_DEVICE) return [d, server]
  const known = state.user_id === userId && state.last_synced_local_hash
  const [total, farm] = normalize(localTotal, localFarm, crops)
  const old = seasonOf(farm)
  let rec: SyncRecord
  let reset: boolean
  const first = server === null && !known
  if (first) {
    rec = [total, { ...farm, season }]
    reset = false
  } else {
    const [nt, nf, r] = await toSeason(total, farm, season, crops) // 초기화해도 잃는 것이 없는 기록이면 번호만 (reset false)
    rec = [nt, nf]
    reset = r
  }
  const srv = await serverInSeason(server, season, crops)
  const stale = Boolean(srv && srv[STALE])
  let action = d.action
  if (stale) {
    if (action === NOTHING || action === CONFLICT) action = UPLOAD // 서버 기록도 지난 번호: 남길 것이 없음
  } else if (srv && old < season && !first && (action === CONFLICT || action === UPLOAD || action === NOTHING)) {
    action = DOWNLOAD // 이 기기 기록만 지난 번호: 지금 번호의 서버 기록이 이김
  }
  const localSum = summary(rec[0], rec[1], d.local ? d.local.time : null, crops)
  const serverSum = srv ? summary(srv.total, srv.farm, srv.updated_at, crops) : d.server
  const moved = (await recordHash(rec[0], rec[1], crops)) !== (await recordHash(total, farm, crops))
  const out = decision(action, {
    local: localSum,
    server: serverSum,
    deviceName: d.deviceName,
    serverVersion: d.serverVersion,
    record: rec,
    moved,
    localReset: reset,
    oldSeason: reset ? old : 0,
    stale,
    season,
  })
  return [out, srv]
}

/** 켜 있는 동안(60초마다, 떠날 때) 할 일. meta: 서버 행의 {device_id, device_name, updated_at, app_version} (없으면 null).
 * 서버가 마지막 동기화 뒤 다른 기기 때문에 바뀌었으면 덮어쓰지 않고 OTHER_DEVICE(2분 안) / CONFLICT. */
export async function decidePeriodic(
  state: SyncStateLike,
  localTotal: unknown,
  localFarm: unknown,
  meta: SyncRow | null,
  deviceId: string,
  userId: string,
  nowMs: number,
  appVersion: string = VERSION,
  crops?: readonly CropLike[],
): Promise<Decision> {
  const newer = serverNewer(meta, appVersion)
  if (newer) return decision(OUTDATED, { serverVersion: newer })
  if (state.user_id !== userId || !state.last_synced_local_hash) return decision(meta ? CONFLICT : UPLOAD)
  if (meta && meta.updated_at !== state.last_synced_server_updated_at && meta.device_id !== deviceId) {
    if (otherDeviceActive(meta, deviceId, nowMs)) return decision(OTHER_DEVICE, { deviceName: String(meta.device_name || '') })
    return decision(CONFLICT)
  }
  if ((await recordHash(localTotal, localFarm, crops)) !== state.last_synced_local_hash) return decision(UPLOAD)
  if (!meta) return decision(UPLOAD) // 서버 기록이 지워졌음 (계정 초기화 등): 다시 올림
  return decision(NOTHING)
}

/** 마지막으로 한 뒤 everyMs 가 지났는지 (last 가 null 이면 true) */
export function due(last: number | null | undefined, nowMs: number, everyMs: number = UPLOAD_EVERY_MS): boolean {
  return last === null || last === undefined || nowMs - last >= everyMs
}

/** 켤 때 판단을 같이 치기 갈래로 (파이썬 ui/online.py 의 _plan): NORMAL / HELP / RESUME.
 * role: 이 기기의 지금 역할, server: 켤 때 읽은 서버 행 */
export function planStart(d: Decision, server: SyncRow | null, role: Role, deviceId: string, nowMs: number): Plan {
  const other = otherDeviceActive(server, deviceId, nowMs)
  if (d.action === OUTDATED) return role === HELPER || other ? HELP : NORMAL // 그 기기가 켜 있거나 이미 같이 치던 중이면 횟수만 보냄
  if (d.action === OTHER_DEVICE) return HELP
  if (role === HELPER && server) return RESUME
  return NORMAL
}

// ---------- 여러 기기에서 같이 치기 ----------
export interface Counted {
  presses: number
  clicks: number
}
/** 반영 위치 {기기 id: {presses, clicks}} */
export type Absorbed = Record<string, Counted>
/** 보석 반영 위치 {기기 id: n} */
export type AbsorbedGems = Record<string, number>

function goodDevice(dev: string): boolean {
  return dev.length > 0 && dev.length <= 100
}

/** '__proto__' 같은 기기 id 도 평범한 칸으로 넣음 */
function setOwn<T>(o: Record<string, T>, key: string, value: T): void {
  Object.defineProperty(o, key, { value, enumerable: true, writable: true, configurable: true })
}

/** 키 이름순으로 다시 담음 (파이썬 dict 를 정렬한 것과 같은 순서) */
function sortedKeys<T>(o: Record<string, T>, keys: string[]): Record<string, T> {
  const out: Record<string, T> = {}
  for (const k of [...keys].sort()) setOwn(out, k, o[k])
  return out
}

/** 반영 위치를 정리합니다 (모양이 틀린 칸은 버리고, 기기는 ABSORBED_MAX 개까지 큰 것부터) */
export function cleanAbsorbed(value: unknown): Absorbed {
  const out: Absorbed = {}
  if (!isDict(value)) return out
  for (const [dev, v] of Object.entries(value)) {
    if (!goodDevice(dev) || !isDict(v)) continue
    setOwn(out, dev, { presses: countOf(v.presses), clicks: countOf(v.clicks) })
  }
  const keys = Object.keys(out)
  if (keys.length > ABSORBED_MAX) {
    const keep = keys
      .sort((a, b) => out[b].presses - out[a].presses || out[b].clicks - out[a].clicks || (b < a ? -1 : b > a ? 1 : 0))
      .slice(0, ABSORBED_MAX)
    return sortedKeys(out, keep)
  }
  return out
}

function inboxRows(rows: unknown): Dict[] {
  const seen = (Array.isArray(rows) ? rows : []).filter((r): r is Dict => isDict(r) && typeof r.device_id === 'string' && r.device_id !== '')
  return seen.sort((a, b) => ((a.device_id as string) < (b.device_id as string) ? -1 : (a.device_id as string) > (b.device_id as string) ? 1 : 0))
}

/** 주 기기가 이번에 반영할 양: [키 입력, 클릭, 새 반영 위치]. rows: 우편함 줄(기기마다 누적), absorbed: 지금까지 반영한 위치.
 * 누적이 반영 위치보다 작으면 그 기기는 처음부터, 한 번에 상한까지(나머지는 다음 번에), 우편함에 없는 기기의 위치는 지움 */
export function inboxDelta(
  rows: unknown,
  absorbed: unknown,
  maxPresses: number = REMOTE_MAX_PRESSES,
  maxClicks: number = REMOTE_MAX_CLICKS,
): [number, number, Absorbed] {
  const old = cleanAbsorbed(absorbed)
  const nw: Absorbed = {}
  let tp = 0
  let tc = 0
  for (const r of inboxRows(rows)) {
    const dev = r.device_id as string
    const curP = countOf(r.presses)
    const curC = countOf(r.clicks)
    const a = Object.hasOwn(old, dev) ? old[dev] : { presses: 0, clicks: 0 }
    const restarted = curP < a.presses || curC < a.clicks
    const bp = restarted ? 0 : a.presses
    const bc = restarted ? 0 : a.clicks
    const dp = Math.min(curP - bp, maxPresses - tp)
    const dc = Math.min(curC - bc, maxClicks - tc)
    setOwn(nw, dev, { presses: bp + dp, clicks: bc + dc })
    tp += dp
    tc += dc
  }
  return [tp, tc, cleanAbsorbed(nw)]
}

/** 보석 반영 위치를 정리합니다 (모양이 틀린 칸은 버리고, 기기는 ABSORBED_MAX 개까지 큰 것부터) */
export function cleanAbsorbedGems(value: unknown): AbsorbedGems {
  const out: AbsorbedGems = {}
  if (!isDict(value)) return out
  for (const [dev, v] of Object.entries(value)) {
    if (!goodDevice(dev) || isDict(v) || Array.isArray(v)) continue
    setOwn(out, dev, countOf(v))
  }
  const keys = Object.keys(out)
  if (keys.length > ABSORBED_MAX) {
    const keep = keys.sort((a, b) => out[b] - out[a] || (b < a ? -1 : b > a ? 1 : 0)).slice(0, ABSORBED_MAX)
    return sortedKeys(out, keep)
  }
  return out
}

/** 주 기기가 이번에 더할 보석: [보석, 새 반영 위치]. 규칙은 inboxDelta 와 같음 (gems 칸이 없으면 0) */
export function inboxGemDelta(rows: unknown, absorbedGems: unknown, maxGems: number = REMOTE_MAX_GEMS): [number, AbsorbedGems] {
  const old = cleanAbsorbedGems(absorbedGems)
  const nw: AbsorbedGems = {}
  let total = 0
  for (const r of inboxRows(rows)) {
    const dev = r.device_id as string
    const cur = countOf(r.gems)
    let base = Object.hasOwn(old, dev) ? old[dev] : 0
    if (cur < base) base = 0
    const d = Math.min(cur - base, maxGems - total)
    setOwn(nw, dev, base + d)
    total += d
  }
  return [total, cleanAbsorbedGems(nw)]
}

/** 예전 서버라 보석 칸(saves.absorbed_gems, press_inbox.gems)이 없다는 오류인지 (42703 / PGRST204 / PGRST100 이고 글에 gems).
 * 다른 칸 오류나 검사 오류(23514 등)는 아님: 예전 서버로 잘못 보면 반영 위치를 빼고 올려 두 번 셀 수 있음 */
export function oldGemColumns(e: unknown): boolean {
  if (!(e instanceof ApiError)) return false
  const text = `${e.message} ${e.details ?? ''}`.toLowerCase()
  return ['42703', 'PGRST204', 'PGRST100'].includes(e.code) && text.includes('gems')
}

/** 우편함 줄 중 lease 안에 보낸 다른 기기의 이름 목록 (같이 치는 중인 기기, 이름순) */
export function activeDevices(rows: unknown, deviceId: string, nowMs: number, leaseMs: number = LEASE_MS): string[] {
  const names: string[] = []
  for (const r of Array.isArray(rows) ? rows : []) {
    if (!isDict(r) || r.device_id === undefined || r.device_id === null || r.device_id === '' || r.device_id === deviceId) continue
    const t = toMs(r.updated_at)
    if (t !== null && nowMs - t < leaseMs) names.push(String(r.device_name || '이름 모름'))
  }
  return names.sort()
}

/** 서버 기록 행의 반영 위치 중 이 기기 것 */
export function absorbedOf(row: unknown, deviceId: string): Counted {
  const a = cleanAbsorbed(isDict(row) ? row.absorbed : null)
  return Object.hasOwn(a, deviceId) ? a[deviceId] : { presses: 0, clicks: 0 }
}

/** 서버 기록 행의 보석 반영 위치 중 이 기기 것 */
export function absorbedGemsOf(row: unknown, deviceId: string): number {
  const a = cleanAbsorbedGems(isDict(row) ? row.absorbed_gems : null)
  return Object.hasOwn(a, deviceId) ? a[deviceId] : 0
}
