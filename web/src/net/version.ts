// 지금 버전과 새 버전 알림 (파이썬 update/version.py 의 parse_version / is_newer).
// 웹 버전 = PC 버전: 숫자는 game-data.json 의 version (파이썬 VERSION 에서 뽑은 것) 한 곳에서만 읽고, 웹 안에 따로 적지 않습니다.
// 빌드할 때 plugins/version.ts 가 dist/version.json {"version": VERSION} 을 만들고, 켜 둔 앱이 1분 정책 확인 때 같이 읽어
// 더 새 버전이면 "새 버전이 있어요 [새로 고침]" 을 보입니다 (폰에 예전 웹이 남는 문제, 설계 docs/plans/2026-12-05-웹-버전.md "버전").
import { DATA } from '../core/data'

/** 이 앱의 버전 (세 자리 숫자) */
export const VERSION: string = DATA.version
/** 빌드가 만드는 파일 이름 (페이지 기준 상대 경로) */
export const VERSION_FILE = 'version.json'

const VER_RE = /^[vV]?(\d+(?:\.\d+){0,2})$/

/** '2.3', 'v2.3.1' -> [2, 3, 0], [2, 3, 1]. 버전 모양이 아니면 null */
export function parseVersion(text: unknown): [number, number, number] | null {
  if (typeof text !== 'string') return null
  const m = VER_RE.exec(text.trim())
  if (!m) return null
  const nums = m[1].split('.').map(Number)
  while (nums.length < 3) nums.push(0)
  return nums as [number, number, number]
}

/** candidate 가 current 보다 새 버전인지 (둘 중 하나라도 버전 모양이 아니면 false) */
export function isNewer(candidate: unknown, current: unknown = VERSION): boolean {
  const a = parseVersion(candidate)
  const b = parseVersion(current)
  if (a === null || b === null) return false
  for (let i = 0; i < 3; i++) if (a[i] !== b[i]) return a[i] > b[i]
  return false
}

export interface CheckOptions {
  /** 비교할 지금 버전 (기본: 이 앱의 VERSION) */
  current?: string
  /** 시험에서 가짜 fetch 를 넣음 */
  fetch?: typeof fetch
  /** version.json 주소 (기본: 페이지 기준 상대 경로 version.json) */
  url?: string
  /** 옛 캐시를 피하려고 주소 뒤에 붙일 값 (기본: 지금 시각 ms) */
  now?: () => number
}

/** 서버(이 사이트)의 version.json 을 읽어 지금보다 새 버전이면 그 버전 글자(앞의 v 는 뺌), 아니면 null.
 * 못 받거나 이상한 답이면 조용히 null (오프라인이어도 게임은 그대로). 브라우저·CDN 의 옛 캐시를 읽지 않게 매번 다른 주소와 no-store 로 묻습니다 */
export async function checkNewer(options: CheckOptions = {}): Promise<string | null> {
  const doFetch = options.fetch ?? fetch
  const stamp = (options.now ?? Date.now)()
  const base = options.url ?? VERSION_FILE
  const url = `${base}${base.includes('?') ? '&' : '?'}t=${stamp}`
  try {
    const res = await doFetch(url, { cache: 'no-store' })
    if (!res.ok) return null
    const body: unknown = await res.json()
    const v = body !== null && typeof body === 'object' ? (body as { version?: unknown }).version : undefined
    if (typeof v !== 'string' || !isNewer(v, options.current ?? VERSION)) return null
    return v.trim().replace(/^[vV]/, '')
  } catch {
    return null
  }
}
