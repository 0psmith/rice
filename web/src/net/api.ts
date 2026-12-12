// 서버와 이야기하는 통로의 약속 (파이썬 net/client.py 의 오류 이름과 RPC·표 읽기·쓰기 모양).
// 이 파일은 supabase-js 를 모릅니다: 진짜 통로(client.ts 의 makeApi)와 시험용 가짜 서버(test/fakeServer.ts)가 같은 Api 를 구현하고,
// 서버 일을 하는 모듈(policy, feeds, auth, 앞으로의 동기화)은 Api 만 받아 씁니다 (그래서 시험에서 진짜 서버에 닿지 않습니다).
//
// 파이썬과 다른 점:
//  - 통신 재시도·시간 제한은 supabase-js(와 브라우저 fetch)에 맡깁니다. 여기서는 오류 모양만 맞춥니다.
//  - 저장소(Storage) 올리기·Edge Function 은 웹 1차에서 쓰지 않아 Api 에 없습니다 (그림은 공개 주소로 읽기만 함: core/content.ts serverFileUrl).

/** 서버(또는 그 앞의 프록시)에 닿지 않음. 게임은 오프라인처럼 계속합니다. str 은 화면에 보여 줄 수 있는 한국어 */
export const OFFLINE_TEXT = '서버에 연결하지 못했어요. 인터넷 연결을 확인해 주세요.'
export const BLOCKED_TEXT = '서버 대신 다른 곳(회사·학교 네트워크의 차단 안내 등)이 응답했어요. 인터넷 연결을 확인해 주세요.'

/** 온라인 기능의 모든 실패. message 는 화면에 보여 줄 수 있는 한국어 */
export class OnlineError extends Error {
  constructor(message: string) {
    super(message)
    this.name = new.target.name
  }
}

/** 서버에 닿지 않음 (인터넷 끊김, 서버 일시 정지, 프록시가 막음) */
export class NetError extends OnlineError {
  constructor(
    message: string = OFFLINE_TEXT,
    readonly cause?: unknown,
  ) {
    super(message)
  }
}

/** 서버가 요청을 거절함. status = HTTP 상태, code = 오류 코드(PostgREST 의 SQLSTATE 등),
 * message = 서버가 보낸 글 (raise exception 으로 낸 'nickname_taken' 같은 값, 파이썬 ApiError.message 와 같음),
 * details = 서버가 덧붙인 글 (예: season_changed 의 지금 초기화 번호). 화면에 보일 한국어는 text (파이썬의 str(err)) */
export class ApiError extends OnlineError {
  readonly text: string
  constructor(
    readonly status: number,
    readonly code: string = '',
    message: string = '',
    readonly details: unknown = null,
    readonly hint: unknown = null,
  ) {
    super(message)
    this.text = friendly(status, code, message)
  }

  /** 오류 이름(nickname_taken 등)이 code 나 서버가 보낸 글과 같으면 true (파이썬 matches) */
  matches(...names: string[]): boolean {
    return names.some((n) => n !== '' && (n === this.code || n === this.message))
  }
}

/** 로그인이 필요하거나 토큰이 더 이상 맞지 않음 (401). 다시 로그인해야 합니다. */
export class AuthError extends ApiError {}

/** 서버가 보내는 오류 이름 -> 화면 글 (파이썬 net/client.py MESSAGES 와 같은 말투. 웹이 쓰는 것만) */
const MESSAGES: Record<string, string> = {
  nickname_taken: '이미 다른 사람이 쓰는 닉네임이에요.',
  nickname_invalid: '닉네임은 2~12자로 정해 주세요.',
  not_authenticated: '로그인이 필요해요.',
  not_logged_in: '로그인이 필요해요.',
  profile_exists: '이미 닉네임을 정했어요.',
  no_profile: '먼저 닉네임을 정해 주세요.',
  save_version_older: '다른 기기에서 더 새 버전으로 저장한 기록이 있어요. 쌀먹을 새로 고쳐 주세요.',
  flow_state_expired: '로그인 시간이 지났어요. 다시 해 주세요.',
  flow_state_not_found: '로그인 정보를 찾지 못했어요. 다시 해 주세요.',
  refresh_token_not_found: '로그인이 풀렸어요. 다시 로그인해 주세요.',
  refresh_token_already_used: '로그인이 풀렸어요. 다시 로그인해 주세요.',
  session_not_found: '로그인이 풀렸어요. 다시 로그인해 주세요.',
}

