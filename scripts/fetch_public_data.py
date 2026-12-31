#!/usr/bin/env python3
"""경매 매력점수 레이더 — 공공데이터 실데이터 수집 스크립트 (무료 공식 API 조합)

데이터 출처 (확정 방향: 무료 공식 조합 — 유료 민간 경매 API 제외)
  1) 온비드(한국자산관리공사) 부동산 물건목록 조회서비스 — 공매 물건
     https://apis.data.go.kr/B010003/OnbidRlstListSrvc2/getRlstCltrList2   (환경변수 ONBID_API_KEY)
     + 부동산 물건상세 조회서비스(같은 ONBID_API_KEY) — 사진·면적·감정평가·임대차·권리 요약
     https://apis.data.go.kr/B010003/OnbidRlstDtlSrvc2/getRlstDtlInf2
  2) 국토교통부 아파트 매매 실거래가 상세 자료 — 단지 시세·거래량 추정
     https://apis.data.go.kr/1613000/RTMSDataSvcAptTradeDev/getRTMSDataSvcAptTradeDev   (환경변수 MOLIT_API_KEY)

동작
  - ONBID_API_KEY 가 있으면 실제 온비드 API를 호출해 매각·입찰 예정/진행 중인 부동산 공매 물건을 수집하고
    data/properties.json 을 meta.is_sample:false 로 원자적 갱신한다.
  - MOLIT_API_KEY 가 있으면 시군구별 아파트 실거래를 받아 단지명 매칭으로 시세(market)·거래량(vol)을 산출한다.
    없으면 시세·거래량은 null(미산출)로 두고 marketBasis:'appraisal' 로 표시해 프런트에서 감정가 기준으로 대체 표시한다.
  - ONBID_API_KEY 가 없으면 아무것도 바꾸지 않고 안내만 출력한다(기존 데이터 유지).
  - API 호출/파싱이 실패하면 기존 data/properties.json 을 건드리지 않고 0이 아닌 코드로 종료한다.
  - 인증키 값은 어떤 경우에도 출력하지 않는다.

인증키 인코딩 규칙
  - ONBID_API_KEY / MOLIT_API_KEY 가 이미 URL 인코딩된 키('%' 포함)면 그대로 serviceKey= 뒤에 붙이고,
    아니면 urllib.parse.quote(key, safe='') 로 인코딩한다.

사용법
  python3 scripts/fetch_public_data.py                 # 실제 수집 후 data/properties.json 갱신
  python3 scripts/fetch_public_data.py --dry-run       # 수집·집계만 하고 파일은 쓰지 않음
  python3 scripts/fetch_public_data.py --check         # 인증키 설정 여부만 확인
  python3 scripts/fetch_public_data.py --self-test     # 네트워크 없이 파서·정규화 로직 자체 점검
  python3 scripts/fetch_public_data.py --geocode-only  # 기존 data/properties.json 좌표만 보강(재수집 없음)

지오코딩(주소 → lat/lng)
  - 무료·키 불필요: OpenStreetMap Nominatim (1 req/sec 예의, User-Agent 지정, data/geocode_cache.json 캐시).
  - 환경변수 KAKAO_REST_API_KEY 또는 VWORLD_API_KEY(VWROLD_API_KEY) 가 있으면 우선 사용한다. 없어도 Nominatim 으로 동작.
  - 단계적 폴백: 지번/도로명 주소 → 읍면동(리면 읍면까지) → 시군구 → 시·도 대표 좌표.
    결과 정밀도에 따라 coordBasis = address / dong / sigungu / province 로 기록한다.
  - 인증키 값은 어떤 경우에도 출력·캐시·커밋에 남기지 않는다.

참고
  - 법원 경매는 무료 공식 오픈 API가 없다. 이 스크립트는 온비드 "공매" 물건을 다루며 법원 경매 사건이 아니다.
  - 온비드 목록 API는 좌표를 주지 않으므로 지번 주소를 지오코딩해 lat/lng 를 채운다.
    OSM 한국 지번 데이터는 대부분 읍면동 중심으로 해석되므로 coordBasis 를 함께 저장해 정직하게 표시한다.
  - 온비드 `thnlImgUrlAdr`(썸네일 이미지 URL)을 각 물건의 `thumb` 필드로 저장한다(유효한 http/https만, 상대경로는 온비드 도메인 부착).
  - 60건 선정 후 각 물건을 물건상세 API로 조회해 `photos`(원본 해상도 사진 URL, 최대 12장) · `areas` · `appraisals` ·
    `leases`/`leaseCount` · `rightsList` · `occupancy`(있을 때만) · `useNote`/`specialNote` 를 병합한다.
    사진 URL 은 응답의 `potoUrlList`(썸네일 지정 `downloadImageKind=THNL_NM`)에서 그 지정을 떼어 원본 해상도로 받는다.
    상세 조회가 실패한 물건은 기존 `thumb` 만 유지하고 전체 수집은 계속한다.
  - 예상 낙찰가율 0.92, 수리·명도비 0원, 권리상태 '확인 필요'는 보수적 기본 가정값이다(meta.assumptions 에 기록).

500건 · 증분 캐시 (2026-12-24 개편, 2026-12-26 중복 회차 제거 · 대표 = 가장 빠른 입찰 회차)
  - 목록을 최대 `ONBID_MAX_PAGES`(20)페이지까지 훑어(페이지당 1000건) 지분(alcYn=Y)·상가/토지 등 비주거·마감·기간 밖·
    가격 결측을 빼고, **과유찰(유찰 6회 이상 또는 최저가/감정가 30% 미만)을 선정 전에 먼저 제외**한다.
  - 필터를 통과한 후보는 **같은 `caseNo`(물건관리번호) 단위로 묶어 대표 1건만 남긴다**(caseNo가 비면 정규화 제목 키로 폴백).
    대표는 **`bidDate`(입찰일)가 가장 빠른 회차**(동률이면 `minBid`가 가장 낮은 회차, 그래도 같으면 `id` 오름차순)이고,
    그 객체에 예정된 모든 회차의 `schedules` 배열(`{id, bidDate, dday, minBid, round}` — bidDate 오름차순, 같은 날이면 minBid·id 순, round는 1부터)을 붙인다.
    따라서 `schedules[0]`이 항상 대표 회차(`id`·`bidDate`·`minBid` 일치)다.
    `isNewToday`는 그룹 내 회차 중 하나라도 오늘 신규·갱신이면 true, `mdfcnDt`/`updatedDate`는 그룹 최신값이다.
  - 남은 고유 주거용(아파트·오피스텔·빌라)에서 최대 `--max-items`(기본 500)건을 유형 쿼터(아파트 우선 최대 40%)와
    시·도 라운드로빈으로 고른다(`--max-per-region` 기본 0 = 시·도 상한 없음). 선정 뒤 `id`·`caseNo` 중복 0건과
    요청 건수 충족을 검증하고, 미달이면 오류로 멈춘다(목록 페이지를 늘려 재실행).
  - 각 물건에 `mdfcnDt`(온비드 수정일시 YYYYMMDDHHMMSS) · `updatedDate` · `isNewToday`(생성일 KST 기준 mdfcnDt[:8]==오늘)를
    저장하고 `meta.counts.new_today` 에 오늘 기준 건수를 남긴다.
  - **증분 캐시**: 기존 data/properties.json 과 같은 id(cltrMngNo+pbctCdtnNo) 또는 같은 caseNo에 상세가 이미 채워져 있으면
    getRlstDtlInf2 를 다시 부르지 않고 기존 상세 필드를 재사용한다(신규·상세실패 물건만 상세 API 조회).
  - **실거래 캐시**(data/trades_cache.json): 국토부 실거래 월별 응답을 캐시해 지난 달은 확정치로 재사용하고 이번 달만 새로 조회한다.
    한 시군구·월이 429/타임아웃 등으로 실패하면 그 항목만 건너뛰거나 기존 캐시 값을 유지하고 수집을 계속한다
    (403 등 활용신청 전은 해당 유형만 건너뛴다).
  - 지오코딩 캐시(data/geocode_cache.json)도 같은 방식으로 재사용하며 신규 질의만 Nominatim 1 req/sec 로 조회한다(50건마다 중간 저장).
"""

from __future__ import annotations

import argparse
import copy
import datetime as dt
import http.client
import json
import os
import random
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from statistics import median
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = ROOT / "data" / "properties.json"

KST = dt.timezone(dt.timedelta(hours=9))

ONBID_URL = "https://apis.data.go.kr/B010003/OnbidRlstListSrvc2/getRlstCltrList2"
ONBID_PRPT_DIV_CDS = "0002,0003,0004,0005,0006,0007,0008,0010,0011,0013"  # 부동산 재산유형 전체(압류재산 0007 포함)
ONBID_DSPS_MTHOD_CD = "0001"  # 매각
ONBID_NUM_ROWS = 1000
ONBID_MAX_PAGES = 20  # 목록 안전 상한(페이지당 1000건) — 회차 중복 제거(caseNo) 후에도 500건 고유 물건을 넉넉히 확보(약 2만건 훑음, 고유 후보 약 941건)
ONBID_BID_STATS = ("0001", "0002")  # 입찰준비중 / 입찰진행중 (0003 입찰마감 제외)
# 과유찰(초저가) 선필터 기준 — 프런트의 '과유찰·초저가 물건 제외'와 같은 기준으로 선정 전에 먼저 거른다
OVERFAIL_MAX_FAILS = 6       # 유찰 횟수가 이 값 이상이면 과유찰
OVERFAIL_MIN_RATIO = 0.30    # 최저가/감정가가 이 값 미만이면 초저가(과유찰)
DEFAULT_TRADES_CACHE = ROOT / "data" / "trades_cache.json"  # 국토부 실거래 월별 응답 캐시
ONBID_PVCT_TRGT_YN = "N"  # 수의계약 불가 = 실제 입찰 대상
ONBID_DETAIL_API_URL = "https://apis.data.go.kr/B010003/OnbidRlstDtlSrvc2/getRlstDtlInf2"
DETAIL_FETCH_DELAY = 0.15  # 상세 조회 간격(초) — 초당 5~10회 이하 유지
# 증분 캐시: 기존 data/properties.json 의 상세가 채워진 물건은 상세 API를 다시 부르지 않고 이 필드들을 재사용한다
DETAIL_REUSE_FIELDS = (
    "photos", "areas", "appraisals", "leases", "leaseCount", "rightsList",
    "occupancy", "useNote", "specialNote", "detailFetched",
)
DETAIL_MAX_PHOTOS = 12
DETAIL_MAX_APPRAISALS = 2
DETAIL_MAX_RIGHTS = 10
DETAIL_MAX_LEASES = 8
DETAIL_MAX_OCCUPANCY = 12
DETAIL_TEXT_MAX = 300
PHOTO_CHECK_SAMPLE = 6  # 원본 사진 URL HTTP 200 샘플 검증 건수

# 실측 확인된 기본 엔드포인트(아파트 매매 실거래가 자료)를 먼저 쓰고, 계정에 없으면 상세 자료(Dev)로 폴백
MOLIT_URLS = (
    "https://apis.data.go.kr/1613000/RTMSDataSvcAptTrade/getRTMSDataSvcAptTrade",
    "https://apis.data.go.kr/1613000/RTMSDataSvcAptTradeDev/getRTMSDataSvcAptTradeDev",
)
# 오피스텔 매매 실거래가 (활용신청 15126464, XML 단지명 태그 <offiNm>)
MOLIT_OFFI_URLS = (
    "https://apis.data.go.kr/1613000/RTMSDataSvcOffiTrade/getRTMSDataSvcOffiTrade",
)
# 연립다세대 매매 실거래가 (활용신청 15126467 — 2026-12-22 갱신된 RHTrade2 가 동작, 구 RHTrade 는 폴백)
MOLIT_RH_URLS = (
    "https://apis.data.go.kr/1613000/RTMSDataSvcRHTrade2/getRTMSDataSvcRHTrade2",
    "https://apis.data.go.kr/1613000/RTMSDataSvcRHTrade/getRTMSDataSvcRHTrade",
)
# 온비드 물건 유형 → 국토부 실거래 엔드포인트 후보 · 단지명 XML 태그 · 표시 이름
MOLIT_TRADE_SOURCES: dict[str, dict[str, Any]] = {
    "아파트": {"urls": MOLIT_URLS, "name_tag": "aptNm", "label": "아파트"},
    "오피스텔": {"urls": MOLIT_OFFI_URLS, "name_tag": "offiNm", "label": "오피스텔"},
    "빌라": {"urls": MOLIT_RH_URLS, "name_tag": "mhouseNm", "label": "연립다세대"},
}
MOLIT_URL_STATE: dict[str, int] = {k: 0 for k in MOLIT_TRADE_SOURCES}
MOLIT_NUM_ROWS = 1000
MOLIT_MAX_PAGES = 3

# ── 건축물대장(국토교통부 건축HUB) 상수 — 세대수(아파트)·호수(오피스텔) 표시 + 15+10점 배점용 ──
# 같은 공공데이터포털 인증키(MOLIT_API_KEY, 없으면 BLDG_API_KEY)로 호출한다.
BLDG_API_RECAP_URL = "https://apis.data.go.kr/1613000/BldRgstHubService/getBrRecapTitleInfo"  # 총괄표제부(단지 전체)
BLDG_API_TITLE_URL = "https://apis.data.go.kr/1613000/BldRgstHubService/getBrTitleInfo"        # 표제부(건물별)
BLDG_API_SOURCE = "molit:1613000/BldRgstHubService/getBrTitleInfo"
BLDG_NUM_ROWS = 100
BLDG_FETCH_DELAY = 0.06          # 건축물대장 조회 간격(초)
BLDG_NOT_FOUND_TTL_DAYS = 7      # '대장에 세대/호수 없음'은 7일 뒤 다시 조회 — 실패·미전파를 영구 고착시키지 않는다
DEFAULT_BLDG_CACHE = ROOT / "data" / "building_cache.json"
DEFAULT_BJDONG_MAP = ROOT / "data" / "bjdong_codes.json"
# 규모 등급 — (하한 세대/호수, 10점 환산 점수, 등급 라벨). 위에서부터 처음 만족하는 구간을 쓴다.
APT_SIZE_GRADES = ((1000, 10.0, "대단지"), (500, 8.5, "양호"), (300, 6.5, "보통"), (100, 4.0, "소규모"), (0, 1.5, "나홀로"))
OFFI_SIZE_GRADES = ((300, 10.0, "대단지"), (150, 8.5, "양호"), (100, 6.5, "보통"), (50, 4.0, "소규모"), (0, 1.5, "나홀로"))
SIZE_NEUTRAL_SCORE = 6.5          # 빌라·다세대 또는 건축물대장 미확인 → 감점 없는 중립(보통과 같은 6.5/10)
VOLUME_WEIGHT = 25                # 기존 '거래량·환금성' 25점을 내부 분할: 실거래량 15 + 세대수·규모 10
VOLUME_TRADE_SHARE = 15
VOLUME_SIZE_SHARE = 10
# 온비드가 쓰는 옛 시·도 명칭이 법정동코드 표의 현재 명칭과 다를 때의 별칭
PROVINCE_ALIASES = {
    "강원도": "강원특별자치도",
    "전라북도": "전북특별자치도",
    "전라남도": "전남광주통합특별시",
    "광주광역시": "전남광주통합특별시",
}

# ── 지오코딩 상수 (무료·키 불필요: OpenStreetMap Nominatim) ──────────────────
DEFAULT_GEOCODE_CACHE = ROOT / "data" / "geocode_cache.json"
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
NOMINATIM_USER_AGENT = "auction-radar-geocoder/1.0 (+https://github.com/chosun8do40-sudo/auction-radar)"
NOMINATIM_MIN_INTERVAL = 1.1  # 초 · Nominatim 사용 정책(1 req/sec 이하)
VWORLD_URL = "https://api.vworld.kr/req/address"
KAKAO_ADDR_URL = "https://dapi.kakao.com/v2/local/search/address.json"
GEOCODE_PROVIDERS = ("nominatim", "vworld", "kakao")
GEOCODE_ATTRIBUTION = {
    "nominatim": "Geocoding © OpenStreetMap contributors, ODbL 1.0",
    "vworld": "Geocoding © VWorld (국토교통부)",
    "kakao": "Geocoding © Kakao",
}

# 시·도 대표 좌표(최후 폴백, 도청 소재지 기준) — coordBasis: "province"
PROVINCE_CENTERS = {
    "서울특별시": (37.5665, 126.9780),
    "부산광역시": (35.1796, 129.0756),
    "대구광역시": (35.8714, 128.6014),
    "인천광역시": (37.4563, 126.7052),
    "광주광역시": (35.1595, 126.8526),
    "대전광역시": (36.3504, 127.3845),
    "울산광역시": (35.5384, 129.3114),
    "세종특별자치시": (36.4800, 127.2870),
    "경기도": (37.2636, 127.0286),
    "강원특별자치도": (37.8822, 127.7340),
    "충청북도": (36.6357, 127.4917),
    "충청남도": (36.6012, 126.6600),
    "전북특별자치도": (35.8242, 127.1480),
    "전라남도": (34.8118, 126.3922),
    "경상북도": (36.5684, 128.7294),
    "경상남도": (35.2280, 128.6810),
    "제주특별자치도": (33.4996, 126.5312),
}

GEOCODE_RANK = {"province": 1, "sigungu": 2, "dong": 3, "address": 4}
NOMINATIM_ADDRESS_TYPES = {
    "house", "building", "apartments", "residential", "commercial", "retail", "industrial",
    "school", "university", "hospital", "hotel", "office", "amenity", "shop", "tourism", "lot",
}
NOMINATIM_DONG_TYPES = {
    "quarter", "suburb", "neighbourhood", "village", "hamlet", "isolated_dwelling", "town",
    "city_district", "borough", "administrative",
}
NOMINATIM_SIGUNGU_TYPES = {"city", "county", "municipality", "district"}
NOMINATIM_PROVINCE_TYPES = {"state", "province", "region"}

# 프런트엔드가 쓰는 17개 광역지자체 명칭으로 정규화
REGION_ALIASES = {
    "서울특별시": "서울특별시",
    "부산광역시": "부산광역시",
    "대구광역시": "대구광역시",
    "인천광역시": "인천광역시",
    "광주광역시": "광주광역시",
    "대전광역시": "대전광역시",
    "울산광역시": "울산광역시",
    "세종특별자치시": "세종특별자치시",
    "경기도": "경기도",
    "강원특별자치도": "강원특별자치도",
    "강원도": "강원특별자치도",
    "충청북도": "충청북도",
    "충청남도": "충청남도",
    "전북특별자치도": "전북특별자치도",
    "전라북도": "전북특별자치도",
    "전라남도": "전라남도",
    "경상북도": "경상북도",
    "경상남도": "경상남도",
    "제주특별자치도": "제주특별자치도",
    "제주도": "제주특별자치도",
}

ONBID_DETAIL_URL = (
    "https://www.onbid.co.kr/op/cltrpbancinf/cltrdtl/CltrDtlController/mvmnCltrDtl.do"
    "?onbidCltrno={onbidCltrno}&onbidPbancNo={onbidPbancNo}&pbctNo={pbctNo}&pbctCdtnNo={pbctCdtnNo}"
)
ONBID_BASE_URL = "https://www.onbid.co.kr"
THUMB_EMPTY_VALUES = {"", "-", "null", "none", "undefined"}

ASSUMPTIONS = {
    "est_bid_ratio": 0.92,
    "ltv_default": 70,
    "repair_cost_man": 0,
    "eviction_cost_man": 0,
    "assumed_rights_man": 0,
    "rights_status": "check",
    "note": "예상 낙찰가율·수리비·명도비는 보수적 기본 가정값이며, 권리관계는 공고문·등기부등본 확인 전이므로 '확인 필요'로 둔다.",
}

RESIDENTIAL_TYPES = ("아파트", "오피스텔", "빌라")


# ──────────────────────────────────────────────────────────────────────────
# 공통 유틸
# ──────────────────────────────────────────────────────────────────────────
def log(msg: str) -> None:
    print(msg, file=sys.stderr)


def now_kst() -> dt.datetime:
    return dt.datetime.now(tz=KST)


def _ssl_context() -> ssl.SSLContext:
    try:
        import certifi  # type: ignore

        return ssl.create_default_context(cafile=certifi.where())
    except Exception:  # noqa: BLE001
        return ssl.create_default_context()


def encode_service_key(raw: str) -> str:
    """이미 URL 인코딩된 키('%' 포함)는 그대로, 아니면 quote(safe='') 로 인코딩."""
    k = (raw or "").strip()
    if "%" in k:
        return k
    return urllib.parse.quote(k, safe="")


HTTP_TIMEOUT = 45          # 요청 1회 타임아웃(초)
HTTP_MAX_ATTEMPTS = 6      # 네트워크 오류 시 최대 시도 횟수 (6회)
HTTP_BACKOFF_BASE = 4.0    # 재시도 대기 기본(초) — 4s→8s→16s→32s→60s 지수 증가
HTTP_BACKOFF_CAP = 60.0    # 재시도 대기 상한(초)
HTTP_BACKOFF_JITTER = 0.25  # 재시도 대기에 더하는 무작위 지터 비율(±25%)


class MolitServiceUnavailable(RuntimeError):
    """실거래 API가 활용신청 전이거나 서비스 권한이 없는 상태(HTTP 401/403, 미등록 키)."""


def _https_primary(url: str) -> str:
    """apis.data.go.kr 엔드포인트는 항상 https 를 우선 사용한다."""
    if url.startswith("http://") and "apis.data.go.kr" in url:
        return "https://" + url[len("http://"):]
    return url


def _is_tls_error(e: BaseException) -> bool:
    """TLS 핸드셰이크·인증서 오류인지 판별 (urllib 은 URLError.reason 에 원인을 감싼다)."""
    reason = getattr(e, "reason", None)
    return isinstance(e, ssl.SSLError) or isinstance(reason, ssl.SSLError)


def _retry_wait(base: float, retry_index: int) -> float:
    """retry_index(1부터) 번째 재시도 전 대기(초) — 지수 증가(상한 60s) + 무작위 지터."""
    if base <= 0:
        return 0.0
    wait = min(base * (2 ** max(0, retry_index - 1)), HTTP_BACKOFF_CAP)
    wait *= 1.0 + random.uniform(-HTTP_BACKOFF_JITTER, HTTP_BACKOFF_JITTER)
    return max(0.0, min(wait, HTTP_BACKOFF_CAP))


def _net_err_desc(e: BaseException) -> str:
    """인증키·쿼리를 뺀 짧은 오류 원인 설명."""
    reason = getattr(e, "reason", None)
    if reason is not None:
        return f"{type(e).__name__}: {reason}"
    text = str(e).strip()
    return f"{type(e).__name__}: {text}" if text else type(e).__name__


def http_get_raw_status(
    url: str,
    query: str,
    timeout: int = HTTP_TIMEOUT,
    attempts: int = HTTP_MAX_ATTEMPTS,
    backoff: float = HTTP_BACKOFF_BASE,
) -> tuple[int, str]:
    """GET 요청 → (HTTP 상태코드, 본문). https 우선, TLS 핸드셰이크 실패 시 http 로 폴백.

    - 네트워크 오류(URLError/TimeoutError/SSLError/ConnectionError/RemoteDisconnected 등
      http.client.HTTPException/OSError)는 지터를 더한 지수 백오프로 최대 attempts 회(기본 6회) 재시도한다.
    - HTTP 오류 응답(4xx/5xx)은 본문을 그대로 반환한다(게이트웨이 오류 봉투 확인용).
      단 429/5xx 는 일시 오류로 보고 남은 시도가 있으면 재시도한다.
    - 최종 실패 시 쿼리(인증키)를 뺀 URL 과 원인만 담아 RuntimeError 로 알린다.
    """
    base = _https_primary(url)
    use_http = False
    last_desc = "알 수 없음"
    total = max(1, int(attempts))
    for attempt in range(1, total + 1):
        target = base.replace("https://", "http://", 1) if (use_http and base.startswith("https://")) else base
        full = target + ("?" + query if query else "")
        req = urllib.request.Request(full, headers={"Accept": "application/json, application/xml;q=0.9, */*;q=0.5"})
        ctx = _ssl_context()
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as res:
                return res.status, res.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")
            if (e.code == 429 or 500 <= e.code < 600) and attempt < total:
                last_desc = f"HTTP {e.code}"
                wait = _retry_wait(backoff, attempt)
                log(f"[http] {target} HTTP {e.code} — {attempt}/{total}회차 실패, {wait:.0f}s 후 재시도")
                time.sleep(wait)
                continue
            return e.code, body
        except (
            urllib.error.URLError,
            TimeoutError,
            ssl.SSLError,
            ConnectionError,
            http.client.HTTPException,
            OSError,
        ) as e:
            last_desc = _net_err_desc(e)
            # https TLS 핸드셰이크가 막히는 환경이면 http 로 폴백해 남은 시도에 써 본다.
            if base.startswith("https://") and not use_http and _is_tls_error(e):
                use_http = True
                log(f"[http] {base} TLS 오류({type(e).__name__}) — http 로 폴백")
            if attempt < total:
                wait = _retry_wait(backoff, attempt)
                log(f"[http] {target} 요청 실패({last_desc}) — {attempt}/{total}회차, {wait:.0f}s 후 재시도")
                time.sleep(wait)
                continue
            break
    raise RuntimeError(f"요청 실패: {base} ({last_desc}, {total}회 시도)")


def http_get_raw(url: str, query: str, timeout: int = HTTP_TIMEOUT) -> str:
    """query 문자열을 그대로 붙여 GET → 본문 텍스트."""
    return http_get_raw_status(url, query, timeout=timeout)[1]


def http_get(url: str, params: dict[str, Any], service_key: str, timeout: int = HTTP_TIMEOUT) -> str:
    """일반 파라미터 + serviceKey(인코딩 규칙 적용) 로 GET."""
    q = urllib.parse.urlencode(params)
    key_part = "serviceKey=" + encode_service_key(service_key)
    return http_get_raw(url, (q + "&" + key_part) if q else key_part, timeout)


def http_get_status(
    url: str, params: dict[str, Any], service_key: str, timeout: int = HTTP_TIMEOUT
) -> tuple[int, str]:
    """http_get 과 같지만 HTTP 상태코드도 함께 돌려준다(403 등 서비스 미활용 판별용)."""
    q = urllib.parse.urlencode(params)
    key_part = "serviceKey=" + encode_service_key(service_key)
    return http_get_raw_status(url, (q + "&" + key_part) if q else key_part, timeout=timeout)


def clean_int(v: Any) -> int | None:
    if v is None:
        return None
    s = str(v).strip().replace(",", "").replace(" ", "")
    if not s or not re.fullmatch(r"-?\d+", s):
        return None
    return int(s)


def clean_thumb_url(v: Any) -> str | None:
    """온비드 목록 응답의 thnlImgUrlAdr 을 프런트용 썸네일 URL 로 정리.

    - 값이 비었거나 '-'(공백 포함) 이면 None.
    - 상대 경로('/op/...') 는 https://www.onbid.co.kr 를 앞에 붙인다.
    - http/https 절대 URL 이 아니면 None.
    """
    s = str(v or "").strip()
    if s.lower() in THUMB_EMPTY_VALUES:
        return None
    if s.startswith("//"):
        s = "https:" + s
    elif s.startswith("/"):
        s = ONBID_BASE_URL + s
    s = s.replace(" ", "%20")
    try:
        u = urllib.parse.urlsplit(s)
    except ValueError:
        return None
    if u.scheme not in ("http", "https") or not u.netloc:
        return None
    return s


def clean_float(v: Any) -> float | None:
    if v is None:
        return None
    s = str(v).strip().replace(",", "").replace(" ", "")
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def kst_iso() -> str:
    return now_kst().replace(microsecond=0).isoformat()


def clean_mdfcn_dt(v: Any) -> str | None:
    """온비드 목록의 mdfcnDt(YYYYMMDDHHMMSS, 12자리면 초 00 보충) → 14자리 문자열 또는 None."""
    s = re.sub(r"[^0-9]", "", str(v or ""))
    if len(s) == 12:
        s += "00"
    s = s[:14]
    return s if re.fullmatch(r"\d{14}", s) else None


def mdfcn_iso(mdfcn: str | None) -> str | None:
    """14자리 수정일시 → KST ISO 문자열(예: 2026-12-24T09:00:01+09:00)."""
    if not mdfcn:
        return None
    try:
        return dt.datetime.strptime(mdfcn, "%Y%m%d%H%M%S").replace(tzinfo=KST).isoformat()
    except ValueError:
        return None


def today_kst_str(today: dt.date | None = None) -> str:
    return (today or now_kst().date()).strftime("%Y%m%d")


def is_overfail_values(fails: int, price_ratio: float | None) -> bool:
    """과유찰·초저가 여부 — 프런트(calcMetrics)의 overFail 기준과 동일."""
    return fails >= OVERFAIL_MAX_FAILS or (price_ratio is not None and price_ratio < OVERFAIL_MIN_RATIO)


