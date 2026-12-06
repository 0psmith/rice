// 진짜 supabase-js 클라이언트(makeClient / makeApi)를 가짜 fetch 에 물려, 보내는 요청의 모양과 오류 바꾸기를 확인합니다.
// 진짜 서버에는 닿지 않습니다 (fetch 를 시험이 갈아 끼움).
import { describe, expect, it } from 'vitest'
import { SERVER } from '../src/core/data'
import { ApiError, AuthError, BLOCKED_TEXT, NetError, eq, inList, missingFunction } from '../src/net/api'
import { makeApi, makeClient, stripKeyBearer } from '../src/net/client'

interface Call {
  url: URL
  method: string
  headers: Headers
  body: string | null
}

type Answer = { status?: number; body?: unknown; text?: string; headers?: Record<string, string> } | Error

/** 받은 요청을 적어 두고 정해 둔 답을 돌려주는 가짜 fetch. 답을 여러 개 주면 차례로 (마지막 것을 계속) */
function stub(...answers: Answer[]) {
  const calls: Call[] = []
  let i = 0
  const fn = (async (input: RequestInfo | URL, init?: RequestInit) => {
    const headers = new Headers(init?.headers)
    calls.push({ url: new URL(String(input)), method: init?.method ?? 'GET', headers, body: typeof init?.body === 'string' ? init.body : null })
    const a = answers[Math.min(i++, answers.length - 1)] ?? { body: [] }
    if (a instanceof Error) throw a
    const text = a.text ?? (a.body === undefined ? '' : JSON.stringify(a.body))
    return new Response(text, { status: a.status ?? 200, headers: { 'Content-Type': 'application/json', ...a.headers } })
  }) as typeof fetch
  return { fn, calls }
}

/** 오류가 나야 하는 호출: 던진 오류를 돌려줌 (안 나면 시험 실패) */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
const caught = (p: Promise<unknown>): Promise<any> =>
  p.then(
    () => {
      throw new Error('오류가 나야 해요')
    },
    (e) => e,
  )

class MemoryStorage {
  data = new Map<string, string>()
  getItem(k: string) {
    return this.data.get(k) ?? null
  }
  setItem(k: string, v: string) {
    this.data.set(k, v)
  }
  removeItem(k: string) {
    this.data.delete(k)
  }
}

function make(...answers: Answer[]) {
  const s = stub(...answers)
  const client = makeClient({ fetch: s.fn, storage: new MemoryStorage(), detectSessionInUrl: false, autoRefreshToken: false })
  return { ...s, client, api: makeApi(client) }
}

