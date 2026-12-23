#!/usr/bin/env python3
"""경매 매력점수 레이더 — 공공데이터 실데이터 수집 스크립트 (무료 공식 API 조합)

데이터 출처 (확정 방향: 무료 공식 조합)
  1) 온비드(한국자산관리공사) 부동산 물건목록 조회서비스 — 공매 물건
     https://apis.data.go.kr/B010003/OnbidRlstListSrvc2/getRlstCltrList2   (환경변수 ONBID_API_KEY)
  2) 국토교통부 아파트 매매 실거래가 상세 자료 — 단지 시세·거래량 추정
     https://apis.data.go.kr/1613000/RTMSDataSvcAptTradeDev/getRTMSDataSvcAptTradeDev   (환경변수 MOLIT_API_KEY)

동작
  - 두 인증키가 모두 있으면 실제 API를 호출해 data/properties.json 을 is_sample:false 로 갱신한다.
  - 인증키가 없으면 아무것도 바꾸지 않고 안내만 출력한다(기존 예시 데이터 유지).
  - API 호출/파싱이 실패하면 기존 data/properties.json 을 건드리지 않고 0이 아닌 코드로 종료한다.

사용법
  python3 scripts/fetch_public_data.py                 # 실제 수집 후 data/properties.json 갱신
  python3 scripts/fetch_public_data.py --dry-run       # 수집·집계만 하고 파일은 쓰지 않음
  python3 scripts/fetch_public_data.py --check         # 인증키 설정 여부만 확인
  python3 scripts/fetch_public_data.py --self-test     # 네트워크 없이 파서·정규화 로직 자체 점검

참고
  - 법원 경매는 무료 공식 오픈 API가 없다. 이 스크립트는 온비드 "공매" 물건을 다루며 법원 경매 사건이 아니다.
  - 온비드 목록 API는 좌표를 주지 않으므로 lat/lng 는 null 로 둔다(프런트의 km 반경 필터는 좌표 없는 물건을 제외).
  - 국토부 API는 아파트 실거래가만 제공하므로, 현재 시세·거래량을 산출할 수 있는 것은 아파트 공매 물건만이다.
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
ONBID_PRPT_DIV_CDS = "0002,0003,0004,0005,0006,0007,0008,0010,0011,0013"  # 부동산 재산유형 전체
ONBID_DSPS_MTHOD_CD = "0001"  # 매각
ONBID_NUM_ROWS = 500  # 페이지당 행 수
ONBID_MAX_PAGES_PER_TARGET = 4  # 소유자/매각 대상별 페이지 상한(트래픽 보호)

MOLIT_URL_HTTPS = "https://apis.data.go.kr/1613000/RTMSDataSvcAptTradeDev/getRTMSDataSvcAptTradeDev"
MOLIT_URL_HTTP = "http://apis.data.go.kr/1613000/RTMSDataSvcAptTradeDev/getRTMSDataSvcAptTradeDev"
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

EXCLUDED_APT_KEYWORDS = ("오피스텔", "상가", "근린", "토지", "공장", "창고", "주차", "근생")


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


def http_get(url: str, params: dict[str, Any] | None, timeout: int = 30) -> str:
    """GET 요청 후 본문 문자열 반환. HTTP 오류도 본문이 있으면 반환한다(게이트웨이 오류 봉투 확인용)."""
    q = ""
    if params:
        q = "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url + q, headers={"Accept": "application/json, application/xml;q=0.9, */*;q=0.5"})
    ctx = _ssl_context()
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as res:
            return res.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        return body
    except urllib.error.URLError as e:
        # 일부 환경에서 국토부 API의 HTTPS TLS가 막히는 사례가 있어 http 로 1회 재시도
        if url.startswith("https://") and "apis.data.go.kr" in url:
            return http_get(url.replace("https://", "http://", 1), params, timeout)
        raise RuntimeError(f"요청 실패: {url} ({e})") from e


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


def _key_param_variants(api_key: str) -> list[str]:
    """인증키는 Encoding/Decoding 어느 쪽이 와도 동작하도록 두 가지 표기를 순서대로 시도."""
    raw = api_key.strip()
    decoded = urllib.parse.unquote(raw)
    variants = [decoded]
    if raw != decoded:
        variants.append(raw)
    return variants


def _onbid_request(service_key: str, params: dict[str, Any]) -> tuple[int, Any, dict[str, Any]]:
    last_err: Any = None
    for i, key in enumerate(_key_param_variants(service_key)):
        p = dict(params)
        p["serviceKey"] = key
        text = http_get(ONBID_URL, p)
        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            payload = text[:400]
        hdr = onbid_header(payload)
        code = str(hdr.get("resultCode") or "")
        if code == "00":
            return 200, payload, hdr
        last_err = (payload, hdr)
        msg = str(hdr.get("resultMsg") or "")
        is_key_problem = code in ("20", "30", "31", "32") or "KEY" in msg.upper() or "SERVICE" in msg.upper()
        if i == 0 and is_key_problem and len(_key_param_variants(service_key)) > 1:
            continue
        break
    payload, hdr = last_err if isinstance(last_err, tuple) else (None, {})
    raise RuntimeError(f"온비드 API 오류: resultCode={hdr.get('resultCode')} resultMsg={hdr.get('resultMsg')} payload={str(payload)[:300]}")


def fetch_onbid(service_key: str, max_pages_per_target: int = ONBID_MAX_PAGES_PER_TARGET) -> list[dict[str, Any]]:
    """온비드 부동산 공매 물건목록(매각)을 수의계약 가능 여부 Y/N 각각 순회해 수집."""
    collected: dict[tuple[str, str], dict[str, Any]] = {}
    for pvct in ("N", "Y"):
        for page in range(1, max_pages_per_target + 1):
            params = {
                "resultType": "json",
                "pageNo": page,
                "numOfRows": ONBID_NUM_ROWS,
                "prptDivCd": ONBID_PRPT_DIV_CDS,
                "pvctTrgtYn": pvct,
                "dspsMthodCd": ONBID_DSPS_MTHOD_CD,
            }
            _, payload, _ = _onbid_request(service_key, params)
            items = onbid_items(payload)
            body = onbid_body(payload)
            total = clean_int(body.get("totalCount")) or 0
            for it in items:
                # 동일 물건·조건이 중복될 수 있어 PK(cltrMngNo, pbctCdtnNo)로 디듀프
                k = (str(it.get("cltrMngNo") or ""), str(it.get("pbctCdtnNo") or ""))
                collected[k] = it
            log(f"[onbid] pvctTrgtYn={pvct} page={page} 수신={len(items)} 누적={len(collected)} totalCount={total}")
            if len(items) < ONBID_NUM_ROWS:
                break
            if total and page * ONBID_NUM_ROWS >= total:
                break
            time.sleep(0.2)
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


def parse_molit_xml(text: str) -> list[Trade]:
    """국토부 실거래가 XML 파싱. 오류 봉투면 RuntimeError."""
    try:
        root = ET.fromstring(text.strip())
    except ET.ParseError as e:
        raise RuntimeError(f"국토부 응답 XML 파싱 실패: {e} / {text[:200]}") from e

    # 게이트웨이 오류: <OpenAPI_ServiceResponse><cmmMsgHeader>...
    if root.tag == "OpenAPI_ServiceResponse":
        msg = " / ".join((el.text or "").strip() for el in root.iter() if el.text and el.text.strip())
        raise RuntimeError(f"국토부 API 게이트웨이 오류: {msg[:300]}")

    def find_text(parent: ET.Element, tag: str) -> str:
        node = parent.find(tag)
        return (node.text or "").strip() if node is not None and node.text else ""

    code = find_text(root, "./header/resultCode")
    msg = find_text(root, "./header/resultMsg")
    if code not in ("000", "00", "0"):
        raise RuntimeError(f"국토부 API 오류: resultCode={code} resultMsg={msg}")

    trades: list[Trade] = []
    for item in root.findall("./body/items/item"):
        apt = find_text(item, "aptNm")
        amount = clean_int(find_text(item, "dealAmount"))
        area = clean_float(find_text(item, "excluUseAr"))
        if not apt or amount is None or not area:
            continue
        cdeal_type = find_text(item, "cdealType")
        if cdeal_type:  # 해제(취소)된 거래는 제외
            continue
        lawd = find_text(item, "sggCd")
        ymd = find_text(item, "dealYear") + find_text(item, "dealMonth")
        trades.append(
            Trade(
                lawd_cd=lawd,
                deal_ymd=ymd,
                apt_name=apt,
                umd_name=find_text(item, "umdNm"),
                amount_man=amount,
                area_sqm=area,
                build_year=clean_int(find_text(item, "buildYear")),
                deal_day=(find_text(item, "dealYear") + "-" + find_text(item, "dealMonth") + "-" + find_text(item, "dealDay")),
            )
        )
    return trades


def _molit_request(service_key: str, lawd_cd: str, deal_ymd: str, page: int) -> tuple[str, int]:
    params = {
        "LAWD_CD": lawd_cd,
        "DEAL_YMD": deal_ymd,
        "pageNo": page,
        "numOfRows": MOLIT_NUM_ROWS,
    }
    text = ""
    for i, key in enumerate(_key_param_variants(service_key)):
        p = dict(params)
        p["serviceKey"] = key
        text = http_get(MOLIT_URL_HTTPS, p)
        if "SERVICE_KEY_IS_NOT_REGISTERED" in text and i == 0 and len(_key_param_variants(service_key)) > 1:
            continue
        break
    try:
        root = ET.fromstring(text.strip())
        total = clean_int((root.findtext("./body/totalCount") or "").strip()) or 0
    except ET.ParseError:
        total = 0
    return text, total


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
    if "아파트" in blob:
        return "아파트"
    if "오피스텔" in blob:
        return "오피스텔"
    if any(k in blob for k in ("빌라", "연립", "다세대", "주택")):
        return "빌라"
    return "기타"


def region_of(sdnm: str) -> str | None:
    s = (sdnm or "").strip()
    if s in REGION_ALIASES:
        return REGION_ALIASES[s]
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
    year: int | None
    court: str
    case_no: str
    source_url: str | None
    price_ratio: float | None
    raw: dict[str, Any] = field(default_factory=dict)


def normalize_onbid(raw: dict[str, Any]) -> OnbidNorm | None:
    cltr_mng_no = str(raw.get("cltrMngNo") or "").strip()
    pbct_cdtn_no = str(raw.get("pbctCdtnNo") or "").strip()
    if not cltr_mng_no:
        return None
    title = str(raw.get("onbidCltrNm") or "").strip() or "이름 없는 공매 물건"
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
        region=region_of(sdnm),
        sgg_code=sgg_code,
        type=classify_type(cls_mcls, cls_scls, title),
        appraisal_man=appraisal_man,
        min_bid_man=min_bid_man,
        bid_end=parse_bid_end(raw.get("cltrBidEndDt")),
        fails=clean_int(raw.get("usbdNft")) or 0,
        area_sqm=clean_float(raw.get("bldSqms")),
        year=clean_int(raw.get("건축년도") or raw.get("buildYear")),
        court=f"온비드 공매 · {str(raw.get('orgNm') or '한국자산관리공사').strip()}",
        case_no=cltr_mng_no,
        source_url=source_url,
        price_ratio=price_ratio,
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


def _group_by(items: Iterable[Any], keyfn) -> dict[Any, list[Any]]:
    out: dict[Any, list[Any]] = {}
    for it in items:
        out.setdefault(keyfn(it), []).append(it)
    return out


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


def build_record(onbid: OnbidNorm, stats: ComplexStats, today: dt.date, months: int) -> dict[str, Any] | None:
    if onbid.appraisal_man is None or onbid.min_bid_man is None:
        return None
    if onbid.bid_end is None:
        return None
    dday = (onbid.bid_end.date() - today).days
    if dday < 0 or dday > 60:
        return None
    area = onbid.area_sqm or stats.median_area_sqm
    if not area:
        return None
    market_man = int(round(stats.median_per_sqm * area))
    if market_man <= 0:
        return None

    ratio_txt = f"{onbid.price_ratio:.0%}" if onbid.price_ratio is not None else "—"
    year = onbid.year or stats.build_year
    note = (
        f"온비드 공매 · 감정가 대비 최저가 {ratio_txt} · 유찰 {onbid.fails}회 · "
        f"시세는 국토부 아파트 실거래(단지명 매칭, 최근 {months}개월 중위 ㎡당가 × 건물면적 {area:.1f}㎡) 추정 · "
        f"권리관계·점유는 원문 공고문·현황조사서로 확인 필요"
    )
    return {
        "id": onbid.id,
        "region": onbid.region,
        "court": onbid.court,
        "caseNo": onbid.case_no,
        "title": onbid.title,
        "addr": onbid.addr,
        "type": onbid.type,
        "lat": None,  # 온비드 목록 API는 좌표 미제공
        "lng": None,
        "appraisal": onbid.appraisal_man,
        "minBid": onbid.min_bid_man,
        "market": market_man,
        "estBidRatio": ASSUMPTIONS["est_bid_ratio"],
        "fails": onbid.fails,
        "vol": stats.monthly_count,
        "dday": dday,
        "rights": ASSUMPTIONS["rights_status"],
        "assumed": ASSUMPTIONS["assumed_rights_man"],
        "repair": ASSUMPTIONS["repair_cost_man"],
        "eviction": ASSUMPTIONS["eviction_cost_man"],
        "note": note,
        "year": year,
        "units": None,
        "sourceUrl": onbid.source_url,
    }


def assemble(
    onbid_raws: list[dict[str, Any]],
    trades: list[Trade],
    months: int,
    max_items: int,
    today: dt.date | None = None,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """온비드 원본 + 국토부 실거래 → 프런트엔드 items 로 조립. (items, 카운트 통계)."""
    today = today or now_kst().date()
    index = build_trade_index(trades, months)
    counts = {
        "onbid_raw": len(onbid_raws),
        "skipped_no_price": 0,
        "skipped_not_apartment": 0,
        "skipped_no_match": 0,
        "skipped_period": 0,
        "emitted": 0,
    }
    records: list[dict[str, Any]] = []
    for raw in onbid_raws:
        ob = normalize_onbid(raw)
        if ob is None:
            continue
        if ob.type != "아파트":
            counts["skipped_not_apartment"] += 1
            continue
        if ob.appraisal_man is None or ob.min_bid_man is None:
            counts["skipped_no_price"] += 1
            continue
        stats = match_complex(ob, index)
        if stats is None:
            counts["skipped_no_match"] += 1
            continue
        rec = build_record(ob, stats, today, months)
        if rec is None:
            counts["skipped_period"] += 1
            continue
        rec["_ratio"] = ob.price_ratio if ob.price_ratio is not None else 1.0  # 정렬용 임시키
        records.append(rec)

    # 감정가 대비 최저가율이 낮은(할인 폭 큰) 물건 우선으로 상한 적용
    records.sort(key=lambda r: (r.pop("_ratio"), -r["dday"]))
    if max_items and len(records) > max_items:
        records = records[:max_items]
    counts["emitted"] = len(records)
    return records, counts


def build_document(items: list[dict[str, Any]], counts: dict[str, int], months: int) -> dict[str, Any]:
    return {
        "meta": {
            "is_sample": False,
            "updated_at": kst_iso(),
            "source_note": (
                "온비드(한국자산관리공사) 부동산 공매 물건목록 + 국토교통부 아파트 매매 실거래가 상세 자료 기반. "
                "법원 경매가 아닌 공매 물건이며, 시세는 단지명 매칭 실거래 중위 ㎡당가 × 건물면적 추정치. "
                "좌표 미제공으로 km 반경 필터는 도·전국 필터를 사용. 권리관계는 공고문·등기부등본 확인 필요."
            ),
            "generator": "scripts/fetch_public_data.py",
            "sources": [
                "onbid:B010003/OnbidRlstListSrvc2/getRlstCltrList2",
                "molit:1613000/RTMSDataSvcAptTradeDev/getRTMSDataSvcAptTradeDev",
            ],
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
            "totalCount": 2,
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
                        "orgNm": "코리아신탁주식회사",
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

    # 1) 봉투 파싱
    assert onbid_header(payload)["resultCode"] == "00"
    assert len(onbid_items(payload)) == 2
    gw = {"OpenAPI_ServiceResponse": {"cmmMsgHeader": {"returnReasonCode": "12", "errMsg": "NO_OPENAPI_SERVICE_ERROR"}}}
    assert onbid_header(gw)["resultCode"] == "12"

    # 2) 국토부 XML 파싱 (해제 거래 제외 → 2건)
    trades = parse_molit_xml(FIXTURE_MOLIT_XML)
    assert len(trades) == 2, trades
    assert abs(median([t.amount_man / t.area_sqm for t in trades]) * 59.8 - 49800) < 1

    # 3) 정규화·매칭·조립 (상가 1건은 제외, 아파트 1건만 생성)
    items, counts = assemble(onbid_items(payload), trades, months=2, max_items=10, today=today)
    assert counts["onbid_raw"] == 2 and counts["skipped_not_apartment"] == 1, counts
    assert len(items) == 1, items
    rec = items[0]
    assert rec["type"] == "아파트" and rec["region"] == "경기도", rec
    assert rec["appraisal"] == 52000 and rec["minBid"] == 36400, rec
    assert 49000 <= rec["market"] <= 50600, rec
    assert rec["vol"] == 1.0, rec
    assert rec["dday"] == 5, rec
    assert rec["lat"] is None and rec["lng"] is None
    assert "onbidCltrno=1000001" in (rec["sourceUrl"] or "")
    assert rec["rights"] == "check"

    # 4) 문서 스키마
    doc = build_document(items, counts, months=2)
    assert doc["meta"]["is_sample"] is False and len(doc["items"]) == 1
    json.dumps(doc, ensure_ascii=False)  # 직렬화 가능

    print("[self-test] OK — 파서·정규화·실거래 매칭·문서 생성 검증 통과")
    print(json.dumps(doc["items"][0], ensure_ascii=False, indent=2))
    return 0


# ──────────────────────────────────────────────────────────────────────────
# main
# ──────────────────────────────────────────────────────────────────────────
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="온비드 공매 + 국토부 아파트 실거래가 → data/properties.json")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help="출력 경로 (기본 data/properties.json)")
    ap.add_argument("--months", type=int, default=3, help="국토부 실거래 조회 개월 수 (기본 3)")
    ap.add_argument("--max-items", type=int, default=60, help="출력 최대 물건 수 (기본 60)")
    ap.add_argument("--dry-run", action="store_true", help="파일을 쓰지 않고 결과 요약만 출력")
    ap.add_argument("--check", action="store_true", help="인증키 설정 여부만 확인")
    ap.add_argument("--self-test", action="store_true", help="네트워크 없이 파서·정규화 로직 점검")
    args = ap.parse_args(argv)

    if args.self_test:
        return self_test()

    onbid_key = (os.environ.get("ONBID_API_KEY") or "").strip()
    molit_key = (os.environ.get("MOLIT_API_KEY") or "").strip()
    missing = [n for n, v in (("ONBID_API_KEY", onbid_key), ("MOLIT_API_KEY", molit_key)) if not v]

    if args.check or missing:
        if missing:
            print(f"[안내] 환경변수 {', '.join(missing)} 가 없어 실데이터 수집을 건너뜁니다.")
            print("       기존 데이터 파일은 그대로 유지됩니다.")
            print("       · 공공데이터포털(https://www.data.go.kr)에서 아래 두 API 활용신청 후 인증키 발급:")
            print("         1) 한국자산관리공사_온비드 부동산 물건목록 조회서비스 → ONBID_API_KEY")
            print("         2) 국토교통부_아파트 매매 실거래가 상세 자료          → MOLIT_API_KEY")
            print("       · GitHub 저장소 Settings → Secrets and variables → Actions 에 같은 이름으로 등록하면")
            print("         GitHub Actions(.github/workflows/fetch-data.yml)가 매일 자동 갱신합니다.")
            print("       · 자세한 절차: README.md 의 '실데이터 연동' 절차")
        else:
            print("[확인] ONBID_API_KEY, MOLIT_API_KEY 모두 설정되어 있습니다.")
        return 0

    log("[1/4] 온비드 공매 물건목록 수집 중…")
    raws = fetch_onbid(onbid_key)
    log(f"      온비드 원본 {len(raws)}건")

    # 국토부 조회 대상: 온비드 아파트 물건의 시군구 코드(PNU 앞 5자리)
    lawd_codes: set[str] = set()
    for raw in raws:
        ob = normalize_onbid(raw)
        if ob and ob.type == "아파트" and ob.sgg_code:
            lawd_codes.add(ob.sgg_code)
    if not lawd_codes:
        print("[안내] 시세 매칭이 가능한 아파트 공매 물건(시군구 코드 확보)이 없어 갱신을 건너뜁니다.")
        return 0
    log(f"[2/4] 국토부 아파트 실거래가 수집 중… 대상 시군구 {len(lawd_codes)}개 · 최근 {args.months}개월")
    trades = fetch_molit(molit_key, lawd_codes, args.months)
    log(f"      실거래 {len(trades)}건")

    log("[3/4] 매칭·조립 중…")
    items, counts = assemble(raws, trades, args.months, args.max_items)
    log("      " + ", ".join(f"{k}={v}" for k, v in counts.items()))
    if not items:
        print("[안내] 조건을 만족하는 물건이 0건이라 기존 데이터를 유지합니다.")
        return 0

    doc = build_document(items, counts, args.months)
    if args.dry_run:
        print(json.dumps({"meta": doc["meta"], "sample_items": items[:2]}, ensure_ascii=False, indent=2))
        print(f"[dry-run] {len(items)}건 생성 예정 (파일 미기록)")
        return 0

    write_json_atomic(args.out, doc)
    print(f"[완료] {args.out} 갱신 — 실데이터 {len(items)}건 (is_sample=false)")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except RuntimeError as e:
        print(f"[오류] {e}", file=sys.stderr)
        print("기존 데이터 파일은 변경하지 않았습니다.", file=sys.stderr)
        sys.exit(1)
