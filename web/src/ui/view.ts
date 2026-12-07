// 농장 화면에 보일 글자 계산 (화면 없이 계산만). 파이썬 view/ 의 글을 옮긴 것입니다:
//  - view/progress.py: 작물 % 와 단계 글자(cropPct, cropStageText), 레벨 반영 글자(expLines, expTipText), 레벨 진행(levelProgress)
//  - view/rates.py: 상단 바 배율 표시(ratesBadge)
//  - view/macro.py: 매크로 의심 경고 글 (기준 숫자는 글에 넣지 않음)
//  - ui/main/cards.py: 작물 카드 글자(cropCard), ui/widgets/common.py: boost_text, full_text
//  - view/online.py: 기록 요약(summaryRows, whenText), 동기화 점 말풍선(statusTip, 웹 말로: '이 컴퓨터' -> '이 기기'), 계정 창의 닉네임 글
// 앞의 넷은 파이썬 scripts/web_view_golden.py 가 만든 정답 파일과 같은지 test/farmView.test.ts 가 봅니다.
import type { ContentTables } from '../core/content'
import { DATA, SERVER } from '../core/data'
import type { CropState } from '../core/farm'
import { fmt, pyFixed, pyRound } from '../core/fmt'
import type { BoostKind, Game } from '../core/game'
import { levelOf, nextLevelInfo } from '../core/levels'
import { DEFAULT_RATES, RATE_KEYS, type RateKey, cleanRates } from '../core/rates'
import { parseTime } from '../core/time'
import { NICK_MAX, NICK_MIN, cleanNickname, nicknameProblem } from '../net/auth'
import { harvestTip } from '../view/basketText'

// ---------- 숫자 글자 ----------
/** 세 자리마다 쉼표 (파이썬 f"{n:,}", 정수) */
export function commas(n: number): string {
  const s = BigInt(Math.trunc(n)).toString()
  const neg = s.startsWith('-')
  const body = neg ? s.slice(1) : s
  return (neg ? '-' : '') + body.replace(/\B(?=(\d{3})+(?!\d))/g, ',')
}

/** 단위로 줄여서 보이는 숫자만 전체 숫자 글자 (이미 전체가 보이면 빈 글자, 파이썬 full_text) */
export function fullText(n: number, suffix = ''): string {
  const v = Math.trunc(n)
  return fmt(v) === commas(v) ? '' : `${commas(v)}${suffix}`
}

// ---------- 작물 진행 (view/progress.py) ----------
export const STAGE_NAMES: readonly string[] = DATA.stage_names

/** 자라는 중인 작물의 이번 단계 진행 퍼센트(0~100, 정수). 다 자랐으면 100. 표에 없는 작물이면 0 */
export function cropPct(st: CropState, tables: ContentTables): number {
  if (st.stage >= 3) return 100
  const steps = tables.cropByName(st.id)?.data.steps
  if (!steps) return 0
  return Math.trunc((st.progress * 100) / steps[st.stage])
}

/** '새싹 · 42%' / 다 자랐으면 '수확 가능' */
export function cropStageText(st: CropState, tables: ContentTables): string {
  if (st.stage >= 3) return STAGE_NAMES[3]
  return `${STAGE_NAMES[st.stage]} · ${cropPct(st, tables)}%`
}

/** '레벨 반영 N' + 부스터로 더 받은 경험치가 있으면 '(+부스터 M)' */
export function expLines(exp: number, total: number): string[] {
  const lines = [`레벨 반영 ${commas(exp)}`]
  if (exp > total) lines.push(`(+부스터 ${commas(exp - total)})`)
  return lines
}

/** 레벨 반영 타자 수 말풍선 (이미 전부 다 보이면 빈 글자) */
export function expTipText(exp: number, total: number): string {
  if (fmt(exp) === commas(exp) && fmt(exp - total) === commas(exp - total)) return ''
  return expLines(exp, total).join('\n')
}

/** [레벨, 아래 글자, 진행 비율 0~1]. 최고 레벨이면 [레벨, '최고 레벨', 1.0] */
export function levelProgress(exp: number): [number, string, number] {
  const info = nextLevelInfo(exp)
  if (info === null) return [levelOf(exp), '최고 레벨', 1.0]
  const [floor, nxt] = info
  return [levelOf(exp), `다음 레벨까지 ${commas(nxt - exp)}`, Math.max(0.0, Math.min(1.0, (exp - floor) / (nxt - floor)))]
}

