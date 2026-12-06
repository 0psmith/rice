// 진짜 서버 통로: supabase-js 클라이언트(makeClient)와 그 위의 얇은 Api(makeApi). 파이썬 net/client.py 의 REST 쪽을 대신합니다.
// - 헤더: apikey(공개용 키)는 늘 보내고, Authorization: Bearer 에는 로그인한 사람의 토큰만 넣습니다.
//   새 공개용 키(sb_publishable_…)는 JWT 가 아니라서 Bearer 로 보내면 안 됩니다 (파이썬 client.py 와 같은 규칙).
//   supabase-js 는 로그인하지 않았을 때 공개 키를 Bearer 로도 붙이므로(REST·Auth 요청), 가운데 fetch(stripKeyBearer)가 그것만 뺍니다.
//   로그인한 사람의 토큰은 건드리지 않습니다.
// - 로그인(PKCE)·토큰 새로 받기·여러 탭 잠금은 supabase-js 가 합니다. 401 을 만나면 파이썬처럼 토큰을 다시 받아 한 번 더 하지 않습니다
//   (supabase-js 가 만료 전에 미리 새로 받음). 401 은 AuthError 로 알리고 부르는 쪽이 다시 로그인하게 안내합니다.
// - 재시도: 브라우저 fetch 와 supabase-js 기본(읽기만 503·520 에서 몇 번)에 맡깁니다. 올리기(쓰기)는 다시 시도하지 않습니다.
// - 오류: 서버가 거절하면 ApiError(401 이면 AuthError), 닿지 않으면 NetError, 프록시·로그인 페이지가 HTML 로 대신 답해도 NetError (api.ts).
import { createClient, type SupabaseClient } from '@supabase/supabase-js'
import { SERVER } from '../core/data'
import { type Api, ApiError, BLOCKED_TEXT, type Filters, NetError, apiErrorFrom } from './api'

export * from './api'

export interface ClientOptions {
  /** 시험용: 서버 주소·키·fetch·로그인 기억 저장소를 바꿔 끼움 */
  url?: string
  key?: string
  fetch?: typeof fetch
  storage?: { getItem(k: string): string | null; setItem(k: string, v: string): void; removeItem(k: string): void }
  /** 기본 true: 로그인에서 돌아온 주소의 ?code= 를 읽음 */
  detectSessionInUrl?: boolean
  /** 기본 true */
  autoRefreshToken?: boolean
}

/** fetch 를 감싸 Authorization 이 공개 키 그대로(Bearer <키>)일 때만 그 헤더를 뺍니다 (apikey 헤더는 그대로) */
export function stripKeyBearer(key: string, inner: typeof fetch = (...a) => fetch(...a)): typeof fetch {
  return ((input: RequestInfo | URL, init?: RequestInit) => {
    const headers = new Headers(init?.headers ?? (input instanceof Request ? input.headers : undefined))
    if (headers.get('Authorization') !== `Bearer ${key}`) return inner(input, init)
    headers.delete('Authorization')
    return inner(input, { ...init, headers })
  }) as typeof fetch
}

/** supabase-js 클라이언트 (PKCE 로그인, 로그인 기억, 주소의 로그인 코드 읽기) */
export function makeClient(options: ClientOptions = {}): SupabaseClient {
  const key = options.key ?? SERVER.key
  return createClient(options.url ?? SERVER.url, key, {
    auth: {
      flowType: 'pkce',
      persistSession: true,
      detectSessionInUrl: options.detectSessionInUrl ?? true,
      autoRefreshToken: options.autoRefreshToken ?? true,
      ...(options.storage ? { storage: options.storage } : {}),
    },
    global: { fetch: stripKeyBearer(key, options.fetch) },
  })
}

interface Result {
  data: unknown
  error: { message?: string; code?: string; details?: unknown; hint?: unknown } | null
  status: number
}

function looksLikeHtml(text: unknown): boolean {
  return typeof text === 'string' && /^\s*<(!doctype|html|head|body)/i.test(text)
}

/** supabase-js 의 {data, error, status} -> 데이터 또는 던지는 오류 */
function unwrap(res: Result): unknown {
  const { error, status } = res
  if (error === null) return res.data
  // 프록시·로그인 페이지가 HTML 로 대신 답함 (Supabase 는 HTML 을 보내지 않음): 상태 번호와 상관없이 오프라인처럼
  if (looksLikeHtml(error.message)) throw new NetError(BLOCKED_TEXT)
  // 연결이 안 됨 (supabase-js 는 fetch 실패를 status 0 의 오류로 돌려줌)
  if (status === 0) throw new NetError(undefined, error)
  // 성공(2xx)인데 JSON 이 아니었음
  if (status >= 200 && status < 300) throw new ApiError(status, 'bad_json', '응답 모양이 이상해요')
  throw apiErrorFrom(status, { code: error.code, message: error.message, details: error.details, hint: error.hint })
}

/** 'eq.값' -> ['eq', '값'] */
function splitFilter(spec: string): [string, string] {
  const dot = spec.indexOf('.')
  return dot < 0 ? ['eq', spec] : [spec.slice(0, dot), spec.slice(dot + 1)]
}

type FilterBuilder = { filter(column: string, operator: string, value: unknown): FilterBuilder }

function applyFilters<T>(q: T, filters: Filters | undefined): T {
  let cur = q as unknown as FilterBuilder
  for (const [col, spec] of Object.entries(filters ?? {})) {
    const [op, value] = splitFilter(spec)
    cur = cur.filter(col, op, value)
  }
  return cur as unknown as T
}

/** supabase-js 클라이언트를 Api 로 (표 읽기·고치기·넣고고치기, RPC) */
export function makeApi(client: SupabaseClient): Api {
  return {
    async rpc(name, args) {
      return unwrap((await client.rpc(name, args ?? {})) as Result)
    },

    async select(table, columns = '*', options = {}) {
      let q = applyFilters(client.from(table).select(columns), options.filters)
      for (const part of (options.order ?? '').split(',').filter(Boolean)) {
        const [col, dir] = part.trim().split('.')
        q = q.order(col, { ascending: dir !== 'desc' })
      }
      if (options.limit !== undefined) q = q.limit(options.limit)
      const rows = unwrap((await q) as Result)
      if (rows === null || rows === undefined) return []
      if (!Array.isArray(rows)) throw new ApiError(200, 'bad_json', '응답 모양이 이상해요')
      return rows
    },

    async update(table, values, filters, options = {}) {
      if (Object.keys(filters).length === 0) throw new Error('update 에는 필터가 필요해요')
      const base = applyFilters(client.from(table).update(values), filters)
      const rows = unwrap((await (options.returning === false ? base : base.select())) as Result)
      return Array.isArray(rows) ? rows : []
    },

    async upsert(table, rows, options = {}) {
      const base = client.from(table).upsert(rows, options.onConflict ? { onConflict: options.onConflict } : undefined)
      const out = unwrap((await (options.returning === false ? base : base.select())) as Result)
      return Array.isArray(out) ? out : []
    },
  }
}
