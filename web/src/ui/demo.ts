// 개발용 화면 확인 (npm run dev 에서 주소 뒤에 ?demo=login|nick|main|helper|other). 진짜 서버 대신 가짜 서버(test/fakeServer.ts)와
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

/** 보기 좋은 농장 (작물 여러 단계, 켜 둔 동물, 봄 스킨) */
function demoFarm(): Row {
  return {
    coins: 12345,
    gems: 42,
    exp: 23456,
    auto: false,
    skins: ['green', 'spring'],
    skin: 'spring',
    fonts: ['default'],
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
  }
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
