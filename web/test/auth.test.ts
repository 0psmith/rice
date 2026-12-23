// 로그인 시험 (파이썬 net/auth.py 의 흐름은 supabase-js 가 대신하므로 여기서는 우리가 정하는 부분만):
// 돌아올 주소, 제공자 목록, 로그아웃, 사용자 알림, 프로필 (파이썬 net/account.py my_profile / create_profile).
// 진짜 서버에는 닿지 않습니다 (가짜 로그인 클라이언트와 가짜 서버).
import { describe, expect, it } from 'vitest'
import { SERVER } from '../src/core/data'
import { ApiError, AuthError } from '../src/net/api'
import { AccountError, type AuthClientLike, type AuthUser, EMAIL_MISSING_TEXT, EMAIL_UNVERIFIED_TEXT, checkNickname, makeAuth, redirectUrl, takeLoginError } from '../src/net/auth'
import { makeClient } from '../src/net/client'
import { FakeServer } from './fakeServer'

type Listener = (event: string, session: { user: Record<string, unknown> } | null) => void

/** supabase.auth 흉내: 어떤 사람이 로그인해 있는지, 받은 호출을 적어 둠 */
class FakeAuth {
  user: Record<string, unknown> | null = null
  oauth: { provider: string; redirectTo?: string }[] = []
  signOuts: unknown[] = []
  oauthError: { message: string; status?: number; code?: string } | null = null
  signOutError: { message: string } | null = null
  listeners = new Set<Listener>()
  unsubscribed = 0

  async getSession() {
    return { data: { session: this.user ? { user: this.user } : null }, error: null }
  }
  async signInWithOAuth(c: { provider: string; options?: { redirectTo?: string } }) {
    this.oauth.push({ provider: c.provider, redirectTo: c.options?.redirectTo })
    return { error: this.oauthError }
  }
  async signOut(o?: unknown) {
    this.signOuts.push(o)
    this.user = null
    return { error: this.signOutError }
  }
  onAuthStateChange(cb: Listener) {
    this.listeners.add(cb)
    return {
      data: {
        subscription: {
          unsubscribe: () => {
            this.listeners.delete(cb)
            this.unsubscribed++
          },
        },
      },
    }
  }
  emit(event: string) {
    for (const l of [...this.listeners]) l(event, this.user ? { user: this.user } : null)
  }
}

const sbUser = (id: string, over: Record<string, unknown> = {}) => ({
  id,
  email: `${id}@x.test`,
  app_metadata: { providers: ['google', 'kakao'] },
  identities: [{ provider: 'google' }, { provider: 'kakao' }],
  ...over,
})
const loc = (href: string) => {
  const u = new URL(href)
  return { origin: u.origin, pathname: u.pathname }
}

function setup(uid: string | null = 'u1') {
  const fa = new FakeAuth()
  const srv = new FakeServer()
  if (uid) fa.user = sbUser(uid)
  const auth = makeAuth({ auth: fa as unknown as AuthClientLike['auth'] }, srv.api(uid), loc('https://0psmith.github.io/rice/?code=abc#frag'))
  return { fa, srv, auth }
}

describe('로그인 실패로 돌아온 주소 takeLoginError', () => {
  const take = (tail: string) => {
    const replaced: string[] = []
    const text = takeLoginError(new URL(`https://a.test/${tail}`), { replaceState: (_d, _t, url) => void replaced.push(String(url)) })
    return { text, replaced }
  }
  it('이메일 미인증은 취소가 아니라 인증하라고 알리고, 주소에서 오류를 지움', () => {
    const q = 'error=access_denied&error_code=provider_email_needs_verification&error_description=Unverified+email+with+discord'
    expect(take(`?${q}#${q}&sb=`)).toEqual({ text: EMAIL_UNVERIFIED_TEXT, replaced: ['/'] })
    for (const code of ['email_address_not_authorized', 'over_email_send_rate_limit']) {
      expect(take(`?error=server_error&error_code=${code}`).text).toBe(EMAIL_UNVERIFIED_TEXT)
    }
    expect(take('?error=server_error&error_code=unexpected_failure&error_description=Error+sending+confirmation+email').text).toBe(EMAIL_UNVERIFIED_TEXT)
  })
  it('이메일 없음, 진짜 취소, 그 밖의 오류', () => {
    expect(take('?error=server_error&error_description=Error+getting+user+email+from+external+provider').text).toBe(EMAIL_MISSING_TEXT)
    expect(take('?error=access_denied&error_description=x').text).toBe('로그인을 취소했어요.')
    expect(take('?error=access_denied&error_code=user_banned&error_description=User+is+banned').text).toBe('로그인하지 못했어요 (User is banned)')
    expect(take('?error=server_error').text).toBe('로그인하지 못했어요 (알 수 없는 이유예요.)')
  })
  it('해시에만 있어도 읽고, 다른 쿼리는 남김', () => {
    expect(take('?demo=x#error=access_denied&sb=')).toEqual({ text: '로그인을 취소했어요.', replaced: ['/?demo=x'] })
  })
  it('오류가 없으면 주소를 건드리지 않음 (로그인 코드는 supabase-js 가 읽음)', () => {
    expect(take('?code=abc#frag')).toEqual({ text: '', replaced: [] })
  })
})

