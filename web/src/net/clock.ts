// 서버 시각 맞추기 (파이썬 net/policy.py 의 ServerClock, 모듈 하나에 CLOCK 하나).
// 서버 답의 now 와 이 컴퓨터 시계의 차이(offset)를 기억해 두고, 예약 시각 비교는 늘 CLOCK.now() (= 이 컴퓨터 시계 + offset) 로 합니다.
// 컴퓨터(폰) 시계가 틀려도 모든 앱이 같은 서버 시각에 바뀝니다. 요청을 보낸 때와 답을 받은 때의 가운데를 서버의 now 로 봅니다
// (왕복 시간의 반만큼 틀릴 수 있음).
//
// 파이썬과 다른 점: 시각은 모두 epoch 밀리초(ms)입니다 (파이썬은 초). offset 도 ms 입니다.
import { parseTime } from '../core/time'

/** 서버가 준 시각 값 -> epoch ms. 글자는 parseTime 모양('...Z', '+09:00' 등), 숫자는 epoch *초*(파이썬 parse_time 과 같음), Date 도 됨.
 * 읽지 못하면 null */
export function toMs(v: unknown): number | null {
  if (v instanceof Date) return Number.isFinite(v.getTime()) ? v.getTime() : null
  return parseTime(v)?.getTime() ?? null
}

/** 서버 시각 추정. offset = 서버 시각 - 이 컴퓨터 시계 (ms). 아직 모르면 0 (이 컴퓨터 시계 그대로) */
export class ServerClock {
  offset = 0
  /** 이번에 켠 뒤 서버 답으로 맞춘 적이 있음 (아니면 받아 둔 값이나 0) */
  known = false

  /** local: 이 컴퓨터 시계 (ms). 시험에서 가짜 시계를 넣음 */
  constructor(readonly local: () => number = Date.now) {}

  /** 서버 시각 추정값 (epoch ms) */
  now(): number {
    return this.local() + this.offset
  }

  /** 서버 답의 now 를 봅니다. serverNow: 서버 시각 글자나 Date, 숫자면 epoch *ms* (policy.ts 가 정리한 now 를 그대로 넘김).
   * sentMs / gotMs: 요청을 보낸 / 답을 받은 이 컴퓨터 시각 (없으면 지금). 새 offset.
   * now 가 없거나 읽을 수 없으면 아무것도 바꾸지 않고 지금 offset */
  observe(serverNow: unknown, sentMs?: number, gotMs?: number): number {
    const server = typeof serverNow === 'number' ? (Number.isFinite(serverNow) ? serverNow : null) : toMs(serverNow)
    if (server === null) return this.offset
    const got = gotMs ?? this.local()
    const sent = sentMs ?? got
    this.offset = server - (sent + got) / 2
    this.known = true
    return this.offset
  }

  /** 받아 둔 offset 을 씀 (켤 때, 아직 서버 답을 받기 전에만). 썼으면 true */
  restore(offset: unknown): boolean {
    if (this.known || typeof offset !== 'number' || !Number.isFinite(offset)) return false
    this.offset = offset
    return true
  }
}

/** 이 앱의 서버 시계 (하나) */
export const CLOCK = new ServerClock()

/** 서버 시각 추정값 (epoch ms) */
export function serverNow(): number {
  return CLOCK.now()
}