describe('요청 모양', () => {
  it('rpc: 서버 주소, apikey 헤더만 (공개 키를 Bearer 로 보내지 않음)', async () => {
    const { api, calls } = make({ body: { version: 3, now: '2026-12-04T05:00:00Z' } })
    const got = await api.rpc('policy_head')
    expect(got).toEqual({ version: 3, now: '2026-12-04T05:00:00Z' })
    expect(calls).toHaveLength(1)
    const c = calls[0]
    expect(c.url.origin + c.url.pathname).toBe(`${SERVER.url}/rest/v1/rpc/policy_head`)
    expect(c.method).toBe('POST')
    expect(c.headers.get('apikey')).toBe(SERVER.key)
    expect(c.headers.get('authorization')).toBeNull()
    expect(c.body).toBe('{}')
  })

  it('rpc: 인자는 JSON 본문으로', async () => {
    const { api, calls } = make({ body: null })
    expect(await api.rpc('policy_seen', { p_version: 4, p_app_version: '2.8.0' })).toBeNull()
    expect(JSON.parse(calls[0].body!)).toEqual({ p_version: 4, p_app_version: '2.8.0' })
  })

  it('select: 열, 필터, 정렬, 개수', async () => {
    const { api, calls } = make({ body: [{ id: 'a' }] })
    const rows = await api.select('content', 'kind,id', { filters: { kind: eq('skin'), id: inList(['a', 'b c']) }, order: 'kind.asc,sort.desc', limit: 5 })
    expect(rows).toEqual([{ id: 'a' }])
    const u = calls[0].url
    expect(u.pathname).toBe('/rest/v1/content')
    expect(calls[0].method).toBe('GET')
    expect(u.searchParams.get('select')).toBe('kind,id')
    expect(u.searchParams.get('kind')).toBe('eq.skin')
    expect(u.searchParams.get('id')).toBe('in.(a,"b c")')
    expect(u.searchParams.get('order')).toBe('kind.asc,sort.desc')
    expect(u.searchParams.get('limit')).toBe('5')
  })

  it('select: 열을 안 주면 모두, 빈 답은 빈 목록', async () => {
    const { api, calls } = make({ text: '' })
    expect(await api.select('pets')).toEqual([])
    expect(calls[0].url.searchParams.get('select')).toBe('*')
  })

  it('update: 필터가 꼭 있어야 하고, 고친 행을 돌려받음', async () => {
    const { api, calls } = make({ body: [{ user_id: 'u1', total: 5 }] })
    await expect(api.update('saves', { total: 5 }, {})).rejects.toThrow('필터')
    expect(calls).toHaveLength(0)
    const rows = await api.update('saves', { total: 5 }, { user_id: eq('u1'), updated_at: eq('2026-12-04T05:00:00+00:00') })
    expect(rows).toEqual([{ user_id: 'u1', total: 5 }])
    expect(calls[0].method).toBe('PATCH')
    expect(calls[0].url.searchParams.get('user_id')).toBe('eq.u1')
    expect(calls[0].url.searchParams.get('updated_at')).toBe('eq.2026-12-04T05:00:00+00:00')
    expect(calls[0].headers.get('prefer')).toContain('return=representation')
    expect(JSON.parse(calls[0].body!)).toEqual({ total: 5 })
  })

  it('update: returning=false 면 고친 행을 달라고 하지 않음', async () => {
    const { api, calls } = make({ text: '' })
    expect(await api.update('saves', { total: 5 }, { user_id: eq('u1') }, { returning: false })).toEqual([])
    expect(calls[0].headers.get('prefer') ?? '').not.toContain('return=representation')
  })

  it('upsert: 겹침 열과 merge-duplicates', async () => {
    const { api, calls } = make({ body: [{ user_id: 'u1' }], status: 201 })
    const rows = await api.upsert('saves', { user_id: 'u1', total: 1 }, { onConflict: 'user_id' })
    expect(rows).toEqual([{ user_id: 'u1' }])
    const c = calls[0]
    expect(c.method).toBe('POST')
    expect(c.url.searchParams.get('on_conflict')).toBe('user_id')
    expect(c.headers.get('prefer')).toContain('resolution=merge-duplicates')
    expect(c.headers.get('prefer')).toContain('return=representation')
    expect(JSON.parse(c.body!)).toEqual({ user_id: 'u1', total: 1 })
  })

  it('로그인한 사람의 토큰은 그대로 Bearer 로 (공개 키만 뺌)', async () => {
    const jwt = (sub: string) => {
      const b = (o: object) => Buffer.from(JSON.stringify(o)).toString('base64url')
      return `${b({ alg: 'HS256', typ: 'JWT' })}.${b({ sub, exp: Math.floor(Date.now() / 1000) + 3600, aud: 'authenticated', role: 'authenticated' })}.sig`
    }
    const token = jwt('u1')
    const user = { id: 'u1', aud: 'authenticated', role: 'authenticated', app_metadata: {}, user_metadata: {}, created_at: '2026-12-01T00:00:00Z' }
    const { client, api, calls } = make({ body: user }, { body: { ok: 1 } })
    const { error } = await client.auth.setSession({ access_token: token, refresh_token: 'ref' })
    expect(error).toBeNull()
    await api.rpc('my_profile')
    const last = calls[calls.length - 1]
    expect(last.url.pathname).toBe('/rest/v1/rpc/my_profile')
    expect(last.headers.get('authorization')).toBe(`Bearer ${token}`)
    expect(last.headers.get('apikey')).toBe(SERVER.key)
  })
})

describe('stripKeyBearer', () => {
  it('공개 키가 Bearer 로 붙어 있을 때만 뺌', async () => {
    const seen: (string | null)[] = []
    const inner = (async (_u: RequestInfo | URL, init?: RequestInit) => {
      seen.push(new Headers(init?.headers).get('authorization'))
      return new Response('{}')
    }) as typeof fetch
    const f = stripKeyBearer('sb_publishable_x', inner)
    await f('https://x.test/a', { headers: { Authorization: 'Bearer sb_publishable_x' } })
    await f('https://x.test/a', { headers: { Authorization: 'Bearer user.jwt.token' } })
    await f('https://x.test/a')
    expect(seen).toEqual([null, 'Bearer user.jwt.token', null])
  })

  it('Request 를 넘겨도 같음', async () => {
    const seen: (string | null)[] = []
    const inner = (async (u: RequestInfo | URL, init?: RequestInit) => {
      seen.push(new Headers(init?.headers ?? (u instanceof Request ? u.headers : undefined)).get('authorization'))
      return new Response('{}')
    }) as typeof fetch
    await stripKeyBearer('K', inner)(new Request('https://x.test/a', { headers: { Authorization: 'Bearer K' } }))
    expect(seen).toEqual([null])
  })
})

