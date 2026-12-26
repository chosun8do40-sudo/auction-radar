# 경매 매력점수 레이더 (auction-radar)

지역·반경·실투자금 조건으로 공매·경매 물건의 **매력점수(100점)** 와 **보수적 세후 순수익**을 계산해 보여주는 정적 웹사이트입니다.

- 라이브 사이트: <https://chosun8do40-sudo.github.io/auction-radar/>
- 저장소: <https://github.com/chosun8do40-sudo/auction-radar>
- 호스팅: GitHub Pages (`main` 브랜치 `/` 폴더, 빌드 없음 — 정적 HTML/CSS/JS)

> ✅ **현재 데이터: 실데이터 (`meta.is_sample: false`)**
> 2026-12-24 기준 — 온비드 공매 물건 **500건**(아파트 161 · 오피스텔 183 · 빌라 156, 15개 시·도)을
> 국토부 매매 실거래가(아파트·오피스텔·연립다세대)와 유형별로 매칭해 생성했습니다.
> 유찰 6회 이상·최저가/감정가 30% 미만(과유찰)은 **선정 전에 먼저 제외**했고, 남은 알짜 주거용 중 최대 500건을 골랐습니다.
> **88건(아파트 61 · 오피스텔 21 · 빌라 6)** 은 실거래 기반 시세·월 거래량이 매칭됐고,
> 나머지는 **`시세 미확인(감정가 기준)`** 으로 솔직하게 표시합니다.
> **물건상세(사진·면적·감정평가·임대차·권리) 500건 전부** 병합(사진 2,074장, 사진 샘플 6/6 HTTP 200).
> **주소→좌표 지오코딩 완료(500/500건)** — OpenStreetMap Nominatim(무료·키 불필요)으로 지번 주소를 변환해
> `반경 10/20/30/50km` 필터가 동작합니다. 해석 기준 분포는 `coordBasis` 에 기록: **읍면동 495 · 시군구 4 · 주소 1**
> (OSM 한국 지번 데이터가 건물 단위가 아닌 읍면동 중심으로 잡혀서이며, 상세 모달에 그대로 표시합니다).
> **v2 정밀 배점 + 투자 스타일 프리셋 3종**(밸런스형/안정형/소액 단타형), **오늘 신규만 토글**(`mdfcnDt` 기준, 오늘 신규·갱신 카드에 `신규·갱신` 배지),
> **지도 뷰**(점수 핀·반경 원), **비교함**(최대 3건·나란히 비교), **캘린더 저장(.ics)** 이 적용되어 있습니다.
> 상단 배너 없음(실서비스 UI — 내부·개발자용 안내 문구는 화면에 노출하지 않습니다).

---

## 주요 기능