// ---------- 배율 표시 (view/rates.py) ----------
export const RATE_NAMES: Record<RateKey, string> = {
  exp: '경험치',
  grow: '작물 자람',
  coin: '수확 코인',
  gem: '클릭 보석',
  gacha_animal: '뽑기 동물',
  gacha_coin: '뽑기 코인',
  gacha_cost: '뽑기 가격',
}
/** 배수가 아니라 확률 그대로인 칸 ('40%') */
const PERCENT_KEYS: readonly RateKey[] = ['gacha_animal']
/** 작을수록 좋은 칸 (가격) */
const CHEAPER_KEYS: readonly RateKey[] = ['gacha_cost']

/** 배율 숫자를 짧게: 2 -> '2', 1.5 -> '1.5', 0.25 -> '0.25' (파이썬 f"{v:.2f}" 에서 끝의 0 을 뗌) */
export function rateText(v: number): string {
  return pyFixed(v, 2).replace(/0+$/, '').replace(/\.$/, '')
}

/** 칸 하나의 값 글자: 배수는 '×2', 확률은 '40%' (파이썬 round(v * 100, 2)) */
export function valueText(key: RateKey, v: number): string {
  if (PERCENT_KEYS.includes(key)) return `${rateText(pyRound(v * 100, 2))}%`
  return `×${rateText(v)}`
}

function goodForPlayer(key: RateKey, v: number): boolean {
  if (CHEAPER_KEYS.includes(key)) return v < DEFAULT_RATES[key]
  return v > DEFAULT_RATES[key]
}

/** 상단 바 표시 [글자, 말풍선] 또는 모두 기본값이면 null (파이썬 rates_badge) */
export function ratesBadge(rates: unknown): [string, string] | null {
  const r = cleanRates(rates)
  const ch = RATE_KEYS.filter((k) => r[k] !== DEFAULT_RATES[k]).map((k) => [k, r[k]] as [RateKey, number])
  if (!ch.length) return null
  const lead = ch.every(([k, v]) => goodForPlayer(k, v)) ? '🎉 ' : '배율 '
  const plain = ch.every(([k]) => !PERCENT_KEYS.includes(k) && !CHEAPER_KEYS.includes(k))
  let text: string
  if (ch.length === 1) {
    const [k, v] = ch[0]
    text = `${lead}${RATE_NAMES[k]} ${valueText(k, v)}`
  } else if (plain && new Set(ch.map(([, v]) => v)).size === 1) {
    text = `${lead}×${rateText(ch[0][1])}`
  } else if (plain) {
    const top = Math.max(...ch.map(([, v]) => v))
    text = `${lead}×${rateText(top)} 외 ${ch.length - 1}`
  } else {
    const [k, v] = ch[0]
    text = `${lead}${RATE_NAMES[k]} ${valueText(k, v)} 외 ${ch.length - 1}`
  }
  const tip = '배율 이벤트 중\n' + ch.map(([k, v]) => `${RATE_NAMES[k]} ${valueText(k, v)}`).join(' · ')
  return [text, tip]
}

// ---------- 매크로 의심 경고 (view/macro.py) ----------
export const BAND_TEXT = '🚨 매크로가 의심돼요! 작물들이 놀랐어요 · 매크로를 끄면 다시 자라요'
export const MINI_BAND_TEXT = '🚨 매크로 의심!'
export const CARD_TEXT = '매크로 의심 · 멈춤'
export const SURPRISE = '?!'
export const LOCK = '🔒'

// ---------- 부스트 (ui/widgets/common.py boost_text) ----------
export const BOOST_NAMES: Record<BoostKind, string> = { crop: '작물', level: '레벨' }

/** '작물 x2 · 28:41' (부스트 중이 아니면 빈 글자). name=false 면 'x2 · 28:41' */
/** 한도가 다시 차기까지 남은 시간 글자: '2시간 5분' / '3시간' / '45분'. 분은 올림이라 0분이 되지 않음 (1분 안쪽도 '1분') */
export function resetLeftText(ms: number): string {
  const min = Math.max(1, Math.ceil((Number.isFinite(ms) ? ms : 0) / 60_000))
  const h = Math.floor(min / 60)
  const m = min % 60
  if (h && m) return `${h}시간 ${m}분`
  return h ? `${h}시간` : `${m}분`
}

/** 상단 바 보석을 눌렀을 때의 안내 (웹에만 있음, 이슈 #172): 이번 구간(3시간)에 터치·흔들기로 받은 보석 수 / 한도와
 * 한도가 다시 차기까지 남은 시간. tap·shake 는 이번 구간에 받은 수, leftMs 는 core/shake.ts 의 gemPeriodLeftMs */
