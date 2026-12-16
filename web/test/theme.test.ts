// 스킨 미니 시트의 프레임 자리 (파이썬 tests/test_content_core.py 의 여러 줄 시트와 같은 규칙, 이슈 #265)
import { expect, test } from 'vitest'
import { sheetGrid } from '../src/ui/theme'

test('한 줄 시트와 여러 줄 시트', () => {
  expect(sheetGrid(1728, 216)).toEqual([8, 1])
  expect(sheetGrid(216, 216)).toEqual([1, 1])
  expect(sheetGrid(216 * 8, 216 * 4)).toEqual([8, 4])
  expect(sheetGrid(216, 432)).toEqual([1, 2])
  expect(sheetGrid(200, 100)).toEqual([2, 1]) // 프레임 크기가 다르면 비율로 한 줄
  expect(sheetGrid(0, 0)).toEqual([1, 1])
})