| 기능 | 설명 |
| --- | --- |
| 자동 위치 판정 | 페이지를 열면 `navigator.geolocation.getCurrentPosition` 으로 현재 위치를 조회해 가장 가까운 시·도(17개 광역지자체)를 `지역` 기본값으로, `반경`을 **해당 도 전체**로 자동 설정 |
| 위치 실패 폴백 | 권한 거부·실패·타임아웃 시 경기도 · 해당 도 전체로 폴백하고 상단 안내 + `내 위치로 다시 잡기` 버튼 표시 |
| 링크 공유 | 필터 상태(지역·반경·실투자금·LTV·양도세·유형·기일·유찰·거래량·위험권리 제외·정렬)를 URL 쿼리와 `localStorage`에 동기화 |
| 데이터 분리 | 물건 데이터는 `data/properties.json` 에서 `fetch()` 로 로드, 실패 시 HTML 내장 예시(24건)로 폴백 |
| 중복 회차 통합 | 같은 물건관리번호(`caseNo`)의 1~N차 예정 입찰 회차는 **대표 1건(가장 빠른 입찰 회차, 동률이면 최저가 회차, 그다음 `id` 오름차순)** 만 목록에 노출합니다. 나머지 회차는 그 물건의 `schedules` 배열(입찰일 오름차순, 같은 날이면 최저가·`id` 순)에 담고(대표는 항상 `schedules[0]`), 카드에는 `예정 N회차 · 빠른 회차 기준` 배지, 상세 모달에는 `예정 공매 차수` 표(입찰일·D-day·최저입찰가, 가장 빠른 회차 행 강조·`현재 표시`, 최저가 행에는 `최저가` 배지)를 보여 줍니다 |
| 정직한 시세 표기 | 시세가 실거래로 매칭되면 `시세`, 아니면 `시세 미확인(감정가 기준)` · 월 거래량 `미확인` 으로 표시. 점수·수익 계산의 기준값이 감정가로 대체됐음을 카드·모달·메모에 명시 |
| 주소→좌표 지오코딩 | 온비드가 주지 않는 좌표를 `scripts/fetch_public_data.py` 가 **OpenStreetMap Nominatim**(무료·키 불필요)으로 부여. `coordBasis`(address/dong/sigungu/province)를 함께 저장하고 상세 모달에 `좌표 기준: 주소 기준 / 읍면동 중심 / 시군구 중심 / 시·도 대표 좌표` 로 표시 |
| 반경 km 필터 | `10/20/30/50km` — 내 위치가 있으면 내 위치 기준, 없으면(URL·지역 선택) 선택한 시·도의 기준점(경기도=수원 등) 기준 + 같은 시·도 물건만. 카드에 `경기도 기준점(수원)에서 21km` 처럼 거리 표시, `기준점 거리순` 정렬 지원 |
| v2 정밀 배점 | 5개 항목(거래량·환금성 / 가격·안전마진 / 데이터·권리 신뢰도 / 수익성·투자금 적합도 / 유찰·기일 리스크)을 0~100으로 계산해 스타일 가중치(합 100)로 환산. 미매칭·감정가 기준·초저가·과유찰은 보수 보정 |
| 투자 스타일 프리셋 3종 | **밸런스형**(기본) / **안정형**(실거래·아파트 우선) / **소액 단타형**(저가·수익률 우선) — 필터 패널 칩으로 전환, `localStorage` 와 URL `?style=` 에 동기화 |
| 과유찰 주의 | 유찰 6회 이상 또는 최저가/감정가 30% 미만이면 카드 상단에 `과유찰 주의` 배지, 상세 모달 메모 상단에 경고 문구. 유찰 점수는 역U자 곡선(1~3회 최적 65점, 10회+ 8점). 현재 500건 데이터는 선정 단계에서 과유찰을 먼저 제외해 해당 물건이 없으며, 예전 데이터·수동 편집 시 토글로 숨기거나 보여줄 수 있습니다 |
| 오늘 신규만 | 상단 `오늘 신규만 (N)` 버튼 — 온비드 공고 수정일시(`mdfcnDt`)가 오늘(KST)인 물건만 골라 보고, 해당 카드에 `신규·갱신` 배지를 표시합니다. `N` 은 현재 지역·유형 등 필터 범위에서 오늘 신규·갱신인 건수(실시간). 켜져 있을 때는 실투자금 한도를 넘는 물건도 `예산 초과` 배지와 함께 보여줍니다(관심 물건만 보기와 같은 소프트 필터). 최초 등록과 수정·회차 갱신을 함께 포함하므로 배지 문구는 `신규·갱신` |
| 임차인 대항력 자동 분석 | `rightsList`에서 말소기준권리 후보(근저당·저당·압류·가압류·담보가등기·경매개시결정 등의 가장 빠른 일자)를 찾고, `leases`의 임차인별 전입일·확정일·보증금을 주택임대차보호법 기준(전입일 < 말소기준권리일 → 대항력 있음)으로 판정해 `대항력 있음 (인수 주의)` / `대항력 없음 (소멸 예상)` / `판단 보류` 배지를 표시합니다. 같은 임차인(성명·전입일 동일)의 전입세대주·임차인·임차권 행은 한 명으로 묶고, 말소기준권리보다 앞선 전세권은 소멸 여부를 단정하지 않고 참고 문구로 안내합니다 |
| 대항력 보증금 충당금 자동 반영 | 기본 ON. 대항력 있음으로 판정된 임차인 보증금 합계(`estimatedAssumeDeposit`, 만원)를 인수보증금으로 보수적으로 반영해 **필요 실투자금·세전 양도차익·세후 순수익·ROI**를 계산합니다(카드 `대항력 인수 N만원` 배지, 상세 모달 시뮬레이션 카드, 산출 근거 팝업에 표시). 사이드바·상세 모달·산출 근거 팝업의 `대항력 보증금 충당금 자동 반영` 스위치로 끄면 `0만원 (자동 반영 꺼짐)`으로 계산합니다. 상태는 `localStorage`의 `daehang_assume`에만 저장하고 기존 URL 파라미터는 그대로입니다. 금액은 숫자(만원)와 `"2억 5,000만원"` 같은 한글 문자열을 모두 만원으로 파싱합니다 |
| 상세 모달 | v2 항목별 배점 막대(`기여/배점` 동적 표시), 자금·순수익 시뮬레이션, 권리·단지 메모(과유찰 경고·좌표 기준), 임장 체크리스트(물건별 저장), 관심 물건 저장, 원문 공고 링크(온비드 상세), **비교함 담기**, **캘린더에 저장 (.ics)** |
| 지도 뷰 | 결과 목록 위 `목록`/`지도` 토글. Leaflet(CDN, 실패 시 jsDelivr 폴백) + OpenStreetMap 타일. 점수 핀(등급별 색: S/A 초록 · B 파랑 · C 앰버 · 과유찰 빨강)에 점수 숫자 표시, 마커 클릭 시 썸네일·제목·등급·최저가·대항력 배지 팝업과 `상세 보기` 버튼. 반경 10/20/30/50km 활성 시 기준점 중심의 **반경 원**을 그리고 범위에 맞춰 자동 확대. 필터·정렬·스타일·대항력 토글 변경 시 마커 즉시 동기화 |
| 비교함 | 카드와 상세 모달의 `비교 추가` 버튼으로 최대 3건 담기(`localStorage` `auction_compare`). 하단 플로팅 바(`비교함 N/3 · 비교하기 · 비우기`) → 점수(현재 스타일 기준)·지역/유형/준공·감정가/최저가·시세·기일/유찰·대항력/인수보증금·필요 실투자금·세후 순수익·ROI를 나란히 비교. 더 유리한 값 칸을 초록색으로 강조. 모바일에서는 비교표만 가로 스크롤 |
| 캘린더 저장 (.ics) | 상세 모달·비교 모달에서 RFC 5545 `.ics` 파일을 브라우저에서 바로 생성·다운로드. 매각기일(`bidDate`, 없으면 `updated_at + dday`에서 18:00 KST로 추정)에 `[공매 입찰] <접수번호> <제목>` 일정 + `-P1D`·`-PT2H` 알림 2개, 설명에 최저가·점수·대항력·인수보증금·원문 링크 포함 |
| 디자인 | 데스크톱 2컬럼 / 모바일 1컬럼, 라이트·다크 자동, Pretendard(CDN) + system-ui 폴백, 키보드 접근성(Esc 닫기·포커스 트랩·스킵 링크) |

