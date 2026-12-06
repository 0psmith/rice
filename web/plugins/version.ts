// 빌드 결과(dist/)에 version.json {"version": ...} 을 더하는 Vite 플러그인.
// 숫자는 game-data.json 의 version (파이썬 VERSION 에서 뽑은 것)을 읽어 옵니다. 웹 안에 버전을 따로 적지 않습니다 (src/net/version.ts 가 읽음).
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import type { Plugin } from 'vite'

const DATA_FILE = resolve(import.meta.dirname, '../src/data/game-data.json')
const FILE = 'version.json'

/** game-data.json 의 버전 */
export function dataVersion(file: string = DATA_FILE): string {
  const v = (JSON.parse(readFileSync(file, 'utf-8')) as { version?: unknown }).version
  if (typeof v !== 'string' || !/^\d+\.\d+\.\d+$/.test(v)) throw new Error(`${file} 의 version 이 세 자리 숫자가 아니에요: ${String(v)}`)
  return v
}

/** version.json 의 내용 */
export function versionJson(version: string): string {
  return JSON.stringify({ version }) + '\n'
}

export function versionPlugin(file: string = DATA_FILE): Plugin {
  return {
    name: 'ssalmeok-version',
    // 빌드 결과에 version.json 을 더함 (dist/version.json)
    generateBundle() {
      this.emitFile({ type: 'asset', fileName: FILE, source: versionJson(dataVersion(file)) })
    },
    // 개발 서버(npm run dev)에서도 같은 주소(version.json)로 보이게 함
    configureServer(server) {
      server.middlewares.use((req, res, next) => {
        if ((req.url ?? '').split('?')[0] !== `/${FILE}`) return next()
        res.setHeader('Content-Type', 'application/json')
        res.setHeader('Cache-Control', 'no-store')
        res.end(versionJson(dataVersion(file)))
      })
    },
  }
}
