// 실시간 초인종 통로 (ADR 0006, 파이썬 net/realtime.py + ui/realtime.py 자리). supabase-js 의 Realtime 채널을 얇게 감쌉니다.
// - 받는 것은 '바뀌었다'는 알림뿐입니다. 받는 쪽(app/online.ts, app/policySync.ts)은 지금처럼 REST 로 다시 읽습니다.
// - 채널은 모두 비공개(private)입니다: 'policy'(누구나 받기만), 'user:<내 id>'(본인만, Presence 포함).
//   서버 쪽 권한과 알림은 supabase/migrations/20261224000000_realtime.sql.
// - 토큰: supabase-js 가 로그인·토큰 새로 받기·로그아웃 때 Realtime 에도 알아서 넣습니다 (SupabaseClient 의 _handleTokenChanged).
// - 들어가지 못하거나(CHANNEL_ERROR, TIMED_OUT, CLOSED) 끊기면 status('off'). 그동안 받는 쪽은 예전 주기 조회 그대로입니다.
//   supabase-js 가 다시 연결·다시 들어가기를 하고, 들어가면 status('joined') 가 다시 옵니다.
// 시험은 이 모양(LiveTransport)을 흉내 낸 가짜(test/fakeLive.ts)로 합니다.
import type { RealtimeChannel, SupabaseClient } from '@supabase/supabase-js'

/** 채널 상태: 들어감 / 아님 (들어가는 중·오류·끊김) */
export type LiveStatus = 'joined' | 'off'

/** Presence 상태: 키(기기 id)마다 track 한 meta 목록 */
export type PresenceState = Record<string, Record<string, unknown>[]>

export interface LiveTable {
  table: string
  /** PostgREST 모양 필터 하나 ('user_id=eq.<id>') */
  filter: string
}

export interface LiveChannelSpec {
  /** 채널 이름 ('policy', 'user:<id>') */
  name: string
  /** 받을 Broadcast event 이름들 */
  events?: string[]
  /** 받을 표 바뀜 (postgres_changes, RLS 로 본인 줄만) */
  tables?: LiveTable[]
  /** Presence 키 (기기 id). 없으면 Presence 를 쓰지 않음 */
  presenceKey?: string
}

export interface LiveHandlers {
  status(status: LiveStatus): void
  broadcast?(event: string, payload: unknown): void
  change?(table: string): void
  presence?(state: PresenceState): void
}

export interface LiveHandle {
  /** Presence 에 이 기기를 알림 (들어간 뒤에) */
  track(meta: Record<string, unknown>): void
  /** 채널에서 나옴 (그 뒤 알림 없음) */
  leave(): void
}

export interface LiveTransport {
  open(spec: LiveChannelSpec, handlers: LiveHandlers): LiveHandle
  /** 모든 채널에서 나오고 연결을 닫음 (페이지를 닫을 때) */
  close(): void
}

/** Presence 상태(supabase-js presenceState())를 키 -> meta 목록으로 (모양이 틀린 것은 뺌) */
export function cleanPresence(raw: unknown): PresenceState {
  const out: PresenceState = {}
  if (raw === null || typeof raw !== 'object') return out
  for (const [key, metas] of Object.entries(raw as Record<string, unknown>)) {
    if (!Array.isArray(metas)) continue
    const list = metas.filter((m): m is Record<string, unknown> => m !== null && typeof m === 'object' && !Array.isArray(m))
    if (list.length) out[key] = list
  }
  return out
}

/** supabase-js 로 만든 진짜 통로 */
export function supabaseLive(client: SupabaseClient): LiveTransport {
  const open = new Set<RealtimeChannel>()
  return {
    open(spec, h) {
      const config: { private: boolean; presence?: { key: string; enabled: boolean } } = { private: true }
      if (spec.presenceKey) config.presence = { key: spec.presenceKey, enabled: true }
      const ch = client.channel(spec.name, { config })
      let alive = true
      const call = (fn: () => void) => {
        if (!alive) return
        try {
          fn()
        } catch {
          // 받는 쪽 오류가 채널을 멈추지 않게
        }
      }
      for (const event of spec.events ?? []) {
        ch.on('broadcast', { event }, (msg: { event?: string; payload?: unknown }) =>
          call(() => h.broadcast?.(String(msg.event ?? event), msg.payload)),
        )
      }
      for (const t of spec.tables ?? []) {
        // supabase-js 의 겹쳐 쓴(overload) 형 때문에 이 한 줄만 느슨하게
        ;(ch as unknown as { on(type: string, filter: unknown, cb: () => void): unknown }).on(
          'postgres_changes',
          { event: '*', schema: 'public', table: t.table, filter: t.filter },
          () => call(() => h.change?.(t.table)),
        )
      }
      if (spec.presenceKey) ch.on('presence', { event: 'sync' }, () => call(() => h.presence?.(cleanPresence(ch.presenceState()))))
      ch.subscribe((status: string) => call(() => h.status(status === 'SUBSCRIBED' ? 'joined' : 'off')))
      open.add(ch)
      return {
        track(meta) {
          if (alive) ch.track(meta).catch(() => {})
        },
        leave() {
          if (!alive) return
          alive = false
          open.delete(ch)
          client.removeChannel(ch).catch(() => {})
        },
      }
    },
    close() {
      for (const ch of [...open]) client.removeChannel(ch).catch(() => {})
      open.clear()
    },
  }
}
