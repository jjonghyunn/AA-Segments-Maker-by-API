# dashboard.py
# 2026-12-15  Jonghyun Park w/ Claude
"""Home: 작업 폴더 요약, 실행 중 작업, 다가오는 예약, 바로가기."""
from __future__ import annotations

import streamlit as st

from core import settings, workspace
from core.paths import SCHED_DIR
from core.nav import go
from core.tools import MENUS, TOOLS
from core.ui import jm, kind_chip, page_header, status_chip, tile


def _sched_files() -> int:
    """예약 실행 파일 수 (작업 스케줄러 조회는 10초 넘게 걸려 Home 에서는 파일만 센다)."""
    return len(list(SCHED_DIR.glob("*.cmd"))) if SCHED_DIR.exists() else 0


def render():
    root = settings.current_root()
    s = settings.load()
    page_header("Home", "AA Segment Maker", f"작업 폴더: {root}")
    wss = workspace.list_workspaces(root)
    jobs = jm().list_jobs(limit=50)
    c = st.columns(4)
    tile(c[0], "Workspace", len(wss), "추출 폴더")
    tile(c[1], "실행 중", len(jm().running()), f"대기 {len(jm().queued())}")
    tile(c[2], "예약 파일", _sched_files(), "상태는 Scheduled Extract 화면")
    tile(c[3], "팀원", len(s["team"]), s["_source"])
    st.write("")
    left, right = st.columns([3, 2])
    with left:
        st.subheader("최근 작업", divider="gray")
        if not jobs:
            st.caption("아직 작업이 없습니다.")
        for j in jobs[:8]:
            st.markdown(f"{status_chip(j['status'])} {j['label']} <span style='opacity:.55'>| "
                        f"{j.get('started') or j['created']}</span>", unsafe_allow_html=True)
        if jobs and st.button("작업 기록 전체", key="db_jobs"):
            go("jobs")
    with right:
        st.subheader("바로가기", divider="gray")
        for pid, label in [("workspaces", "Workspaces (추출)"), ("seg_lookup", "Segment Quick Lookup"),
                           ("seg_share", "Segment Share"), ("project_share", "Project Share / Owner"),
                           ("schedule", "Scheduled Extract"), ("health", "점검")]:
            if st.button(label, key=f"db_{pid}", width="stretch"):
                go(pid)
    st.subheader("도구", divider="gray")
    cols = st.columns(len(MENUS))
    for col, menu in zip(cols, MENUS):
        col.markdown(f"**{menu}**")
        for t in TOOLS:
            if t.menu == menu:
                col.markdown(f"{kind_chip(t.kind)} {t.title}", unsafe_allow_html=True)
