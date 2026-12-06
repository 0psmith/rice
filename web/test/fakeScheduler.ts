// 시험용 가짜 시간표 (app/scheduler.ts 의 Scheduler). 진짜 시간을 기다리지 않고 advance(ms) 로 시계를 앞으로 돌리며
// 그 사이에 걸린 타이머를 시각 순서대로 부릅니다. 타이머마다 부른 뒤 settle() 로 그 일이 끝나기를 기다립니다
// (온라인 서비스·정책 확인의 idle()).
import type { Scheduler } from '../src/app/scheduler'

interface Timer {
  id: number
  at: number
  fn: () => void
}

export class FakeScheduler implements Scheduler {
  /** 지금 시각 (ms, 이 기기 시계) */
  now: number
  private timers: Timer[] = []
  private seq = 0
  /** 타이머를 부른 뒤 기다릴 일 (기본: 아무것도) */
  settle: () => Promise<void> = async () => {}

  constructor(start: number) {
    this.now = start
  }

  setTimeout(fn: () => void, ms: number): number {
    const id = ++this.seq
    this.timers.push({ id, at: this.now + Math.max(0, ms), fn })
    return id
  }

  clearTimeout(id: unknown): void {
    this.timers = this.timers.filter((t) => t.id !== id)
  }

  /** 걸려 있는 타이머 수 */
  get pending(): number {
    return this.timers.length
  }

  /** ms 만큼 시계를 돌립니다. 그 사이 시각이 된 타이머를 차례로 부르고, 부를 때마다 settle() 을 기다립니다 */
  async advance(ms: number): Promise<void> {
    const end = this.now + ms
    for (;;) {
      const due = this.timers.filter((t) => t.at <= end).sort((a, b) => a.at - b.at || a.id - b.id)[0]
      if (!due) break
      this.timers = this.timers.filter((t) => t !== due)
      this.now = Math.max(this.now, due.at)
      due.fn()
      await this.settle()
    }
    this.now = end
    await this.settle()
  }
}
