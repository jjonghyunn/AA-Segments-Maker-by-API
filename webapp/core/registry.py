# registry.py
# 2026-12-15  Jonghyun Park w/ Claude
"""site_registry.py 의 _SITE_MASTER (site_code → 법인, 나라, AA R/S) 를 화면에서 읽고 고친다.

- 바꾸는 건 _SITE_MASTER 안의 한 줄짜리 항목뿐. 파일의 나머지(lookup_site 함수, 구역 주석)는 그대로 둔다
- 줄 끝 주석(# ~ 2026-05-18 같은 메모)은 '메모' 칸으로 읽고 다시 쓴다
- 저장 전 이전 판을 webapp/_backup 에 남기고, 저장한 파일이 파이썬으로 읽히는지 확인한다
"""
from __future__ import annotations

import re
from pathlib import Path

from .fileedit import backup

# ════ 내부 사용 ════
DICT_START = re.compile(r"^_SITE_MASTER\b.*=\s*\{\s*$")
ENTRY = re.compile(r'^(?P<ind>\s*)"(?P<site>[^"]+)":\s*\(\s*(?P<sub>None|"[^"]*")\s*,\s*(?P<country>None|"[^"]*")\s*,'
                   r'\s*"(?P<rsid>[^"]*)"\s*\)\s*,?\s*(?:#\s?(?P<memo>.*))?$')
SITE_RE = re.compile(r"^[a-z0-9_]+$")
RSID_RE = re.compile(r"^[A-Za-z0-9_.\-]+$")
COLS = ["site_code", "subsidiary", "country", "rsid", "memo"]


def path_for(script: Path | None) -> Path | None:
    """추출 스크립트가 실제로 import 하는 site_registry.py (스크립트와 같은 폴더)."""
    if script is None:
        return None
    p = script.parent / "site_registry.py"
    return p if p.exists() else None


def _span(lines: list[str]) -> tuple[int, int]:
    start = next((i for i, l in enumerate(lines) if DICT_START.match(l)), -1)
    if start < 0:
        raise ValueError("site_registry.py 에서 _SITE_MASTER = { 를 찾지 못했습니다.")
    end = next((i for i in range(start + 1, len(lines)) if lines[i].strip() == "}"), -1)
    if end < 0:
        raise ValueError("_SITE_MASTER 의 닫는 } 를 찾지 못했습니다.")
    return start, end


def _val(s: str | None) -> str:
    return "" if s in (None, "None") else s.strip('"')


def read(p: Path) -> list[dict]:
    lines = p.read_text(encoding="utf-8").splitlines()
    start, end = _span(lines)
    rows = []
    for i in range(start + 1, end):
        m = ENTRY.match(lines[i])
        if m:
            rows.append({"site_code": m["site"], "subsidiary": _val(m["sub"]), "country": _val(m["country"]),
                         "rsid": m["rsid"], "memo": (m["memo"] or "").strip()})
    return rows


def validate(rows: list[dict]) -> list[str]:
    errs, seen = [], set()
    for r in rows:
        sc = (r.get("site_code") or "").strip()
        if not sc:
            errs.append("site_code 가 빈 줄이 있습니다.")
            continue
        if not SITE_RE.match(sc):
            errs.append(f"{sc}: site_code 는 소문자, 숫자, _ 만 씁니다.")
        if sc in seen:
            errs.append(f"{sc}: 같은 site_code 가 두 번 있습니다.")
        seen.add(sc)
        rs = (r.get("rsid") or "").strip()
        if not rs or not RSID_RE.match(rs):
            errs.append(f"{sc}: AA R/S 가 비었거나 공백, 따옴표가 들어 있습니다.")
        for k in ("subsidiary", "country", "memo"):
            if '"' in (r.get(k) or "") or "\n" in (r.get(k) or ""):
                errs.append(f"{sc}: {k} 에 큰따옴표나 줄바꿈은 쓸 수 없습니다.")
    return errs


def _line(ind: str, r: dict) -> str:
    q = lambda v: f'"{v.strip()}"' if (v or "").strip() else "None"   # noqa: E731
    memo = (r.get("memo") or "").strip()
    return (f'{ind}"{r["site_code"].strip()}": ({q(r.get("subsidiary"))}, {q(r.get("country"))}, '
            f'"{r["rsid"].strip()}"),' + (f"  # {memo}" if memo else ""))


def diff(old: list[dict], new: list[dict]) -> list[str]:
    o = {r["site_code"]: r for r in old}
    n = {r["site_code"].strip(): r for r in new if (r.get("site_code") or "").strip()}
    out = []
    for sc, r in n.items():
        if sc not in o:
            out.append(f"추가 {sc} → {r['rsid']}")
        else:
            ch = [f"{k} {o[sc][k] or '-'} → {(r.get(k) or '').strip() or '-'}" for k in COLS[1:]
                  if (o[sc][k] or "") != (r.get(k) or "").strip()]
            if ch:
                out.append(f"변경 {sc}: " + ", ".join(ch))
    out += [f"삭제 {sc}" for sc in o if sc not in n]
    return out


def write(p: Path, new: list[dict]) -> Path | None:
    """바뀐 항목만 그 줄에서 고치고, 지운 항목은 줄을 빼고, 새 항목은 } 바로 위에 붙인다."""
    errs = validate(new)
    if errs:
        raise ValueError("\n".join(errs))
    text = p.read_text(encoding="utf-8")
    lines = text.splitlines()
    start, end = _span(lines)
    n = {r["site_code"].strip(): r for r in new}
    done, out, ind = set(), [], "    "
    for i, l in enumerate(lines):
        m = ENTRY.match(l) if start < i < end else None
        if m:
            ind = m["ind"]
            sc = m["site"]
            if sc in n:
                old = {"subsidiary": _val(m["sub"]), "country": _val(m["country"]), "rsid": m["rsid"],
                       "memo": (m["memo"] or "").strip()}
                same = all(old[k] == (n[sc].get(k) or "").strip() for k in old)
                out.append(l if same else _line(ind, n[sc]))
                done.add(sc)
            continue                                   # 목록에서 지운 항목
        if i == end:
            out += [_line(ind, r) for sc, r in n.items() if sc not in done]
        out.append(l)
    new_text = "\n".join(out) + ("\n" if text.endswith("\n") else "")
    compile(new_text, str(p), "exec")
    b = backup(p)
    p.write_text(new_text, encoding="utf-8")
    return b