### URL 쿼리 파라미터

예: `?region=부산광역시&radius=province&budget=5000&ltv=70&tax=short&type=all&due=all&fail=0&vol=0&safe=true&sort=score`

| 파라미터 | 값 |
| --- | --- |
| `region` | 경기도, 서울특별시, …, 제주특별자치도, 전국 |
| `radius` | `province`(해당 도 전체), `10`, `20`, `30`, `50`, `all`(전국) |
| `style` | `balanced`(밸런스형, 기본) / `safe`(안정형) / `aggressive`(소액 단타형) |
| `budget` | 실투자금 한도(만원, 500~99999; 99999 = 제한없음) |
| `ltv` | 50~90 (5 단위) |
| `tax` | `short` / `mid` / `long` |
| `type` | `all` / `아파트` / `오피스텔` / `빌라` / `기타` |
| `due` | `all` / `7` / `14` / `30` (일) |
| `fail` | `0` / `1` / `2` (최소 유찰 횟수) |
| `vol` | `0` / `1` / `2` / `3` (최소 월 거래량) |
| `safe` | `true` / `false` (위험 권리 물건 제외) |
| `sort` | `score` / `profit` / `dday` / `discount` / `cash` / `dist`(기준점 거리순) |

URL에 위 파라미터가 하나라도 있으면 자동 위치 조회를 건너뛰고 URL 값을 우선 적용합니다.

---

## 폴더 구조

