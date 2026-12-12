// 서버에서 받는 것들: 서버 콘텐츠 행(content), 서버 펫 행(pets), 지금 초기화 번호 (파이썬 net/content.py select_rows, net/pets.py fetch_rows, net/game.py current_season).
// 모두 로그인 없이 읽힙니다 (표는 공개 읽기). 받은 행은 정리하지 않고 그대로 돌려줍니다:
// 행 읽기·합치기는 core 가 합니다 (콘텐츠 itemsAt / nextChange / merge, 펫 buildAnimals). 서버 시각은 net/clock.ts 의 CLOCK.now() 로 구합니다.
//
// 파이썬과 다른 점: 파일을 내려받아 캐시하지 않습니다. 그림·글꼴은 공개 스토리지 주소로 브라우저가 읽고(core/content.ts serverFileUrl),
// 받아 둔 행은 앱이 메모리·localStorage 에 둡니다.
import { type Api, ApiError, OnlineError } from './api'

export const CONTENT_TABLE = 'content'
export const CONTENT_OLD_COLUMNS = 'kind,id,data,files,status,sort,rev,updated_at' // 예약 적용 전 서버
export const CONTENT_COLUMNS = CONTENT_OLD_COLUMNS + ',effective_at,prev'
export const CONTENT_ORDER = 'kind.asc,sort.asc,id.asc'
export const PETS_TABLE = 'pets'
export const PET_COLUMNS = 'id,name,weight,status,fps,motions,rev,updated_at'

/** 서버가 준 목록의 모양이 이상함 (프록시 페이지 등): 받아 둔 것을 그대로 씁니다 (모든 항목이 사라진 것으로 보지 않게) */
export class FeedError extends OnlineError {}

function asList(rows: unknown, what: string): unknown[] {
  if (!Array.isArray(rows)) throw new FeedError(`서버 ${what} 목록 모양이 이상해요`)
  return rows
}

/** 예전 서버라 effective_at·prev 열이 없다는 오류인지 (PostgREST 42703 / PGRST204) (파이썬 old_columns) */
export function oldColumns(e: unknown): boolean {
  if (!(e instanceof ApiError)) return false
  const text = `${e.message} ${typeof e.details === 'string' ? e.details : ''}`.toLowerCase()
  return e.code === '42703' || e.code === 'PGRST204' || (e.status === 400 && (text.includes('effective_at') || text.includes('prev')))
}

/** content 행 읽기 (kind, sort, id 순서). 예전 서버(예약 칸 없음)면 예전 열로 다시 읽습니다 */
export async function fetchContentRows(api: Api): Promise<unknown[]> {
  try {
    return asList(await api.select(CONTENT_TABLE, CONTENT_COLUMNS, { order: CONTENT_ORDER }), '콘텐츠')
  } catch (e) {
    if (!oldColumns(e)) throw e
  }
  return asList(await api.select(CONTENT_TABLE, CONTENT_OLD_COLUMNS, { order: CONTENT_ORDER }), '콘텐츠')
}

/** pets 행 읽기 (id 순서) */
export async function fetchPetRows(api: Api): Promise<unknown[]> {
  return asList(await api.select(PETS_TABLE, PET_COLUMNS, { order: 'id.asc' }), '펫')
}

export interface Season {
  /** 1부터 */
  id: number
  name: string
  started_at: string
}

/** 초기화 번호 줄 하나 (예전 이름 시즌) -> {id: 1 이상의 정수, name: 글자, started_at: 글자} 또는 null (파이썬 clean_season) */
export function cleanSeason(row: unknown): Season | null {
  const r = Array.isArray(row) ? row[0] : row
  if (r === null || typeof r !== 'object' || Array.isArray(r)) return null
  const d = r as Record<string, unknown>
  const id = d.id
  if (typeof id !== 'number' || !Number.isInteger(id) || id < 1) return null
  return { id, name: typeof d.name === 'string' ? d.name : '', started_at: typeof d.started_at === 'string' ? d.started_at : '' }
}

/** 지금 초기화 번호 (RPC current_season). 답의 모양이 이상하면 null. 서버 오류는 그대로 던집니다
 * (함수가 없는 예전 서버는 missingFunction(err): 부르는 쪽이 번호를 모르는 서버로 봄) */
export async function currentSeason(api: Api): Promise<Season | null> {
  return cleanSeason(await api.rpc('current_season'))
}
