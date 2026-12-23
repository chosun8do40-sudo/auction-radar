# 경매 매력점수 레이더 (auction-radar)

지역·반경·실투자금 조건으로 공매·경매 물건의 **매력점수(100점)** 와 **보수적 세후 순수익**을 계산해 보여주는 정적 웹사이트입니다.

- 라이브 사이트: <https://chosun8do40-sudo.github.io/auction-radar/>
- 저장소: <https://github.com/chosun8do40-sudo/auction-radar>
- 호스팅: GitHub Pages (`main` 브랜치 `/` 폴더, 빌드 없음 — 정적 HTML/CSS/JS)

> ⚠️ 현재 배포된 화면의 물건은 **구조 검증용 예시 데이터 24건**(`data/properties.json` 의 `meta.is_sample: true`)입니다.
> 실제 법원경매·온비드 공매 사건이 아니며, 화면 상단 배너에도 같은 내용이 표시됩니다.

---

## 주요 기능

| 기능 | 설명 |
| --- | --- |
| 자동 위치 판정 | 페이지를 열면 `navigator.geolocation.getCurrentPosition` 으로 현재 위치를 조회해 가장 가까운 시·도(17개 광역지자체)를 `지역` 기본값으로, `반경`을 **해당 도 전체**로 자동 설정 |
| 위치 실패 폴백 | 권한 거부·실패·타임아웃 시 경기도 · 해당 도 전체로 폴백하고 상단 안내 + `내 위치로 다시 잡기` 버튼 표시 |
| 링크 공유 | 필터 상태(지역·반경·실투자금·LTV·양도세·유형·기일·유찰·거래량·위험권리 제외·정렬)를 URL 쿼리와 `localStorage`에 동기화 |
| 데이터 분리 | 물건 데이터는 `data/properties.json` 에서 `fetch()` 로 로드, 실패 시 HTML 내장 예시로 폴백 |
| 상세 모달 | 매력점수 배점 막대, 자금·순수익 시뮬레이션, 권리·단지 메모, 임장 체크리스트(물건별 저장), 관심 물건 저장 |
| 디자인 | 데스크톱 2컬럼 / 모바일 1컬럼, 라이트·다크 자동, Pretendard(CDN) + system-ui 폴백, 키보드 접근성(Esc 닫기·포커스 트랩·스킵 링크) |

### URL 쿼리 파라미터

예: `?region=부산광역시&radius=province&budget=5000&ltv=70&tax=short&type=all&due=all&fail=0&vol=0&safe=true&sort=score`

| 파라미터 | 값 |
| --- | --- |
| `region` | 경기도, 서울특별시, …, 제주특별자치도, 전국 |
| `radius` | `province`(해당 도 전체), `10`, `20`, `30`, `50`, `all`(전국) |
| `budget` | 실투자금 한도(만원, 500~99999; 99999 = 제한없음) |
| `ltv` | 50~90 (5 단위) |
| `tax` | `short` / `mid` / `long` |
| `type` | `all` / `아파트` / `오피스텔` / `빌라` / `기타` |
| `due` | `all` / `7` / `14` / `30` (일) |
| `fail` | `0` / `1` / `2` (최소 유찰 횟수) |
| `vol` | `0` / `1` / `2` / `3` (최소 월 거래량) |
| `safe` | `true` / `false` (위험 권리 물건 제외) |
| `sort` | `score` / `profit` / `dday` / `discount` / `cash` |

URL에 위 파라미터가 하나라도 있으면 자동 위치 조회를 건너뛰고 URL 값을 우선 적용합니다.

---

## 폴더 구조

```
auction-radar/
├── index.html                      # 사이트 본체 (단일 HTML, 빌드 불필요)
├── data/
│   └── properties.json             # 물건 데이터 + meta (현재는 예시 24건)
├── scripts/
│   └── fetch_public_data.py        # 온비드 공매 + 국토부 실거래가 → properties.json 수집 스크립트
├── docs/
│   └── github-actions-example.yml  # 매일 자동 갱신 워크플로 예시 (수동으로 .github/workflows/ 에 등록)
└── .nojekyll
```

### `data/properties.json` 형식

