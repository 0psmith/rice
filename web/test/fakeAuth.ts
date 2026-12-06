// 시험용 가짜 로그인·페이지·탭 잠금 (online.test.ts, session.test.ts 와 개발용 화면 확인 src/ui/demo.ts 가 같이 씀).
// 진짜 서버·브라우저에는 닿지 않습니다.
import { isDict } from '../src/core/farm'
import type { LockManagerLike, PageLike } from '../src/app/online'
import type { Api } from '../src/net/api'
import { AccountError, type Auth, type AuthUser } from '../src/net/auth'
import type { FakeServer } from './fakeServer'

/** 로그인 (supabase-js 대신): 사람 하나, 켤 때 INITIAL_SESSION 을 한 번 알림 */
export class FakeAuth implements Auth {
  user: AuthUser | null
  private readonly cbs = new Set<(u: AuthUser | null, e: string) => void>()
  constructor(
    readonly srv: FakeServer,
    uid: string | null,
  ) {
    this.user = uid ? { id: uid, email: null, providers: ['google'] } : null
  }
  /** 지금 로그인한 사람으로 부르는 통로 */
  api(): Api {
    const pick = () => this.srv.api(this.user?.id ?? null)
    return {
      rpc: (n, a) => pick().rpc(n, a),
      select: (t, c, o) => pick().select(t, c, o),
      update: (t, v, f, o) => pick().update(t, v, f, o),
      upsert: (t, r, o) => pick().upsert(t, r, o),
    }
  }
  set(uid: string | null): void {
    this.user = uid ? { id: uid, email: null, providers: ['google'] } : null
    for (const cb of this.cbs) cb(this.user, uid ? 'SIGNED_IN' : 'SIGNED_OUT')
  }
  async signIn(): Promise<void> {}
  async signOut(): Promise<void> {
    this.set(null)
  }
  onUser(cb: (u: AuthUser | null, e: string) => void): () => void {
    this.cbs.add(cb)
    const u = this.user
    queueMicrotask(() => cb(u, 'INITIAL_SESSION'))
    return () => this.cbs.delete(cb)
  }
  async currentUser(): Promise<AuthUser | null> {
    return this.user
  }
  async myProfile(): Promise<Record<string, unknown> | null> {
    const r = await this.api().rpc('my_profile')
    return isDict(r) ? r : null
  }
  async createProfile(nickname: string): Promise<Record<string, unknown> | null> {
    const r = await this.api().rpc('create_profile', { nickname })
    return isDict(r) ? r : null
  }
  /** 지운 빈 계정 (account-cleanup-new 흉내: 프로필이 없는 사용자만 지움, 아니면 not_new) */
  readonly cleaned: string[] = []
  async cleanupNew(): Promise<void> {
    const uid = this.user?.id
    if (!uid) throw new AccountError('not_authenticated')
    const u = this.srv.users.get(uid)
    if (u?.profile) throw new AccountError('not_new')
    this.srv.users.delete(uid)
    this.cleaned.push(uid)
  }
}

/** 브라우저 페이지 (visibilitychange / pagehide) */
export class FakePage implements PageLike {
  state = 'visible'
  private readonly cbs = new Map<string, Set<() => void>>()
  visibility(): string {
    return this.state
  }
  on(type: 'visibilitychange' | 'pagehide', cb: () => void): () => void {
    const set = this.cbs.get(type) ?? new Set()
    set.add(cb)
    this.cbs.set(type, set)
    return () => set.delete(cb)
  }
  fire(type: 'visibilitychange' | 'pagehide'): void {
    for (const cb of this.cbs.get(type) ?? []) cb()
  }
  hide(): void {
    this.state = 'hidden'
    this.fire('visibilitychange')
  }
  show(): void {
    this.state = 'visible'
    this.fire('visibilitychange')
  }
}

/** Web Locks (navigator.locks) 흉내: 같은 브라우저의 탭들이 같이 씀 */
export class FakeLocks implements LockManagerLike {
  private readonly held = new Set<string>()
  request<T>(name: string, options: { ifAvailable?: boolean }, cb: (lock: { name: string } | null) => Promise<T> | T): Promise<T> {
    if (this.held.has(name)) {
      if (options.ifAvailable) return Promise.resolve(cb(null))
      throw new Error('시험에서는 ifAvailable 만 씀')
    }
    this.held.add(name)
    return Promise.resolve(cb({ name })).finally(() => this.held.delete(name))
  }
}
