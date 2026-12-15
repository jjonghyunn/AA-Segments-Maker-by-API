# projname.py
# 2026-12-15  Jonghyun Park w/ Claude
"""프로젝트 id 옆에 이름 보여 주기. 조회한 이름과 시각을 _jobs/project_names.json 에 남긴다 (git 제외).

AA 에서 이름을 바꿔도 저절로 따라가지 않는다. '이름 다시 조회' 를 눌러야 바뀌므로 언제 조회한 이름인지 같이 보여 준다.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

import streamlit as st

from . import aaread
from .paths import APP_ROOT, JOBS_DIR

# ════ 내부 사용 ════
STORE = JOBS_DIR / "project_names.json"
PID_RE = re.compile(r"(?<![0-9a-fA-F])[0-9a-f]{24}(?![0-9a-fA-F])")
TIME_FMT = "%Y-%m-%d %H:%M"


def ids_in(text: str) -> list[str]:
    return list(dict.fromkeys(PID_RE.findall(text or "")))


def load() -> dict[str, dict]:
    try:
        d = json.loads(STORE.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def remember(pid: str, name: str) -> dict:
    """이름과 지금 시각을 남긴다. 이름이 바뀌었으면 바로 전 이름도 남긴다."""
    d = load()
    old = d.get(pid) or {}
    rec = {"name": name, "at": datetime.now().strftime(TIME_FMT)}
    prev = old.get("name") if old.get("name") not in (None, name) else old.get("prev")
    if prev and prev != name:
        rec["prev"] = prev
    d[pid] = rec
    STORE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STORE.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(STORE)
    return rec


def fetch(root: Path, pid: str) -> dict:
    """AA 에서 이름만 읽어 남긴다 (GET). 작업 폴더에 조회 도구가 없으면 마더 폴더 것을 쓴다."""
    r = root if (root / "project_share_owner" / "project_share_owner.py").exists() else APP_ROOT
    return remember(pid, aaread.project(r, pid, "name").get("name") or "(이름 없음)")


def label(pid: str) -> str:
    """고르기 목록용. 조회한 적 있으면 이름, 없으면 id."""
    return (load().get(pid) or {}).get("name") or pid


def name_line(root: Path, text: str, key: str):
    """입력칸 아래 한 줄: 이름, 조회 시각, 조회 버튼. 24자리 id 가 없으면 아무것도 안 그린다."""
    ids = ids_in(text)
    if not ids:
        return
    known = load()
    a, b = st.columns([5, 1], vertical_alignment="center")
    if b.button("이름 다시 조회" if all(i in known for i in ids) else "이름 조회", key=f"pn_{key}", width="stretch",
                help="AA 에서 프로젝트 이름을 읽습니다 (조회만). AA 에서 이름을 바꿨으면 다시 눌러 주세요."):
        ok = True
        with st.spinner("AA 에서 이름을 읽는 중..."):
            for i in ids:
                try:
                    fetch(root, i)
                except BaseException as e:  # noqa: BLE001  인증 도구가 SystemExit 를 내기도 한다
                    if not isinstance(e, (Exception, SystemExit)):
                        raise
                    ok = False
                    st.error(f"{i}: 이름을 읽지 못했습니다. {str(e)[:200]}")
        if ok:
            st.rerun()      # 위쪽 목록에 나온 이름도 같이 바뀌게
        known = load()
    for i in ids:
        r = known.get(i)
        head = f"{i}  " if len(ids) > 1 else ""
        with a.container():
            if r:
                st.text(f"{head}{r['name']}")
                st.caption(f"{r['at']} 조회" + (f" | 이전 이름: {r['prev']}" if r.get("prev") else ""))
            else:
                st.caption(f"{head}이름을 아직 조회하지 않았습니다.")
