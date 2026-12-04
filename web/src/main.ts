// 웹 쌀먹의 시작점. 지금은 빈 화면에 이름과 버전만 보입니다 (버전은 PC 앱과 같은 숫자, game-data.json 에서 읽음).
import data from './data/game-data.json'

const app = document.getElementById('app')
if (app) {
  app.textContent = `쌀먹 ${data.version}`
}