/** ApiError 를 화면에 보여 줄 한국어로 (파이썬 friendly) */
export function friendly(status: number, code: string, message: string): string {
  for (const name of [message, code]) {
    if (Object.hasOwn(MESSAGES, name)) return MESSAGES[name]
  }
  if (status === 401) return '로그인이 풀렸어요. 다시 로그인해 주세요.'
  if (status === 403) return '이 일을 할 권한이 없어요.'
  if (status === 404) return '서버에서 찾지 못했어요.'
  if (status === 429) return '요청이 너무 많아요. 잠시 뒤에 다시 해 주세요.'
  if (status >= 500) return '서버에 문제가 생겼어요. 잠시 뒤에 다시 해 주세요.'
  return '서버가 요청을 받아 주지 않았어요.'
}

/** 오류 응답(PostgREST 의 {code, message, details, hint})을 ApiError(401 이면 AuthError)로 */
export function apiErrorFrom(status: number, body: unknown): ApiError {
  let code = ''
  let message = ''
  let details: unknown = null
  let hint: unknown = null
  if (body !== null && typeof body === 'object' && !Array.isArray(body)) {
    const b = body as Record<string, unknown>
    // PostgREST: {code, message, details, hint}, Auth: {error_code, msg} / {error, error_description}
    const errCode = typeof b.error_code === 'string' ? b.error_code : ''
    code = errCode || (typeof b.code === 'string' ? b.code : '')
    const m = b.message ?? b.msg ?? b.error_description ?? b.error ?? ''
    message = typeof m === 'string' ? m : String(m)
    if (!code && typeof b.error === 'string') code = b.error
    details = b.details ?? null
    hint = b.hint ?? null
  }
  return status === 401 ? new AuthError(status, code, message, details, hint) : new ApiError(status, code, message, details, hint)
}

/** 서버에 그 RPC 가 없음 (이 기능을 올리지 않은 예전 서버): PostgREST 404 / PGRST202 (파이썬 missing_function) */
export function missingFunction(err: unknown): boolean {
  return err instanceof ApiError && (err.status === 404 || err.code === 'PGRST202')
}

/** PostgREST 필터: {열: 'eq.값'} 처럼 연산자와 값을 점으로 이은 글 */
export type Filters = Record<string, string>

/** 필터: 같음 (예: {user_id: eq(uid)}) */
export function eq(value: string | number): string {
  return `eq.${value}`
}

/** 필터: 목록 안 (값에 쉼표·괄호·빈칸이 있으면 따옴표로 묶음) */
export function inList(values: readonly (string | number)[]): string {
  const q = (v: string | number) => {
    const s = String(v)
    return /[,()" ]/.test(s) ? `"${s.replace(/\\/g, '\\\\').replace(/"/g, '\\"')}"` : s
  }
  return `in.(${values.map(q).join(',')})`
}

export interface SelectOptions {
  /** 필터: {user_id: eq(uid)} */
  filters?: Filters
  /** 정렬: 'kind.asc,sort.asc,id.asc' */
  order?: string
  limit?: number
}

/** 서버 통로. 진짜는 client.ts 의 makeApi(supabase 클라이언트), 시험은 test/fakeServer.ts 의 FakeServer.api(사용자).
 * 실패는 모두 OnlineError 계열로 던집니다 (닿지 않으면 NetError, 거절은 ApiError/AuthError). */
export interface Api {
  /** 데이터베이스 함수 부르기. 돌려준 값 그대로 (함수가 아무것도 안 주면 null) */
  rpc(name: string, args?: Record<string, unknown>): Promise<unknown>
  /** 행 목록 (없으면 빈 목록) */
  select(table: string, columns?: string, options?: SelectOptions): Promise<unknown[]>
  /** filters 에 맞는 행을 고침. 필터 없이 모든 행을 고치는 일은 막습니다. 고친 행 (returning=false 면 빈 목록) */
  update(table: string, values: Record<string, unknown>, filters: Filters, options?: { returning?: boolean }): Promise<unknown[]>
  /** 있으면 고치고 없으면 넣기. onConflict: 겹침을 볼 열 (기본은 기본 키) */
  upsert(
    table: string,
    rows: Record<string, unknown> | Record<string, unknown>[],
    options?: { onConflict?: string; returning?: boolean },
  ): Promise<unknown[]>
}