describe('돌아올 주소 redirectUrl', () => {
  it('지금 페이지 주소에서 쿼리와 해시를 뺌', () => {
    expect(redirectUrl(loc('https://0psmith.github.io/rice/?code=abc&x=1#frag'))).toBe('https://0psmith.github.io/rice/')
    expect(redirectUrl(loc('http://localhost:5173/'))).toBe('http://localhost:5173/')
    expect(redirectUrl(loc('http://localhost:5173/index.html#/shop'))).toBe('http://localhost:5173/index.html')
    expect(redirectUrl(loc('https://a.test'))).toBe('https://a.test/')
  })
})

describe('로그인', () => {
  it('제공자 세 개 (net/config.py 와 같음)', async () => {
    const { fa, auth } = setup(null)
    for (const p of SERVER.providers) await auth.signIn(p)
    expect(fa.oauth.map((o) => o.provider)).toEqual(['google', 'kakao', 'discord'])
    expect(fa.oauth.every((o) => o.redirectTo === 'https://0psmith.github.io/rice/')).toBe(true)
  })

  it('모르는 제공자는 보내지 않음', async () => {
    const { fa, auth } = setup(null)
    await expect(auth.signIn('github')).rejects.toThrow('로그인 방법')
    expect(fa.oauth).toEqual([])
  })

  it('서버가 거절하면 ApiError', async () => {
    const { fa, auth } = setup(null)
    fa.oauthError = { message: 'provider is not enabled', status: 400, code: 'validation_failed' }
    const e = await auth.signIn('google').catch((x) => x)
    expect(e).toBeInstanceOf(ApiError)
    expect([e.status, e.code, e.message]).toEqual([400, 'validation_failed', 'provider is not enabled'])
  })

  it('로그아웃은 이 브라우저만 (local), 서버에 알리지 못해도 괜찮음', async () => {
    const { fa, auth } = setup()
    await auth.signOut()
    expect(fa.signOuts).toEqual([{ scope: 'local' }])
    fa.signOutError = { message: 'offline' }
    await expect(auth.signOut()).resolves.toBeUndefined()
  })
})

