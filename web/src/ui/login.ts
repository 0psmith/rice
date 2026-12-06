// 로그인 전 화면: 불러오는 중, 로그인(Google·카카오·디스코드), 처음 로그인의 닉네임 정하기. 글은 PC 계정 창(ui/windows/account.py)과 같은 말투.
// 웹은 로그인해야 씁니다 (같은 농장을 쓰는 것이 목적). 계정 합치기·삭제·로그인 방법 연결은 웹에 없습니다.
import { type App, h } from './app'
import { NICK_MAX } from '../net/auth'
import { FIRST_BUTTON, FIRST_SECTION, FIRST_TEXT, FIRST_TITLE, NICK_PLACEHOLDER, PROVIDERS, nickCountText, nickProblem, providerName } from './view'

const ICON = 'icon-192.png'
/** 로그인 확인이 이만큼 넘게 걸리면 연결 안내를 더함 (오프라인에서 로그인 기억이 만료됐으면 supabase-js 가 약 25초 다시 해 봄) */
const SLOW_MS = 4_000

/** 불러오는 중 (로그인 상태를 아직 모름) */
export function renderLoading(el: HTMLElement): void {
  el.textContent = ''
  const slow = h('p', { class: 'muted', text: '로그인을 확인하고 있어요. 오래 걸리면 인터넷 연결을 확인해 주세요.' })
  slow.hidden = true
  el.append(h('div', { class: 'center-box' }, h('img', { class: 'logo', src: ICON, alt: '' }), h('p', { text: '불러오는 중이에요…' }), slow))
  setTimeout(() => {
    if (el.isConnected) slow.hidden = false
  }, SLOW_MS)
}

/** 로그인 화면 */
export function renderLogin(el: HTMLElement, app: App): void {
  const o = app.online
  el.textContent = ''
  const note = app.session.carried || o.error
  el.append(
    h(
      'div',
      { class: 'center-box' },
      h('img', { class: 'logo', src: ICON, alt: '' }),
      h('h1', { text: '쌀먹' }),
      h('p', { class: 'lead', text: 'PC와 같은 계정으로 로그인하면 같은 농장을 폰에서 보고, 눌러서 키울 수 있어요.' }),
      note ? h('p', { class: 'error', role: 'alert', text: note }) : null,
      h(
        'div',
        { class: 'login-buttons' },
        ...PROVIDERS.map((p) =>
          h('button', {
            class: `btn login ${p}`,
            type: 'button',
            text: `${providerName(p)}로 로그인`,
            onclick: (e: Event) => {
              ;(e.currentTarget as HTMLButtonElement).disabled = true
              void o.login(p)
            },
          }),
        ),
      ),
      h(
        'p',
        { class: 'muted small' },
        '서버에는 농장 기록(누른 횟수 포함)과 닉네임이 올라가요. 로그인한 이메일은 다른 사람에게 보이지 않아요. ' +
          '여러 기기에서 같이 칠 때도 보내는 것은 누른 횟수뿐이에요.',
      ),
      h('p', { class: 'muted small version', text: `v${app.version}` }),
    ),
  )
}

/** 처음 로그인: 닉네임 정하기 (파이썬 계정 창의 '처음 오셨나요?', 무료).
 * 입력 칸 옆 글자 수와 칸 아래 안내는 칠 때마다 고치고, 규칙에 어긋나거나 빈 칸이면 [시작하기]를 끕니다 (PC nick_box·update_nick 과 같음).
 * 칸은 앞뒤 공백 자리로 NICK_MAX 보다 4자 더 받습니다 (붙여 넣은 긴 이름이 말없이 잘리지 않게). */
export function renderNickname(el: HTMLElement, app: App): void {
  el.textContent = ''
  const input = h('input', {
    class: 'input',
    type: 'text',
    placeholder: NICK_PLACEHOLDER,
    maxlength: String(NICK_MAX + 4),
    autocomplete: 'nickname',
    enterkeyhint: 'done',
  })
  const count = h('span', { class: 'nick-count muted small' })
  const err = h('p', { class: 'error', role: 'alert' })
  err.hidden = true
  const go = h('button', { class: 'btn primary', type: 'button', text: FIRST_BUTTON })
  let serverErr = '' // 보낸 뒤 서버가 돌려준 오류 (다시 치면 지움)
  let busy = false
  /** 글자 수, 칸 아래 안내, [시작하기]를 켤지를 지금 글로 고침 */
  const update = () => {
    const problem = nickProblem(input.value)
    count.textContent = nickCountText(input.value)
    go.disabled = problem !== '' || busy
    const msg = serverErr || problem || ''
    if (err.textContent !== msg) err.textContent = msg
    err.hidden = !msg
  }
  const submit = async () => {
    if (busy || nickProblem(input.value) !== '') return update()
    busy = true
    serverErr = ''
    update()
    const msg = await app.online.createProfile(input.value)
    busy = false
    serverErr = msg
    update()
    if (msg) input.focus()
  }
  go.addEventListener('click', () => void submit())
  input.addEventListener('input', () => {
    serverErr = ''
    update()
  })
  input.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.isComposing) void submit()
  })
  const online = h('p', { class: 'error online-error', role: 'alert' })
  el.append(
    h(
      'div',
      { class: 'center-box' },
      h('h2', { text: FIRST_SECTION }),
      online,
      h('div', { class: 'card' }, h('strong', { text: FIRST_TITLE }), h('p', { text: FIRST_TEXT }), h('div', { class: 'nick-row' }, input, count, go), err),
      // PC 계정 창의 '다른 방법으로 이미 가입했어요' -> [빈 계정 지우기] 와 같음: 방금 만들어진 빈 계정을 지우고 로그아웃
      h('p', { class: 'muted small', text: '다른 방법으로 이미 가입했다면, 방금 만들어진 빈 계정을 지우고 원래 쓰던 방법으로 다시 로그인해요.' }),
      h('button', { class: 'btn ghost small', type: 'button', text: '다른 계정으로 로그인', onclick: () => void app.logout(true) }),
    ),
  )
  update()
  updateNickname(el, app)
  setTimeout(() => input.focus(), 0)
}

/** 닉네임 화면의 온라인 오류 글만 고침 (입력한 닉네임은 그대로) */
export function updateNickname(el: HTMLElement, app: App): void {
  const p = el.querySelector<HTMLElement>('.online-error')
  if (!p) return
  const text = app.online.error
  if (p.textContent !== text) p.textContent = text
  p.hidden = !text
}
