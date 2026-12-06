// 타이머를 거는 곳 (파이썬 QTimer 대신). 온라인 서비스와 정책 확인은 시간을 직접 재지 않고 이것을 받아 씁니다.
// 앱은 브라우저 setTimeout 을 쓰는 realScheduler, 시험은 시계를 손으로 돌리는 가짜(test/fakeScheduler.ts)를 넣습니다.

export interface Scheduler {
  /** ms 뒤에 fn 을 한 번 부릅니다. 지울 때 쓸 값 */
  setTimeout(fn: () => void, ms: number): unknown
  clearTimeout(id: unknown): void
}

/** 브라우저(또는 Node)의 setTimeout */
export const realScheduler: Scheduler = {
  setTimeout: (fn, ms) => globalThis.setTimeout(fn, ms),
  clearTimeout: (id) => globalThis.clearTimeout(id as ReturnType<typeof globalThis.setTimeout>),
}

/** 되풀이 타이머 (QTimer.start(ms) 와 같음): 부를 때마다 다음 것을 겁니다 */
export class Repeat {
  private id: unknown = null

  constructor(
    private readonly scheduler: Scheduler,
    private readonly fn: () => void,
  ) {}

  get active(): boolean {
    return this.id !== null
  }

  /** ms 마다 부르기 시작 (이미 돌면 처음부터) */
  start(ms: number): void {
    this.stop()
    const run = () => {
      this.id = this.scheduler.setTimeout(run, ms)
      this.fn()
    }
    this.id = this.scheduler.setTimeout(run, ms)
  }

  stop(): void {
    if (this.id !== null) this.scheduler.clearTimeout(this.id)
    this.id = null
  }
}

/** 한 번짜리 타이머 (QTimer.setSingleShot): 다시 걸면 앞의 것은 지움 */
export class Once {
  private id: unknown = null

  constructor(
    private readonly scheduler: Scheduler,
    private readonly fn: () => void,
  ) {}

  get active(): boolean {
    return this.id !== null
  }

  start(ms: number): void {
    this.stop()
    this.id = this.scheduler.setTimeout(() => {
      this.id = null
      this.fn()
    }, ms)
  }

  stop(): void {
    if (this.id !== null) this.scheduler.clearTimeout(this.id)
    this.id = null
  }
}

/** 초인종 (파이썬 ui/live.py 의 Bell): ring() 이 몰려도 delayMs(+0~spreadMs 흔들기) 뒤 한 번 fn() 을 부릅니다.
 * fn 이 false 를 돌려주면(바빠서 못 함) BELL_RETRY_MS 뒤 다시 (BELL_TRIES 번까지, 넘으면 다음 주기 조회에 맡김) */
export const BELL_MS = 300
export const BELL_RETRY_MS = 1000
export const BELL_TRIES = 30

export class Bell {
  private tries = 0
  private readonly timer: Once
  /** 부른 수 (시험용) */
  rings = 0

  constructor(
    scheduler: Scheduler,
    private readonly fn: () => boolean,
    private readonly delayMs: number = BELL_MS,
    private readonly spreadMs: number = 0,
    private readonly rng: () => number = Math.random,
  ) {
    this.timer = new Once(scheduler, () => this.fire())
  }

  get pending(): boolean {
    return this.timer.active
  }

  ring(): void {
    if (this.timer.active) return
    this.tries = 0
    this.timer.start(this.delayMs + Math.floor(this.rng() * this.spreadMs))
  }

  private fire(): void {
    this.rings += 1
    let done = true
    try {
      done = this.fn()
    } catch {
      done = true
    }
    if (!done && this.tries < BELL_TRIES) {
      this.tries += 1
      this.timer.start(BELL_RETRY_MS)
    }
  }

  stop(): void {
    this.timer.stop()
  }
}

/** 이벤트 루프 한 바퀴 뒤 */
function nextTurn(): Promise<void> {
  const g = globalThis as { setImmediate?: (fn: () => void) => unknown }
  return new Promise((r) => (g.setImmediate ? g.setImmediate(() => r()) : globalThis.setTimeout(() => r(), 0)))
}

/** 시험용: 진행 중인 일(Promise)을 모아 두었다가 다 끝날 때까지 기다리게 합니다 (파이썬 wait_idle) */
export class Tracker {
  private readonly pending = new Set<Promise<unknown>>()

  /** p 를 지켜봅니다 (실패해도 여기서 삼킴: 부르는 쪽이 이미 처리함). p 그대로 */
  track<T>(p: Promise<T>): Promise<T> {
    const q = p.then(
      () => undefined,
      () => undefined,
    )
    this.pending.add(q)
    void q.then(() => this.pending.delete(q))
    return p
  }

  get busy(): boolean {
    return this.pending.size > 0
  }

  /** 지켜보는 일이 모두 끝날 때까지 (끝나며 새로 생긴 일도) 기다립니다 */
  async idle(): Promise<void> {
    for (let rounds = 0; rounds < 10_000; rounds++) {
      if (this.pending.size) {
        await Promise.all([...this.pending])
        continue
      }
      // 마이크로태스크·다음 바퀴에 새로 생길 일까지 한 번 더 봄 (Node 는 setImmediate: setTimeout(0) 의 최소 대기가 없어 시험이 빠름)
      await nextTurn()
      if (!this.pending.size) return
    }
  }
}
