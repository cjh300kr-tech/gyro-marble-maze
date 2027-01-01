# 자이로 구슬 미로 (Gyro Marble Maze)

폰을 기울여 쇠구슬을 굴리고, 함정 구멍을 피해 빛나는 골인 지점까지 도달하는 5단계 미로 게임입니다. HTML 파일 하나로 동작하며, 기울기 센서를 지원하지 않는 기기에서는 터치 모드로 플레이할 수 있습니다.

- 라이브: https://cjh300kr-tech.github.io/gyro-marble-maze/
- 게임 파일: `index.html` (단일 파일, 외부 의존성 없음)
- 조작: 폰 기울이기(자이로 센서) 또는 터치 모드
- 구슬 속도: 1×~30× 슬라이더·프리셋 버튼(기본 15×, 선택값은 브라우저에 저장)
- 화면: 세로 화면 최적화 — 시작하기를 누르면 전체화면으로 전환하고 세로 방향 고정을 시도
  (`screen.orientation.lock('portrait')`, 미지원 브라우저는 가로 회전 시 "세로로 돌려 주세요" 안내)
- 상단의 작은 `전체화면`/`나가기` 버튼으로 언제든 전체화면을 오가고, 뒤로가기·스와이프로도 빠져나온다

## PWA (홈 화면 설치형 앱)

- `manifest.webmanifest` — 앱 이름·아이콘·테마 색(standalone, portrait)
- `sw.js` — 서비스 워커(HTML 네트워크 우선, 정적 자산 스테일-와일-리밸리데이트, 오프라인 캐시 폴백)
- `icons/` — `icon-192.png`, `icon-512.png`, `icon-maskable-512.png`(안전권 72%), `apple-touch-icon.png`
- 아이콘 재생성: `python3 tools/make_icons.py` (PIL + numpy)

## GitHub Pages

`main` 브랜치 루트(`/`)를 GitHub Pages 소스로 사용합니다. `index.html`을 수정해 `main`에 푸시하면 자동으로 다시 배포됩니다.