describe('사용자 알림 onUser', () => {
  const settle = () => new Promise((r) => setTimeout(r, 0))

  it('로그인·로그아웃이 바뀔 때 사용자(또는 null)를 알림', async () => {
    const { fa, auth } = setup(null)
    const seen: (AuthUser | null)[] = []
    auth.onUser((u) => seen.push(u))
    fa.emit('INITIAL_SESSION')
    fa.user = sbUser('u9')
    fa.emit('SIGNED_IN')
    fa.user = null
    fa.emit('SIGNED_OUT')
    await settle()
    expect(seen).toEqual([null, { id: 'u9', email: 'u9@x.test', providers: ['google', 'kakao'] }, null])
  })

  it('알림은 supabase-js 의 콜백 밖에서 (콜백 안에서 서버를 부르면 막힘): 같은 틱에는 오지 않음', async () => {
    const { fa, auth } = setup()
    const seen: unknown[] = []
    auth.onUser((u) => seen.push(u))
    fa.emit('SIGNED_IN')
    expect(seen).toEqual([])
    await settle()
    expect(seen).toHaveLength(1)
  })

  it('이벤트 이름도 함께, 토큰만 새로 받은 때도 그대로 알림', async () => {
    const { fa, auth } = setup()
    const seen: string[] = []
    auth.onUser((_u, event) => seen.push(event))
    fa.emit('TOKEN_REFRESHED')
    await settle()
    expect(seen).toEqual(['TOKEN_REFRESHED'])
  })

  it('돌려받은 함수로 그만 받음 (이미 대기 중인 알림도 버림)', async () => {
    const { fa, auth } = setup()
    const seen: unknown[] = []
    const stop = auth.onUser((u) => seen.push(u))
    fa.emit('SIGNED_IN')
    stop()
    await settle()
    expect(seen).toEqual([])
    expect(fa.unsubscribed).toBe(1)
    fa.emit('SIGNED_IN')
    await settle()
    expect(seen).toEqual([])
  })

  it('currentUser: 지금 로그인한 사람 또는 null', async () => {
    expect(await setup().auth.currentUser()).toEqual({ id: 'u1', email: 'u1@x.test', providers: ['google', 'kakao'] })
    expect(await setup(null).auth.currentUser()).toBeNull()
  })

  it('로그인 방법은 identities 에서도 읽음', async () => {
    const { fa, auth } = setup()
    fa.user = sbUser('u1', { app_metadata: {}, identities: [{ provider: 'discord' }, { provider: 'discord' }] })
    expect((await auth.currentUser())?.providers).toEqual(['discord'])
  })
})

describe('닉네임 검사 (파이썬 check_nickname)', () => {
  it('앞뒤 빈칸을 빼고 2~12자', () => {
    expect(checkNickname('  쌀먹왕 ')).toBe('쌀먹왕')
    expect(checkNickname('ab')).toBe('ab')
    expect(checkNickname('가'.repeat(12))).toHaveLength(12)
    for (const bad of ['', ' ', '가', 'a'.repeat(13), null, undefined]) {
      expect(() => checkNickname(bad), String(bad)).toThrow(AccountError)
    }
  })

  it('글자 수는 눈에 보이는 글자 단위 (이모지 하나는 한 글자)', () => {
    expect(checkNickname('🍚'.repeat(12))).toBe('🍚'.repeat(12))
    expect(() => checkNickname('🍚'.repeat(13))).toThrow(AccountError)
  })

  it('보이지 않는 글자(제어 문자)는 안 됨, 합쳐 쓰는 글자는 하나로 합쳐 셈', () => {
    expect(() => checkNickname('쌀\u0000먹')).toThrow('쓸 수 없는')
    expect(() => checkNickname('쌀\u200b먹')).toThrow(AccountError) // 폭 없는 공백도 제어 문자 무리(Cf)
    expect(checkNickname('한글'.normalize('NFD'))).toBe('한글') // 풀어 쓴 한글도 합쳐서 한 글자씩 셈
    expect(checkNickname('한글한글한글한글한글한글'.normalize('NFD'))).toHaveLength(12)
    const e = (() => {
      try {
        checkNickname('a')
      } catch (x) {
        return x as AccountError
      }
    })()
    expect(e?.code).toBe('nickname_invalid')
    expect(e?.message).toBe('닉네임은 2자 이상으로 정해 주세요.')
    expect(() => checkNickname('가'.repeat(13))).toThrow('닉네임은 12자까지예요 (지금 13자).')
  })
})

