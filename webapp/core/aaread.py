# aaread.py
# 2026-12-29  Jonghyun Park w/ Claude
"""화면에서 바로 하는 AA 읽기 (GET 만). 인증, 조회 함수는 작업 폴더의 도구 스크립트를 그대로 불러 쓴다.

- 세그: segment_maker/aa_segment_lookup.py  (_load_auth_headers, _lookup_segment, _search_segments, format_dsl_block)
- 프로젝트: project_share_owner/project_share_owner.py  (load_auth_headers, get_project)
- 인증 토큰은 50분 동안 다시 쓰고, 조회 결과는 5분 동안 다시 쓴다.
- 점검 화면에서 인증 파일을 골라 두면 스크립트의 AUTH_JSON_PATH 대신 그 파일로 로그인한다 (core/authfile.py).
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import streamlit as st

from core import authfile, segedit

TOKEN_TTL = 50 * 60
RESULT_TTL = 5 * 60
FETCH_WORKERS = 4                # 고칠 세그를 한꺼번에 읽을 때 동시 요청 수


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


def _use_chosen_auth(mod):
    """화면에서 고른 인증 파일이 있으면 스크립트의 AUTH_JSON_PATH 를 그 값으로 (파일은 안 바꿈)."""
    p, _ = authfile.chosen()
    if p and Path(p).is_file() and hasattr(mod, "AUTH_JSON_PATH"):
        mod.AUTH_JSON_PATH = p
    return mod


def _quiet(fn, *a, **kw):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        return fn(*a, **kw)


def seg_module(root: Path):
    return _use_chosen_auth(load_module(root / "segment_maker" / "aa_segment_lookup.py", "seglookup"))


def proj_module(root: Path):
    return _use_chosen_auth(load_module(root / "project_share_owner" / "project_share_owner.py", "projshare"))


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


def owner_module(root: Path):
    return _use_chosen_auth(load_module(root / "segment_maker" / "aa_segment_lookup_by_owner.py", "segowner"))


@st.cache_data(ttl=RESULT_TTL, show_spinner=False)
def resolve_owners(root: str, specs: tuple[str, ...]) -> tuple[list[str], dict[str, str]]:
    """loginId, 이메일, 이름 일부 → (loginId 목록, {loginId: 이름}). 숫자면 그대로."""
    m = owner_module(Path(root))
    h, g = seg_auth(root)
    umap = _quiet(m._load_user_map, h, g) if any(not s.isdigit() for s in specs) else {}
    ids, _ = m._resolve_owner_ids(umap, list(specs))
    return sorted(ids), {i: (umap.get(i) or {}).get("name", "") for i in ids}


@st.cache_data(ttl=RESULT_TTL, show_spinner=False)
def search_by_owner(root: str, owner_ids: tuple[str, ...], keywords: tuple[str, ...], rsid: str = "",
                    limit: int = 200) -> list[dict]:
    """owner 소유 세그 (키워드, AA R/S 로 더 좁힐 수 있음). owner 만 주면 회사 전체를 훑어 느림."""
    m = owner_module(Path(root))
    h, g = seg_auth(root)
    return _quiet(m._search_segments, h, g, list(keywords), rsid=rsid, limit=limit, owner_ids=set(owner_ids))


def fetch_segments(root: Path, ids: list[str]) -> dict[str, dict | str]:
    """고치기, 되돌리기용. 캐시 없이 지금 값. {id: 세그 또는 오류 글}"""
    h, g = seg_auth(str(root))

    def one(i):
        try:
            return segedit.fetch(h, g, i)
        except Exception as e:  # noqa: BLE001
            return str(e)
    with ThreadPoolExecutor(FETCH_WORKERS) as ex:
        return dict(zip(ids, ex.map(one, ids)))


def clear_segments() -> None:
    """세그를 고친 뒤 조회 결과 캐시를 비운다"""
    for f in (segment, search_segments, search_by_owner):
        f.clear()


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