# ──────────────────────────────────────────────────────────────────────────
# 온비드 (OnbidRlstListSrvc2/getRlstCltrList2)
# ──────────────────────────────────────────────────────────────────────────
def onbid_header(payload: Any) -> dict[str, Any]:
    """정상 응답 봉투(header)와 게이트웨이 오류 봉투(OpenAPI_ServiceResponse)를 모두 해석."""
    if not isinstance(payload, dict):
        return {"resultCode": None, "resultMsg": "비JSON 응답"}
    gw = payload.get("OpenAPI_ServiceResponse")
    if isinstance(gw, dict):
        h = gw.get("cmmMsgHeader", {}) or {}
        return {"resultCode": str(h.get("returnReasonCode")), "resultMsg": h.get("returnAuthMsg") or h.get("errMsg")}
    return payload.get("header") or (payload.get("response") or {}).get("header") or {}


def onbid_body(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {}
    return payload.get("body") or (payload.get("response") or {}).get("body") or {}


def onbid_items(payload: Any) -> list[dict[str, Any]]:
    """body.items.item 이 단건 dict 일 때도 배열로 흡수."""
    body = onbid_body(payload)
    items = body.get("items") or {}
    if isinstance(items, dict):
        items = items.get("item") or []
    if isinstance(items, dict):
        items = [items]
    return items if isinstance(items, list) else []


def _onbid_request(service_key: str, params: dict[str, Any]) -> tuple[Any, dict[str, Any]]:
    text = http_get(ONBID_URL, params, service_key)
    try:
        payload: Any = json.loads(text)
    except json.JSONDecodeError:
        payload = text[:400]
    hdr = onbid_header(payload)
    code = str(hdr.get("resultCode") or "")
    if code == "00":
        return payload, hdr
    raise RuntimeError(
        f"온비드 API 오류: resultCode={hdr.get('resultCode')} resultMsg={hdr.get('resultMsg')} payload={str(payload)[:200]}"
    )


def fetch_onbid(service_key: str, max_pages: int = ONBID_MAX_PAGES) -> list[dict[str, Any]]:
    """온비드 부동산 공매 물건목록(매각·입찰 예정/진행)을 수집."""
    collected: dict[tuple[str, str], dict[str, Any]] = {}
    for page in range(1, max_pages + 1):
        params = {
            "resultType": "json",
            "pageNo": page,
            "numOfRows": ONBID_NUM_ROWS,
            "prptDivCd": ONBID_PRPT_DIV_CDS,
            "pvctTrgtYn": ONBID_PVCT_TRGT_YN,
            "dspsMthodCd": ONBID_DSPS_MTHOD_CD,
        }
        payload, _ = _onbid_request(service_key, params)
        items = onbid_items(payload)
        total = clean_int(onbid_body(payload).get("totalCount")) or 0
        for it in items:
            k = (str(it.get("cltrMngNo") or ""), str(it.get("pbctCdtnNo") or ""))
            collected[k] = it
        log(f"[onbid] page={page} 수신={len(items)} 누적={len(collected)} totalCount={total}")
        if len(items) < ONBID_NUM_ROWS:
            break
        if total and page * ONBID_NUM_ROWS >= total:
            break
        time.sleep(0.2)
    return list(collected.values())


# ──────────────────────────────────────────────────────────────────────────
# 온비드 물건상세 (OnbidRlstDtlSrvc2/getRlstDtlInf2) — 사진·면적·감정평가·권리/임대차
# ──────────────────────────────────────────────────────────────────────────
def _detail_list(v: Any) -> list[Any]:
    """상세 응답의 목록 필드를 항상 list 로 흡수(빈 문자열·null·단건 dict 포함)."""
    if isinstance(v, list):
        return v
    if isinstance(v, dict):
        li = v.get("listItem", v)
        if isinstance(li, list):
            return li
        return [li] if isinstance(li, dict) else []
    return []


def _detail_empty(v: Any) -> bool:
    return v is None or str(v).strip().lower() in ("", "-", "null", "none")


def _detail_text(v: Any, limit: int = DETAIL_TEXT_MAX) -> str | None:
    """상세 서술형 문구 정리 — 줄바꿈·연속 공백을 한 칸으로, 빈 값은 None."""
    if v is None:
        return None
    s = re.sub(r"[\r\n\t]+", " ", str(v))
    s = re.sub(r"\s+", " ", s).strip(" -")
    if not s or s in (".", "-"):
        return None
    if len(s) > limit:
        s = s[: limit - 1].rstrip() + "…"
    return s


def _format_ymd(v: Any) -> str | None:
    """YYYYMMDD / YYYY.MM.DD / YYYY-MM-DD → YYYY-MM-DD."""
    s = str(v or "").strip()
    m = re.fullmatch(r"(\d{4})[./-]?(\d{2})[./-]?(\d{2})", s)
    return f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else None


def _won_to_man(v: Any) -> int | None:
    """원 단위 금액 → 만원(정수). 0·공백·비숫자는 None(미표시)."""
    w = clean_int(v)
    if w is None or w <= 0:
        return None
    return int(round(w / 10000))


def clean_photo_url(v: Any) -> str | None:
    """온비드 상세 사진 URL 정리 — 썸네일 지정(downloadImageKind)을 떼어 원본 해상도 URL 로.

    응답의 potoUrlList 는 `...&downloadImageKind=THNL_NM`(178×134 썸네일) URL 이라
    그 파라미터만 빼면 같은 파일의 원본 이미지(예: 1600×1200)가 내려온다.
    상대경로는 온비드 도메인을 붙이고, http/https 가 아니면 None.
    """
    base = clean_thumb_url(v)
    if not base:
        return None
    s = re.sub(r"([?&])downloadImageKind=[^&]*&", r"\1", base)
    s = re.sub(r"[?&]downloadImageKind=[^&]*$", "", s)
    return s or None


def normalize_photos(detail: dict[str, Any], limit: int = DETAIL_MAX_PHOTOS) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for row in _detail_list(detail.get("potoUrlList")):
        raw = row.get("urlAdr") if isinstance(row, dict) else row
        url = clean_photo_url(raw)
        if not url or url in seen:
            continue
        seen.add(url)
        out.append(url)
        if len(out) >= limit:
            break
    return out


def normalize_areas(detail: dict[str, Any]) -> list[dict[str, str]]:
    """sqmsList → [{"label":"건물","size":"49.83㎡","detail":"지분(...)"}] (detail 은 있을 때만)."""
    out: list[dict[str, str]] = []
    for row in _detail_list(detail.get("sqmsList")):
        if not isinstance(row, dict):
            continue
        use = str(row.get("clandCont") or "").strip()  # 예: "건물>건물", "토지>대"
        label = use.split(">")[0].strip() or "면적"
        size_raw = str(row.get("sqmsCont") or "").strip()
        if _detail_empty(size_raw):
            continue
        m = re.search(r"(\d+(?:\.\d+)?)", size_raw)
        size = f"{float(m.group(1)):.2f}㎡" if m else size_raw
        entry = {"label": label, "size": size}
        note = _detail_text(row.get("dtlCltrNm"), 80)
        if note:
            entry["detail"] = note
        out.append(entry)
    if not out:
        # 면적상세 목록이 빈 물건은 토지·건물 면적 숫자(landSqms/bldSqms)로 대체
        for label, key in (("토지", "landSqms"), ("건물", "bldSqms")):
            v = clean_float(detail.get(key))
            if v and v > 0:
                out.append({"label": label, "size": f"{v:.2f}㎡"})
    return out


def normalize_appraisals(detail: dict[str, Any], limit: int = DETAIL_MAX_APPRAISALS) -> list[dict[str, Any]]:
    """apslEvlClgList → 기관·일자·금액(만원)·감정평가서 URL. 같은 기관·일자·금액은 한 건으로 묶는다."""
    out: list[dict[str, Any]] = []
    seen: set[tuple[Any, Any, Any]] = set()
    for row in _detail_list(detail.get("apslEvlClgList")):
        if not isinstance(row, dict):
            continue
        org = _detail_text(row.get("apslEvlOrgNm"), 60)
        date = _format_ymd(row.get("apslEvlYmd"))
        amount = _won_to_man(row.get("apslEvlAmt"))
        url = clean_thumb_url(row.get("urlAdr"))
        if not (org or date or amount or url):
            continue
        key = (org, date, amount)
        if key in seen:
            continue
        seen.add(key)
        out.append({"org": org, "date": date, "amount": amount, "url": url})
        if len(out) >= limit:
            break
    return out


def normalize_leases(detail: dict[str, Any], limit: int = DETAIL_MAX_LEASES) -> list[dict[str, Any]]:
    """leasInfList → 임대차 현황(감정평가서·배분요구서 기준). 금액은 만원.

    보증금·차임·환산보증금·확정일·전입일이 모두 빈 자리표시 행(성명만 있는 행)은 온비드 화면처럼 제외한다.
    """
    out: list[dict[str, Any]] = []
    for row in _detail_list(detail.get("leasInfList")):
        if not isinstance(row, dict):
            continue
        lease = {
            "kind": _detail_text(row.get("irstDivNm"), 20),      # 임대차내용: 임차인 / 전입세대주 / 임차권
            "name": _detail_text(row.get("cltrInprNm"), 20),      # 성명(가림 처리된 이름)
            "deposit": _won_to_man(row.get("bidGrteeAmt")),       # 보증금
            "monthly": _won_to_man(row.get("mthrAmt")),           # 차임(월세)
            "converted": _won_to_man(row.get("convGrteeAmt")),    # 환산보증금
            "confirmed": _format_ymd(row.get("cfmtnYmd")),        # 확정(설정)일
            "movedIn": _format_ymd(row.get("mvinYmd")),           # 전입일
        }
        numbers = ("deposit", "monthly", "converted")
        dates = ("confirmed", "movedIn")
        if not any(lease[k] is not None for k in numbers + dates):
            continue
        out.append(lease)
        if len(out) >= limit:
            break
    return out


def normalize_rights(detail: dict[str, Any], limit: int = DETAIL_MAX_RIGHTS) -> list[dict[str, Any]]:
    """rgstPrmrInfList → 등기사항증명서 주요정보(권리종류·권리자명·설정일자·설정금액)."""
    out: list[dict[str, Any]] = []
    seen: set[tuple[Any, ...]] = set()
    for row in _detail_list(detail.get("rgstPrmrInfList")):
        if not isinstance(row, dict):
            continue
        entry = {
            "kind": _detail_text(row.get("irstDivNm"), 30),    # 권리종류
            "holder": _detail_text(row.get("cltrInprNm"), 30),  # 권리자명(가림 처리)
            "date": _format_ymd(row.get("rgstYmd")),           # 설정일자
            "amount": _won_to_man(row.get("inprStngAmt")),     # 설정금액(만원), 미표시면 None
        }
        if not (entry["kind"] or entry["holder"] or entry["date"] or entry["amount"] is not None):
            continue
        key = tuple(entry.values())
        if key in seen:
            continue
        seen.add(key)
        out.append(entry)
        if len(out) >= limit:
            break
    return out


# 점유관계(ocpyRelList)는 실데이터가 드물어 필드 구성이 확정되지 않았다 → 라벨·값 쌍으로 유연하게 정리
OCCUPANCY_LABELS = {
    "irstDivNm": "구분", "cltrInprNm": "성명", "ocpyDivNm": "구분", "ocpyNm": "점유자",
    "ocpyCont": "내용", "cfmtnYmd": "확정일", "mvinYmd": "전입일", "rgstYmd": "일자",
    "bidGrteeAmt": "보증금", "mthrAmt": "월세", "convGrteeAmt": "환산보증금", "rmrk": "비고",
}


def normalize_occupancy(detail: dict[str, Any], limit: int = DETAIL_MAX_OCCUPANCY) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for row in _detail_list(detail.get("ocpyRelList")):
        if isinstance(row, dict):
            for k, v in row.items():
                if _detail_empty(v):
                    continue
                out.append({"label": OCCUPANCY_LABELS.get(k, "항목"), "value": _detail_text(v, 80) or ""})
                if len(out) >= limit:
                    return out
        elif not _detail_empty(row):
            out.append({"label": "점유", "value": _detail_text(row, 120) or ""})
            if len(out) >= limit:
                break
    return [r for r in out if r["value"]]


def _pbct_cdtn_from_url(url: Any) -> str | None:
    if not url:
        return None
    try:
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(str(url)).query)
    except ValueError:
        return None
    v = (q.get("pbctCdtnNo") or [""])[0].strip()
    return v or None


def onbid_detail_request(
    service_key: str, cltr_mng_no: str, pbct_cdtn_no: str | None = None, timeout: int = 40
) -> dict[str, Any] | None:
    """물건상세 1건(JSON) 조회 → 공매조건번호가 맞는 item dict. 자료 없음이면 None, 오류면 RuntimeError."""
    params: dict[str, Any] = {
        "pageNo": 1,
        "numOfRows": 10,
        "resultType": "json",
        "cltrMngNo": cltr_mng_no,
    }
    if pbct_cdtn_no:
        params["pbctCdtnNo"] = pbct_cdtn_no
    text = http_get(ONBID_DETAIL_API_URL, params, service_key, timeout)
    try:
        payload: Any = json.loads(text)
    except json.JSONDecodeError as e:
        raise RuntimeError("온비드 상세 응답이 JSON 형식이 아닙니다") from e
    res = payload.get("result") if isinstance(payload, dict) else None
    if isinstance(res, dict) and str(res.get("resultCode") or "") not in ("00", "0", ""):
        raise RuntimeError(f"온비드 상세 오류: resultCode={res.get('resultCode')} resultMsg={res.get('resultMsg')}")
    hdr = onbid_header(payload)
    code = str(hdr.get("resultCode") or "")
    if code == "03":  # 자료 없음
        return None
    if code != "00":
        raise RuntimeError(f"온비드 상세 오류: resultCode={code} resultMsg={hdr.get('resultMsg')}")
    rows = [r for r in onbid_items(payload) if isinstance(r, dict)]
    if not rows:
        return None
    if pbct_cdtn_no:
        want = str(pbct_cdtn_no).strip()
        for r in rows:
            if str(r.get("pbctCdtnNo") or "").strip() == want:
                return r
    return rows[0]


def apply_detail_fields(rec: dict[str, Any], detail: dict[str, Any] | None) -> None:
    """물건 레코드에 상세 정보를 병합한다(기존 thumb·다른 필드는 그대로). detail 이 None 이면 빈 값으로만 채운다."""
    d = detail if isinstance(detail, dict) else {}
    rec["detailFetched"] = detail is not None  # 상세 조회 성공 여부 — 다음 실행의 증분 캐시 판단용
    rec["photos"] = normalize_photos(d)
    rec["areas"] = normalize_areas(d)
    rec["appraisals"] = normalize_appraisals(d)
    leases = normalize_leases(d)
    rec["leaseCount"] = len(leases)
    rec["leases"] = leases
    rec["rightsList"] = normalize_rights(d)
    occ = normalize_occupancy(d)
    if occ:
        rec["occupancy"] = occ
    else:
        rec.pop("occupancy", None)
    use = _detail_text(d.get("utlzPscdCont"), 200)  # 이용상태(이용 현황)
    if use:
        rec["useNote"] = use
    else:
        rec.pop("useNote", None)
    note = _detail_text(d.get("pytnMtrsCont"), DETAIL_TEXT_MAX) or _detail_text(d.get("icdlCdtnCont"), DETAIL_TEXT_MAX)  # 유의사항
    if note:
        rec["specialNote"] = note
    else:
        rec.pop("specialNote", None)


def detail_cache_filled(rec: Any) -> bool:
    """기존 data/properties.json 레코드의 상세가 채워져 재사용해도 되는지 판단.

    - 새 레코드는 detailFetched 플래그로 성공 여부를 정확히 안다.
    - 플래그가 없는 예전 레코드는 photos/areas/appraisals 중 ? 하나라도 있으면 상세 성공으로 본다
      (실패한 물건은 apply_detail_fields 가 목록을 빈 배열로 덮어쓴다).
    """
    if not isinstance(rec, dict):
        return False
    if "detailFetched" in rec:
        return rec.get("detailFetched") is True
    return any(bool(rec.get(k)) for k in ("photos", "areas", "appraisals"))


def reuse_detail_fields(rec: dict[str, Any], cached: dict[str, Any]) -> None:
    """기존 상세 필드를 새 레코드에 그대로 복사한다(상세 API 재호출 생략)."""
    for k in DETAIL_REUSE_FIELDS:
        if k in cached:
            rec[k] = copy.deepcopy(cached[k])
    rec["detailFetched"] = True
    for k, default in (("photos", []), ("areas", []), ("appraisals", []), ("leases", []), ("rightsList", [])):
        if not isinstance(rec.get(k), list):
            rec[k] = copy.deepcopy(default)
    if rec.get("leaseCount") is None:
        rec["leaseCount"] = len(rec["leases"])


def fetch_details_for_items(
    items: list[dict[str, Any]],
    service_key: str,
    delay: float = DETAIL_FETCH_DELAY,
    fetcher: Any = None,
    previous: dict[str, dict[str, Any]] | None = None,
    on_progress: Any = None,
    previous_by_case: dict[str, dict[str, Any]] | None = None,
) -> dict[str, int]:
    """각 물건의 물건상세를 조회해 병합. 한 건이 실패해도 전체 수집은 계속하고 통계를 돌려준다.

    증분 캐시: previous(기존 properties.json 의 id→레코드)에 같은 물건이 있고 상세가 이미 채워져 있으면
    getRlstDtlInf2 를 다시 부르지 않고 기존 상세 필드(사진·면적·감정평가·임대차·권리)를 재사용한다.
    previous_by_case(caseNo→레코드)가 주어지면 회차가 바뀌어 id가 다른 대표 물건도 같은 caseNo의 기존 상세를 재사용한다.
    """
    fetch_one = fetcher or onbid_detail_request
    prev = previous if isinstance(previous, dict) else {}
    prev_case = previous_by_case if isinstance(previous_by_case, dict) else {}
    summary = {
        "detail_ok": 0,
        "detail_fail": 0,
        "detail_cached": 0,
        "detail_cached_by_case": 0,
        "detail_fetched": 0,
        "with_photos": 0,
        "photos_total": 0,
        "with_areas": 0,
        "with_appraisals": 0,
        "with_leases": 0,
        "with_rights": 0,
        "with_occupancy": 0,
    }
    total = len(items)
    for i, rec in enumerate(items):
        cached = prev.get(str(rec.get("id") or ""))
        reused = False
        if cached is not None and detail_cache_filled(cached):
            reuse_detail_fields(rec, cached)
            summary["detail_cached"] += 1
            reused = True
        else:
            case_no = str(rec.get("caseNo") or "").strip()
            alt = prev_case.get(case_no) if case_no else None
            if alt is None:
                # previous_by_case 없이 호출된 경우에도 previous 의 같은 caseNo 레코드에서 찾아본다
                alt = next(
                    (c for c in prev.values()
                     if str(c.get("caseNo") or "").strip() == case_no and detail_cache_filled(c)),
                    None,
                ) if case_no else None
            if alt is not None and detail_cache_filled(alt):
                reuse_detail_fields(rec, alt)
                summary["detail_cached"] += 1
                summary["detail_cached_by_case"] += 1
                reused = True
            else:
                pbct = _pbct_cdtn_from_url(rec.get("sourceUrl"))
                detail: dict[str, Any] | None = None
                if case_no:
                    try:
                        detail = fetch_one(service_key, case_no, pbct)
                    except Exception as e:  # noqa: BLE001 — 한 건 실패가 전체 수집을 막지 않게 (기존 thumb 유지)
                        log(f"[detail] {case_no} 조회 실패({type(e).__name__}) — 기존 썸네일만 유지")
                        detail = None
                apply_detail_fields(rec, detail)
                summary["detail_fetched"] += 1
                if detail is not None:
                    summary["detail_ok"] += 1
                else:
                    summary["detail_fail"] += 1
                if delay and i < total - 1:
                    time.sleep(delay)
        if rec.get("photos"):
            summary["with_photos"] += 1
            summary["photos_total"] += len(rec["photos"])
        if rec.get("areas"):
            summary["with_areas"] += 1
        if rec.get("appraisals"):
            summary["with_appraisals"] += 1
        if rec.get("leases"):
            summary["with_leases"] += 1
        if rec.get("rightsList"):
            summary["with_rights"] += 1
        if rec.get("occupancy"):
            summary["with_occupancy"] += 1
        if on_progress and ((i + 1) % 50 == 0 or i + 1 == total):
            tag = "캐시" if reused else ("성공" if rec.get("detailFetched") else "실패")
            on_progress(i + 1, total, summary, tag)
    return summary


def _head_status(url: str, timeout: int = 20) -> int | None:
    req = urllib.request.Request(url, method="HEAD", headers={"Accept": "*/*"})
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_ssl_context()) as res:
            return int(getattr(res, "status", 200) or 200)
    except urllib.error.HTTPError as e:
        return int(e.code)
    except Exception:  # noqa: BLE001
        return None


def verify_photo_urls(items: list[dict[str, Any]], sample: int = PHOTO_CHECK_SAMPLE) -> dict[str, int]:
    """원본 사진 URL 이 실제로 HTTP 200 인지 항목을 고르게 훑어 HEAD 로 샘플 검증."""
    with_photos = [rec for rec in items if rec.get("photos")]
    if not with_photos or sample <= 0:
        return {"checked": 0, "ok": 0}
    step = max(1, len(with_photos) // sample)
    targets = with_photos[::step][:sample]
    checked = ok = 0
    for rec in targets:
        url = rec["photos"][0]
        st = _head_status(url)
        checked += 1
        if st == 200:
            ok += 1
        else:
            log(f"[photo] HTTP {st} — {rec.get('caseNo')}")
    return {"checked": checked, "ok": ok}


# ──────────────────────────────────────────────────────────────────────────
# 국토교통부 아파트 매매 실거래가 상세 자료
# ──────────────────────────────────────────────────────────────────────────
@dataclass
class Trade:
    lawd_cd: str
    deal_ymd: str
    apt_name: str
    umd_name: str
    amount_man: int
    area_sqm: float
    build_year: int | None
    deal_day: str = ""


# ── 국토부 실거래 캐시 (data/trades_cache.json) ─────────────────────────────
def load_trades_cache(path: Path = DEFAULT_TRADES_CACHE) -> dict[str, Any]:
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"version": 1, "entries": {}}
    if not isinstance(doc, dict) or not isinstance(doc.get("entries"), dict):
        return {"version": 1, "entries": {}}
    return doc


