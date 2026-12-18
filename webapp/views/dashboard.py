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
from views.tool_page import SEG_HIDDEN, SEG_PAGE, SEG_TITLE


# Home 의 작업 흐름. (화면 id, 단계 이름, 한 줄 설명) 순서대로 화살표로 잇는다
FLOWS = [
    ("콘텐츠 세그 만들기", "Segment Maker 의 Contents 모드. 참조 세그를 받아 두고, 명세 CSV 로 입력 파일을 만든 뒤 세그를 만들어 팀에 공유합니다.", [
        ("seg_prewarm", "1. 참조 세그 캐시", "Campaign Main Page_Evar, Add to Cart Visit 정의 받아 두기 ((Visit), (Delayed Purchase) 용)"),
        ("seg_input", "2. Input CSV", "seg_make_ref CSV → input CSV (US, CC 하위 breakdown, Ref Batch 는 화면 안에서 고름)"),
        ("seg_create_contents", "3. Create / Update", "input CSV 로 미리보기 → AA 반영"),
        ("seg_share", "4. Segment Share", "결과 세그 id 를 팀원에게 공유"),
    ]),
    ("세그 고치기", "지금 정의를 받아 고친 뒤 같은 id 로 다시 반영합니다 (owner 는 그대로).", [
        ("seg_lookup_cli", "1. Segment Lookup", "고칠 세그를 id, 이름으로 받아 CSV 로 저장"),
        ("files", "2. CSV 고치기", "structure 열 수정 (결과 파일 화면 또는 엑셀)"),
        ("seg_create", "3. Segment Maker", "기본 모드에서 --update 로 미리보기 → AA 반영"),
    ]),
    ("데이터 추출", "Workspace 마다 sites_input 을 두고 추출, 정제합니다. 부재 중이면 예약으로.", [
        ("workspaces", "1. Workspaces", "폴더 고르기, sites_input 편집 (US 2행, 언어변형 검사)"),
        ("workspaces", "2. 추출", "site 고르기 → Extract, 바뀐 site 만 / 보류 복사"),
        ("workspaces", "3. 정제", "Reshape (revenue 가 있으면 환율 CSV 자동)"),
        ("schedule", "(부재 시) 예약", "그 나라 종료일 다음 날 01:00 에 추출"),
    ]),
    ("패널 복제", "원본 프로젝트 패널을 새 프로젝트로 복사하고 세그를 바꿔 낀 뒤 정리합니다.", [
        ("seg_lookup_pjt", "1. Lookup from Project", "원본 패널이 쓰는 세그 확인"),
        ("panel_contents", "2. Copy + Swap", "패널 복제 + 세그 id 교체 (Recomm 변형 있음)"),
        ("panel_date", "3. Panel Dates", "패널 기간 바꾸기"),
        ("panel_collapse", "4. Collapse Tables", "표 접기"),
        ("project_share", "5. Project Share", "팀원에게 공유, owner 이관"),
    ]),
    ("Date Range", "기간 컴포넌트를 찾고, site 별 입력 CSV 로 한 번에 만들거나 고칩니다.", [
        ("dr_list", "1. List", "이름 키워드로 id, 기간 확인"),
        ("dr_upsert", "2. Upsert (batch)", "있으면 고치고 없으면 만들기 (Create, Update 따로도 가능)"),
    ]),
]


def flows():
    st.subheader("작업 흐름", divider="gray")
    tabs = st.tabs([f[0] for f in FLOWS])
    for tab, (name, desc, steps) in zip(tabs, FLOWS):
        with tab:
            st.caption(desc)
            widths = []
            for i in range(len(steps)):
                widths += [5, 1] if i < len(steps) - 1 else [5]
            cols = st.columns(widths, vertical_alignment="top")
            for i, (pid, label, hint) in enumerate(steps):
                with cols[i * 2]:
                    if st.button(label, key=f"fl_{name}_{i}", width="stretch", help=hint):
                        go(pid)
                    st.caption(hint)
                if i < len(steps) - 1:
                    cols[i * 2 + 1].markdown("<div style='text-align:center;opacity:.5;font-size:1.3rem;margin-top:.2rem'>→</div>",
                                             unsafe_allow_html=True)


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
    flows()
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
        for pid, label in [("workspaces", "Workspaces (추출)"), ("seg_lookup", "Segment Lookup"),
                           ("seg_share", "Segment Share"), ("project_share", "Project Share / Owner"),
                           ("schedule", "Scheduled Extract"), ("health", "점검")]:
            if st.button(label, key=f"db_{pid}", width="stretch"):
                go(pid)
    st.subheader("도구", divider="gray")
    cols = st.columns(len(MENUS))
    for col, menu in zip(cols, MENUS):
        col.markdown(f"**{menu}**")
        for t in TOOLS:
            if t.menu == menu and t.id not in SEG_HIDDEN:
                col.markdown(f"{kind_chip(t.kind)} {SEG_TITLE if t.id == SEG_PAGE else t.title}", unsafe_allow_html=True)