```
auction-radar/
├── index.html                      # 사이트 본체 (단일 HTML, 빌드 불필요)
├── data/
│   ├── properties.json             # 물건 데이터 + meta (현재 실데이터 500건, is_sample:false, 좌표 포함)
│   ├── geocode_cache.json          # 지오코딩 질의문·좌표 캐시 (인증키 없음, Nominatim 결과)
│   └── trades_cache.json           # 국토부 실거래 월별 응답 캐시 (인증키 없음, 지난 달 재사용용)
├── scripts/
│   └── fetch_public_data.py        # 온비드 공매 + 국토부 실거래가 → properties.json 수집 + 지오코딩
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
    "counts": { "onbid_raw_total": 13789, "onbid_raw": 500, "skipped_overfail": 546, "eligible_residential": 1333,
                "matched_trades": 88, "emitted": 500, "regions": 15, "new_today": 4,
                "detail_cached": 477, "detail_fetched": 23, "molit_cache_hits": 178 },
    "geocoded_count": 500,                                // 좌표가 채워진 물건 수
    "geocoded_breakdown": { "address": 1, "dong": 495, "sigungu": 4, "province": 0 },
    "geocode_source": "nominatim",
    "geocode_attribution": "Geocoding © OpenStreetMap contributors, ODbL 1.0"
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
      "mdfcnDt": "20261224090001",        // 온비드 공고 수정일시(YYYYMMDDHHMMSS) — '오늘 신규·갱신' 판단 기준
      "updatedDate": "2026-12-24T09:00:01+09:00",  // 위 값의 KST ISO 표기
      "isNewToday": true,                 // 생성 시점(오늘 KST) 기준 mdfcnDt[:8] == 오늘
      "lat": 36.3537, "lng": 127.3450,   // 지번 주소 지오코딩 좌표
      "coordBasis": "dong",               // address(주소) / dong(읍면동 중심) / sigungu(시군구 중심) / province(시·도)
      "appraisal": 6100,                  // 감정가 (만원)
      "minBid": 610,                      // 최저입찰가 (만원)
      "market": 8434,                     // 시세 (만원) · null = 시세 미확인
      "marketBasis": "trades",            // trades = 국토부 실거래 매칭 / appraisal = 감정가 기준 대체 표시
      "estBidRatio": 0.92,                // 예상 낙찰가율(가정)
      "fails": 3,                         // 유찰 횟수 (usbdNft)
      "vol": 1.0,                         // 월 평균 실거래 건수 · null = 미확인
      "dday": 33,                         // 입찰 마감까지 남은 일수 (null = 일정 미정)
      "bidDate": "2027-01-28T16:00:00+09:00",  // 대표 회차(가장 빠른 입찰 회차)의 입찰 마감 (KST, ISO)
      "schedules": [                       // 같은 caseNo의 예정 공매 차수(입찰일 오름차순, 가장 빠른 회차가 대표·현재 표시 = schedules[0])
        { "id": "onbid-2026-1200-069779-6322025", "bidDate": "2027-01-14T16:00:00+09:00", "dday": 19, "minBid": 11400, "round": 1 },  // 이 id가 대표(id·bidDate·minBid = schedules[0], 현재 표시)
        { "id": "onbid-2026-1200-069779-6322040", "bidDate": "2027-01-28T16:00:00+09:00", "dday": 33, "minBid": 7200, "round": 6 }   // 최저가 행(최저가 배지)
      ],
      "rights": "check",                  // 온비드 목록 API엔 권리정보가 없어 항상 '확인 필요'
      "assumed": 0, "repair": 0, "eviction": 0,
      "note": "온비드 공매 · 감정가 대비 최저가 10% · 유찰 3회 · 시세는 국토부 아파트 실거래…",
      "year": 2012,                       // 실거래 매칭 시 단지 준공연도
      "units": null,
      "sourceUrl": "https://www.onbid.co.kr/op/cltrpbancinf/cltrdtl/CltrDtlController/mvmnCltrDtl.do?onbidCltrno=…",
      "thumb": "https://www.onbid.co.kr/…downloadImageKind=THNL_NM",   // 목록 썸네일(178×134)
      "photos": ["https://www.onbid.co.kr/…dnldFile.do?atchFileLstNo=…&atchSn=2&hashCrpsNo=…"],  // 원본 해상도 사진 URL(최대 12장)
      "areas": [{ "label": "건물", "size": "49.83㎡", "detail": "지분(총면적 50㎡ 1분의1 지분)" }],  // 면적 상세
      "appraisals": [{ "org": "성진감정평가사사무소", "date": "2026-04-30", "amount": 29500, "url": "https://…감정평가서 PDF" }],  // 최대 2건, 금액 만원
      "leaseCount": 2,
      "leases": [{ "kind": "임차인", "name": "박**", "deposit": 25000, "monthly": null, "converted": null, "confirmed": "2024-05-10", "movedIn": "2024-06-12" }],
      "rightsList": [{ "kind": "근저당권", "holder": "주**************", "date": "2025-01-07", "amount": 4872 }],  // 등기사항증명서 주요정보
      "occupancy": [{ "label": "구분", "value": "…" }],  // 점유관계(있을 때만)
      "useNote": "중2층 구조의 오피스텔로 이용중임",
      "specialNote": "- 본건은 권리신고 및 배분요구한 임차인이…"   // 유의사항
    }
  ]
}
```

---

## 실데이터 연동

**확정 방향: 무료 공식 API 조합(온비드 공매 + 국토부 실거래가 3종) — 유료 민간 경매 API 제외.**

**법원 경매는 무료 공식 오픈 API가 없습니다.** 그래서 이 사이트는
① 한국자산관리공사 온비드 공매 물건 + ② 국토교통부 매매 실거래가(아파트·오피스텔·연립다세대) 로 실데이터를 구성합니다.