export function gemLimitText(v: { tap: number; shake: number; leftMs: number }): string {
  const S = DATA.shake
  return [
    `${S.GEM_PERIOD_HOURS}시간마다 받을 수 있는 보석`,
    `터치 ${v.tap} / ${S.TAP_GEM_PERIOD_MAX} · 흔들기 ${v.shake} / ${S.SHAKE_PERIOD_MAX}`,
    `${resetLeftText(v.leftMs)} 뒤에 다시 차요`,
  ].join('\n')
}

export function boostText(game: Game, kind: BoostKind, name = true): string {
  const info = game.boostInfo(kind)
  if (info === null) return ''
  const left = Math.max(0, Math.ceil(game.boostLeft(kind)))
  const head = name ? `${BOOST_NAMES[kind]} ` : ''
  const mm = String(Math.floor(left / 60)).padStart(2, '0')
  const ss = String(left % 60).padStart(2, '0')
  return `${head}x${info[0]} · ${mm}:${ss}`
}

// ---------- 작물 카드 (ui/main/cards.py update_card) ----------
export interface CropCard {
  /** 작물 이름 (농장 저장 키) */
  name: string
  /** 지금 단계 그림 주소 (모르면 null) */
  img: string | null
  /** '새싹 · 42%' / '수확 가능' */
  stage: string
  /** 이번 단계 진행 % */
  pct: number
  ripe: boolean
  /** 'Lv. 20 ★ · 10.88K코인' */
  info: string
  /** 말풍선: '수확하면 바구니에 1개 (10,880코인) · 최고 레벨' */
  tip: string
  /** 다 자랐을 때 버튼 글자 '수확' (값은 말풍선과 위 줄에: 수확하면 코인이 아니라 바구니로) */
  button: string
  /** 수확 버튼 말풍선 (바구니가 꽉 찼으면 안내) */
  buttonTip: string
  /** 바구니가 꽉 참 (다 자란 작물을 담지 못함) */
  full: boolean
}

/** 작물 카드 글자. 바구니가 꽉 찼는지는 Game 에서 봅니다 (파이썬 main_window 의 g.basket_free() <= 0) */
export function cropCard(game: Game, st: CropState): CropCard {
  const t = game.tables
  const coins = game.harvestCoins(st)
  const full = game.basketFree() <= 0
  const top = t.cropByName(st.id)?.data.levels.length ?? 0
  const topLv = st.level >= top
  return {
    name: st.id,
    img: t.cropFile(st.id, st.stage),
    stage: cropStageText(st, t),
    pct: cropPct(st, t),
    ripe: st.stage >= 3,
    info: `Lv. ${st.level}${topLv ? ' ★' : ''} · ${fmt(coins)}코인`,
    tip: harvestTip(coins, false) + (topLv ? ' · 최고 레벨' : ''),
    button: '수확',
    buttonTip: harvestTip(coins, full),
    full,
  }
}

// ---------- 기록 요약 (view/online.py summary_rows, when_text) ----------
/** 저장 시각 글자 (이 기기 시각 ms 또는 서버 ISO 시각). 모르면 '모름' */
export function whenText(t: unknown): string {
  let ms: number | null = null
  if (typeof t === 'string') ms = parseTime(t)?.getTime() ?? null
  else if (typeof t === 'number' && Number.isFinite(t)) ms = t
  if (ms === null) return '모름'
  const d = new Date(ms)
  const p2 = (n: number) => String(n).padStart(2, '0')
  return `${d.getMonth() + 1}월 ${d.getDate()}일 ${p2(d.getHours())}:${p2(d.getMinutes())}`
}

export interface SummaryLike {
  level?: number
  coins?: number
  gems?: number
  animals?: number
  basket?: number
  total?: number
  time?: unknown
}

/** 기록 요약을 [이름, 값 글자] 목록으로 (충돌 고르기 상자) */
export function summaryRows(s: SummaryLike | null | undefined): [string, string][] {
  const v = s ?? {}
  const n = (x: unknown) => (typeof x === 'number' && Number.isFinite(x) ? Math.trunc(x) : 0)
  return [
    ['레벨', `Lv. ${v.level ?? 1}`],
    ['코인', fmt(n(v.coins))],
    ['보석', fmt(n(v.gems))],
    ['바구니', `${commas(n(v.basket))}개`],
    ['동물', `${n(v.animals)}종`],
    ['총 입력', `${commas(n(v.total))}회`],
    ['저장 시각', whenText(v.time)],
  ]
}

// ---------- 동기화 점 (ui/main/topbar.py SyncDot, view/online.py status_tip) ----------
export interface SyncView {
  status: string
  loggedIn: boolean
  nickname: string
  needProfile?: boolean
  helping: boolean
  otherName: string
  helpers: readonly string[]
  serverVersion: string
}

