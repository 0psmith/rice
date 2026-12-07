// 레벨디자인 v2 로 기록을 옮긴 뒤 한 번 보일 안내 글 (이슈 #153). 파이썬 view/level_design.py 를 그대로 옮겼습니다.
// 정답은 파이썬 scripts/web_view_golden.py 가 만든 test/golden_view/level_design.json (test/levelDesignText.test.ts 가 비교).
import type { TableMoved } from '../core/farm'

/** 안내에 이름을 적는 작물 수 (나머지는 '외 N종') */
export const NAMES_SHOWN = 3

/** fitTable 결과 -> 안내 글. 회수한 작물이 없거나 결과가 없으면 null */
export function movedNote(moved: Partial<TableMoved> | null | undefined): string | null {
  if (!moved || !Array.isArray(moved.crops) || moved.crops.length === 0) return null
  const names = moved.crops
  const more = names.length > NAMES_SHOWN ? ` 외 ${names.length - NAMES_SHOWN}종` : ''
  const shown = names.slice(0, NAMES_SHOWN).join(', ') + more
  const head = `레벨 표가 새로 바뀌었어요. 아직 해금 레벨이 안 된 작물 ${names.length}종(${shown})은 거둬 `
  const coins = Math.trunc(moved.coins || 0)
  if (!coins) return head + '갔어요.' // 예전에 처음부터 준 작물(쌀 1레벨)뿐이면 돌려줄 코인이 없음
  return head + `가고, 산 값과 레벨업 비용 ${coins.toLocaleString('en-US')}코인을 돌려드렸어요.`
}
