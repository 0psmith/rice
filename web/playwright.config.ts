// 화면 그림 찍기 (Playwright, Chromium 만). npm test·scripts/check.py 에는 들어가지 않습니다: `npm run shots` 로 따로 돌림.
// 개발 서버를 가짜 서버 화면(?demo=...)으로 켜서 폰 크기(390x844) 그림을 저장소 맨 위 .ai/web-shots/ 에 남깁니다 (커밋하지 않음).
import { defineConfig, devices } from '@playwright/test'

const PORT = 5199

export default defineConfig({
  testDir: './e2e',
  outputDir: '../.ai/playwright',
  reporter: 'list',
  use: {
    ...devices['Desktop Chrome'],
    baseURL: `http://localhost:${PORT}/`,
    viewport: { width: 390, height: 844 },
    deviceScaleFactor: 1,
    isMobile: true,
    hasTouch: true,
    locale: 'ko-KR',
  },
  projects: [{ name: 'chromium' }],
  webServer: {
    command: `npx vite --port ${PORT} --strictPort`,
    url: `http://localhost:${PORT}/`,
    reuseExistingServer: false,
    timeout: 60_000,
  },
})
