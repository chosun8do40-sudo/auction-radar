# 경매 매력점수 레이더 (auction-radar)

지역·반경·실투자금 조건으로 공매·경매 물건의 **매력점수(100점)** 와 **보수적 세후 순수익**을 계산해 보여주는 정적 웹사이트입니다.

- 라이브 사이트: <https://chosun8do40-sudo.github.io/auction-radar/>
- 저장소: <https://github.com/chosun8do40-sudo/auction-radar>
- 호스팅: GitHub Pages (`main` 브랜치 `/` 폴더, 빌드 없음 — 정적 HTML/CSS/JS)

> ✅ **현재 데이터: 실데이터 (`meta.is_sample: false`)**
> 2026-12-23 18:18 KST 기준 — 온비드 공매 물건 **60건**(아파트 24 · 오피스텔 18 · 빌라 18, 16개 시·도)을
> 국토부 아파트 매매 실거래가와 매칭해 생성했습니다. 아파트 24건 중 **10건은 실거래 기반 시세·월 거래량**이 매칭됐고,
> 나머지 50건(매칭 없는 아파트 + 오피스텔·빌라)은 **`시세 미확인(감정가 기준)`** 으로 솔직하게 표시합니다.
> 상단 배너: 「실시간 공공데이터 연동 · 온비드 공매 + 국토부 아파트 실거래가」.

---

## 주요 기능

