// 뽑기 화면의 줄과 글자 계산 (화면 없이 계산만). 파이썬 view/gacha.py 를 그대로 옮겼습니다
// (확률 글, 뽑기 버튼 정보, 1회·연속 결과 글, 도감 칸, 중복 교환 버튼, 켜기 안내).
// 정답은 파이썬 scripts/web_view_golden.py 가 만든 test/golden_view/gacha.json (test/gachaText.test.ts 가 비교). 칸 이름도 파이썬 그대로.
// 상태를 바꾸는 규칙(뽑기, 동물 켜기, 중복 교환)은 Game 에 있고, 여기서는 읽기만 합니다.
import { type Animal, visibleAnimals } from '../core/animals'
import { GACHA } from '../core/data'
import type { Farm } from '../core/farm'
import { pyG, pyRound } from '../core/fmt'
import type { Game, PullResult } from '../core/game'
import { commas } from '../ui/view'

/** 연속 뽑기 횟수 */
export const MULTI_PULL = GACHA.MULTI_PULL as number

/** 뽑기 확률 글: '동물 20% · 코인 70% · 보석 10%' (Game.gachaOdds 그대로, 셋을 더하면 100%) */
export function oddsText(game: Game): string {
  const [a, , g] = game.gachaOdds()
  const pa = pyRound(a * 100, 2)
  const pg = pyRound(g * 100, 2)
  return `동물 ${pyG(pa)}% · 코인 ${pyG(pyRound(100 - pa - pg, 2))}% · 보석 ${pyG(pg)}%`
}

export interface PullInfo {
  /** 1회 뽑을 보석이 있는지 */
  can: boolean
  cost: number
  multi: number
  multi_can: boolean
  multi_cost: number
  /** 모은 동물 종류 수 / 도감 전체 */
  got: number
  total: number
  odds: string
}

/** 뽑기 탭 아래 줄 (가격·확률은 서버 뽑기 값을 반영한 Game.gachaCost / gachaOdds 그대로, 연속은 1회 x 횟수) */
export function pullInfo(game: Game): PullInfo {
  const owned = game.farm.animals
  const shown = visibleAnimals(owned, game.animals) // 숨긴 펫은 가진 사람에게만 셈
  const got = shown.filter((a) => (Object.hasOwn(owned, a.id) ? owned[a.id] : 0) > 0).length
  const cost = game.gachaCost()
  const multiCost = cost * MULTI_PULL
  return {
    can: game.gems >= cost,
    cost,
    multi: MULTI_PULL,
    multi_cost: multiCost,
    multi_can: game.gems >= multiCost,
    got,
    total: shown.length,
    odds: oddsText(game),
  }
}

/** 연속 뽑기 버튼 안내 */
export function multiTip(info: PullInfo): string {
  if (info.multi_can) return `보석 ${commas(info.multi_cost)}개로 ${info.multi}번 뽑아요`
  return `보석이 모자라요 (${info.multi}회에 보석 ${commas(info.multi_cost)}개가 있어야 해요)`
}

/** 동물 이름 (목록에 없으면 id 그대로) */
export function animalName(animals: readonly Animal[], aid: string): string {
  return animals.find((a) => a.id === aid)?.name ?? aid
}

export interface ResultLines {
  title: string
  sub: string
  new: boolean
}

/** 1회 뽑기 결과 글 */
export function resultLines(animals: readonly Animal[], res: PullResult): ResultLines {
  if (res.kind === 'animal') {
    const name = animalName(animals, res.id)
    const isNew = res.count === 1
    return { title: `${name}를 뽑았어요!`, sub: isNew ? '새로운 동물이에요!' : `이미 있는 동물이에요 (지금 ${res.count}마리)`, new: isNew }
  }
  if (res.kind === 'gem') return { title: `보석 ${commas(res.amount)}개를 받았어요!`, sub: '', new: false }
  return { title: `코인 ${commas(res.amount)}을 받았어요!`, sub: '', new: false }
}

export interface MultiCell {
  kind: 'animal' | 'coin' | 'gem'
  id: string | null
  name: string
  sub: string
  new: boolean
}

/** 연속 뽑기 결과 칸 (뽑은 순서). 같은 판에서 처음 나온 새 동물만 '새 동물', 그 뒤는 '중복' */
export function multiCells(animals: readonly Animal[], results: readonly PullResult[]): MultiCell[] {
  return results.map((r): MultiCell => {
    if (r.kind === 'animal') {
      const isNew = r.count === 1
      return { kind: 'animal', id: r.id, name: animalName(animals, r.id), sub: isNew ? '새 동물!' : '중복', new: isNew }
    }
    if (r.kind === 'gem') return { kind: 'gem', id: null, name: '보석', sub: `+${commas(r.amount)}`, new: false }
    return { kind: 'coin', id: null, name: '코인', sub: `+${commas(r.amount)}`, new: false }
  })
}

