// 로그인과 내 프로필 (파이썬 net/auth.py 의 흐름은 supabase-js 가 대신하고, 여기서는 웹이 정하는 부분만: 돌아올 주소, 제공자,
// 사용자 알림, 닉네임 검사, 프로필 RPC. 파이썬 net/account.py 의 my_profile / create_profile).
// - 로그인 방법: Google·Kakao·Discord (SERVER.providers, net/config.py 와 같음). Supabase Auth PKCE: signInWithOAuth 가 제공자 화면으로 보내고,
//   로그인하고 돌아오면 supabase-js(detectSessionInUrl)가 주소의 ?code= 를 읽어 세션을 만듭니다.
// - 토큰은 supabase-js 가 localStorage 에 둡니다 (여러 탭이면 잠금으로 새로 받기 한 번만).
// - 계정 합치기·삭제·로그인 방법 연결은 웹 1차에서 하지 않습니다. 서버 함수(Edge Function)는 닉네임 화면의 [다른 계정으로 로그인]에서
//   방금 만들어진 빈 계정을 지울 때(account-cleanup-new, PC 의 '빈 계정 지우기'와 같음)만 부릅니다.
import { SERVER } from '../core/data'
import { pyStrip } from '../core/farm'
import { type Api, ApiError, AuthError, NetError, OnlineError, friendly } from './api'

/** 서버가 알려 주는 로그인한 사람 (supabase 사용자에서 필요한 것만) */
export interface AuthUser {
  id: string
  email: string | null
  /** 로그인 방법 ('google' 등) */
  providers: string[]
}

interface SbUser {
  id: string
  email?: string | null
  app_metadata?: { providers?: unknown }
  identities?: { provider?: unknown }[] | null
}
interface SbError {
  message: string
  status?: number
  code?: string
}

/** supabase-js 클라이언트에서 쓰는 부분만 (시험에서 가짜를 넣음. 진짜 SupabaseClient 가 그대로 맞음) */
export interface AuthClientLike {
  auth: {
    getSession(): Promise<{ data: { session: { user: SbUser } | null } }>
    signInWithOAuth(credentials: { provider: 'google' | 'kakao' | 'discord'; options?: { redirectTo?: string } }): Promise<{ error: SbError | null }>
    signOut(options?: { scope?: 'local' | 'global' | 'others' }): Promise<{ error: SbError | null }>
    onAuthStateChange(callback: (event: string, session: { user: SbUser } | null) => void): { data: { subscription: { unsubscribe(): void } } }
  }
  /** Edge Function 부르기 (빈 계정 지우기에만 씀). 로그인한 사람의 토큰을 supabase-js 가 Bearer 로 붙임 */
  functions?: {
    invoke(name: string, options?: { body?: Record<string, unknown> }): Promise<{ data: unknown; error: { message?: string; context?: unknown } | null }>
  }
}

/** 지금 페이지의 주소 쪽 (window.location 의 일부) */
export interface LocationLike {
  origin: string
  pathname: string
}

/** 로그인하고 돌아올 주소: 지금 페이지 주소에서 쿼리와 해시를 뺀 것 (Supabase 의 Redirect URLs 에 넣어 둔 주소와 같아야 함) */
export function redirectUrl(where: LocationLike = globalThis.location): string {
  return where.origin + where.pathname
}

// ---------- 로그인 실패로 돌아옴 (이슈 #312, 글과 규칙은 파이썬 net/auth.py _known_problem 과 같음) ----------
export const EMAIL_UNVERIFIED_TEXT = '그 계정의 이메일이 아직 인증되지 않았어요. 로그인한 서비스(디스코드 등)에서 이메일 인증을 마친 뒤 다시 해 주세요.'
export const EMAIL_MISSING_TEXT = '그 계정의 이메일을 받지 못했어요. 로그인한 서비스(디스코드 등)에 이메일을 등록하고 인증한 뒤 다시 해 주세요.'
const EMAIL_UNVERIFIED_CODES = ['provider_email_needs_verification', 'email_address_not_authorized', 'over_email_send_rate_limit', 'email_not_confirmed']
const ERROR_KEYS = ['error', 'error_code', 'error_description']

/** 로그인에 실패해 돌아온 주소(?error=…, #error=…)의 안내 글 (오류가 없으면 ''). 새로 고쳐도 다시 보이지 않게 주소에서 오류를 지웁니다.
 * supabase-js 도 주소를 읽으므로 클라이언트를 만들기 전에 부릅니다. ?code= 는 건드리지 않습니다 */