| 기능 | 설명 |
| --- | --- |
| 자동 위치 판정 | 페이지를 열면 `navigator.geolocation.getCurrentPosition` 으로 현재 위치를 조회해 가장 가까운 시·도(17개 광역지자체)를 `지역` 기본값으로, `반경`을 **해당 도 전체**로 자동 설정 |
| 위치 실패 폴백 | 권한 거부·실패·타임아웃 시 경기도 · 해당 도 전체로 폴백하고 상단 안내 + `내 위치로 다시 잡기` 버튼 표시 |
| 링크 공유 | 필터 상태(지역·반경·실투자금·LTV·양도세·유형·기일·유찰·거래량·위험권리 제외·정렬)를 URL 쿼리와 `localStorage`에 동기화 |
| 데이터 분리 | 물건 데이터는 `data/properties.json` 에서 `fetch()` 로 로드, 실패 시 HTML 내장 예시(24건)로 폴백 |
| 정직한 시세 표기 | 시세가 실거래로 매칭되면 `시세`, 아니면 `시세 미확인(감정가 기준)` · 월 거래량 `미확인` 으로 표시. 점수·수익 계산의 기준값이 감정가로 대체됐음을 카드·모달·메모에 명시 |
| 상세 모달 | 매력점수 배점 막대, 자금·순수익 시뮬레이션, 권리·단지 메모, 임장 체크리스트(물건별 저장), 관심 물건 저장, 원문 공고 링크(온비드 상세) |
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
│   └── properties.json             # 물건 데이터 + meta (현재 실데이터 60건, is_sample:false)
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
    "is_sample": false,             // true 면 예시 데이터(상단 배너가 주황색 예시 안내)
    "molit_linked": true,           // false = 온비드 단독(시세·거래량 미연동)
    "updated_at": "2026-12-23T18:18:16+09:00",
    "source_note": "…",
    "source_label": "온비드 공매 + 국토부 아파트 실거래가 연동",
    "generator": "scripts/fetch_public_data.py",
    "assumptions": { "est_bid_ratio": 0.92, "rights_status": "check", "…": "…" },
    "counts": { "onbid_raw_total": 14000, "onbid_raw": 60, "matched_trades": 10, "emitted": 60, "regions": 16 }
  },
  "items": [
    {
      "id": "onbid-2026-01266-011-6259157",
      "region": "대전광역시",             // 17개 시·도 중 하나 (전남광주통합특별시는 구/시·군으로 구분해 매핑)
      "court": "온비드 공매 · 한국자산관리공사",
      "caseNo": "2026-01266-011",         // 온비드 물건관리번호(cltrMngNo)
      "title": "대전광역시 유성구 봉명동 612-2 봉명정한드리미아 제3층 제303호",
      "addr": "대전광역시 유성구 봉명동",
      "type": "아파트",                    // 아파트 / 오피스텔 / 빌라
      "lat": null, "lng": null,           // 온비드 목록 API는 좌표 미제공
      "appraisal": 6100,                  // 감정가 (만원)
      "minBid": 610,                      // 최저입찰가 (만원)
      "market": 8434,                     // 시세 (만원) · null = 시세 미확인
      "marketBasis": "trades",            // trades = 국토부 실거래 매칭 / appraisal = 감정가 기준 대체 표시
      "estBidRatio": 0.92,                // 예상 낙찰가율(가정)
      "fails": 3,                         // 유찰 횟수 (usbdNft)
      "vol": 1.0,                         // 월 평균 실거래 건수 · null = 미확인
      "dday": 56,                         // 입찰 마감까지 남은 일수 (null = 일정 미정)
      "rights": "check",                  // 온비드 목록 API엔 권리정보가 없어 항상 '확인 필요'
      "assumed": 0, "repair": 0, "eviction": 0,
      "note": "온비드 공매 · 감정가 대비 최저가 10% · 유찰 3회 · 시세는 국토부 아파트 실거래…",
      "year": 2012,                       // 실거래 매칭 시 단지 준공연도
      "units": null,
      "sourceUrl": "https://www.onbid.co.kr/op/cltrpbancinf/cltrdtl/CltrDtlController/mvmnCltrDtl.do?onbidCltrno=…"
    }
  ]
}
```

---

## 실데이터 연동

**확정 방향: 무료 공식 API 조합(온비드 공매 + 국토부 아파트 실거래가) — 유료 민간 경매 API 제외.**

**법원 경매는 무료 공식 오픈 API가 없습니다.** 그래서 이 사이트는
① 한국자산관리공사 온비드 공매 물건 + ② 국토교통부 아파트 매매 실거래가 로 실데이터를 구성합니다.

| 자료 | 제공처 | API | 환경변수 |
| --- | --- | --- | --- |
| 공매 물건 | 한국자산관리공사(온비드) | [온비드 부동산 물건목록 조회서비스](https://www.data.go.kr/data/15157207/openapi.do) — `B010003/OnbidRlstListSrvc2/getRlstCltrList2` | `ONBID_API_KEY` |
| 아파트 시세·거래량 | 국토교통부 | 아파트 매매 실거래가 자료 — `1613000/RTMSDataSvcAptTrade/getRTMSDataSvcAptTrade` (계정에 없으면 상세 자료 `RTMSDataSvcAptTradeDev` 로 자동 폴백) | `MOLIT_API_KEY` |

> 인증키는 Encoding/Decoding 어느 형식이어도 됩니다. `%` 가 포함된(이미 URL 인코딩된) 키는 그대로 `serviceKey=` 뒤에 붙이고,
> 아니면 `urllib.parse.quote(key, safe="")` 로 인코딩합니다. 키 값은 로그·파일·커밋 어디에도 출력되지 않습니다.

### `scripts/fetch_public_data.py` 가 하는 일

1. **온비드**에서 부동산 **매각(공매)** · 입찰 예정/진행(`pbctStatCd` 0001/0002) · 수의계약 불가(`pvctTrgtYn=N`) 물건을 페이지당 1,000건씩 수집 (기본 14페이지 = 14,000건).
2. 지분물건(`alcYn=Y`)·비주거(상가·근린·토지 등)·감정가/최저가 결측·기간(오늘~60일) 밖 물건을 제외하고 **주거용(아파트·오피스텔·빌라)** 후보를 고름.
3. 유형 쿼터(아파트 24 / 오피스텔 18 / 빌라 18) 안에서 감정가 대비 최저가율이 낮은 순으로, 시·도를 번갈아(라운드로빈) 뽑아 **전국 16개 시·도 60건**으로 분산 (시·도별 상한 8).
4. 후보 아파트의 PNU 앞 5자리(시군구 코드)로 **국토부 아파트 실거래**(최근 3개월)를 조회하고, 물건명 안의 **단지명**과 실거래 단지명을 매칭.
5. 매칭되면 **중위 ㎡당 거래금액 × 건물면적**을 `market`(시세), 최근 3개월 건수/3을 `vol`(월 거래량)로 넣고 `marketBasis:"trades"`.
   매칭이 안 되면(또는 오피스텔·빌라) `market:null`, `vol:null`, `marketBasis:"appraisal"` 로 두고 화면에서 **감정가 기준**으로 대체 표시.
6. 감정가 대비 최저가율을 함께 적은 `note`, 온비드 원문 상세 `sourceUrl` 을 붙여 `data/properties.json` 을 원자적으로 갱신 (`meta.is_sample:false`).

### 매일 자동 갱신 절차 (5단계)

1. **공공데이터포털 가입·활용신청** — <https://www.data.go.kr> 로그인 후 아래 두 API 활용신청(자동 승인) → 인증키 확인
   - 한국자산관리공사_온비드 부동산 물건목록 조회서비스 → `ONBID_API_KEY`
   - 국토교통부_아파트 매매 실거래가 자료(또는 상세 자료) → `MOLIT_API_KEY`
2. **GitHub Secrets 등록** — 저장소 → `Settings` → `Secrets and variables` → `Actions` → `New repository secret`
   - `ONBID_API_KEY` = 온비드 API 인증키
   - `MOLIT_API_KEY` = 국토부 API 인증키
3. **워크플로 파일 등록** — Pickle의 GitHub 연결 토큰에는 `workflows` 쓰기 권한이 없어 `.github/workflows/` 파일은 CLI로 push할 수 없습니다.
   저장소 페이지에서 `Add file` → `Create new file` → 경로 `.github/workflows/fetch-data.yml` 입력 →
   [`docs/github-actions-example.yml`](docs/github-actions-example.yml) 내용을 그대로 붙여넣고 `Commit changes`.
4. **수동 1회 실행** — 저장소 → `Actions` → `실데이터 갱신 (온비드 공매 + 국토부 실거래가)` → `Run workflow`.
   종료 후 `data/properties.json` 이 커밋되고 사이트에 반영됩니다(1~2분 후, 안 보이면 강력 새로고침).
5. **자동 갱신** — 워크플로는 `cron: '0 21 * * *'`(매일 06:00 KST)로 자동 실행됩니다.
   60일 무활동으로 스케줄이 꺼지면 Actions 탭의 `Enable workflow` 로 다시 켜세요.

> ⚠️ 저장소를 **public** 으로 유지하세요. GitHub Pages 무료 플랜은 public 저장소에서만 동작합니다.

### 로컬에서 직접 실행

```bash
cd auction-radar
python3 scripts/fetch_public_data.py --self-test   # 네트워크 없이 파서·키 인코딩·매칭 로직 점검(내장 픽스처)
python3 scripts/fetch_public_data.py --check       # 인증키 설정 여부 확인

