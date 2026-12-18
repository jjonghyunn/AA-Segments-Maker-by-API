# app.py
# 2026-12-15  Jonghyun Park w/ Claude
"""AA Segment Maker 웹 화면.

    python run_web.py          (도구 폴더에서, 또는 VS Code ▶ — 윈/맥 공통)
    run_web.bat                (윈도우 더블클릭)
    run_web.command            (맥 더블클릭)

도구 스크립트는 고치지 않는다. 화면에서 바꾼 설정은 webapp/run_with.py 가 이번 실행에만 넣는다.
"""
from __future__ import annotations

import sys
from pathlib import Path

WEBAPP = Path(__file__).resolve().parent
if str(WEBAPP) not in sys.path:
    sys.path.insert(0, str(WEBAPP))

import streamlit as st  # noqa: E402

from core import nav, settings  # noqa: E402
from core.paths import APP_VERSION, COPYRIGHT  # noqa: E402
from core.tools import MENUS, TOOLS  # noqa: E402
from core.ui import copyright_footer, running_banner, style  # noqa: E402
from views import (chatbot, dashboard, files, guide, health, jobs_view, project_share, schedule, seg_share, users,  # noqa: E402
                   tool_page, workspaces)

st.set_page_config(page_title="AA Segment Maker", page_icon=":material/segment:", layout="wide")
style()


def sidebar_root():
    roots = settings.candidate_roots()
    labels = [r.name for r in roots]
    cur = settings.current_root()
    idx = labels.index(cur.name) if cur.name in labels else 0
    def _save():                         # 직접 바꿨을 때만 적는다
        settings.remember_root(roots[labels.index(st.session_state["root_pick"])])

    pick = st.sidebar.selectbox("작업 폴더", labels, index=idx, key="root_pick", on_change=_save,
                                help="마지막으로 고른 폴더를 이 PC 에 기억합니다. 캠페인 폴더도 같은 도구 구조라 그대로 열립니다. 실행은 고른 폴더의 스크립트로 합니다.")
    st.session_state["root"] = str(roots[labels.index(pick)])


def P(fn, title, pid, icon):
    def _f():
        fn()
    _f.__name__ = f"page_{pid}"
    page = st.Page(_f, title=title, url_path=pid, icon=icon)
    nav.PAGES[pid] = page
    return page


pages = {
    "": [P(dashboard.render, "Home", "home", ":material/home:"),
         P(guide.render, "사용 설명", "guide", ":material/help:"),
         P(jobs_view.render, "작업 기록", "jobs", ":material/history:"),
         P(files.render, "결과 파일", "files", ":material/folder:"),
         P(health.render, "점검", "health", ":material/health_and_safety:")],
    "Extract": [P(workspaces.render, "Workspaces", "workspaces", ":material/workspaces:"),
                P(schedule.render, "Scheduled Extract", "schedule", ":material/schedule:")],
    "Sharing": [P(seg_share.render, "Segment Share", "seg_share", ":material/share:"),
                P(project_share.render, "Project Share / Owner", "project_share", ":material/admin_panel_settings:")],
    "Utils": [P(users.render, "AA Users", "users", ":material/group:")],
}
for m in MENUS:
    pages.setdefault(m, [])
    for t in TOOLS:
        if t.menu != m:
            continue
        if t.id == tool_page.SEG_PAGE:                                 # Segment Maker: 기본 / Contents (Input CSV, 캐시, Create 묶음)
            pages[m].append(P(tool_page.seg_fn(), tool_page.SEG_TITLE, t.id, t.icon))
        elif t.id in tool_page.SEG_HIDDEN:
            continue
        elif t.id in tool_page.MODE_PAGES:                              # 모드: 화면 맨 위에서 기본 / Campaign Main / Contents
            pages[m].append(P(tool_page.mode_fn(t.id), t.title, t.id, t.icon))
        elif t.id in tool_page.MODE_CHILD:
            continue
        elif t.id in tool_page.VARIANT_GROUPS:                          # 묶음: 화면 안에서 종류를 고른다
            pages[m].append(P(tool_page.group_fn(t.id), tool_page.GROUP_TITLES[t.id], t.id, t.icon))
        elif t.id not in tool_page.VARIANT_PARENT:
            pages[m].append(P(tool_page.page_fn(t.id), t.title, t.id, t.icon))

# 사이드바 묶음 순서
NAV_ORDER = ["", "Extract", "Segments", "Utils", "Sharing", "Date Ranges", "Panels"]
pages = {k: pages[k] for k in NAV_ORDER if pages.get(k)} | {k: v for k, v in pages.items() if k not in NAV_ORDER and v}

if Path.cwd().resolve() not in (WEBAPP.parent.resolve(), WEBAPP.resolve()):
    st.sidebar.warning(f"실행 위치가 도구 폴더가 아닙니다: {Path.cwd()}\n\nrun_web.py 로 실행하면 맞춰집니다.")

sidebar_root()
nav_ = st.navigation(pages, expanded=True)
running_banner()
copyright_footer(f"{COPYRIGHT} | Web UI {APP_VERSION}")
chatbot.render(nav_.title)      # 화면이 중간에 멈춰도(st.stop) 보이도록 먼저 그린다
nav_.run()