def save_trades_cache(path: Path, cache: dict[str, Any]) -> None:
    entries = cache.get("entries") or {}
    doc = {
        "version": 1,
        "updated_at": kst_iso(),
        "note": (
            "국토교통부 실거래 월별 응답 캐시입니다. 인증키 값은 포함되지 않습니다. "
            "지난 달은 확정치로 재사용하고 이번 달은 매번 새로 조회합니다."
        ),
        "entries": {k: entries[k] for k in sorted(entries)},
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def recent_trade_months(months: int) -> list[str]:
    """최근 months 개월 YYYYMM 목록(최신 달이 맨 앞)."""
    now = now_kst()
    out: list[str] = []
    y, m = now.year, now.month
    for _ in range(max(1, months)):
        out.append(f"{y:04d}{m:02d}")
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    return out


def prune_trades_cache(cache: dict[str, Any], months: int) -> int:
    """조회 창(최근 months 개월) 밖의 캐시 항목을 정리한다(파일 크기 누적 방지)."""
    entries = cache.get("entries")
    if not isinstance(entries, dict):
        return 0
    keep = set(recent_trade_months(months))
    removed = [k for k in entries if str(k).split(":")[-1] not in keep]
    for k in removed:
        entries.pop(k, None)
    return len(removed)


def trade_row(t: Trade) -> list[Any]:
    return [t.apt_name, t.amount_man, round(float(t.area_sqm), 3), t.build_year]


def trade_from_row(lawd: str, ymd: str, row: Any) -> Trade | None:
    if not isinstance(row, (list, tuple)) or len(row) < 3:
        return None
    name = str(row[0] or "").strip()
    amount = clean_int(row[1])
    area = clean_float(row[2])
    if not name or amount is None or not area:
        return None
    return Trade(
        lawd_cd=lawd, deal_ymd=ymd, apt_name=name, umd_name="",
        amount_man=amount, area_sqm=area, build_year=(clean_int(row[3]) if len(row) > 3 else None),
    )


def _trades_from_cache_rows(lawd: str, ymd: str, rows: Any) -> list[Trade]:
    if not isinstance(rows, list):
        return []
    return [t for t in (trade_from_row(lawd, ymd, r) for r in rows) if t is not None]


def _find_text(parent: ET.Element, tag: str) -> str:
    node = parent.find(tag)
    return (node.text or "").strip() if node is not None and node.text else ""


def molit_root(text: str) -> ET.Element:
    """국토부 XML 루트를 돌려주고, 오류 봉투/오류 코드면 RuntimeError."""
    try:
        root = ET.fromstring(text.strip())
    except ET.ParseError as e:
        raise RuntimeError(f"국토부 응답 XML 파싱 실패: {e} / {text[:200]}") from e
    if root.tag == "OpenAPI_ServiceResponse":
        msg = " / ".join((el.text or "").strip() for el in root.iter() if el.text and el.text.strip())
        raise RuntimeError(f"국토부 API 게이트웨이 오류: {msg[:300]}")
    code = _find_text(root, "./header/resultCode")
    msg = _find_text(root, "./header/resultMsg")
    if code not in ("000", "00", "0"):
        raise RuntimeError(f"국토부 API 오류: resultCode={code} resultMsg={msg}")
    return root


def parse_molit_xml(text: str, name_tag: str = "aptNm") -> list[Trade]:
    """국토부 실거래가 XML 파싱. 오류 봉투면 RuntimeError.

    name_tag: 단지명 태그 — 아파트 aptNm / 오피스텔 offiNm / 연립다세대 mhouseNm
    """
    root = molit_root(text)
    find_text = _find_text

    trades: list[Trade] = []
    for item in root.findall("./body/items/item"):
        name = find_text(item, name_tag)
        amount = clean_int(find_text(item, "dealAmount"))
        area = clean_float(find_text(item, "excluUseAr"))
        if not name or amount is None or not area:
            continue
        if find_text(item, "cdealType"):  # 해제(취소)된 거래는 제외
            continue
        trades.append(
            Trade(
                lawd_cd=find_text(item, "sggCd"),
                deal_ymd=find_text(item, "dealYear") + find_text(item, "dealMonth"),
                apt_name=name,
                umd_name=find_text(item, "umdNm"),
                amount_man=amount,
                area_sqm=area,
                build_year=clean_int(find_text(item, "buildYear")),
                deal_day="/".join(x for x in (find_text(item, "dealYear"), find_text(item, "dealMonth"), find_text(item, "dealDay")) if x),
            )
        )
    return trades


def _molit_gateway_reason(text: str) -> str:
    """오류 봉투에서 사유 코드·메시지를 짧게 추출(응답에 인증키 값은 없다)."""
    bits: list[str] = []
    try:
        root = ET.fromstring(text.strip())
    except ET.ParseError:
        return ""
    for el in root.iter():
        tag = el.tag.split("}")[-1]
        if tag in ("returnReasonCode", "returnAuthMsg", "errMsg") and (el.text or "").strip():
            v = el.text.strip()
            if v not in bits:
                bits.append(v)
    return " · ".join(bits)[:200]


def _molit_is_unavailable_error(msg: str, text: str) -> bool:
    """활용신청 전(미등록 키)·서비스 없음 응답인지 판별."""
    blob = (msg + " " + text[:400]).upper()
    return any(k in blob for k in (
        "SERVICE_KEY_IS_NOT_REGISTERED", "NO_OPENAPI_SERVICE", "NOT_REGISTERED", "UNREGISTERED",
        "RESULTCODE=30", "RESULTCODE=31", "RESULTCODE=99", "RETURNREASONCODE>30", "RETURNREASONCODE>31",
    ))


def _molit_request_url(
    service_key: str, url: str, lawd_cd: str, deal_ymd: str, page: int, name_tag: str = "aptNm"
) -> tuple[str, int]:
    params = {"LAWD_CD": lawd_cd, "DEAL_YMD": deal_ymd, "pageNo": page, "numOfRows": MOLIT_NUM_ROWS}
    status, text = http_get_status(url, params, service_key)
    if status in (401, 403):
        reason = _molit_gateway_reason(text) or f"HTTP {status}"
        raise MolitServiceUnavailable(f"HTTP {status} · {reason}")
    if status >= 400:
        raise RuntimeError(f"국토부 API HTTP {status}: {url.split('/')[-1]}")
    try:
        root = molit_root(text)
    except RuntimeError as e:
        if _molit_is_unavailable_error(str(e), text):
            raise MolitServiceUnavailable(str(e)) from e
        raise
    total = clean_int(root.findtext("./body/totalCount")) or 0
    return text, total


def _molit_request(
    service_key: str,
    lawd_cd: str,
    deal_ymd: str,
    page: int,
    name_tag: str = "aptNm",
    urls: tuple[str, ...] = MOLIT_URLS,
    kind: str = "아파트",
) -> tuple[str, int]:
    """한 유형의 실거래 요청. 서비스 미활용/게이트웨이 오류이면 같은 유형의 다음 엔드포인트로 폴백."""
    last_err: Exception | None = None
    while MOLIT_URL_STATE.get(kind, 0) < len(urls):
        idx = MOLIT_URL_STATE.get(kind, 0)
        url = urls[idx]
        try:
            return _molit_request_url(service_key, url, lawd_cd, deal_ymd, page, name_tag)
        except MolitServiceUnavailable as e:
            last_err = e
            if idx + 1 < len(urls):
                MOLIT_URL_STATE[kind] = idx + 1
                log(f"[molit] {kind} 엔드포인트 폴백 → {urls[idx + 1].split('/')[-1]} ({e})")
                continue
            raise
    raise last_err or MolitServiceUnavailable(f"{kind} 실거래 API 요청 실패")


def fetch_molit(
    service_key: str,
    lawd_codes: Iterable[str],
    months: int,
    name_tag: str = "aptNm",
    urls: tuple[str, ...] = MOLIT_URLS,
    kind: str = "아파트",
    cache: dict[str, Any] | None = None,
    refresh_cache: bool = False,
    reuse_current_cache: bool = False,
    cache_path: Path | None = None,
    cache_dirty: list[bool] | None = None,
    stats: dict[str, int] | None = None,
) -> list[Trade]:
    """지정한 시군구(법정동코드 앞 5자리)의 최근 months 개월 실거래를 수집.

    kind: '아파트' | '오피스텔' | '빌라' — 유형별로 알맞은 엔드포인트·단지명 태그를 쓴다.
    - cache(data/trades_cache.json)가 있으면 지난 달은 확정치로 캐시를 재사용하고 이번 달만 새로 조회한다.
    - 해당 서비스가 활용신청 전이면(403 등) MolitServiceUnavailable 을 던져 그 유형만 건너뛰게 한다.
    - 그 밖의 일시 오류(429·타임아웃 등)는 그 시군구·월만 건너뛰고, 캐시 값이 있으면 유지한 뒤 계속한다.
    """
    ymds = recent_trade_months(months)
    current_ymd = ymds[0]
    entries = cache.setdefault("entries", {}) if isinstance(cache, dict) else None
    st = stats if stats is not None else {}

    trades: list[Trade] = []
    for lawd in sorted(set(c for c in lawd_codes if c and len(c) == 5 and c.isdigit())):
        for ymd in ymds:
            key = f"{kind}:{lawd}:{ymd}"
            cached = entries.get(key) if entries is not None else None
            cached_rows = cached.get("trades") if isinstance(cached, dict) else None
            # 이번 달은 집계가 계속 갱신되므로 매번 새로 조회하고, 지난 달은 확정치로 캐시를 재사용한다
            # (reuse_current_cache=True 는 중단 후 이어서 실행할 때 이번 달 캐시까지 재사용하는 용도)
            current_ok = (ymd != current_ymd) or reuse_current_cache
            if cached_rows is not None and not refresh_cache and current_ok:
                got_cached = _trades_from_cache_rows(lawd, ymd, cached_rows)
                trades.extend(got_cached)
                st["cache_hits"] = st.get("cache_hits", 0) + 1
                log(f"[molit] {kind} lawd={lawd} ymd={ymd} 캐시 {len(got_cached)}건")
                continue
            time.sleep(0.15)
            try:
                text, total = _molit_request(service_key, lawd, ymd, 1, name_tag=name_tag, urls=urls, kind=kind)
                got = parse_molit_xml(text, name_tag)
                page = 2
                while total > len(got) and page <= MOLIT_MAX_PAGES:
                    text, _ = _molit_request(service_key, lawd, ymd, page, name_tag=name_tag, urls=urls, kind=kind)
                    more = parse_molit_xml(text, name_tag)
                    if not more:
                        break
                    got.extend(more)
                    page += 1
            except MolitServiceUnavailable:
                raise  # 활용신청 전·권한 없음 → 유형 전체 건너뛰기(main 에서 처리)
            except Exception as e:  # noqa: BLE001 — 한 시군구·월의 실패가 전체 수집을 막지 않게
                st["failed"] = st.get("failed", 0) + 1
                log(f"[molit] {kind} lawd={lawd} ymd={ymd} 조회 실패({type(e).__name__}) — 이 항목은 건너뜀")
                if cached_rows is not None:
                    got_cached = _trades_from_cache_rows(lawd, ymd, cached_rows)
                    trades.extend(got_cached)
                    st["stale_cache_used"] = st.get("stale_cache_used", 0) + 1
                    log(f"[molit] {kind} lawd={lawd} ymd={ymd} 기존 캐시 값 {len(got_cached)}건 유지")
                time.sleep(1.0)
                continue
            trades.extend(got)
            st["fetched"] = st.get("fetched", 0) + 1
            if entries is not None:
                entries[key] = {"trades": [trade_row(t) for t in got], "fetched_at": kst_iso()}
                if cache_dirty is not None:
                    cache_dirty[0] = True
                # 장시간 실행이 중단돼도 진행분을 잃지 않게 8건마다 캐시를 중간 저장한다
                if cache_path is not None and st.get("fetched", 0) % 8 == 0:
                    save_trades_cache(cache_path, cache)
            log(f"[molit] {kind} lawd={lawd} ymd={ymd} 건수={len(got)}")
    return trades


# ──────────────────────────────────────────────────────────────────────────
# 지오코딩 (주소 → lat/lng, 무료 · 키 불필요)
# ──────────────────────────────────────────────────────────────────────────
ADMIN_PREFIX_FIXES = {
    "강원도": "강원특별자치도",
    "전라북도": "전북특별자치도",
    "제주도": "제주특별자치도",
}
JIBUN_RE = re.compile(r"^(?:산\s?)?\d+(?:-\d+)?$")


def normalize_geo_addr(addr: str, region: str = "") -> str:
    """온비드 주소 문자열을 지오코딩 질의용으로 정리. 전남광주통합특별시 → 광주광역시/전라남도."""
    a = re.sub(r"\s+", " ", str(addr or "")).strip()
    if not a:
        return ""
    toks = a.split(" ")
    first = toks[0]
    if first.startswith("전남광주통합") or first.startswith("전남광주"):
        if region in ("광주광역시", "전라남도"):
            toks[0] = region
        else:
            toks[0] = "광주광역시" if (len(toks) > 1 and toks[1].endswith("구")) else "전라남도"
    elif first in ADMIN_PREFIX_FIXES:
        toks[0] = ADMIN_PREFIX_FIXES[first]
    return " ".join(t for t in toks if t)


def split_addr_parts(norm_addr: str) -> tuple[str, str, str]:
    """(시·도, 시군구, 읍면동·리) 분리."""
    toks = [t for t in str(norm_addr or "").split(" ") if t]
    if not toks:
        return "", "", ""
    if len(toks) == 1:
        return toks[0], "", ""
    province = toks[0]
    rest = toks[1:]
    dong = rest[-1] if rest else ""
    mid = rest[:-1]
    if len(mid) >= 2 and mid[0].endswith("시") and mid[1].endswith("구"):
        sigungu = f"{mid[0]} {mid[1]}"
    elif mid:
        sigungu = mid[0]
    else:
        sigungu = ""
    return province, sigungu, dong


def extract_jibun(title: str, dong: str) -> str:
    """물건명에서 지번(숫자 또는 '산 12-3')을 추출. 동·리 이름 뒤의 첫 지번 토큰을 쓴다."""
    toks = re.split(r"\s+", str(title or "").strip())
    start = 0
    if dong:
        for i, t in enumerate(toks):
            if t.strip(",") == dong:
                start = i + 1
                break
    for t in toks[start:start + 3]:
        cand = t.strip(",()")
        if JIBUN_RE.match(cand):
            return cand.replace(" ", "")
    return ""


def build_geocode_candidates(item: dict[str, Any]) -> tuple[list[dict[str, Any]], str]:
    """물건 하나에 대한 단계적 지오코딩 질의 후보 목록.

    1) 도로명/지번 주소({시도} {시군구} {읍면동} {번지}) → 2) 읍면동(리면 상위 읍면도 시도)
    → 3) 시군구 → 4) 시·도 대표 좌표. candidate['level'] 은 VWorld/Kakao 처럼
    결과 정밀도를 스스로 구분하지 않는 제공자의 폴백 등급이다.

    반환: (candidates, province)
    """
    region = str(item.get("region") or "").strip()
    norm_addr = normalize_geo_addr(item.get("addr") or "", region)
    province, sigungu, dong = split_addr_parts(norm_addr)
    jibun = extract_jibun(item.get("title") or "", dong)
    cands: list[dict[str, Any]] = []
    seen: set[str] = set()

    def add(query: str, min_rank: int, level: int, kind: str, check: str = "") -> None:
        q = re.sub(r"\s+", " ", query).strip()
        if not q or q in seen:
            return
        seen.add(q)
        cands.append({"query": q, "min_rank": min_rank, "level": level, "kind": kind, "check": check})

    road = str(item.get("roadAddr") or "").strip()
    if road:
        add(road if (not region or road.startswith(region)) else f"{region} {road}", 3, 4, "road", "")
    if norm_addr and dong and jibun:
        add(f"{norm_addr} {jibun}", 3, 4, "parcel", dong)
    if norm_addr:
        add(norm_addr, 3, 3, "parcel", dong)
    if norm_addr and dong.endswith("리") and len(norm_addr.split(" ")) >= 3:
        parent = " ".join(norm_addr.split(" ")[:-1])
        add(parent, 3, 3, "parcel", parent.split(" ")[-1])
    if province and sigungu:
        add(f"{province} {sigungu}", 2, 2, "parcel", sigungu.split(" ")[0])
    return cands, province


def nominatim_precision(result: dict[str, Any]) -> str:
    """Nominatim 결과의 행정 단계를 coordBasis 로. 건물·주소 단위만 address."""
    at = str(result.get("addresstype") or "").lower()
    if at in NOMINATIM_ADDRESS_TYPES:
        return "address"
    if at in NOMINATIM_DONG_TYPES:
        return "dong"
    if at in NOMINATIM_SIGUNGU_TYPES:
        return "sigungu"
    if at in NOMINATIM_PROVINCE_TYPES:
        return "province"
    cat = str(result.get("category") or "").lower()
    typ = str(result.get("type") or "").lower()
    if cat in ("building", "amenity", "shop", "tourism", "office", "highway") or typ in ("house", "apartments", "building"):
        return "address"
    return "dong"


def _get_json(url: str, headers: dict[str, str], timeout: int = 20) -> Any:
    req = urllib.request.Request(url, headers=headers)
    ctx = _ssl_context()
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as res:
        return json.loads(res.read().decode("utf-8", "replace"))


_NOMINATIM_LAST_CALL = [0.0]


def _nominatim_lookup(query: str, timeout: int = 20, min_interval: float = NOMINATIM_MIN_INTERVAL) -> dict[str, Any] | None:
    """OSM Nominatim 검색 1건. 1 req/sec 이하로 간격을 지켜 호출한다."""
    wait = min_interval - (time.monotonic() - _NOMINATIM_LAST_CALL[0])
    if wait > 0:
        time.sleep(wait)
    _NOMINATIM_LAST_CALL[0] = time.monotonic()
    params = {
        "q": query, "format": "jsonv2", "limit": 1, "countrycodes": "kr",
        "accept-language": "ko", "addressdetails": 1,
    }
    url = NOMINATIM_URL + "?" + urllib.parse.urlencode(params)
    data = _get_json(url, {"User-Agent": NOMINATIM_USER_AGENT, "Accept": "application/json"}, timeout=timeout)
    if not isinstance(data, list) or not data:
        return None
    r = data[0] if isinstance(data[0], dict) else {}
    lat, lng = clean_float(r.get("lat")), clean_float(r.get("lon"))
    if lat is None or lng is None:
        return None
    return {
        "lat": round(lat, 6), "lng": round(lng, 6),
        "precision": nominatim_precision(r),
        "display_name": str(r.get("display_name") or "")[:200],
        "addresstype": str(r.get("addresstype") or r.get("type") or ""),
    }


def _vworld_lookup(query: str, kind: str, key: str, timeout: int = 20) -> dict[str, Any] | None:
    params = {
        "service": "address", "request": "getcoord", "version": "2.0", "crs": "epsg:4326",
        "type": "road" if kind == "road" else "parcel", "address": query, "format": "json", "key": key,
    }
    # key 가 URL 에 포함되므로 요청 URL 은 로그에 남기지 않는다.
    data = _get_json(VWORLD_URL + "?" + urllib.parse.urlencode(params), {"Accept": "application/json"}, timeout=timeout)
    resp = (data or {}).get("response") or {}
    if resp.get("status") != "OK":
        return None
    point = (resp.get("result") or {}).get("point") or {}
    lng, lat = clean_float(point.get("x")), clean_float(point.get("y"))
    if lat is None or lng is None:
        return None
    return {
        "lat": round(lat, 6), "lng": round(lng, 6),
        "precision": None,  # 호출자가 질의 단계(level)로 채운다
        "display_name": str((resp.get("result") or {}).get("text") or "")[:200],
        "addresstype": "vworld",
    }


def _kakao_lookup(query: str, key: str, timeout: int = 20) -> dict[str, Any] | None:
    url = KAKAO_ADDR_URL + "?" + urllib.parse.urlencode({"query": query, "size": 1})
    data = _get_json(url, {"Authorization": "KakaoAK " + key, "Accept": "application/json"}, timeout=timeout)
    docs = (data or {}).get("documents") or []
    if not docs or not isinstance(docs[0], dict):
        return None
    d0 = docs[0]
    lat, lng = clean_float(d0.get("y")), clean_float(d0.get("x"))
    if lat is None or lng is None:
        return None
    atype = str(d0.get("address_type") or "")
    addr_obj = d0.get("address") or {}
    if "ADDR" in atype:
        precision = "address"
    elif addr_obj.get("region_3depth_name"):
        precision = "dong"
    elif addr_obj.get("region_2depth_name"):
        precision = "sigungu"
    else:
        precision = "province"
    return {
        "lat": round(lat, 6), "lng": round(lng, 6), "precision": precision,
        "display_name": str(d0.get("address_name") or "")[:200],
        "addresstype": atype,
    }


def detect_geocode_provider() -> str:
    if (os.environ.get("KAKAO_REST_API_KEY") or "").strip():
        return "kakao"
    if (os.environ.get("VWORLD_API_KEY") or os.environ.get("VWROLD_API_KEY") or "").strip():
        return "vworld"
    return "nominatim"


def geocode_lookup(provider: str, query: str, kind: str, level: int) -> tuple[dict[str, Any] | None, bool]:
    """(result, request_failed). 네트워크·서버 오류는 request_failed=True (캐시하지 않음)."""
    try:
        if provider == "vworld":
            key = (os.environ.get("VWORLD_API_KEY") or os.environ.get("VWROLD_API_KEY") or "").strip()
            res = _vworld_lookup(query, kind, key)
            if res is not None and not res.get("precision"):
                res["precision"] = {4: "address", 3: "dong", 2: "sigungu"}.get(level, "dong")
            return res, False
        if provider == "kakao":
            key = (os.environ.get("KAKAO_REST_API_KEY") or "").strip()
            res = _kakao_lookup(query, key)
            if res is not None and res.get("precision") == "address" and level < 4:
                res["precision"] = {3: "dong", 2: "sigungu"}.get(level, res["precision"])
            return res, False
        return _nominatim_lookup(query), False
    except Exception as e:  # noqa: BLE001 — 키가 들어간 URL 조각은 절대 출력하지 않는다.
        log(f"[geocode] {provider} 요청 실패({type(e).__name__}) — 다음 질의/폴백으로 넘어갑니다")
        return None, True


def load_geocode_cache(path: Path = DEFAULT_GEOCODE_CACHE) -> dict[str, Any]:
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"version": 1, "entries": {}}
    if not isinstance(doc, dict) or not isinstance(doc.get("entries"), dict):
        return {"version": 1, "entries": {}}
    return doc