function versionName(v: string): string {
  return v ? `v${v}` : '더 새 버전'
}

function namesText(names: readonly string[]): string {
  return names.map((n) => String(n) || '이름 모름').join(', ')
}

/** 동기화 점 말풍선 (로그인하지 않았으면 빈 글자) */
export function statusTip(st: SyncView): string {
  if (!st.loggedIn) return ''
  if (st.needProfile) return '닉네임을 정하면 기록이 서버에도 저장돼요'
  if (st.status === 'stale_web') return '새 버전이 있어요. 새로 고쳐 주세요.'
  if (st.helping) {
    const main = st.otherName || '이름 모름'
    if (st.status === 'outdated') {
      return (
        `주 기기(${main})가 더 새 버전(${versionName(st.serverVersion)})이라 화면은 이 기기 것을 그대로 보여 줘요. ` +
        '누른 횟수는 계속 주 기기 농장에 더해져요. 새로 고치면 농장도 같이 보여요'
      )
    }
    if (st.status === 'offline') return `서버에 연결하지 못했어요. 누른 횟수는 모아 두었다가 연결되면 주 기기(${main})에 보내요`
    return `같이 치는 중 · 주 기기(${main})의 농장에 누른 횟수가 더해져요`
  }
  const helpers = namesText(st.helpers)
  const tips: Record<string, string> = {
    synced: `${st.nickname} · 기록이 서버에 저장됐어요` + (helpers ? ` · 같이 치는 기기: ${helpers}` : ''),
    syncing: '서버와 기록을 맞추는 중이에요',
    offline: '서버에 연결하지 못했어요. 게임은 그대로 이 브라우저에 저장되고, 연결되면 다시 올려요',
    conflict: '이 기기와 서버의 기록이 달라요. 남길 기록을 골라 주세요',
    outdated:
      `다른 기기에서 더 새 버전(${versionName(st.serverVersion)})으로 저장한 기록이 있어서 ` + '이 기기 기록은 올리지 않아요. 새로 고치면 다시 이어져요',
  }
  return tips[st.status] ?? ''
}

/** 동기화 점 모양: 스킨 색 이름, 테두리 고리(충돌·같이 치기), 흐리게(맞추는 중) */
export function syncDot(status: string): { color: string; ring: boolean; faint: boolean } {
  const colors: Record<string, string> = {
    synced: 'HOT',
    syncing: 'GOLD',
    offline: 'SUB',
    conflict: 'GOLD',
    outdated: 'GOLD',
    helper: 'HOT',
    off: 'SUB',
    stale_web: 'GOLD',
  }
  return { color: colors[status] ?? 'SUB', ring: status === 'conflict' || status === 'helper', faint: status === 'syncing' }
}

// ---------- 로그인·닉네임 (ui/windows/account.py 글) ----------
const PROVIDER_NAMES: Record<string, string> = { google: 'Google', kakao: '카카오', discord: '디스코드' }
/** 로그인 방법 (net/config.py 순서) */
export const PROVIDERS: readonly string[] = SERVER.providers
export function providerName(p: string): string {
  return PROVIDER_NAMES[p] ?? p
}
// 처음 정하는 닉네임은 무료 (PC 는 나중에 바꿀 때 보석 NICK_GEMS 개, 웹에는 바꾸기가 없음). 글자 수 규칙은 net/auth.ts (파이썬 view/online.py)
export const NICK_PLACEHOLDER = `닉네임 (${NICK_MIN}~${NICK_MAX}자)`
export const NICK_FREE_NOTE = '처음 정하는 닉네임은 무료예요. 나중에 바꿀 때는 보석이 들어요.'
export const FIRST_SECTION = '처음 오셨나요?'
export const FIRST_TITLE = '처음이에요'
export const FIRST_TEXT = '쌀먹에서 쓸 닉네임을 정해 주세요. 친구와 순위표에 이 이름이 보여요. ' + NICK_FREE_NOTE
export const FIRST_BUTTON = '시작하기'

/** 입력 칸 옆 글자 수: '3/12자' (앞뒤 공백은 세지 않음, 파이썬 nick_count_text) */
export function nickCountText(text: unknown): string {
  return `${[...cleanNickname(text)].length}/${NICK_MAX}자`
}

/** 입력한 닉네임으로 [시작하기]를 누를 수 없는 까닭 (누를 수 있으면 ''). 빈 칸이면 아무 글 없이 막도록 null
 * (파이썬 nick_problem 의 처음 정하기: current·gems 없음) */
export function nickProblem(text: unknown): string | null {
  const nick = cleanNickname(text)
  if (!nick) return null
  return nicknameProblem(nick)
}