/** 연속 뽑기 요약: {title: '10번 뽑았어요!', line: '새 동물 1 · 중복 1 · 코인 7 · 보석 1', total: '코인 +12,345 · 보석 +1'} */
export function multiSummary(animals: readonly Animal[], results: readonly PullResult[]): { title: string; line: string; total: string } {
  const cells = multiCells(animals, results)
  const fresh = cells.filter((c) => c.new).length
  const dup = cells.filter((c) => c.kind === 'animal' && !c.new).length
  const coinN = results.filter((r) => r.kind === 'coin').length
  const gemN = results.filter((r) => r.kind === 'gem').length
  const parts = (
    [
      [fresh, '새 동물'],
      [dup, '중복'],
      [coinN, '코인'],
      [gemN, '보석'],
    ] as [number, string][]
  ).filter(([n]) => n)
  const coins = results.reduce((s, r) => s + (r.kind === 'coin' ? r.amount : 0), 0)
  const gems = results.reduce((s, r) => s + (r.kind === 'gem' ? r.amount : 0), 0)
  const total = [coinN ? `코인 +${commas(coins)}` : '', gemN ? `보석 +${commas(gems)}` : ''].filter(Boolean).join(' · ')
  return { title: `${results.length}번 뽑았어요!`, line: parts.map(([n, t]) => `${t} ${n}`).join(' · '), total }
}

/** 도감 위 고르기: [이름, 켜 둔 수, 칸 수] 화면 안 / 작업표시줄 (목록에 없는 동물은 세지 않음) */
export function dexModes(farm: Farm, animals: readonly Animal[]): [string, number, number][] {
  const known = new Set(animals.map((a) => a.id))
  const n = (on: readonly string[]) => on.filter((a) => known.has(a)).length
  return [
    ['화면 안', n(farm.animal_on), farm.animal_slots],
    ['작업표시줄', n(farm.walk_on), farm.walk_slots],
  ]
}

export function dexHint(walk: boolean): string {
  return walk ? '칸을 눌러 작업표시줄 위를 걸을 동물을 고르세요' : '칸을 눌러 화면 안에 나올 동물을 고르세요'
}

/** Game.toggleAnimal 결과에 맞는 안내 ('' 이면 없음) */
export function toggleMessage(status: string | null, walk: boolean): string {
  if (status === 'full') {
    return walk ? '작업표시줄 칸이 가득 찼어요 (상점 > 기능에서 칸을 늘릴 수 있어요)' : '칸이 가득 찼어요 (상점 > 기능에서 칸을 늘릴 수 있어요)'
  }
  return ''
}

/** 중복 교환 확인 글 (중복이 없으면 null) */
export function exchangeQuestion(game: Game): string | null {
  const dup = game.dupCount()
  if (!dup) return null
  return `중복 ${dup}마리를 보석 ${game.dupReward()}개로 바꿀까요?\n(동물은 종류마다 한 마리씩 남아요)`
}

/** 도감 위 '중복 교환' 버튼: 늘 보이고, 중복이 없으면 꺼지며 까닭(tip)을 알림 */
export function exchangeButton(game: Game): { text: string; enabled: boolean; tip: string } {
  if (game.dupCount()) return { text: `중복 일괄 교환 (+${game.dupReward()})`, enabled: true, tip: '' }
  return { text: '중복 일괄 교환', enabled: false, tip: '중복 동물이 없어요 (같은 동물이 2마리 이상일 때 보석으로 바꿀 수 있어요)' }
}

export interface DexCell {
  id: string
  name: string
  /** 가진 마릿수 */
  n: number
  /** 이 모드에서 켜져 있는지 */
  on: boolean
}

/** 도감 칸 (숨긴 펫은 가진 사람에게만 보임) */
export function dexCells(farm: Farm, animals: readonly Animal[], walk: boolean): DexCell[] {
  const on = walk ? farm.walk_on : farm.animal_on
  return visibleAnimals(farm.animals, animals).map((a) => ({
    id: a.id,
    name: a.name,
    n: Object.hasOwn(farm.animals, a.id) ? farm.animals[a.id] : 0,
    on: on.includes(a.id),
  }))
}