```jsonc
{
  "meta": {
    "is_sample": true,               // false 면 실데이터(상단 배너가 파란색 실데이터 안내로 바뀜)
    "updated_at": "2026-12-23T17:56:00+09:00",
    "source_note": "…",
    "generator": "scripts/fetch_public_data.py",
    "counts": { "onbid_raw": 0, "emitted": 0 }
  },
  "items": [
    {
      "id": "gg1",
      "region": "경기도",            // 17개 시·도 명칭 중 하나
      "court": "수원지법 성남지원",
      "caseNo": "예시 2026타경10421",
      "title": "성남 수정구 단대동 푸르지오 59㎡",
      "addr": "경기 성남시 수정구 단대동 (예시)",
      "type": "아파트",              // 아파트 / 오피스텔 / 빌라 / 기타
      "lat": 37.4501, "lng": 127.1592,   // null 가능(온비드 목록 API는 좌표 미제공)
      "appraisal": 52000,            // 감정가 (만원)
      "minBid": 36400,               // 최저입찰가 (만원)
      "market": 49500,               // 시세 (만원)
      "estBidRatio": 0.93,           // 예상 낙찰가율(감정가 대비)
      "fails": 1,                    // 유찰 횟수
      "vol": 3.2,                    // 월 평균 거래량 (건)
      "dday": 4,                     // 매각·입찰 마감까지 남은 일수 (null = 일정 미정)
      "rights": "clean",             // clean / check / risk
      "assumed": 0, "repair": 450, "eviction": 150,  // 인수금·수리비·명도비 (만원)
      "note": "…",
      "year": 2012,                  // 준공연도 (null 가능)
      "units": 1015,                 // 세대수 (null 가능)
      "sourceUrl": null              // 원문 링크 (온비드 상세 URL 등)
    }
  ]
}
```

---

## 실데이터 연동

**확정 방향: 무료 공식 API 조합(온비드 공매 + 국토부 아파트 실거래가) — 유료 민간 경매 API 제외.**

**법원 경매는 무료 공식 오픈 API가 없습니다.** 그래서 이 사이트는 유료 민간 경매 API 대신
**무료 공식 조합 — ① 한국자산관리공사 온비드 공매 물건 + ② 국토교통부 아파트 매매 실거래가** — 으로
실데이터를 구성하는 방향으로 확정했습니다.

