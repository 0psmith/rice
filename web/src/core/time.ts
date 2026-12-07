// 서버 시각 글자 읽기 (파이썬 net/policy.py 의 parse_time). 콘텐츠 예약(core/content.ts)과 서버 시각 맞추기(net/clock.ts, net/policy.ts)가
// 같이 쓰므로 어느 쪽에도 속하지 않는 이 파일에 둡니다 (core 는 net 을 import 하지 않음).
import { pyStrip } from './farm'

/** 서버 시각 글자('2026-12-04T05:07:00+00:00', 'Z', 공백, 짧은 시간대(+09)도 됨) -> Date. 숫자는 epoch 초.
 * 시간대가 없으면 UTC. 읽지 못하면 null (파이썬 net/policy.py parse_time).
 * 파이썬과 다른 점: 1000분의 1초 아래는 버리고, 붙여 쓴 모양(20261204)은 읽지 않습니다 (서버는 늘 위 모양으로 줌). */
export function parseTime(v: unknown): Date | null {
  if (typeof v === 'number') {
    if (!Number.isFinite(v)) return null
    const d = new Date(v * 1000)
    return Number.isFinite(d.getTime()) ? d : null
  }
  if (typeof v !== 'string') return null
  const m = TIME_RE.exec(pyStrip(v))
  if (!m) return null
  const [y, mo, da, h = 0, mi = 0, s = 0] = [m[1], m[2], m[3], m[4], m[5], m[6]].map((x) => (x === undefined ? 0 : Number(x)))
  const ms = m[7] ? Number((m[7] + '00').slice(0, 3)) : 0
  let offset = 0 // 분
  if (m[8] && m[8].toUpperCase() !== 'Z') {
    const sign = m[8][0] === '-' ? -1 : 1
    const digits = m[8].slice(1).replace(':', '')
    const oh = Number(digits.slice(0, 2))
    const om = digits.length > 2 ? Number(digits.slice(2, 4)) : 0
    if (oh > 23 || om > 59) return null
    offset = sign * (oh * 60 + om)
  }
  const d = new Date(0)
  d.setUTCFullYear(y, mo - 1, da)
  d.setUTCHours(h, mi, s, ms)
  // 달·날짜·시각이 넘쳐서 다른 날로 밀렸으면 없는 시각 (2026-13-01, 2월 30일, 24시 등)
  if (mo < 1 || mo > 12 || d.getUTCMonth() !== mo - 1 || d.getUTCDate() !== da || h > 23 || mi > 59 || s > 59) return null
  return new Date(d.getTime() - offset * 60_000)
}
const TIME_RE = /^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2})(?::(\d{2})(?::(\d{2})(?:[.,](\d{1,9}))?)?)?)?\s*(Z|[+-]\d{2}(?::?\d{2})?)?$/i

const KST_OFFSET_MS = 9 * 3_600_000

/** 벽시계 초(epoch) -> 한국 시간 날짜 'YYYY-MM-DD' (파이썬 core/arcade 의 kst_day. 하루는 한국 시간 자정에 바뀜) */
export function kstDay(epochSec: number): string {
  const d = new Date(Math.floor(epochSec * 1000) + KST_OFFSET_MS)
  const y = d.getUTCFullYear()
  const m = String(d.getUTCMonth() + 1).padStart(2, '0')
  const day = String(d.getUTCDate()).padStart(2, '0')
  return `${String(y).padStart(4, '0')}-${m}-${day}`
}