export function takeLoginError(
  where: { pathname: string; search: string; hash: string } = globalThis.location,
  history: { replaceState(data: unknown, unused: string, url: string): void } = globalThis.history,
): string {
  const query = new URLSearchParams(where.search)
  const hash = new URLSearchParams(where.hash.replace(/^#/, ''))
  const has = (q: URLSearchParams) => q.has('error') || q.has('error_code')
  if (!has(query) && !has(hash)) return ''
  const from = has(query) ? query : hash
  const [error, code, desc] = ERROR_KEYS.map((k) => from.get(k) ?? '')
  const keepHash = has(hash) ? '' : where.hash
  for (const k of ERROR_KEYS) query.delete(k)
  const rest = query.toString()
  history.replaceState(null, '', where.pathname + (rest ? `?${rest}` : '') + keepHash)

  if (EMAIL_UNVERIFIED_CODES.includes(code) || desc.startsWith('Error sending confirmation email')) return EMAIL_UNVERIFIED_TEXT
  if (desc.startsWith('Error getting user email from external provider')) return EMAIL_MISSING_TEXT
  if (error === 'access_denied' && !code) return '로그인을 취소했어요.' // 이메일 미인증·막힌 계정도 access_denied 지만 error_code 가 있음
  return `로그인하지 못했어요 (${desc || '알 수 없는 이유예요.'})`
}

// ---------- 닉네임 ----------
export const NICK_MIN = 2
export const NICK_MAX = 12

/** 계정 일 실패. code: nickname_taken / nickname_invalid / not_authenticated 등. message 는 화면에 보여 줄 한국어 */
export class AccountError extends OnlineError {
  constructor(
    readonly code: string,
    message?: string,
  ) {
    super(message ?? friendly(400, code, code))
  }
}

/** 보낼 모양의 닉네임: NFC 로 맞추고 앞뒤 공백을 뺌 (검사는 하지 않음, 파이썬 clean_nickname) */
export function cleanNickname(nickname: unknown): string {
  return pyStrip((typeof nickname === 'string' ? nickname : '').normalize('NFC'))
}

/** cleanNickname 한 닉네임의 문제 글 (없으면 ''). 길이는 글자 수(한글·영문 모두 1자, 코드 포인트)로 셉니다.
 * 서버(profiles 트리거 profiles_check_nickname, char_length 2~12)와 같은 규칙이고, 겹치는지는 서버가 봅니다 (파이썬 nickname_problem) */
export function nicknameProblem(nick: string): string {
  const length = [...nick].length
  if (length < NICK_MIN) return `닉네임은 ${NICK_MIN}자 이상으로 정해 주세요.`
  if (length > NICK_MAX) return `닉네임은 ${NICK_MAX}자까지예요 (지금 ${length}자).`
  if (/\p{C}/u.test(nick)) return '닉네임에 쓸 수 없는 글자가 있어요.'
  return ''
}

/** 앞뒤 공백을 뺀 닉네임. 2~12자(글자 하나씩 셈)가 아니거나 보이지 않는 글자(제어 문자)가 있으면 AccountError('nickname_invalid').
 * 겹치는지는 서버가 봅니다 (파이썬 check_nickname) */
export function checkNickname(nickname: unknown): string {
  const nick = cleanNickname(nickname)
  const problem = nicknameProblem(nick)
  if (problem) throw new AccountError('nickname_invalid', problem)
  return nick
}

// PostgREST 가 보내는 SQLSTATE 중 닉네임에 해당하는 것 (겹침 / 검사 조건 위반)
const SQLSTATE: Record<string, string> = { '23505': 'nickname_taken', '23514': 'nickname_invalid' }

/** ApiError -> AccountError (알려진 이름이면 그 code, 아니면 원래 오류 그대로) */
function mapAccountError(e: unknown): unknown {
  if (!(e instanceof ApiError) || e instanceof AuthError) return e
  for (const name of ['nickname_taken', 'nickname_invalid', 'not_new', 'not_authenticated']) {
    if (e.matches(name)) return new AccountError(name)
  }
  if (Object.hasOwn(SQLSTATE, e.code)) return new AccountError(SQLSTATE[e.code])
  return e
}

/** RPC 가 행 하나를 돌려주는 모양 (객체, [객체], [], null)을 객체 또는 null 로 */
function oneRow(rows: unknown): Record<string, unknown> | null {
  const r = Array.isArray(rows) ? rows[0] : rows
  return r !== null && typeof r === 'object' && !Array.isArray(r) && Object.keys(r).length > 0 ? (r as Record<string, unknown>) : null
}

function toUser(u: SbUser | null | undefined): AuthUser | null {
  if (!u || typeof u.id !== 'string') return null
  const fromMeta = Array.isArray(u.app_metadata?.providers) ? (u.app_metadata.providers as unknown[]) : []
  const fromIdentities = (u.identities ?? []).map((i) => i?.provider)
  const providers = [...new Set([...fromMeta, ...fromIdentities].filter((p): p is string => typeof p === 'string'))]
  return { id: u.id, email: typeof u.email === 'string' ? u.email : null, providers }
}

export interface Auth {
  /** 해당 제공자 로그인 화면으로 보냄 (돌아올 주소는 지금 페이지). 모르는 제공자는 던짐 */
  signIn(provider: string): Promise<void>
  /** 이 브라우저만 로그아웃 (서버에 알리지 못해도 괜찮음) */
  signOut(): Promise<void>
  /** 로그인한 사람이 바뀔 때(켤 때 포함) 알림. 돌려준 함수로 그만 받음 */
  onUser(cb: (user: AuthUser | null, event: string) => void): () => void
  /** 지금 로그인한 사람 또는 null */
  currentUser(): Promise<AuthUser | null>
  /** 내 프로필 {user_id, nickname, role, public_rank, ...}. 아직 없으면(처음 로그인) null. 로그인하지 않았으면 AuthError */
  myProfile(): Promise<Record<string, unknown> | null>
  /** 처음 로그인한 사람의 프로필을 만듦. 만든 프로필 */
  createProfile(nickname: string): Promise<Record<string, unknown> | null>
  /** 방금 만들어진 빈 계정(프로필 없음, 15분 안)을 서버에서 지움 (파이썬 net/account.py cleanup_new_account 의 Edge Function
   * account-cleanup-new). 이미 쓰던 계정이면 AccountError('not_new'). 로그아웃은 하지 않음 (부르는 쪽이 함) */
  cleanupNew(): Promise<void>
}

/** client: supabase-js 클라이언트(makeClient()), api: 로그인한 통로(makeApi(client)), where: 지금 페이지 주소 */
export function makeAuth(client: AuthClientLike, api: Api, where: LocationLike = globalThis.location): Auth {
  async function currentUser(): Promise<AuthUser | null> {
    const { data } = await client.auth.getSession()
    return toUser(data.session?.user)
  }

  async function needLogin(): Promise<void> {
    if ((await currentUser()) === null) throw new AuthError(401, 'not_authenticated', 'not_authenticated')
  }

  return {
    async signIn(provider) {
      if (!SERVER.providers.includes(provider)) throw new OnlineError('알 수 없는 로그인 방법이에요.')
      const { error } = await client.auth.signInWithOAuth({
        provider: provider as 'google' | 'kakao' | 'discord',
        options: { redirectTo: redirectUrl(where) },
      })
      if (error) throw new ApiError(error.status ?? 400, error.code ?? '', error.message)
    },

    async signOut() {
      await client.auth.signOut({ scope: 'local' }) // 서버에 알리지 못해도 이 브라우저의 로그인은 지워짐
    },

    onUser(cb) {
      let active = true
      // 콜백 안에서 바로 서버를 부르면 supabase-js 의 잠금에 막히므로, 다음 틱에 알립니다
      const { data } = client.auth.onAuthStateChange((event, session) => {
        const user = toUser(session?.user)
        setTimeout(() => {
          if (active) cb(user, event)
        }, 0)
      })
      return () => {
        active = false
        data.subscription.unsubscribe()
      }
    },

    currentUser,

    async myProfile() {
      await needLogin()
      try {
        return oneRow(await api.rpc('my_profile'))
      } catch (e) {
        throw mapAccountError(e)
      }
    },

    async createProfile(nickname) {
      const nick = checkNickname(nickname)
      await needLogin()
      try {
        return oneRow(await api.rpc('create_profile', { nickname: nick }))
      } catch (e) {
        throw mapAccountError(e)
      }
    },

    async cleanupNew() {
      if (!client.functions) throw new OnlineError('빈 계정을 지울 수 없어요.')
      await needLogin()
      let res: Awaited<ReturnType<NonNullable<AuthClientLike['functions']>['invoke']>>
      try {
        res = await client.functions.invoke('account-cleanup-new', { body: {} })
      } catch (e) {
        throw new NetError(undefined, e)
      }
      if (res.error) {
        // 서버가 {error: "<코드>"} 로 거절함 (not_new, unauthorized 등). 답을 못 읽으면 닿지 않은 것으로 봄
        let code = ''
        const ctx = res.error.context as { json?: () => Promise<unknown> } | undefined
        try {
          const body = await ctx?.json?.()
          if (body !== null && typeof body === 'object' && typeof (body as { error?: unknown }).error === 'string') code = (body as { error: string }).error
        } catch {
          // 답이 JSON 이 아님
        }
        if (!code) throw new NetError()
        throw new AccountError(code)
      }
      const d = res.data
      if (d === null || typeof d !== 'object' || !(d as { ok?: unknown }).ok) throw new AccountError('bad_reply', '서버 응답 모양이 이상해요.')
    },
  }
}