def save_geocode_cache(path: Path, cache: dict[str, Any]) -> None:
    entries = cache.get("entries") or {}
    doc = {
        "version": 1,
        "updated_at": kst_iso(),
        "note": "지오코딩 질의문과 좌표 결과 캐시입니다. 인증키 값은 포함되지 않습니다. " + GEOCODE_ATTRIBUTION["nominatim"],
        "providers": sorted({str(k).split(":", 1)[0] for k in entries}),
        "entries": {k: entries[k] for k in sorted(entries)},
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def geocode_item(
    item: dict[str, Any], cache: dict[str, Any], provider: str, refresh: bool = False, dirty: list[bool] | None = None
) -> dict[str, Any] | None:
    """물건 하나를 단계적 폴백으로 지오코딩. 반환 {lat,lng,coordBasis} 또는 None."""
    region = str(item.get("region") or "").strip()
    cands, _province = build_geocode_candidates(item)
    for cand in cands:
        key = f"{provider}:{cand['query']}"
        ent = cache["entries"].get(key)
        if ent is None or refresh:
            res, failed = geocode_lookup(provider, cand["query"], cand["kind"], cand["level"])
            if failed:
                continue
            ent = {"status": "miss"} if res is None else {"status": "ok", **res}
            cache["entries"][key] = ent
            if dirty is not None:
                dirty[0] = True
        if not isinstance(ent, dict) or ent.get("status") != "ok":
            continue
        precision = str(ent.get("precision") or "dong")
        # 질의 단계보다 정교한 결과가 나와도(예: 동 이름 질의에 POI·행정복지센터가 잡힘)
        # 그 이상으로 채택하지 않는다. 주소 단위는 지번/도로명 질의(level 4)에서만 인정.
        level_basis = {4: "address", 3: "dong", 2: "sigungu", 1: "province"}.get(int(cand.get("level") or 3), "dong")
        if GEOCODE_RANK.get(precision, 0) > GEOCODE_RANK.get(level_basis, 0):
            precision = level_basis
        if GEOCODE_RANK.get(precision, 0) < cand["min_rank"]:
            continue
        check = str(cand.get("check") or "")
        disp = str(ent.get("display_name") or "")
        if check:
            # 엉뚱한 동명이인·다른 동 POI 방지: 요청한 이름이 결과 표시명에 있어야 채택한다.
            if precision in ("dong", "address") and check not in disp:
                continue
            if precision == "sigungu" and check[:2] not in disp:
                continue
        lat, lng = clean_float(ent.get("lat")), clean_float(ent.get("lng"))
        if lat is None or lng is None:
            continue
        return {"lat": round(lat, 6), "lng": round(lng, 6), "coordBasis": precision}
    center = PROVINCE_CENTERS.get(region)
    if center is not None:
        return {"lat": center[0], "lng": center[1], "coordBasis": "province"}
    return None


def geocode_items(
    items: list[dict[str, Any]],
    cache_path: Path = DEFAULT_GEOCODE_CACHE,
    provider: str | None = None,
    refresh: bool = False,
    save: bool = True,
    on_progress: Any = None,
) -> dict[str, Any]:
    """items 를 제자리에서 지오코딩하고 요약(counts)을 돌려준다."""
    provider = provider or detect_geocode_provider()
    cache = load_geocode_cache(cache_path)
    before = len(cache["entries"])
    dirty = [False]
    breakdown = {k: 0 for k in ("address", "dong", "sigungu", "province")}
    geocoded = 0
    total = len(items)
    for i, it in enumerate(items):
        res = geocode_item(it, cache, provider, refresh=refresh, dirty=dirty)
        if res is None:
            it["lat"], it["lng"], it["coordBasis"] = None, None, None
        else:
            it["lat"], it["lng"], it["coordBasis"] = res["lat"], res["lng"], res["coordBasis"]
            geocoded += 1
            breakdown[res["coordBasis"]] = breakdown.get(res["coordBasis"], 0) + 1
        if on_progress and ((i + 1) % 50 == 0 or i + 1 == total):
            on_progress(i + 1, total, geocoded, len(cache["entries"]) - before)
        # 장시간 지오코딩 중단에 대비해 50건마다 중간 저장한다
        if save and dirty[0] and ((i + 1) % 50 == 0 or i + 1 == total):
            save_geocode_cache(cache_path, cache)
    if save and dirty[0]:
        save_geocode_cache(cache_path, cache)
    return {
        "geocoded": geocoded,
        "total": len(items),
        "breakdown": breakdown,
        "provider": provider,
        "queries_added": max(0, len(cache["entries"]) - before),
        "cache_path": str(cache_path),
    }


PROVIDER_LABELS = {"nominatim": "OpenStreetMap Nominatim", "vworld": "VWorld", "kakao": "Kakao 주소검색"}


def apply_geocode_meta(doc: dict[str, Any], summary: dict[str, Any]) -> None:
    meta = doc.setdefault("meta", {})
    meta["geocoded_count"] = summary["geocoded"]
    meta["geocoded_breakdown"] = summary["breakdown"]
    meta["geocode_source"] = summary["provider"]
    meta["geocode_attribution"] = GEOCODE_ATTRIBUTION.get(summary["provider"], "")
    srcs = list(meta.get("sources") or [])
    tag = f"geocode:{summary['provider']}"
    if tag not in srcs:
        srcs.append(tag)
    meta["sources"] = srcs
    note = str(meta.get("source_note") or "")
    if "coordBasis" not in note:
        label = PROVIDER_LABELS.get(summary["provider"], summary["provider"])
        coord_note = (
            f"좌표는 지번 주소를 {label} 지오코딩으로 부여({summary['geocoded']}/{summary['total']}건, "
            "지번이 읍면동 중심으로 해석될 수 있어 coordBasis에 해석 기준을 기록)."
        )
        note = note.replace("좌표 미제공으로 km 반경 필터는 도·전국 필터를 사용.", coord_note)
        note = note.replace("좌표 미제공.", coord_note)
        if "coordBasis" not in note:
            note = (note + " " + coord_note).strip()
        meta["source_note"] = note


# ──────────────────────────────────────────────────────────────────────────
# 정규화·매칭
# ──────────────────────────────────────────────────────────────────────────
def _norm_name(s: str) -> str:
    return re.sub(r"[\s()\[\]·.,\-_/]", "", s or "").lower()


def classify_type(cls_mcls_nm: str, cls_scls_nm: str, title: str) -> str:
    blob = f"{cls_mcls_nm} {cls_scls_nm} {title}"
    # 아파트 단지 내 상가·근린생활시설 호실은 주거가 아니므로 제외
    if any(k in blob for k in ("상가", "근린생활", "근생")):
        return "기타"
    if "아파트" in blob:
        return "아파트"
    if "오피스텔" in blob:
        return "오피스텔"
    if any(k in blob for k in ("빌라", "연립", "다세대", "주택")):
        return "빌라"
    return "기타"


def region_of(sdnm: str, sggnm: str = "") -> str | None:
    s = (sdnm or "").strip()
    if s in REGION_ALIASES:
        return REGION_ALIASES[s]
    # 2026년 통합 명칭: 구 단위(광주 5개 자치구)는 광주광역시, 나머지 시·군은 전라남도
    if "전남광주" in s:
        return "광주광역시" if str(sggnm or "").strip().endswith("구") else "전라남도"
    for k, v in REGION_ALIASES.items():
        if s.startswith(k[:2]) and len(k) >= 2:
            return v
    return None


def parse_bid_end(v: Any) -> dt.datetime | None:
    s = str(v or "").strip()
    if len(s) < 12 or s.startswith("2999"):
        return None
    try:
        return dt.datetime.strptime(s[:12], "%Y%m%d%H%M").replace(tzinfo=KST)
    except ValueError:
        return None


@dataclass
class OnbidNorm:
    id: str
    title: str
    addr: str
    region: str | None
    sgg_code: str | None
    type: str
    appraisal_man: int | None
    min_bid_man: int | None
    bid_end: dt.datetime | None
    fails: int
    area_sqm: float | None
    court: str
    case_no: str
    source_url: str | None
    price_ratio: float | None
    thumb: str | None = None
    mcls_nm: str = ""
    scls_nm: str = ""
    stat_cd: str = ""
    mdfcn_dt: str | None = None  # 온비드 수정일시 YYYYMMDDHHMMSS
    raw: dict[str, Any] = field(default_factory=dict)
    # 같은 물건(caseNo)의 예정 입찰 회차들(bidDate 오름차순) — 대표 1건에만 채워진다
    schedule_group: list["OnbidNorm"] = field(default_factory=list)


def normalize_onbid(raw: dict[str, Any]) -> OnbidNorm | None:
    cltr_mng_no = str(raw.get("cltrMngNo") or "").strip()
    pbct_cdtn_no = str(raw.get("pbctCdtnNo") or "").strip()
    if not cltr_mng_no:
        return None
    title = re.sub(r"\s+", " ", str(raw.get("onbidCltrNm") or "")).strip() or "이름 없는 공매 물건"
    sdnm = str(raw.get("lctnSdnm") or "").strip()
    sggnm = str(raw.get("lctnSggnm") or "").strip()
    emd = str(raw.get("lctnEmdNm") or "").strip()
    cls_mcls = str(raw.get("cltrUsgMclsCtgrNm") or "")
    cls_scls = str(raw.get("cltrUsgSclsCtgrNm") or "")

    pnu = str(raw.get("ltnoPnu") or raw.get("rdnmPnu") or "").strip()
    sgg_code = pnu[:5] if len(pnu) >= 5 and pnu[:5].isdigit() else None

    apsl_won = clean_int(raw.get("apslEvlAmt"))
    min_won = clean_int(raw.get("lowstBidPrcIndctCont"))
    appraisal_man = int(round(apsl_won / 10000)) if apsl_won else None
    min_bid_man = int(round(min_won / 10000)) if min_won else None
    # 최저가/감정가 비율은 화면·과유찰 판정에 쓰는 만원 단위 정수(minBid/appraisal) 기준으로 맞춘다
    if min_bid_man and appraisal_man:
        price_ratio = min_bid_man / appraisal_man
    elif min_won and apsl_won:
        price_ratio = min_won / apsl_won
    else:
        price_ratio = None

    ids = {k: str(raw.get(k) or "").strip() for k in ("onbidCltrno", "onbidPbancNo", "pbctNo", "pbctCdtnNo")}
    source_url = ONBID_DETAIL_URL.format(**ids) if all(ids.values()) else None

    slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", f"{cltr_mng_no}-{pbct_cdtn_no}").strip("-")
    return OnbidNorm(
        id=f"onbid-{slug}",
        title=title,
        addr=" ".join(x for x in (sdnm, sggnm, emd) if x) or title,
        region=region_of(sdnm, sggnm),
        sgg_code=sgg_code,
        type=classify_type(cls_mcls, cls_scls, title),
        appraisal_man=appraisal_man,
        min_bid_man=min_bid_man,
        bid_end=parse_bid_end(raw.get("cltrBidEndDt")),
        fails=clean_int(raw.get("usbdNft")) or 0,
        area_sqm=clean_float(raw.get("bldSqms")),
        court=f"온비드 공매 · {str(raw.get('orgNm') or '한국자산관리공사').strip()}",
        case_no=cltr_mng_no,
        source_url=source_url,
        price_ratio=price_ratio,
        thumb=clean_thumb_url(raw.get("thnlImgUrlAdr")),
        mcls_nm=cls_mcls,
        scls_nm=cls_scls,
        stat_cd=str(raw.get("pbctStatCd") or "").strip(),
        mdfcn_dt=clean_mdfcn_dt(raw.get("mdfcnDt")),
        raw=raw,
    )


def case_group_key(ob: OnbidNorm) -> str:
    """같은 물건의 여러 회차 행을 하나로 묶는 키 — caseNo(물건관리번호) 우선, 비어 있을 때만 정규화 제목으로 폴백."""
    case_no = (ob.case_no or "").strip()
    if case_no:
        return f"case:{case_no}"
    return "title:" + re.sub(r"\s+", " ", ob.title or "").strip().lower()


def _round_order_key(ob: OnbidNorm) -> tuple[float, int, str]:
    """같은 caseNo 회차의 정렬·대표 선정 공통 키 — bidDate 오름차순, 동률이면 minBid 오름차순, 그다음 id 오름차순.

    pick_group_representative(대표 = min 키)와 build_record의 schedules 정렬이 같은 키를 쓰므로
    항상 schedules[0]이 대표 회차와 일치한다(bidDate가 같은 회차가 둘 이상이어도 어긋나지 않는다).
    """
    ts = ob.bid_end.timestamp() if ob.bid_end else float("inf")
    bid = ob.min_bid_man if ob.min_bid_man is not None else 10**12
    return (ts, bid, ob.id)


def pick_group_representative(members: list[tuple[OnbidNorm, dict[str, Any]]]) -> tuple[OnbidNorm, dict[str, Any]]:
    """회차 그룹의 대표 1건 — bidDate(입찰일)가 가장 빠른 회차.

    동률이면 minBid가 가장 낮은 회차, 그래도 같으면 id 오름차순으로 결정적으로 고른다.
    build_record의 schedules(bidDate 오름차순, 동률이면 minBid·id 순)에서 schedules[0]이 이 대표 회차와 일치한다.
    """
    return min(members, key=lambda m: _round_order_key(m[0]))


@dataclass
class ComplexStats:
    median_per_sqm: float
    median_area_sqm: float
    monthly_count: float
    build_year: int | None


@dataclass
class TradeIndex:
    by_complex: dict[tuple[str, str], ComplexStats]
    apt_names: dict[str, set[str]]  # lawd_cd -> 정규화 단지명 집합
    by_sgg: dict[str, float]  # lawd_cd -> 중위 ㎡당가(만원)


def _group_by(items: Iterable[Any], keyfn) -> dict[Any, list[Any]]:
    out: dict[Any, list[Any]] = {}
    for it in items:
        out.setdefault(keyfn(it), []).append(it)
    return out


def build_trade_index(trades: list[Trade], months: int) -> TradeIndex:
    grouped: dict[tuple[str, str], list[Trade]] = {}
    names: dict[str, set[str]] = {}
    for t in trades:
        lawd = t.lawd_cd[:5]
        key = (lawd, _norm_name(t.apt_name))
        grouped.setdefault(key, []).append(t)
        names.setdefault(lawd, set()).add(_norm_name(t.apt_name))

    by_complex: dict[tuple[str, str], ComplexStats] = {}
    for key, ts in grouped.items():
        per_sqm = [t.amount_man / t.area_sqm for t in ts if t.area_sqm > 0]
        if not per_sqm:
            continue
        years = [t.build_year for t in ts if t.build_year]
        by_complex[key] = ComplexStats(
            median_per_sqm=median(per_sqm),
            median_area_sqm=median([t.area_sqm for t in ts]),
            monthly_count=round(len(ts) / max(months, 1), 1),
            build_year=int(median(years)) if years else None,
        )

    by_sgg: dict[str, float] = {}
    for lawd, ts in _group_by(trades, lambda t: t.lawd_cd[:5]).items():
        per_sqm = [t.amount_man / t.area_sqm for t in ts if t.area_sqm > 0]
        if per_sqm:
            by_sgg[lawd] = median(per_sqm)

    return TradeIndex(by_complex=by_complex, apt_names=names, by_sgg=by_sgg)


def match_complex(onbid: OnbidNorm, index: TradeIndex) -> ComplexStats | None:
    """온비드 물건명에서 단지명을 찾아 실거래 단지 통계를 매칭. 가장 긴 단지명 우선."""
    if not onbid.sgg_code:
        return None
    names = index.apt_names.get(onbid.sgg_code)
    if not names:
        return None
    title_norm = _norm_name(onbid.title)
    candidates = [n for n in names if len(n) >= 2 and n in title_norm]
    if not candidates:
        return None
    best = max(candidates, key=len)
    return index.by_complex.get((onbid.sgg_code, best))


def _ratio_note(ob: OnbidNorm) -> str:
    return f"감정가 대비 최저가 {ob.price_ratio:.0%}" if ob.price_ratio is not None else "감정가 대비 최저가 —"


def _trade_source_label(asset_kind: str) -> str:
    return str(MOLIT_TRADE_SOURCES.get(asset_kind, {}).get("label") or "아파트")


def build_record(
    ob: OnbidNorm,
    stats: ComplexStats | None,
    today: dt.date,
    months: int,
    molit_linked: bool,
    trade_linked: bool | None = None,
) -> tuple[dict[str, Any] | None, str]:
    """(item, skip_reason). skip_reason: '' 이면 정상 생성.

    trade_linked: 이 물건 유형의 국토부 실거래 API를 실제로 조회했는지(미활용 유형이면 False).
    """
    if ob.appraisal_man is None or ob.min_bid_man is None:
        return None, "no_price"
    if ob.bid_end is None:
        return None, "period"
    dday = (ob.bid_end.date() - today).days
    if dday < 0 or dday > 60:
        return None, "period"

    # 같은 물건(caseNo)의 예정 회차 전체 — 대표 1건에 schedules 로 붙인다(bidDate 오름차순, round는 1부터)
    group = [g for g in (ob.schedule_group or []) if g.bid_end is not None]
    if not any(g.id == ob.id for g in group):
        group.append(ob)
    group.sort(key=_round_order_key)
    schedules: list[dict[str, Any]] = []
    for idx, g in enumerate(group, start=1):
        schedules.append({
            "id": g.id,
            "bidDate": g.bid_end.isoformat() if g.bid_end else None,
            "dday": (g.bid_end.date() - today).days if g.bid_end else None,
            "minBid": g.min_bid_man,
            "round": idx,
        })

    market: int | None = None
    vol: float | None = None
    market_basis = "appraisal"
    year = None
    if stats is not None:
        area = ob.area_sqm or stats.median_area_sqm
        if area and stats.median_per_sqm > 0:
            market = int(round(stats.median_per_sqm * area))
            vol = stats.monthly_count
            market_basis = "trades"
            year = stats.build_year

    label = _trade_source_label(ob.type)
    if trade_linked is None:
        trade_linked = bool(molit_linked)
    if market_basis == "trades":
        tail = f"시세는 국토부 {label} 실거래(단지명 매칭, 최근 {months}개월 중위 ㎡당가 × 건물면적 {ob.area_sqm or stats.median_area_sqm:.1f}㎡) 추정"
    elif not molit_linked:
        tail = "국토부 실거래가 연결 대기 중(감정가 기준)"
    elif not trade_linked:
        tail = f"국토부 {label} 실거래 미조회(감정가 기준)"
    else:
        tail = f"국토부 {label} 실거래 시세·거래량 미확인(감정가 기준)"

    note = f"온비드 공매 · {_ratio_note(ob)} · 유찰 {ob.fails}회 · {tail} · 권리관계·점유는 원문 공고문·현황조사서로 확인 필요"

    # 그룹(회차들) 기준: 하나라도 오늘 신규·갱신이면 true, mdfcnDt는 가장 최신 값
    today_str = today_kst_str(today)
    is_new_today = any(bool(g.mdfcn_dt and g.mdfcn_dt[:8] == today_str) for g in group)
    mdfcn_values = [g.mdfcn_dt for g in group if g.mdfcn_dt]
    mdfcn_dt = max(mdfcn_values) if mdfcn_values else ob.mdfcn_dt
    # 건축물대장 조회 키(PNU 19자리) — ltnoPnu 우선, 없으면 주소·지번에서 유도. enrich_buildings가 _parcel을 뺀다.
    parcel = parcel_from_raw(ob.raw, ob.title)
    return {
        "id": ob.id,
        "region": ob.region,
        "court": ob.court,
        "caseNo": ob.case_no,
        "title": ob.title,
        "addr": ob.addr,
        "type": ob.type,
        "pnu": parcel["pnu"] if parcel else None,
        "_parcel": parcel,
        "_loc": {
            "sdnm": str(ob.raw.get("lctnSdnm") or "").strip(),
            "sggnm": str(ob.raw.get("lctnSggnm") or "").strip(),
            "emd": str(ob.raw.get("lctnEmdNm") or "").strip(),
        },
        "mdfcnDt": mdfcn_dt,             # 온비드 공고 수정일시(YYYYMMDDHHMMSS) — '오늘 신규·갱신' 판단 기준(그룹 최신)
        "updatedDate": mdfcn_iso(mdfcn_dt),
        "isNewToday": is_new_today,       # 그룹 내 회차 중 하나라도 오늘 신규·갱신이면 true
        "schedules": schedules,           # 예정 공매 차수(입찰일 오름차순) — 대표 = 가장 빠른 입찰 회차(schedules[0])
        "lat": None,  # 온비드 목록 API는 좌표 미제공 → 지오코딩 모듈이 채운다
        "lng": None,
        "coordBasis": None,  # address / dong / sigungu / province (지오코딩 해석 기준)
        "appraisal": ob.appraisal_man,
        "minBid": ob.min_bid_man,
        "market": market,
        "marketBasis": market_basis,  # trades = 실거래 추정, appraisal = 감정가 기준 대체 표시
        "estBidRatio": ASSUMPTIONS["est_bid_ratio"],
        "fails": ob.fails,
        "vol": vol,
        "dday": dday,
        "bidDate": ob.bid_end.isoformat(),  # 매각기일·입찰마감 (KST, +09:00)
        "rights": ASSUMPTIONS["rights_status"],
        "assumed": ASSUMPTIONS["assumed_rights_man"],
        "repair": ASSUMPTIONS["repair_cost_man"],
        "eviction": ASSUMPTIONS["eviction_cost_man"],
        "note": note,
        "year": year,
        "units": None,
        "sourceUrl": ob.source_url,
        "thumb": ob.thumb,
    }, ""


# 유형별 채택 배분 — 아파트 우선(최대 40%), 나머지는 가용 물건 수 비율대로
TYPE_QUOTA_APT_SHARE = 0.40
RESIDENTIAL_TYPE_ORDER = ("아파트", "오피스텔", "빌라")


def default_type_quotas(max_items: int, avail: dict[str, int]) -> dict[str, int]:
    """총 상한을 유형별로 배분한다. 아파트를 우선(최대 40%)하되 가용 물건이 부족하면 남는 몫을 나눈다."""
    av = {t: max(0, int(avail.get(t, 0))) for t in RESIDENTIAL_TYPE_ORDER}
    if max_items <= 0:
        return dict(av)
    apt_goal = min(av["아파트"], int(round(max_items * TYPE_QUOTA_APT_SHARE)))
    rest = max(0, max_items - apt_goal)
    others = [t for t in RESIDENTIAL_TYPE_ORDER if t != "아파트"]
    other_avail = sum(av[t] for t in others)
    quotas = {"아파트": apt_goal}
    if rest <= 0 or other_avail <= 0:
        for t in others:
            quotas[t] = 0
        return quotas
    for t in others:
        quotas[t] = min(av[t], int(round(rest * av[t] / other_avail)))
    # 반올림 오차는 가용 물건이 더 많은 유형에서 흡수한다
    order = sorted(others, key=lambda t: (-av[t], t))
    for t in order:
        if sum(quotas.values()) >= max_items:
            break
        if av[t] > quotas[t]:
            quotas[t] += 1
    for t in order:
        if sum(quotas.values()) <= max_items:
            break
        if quotas[t] > 0:
            quotas[t] -= 1
    return quotas


def pick_candidates(
    raws: list[dict[str, Any]],
    today: dt.date,
    max_items: int,
    max_per_region: int,
    stats: dict[str, Any] | None = None,
    type_quotas: dict[str, int] | None = None,
) -> list[tuple[OnbidNorm, dict[str, Any]]]:
    """시세 조회 전에 물건 후보를 추린다.

    - 지분물건(alcYn=Y)·마감·기간 밖·가격 결측·상가/토지 등 비주거(아파트·오피스텔·빌라 외)는 제외.
    - 과유찰(유찰 6회 이상 또는 최저가/감정가 30% 미만)은 선정 전에 먼저 제외한다.
    - 유형 쿼터 안에서 감정가 대비 최저가율이 낮은 순으로 시·도를 번갈아 가며(라운드로빈) 뽑아
      전국 분산을 확보한다. max_per_region=0 이면 시·도별 상한 없음(라운드로빈 분산은 유지).
    """
    st: dict[str, Any] = stats if stats is not None else {}
    for k in (
        "skipped_equity", "skipped_not_residential", "skipped_closed_stat", "skipped_no_price",
        "skipped_period", "skipped_overfail",
    ):
        st.setdefault(k, 0)

    def dday_of(ob: OnbidNorm) -> int | None:
        if ob.bid_end is None:
            return None
        d = (ob.bid_end.date() - today).days
        return d if 0 <= d <= 60 else None

    # 필터를 통과한 후보 행 (물건, 원본) — 이후 caseNo 단위로 묶어 대표 1건만 남긴다
    rows: list[tuple[OnbidNorm, dict[str, Any]]] = []
    today_str = today_kst_str(today)
    for raw in raws:
        if str(raw.get("alcYn") or "").strip().upper() == "Y":  # 지분물건 제외
            st["skipped_equity"] += 1
            continue
        ob = normalize_onbid(raw)
        if ob is None:
            continue
        if ob.stat_cd and ob.stat_cd not in ONBID_BID_STATS:
            st["skipped_closed_stat"] += 1
            continue
        if ob.type not in RESIDENTIAL_TYPES:  # 아파트·오피스텔·빌라만 채택(상가·토지·기타 주거용 제외)
            st["skipped_not_residential"] += 1
            continue
        if ob.appraisal_man is None or ob.min_bid_man is None:
            st["skipped_no_price"] += 1
            continue
        d = dday_of(ob)
        if d is None:
            st["skipped_period"] += 1
            continue
        if is_overfail_values(ob.fails, ob.price_ratio):  # 과유찰·초저가 선필터
            st["skipped_overfail"] += 1
            continue
        rows.append((ob, raw))

    # 중복 회차 제거: 같은 물건(caseNo)의 1차~N차 예정 입찰 회차를 하나로 묶는다(caseNo가 비면 정규화 제목으로 폴백).
    # 상위 max_items 슬라이싱(쿼터·라운드로빈) 전에 묶어 회차가 자리를 차지하지 않게 한다.
    by_case: dict[str, list[tuple[OnbidNorm, dict[str, Any]]]] = {}
    for ob, raw in rows:
        by_case.setdefault(case_group_key(ob), []).append((ob, raw))

    # (정렬키, 물건, 원본) — 정렬키: (오늘 갱신 우선, 최저가/감정가 비율 낮은 순, 매각기일 임박 순)
    eligible: dict[str, dict[str, list[tuple[tuple[int, float, int], OnbidNorm, dict[str, Any]]]]] = {}
    for members in by_case.values():
        rep_ob, rep_raw = pick_group_representative(members)
        # 예정된 모든 회차(bidDate 오름차순, 동률이면 minBid·id 순) — 대표 1건의 schedules로 실리고 schedules[0]이 대표다
        ordered = sorted((m_ob for m_ob, _ in members), key=_round_order_key)
        rep_ob.schedule_group = ordered
        fresh = 0 if any(o.mdfcn_dt and o.mdfcn_dt[:8] == today_str for o in ordered) else 1  # 오늘 신규·갱신은 같은 구역 안에서 먼저
        ratio = rep_ob.price_ratio if rep_ob.price_ratio is not None else 1.0
        d_rep = (rep_ob.bid_end.date() - today).days if rep_ob.bid_end else 0
        eligible.setdefault(rep_ob.type, {}).setdefault(rep_ob.region or "기타", []).append(((fresh, ratio, -d_rep), rep_ob, rep_raw))

    st["eligible_rows_pre_dedup"] = len(rows)
    st["unique_properties"] = len(by_case)
    st["skipped_duplicate_rounds"] = len(rows) - len(by_case)
    st["multi_round_properties"] = sum(1 for m in by_case.values() if len(m) > 1)
    avail = {t: sum(len(lst) for lst in eligible.get(t, {}).values()) for t in RESIDENTIAL_TYPE_ORDER}
    st["eligible_residential"] = sum(avail.values())
    st["eligible_by_type"] = dict(avail)
    quotas = default_type_quotas(max_items, avail) if type_quotas is None else dict(type_quotas)
    st["quotas"] = quotas

    picked: list[tuple[OnbidNorm, dict[str, Any]]] = []
    region_counts: dict[str, int] = {}

    def region_allowed(reg: str) -> bool:
        return not (max_per_region and region_counts.get(reg, 0) >= max_per_region)

    for tname in RESIDENTIAL_TYPE_ORDER:
        if len(picked) >= max_items:
            break
        quota = int(quotas.get(tname, 0))
        if quota <= 0:
            continue
        groups = eligible.get(tname, {})
        for lst in groups.values():
            lst.sort(key=lambda t: t[0])
        order = sorted(groups.keys(), key=lambda r: groups[r][0][0] if groups[r] else (9, 9.0, 9))
        taken_for_type = 0
        while taken_for_type < quota and len(picked) < max_items and order:
            progressed = False
            for reg in list(order):
                lst = groups[reg]
                if not lst:
                    order.remove(reg)
                    continue
                if not region_allowed(reg):
                    order.remove(reg)
                    continue
                _key, ob, raw = lst.pop(0)
                region_counts[reg] = region_counts.get(reg, 0) + 1
                picked.append((ob, raw))
                taken_for_type += 1
                progressed = True
                if taken_for_type >= quota or len(picked) >= max_items:
                    break
            if not progressed:
                break

    # 쿼터가 모자라거나(가용 부족) 총 상한에 못 미치면 남은 후보에서 시·도 라운드로빈으로 채운다
    if len(picked) < max_items:
        leftovers: dict[str, list[tuple[tuple[int, float, int], OnbidNorm, dict[str, Any]]]] = {}
        for tname in RESIDENTIAL_TYPE_ORDER:
            for reg, lst in eligible.get(tname, {}).items():
                leftovers.setdefault(reg, []).extend(lst)
        for lst in leftovers.values():
            lst.sort(key=lambda t: t[0])
        order = sorted(leftovers.keys(), key=lambda r: leftovers[r][0][0] if leftovers[r] else (9, 9.0, 9))
        while len(picked) < max_items and order:
            progressed = False
            for reg in list(order):
                lst = leftovers[reg]
                if not lst:
                    order.remove(reg)
                    continue
                if not region_allowed(reg):
                    order.remove(reg)
                    continue
                _key, ob, raw = lst.pop(0)
                region_counts[reg] = region_counts.get(reg, 0) + 1
                picked.append((ob, raw))
                progressed = True
                if len(picked) >= max_items:
                    break
            if not progressed:
                break
    st["picked"] = len(picked)
    st["region_counts"] = dict(region_counts)
    return picked


def assemble(
    onbid_raws: list[dict[str, Any]],
    trades: list[Trade] | dict[str, list[Trade]],
    months: int,
    max_items: int,
    today: dt.date | None = None,
    molit_linked: bool | None = None,
    max_per_region: int = 8,
    schedule_groups: dict[str, list[OnbidNorm]] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """온비드 원본 + (선택) 국토부 실거래 → 프런트엔드 items 로 조립.

    trades: list[Trade] (아파트로 간주) 또는 {'아파트'|'오피스텔'|'빌라': list[Trade]} —
    유형별 단지명 매칭은 해당 유형의 실거래 인덱스에서만 찾는다.
    schedule_groups: {대표 물건 id: 예정 회차 목록} — pick_candidates의 caseNo 그룹 결과를 받아 schedules로 싣는다.
    """
    today = today or now_kst().date()
    if isinstance(trades, dict):
        trades_by_type: dict[str, list[Trade]] = {k: list(v) for k, v in trades.items() if v}
    else:
        trades_by_type = {"아파트": list(trades)} if trades else {}
    if molit_linked is None:
        molit_linked = bool(trades_by_type)
    indexes: dict[str, TradeIndex] = {k: build_trade_index(ts, months) for k, ts in trades_by_type.items()}
    counts = {
        "onbid_raw": len(onbid_raws),
        "skipped_not_residential": 0,
        "skipped_closed_stat": 0,
        "skipped_no_price": 0,
        "skipped_period": 0,
        "matched_trades": 0,
        "matched_trades_apt": 0,
        "matched_trades_offi": 0,
        "matched_trades_villa": 0,
        "trades_apt": len(trades_by_type.get("아파트", [])),
        "trades_offi": len(trades_by_type.get("오피스텔", [])),
        "trades_villa": len(trades_by_type.get("빌라", [])),
        "with_thumb": 0,
        "emitted": 0,
        "new_today": 0,
        "mdfcn_missing": 0,
        "with_schedules": 0,
        "multi_round_items": 0,
        "unique_case_no": 0,
        "unique_titles": 0,
        "duplicate_titles": 0,
    }
    records: list[dict[str, Any]] = []
    for raw in onbid_raws:
        ob = normalize_onbid(raw)
        if ob is None:
            continue
        if schedule_groups and schedule_groups.get(ob.id):
            ob.schedule_group = schedule_groups[ob.id]
        if ob.stat_cd and ob.stat_cd not in ONBID_BID_STATS:
            counts["skipped_closed_stat"] += 1
            continue
        is_residential = ob.type in RESIDENTIAL_TYPES or "주거용" in ob.mcls_nm
        if not is_residential:
            counts["skipped_not_residential"] += 1
            continue
        idx = indexes.get(ob.type)
        stats = match_complex(ob, idx) if idx else None
        rec, reason = build_record(ob, stats, today, months, molit_linked, trade_linked=idx is not None)
        if rec is None:
            key = "skipped_no_price" if reason == "no_price" else "skipped_period"
            counts[key] += 1
            continue
        if rec["marketBasis"] == "trades":
            counts["matched_trades"] += 1
            if ob.type == "아파트":
                counts["matched_trades_apt"] += 1
            elif ob.type == "오피스텔":
                counts["matched_trades_offi"] += 1
            elif ob.type == "빌라":
                counts["matched_trades_villa"] += 1
        if rec.get("thumb"):
            counts["with_thumb"] += 1
        rec["_ratio"] = ob.price_ratio if ob.price_ratio is not None else 1.0  # 정렬용 임시키
        records.append(rec)

    # 감정가 대비 최저가율이 낮은(할인 폭 큰) 물건 우선 + 시·도별 상한으로 전국 분산
    records.sort(key=lambda r: (r["_ratio"], -r["dday"]))
    picked: list[dict[str, Any]] = []
    region_counts: dict[str, int] = {}
    for r in records:
        reg = r.get("region") or "기타"
        if max_per_region and region_counts.get(reg, 0) >= max_per_region:
            continue
        region_counts[reg] = region_counts.get(reg, 0) + 1
        r.pop("_ratio", None)
        picked.append(r)
        if max_items and len(picked) >= max_items:
            break
    counts["emitted"] = len(picked)
    counts["regions"] = len(region_counts)
    counts["new_today"] = sum(1 for r in picked if r.get("isNewToday"))
    counts["mdfcn_missing"] = sum(1 for r in picked if not r.get("mdfcnDt"))
    counts["with_schedules"] = sum(1 for r in picked if r.get("schedules"))
    counts["multi_round_items"] = sum(1 for r in picked if len(r.get("schedules") or []) > 1)
    counts["unique_case_no"] = len({(r.get("caseNo") or "").strip() for r in picked})
    title_counts = Counter((r.get("title") or "").strip() for r in picked)
    counts["unique_titles"] = len(title_counts)
    counts["duplicate_titles"] = sum(c - 1 for c in title_counts.values() if c > 1)
    return picked, counts


def build_document(
    items: list[dict[str, Any]],
    counts: dict[str, int],
    months: int,
    molit_linked: bool,
    molit_endpoint: str | None = None,
    detail_linked: bool = False,
    molit_endpoints: list[str] | None = None,
    molit_type_status: dict[str, str] | None = None,
    bldg_linked: bool = False,
) -> dict[str, Any]:
    if molit_endpoints:
        molit_srcs = [f"molit:{s}" for s in molit_endpoints]
    elif molit_endpoint:
        molit_srcs = [f"molit:{molit_endpoint}"]
    elif molit_linked:
        molit_srcs = [f"molit:{s}" for s in (
            "1613000/RTMSDataSvcAptTrade/getRTMSDataSvcAptTrade",
        )]
    else:
        molit_srcs = []
    onbid_sources = ["onbid:B010003/OnbidRlstListSrvc2/getRlstCltrList2"]
    if detail_linked:
        onbid_sources.append("onbid:B010003/OnbidRlstDtlSrvc2/getRlstDtlInf2")
    bldg_srcs = [
        "molit:1613000/BldRgstHubService/getBrRecapTitleInfo",
        "molit:1613000/BldRgstHubService/getBrTitleInfo",
    ] if bldg_linked else []
    if molit_linked:
        source_note = (
            "온비드(한국자산관리공사) 부동산 공매 물건목록 + 국토교통부 매매 실거래가(아파트·오피스텔·연립다세대) 자료 기반. "
            "법원 경매가 아닌 공매 물건이며, 시세는 단지명 매칭 실거래 중위 ㎡당가 × 건물면적 추정치. "
            "좌표는 지번 주소를 지오코딩해 부여하며(지번이 읍면동 중심으로 해석될 수 있어 coordBasis에 기준 기록), "
            "반경 km 필터는 이 좌표를 기준으로 동작. 권리관계는 공고문·등기부등본 확인 필요."
        )
    else:
        source_note = (
            "실시간 온비드(한국자산관리공사) 부동산 공매 물건목록 기반(매각·입찰 예정/진행, 수의계약 불가). "
            "국토교통부 실거래가 API는 아직 연결 전이라 시세·거래량(vol)은 null 이며, 화면에서 감정가 기준으로 대체 표시한다. "
            "법원 경매가 아닌 공매 물건. 좌표는 지번 주소를 지오코딩해 부여하며 coordBasis에 기준 기록. 권리관계는 공고문·등기부등본 확인 필요."
        )
    return {
        "meta": {
            "is_sample": False,
            "molit_linked": bool(molit_linked),
            "molit_trade_status": molit_type_status or {},
            "updated_at": kst_iso(),
            "source_note": source_note,
            "source_label": (
                "온비드 공매 + 국토부 실거래가(아파트·오피스텔·연립다세대) 연동"
                if molit_linked
                else "실시간 온비드 공매 연동 · 실거래가 API 연결 대기"
            ),
            "generator": "scripts/fetch_public_data.py",
            "bldg_linked": bool(bldg_linked),
            "sources": onbid_sources + molit_srcs + bldg_srcs,
            "assumptions": ASSUMPTIONS,
            "trade_months": months,
            "counts": counts,
            "sample_count": 0,
        },
        "items": items,
    }


def write_json_atomic(path: Path, doc: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


# ──────────────────────────────────────────────────────────────────────────
# 건축물대장(건축HUB) — 세대수(아파트)·호수(오피스텔) · 건물 상세 · 규모 점수
# ──────────────────────────────────────────────────────────────────────────
def size_grade(item_type: str, count: Any) -> tuple[float, str] | None:
    """세대수/호수 → (10점 환산 점수, 등급 라벨). 아파트·오피스텔이 아니거나 값이 없으면 None."""
    try:
        c = int(count)
    except (TypeError, ValueError):
        return None
    if c <= 0:
        return None
    table = APT_SIZE_GRADES if item_type == "아파트" else OFFI_SIZE_GRADES if item_type == "오피스텔" else None
    if not table:
        return None
    for low, score, label in table:
        if c >= low:
            return float(score), label
    return None


def size_score10(item_type: str, count: Any) -> float:
    """규모 점수(10점 만점). 빌라·다세대 또는 미확인은 감점 없는 중립 6.5점."""
    g = size_grade(item_type, count)
    return g[0] if g else SIZE_NEUTRAL_SCORE


def volume_scale_split(volume_score_100: Any, size_score10_value: Any, volume_weight: Any = VOLUME_WEIGHT) -> tuple[float, float, float, float]:
    """기존 '거래량·환금성' 항목을 실거래량(15) + 세대수·규모(10) 비율로 나눈 기여점.

    반환: (실거래량 기여점, 규모 기여점, 실거래량 배점, 규모 배점).
    밸런스형(volume_weight=25)이면 실거래량 x.x/15 · 세대수(호수) y.y/10, 합계는 기존 25점과 동일하다.
    """
    w = max(0.0, float(volume_weight))
    trade_w = w * VOLUME_TRADE_SHARE / VOLUME_WEIGHT
    size_w = w * VOLUME_SIZE_SHARE / VOLUME_WEIGHT
    vs = max(0.0, min(100.0, float(volume_score_100 or 0)))
    ss = max(0.0, min(10.0, float(size_score10_value if size_score10_value is not None else SIZE_NEUTRAL_SCORE)))
    return vs * trade_w / 100.0, ss * size_w / 10.0, trade_w, size_w


def norm_region_key(s: Any) -> str:
    return re.sub(r"\s+", "", str(s or ""))


_BJDONG_MAP_CACHE: dict[str, str] | None = None


def load_bjdong_map(path: Path = DEFAULT_BJDONG_MAP) -> dict[str, str]:
    """법정동명(공백 제거) → 법정동코드 10자리(시군구 5 + 읍면동 5) 표. 없으면 빈 맵."""
    global _BJDONG_MAP_CACHE
    p = Path(path)
    if p == DEFAULT_BJDONG_MAP and _BJDONG_MAP_CACHE is not None:
        return _BJDONG_MAP_CACHE
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
        codes = doc.get("codes") if isinstance(doc, dict) else None
        out = {
            str(k): str(v) for k, v in (codes or {}).items()
            if str(v).isdigit() and len(str(v)) == 10
        }
    except (OSError, json.JSONDecodeError):
        out = {}
    if p == DEFAULT_BJDONG_MAP:
        _BJDONG_MAP_CACHE = out
    return out


def parse_jibun_from_title(title: str, emd_name: str) -> tuple[str, str, str] | None:
    """제목 '…읍면동 [리] 123-4 …'에서 (platGbCd, bun 4자리, ji 4자리). 지번은 첫 숫자 토큰."""
    t = str(title or "")
    emd = str(emd_name or "").strip()
    if not emd:
        return None
    idx = t.find(emd)
    if idx < 0:
        return None
    seg = t[idx + len(emd):]
    m = re.match(r"\s+(?:[가-힣]+리)\s+(?=(?:산\s?)?\d)", seg)
    seg = seg[m.end():] if m else seg.lstrip()
    mm = re.match(r"(산\s?)?(\d+)(?:-(\d+))?", seg)
    if not mm:
        return None
    try:
        bun = int(mm.group(2))
        ji = int(mm.group(3) or 0)
    except ValueError:
        return None
    if bun > 9999 or ji > 9999:
        return None
    return ("1" if mm.group(1) else "0", f"{bun:04d}", f"{ji:04d}")


def parcel_from_pnu_str(pnu: Any) -> dict[str, str] | None:
    s = str(pnu or "").strip()
    if len(s) != 19 or not s.isdigit():
        return None
    return {
        "pnu": s, "sigunguCd": s[0:5], "bjdongCd": s[5:10], "platGbCd": s[10],
        "bun": s[11:15], "ji": s[15:19],
        "key": f"{s[0:5]}|{s[5:10]}|{s[10]}|{s[11:15]}|{s[15:19]}", "source": "pnu",
    }


def parcel_from_raw(
    raw: dict[str, Any] | None, title: str, bjdong_map: dict[str, str] | None = None, addr_text: str | None = None
) -> dict[str, str] | None:
    """물건 주소 → 건축물대장 조회 키(sigunguCd·bjdongCd·platGbCd·bun·ji 4자리).

    온비드 ltnoPnu(19자리: 시군구5+법정동5+대지구분1+번4+지4)를 우선 쓰고,
    비어 있으면 시·도+시군구+읍면동을 법정동코드 표(data/bjdong_codes.json)에서 찾아 지번과 합친다.
    지번은 addr_text(온비드 상세의 지번주소 zadrNm 등)가 있으면 그쪽, 없으면 물건 제목에서 읽는다.
    """
    r = raw or {}
    p = parcel_from_pnu_str(r.get("ltnoPnu"))
    if p:
        return p
    sido = str(r.get("lctnSdnm") or "").strip()
    sgg = str(r.get("lctnSggnm") or "").strip()
    emd = str(r.get("lctnEmdNm") or "").strip()
    if not (sido and sgg and emd):
        return None
    bmap = bjdong_map if bjdong_map is not None else load_bjdong_map()
    code = bmap.get(norm_region_key(sido + sgg + emd))
    if not code:
        alt = PROVINCE_ALIASES.get(sido, sido)
        if alt != sido:
            code = bmap.get(norm_region_key(alt + sgg + emd))
    if not code:
        return None
    jibun = parse_jibun_from_title(addr_text or title, emd)
    if not jibun:
        return None
    sg, bj = code[:5], code[5:10]
    pg, bun, ji = jibun
    return {
        "pnu": sg + bj + pg + bun + ji, "sigunguCd": sg, "bjdongCd": bj, "platGbCd": pg,
        "bun": bun, "ji": ji, "key": f"{sg}|{bj}|{pg}|{bun}|{ji}", "source": "addr",
    }


def resolve_missing_parcels(
    items: list[dict[str, Any]],
    onbid_key: str,
    previous: dict[str, dict[str, Any]] | None = None,
    delay: float = DETAIL_FETCH_DELAY,
    fetcher: Any = None,
) -> dict[str, int]:
    """제목이 도로명 주소뿐이라 지번을 못 읽은 물건에 조회 키를 채운다.

    1) 이전 properties.json 의 같은 물건에 pnu가 있으면 그걸 재사용(매일 자동 갱신 시 재호출 방지)
    2) 아니면 온비드 물건상세(zadrNm 지번주소·ltnoPnu)를 1회 조회해 지번을 읽는다.
    """
    stats = {"parcel_from_prev": 0, "parcel_from_detail": 0, "parcel_missing": 0}
    prev_items = previous or {}
    prev_by_case: dict[str, dict[str, Any]] = {}
    for _it in prev_items.values():
        _cn = str(_it.get("caseNo") or "").strip()
        if _cn and _cn not in prev_by_case:
            prev_by_case[_cn] = _it
    for it in items:
        if it.get("_parcel") is not None or it.get("type") not in ("아파트", "오피스텔"):
            continue
        prev = prev_items.get(str(it.get("id") or "")) or prev_by_case.get(str(it.get("caseNo") or "").strip())
        p = parcel_from_pnu_str((prev or {}).get("pnu"))
        if p:
            it["_parcel"] = p
            it["pnu"] = p["pnu"]
            stats["parcel_from_prev"] += 1
            continue
        loc = it.get("_loc") or {}
        if not onbid_key:
            stats["parcel_missing"] += 1
            continue
        detail = None
        try:
            detail = (fetcher or onbid_detail_request)(
                onbid_key, str(it.get("caseNo") or ""), _pbct_cdtn_from_url(it.get("sourceUrl"))
            )
            if delay:
                time.sleep(delay)
        except Exception as e:  # noqa: BLE001
            log(f"      [parcel] {it.get('id')} 상세 조회 실패({type(e).__name__}) — 지번 미확인")
        zadr = str((detail or {}).get("zadrNm") or "").strip()
        rawfake = {
            "ltnoPnu": (detail or {}).get("ltnoPnu"), "lctnSdnm": loc.get("sdnm"),
            "lctnSggnm": loc.get("sggnm"), "lctnEmdNm": loc.get("emd"),
        }
        parcel = parcel_from_raw(rawfake, str(it.get("title") or ""), addr_text=zadr)
        if parcel:
            it["_parcel"] = parcel
            it["pnu"] = parcel["pnu"]
            if zadr:
                it["jibunAddr"] = zadr
            stats["parcel_from_detail"] += 1
        else:
            stats["parcel_missing"] += 1
    return stats


def _clean_use_apr(v: Any) -> str | None:
    s = re.sub(r"\D", "", str(v or ""))
    if len(s) != 8:
        return None
    try:
        y = int(s[:4])
        dt.datetime.strptime(s, "%Y%m%d")
    except ValueError:
        return None
    return s if 1900 <= y <= 2100 else None


def _most_common_bldg_name(rows: list[dict[str, Any]]) -> str | None:
    names = [str(x.get("bldNm") or "").strip() for x in rows]
    names = [n for n in names if n]
    return Counter(names).most_common(1)[0][0] if names else None


def summarize_building_info(recap_items: list[dict[str, Any]], title_items: list[dict[str, Any]]) -> dict[str, Any]:
    """총괄표제부(단지 전체) 우선. 세대·호수가 없으면 표제부(주건축물)를 합산한다(부속·일반건축물 제외)."""
    r_h = sum(clean_int(x.get("hhldCnt")) or 0 for x in recap_items)
    r_o = sum(clean_int(x.get("hoCnt")) or 0 for x in recap_items)
    r_park = sum(clean_int(x.get("totPkngCnt")) or 0 for x in recap_items)
    r_apr = min([d for d in (_clean_use_apr(x.get("useAprDay")) for x in recap_items) if d] or [""])
    r_name = _most_common_bldg_name(recap_items)
    seen: dict[str, dict[str, Any]] = {}
    for x in title_items:
        if str(x.get("regstrKindCdNm") or "").strip() != "표제부":
            continue
        if str(x.get("mainAtchGbCd") or "").strip() not in ("", "0"):
            continue  # 부속건축물 제외
        pk = str(x.get("mgmBldrgstPk") or "").strip() or "|".join(
            str(x.get(k) or "") for k in ("dongNm", "useAprDay", "hhldCnt", "hoCnt")
        )
        seen.setdefault(pk, x)
    rows = list(seen.values())
    t_h = sum(clean_int(x.get("hhldCnt")) or 0 for x in rows)
    t_o = sum(clean_int(x.get("hoCnt")) or 0 for x in rows)
    t_park = sum(
        (clean_int(x.get("indrAutoUtcnt")) or 0) + (clean_int(x.get("oudrAutoUtcnt")) or 0) for x in rows
    )
    t_apr = min([d for d in (_clean_use_apr(x.get("useAprDay")) for x in rows) if d] or [""])
    t_name = _most_common_bldg_name(rows)

    hhld = r_h if r_h > 0 else t_h
    ho = r_o if r_o > 0 else t_o
    if hhld <= 0 and ho <= 0:
        return {"status": "not_found"}
    park = r_park if r_park > 0 else t_park
    return {
        "status": "ok",
        "source": "recap" if (r_h > 0 or r_o > 0) else "title",
        "hhldCnt": hhld,
        "hoCnt": ho,
        "parkCnt": park if park > 0 else None,
        "useAprDay": (r_apr or t_apr) or None,
        "name": (r_name or t_name) or None,
    }


def _bldg_xml_items(body: str) -> list[dict[str, str]]:
    root = ET.fromstring(body)
    out: list[dict[str, str]] = []
    for it in root.findall(".//item"):
        out.append({c.tag: (c.text or "").strip() for c in it})
    return out


def _bldg_request(url: str, parcel: dict[str, str], service_key: str, timeout: int = HTTP_TIMEOUT) -> list[dict[str, str]]:
    params = {
        "sigunguCd": parcel["sigunguCd"], "bjdongCd": parcel["bjdongCd"], "platGbCd": parcel["platGbCd"],
        "bun": parcel["bun"], "ji": parcel["ji"], "numOfRows": BLDG_NUM_ROWS, "pageNo": 1,
    }
    status, body = http_get_status(url, params, service_key, timeout=timeout)
    if status != 200:
        raise RuntimeError(f"건축물대장 HTTP {status}")
    try:
        root = ET.fromstring(body)
    except ET.ParseError as e:
        raise RuntimeError(f"건축물대장 응답 해석 실패: {type(e).__name__}") from e
    code = (root.findtext(".//resultCode") or "").strip()
    if code and code not in ("00", "0"):
        raise RuntimeError(f"건축물대장 resultCode {code}")
    return _bldg_xml_items(body)


def fetch_building_info(parcel: dict[str, str], service_key: str, fetcher: Any = None) -> dict[str, Any]:
    """총괄표제부 + 표제부를 조회해 세대수·호수·주차·사용승인일을 정리한다. 실패 시 RuntimeError."""
    req = fetcher or _bldg_request
    recap_items = req(BLDG_API_RECAP_URL, parcel, service_key) or []
    title_items = req(BLDG_API_TITLE_URL, parcel, service_key) or []
    return summarize_building_info(recap_items, title_items)


def building_view_for_item(item_type: str, info: dict[str, Any] | None) -> dict[str, Any]:
    """물건 유형에 맞는 세대수(아파트·hhldCnt) / 호수(오피스텔·hoCnt→hhldCnt 폴백) 뷰 + 등급·점수."""
    info = info or {}
    base = {"key": info.get("key"), "score": SIZE_NEUTRAL_SCORE, "count": None, "unit": None, "grade": None}
    if item_type not in ("아파트", "오피스텔"):
        return dict(base, status="neutral", source=None)
    if info.get("status") != "ok":
        return dict(base, status="not_found", source=None)
    h = int(info.get("hhldCnt") or 0)
    o = int(info.get("hoCnt") or 0)
    if item_type == "아파트":
        count, unit = (h, "세대") if h > 0 else (0, None)
    else:
        count, unit = (o, "실") if o > 0 else ((h, "실") if h > 0 else (0, None))
    if count <= 0:
        return dict(base, status="not_found", source=info.get("source"))
    g = size_grade(item_type, count)
    return {
        "status": "ok", "source": info.get("source"), "key": info.get("key"),
        "count": count, "unit": unit, "grade": g[1] if g else None, "score": g[0] if g else SIZE_NEUTRAL_SCORE,
        "hhldCnt": h, "hoCnt": o, "parkCnt": info.get("parkCnt"),
        "useAprDay": info.get("useAprDay"), "name": info.get("name"),
    }


def load_bldg_cache(path: Path = DEFAULT_BLDG_CACHE) -> dict[str, Any]:
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
        if isinstance(doc, dict) and isinstance(doc.get("entries"), dict):
            return doc
    except (OSError, json.JSONDecodeError):
        pass
    return {"version": 1, "updated_at": None, "note": "건축물대장(총괄표제부·표제부) 조회 결과 캐시. 인증키 값은 포함되지 않습니다.", "entries": {}}


def save_bldg_cache(path: Path, cache: dict[str, Any]) -> None:
    cache["version"] = 1
    cache["updated_at"] = kst_iso()
    cache.setdefault("note", "건축물대장(총괄표제부·표제부) 조회 결과 캐시. 인증키 값은 포함되지 않습니다.")
    write_json_atomic(Path(path), cache)


def _bldg_cache_fresh(entry: dict[str, Any], now: dt.datetime) -> bool:
    st = entry.get("status")
    if st == "ok":
        return True
    if st != "not_found":
        return False
    ts = str(entry.get("checkedAt") or "")
    try:
        t = dt.datetime.fromisoformat(ts)
    except ValueError:
        return False
    if t.tzinfo is None:
        t = t.replace(tzinfo=KST)
    return (now - t).total_seconds() < BLDG_NOT_FOUND_TTL_DAYS * 86400


def _seed_bldg_cache_from_items(entries: dict[str, Any], previous: dict[str, dict[str, Any]] | None) -> int:
    """이전 properties.json 의 bldg 결과를 캐시에 시드한다(캐시 파일이 커밋되지 않는 CI 에서도 재조회 최소화)."""
    n = 0
    for it in (previous or {}).values():
        b = it.get("bldg") if isinstance(it, dict) else None
        if not isinstance(b, dict):
            continue
        key = b.get("key")
        if not key or key in entries or b.get("status") not in ("ok", "not_found"):
            continue
        ent = {
            "status": b.get("status"), "source": b.get("source"),
            "hhldCnt": b.get("hhldCnt"), "hoCnt": b.get("hoCnt"),
            "parkCnt": b.get("parkCnt"), "useAprDay": b.get("useAprDay"), "name": b.get("name"),
            "checkedAt": it.get("updatedDate") or None,
        }
        entries[key] = ent
        n += 1
    return n


def enrich_buildings(
    items: list[dict[str, Any]],
    service_key: str,
    cache_path: Path = DEFAULT_BLDG_CACHE,
    delay: float = BLDG_FETCH_DELAY,
    previous: dict[str, dict[str, Any]] | None = None,
    refresh: bool = False,
    fetcher: Any = None,
    on_progress: Any = None,
) -> dict[str, int]:
    """각 물건에 bldg(세대수·호수·등급·점수·사용승인일·주차)를 채운다.

    - 아파트·오피스텔만 건축물대장을 조회한다(빌라·다세대는 중립 처리 — 조회하지 않음).
    - data/building_cache.json 캐시 miss 일 때만 API 호출. 실패는 캐시에 남기지 않고,
      '대장에 세대/호수 없음(not_found)'은 TTL(7일)이 지나면 다시 조회한다.
    - API 실패 시 같은 물건의 이전 properties.json bldg 결과가 있으면 그대로 유지한다.
    """
    stats = {
        "bldg_target": 0, "bldg_cache_hits": 0, "bldg_fetched": 0, "bldg_ok": 0,
        "bldg_not_found": 0, "bldg_failed": 0, "bldg_reused_prev": 0, "bldg_villa": 0,
    }
    cache = load_bldg_cache(cache_path)
    entries = cache.setdefault("entries", {})
    _seed_bldg_cache_from_items(entries, previous)
    dirty = False
    now = now_kst()
    prev_items = previous or {}
    prev_by_case: dict[str, dict[str, Any]] = {}
    for _it in prev_items.values():
        _cn = str(_it.get("caseNo") or "").strip()
        if _cn and _cn not in prev_by_case:
            prev_by_case[_cn] = _it
    seen_keys: dict[str, dict[str, Any]] = {}
    for idx, it in enumerate(items, start=1):
        parcel = it.pop("_parcel", None)
        it.pop("_loc", None)
        itype = it.get("type")
        if itype not in ("아파트", "오피스텔"):
            stats["bldg_villa"] += 1
            it["bldg"] = building_view_for_item(itype, None)
            continue
        stats["bldg_target"] += 1
        if not parcel:
            stats["bldg_not_found"] += 1
            it["bldg"] = building_view_for_item(itype, None)
            continue
        key = parcel["key"]
        info: dict[str, Any] | None = None
        if key in seen_keys:
            info = seen_keys[key]
            stats["bldg_cache_hits"] += 1
        else:
            ent = entries.get(key)
            if ent and _bldg_cache_fresh(ent, now) and not refresh:
                info = dict(ent)
                info["key"] = key
                stats["bldg_cache_hits"] += 1
            elif service_key:
                try:
                    if fetcher is not None:
                        info = fetcher(parcel, service_key)
                    else:
                        info = fetch_building_info(parcel, service_key, fetcher=fetcher)
                    info["key"] = key
                    info["checkedAt"] = kst_iso()
                    entries[key] = dict(info)
                    dirty = True
                    stats["bldg_fetched"] += 1
                    if delay:
                        time.sleep(delay)
                except Exception as e:  # noqa: BLE001 — 한 건의 실패로 전체 수집을 멈추지 않는다
                    stats["bldg_failed"] += 1
                    log(f"      [bldg] {key} 조회 실패({type(e).__name__}: {str(e)[:80]}) — 이전 값 유지/미확인")
            if info is None:
                # API 실패(또는 키 없음): 같은 물건의 이전 bldg 결과가 있으면 유지
                prev = prev_items.get(str(it.get("id") or "")) or prev_by_case.get(str(it.get("caseNo") or "").strip())
                pb = (prev or {}).get("bldg")
                if isinstance(pb, dict) and pb.get("status") in ("ok", "not_found") and pb.get("key") == key:
                    info = {
                        "status": pb.get("status"), "source": pb.get("source"),
                        "hhldCnt": pb.get("hhldCnt"), "hoCnt": pb.get("hoCnt"),
                        "parkCnt": pb.get("parkCnt"), "useAprDay": pb.get("useAprDay"), "name": pb.get("name"),
                        "key": key,
                    }
                    stats["bldg_reused_prev"] += 1
                else:
                    info = {"status": "error", "key": key}
            seen_keys[key] = info
        view = building_view_for_item(itype, info)
        view["key"] = key
        it["bldg"] = view
        if view.get("status") == "ok":
            stats["bldg_ok"] += 1
        else:
            stats["bldg_not_found"] += 1
        if on_progress and (idx % 25 == 0 or idx == len(items)):
            on_progress(idx, len(items), stats)
            if dirty:
                save_bldg_cache(cache_path, cache)  # 중간 저장(중단·타임아웃 시 재조회 방지)
    if dirty:
        save_bldg_cache(cache_path, cache)
    return stats


def bldg_grade_summary(items: list[dict[str, Any]]) -> dict[str, Any]:
    """아파트·오피스텔 세대수/호수 매칭률과 등급 분포(대단지/양호/보통/소규모/나홀로/미확인)."""
    labels = ("대단지", "양호", "보통", "소규모", "나홀로")
    out: dict[str, Any] = {}
    for t in ("아파트", "오피스텔"):
        rows = [it for it in items if it.get("type") == t]
        dist = Counter((it.get("bldg") or {}).get("grade") or "미확인" for it in rows)
        grades = {g: dist.get(g, 0) for g in labels}
        grades["미확인"] = dist.get("미확인", 0)
        out[t] = {"total": len(rows), "matched": len(rows) - grades["미확인"], "grades": grades}
    return out


# ──────────────────────────────────────────────────────────────────────────
# 오프라인 자체 점검 (--self-test)
# ──────────────────────────────────────────────────────────────────────────
def _fixture_onbid(end_dt: str) -> dict[str, Any]:
    return {
        "header": {"resultCode": "00", "resultMsg": "NORMAL_CODE"},
        "body": {
            "totalCount": 3,
            "items": {
                "item": [
                    {
                        "cltrMngNo": "2026-0100-000001",
                        "pbctCdtnNo": "1234567",
                        "onbidCltrno": "1000001",
                        "onbidPbancNo": "200001",
                        "pbctNo": "300001",
                        "onbidCltrNm": "경기도 성남시 수정구 단대동 123 래미안테스트아파트 101동 502호",
                        "cltrUsgMclsCtgrNm": "주거용건물",
                        "cltrUsgSclsCtgrNm": "아파트",
                        "lctnSdnm": "경기도",
                        "lctnSggnm": "성남시 수정구",
                        "lctnEmdNm": "단대동",
                        "ltnoPnu": "4113110100101230005",
                        "bldSqms": "59.8",
                        "apslEvlAmt": "520000000",
                        "lowstBidPrcIndctCont": "364000000",
                        "usbdNft": "1",
                        "cltrBidEndDt": end_dt,
                        "pbctStatCd": "0001",
                        "orgNm": "한국자산관리공사",
                        "evcRsbyTrgtCont": "매수자",
                        "thnlImgUrlAdr": "https://www.onbid.co.kr/op/cm/syc/filemng/filemngprcs/FileMngPrcsController/dnldFile.do?atchFileLstNo=12242123&atchSn=1&hashCrpsNo=TESTHASH&downloadImageKind=THNL_NM",
                    },
                    {
                        "cltrMngNo": "2026-0100-000002",
                        "pbctCdtnNo": "7654321",
                        "onbidCltrno": "1000002",
                        "onbidPbancNo": "200002",
                        "pbctNo": "300002",
                        "onbidCltrNm": "서울특별시 서대문구 창천동 72-22 105호 근린생활시설",
                        "cltrUsgMclsCtgrNm": "상가용및업무용건물",
                        "cltrUsgSclsCtgrNm": "근린생활시설",
                        "lctnSdnm": "서울특별시",
                        "lctnSggnm": "서대문구",
                        "lctnEmdNm": "창천동",
                        "ltnoPnu": "1141011600100720022",
                        "bldSqms": "36.68",
                        "apslEvlAmt": "400000000",
                        "lowstBidPrcIndctCont": "320000000",
                        "usbdNft": "2",
                        "cltrBidEndDt": end_dt,
                        "pbctStatCd": "0001",
                        "orgNm": "코리아신탁주식회사",
                        "thnlImgUrlAdr": " - ",
                    },
                    {
                        "cltrMngNo": "2026-0100-000003",
                        "pbctCdtnNo": "7654322",
                        "onbidCltrno": "1000003",
                        "onbidPbancNo": "200003",
                        "pbctNo": "300003",
                        "onbidCltrNm": "부산광역시 해운대구 우동 10 오피스텔 테스트 1203호",
                        "cltrUsgMclsCtgrNm": "주거용건물",
                        "cltrUsgSclsCtgrNm": "오피스텔",
                        "lctnSdnm": "부산광역시",
                        "lctnSggnm": "해운대구",
                        "lctnEmdNm": "우동",
                        "ltnoPnu": "2635010500100100000",
                        "bldSqms": "29.5",
                        "apslEvlAmt": "220000000",
                        "lowstBidPrcIndctCont": "154000000",
                        "usbdNft": "0",
                        "cltrBidEndDt": end_dt,
                        "pbctStatCd": "0002",
                        "orgNm": "한국자산관리공사",
                        "thnlImgUrlAdr": "/op/cm/syc/file.do?atchFileLstNo=2&atchSn=1&downloadImageKind=THNL_NM",
                    },
                ]
            },
        },
    }


def _fixture_detail() -> dict[str, Any]:
    """물건상세(getRlstDtlInf2, resultType=json) 응답 item 모양의 표본."""
    base = "https://www.onbid.co.kr/op/cm/syc/filemng/filemngprcs/FileMngPrcsController/dnldFile.do"
    return {
        "cltrMngNo": "2026-0100-000001",
        "pbctCdtnNo": 1234567,
        "potoUrlList": [
            {"urlAdr": base + "?atchFileLstNo=999&atchSn=2&hashCrpsNo=HASH&downloadImageKind=THNL_NM"},
            {"urlAdr": base + "?atchFileLstNo=999&atchSn=3&hashCrpsNo=HASH&downloadImageKind=THNL_NM"},
            {"urlAdr": base + "?atchFileLstNo=999&atchSn=2&hashCrpsNo=HASH&downloadImageKind=THNL_NM"},  # 중복
            {"urlAdr": "javascript:alert(1)"},  # 무효 URL
            {"urlAdr": " /op/cm/img.jpg?x=1&downloadImageKind=THNL_NM "},  # 상대경로 + 중간 파라미터
        ],
        "sqmsList": [
            {"clandCont": "건물>건물", "sqmsCont": "49.8262㎡", "pursAlcCont": None,
             "dtlCltrNm": "지분(총면적 50㎡ 1분의1 지분)"},
            {"clandCont": "토지>대", "sqmsCont": "10.3954㎡", "pursAlcCont": None, "dtlCltrNm": None},
        ],
        "apslEvlClgList": [
            {"apslEvlYmd": "20260430", "apslEvlOrgNm": "성진감정평가사사무소", "apslApprNm": None,
             "apslEvlAmt": 295000000, "urlAdr": "https://www.onbid.co.kr/op/cm/appraisal_a.pdf"},
            {"apslEvlYmd": "20260430", "apslEvlOrgNm": "성진감정평가사사무소", "apslApprNm": None,
             "apslEvlAmt": 295000000, "urlAdr": "https://www.onbid.co.kr/op/cm/appraisal_b.pdf"},  # 같은 기관·일자·금액 → 묶음
            {"apslEvlYmd": "20260101", "apslEvlOrgNm": "다른감정평가법인", "apslApprNm": None,
             "apslEvlAmt": 290000000, "urlAdr": ""},
        ],
        "leasInfList": [
            {"irstDivNm": "전입세대주", "cltrInprNm": "박**", "bidGrteeAmt": None, "mthrAmt": None,
             "convGrteeAmt": None, "cfmtnYmd": None, "mvinYmd": "20240612"},
            {"irstDivNm": "임차인", "cltrInprNm": "박**", "bidGrteeAmt": 250000000, "mthrAmt": 500000,
             "convGrteeAmt": None, "cfmtnYmd": "20240510", "mvinYmd": "20240612"},
            {"irstDivNm": "임차인", "cltrInprNm": "임**", "bidGrteeAmt": None, "mthrAmt": None,
             "convGrteeAmt": None, "cfmtnYmd": None, "mvinYmd": None},  # 자리표시 행 → 제외
        ],
        "rgstPrmrInfList": [
            {"irstDivNm": "위임기관", "cltrInprNm": "역****", "rgstYmd": "20250424", "inprStngAmt": None},
            {"irstDivNm": "근저당권", "cltrInprNm": "주**", "rgstYmd": "20250107", "inprStngAmt": "48720000"},
            {"irstDivNm": "압류", "cltrInprNm": "광***", "rgstYmd": "20241126", "inprStngAmt": "0"},
        ],
        "ocpyRelList": [],
        "utlzPscdCont": "중2층 구조의 오피스텔로 이용중임",
        "pytnMtrsCont": "- 본건은 권리신고 및 배분요구한 임차인이 임차보증금 전부를 배분 받지 못하는 경우 매수인이 인수부담할 수 있으므로 사전조사 후 입찰 바람",
        "icdlCdtnCont": "",
    }


FIXTURE_MOLIT_XML = """<?xml version="1.0" encoding="utf-8" standalone="yes"?>
<response>
  <header><resultCode>000</resultCode><resultMsg>OK</resultMsg></header>
  <body>
    <items>
      <item>
        <aptNm>래미안테스트아파트</aptNm>
        <dealAmount>49,500</dealAmount>
        <excluUseAr>59.80</excluUseAr>
        <umdNm>단대동</umdNm>
        <buildYear>2012</buildYear>
        <dealYear>2026</dealYear><dealMonth>11</dealMonth><dealDay>12</dealDay>
        <cdealType></cdealType>
        <sggCd>41131</sggCd>
      </item>
      <item>
        <aptNm>래미안테스트아파트</aptNm>
        <dealAmount>50,100</dealAmount>
        <excluUseAr>59.80</excluUseAr>
        <umdNm>단대동</umdNm>
        <buildYear>2012</buildYear>
        <dealYear>2026</dealYear><dealMonth>12</dealMonth><dealDay>03</dealDay>
        <cdealType></cdealType>
        <sggCd>41131</sggCd>
      </item>
      <item>
        <aptNm>래미안테스트아파트</aptNm>
        <dealAmount>90,000</dealAmount>
        <excluUseAr>59.80</excluUseAr>
        <umdNm>단대동</umdNm>
        <buildYear>2012</buildYear>
        <dealYear>2026</dealYear><dealMonth>12</dealMonth><dealDay>04</dealDay>
        <cdealType>O</cdealType>
        <sggCd>41131</sggCd>
      </item>
    </items>
    <numOfRows>1000</numOfRows><pageNo>1</pageNo><totalCount>3</totalCount>
  </body>
</response>
"""


def self_test() -> int:
    today = now_kst().date()
    end = (now_kst() + dt.timedelta(days=5)).strftime("%Y%m%d%H%M")
    payload = _fixture_onbid(end)

    # 0) 인증키 인코딩 규칙
    assert encode_service_key("abc%2Bdef%3D%3D") == "abc%2Bdef%3D%3D"
    assert encode_service_key("abc+def==") == urllib.parse.quote("abc+def==", safe="")

    # 1) 봉투 파싱
    assert onbid_header(payload)["resultCode"] == "00"
    assert len(onbid_items(payload)) == 3
    gw = {"OpenAPI_ServiceResponse": {"cmmMsgHeader": {"returnReasonCode": "12", "errMsg": "NO_OPENAPI_SERVICE_ERROR"}}}
    assert onbid_header(gw)["resultCode"] == "12"

    # 2) 국토부 XML 파싱 (해제 거래 제외 → 2건)
    trades = parse_molit_xml(FIXTURE_MOLIT_XML)
    assert len(trades) == 2, trades
    assert abs(median([t.amount_man / t.area_sqm for t in trades]) * 59.8 - 49800) < 1

    # 3-A) 실거래 연동 모드: 아파트 1건(market=실거래 매칭), 오피스텔 1건(감정가 기준), 상가 제외
    items, counts = assemble(onbid_items(payload), trades, months=2, max_items=10, today=today)
    assert counts["onbid_raw"] == 3 and counts["skipped_not_residential"] == 1, counts
    assert counts["matched_trades"] == 1 and len(items) == 2, counts
    by_id = {r["id"]: r for r in items}
    apt = next(r for r in items if r["type"] == "아파트")
    off = next(r for r in items if r["type"] == "오피스텔")
    assert apt["marketBasis"] == "trades" and 49000 <= apt["market"] <= 50600, apt
    assert apt["vol"] == 1.0 and apt["dday"] == 5 and apt["region"] == "경기도"
    assert apt["appraisal"] == 52000 and apt["minBid"] == 36400
    assert off["market"] is None and off["marketBasis"] == "appraisal" and off["vol"] is None, off
    assert off["region"] == "부산광역시"
    assert apt["lat"] is None and apt["lng"] is None and apt["rights"] == "check"
    assert "onbidCltrno=1000001" in (apt["sourceUrl"] or "")

    # 3-A-1) 썸네일(thumb): 절대 URL 유지 · 상대경로는 온비드 도메인 부착 · '-'/빈값은 None
    assert clean_thumb_url(None) is None and clean_thumb_url("") is None and clean_thumb_url(" -") is None
    assert clean_thumb_url("javascript:alert(1)") is None and clean_thumb_url("not a url") is None
    assert clean_thumb_url(" /op/cm/a.do?x=1 ") == "https://www.onbid.co.kr/op/cm/a.do?x=1"
    assert clean_thumb_url("//www.onbid.co.kr/b.jpg") == "https://www.onbid.co.kr/b.jpg"
    assert clean_thumb_url("http://example.com/c.jpg") == "http://example.com/c.jpg"
    assert apt["thumb"] == ("https://www.onbid.co.kr/op/cm/syc/filemng/filemngprcs/FileMngPrcsController/dnldFile.do"
                           "?atchFileLstNo=12242123&atchSn=1&hashCrpsNo=TESTHASH&downloadImageKind=THNL_NM"), apt["thumb"]
    assert off["thumb"] == "https://www.onbid.co.kr/op/cm/syc/file.do?atchFileLstNo=2&atchSn=1&downloadImageKind=THNL_NM", off["thumb"]
    assert counts["with_thumb"] == 2, counts

    # 3-C) 물건상세(getRlstDtlInf2): 사진 원본 URL·면적·감정평가·임대차·권리 요약 파서
    detail = _fixture_detail()
    d_base = ("https://www.onbid.co.kr/op/cm/syc/filemng/filemngprcs/FileMngPrcsController/dnldFile.do"
              "?atchFileLstNo=999&atchSn=2&hashCrpsNo=HASH")
    assert clean_photo_url(None) is None and clean_photo_url("javascript:alert(1)") is None
    # 썸네일 지정(downloadImageKind)을 떼어 원본 해상도 URL 로
    assert clean_photo_url(d_base + "&downloadImageKind=THNL_NM") == d_base
    assert clean_photo_url("?downloadImageKind=THNL_NM&atchSn=2") is None
    assert clean_photo_url("u?downloadImageKind=THNL_NM&atchSn=2") is None
    assert clean_photo_url("/op/cm/img.jpg?x=1&downloadImageKind=THNL_NM") == "https://www.onbid.co.kr/op/cm/img.jpg?x=1"
    photos = normalize_photos(detail)
    assert photos == [d_base, d_base.replace("atchSn=2", "atchSn=3"),
                      "https://www.onbid.co.kr/op/cm/img.jpg?x=1"], photos
    areas = normalize_areas(detail)
    assert areas == [
        {"label": "건물", "size": "49.83㎡", "detail": "지분(총면적 50㎡ 1분의1 지분)"},
        {"label": "토지", "size": "10.40㎡"},
    ], areas
    ap = normalize_appraisals(detail)
    assert len(ap) == 2 and ap[0]["org"] == "성진감정평가사사무소" and ap[0]["date"] == "2026-04-30", ap
    assert ap[0]["amount"] == 29500 and ap[0]["url"] == "https://www.onbid.co.kr/op/cm/appraisal_a.pdf", ap
    assert ap[1]["amount"] == 29000 and ap[1]["url"] is None, ap
    le = normalize_leases(detail)
    assert len(le) == 2, le  # 자리표시 행 제외
    assert le[0]["kind"] == "전입세대주" and le[0]["movedIn"] == "2024-06-12" and le[0]["deposit"] is None, le[0]
    assert le[1]["deposit"] == 25000 and le[1]["monthly"] == 50 and le[1]["confirmed"] == "2024-05-10", le[1]
    rg = normalize_rights(detail)
    assert len(rg) == 3 and rg[0]["kind"] == "위임기관" and rg[0]["amount"] is None, rg
    assert rg[1]["kind"] == "근저당권" and rg[1]["amount"] == 4872 and rg[1]["date"] == "2025-01-07", rg[1]
    assert rg[2]["kind"] == "압류" and rg[2]["amount"] is None, rg[2]  # 설정금액 0 은 미표시
    assert normalize_occupancy(detail) == []
    occ = normalize_occupancy({"ocpyRelList": [{"ocpyDivNm": "소유자", "cltrInprNm": "홍**", "mvinYmd": None}]})
    assert occ == [{"label": "구분", "value": "소유자"}, {"label": "성명", "value": "홍**"}], occ
    assert normalize_occupancy({"ocpyRelList": ""}) == [] and normalize_occupancy({}) == []
    # 면적상세 목록이 없으면 토지·건물 면적 숫자로 대체
    assert normalize_areas({"sqmsList": [], "landSqms": 3.87, "bldSqms": 26.68}) == [
        {"label": "토지", "size": "3.87㎡"}, {"label": "건물", "size": "26.68㎡"}
    ]
    assert normalize_areas({}) == []
    assert _pbct_cdtn_from_url("https://x/y.do?pbctCdtnNo=6223778&a=1") == "6223778"
    assert _pbct_cdtn_from_url(None) is None and _pbct_cdtn_from_url("https://x/y.do") is None

    # 3-D) 상세 병합 + 실패 격리 — 실패한 물건은 기존 thumb 유지, 전체 수집은 계속
    rec1 = dict(items[0])
    apply_detail_fields(rec1, detail)
    assert rec1["photos"] == photos and rec1["leaseCount"] == 2 and rec1["areas"] == areas, rec1
    assert rec1["useNote"] == "중2층 구조의 오피스텔로 이용중임" and "인수부담" in (rec1["specialNote"] or ""), rec1
    assert "occupancy" not in rec1 and rec1["thumb"] == items[0]["thumb"]
    fake_detail_calls: list[tuple[str, Any]] = []

    def fake_detail_fetch(service_key: str, case_no: str, pbct: str | None = None):
        fake_detail_calls.append((case_no, pbct))
        if case_no == items[0]["caseNo"]:
            raise RuntimeError("상세 API 오류(테스트)")
        return detail

    d_items = [dict(items[0]), dict(items[1])]
    d_sum = fetch_details_for_items(d_items, "TESTKEY", delay=0, fetcher=fake_detail_fetch)
    assert d_sum["detail_ok"] == 1 and d_sum["detail_fail"] == 1, d_sum
    assert d_sum["with_photos"] == 1 and d_sum["photos_total"] == 3, d_sum
    assert d_sum["with_leases"] == 1 and d_sum["with_appraisals"] == 1 and d_sum["with_rights"] == 1, d_sum
    assert d_items[0]["photos"] == [] and d_items[0]["leases"] == [] and d_items[0]["leaseCount"] == 0
    assert d_items[0]["thumb"] == items[0]["thumb"], "실패해도 기존 썸네일 유지"
    assert d_items[1]["photos"] == photos and d_items[1]["leaseCount"] == 2
    assert fake_detail_calls[0][1] == "1234567" and len(fake_detail_calls) == 2, fake_detail_calls
    # 원본 사진 URL 샘플 HTTP 200 검증(가짜 HEAD)
    real_head = globals()["_head_status"]
    globals()["_head_status"] = lambda url, timeout=20: 200 if url == d_base else 404
    try:
        pv = verify_photo_urls(d_items, sample=4)
        assert pv == {"checked": 1, "ok": 1}, pv
    finally:
        globals()["_head_status"] = real_head
    doc_d = build_document(d_items, dict(counts), months=2, molit_linked=False, detail_linked=True)
    assert "onbid:B010003/OnbidRlstDtlSrvc2/getRlstDtlInf2" in doc_d["meta"]["sources"], doc_d["meta"]["sources"]

    # 3-B) 온비드 단독 모드(MOLIT 키 없음): 시세·거래량 null, marketBasis appraisal
    items2, counts2 = assemble(onbid_items(payload), [], months=2, max_items=10, today=today, molit_linked=False)
    assert len(items2) == 2 and all(r["marketBasis"] == "appraisal" and r["market"] is None for r in items2), items2

    # 4) 문서 스키마
    doc = build_document(items2, counts2, months=2, molit_linked=False)
    assert doc["meta"]["is_sample"] is False and doc["meta"]["molit_linked"] is False
    assert doc["meta"]["source_label"] == "실시간 온비드 공매 연동 · 실거래가 API 연결 대기"
    assert items2[0].get("coordBasis") is None
    json.dumps(doc, ensure_ascii=False)  # 직렬화 가능

    # 5) 지오코딩: 주소 정리·후보 단계·정밀도 판정·캐시 재사용·시도 폴백 (오프라인 fake)
    import tempfile  # noqa: PLC0415

    assert normalize_geo_addr("전남광주통합특별시 광산구 쌍암동", "광주광역시") == "광주광역시 광산구 쌍암동"
    assert normalize_geo_addr("전남광주통합특별시 광양시 광양읍", "전라남도") == "전라남도 광양시 광양읍"
    assert normalize_geo_addr("강원도 평창군 대화면", "강원특별자치도") == "강원특별자치도 평창군 대화면"
    assert split_addr_parts("경기도 성남시 중원구 성남동") == ("경기도", "성남시 중원구", "성남동")
    assert split_addr_parts("충청남도 천안시 서북구 입장면 하장리") == ("충청남도", "천안시 서북구", "하장리")
    assert extract_jibun("경기도 남양주시 다산동 6192-1 힐스테이트지금디포레 제8층 제8023호", "다산동") == "6192-1"
    assert extract_jibun("울산광역시 중구 반구동 222-10, 222-9", "반구동") == "222-10"
    cands, prov = build_geocode_candidates(
        {"region": "경기도", "addr": "경기도 남양주시 다산동",
         "title": "경기도 남양주시 다산동 6192-1 힐스테이트지금디포레 제8층 제8023호"}
    )
    assert prov == "경기도" and cands[0]["query"] == "경기도 남양주시 다산동 6192-1"
    assert cands[-1]["query"] == "경기도 남양주시" and cands[-1]["min_rank"] == 2
    ri_cands, _ = build_geocode_candidates(
        {"region": "경기도", "addr": "경기도 포천시 신북면 기지리",
         "title": "경기도 포천시 신북면 기지리 101-3 포천윤중후레쉬빌아파트 제106동 제2층 제203호"}
    )
    assert any(c["query"] == "경기도 포천시 신북면" for c in ri_cands), ri_cands
    assert nominatim_precision({"addresstype": "quarter"}) == "dong"
    assert nominatim_precision({"addresstype": "town"}) == "dong"
    assert nominatim_precision({"addresstype": "house"}) == "address"
    assert nominatim_precision({"addresstype": "city"}) == "sigungu"
    assert nominatim_precision({"addresstype": "state"}) == "province"

    fake_calls: list[str] = []

    def fake_lookup(provider: str, query: str, kind: str, level: int):
        fake_calls.append(query)
        if query.startswith("경기도 남양주시 다산동 6192-1"):
            # OSM 지번 데이터는 읍면동 중심으로 해석될 수 있다 → dong 으로 정직하게 기록
            return {"lat": 37.6123, "lng": 127.1598, "precision": "dong",
                    "display_name": "다산동, 남양주시, 경기도, 대한민국", "addresstype": "quarter"}, False
        return None, False

    real_lookup = globals()["geocode_lookup"]
    globals()["geocode_lookup"] = fake_lookup
    try:
        with tempfile.TemporaryDirectory() as td:
            cache_path = Path(td) / "geocode_cache.json"
            g_items = [
                {"region": "경기도", "addr": "경기도 남양주시 다산동",
                 "title": "경기도 남양주시 다산동 6192-1 힐스테이트지금디포레 제8층 제8023호"},
                {"region": "제주특별자치도", "addr": "제주특별자치도 제주시 없는동", "title": "제주특별자치도 제주시 없는동 1"},
            ]
            s1 = geocode_items(g_items, cache_path=cache_path, provider="nominatim")
            assert s1["geocoded"] == 2, s1
            assert g_items[0]["lat"] == 37.6123 and g_items[0]["coordBasis"] == "dong", g_items[0]
            assert g_items[1]["coordBasis"] == "province" and g_items[1]["lat"] == PROVINCE_CENTERS["제주특별자치도"][0], g_items[1]
            assert s1["breakdown"]["dong"] == 1 and s1["breakdown"]["province"] == 1, s1
            assert cache_path.exists()
            cache_doc = json.loads(cache_path.read_text(encoding="utf-8"))
            assert cache_doc["providers"] == ["nominatim"]
            n_calls = len(fake_calls)
            g_items[0]["lat"] = g_items[0]["lng"] = g_items[0]["coordBasis"] = None
            g_items[1]["lat"] = g_items[1]["lng"] = g_items[1]["coordBasis"] = None
            s2 = geocode_items(g_items, cache_path=cache_path, provider="nominatim")
            assert s2["queries_added"] == 0 and len(fake_calls) == n_calls, (s2, fake_calls)
            assert g_items[0]["coordBasis"] == "dong" and g_items[1]["coordBasis"] == "province"
            doc_geo = build_document(g_items, counts2, months=2, molit_linked=False)
            apply_geocode_meta(doc_geo, s2)
            assert doc_geo["meta"]["geocoded_count"] == 2
            assert doc_geo["meta"]["geocoded_breakdown"] == {"address": 0, "dong": 1, "sigungu": 0, "province": 1}
            assert "coordBasis" in doc_geo["meta"]["source_note"]
            assert "geocode:nominatim" in doc_geo["meta"]["sources"]
    finally:
        globals()["geocode_lookup"] = real_lookup

    # 6) 국토부 실거래 3종(아파트·오피스텔·연립다세대): 단지명 태그별 파싱 + 유형별 매칭
    offi_xml = (
        "<response><header><resultCode>000</resultCode><resultMsg>OK</resultMsg></header><body><totalCount>1</totalCount><items><item>"
        "<offiNm>남위례역 푸르지오 시티</offiNm><dealAmount>34,500</dealAmount><excluUseAr>35.433</excluUseAr>"
        "<dealYear>2026</dealYear><dealMonth>11</dealMonth><dealDay>27</dealDay><buildYear>2018</buildYear>"
        "<umdNm>창곡동</umdNm><sggCd>41131</sggCd><cdealType> </cdealType></item></items></body></response>"
    )
    rh_xml = (
        "<response><header><resultCode>000</resultCode><resultMsg>OK</resultMsg></header><body><totalCount>1</totalCount><items><item>"
        "<mhouseNm>한강빌라6차</mhouseNm><dealAmount>23,500</dealAmount><excluUseAr>44.44</excluUseAr>"
        "<dealYear>2026</dealYear><dealMonth>11</dealMonth><dealDay>30</dealDay><buildYear>1993</buildYear>"
        "<umdNm>단대동</umdNm><sggCd>41131</sggCd><cdealType> </cdealType></item></items></body></response>"
    )
    offi_trades = parse_molit_xml(offi_xml, "offiNm")
    rh_trades = parse_molit_xml(rh_xml, "mhouseNm")
    assert len(offi_trades) == 1 and offi_trades[0].apt_name == "남위례역 푸르지오 시티", offi_trades
    assert offi_trades[0].amount_man == 34500 and abs(offi_trades[0].area_sqm - 35.433) < 1e-6 and offi_trades[0].lawd_cd == "41131"
    assert len(rh_trades) == 1 and rh_trades[0].apt_name == "한강빌라6차" and rh_trades[0].amount_man == 23500, rh_trades
    base_raw = onbid_items(payload)[0]
    offi_raw = dict(
        base_raw, cltrMngNo="2026-0100-000004", pbctCdtnNo="4444444",
        onbidCltrNm="경기도 성남시 수정구 창곡동 560-1 남위례역 푸르지오 시티 제10층 제1001호",
        cltrUsgSclsCtgrNm="오피스텔", bldSqms="35.4",
    )
    villa_raw = dict(
        base_raw, cltrMngNo="2026-0100-000005", pbctCdtnNo="5555555",
        onbidCltrNm="경기도 성남시 수정구 단대동 29-10 한강빌라6차 제3층 제301호",
        cltrUsgSclsCtgrNm="다세대주택", bldSqms="44.44",
    )
    assert normalize_onbid(offi_raw).type == "오피스텔" and normalize_onbid(villa_raw).type == "빌라"
    mix_items, mix_counts = assemble(
        [base_raw, offi_raw, villa_raw],
        {"아파트": trades, "오피스텔": offi_trades, "빌라": rh_trades},
        months=2, max_items=10, today=today, molit_linked=True,
    )
    by_type = {r["type"]: r for r in mix_items}
    assert mix_counts["matched_trades"] == 3, mix_counts
    assert mix_counts["matched_trades_apt"] == 1 and mix_counts["matched_trades_offi"] == 1 and mix_counts["matched_trades_villa"] == 1, mix_counts
    assert by_type["오피스텔"]["marketBasis"] == "trades" and by_type["오피스텔"]["market"] is not None, by_type["오피스텔"]
    assert "오피스텔 실거래" in by_type["오피스텔"]["note"] and "연립다세대 실거래" in by_type["빌라"]["note"]
    assert by_type["빌라"]["marketBasis"] == "trades" and by_type["빌라"]["vol"] is not None, by_type["빌라"]
    assert str(by_type["오피스텔"]["bidDate"]).endswith("+09:00"), by_type["오피스텔"].get("bidDate")
    # 한 유형의 실거래 API가 빠져도 나머지 유형은 계속 매칭되고, 빠진 유형은 감정가 기준으로 떨어진다
    mix2, _mix2c = assemble([base_raw, offi_raw], {"아파트": trades}, months=2, max_items=10, today=today, molit_linked=True)
    offi2 = next(r for r in mix2 if r["type"] == "오피스텔")
    assert offi2["marketBasis"] == "appraisal" and "미조회" in offi2["note"], offi2
    doc3 = build_document(mix_items, mix_counts, months=2, molit_linked=True, molit_endpoints=["1613000/x/y"], molit_type_status={"아파트": "ok"})
    assert doc3["meta"]["molit_trade_status"] == {"아파트": "ok"} and "molit:1613000/x/y" in doc3["meta"]["sources"]

    # 7) HTTP 견고성: https 우선·TLS 오류 시 http 폴백·일시 오류 3회 재시도·최종 오류 메시지에 키 없음
    import io  # noqa: PLC0415

    real_urlopen = urllib.request.urlopen
    real_status = globals()["http_get_status"]

    class FakeResp:
        def __init__(self, status: int, body: bytes):
            self.status = status
            self._body = body

        def read(self) -> bytes:
            return self._body

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    seen_urls: list[str] = []

    def fake_tls(req, timeout=None, context=None):
        seen_urls.append(req.full_url.split("?", 1)[0])
        if req.full_url.startswith("https://"):
            raise urllib.error.URLError(ssl.SSLError("handshake failure"))
        return FakeResp(200, b"ok")

    urllib.request.urlopen = fake_tls
    try:
        st, body = http_get_raw_status("http://apis.data.go.kr/x/y", "serviceKey=SECRETKEY", attempts=3, backoff=0)
        assert (st, body) == (200, "ok"), (st, body)
        assert seen_urls == ["https://apis.data.go.kr/x/y", "http://apis.data.go.kr/x/y"], seen_urls

        tries: list[str] = []

        def flaky(req, timeout=None, context=None):
            tries.append(req.full_url.split("?", 1)[0])
            if len(tries) < 3:
                raise urllib.error.URLError(TimeoutError("timed out"))
            return FakeResp(200, b"ok")

        urllib.request.urlopen = flaky
        st, body = http_get_raw_status("https://apis.data.go.kr/x/y", "serviceKey=SECRETKEY", attempts=3, backoff=0)
        assert st == 200 and len(tries) == 3 and all("https://" in u for u in tries), (st, tries)

        def forbidden(req, timeout=None, context=None):
            raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, io.BytesIO(b"<OpenAPI_ServiceResponse/>"))

        urllib.request.urlopen = forbidden
        st, body = http_get_raw_status("https://apis.data.go.kr/x/y", "serviceKey=SECRETKEY", attempts=3, backoff=0)
        assert st == 403 and "OpenAPI_ServiceResponse" in body, (st, body)

        def always_timeout(req, timeout=None, context=None):
            raise TimeoutError("timed out")

        urllib.request.urlopen = always_timeout
        try:
            http_get_raw_status("https://apis.data.go.kr/x/y", "serviceKey=SECRETKEY123", attempts=2, backoff=0)
            raise AssertionError("RuntimeError expected")
        except RuntimeError as e:
            emsg = str(e)
            assert "SECRETKEY123" not in emsg and "https://apis.data.go.kr/x/y" in emsg and "timed out" in emsg, emsg

        # 기본 6회 시도: RemoteDisconnected 로 5번 실패해도 6번째에 성공하면 통과한다
        assert HTTP_MAX_ATTEMPTS == 6, HTTP_MAX_ATTEMPTS
        tries6: list[str] = []

        def flaky6(req, timeout=None, context=None):
            tries6.append(req.full_url.split("?", 1)[0])
            if len(tries6) < HTTP_MAX_ATTEMPTS:
                raise http.client.RemoteDisconnected("Remote end closed connection without response")
            return FakeResp(200, b"ok")

        urllib.request.urlopen = flaky6
        st, body = http_get_raw_status("https://apis.data.go.kr/x/slow", "serviceKey=SECRETKEY", backoff=0)
        assert st == 200 and body == "ok" and len(tries6) == 6, (st, len(tries6))

        # 지수 백오프: 지터를 빼고 보면 4→8→16→32→60(상한) 초로 증가한다
        real_jitter = random.uniform
        random.uniform = lambda a, b: 0.0  # type: ignore[assignment]
        try:
            waits = [_retry_wait(HTTP_BACKOFF_BASE, i) for i in range(1, HTTP_MAX_ATTEMPTS)]
        finally:
            random.uniform = real_jitter
        assert waits == [4.0, 8.0, 16.0, 32.0, 60.0], waits
    finally:
        urllib.request.urlopen = real_urlopen

    # 활용신청 전(403) 응답은 MolitServiceUnavailable 로 구분되어 해당 유형만 건너뛰게 한다
    globals()["http_get_status"] = lambda url, params, key, timeout=HTTP_TIMEOUT: (
        403,
        "<OpenAPI_ServiceResponse><cmmMsgHeader><errMsg>SERVICE_KEY_IS_NOT_REGISTERED_ERROR</errMsg>"
        "<returnAuthMsg>등록되지 않은 서비스키</returnAuthMsg><returnReasonCode>30</returnReasonCode></cmmMsgHeader></OpenAPI_ServiceResponse>",
    )
    try:
        try:
            _molit_request_url("K", MOLIT_RH_URLS[0], "41131", "202611", 1, "mhouseNm")
            raise AssertionError("MolitServiceUnavailable expected")
        except MolitServiceUnavailable as e:
            assert "HTTP 403" in str(e) and "SERVICE_KEY_IS_NOT_REGISTERED_ERROR" in str(e), str(e)
    finally:
        globals()["http_get_status"] = real_status

    # 8) mdfcnDt(오늘 신규)·과유찰 선필터·증분 상세 캐시·실거래 캐시
    today_str = today_kst_str(today)
    assert clean_mdfcn_dt("20261224090001") == "20261224090001"
    assert clean_mdfcn_dt("202612240900") == "20261224090000"  # 12자리 → 초 00 보충
    assert clean_mdfcn_dt("") is None and clean_mdfcn_dt("-") is None and clean_mdfcn_dt("abc") is None
    assert mdfcn_iso("20261224090001") == "2026-12-24T09:00:01+09:00" and mdfcn_iso(None) is None
    assert is_overfail_values(6, 0.9) and is_overfail_values(0, 0.299)
    assert not is_overfail_values(5, 0.30) and not is_overfail_values(2, None)

    base0 = onbid_items(payload)[0]
    ok_raw = dict(base0, cltrMngNo="2026-0100-000009", pbctCdtnNo="9000001", usbdNft="5",
                  lowstBidPrcIndctCont="156000000", mdfcnDt=today_str + "083000")  # 30%·유찰 5회 → 통과
    over_fails = dict(ok_raw, cltrMngNo="2026-0100-000010", pbctCdtnNo="9000002", usbdNft="6")
    over_low = dict(ok_raw, cltrMngNo="2026-0100-000011", pbctCdtnNo="9000003", usbdNft="0",
                    lowstBidPrcIndctCont="155000000")  # 155/520 < 0.30
    not_res = dict(base0, cltrMngNo="2026-0100-000012", pbctCdtnNo="9000004", cltrUsgSclsCtgrNm="근린생활시설",
                   cltrUsgMclsCtgrNm="상가용및업무용건물", onbidCltrNm="서울특별시 종로구 상가 101호")
    pk_stats: dict[str, Any] = {}
    pk = pick_candidates([ok_raw, over_fails, over_low, not_res], today, max_items=10, max_per_region=0, stats=pk_stats)
    assert [ob.case_no for ob, _ in pk] == ["2026-0100-000009"], pk
    assert pk_stats["skipped_overfail"] == 2 and pk_stats["skipped_not_residential"] == 1, pk_stats
    pk_items, pk_counts = assemble([r for _, r in pk], [], months=2, max_items=10, today=today, molit_linked=False, max_per_region=0)
    assert pk_counts["new_today"] == 1 and pk_counts["mdfcn_missing"] == 0 and pk_counts["emitted"] == 1, pk_counts
    pk0 = pk_items[0]
    assert pk0["mdfcnDt"] == today_str + "083000" and pk0["isNewToday"] is True, pk0
    assert pk0["updatedDate"] == mdfcn_iso(today_str + "083000") and pk0["updatedDate"].endswith("+09:00"), pk0
    old_items, old_counts = assemble([dict(ok_raw, cltrMngNo="2026-0100-000013", pbctCdtnNo="9000005", mdfcnDt="20250101090000")], [], months=2, max_items=10, today=today, molit_linked=False, max_per_region=0)
    assert old_counts["new_today"] == 0 and old_items[0]["isNewToday"] is False, old_counts
    assert old_items[0]["updatedDate"] == "2025-01-01T09:00:00+09:00", old_items[0]

    # 중복 회차 제거: 같은 caseNo의 예정 입찰 회차들은 대표 1건(가장 빠른 bidDate, 동률이면 낮은 minBid, 그다음 id 순)으로 묶고 schedules를 단다
    d5 = (today + dt.timedelta(days=5)).strftime("%Y%m%d%H%M")
    d7 = (today + dt.timedelta(days=7)).strftime("%Y%m%d%H%M")
    d9 = (today + dt.timedelta(days=9)).strftime("%Y%m%d%H%M")
    r1 = dict(ok_raw, pbctCdtnNo="9000011", lowstBidPrcIndctCont="260000000", cltrBidEndDt=d5, mdfcnDt="20261201090000")  # 가장 빠른 회차 → 대표
    r3 = dict(ok_raw, pbctCdtnNo="9000013", lowstBidPrcIndctCont="208000000", cltrBidEndDt=d7, mdfcnDt="20261201090000")  # 최저가이나 더 늦은 회차
    r2 = dict(ok_raw, pbctCdtnNo="9000012", lowstBidPrcIndctCont="208000000", cltrBidEndDt=d9, mdfcnDt=today_str + "070000")  # 최저가 동률·가장 늦은 회차
    other = dict(ok_raw, cltrMngNo="2026-0100-000014", pbctCdtnNo="9000014", cltrBidEndDt=d5, mdfcnDt="20261201090000")
    dupe_stats: dict[str, Any] = {}
    dupe_pk = pick_candidates([r1, r3, r2, other], today, max_items=10, max_per_region=0, stats=dupe_stats)
    assert sorted(ob.case_no for ob, _ in dupe_pk) == ["2026-0100-000009", "2026-0100-000014"], dupe_pk
    assert dupe_stats["eligible_rows_pre_dedup"] == 4 and dupe_stats["unique_properties"] == 2, dupe_stats
    assert dupe_stats["skipped_duplicate_rounds"] == 2 and dupe_stats["multi_round_properties"] == 1, dupe_stats
    sg = {ob.id: ob.schedule_group for ob, _ in dupe_pk if len(ob.schedule_group) > 1}
    dupe_items, dupe_counts = assemble(
        [r for _, r in dupe_pk], [], months=2, max_items=10, today=today,
        molit_linked=False, max_per_region=0, schedule_groups=sg,
    )
    rep = next(r for r in dupe_items if r["caseNo"] == "2026-0100-000009")
    assert rep["id"] == "onbid-2026-0100-000009-9000011" and rep["minBid"] == 26000 and rep["dday"] == 5, rep
    assert [s["round"] for s in rep["schedules"]] == [1, 2, 3], rep["schedules"]
    assert [s["minBid"] for s in rep["schedules"]] == [26000, 20800, 20800] and [s["dday"] for s in rep["schedules"]] == [5, 7, 9], rep["schedules"]
    assert rep["schedules"][0]["id"] == "onbid-2026-0100-000009-9000011" and rep["schedules"][2]["id"] == "onbid-2026-0100-000009-9000012", rep["schedules"]
    assert rep["schedules"][0]["bidDate"].endswith("+09:00") and rep["schedules"][0]["bidDate"] == rep["bidDate"], rep["schedules"]
    assert rep["schedules"][0]["minBid"] == rep["minBid"] and rep["schedules"][0]["dday"] == rep["dday"], rep  # 대표 = schedules[0]
    assert rep["schedules"][0]["bidDate"] < rep["schedules"][1]["bidDate"] < rep["schedules"][2]["bidDate"], rep["schedules"]
    assert rep["isNewToday"] is True and rep["mdfcnDt"] == today_str + "070000", rep  # 그룹 내 오늘 갱신(r2) + 가장 최신 mdfcnDt
    other_it = next(r for r in dupe_items if r["caseNo"] == "2026-0100-000014")
    assert len(other_it["schedules"]) == 1 and other_it["schedules"][0]["round"] == 1 and other_it["isNewToday"] is False, other_it
    assert dupe_counts["with_schedules"] == 2 and dupe_counts["multi_round_items"] == 1, dupe_counts
    # 대표 회차 = schedules[0] 자동 점검(validate_items)도 통과해야 한다
    v_sum = validate_items(dupe_items, max_items=0)
    assert v_sum["schedule0_mismatch"] == 0 and v_sum["schedule_unsorted"] == 0, v_sum
    # 타이브레이크: 같은 bidDate면 minBid가 낮은 쪽, 둘 다 같으면 id 오름차순
    _tb_base = dict(id="onbid-2026-0100-000009-9000021", title=ok_raw["onbidCltrNm"], addr="", region=None, sgg_code=None,
                    type="빌라", appraisal_man=10000, min_bid_man=5000, bid_end=parse_bid_end(d7), fails=1,
                    area_sqm=None, court="", case_no="2026-0100-000009", source_url=None, price_ratio=0.5)
    _tb = OnbidNorm(**_tb_base)
    _tb_hi = OnbidNorm(**dict(_tb_base, id="onbid-2026-0100-000009-9000022", min_bid_man=6000))
    assert pick_group_representative([(_tb_hi, {}), (_tb, {})])[0].id.endswith("9000021")
    # 같은 bidDate 회차가 둘 이상이어도 schedules 정렬키(bidDate, minBid, id)가 대표 선정과 같아 schedules[0] == 대표
    assert sorted([_tb_hi, _tb], key=_round_order_key)[0].id.endswith("9000021"), "same-day tie must sort by minBid"
    _tb_a = OnbidNorm(**dict(_tb_base, id="onbid-2026-0100-000009-9000023"))
    assert pick_group_representative([(_tb, {}), (_tb_a, {})])[0].id.endswith("9000021")  # 같은 날·같은 가격 → id 오름차순
    # 제목 중복은 합치지 않고 점검 수치로만 남긴다(다른 caseNo면 다른 물건) — 여기서는 other가 같은 제목이라 1건
    assert dupe_counts["unique_case_no"] == 2 and dupe_counts["unique_titles"] == 1 and dupe_counts["duplicate_titles"] == 1, dupe_counts
    # caseNo가 비어 있을 때만 정규화 제목 키로 폴백
    _nt = dict(id="x", title="제목  A ", addr="", region=None, sgg_code=None, type="빌라", appraisal_man=1,
               min_bid_man=1, bid_end=None, fails=0, area_sqm=None, court="", case_no="", source_url=None, price_ratio=None)
    assert case_group_key(OnbidNorm(**_nt)) == case_group_key(OnbidNorm(**dict(_nt, id="y", title="제목 a"))) == "title:제목 a"
    assert case_group_key(OnbidNorm(**dict(_nt, case_no="2026-0100-000009"))) == "case:2026-0100-000009"

    # 증분 상세 캐시: 이미 상세가 채워진 물건은 fetcher 호출 없이 기존 상세 필드를 재사용한다
    cached_rec = dict(pk0)
    cached_rec.update({"photos": photos, "areas": areas, "appraisals": ap, "leases": le,
                       "leaseCount": len(le), "rightsList": rg, "detailFetched": True})
    prev_map = {cached_rec["id"]: cached_rec}
    inc_calls: list[str] = []

    def counting_fetch(service_key: str, case_no: str, pbct: str | None = None):
        inc_calls.append(case_no)
        return detail

    fresh = [dict(pk0), dict(old_items[0])]
    c_sum = fetch_details_for_items(fresh, "TESTKEY", delay=0, fetcher=counting_fetch, previous=prev_map)
    assert c_sum["detail_cached"] == 1 and c_sum["detail_fetched"] == 1 and c_sum["detail_ok"] == 1, c_sum
    assert inc_calls == [old_items[0]["caseNo"]], inc_calls
    assert fresh[0]["photos"] == photos and fresh[0]["leaseCount"] == 2 and fresh[0]["areas"] == areas, fresh[0]
    assert fresh[1]["photos"] == photos and fresh[1]["detailFetched"] is True, fresh[1]
    # 플래그 없는 예전 레코드: photos/areas/appraisals 중 하나라도 있으면 재사용, 실패(빈 배열)만 있으면 다시 조회
    legacy_ok = {"id": fresh[0]["id"], "photos": photos, "areas": areas, "appraisals": ap, "leases": [], "rightsList": []}
    legacy_fail = {"id": fresh[1]["id"], "photos": [], "areas": [], "appraisals": [], "leases": [], "rightsList": []}
    assert detail_cache_filled(legacy_ok) and not detail_cache_filled(legacy_fail) and not detail_cache_filled(None)
    inc_calls.clear()
    fresh2 = [dict(pk0), dict(old_items[0])]
    c_sum2 = fetch_details_for_items(
        fresh2, "TESTKEY", delay=0, fetcher=counting_fetch,
        previous={fresh2[0]["id"]: legacy_ok, fresh2[1]["id"]: legacy_fail},
    )
    assert c_sum2["detail_cached"] == 1 and c_sum2["detail_fetched"] == 1 and inc_calls == [old_items[0]["caseNo"]], (c_sum2, inc_calls)
    # 회차가 바뀌어 id가 달라도 같은 caseNo의 기존 상세는 재사용한다(중복 회차 제거 뒤 대표 회차가 바뀌어도 API 재호출 없음)
    prev_other_round = dict(cached_rec, id="onbid-2026-0100-000009-9999999")
    fresh3 = [dict(pk0)]
    inc_calls.clear()
    c_sum3 = fetch_details_for_items(
        fresh3, "TESTKEY", delay=0, fetcher=counting_fetch,
        previous={prev_other_round["id"]: prev_other_round},
        previous_by_case={pk0["caseNo"]: prev_other_round},
    )
    assert c_sum3["detail_cached"] == 1 and c_sum3["detail_cached_by_case"] == 1 and c_sum3["detail_fetched"] == 0, c_sum3
    assert inc_calls == [] and fresh3[0]["photos"] == photos and fresh3[0]["leaseCount"] == 2, (inc_calls, fresh3[0])

    # 실거래 캐시: 지난 달은 캐시 재사용, 이번 달은 매번 새로 조회, 일시 오류는 그 시군구·월만 건너뛰되 캐시 값 유지
    ymds_test = recent_trade_months(3)
    assert len(ymds_test) == 3 and ymds_test[0] == now_kst().strftime("%Y%m"), ymds_test
    t_rows = [trade_row(t) for t in trades]
    assert trade_from_row("41131", "202611", t_rows[0]).apt_name == trades[0].apt_name
    assert trade_from_row("41131", "202611", ["", 1, 2]) is None
    tcache: dict[str, Any] = {"version": 1, "entries": {}}
    t_calls: list[tuple[str, str, str, int]] = []
    two_trade_xml = FIXTURE_MOLIT_XML.replace("<totalCount>3</totalCount>", "<totalCount>2</totalCount>")
    real_molit_req = globals()["_molit_request"]

    def fake_molit_request(service_key, lawd, ymd, page, name_tag="aptNm", urls=MOLIT_URLS, kind="아파트"):
        t_calls.append((kind, lawd, ymd, page))
        return two_trade_xml, 2

    globals()["_molit_request"] = fake_molit_request
    try:
        dirty = [False]
        ts1: dict[str, int] = {}
        g1 = fetch_molit("K", ["41131"], 3, cache=tcache, cache_dirty=dirty, stats=ts1)
        assert len(g1) == 6 and ts1.get("fetched") == 3 and ts1.get("cache_hits", 0) == 0 and dirty[0], (len(g1), ts1)
        assert len(t_calls) == 3 and len(tcache["entries"]) == 3, (t_calls, tcache["entries"].keys())
        dirty[0] = False
        ts2: dict[str, int] = {}
        g2 = fetch_molit("K", ["41131"], 3, cache=tcache, cache_dirty=dirty, stats=ts2)
        assert len(g2) == 6 and ts2["cache_hits"] == 2 and ts2["fetched"] == 1, ts2
        assert len(t_calls) == 4 and t_calls[-1][2] == ymds_test[0], t_calls

        def flaky_molit_request(service_key, lawd, ymd, page, name_tag="aptNm", urls=MOLIT_URLS, kind="아파트"):
            raise RuntimeError("국토부 API HTTP 429")

        globals()["_molit_request"] = flaky_molit_request
        ts3: dict[str, int] = {}
        g3 = fetch_molit("K", ["41131"], 3, cache=tcache, stats=ts3)
        # 지난 달 2개는 캐시에서 오고, 이번 달 1건이 실패 → 캐시 값(1건분) 유지
        assert ts3["failed"] == 1 and ts3["stale_cache_used"] == 1 and ts3["cache_hits"] == 2 and len(g3) == 6, (ts3, len(g3))
        # 캐시가 없는 시군구는 실패해도 빈 값으로 계속 진행한다
        globals()["_molit_request"] = fake_molit_request
        globals()["_molit_request"] = flaky_molit_request
        ts4: dict[str, int] = {}
        g4 = fetch_molit("K", ["99999"], 3, cache=tcache, stats=ts4)
        assert g4 == [] and ts4["failed"] == 3 and ts4.get("stale_cache_used", 0) == 0, ts4
    finally:
        globals()["_molit_request"] = real_molit_req
    tcache["entries"]["아파트:41131:202001"] = {"trades": []}
    assert prune_trades_cache(tcache, 3) == 1 and "아파트:41131:202001" not in tcache["entries"]
    with tempfile.TemporaryDirectory() as td:
        tp = Path(td) / "trades_cache.json"
        save_trades_cache(tp, tcache)
        loaded_tc = load_trades_cache(tp)
        assert set(loaded_tc["entries"].keys()) == set(tcache["entries"].keys()) and loaded_tc["version"] == 1
        assert "serviceKey" not in tp.read_text(encoding="utf-8")

    # ── 건축물대장: 세대수·호수 등급, 15+10점 분할, 빌라·미확인 중립, 주소 번지 파싱 ──
    for c, want in ((1000, (10.0, "대단지")), (999, (8.5, "양호")), (500, (8.5, "양호")), (499, (6.5, "보통")),
                    (300, (6.5, "보통")), (299, (4.0, "소규모")), (100, (4.0, "소규모")), (99, (1.5, "나홀로")), (1, (1.5, "나홀로"))):
        assert size_grade("아파트", c) == want, (c, size_grade("아파트", c))
    for c, want in ((300, (10.0, "대단지")), (299, (8.5, "양호")), (150, (8.5, "양호")), (149, (6.5, "보통")),
                    (100, (6.5, "보통")), (99, (4.0, "소규모")), (50, (4.0, "소규모")), (49, (1.5, "나홀로"))):
        assert size_grade("오피스텔", c) == want, (c, size_grade("오피스텔", c))
    assert size_grade("빌라", 500) is None and size_grade("아파트", 0) is None and size_grade("아파트", None) is None
    # 빌라·미확인은 감점 없는 중립 6.5/10
    assert size_score10("빌라", 20) == SIZE_NEUTRAL_SCORE == 6.5
    assert size_score10("아파트", None) == 6.5 and size_score10("오피스텔", 0) == 6.5
    assert size_score10("아파트", 1200) == 10.0 and size_score10("오피스텔", 200) == 8.5
    # 15+10 분할: 밸런스형(25점)이면 실거래량 x/15 + 규모 y/10, 합은 기존 25점 그대로
    t_c, s_c, t_w, s_w = volume_scale_split(100, 10.0, 25)
    assert abs(t_c - 15) < 1e-9 and abs(s_c - 10) < 1e-9 and t_w == 15 and s_w == 10, (t_c, s_c)
    t_c, s_c, _, _ = volume_scale_split(45, 10.0, 25)  # 실거래 미매칭 아파트(45%) + 1000세대 이상
    assert abs(t_c - 6.75) < 1e-9 and abs(s_c - 10.0) < 1e-9 and abs(t_c + s_c - 16.75) < 1e-9
    t_c, s_c, _, _ = volume_scale_split(40, 1.5, 25)   # 실거래 40% + 100세대 미만 나홀로
    assert abs(t_c - 6.0) < 1e-9 and abs(s_c - 1.5) < 1e-9
    t_c, s_c, _, _ = volume_scale_split(25, SIZE_NEUTRAL_SCORE, 25)  # 빌라·미확인: 중립
    assert abs(t_c - 3.75) < 1e-9 and abs(s_c - 6.5) < 1e-9 and (t_c + s_c) >= 25 * 25 / 100  # 기존 6.25점보다 낮지 않다
    assert volume_scale_split(100, 10.0, 32)[2:] == (32 * 15 / 25, 32 * 10 / 25)  # 다른 프리셋도 같은 15:10 비율
    # PNU(19자리) → 조회 키
    p1 = parcel_from_raw({"ltnoPnu": "1174010500004130037"}, "서울특별시 강동구 길동 413-37 아스테르오피스텔")
    assert p1 and p1["source"] == "pnu" and p1["key"] == "11740|10500|0|0413|0037" and p1["pnu"] == "1174010500004130037", p1
    # ltnoPnu가 없으면 주소(시·도+시군구+읍면동) + 제목 지번으로 유도
    fake_map = {"강원특별자치도원주시우산동": "5213034025", "충청북도음성군대소읍": "4377025625"}
    p2 = parcel_from_raw(
        {"lctnSdnm": "강원특별자치도", "lctnSggnm": "원주시", "lctnEmdNm": "우산동"},
        "강원특별자치도 원주시 우산동 86-1 원주퍼스티지더올림 534호 오피스텔", fake_map,
    )
    assert p2 and p2["source"] == "addr" and p2["key"] == "52130|34025|0|0086|0001" and len(p2["pnu"]) == 19, p2
    p3 = parcel_from_raw(
        {"lctnSdnm": "충청북도", "lctnSggnm": "음성군", "lctnEmdNm": "대소읍"},
        "충청북도 음성군 대소읍 대풍리 산 34-1 공동주택용지", fake_map,
    )
    assert p3 and p3["key"] == "43770|25625|1|0034|0001", p3
    assert parse_jibun_from_title("전남광주통합특별시 순천시 해룡면 상삼리 691 청솔아파트 104동 409호", "해룡면") == ("0", "0691", "0000")
    assert parse_jibun_from_title("부산광역시 사하구 하단동 618-11 외 1104호 오피스텔", "하단동") == ("0", "0618", "0011")
    # 도로명 제목만 있는 물건: 온비드 상세의 지번주소(zadrNm)로 지번을 읽는다
    fake_map["경상북도경산시대평동"] = "4719034025"
    p4 = parcel_from_raw(
        {"lctnSdnm": "경상북도", "lctnSggnm": "경산시", "lctnEmdNm": "대평동"},
        "경상북도 경산시 강변동로 288, 제7층 제712호 (대평동, 정평역리버뷰엘) 오피스텔", fake_map,
        addr_text="경상북도 경산시 대평동 437-2 제15층 제1514호",
    )
    assert p4 and p4["key"] == "47190|34025|0|0437|0002", p4
    assert parcel_from_raw({"lctnSdnm": "경상북도", "lctnSggnm": "경산시", "lctnEmdNm": "대평동"}, "경상북도 경산시 강변동로 288", fake_map) is None
    _mp = [{"id": "m1", "caseNo": "c-1", "type": "오피스텔", "title": "경상북도 경산시 강변동로 288, 제7층 제712호 (대평동) 오피스텔", "sourceUrl": "https://x?pbctCdtnNo=777", "pnu": None, "_parcel": None, "_loc": {"sdnm": "경상북도", "sggnm": "경산시", "emd": "대평동"}}]
    _ps = resolve_missing_parcels(_mp, "K", previous={}, delay=0, fetcher=lambda k, c, p: {"zadrNm": "경상북도 경산시 대평동 437-2 제15층 제1514호"})
    assert _ps["parcel_from_detail"] == 1 and len(_mp[0]["pnu"]) == 19 and _mp[0]["_parcel"]["key"].endswith("|0|0437|0002") and _mp[0]["jibunAddr"].endswith("제1514호"), (_ps, _mp[0])
    _mp2 = [{"id": "m1", "caseNo": "c-1", "type": "오피스텔", "title": "x", "pnu": None, "_parcel": None}]
    _ps2 = resolve_missing_parcels(_mp2, "K", previous={"m1": {"pnu": "4719034025004370002"}}, delay=0, fetcher=lambda k, c, p: None)
    assert _ps2["parcel_from_prev"] == 1 and _mp2[0]["_parcel"]["key"] == "47190|34025|0|0437|0002", _ps2
    assert parse_jibun_from_title("강원특별자치도 원주시 우산동", "우산동") is None
    assert parcel_from_raw({}, "주소 없음") is None
    # 실제 법정동코드 표(있으면) — 전남광주통합특별시 등 현재 명칭 포함
    _bm = load_bjdong_map()
    if _bm:
        assert _bm.get("서울특별시종로구청운동") == "1111010100"
        assert _bm.get("전남광주통합특별시순천시해룡면", "").startswith("12150")
    # 총괄표제부 우선 · 표제부 합산(부속·일반건축물 제외)
    rec1 = summarize_building_info(
        [{"hhldCnt": "491", "hoCnt": "0", "totPkngCnt": "356", "useAprDay": "20041215", "bldNm": "산수화아파트"}], [])
    assert rec1["status"] == "ok" and rec1["source"] == "recap" and rec1["hhldCnt"] == 491 and rec1["parkCnt"] == 356
    assert rec1["useAprDay"] == "20041215" and rec1["name"] == "산수화아파트", rec1
    trows = [
        {"regstrKindCdNm": "표제부", "mainAtchGbCd": "0", "mgmBldrgstPk": "1", "hhldCnt": "50", "hoCnt": "0", "indrAutoUtcnt": "10", "oudrAutoUtcnt": "5", "useAprDay": "20041215", "bldNm": "테스트아파트"},
        {"regstrKindCdNm": "표제부", "mainAtchGbCd": "0", "mgmBldrgstPk": "2", "hhldCnt": "30", "hoCnt": "0", "indrAutoUtcnt": "0", "oudrAutoUtcnt": "7", "useAprDay": "20050101", "bldNm": "테스트아파트"},
        {"regstrKindCdNm": "표제부", "mainAtchGbCd": "0", "mgmBldrgstPk": "2", "hhldCnt": "30", "hoCnt": "0", "indrAutoUtcnt": "0", "oudrAutoUtcnt": "7", "useAprDay": "20050101"},  # 중복
        {"regstrKindCdNm": "표제부", "mainAtchGbCd": "1", "mgmBldrgstPk": "3", "hhldCnt": "999", "hoCnt": "0"},  # 부속건축물
        {"regstrKindCdNm": "일반건축물", "mainAtchGbCd": "0", "mgmBldrgstPk": "4", "hhldCnt": "5", "hoCnt": "0"},  # 일반건축물
    ]
    tinfo = summarize_building_info([], trows)
    assert tinfo["status"] == "ok" and tinfo["source"] == "title" and tinfo["hhldCnt"] == 80, tinfo
    assert tinfo["parkCnt"] == 22 and tinfo["useAprDay"] == "20041215" and tinfo["name"] == "테스트아파트", tinfo
    assert summarize_building_info([], [{"regstrKindCdNm": "표제부", "mainAtchGbCd": "0", "hhldCnt": "0", "hoCnt": "0"}])["status"] == "not_found"
    # 유형별 뷰: 아파트=hhldCnt, 오피스텔=hoCnt(0이면 hhldCnt 폴백), 빌라·미확인=중립 6.5
    v_apt = building_view_for_item("아파트", dict(rec1, key="k"))
    assert v_apt["status"] == "ok" and v_apt["count"] == 491 and v_apt["unit"] == "세대" and v_apt["grade"] == "보통" and v_apt["score"] == 6.5, v_apt
    v_off = building_view_for_item("오피스텔", {"status": "ok", "source": "title", "hhldCnt": 0, "hoCnt": 48, "key": "k"})
    assert v_off["count"] == 48 and v_off["unit"] == "실" and v_off["grade"] == "나홀로" and v_off["score"] == 1.5, v_off
    v_off_fb = building_view_for_item("오피스텔", {"status": "ok", "source": "recap", "hhldCnt": 220, "hoCnt": 0, "key": "k"})
    assert v_off_fb["count"] == 220 and v_off_fb["grade"] == "양호" and v_off_fb["score"] == 8.5, v_off_fb
    v_villa = building_view_for_item("빌라", {"status": "ok", "hhldCnt": 1500, "hoCnt": 0})
    assert v_villa["status"] == "neutral" and v_villa["score"] == 6.5 and v_villa["count"] is None, v_villa
    v_unk = building_view_for_item("아파트", {"status": "not_found", "key": "k"})
    assert v_unk["status"] == "not_found" and v_unk["score"] == 6.5 and v_unk["count"] is None, v_unk
    # enrich_buildings — 캐시·실패 비캐시·이전값 유지
    with tempfile.TemporaryDirectory() as td:
        cp = Path(td) / "building_cache.json"
        calls = []

        def fake_bldg(parcel, key):
            calls.append(parcel["key"])
            if parcel["key"] == "43770|25625|0|0582|0007":
                return {"status": "ok", "source": "recap", "hhldCnt": 491, "hoCnt": 0, "parkCnt": 356, "useAprDay": "20041215", "name": "산수화아파트"}
            if parcel["key"] == "11740|10500|0|0413|0037":
                return {"status": "ok", "source": "title", "hhldCnt": 0, "hoCnt": 48, "parkCnt": 1, "useAprDay": "20180521", "name": "아스테르 오피스텔"}
            raise RuntimeError("boom")

        _b_items = [
            {"id": "a", "type": "아파트", "_parcel": parcel_from_raw({"ltnoPnu": "4377025625005820007"}, "")},
            {"id": "b", "type": "오피스텔", "_parcel": parcel_from_raw({"ltnoPnu": "1174010500004130037"}, "")},
            {"id": "c", "type": "빌라", "_parcel": parcel_from_raw({"ltnoPnu": "4377025625009910001"}, "")},
            {"id": "d", "type": "아파트", "_parcel": parcel_from_raw({"ltnoPnu": "4377025625009990009"}, "")},
        ]
        bs1 = enrich_buildings(_b_items, "K", cache_path=cp, delay=0, fetcher=fake_bldg)
        assert bs1["bldg_target"] == 3 and bs1["bldg_ok"] == 2 and bs1["bldg_villa"] == 1 and bs1["bldg_failed"] == 1, bs1
        assert all("_parcel" not in it for it in _b_items)
        assert _b_items[0]["bldg"]["count"] == 491 and _b_items[0]["bldg"]["grade"] == "보통" and _b_items[0]["bldg"]["parkCnt"] == 356
        assert _b_items[1]["bldg"]["count"] == 48 and _b_items[1]["bldg"]["grade"] == "나홀로"
        assert _b_items[2]["bldg"]["status"] == "neutral" and _b_items[2]["bldg"]["score"] == 6.5
        assert _b_items[3]["bldg"]["status"] == "not_found" and _b_items[3]["bldg"]["score"] == 6.5
        _c1 = load_bldg_cache(cp)
        assert "43770|25625|0|0582|0007" in _c1["entries"] and "43770|25625|0|0991|0001" not in _c1["entries"]
        assert "43770|25625|0|0999|0009" not in _c1["entries"], "API 실패는 캐시에 남기지 않는다"
        assert "serviceKey" not in cp.read_text(encoding="utf-8") and "K" != _c1["entries"]["43770|25625|0|0582|0007"].get("key")
        # 두 번째 실행: 확인된 것은 캐시 적중(API 재호출 없음), 실패했던 것만 다시 호출
        calls.clear()
        _b2 = [
            {"id": "a", "type": "아파트", "_parcel": parcel_from_raw({"ltnoPnu": "4377025625005820007"}, "")},
            {"id": "b", "type": "오피스텔", "_parcel": parcel_from_raw({"ltnoPnu": "1174010500004130037"}, "")},
            {"id": "d", "type": "아파트", "_parcel": parcel_from_raw({"ltnoPnu": "4377025625009990009"}, "")},
        ]
        bs2 = enrich_buildings(_b2, "K", cache_path=cp, delay=0, fetcher=fake_bldg)
        assert bs2["bldg_cache_hits"] == 2 and bs2["bldg_fetched"] == 0 and bs2["bldg_failed"] == 1, bs2
        assert calls == ["43770|25625|0|0999|0009"], calls
        # API 실패 시 이전 properties.json 의 bldg 결과로 유지
        prev = {"a": {"caseNo": "c1", "bldg": dict(_b_items[0]["bldg"])}}
        _b3 = [{"id": "zzz", "caseNo": "c1", "type": "아파트", "_parcel": parcel_from_raw({"ltnoPnu": "4377025625005820007"}, "")}]
        busy_dir = Path(td) / "empty_cache.json"

        def boom_bldg(parcel, key):
            raise RuntimeError("boom")

        bs3 = enrich_buildings(_b3, "K", cache_path=busy_dir, delay=0, previous=prev, fetcher=boom_bldg)
        # 이전 properties.json 의 bldg 가 캐시로 시드되거나(cache_hits) 실패 시 이전값 유지(reused_prev) — 어느 쪽이든 API 실패에도 491 유지
        assert bs3["bldg_fetched"] == 0 and bs3["bldg_ok"] == 1 and (bs3["bldg_cache_hits"] == 1 or bs3["bldg_reused_prev"] == 1), bs3
        assert _b3[0]["bldg"]["status"] == "ok" and _b3[0]["bldg"]["count"] == 491, _b3[0]
        gs = bldg_grade_summary(_b_items)
        assert gs["아파트"]["total"] == 2 and gs["아파트"]["matched"] == 1 and gs["아파트"]["grades"]["미확인"] == 1, gs
        assert gs["오피스텔"]["grades"]["나홀로"] == 1, gs

    print("[self-test] OK — 키 인코딩·파서·정규화·실거래 3종 매칭·HTTP 재시도·온비드 단독 모드·지오코딩·건축물대장 세대수·15+10 배점 검증 통과")
    print(json.dumps(apt, ensure_ascii=False, indent=2))
    return 0


# ──────────────────────────────────────────────────────────────────────────
# main
# ──────────────────────────────────────────────────────────────────────────
def geocode_only(args: argparse.Namespace) -> int:
    """기존 properties.json 의 물건 좌표만 보강(온비드·국토부 재수집 없음)."""
    path: Path = args.out
    if not path.exists():
        print(f"[오류] {path} 파일이 없습니다.", file=sys.stderr)
        return 1
    doc = json.loads(path.read_text(encoding="utf-8"))
    items = doc.get("items")
    if not isinstance(items, list) or not items:
        print("[오류] items 가 비어 있어 지오코딩할 물건이 없습니다.", file=sys.stderr)
        return 1
    provider = detect_geocode_provider()
    log(f"[geocode] 기존 {len(items)}건 지오코딩 시작 — 제공자 {provider} · 캐시 {args.geocode_cache.name}")
    summary = geocode_items(items, cache_path=args.geocode_cache, refresh=args.refresh_geocode)
    apply_geocode_meta(doc, summary)
    b = summary["breakdown"]
    log(
        f"[geocode] 완료 {summary['geocoded']}/{summary['total']}건 · "
        f"address={b['address']} dong={b['dong']} sigungu={b['sigungu']} province={b['province']} · "
        f"신규 질의 {summary['queries_added']}건"
    )
    if args.dry_run:
        print(json.dumps({"meta": doc["meta"], "sample_items": items[:2]}, ensure_ascii=False, indent=2))
        print("[dry-run] 파일 미기록")
        return 0
    write_json_atomic(path, doc)
    print(f"[완료] {path} 지오코딩 반영 — {summary['geocoded']}/{summary['total']}건")
    return 0


def detail_only(args: argparse.Namespace) -> int:
    """기존 properties.json 의 물건상세(사진·면적·감정평가·권리/임대차)만 다시 받아 병합(목록·실거래·지오코딩 재수집 없음)."""
    path: Path = args.out
    if not path.exists():
        print(f"[오류] {path} 파일이 없습니다.", file=sys.stderr)
        return 1
    doc = json.loads(path.read_text(encoding="utf-8"))
    items = doc.get("items")
    if not isinstance(items, list) or not items:
        print("[오류] items 가 비어 있어 상세를 조회할 물건이 없습니다.", file=sys.stderr)
        return 1
    onbid_key = (os.environ.get("ONBID_API_KEY") or "").strip()
    if not onbid_key:
        print("[오류] 환경변수 ONBID_API_KEY 가 없어 물건상세를 조회할 수 없습니다.", file=sys.stderr)
        return 1
    log(f"[detail] 기존 {len(items)}건 물건상세 조회 시작… (간격 {args.detail_delay}s)")
    summary = fetch_details_for_items(items, onbid_key, delay=args.detail_delay)
    log(
        f"[detail] 완료 성공={summary['detail_ok']} 실패={summary['detail_fail']} · "
        f"사진={summary['with_photos']}건(총 {summary['photos_total']}장) · 면적={summary['with_areas']} · "
        f"감정평가={summary['with_appraisals']} · 임대차={summary['with_leases']} · 권리={summary['with_rights']} · 점유={summary['with_occupancy']}"
    )
    pv = verify_photo_urls(items, args.photo_check_sample)
    log(f"[photo] 원본 사진 URL 샘플 HTTP 200 = {pv['ok']}/{pv['checked']}")
    meta = doc.setdefault("meta", {})
    counts = meta.setdefault("counts", {})
    counts.update(summary)
    counts["photo_sample_checked"] = pv["checked"]
    counts["photo_sample_ok"] = pv["ok"]
    srcs = meta.setdefault("sources", [])
    detail_src = "onbid:B010003/OnbidRlstDtlSrvc2/getRlstDtlInf2"
    if detail_src not in srcs:
        srcs.append(detail_src)
    if args.dry_run:
        print(json.dumps({"meta": meta, "sample_items": items[:2]}, ensure_ascii=False, indent=2))
        print("[dry-run] 파일 미기록")
        return 0
    write_json_atomic(path, doc)
    print(f"[완료] {path} 물건상세 반영 — 사진 {summary['with_photos']}건 / {summary['photos_total']}장")
    return 0


def load_previous_items(path: Path) -> dict[str, dict[str, Any]]:
    """기존 data/properties.json 의 id→레코드 맵(증분 캐시 재사용용). 없거나 깨졌으면 빈 맵."""
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    items = doc.get("items") if isinstance(doc, dict) else None
    if not isinstance(items, list):
        return {}
    return {str(it.get("id")): it for it in items if isinstance(it, dict) and it.get("id")}


PICK_STAT_KEYS = (
    "skipped_equity", "skipped_not_residential", "skipped_closed_stat", "skipped_no_price",
    "skipped_period", "skipped_overfail", "eligible_rows_pre_dedup", "skipped_duplicate_rounds",
    "unique_properties", "multi_round_properties", "eligible_residential",
)


def validate_items(items: list[dict[str, Any]], max_items: int, onbid_pages: int | None = None) -> dict[str, int]:
    """중복 회차 제거 결과 점검 — id·caseNo 중복은 0이어야 하고, 요청 건수를 채웠는지 출력·확인한다."""
    ids = Counter(str(r.get("id") or "") for r in items)
    cases = Counter(str(r.get("caseNo") or "").strip() for r in items if str(r.get("caseNo") or "").strip())
    titles = Counter(str(r.get("title") or "").strip() for r in items)
    dup_ids = sorted(k for k, v in ids.items() if v > 1)
    dup_cases = sorted(k for k, v in cases.items() if v > 1)
    dup_title_rows = sum(v - 1 for v in titles.values() if v > 1)
    with_schedules = sum(1 for r in items if r.get("schedules"))
    multi_round = sum(1 for r in items if len(r.get("schedules") or []) > 1)
    # 대표 회차 점검: 모든 회차 보유 물건에서 대표(id·bidDate·minBid·dday)가 schedules[0](가장 빠른 입찰 회차)과 일치해야 한다
    schedule0_match = 0
    schedule0_mismatch = 0
    schedule_unsorted = 0
    for r in items:
        sc = r.get("schedules") or []
        if not sc:
            continue
        first = sc[0]
        if (
            first.get("id") == r.get("id")
            and first.get("bidDate") == r.get("bidDate")
            and first.get("minBid") == r.get("minBid")
            and first.get("dday") == r.get("dday")
        ):
            schedule0_match += 1
        else:
            schedule0_mismatch += 1
        dates = [s.get("bidDate") or "" for s in sc]
        rounds = [s.get("round") for s in sc]
        if dates != sorted(dates) or rounds != list(range(1, len(sc) + 1)):
            schedule_unsorted += 1
    multi_first_match = sum(
        1 for r in items
        if len(r.get("schedules") or []) > 1 and (r["schedules"][0].get("id") == r.get("id"))
    )
    summary = {
        "items": len(items),
        "unique_ids": len(ids),
        "unique_case_no": len(cases),
        "unique_titles": len(titles),
        "duplicate_ids": len(dup_ids),
        "duplicate_case_no": len(dup_cases),
        "duplicate_title_rows": dup_title_rows,
        "with_schedules": with_schedules,
        "multi_round_items": multi_round,
        "schedule0_match": schedule0_match,
        "schedule0_mismatch": schedule0_mismatch,
        "multi_round_first_match": multi_first_match,
        "schedule_unsorted": schedule_unsorted,
    }
    log(
        f"      [검증] items={len(items)}/{max_items} · 고유 id={len(ids)} · 고유 caseNo={len(cases)} "
        f"(caseNo 중복 {len(dup_cases)}건) · 고유 title={len(titles)} (title 중복 {dup_title_rows}건) · "
        f"schedules 보유 {with_schedules}건(2회차 이상 {multi_round}건) · 대표=schedules[0] {schedule0_match}/{with_schedules}건"
        f"(다회차 {multi_first_match}/{multi_round}건)"
    )
    if dup_ids or dup_cases:
        raise RuntimeError(
            f"중복 물건이 남아 있습니다 — id 중복 {len(dup_ids)}건, caseNo 중복 {len(dup_cases)}건"
        )
    if schedule0_mismatch or schedule_unsorted:
        raise RuntimeError(
            f"대표 회차가 가장 빠른 입찰 회차(schedules[0])와 어긋납니다 — 불일치 {schedule0_mismatch}건, 정렬 이상 {schedule_unsorted}건"
        )
    if max_items and len(items) < max_items:
        pages_hint = f" --onbid-pages를 {onbid_pages}보다 늘려" if onbid_pages else " --onbid-pages를 늘려"
        raise RuntimeError(
            f"요청 {max_items}건보다 적은 {len(items)}건만 채워졌습니다 —{pages_hint} 다시 확인하세요"
        )
    return summary


def main(argv: list[str] | None = None) -> int:
    started = time.monotonic()
    ap = argparse.ArgumentParser(description="온비드 공매 (+ 국토부 아파트 실거래가) → data/properties.json")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help="출력 경로 (기본 data/properties.json)")
    ap.add_argument("--months", type=int, default=3, help="국토부 실거래 조회 개월 수 (기본 3)")
    ap.add_argument("--max-items", type=int, default=500, help="출력 최대 물건 수 (기본 500)")
    ap.add_argument("--max-per-region", type=int, default=0, help="시·도별 최대 물건 수 (기본 0 = 상한 없음, 시·도 라운드로빈 분산)")
    ap.add_argument("--onbid-pages", type=int, default=ONBID_MAX_PAGES, help=f"온비드 목록 페이지 수(페이지당 1000건, 기본 {ONBID_MAX_PAGES})")
    ap.add_argument("--onbid-raw-json", type=Path, default=None, help="(개발용) 이미 받아 둔 온비드 원본 JSON 파일 재사용")
    ap.add_argument("--geocode-cache", type=Path, default=DEFAULT_GEOCODE_CACHE, help="지오코딩 캐시 파일 (기본 data/geocode_cache.json)")
    ap.add_argument("--trades-cache", type=Path, default=DEFAULT_TRADES_CACHE, help="국토부 실거래 월별 캐시 파일 (기본 data/trades_cache.json)")
    ap.add_argument("--bldg-cache", type=Path, default=DEFAULT_BLDG_CACHE, help="건축물대장 조회 캐시 파일 (기본 data/building_cache.json)")
    ap.add_argument("--refresh-bldg", action="store_true", help="건축물대장 캐시를 무시하고 다시 조회")
    ap.add_argument("--skip-bldg", action="store_true", help="건축물대장 세대수·호수 조회를 건너뜀(모두 미확인·중립 처리)")
    ap.add_argument("--refresh-trades", action="store_true", help="실거래 캐시를 무시하고 지난 달까지 다시 조회")
    ap.add_argument("--reuse-trades-cache", action="store_true", help="(중단 후 이어서 실행용) 이번 달 포함 캐시가 있으면 실거래를 다시 조회하지 않음")
    ap.add_argument("--checkpoint", action="store_true", help="(중단 후 이어서 실행용) 상세·지오코딩 50건마다 --out 에 중간 저장")
    ap.add_argument("--geocode-only", action="store_true", help="기존 --out 파일의 좌표만 지오코딩해 보강(온비드·국토부 재수집 없음)")
    ap.add_argument("--detail-only", action="store_true", help="기존 --out 파일의 물건상세(사진·면적·감정평가·권리/임대차)만 다시 받아 병합")
    ap.add_argument("--skip-detail", action="store_true", help="물건상세 조회(사진·면적·감정평가·권리/임대차)를 건너뜀")
    ap.add_argument("--detail-delay", type=float, default=DETAIL_FETCH_DELAY, help="물건상세 조회 간격 초 (기본 0.15)")
    ap.add_argument("--photo-check-sample", type=int, default=PHOTO_CHECK_SAMPLE, help="원본 사진 URL HTTP 200 샘플 검증 건수 (기본 6, 0=건너뜀)")
    ap.add_argument("--no-geocode", action="store_true", help="좌표 지오코딩을 건너뜀")
    ap.add_argument("--refresh-geocode", action="store_true", help="캐시를 무시하고 다시 지오코딩")
    ap.add_argument("--dry-run", action="store_true", help="파일을 쓰지 않고 결과 요약만 출력")
    ap.add_argument("--check", action="store_true", help="인증키 설정 여부만 확인")
    ap.add_argument("--self-test", action="store_true", help="네트워크 없이 파서·정규화 로직 점검")
    args = ap.parse_args(argv)

    if args.self_test:
        return self_test()

    if args.geocode_only:
        return geocode_only(args)

    if args.detail_only:
        return detail_only(args)

    onbid_key = (os.environ.get("ONBID_API_KEY") or "").strip()
    molit_key = (os.environ.get("MOLIT_API_KEY") or "").strip()
    bldg_key = (os.environ.get("BLDG_API_KEY") or molit_key or "").strip()

    if args.check:
        print(f"ONBID_API_KEY: {'설정됨' if onbid_key else '없음'} · MOLIT_API_KEY: {'설정됨' if molit_key else '없음(시세·거래량 미산출 모드로 동작)'}")
        print(f"건축물대장(BldRgstHubService) 키: {'설정됨' if bldg_key else '없음(BLDG_API_KEY 또는 MOLIT_API_KEY)'}")
        print(f"지오코딩 제공자: {detect_geocode_provider()} (KAKAO_REST_API_KEY/VWORLD_API_KEY 없으면 무료 Nominatim) · 캐시: {args.geocode_cache}")
        return 0

    if not onbid_key:
        print("[안내] 환경변수 ONBID_API_KEY 가 없어 실데이터 수집을 건너뜁니다. 기존 데이터 파일은 그대로 유지됩니다.")
        print("       · 공공데이터포털(https://www.data.go.kr)에서 '한국자산관리공사_온비드 부동산 물건목록 조회서비스' 활용신청 → 인증키 발급")
        print("       · 시세·거래량까지 채우려면 '국토교통부_아파트 매매 실거래가 상세 자료' 인증키를 MOLIT_API_KEY 로 추가")
        print("       · GitHub 저장소 Settings → Secrets and variables → Actions 에 같은 이름으로 등록하면")
        print("         GitHub Actions(.github/workflows/fetch-data.yml)가 매일 자동 갱신합니다.")
        print("       · 자세한 절차: README.md 의 '실데이터 연동' 절차")
        return 0

    t0 = time.monotonic()
    if args.onbid_raw_json:
        raws = json.loads(args.onbid_raw_json.read_text(encoding="utf-8"))
        log(f"[1/6] 캐시된 온비드 원본 {len(raws)}건 사용 ({args.onbid_raw_json.name})")
    else:
        log(f"[1/6] 온비드 공매 물건목록 수집 중… 최대 {args.onbid_pages}페이지 × {ONBID_NUM_ROWS}건")
        raws = fetch_onbid(onbid_key, max_pages=args.onbid_pages)
    log(f"      온비드 원본 {len(raws)}건 ({time.monotonic() - t0:.0f}s)")

    today = now_kst().date()
    pick_stats: dict[str, Any] = {}
    candidates = pick_candidates(raws, today, args.max_items, args.max_per_region, stats=pick_stats)
    region_cap_txt = f"시·도별 상한 {args.max_per_region}건" if args.max_per_region else "시·도 상한 없음(라운드로빈)"
    log(f"      후보 {len(candidates)}건 ({region_cap_txt}, 총 상한 {args.max_items})")
    log(
        "      선별 "
        + ", ".join(f"{k}={pick_stats.get(k, 0)}" for k in PICK_STAT_KEYS)
        + " · 유형쿼터 "
        + json.dumps(pick_stats.get("quotas", {}), ensure_ascii=False)
    )
    if not candidates:
        print("[안내] 조건을 만족하는 후보 물건이 0건이라 기존 데이터를 유지합니다.")
        return 0

    # ── [2/6] 국토부 실거래 (월별 trades_cache 재사용 · 일시 오류 격리) ──
    molit_linked = bool(molit_key)
    trades_by_type: dict[str, list[Trade]] = {}
    molit_type_status: dict[str, str] = {}
    molit_endpoints: list[str] = []
    trades_stats: dict[str, int] = {}
    molit_cache: dict[str, Any] | None = None
    if molit_linked:
        molit_cache = load_trades_cache(args.trades_cache)
        trades_dirty = [False]
        log(
            f"[2/6] 국토부 실거래가 수집 중… 아파트·오피스텔·연립다세대 · 최근 {args.months}개월"
            f" · 실거래 캐시 {len(molit_cache.get('entries') or {})}건"
        )
        for kind, src in MOLIT_TRADE_SOURCES.items():
            lawd_codes = sorted({ob.sgg_code for ob, _ in candidates if ob.type == kind and ob.sgg_code})
            if not lawd_codes:
                molit_type_status[kind] = "no_target"
                log(f"      {kind}({src['label']}): 대상 시군구 코드 없음 — 건너뜀")
                continue
            kstats: dict[str, int] = {}
            try:
                got = fetch_molit(
                    molit_key, lawd_codes, args.months,
                    name_tag=src["name_tag"], urls=src["urls"], kind=kind,
                    cache=molit_cache, refresh_cache=args.refresh_trades,
                    reuse_current_cache=args.reuse_trades_cache,
                    cache_path=args.trades_cache,
                    cache_dirty=trades_dirty, stats=kstats,
                )
            except MolitServiceUnavailable as e:
                # 활용신청 전(403)·미등록 키면 그 유형만 건너뛰고 나머지 유형은 계속 수집한다.
                molit_type_status[kind] = f"unavailable ({e})"
                log(f"      {kind}({src['label']}): 실거래 API 미활용/권한없음 — 건너뜀 ({e})")
                continue
            trades_by_type[kind] = got
            idx = MOLIT_URL_STATE.get(kind, 0)
            endpoint = src["urls"][idx]
            molit_endpoints.append(endpoint.split("apis.data.go.kr/", 1)[-1])
            molit_type_status[kind] = "ok" + (f" (일부 실패 {kstats['failed']}건 건너뜀)" if kstats.get("failed") else "")
            for sk in ("fetched", "cache_hits", "failed", "stale_cache_used"):
                trades_stats[sk] = trades_stats.get(sk, 0) + int(kstats.get(sk, 0))
            bits = [f"시군구 {len(lawd_codes)}개", f"실거래 {len(got)}건",
                    f"신규조회 {kstats.get('fetched', 0)}", f"캐시 {kstats.get('cache_hits', 0)}"]
            if kstats.get("failed"):
                bits.append(f"실패 {kstats['failed']}")
            if kstats.get("stale_cache_used"):
                bits.append(f"기존값 유지 {kstats['stale_cache_used']}")
            log(f"      {kind}({src['label']}): " + " · ".join(bits) + f" · 엔드포인트 {endpoint.split('/')[-1]}")
        if molit_cache is not None:
            removed = prune_trades_cache(molit_cache, args.months)
            if trades_dirty[0] or removed:
                save_trades_cache(args.trades_cache, molit_cache)
            if removed:
                log(f"      실거래 캐시 정리 — 최근 {args.months}개월 밖 {removed}건 삭제")
    else:
        log("[2/6] MOLIT_API_KEY 미설정 — 시세·거래량은 null(감정가 기준 대체 표시)로 진행합니다.")

    log("[3/6] 매칭·조립 중…")
    schedule_groups = {
        ob.id: ob.schedule_group for ob, _ in candidates if ob.schedule_group and len(ob.schedule_group) > 1
    }
    items, counts = assemble(
        [raw for _, raw in candidates], trades_by_type, args.months, args.max_items,
        today=today, molit_linked=molit_linked, max_per_region=args.max_per_region,
        schedule_groups=schedule_groups,
    )
    counts["onbid_raw_total"] = len(raws)
    counts["onbid_pages"] = args.onbid_pages
    for k in PICK_STAT_KEYS:
        counts[k] = int(pick_stats.get(k, 0))
    counts["type_quotas"] = pick_stats.get("quotas", {})
    if molit_linked:
        counts["trades_cache_entries"] = len((molit_cache or {}).get("entries") or {})
        for sk, v in trades_stats.items():
            counts[f"molit_{sk}"] = int(v)
    log("      " + ", ".join(f"{k}={v}" for k, v in counts.items()))
    if not items:
        print("[안내] 조건을 만족하는 물건이 0건이라 기존 데이터를 유지합니다.")
        return 0
    validate_items(items, args.max_items, args.onbid_pages)

    # ── [4/6] 건축물대장(건축HUB) — 세대수(아파트)·호수(오피스텔)·규모 점수(15+10 분할) ──
    prev_items = load_previous_items(args.out)
    if args.skip_bldg:
        for it in items:
            it.pop("_parcel", None)
            it.pop("_loc", None)
            it["bldg"] = building_view_for_item(it.get("type") or "", None)
        log("[4/6] 건축물대장 조회 건너뜀 (--skip-bldg)")
    elif not bldg_key:
        for it in items:
            it.pop("_parcel", None)
            it.pop("_loc", None)
            it["bldg"] = building_view_for_item(it.get("type") or "", None)
        log("[4/6] 건축물대장 인증키(MOLIT_API_KEY/BLDG_API_KEY) 없음 — 세대수·호수 미확인(규모 점수 중립 6.5/10)로 진행")
    else:
        p_sum = resolve_missing_parcels(items, onbid_key, previous=prev_items)
        if p_sum["parcel_from_prev"] or p_sum["parcel_from_detail"] or p_sum["parcel_missing"]:
            log(
                f"      지번 보완(도로명 주소 물건): 이전값 {p_sum['parcel_from_prev']} · 상세 지번 {p_sum['parcel_from_detail']}"
                f" · 미해결 {p_sum['parcel_missing']}"
            )
        counts.update(p_sum)
        _bldg_target = sum(1 for it in items if it.get("type") in ("아파트", "오피스텔"))
        log(
            f"[4/6] 건축물대장(총괄표제부→표제부) 세대수·호수 조회 중… 대상 {_bldg_target}건"
            f" · 캐시 {args.bldg_cache.name}"
        )

        def _bldg_progress(done: int, total: int, s: dict[str, int]) -> None:
            log(
                f"      [bldg] {done}/{total} · 캐시재사용={s['bldg_cache_hits']} 신규조회={s['bldg_fetched']}"
                f" 실패={s['bldg_failed']} 확인={s['bldg_ok']}"
            )

        b_sum = enrich_buildings(
            items, bldg_key, cache_path=args.bldg_cache, previous=prev_items,
            refresh=args.refresh_bldg, on_progress=_bldg_progress,
        )
        counts.update(b_sum)
        log(
            f"      건축물대장 확인={b_sum['bldg_ok']}/{b_sum['bldg_target']} · 캐시재사용={b_sum['bldg_cache_hits']}"
            f" · 신규조회={b_sum['bldg_fetched']} · 실패={b_sum['bldg_failed']} · 이전값유지={b_sum['bldg_reused_prev']}"
            f" · 빌라중립={b_sum['bldg_villa']}"
        )
    bldg_grades = bldg_grade_summary(items)
    counts["bldg_grades"] = bldg_grades
    log(
        "      세대수·호수 매칭 "
        + " · ".join(f"{t} {v['matched']}/{v['total']} {v['grades']}" for t, v in bldg_grades.items())
    )

    # ── [5/6] 물건상세 — 증분 캐시(기존 상세가 채워진 물건은 API 재호출 생략) ──
    prev_by_case: dict[str, dict[str, Any]] = {}
    for _it in prev_items.values():
        _cn = str(_it.get("caseNo") or "").strip()
        if _cn and _cn not in prev_by_case and detail_cache_filled(_it):
            prev_by_case[_cn] = _it
    if args.skip_detail:
        log("[5/6] 물건상세 조회 건너뜀 (--skip-detail)")
    else:
        reusable = sum(
            1 for it in items
            if detail_cache_filled(prev_items.get(str(it.get("id") or "")))
            or detail_cache_filled(prev_by_case.get(str(it.get("caseNo") or "").strip()))
        )
        log(
            f"[5/6] 물건상세(사진·면적·감정평가·임대차·권리) 조회 중… {len(items)}건"
            f" · 기존 상세 재사용 {reusable}건 · 신규 조회 {len(items) - reusable}건(간격 {args.detail_delay}s)"
        )

        def _detail_progress(done: int, total: int, s: dict[str, int], tag: str) -> None:
            log(
                f"      [detail] {done}/{total} ({tag}) · 캐시재사용={s['detail_cached']} "
                f"신규성공={s['detail_ok']} 실패={s['detail_fail']} · 사진 {s['with_photos']}건"
            )
            if args.checkpoint and not args.dry_run:
                ck = dict(counts)
                ck.update(s)
                ck["checkpoint"] = "detail"
                write_json_atomic(args.out, build_document(
                    items, ck, args.months, molit_linked, detail_linked=True,
                    molit_endpoints=molit_endpoints if molit_linked else None,
                    molit_type_status=molit_type_status if molit_linked else None,
                ))

        d_sum = fetch_details_for_items(
            items, onbid_key, delay=args.detail_delay, previous=prev_items,
            on_progress=_detail_progress, previous_by_case=prev_by_case,
        )
        counts.update(d_sum)
        log(
            f"      상세 신규조회={d_sum['detail_fetched']}(성공={d_sum['detail_ok']} 실패={d_sum['detail_fail']}) · "
            f"캐시재사용={d_sum['detail_cached']}(caseNo 재사용 {d_sum['detail_cached_by_case']}) · "
            f"사진={d_sum['with_photos']}건(총 {d_sum['photos_total']}장) · "
            f"면적={d_sum['with_areas']} · 감정평가={d_sum['with_appraisals']} · 임대차={d_sum['with_leases']} · "
            f"권리={d_sum['with_rights']} · 점유={d_sum['with_occupancy']}"
        )
        pv = verify_photo_urls(items, args.photo_check_sample)
        counts["photo_sample_checked"] = pv["checked"]
        counts["photo_sample_ok"] = pv["ok"]
        if pv["checked"]:
            log(f"[photo] 원본 사진 URL 샘플 HTTP 200 = {pv['ok']}/{pv['checked']}")

    doc = build_document(
        items, counts, args.months, molit_linked,
        detail_linked=not args.skip_detail,
        molit_endpoints=molit_endpoints if molit_linked else None,
        molit_type_status=molit_type_status if molit_linked else None,
        bldg_linked=bool(bldg_key) and not args.skip_bldg,
    )
    if args.no_geocode:
        log("[6/6] 지오코딩 건너뜀 (--no-geocode)")
    else:
        log(f"[6/6] 지오코딩(주소→좌표) 중… 제공자 {detect_geocode_provider()} · 캐시 {args.geocode_cache.name}")

        def _geo_progress(done: int, total: int, geocoded: int, added: int) -> None:
            log(f"      [geocode] {done}/{total} · 좌표 {geocoded}건 · 신규 질의 {added}건")
            if args.checkpoint and not args.dry_run:
                doc["meta"]["geocoded_count"] = geocoded
                doc["meta"]["checkpoint"] = "geocode"
                write_json_atomic(args.out, doc)

        summary = geocode_items(
            items, cache_path=args.geocode_cache, refresh=args.refresh_geocode, on_progress=_geo_progress
        )
        apply_geocode_meta(doc, summary)
        b = summary["breakdown"]
        log(
            f"      지오코딩 {summary['geocoded']}/{summary['total']}건 · "
            f"address={b['address']} dong={b['dong']} sigungu={b['sigungu']} province={b['province']} · "
            f"신규 질의 {summary['queries_added']}건"
        )
    # 중간 저장(checkpoint) 표시는 최종 문서에서 뺀다
    doc.get("meta", {}).pop("checkpoint", None)
    if isinstance(doc.get("meta", {}).get("counts"), dict):
        doc["meta"]["counts"].pop("checkpoint", None)
    log(f"      총 소요 {time.monotonic() - t0:.0f}s")
    if args.dry_run:
        print(json.dumps({"meta": doc["meta"], "sample_items": items[:3]}, ensure_ascii=False, indent=2))
        print(f"[dry-run] {len(items)}건 생성 예정 (파일 미기록)")
        return 0

    write_json_atomic(args.out, doc)
    print(f"[완료] {args.out} 갱신 — 실데이터 {len(items)}건 (is_sample=false, molit_linked={molit_linked})")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except RuntimeError as e:
        print(f"[오류] {e}", file=sys.stderr)
        print("기존 데이터 파일은 변경하지 않았습니다.", file=sys.stderr)
        sys.exit(1)