| 자료 | 제공처 | API | 환경변수 |
| --- | --- | --- | --- |
| 공매 물건 | 한국자산관리공사(온비드) | [온비드 부동산 물건목록 조회서비스](https://www.data.go.kr/data/15157207/openapi.do) — `B010003/OnbidRlstListSrvc2/getRlstCltrList2` | `ONBID_API_KEY` |
| 물건 상세(사진·면적·감정평가·임대차·권리) | 한국자산관리공사(온비드) | [온비드 부동산 물건상세 조회서비스](https://www.data.go.kr/data/15157247/openapi.do) — `B010003/OnbidRlstDtlSrvc2/getRlstDtlInf2` | `ONBID_API_KEY` (같은 키) |
| 아파트 시세·거래량 | 국토교통부 | 아파트 매매 실거래가 자료 — `1613000/RTMSDataSvcAptTrade/getRTMSDataSvcAptTrade` (계정에 없으면 상세 자료 `RTMSDataSvcAptTradeDev` 로 자동 폴백) — `<aptNm>` | `MOLIT_API_KEY` |
| 오피스텔 시세·거래량 | 국토교통부 | 오피스텔 매매 실거래가 자료 — `1613000/RTMSDataSvcOffiTrade/getRTMSDataSvcOffiTrade` — `<offiNm>` | `MOLIT_API_KEY` |
| 연립다세대(빌라) 시세·거래량 | 국토교통부 | 연립다세대 매매 실거래가 자료 — `1613000/RTMSDataSvcRHTrade2/getRTMSDataSvcRHTrade2` (구 `RTMSDataSvcRHTrade` 로 폴백) — `<mhouseNm>` | `MOLIT_API_KEY` |

> 인증키는 Encoding/Decoding 어느 형식이어도 됩니다. `%` 가 포함된(이미 URL 인코딩된) 키는 그대로 `serviceKey=` 뒤에 붙이고,
> 아니면 `urllib.parse.quote(key, safe="")` 로 인코딩합니다. 키 값은 로그·파일·커밋 어디에도 출력되지 않습니다.

### `scripts/fetch_public_data.py` 가 하는 일

1. **온비드**에서 부동산 **매각(공매)** · 입찰 예정/진행(`pbctStatCd` 0001/0002) · 수의계약 불가(`pvctTrgtYn=N`) 물건을 페이지당 1,000건씩 수집 (기본 20페이지 = 20,000건 — 회차 중복 제거 후에도 고유 물건 500건을 넉넉히 확보).
2. 지분물건(`alcYn=Y`)·비주거(상가·근린·토지 등)·감정가/최저가 결측·기간(오늘~60일) 밖·과유찰(유찰 6회 이상 또는 최저가/감정가 30% 미만) 물건을 제외하고 **주거용(아파트·오피스텔·빌라)** 후보를 고릅니다. 그다음 같은 `caseNo`(물건관리번호, 비면 정규화 제목)의 회차들을 **하나로 묶어 `bidDate`가 가장 빠른 회차(동률이면 `minBid`가 가장 낮은 회차, 그다음 `id` 오름차순) 1건만 대표**로 남기고, 모든 회차를 `schedules`로 붙입니다(대표가 `schedules[0]`).
3. 유형 쿼터(아파트 24 / 오피스텔 18 / 빌라 18) 안에서 감정가 대비 최저가율이 낮은 순으로, 시·도를 번갈아(라운드로빈) 뽑아 **전국 16개 시·도 60건**으로 분산 (시·도별 상한 8).
4. 후보 물건의 유형별 PNU 앞 5자리(시군구 코드)로 **국토부 실거래**(최근 3개월)를 조회하고(아파트=`aptNm` · 오피스텔=`offiNm` · 빌라=`mhouseNm`, 유형별 인덱스로 섞이지 않게 매칭), 물건명 안의 **단지명**과 실거래 단지명을 매칭.
5. 매칭되면 **중위 ㎡당 거래금액 × 건물면적**을 `market`(시세), 최근 3개월 건수/3을 `vol`(월 거래량)로 넣고 `marketBasis:"trades"`. 또한 매각기일·입찰마감 시각을 `bidDate`(ISO, KST)로 저장합니다.
   매칭이 안 되면 `market:null`, `vol:null`, `marketBasis:"appraisal"` 로 두고 화면에서 **감정가 기준**으로 대체 표시. 한 유형의 API가 미활용(403)이면 그 유형만 건너뛰고 나머지는 계속 수집합니다.
   HTTP 요청은 https 우선·TLS 핸드셰이크 실패 시 http 폴백, 네트워크 오류는 3회 지수 백오프 재시도(타임아웃 30초)입니다.
6. 60건이 정해지면 각 물건을 **온비드 부동산 물건상세**(`getRlstDtlInf2`, 같은 `ONBID_API_KEY`)로 조회해 **원본 사진(최대 12장) · 면적 상세 · 감정평가(기관·일자·금액·감정평가서 링크) · 임대차 현황 · 등기부 주요 권리 · 점유관계 · 이용 현황/유의사항**을 병합한다(간격 0.15s).
   `potoUrlList` 의 URL 은 썸네일 지정(`downloadImageKind=THNL_NM`)을 떼어 원본 해상도 URL 로 받고, 실패한 물건은 기존 `thumb` 만 유지하고 계속한다. 원본 사진 URL 은 일부를 HEAD 로 HTTP 200 샘플 검증한다.
7. 감정가 대비 최저가율을 함께 적은 `note`, 온비드 원문 상세 `sourceUrl` 을 붙여 `data/properties.json` 을 원자적으로 갱신 (`meta.is_sample:false`).
8. **지오코딩** — 각 물건의 지번 주소를 좌표로 변환해 `lat`/`lng`/`coordBasis` 를 채우고 `meta.geocoded_count`·`meta.geocoded_breakdown` 을 기록.

### 지오코딩 (주소 → 좌표, 무료 · 키 불필요)

온비드 목록 API는 좌표를 주지 않습니다. `fetch_public_data.py` 는 수집 직후 각 물건을 자동 지오코딩합니다.

- **기본 제공자: OpenStreetMap Nominatim** (`https://nominatim.openstreetmap.org/search`) — 키 없이 무료.
  `User-Agent: auction-radar-geocoder/1.0 (+저장소 URL)` 지정, **1.1초 간격**(1 req/sec 이하), 한국(`countrycodes=kr`)·한국어 결과 요청.
- **선택 제공자**: 환경변수 `KAKAO_REST_API_KEY` 또는 `VWORLD_API_KEY`(오타 별칭 `VWROLD_API_KEY` 도 허용)가 있으면 우선 사용하고, 없으면 Nominatim 으로 동작합니다.
  키 값은 로그·파일·커밋 어디에도 출력하지 않습니다(요청 URL 조차 로그에 남기지 않음).
- **캐시**: `data/geocode_cache.json` 에 질의문→결과(또는 miss)를 저장해 재실행 시 같은 질의를 다시 호출하지 않습니다(캐시 파일에는 키 없음).
  GitHub Actions 에서는 이 파일도 함께 커밋해야 다음 실행이 빨라집니다(`docs/github-actions-example.yml` 참고).
- **단계적 폴백(누락 0건 목표)**:
  1. `{시도} {시군구} {읍면동} {번지}` 지번 주소 (물건명에서 번지 추출) → 결과가 건물·주소 단위면 `coordBasis: "address"`
  2. `{시도} {시군구} {읍면동}` (리면 상위 `{읍·면}` 도 한 번 더 시도) → `coordBasis: "dong"`(읍면동 중심)
  3. `{시도} {시군구}` → `coordBasis: "sigungu"`
  4. 최후: 시·도 대표 좌표(도청 소재지) → `coordBasis: "province"`
- **정직한 정밀도**: Nominatim 의 한국 지번 데이터는 대부분 건물이 아닌 **읍면동 중심**으로 해석됩니다.
  그래서 질의 단계보다 정교한 결과(동 이름 질의에 행정복지센터 POI가 잡히는 경우 등)는 그 단계로 상한을 두고,
  요청한 읍면동 이름이 결과에 없으면(동명이인 방지) 채택하지 않습니다.
  현재 500건 결과: **읍면동 495 · 시군구 4 · 주소 1 · 시·도 0**.
  Kakao/VWorld 키를 추가하면 같은 코드가 더 정밀한 `address` 좌표를 우선 채울 수 있습니다.

```bash
# 기존 data/properties.json 의 좌표만 보강(온비드·국토부 재수집 없음 · 캐시 사용)
python3 scripts/fetch_public_data.py --geocode-only
# 캐시를 무시하고 다시 지오코딩
python3 scripts/fetch_public_data.py --geocode-only --refresh-geocode
```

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

# 유용한 옵션: --months 3(실거래 개월) --max-items 500 --max-per-region 0(0=시·도 상한 없음) --onbid-pages 14
#            --geocode-only(좌표만 보강) --no-geocode(지오코딩 건너뜀) --refresh-geocode(캐시 무시)
#            --detail-only(상세만 다시) --skip-detail(상세 건너뜀) --detail-delay 0.15 --photo-check-sample 6
#            --trades-cache data/trades_cache.json --refresh-trades(실거래 캐시 무시)
#            --reuse-trades-cache(중단 후 이어서 실행용) --checkpoint(상세·지오코딩 50건마다 중간 저장)
python3 scripts/fetch_public_data.py --geocode-only   # 기존 properties.json 좌표만 채우기(약 1~2분, 캐시 있으면 즉시)
ONBID_API_KEY='발급받은키' python3 scripts/fetch_public_data.py --detail-only   # 사진·면적·감정평가·권리/임대차만 다시 받아 병합
python3 -m http.server 8000                        # 로컬 미리보기 → http://localhost:8000/
```

동작 원칙:
- `ONBID_API_KEY` 가 없으면 **기존 `data/properties.json` 을 그대로 두고** 안내만 출력합니다.
- `MOLIT_API_KEY` 가 없으면 온비드 단독 모드(`molit_linked:false`, 시세·거래량 null)로 진행합니다.
- API 오류·파싱 실패·결과 0건이면 역시 파일을 건드리지 않고 종료합니다(오류 시 exit code 1).
- 500건 선정: 온비드 목록 20페이지(약 2만건)를 훑어 지분·상가/토지·마감·기간 밖·가격 결측을 빼고, **과유찰(유찰 6회 이상 또는 최저가/감정가 30% 미만)을 선정 전에 먼저 제외**한 뒤 **같은 `caseNo`의 예정 회차들을 대표 1건(가장 빠른 입찰 회차)으로 묶고** 아파트·오피스텔·빌라 최대 500건을 유형 쿼터(아파트 우선 최대 40%)와 시·도 라운드로빈으로 고릅니다(오늘 갱신된 물건은 같은 구역 안에서 먼저). 중복 회차 제거 결과는 실행 로그와 `meta.counts`(`eligible_rows_pre_dedup`·`skipped_duplicate_rounds`·`unique_properties`·`multi_round_items`·`unique_case_no`·`unique_titles`·`duplicate_titles`)에 남기고, `id`·`caseNo` 중복이 남거나 500건을 채우지 못하거나 대표 회차가 `schedules[0]`과 어긋나면 오류로 멈춥니다.
- **증분 캐시**: 기존 `data/properties.json` 과 같은 id(`cltrMngNo`+`pbctCdtnNo`) 또는 같은 `caseNo`에 상세(사진·면적·감정평가·임대차·권리)가 이미 채워져 있으면 상세 API를 다시 부르지 않고 재사용합니다. 실거래는 지난 달을 `data/trades_cache.json` 에서 재사용하고 이번 달만 새로 조회하며, 한 시군구·월이 실패(429·타임아웃 등)하면 그 항목만 건너뛰거나 기존 캐시 값을 유지합니다.
- 전체 실행 시간(로컬 실측 2026-12-26, 20페이지 기준): 목록 20페이지 수집 약 3분 + 상세 신규 164건·지오코딩 신규 47건 포함 전체 275초. 캐시가 채워진 재실행은 약 2분입니다. GitHub Actions 워크플로에는 `timeout-minutes: 35` 를 둡니다.

### 실데이터의 한계와 가정 (숨기지 않고 표시)

- **공매 ≠ 경매**: 온비드는 한국자산관리공사 공매 물건입니다. 법원 경매 사건은 대법원 법원경매정보(<https://www.courtauction.go.kr>)에서 직접 확인해야 합니다.
- **시세 매칭률**: 국토부 실거래 3종(아파트·오피스텔·연립다세대)을 유형별 단지명으로 매칭합니다. 이번 60건 중 **16건(아파트 10/24 · 오피스텔 5/18 · 빌라 1/18)** 이 매칭됐고, 나머지는 `시세 미확인(감정가 기준)`이며 카드·모달·메모에 그대로 표시합니다. 상가는 실거래 매칭 대상이 아닙니다.
- **좌표 정밀도(읍면동 중심)**: 온비드 목록 API는 좌표를 주지 않아 지번 주소를 Nominatim 으로 지오코딩합니다. OSM 한국 지번 데이터 특성상 대부분 **읍면동 중심** 좌표(현재 59/60건, 1건은 시군구 중심)이며, 같은 동의 여러 물건은 좌표가 같을 수 있습니다. 실제 건물 위치와는 수백 m~1km 이상 차이날 수 있어 임장·방문 시 지번 주소로 다시 확인하세요. `coordBasis` 와 상세 모달의 `좌표 기준` 이 이 한계를 그대로 표시합니다.
- **반경 필터 기준점**: 내 위치가 확인되면 내 위치 기준 반경 검색(인접 시·도 포함 가능), URL·지역 선택처럼 내 위치가 없으면 선택한 시·도의 기준점(경기도=수원, 서울=서울 등) 기준이며 같은 시·도 물건만 표시합니다.
- **점수는 v2 정밀 배점**: 5개 항목을 0~100으로 계산한 뒤 스타일 가중치(합 100)로 환산합니다. 시세 미확인(`marketBasis:appraisal`)·초저가(최저가/감정가<15%)는 안전마진에 각각 0.75·0.7배 보수 보정, 유찰은 역U자 곡선(1~3회 65점 → 10회+ 8점)으로 과유찰에 페널티를 줍니다. `권리` 가 전원 `check` 이고 실거래 매칭이 아파트 10건뿐이라 점수는 `데이터·권리 신뢰도` 항목에서 큰 차이가 나며, `과유찰 주의`(유찰 6회+ 또는 최저가/감정가<15%) 물건은 카드·모달에 경고를 표시합니다.
- **권리관계 미반영**: 온비드 목록 API에는 선순위 임차인·유치권 정보가 없어, 점수 20점 중 권리 안전도는 항상 10점(`check`)입니다. 공고문·현황조사서·등기부등본 확인이 필요합니다.
- **보수적 가정**: 예상 낙찰가율 0.92, 수리비·명도비·인수금 0원 — `meta.assumptions` 에 기록. 낙찰 이력 API(온비드 입찰정보) 연동 전까지는 고정 가정값입니다.
- **유찰 다회차 물건**: 유찰이 10회 이상 누적된 물건은 감정가 대비 최저가율이 1~3%까지 낮게 나옵니다(실제 공매 데이터). 지분물건(`alcYn=Y`)은 제외했습니다.
- **투자 권유 아님**: 모든 점수·수익은 입력한 가정에 기반한 참고치입니다.

---

## 변경 이력

- 2026-12-26: **중복 회차 제거 · 가장 빠른 입찰 회차 집계** — 같은 `caseNo`(물건관리번호)의 1~N차 예정 입찰 회차가 각각 별도 카드로 500건 중 258건을 중복 차지하던 문제를 고쳤습니다.
  `scripts/fetch_public_data.py` 가 후보 필터 뒤·500건 선정 전에 `caseNo` 단위로 묶어 **`bidDate`가 가장 빠른 회차(동률이면 `minBid`가 가장 낮은 회차, 그다음 `id` 오름차순) 대표 1건**만 남기고, 회차 전체를 `schedules`(`id`·`bidDate`·`dday`·`minBid`·`round`, 입찰일 오름차순·같은 날이면 최저가·`id` 순)로 붙입니다. 대표의 `id`·`bidDate`·`minBid`·`dday` 는 항상 `schedules[0]` 과 일치하며, 검증 단계에서 전수 확인합니다. `isNewToday`는 그룹 내 회차 중 하나라도 오늘 갱신이면 `true`, `mdfcnDt`/`updatedDate`는 그룹 최신값입니다. 상세 캐시는 같은 `caseNo`의 기존 상세도 재사용하고, 목록은 20페이지(약 2만건)까지 훑어 고유 후보 약 941건에서 500건을 채웁니다. `index.html` 카드에 `예정 N회차 · 빠른 회차 기준` 배지, 상세 모달에 `예정 공매 차수` 표(가장 빠른 회차 행 강조·`현재 표시`, 최저가 행에는 `최저가` 배지)를 추가했습니다. (처음에는 최저가 회차를 대표로 잡았으나 같은 날 사용자 요청으로 가장 빠른 입찰 회차 기준으로 바꿨습니다)
- 2026-12-24: **상세 사진 갤러리 + 면적·감정평가·권리/임대차 섹션** — 온비드 물건상세(`getRlstDtlInf2`) 연동.
  `data/properties.json` 에 `photos`(원본 해상도, 최대 12장) · `areas` · `appraisals` · `leases`/`leaseCount` · `rightsList` · `occupancy` · `useNote`/`specialNote` 추가.
  상세 모달 상단을 좌우 화살표·`1 / N` 카운터·썸네일 스트립·스와이프를 지원하는 사진 갤러리로 바꾸고, 면적 상세·감정평가 정보(감정평가서 보기)·권리·임대차·점유·이용 현황/유의사항 섹션을 데이터가 있을 때만 표시.
- 2026-12-23 (3차): **주소→좌표 지오코딩 추가**(OpenStreetMap Nominatim 무료·키 불필요, `data/geocode_cache.json` 캐시, 단계적 폴백 `address→dong→sigungu→province`).
  실데이터 60건 전수 좌표 부여(읍면동 59 · 시군구 1) → `반경 10/20/30/50km` 필터 동작, 카드 거리 표시·상세 모달 좌표 기준 표시, `기준점 거리순` 정렬 추가.
  **v2 정밀 배점**(거래량·환금성 / 가격·안전마진 / 데이터·권리 신뢰도 / 수익성·투자금 적합도 / 유찰·기일 리스크) + **투자 스타일 프리셋 3종**(`?style=balanced|safe|aggressive`) + **과유찰 주의** 배지·경고 문구.
  2026-12-23 18:18 KST 온비드·국토부 데이터(물건·시세·거래량)는 그대로 두고 좌표 필드만 보강했습니다.
- 2026-12-23 (2차): 온비드 공매 + 국토부 아파트 실거래가 **실연동** — 실데이터 60건(`is_sample:false`, 기준 2026-12-23T18:18:16+09:00)으로 교체.
  인증키 인코딩 키(`%` 포함) 대응, `marketBasis`(trades/appraisal) 도입, 시세 미확인 표기, 배너 「실시간 공공데이터 연동 · 온비드 공매 + 국토부 아파트 실거래가」로 변경.
- 2026-12-23 (1차): Pickle 미니앱(`mini-apps/auction-radar`)을 실제 웹사이트로 재구성해 GitHub Pages에 배포.
  자동 위치 판정·URL/localStorage 동기화·데이터 분리(`data/properties.json`)·실데이터 수집 스크립트(`scripts/fetch_public_data.py`) 추가.
  `prompt:` 링크를 일반 웹 링크(대법원 법원경매정보·온비드·공공데이터포털·GitHub)로 교체.