describe('프로필', () => {
  it('myProfile: 아직 없으면(처음 로그인) null, 만든 뒤에는 프로필', async () => {
    const { srv, auth } = setup()
    srv.addUser('u1')
    expect(await auth.myProfile()).toBeNull()
    srv.addUser('u1', '쌀먹왕')
    expect(await auth.myProfile()).toMatchObject({ user_id: 'u1', nickname: '쌀먹왕', role: 'user' })
  })

  it('myProfile / createProfile: 로그인하지 않았으면 AuthError (서버에 묻지 않음)', async () => {
    const { srv, auth } = setup(null)
    await expect(auth.myProfile()).rejects.toBeInstanceOf(AuthError)
    await expect(auth.createProfile('쌀먹왕')).rejects.toBeInstanceOf(AuthError)
    expect(srv.requests).toHaveLength(0)
  })

  it('createProfile: 닉네임을 정리해 보내고 만든 프로필을 돌려받음', async () => {
    const { srv, auth } = setup()
    srv.addUser('u1')
    const p = await auth.createProfile('  쌀먹왕  ')
    expect(p).toMatchObject({ nickname: '쌀먹왕', role: 'user' })
    expect(srv.requests.find((r) => r.name === 'create_profile')?.args).toEqual({ nickname: '쌀먹왕' })
    expect(await auth.myProfile()).toMatchObject({ nickname: '쌀먹왕' })
  })

  it('createProfile: 이상한 닉네임은 서버에 보내지 않음', async () => {
    const { srv, auth } = setup()
    srv.addUser('u1')
    await expect(auth.createProfile('가')).rejects.toMatchObject({ code: 'nickname_invalid' })
    expect(srv.count('rpc', 'create_profile')).toBe(0)
  })

  it('createProfile: 이미 쓰는 닉네임은 nickname_taken (한국어 안내)', async () => {
    const { srv, auth } = setup()
    srv.addUser('other', '쌀먹왕')
    srv.addUser('u1')
    const e = await auth.createProfile('쌀먹왕').catch((x) => x)
    expect(e).toBeInstanceOf(AccountError)
    expect(e.code).toBe('nickname_taken')
    expect(e.message).toBe('이미 다른 사람이 쓰는 닉네임이에요.')
  })

  it('createProfile: 이미 프로필이 있으면 profile_exists 그대로 (ApiError)', async () => {
    const { srv, auth } = setup()
    srv.addUser('u1', '쌀먹왕')
    const e = await auth.createProfile('다른이름').catch((x) => x)
    expect(e).toBeInstanceOf(ApiError)
    expect(e.matches('profile_exists')).toBe(true)
    expect(e.text).toBe('이미 닉네임을 정했어요.')
  })

  it('createProfile: 서버 검사(SQLSTATE 23505 / 23514)도 닉네임 오류로', async () => {
    const { srv, auth } = setup()
    srv.addUser('u1')
    srv.rpcs.set('create_profile', () => {
      throw new ApiError(409, '23505', 'duplicate key')
    })
    expect(await auth.createProfile('쌀먹왕').catch((x) => x)).toMatchObject({ code: 'nickname_taken' })
    srv.rpcs.set('create_profile', () => {
      throw new ApiError(400, '23514', 'check')
    })
    expect(await auth.createProfile('쌀먹왕').catch((x) => x)).toMatchObject({ code: 'nickname_invalid' })
  })

  it('서버 답이 목록 하나여도, 빈 답이어도 읽음', async () => {
    const { srv, auth } = setup()
    srv.rpcs.set('my_profile', () => [{ user_id: 'u1', nickname: 'x' }])
    expect(await auth.myProfile()).toEqual({ user_id: 'u1', nickname: 'x' })
    srv.rpcs.set('my_profile', () => [])
    expect(await auth.myProfile()).toBeNull()
    srv.rpcs.set('my_profile', () => ({}))
    expect(await auth.myProfile()).toBeNull()
  })
})

describe('빈 계정 지우기 cleanupNew (Edge Function account-cleanup-new)', () => {
  function withFunctions(reply: () => Promise<{ data: unknown; error: { message?: string; context?: unknown } | null }>, uid: string | null = 'u1') {
    const fa = new FakeAuth()
    if (uid) fa.user = sbUser(uid)
    const calls: [string, unknown][] = []
    const functions = {
      invoke: (name: string, options?: { body?: Record<string, unknown> }) => {
        calls.push([name, options?.body])
        return reply()
      },
    }
    const auth = makeAuth({ auth: fa as unknown as AuthClientLike['auth'], functions }, new FakeServer().api(uid), loc('https://a.test/'))
    return { auth, calls }
  }

  it('{ok: true} 면 끝 (빈 본문으로 부름)', async () => {
    const { auth, calls } = withFunctions(async () => ({ data: { ok: true }, error: null }))
    await auth.cleanupNew()
    expect(calls).toEqual([['account-cleanup-new', {}]])
  })

  it('이미 쓰던 계정이면 AccountError(not_new)', async () => {
    const context = { json: async () => ({ error: 'not_new' }) }
    const { auth } = withFunctions(async () => ({ data: null, error: { message: 'Edge Function returned a non-2xx status code', context } }))
    await expect(auth.cleanupNew()).rejects.toMatchObject({ code: 'not_new' })
  })

  it('로그인하지 않았으면 부르지 않음, 이상한 답은 bad_reply', async () => {
    const anon = withFunctions(async () => ({ data: { ok: true }, error: null }), null)
    await expect(anon.auth.cleanupNew()).rejects.toBeInstanceOf(AuthError)
    expect(anon.calls).toEqual([])
    const odd = withFunctions(async () => ({ data: 'hello', error: null }))
    await expect(odd.auth.cleanupNew()).rejects.toMatchObject({ code: 'bad_reply' })
  })
})

