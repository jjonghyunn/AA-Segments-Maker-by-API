# aaread.py
# 2026-12-15  Jonghyun Park w/ Claude
"""화면에서 바로 하는 AA 읽기 (GET 만). 인증, 조회 함수는 작업 폴더의 도구 스크립트를 그대로 불러 쓴다.

- 세그: segment_maker/aa_segment_lookup.py  (_load_auth_headers, _lookup_segment, _search_segments, format_dsl_block)
- 프로젝트: project_share_owner/project_share_owner.py  (load_auth_headers, get_project)
- 인증 토큰은 50분 동안 다시 쓰고, 조회 결과는 5분 동안 다시 쓴다.
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import sys
from pathlib import Path

import streamlit as st

TOKEN_TTL = 50 * 60
RESULT_TTL = 5 * 60


def load_module(path: Path, tag: str):
    name = f"_ws_{tag}_{abs(hash(str(path)))}"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    old = list(sys.path)
    sys.path.insert(0, str(path.parent))
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            spec.loader.exec_module(mod)
    finally:
        sys.path[:] = old
    return mod


def _quiet(fn, *a, **kw):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        return fn(*a, **kw)


def seg_module(root: Path):
    return load_module(root / "segment_maker" / "aa_segment_lookup.py", "seglookup")


def proj_module(root: Path):
    return load_module(root / "project_share_owner" / "project_share_owner.py", "projshare")


@st.cache_resource(ttl=TOKEN_TTL, show_spinner=False)
def seg_auth(root: str):
    return _quiet(seg_module(Path(root))._load_auth_headers)


@st.cache_resource(ttl=TOKEN_TTL, show_spinner=False)
def proj_auth(root: str):
    return _quiet(proj_module(Path(root)).load_auth_headers)


@st.cache_data(ttl=RESULT_TTL, show_spinner=False)
def segment(root: str, seg_id: str) -> dict:
    m = seg_module(Path(root))
    h, g = seg_auth(root)
    return _quiet(m._lookup_segment, h, g, seg_id)


@st.cache_data(ttl=RESULT_TTL, show_spinner=False)
def search_segments(root: str, keywords: tuple[str, ...], limit: int = 200) -> list[dict]:
    m = seg_module(Path(root))
    h, g = seg_auth(root)
    try:
        return _quiet(m._search_segments, h, g, list(keywords), limit=limit)
    except TypeError:
        return _quiet(m._search_segments, h, g, list(keywords))[:limit]


def project(root: Path, pid: str, expansion: str = "owner,shares,name,modified") -> dict:
    """캐시 없이 (되돌리기 기록에 쓰므로 항상 최신)."""
    m = proj_module(root)
    h, g = proj_auth(str(root))
    return _quiet(m.get_project, h, g, pid, expansion)


def owner_id(p: dict) -> int:
    o = p.get("owner") or {}
    try:
        return int(o.get("id"))
    except (TypeError, ValueError):
        return 0


def share_ids(root: Path, p: dict) -> set[int]:
    m = proj_module(root)
    return set(m.existing_share_ids(p))
