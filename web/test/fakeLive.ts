// 시험용 가짜 실시간 통로 (net/live.ts 의 LiveTransport). 연 채널을 적어 두고, 시험이 상태·Broadcast·표 바뀜·Presence 를 손으로 보냅니다.
import type { LiveChannelSpec, LiveHandle, LiveHandlers, LiveTransport, PresenceState } from '../src/net/live'

export interface FakeChannel {
  spec: LiveChannelSpec
  h: LiveHandlers
  left: boolean
  tracks: Record<string, unknown>[]
}

export class FakeLive implements LiveTransport {
  opened: FakeChannel[] = []
  closed = false

  open(spec: LiveChannelSpec, h: LiveHandlers): LiveHandle {
    const ch: FakeChannel = { spec, h, left: false, tracks: [] }
    this.opened.push(ch)
    return {
      track: (meta) => {
        if (!ch.left) ch.tracks.push(meta)
      },
      leave: () => {
        ch.left = true
      },
    }
  }

  close(): void {
    this.closed = true
    for (const ch of this.opened) ch.left = true
  }

  /** 이 이름으로 열려 있는 (나오지 않은) 마지막 채널 */
  channel(name: string): FakeChannel | undefined {
    return [...this.opened].reverse().find((c) => c.spec.name === name && !c.left)
  }

  private live(name: string): FakeChannel {
    const ch = this.channel(name)
    if (!ch) throw new Error(`열린 채널이 없어요: ${name}`)
    return ch
  }

  status(name: string, st: 'joined' | 'off'): void {
    this.live(name).h.status(st)
  }

  broadcast(name: string, event: string, payload: unknown): void {
    this.live(name).h.broadcast?.(event, payload)
  }

  change(name: string, table: string): void {
    this.live(name).h.change?.(table)
  }

  presence(name: string, state: PresenceState): void {
    this.live(name).h.presence?.(state)
  }
}
