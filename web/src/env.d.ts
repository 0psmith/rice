// 빌드가 만들어 주는 모듈 (vite.config.ts 의 resourcesPlugin)
declare module 'virtual:ssalmeok-animal-files' {
  /** 내장 동물 id -> 그 폴더의 그림 파일 이름들 (resources/animals/<id>/) */
  const files: Record<string, string[]>
  export default files
}
