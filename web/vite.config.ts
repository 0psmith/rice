// 웹 쌀먹 빌드 설정. 상대 경로(base './')로 빌드해서 어느 주소(GitHub Pages 하위 폴더 등)에 올려도 동작합니다.
// 그림·글꼴은 저장소 맨 위의 resources/ 에 하나만 두고, 빌드할 때 dist/res/ 로 복사합니다 (웹 폴더에 따로 복사해 커밋하지 않음).
import { cpSync, existsSync, mkdirSync, readFileSync, readdirSync, statSync } from 'node:fs'
import { extname, join, resolve, sep } from 'node:path'
import type { Plugin } from 'vite'
import { defineConfig } from 'vitest/config'
import { versionPlugin } from './plugins/version.ts'

const RESOURCES = resolve(import.meta.dirname, '../resources')
// 웹에서 쓰는 것만 (arcade 는 PC 전용 게임 그림이라 뺌)
const COPY = ['images', 'fonts', 'animals', 'skins', 'effects', 'icon.ico']
const MIME: Record<string, string> = {
  '.png': 'image/png',
  '.gif': 'image/gif',
  '.json': 'application/json',
  '.ttf': 'font/ttf',
  '.otf': 'font/otf',
  '.ico': 'image/x-icon',
}

/** 화면이 그림 파일이 있는지 미리 알게 내장 동물 폴더의 파일 이름 목록을 모듈로 줍니다 (virtual:ssalmeok-animal-files).
 * 브라우저는 폴더를 볼 수 없어서 (파이썬 ui/main/animals.py 는 시트 -> <id>_<상태>_32px.gif -> 다른 크기 GIF 순서로 찾음) */
const ANIMAL_FILES = 'virtual:ssalmeok-animal-files'

export function animalFiles(dir: string = join(RESOURCES, 'animals')): Record<string, string[]> {
  const out: Record<string, string[]> = {}
  if (!existsSync(dir)) return out
  for (const name of readdirSync(dir).sort()) {
    const sub = join(dir, name)
    if (statSync(sub).isDirectory()) out[name] = readdirSync(sub).filter((f) => /\.(png|gif)$/i.test(f)).sort()
  }
  return out
}

function resourcesPlugin(): Plugin {
  let outDir = ''
  return {
    name: 'ssalmeok-resources',
    resolveId(id) {
      return id === ANIMAL_FILES ? '\0' + ANIMAL_FILES : null
    },
    load(id) {
      return id === '\0' + ANIMAL_FILES ? `export default ${JSON.stringify(animalFiles())}` : null
    },
    configResolved(config) {
      outDir = resolve(config.root, config.build.outDir)
    },
    // 빌드가 끝나면 resources/ 의 필요한 부분을 dist/res/ 로 복사
    closeBundle() {
      const dest = join(outDir, 'res')
      mkdirSync(dest, { recursive: true })
      for (const name of COPY) {
        const from = join(RESOURCES, name)
        if (existsSync(from)) cpSync(from, join(dest, name), { recursive: true })
      }
    },
    // 개발 서버(npm run dev)에서도 같은 주소(res/...)로 보이게 함
    configureServer(server) {
      server.middlewares.use((req, res, next) => {
        const url = decodeURIComponent((req.url ?? '').split('?')[0])
        const m = /^\/res\/(.+)$/.exec(url)
        if (!m) return next()
        const file = resolve(RESOURCES, m[1])
        const inside = file.startsWith(RESOURCES + sep)
        const top = m[1].split('/')[0]
        if (!inside || !COPY.includes(top) || !existsSync(file) || !statSync(file).isFile()) return next()
        res.setHeader('Content-Type', MIME[extname(file).toLowerCase()] ?? 'application/octet-stream')
        res.end(readFileSync(file))
      })
    },
  }
}

export default defineConfig({
  base: './',
  plugins: [resourcesPlugin(), versionPlugin()],
  test: {
    include: ['test/**/*.test.ts'],
  },
})
