# sites.py
# 2026-12-15  Jonghyun Park w/ Claude
"""site_code → AA R/S, 시간대, 권역.

- AA R/S 는 작업 폴더의 data_extract/site_registry.py 를 그대로 읽어 쓴다 (lookup_site)
- 시간대는 webapp/data/rsid_timezones.csv (AA R/S 설정의 timezoneZoneinfo 를 떠 둔 표)
  표에 없으면 AA 에서 다시 받는다 (aaread.rsid_timezone)
- 권역은 시간대 이름으로 나눈다 (아래 REGION_RULES)
"""
from __future__ import annotations

import csv
import importlib.util
import re
from datetime import date, datetime, time, timedelta
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from .paths import DATA_DIR

KST = ZoneInfo("Asia/Seoul")
SAFE_LOCAL_TIME = time(1, 0)        # 그 나라 기준 새벽 1시 (자정 직후 데이터 확정 지연을 피해 1시간 여유)

REGION_RULES = [                    # (권역 이름, 시간대 정규식) 위에서부터 첫 일치
    ("Asia Pacific", r"^(Asia/(Seoul|Tokyo|Shanghai|Hong_Kong|Taipei|Singapore|Kuala_Lumpur|Jakarta|Bangkok|Ho_Chi_Minh|Saigon|Manila|Yangon|Rangoon|Dhaka|Kolkata|Calcutta)|Australia/|Pacific/Auckland)"),
    ("CIS", r"^(Asia/(Almaty|Baku|Tbilisi|Ulaanbaatar|Tashkent)|Europe/(Moscow|Kiev|Kyiv|Minsk))"),
    ("Middle East, Africa", r"^(Asia/(Dubai|Muscat|Riyadh|Kuwait|Qatar|Bahrain|Amman|Beirut|Jerusalem|Tel_Aviv|Baghdad|Tehran|Karachi)|Africa/|Europe/Istanbul)"),
    ("Europe", r"^(Europe/|Atlantic/)"),
    ("Latin America", r"^America/(Sao_Paulo|Argentina|Buenos_Aires|Santiago|Bogota|Lima|Panama|Montevideo|Asuncion|Mexico_City|Guatemala|Caracas|Costa_Rica|El_Salvador|Tegucigalpa|Managua|Santo_Domingo|Puerto_Rico)"),
    ("North America", r"^(America/|US/|Canada/)"),
]


@lru_cache(maxsize=4)
def _registry(root: str):
    p = Path(root) / "data_extract" / "site_registry.py"
    if not p.exists():
        return None
    spec = importlib.util.spec_from_file_location(f"site_registry_{abs(hash(root))}", p)
    mod = importlib.util.module_from_spec(spec)
    import sys
    sys.modules[spec.name] = mod          # dataclass 가 모듈을 찾을 수 있게
    spec.loader.exec_module(mod)
    return mod


def rsid_of(site: str, root: Path) -> str:
    mod = _registry(str(root))
    if mod and hasattr(mod, "lookup_site"):
        return mod.lookup_site(site).rsid
    return ""


def country_of(site: str, root: Path) -> str:
    mod = _registry(str(root))
    if mod and hasattr(mod, "lookup_site"):
        return mod.lookup_site(site).country or ""
    return ""


@lru_cache(maxsize=1)
def tz_table() -> dict[str, str]:
    p = DATA_DIR / "rsid_timezones.csv"
    if not p.exists():
        return {}
    with open(p, encoding="utf-8-sig") as f:
        return {r["rsid"].strip(): r["timezone"].strip() for r in csv.DictReader(f) if r.get("rsid")}


def tz_of(site: str, root: Path) -> str:
    return tz_table().get(rsid_of(site, root), "")


def region_of_tz(tz: str) -> str:
    for name, rx in REGION_RULES:
        if re.search(rx, tz or ""):
            return name
    return "기타"


def kst_at(day: date, tz: str, local: time = SAFE_LOCAL_TIME) -> datetime:
    """그 나라 날짜 day 의 다음 날 local 시각을 한국 시간으로. (종료일 day 의 데이터가 다 쌓인 뒤)"""
    loc = datetime.combine(day + timedelta(days=1), local, tzinfo=ZoneInfo(tz))
    return loc.astimezone(KST)


def site_plan(sites: list[dict], root: Path) -> list[dict]:
    """sites_input 행 → [{site, rsid, tz, region, end, kst}] (end 는 종료일, kst 는 안전 추출 시각)."""
    out = []
    for r in sites:
        s = (r.get("site_code") or r.get("site") or "").strip().lower()
        if not s or s.startswith("#"):
            continue
        end = (r.get("end_date") or r.get("end") or "").strip()
        rsid = rsid_of(s, root)
        tz = tz_table().get(rsid, "")
        row = {"site": s, "rsid": rsid, "tz": tz or "(모름)", "region": region_of_tz(tz) if tz else "기타",
               "end": end, "kst": None}
        if tz and re.fullmatch(r"\d{4}-\d{2}-\d{2}", end):
            row["kst"] = kst_at(date.fromisoformat(end), tz)
        out.append(row)
    return out
