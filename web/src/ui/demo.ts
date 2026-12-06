// 개발용 화면 확인 (npm run dev 에서 주소 뒤에 ?demo=login|nick|main|helper|other). 상점·뽑기·순위·설정 탭은 main 에서 아래 탭으로. 진짜 서버 대신 가짜 서버(test/fakeServer.ts)와
// 가짜 로그인으로 켭니다. 빌드에는 들어가지 않습니다 (main.ts 가 import.meta.env.DEV 일 때만 불러옴). 이 브라우저의 localStorage 도 쓰지 않음.
//  - login: 로그인 전 / nick: 처음 로그인(닉네임 정하기) / main: 이 폰이 주 기기 / helper: PC 가 켜 있어 같이 치는 기기 /
//    other: 다른 탭이 맞추는 중이라 보기만 함
import { cleanFarm } from '../core/farm'
import { VERSION } from '../net/version'
import type { LockManagerLike } from '../app/online'
import { webLock } from '../app/online'
import type { SessionDeps } from '../app/session'
import { MemoryStorage, SyncStore } from '../net/store'
import { FakeAuth } from '../../test/fakeAuth'
import { FakeServer, type Row } from '../../test/fakeServer'

/** 보기 좋은 농장 (작물 여러 단계, 켜 둔 동물, 봄 스킨, 바구니에 담긴 작물) */
function demoFarm(): Row {
  return {
    coins: 12345,
    gems: 420,
    exp: 23456,
    auto: false,
    skins: ['green', 'blue', 'spring'],
    skin: 'spring',
    fonts: ['default', 'galmuri'],
    font: 'default',
    effects: [],
    crops: [
      { id: '데이지', level: 5, stage: 3, progress: 0 },
      { id: '쌀', level: 3, stage: 2, progress: 61 },
      { id: '호두', level: 2, stage: 1, progress: 12 },
      { id: '밤', level: 1, stage: 0, progress: 40 },
      { id: '딸기', level: 1, stage: 0, progress: 3 },
    ],
    animals: { cat: 1, dog: 2, g_alpaca: 1 },
    animal_slots: 3,
    animal_on: ['cat', 'dog', 'g_alpaca'],
    walk_slots: 1,
    walk_on: [],
    season: 1,
    // 바구니: 수확해 담아 둔 작물 (팔면 코인)
    basket: {
      cap: 300,
      crops: {
        데이지: { n: { '5': 40, '4': 12 }, coins: 1300 },
        쌀: { n: { '3': 25 }, coins: 1500 },
        호두: { n: { '2': 6 }, coins: 1434 },
      },
    },
  }
}

/** 순위 탭에 보일 가짜 순위 (u1 = 나) */
function demoRanking(srv: FakeServer): void {
  const names = ['키보드장인', '쌀먹왕', '타자왕', '밤샘농부', '고양이집사', '느긋한소', '새벽코더', '딸기러버']
  srv.leaders = names.map((nickname, i) => ({
    rank: i + 1,
    user_id: nickname === '쌀먹왕' ? 'u1' : `x${i}`,
    nickname,
    level: 30 - i * 3,
    total: 2_400_000 - i * 260_000,
    animal_count: 18 - i * 2,
    skin: 'green',
  }))
  const period = (scale: number) =>
    names.map((nickname, i) => ({ rank: i + 1, user_id: nickname === '쌀먹왕' ? 'u1' : `x${i}`, nickname, level: 30 - i * 3, presses: Math.round((9000 - i * 950) * scale) }))
  srv.periodRows.set('global|day|0', period(1))
  srv.periodRows.set('global|week|0', period(5.5))
  srv.periodRows.set('global|month|0', period(21))
  srv.periodRows.set('global|season|0', period(40))
  srv.periodRows.set('friends|day|0', period(1).slice(0, 3))
  srv.myPresses = { day: 8050, week: 44275, month: 169050 }
}

/** 잠금을 늘 못 잡는 잠금 관리자 (다른 탭이 맞추는 중) */
const takenLocks: LockManagerLike = {
  request: (_name, _options, cb) => Promise.resolve(cb(null)),
}

export function demoDeps(kind: string): SessionDeps {
  const srv = new FakeServer({ now: () => Date.now() })
  srv.rates = { exp: 2, grow: 1, coin: 1, gem: 1 } // 상단 바 배율 표시
  srv.addUser('u1', kind === 'nick' ? null : '쌀먹왕')
  const auth = new FakeAuth(srv, kind === 'login' ? null : 'u1')
  demoRanking(srv)
  const storage = new MemoryStorage()
  const store = new SyncStore(storage)
  const farm = cleanFarm(demoFarm())
  store.saveRecord(23456, farm)
  if (kind === 'helper') {
    srv.users.get('u1')!.save = {
      user_id: 'u1',
      total: 30000,
      farm: structuredClone({ ...farm, coins: 20480, gems: 50 }),
      level: 1,
      app_version: VERSION,
      device_id: 'pc',
      device_name: '거실 PC',
      updated_at: new Date(Date.now() - 10_000).toISOString(),
      absorbed: {},
      absorbed_gems: {},
      season: 1,
    }
  }
  return {
    api: auth.api(),
    auth,
    storage,
    store,
    lock: webLock(kind === 'other' ? takenLocks : null),
    checkNewer: async () => null,
    onStorage: null,
    notes: null,
    log: (m) => console.info(m),
  }
}