describe('진짜 클라이언트와 맞음', () => {
  it('supabase-js 클라이언트를 그대로 makeAuth 에 넘길 수 있음 (타입 점검)', () => {
    const real: AuthClientLike = makeClient({ storage: { getItem: () => null, setItem: () => {}, removeItem: () => {} }, detectSessionInUrl: false, autoRefreshToken: false })
    expect(makeAuth(real, new FakeServer().api(), loc('https://a.test/'))).toBeTruthy()
  })
})

describe('진짜 supabase-js 의 켤 때 알림 (INITIAL_SESSION)', () => {
  // 온라인 서비스는 첫 알림을 받아야 로그인 상태를 안 것으로 보고, 그 전에 흔든 보석을 들고 있다가 길을 정합니다 (app/online.ts releaseShake).
  // 그래서 로그인 기억이 없거나 깨졌어도 첫 알림(null)이 꼭 와야 합니다. 서버에는 닿지 않습니다 (fetch 가 늘 실패).
  // fetch: 기본은 늘 닿지 않음. 만료된 기억은 서버가 '다시 받을 수 없는 토큰'(400)이라고 답하는 경우로 봄
  // (오프라인에서 만료된 기억이면 supabase-js 가 토큰 새로 받기를 몇 번 다시 해 보느라 첫 알림이 약 25초 늦게 옵니다. 그래도 옴)
  function realAuth(stored: Record<string, string>, fetch?: typeof globalThis.fetch) {
    const mem = new Map(Object.entries(stored))
    const client = makeClient({
      url: 'http://127.0.0.1:9',
      storage: { getItem: (k) => mem.get(k) ?? null, setItem: (k, v) => void mem.set(k, v), removeItem: (k) => void mem.delete(k) },
      fetch:
        fetch ??
        (async () => {
          throw new TypeError('오프라인 (시험)')
        }),
      detectSessionInUrl: false,
      autoRefreshToken: false,
    })
    return makeAuth(client, new FakeServer().api(), loc('https://a.test/'))
  }
  function first(auth: ReturnType<typeof makeAuth>): Promise<[AuthUser | null, string]> {
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => reject(new Error('첫 알림이 오지 않음')), 3000)
      const stop = auth.onUser((u, e) => {
        clearTimeout(timer)
        stop()
        resolve([u, e])
      })
    })
  }

  it('로그인 기억이 없으면 null 로 한 번 알림', async () => {
    expect(await first(realAuth({}))).toEqual([null, 'INITIAL_SESSION'])
  })

  it('로그인 기억이 깨졌거나 만료돼 새로 받지 못해도 첫 알림(null)은 옴', async () => {
    const [u, e] = await first(realAuth({ 'sb-127-auth-token': '{깨진 글' }))
    expect([u, e]).toEqual([null, 'INITIAL_SESSION'])
    const expired = JSON.stringify({
      access_token: 'x',
      refresh_token: 'y',
      token_type: 'bearer',
      expires_in: 3600,
      expires_at: 1,
      user: { id: 'u1', aud: 'authenticated', app_metadata: {}, user_metadata: {}, created_at: '2026-01-01T00:00:00Z' },
    })
    const refused = async () =>
      new Response(JSON.stringify({ code: 400, error_code: 'refresh_token_not_found', msg: 'Invalid Refresh Token' }), {
        status: 400,
        headers: { 'Content-Type': 'application/json' },
      })
    // 이때 첫 알림은 SIGNED_OUT 일 수도 있음 (어느 쪽이든 '로그인 안 함'을 알게 됨)
    const [u2] = await first(realAuth({ 'sb-127-auth-token': expired }, refused))
    expect(u2).toBeNull()
  })
})
