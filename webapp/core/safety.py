# safety.py
# 2026-12-15  Jonghyun Park w/ Claude
"""AA 반영 전 안전장치.

1) 입력 지문(fingerprint): 명령(반영 인자 제외) + 명령이 가리키는 입력 파일 내용의 해시.
   같은 지문으로 미리보기가 성공했을 때만 Apply 버튼이 열린다.
   미리보기 뒤에 값이나 CSV 를 하나라도 바꾸면 지문이 달라져 다시 미리보기를 해야 한다.
2) 차단 목록: local_settings.yaml 의 block_projects (고객 공유 워크스페이스 등) 가 값에 들어 있으면 실행 막음.
3) placeholder: YOUR_* 같은 값이 남은 상수가 있으면 실행 막음.
4) sites_input 검사: US 2행 분할, be_fr/hk_en 행, 언어변형 기간, 시작 ≤ 종료.
"""
from __future__ import annotations

import csv
import hashlib
import io
import re
from pathlib import Path

from .scriptmeta import PLACEHOLDER_RE

HEX24 = re.compile(r"\b[0-9a-f]{24}\b")
INPUT_SUFFIXES = (".csv", ".dsl", ".yaml", ".yml", ".json", ".txt")


def fingerprint(cmd: list[str], cwd: Path, apply_flag: str | None, files: list[Path] | None = None) -> str:
    """files: 명령에는 안 보이지만 스크립트가 읽는 입력 파일 (상수로 지정된 CSV 등) + 스크립트 자체."""
    parts = [c for c in cmd[1:] if c != apply_flag]
    h = hashlib.sha1("\x1f".join(parts).encode("utf-8"))
    for p in files or []:
        if p and p.is_file() and p.stat().st_size < 50 * 1024 * 1024:
            h.update(p.read_bytes())
    for c in parts:
        for piece in [c, c.split("=", 1)[-1]]:
            if piece.lower().endswith(INPUT_SUFFIXES):
                p = Path(piece)
                p = p if p.is_absolute() else cwd / p
                if p.is_file() and p.stat().st_size < 50 * 1024 * 1024:
                    h.update(p.read_bytes())
    return h.hexdigest()[:16]


def blocked_ids(values: list[str], block: list[str]) -> list[str]:
    found = set()
    for v in values:
        for x in HEX24.findall(str(v)):
            if x in block:
                found.add(x)
    return sorted(found)


def placeholder_values(sets: dict[str, str]) -> list[str]:
    return [k for k, v in sets.items() if PLACEHOLDER_RE.search(str(v))]


# ─── sites_input 검사 ─────────────────────────────────────

NO_EXTRACT_VARIANTS = {"be_fr", "hk_en"}        # 부모 site 에 이미 포함 (따로 뽑지 않음)
US_SPLIT_LAST_OLD = "2026-05-18"                # us_old 마지막 날 (AA R/S 교체 전)


def read_sites(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8-sig")
    rows = list(csv.DictReader(io.StringIO(text)))
    return [{(k or "").strip(): (v or "").strip() for k, v in r.items()} for r in rows]


def check_sites(rows: list[dict]) -> list[tuple[str, str]]:
    """[(수준, 메시지)] 수준 = err | warn"""
    out = []
    if not rows:
        return [("err", "sites_input 이 비어 있습니다.")]
    key = next((k for k in rows[0] if k.lower() in ("site_code", "sitecode", "site")), None)
    if not key:
        return [("err", "site_code 열이 없습니다.")]
    sk = next((k for k in rows[0] if k.lower() in ("start_date", "start")), None)
    ek = next((k for k in rows[0] if k.lower() in ("end_date", "end")), None)
    by = {}
    for r in rows:
        s = r.get(key, "").lower()
        if not s or s.startswith("#"):
            continue
        by.setdefault(s, []).append(r)
        if s in NO_EXTRACT_VARIANTS:
            out.append(("warn", f"{s}: 부모 site 에 이미 포함돼 따로 뽑지 않는 site 입니다."))
        if sk and ek and r.get(sk) and r.get(ek) and r[sk] > r[ek]:
            out.append(("err", f"{s}: 시작일 {r[sk]} 이 종료일 {r[ek]} 보다 늦습니다."))
    if sk and ek:
        us = (by.get("us") or [{}])[0]
        if "us" in by and "us_old" not in by and us.get(sk) and us[sk] <= US_SPLIT_LAST_OLD:
            out.append(("warn", f"us 시작일이 {us[sk]} 인데 us_old 행이 없습니다. "
                                f"{US_SPLIT_LAST_OLD} 이전은 구 AA R/S(us_old)에만 있어 빠질 수 있습니다."))
        for s, rs in by.items():
            if "_" in s and not s.endswith("_old"):
                parent = s.split("_")[0]
                if parent in by and s not in NO_EXTRACT_VARIANTS:
                    a, b = rs[0], by[parent][0]
                    if a.get(sk) and b.get(sk) and (a.get(sk), a.get(ek)) != (b.get(sk), b.get(ek)):
                        out.append(("warn", f"{s}: 부모 {parent} 와 기간이 다릅니다 "
                                            f"({a.get(sk)} ~ {a.get(ek)} / {b.get(sk)} ~ {b.get(ek)})."))
    return out
