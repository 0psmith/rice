// 새 버전 알림 시험 (파이썬 update/version.py 의 parse_version / is_newer 와 같은 규칙). 진짜 서버에는 닿지 않습니다 (가짜 fetch).
import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { DATA } from '../src/core/data'
import { VERSION, VERSION_FILE, checkNewer, isNewer, parseVersion } from '../src/net/version'
import { versionJson, versionPlugin } from '../plugins/version'

/** version.json 을 돌려주는 가짜 fetch (받은 요청도 적어 둠) */
function fakeFetch(answer: { status?: number; body?: unknown; text?: string; throws?: boolean }) {
  const calls: { url: string; init: RequestInit | undefined }[] = []
  const fn = (async (url: RequestInfo | URL, init?: RequestInit) => {
    calls.push({ url: String(url), init })
    if (answer.throws) throw new TypeError('Failed to fetch')
    const status = answer.status ?? 200
    return new Response(answer.text ?? JSON.stringify(answer.body), { status })
  }) as typeof fetch
  return { fn, calls }
}

describe('버전 비교 (파이썬 update/version.py)', () => {
  it('parseVersion', () => {
    expect(parseVersion('2.3')).toEqual([2, 3, 0])
    expect(parseVersion('v2.3.1')).toEqual([2, 3, 1])
    expect(parseVersion(' V2.8.0 ')).toEqual([2, 8, 0])
    expect(parseVersion('3')).toEqual([3, 0, 0])
    for (const bad of ['', 'abc', '2.3.4.5', '2..3', 'v', '2.x', null, undefined, 3, '2.3-beta']) expect(parseVersion(bad), String(bad)).toBeNull()
  })

  it('isNewer: 숫자로 비교 (글자 순서가 아님), 모양이 아니면 false', () => {
    expect(isNewer('2.8.1', '2.8.0')).toBe(true)
    expect(isNewer('2.8.0', '2.8.0')).toBe(false)
    expect(isNewer('2.7.9', '2.8.0')).toBe(false)
    expect(isNewer('2.10.0', '2.9.9')).toBe(true)
    expect(isNewer('3.0.0', '2.99.99')).toBe(true)
    expect(isNewer('v2.9', '2.8.5')).toBe(true)
    expect(isNewer('2.8', '2.8.0')).toBe(false)
    expect(isNewer('nope', '2.8.0')).toBe(false)
    expect(isNewer('2.8.1', 'nope')).toBe(false)
  })

  it('웹 버전은 PC 버전과 같은 한 곳(game-data.json)에서만', () => {
    expect(VERSION).toBe(DATA.version)
    expect(parseVersion(VERSION)).not.toBeNull()
  })
})

describe('checkNewer', () => {
  it('2.8.0 인데 서버가 2.8.1 이면 "2.8.1"', async () => {
    const { fn } = fakeFetch({ body: { version: '2.8.1' } })
    expect(await checkNewer({ current: '2.8.0', fetch: fn, url: 'version.json' })).toBe('2.8.1')
  })

  it('같거나 더 낮으면 null', async () => {
    expect(await checkNewer({ current: '2.8.0', fetch: fakeFetch({ body: { version: '2.8.0' } }).fn })).toBeNull()
    expect(await checkNewer({ current: '2.8.1', fetch: fakeFetch({ body: { version: '2.8.0' } }).fn })).toBeNull()
  })

  it('앞의 v 는 떼고 돌려줌', async () => {
    expect(await checkNewer({ current: '2.8.0', fetch: fakeFetch({ body: { version: 'v2.9.0' } }).fn })).toBe('2.9.0')
  })

  it('옛 캐시를 읽지 않게 매번 다른 주소와 no-store 로 묻고, 기존 쿼리가 있어도 이어 붙임', async () => {
    const t = { now: 1000 }
    const { fn, calls } = fakeFetch({ body: { version: '2.8.0' } })
    await checkNewer({ current: '2.8.0', fetch: fn, url: 'https://x.test/app/version.json', now: () => t.now })
    t.now = 2000
    await checkNewer({ current: '2.8.0', fetch: fn, url: 'https://x.test/app/version.json?a=1', now: () => t.now })
    expect(calls.map((c) => c.url)).toEqual(['https://x.test/app/version.json?t=1000', 'https://x.test/app/version.json?a=1&t=2000'])
    expect(calls.every((c) => c.init?.cache === 'no-store')).toBe(true)
  })

  it('기본 주소는 version.json (페이지 기준 상대 경로)', async () => {
    const { fn, calls } = fakeFetch({ body: { version: '2.8.0' } })
    await checkNewer({ current: '2.8.0', fetch: fn, now: () => 5 })
    expect(calls[0].url.endsWith(`${VERSION_FILE}?t=5`)).toBe(true)
  })

  it('못 받거나 이상한 답은 조용히 null (오프라인이어도 게임은 그대로)', async () => {
    const cases = [{ throws: true }, { status: 404, text: 'nope' }, { status: 200, text: '<html>차단</html>' }, { body: {} }, { body: { version: 5 } }, { body: { version: 'abc' } }, { body: [] }, { body: null }]
    for (const c of cases) expect(await checkNewer({ current: '2.8.0', fetch: fakeFetch(c).fn }), JSON.stringify(c)).toBeNull()
  })

  it('current 를 주지 않으면 이 앱의 버전과 비교', async () => {
    expect(await checkNewer({ fetch: fakeFetch({ body: { version: VERSION } }).fn })).toBeNull()
    expect(await checkNewer({ fetch: fakeFetch({ body: { version: '99.0.0' } }).fn })).toBe('99.0.0')
  })
})

describe('빌드가 만드는 version.json', () => {
  it('내용은 {"version": ...} 한 줄', () => {
    expect(JSON.parse(versionJson('2.8.0'))).toEqual({ version: '2.8.0' })
  })

  it('플러그인은 빌드 결과에 version.json 을 더하고, 그 값은 game-data.json 의 버전 (PC 와 같은 숫자)', () => {
    const data = JSON.parse(readFileSync(new URL('../src/data/game-data.json', import.meta.url), 'utf-8'))
    const plugin = versionPlugin()
    const emitted: unknown[] = []
    const hook = plugin.generateBundle as (this: { emitFile(f: unknown): void }) => void
    hook.call({ emitFile: (f) => emitted.push(f) })
    expect(emitted).toHaveLength(1)
    const file = emitted[0] as { type: string; fileName: string; source: string }
    expect([file.type, file.fileName]).toEqual(['asset', VERSION_FILE])
    expect(JSON.parse(file.source)).toEqual({ version: data.version })
  })
})
