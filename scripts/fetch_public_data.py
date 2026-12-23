#!/usr/bin/env python3
"""경매 매력점수 레이더 — 공공데이터 실데이터 수집 스크립트 (무료 공식 API 조합)

데이터 출처 (확정 방향: 무료 공식 조합 — 유료 민간 경매 API 제외)
  1) 온비드(한국자산관리공사) 부동산 물건목록 조회서비스 — 공매 물건
     https://apis.data.go.kr/B010003/OnbidRlstListSrvc2/getRlstCltrList2   (환경변수 ONBID_API_KEY)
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

참고
  - 법원 경매는 무료 공식 오픈 API가 없다. 이 스크립트는 온비드 "공매" 물건을 다루며 법원 경매 사건이 아니다.
  - 온비드 목록 API는 좌표를 주지 않으므로 lat/lng 는 null 로 둔다(프런트의 km 반경 필터는 좌표 없는 물건을 제외).
  - 예상 낙찰가율 0.92, 수리·명도비 0원, 권리상태 '확인 필요'는 보수적 기본 가정값이다(meta.assumptions 에 기록).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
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
ONBID_MAX_PAGES = 3
ONBID_BID_STATS = ("0001", "0002")  # 입찰준비중 / 입찰진행중 (0003 입찰마감 제외)
ONBID_PVCT_TRGT_YN = "N"  # 수의계약 불가 = 실제 입찰 대상

# 실측 확인된 기본 엔드포인트(아파트 매매 실거래가 자료)를 먼저 쓰고, 계정에 없으면 상세 자료(Dev)로 폴백
MOLIT_URLS = (
    "https://apis.data.go.kr/1613000/RTMSDataSvcAptTrade/getRTMSDataSvcAptTrade",
    "https://apis.data.go.kr/1613000/RTMSDataSvcAptTradeDev/getRTMSDataSvcAptTradeDev",
)
MOLIT_URL_STATE = {"idx": 0}
MOLIT_NUM_ROWS = 1000
MOLIT_MAX_PAGES = 3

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


def http_get_raw(url: str, query: str, timeout: int = 40) -> str:
    """query 문자열을 그대로 붙여 GET. HTTP 오류도 본문이 있으면 반환(게이트웨이 오류 봉투 확인용)."""
    full = url + ("?" + query if query else "")
    req = urllib.request.Request(full, headers={"Accept": "application/json, application/xml;q=0.9, */*;q=0.5"})
    ctx = _ssl_context()
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as res:
            return res.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.read().decode("utf-8", "replace")
    except (urllib.error.URLError, TimeoutError, ssl.SSLError) as e:
        # 일부 환경에서 국토부 API HTTPS TLS가 막히는 사례가 있어 http 로 1회 재시도
        if url.startswith("https://") and "apis.data.go.kr" in url:
            return http_get_raw(url.replace("https://", "http://", 1), query, timeout)
        raise RuntimeError(f"요청 실패: {url} ({type(e).__name__})") from e


def http_get(url: str, params: dict[str, Any], service_key: str, timeout: int = 40) -> str:
    """일반 파라미터 + serviceKey(인코딩 규칙 적용) 로 GET."""
    q = urllib.parse.urlencode(params)
    key_part = "serviceKey=" + encode_service_key(service_key)
    return http_get_raw(url, (q + "&" + key_part) if q else key_part, timeout)


def clean_int(v: Any) -> int | None:
    if v is None:
        return None
    s = str(v).strip().replace(",", "").replace(" ", "")
    if not s or not re.fullmatch(r"-?\d+", s):
        return None
    return int(s)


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


def parse_molit_xml(text: str) -> list[Trade]:
    """국토부 실거래가 XML 파싱. 오류 봉투면 RuntimeError."""
    root = molit_root(text)
    find_text = _find_text

    trades: list[Trade] = []
    for item in root.findall("./body/items/item"):
        apt = find_text(item, "aptNm")
        amount = clean_int(find_text(item, "dealAmount"))
        area = clean_float(find_text(item, "excluUseAr"))
        if not apt or amount is None or not area:
            continue
        if find_text(item, "cdealType"):  # 해제(취소)된 거래는 제외
            continue
        trades.append(
            Trade(
                lawd_cd=find_text(item, "sggCd"),
                deal_ymd=find_text(item, "dealYear") + find_text(item, "dealMonth"),
                apt_name=apt,
                umd_name=find_text(item, "umdNm"),
                amount_man=amount,
                area_sqm=area,
                build_year=clean_int(find_text(item, "buildYear")),
                deal_day="/".join(x for x in (find_text(item, "dealYear"), find_text(item, "dealMonth"), find_text(item, "dealDay")) if x),
            )
        )
    return trades


def _molit_request(service_key: str, lawd_cd: str, deal_ymd: str, page: int) -> tuple[str, int]:
    params = {"LAWD_CD": lawd_cd, "DEAL_YMD": deal_ymd, "pageNo": page, "numOfRows": MOLIT_NUM_ROWS}
    last_err: Exception | None = None
    while MOLIT_URL_STATE["idx"] < len(MOLIT_URLS):
        url = MOLIT_URLS[MOLIT_URL_STATE["idx"]]
        text = http_get(url, params, service_key)
        try:
            root = molit_root(text)
            total = clean_int(root.findtext("./body/totalCount")) or 0
            return text, total
        except RuntimeError as e:
            last_err = e
            # 서비스 미등록/게이트웨이 오류면 다음 엔드포인트(상세 자료)로 폴백
            if MOLIT_URL_STATE["idx"] + 1 < len(MOLIT_URLS):
                MOLIT_URL_STATE["idx"] += 1
                log(f"[molit] 엔드포인트 폴백 → {MOLIT_URLS[MOLIT_URL_STATE['idx']].split('/')[-1]}")
                continue
            raise
    raise last_err or RuntimeError("국토부 API 요청 실패")


def fetch_molit(service_key: str, lawd_codes: Iterable[str], months: int) -> list[Trade]:
    """지정한 시군구(법정동코드 앞 5자리)의 최근 months 개월 아파트 실거래를 수집."""
    now = now_kst()
    ymds: list[str] = []
    y, m = now.year, now.month
    for _ in range(months):
        ymds.append(f"{y:04d}{m:02d}")
        m -= 1
        if m == 0:
            y, m = y - 1, 12

    trades: list[Trade] = []
    for lawd in sorted(set(c for c in lawd_codes if c and len(c) == 5 and c.isdigit())):
        for ymd in ymds:
            time.sleep(0.15)
            text, total = _molit_request(service_key, lawd, ymd, 1)
            got = parse_molit_xml(text)
            trades.extend(got)
            page = 2
            while total > len(got) and page <= MOLIT_MAX_PAGES:
                text, _ = _molit_request(service_key, lawd, ymd, page)
                more = parse_molit_xml(text)
                if not more:
                    break
                got.extend(more)
                trades.extend(more)
                page += 1
            log(f"[molit] lawd={lawd} ymd={ymd} 건수={len(got)}")
    return trades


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
    mcls_nm: str = ""
    scls_nm: str = ""
    stat_cd: str = ""
    raw: dict[str, Any] = field(default_factory=dict)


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
    price_ratio = (min_won / apsl_won) if (min_won and apsl_won) else None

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
        mcls_nm=cls_mcls,
        scls_nm=cls_scls,
        stat_cd=str(raw.get("pbctStatCd") or "").strip(),
        raw=raw,
    )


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


def build_record(
    ob: OnbidNorm,
    stats: ComplexStats | None,
    today: dt.date,
    months: int,
    molit_linked: bool,
) -> tuple[dict[str, Any] | None, str]:
    """(item, skip_reason). skip_reason: '' 이면 정상 생성."""
    if ob.appraisal_man is None or ob.min_bid_man is None:
        return None, "no_price"
    if ob.bid_end is None:
        return None, "period"
    dday = (ob.bid_end.date() - today).days
    if dday < 0 or dday > 60:
        return None, "period"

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

    if market_basis == "trades":
        tail = f"시세는 국토부 아파트 실거래(단지명 매칭, 최근 {months}개월 중위 ㎡당가 × 건물면적 {ob.area_sqm or stats.median_area_sqm:.1f}㎡) 추정"
    elif not molit_linked:
        tail = "시세·거래량은 국토부 실거래가 API 연결 대기 중(감정가 기준으로 대체 표시)"
    elif ob.type == "아파트":
        tail = "국토부 실거래 단지명 매칭 없음(시세·거래량 미산출 → 감정가 기준으로 대체 표시)"
    else:
        tail = "국토부 아파트 실거래만 제공되어 이 유형은 시세·거래량 미확인(감정가 기준으로 대체 표시)"

    note = f"온비드 공매 · {_ratio_note(ob)} · 유찰 {ob.fails}회 · {tail} · 권리관계·점유는 원문 공고문·현황조사서로 확인 필요"

    return {
        "id": ob.id,
        "region": ob.region,
        "court": ob.court,
        "caseNo": ob.case_no,
        "title": ob.title,
        "addr": ob.addr,
        "type": ob.type,
        "lat": None,  # 온비드 목록 API는 좌표 미제공
        "lng": None,
        "appraisal": ob.appraisal_man,
        "minBid": ob.min_bid_man,
        "market": market,
        "marketBasis": market_basis,  # trades = 실거래 추정, appraisal = 감정가 기준 대체 표시
        "estBidRatio": ASSUMPTIONS["est_bid_ratio"],
        "fails": ob.fails,
        "vol": vol,
        "dday": dday,
        "rights": ASSUMPTIONS["rights_status"],
        "assumed": ASSUMPTIONS["assumed_rights_man"],
        "repair": ASSUMPTIONS["repair_cost_man"],
        "eviction": ASSUMPTIONS["eviction_cost_man"],
        "note": note,
        "year": year,
        "units": None,
        "sourceUrl": ob.source_url,
    }, ""


# 유형별 채택 상한(아파트 우선) — 총 상한은 max_items 로 다시 제한
TYPE_QUOTAS = (("아파트", 24), ("오피스텔", 18), ("빌라", 18))


def pick_candidates(
    raws: list[dict[str, Any]],
    today: dt.date,
    max_items: int,
    max_per_region: int,
) -> list[tuple[OnbidNorm, dict[str, Any]]]:
    """시세 조회 전에 물건 후보를 추린다.

    - 지분물건(alcYn=Y)·마감·기간 밖·가격 결측은 제외.
    - 유형 쿼터(아파트 우선) 안에서 감정가 대비 최저가율이 낮은 순으로,
      시·도를 번갈아 가며(라운드로빈) 뽑아 전국 분산을 확보한다.
    """
    def dday_of(ob: OnbidNorm) -> int | None:
        if ob.bid_end is None:
            return None
        d = (ob.bid_end.date() - today).days
        return d if 0 <= d <= 60 else None

    eligible: dict[str, dict[str, list[tuple[float, int, OnbidNorm, dict[str, Any]]]]] = {}
    for raw in raws:
        if str(raw.get("alcYn") or "").strip().upper() == "Y":  # 지분물건 제외
            continue
        ob = normalize_onbid(raw)
        if ob is None:
            continue
        if ob.stat_cd and ob.stat_cd not in ONBID_BID_STATS:
            continue
        if not (ob.type in RESIDENTIAL_TYPES or "주거용" in ob.mcls_nm):
            continue
        if ob.appraisal_man is None or ob.min_bid_man is None:
            continue
        d = dday_of(ob)
        if d is None:
            continue
        ratio = ob.price_ratio if ob.price_ratio is not None else 1.0
        eligible.setdefault(ob.type, {}).setdefault(ob.region or "기타", []).append((ratio, -d, ob, raw))

    picked: list[tuple[OnbidNorm, dict[str, Any]]] = []
    region_counts: dict[str, int] = {}
    for tname, quota in TYPE_QUOTAS:
        if len(picked) >= max_items:
            break
        groups = eligible.get(tname, {})
        for lst in groups.values():
            lst.sort(key=lambda t: (t[0], t[1]))
        order = sorted(groups.keys(), key=lambda r: groups[r][0][0] if groups[r] else 9)
        taken_for_type = 0
        while taken_for_type < quota and len(picked) < max_items and order:
            progressed = False
            for reg in list(order):
                lst = groups[reg]
                if not lst:
                    order.remove(reg)
                    continue
                if max_per_region and region_counts.get(reg, 0) >= max_per_region:
                    order.remove(reg)
                    continue
                ratio, _nd, ob, raw = lst.pop(0)
                region_counts[reg] = region_counts.get(reg, 0) + 1
                picked.append((ob, raw))
                taken_for_type += 1
                progressed = True
                if taken_for_type >= quota or len(picked) >= max_items:
                    break
            if not progressed:
                break
    return picked


def assemble(
    onbid_raws: list[dict[str, Any]],
    trades: list[Trade],
    months: int,
    max_items: int,
    today: dt.date | None = None,
    molit_linked: bool | None = None,
    max_per_region: int = 8,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """온비드 원본 + (선택) 국토부 실거래 → 프런트엔드 items 로 조립."""
    today = today or now_kst().date()
    if molit_linked is None:
        molit_linked = bool(trades)
    index = build_trade_index(trades, months) if trades else TradeIndex({}, {}, {})
    counts = {
        "onbid_raw": len(onbid_raws),
        "skipped_not_residential": 0,
        "skipped_closed_stat": 0,
        "skipped_no_price": 0,
        "skipped_period": 0,
        "matched_trades": 0,
        "emitted": 0,
    }
    records: list[dict[str, Any]] = []
    for raw in onbid_raws:
        ob = normalize_onbid(raw)
        if ob is None:
            continue
        if ob.stat_cd and ob.stat_cd not in ONBID_BID_STATS:
            counts["skipped_closed_stat"] += 1
            continue
        is_residential = ob.type in RESIDENTIAL_TYPES or "주거용" in ob.mcls_nm
        if not is_residential:
            counts["skipped_not_residential"] += 1
            continue
        stats = match_complex(ob, index) if trades else None
        rec, reason = build_record(ob, stats, today, months, molit_linked)
        if rec is None:
            key = "skipped_no_price" if reason == "no_price" else "skipped_period"
            counts[key] += 1
            continue
        if rec["marketBasis"] == "trades":
            counts["matched_trades"] += 1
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
    return picked, counts


def build_document(
    items: list[dict[str, Any]], counts: dict[str, int], months: int, molit_linked: bool, molit_endpoint: str | None = None
) -> dict[str, Any]:
    molit_src = molit_endpoint or ("1613000/RTMSDataSvcAptTradeDev/getRTMSDataSvcAptTradeDev" if molit_linked else "")
    if molit_linked:
        source_note = (
            "온비드(한국자산관리공사) 부동산 공매 물건목록 + 국토교통부 아파트 매매 실거래가 자료 기반. "
            "법원 경매가 아닌 공매 물건이며, 시세는 단지명 매칭 실거래 중위 ㎡당가 × 건물면적 추정치. "
            "좌표 미제공으로 km 반경 필터는 도·전국 필터를 사용. 권리관계는 공고문·등기부등본 확인 필요."
        )
    else:
        source_note = (
            "실시간 온비드(한국자산관리공사) 부동산 공매 물건목록 기반(매각·입찰 예정/진행, 수의계약 불가). "
            "국토교통부 아파트 실거래가 API는 아직 연결 전이라 시세·거래량(vol)은 null 이며, 화면에서 감정가 기준으로 대체 표시한다. "
            "법원 경매가 아닌 공매 물건. 좌표 미제공. 권리관계는 공고문·등기부등본 확인 필요."
        )
    return {
        "meta": {
            "is_sample": False,
            "molit_linked": bool(molit_linked),
            "updated_at": kst_iso(),
            "source_note": source_note,
            "source_label": (
                "온비드 공매 + 국토부 아파트 실거래가 연동"
                if molit_linked
                else "실시간 온비드 공매 연동 · 실거래가 API 연결 대기"
            ),
            "generator": "scripts/fetch_public_data.py",
            "sources": (
                ["onbid:B010003/OnbidRlstListSrvc2/getRlstCltrList2", f"molit:{molit_src}"]
                if molit_linked
                else ["onbid:B010003/OnbidRlstListSrvc2/getRlstCltrList2"]
            ),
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
                    },
                ]
            },
        },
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

    # 3-B) 온비드 단독 모드(MOLIT 키 없음): 시세·거래량 null, marketBasis appraisal
    items2, counts2 = assemble(onbid_items(payload), [], months=2, max_items=10, today=today, molit_linked=False)
    assert len(items2) == 2 and all(r["marketBasis"] == "appraisal" and r["market"] is None for r in items2), items2

    # 4) 문서 스키마
    doc = build_document(items2, counts2, months=2, molit_linked=False)
    assert doc["meta"]["is_sample"] is False and doc["meta"]["molit_linked"] is False
    assert doc["meta"]["source_label"] == "실시간 온비드 공매 연동 · 실거래가 API 연결 대기"
    json.dumps(doc, ensure_ascii=False)  # 직렬화 가능

    print("[self-test] OK — 키 인코딩·파서·정규화·실거래 매칭·온비드 단독 모드 검증 통과")
    print(json.dumps(apt, ensure_ascii=False, indent=2))
    return 0


# ──────────────────────────────────────────────────────────────────────────
# main
# ──────────────────────────────────────────────────────────────────────────
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="온비드 공매 (+ 국토부 아파트 실거래가) → data/properties.json")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help="출력 경로 (기본 data/properties.json)")
    ap.add_argument("--months", type=int, default=3, help="국토부 실거래 조회 개월 수 (기본 3)")
    ap.add_argument("--max-items", type=int, default=60, help="출력 최대 물건 수 (기본 60)")
    ap.add_argument("--max-per-region", type=int, default=8, help="시·도별 최대 물건 수 (기본 8)")
    ap.add_argument("--onbid-pages", type=int, default=14, help="온비드 목록 페이지 수(페이지당 1000건, 기본 14)")
    ap.add_argument("--onbid-raw-json", type=Path, default=None, help="(개발용) 이미 받아 둔 온비드 원본 JSON 파일 재사용")
    ap.add_argument("--dry-run", action="store_true", help="파일을 쓰지 않고 결과 요약만 출력")
    ap.add_argument("--check", action="store_true", help="인증키 설정 여부만 확인")
    ap.add_argument("--self-test", action="store_true", help="네트워크 없이 파서·정규화 로직 점검")
    args = ap.parse_args(argv)

    if args.self_test:
        return self_test()

    onbid_key = (os.environ.get("ONBID_API_KEY") or "").strip()
    molit_key = (os.environ.get("MOLIT_API_KEY") or "").strip()

    if args.check:
        print(f"ONBID_API_KEY: {'설정됨' if onbid_key else '없음'} · MOLIT_API_KEY: {'설정됨' if molit_key else '없음(시세·거래량 미산출 모드로 동작)'}")
        return 0

    if not onbid_key:
        print("[안내] 환경변수 ONBID_API_KEY 가 없어 실데이터 수집을 건너뜁니다. 기존 데이터 파일은 그대로 유지됩니다.")
        print("       · 공공데이터포털(https://www.data.go.kr)에서 '한국자산관리공사_온비드 부동산 물건목록 조회서비스' 활용신청 → 인증키 발급")
        print("       · 시세·거래량까지 채우려면 '국토교통부_아파트 매매 실거래가 상세 자료' 인증키를 MOLIT_API_KEY 로 추가")
        print("       · GitHub 저장소 Settings → Secrets and variables → Actions 에 같은 이름으로 등록하면")
        print("         GitHub Actions(.github/workflows/fetch-data.yml)가 매일 자동 갱신합니다.")
        print("       · 자세한 절차: README.md 의 '실데이터 연동' 절차")
        return 0

    if args.onbid_raw_json:
        raws = json.loads(args.onbid_raw_json.read_text(encoding="utf-8"))
        log(f"[1/4] 캐시된 온비드 원본 {len(raws)}건 사용 ({args.onbid_raw_json.name})")
    else:
        log("[1/4] 온비드 공매 물건목록 수집 중…")
        raws = fetch_onbid(onbid_key, max_pages=args.onbid_pages)
    log(f"      온비드 원본 {len(raws)}건")

    today = now_kst().date()
    candidates = pick_candidates(raws, today, args.max_items, args.max_per_region)
    log(f"      후보 {len(candidates)}건 (시·도별 상한 {args.max_per_region}, 총 상한 {args.max_items})")
    if not candidates:
        print("[안내] 조건을 만족하는 후보 물건이 0건이라 기존 데이터를 유지합니다.")
        return 0

    molit_linked = bool(molit_key)
    trades: list[Trade] = []
    if molit_linked:
        lawd_codes = sorted({ob.sgg_code for ob, _ in candidates if ob.type == "아파트" and ob.sgg_code})
        if lawd_codes:
            log(f"[2/4] 국토부 아파트 실거래가 수집 중… 대상 시군구 {len(lawd_codes)}개 · 최근 {args.months}개월")
            trades = fetch_molit(molit_key, lawd_codes, args.months)
            log(f"      실거래 {len(trades)}건 · 엔드포인트 {MOLIT_URLS[MOLIT_URL_STATE['idx']].split('/')[-1]}")
        else:
            log("[2/4] 국토부 실거래 조회 대상 아파트 물건(시군구 코드 확보)이 없어 건너뜁니다.")
    else:
        log("[2/4] MOLIT_API_KEY 미설정 — 시세·거래량은 null(감정가 기준 대체 표시)로 진행합니다.")

    log("[3/4] 매칭·조립 중…")
    items, counts = assemble(
        [raw for _, raw in candidates], trades, args.months, args.max_items,
        today=today, molit_linked=molit_linked, max_per_region=args.max_per_region,
    )
    counts["onbid_raw_total"] = len(raws)
    log("      " + ", ".join(f"{k}={v}" for k, v in counts.items()))
    if not items:
        print("[안내] 조건을 만족하는 물건이 0건이라 기존 데이터를 유지합니다.")
        return 0

    endpoint = MOLIT_URLS[MOLIT_URL_STATE["idx"]] if molit_linked else ""
    doc = build_document(items, counts, args.months, molit_linked, molit_endpoint=endpoint)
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