| 자료 | 제공처 | API | 환경변수 |
| --- | --- | --- | --- |
| 공매 물건 | 한국자산관리공사(온비드) | [온비드 부동산 물건목록 조회서비스](https://www.data.go.kr/data/15157207/openapi.do) (`OnbidRlstListSrvc2/getRlstCltrList2`) | `ONBID_API_KEY` |
| 아파트 시세·거래량 | 국토교통부 | [아파트 매매 실거래가 상세 자료](https://www.data.go.kr/data/15126468/openapi.do) (`RTMSDataSvcAptTradeDev/getRTMSDataSvcAptTradeDev`) | `MOLIT_API_KEY` |

`scripts/fetch_public_data.py` 가 하는 일:

1. 온비드에서 부동산 **매각(공매)** 물건을 수집 (`prptDivCd` 전체, `pvctTrgtYn` Y/N 순회).
2. 유형이 **아파트**이고 감정가·최저입찰가가 있는 물건만 추림.
3. 물건 PNU 앞 5자리(시군구 코드)로 국토부 아파트 실거래(최근 N개월)를 조회하고, **물건명에 들어 있는 단지명**과 실거래 단지명을 매칭.
4. 매칭된 실거래의 **중위 ㎡당 거래금액 × 건물면적**으로 시세(`market`)를, 최근 N개월 거래건수/N으로 월 거래량(`vol`)을 산출.
5. 감정가 대비 최저가율이 낮은 물건부터 `--max-items`(기본 60)건을 골라 `data/properties.json` 을 `meta.is_sample: false` 로 원자적 갱신.

### 연동 절차 (5단계)

1. **공공데이터포털 가입·활용신청** — <https://www.data.go.kr> 로그인 후
   - [온비드 부동산 물건목록 조회서비스](https://www.data.go.kr/data/15157207/openapi.do) → `활용신청` → 승인(자동) → 인증키 확인
   - [국토교통부 아파트 매매 실거래가 상세 자료](https://www.data.go.kr/data/15126468/openapi.do) → `활용신청` → 승인(자동) → 인증키 확인
2. **GitHub Secrets 등록** — 저장소 → `Settings` → `Secrets and variables` → `Actions` → `New repository secret`
   - `ONBID_API_KEY` = 온비드 API 인증키
   - `MOLIT_API_KEY` = 국토부 API 인증키
3. **워크플로 파일 등록** — Pickle의 GitHub 연결 토큰에는 `workflows` 쓰기 권한이 없어 `.github/workflows/` 파일은 CLI로 push할 수 없습니다.
   저장소 페이지에서 `Add file` → `Create new file` → 경로 `.github/workflows/fetch-data.yml` 입력 →
   [`docs/github-actions-example.yml`](docs/github-actions-example.yml) 내용을 그대로 붙여넣고 `Commit changes`.
4. **수동 1회 실행** — 저장소 → `Actions` → `실데이터 갱신 (온비드 공매 + 국토부 실거래가)` → `Run workflow`.
   종료 후 `data/properties.json` 이 커밋되면 사이트 상단 배너가 파란색 실데이터 안내로 바뀝니다(즉시 안 보이면 강력 새로고침 / 1~2분 후).
5. **자동 갱신** — 워크플로는 `cron: '0 21 * * *'`(매일 06:00 KST)로 자동 실행됩니다.
   비활성 저장소에서 스케줄이 꺼지는 GitHub 정책(60일 무활동)에 걸리면 Actions 탭의 `Enable workflow` 로 다시 켜세요.

> ⚠️ 저장소를 **public** 으로 유지하세요. GitHub Pages 무료 플랜은 public 저장소에서만 동작합니다.

### 로컬에서 직접 실행

```bash
cd auction-radar
ONBID_API_KEY='발급받은키' MOLIT_API_KEY='발급받은키' python3 scripts/fetch_public_data.py --dry-run
ONBID_API_KEY='발급받은키' MOLIT_API_KEY='발급받은키' python3 scripts/fetch_public_data.py   # data/properties.json 갱신

python3 scripts/fetch_public_data.py --self-test   # 네트워크 없이 파서·정규화 로직 점검(내장 픽스처)
python3 scripts/fetch_public_data.py --check       # 인증키 설정 여부 확인
python3 scripts/fetch_public_data.py               # 인증키가 없으면 아무것도 바꾸지 않고 안내만 출력
python3 -m http.server 8000                        # 로컬 미리보기 → http://localhost:8000/
```

동작 원칙:
- 인증키가 없으면 **기존 `data/properties.json` 을 그대로 두고** 안내만 출력합니다.
- API 오류·파싱 실패·결과 0건이면 역시 파일을 건드리지 않고 종료합니다(오류 시 exit code 1).
- 인증키는 Encoding/Decoding 어느 형식이어도 동작하도록 두 표기를 순서대로 시도합니다.

### 실데이터의 알려진 한계와 가정

- **공매 ≠ 경매**: 온비드는 한국자산관리공사 공매 물건입니다. 법원 경매 사건은 대법원 법원경매정보(<https://www.courtauction.go.kr>)에서 직접 확인해야 합니다.
- **아파트만 시세 산출**: 국토부 API가 아파트 실거래만 제공하므로, 실데이터 모드에서는 단지명이 매칭된 아파트 공매 물건만 출력됩니다. 오피스텔·빌라·상가·토지는 제외됩니다.
- **좌표 없음**: 온비드 목록 API는 좌표를 주지 않아 `lat`/`lng` 가 `null` 입니다. 실데이터 모드에서는 `반경 N km` 필터에 좌표 없는 물건이 표시되지 않으니 `해당 도 전체`(자동 위치 기본값) 또는 `전국` 을 사용하세요.
- **보수적 가정**: 예상 낙찰가율 0.92, 수리비·명도비·인수금 0원, 권리상태 `확인 필요`(`check`). `meta.assumptions` 에 기록됩니다.
- **권리관계 미반영**: 온비드 목록 API에는 선순위 임차인·유치권 정보가 없어, 점수 20점 중 권리 안전도는 항상 10점(`check`)입니다. 공고문·현황조사서·등기부등본 확인이 필요합니다.
- **예상 낙찰가율**: 낙찰 이력 API(온비드 입찰정보)를 추가 연동하기 전까지는 고정 가정값입니다.
- **투자 권유 아님**: 모든 점수·수익은 입력한 가정에 기반한 참고치입니다.

---

## 변경 이력

- 2026-12-23: Pickle 미니앱(`mini-apps/auction-radar`)을 실제 웹사이트로 재구성해 GitHub Pages에 배포.
  자동 위치 판정·URL/localStorage 동기화·데이터 분리(`data/properties.json`)·실데이터 수집 스크립트(`scripts/fetch_public_data.py`) 추가.
  `prompt:` 링크를 일반 웹 링크(대법원 법원경매정보·온비드·공공데이터포털·GitHub)로 교체.