ONBID_API_KEY='발급받은키' MOLIT_API_KEY='발급받은키' python3 scripts/fetch_public_data.py --dry-run   # 수집·집계만
ONBID_API_KEY='발급받은키' MOLIT_API_KEY='발급받은키' python3 scripts/fetch_public_data.py             # data/properties.json 갱신

# 유용한 옵션: --months 3(실거래 개월) --max-items 60 --max-per-region 8 --onbid-pages 14
python3 -m http.server 8000                        # 로컬 미리보기 → http://localhost:8000/
```

동작 원칙:
- `ONBID_API_KEY` 가 없으면 **기존 `data/properties.json` 을 그대로 두고** 안내만 출력합니다.
- `MOLIT_API_KEY` 가 없으면 온비드 단독 모드(`molit_linked:false`, 시세·거래량 null)로 진행합니다.
- API 오류·파싱 실패·결과 0건이면 역시 파일을 건드리지 않고 종료합니다(오류 시 exit code 1).
- 전체 실행은 온비드 14페이지 + 국토부 수십 회 호출로 **약 3~4분** 걸립니다(GitHub Actions 기준).

### 실데이터의 한계와 가정 (숨기지 않고 표시)

- **공매 ≠ 경매**: 온비드는 한국자산관리공사 공매 물건입니다. 법원 경매 사건은 대법원 법원경매정보(<https://www.courtauction.go.kr>)에서 직접 확인해야 합니다.
- **시세 매칭률**: 국토부 API가 아파트 실거래만 제공하므로 시세·거래량은 **아파트 중 단지명이 실거래와 매칭된 건에만** 있습니다(이번 60건 중 10건). 나머지는 `시세 미확인(감정가 기준)`이며 카드·모달·메모에 그대로 표시합니다. 오피스텔·빌라·상가·토지는 실거래 매칭 대상이 아닙니다.
- **좌표 없음**: 온비드 목록 API는 좌표를 주지 않아 `lat`/`lng` 가 `null` 입니다. 실데이터 모드에서는 `반경 N km` 필터에 물건이 표시되지 않으니 `해당 도 전체`(자동 위치 기본값) 또는 `전국` 을 사용하세요.
- **권리관계 미반영**: 온비드 목록 API에는 선순위 임차인·유치권 정보가 없어, 점수 20점 중 권리 안전도는 항상 10점(`check`)입니다. 공고문·현황조사서·등기부등본 확인이 필요합니다.
- **보수적 가정**: 예상 낙찰가율 0.92, 수리비·명도비·인수금 0원 — `meta.assumptions` 에 기록. 낙찰 이력 API(온비드 입찰정보) 연동 전까지는 고정 가정값입니다.
- **유찰 다회차 물건**: 유찰이 10회 이상 누적된 물건은 감정가 대비 최저가율이 1~3%까지 낮게 나옵니다(실제 공매 데이터). 지분물건(`alcYn=Y`)은 제외했습니다.
- **투자 권유 아님**: 모든 점수·수익은 입력한 가정에 기반한 참고치입니다.

---

## 변경 이력

- 2026-12-23 (2차): 온비드 공매 + 국토부 아파트 실거래가 **실연동** — 실데이터 60건(`is_sample:false`, 기준 2026-12-23T18:18:16+09:00)으로 교체.
  인증키 인코딩 키(`%` 포함) 대응, `marketBasis`(trades/appraisal) 도입, 시세 미확인 표기, 배너 「실시간 공공데이터 연동 · 온비드 공매 + 국토부 아파트 실거래가」로 변경.
- 2026-12-23 (1차): Pickle 미니앱(`mini-apps/auction-radar`)을 실제 웹사이트로 재구성해 GitHub Pages에 배포.
  자동 위치 판정·URL/localStorage 동기화·데이터 분리(`data/properties.json`)·실데이터 수집 스크립트(`scripts/fetch_public_data.py`) 추가.
  `prompt:` 링크를 일반 웹 링크(대법원 법원경매정보·온비드·공공데이터포털·GitHub)로 교체.
