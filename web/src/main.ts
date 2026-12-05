// 웹 쌀먹의 시작점. 화면 틀은 ui/app.ts 의 startApp.
// 개발 서버(npm run dev)에서만 주소 뒤 ?demo=... 로 가짜 서버 화면을 켤 수 있습니다 (ui/demo.ts, 빌드에는 들어가지 않음).
import { startApp } from './ui/app'

const root = document.getElementById('app')
if (root) {
  const demo = import.meta.env.DEV ? new URLSearchParams(location.search).get('demo') : null
  if (demo) {
    void import('./ui/demo').then((m) => startApp(root, m.demoDeps(demo)))
  } else {
    startApp(root)
  }
}