describe('오류 바꾸기', () => {
  it('서버가 raise exception 으로 낸 오류: code, message, details 를 그대로', async () => {
    const { api } = make({ status: 400, body: { code: 'P0001', message: 'season_changed', details: '3', hint: null } })
    const e = await caught(api.rpc('x'))
    expect(e).toBeInstanceOf(ApiError)
    expect(e).not.toBeInstanceOf(AuthError)
    expect([e.status, e.code, e.message, e.details]).toEqual([400, 'P0001', 'season_changed', '3'])
    expect(e.matches('season_changed')).toBe(true)
    expect(e.matches('nope')).toBe(false)
  })

  it('화면에 보일 한국어 (text)', async () => {
    const { api } = make({ status: 400, body: { code: 'P0001', message: 'nickname_taken' } }, { status: 500, body: { message: 'boom' } }, { status: 403, body: { message: 'x' } })
    expect(((await caught(api.rpc('x'))) as ApiError).text).toBe('이미 다른 사람이 쓰는 닉네임이에요.')
    expect(((await caught(api.rpc('x'))) as ApiError).text).toBe('서버에 문제가 생겼어요. 잠시 뒤에 다시 해 주세요.')
    expect(((await caught(api.rpc('x'))) as ApiError).text).toBe('이 일을 할 권한이 없어요.')
  })

  it('401 은 AuthError', async () => {
    const { api } = make({ status: 401, body: { code: 'PGRST301', message: 'JWT expired' } })
    const e = await caught(api.select('saves'))
    expect(e).toBeInstanceOf(AuthError)
    expect(e.status).toBe(401)
    expect(e.code).toBe('PGRST301')
  })

  it('정책 함수가 없는 예전 서버: 404 PGRST202 -> missingFunction', async () => {
    const { api } = make({ status: 404, body: { code: 'PGRST202', message: 'Could not find the function public.policy_head' } })
    expect(missingFunction(await caught(api.rpc('policy_head')))).toBe(true)
  })

  it('인터넷이 끊김: NetError (오류 상자 없이 오프라인처럼)', async () => {
    const { api } = make(new TypeError('Failed to fetch'))
    const e = await caught(api.rpc('policy_head'))
    expect(e).toBeInstanceOf(NetError)
    expect(e.message).toContain('서버에 연결하지 못했어요')
  })

  it('프록시·로그인 페이지가 HTML 로 대신 답함: 상태 번호와 상관없이 NetError', async () => {
    for (const status of [200, 403, 404, 502]) {
      const { api } = make({ status, text: '<html><body>차단됨</body></html>', headers: { 'Content-Type': 'text/html' } })
      const e = await caught(api.rpc('policy_head'))
      expect(e, String(status)).toBeInstanceOf(NetError)
      expect(e.message).toBe(BLOCKED_TEXT)
    }
  })

  it('성공인데 JSON 이 아님: ApiError bad_json', async () => {
    const { api } = make({ status: 200, text: 'not json' })
    const e = await caught(api.rpc('x'))
    expect(e).toBeInstanceOf(ApiError)
    expect(e.code).toBe('bad_json')
  })

  it('목록이 아닌 답은 select 에서 오류', async () => {
    const { api } = make({ body: { a: 1 } })
    await expect(api.select('pets')).rejects.toBeInstanceOf(ApiError)
  })
})

describe('makeClient 설정', () => {
  it('서버 주소와 공개 키는 game-data.json 의 값 (net/config.py 와 같음)', () => {
    expect(SERVER.url).toBe('https://qepvhfqbvqljtemtwfpv.supabase.co')
    expect(SERVER.key).toMatch(/^sb_publishable_/)
    expect(SERVER.providers).toEqual(['google', 'kakao', 'discord'])
  })

  it('PKCE 로그인, 로그인 기억, 주소에서 로그인 코드 읽기가 기본', async () => {
    const s = stub({ body: [] })
    const store = new MemoryStorage()
    const client = makeClient({ fetch: s.fn, storage: store, autoRefreshToken: false })
    // 구글 로그인 주소를 만들 때 PKCE 코드 확인값을 저장소에 둠 (implicit 이면 둘 일이 없음)
    const { data, error } = await client.auth.signInWithOAuth({ provider: 'google', options: { redirectTo: 'https://x.test/', skipBrowserRedirect: true } })
    expect(error).toBeNull()
    expect(new URL(data.url!).searchParams.get('code_challenge')).toBeTruthy()
    expect(new URL(data.url!).searchParams.get('redirect_to')).toBe('https://x.test/')
    expect([...store.data.keys()].some((k) => k.endsWith('-code-verifier'))).toBe(true)
  })
})
